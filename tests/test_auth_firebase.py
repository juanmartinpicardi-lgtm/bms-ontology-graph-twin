"""Firebase email + password login (PM_AUTH=firebase): the domain and admin checks, the cookie, refusal on every
router without it, disabled and revoked accounts, the admin API and the access log. Firebase and Firestore are fakes
(FakeDirectory, MemoryAudit): no network. No email is ever sent: the fake has no way to send one, and neither has
the real directory (test_no_code_sends_email)."""
from __future__ import annotations

import re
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
    fb._lookups.clear()  # the short-link throttle counts per address across tests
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

PUBLIC = {"/api/health", "/api/auth/config", "/api/auth/session", "/api/auth/logout",
          "/api/auth/link/{code}", "/api/auth/link/{code}/done",  # the short set-password links: 404 without a real code
          "/api/auth/access-request", "/api/auth/access-request/{token}"}  # asking for access: 404 without a real token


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
    assert set(body) == {"user", "link", "code", "expiresAt"} and d.links == [USER]
    assert re.fullmatch(r"https://testserver/i/[2-9A-HJKMNP-Z]{4}-[2-9A-HJKMNP-Z]{4}", body["link"]), body["link"]
    uid = body["user"]["uid"]
    assert body["user"]["status"] == "invited" and body["user"]["role"] == "user"
    assert audit.users[uid]["invitedBy"] == ADMIN and audit.users[uid]["createdAt"]
    assert c.post("/api/admin/users", json={"email": USER}).status_code == 409

    r = c.post(f"/api/admin/users/{uid}/link").json()  # a fresh link, e.g. the first one expired
    assert "/i/" in r["link"] and r["code"] != body["code"] and d.links == [USER, USER]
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
            root / "src/projectmodel/api/access.py",
            *(root / "web/src/auth").glob("*.ts*"), *(root / "web/src/pages/admin").glob("*.tsx")]
    for f in srcs:
        t = f.read_text()
        for bad in ("sendPasswordResetEmail", "sendEmailVerification", "sendSignInLinkToEmail", "send_reset_email",
                    "accounts:sendOobCode"):
            assert bad not in t, f"{f.name} uses {bad}"
    script = (root / "infra/setup_firebase.sh").read_text()
    assert script.count("accounts:sendOobCode") == 1 and '"returnOobLink": true' in script
    assert not hasattr(fb.FirebaseDirectory, "send_reset_email")


# --- short set-password links ----------------------------------------------------------------------------------------

def _invite(c, d, email=USER):
    me = d.add(ADMIN, admin=True, name="Picardi, Juan-Martin")
    login(c, me)
    r = c.post("/api/admin/users", json={"email": email, "name": "Sawyer, Jason"})
    assert r.status_code == 200, r.text
    c.cookies.clear()  # the invitee's browser has no session
    return r.json()


def test_short_link_opens_once_and_logs(env):
    c, d, audit = env
    body = _invite(c, d)
    code = body["code"]
    info = c.get(f"/api/auth/link/{code}")
    assert info.status_code == 200, info.text
    j = info.json()
    assert j["email"] == USER and j["name"] == "Sawyer, Jason" and j["oobCode"] == "1"
    # typed by hand: lower case, no dash, spaces
    assert c.get(f"/api/auth/link/{code.lower().replace('-', ' ')}").status_code == 200
    # the code itself is never stored, only its hash
    assert all(code.replace("-", "") not in k for k in audit.links) and len(audit.links) == 1
    assert c.post(f"/api/auth/link/{code}/done").status_code == 200
    assert [e["action"] for e in audit.entries][-1] == "password_set" and audit.entries[-1]["email"] == USER
    r = c.get(f"/api/auth/link/{code}")
    assert r.status_code == 410 and "already used" in r.json()["detail"]


def test_short_link_unknown_expired_and_replaced(env, monkeypatch):
    c, d, audit = env
    first = _invite(c, d)["code"]
    assert c.get("/api/auth/link/ZZZZ-ZZZZ").status_code == 404
    assert c.get("/api/auth/link/short").status_code == 404
    # a newer link replaces the older one
    me = next(a for a in d.users.values() if a.email == ADMIN)
    login(c, me)
    uid = next(a.uid for a in d.users.values() if a.email == USER)
    second = c.post(f"/api/admin/users/{uid}/link").json()["code"]
    c.cookies.clear()
    r = c.get(f"/api/auth/link/{first}")
    assert r.status_code == 410 and "newer link" in r.json()["detail"]
    assert c.get(f"/api/auth/link/{second}").status_code == 200
    # and every link expires
    monkeypatch.setattr(fb.time, "time", lambda: time.monotonic() + 10**10)
    r = c.get(f"/api/auth/link/{second}")
    assert r.status_code == 410 and "expired" in r.json()["detail"]


def test_short_link_lookups_are_throttled(env, monkeypatch):
    c, d, _ = env
    fb._lookups.clear()
    monkeypatch.setattr(fb, "LOOKUPS_PER_IP", 5)
    codes = [c.get(f"/api/auth/link/ABCD-EFG{n}").status_code for n in range(2, 9)]
    assert codes[:5] == [404] * 5 and codes[5:] == [429, 429]
    fb._lookups.clear()


def test_firebase_refusal_is_a_sentence_not_a_500(env):
    c, d, _ = env
    me = d.add(ADMIN, admin=True)
    login(c, me)

    class InsufficientPermissionError(Exception):
        pass

    def boom(*a, **k):
        raise InsufficientPermissionError("INSUFFICIENT_PERMISSION")
    d.invite = boom
    r = c.post("/api/admin/users", json={"email": USER})
    assert r.status_code == 502 and "create the account" in r.json()["detail"] and "permission" in r.json()["detail"]


# --- asking for access ---------------------------------------------------------------------------------------------------

def test_a_person_asks_and_the_admin_approves_like_an_invite(env):
    c, d, audit = env
    # only the two Honeywell domains, checked on the server; the form never says whether an address has an account
    assert c.post("/api/auth/access-request", json={"email": "dana@gmail.com"}).status_code == 400
    assert c.post("/api/auth/access-request", json={"email": "dana@evilhoneywell.com"}).status_code == 400
    r = c.post("/api/auth/access-request", json={"email": " Dana.Kim@Honeywell.com ", "name": "Kim,  Dana",
                                                 "note": "Two hospital jobs in January"})
    assert r.status_code == 200, r.text
    mine = r.json()
    assert mine["status"] == "waiting" and mine["email"] == "dana.kim@honeywell.com" and mine["name"] == "Kim, Dana"
    assert re.fullmatch(r"GB-[2-9]{4}", mine["ref"]) and len(mine["token"]) > 20
    assert not d.users and not d.links  # nothing is created and nothing is sent by asking
    assert mine["token"] not in str(audit.asked)  # only the token's hash is kept
    assert c.get(f"/api/auth/access-request/{mine['token']}").json()["note"] == "Two hospital jobs in January"
    assert c.get("/api/auth/access-request/not-a-token").status_code == 404
    assert "link" not in c.get(f"/api/auth/access-request/{mine['token']}").json()

    # the person changes it while it waits
    r = c.post(f"/api/auth/access-request/{mine['token']}", json={"note": "Three hospital jobs"})
    assert r.json()["note"] == "Three hospital jobs"

    # a signed-in person who is not the admin sees nothing of it
    login(c, d.add(USER))
    assert c.get("/api/admin/requests").status_code == 403
    c.cookies.clear()

    admin = d.add(ADMIN, admin=True)
    login(c, admin)
    box = c.get("/api/admin/requests").json()
    assert box["waiting"] == 1 and box["requests"][0]["email"] == "dana.kim@honeywell.com"
    rid = box["requests"][0]["id"]
    assert box["requests"][0]["account"] is None and "tokenHash" not in box["requests"][0]

    # a question: the person sees it on their page and answers
    assert c.post(f"/api/admin/requests/{rid}/question", json={"text": " "}).status_code == 422
    assert c.post(f"/api/admin/requests/{rid}/question", json={"text": "Which region?"}).json()["ok"]
    other = TestClient(c.app, base_url="https://testserver")
    assert other.get(f"/api/auth/access-request/{mine['token']}").json()["question"] == "Which region?"
    assert other.post(f"/api/auth/access-request/{mine['token']}", json={"answer": "EMEA"}).json()["answer"] == "EMEA"
    assert c.get("/api/admin/requests").json()["requests"][0]["answer"] == "EMEA"

    # approve = invite: an account without a password, and a link to send by hand
    r = c.post(f"/api/admin/requests/{rid}/approve")
    assert r.status_code == 200, r.text
    body = r.json()
    assert re.fullmatch(r"https://testserver/i/[2-9A-HJKMNP-Z]{4}-[2-9A-HJKMNP-Z]{4}", body["link"])
    assert body["user"]["status"] == "invited" and body["user"]["name"] == "Kim, Dana" and d.links == ["dana.kim@honeywell.com"]
    assert body["request"]["status"] == "approved" and body["request"]["account"] == "invited"
    assert c.post(f"/api/admin/requests/{rid}/approve").status_code == 409
    seen = other.get(f"/api/auth/access-request/{mine['token']}").json()
    assert seen["status"] == "approved" and "link" not in seen  # the link goes by hand, never through this page
    assert other.post(f"/api/auth/access-request/{mine['token']}", json={"note": "x"}).status_code == 409

    # undo while no password is set: the account goes, the request waits again
    uid = body["user"]["uid"]
    assert c.post(f"/api/admin/requests/{rid}/reopen").json()["ok"]
    assert uid not in d.users and c.get("/api/admin/requests").json()["waiting"] == 1
    # once they have a password, an approval can't be taken back from here
    uid = c.post(f"/api/admin/requests/{rid}/approve").json()["user"]["uid"]
    d.users[uid].has_password = d.users[uid].email_verified = True
    assert c.post(f"/api/admin/requests/{rid}/reopen").status_code == 409

    acts = [(e["action"], e["email"], e["targetEmail"]) for e in audit.entries if e["action"] not in ("login",)]
    assert acts[0] == ("access_requested", "dana.kim@honeywell.com", "dana.kim@honeywell.com")
    assert [a for a, _, _ in acts[1:]] == ["access_question", "user_invited", "user_removed", "access_reopened", "user_invited"]


def test_asking_again_replaces_and_decline_can_be_undone(env):
    c, d, audit = env
    first = c.post("/api/auth/access-request", json={"email": "sam@buildings.honeywell.com"}).json()
    second = c.post("/api/auth/access-request", json={"email": "sam@buildings.honeywell.com", "note": "again"}).json()
    assert len(audit.asked) == 1 and second["name"] == "Sam"
    assert c.get(f"/api/auth/access-request/{first['token']}").status_code == 404  # the older token stops working
    # an address that already has an account: the form answers the same; the admin sees it and approving makes a link
    have = d.add("old.hand@honeywell.com")
    assert c.post("/api/auth/access-request", json={"email": have.email}).status_code == 200
    login(c, d.add(ADMIN, admin=True))
    rows = {r["email"]: r for r in c.get("/api/admin/requests").json()["requests"]}
    assert rows[have.email]["account"] == "active" and rows[have.email]["sameDomain"] == 0
    out = c.post(f"/api/admin/requests/{rows[have.email]['id']}/approve").json()
    assert out["user"]["uid"] == have.uid and len(d.users) == 2  # no second account
    assert c.post(f"/api/admin/requests/{rows[have.email]['id']}/reopen").status_code == 409  # they have a password
    rid = rows["sam@buildings.honeywell.com"]["id"]
    assert c.post(f"/api/admin/requests/{rid}/decline").json()["ok"]
    assert c.get(f"/api/auth/access-request/{second['token']}").json()["status"] == "declined"
    assert c.post(f"/api/admin/requests/{rid}/reopen").json()["ok"]
    assert c.get(f"/api/auth/access-request/{second['token']}").json()["status"] == "waiting"
    assert c.post("/api/admin/requests/nope/approve").status_code == 404


def test_asking_is_throttled_and_off_without_the_firebase_login(env, monkeypatch):
    c, _, _ = env
    monkeypatch.setattr(fb, "LOOKUPS_PER_IP", 2)
    codes = [c.post("/api/auth/access-request", json={"email": f"p{i}@honeywell.com"}).status_code for i in range(3)]
    assert codes == [200, 200, 429]
    monkeypatch.setenv("PM_AUTH", "dev")
    fb._lookups.clear()
    assert c.post("/api/auth/access-request", json={"email": "p@honeywell.com"}).status_code == 404
