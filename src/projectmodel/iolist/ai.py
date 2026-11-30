"""The model's part of the estimate (job `point_schedule`, prompt ai/prompts/point_schedule.md): what the rules leave.

Units are asked about by type: units of one family with the same rule rows and the same sequence sections share one
question (the 19 VAVs with a heater are one question). The model gets the rule rows (R1, R2...), the schedule row of
the first unit, the unit's sequence, the design drawings' text and the sequence sheet, and a short candidate list of
classes (the family's template slots and the classes the point_schedule.yaml family lists). It answers with counts
for rows the documents number ("(9) STATUS") and points no row covers, each with its reason.

Candidates in, classes out: `check` refuses an answer naming a row or class outside the lists; the job then
escalates to the next model. Model rows are proposals: their confidence is capped at AI_CAP, below auto-accept.

Answers are kept in `cache` by the question's hash, so the same documents are never asked twice (the plan document
saves it). With PM_AI=off or no credentials nothing is asked and the estimate is the rules' alone. Every call is
logged in llm_calls (ai/calls.py) with the project id `iolist:<project>`.
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any

from .estimate import make_row, unit_sections
from .inputs import Inputs, Unit
from .kb import IO_TYPES, KB, default_kb

ROOT = Path(__file__).resolve().parents[3]
DB = ROOT / "data/kg.sqlite"
JOB = "point_schedule"
AI_CAP = 0.85
SINGLE_CAP = 0.5          # what one model alone asks for, when two vote: a suggestion
VOTE = ("opus", "argon")  # two families (Opus is our only Claude model; Argon is Gemini), as the Q1 vote
MAX_DOC_CHARS = 40000
MAX_COUNT = 64

SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["counts", "add"],
    "properties": {
        "counts": {"type": "array", "items": {
            "type": "object", "additionalProperties": False, "required": ["row", "count", "why", "confidence"],
            "properties": {"row": {"type": "string", "description": "A row id (R1, R2...)."},
                           "count": {"type": "integer", "description": "How many of this point each unit needs."},
                           "why": {"type": "string"}, "confidence": {"type": "number"}}}},
        "add": {"type": "array", "items": {
            "type": "object", "additionalProperties": False,
            "required": ["class", "io", "count", "label", "why", "confidence"],
            "properties": {"class": {"type": "string", "description": "One of the candidates."},
                           "io": {"type": "string", "enum": list(IO_TYPES)},
                           "count": {"type": "integer"},
                           "label": {"type": "string", "description": "What it measures or commands, in words."},
                           "why": {"type": "string"}, "confidence": {"type": "number"}}}},
    },
}


def check(out: Any, values: dict) -> str | None:
    rows, cands = set(values["row_ids"]), set(values["candidate_list"])
    for c in out["counts"]:
        if c["row"] not in rows:
            return f"row {c['row']!r} is not one of the rows"
        if not 1 <= c["count"] <= MAX_COUNT:
            return f"count {c['count']} is out of range"
        if not 0 <= c["confidence"] <= 1:
            return "confidence must be between 0 and 1"
    for a in out["add"]:
        if a["class"] not in cands:
            return f"class {a['class']!r} is not one of the candidates"
        if not 1 <= a["count"] <= MAX_COUNT:
            return f"count {a['count']} is out of range"
        if not 0 <= a["confidence"] <= 1:
            return "confidence must be between 0 and 1"
    return None


def _signature(rows: list[dict], sections: list[dict]) -> tuple:
    return (tuple(sorted(r["key"] for r in rows)), tuple((s["sequence"], s["letter"]) for s in sections))


def groups(inp: Inputs, rows: list[dict], kb: KB) -> list[dict]:
    """Unit types to ask about: family + the same rule rows + the same sequence sections."""
    by_unit: dict[str, list[dict]] = {}
    for r in rows:
        by_unit.setdefault(r["unit"], []).append(r)
    out: dict[tuple, dict] = {}
    for u in inp.units:
        if kb.family(u.family) is None:
            continue
        rs = by_unit.get(u.tag, [])
        secs = unit_sections(inp, u)
        if not rs and not secs:
            continue      # nothing says this unit is on the BAS
        if not rs and any(re.search(kb.family(u.family).off_bas or "^$", s["text"], re.I) for s in secs):
            continue      # its sequence says local controls
        k = (u.family, *_signature(rs, secs))
        g = out.setdefault(k, {"family": u.family, "units": [], "rows": rs, "sections": secs})
        g["units"].append(u)
    return list(out.values())


def _variant(g: dict) -> str:
    u = g["units"][0]
    bits = [f"{u.family} ({u.brick_class})"]
    for a in ("heat_kw", "fan_type", "vfd"):
        if u.attrs.get(a):
            bits.append(f"{a}={u.attrs[a]}")
    return ", ".join(bits)


def related(g: dict, inp: Inputs, rows: list[dict]) -> str:
    """The units this type works with (a plant and its chillers and pumps), with their rule rows, so the model does
    not count a point twice."""
    tags = {u.tag for u in g["units"]}
    rel = []
    for u in inp.units:
        if u.tag in tags:
            continue
        if u.parts and tags & set(u.parts) or any(u.tag in x.parts for x in g["units"]) or \
                any(u.tag in p.parts and x.tag in p.parts for p in inp.units for x in g["units"]):
            rel.append(u)
    seen, out = set(), []
    for u in rel:
        sig = (u.family, tuple(sorted(r["brick_class"] for r in rows if r["unit"] == u.tag)))
        if sig in seen:
            continue
        seen.add(sig)
        rs = [r for r in rows if r["unit"] == u.tag]
        out.append(f"{u.tag} ({u.family}): " + "; ".join(f"{r['label']} [{r['brick_class']}, {r['io']}]" for r in rs))
    return "\n".join(out) or "(none)"


def values_for(g: dict, inp: Inputs, kb: KB, rows: list[dict] | None = None) -> dict:
    fam = kb.family(g["family"])
    rows = g["rows"]
    ids = [f"R{i}" for i in range(1, len(rows) + 1)]
    cands = list(dict.fromkeys(fam.candidates))
    docs = "\n\n".join(f"[{p.sheet or p.file} page {p.page + 1}]\n{p.text}" for p in inp.pages)[:MAX_DOC_CHARS]
    seq_sheet = "\n\n".join(f"[{p.sheet or p.file} page {p.page + 1}]\n{p.text}" for p in inp.seq_pages)[:MAX_DOC_CHARS]
    u = g["units"][0]
    tags = [x.tag for x in g["units"]]
    return {
        "unit_type": _variant(g),
        "units": ", ".join(tags[:12]) + (f" and {len(tags) - 12} more" if len(tags) > 12 else "") + f" ({len(tags)})",
        "schedule": json.dumps(u.attrs, ensure_ascii=False) if u.attrs else "(not in any schedule)",
        "sequence": "\n".join(f"§{s['letter']} {s['title']}: {s['text']}" for s in g["sections"]) or "(none)",
        "rows": "\n".join(f"{i} | {r['brick_class']} | {r['io']} | {r['label']} | {r['source']}: "
                          f"{(r['evidence'][0]['text'] if r['evidence'] else '')[:120]}"
                          for i, r in zip(ids, rows)) or "(none)",
        "related": related(g, inp, rows or []),
        "candidates": "\n".join(cands),
        "documents": docs or "(none)",
        "sequence_sheet": seq_sheet or "(none)",
        "row_ids": ids,
        "candidate_list": cands,
    }


def _key(values: dict, prompt_ref: str) -> str:
    v = {k: values[k] for k in sorted(values) if k not in ("row_ids", "candidate_list")}
    return hashlib.sha256(json.dumps([prompt_ref, v], sort_keys=True).encode()).hexdigest()[:16]


def combine(answers: dict[str, dict], asked: list[str] | None = None) -> list[dict]:
    """Two models' answers as one list of items, each with how many instances both models agree on (`agreed`) and
    the most either asked for (`most`). With no vote (one model asked), agreed is that model's count. A model that
    was asked and gave no answer agrees with nothing: what the other asks for is a suggestion."""
    asked = asked or list(answers)
    vote = len(asked) > 1
    items: dict[tuple, dict] = {}
    for model, out in answers.items():
        for c in out.get("counts") or []:
            it = items.setdefault(("count", c["row"]), {"kind": "count", "row": c["row"], "n": {}, "why": {},
                                                         "conf": {}})
            it["n"][model], it["why"][model], it["conf"][model] = int(c["count"]), c["why"], float(c["confidence"])
        for a in out.get("add") or []:
            it = items.setdefault(("add", a["class"]), {"kind": "add", "class": a["class"], "io": a["io"],
                                                         "label": a["label"], "n": {}, "why": {}, "conf": {}})
            it["n"][model] = it["n"].get(model, 0) + int(a["count"])
            it["why"][model], it["conf"][model] = a["why"], float(a["confidence"])
    out = []
    for it in items.values():
        floor = 1 if it["kind"] == "count" else 0          # a row no model counted stays one
        ns = [it["n"].get(m, floor if m in answers else 0) for m in asked]
        it["agreed"], it["most"] = (min(ns), max(ns)) if vote else (max(ns), max(ns))
        it["models"] = sorted(it["n"])
        it["confidence"] = sum(it["conf"].values()) / len(it["conf"])
        it["reason"] = " / ".join(f"{m}: {w}" for m, w in it["why"].items())
        out.append(it)
    return out


def apply(items: list[dict], g: dict, vote: bool) -> list[dict]:
    """The combined answer as rows for every unit of the type. Instances both models agree on are proposals (capped
    at AI_CAP); the ones only one model asked for are suggestions (status `suggested`, at most SINGLE_CAP): a person
    adds them with one click, and they are not in the schedule until then."""
    added: list[dict] = []
    ids = {f"R{i}": r for i, r in enumerate(g["rows"], 1)}
    have = {r["brick_class"] for r in g["rows"]}
    for u in g["units"]:
        for j, it in enumerate(items, 1):
            agreed_conf = min(AI_CAP, it["confidence"] + (0.05 if vote else 0))
            models = "+".join(it["models"])
            if it["kind"] == "count":
                base = ids[it["row"]]
                rng, kw = range(2, it["most"] + 1), dict(key=base["key"], name=base["name"], brick_class=base["brick_class"],
                                                          io=base["io"], units=base["units"])
                label = lambda n: f"{base['label']} {n}"  # noqa: E731
                first_ev = base["evidence"][:1]
            else:
                key = "m-" + re.sub(r"[^a-z0-9]+", "-", it["class"].lower()).strip("-")
                rng, kw = range(1, it["most"] + 1), dict(key=key, name=_short(it["label"]), brick_class=it["class"],
                                                          io=it["io"])
                label = lambda n: it["label"] + (f" {n}" if n > 1 else "")  # noqa: E731
                first_ev = []
            dup = it["kind"] == "add" and it["class"] in have   # the prompt says: raise that row's count instead
            for n in rng:
                single = dup or (vote and n > it["agreed"])
                ev = [{"source": "model", "ref": f"{JOB} ({models})", "text": it["reason"]}, *first_ev]
                row = make_row(u, **kw, label=label(n), source="model", evidence=ev, method="llm", n=n,
                               confidence=min(SINGLE_CAP, it["confidence"]) if single else agreed_conf,
                               reason=it["reason"], model=models)
                row["vote"] = ("a rule row already has this class" if dup else "one model" if single
                               else "both models" if vote else "one model, no vote")
                if single:
                    row["status"] = "suggested"
                added.append(row)
    return added


def _short(label: str) -> str:
    words = re.findall(r"[A-Za-z]+", label)
    return "-".join(w[:3].upper() for w in words[:3]) or "PT"


def vote_models() -> list[str | None]:
    """The models that answer each question: Opus and Argon on their own (PM_AI_VOTE=off: the job's own chain)."""
    import os
    if os.environ.get("PM_AI_VOTE", "").lower() in ("off", "0", "false"):
        return [None]
    return list(VOTE)


def fill(*, project: str, cache: dict, router=None, store=None, kb: KB | None = None,
         log=lambda m: None, models: list[str | None] | None = None):
    """The `ai` callable for estimate(): asks each unit type's question of each model (answers from `cache` first)
    and returns the rows it adds. `summary` (on the returned function) counts questions, calls, cost and seconds."""
    from ..ai.calls import default_router
    from ..ai.jobs import run_job
    from ..ai.prompts import load_prompt
    from ..ai.providers import ModelError, ModelUnavailable
    kb = kb or default_kb()
    models = models or vote_models()
    summary = {"questions": 0, "cached": 0, "calls": 0, "cost_usd": 0.0, "seconds": 0.0, "errors": [], "off": "",
               "models": {}, "vote": len(models) > 1}

    import threading
    local = threading.local()

    def _thread_store():
        """SQLite connections stay in their thread: each worker logs its calls through its own."""
        if threading.current_thread() is threading.main_thread() and store is not None:
            return store
        if not hasattr(local, "store"):
            from ..db.store import Store
            local.store = Store(store.path if store is not None else DB)
        return local.store

    def ask(values: dict, ref: str, model: str | None, rtr) -> dict | None:
        k = _key(values, ref + (f":{model}" if model else ""))
        hit = cache.get(k)
        if hit is not None:
            summary["cached"] += 1
            return hit
        if not rtr.ready:
            summary["off"] = rtr.why_not_ready()
            return None
        try:
            res = run_job(JOB, values, router=rtr, store=_thread_store(), project=f"iolist:{project}", model=model)
        except ModelUnavailable as e:
            summary["off"] = str(e)
            return None
        except ModelError as e:
            summary["errors"].append(f"{values['unit_type']} ({model or 'default'}): {e}")
            log(f"Model: {values['unit_type']}: {e}")
            return None
        hit = {"output": res.output, "model": res.model, "cost_usd": res.cost_usd, "latency_s": res.latency_s,
               "unit_type": values["unit_type"]}
        cache[k] = hit
        summary["calls"] += len(res.attempts)
        summary["cost_usd"] += res.cost_usd
        summary["seconds"] += res.latency_s
        return hit

    def run(inp: Inputs, rows: list[dict], notes: dict) -> list[dict]:
        from concurrent.futures import ThreadPoolExecutor
        ref = load_prompt(JOB).ref
        rtr = router or default_router()
        gs = groups(inp, rows, kb)
        summary["questions"] = len(gs)
        jobs = [(g, values_for(g, inp, kb, rows), m) for g in gs for m in models]
        with ThreadPoolExecutor(max_workers=6) as ex:
            hits = list(ex.map(lambda j: ask(j[1], ref, j[2], rtr), jobs))
        out_rows: list[dict] = []
        for g in gs:
            answers = {}
            for (gg, _, m), hit in zip(jobs, hits):
                if gg is g and hit is not None:
                    answers[hit["model"] if m is None else m] = hit["output"]
                    summary["models"][hit["model"]] = summary["models"].get(hit["model"], 0) + 1
            if answers:
                asked = [m or next(iter(answers)) for m in models]
                out_rows += apply(combine(answers, asked), g, vote=len(models) > 1)
        return out_rows

    run.summary = summary
    return run
