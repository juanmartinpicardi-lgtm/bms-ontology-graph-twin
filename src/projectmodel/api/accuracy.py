"""The accuracy page (Q1, docs/accuracy.md): per AI job, what the machine gets right on its own against the 85% floor,
the auto-accept band, the model and what it costs. Read as is from reports/eval/accuracy.json, which
`scripts/eval.py accuracy` writes (scoring/accuracy.py); this route never runs or rewrites it. Nothing here writes.

    GET  /api/accuracy        {date, floor_pct, auto_target_pct, summary, jobs: [...], cost, file}

Each job carries what the report says (machine_pct, auto, best, why, closes, caveat) plus, worked out here:
    model          the model (or vote) in the best configuration; null when the rules alone scored best
    model_today    the model the app runs this job with today (the report's `opus.default_today`)
    cost_usd       the report's cost of that model on this job (cost_per_building.per_job), and cost_unit
    below_floor    machine_pct under the floor, with `note` saying so in plain words
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from fastapi import APIRouter, HTTPException

from ..ai.models import MODELS
from .deps import ROOT

router = APIRouter(prefix="/api/accuracy", tags=["accuracy"])

REPORT = ROOT / "reports/eval/accuracy.json"


def model_of(best: str, models: list[str]) -> str | None:
    """The model in a configuration as the report writes it ("troop_d · rules + vote:opus+argon" -> vote:opus+argon,
    "alpha/names_paths · rules alone" -> None). The longest known name that appears wins (a vote over its members)."""
    setup = best.split("·")[-1].strip()
    if "rules alone" in setup:
        return None
    found = [m for m in sorted(models, key=len, reverse=True) if re.search(rf"(^|[\s+]){re.escape(m)}($|[\s+])", setup)]
    if found and found[0].startswith("vote:"):
        return found[0]
    if len(found) > 1 and "vote" in setup:  # "rules + opus and argon vote"
        return "vote:" + "+".join(sorted(found, key=setup.index))
    return found[0] if found else None


def model_label(key: str | None) -> str | None:
    """Words for a model key: "Claude Opus 5.5", "Vote: Claude Opus 5.5 + Gemini 4 Argon"."""
    if not key:
        return None
    if key.startswith("vote:"):
        either = key.endswith(" either")
        parts = key[5:].removesuffix(" either").split("+")
        return "Vote: " + " + ".join(model_label(p) or p for p in parts) + (" (either)" if either else "")
    m = MODELS.get(key)
    return m.label if m else key


def _costs(report: dict, job: str) -> tuple[dict, str]:
    """The job's cost per model, and its unit ("per building" unless the report's key says otherwise)."""
    per_job = (report.get("cost_per_building") or {}).get("per_job") or {}
    if job in per_job:
        return per_job[job], "per building"
    base = job.split(":")[0] if job.startswith("point_class") else job
    for k, v in per_job.items():
        m = re.match(rf"^{re.escape(base)} \((.+)\)$", k)
        if m:
            return v, m.group(1)
    return {}, "per building"


def shape(report: dict) -> dict:
    floor = report.get("floor_pct", 85.0)
    jobs = []
    for j in report.get("jobs", []):
        models = j.get("models") or []
        model = model_of(j.get("best") or "", models)
        today = (j.get("opus") or {}).get("default_today")
        costs, unit = _costs(report, j["job"])
        machine = j.get("machine_pct")
        below = machine is not None and machine < j.get("floor_pct", floor)
        auto = j.get("auto") or {}
        note = None
        if below:
            note = (f"Below the {j.get('floor_pct', floor):.0f}% floor: the machine gets {machine:.1f}% right on its "
                    f"own. Everything outside the auto-accept band waits for a person.")
        jobs.append({
            **{k: j.get(k) for k in ("job", "title", "metric", "sets", "best", "machine_pct", "rules_alone_pct",
                                     "floor_pct", "meets_floor", "auto_target_pct", "auto_meets_target", "status",
                                     "why", "closes", "caveat", "exact_pct", "verified_pct")},
            "auto": {"threshold": auto.get("threshold"), "n": auto.get("n"), "share_pct": auto.get("share_pct"),
                     "right_pct": auto.get("right_pct"), "wrong": auto.get("wrong"), "review": auto.get("review"),
                     "note": auto.get("note"), "top_band": auto.get("top_band"),
                     "exact_right_pct": auto.get("exact_right_pct")},
            "model": model, "model_label": model_label(model) if model else
            ("Rules alone" if "rules alone" in (j.get("best") or "") else "No model"),
            "model_today": today, "model_today_label": model_label(today),
            "cost_usd": costs.get(model) if model else (0.0 if costs else None),
            "cost_today_usd": costs.get(today) if today else None,
            "cost_unit": unit, "costs": costs,
            "opus_says": (j.get("opus") or {}).get("says"),
            "below_floor": below, "note": note,
        })
    cost = report.get("cost_per_building") or {}
    return {"date": report.get("date"), "baseline": report.get("baseline"), "floor_pct": floor,
            "auto_target_pct": report.get("auto_target_pct", 98.0), "summary": report.get("summary") or {},
            "blockers": report.get("blockers") or [], "jobs": jobs,
            "cost": {"setup_per_building": cost.get("setup_per_building") or {}, "note": cost.get("note")},
            "file": "reports/eval/accuracy.json", "command": ".venv/bin/python scripts/eval.py accuracy"}


def load(path: Path | None = None) -> dict:
    path = path or REPORT
    if not path.exists():
        raise HTTPException(404, "No accuracy report yet. Run: .venv/bin/python scripts/eval.py accuracy")
    try:
        return json.loads(path.read_text())
    except ValueError as e:
        raise HTTPException(500, f"reports/eval/accuracy.json is not valid JSON: {e}") from e


@router.get("")
def accuracy() -> dict:
    return shape(load())
