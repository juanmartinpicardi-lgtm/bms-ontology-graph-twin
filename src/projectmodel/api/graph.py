"""Projects and their knowledge graph: the list of buildings, a project's tree, its nodes and edges with provenance,
and the 3D viewers (served as the same pages Streamlit shows, unchanged).

    GET  /api/projects                                   every building, with its numbers
    GET  /api/projects/twins                              every building's twin in a few numbers (the project cards)
    GET  /api/projects/{site}/{input}                     one project: numbers and completeness cards
    GET  /api/projects/{site}/{input}/tree                equipment nested by hasPart, points under their equipment
    GET  /api/projects/{site}/{input}/nodes?kind=&q=&status=&limit=&offset=
    GET  /api/projects/{site}/{input}/nodes/{id}          one node: provenance, edges both ways, claims, aliases
    GET  /api/projects/{site}/{input}/edges?rel=&node=
    GET  /api/projects/{site}/{input}/equipment3d         the equipment with a 3D model (the Equipments list)
    GET  /api/projects/{site}/{input}/models              every unit's model card (D2): its library entry, or
                                                          "representative", with status and page citations
    GET  /api/projects/{site}/{input}/models/{id}         one unit's model card (null, with why, for a non-unit)
    GET  /api/projects/{site}/{input}/views/{twin|graph|equipment}?theme=&equip=   the viewer page (HTML)
    DELETE /api/projects/{site}                           remove a building's projects (raw sources stay)

Node ids contain slashes and spaces ("eq:Airside AHU-2/VAV 1-2-81"), so they travel URL-encoded as one path segment.
"""
from __future__ import annotations

import json
import re
import threading
from collections import Counter
from functools import lru_cache
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import HTMLResponse

from ..completeness import completeness
from ..db.store import Store
from ..projects import INPUTS, delete_site, label, list_projects, main_projects, site_of, summaries
from ..tree import TreeNode, build_tree, provenance
from .auth import User, current_user
from .deps import changed, knowledge_model, project_id, require_project, store

router = APIRouter(prefix="/api/projects", tags=["projects"])

EQUIPMENT_TYPES = {"ahu": "AHU", "rtu": "RTU", "vav": "VAV", "rvav": "VAV reheat", "fcu": "FCU",
                   "unit_heater": "Unit heater", "split_system": "Split", "exhaust_fan": "Exhaust fan",
                   "chiller": "Chiller", "boiler": "Boiler", "pump": "Pump", "cooling_tower": "Cooling tower",
                   "heat_exchanger": "Heat exchanger", "meter": "Meter"}  # as app/views/equipment_3d.py
TWIN_MODELLED = ("AHU", "VAV", "VAV (dual duct)", "VAV (fan powered)", "Chiller", "Boiler", "Pump", "Fan coil",
                 "Unit heater", "Mini-split", "Exhaust fan", "Cooling tower", "Heat exchanger", "Meter")


def _natural(s: str) -> list:
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", s or "")]


def _numbers(s: Store, project: str) -> dict:
    out = {"points": 0, "equipment": 0, "confirmed": 0, "proposed": 0, "rejected": 0, "avg_confidence": None}
    total, conf = 0, 0.0
    for kind, status, n, avg in s.conn.execute(
            "SELECT kind, status, COUNT(*), AVG(confidence) FROM nodes WHERE project = ?"
            " AND kind IN ('point', 'equipment') GROUP BY kind, status", (project,)):
        out[kind + "s" if kind == "point" else kind] += n
        out[status] = out.get(status, 0) + n
        total += n
        conf += (avg or 0) * n
    out["avg_confidence"] = round(conf / total, 3) if total else None
    out["review_queue"] = s.conn.execute(
        "SELECT (SELECT COUNT(*) FROM nodes WHERE project = ? AND status = 'proposed')"
        " + (SELECT COUNT(*) FROM edges WHERE project = ? AND status = 'proposed')", (project, project)).fetchone()[0]
    return out


def _project_card(s: Store, project: str, info: dict) -> dict:
    site = site_of(project)
    sm = info.get(project, {})
    return {"id": project, "site": project.split("/")[0], "input": project.split("/", 1)[-1], "label": label(project),
            "name": site.name, "kind": site.kind, "location": site.location, "role": site.role, "source": site.source,
            "input_label": INPUTS.get(project.split("/", 1)[-1], (project.split("/", 1)[-1], ""))[0],
            "nodes": sm.get("nodes", {}), "links": sm.get("links", {}), "revision": sm.get("revision"),
            "mapped_at": sm.get("mapped_at"), "human": sm.get("human", 0), "numbers": _numbers(s, project)}


@router.get("")
def projects(s: Store = Depends(store), all_inputs: bool = False) -> dict:
    ps = list_projects(s)
    shown = ps if all_inputs else main_projects(ps)
    info = summaries(s)
    return {"projects": [_project_card(s, p, info) for p in shown], "all": ps}


_twins: dict[tuple, dict] = {}
_twins_lock = threading.Lock()


@router.get("/twins")
def twins(request: Request, s: Store = Depends(store)) -> dict:
    """Every building's twin in a few numbers (twin_view.summary), for the cards on All projects. Kept until the graph
    changes: a write bumps the app's version, and the node counts catch a re-map run outside the API."""
    from ..twin_view import summary, twin_payload
    version = getattr(request.app.state, "version", 0)
    out = {}
    for p in main_projects(list_projects(s)):
        stamp = tuple(s.conn.execute("SELECT COUNT(*), SUM(status = 'confirmed'), MAX(revision) FROM nodes"
                                     " WHERE project = ?", (p,)).fetchone())
        key = (str(getattr(request.app.state, "db", "")), p)
        with _twins_lock:
            hit = _twins.get(key)
        if hit and hit[0] == (version, stamp):
            out[p] = hit[1]
            continue
        out[p] = summary(twin_payload(s, p, site_of(p).name))
        with _twins_lock:
            _twins[key] = ((version, stamp), out[p])
    return {"twins": out}


@router.get("/{site}/{input}")
def project(site: str, input: str, s: Store = Depends(store)) -> dict:
    p = require_project(s, project_id(site, input))
    card = _project_card(s, p, summaries(s))
    from ..twin_view import twin_payload
    payload = twin_payload(s, p, site_of(p).name)
    card["completeness"] = [{"key": c.key, "title": c.title, "icon": c.icon, "share": round(c.share, 4),
                             "sub": c.sub, "tone": c.tone, "measured": c.measured}
                            for c in completeness(s, p, payload)]
    card["inputs"] = [x for x in list_projects(s) if x.split("/")[0] == site]
    card["setup"] = setup_of(p)
    card["limits"] = page_limits(p)
    return card


def page_limits(project: str) -> dict[str, str]:
    """The project pages that can't work on this building, each with why in plain words (ux-review F3). The tab
    stays, dimmed, and the page says why and what to do instead of showing an error."""
    from ..iolist.project import _intake, reads_documents
    out: dict[str, str] = {}
    if not reads_documents(project):
        out["points"] = ("The point schedule is read from the building's documents: plans, equipment schedules and "
                         "sequences. This building was mapped from a list of point names, with no documents.")
    if _intake(project) is None:
        from .changes import CHANGES_WHY
        out["changes"] = CHANGES_WHY
    return out


def setup_of(project: str) -> dict | None:
    """The guided setup a project was published from, while it is still in the setup: the way back into the build
    phase, with every document, answer and rule loaded, to read more and publish a new revision."""
    from ..intake.publish import INPUT
    from ..intake.state import Intake
    site, _, inp = project.partition("/")
    if inp != INPUT:
        return None
    it = Intake(site)
    if not it.s:
        return None
    pub = it.s.get("published") or {}
    return {"slug": site, "name": it.name, "revision": pub.get("revision"), "published_at": pub.get("at")}


@router.delete("/{site}")
def remove_site(site: str, request: Request, s: Store = Depends(store), user: User = Depends(current_user)) -> dict:
    gone = delete_site(s, site)
    if not gone:
        raise HTTPException(404, f"No building {site}")
    changed(request)
    return {"removed": gone}


# the tree ---------------------------------------------------------------------------------------------------------

def _brief(n: TreeNode) -> dict:
    """What a tree row needs; the full provenance comes from /nodes/{id}."""
    p = n.prov or {}
    out = {"id": n.id, "kind": n.kind, "label": n.label, "class": n.cls, "status": p.get("status"),
           "confidence": p.get("confidence"), "method": p.get("method")}
    if n.attrs.get("template"):
        out["template"] = n.attrs["template"]
    if p.get("conflict"):
        out["conflict"] = True
    return out


def _tree_json(n: TreeNode) -> dict:
    out = _brief(n)
    out["total_points"] = n.total_points
    out["children"] = [_tree_json(c) for c in n.children]
    out["points"] = [_brief(p) for p in n.points]
    return out


@router.get("/{site}/{input}/tree")
def tree(site: str, input: str, s: Store = Depends(store)) -> dict:
    p = require_project(s, project_id(site, input))
    t = build_tree(s, p)
    controllers = [_brief(c) for c in sorted(t.controllers.values(), key=lambda c: _natural(c.label))]
    return {"project": p, "roots": [_tree_json(r) for r in t.roots], "controllers": controllers,
            "counts": {"equipment": sum(1 for n in t.walk() if n.kind == "equipment"),
                       "points": sum(len(n.points) for n in t.walk()), "controllers": len(controllers)}}


# nodes and edges --------------------------------------------------------------------------------------------------

def _node_row(r) -> dict:
    attrs = json.loads(r["attrs"] or "{}")
    return {"id": r["id"], "kind": r["kind"], "label": r["label"], "class": r["class"], "status": r["status"],
            "confidence": r["confidence"], "method": r["method"], "source": r["source"],
            "source_file": r["source_file"], "source_ref": r["source_ref"], "revision": r["revision"],
            "confirmed_by": r["confirmed_by"], "conflict": bool(attrs.get("conflict")),
            "agree": attrs.get("agree", [])}


def _edge_row(r) -> dict:
    return {"src": r["src"], "rel": r["rel"], "dst": r["dst"], "prov": provenance(r),
            "attrs": {k: v for k, v in json.loads(r["attrs"] or "{}").items() if k not in ("review",)}}


@router.get("/{site}/{input}/nodes")
def nodes(site: str, input: str, s: Store = Depends(store), kind: str | None = None, q: str | None = None,
          status: str | None = None, limit: int = Query(200, le=5000), offset: int = 0) -> dict:
    p = require_project(s, project_id(site, input))
    where, args = ["project = ?"], [p]
    if kind:
        where.append("kind = ?")
        args.append(kind)
    if status:
        where.append("status = ?")
        args.append(status)
    if q:
        where.append("(label LIKE ? OR id LIKE ? OR class LIKE ?)")
        args += [f"%{q}%"] * 3
    w = " AND ".join(where)
    total = s.conn.execute(f"SELECT COUNT(*) FROM nodes WHERE {w}", args).fetchone()[0]
    rows = s.conn.execute(f"SELECT * FROM nodes WHERE {w} ORDER BY kind, label, id LIMIT ? OFFSET ?",
                          [*args, limit, offset]).fetchall()
    return {"total": total, "nodes": [_node_row(r) for r in rows]}


@router.get("/{site}/{input}/nodes/{node_id:path}")
def node(site: str, input: str, node_id: str, s: Store = Depends(store)) -> dict:
    p = require_project(s, project_id(site, input))
    r = s.conn.execute("SELECT * FROM nodes WHERE project = ? AND id = ?", (p, node_id)).fetchone()
    if r is None:
        raise HTTPException(404, f"No node {node_id} in {p}")
    labels = {x["id"]: x["label"] for x in s.conn.execute(
        "SELECT id, label FROM nodes WHERE project = ? AND id IN (SELECT dst FROM edges WHERE project = ? AND src = ?"
        " UNION SELECT src FROM edges WHERE project = ? AND dst = ?)", (p, p, node_id, p, node_id))}
    out_e = [dict(_edge_row(e), other=e["dst"], other_label=labels.get(e["dst"], e["dst"])) for e in s.conn.execute(
        "SELECT * FROM edges WHERE project = ? AND src = ? ORDER BY rel, dst", (p, node_id))]
    in_e = [dict(_edge_row(e), other=e["src"], other_label=labels.get(e["src"], e["src"])) for e in s.conn.execute(
        "SELECT * FROM edges WHERE project = ? AND dst = ? ORDER BY rel, src", (p, node_id))]
    attrs = json.loads(r["attrs"] or "{}")
    km = knowledge_model()
    cls = km.classes.get(r["class"]) if r["class"] else None
    return {"node": _node_row(r), "prov": provenance(r),
            "attrs": {k: v for k, v in attrs.items() if k not in ("review", "conflict", "agree", "sources")},
            "review": attrs.get("review"), "conflict": attrs.get("conflict", []),
            "class_info": {"id": cls.name, "kind": cls.kind, "group": cls.group, "source": cls.source,
                           "parent": cls.subset_parent} if cls else None,
            "out": out_e, "in": in_e,
            "claims": [dict(c) for c in s.claims(p, node_id) if not c["rel"]],
            "aliases": [{"scheme": a["scheme"], "value": a["value"], "source": a["source"]}
                        for a in s.aliases(p, node_id)]}


@router.get("/{site}/{input}/edges")
def edges(site: str, input: str, s: Store = Depends(store), rel: str | None = None, node: str | None = None,
          limit: int = Query(1000, le=20000)) -> dict:
    p = require_project(s, project_id(site, input))
    where, args = ["project = ?"], [p]
    if rel:
        where.append("rel = ?")
        args.append(rel)
    if node:
        where.append("(src = ? OR dst = ?)")
        args += [node, node]
    rows = s.conn.execute(f"SELECT * FROM edges WHERE {' AND '.join(where)} ORDER BY rel, src, dst LIMIT ?",
                          [*args, limit]).fetchall()
    return {"edges": [_edge_row(e) for e in rows], "counts": dict(Counter(e["rel"] for e in rows))}


# 3D -----------------------------------------------------------------------------------------------------------------

@lru_cache(maxsize=1)
def _anchors():
    from ..equipment_view import load_anchors
    return load_anchors()


def equipment_models(s: Store, project: str) -> dict:
    """The equipment with a 3D model, in picker order, with what feeds what (as the Equipments page)."""
    from ..equipment_view import template_for
    km = knowledge_model()
    rows, kind = {}, {}
    for r in s.nodes(project, "equipment"):
        if r["status"] == "rejected":
            continue
        attrs = json.loads(r["attrs"])
        rows[r["id"]] = (r["label"], attrs)
        t = template_for(r["class"], r["label"], attrs, km)
        if t and t.id in EQUIPMENT_TYPES and t.id in _anchors():
            kind[r["id"]] = t.id
    fed_by: dict[str, list[str]] = {}
    for e in s.edges(project, "feeds"):
        if e["status"] != "rejected" and e["src"] in rows and e["dst"] in rows:
            fed_by.setdefault(e["dst"], []).append(e["src"])
    order = sorted(kind, key=lambda i: (list(EQUIPMENT_TYPES).index(kind[i]), _natural(rows[i][0])))
    items = [{"id": i, "label": rows[i][0], "type": kind[i], "type_label": EQUIPMENT_TYPES[kind[i]],
              "points": rows[i][1].get("points", 0),
              "fed_by": [{"id": f, "label": rows[f][0]} for f in fed_by.get(i, [])]} for i in order]
    counts = Counter(kind.values())
    return {"equipment": items, "types": [{"id": t, "label": EQUIPMENT_TYPES[t], "count": counts[t]}
                                          for t in EQUIPMENT_TYPES if counts[t]],
            "without_model": len(rows) - len(items)}


@router.get("/{site}/{input}/equipment3d")
def equipment3d(site: str, input: str, s: Store = Depends(store)) -> dict:
    return equipment_models(s, require_project(s, project_id(site, input)))


# model cards (D2) ----------------------------------------------------------------------------------------------------

@router.get("/{site}/{input}/models")
def models(site: str, input: str, s: Store = Depends(store)) -> dict:
    """Every unit's make and model from the project's own documents, and its equipment library entry. Resolved by
    rule once per graph revision (equipment_library/units.py), saved in library_choices with its source."""
    from ..equipment_library.units import cards
    return cards(s, require_project(s, project_id(site, input)))


@router.get("/{site}/{input}/models/{node_id:path}")
def model_card(site: str, input: str, node_id: str, s: Store = Depends(store)) -> dict:
    from ..equipment_library.units import cards
    p = require_project(s, project_id(site, input))
    r = s.conn.execute("SELECT kind, label, attrs FROM nodes WHERE project = ? AND id = ?", (p, node_id)).fetchone()
    if r is None:
        raise HTTPException(404, f"No node {node_id} in {p}")
    card = cards(s, p)["units"].get(node_id)
    why = None if card else ("Only equipment has a make and model." if r["kind"] != "equipment" else
                             "A plant group or a part, not one unit: its units each have their own card."
                             if json.loads(r["attrs"] or "{}").get("family") else "Not a unit the library covers.")
    return {"card": card, "why": why}


def app_link(project: str, page: str, **query) -> str:
    """A link into the React app (the viewers open it in the top window)."""
    site, inp = project.split("/", 1)
    return f"/p/{site}/{inp}/{page}" + (f"?{urlencode(query)}" if query else "")


@router.get("/{site}/{input}/views/{view}", response_class=HTMLResponse)
def viewer(request: Request, site: str, input: str, view: str, s: Store = Depends(store), theme: str = "dark",
           equip: str | None = None, scenario: str = "normal", started: float | None = None) -> HTMLResponse:
    """The viewer page itself, as Streamlit shows it (app/*.html, unchanged), with its data inlined. The React app
    puts it in an iframe; selections come back over postMessage (app/bridge.py's protocol)."""
    p = require_project(s, project_id(site, input))
    theme = theme if theme in ("light", "dark") else None
    if view == "twin":
        from ..twin_view import render_html, twin_payload
        payload = twin_payload(s, p, site_of(p).name)
        payload["links"] = {e["id"]: app_link(p, "equipment", equip=e["id"])
                            for e in payload["equip"] if e["type"] in TWIN_MODELLED}
        # where the building is (its sun, season and weather): the place now, the weather fetched by the page
        from ..weather import place
        payload["env"] = {"place": place(s, site), "weather_url": f"/api/projects/{site}/{input}/weather"}
        # the operating state the agent reads too (a simulated demo state, twin_state.py), where the building has one
        from ..twin_state import TwinState, spec_for
        if spec_for(p) is not None:
            from .deps import graph_tools
            st = TwinState.for_tools(graph_tools(request, s, p))
            if st is not None:
                payload["state"] = st.twin()
        html = render_html(payload, theme)
    elif view == "graph":
        from ..viz import graph_payload, render_html
        payload = graph_payload(s, p, knowledge_model())
        kinds, rels = payload["counts"]["nodes"], payload["counts"]["links"]
        payload["burst"] = f"{p}:{sum(kinds.values())}:{sum(rels.values())}"
        html = render_html(payload, theme)
    elif view == "equipment":
        from ..equipment_view import equipment_payload, render_html
        models = equipment_models(s, p)["equipment"]
        ids = [m["id"] for m in models]
        if not ids:
            raise HTTPException(404, "This project has no equipment with a 3D model yet.")
        equip = equip if equip in ids else ids[0]
        payload = equipment_payload(s, p, equip, knowledge_model(), _anchors())
        # no `links`: a click on related equipment posts {type: "open-equipment", id} and the React app routes it
        import time
        payload["sim"] = {"scenario": scenario, "started": started or time.time()}
        html = render_html(payload, theme)
    else:
        raise HTTPException(404, f"No view {view}")
    return HTMLResponse(html, headers={"Cache-Control": "no-store"})
