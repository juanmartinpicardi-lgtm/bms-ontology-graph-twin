"""The Notes page (F1, from app/views/notes.py): every note on one project, orphaned ones first, so nothing written down
gets lost silently. Notes are tribal knowledge, never graph facts (notes.py): they do not change classes or scores.

    GET   /api/projects/{site}/{input}/notes              every note (any status), with its target's provenance
    POST  /api/projects/{site}/{input}/notes              {target_kind, target_id, topic, body}: a new note
    PATCH /api/projects/{site}/{input}/notes/{id}         {body?, topic?, status?}: edit, resolve, supersede, reopen

Each note keeps who wrote it, where it came from (source, source_ref), its status and when it changed. A node or edge
note also shows the target's own provenance (method, confidence, status, source), or that the target is gone
(orphaned). No hard delete: a note leaves the active list by being resolved or superseded. Writes go through the memory
hook (memory_hooks.action), as every change a person makes.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from .. import memory_hooks
from .. import notes as nt
from ..db.store import Store
from ..tree import provenance
from .auth import User, current_user
from .deps import project_id, require_project, store

router = APIRouter(prefix="/api/projects", tags=["notes"])


def _targets(s: Store, project: str, rows: list[dict]) -> dict[tuple[str, str], dict]:
    """(kind, id) -> {label, kind, class, prov} for the nodes and edges the notes are about."""
    out: dict[tuple[str, str], dict] = {}
    ids = sorted({r["target_id"] for r in rows if r["target_kind"] == "node"})
    for i in range(0, len(ids), 500):
        chunk = ids[i:i + 500]
        for n in s.conn.execute(f"SELECT * FROM nodes WHERE project = ? AND id IN ({','.join('?' * len(chunk))})",
                                [project, *chunk]):
            out[("node", n["id"])] = {"label": n["label"], "kind": n["kind"], "class": n["class"], "prov": provenance(n)}
    for r in rows:
        if r["target_kind"] == "edge" and ("edge", r["target_id"]) not in out:
            parts = r["target_id"].split("|")
            if len(parts) == 3:
                e = s.conn.execute("SELECT * FROM edges WHERE project = ? AND src = ? AND rel = ? AND dst = ?",
                                   (project, *parts)).fetchone()
                if e is not None:
                    out[("edge", r["target_id"])] = {"label": r["target_label"], "kind": e["rel"], "class": None,
                                                     "prov": provenance(e)}
    return out


def _note_json(n: dict, targets: dict, orphan: bool) -> dict:
    t = targets.get((n["target_kind"], n["target_id"]))
    return {**{k: n[k] for k in ("id", "target_kind", "target_id", "target_label", "topic", "body", "author", "source",
                                 "source_ref", "status", "created_at", "updated_at")},
            "orphaned": orphan, "target": t}


@router.get("/{site}/{input}/notes")
def notes(site: str, input: str, s: Store = Depends(store)) -> dict:
    p = require_project(s, project_id(site, input))
    rows = nt.notes_by_project(s, p, status=None)
    orphans = {x["id"] for x in nt.orphaned(s, p)}
    targets = _targets(s, p, rows)
    out = sorted((_note_json(n, targets, n["id"] in orphans) for n in rows),
                 key=lambda x: (not x["orphaned"], x["target_kind"] != "project", -x["id"]))
    return {"notes": out, "topics": list(nt.TOPICS), "statuses": list(nt.NOTE_STATUSES), "sources": list(nt.SOURCES),
            "authors": sorted({n["author"] for n in rows}), "orphaned": len(orphans)}


class NewNote(BaseModel):
    target_kind: str = "project"
    target_id: str = ""
    topic: str = "other"
    body: str


class NoteChange(BaseModel):
    body: str | None = None
    topic: str | None = None
    status: str | None = None


def _hook(s: Store, user: User, project: str, summary: str, action: str, detail: dict) -> dict:
    try:
        return memory_hooks.action(s, "note", user.email, summary, project=project, action=action, detail=detail)
    except Exception:  # noqa: BLE001 - the journal never blocks the note, which records its own author and time
        return {"episode": None, "asks": []}


@router.post("/{site}/{input}/notes")
def add(site: str, input: str, b: NewNote, s: Store = Depends(store), user: User = Depends(current_user)) -> dict:
    p = require_project(s, project_id(site, input))
    label = ""
    if b.target_kind == "node":
        r = s.conn.execute("SELECT label FROM nodes WHERE project = ? AND id = ?", (p, b.target_id)).fetchone()
        if r is None:
            raise HTTPException(404, f"No node {b.target_id} in {p}")
        label = r["label"]
    elif b.target_kind == "edge":
        parts = b.target_id.split("|")
        if len(parts) != 3 or s.conn.execute("SELECT 1 FROM edges WHERE project = ? AND src = ? AND rel = ? AND dst = ?",
                                             (p, *parts)).fetchone() is None:
            raise HTTPException(404, f"No link {b.target_id} in {p}")
        label = f"{parts[0]} {parts[1]} {parts[2]}"
    try:
        nid = nt.add_note(s, p, b.target_kind, b.target_id, label, b.topic, b.body, user.name, record=False)
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
    hook = _hook(s, user, p, f"Note on {label or p} ({b.topic}): {b.body.strip()[:160]}", "add",
                 {"note": nid, "target": [b.target_kind, b.target_id], "topic": b.topic, "source": "manual"})
    n = nt.get_note(s, nid)
    return {"note": _note_json(n, _targets(s, p, [n]), False), **hook}


@router.patch("/{site}/{input}/notes/{note_id}")
def change(site: str, input: str, note_id: int, b: NoteChange, s: Store = Depends(store),
           user: User = Depends(current_user)) -> dict:
    p = require_project(s, project_id(site, input))
    n = nt.get_note(s, note_id)
    if n is None or n["project"] != p:
        raise HTTPException(404, f"No note {note_id} in {p}")
    if b.status is not None and b.status not in nt.NOTE_STATUSES:
        raise HTTPException(422, f"status must be one of {', '.join(nt.NOTE_STATUSES)}")
    try:
        if b.body is not None or b.topic is not None:
            nt.update_note(s, note_id, b.body if b.body is not None else n["body"], b.topic)
        if b.status is not None:
            nt.set_status(s, note_id, b.status)
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
    after = nt.get_note(s, note_id)
    action = "edit" if b.status is None else {"active": "reopen", "resolved": "resolve",
                                              "superseded": "supersede"}[b.status]
    hook = _hook(s, user, p, f"Note {note_id} on {n['target_label'] or p}: {action}", action,
                 {"note": note_id, "before": {k: n[k] for k in ("body", "topic", "status")},
                  "after": {k: after[k] for k in ("body", "topic", "status")}})
    orphan = note_id in {x["id"] for x in nt.orphaned(s, p)}
    return {"note": _note_json(after, _targets(s, p, [after]), orphan), **hook}
