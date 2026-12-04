"""“Come build with us”, for someone who already has access: a couple of lines on how they would like to help, and
the ways they tick. The page is the one a person sees when asking for access (web/src/auth/Join.tsx), with a note in
place of the email (web/src/pages/Collaborate.tsx).

One offer per person: sending again replaces it, and it is New for the admin again. The admin is the feedback
inbox's (feedback.is_admin): with the Firebase login, the one admin; on a local run, the person at the keyboard.
No email is sent: the admin's answer and where the offer stands show on the person's page.

    GET    /api/collab            my offer, if any; the ways to tick; whether I see everyone's; how many are new
    POST   /api/collab            {note, ways?}: send it, or change it
    DELETE /api/collab            take it back
    GET    /api/collab/inbox      (admin) every offer, newest first, with the counts by status and by way
    POST   /api/collab/{id}       (admin) {status?, reply?}: where it stands, and an answer
"""
from __future__ import annotations

import json
import secrets

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from ..db.store import Store
from .auth import User, current_user
from .deps import store
from .feedback import inbox_user, is_admin

router = APIRouter(prefix="/api/collab", tags=["collab"])

STATUSES = ("New", "Seen", "In touch", "Not now")
WAYS = {"job": "Test it on a real job", "rules": "Share naming rules or templates", "interview": "Give an interview",
        "build": "Help build it"}
NOTE_LEN, REPLY_LEN = 1000, 1000


def _out(r) -> dict:
    return {"id": r["id"], "person": r["person"], "name": r["name"], "note": r["note"],
            "ways": [w for w in json.loads(r["ways"]) if w in WAYS], "status": r["status"], "reply": r["reply"],
            "created_at": r["created_at"], "updated_at": r["updated_at"]}


def _mine(s: Store, email: str) -> dict | None:
    r = s.conn.execute("SELECT * FROM collab WHERE person = ?", (email,)).fetchone()
    return _out(r) if r is not None else None


def _all(s: Store) -> list[dict]:
    return [_out(r) for r in s.conn.execute("SELECT * FROM collab ORDER BY updated_at DESC, id DESC").fetchall()]


class Offer(BaseModel):
    note: str
    ways: list[str] = Field(default_factory=list)


class Answer(BaseModel):
    status: str | None = None
    reply: str | None = None


@router.get("")
def my_offer(s: Store = Depends(store), user: User = Depends(current_user)) -> dict:
    admin = is_admin(user)
    return {"mine": _mine(s, user.email), "ways": WAYS, "admin": admin,
            "new": sum(1 for o in _all(s) if o["status"] == "New") if admin else 0}


@router.post("")
def offer(b: Offer, s: Store = Depends(store), user: User = Depends(current_user)) -> dict:
    note = b.note.strip()[:NOTE_LEN]
    if not note:
        raise HTTPException(422, "Write a line or two on how you'd like to help.")
    ways = json.dumps([w for w in dict.fromkeys(b.ways) if w in WAYS])
    with s.conn:
        if _mine(s, user.email):
            s.conn.execute("UPDATE collab SET note = ?, ways = ?, name = ?, status = 'New', updated_at = datetime('now')"
                           " WHERE person = ?", (note, ways, user.name, user.email))
        else:
            s.conn.execute("INSERT INTO collab (id, person, name, note, ways) VALUES (?, ?, ?, ?, ?)",
                           (f"cb-{secrets.token_hex(6)}", user.email, user.name, note, ways))
    return _mine(s, user.email)


@router.delete("")
def take_back(s: Store = Depends(store), user: User = Depends(current_user)) -> dict:
    with s.conn:
        s.conn.execute("DELETE FROM collab WHERE person = ?", (user.email,))
    return {"ok": True}


@router.get("/inbox")
def inbox(s: Store = Depends(store), user: User = Depends(inbox_user)) -> dict:
    offers = _all(s)
    return {"offers": offers, "statuses": list(STATUSES), "ways": WAYS,
            "counts": {st: sum(1 for o in offers if o["status"] == st) for st in STATUSES},
            "by_way": {w: sum(1 for o in offers if w in o["ways"]) for w in WAYS}}


@router.post("/{oid}")
def answer(oid: str, b: Answer, s: Store = Depends(store), user: User = Depends(inbox_user)) -> dict:
    r = s.conn.execute("SELECT * FROM collab WHERE id = ?", (oid,)).fetchone()
    if r is None:
        raise HTTPException(404, "No such offer. They may have taken it back.")
    if b.status is not None and b.status not in STATUSES:
        raise HTTPException(422, f"status is one of: {', '.join(STATUSES)}")
    status = b.status or r["status"]
    reply = r["reply"] if b.reply is None else b.reply.strip()[:REPLY_LEN]
    with s.conn:  # updated_at stays the person's: the list keeps its order when the admin answers
        s.conn.execute("UPDATE collab SET status = ?, reply = ? WHERE id = ?", (status, reply, oid))
    return _out(s.conn.execute("SELECT * FROM collab WHERE id = ?", (oid,)).fetchone())
