"""The admin page's API (PM_AUTH=firebase only): invite people, list them, disable, enable, remove; read the access log.

Only the admin gets here (admin_user: the custom claim AND the admin address, auth_firebase.is_admin). Every change
is one line in the access log, and the admin can't disable or remove their own account.

No email is ever sent, by the app or by Firebase. An invite and "New password link" return a short set-password link
(<app>/i/XXXX-XXXX, auth_firebase.make_short_link) that the admin copies and sends by hand. It works once, expires
in 55 minutes, and a newer link for the same person replaces it; the admin can make a new one at any time.

A refusal from Firebase comes back as a sentence the page can show (_firebase), never as a bare 500.

    GET    /api/admin/users                    the tenant's accounts with their profiles
    POST   /api/admin/users                    {email, name}: invite (@honeywell.com or @buildings.honeywell.com)
    POST   /api/admin/users/{uid}/link         a new set-password link (also for a forgotten password)
    POST   /api/admin/users/{uid}/disable      signed out at once, can't sign in
    POST   /api/admin/users/{uid}/enable
    DELETE /api/admin/users/{uid}?confirm=<their email>   remove; the profile stays, marked removed, for the log
    GET    /api/admin/logs?email=&action=&since=&until=&q=&limit=   the access log, newest first

People asking for access (api/access.py is their side):
    GET    /api/admin/requests                 who asked, newest first, with the counts the page and the bell show
    POST   /api/admin/requests/{id}/approve    what Invite does: the account, and the link to send by hand
    POST   /api/admin/requests/{id}/question   {text}: a question the person sees on their request page
    POST   /api/admin/requests/{id}/decline
    POST   /api/admin/requests/{id}/reopen     undo: a declined request waits again; an approval is taken back while
                                               the person has not set a password (their account is removed)
"""
from __future__ import annotations

import logging
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel

from . import access
from . import auth_firebase as fb
from .auth import User, current_user, mode


def admin_user(user: User = Depends(current_user)) -> User:
    if mode() != "firebase":
        raise HTTPException(404, "The admin page needs the Firebase login (PM_AUTH=firebase).")
    if not user.admin:
        raise HTTPException(403, "Only the admin can do this.")
    return user


router = APIRouter(prefix="/api/admin", tags=["admin"], dependencies=[Depends(admin_user)])
log = logging.getLogger("projectmodel.admin")


@contextmanager
def _firebase(what: str):
    """Firebase saying no (a missing permission, a quota, the network) as a sentence for the admin page."""
    try:
        yield
    except HTTPException:
        raise
    except Exception as e:  # noqa: BLE001
        log.exception("Firebase refused: %s", what)
        hint = " The app's service account is missing a permission (see infra/setup_firebase.sh, step 7)." \
            if "Permission" in type(e).__name__ or "PERMISSION" in str(e) else ""
        raise HTTPException(502, f"Firebase refused to {what} ({type(e).__name__}).{hint}") from e


def _iso(t: float) -> str | None:
    return datetime.fromtimestamp(t, timezone.utc).isoformat() if t else None


def _row(acc: fb.Account, prof: dict | None) -> dict:
    prof = prof or {}
    status = "disabled" if acc.disabled else "active" if (acc.has_password and acc.email_verified) else "invited"
    return {"uid": acc.uid, "email": acc.email, "name": acc.name or prof.get("username") or fb.name_of(acc.email),
            "role": "admin" if acc.admin else "user", "status": status, "invitedBy": prof.get("invitedBy"),
            "createdAt": prof.get("createdAt") or _iso(acc.created), "lastSignIn": _iso(acc.last_sign_in) if acc.has_password else None}


@router.get("/users")
def users() -> dict:
    svc = fb.services()
    profiles = svc.audit.profiles()
    with _firebase("list the accounts"):
        accounts = svc.directory.list()
    rows = [_row(a, profiles.get(a.uid)) for a in accounts]
    rows.sort(key=lambda r: (r["role"] != "admin", r["email"]))
    return {"users": rows, "domains": list(fb.ALLOWED_DOMAINS)}


class Invite(BaseModel):
    email: str
    name: str = ""


def _invite(email: str, name: str, request: Request, admin: User) -> dict:
    """A new account without a password, and the set-password link the admin sends by hand (nothing is emailed)."""
    svc = fb.services()
    with _firebase("create the account"):
        acc = svc.directory.invite(email, name)
    svc.audit.set_profile(acc.uid, {"email": email, "username": name, "role": "user", "status": "invited",
                                    "invitedBy": admin.email, "createdAt": fb.now_utc()})
    with _firebase("make the set-password link"):
        short = fb.make_short_link(acc, request, admin.email)  # a link only: nothing is emailed
    fb.record("user_invited", admin, request, target=email)
    return {"user": _row(acc, svc.audit.profile(acc.uid)), **short}


@router.post("/users")
def invite(b: Invite, request: Request, admin: User = Depends(admin_user)) -> dict:
    email = b.email.strip().lower()
    if not fb.allowed_email(email):
        raise HTTPException(400, "Only @honeywell.com and @buildings.honeywell.com addresses can be invited.")
    svc = fb.services()
    with _firebase("look the address up"):
        if svc.directory.by_email(email):
            raise HTTPException(409, f"{email} already has an account. Use New password link if they need a link.")
    return _invite(email, b.name.strip()[:120] or fb.name_of(email), request, admin)


def _target(uid: str, admin: User, what: str) -> fb.Account:
    acc = fb.services().directory.get(uid)
    if acc is None:
        raise HTTPException(404, "No such account.")
    if acc.uid == admin.uid or acc.email == admin.email:
        raise HTTPException(400, f"You can't {what} your own account.")
    return acc


@router.post("/users/{uid}/link")
def password_link(uid: str, request: Request, admin: User = Depends(admin_user)) -> dict:
    """A fresh set-password link for the admin to copy and send by hand (an invite that expired, a forgotten
    password). Nothing is emailed."""
    svc = fb.services()
    with _firebase("look the account up"):
        acc = svc.directory.get(uid)
    if acc is None:
        raise HTTPException(404, "No such account.")
    with _firebase("make the set-password link"):
        short = fb.make_short_link(acc, request, admin.email)
    fb.record("password_link_created", admin, request, target=acc.email)
    return short


@router.post("/users/{uid}/disable")
def disable(uid: str, request: Request, admin: User = Depends(admin_user)) -> dict:
    svc = fb.services()
    acc = _target(uid, admin, "disable")
    with _firebase("disable the account"):
        svc.directory.set_disabled(uid, True)
        svc.directory.revoke(uid)  # signs them out of Firebase too, so the browser can't get a new cookie
    fb.forget(uid)
    svc.audit.set_profile(uid, {"status": "disabled"})
    fb.record("user_disabled", admin, request, target=acc.email)
    return {"ok": True}


@router.post("/users/{uid}/enable")
def enable(uid: str, request: Request, admin: User = Depends(admin_user)) -> dict:
    svc = fb.services()
    acc = _target(uid, admin, "enable")
    with _firebase("enable the account"):
        svc.directory.set_disabled(uid, False)
    fb.forget(uid)
    svc.audit.set_profile(uid, {"status": "active" if acc.has_password else "invited"})
    fb.record("user_enabled", admin, request, target=acc.email)
    return {"ok": True}


@router.delete("/users/{uid}")
def remove(uid: str, request: Request, confirm: str = Query("", description="the account's email, typed again"),
           admin: User = Depends(admin_user)) -> dict:
    svc = fb.services()
    acc = _target(uid, admin, "remove")
    if confirm.strip().lower() != acc.email:
        raise HTTPException(400, f"To remove {acc.email}, confirm by giving that address.")
    with _firebase("remove the account"):
        svc.directory.delete(uid)
    fb.forget(uid)
    svc.audit.set_profile(uid, {"status": "removed", "removedBy": admin.email, "removedAt": fb.now_utc()})
    fb.record("user_removed", admin, request, target=acc.email)
    return {"ok": True}


def _day(s: str | None, end: bool = False) -> datetime | None:
    if not s:
        return None
    try:
        d = datetime.fromisoformat(s)
    except ValueError as e:
        raise HTTPException(400, f"Not a date: {s}") from e
    if d.tzinfo is None:
        d = d.replace(tzinfo=timezone.utc)
    return d + timedelta(days=1) if end and len(s) <= 10 else d  # "until 2026-12-02" includes that day


@router.get("/logs")
def logs(email: str = "", action: str = "", since: str = "", until: str = "", q: str = "",
         limit: int = Query(500, ge=1, le=5000)) -> dict:
    """Filters on person and action, and the search, run here on the newest entries in the date range (up to 5,000),
    so Firestore needs no composite index."""
    if action and action not in fb.ACTIONS:
        raise HTTPException(400, f"Unknown action. One of: {', '.join(fb.ACTIONS)}")
    rows = fb.services().audit.logs(_day(since), _day(until, end=True), 5000)
    scanned = len(rows)
    e, needle = email.strip().lower(), q.strip().lower()
    if e:
        rows = [r for r in rows if (r.get("email") or "").lower() == e]
    if action:
        rows = [r for r in rows if r.get("action") == action]
    if needle:
        rows = [r for r in rows if needle in " ".join(str(r.get(k) or "") for k in
                                                     ("email", "username", "action", "pagePath", "targetEmail", "userAgent")).lower()]
    return {"logs": rows[:limit], "total": len(rows), "scanned": scanned, "actions": list(fb.ACTIONS)}


# --- people asking for access ------------------------------------------------------------------------------------------

WEEK_S = 7 * 86400


def _request_row(rid: str, r: dict, accounts: dict[str, fb.Account]) -> dict:
    acc = accounts.get(r["email"])
    domain = r["email"].split("@")[1]
    return {"id": rid, "ref": r.get("ref") or rid, "email": r["email"], "name": r.get("name") or fb.name_of(r["email"]),
            "note": r.get("note", ""), "status": r.get("status", "waiting"), "createdAt": access.iso(r.get("createdAt")),
            "decidedAt": access.iso(r.get("decidedAt")), "decidedBy": r.get("decidedBy"),
            "question": r.get("question") or None, "answer": r.get("answer") or None,
            "answeredAt": access.iso(r.get("answeredAt")),
            # what the admin should know before answering: the address already has an account, and who else is in
            "account": None if acc is None else ("disabled" if acc.disabled else "active" if acc.has_password else "invited"),
            "sameDomain": sum(1 for e in accounts if e != r["email"] and e.split("@")[1] == domain), "domain": domain}


def _the_request(rid: str) -> dict:
    r = fb.services().audit.request(rid)
    if r is None:
        raise HTTPException(404, "No such request. The person may have asked again; reload the list.")
    return r


@router.get("/requests")
def requests() -> dict:
    svc = fb.services()
    asked = svc.audit.requests()
    with _firebase("list the accounts"):
        accounts = {a.email: a for a in svc.directory.list()}
    rows = [_request_row(rid, r, accounts) for rid, r in asked.items()]
    rows.sort(key=lambda r: (r["status"] != "waiting", -(datetime.fromisoformat(r["createdAt"]).timestamp() if r["createdAt"] else 0)))
    now = datetime.now(timezone.utc).timestamp()
    done = [r for r in asked.values() if r.get("status") in ("approved", "declined") and r.get("decidedAt") and r.get("createdAt")]
    waits = sorted(float(r["decidedAt"]) - float(r["createdAt"]) for r in done)
    return {"requests": rows, "waiting": sum(1 for r in rows if r["status"] == "waiting"),
            "approvedThisWeek": sum(1 for r in asked.values() if r.get("status") == "approved" and now - float(r.get("decidedAt") or 0) < WEEK_S),
            "usualWaitS": round(waits[len(waits) // 2]) if waits else None}


@router.post("/requests/{rid}/approve")
def approve_request(rid: str, request: Request, admin: User = Depends(admin_user)) -> dict:
    """What Invite does, for the person who asked: the account (or, when the address already has one, a fresh link
    for it) and the set-password link to send by hand."""
    import time
    svc = fb.services()
    r = _the_request(rid)
    if r.get("status", "waiting") != "waiting":
        raise HTTPException(409, f"This request is already {r['status']}.")
    email = r["email"]
    if not fb.allowed_email(email):  # checked when they asked; the rule may have changed since
        raise HTTPException(400, "Only @honeywell.com and @buildings.honeywell.com addresses can be invited.")
    with _firebase("look the address up"):
        acc = svc.directory.by_email(email)
    if acc is None:
        out = _invite(email, r.get("name") or fb.name_of(email), request, admin)
        made = True
    else:  # the address already has an account: a new link for it, as New password link does
        with _firebase("make the set-password link"):
            short = fb.make_short_link(acc, request, admin.email)
        fb.record("password_link_created", admin, request, target=email)
        out = {"user": _row(acc, svc.audit.profile(acc.uid)), **short}
        made = False
    update = {"status": "approved", "decidedAt": time.time(), "decidedBy": admin.email, "uid": out["user"]["uid"],
              "madeAccount": made}
    svc.audit.set_request(rid, update)
    now = svc.directory.get(out["user"]["uid"])
    return {**out, "request": _request_row(rid, {**r, **update}, {email: now} if now else {})}


class Question(BaseModel):
    text: str


@router.post("/requests/{rid}/question")
def ask_request(rid: str, b: Question, request: Request, admin: User = Depends(admin_user)) -> dict:
    import time
    r = _the_request(rid)
    if r.get("status", "waiting") != "waiting":
        raise HTTPException(409, f"This request is already {r['status']}.")
    text = b.text.strip()[:500]
    if not text:
        raise HTTPException(422, "Write the question first.")
    fb.services().audit.set_request(rid, {"question": text, "questionAt": time.time(), "answer": "", "answeredAt": None})
    fb.record("access_question", admin, request, target=r["email"])
    return {"ok": True}


@router.post("/requests/{rid}/decline")
def decline_request(rid: str, request: Request, admin: User = Depends(admin_user)) -> dict:
    import time
    r = _the_request(rid)
    if r.get("status", "waiting") != "waiting":
        raise HTTPException(409, f"This request is already {r['status']}.")
    fb.services().audit.set_request(rid, {"status": "declined", "decidedAt": time.time(), "decidedBy": admin.email})
    fb.record("access_declined", admin, request, target=r["email"])
    return {"ok": True}


@router.post("/requests/{rid}/reopen")
def reopen_request(rid: str, request: Request, admin: User = Depends(admin_user)) -> dict:
    """Undo. A declined request waits again. An approval is taken back only while the person has not set a password:
    the account that approving made is removed (never one that existed before)."""
    svc = fb.services()
    r = _the_request(rid)
    status = r.get("status", "waiting")
    if status == "waiting":
        return {"ok": True}
    if status == "approved":
        with _firebase("look the account up"):
            acc = svc.directory.get(r.get("uid") or "")
        if acc is not None and acc.has_password:
            raise HTTPException(409, f"{r['email']} already set a password. Disable or remove them on the People tab.")
        if acc is not None and r.get("madeAccount"):
            if acc.uid == admin.uid:
                raise HTTPException(400, "You can't remove your own account.")
            with _firebase("remove the account"):
                svc.directory.delete(acc.uid)
            fb.forget(acc.uid)
            svc.audit.set_profile(acc.uid, {"status": "removed", "removedBy": admin.email, "removedAt": fb.now_utc()})
            fb.record("user_removed", admin, request, target=r["email"])
    svc.audit.set_request(rid, {"status": "waiting", "decidedAt": None, "decidedBy": None, "uid": None, "madeAccount": None})
    fb.record("access_reopened", admin, request, target=r["email"])
    return {"ok": True}
