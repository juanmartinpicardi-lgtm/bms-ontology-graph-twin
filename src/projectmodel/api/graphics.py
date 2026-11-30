"""The Graphics page (F1, from app/views/graphics.py): the graphics made from the knowledge graph and the equipment
templates, and how well they cover the project.

    GET /api/projects/{site}/{input}/graphics                         coverage per equipment type and per unit
    GET /api/projects/{site}/{input}/graphics/drawing?kind=&level=&theme=   one drawing: floor (a level), water or air

Coverage: per type, its units, whether they have a 3D model, their points bound to template anchors, their binding QA
and the classes of the points that land on no anchor. Every unit carries its own provenance (source, method,
confidence, status). A drawing comes with its QA, the units it places and the feeds links it draws, each with its
provenance, so every line on it traces back to the graph. Values on the drawings are simulated (value_model). Nothing
here writes.
"""
from __future__ import annotations

import threading

from fastapi import APIRouter, Depends, HTTPException, Request

from ..db.store import Store
from ..projects import site_of
from ..tree import build_tree, provenance
from .deps import knowledge_model, project_id, require_project, store

router = APIRouter(prefix="/api/projects", tags=["graphics"])

_cache: dict = {}
_lock = threading.Lock()


def _anchors():
    from ..equipment_view import load_anchors
    return load_anchors()


def _revision(s: Store, project: str) -> int:
    return s.conn.execute("SELECT COALESCE(MAX(revision), 0) FROM nodes WHERE project = ?", (project,)).fetchone()[0]


def _coverage(request: Request, s: Store, project: str):
    """(tree, rows, types, orphans), kept until the graph changes (rendering every unit's binding takes a moment)."""
    from ..graphics.coverage import by_type, equipment_coverage, orphan_points
    key = (str(request.app.state.db), project)
    stamp = (request.app.state.version, _revision(s, project))
    with _lock:
        hit = _cache.get(key)
        if hit and hit[0] == stamp:
            return hit[1]
    tree = build_tree(s, project)
    rows = equipment_coverage(s, project, knowledge_model(), _anchors(), tree)
    out = (tree, rows, by_type(rows), orphan_points(tree))
    with _lock:
        _cache[key] = (stamp, out)
        if len(_cache) > 6:
            _cache.pop(next(iter(_cache)))
    return out


def _prov(tree, nid: str) -> dict | None:
    n = tree.by_id.get(nid)
    return dict(n.prov) if n is not None and n.prov else None


@router.get("/{site}/{input}/graphics")
def graphics(site: str, input: str, request: Request, s: Store = Depends(store)) -> dict:
    p = require_project(s, project_id(site, input))
    tree, rows, types, orphans = _coverage(request, s, p)
    need = [t for t in types if t.needs_graphic]
    units = {r.id: {"id": r.id, "label": r.label, "class": r.cls, "template": r.template, "points": r.points,
                    "bound": r.bound, "status": r.status, "has_3d": r.has_3d, "system": r.system,
                    "qa": r.qa, "unplaced": [{"id": i, "label": lb, "class": c} for i, lb, c in r.unplaced],
                    "prov": _prov(tree, r.id)} for r in rows}
    from ..twin_view import twin_payload
    twin = twin_payload(s, p, site_of(p).name)
    floors = twin.get("source") == "graph"
    return {
        "project": p,
        "totals": {"types_needing": len(need), "types_with_graphic": sum(t.has_graphic for t in need),
                   "points": sum(t.points for t in types), "bound": sum(t.bound for t in types),
                   "units_qa": sum(1 for r in rows if r.qa), "units_pass": sum(1 for r in rows if r.status == "pass")},
        "types": [{"class": t.cls, "count": t.count, "templates": t.templates, "has_graphic": t.has_graphic,
                   "needs_graphic": t.needs_graphic, "points": t.points, "bound": t.bound, "qa": dict(t.qa),
                   "unplaced_classes": t.unplaced_classes.most_common(8),
                   "units": [units[e.id] for e in t.equipment]} for t in types],
        "orphans": [{"id": i, "label": lb, "class": c, "prov": _prov(tree, i)} for i, lb, c in orphans],
        "levels": [{"id": lv["id"], "name": lv["name"]} for lv in twin.get("levels", [])] if floors else [],
        "floors_why": None if floors else
        "This project's graph has no floors or rooms (a Haystack site), so there is no plan to place units on. "
        "Floor graphics come from projects built from drawings.",
        "simulated": True,
    }


@router.get("/{site}/{input}/graphics/drawing")
def drawing(site: str, input: str, request: Request, kind: str = "water", level: str | None = None,
            theme: str = "dark", s: Store = Depends(store)) -> dict:
    from ..graphics.floor import render_floor
    from ..graphics.system import render_air, render_water
    from ..twin_view import twin_payload
    p = require_project(s, project_id(site, input))
    twin = twin_payload(s, p, site_of(p).name)
    if kind == "floor":
        if twin.get("source") != "graph":
            raise HTTPException(404, "This project's graph has no floors or rooms, so there is no floor graphic.")
        ids = [lv["id"] for lv in twin["levels"]]
        lv = level or (ids[0] if ids else None)
        if lv not in ids:
            raise HTTPException(404, f"No level {level}; levels: {', '.join(ids)}")
        g = render_floor(twin, lv)
    elif kind == "water":
        g = render_water(twin)
    elif kind == "air":
        g = render_air(twin)
    else:
        raise HTTPException(422, "kind is floor, water or air")
    tree = _coverage(request, s, p)[0]
    placed = set(g.placed)
    links = [{"src": e["src"], "dst": e["dst"], "rel": e["rel"],
              "src_label": tree.by_id[e["src"]].label if e["src"] in tree.by_id else e["src"],
              "dst_label": tree.by_id[e["dst"]].label if e["dst"] in tree.by_id else e["dst"], "prov": provenance(e)}
             for e in s.edges(p, "feeds") if e["src"] in placed and e["dst"] in placed and e["status"] != "rejected"]
    label = lambda i: tree.by_id[i].label if i in tree.by_id else i  # noqa: E731
    return {"kind": kind, "level": level if kind == "floor" else None, "title": g.drawing.title,
            "svg": g.svg("light" if theme == "light" else "dark", max_width=None), "qa": g.qa,
            "placed": [{"id": i, "label": label(i), "prov": _prov(tree, i)} for i in sorted(placed, key=label)],
            "unplaced": [{"id": i, "label": label(i), "prov": _prov(tree, i)} for i in g.unplaced],
            "links": sorted(links, key=lambda x: (x["src_label"], x["dst_label"])), "simulated": True}
