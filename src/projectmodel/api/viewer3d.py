"""The 3D views in the React app (D7): the plant view and scenario playback. The equipment, twin and graph pages stay
in graph.py; their viewers take the same commands (docs/viewer-commands.md).

    GET  /api/projects/{site}/{input}/plant3d                     the project's plants and their pin coverage
    GET  /api/projects/{site}/{input}/plant3d/page?system=&theme=&scenario=   the plant viewer page (HTML)
    GET  /api/projects/{site}/{input}/systest/scenarios?equip=&system=        scenarios that run on a unit or a plant
    GET  /api/projects/{site}/{input}/systest/playback?scenario=&unit=        one run as a timeline for a viewer

Playback is a simulated system test (systest, D6), never a reading of the building. Nothing here writes.
"""
from __future__ import annotations

from functools import lru_cache

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import HTMLResponse

from ..db.store import Store
from .deps import knowledge_model, project_id, require_project, store

router = APIRouter(prefix="/api/projects", tags=["3d"])


@lru_cache(maxsize=1)
def _anchors():
    from ..equipment_view import load_anchors
    return load_anchors()


@router.get("/{site}/{input}/plant3d")
def plants(site: str, input: str, s: Store = Depends(store)) -> dict:
    from ..plant_view import plant_systems
    from ..tree import build_tree
    p = require_project(s, project_id(site, input))
    return {"plants": plant_systems(build_tree(s, p), knowledge_model(), _anchors())}


@router.get("/{site}/{input}/plant3d/page", response_class=HTMLResponse)
def plant_page(site: str, input: str, s: Store = Depends(store), system: str | None = None, theme: str = "dark",
               scenario: str = "normal") -> HTMLResponse:
    from ..plant_view import plant_payload, render_html
    p = require_project(s, project_id(site, input))
    try:
        payload = plant_payload(s, p, knowledge_model(), system, anchors=_anchors())
    except (ValueError, KeyError) as e:
        raise HTTPException(404, str(e).strip("'\""))
    payload["sim"] = {"scenario": scenario}
    return HTMLResponse(render_html(payload, theme if theme in ("light", "dark") else None),
                        headers={"Cache-Control": "no-store"})


@router.get("/{site}/{input}/systest/scenarios")
def scenarios(site: str, input: str, s: Store = Depends(store), equip: str | None = None,
              system: str | None = None) -> dict:
    """Scenarios for one unit (equip: its node id) or one plant (system: the plant system's node id)."""
    from .. import viewer_playback
    p = require_project(s, project_id(site, input))
    label, members = None, None
    if equip:
        row = s.conn.execute("SELECT label FROM nodes WHERE project = ? AND id = ?", (p, equip)).fetchone()
        if row is None:
            raise HTTPException(404, f"No equipment {equip} in {p}")
        label = row["label"]
    if system:
        members = [r["label"] for r in s.conn.execute(
            "SELECT n.label FROM edges e JOIN nodes n ON n.project = e.project AND n.id = e.dst"
            " WHERE e.project = ? AND e.src = ? AND e.rel = 'hasPart'", (p, system))]
    return viewer_playback.scenarios(p, equip_label=label, members=members)


@router.get("/{site}/{input}/systest/playback")
def playback(site: str, input: str, scenario: str, unit: str | None = None, s: Store = Depends(store)) -> dict:
    from .. import viewer_playback
    p = require_project(s, project_id(site, input))
    try:
        return viewer_playback.playback(p, scenario, unit)
    except viewer_playback.NoSystemTests as e:
        raise HTTPException(404, str(e))
    except (KeyError, ValueError) as e:
        raise HTTPException(422, str(e).strip("'\""))
