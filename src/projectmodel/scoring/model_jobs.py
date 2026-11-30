"""Bake-offs for the model jobs that had no machine number (plan-delivery §6.8 Q1): every model job is re-run on a
small dev-set answer key, model by model, and scored the same way.

    uv run python scripts/eval.py jobs                        every job below, saved answers (asks what is missing)
    uv run python scripts/eval.py same_unit --fresh --fit     one job: ask again, refit its calibration

Each job has (scoring/job_cases.py):
    cases   one question each, with its prompt values, its answer key and where the answer comes from. The keys are
            in tests/fixtures/model_jobs/<job>.json (built from dev data only: Alpha, Troop D, msu_mbb, itd_d1_lab;
            never liberty_boe), each item naming its source
    score   the model's answer (None when it failed) against the key, as items: {what, ok, conf}
    rules   the rules' own answer, where the app has rules for the same question, scored the same way

The machine number is the share of key items right, over every case. Calibration (`--fit`) is fitted on the items that
carry a confidence, per model, held out by case; the auto-accept band is the calibrated items at or above
auto-accept. Jobs whose answers always wait for a person say so instead.

Model answers are saved in data/eval/model_jobs/<job>.json (git-ignored) by model, prompt version and case, so a
re-score does not pay twice; every call is logged in llm_calls. Reports go to reports/eval/<job>.json.
"""
from __future__ import annotations

import hashlib
import json
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

from .. import calibration as cal

ROOT = Path(__file__).resolve().parents[3]
FIXTURES = ROOT / "tests/fixtures/model_jobs"
CACHE = ROOT / "data/eval/model_jobs"
REPORTS = ROOT / "reports/eval"
MODELS = ("opus", "argon", "hydrogen")
HELD_OUT = {"liberty_boe"}
FLOOR = 85.0
SHAPE = "model_job"
OPTIMISTIC = ("We wrote this key ourselves from the dev sets, and the prompt was written with the same documents in "
              "view, so the number is optimistic for a new building.")


@dataclass
class Case:
    id: str
    set: str
    source: str                                   # where the key's answer comes from
    values: dict                                  # prompt values (keys starting with _ go to the check only)
    key: Any
    content: Callable[[], list] | None = None     # user content blocks (page images), built when asked
    group: str = ""                               # calibration fold group (default: the case)


@dataclass
class Spec:
    job: str
    title: str
    metric: str
    cases: Callable[[], list[Case]]
    score: Callable[[Any, Case], list[dict]]
    rules: Callable[[Case], Any] | None = None
    rules_label: str = "rules alone"
    caveat: str = OPTIMISTIC
    person: str | None = None                     # set when nothing is auto-accepted: who confirms, and why
    why_below: Callable[[dict], list[str]] | None = None
    closes: tuple[str, ...] = ()
    workers: int = 6
    extra: Callable[[list[dict], list[Case]], dict] | None = None  # job-specific numbers for a row


# answers ------------------------------------------------------------------------------------------------------------

_LOCK = threading.Lock()
_RENDER = threading.Lock()


def _cache_path(job: str) -> Path:
    return CACHE / f"{job}.json"


def _load_cache(job: str) -> dict:
    p = _cache_path(job)
    return json.loads(p.read_text()) if p.exists() else {}


def _save_cache(job: str, data: dict) -> None:
    p = _cache_path(job)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, indent=0, default=str) + "\n")


def answer_key(job: str, model: str, case: Case) -> str:
    from ..ai.jobs import get_job
    from ..ai.prompts import load_prompt
    ref = load_prompt(get_job(job).prompt).ref
    vals = json.dumps({k: v for k, v in case.values.items() if not k.startswith("_")}, sort_keys=True, default=str)
    return f"{model}|{ref}|{case.id}|{hashlib.sha1(vals.encode()).hexdigest()[:12]}"


def ask(job: str, model: str, case: Case, *, router, store, cache: dict, fresh: bool) -> dict:
    """The model's answer to one case: saved, else asked now (logged in llm_calls). A failure is not saved."""
    from ..ai.jobs import run_job
    from ..ai.providers import ModelError

    k = answer_key(job, model, case)
    if not fresh and k in cache:
        return dict(cache[k], cached=True)
    try:
        with _RENDER:  # pdfium is not thread-safe: a page image rendered in two threads at once crashes the process
            content = case.content() if case.content else None
        res = run_job(job, case.values, router=router, store=store, project=f"eval:{job}", model=model,
                      user_content=content)
        a = {"output": res.output, "cost_usd": res.cost_usd, "latency_s": res.latency_s,
             "calls": [x["call"] for x in res.attempts if x.get("call")]}
    except ModelError as e:
        return {"output": None, "error": str(e)[:400], "cost_usd": 0.0, "latency_s": 0.0, "calls": []}
    with _LOCK:
        cache[k] = a
    return a


def ask_all(spec: Spec, model: str, cases: list[Case], *, router, store, cache: dict, fresh: bool, log=print
            ) -> list[dict]:
    from concurrent.futures import ThreadPoolExecutor

    local = threading.local()

    def one(c: Case) -> dict:
        st = store
        if store is not None and store.path != ":memory:":
            if not hasattr(local, "store"):
                from ..db.store import Store
                local.store = Store(store.path)
            st = local.store
        return ask(spec.job, model, c, router=router, store=st, cache=cache, fresh=fresh)

    if not cases:
        return []
    first = one(cases[0])
    if first.get("error") and ("not enabled" in first["error"].lower() or "unavailable" in first["error"].lower()):
        log(f"   {model}: {first['error'][:160]}")
    workers = 1 if store is not None and store.path == ":memory:" else spec.workers
    with ThreadPoolExecutor(max_workers=workers) as pool:
        rest = list(pool.map(one, cases[1:]))
    _save_cache(spec.job, cache)
    return [first, *rest]


# scoring ------------------------------------------------------------------------------------------------------------

def _pct(n: float, d: float) -> float | None:
    return round(100 * n / d, 1) if d else None


def _row(label: str, model: str | None, kind: str, items: list[dict], answers: list[dict], cases: list[Case],
         spec: Spec) -> dict:
    n, right = len(items), sum(bool(i["ok"]) for i in items)
    per_case: dict[str, list[bool]] = {}
    for i in items:
        per_case.setdefault(i["case"], []).append(bool(i["ok"]))
    cost = sum(a.get("cost_usd", 0.0) for a in answers)
    lat = [a["latency_s"] for a in answers if a.get("latency_s")]
    row = {"label": label, "model": model, "kind": kind, "machine_pct": _pct(right, n), "right": right, "n": n,
           "cases": len(cases), "cases_all_right": sum(all(v) for v in per_case.values()),
           "failed": sum(1 for a in answers if a.get("error")),
           "errors": sorted({a["error"][:160] for a in answers if a.get("error")})[:3],
           "cost_usd": round(cost, 4), "usd_per_case": round(cost / len(cases), 5) if cases and answers else None,
           "latency_s_per_case": round(sum(lat) / len(lat), 2) if lat else None,
           "by_set": {s: _pct(sum(bool(i["ok"]) for i in items if i["set"] == s),
                              sum(1 for i in items if i["set"] == s))
                      for s in sorted({c.set for c in cases})},
           "wrong": [{"case": i["case"], "what": i["what"], "got": i.get("got"), "want": i.get("want")}
                     for i in items if not i["ok"]][:25]}
    if spec.extra:
        row.update(spec.extra(items, cases))
    return row


def _items(spec: Spec, case: Case, out: Any) -> list[dict]:
    got = spec.score(out, case)
    return [dict(i, case=case.id, set=case.set, group=f"{case.set}:{i.get('group') or case.group or case.id}")
            for i in got]


def _calibrate(spec: Spec, rows: list[dict], items_by_model: dict[str, list[dict]], fit: bool) -> dict | None:
    """Held-out calibration per model on the items with a confidence; `fit` stores the curve fitted on all."""
    from .eval import auto_accept

    pool = []
    for m, items in items_by_model.items():
        pool += [{"raw": float(i["conf"]), "ok": bool(i["ok"]), "keys": list(cal.model_keys(m, None)),
                  "group": i["group"], "model": m} for i in items if i.get("conf") is not None]
    if not pool:
        return None
    held = cal.cross_validate(spec.job, pool, k=5)
    thr = auto_accept()
    for r in rows:
        if r["kind"] != "model":
            continue
        idx = [n for n, i in enumerate(pool) if i["model"] == r["model"]]
        if not idx:
            continue
        conf, ok = [held[n] for n in idx], [pool[n]["ok"] for n in idx]
        raw = [pool[n]["raw"] for n in idx]
        top = [n for n, c in zip(idx, conf) if c >= thr]
        r["calibration"] = {"raw": cal.band_table(raw, ok), "calibrated": cal.band_table(conf, ok),
                            "worst_gap": cal.worst_gap(cal.band_table(conf, ok), min_n=10)}
        r["auto"] = {"threshold": thr, "n": len(top), "share_pct": _pct(len(top), len(idx)),
                     "wrong": sum(not pool[n]["ok"] for n in top),
                     "right_pct": _pct(sum(pool[n]["ok"] for n in top), len(top))}
    meta = None
    if fit:
        c = cal.fit(spec.job, pool)
        p = cal.save(c, {"sets": sorted({i["group"].split(":")[0] for i in pool}), "n": len(pool), "k_folds": 5,
                         "min_n": cal.MIN_N, "strata": sorted(c.curves),
                         "source": f"scripts/eval.py {spec.job} --fit (scoring/model_jobs.py)"})
        meta = {"path": str(p.relative_to(ROOT)), "version": c.version}
    return {"items": len(pool), "fitted": meta}


def run(spec: Spec, models: list[str] | None = None, *, fresh: bool = False, fit: bool = False, store=None,
        router=None, log=print) -> dict:
    """Score every model (and the rules, where there are rules) on the job's cases; returns the report."""
    from ..ai.calls import Router

    cases = spec.cases()
    if any(c.set in HELD_OUT for c in cases):
        raise ValueError("the held-out set (liberty_boe) is never scored here")
    models = list(models or MODELS)
    router = router or Router()
    cache = _load_cache(spec.job)
    rows, items_by_model = [], {}
    t0 = time.time()
    if spec.rules:
        r_items = [i for c in cases for i in _items(spec, c, spec.rules(c))]
        rows.append(_row(spec.rules_label, "rules alone", "rules", r_items, [], cases, spec))
    for m in models:
        log(f"  {spec.job}: {m} on {len(cases)} cases")
        answers = ask_all(spec, m, cases, router=router, store=store, cache=cache, fresh=fresh, log=log)
        items = [i for c, a in zip(cases, answers) for i in _items(spec, c, a.get("output"))]
        items_by_model[m] = items
        rows.append(_row(m, m, "model", items, answers, cases, spec))
    calib = _calibrate(spec, rows, items_by_model, fit)
    model_rows = [r for r in rows if r["kind"] == "model" and r["failed"] < r["cases"]]
    best = max(model_rows, key=lambda r: (r["machine_pct"] or 0, -(r["usd_per_case"] or 0)), default=None)
    report = {"shape": SHAPE, "job": spec.job, "title": spec.title, "metric": spec.metric,
              "date": date.today().isoformat(), "sets": sorted({c.set for c in cases}), "cases": len(cases),
              "items": sum(len(spec.score(None, c)) for c in cases),
              "key": str((FIXTURES / f"{spec.job}.json").relative_to(ROOT)), "caveat": spec.caveat,
              "person": spec.person, "rows": rows, "best": best["model"] if best else None,
              "calibration": calib, "seconds": round(time.time() - t0, 1)}
    report["why"] = spec.why_below(report) if spec.why_below and best and (best["machine_pct"] or 0) < FLOOR else []
    report["closes"] = list(spec.closes) if best and (best["machine_pct"] or 0) < FLOOR else []
    return report


def write(report: dict, reports: Path = REPORTS) -> Path:
    reports.mkdir(parents=True, exist_ok=True)
    p = reports / f"{report['job']}.json"
    p.write_text(json.dumps(report, indent=1, default=str) + "\n")
    return p


def print_report(r: dict, out=print) -> None:
    out(f"\n=== {r['job']} · {r['title']} · {r['cases']} cases, {r['items']} key items · {', '.join(r['sets'])}")
    out(f"  metric: {r['metric']}")
    out(f"  {'row':16} {'machine':>8} {'cases ok':>9} {'failed':>7} {'$/case':>9} {'s/case':>7}   auto-accepted")
    for x in r["rows"]:
        a = x.get("auto")
        auto = f"{a['n']} ({a['share_pct']}%) at {a['right_pct']}% right" if a and a["n"] else ("none" if a else "-")
        usd = "-" if x["usd_per_case"] is None else f"{x['usd_per_case']:.4f}"
        lat = "-" if x["latency_s_per_case"] is None else f"{x['latency_s_per_case']}"
        out(f"  {x['label']:16} {str(x['machine_pct']) + '%':>8} {x['cases_all_right']:>4}/{x['cases']:<4} "
            f"{x['failed']:>7} {usd:>9} {lat:>7}   {auto}")
    out(f"  best: {r['best']}" + (f" · {r['person']}" if r.get("person") else ""))
    for w in r.get("why", []):
        out(f"  why     {w}")
    for c in r.get("closes", []):
        out(f"  closes  {c}")


# the accuracy page --------------------------------------------------------------------------------------------------

def accuracy_entries(reports: Path, entry) -> list[dict]:
    """One accuracy-page entry per model-job report (scoring/accuracy.py calls this with its `_entry`)."""
    out = []
    for p in sorted(reports.glob("*.json")):
        try:
            r = json.loads(p.read_text())
        except json.JSONDecodeError:
            continue
        if not isinstance(r, dict) or r.get("shape") != SHAPE:
            continue
        rows = [x for x in r["rows"] if x["kind"] == "model" and x["failed"] < x["cases"]]
        best = next((x for x in rows if x["model"] == r.get("best")), None)
        if not best:
            continue
        rules = next((x["machine_pct"] for x in r["rows"] if x["kind"] == "rules"), None)
        if r.get("person"):
            auto = {"n": 0, "right_pct": None, "note": r["person"]}
        else:
            a = best.get("auto") or {}
            auto = {"threshold": a.get("threshold"), "n": a.get("n", 0), "share_pct": a.get("share_pct"),
                    "right_pct": a.get("right_pct"), "wrong": a.get("wrong")}
        rows_all = {x["model"]: {"machine_pct": x["machine_pct"],
                                 "auto_n": (x.get("auto") or {}).get("n", 0) if not r.get("person") else 0,
                                 "auto_right_pct": None if r.get("person") else (x.get("auto") or {}).get("right_pct")}
                    for x in r["rows"] if x["kind"] == "model" and x["failed"] < x["cases"]}
        if rules is not None:
            rows_all["rules alone"] = {"machine_pct": rules, "auto_n": 0, "auto_right_pct": None}
        out.append(entry(r["job"], r["title"], r["metric"], r["sets"], best["machine_pct"], auto, best=best["label"],
                         models=sorted(rows_all.keys() - {"rules alone"}), rules=rules, why=r.get("why"),
                         closes=r.get("closes"),
                         extra={"rows": rows_all, "caveat": r.get("caveat"), "cases": r["cases"], "items": r["items"],
                                "key": r.get("key"), "cost_per_case_usd": best["usd_per_case"]}))
    return out
