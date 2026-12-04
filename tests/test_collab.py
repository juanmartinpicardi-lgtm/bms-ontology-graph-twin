"""“Come build with us” for someone who already has access (src/projectmodel/api/collab.py): one offer per person,
which they can change or take back, and the admin's list with where each stands and an answer."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from projectmodel.api.main import create_app


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setenv("PM_AUTH", "dev")
    monkeypatch.setenv("PM_DEV_USER", "dana.kim@honeywell.com")
    with TestClient(create_app(tmp_path / "pm.db", seed=False, serve_web=False)) as c:
        yield c


def test_a_person_offers_changes_and_takes_back(app):
    c = app
    first = c.get("/api/collab").json()
    assert first["mine"] is None and "job" in first["ways"] and first["admin"] and first["new"] == 0
    assert c.post("/api/collab", json={"note": "   "}).status_code == 422
    o = c.post("/api/collab", json={"note": "  I'd try it on a hospital job ", "ways": ["job", "job", "nonsense", "rules"]}).json()
    assert o["note"] == "I'd try it on a hospital job" and o["ways"] == ["job", "rules"] and o["status"] == "New"
    assert o["person"] == "dana.kim@honeywell.com" and o["name"]
    # sending again replaces it: still one offer
    again = c.post("/api/collab", json={"note": "And share our naming standard", "ways": ["rules"]}).json()
    assert again["id"] == o["id"] and again["ways"] == ["rules"]
    assert len(c.get("/api/collab/inbox").json()["offers"]) == 1 and c.get("/api/collab").json()["new"] == 1
    assert c.delete("/api/collab").json() == {"ok": True}
    assert c.get("/api/collab").json()["mine"] is None and c.get("/api/collab/inbox").json()["offers"] == []


def test_the_admin_sees_every_offer_and_answers(app):
    c = app
    o = c.post("/api/collab", json={"note": "I can give an interview", "ways": ["interview"]}).json()
    box = c.get("/api/collab/inbox").json()
    assert box["counts"] == {"New": 1, "Seen": 0, "In touch": 0, "Not now": 0}
    assert box["by_way"]["interview"] == 1 and box["by_way"]["job"] == 0
    assert c.post(f"/api/collab/{o['id']}", json={"status": "Later"}).status_code == 422
    assert c.post("/api/collab/cb-nope", json={"status": "Seen"}).status_code == 404
    assert c.post(f"/api/collab/{o['id']}", json={"status": "Seen"}).json()["status"] == "Seen"
    got = c.post(f"/api/collab/{o['id']}", json={"status": "In touch", "reply": " Next week? "}).json()
    assert got["status"] == "In touch" and got["reply"] == "Next week?"
    mine = c.get("/api/collab").json()["mine"]  # the person sees the answer on their page
    assert mine["reply"] == "Next week?" and mine["status"] == "In touch"
    # changing the note makes it New again, and keeps the answer they were given
    changed = c.post("/api/collab", json={"note": "Also our templates"}).json()
    assert changed["status"] == "New" and changed["reply"] == "Next week?"


def test_only_the_admin_reads_everyones_offers(tmp_path, monkeypatch):
    """With the Firebase login, a tester sends their own offer and is refused the list."""
    monkeypatch.setenv("PM_AUTH", "dev")
    with TestClient(create_app(tmp_path / "pm.db", seed=False, serve_web=False)) as c:
        from projectmodel.api import auth, feedback
        tester = auth.User(email="sam.lee@honeywell.com", name="Sam Lee", via="firebase", uid="u1", admin=False)
        c.app.dependency_overrides[auth.current_user] = lambda: tester
        monkeypatch.setattr(feedback, "mode", lambda: "firebase")
        o = c.post("/api/collab", json={"note": "Count me in"}).json()
        assert c.get("/api/collab").json()["admin"] is False
        assert c.get("/api/collab/inbox").status_code == 403
        assert c.post(f"/api/collab/{o['id']}", json={"status": "Seen"}).status_code == 403
