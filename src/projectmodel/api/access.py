"""Asking for access (PM_AUTH=firebase): a person with a Honeywell address says who they are and what they would
test; the admin sees it on the Admin page and answers.

Nothing here creates an account or sends anything. Approving a request is the Admin page's Invite, started by the
person instead of the admin (admin.py: approve_request): the admin gets the same set-password link to copy and send
by hand. No email goes out, from the app or from Firebase.

The person's browser keeps a token for their request (in localStorage), so the page can show where it stands. We
keep only the token's hash. The token shows the request back and nothing else: never a link, never an account.

One request per address: asking again for the same address while one waits replaces it (and the older token stops
working). The form never says whether an address already has an account; the admin sees that on the request.

    POST /api/auth/access-request            {email, name, note} -> the request and its token (throttled per address)
    GET  /api/auth/access-request/{token}    where it stands; the admin's question, if any
    POST /api/auth/access-request/{token}    {name?, note?, answer?}: change it, or answer the admin's question,
                                             while it waits
"""
from __future__ import annotations

import hashlib
import secrets
import time
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from . import auth_firebase as fb
from .auth import mode

router = APIRouter(prefix="/api/auth", tags=["auth"])

MAX_WAITING = 200   # more than this waiting: the form says to come back later (a flood, or a very good week)
NAME_LEN, NOTE_LEN = 120, 1000
STATUSES = ("waiting", "approved", "declined")


def _on() -> None:
    if mode() != "firebase":
        raise HTTPException(404, "Firebase login is off (PM_AUTH).")


def token_key(token: str) -> str:
    return hashlib.sha256(token.strip().encode()).hexdigest()


def iso(t: float | None) -> str | None:
    return datetime.fromtimestamp(float(t), timezone.utc).isoformat() if t else None


def by_token(token: str) -> tuple[str, dict]:
    key = token_key(token)
    for rid, r in fb.services().audit.requests().items():
        if r.get("tokenHash") == key:
            return rid, r
    raise fb.refuse(404, "We don't know this request any more. Ask again from this page.")


def public(rid: str, r: dict) -> dict:
    """What the person who asked sees: their own words back, where it stands, and the admin's question."""
    return {"ref": r.get("ref") or rid, "email": r["email"], "name": r.get("name") or fb.name_of(r["email"]),
            "note": r.get("note", ""), "status": r.get("status", "waiting"), "createdAt": iso(r.get("createdAt")),
            "decidedAt": iso(r.get("decidedAt")), "question": r.get("question") or None,
            "answer": r.get("answer") or None}


class Ask(BaseModel):
    email: str
    name: str = ""
    note: str = ""


class Change(BaseModel):
    name: str | None = None
    note: str | None = None
    answer: str | None = None


def _new_ref(taken: set[str]) -> str:
    for _ in range(50):
        ref = "GB-" + "".join(secrets.choice("23456789") for _ in range(4))
        if ref not in taken:
            return ref
    return "GB-" + secrets.token_hex(4).upper()


@router.post("/access-request")
def ask(b: Ask, request: Request) -> dict:
    _on()
    fb._throttle(request)
    email = b.email.strip().lower()
    if not fb.allowed_email(email):
        raise HTTPException(400, "Use your @honeywell.com or @buildings.honeywell.com address.")
    audit = fb.services().audit
    everyone = audit.requests()
    waiting = {rid: r for rid, r in everyone.items() if r.get("status", "waiting") == "waiting"}
    mine = [rid for rid, r in waiting.items() if r.get("email") == email]
    if not mine and len(waiting) >= MAX_WAITING:
        raise HTTPException(429, "A lot of people are waiting right now. Try again tomorrow.")
    for rid in mine:  # asking again replaces the one that waits
        audit.delete_request(rid)
    token = secrets.token_urlsafe(24)
    now = time.time()
    rid = secrets.token_hex(8)
    name = " ".join(b.name.split())[:NAME_LEN] or fb.name_of(email)
    data = {"ref": _new_ref({r.get("ref", "") for r in everyone.values()}), "email": email, "name": name,
            "note": b.note.strip()[:NOTE_LEN], "status": "waiting", "tokenHash": token_key(token), "createdAt": now,
            "updatedAt": now}
    audit.set_request(rid, data)
    fb.record("access_requested", None, request, target=email, asker=(email, name))
    return {"token": token, **public(rid, data)}


@router.get("/access-request/{token}")
def where(token: str, request: Request) -> dict:
    _on()
    fb._throttle(request)
    return public(*by_token(token))


@router.post("/access-request/{token}")
def change(token: str, b: Change, request: Request) -> dict:
    _on()
    fb._throttle(request)
    rid, r = by_token(token)
    if r.get("status", "waiting") != "waiting":
        raise HTTPException(409, "The admin already answered this request, so it can't change.")
    update: dict = {"updatedAt": time.time()}
    if b.name is not None:
        update["name"] = " ".join(b.name.split())[:NAME_LEN] or fb.name_of(r["email"])
    if b.note is not None:
        update["note"] = b.note.strip()[:NOTE_LEN]
    if b.answer is not None and r.get("question"):
        update["answer"] = b.answer.strip()[:NOTE_LEN]
        update["answeredAt"] = time.time()
    audit = fb.services().audit
    audit.set_request(rid, update)
    return public(rid, {**r, **update})
