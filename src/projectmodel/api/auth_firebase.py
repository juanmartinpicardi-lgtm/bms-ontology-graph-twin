"""Firebase email + password login (PM_AUTH=firebase): who may use the app, the session cookie, and the access log.

How a person gets in:
    1. An admin invites them (admin.py) and gets a set-password link to send them by hand. Neither the app nor
       Firebase ever sends an email: the link is made with returnOobLink, which sends nothing.
    2. The link is short (<app>/i/XXXX-XXXX, make_short_link). On that page they choose a password, which the browser
       sets with Firebase directly. That proves they own the address (the email becomes verified). A forgotten
       password: the admin makes a new link (New password link).
    3. On the login screen (web/src/auth) the browser signs in with Firebase and posts the ID token here
       (POST /api/auth/session). We check it and set our own cookie: `pm_session`, httpOnly, Secure, SameSite=Lax,
       signed with PM_SESSION_KEY, good for SESSION_S. The Python Admin SDK can't make Firebase session cookies for
       tenant users, so the cookie is ours. Live streams and direct /api links carry it like any cookie.
    4. Every API request checks the cookie (auth.current_user -> user_from_request), then the account itself, at most
       CHECK_S old: deleted, disabled, signed out everywhere (revoked), unverified or outside the allowed domains is
       refused. "Disable" in the admin page clears that cache, so it takes effect on the next request.

Who may use it: a verified email on exactly @honeywell.com or @buildings.honeywell.com (allowed_email).
Who is admin: decided here, never by the browser: the custom claim admin=true AND the email ADMIN_EMAIL (is_admin).

Isolation: users live in their own Identity Platform tenant (PM_FIREBASE_TENANT); the log and profiles in their own
Firestore database `projectmodel` (PM_FIRESTORE_DB). Nothing here touches project-level users or other databases.

Environment:
    PM_FIREBASE_TENANT     the tenant id (infra/setup_firebase.sh prints it)
    PM_FIREBASE_API_KEY    the project's web API key (public; the browser needs it to sign in)
    PM_FIREBASE_AUTH_DOMAIN  default <project>.firebaseapp.com
    PM_GCP_PROJECT         the project
    PM_SESSION_KEY         the cookie's signing key (Secret Manager). Unset: a random key per process, so a restart
                           only makes the browser sign in again silently.
    PM_SESSION_HOURS       the cookie's life, default 2; the browser renews it each time Firebase refreshes its token
    PM_COOKIE_SECURE=0     only for a local run over plain http without localhost
    FIREBASE_AUTH_EMULATOR_HOST, FIRESTORE_EMULATOR_HOST  local emulators (the SDKs read them themselves)

Routes (public, they are how one signs in):
    GET  /api/auth/config      which login the app uses, and the browser's Firebase settings
    POST /api/auth/session     {idToken} -> the cookie
    POST /api/auth/logout      clears the cookie
    GET  /api/auth/link/{code}       a short set-password link: whose it is, and Firebase's code (throttled per address)
    POST /api/auth/link/{code}/done  the password is set: the short link is used up
    POST /api/auth/access-request    a person asks for access; the admin answers on the Admin page (api/access.py)
Signed in:
    POST /api/auth/page-view   {path}: one access-log line per page the web app opens
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import logging
import os
import secrets
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Protocol

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from .auth import User, current_user, mode

log = logging.getLogger("projectmodel.auth")

COOKIE = "pm_session"
ALLOWED_DOMAINS = ("honeywell.com", "buildings.honeywell.com")
ADMIN_EMAIL = "juan_martin@buildings.honeywell.com"
CHECK_S = 60.0  # how old a looked-up account may be before we ask Firebase again
ACTIONS = ("login", "page_view", "user_invited", "user_disabled", "user_enabled", "user_removed", "password_link_created",
           "password_set", "access_requested", "access_question", "access_declined", "access_reopened")
LINK_S = 55 * 60  # a short link lives a little less than Firebase's own code (about an hour)
CODE_ALPHABET = "23456789ABCDEFGHJKMNPQRSTUVWXYZ"  # no 0/O, 1/I/L: easy to read aloud and to type
CODE_LEN = 8  # shown as XXXX-XXXX; 31^8 is about 8.5e11, with LINK_S and LOOKUPS_PER_IP that is out of reach


def session_s() -> int:
    try:
        return max(300, int(float(os.environ.get("PM_SESSION_HOURS", "2")) * 3600))
    except ValueError:
        return 7200


# --- who may use it, who is admin ------------------------------------------------------------------------------------

def allowed_email(email: str | None) -> bool:
    """Exactly @honeywell.com or @buildings.honeywell.com: not a lookalike, not another subdomain."""
    e = (email or "").strip().lower()
    if e.count("@") != 1:
        return False
    local, domain = e.split("@")
    return bool(local) and domain in ALLOWED_DOMAINS and not any(c.isspace() for c in e)


def is_admin(email: str | None, claims: dict | None) -> bool:
    """The custom claim admin=true (set only by infra/setup_firebase.sh) AND the one admin address."""
    return (claims or {}).get("admin") is True and (email or "").strip().lower() == ADMIN_EMAIL


def name_of(email: str) -> str:
    local = email.split("@", 1)[0]
    return " ".join(w.capitalize() for w in local.replace("_", ".").split(".") if w) or email


# --- the account directory (Firebase Auth, one tenant) ------------------------------------------------------------------

@dataclass
class Account:
    uid: str
    email: str
    name: str = ""
    email_verified: bool = False
    disabled: bool = False
    claims: dict = field(default_factory=dict)
    valid_after: float = 0.0  # seconds; sessions issued before this were revoked
    created: float = 0.0
    last_sign_in: float = 0.0
    has_password: bool = False

    @property
    def admin(self) -> bool:
        return is_admin(self.email, self.claims)


class Directory(Protocol):
    def verify_id_token(self, token: str) -> dict: ...
    def get(self, uid: str) -> Account | None: ...
    def by_email(self, email: str) -> Account | None: ...
    def list(self) -> list[Account]: ...
    def invite(self, email: str, name: str) -> Account: ...
    def set_disabled(self, uid: str, disabled: bool) -> None: ...
    def revoke(self, uid: str) -> None: ...
    def delete(self, uid: str) -> None: ...
    def reset_link(self, email: str) -> str: ...  # makes a link only; never sends an email


class FirebaseDirectory:
    """The tenant's users through the Firebase Admin SDK (tenant-scoped client: it can't see project-level users)."""

    def __init__(self, project: str, tenant: str, api_key: str = ""):
        import firebase_admin
        from firebase_admin import tenant_mgt
        if not tenant:
            raise RuntimeError("PM_FIREBASE_TENANT is not set (infra/setup_firebase.sh prints it).")
        try:
            self.app = firebase_admin.get_app("projectmodel")
        except ValueError:
            self.app = firebase_admin.initialize_app(options={"projectId": project}, name="projectmodel")
        self.project, self.tenant, self.api_key = project, tenant, api_key
        self.client = tenant_mgt.auth_for_tenant(tenant, app=self.app)

    @staticmethod
    def _account(r) -> Account:
        meta = r.user_metadata
        return Account(
            uid=r.uid, email=(r.email or "").lower(), name=r.display_name or "", email_verified=bool(r.email_verified),
            disabled=bool(r.disabled), claims=dict(r.custom_claims or {}),
            valid_after=(r.tokens_valid_after_timestamp or 0) / 1000,
            created=(meta.creation_timestamp or 0) / 1000 if meta else 0,
            last_sign_in=(meta.last_sign_in_timestamp or 0) / 1000 if meta else 0,
            has_password=any(p.provider_id == "password" for p in (r.provider_data or [])))

    def verify_id_token(self, token: str) -> dict:
        return self.client.verify_id_token(token, check_revoked=True)

    def get(self, uid: str) -> Account | None:
        from firebase_admin import auth
        try:
            return self._account(self.client.get_user(uid))
        except auth.UserNotFoundError:
            return None

    def by_email(self, email: str) -> Account | None:
        from firebase_admin import auth
        try:
            return self._account(self.client.get_user_by_email(email))
        except auth.UserNotFoundError:
            return None

    def list(self) -> list[Account]:
        return [self._account(u) for u in self.client.list_users().iterate_all()]

    def invite(self, email: str, name: str) -> Account:
        # no password: the person sets it through the link, which also verifies the address
        return self._account(self.client.create_user(email=email, display_name=name, email_verified=False))

    def set_disabled(self, uid: str, disabled: bool) -> None:
        self.client.update_user(uid, disabled=disabled)

    def revoke(self, uid: str) -> None:
        self.client.revoke_refresh_tokens(uid)

    def delete(self, uid: str) -> None:
        self.client.delete_user(uid)

    def reset_link(self, email: str) -> str:
        # The Admin SDK asks for the link back (returnOobLink): Firebase sends no email. The link works once and
        # expires after Firebase's default of about an hour.
        return self.client.generate_password_reset_link(email)


# --- the access log and profiles (Firestore database `projectmodel`) ---------------------------------------------------

class Audit(Protocol):
    def log(self, entry: dict) -> None: ...
    def profile(self, uid: str) -> dict | None: ...
    def set_profile(self, uid: str, data: dict) -> None: ...  # merges
    def profiles(self) -> dict[str, dict]: ...
    def logs(self, since: datetime | None, until: datetime | None, limit: int) -> list[dict]: ...  # newest first
    # short set-password links (collection inviteLinks, keyed by a hash of the code, never the code itself)
    def link(self, key: str) -> dict | None: ...
    def set_link(self, key: str, data: dict) -> None: ...  # merges
    def links_for(self, uid: str) -> dict[str, dict]: ...
    # people asking for access (collection accessRequests, api/access.py)
    def request(self, rid: str) -> dict | None: ...
    def set_request(self, rid: str, data: dict) -> None: ...  # merges
    def requests(self) -> dict[str, dict]: ...
    def delete_request(self, rid: str) -> None: ...


def _plain(d: dict) -> dict:
    return {k: (v.isoformat() if isinstance(v, datetime) else v) for k, v in d.items()}


class FirestoreAudit:
    def __init__(self, project: str, database: str = "projectmodel"):
        from google.cloud import firestore
        self.db = firestore.Client(project=project or None, database=database)

    def log(self, entry: dict) -> None:
        self.db.collection("accessLogs").add(entry)

    def profile(self, uid: str) -> dict | None:
        snap = self.db.collection("users").document(uid).get()
        return _plain(snap.to_dict()) if snap.exists else None

    def set_profile(self, uid: str, data: dict) -> None:
        self.db.collection("users").document(uid).set(data, merge=True)

    def profiles(self) -> dict[str, dict]:
        return {s.id: _plain(s.to_dict()) for s in self.db.collection("users").stream()}

    def logs(self, since, until, limit) -> list[dict]:
        from google.cloud import firestore
        q = self.db.collection("accessLogs")
        if since:
            q = q.where(filter=firestore.FieldFilter("timestamp", ">=", since))
        if until:
            q = q.where(filter=firestore.FieldFilter("timestamp", "<", until))
        q = q.order_by("timestamp", direction=firestore.Query.DESCENDING).limit(limit)
        return [{"id": s.id, **_plain(s.to_dict())} for s in q.stream()]

    def link(self, key: str) -> dict | None:
        snap = self.db.collection("inviteLinks").document(key).get()
        return snap.to_dict() if snap.exists else None

    def set_link(self, key: str, data: dict) -> None:
        self.db.collection("inviteLinks").document(key).set(data, merge=True)

    def links_for(self, uid: str) -> dict[str, dict]:
        from google.cloud import firestore
        q = self.db.collection("inviteLinks").where(filter=firestore.FieldFilter("uid", "==", uid))
        return {s.id: s.to_dict() for s in q.stream()}

    def request(self, rid: str) -> dict | None:
        snap = self.db.collection("accessRequests").document(rid).get()
        return snap.to_dict() if snap.exists else None

    def set_request(self, rid: str, data: dict) -> None:
        self.db.collection("accessRequests").document(rid).set(data, merge=True)

    def requests(self) -> dict[str, dict]:
        return {s.id: s.to_dict() for s in self.db.collection("accessRequests").stream()}

    def delete_request(self, rid: str) -> None:
        self.db.collection("accessRequests").document(rid).delete()


class MemoryAudit:
    """The same, in memory: the tests, and a local run against the Auth emulator without Firestore."""

    def __init__(self):
        self.entries: list[dict] = []
        self.users: dict[str, dict] = {}
        self.links: dict[str, dict] = {}
        self.asked: dict[str, dict] = {}
        self._lock = threading.Lock()

    def request(self, rid: str) -> dict | None:
        return dict(self.asked[rid]) if rid in self.asked else None

    def set_request(self, rid: str, data: dict) -> None:
        with self._lock:
            self.asked.setdefault(rid, {}).update(data)

    def requests(self) -> dict[str, dict]:
        return {k: dict(v) for k, v in self.asked.items()}

    def delete_request(self, rid: str) -> None:
        with self._lock:
            self.asked.pop(rid, None)

    def link(self, key: str) -> dict | None:
        return dict(self.links[key]) if key in self.links else None

    def set_link(self, key: str, data: dict) -> None:
        with self._lock:
            self.links.setdefault(key, {}).update(data)

    def links_for(self, uid: str) -> dict[str, dict]:
        return {k: dict(v) for k, v in self.links.items() if v.get("uid") == uid}

    def log(self, entry: dict) -> None:
        with self._lock:
            self.entries.append({"id": f"log{len(self.entries) + 1}", **entry})

    def profile(self, uid: str) -> dict | None:
        p = self.users.get(uid)
        return _plain(p) if p else None

    def set_profile(self, uid: str, data: dict) -> None:
        with self._lock:
            self.users.setdefault(uid, {}).update(data)

    def profiles(self) -> dict[str, dict]:
        return {k: _plain(v) for k, v in self.users.items()}

    def logs(self, since, until, limit) -> list[dict]:
        out = [e for e in self.entries if (not since or e["timestamp"] >= since) and (not until or e["timestamp"] < until)]
        return [_plain(e) for e in sorted(out, key=lambda e: e["timestamp"], reverse=True)[:limit]]


# --- the services, built once from the environment (tests hand in fakes with use()) ------------------------------------

@dataclass
class Services:
    directory: Directory
    audit: Audit


_services: Services | None = None
_build_lock = threading.Lock()


def project_id() -> str:
    return os.environ.get("PM_GCP_PROJECT") or os.environ.get("GOOGLE_CLOUD_PROJECT", "")


def services() -> Services:
    global _services
    if _services is None:
        with _build_lock:
            if _services is None:
                p = project_id()
                audit: Audit = MemoryAudit() if os.environ.get("PM_AUDIT") == "memory" else FirestoreAudit(
                    p, os.environ.get("PM_FIRESTORE_DB", "projectmodel"))
                _services = Services(FirebaseDirectory(p, os.environ.get("PM_FIREBASE_TENANT", ""),
                                                       os.environ.get("PM_FIREBASE_API_KEY", "")), audit)
    return _services


def use(directory: Directory | None, audit: Audit | None = None) -> None:
    """Tests: put fakes in place (None: back to the environment's)."""
    global _services
    _services = Services(directory, audit or MemoryAudit()) if directory else None
    _cache.clear()


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def record(action: str, user: User | None, request: Request | None = None, *, page: str | None = None,
           target: str | None = None, asker: tuple[str, str] | None = None) -> None:
    """One line in accessLogs. Written by the server only, under the verified user. A failure to write is logged,
    not shown: losing one log line must not lock the app. `asker` (email, name): a person with no account yet, who
    asked for access; the line says so by its action, and the address is what they typed, not a verified one."""
    assert action in ACTIONS, action
    if user is None and asker:
        user = User(asker[0], asker[1], "firebase")
    entry = {"uid": user.uid if user else "", "email": user.email if user else "", "username": user.name if user else "",
             "action": action, "pagePath": page, "targetEmail": target,
             "userAgent": (request.headers.get("user-agent", "") if request else "")[:300], "timestamp": now_utc()}
    try:
        services().audit.log(entry)
    except Exception:  # noqa: BLE001
        log.exception("writing the access log failed (%s)", action)


# --- the cookie ----------------------------------------------------------------------------------------------------------

_random_key = secrets.token_bytes(32)


def _key() -> bytes:
    k = os.environ.get("PM_SESSION_KEY", "")
    return k.encode() if k else _random_key


def _b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def _unb64(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def make_cookie(uid: str, email: str, now: float | None = None) -> str:
    t = time.time() if now is None else now
    body = _b64(json.dumps({"u": uid, "e": email, "iat": round(t, 3), "exp": int(t + session_s())},
                           separators=(",", ":")).encode())
    return f"{body}.{_b64(hmac.new(_key(), body.encode(), hashlib.sha256).digest())}"


def read_cookie(raw: str, now: float | None = None) -> dict | None:
    """The cookie's contents if it is ours, unaltered and not expired, else None."""
    try:
        body, sig = raw.split(".")
        want = _b64(hmac.new(_key(), body.encode(), hashlib.sha256).digest())
        if not hmac.compare_digest(sig, want):
            return None
        data = json.loads(_unb64(body))
        if not isinstance(data, dict) or not data.get("u") or float(data.get("exp", 0)) <= (now or time.time()):
            return None
        return data
    except Exception:  # noqa: BLE001 - anything malformed is simply not a session
        return None


def _secure() -> bool:
    return os.environ.get("PM_COOKIE_SECURE", "1") != "0"


def set_cookie(response: Response, value: str) -> None:
    response.set_cookie(COOKIE, value, max_age=session_s(), httponly=True, secure=_secure(), samesite="lax", path="/")


def clear_cookie(response: Response) -> None:
    response.delete_cookie(COOKIE, httponly=True, secure=_secure(), samesite="lax", path="/")


# --- the check on every request ------------------------------------------------------------------------------------------

_cache: dict[str, tuple[float, Account | None]] = {}


def account(uid: str) -> Account | None:
    hit = _cache.get(uid)
    if hit and time.time() - hit[0] < CHECK_S:
        return hit[1]
    acc = services().directory.get(uid)
    _cache[uid] = (time.time(), acc)
    return acc


def forget(uid: str) -> None:
    """After an admin changes an account: the next request looks it up again."""
    _cache.pop(uid, None)


def refuse(status: int, why: str) -> HTTPException:
    return HTTPException(status, why)


def check_account(acc: Account | None, issued: float = 0.0) -> None:
    if acc is None:
        raise refuse(401, "This account no longer exists.")
    if acc.disabled:
        raise refuse(401, "This account is disabled. Ask the admin.")
    if acc.valid_after and acc.valid_after > issued:
        raise refuse(401, "You were signed out. Sign in again.")
    if not allowed_email(acc.email):
        raise refuse(403, "Only @honeywell.com and @buildings.honeywell.com addresses can use this app.")
    if not acc.email_verified:
        raise refuse(403, "Set your password from the link the admin sent you first.")


def user_from_request(request: Request) -> User:
    raw = request.cookies.get(COOKIE, "")
    if not raw:
        raise refuse(401, "Sign in first.")
    data = read_cookie(raw)
    if data is None:
        raise refuse(401, "Your sign-in has ended. Sign in again.")
    acc = account(data["u"])
    check_account(acc, float(data.get("iat", 0)))
    return User(acc.email, acc.name or name_of(acc.email), "firebase", acc.uid, acc.admin)


# --- short set-password links ------------------------------------------------------------------------------------------
# Firebase's own link is about 250 characters. The admin gets <app>/i/XXXX-XXXX instead: the server keeps Firebase's
# one-time code under a hash of the short code, for LINK_S, for one use. The page at /i/<code> (web/src/auth/SetPassword)
# asks for it, sets the password with Firebase in the browser (the password never reaches our server), then says done.

def new_code() -> str:
    return "".join(secrets.choice(CODE_ALPHABET) for _ in range(CODE_LEN))


def pretty(code: str) -> str:
    return f"{code[:4]}-{code[4:]}"


def normalize(code: str) -> str:
    """What a person might type or paste: lower case, dashes, spaces."""
    return "".join(ch for ch in (code or "").upper() if ch.isalnum())


def link_key(code: str) -> str:
    return hashlib.sha256(normalize(code).encode()).hexdigest()


def public_url(request: Request | None) -> str:
    base = os.environ.get("PM_PUBLIC_URL", "").rstrip("/")
    if base or request is None:
        return base
    host = request.headers.get("x-forwarded-host") or request.headers.get("host") or request.url.netloc
    local = host.split(":")[0] in ("localhost", "127.0.0.1", "[::1]")
    proto = request.headers.get("x-forwarded-proto") or ("http" if local else "https")
    return f"{proto.split(',')[0].strip()}://{host}"


def make_short_link(acc: Account, request: Request | None, made_by: str) -> dict:
    """A fresh Firebase set-password code (nothing is emailed) behind a short code. Older unused short links for the
    same person stop working, so only the newest one the admin sent is live."""
    from urllib.parse import parse_qs, urlparse
    svc = services()
    long = svc.directory.reset_link(acc.email)
    oob = (parse_qs(urlparse(long).query).get("oobCode") or [""])[0]
    if not oob:
        raise RuntimeError("Firebase returned a link without a code.")
    now = time.time()
    for key, old in svc.audit.links_for(acc.uid).items():
        if not old.get("usedAt") and not old.get("replacedAt"):
            svc.audit.set_link(key, {"replacedAt": now})
    code = new_code()
    svc.audit.set_link(link_key(code), {"uid": acc.uid, "email": acc.email, "name": acc.name, "oobCode": oob,
                                        "createdAt": now, "expiresAt": now + LINK_S, "madeBy": made_by})
    return {"link": f"{public_url(request)}/i/{pretty(code)}", "code": pretty(code),
            "expiresAt": datetime.fromtimestamp(now + LINK_S, timezone.utc).isoformat()}


_lookups: dict[str, list[float]] = {}
LOOKUPS_PER_IP = 30  # tries per 10 minutes per address, right or wrong; a person needs two or three


def _throttle(request: Request) -> None:
    ip = (request.headers.get("x-forwarded-for") or (request.client.host if request.client else "") or "?").split(",")[0].strip()
    now = time.time()
    hits = [t for t in _lookups.get(ip, []) if now - t < 600] + [now]
    _lookups[ip] = hits
    if len(hits) > LOOKUPS_PER_IP:
        raise refuse(429, "Too many tries. Wait ten minutes, or ask the admin for a new link.")


def live_link(code: str) -> tuple[str, dict]:
    key = link_key(code)
    data = services().audit.link(key) if len(normalize(code)) == CODE_LEN else None
    if not data:
        raise refuse(404, "This link isn't one we know. Check it, or ask the admin for a new one.")
    if data.get("usedAt"):
        raise refuse(410, "This link was already used. Sign in with your password, or ask the admin for a new link.")
    if data.get("replacedAt"):
        raise refuse(410, "The admin made a newer link for you; use that one.")
    if float(data.get("expiresAt", 0)) <= time.time():
        raise refuse(410, "This link has expired. Ask the admin for a new one.")
    return key, data


# --- routes --------------------------------------------------------------------------------------------------------------

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.get("/config")
def config() -> dict:
    m = mode()
    if m != "firebase":
        return {"mode": m}
    p = project_id()
    return {"mode": m, "apiKey": os.environ.get("PM_FIREBASE_API_KEY", ""),
            "authDomain": os.environ.get("PM_FIREBASE_AUTH_DOMAIN") or (f"{p}.firebaseapp.com" if p else ""),
            "projectId": p, "tenantId": os.environ.get("PM_FIREBASE_TENANT", ""),
            "emulator": os.environ.get("FIREBASE_AUTH_EMULATOR_HOST") or None}


class SessionIn(BaseModel):
    idToken: str


@router.post("/session")
def session(b: SessionIn, request: Request, response: Response) -> dict:
    """A fresh Firebase ID token in, our cookie out. Called at sign-in, on each page load and each token refresh."""
    if mode() != "firebase":
        raise HTTPException(404, "Firebase login is off (PM_AUTH).")
    svc = services()
    try:
        claims = svc.directory.verify_id_token(b.idToken)
    except Exception as e:  # noqa: BLE001 - expired, revoked, another tenant or not a token at all: a refusal
        raise refuse(401, f"The sign-in did not check out ({type(e).__name__}). Sign in again.") from e
    if (claims.get("firebase") or {}).get("sign_in_provider") not in (None, "password"):
        raise refuse(401, "Sign in with your email and password.")
    acc = svc.directory.get(claims.get("uid") or claims.get("sub", ""))
    _cache.pop(acc.uid if acc else "", None)
    check_account(acc, time.time())  # revocation: verify_id_token(check_revoked=True) has just checked it
    if (claims.get("email") or "").lower() != acc.email:
        raise refuse(401, "The sign-in did not check out (email). Sign in again.")
    user = User(acc.email, acc.name or name_of(acc.email), "firebase", acc.uid, acc.admin)
    set_cookie(response, make_cookie(acc.uid, acc.email))

    # one "login" line per real sign-in (a new auth_time), not per page load or token refresh
    auth_time = int(claims.get("auth_time") or 0)
    try:
        prof = svc.audit.profile(acc.uid) or {}
        update: dict[str, Any] = {"email": acc.email, "username": user.name, "role": "admin" if acc.admin else "user",
                                  "status": "active"}
        if not prof.get("createdAt"):
            update["createdAt"] = now_utc()
        if prof.get("lastAuthTime") != auth_time:
            update["lastAuthTime"] = auth_time
            update["lastLoginAt"] = now_utc()
            record("login", user, request)
        svc.audit.set_profile(acc.uid, update)
    except Exception:  # noqa: BLE001
        log.exception("updating the profile after sign-in failed")
    return user.to_dict()


@router.get("/link/{code}")
def link_info(code: str, request: Request) -> dict:
    """The page at /i/<code>: whose link it is, and Firebase's one-time code so the browser can set the password."""
    if mode() != "firebase":
        raise HTTPException(404, "Firebase login is off (PM_AUTH).")
    _throttle(request)
    _, data = live_link(code)
    return {"email": data["email"], "name": data.get("name") or name_of(data["email"]), "oobCode": data["oobCode"],
            "expiresAt": datetime.fromtimestamp(float(data["expiresAt"]), timezone.utc).isoformat()}


@router.post("/link/{code}/done")
def link_done(code: str, request: Request) -> dict:
    """The browser set the password with Firebase: the short link is used up, and the log says so."""
    if mode() != "firebase":
        raise HTTPException(404, "Firebase login is off (PM_AUTH).")
    _throttle(request)
    key, data = live_link(code)
    svc = services()
    svc.audit.set_link(key, {"usedAt": time.time()})
    acc = svc.directory.get(data["uid"])
    if acc is not None:
        forget(acc.uid)
        record("password_set", User(acc.email, acc.name or name_of(acc.email), "firebase", acc.uid, acc.admin), request)
    return {"ok": True}


@router.post("/logout")
def logout(response: Response) -> dict:
    clear_cookie(response)
    return {"ok": True}


class PageView(BaseModel):
    path: str


@router.post("/page-view")
def page_view(b: PageView, request: Request, user: User = Depends(current_user)) -> dict:
    if mode() != "firebase":
        return {"ok": True, "logged": False}
    record("page_view", user, request, page=b.path[:300])
    return {"ok": True, "logged": True}


def install(app: FastAPI) -> None:
    """main.py's one call: the sign-in routes, the admin routes, and the API's own reference (Swagger, ReDoc, the
    OpenAPI schema, wherever main.py puts them) locked like the API."""
    from . import access, admin
    app.include_router(router)
    app.include_router(access.router)  # asking for access: public, like the sign-in routes
    app.include_router(admin.router)  # admin only: the router itself depends on admin.admin_user
    locked = {u for u in (app.docs_url, app.redoc_url, app.openapi_url, app.swagger_ui_oauth2_redirect_url) if u}

    @app.middleware("http")
    async def lock_docs(request: Request, call_next):
        if mode() == "firebase" and request.url.path in locked:
            try:
                user_from_request(request)
            except HTTPException as e:
                return JSONResponse({"detail": e.detail}, status_code=e.status_code)
        return await call_next(request)
