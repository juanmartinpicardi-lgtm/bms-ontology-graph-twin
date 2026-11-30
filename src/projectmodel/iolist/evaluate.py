"""D3's evaluation (scripts/eval.py point_schedule): the Troop D estimate against the submittal's point list.

Three runs on the dev set, each scored per unit type (recall and precision) and by confidence band:
    rules alone      templates, sequences, controls diagrams, the equipment library
    estimate         the rules plus the two models' vote for what the rules leave (Opus + Argon)
    as built         the submittal's point list bound to the BMS export (a check of as-built mode)
and the controller plan against the riser. Offline by default: the models' answers come from
reports/iolist/troop_d_model_answers.json. `fresh=True` asks the models again (logged to llm_calls) and saves the new
answers there.

Only dev sets: liberty_boe is held out and refused (score.load_key).
"""
from __future__ import annotations

import json
from datetime import date
from pathlib import Path

from . import plan as planner
from .ai import fill, vote_models
from .asbuilt import as_built
from .estimate import estimate
from .inputs import from_package
from .project import ANSWERS, AS_BUILT_STEPS, TEST_PACKAGES, _Offline, saved_answers
from .score import load_key, score

ROOT = Path(__file__).resolve().parents[3]
REPORT = ROOT / "reports/eval/point_schedule.json"


def _short(s: dict) -> dict:
    return {"points": s["points"], "all_types_meet_floor": s["all_types_meet_floor"],
            "per_unit_type": {k: {x: v[x] for x in ("truth", "predicted", "right", "recall_pct", "precision_pct",
                                                    "meets_floor")} for k, v in s["per_unit_type"].items()},
            "bands": s["bands"], "by_source": s["by_source"], "misses": s["misses"][:20], "extras": s["extras"][:20],
            "suggestions": s["suggestions"], **({"controllers": s["controllers"]} if "controllers" in s else {})}


def lowest(s: dict) -> float | None:
    """The done-when measure in one number: the lowest recall or precision over the unit types in the key."""
    vals = [v[m] for v in s["per_unit_type"].values() if v["truth"] for m in ("recall_pct", "precision_pct")
            if v[m] is not None]
    return min(vals) if vals else None


def run(site: str = "troop_d", *, fresh: bool = False, store=None, router=None, log=print) -> dict:
    key = load_key(site)
    inp = from_package(TEST_PACKAGES[site], AS_BUILT_STEPS)
    rules_only = score(estimate(inp)["rows"], key)
    cache = {} if fresh else saved_answers(site)
    f = fill(project=f"eval:{site}", cache=cache, router=router if fresh else _Offline(), store=store, log=log)
    est = estimate(inp, ai=f)
    pl = planner.assign(est["rows"], est["units"], docs_text=inp.docs_text)
    full = score(est["rows"], key, pl)
    if fresh and f.summary["calls"]:
        merged = saved_answers(site) | cache
        (ANSWERS / f"{site}_model_answers.json").write_text(json.dumps(merged, indent=1))
    saved = cache or saved_answers(site)
    cost = sum(v.get("cost_usd", 0) for v in saved.values())
    secs = sum(v.get("latency_s", 0) for v in saved.values())
    ab = score(as_built(inp)["rows"], key)
    n = full["points"]["predicted"]
    return {
        "job": "point_schedule", "date": date.today().isoformat(), "set": site, "floor_pct": full["floor_pct"],
        "models": [m for m in vote_models() if m], "vote": f.summary["vote"],
        "rules_only": _short(rules_only), "rules_only_lowest_pct": lowest(rules_only),
        "estimate": _short(full), "estimate_lowest_pct": lowest(full),
        "as_built": {"points": ab["points"], "lowest_pct": lowest(ab)},
        "plan": pl["summary"], "order": pl["order"],
        "model": {"questions": f.summary["questions"], "answers": len(saved), "calls_now": f.summary["calls"],
                  "cost_usd": round(cost, 4), "seconds": round(secs, 1),
                  "cost_usd_per_1000_points": round(1000 * cost / n, 4) if n else None,
                  "source": "asked now" if fresh else "saved answers (reports/iolist)"},
        "done_when": {"per_type_floor_met": full["all_types_meet_floor"],
                      "controllers_within_10_pct": (full.get("controllers") or {}).get("within_10_pct")},
        "caveat": "Troop D is a dev set and its submittal is synthetic (troop_d.py); the point rules were written "
                  "with its key in view, so these numbers are optimistic for a new building.",
    }


def write(report: dict, path: Path = REPORT) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, indent=1, ensure_ascii=False))
    return path


def print_report(r: dict, out=print) -> None:
    out(f"Point schedule (D3) on {r['set']}: estimate mode against the submittal's point list")
    for label, k in (("rules alone", "rules_only"), ("rules + model vote", "estimate")):
        p = r[k]["points"]
        out(f"  {label:20} recall {p['recall_pct']}%  precision {p['precision_pct']}%  "
            f"lowest per type {r[k + '_lowest_pct']}%")
    out(f"  {'unit type':10} {'points':>6} {'recall':>7} {'precision':>9}")
    for t, v in r["estimate"]["per_unit_type"].items():
        out(f"  {t:10} {v['truth']:>6} {v['recall_pct']!s:>7} {v['precision_pct']!s:>9}{'' if v['meets_floor'] else '  below'}")
    for band, b in r["estimate"]["bands"].items():
        out(f"  band {band:32} {b['rows']:>4} rows  {b['accuracy_pct']}% right")
    c = r["estimate"].get("controllers") or {}
    out(f"  controllers: ours {c.get('ours')} vs riser {c.get('riser')} ({c.get('diff_pct')}%), "
        f"{'within' if c.get('within_10_pct') else 'outside'} ±10%")
    s = r["estimate"]["suggestions"]
    out(f"  suggestions (one model only, not in the schedule): {s['rows']}, of which {s['in_key']} in the key")
    out(f"  as built: recall {r['as_built']['points']['recall_pct']}%, precision {r['as_built']['points']['precision_pct']}%")
    m = r["model"]
    out(f"  models: {m['questions']} questions, ${m['cost_usd']} ({m['cost_usd_per_1000_points']} per 1,000 points), "
        f"{m['seconds']} s of model time; {m['source']}")
