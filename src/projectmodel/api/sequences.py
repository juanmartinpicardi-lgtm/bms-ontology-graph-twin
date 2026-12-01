"""The Sequences page (F1, from app/views/sequences.py): the project's sequences of operation, linked to its graph.

    GET /api/projects/{site}/{input}/sequences                      the document, each sequence and what it found
    GET /api/projects/{site}/{input}/sequences/page?theme=&seq=&mode=&embed=   the sequences viewer (app/sequences.html)

A site with a sequences document (data/documents/<site>/sequences.yaml, sequences.py) gets every [words](ref) link
resolved against the graph: ok, conflict (the graph classes it differently from what the sequence implies) or gap
(the sequence needs it, the graph does not have it). Each resolved node keeps its provenance. A building added from
its documents with no such file shows the sequences its setup reader found, each with the file and page it came from,
the method and the confidence. Nothing here writes: these routes only read the document and the graph.
"""
from __future__ import annotations

import threading
from collections import Counter

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse

from .. import sequences as seqs
from ..db.store import Store
from ..tree import rel_source
from .deps import knowledge_model, project_id, require_project, store

router = APIRouter(prefix="/api/projects", tags=["sequences"])

_cache: dict = {}
_lock = threading.Lock()


def _payload(request: Request, s: Store, project: str) -> dict | None:
    """The resolved sequences, kept until the graph or the document changes. Raises KeyError when the document binds
    equipment this input does not have (names only: no equipment folders)."""
    doc = seqs.document_path(project.split("/")[0])
    stamp = (request.app.state.version, doc.stat().st_mtime if doc.exists() else None,
             s.conn.execute("SELECT COALESCE(MAX(revision), 0) FROM nodes WHERE project = ?", (project,)).fetchone()[0])
    key = (str(request.app.state.db), project)
    with _lock:
        hit = _cache.get(key)
        if hit and hit[0] == stamp:
            return hit[1]
    payload = seqs.sequences_payload(s, knowledge_model(), project)
    with _lock:
        _cache[key] = (stamp, payload)
        if len(_cache) > 6:
            _cache.pop(next(iter(_cache)))
    return payload


def _prov(p: dict | None) -> dict | None:
    return dict(p, source_file=rel_source(p.get("source_file") or "")) if p else None


def _read_from_setup(site: str) -> list[dict] | None:
    """The sequences the guided setup read from this building's documents, or None when it is not a setup building."""
    from ..intake.state import Intake
    try:
        it = Intake(site)
    except Exception:  # noqa: BLE001 - not a building added from its documents
        return None
    if not it.s:
        return None
    out = []
    for f in it.facts(kind="sequence", live=True):
        d, src = f["data"], f.get("src") or {}
        out.append({"id": f["id"], "title": d.get("title", ""), "applies_to": d.get("applies_to", []),
                    "setpoints": d.get("setpoints", []), "sections": d.get("sections", []),
                    "prov": {"source_file": src.get("file", ""), "source_ref": f"page {src['page']}" if src.get("page")
                             else "", "method": f.get("method"), "confidence": f.get("conf"),
                             "status": f.get("status")}})
    return out


@router.get("/{site}/{input}/sequences")
def sequences(site: str, input: str, request: Request, s: Store = Depends(store)) -> dict:
    p = require_project(s, project_id(site, input))
    doc = seqs.document_path(site)
    if not doc.exists():
        read = _read_from_setup(site) if input == "documents" else None
        if read is not None:
            return {"kind": "setup", "project": p, "read": read}
        return {"kind": "none", "project": p, "why": f"No sequences of operation for this building yet. Add them in "
                                                     f"{rel_source(str(doc))}."}
    try:
        payload = _payload(request, s, p)
    except KeyError as e:
        return {"kind": "unbound", "project": p, "why": "The sequences talk about equipment this input does not have "
                "(names only gives no equipment folders). Switch the input to names + paths.", "detail": str(e)}
    nodes = payload["nodes"]
    out = []
    for q in payload["sequences"]:
        counts = Counter(r["status"] for r in q["refs"].values())
        findings = []
        for r in q["refs"].values():
            if r["status"] == "ok":
                continue
            n = nodes.get(r.get("node") or "")
            findings.append({"ref": r["ref"], "status": r["status"], "label": r.get("label") or (n or {}).get("label"),
                             "expected": r.get("expected"),
                             "node": {"id": n["id"], "label": n["label"], "class": n["cls"], "kind": n["kind"],
                                      "prov": _prov(n["prov"])} if n else None})
        linked = sorted({r["node"] for r in q["refs"].values() if r.get("node")},
                        key=lambda i: (nodes[i]["kind"] != "equipment", nodes[i]["label"]))
        out.append({"id": q["id"], "title": q["title"], "scope": q["scope"], "counts": dict(counts),
                    "loops": len(q["loops"]), "links": len(q["links"]), "values": len(q["values"]),
                    "steps": len(q["steps"]), "findings": findings,
                    "nodes": [{"id": i, "label": nodes[i]["label"], "class": nodes[i]["cls"],
                               "kind": nodes[i]["kind"], "prov": _prov(nodes[i]["prov"])} for i in linked]})
    return {"kind": "document", "project": p, "document": payload["document"], "status": payload["status"],
            "revision": payload["revision"], "source_file": payload["source_file"],
            "note": "Demo sequences written for Alpha (its own are not public)" if site == "alpha" else None,
            "sequences": out}


@router.get("/{site}/{input}/sequences/page", response_class=HTMLResponse)
def page(site: str, input: str, request: Request, theme: str = "dark", seq: str = "", mode: str = "read",
         embed: bool = False, s: Store = Depends(store)) -> HTMLResponse:
    p = require_project(s, project_id(site, input))
    try:
        payload = _payload(request, s, p)
    except KeyError as e:
        raise HTTPException(404, f"The sequences bind equipment this input does not have: {e}")
    if payload is None:
        raise HTTPException(404, "No sequences document for this building.")
    # embed: the React page draws the sequence chips and Read/Simulate, and drives the view with commands
    html = seqs.render_html(payload | {"start": seq, "start_mode": "sim" if mode == "sim" else "read", "embedded": embed},
                            theme if theme in ("light", "dark") else None)
    return HTMLResponse(html, headers={"Cache-Control": "no-store"})
