"""Score the sketch reader against the keys of the sketch set (plan-delivery D10 done-when).

    uv run python scripts/eval.py sketch_read                      # Opus 5.5 and both Gemini models, saved answers
    uv run python scripts/eval.py sketch_read --models opus --fresh # ask again (Vertex AI), every call logged

For each model, on every sketch in tests/fixtures/sketches/:
    units   recall and precision: a unit counts when its tag is in the key and its class is the key's class
    links   recall and precision: (from, relation, to) as in the key, direction included
    regions share of the right units whose region overlaps the key's (the click-through lands on it)
    works   the sketches that do not form a working system are caught (the same problem on the same unit), and
            the working ones raise no false alarm; with "interpret", the fix makes it a working system
Rows: the model with the rules (what the app runs) and the model alone (its own classes and relations), so the
rules' share is visible. The default model is the best row: the highest of the lowest of the four rates, then cost.

Model answers are kept in data/eval/sketch_read/ (git-ignored) by image hash and prompt version, so a re-score does not
pay twice; the report goes to reports/eval/sketch_read.json.
"""
from __future__ import annotations

import hashlib
import json
import time
from datetime import date
from pathlib import Path

from . import checks
from .fixtures import OUT as SET_DIR, load_keys
from .read import _region, ask, topology
from .rules import normal

ROOT = Path(__file__).resolve().parents[3]
CACHE = ROOT / "data/eval/sketch_read"
REPORT = ROOT / "reports/eval/sketch_read.json"
MODELS = ("opus", "argon", "hydrogen")
FLOOR = 85.0


def _pct(n, d):
    return round(100 * n / d, 1) if d else None


def _iou(a, b) -> float:
    if not a or not b:
        return 0.0
    ix = max(0.0, min(a[2], b[2]) - max(a[0], b[0]))
    iy = max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
    inter = ix * iy
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / union if union > 0 else 0.0


def _hit(found, key) -> bool:
    """The found region lands on the key's: they overlap by a third, or the found centre is inside the key's box."""
    if not found or not key:
        return False
    cx, cy = (found[0] + found[2]) / 2, (found[1] + found[3]) / 2
    return _iou(found, key) >= 0.33 or (key[0] <= cx <= key[2] and key[1] <= cy <= key[3])


def raw_topology(answer: dict, km) -> dict:
    """The model alone: its tags (one spelling), its classes and its relations, no rules."""
    tag = {u["ref"]: normal(u.get("tag") or "") for u in answer.get("units") or []}
    units = {}
    for u in answer.get("units") or []:
        if tag[u["ref"]]:
            units.setdefault(tag[u["ref"]], {"tag": tag[u["ref"]], "class": u.get("class"),
                                             "region": _region(u.get("box"))})
    links = [{"src": tag.get(ln["src"]), "rel": ln["rel"], "dst": tag.get(ln["dst"])} for ln in answer.get("links") or []
             if tag.get(ln["src"]) and tag.get(ln["dst"])]
    return {"units": list(units.values()), "links": links, "problems": []}


def score_one(topo: dict, key: dict, km=None) -> dict:
    kunits = {normal(u["tag"]): u for u in key["units"]}
    klinks = {(normal(x["src"]), x["rel"], normal(x["dst"])) for x in key["links"]}
    funits = {u["tag"]: u for u in topo["units"]}
    flinks = {(x["src"], x["rel"], x["dst"]) for x in topo["links"]}
    right = [t for t, u in funits.items() if t in kunits and u["class"] == kunits[t]["class"]]
    tag_found = [t for t in funits if t in kunits]
    regions = [t for t in right if _hit(funits[t].get("region"), kunits[t].get("region"))]
    out = {"name": key["name"], "style": key["style"], "kind": key["kind"],
           "units": {"key": len(kunits), "found": len(funits), "right": len(right), "tags_found": len(tag_found),
                     "missed": sorted(set(kunits) - set(right)), "extra": sorted(set(funits) - set(kunits)),
                     "wrong_class": {t: [funits[t]["class"], kunits[t]["class"]] for t in tag_found
                                     if funits[t]["class"] != kunits[t]["class"]}},
           "links": {"key": len(klinks), "found": len(flinks), "right": len(flinks & klinks),
                     "missed": sorted(" ".join(x) for x in klinks - flinks),
                     "extra": sorted(" ".join(x) for x in flinks - klinks)},
           "regions": {"right_units": len(right), "landed": len(regions)}}
    want = {(p["kind"], tuple(normal(t) for t in p["units"])) for p in key.get("problems") or []}
    got = {(p["kind"], tuple(p["units"])) for p in topo.get("problems") or []}
    out["works"] = {"key_works": key["works"], "expected": sorted(map(list, want)), "raised": sorted(map(list, got)),
                    "caught": bool(want) and want <= got, "false_alarms": sorted(map(list, got - want))}
    if km is not None and topo.get("problems"):  # interpret: add every fix, then check again
        fixed = {**topo, "units": topo["units"] + [{**u, "region": None, "attrs": {}} for p in topo["problems"]
                                                   for u in p["fix"]["units"]],
                 "links": topo["links"] + [x for p in topo["problems"] for x in p["fix"]["links"]]}
        out["works"]["left_after_interpret"] = [p["kind"] for p in checks.problems(fixed, km)]
    return out


def _answer(key: dict, model: str, km, *, fresh: bool, router, store, log) -> dict | None:
    from ..ai.prompts import load_prompt
    data = Path(key["path"]).read_bytes()
    sha = hashlib.sha256(data).hexdigest()[:16]
    ref = load_prompt("sketch_read").ref.replace("@", "_v")
    path = CACHE / model / f"{key['name']}.{sha}.{ref}.json"
    if path.exists() and not fresh:
        return json.loads(path.read_text())
    from ..ai import ModelError, ModelUnavailable
    t0 = time.perf_counter()
    try:
        a = ask(data, km, router=router, store=store, project="eval/sketch_read", model=model)
    except ModelUnavailable as e:
        log(f"  {model}: no model ({e})")
        return None
    except ModelError as e:
        log(f"  {model} {key['name']}: failed: {str(e)[:200]}")
        a = {"answer": None, "error": str(e)[:500], "model": model, "cost_usd": 0, "latency_s": 0}
    a["wall_s"] = round(time.perf_counter() - t0, 2)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(a, indent=1, default=str))
    log(f"  {model:9} {key['name']:26} ${a.get('cost_usd', 0):.4f} {a.get('latency_s', 0):5.1f}s")
    return a


def _totals(scores: list[dict]) -> dict:
    s = lambda part, k: sum(x[part][k] for x in scores)  # noqa: E731
    broken = [x for x in scores if not x["works"]["key_works"]]
    ok = [x for x in scores if x["works"]["key_works"]]
    t = {"unit_recall_pct": _pct(s("units", "right"), s("units", "key")),
         "unit_precision_pct": _pct(s("units", "right"), s("units", "found")),
         "link_recall_pct": _pct(s("links", "right"), s("links", "key")),
         "link_precision_pct": _pct(s("links", "right"), s("links", "found")),
         "region_pct": _pct(s("regions", "landed"), s("regions", "right_units")),
         "units": {"key": s("units", "key"), "found": s("units", "found"), "right": s("units", "right")},
         "links": {"key": s("links", "key"), "found": s("links", "found"), "right": s("links", "right")},
         "not_working_caught": f"{sum(x['works']['caught'] for x in broken)}/{len(broken)}",
         "not_working_caught_pct": _pct(sum(x["works"]["caught"] for x in broken), len(broken)),
         "false_alarms": f"{sum(bool(x['works']['false_alarms']) for x in ok)}/{len(ok)}",
         "fixed_by_interpret": f"{sum(x['works'].get('left_after_interpret') == [] for x in broken)}/{len(broken)}"}
    rates = [t[k] for k in ("unit_recall_pct", "unit_precision_pct", "link_recall_pct", "link_precision_pct")]
    t["lowest_pct"] = min((r for r in rates if r is not None), default=None)
    return t


def run(models: list[str] | None = None, *, fresh: bool = False, router=None, store=None, log=print,
        only: list[str] | None = None) -> dict:
    from ..knowledge_model import load_knowledge_model
    km = load_knowledge_model()
    keys = [k for k in load_keys(SET_DIR) if not only or k["name"] in only]
    rows, skipped = [], []
    for m in models or MODELS:
        answers = {k["name"]: _answer(k, m, km, fresh=fresh, router=router, store=store, log=log) for k in keys}
        if all(a is None for a in answers.values()):
            skipped.append({"model": m, "why": "no model calls on this machine"})
            continue
        for mode in ("rules", "model_alone"):
            scores = []
            for k in keys:
                a = answers[k["name"]]
                if not a or not a.get("answer"):
                    topo = {"units": [], "links": [], "problems": []}
                else:
                    topo = topology(a["answer"], km) if mode == "rules" else raw_topology(a["answer"], km)
                scores.append(score_one(topo, k, km if mode == "rules" else None))
            cost = sum((answers[k["name"]] or {}).get("cost_usd", 0) for k in keys)
            lat = [(answers[k["name"]] or {}).get("latency_s", 0) for k in keys]
            rows.append({"model": m, "mode": mode, "label": f"{m} + rules" if mode == "rules" else f"{m} alone",
                         **_totals(scores), "cost_usd": round(cost, 4),
                         "cost_per_sketch_usd": round(cost / max(1, len(keys)), 4),
                         "latency_s_mean": round(sum(lat) / max(1, len(lat)), 1),
                         "failed": [k["name"] for k in keys if not (answers[k["name"]] or {}).get("answer")],
                         "sketches": scores})
    ranked = sorted([r for r in rows if r["mode"] == "rules"],
                    # Ties go to where on the image it was read, then speed: cost is not a limit for the app's AI
                    # (it is billed to the GCP project), and a person waits for each reading.
                    key=lambda r: (-(r["lowest_pct"] or 0), -(r["not_working_caught_pct"] or 0),
                                   -(r["region_pct"] or 0), r["latency_s_mean"], r["cost_usd"]))
    best = ranked[0] if ranked else None
    by_style = {}
    if best:
        for st in sorted({x["style"] for x in best["sketches"]}):
            by_style[st] = _totals([x for x in best["sketches"] if x["style"] == st])
    return {"job": "sketch_read", "date": date.today().isoformat(), "set": str(SET_DIR.relative_to(ROOT)),
            "sketches": len(keys), "not_working": sum(not k["works"] for k in keys), "floor_pct": FLOOR,
            "best": best["label"] if best else None, "best_model": best["model"] if best else None,
            "best_by_style": by_style,
            "rows": [{k: v for k, v in r.items() if k != "sketches"} for r in rows],
            "detail": {r["label"]: r["sketches"] for r in rows}, "skipped": skipped}


def print_report(r: dict, out=print) -> None:
    out(f"\n=== sketch_read · {r['sketches']} sketches ({r['not_working']} not working) · {r['set']}")
    out(f"  {'':18} {'units R':>8} {'units P':>8} {'links R':>8} {'links P':>8} {'region':>7} {'caught':>7} "
        f"{'false':>6} {'fixed':>6} {'$/sketch':>9} {'s':>5}")
    for x in r["rows"]:
        f = lambda v: "-" if v is None else f"{v}%"  # noqa: E731
        out(f"  {x['label']:18} {f(x['unit_recall_pct']):>8} {f(x['unit_precision_pct']):>8} "
            f"{f(x['link_recall_pct']):>8} {f(x['link_precision_pct']):>8} {f(x['region_pct']):>7} "
            f"{x['not_working_caught']:>7} {x['false_alarms']:>6} {x['fixed_by_interpret']:>6} "
            f"{x['cost_per_sketch_usd']:>9} {x['latency_s_mean']:>5}")
    for s in r["skipped"]:
        out(f"  skipped {s['model']}: {s['why']}")
    if r["best"]:
        out(f"  best: {r['best']}")
        for x in r["detail"][r["best"]]:
            u, ln = x["units"], x["links"]
            bad = [*(f"missed {m}" for m in u["missed"]), *(f"extra {m}" for m in u["extra"]),
                   *(f"link missed {m}" for m in ln["missed"]), *(f"link extra {m}" for m in ln["extra"]),
                   *(f"alarm {a}" for a in x["works"]["false_alarms"]),
                   *(["not caught"] if not x["works"]["key_works"] and not x["works"]["caught"] else [])]
            if bad:
                out(f"    {x['name']:26} " + "; ".join(bad))


def write(r: dict, path: Path = REPORT) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(r, indent=1, default=str) + "\n")
    return path
