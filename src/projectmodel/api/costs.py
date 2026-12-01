"""What the models cost, per building (D1): the `llm_calls` log added up by costs.py, never estimated.

    GET  /api/costs                every building: total, per step, per job, per model, per 1,000 points
    GET  /api/costs/{building}/calls   one building's calls, newest first (the Cost tab's list)
    GET  /api/costs/{building}     one building (a building id, or any project id of it: troop-d-crime-lab/documents)

The project header, All projects and each step of the guided setup show these numbers; the agent dock shows each
answer's own cost (agent.py). Cost is shown, never capped (plan-workflow-ai §8.4). Read only.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends

from ..costs import BuildingCost, Line, all_costs, building_cost, building_of, calls_of, fmt_cost, fmt_time
from ..db.store import Store
from .deps import store

router = APIRouter(prefix="/api/costs", tags=["costs"])


def _line(ln: Line) -> dict:
    return {"key": ln.key, "label": ln.label, "calls": ln.calls, "failed": ln.failed, "cost_usd": ln.cost_usd,
            "seconds": ln.seconds, "input_tokens": ln.input_tokens, "output_tokens": ln.output_tokens,
            "cached_tokens": ln.cached_tokens, "summary": ln.summary, "cost": fmt_cost(ln.cost_usd),
            "time": fmt_time(ln.seconds)}


def cost_json(c: BuildingCost) -> dict:
    """The building's numbers, with the same words the Streamlit app shows ("41 calls, $0.31, 2 min")."""
    return {"building": c.building, "calls": c.calls, "failed": c.failed, "cost_usd": c.cost_usd,
            "seconds": c.seconds, "input_tokens": c.input_tokens, "output_tokens": c.output_tokens,
            "cached_tokens": c.cached_tokens, "points": c.points, "per_1000_points": c.per_1000_points,
            "summary": c.summary, "cost": fmt_cost(c.cost_usd), "time": fmt_time(c.seconds),
            "per_1000": fmt_cost(c.per_1000_points) if c.per_1000_points is not None else None,
            "by_step": [_line(x) for x in c.by_step], "by_job": [_line(x) for x in c.by_job],
            "by_model": [_line(x) for x in c.by_model],
            "note": "Read from the call log (llm_calls), so it matches it to the cent. Shown, never capped."}


@router.get("")
def every_building(s: Store = Depends(store)) -> dict:
    return {"buildings": {b: cost_json(c) for b, c in sorted(all_costs(s).items()) if b}}


@router.get("/{building:path}/calls")
def building_calls(building: str, limit: int = 2000, s: Store = Depends(store)) -> dict:
    calls = calls_of(s, building, limit=max(1, min(limit, 10000)))
    return {"building": building_of(building), "calls": calls, "shown": len(calls)}


@router.get("/{building:path}")
def one_building(building: str, s: Store = Depends(store)) -> dict:
    return cost_json(building_cost(s, building_of(building)))
