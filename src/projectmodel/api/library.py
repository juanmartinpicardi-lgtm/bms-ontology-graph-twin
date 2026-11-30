"""The equipment library in the React app (F1): what we know about each make and model, the representative stand-ins,
and the controller profiles (equipment_library/api.py does the work; this only carries it).

    GET  /api/library                          every entry (a row each) and the counts the page shows on top
    GET  /api/library/entries/{id}             one entry: its head, documents (with pages), protocols and point list
    POST /api/library/entries/{id}/review      {decision: approved|rejected, why?}: a person approves or rejects a
                                               proposed entry. The signed-in person is who decides (method human);
                                               the library is checked again before the change is kept, and the
                                               decision goes in the person's journal (memory_hooks.action, D5)
    GET  /api/library/controllers              inputs and outputs of controllers and I/O modules, from their datasheets

A machine proposes an entry; nothing here approves one on its own.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from .. import memory_hooks
from ..db.store import Store
from ..equipment_library import api as lib
from ..equipment_library.catalog import LIBRARY_DIR, LibraryError
from .auth import User, current_user
from .deps import knowledge_model, store

router = APIRouter(prefix="/api/library", tags=["library"])

LIBRARY = LIBRARY_DIR  # tests point this at a copy


class Review(BaseModel):
    decision: str
    why: str = ""


def _entries() -> list[dict]:
    return lib.entries(LIBRARY, km=knowledge_model())


def _known(entry_id: str) -> str:
    if entry_id not in {r["id"] for r in _entries()}:
        raise HTTPException(404, f"No library entry {entry_id}")
    return entry_id


@router.get("")
def entries() -> dict:
    rows = _entries()
    return {"entries": rows, "counts": {
        "models": sum(r["kind"] == "model" for r in rows),
        "with_point_list": sum(bool(r["point_list"]) for r in rows),
        "waiting": sum(r["status"] == "proposed" for r in rows),
        "stand_ins_waiting": sum(r["kind"] == "representative" and r["status"] == "proposed" for r in rows)}}


@router.get("/entries/{entry_id}")
def entry(entry_id: str) -> dict:
    return lib.entry(_known(entry_id), LIBRARY)


@router.post("/entries/{entry_id}/review")
def review(entry_id: str, r: Review, s: Store = Depends(store), user: User = Depends(current_user)) -> dict:
    if r.decision not in ("approved", "rejected"):
        raise HTTPException(422, "decision must be approved or rejected")
    before = lib.entry(_known(entry_id), LIBRARY)["entry"]
    if before["status"] != "proposed":
        raise HTTPException(409, f"{entry_id} is already {before['status']}")
    try:
        d = lib.review(entry_id, r.decision, user.email, r.why.strip(), LIBRARY, km=knowledge_model())
    except (ValueError, LibraryError) as e:
        raise HTTPException(422, str(e)) from e
    verb = "Approved" if r.decision == "approved" else "Rejected"
    res = memory_hooks.action(
        s, "review", user.email, f"{verb} library entry {entry_id} ({before['model_family']})",
        action=f"library_{r.decision}",
        detail={"entry": entry_id, "decision": r.decision, "why": r.why.strip(), "method": "human",
                "was": before["status"], "file": f"library/entries/{entry_id}/entry.yaml"})
    return {**d, "episode": res["episode"], "asks": res["asks"]}


@router.get("/controllers")
def controllers() -> dict:
    return {"controllers": lib.controllers(km=knowledge_model())}
