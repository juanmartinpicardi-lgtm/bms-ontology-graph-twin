"""Firebase email + password login (PM_AUTH=firebase): the domain and admin checks, the cookie, refusal on every
router without it, disabled and revoked accounts, the admin API and the access log. Firebase and Firestore are fakes
(FakeDirectory, MemoryAudit): no network. No email is ever sent: the fake has no way to send one, and neither has
the real directory (test_no_code_sends_email)."""
from __future__ import annotations

import time

import pytest
from fastapi.testclient import TestClient

from projectmodel.api import auth_firebase as fb
from projectmodel.api.main import create_app

ADMIN = fb.ADMIN_EMAIL
USER = "juan-martin.picardi@honeywell.com"


class FakeDirectory:
    """The tenant, in memory. An ID token is "tok:<uid>" (or "tok:<uid>:<auth_time>")."""

    def __init__(self):
        self.users: dict[str, fb.Account] = {}
        self.links: list[str] = []
        self.n = 0

    def add(self, email, *, admin=False, verified=True, password=True, disabled=False, name="") -> fb.Account:
        self.n += 1
        a = fb.Account(uid=f"u{self.n}", email=email, name=name, email_verified=verified, disabled=disabled,
                       claims={"admin": True} if admin else {}, has_password=password, created=time.time())
        self.users[a.uid] = a
        return a

    def verify_id_token(self, token):
        parts = token.split(":")
        if parts[0] != "tok" or parts[1] not in self.users:
            raise ValueError("bad token")
        a = self.users[parts[1]]
        if a.disabled:
            raise ValueError("UserDisabledError")
        return {"uid": a.uid, "email": a.email, "email_verified": a.email_verified,
                "auth_time": int(parts[2]) if len(parts) > 2 else 1000, "firebase": {"sign_in_provider": "password"}}

    def get(self, uid):
        return self.users.get(uid)

    def by_email(self, email):
        return next((a for a in self.users.values() if a.email == email), None)

    def list(self):
        return list(self.users.values())

    def invite(self, email, name):
        return self.add(email, verified=False, password=False, name=name)

    def set_disabled(self, uid, disabled):
        self.users[uid].disabled = disabled

    def revoke(self, uid):
        self.users[uid].valid_after = time.time() + 0.001

    def delete(self, uid):
        del self.users[uid]

    def reset_link(self, email):
        self.links.append(email)
        return f"https://example.firebaseapp.com/__/auth/action?mode=resetPassword&oobCode={len(self.links)}"


@pytest.fixture
def env(monkeypatch, tmp_path):
    monkeypatch.setenv("PM_AUTH", "firebase")
    monkeypatch.setenv("PM_SESSION_KEY", "test-key")
    monkeypatch.setenv("PM_FIREBASE_TENANT", "projectmodel-abc12")
    monkeypatch.setenv("PM_GCP_PROJECT", "demo-project")
    d, audit = FakeDirectory(), fb.MemoryAudit()
    fb.use(d, audit)
    app = create_app(tmp_path / "pm.db", seed=False, serve_web=False)
    with TestClient(app, base_url="https://testserver") as c:  # https: the cookie is Secure
        yield c, d, audit
    fb.use(None)


def login(c, acc, auth_time=1000):
    r = c.post("/api/auth/session", json={"idToken": f"tok:{acc.uid}:{auth_time}"})
    assert r.status_code == 200, r.text
    return r


# --- the rules -------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("email,ok", [
    ("ana@honeywell.com", True), ("ana@buildings.honeywell.com", True), ("ANA@Honeywell.COM", True),
    ("ana@evilhoneywell.com", False), ("ana@honeywell.com.evil.io", False), ("ana@sub.honeywell.com", False),
    ("ana@gmail.com", False), ("a@b@honeywell.com", False), ("@honeywell.com", False), ("", False), (None, False),
    ("ana @honeywell.com", False), ("ana@xbuildings.honeywell.com", False),
])
def test_allowed_email_exact_domain(email, ok):
    assert fb.allowed_email(email) is ok


def test_admin_needs_claim_and_address():
    assert fb.is_admin(ADMIN, {"admin": True})
    assert fb.is_admin(ADMIN.upper(), {"admin": True})
    assert not fb.is_admin(ADMIN, {})
    assert not fb.is_admin(ADMIN, {"admin": "true"})
    assert not fb.is_admin(USER, {"admin": True})
    assert not fb.is_admin("juan_martin@honeywell.com", {"admin": True})


def test_cookie_is_signed_and_expires(monkeypatch):
    monkeypatch.setenv("PM_SESSION_KEY", "k1")
    raw = fb.make_cookie("u1", USER, now=1000.0)
    assert fb.read_cookie(raw, now=1001.0)["u"] == "u1"
    assert fb.read_cookie(raw, now=1000.0 + fb.session_s() + 1) is None  # expired
    body, sig = raw.split(".")
    assert fb.read_cookie(body + "." + sig[:-2] + "AA", now=1001.0) is None  # altered signature
    forged = fb._b64(b'{"u":"u2","e":"x","iat":1000,"exp":99999999999}')
    assert fb.read_cookie(forged + "." + sig, now=1001.0) is None  # altered body
    monkeypatch.setenv("PM_SESSION_KEY", "k2")
    assert fb.read_cookie(raw, now=1001.0) is None  # another key


# --- the lock on every router -------------------------------------------------------------------------------------------

PUBLIC = {"/api/health", "/api/auth/config", "/api/auth/session", "/api/auth/logout"}


def _filled(path: str) -> str:
    return "/".join("1" if part.startswith("{") else part for part in path.split("/"))


def test_every_api_route_refuses_without_a_cookie(env):
    c, d, _ = env
    # FastAPI includes routers lazily, so the routes are read from the OpenAPI schema (every route that is in it)
    paths = c.app.openapi()["paths"]
    calls = [(m.upper(), p) for p, ops in paths.items() if p.startswith("/api/") and p not in PUBLIC for m in ops]
    assert len(calls) > 150 and any(p.startswith("/api/admin/") for _, p in calls)  # all the routers, not a few
    for m, p in calls:
        resp = c.request(m, _filled(p))
        assert resp.status_code == 401, f"{m} {p} -> {resp.status_code} {resp.text[:120]}"


def test_bad_or_expired_cookie_refused(env):
    c, d, _ = env
    a = d.add(USER)
    c.cookies.set(fb.COOKIE, "nonsense.sig")
    assert c.get("/api/me").status_code == 401
    c.cookies.set(fb.COOKIE, fb.make_cookie(a.uid, a.email, now=time.time() - fb.session_s() - 5))
    r = c.get("/api/me")
    assert r.status_code == 401 and "ended" in r.json()["detail"]


def test_docs_locked_and_app_page_public(env):
    c, d, _ = env
    app = c.app
    assert c.get(app.openapi_url).status_code == 401
    assert c.get(app.docs_url).status_code == 401
    assert c.get("/api/auth/config").json()["tenantId"] == "projectmodel-abc12"
    login(c, d.add(USER))
    assert c.get(app.openapi_url).status_code == 200


# --- signing in -------------------------------------------------------------------------------------------------------

def test_session_sets_a_safe_cookie_and_me_works(env):
    c, d, audit = env
    a = d.add(USER)
    r = login(c, a)
    sc = r.headers["set-cookie"].lower()
    assert "pm_session=" in sc and "httponly" in sc and "secure" in sc and "samesite=lax" in sc
    me = c.get("/api/me").json()
    assert me == {"email": USER, "name": "Juan-martin Picardi", "via": "firebase", "admin": False}
    assert c.get("/api/projects").status_code == 200  # a real router lets them in


@pytest.mark.parametrize("kind", ["unverified", "domain", "disabled", "badtoken"])
def test_session_refused(env, kind):
    c, d, _ = env
    if kind == "unverified":
        a = d.add(USER, verified=False)
    elif kind == "domain":
        a = d.add("ana@gmail.com")
    elif kind == "disabled":
        a = d.add(USER, disabled=True)
    else:
        a = d.add(USER)
    token = "nope" if kind == "badtoken" else f"tok:{a.uid}"
    r = c.post("/api/auth/session", json={"idToken": token})
    assert r.status_code in (401, 403), r.text
    assert "set-cookie" not in r.headers
    assert c.get("/api/me").status_code == 401


def test_login_logged_once_per_sign_in(env):
    c, d, audit = env
    a = d.add(USER)
    login(c, a, auth_time=1000)
    login(c, a, auth_time=1000)  # a page load or token refresh: same sign-in
    login(c, a, auth_time=2000)  # a new sign-in
    logins = [e for e in audit.entries if e["action"] == "login"]
    assert len(logins) == 2
    e = logins[0]
    assert e["uid"] == a.uid and e["email"] == USER and e["username"] and e["timestamp"]
    assert audit.users[a.uid]["status"] == "active" and audit.users[a.uid]["role"] == "user"


def test_page_view_logged_under_verified_user(env):
    c, d, audit = env
    a = d.add(USER)
    assert c.post("/api/auth/page-view", json={"path": "/projects"}).status_code == 401
    login(c, a)
    r = c.post("/api/auth/page-view", json={"path": "/p/alpha/names_paths/review"}, headers={"user-agent": "UA-test"})
    assert r.json()["logged"] is True
    pv = [e for e in audit.entries if e["action"] == "page_view"][-1]
    assert pv["email"] == USER and pv["pagePath"] == "/p/alpha/names_paths/review" and pv["userAgent"] == "UA-test"
    assert set(pv) >= {"uid", "email", "username", "action", "pagePath", "targetEmail", "userAgent", "timestamp"}


def test_disabled_while_signed_in_is_refused_next_request(env, monkeypatch):
    c, d, _ = env
    a = d.add(USER)
    login(c, a)
    assert c.get("/api/me").status_code == 200
    monkeypatch.setattr(fb, "CHECK_S", 0.0)  # disabled outside the app: seen at the next look-up
    d.users[a.uid].disabled = True
    r = c.get("/api/projects")
    assert r.status_code == 401 and "disabled" in r.json()["detail"]


def test_revoked_session_refused(env, monkeypatch):
    c, d, _ = env
    a = d.add(USER)
    login(c, a)
    monkeypatch.setattr(fb, "CHECK_S", 0.0)
    d.revoke(a.uid)
    assert c.get("/api/me").status_code == 401


def test_logout_clears_cookie(env):
    c, d, _ = env
    login(c, d.add(USER))
    c.post("/api/auth/logout")
    assert c.get("/api/me").status_code == 401


# --- the admin API -------------------------------------------------------------------------------------------------------

def test_admin_routes_admin_only(env):
    c, d, _ = env
    login(c, d.add(USER))
    assert c.get("/api/admin/users").status_code == 403
    assert c.post("/api/admin/users", json={"email": "x@honeywell.com"}).status_code == 403
    assert c.get("/api/admin/logs").status_code == 403
    # the claim on another address is not admin
    c.cookies.clear()
    login(c, d.add("other@buildings.honeywell.com", admin=True))
    assert c.get("/api/me").json()["admin"] is False
    assert c.get("/api/admin/users").status_code == 403


def test_admin_invite_disable_enable_remove_and_log(env):
    c, d, audit = env
    me = d.add(ADMIN, admin=True, name="Picardi, Juan-Martin")
    login(c, me)
    assert c.get("/api/me").json()["admin"] is True

    assert c.post("/api/admin/users", json={"email": "ana@gmail.com"}).status_code == 400
    assert c.post("/api/admin/users", json={"email": "ana@evilhoneywell.com"}).status_code == 400
    r = c.post("/api/admin/users", json={"email": USER, "name": "Picardi, Juan-Martin (test)"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert set(body) == {"user", "link"} and "resetPassword" in body["link"] and d.links == [USER]
    uid = body["user"]["uid"]
    assert body["user"]["status"] == "invited" and body["user"]["role"] == "user"
    assert audit.users[uid]["invitedBy"] == ADMIN and audit.users[uid]["createdAt"]
    assert c.post("/api/admin/users", json={"email": USER}).status_code == 409

    r = c.post(f"/api/admin/users/{uid}/link").json()  # a fresh link, e.g. the first one expired
    assert r["link"].endswith("oobCode=2") and d.links == [USER, USER]
    assert c.post(f"/api/admin/users/{me.uid}/link").status_code == 200  # the admin's own, for a forgotten password
    assert c.post("/api/admin/users/nobody/link").status_code == 404

    users = c.get("/api/admin/users").json()["users"]
    assert [u["email"] for u in users] == [ADMIN, USER] and users[0]["role"] == "admin"

    # can't act on themself
    assert c.post(f"/api/admin/users/{me.uid}/disable").status_code == 400
    assert c.delete(f"/api/admin/users/{me.uid}", params={"confirm": ADMIN}).status_code == 400

    # the invitee signs in, then is disabled: refused on the very next request (no waiting for the cache)
    d.users[uid].email_verified = d.users[uid].has_password = True
    other = TestClient(c.app, base_url="https://testserver")
    login(other, d.users[uid])
    assert other.get("/api/projects").status_code == 200
    assert c.post(f"/api/admin/users/{uid}/disable").json()["ok"]
    assert other.get("/api/projects").status_code == 401
    assert other.post("/api/auth/session", json={"idToken": f"tok:{uid}"}).status_code == 401
    assert c.post(f"/api/admin/users/{uid}/enable").json()["ok"]
    assert audit.users[uid]["status"] == "active"

    assert c.delete(f"/api/admin/users/{uid}").status_code == 400  # no confirmation
    assert c.delete(f"/api/admin/users/{uid}", params={"confirm": "someone@honeywell.com"}).status_code == 400
    assert c.delete(f"/api/admin/users/{uid}", params={"confirm": USER}).json()["ok"]
    assert uid not in d.users and audit.users[uid]["status"] == "removed"
    assert other.get("/api/projects").status_code == 401

    acts = [(e["action"], e["targetEmail"]) for e in audit.entries if e["action"] != "login"]
    assert acts == [("user_invited", USER), ("password_link_created", USER), ("password_link_created", ADMIN),
                    ("user_disabled", USER), ("user_enabled", USER), ("user_removed", USER)]
    assert all(e["email"] == ADMIN and e["uid"] == me.uid for e in audit.entries if e["action"] != "login")

    logs = c.get("/api/admin/logs").json()
    assert logs["total"] == len(audit.entries) and logs["logs"][0]["action"] == "user_removed"  # newest first
    assert {r["action"] for r in c.get("/api/admin/logs", params={"action": "user_disabled"}).json()["logs"]} == {"user_disabled"}
    assert c.get("/api/admin/logs", params={"email": USER}).json()["total"] == 1  # the invitee's one login
    assert c.get("/api/admin/logs", params={"q": "removed"}).json()["total"] == 1
    assert c.get("/api/admin/logs", params={"action": "password_link_created"}).json()["total"] == 2
    assert c.get("/api/admin/logs", params={"since": "2999-01-01"}).json()["total"] == 0
    assert c.get("/api/admin/logs", params={"action": "nope"}).status_code == 400


def test_dev_mode_unchanged(monkeypatch, tmp_path):
    monkeypatch.setenv("PM_AUTH", "dev")
    app = create_app(tmp_path / "pm.db", seed=False, serve_web=False)
    with TestClient(app) as c:
        me = c.get("/api/me").json()
        assert me["via"] == "dev" and not me.get("admin")
        assert c.get("/api/auth/config").json() == {"mode": "dev"}
        assert c.get("/api/admin/users").status_code == 404
        assert c.post("/api/auth/page-view", json={"path": "/x"}).json()["logged"] is False
        assert c.get(app.openapi_url).status_code == 200


def test_no_code_sends_email():
    """The user's rule: neither the app nor Firebase sends an email. Links are made with returnOobLink only."""
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    srcs = [root / "src/projectmodel/api/auth_firebase.py", root / "src/projectmodel/api/admin.py",
            *(root / "web/src/auth").glob("*.ts*"), *(root / "web/src/pages/admin").glob("*.tsx")]
    for f in srcs:
        t = f.read_text()
        for bad in ("sendPasswordResetEmail", "sendEmailVerification", "sendSignInLinkToEmail", "send_reset_email",
                    "accounts:sendOobCode"):
            assert bad not in t, f"{f.name} uses {bad}"
    script = (root / "infra/setup_firebase.sh").read_text()
    assert script.count("accounts:sendOobCode") == 1 and '"returnOobLink": true' in script
    assert not hasattr(fb.FirebaseDirectory, "send_reset_email")
