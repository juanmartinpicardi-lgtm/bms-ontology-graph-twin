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
"""
from __future__ import annotations

import logging
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel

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


@router.post("/users")
def invite(b: Invite, request: Request, admin: User = Depends(admin_user)) -> dict:
    email = b.email.strip().lower()
    if not fb.allowed_email(email):
        raise HTTPException(400, "Only @honeywell.com and @buildings.honeywell.com addresses can be invited.")
    svc = fb.services()
    with _firebase("look the address up"):
        if svc.directory.by_email(email):
            raise HTTPException(409, f"{email} already has an account. Use New password link if they need a link.")
    name = b.name.strip()[:120] or fb.name_of(email)
    with _firebase("create the account"):
        acc = svc.directory.invite(email, name)
    svc.audit.set_profile(acc.uid, {"email": email, "username": name, "role": "user", "status": "invited",
                                    "invitedBy": admin.email, "createdAt": fb.now_utc()})
    with _firebase("make the set-password link"):
        short = fb.make_short_link(acc, request, admin.email)  # a link only: nothing is emailed
    fb.record("user_invited", admin, request, target=email)
    return {"user": _row(acc, svc.audit.profile(acc.uid)), **short}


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
