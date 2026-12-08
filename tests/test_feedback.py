"""Feedback from testers (src/projectmodel/feedback.py, api/feedback.py): notes kept with their screen, the interview
in writing and its write-up, files, sending, and the admin's inbox. No model is called: models are off in tests, so
the rules do the work, and one test hands in a scripted router to check the model's path."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from projectmodel import feedback as fbk
from projectmodel.ai.calls import Router
from projectmodel.ai.providers import Scripted
from projectmodel.api import auth_firebase as fb
from projectmodel.api.main import create_app
from projectmodel.db.blobs import LocalBlobs
from projectmodel.db.store import Store

SCREEN = {"path": "/p/alpha/names_paths/review", "page": "review", "title": "Review", "project": "alpha/names_paths",
          "project_name": "Alpha", "focus": {"kind": "equipment", "id": "e1", "label": "AHU-2"}, "selection": [],
          "seen": "Review: 412 proposed", "size": [1440, 900], "theme": "dark", "junk": "dropped"}


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setenv("PM_AUTH", "dev")
    monkeypatch.setenv("PM_DEV_USER", "dana.kim@honeywell.com")
    from projectmodel.api import feedback as api
    monkeypatch.setattr(api, "get_blobs", lambda: LocalBlobs(tmp_path / "data"))
    a = create_app(tmp_path / "pm.db", seed=False, serve_web=False)
    a.state.agent_router = Router(providers={})  # no model answers: the rules do
    a.state.agent_router._given = False
    with TestClient(a) as c:
        yield c


def test_rules_tell_the_kind_and_ask_one_follow_up():
    assert fbk.kind_by_rules("The economizer lockout test never runs") == "Problem"
    assert fbk.kind_by_rules("Can one test be linked to two sentences?") == "Question"
    assert fbk.kind_by_rules("I'd add a filter by controller here") == "Idea"
    assert fbk.kind_by_rules("Floor plans worked first time") == "Praise"
    assert fbk.kind_by_rules("Second floor") == "Note"
    got = fbk.classify("The confidence says 0.62 and nothing says why")
    assert got["kind"] == "Problem" and got["follow_up"].endswith("?") and got["model"] is None
    assert fbk.classify("Export per floor, because we order floor by floor")["follow_up"] == ""


def test_feedback_mode_keeps_each_note_with_its_screen(app):
    c = app
    d = c.post("/api/feedback", json={"how": "mode"}).json()
    assert d["status"] == "draft" and d["mine"] and d["how_words"] == "Feedback mode"
    r = c.post(f"/api/feedback/{d['id']}/notes", json={"text": "  The confidence says 0.62 and nothing says why ",
               "screen": SCREEN, "pin": {"label": "Confidence 0.62", "role": "cell", "x": 0.4, "y": 2}}).json()
    n = r["note"]
    assert n["kind"] == "Problem" and n["follow_up"] and r["n"] == 1 and n["place"] == "Alpha › Review"
    assert n["screen"]["focus"]["label"] == "AHU-2" and "junk" not in n["screen"] and n["pin"]["y"] == 1.0
    assert c.patch(f"/api/feedback/{d['id']}/notes/{n['id']}", json={"why": "I can't tell if I should fix it"}).json()["note"]["why"]
    # a spoken note comes with its kind from the voice model: no second model is asked
    r = c.post(f"/api/feedback/{d['id']}/notes", json={"text": "Review by controller", "kind": "Idea", "via": "voice", "screen": SCREEN}).json()
    assert r["note"]["via"] == "voice" and r["note"]["follow_up"] == "" and r["n"] == 2
    assert c.post(f"/api/feedback/{d['id']}/notes", json={"text": "  "}).status_code == 422

    # the report: change a word, drop a point, add one; a kept point keeps its screen, whatever the browser sends
    doc = c.get(f"/api/feedback/{d['id']}").json()
    items = [{**doc["items"][0], "text": "The confidence is 0.62 with no reason", "screen": {"path": "/forged"}},
             {"kind": "Praise", "text": "Floor plans worked first time"}]
    doc = c.patch(f"/api/feedback/{d['id']}", json={"title": "Review notes", "summary": "Two things.", "items": items}).json()
    assert [i["kind"] for i in doc["items"]] == ["Problem", "Praise"]
    assert doc["items"][0]["screen"]["path"] == SCREEN["path"] and doc["items"][1]["screen"] is None
    assert doc["items"][1]["via"] == "added"

    sent = c.post(f"/api/feedback/{d['id']}/send").json()
    assert sent["status"] == "sent" and sent["sent_at"]
    assert c.patch(f"/api/feedback/{d['id']}", json={"title": "x"}).status_code == 409  # sent: it no longer changes
    assert c.post(f"/api/feedback/{d['id']}/comments", json={"text": "One more thing"}).json()["comments"][0]["text"] == "One more thing"
    mine = c.get("/api/feedback").json()
    assert mine["mine"][0]["title"] == "Review notes" and mine["mine"][0]["states"] == {"New": 2} and mine["new"] == 1


def test_files_any_kind_come_back_only_as_a_download(app):
    c = app
    d = c.post("/api/feedback", json={"how": "files"}).json()
    assert c.post(f"/api/feedback/{d['id']}/send").status_code == 422  # nothing in it
    doc = c.post(f"/api/feedback/{d['id']}/files", files=[("files", ("../../evil <b>.html", b"<script>1</script>", "text/html")),
                                                           ("files", ("station.bog", b"\x00\x01", "application/octet-stream"))]).json()
    assert [f["name"] for f in doc["files"]] == ["evil _b_.html", "station.bog"] and "key" not in doc["files"][0]
    r = c.get(f"/api/feedback/{d['id']}/files/{doc['files'][0]['id']}")
    assert r.content == b"<script>1</script>" and r.headers["content-type"] == "application/octet-stream"
    assert r.headers["content-disposition"].startswith("attachment") and r.headers["x-content-type-options"] == "nosniff"
    assert c.post(f"/api/feedback/{d['id']}/files", files=[("files", ("empty.txt", b"", "text/plain"))]).status_code == 422
    doc = c.delete(f"/api/feedback/{d['id']}/files/{doc['files'][0]['id']}").json()
    assert len(doc["files"]) == 1
    assert c.post(f"/api/feedback/{d['id']}/send").json()["title"] == "Files for the product team"
    assert c.delete(f"/api/feedback/{d['id']}").json()["withdrawn"]  # nothing picked up yet: it can be withdrawn
    assert c.get("/api/feedback").json()["mine"] == [] and c.get(f"/api/feedback/{d['id']}").status_code == 404


def test_interview_in_writing_listens_digs_checks_back_and_writes_up(app):
    c = app
    nxt = lambda: c.post("/api/feedback/interview/next", json={"turns": turns}).json()  # noqa: E731
    turns: list[dict] = []
    first = nxt()
    # it says what it is for and lets them start: no question about who they are or how they used the app
    assert first["topic"] == "Your feedback" and "gather your feedback" in first["say"] and "report" in first["say"]
    assert first["topics"] == ["Your feedback", "Digging in", "Check it back", "Anything else"] and not first["done"]
    for banned in ("what do you do", "your role", "when did you", "how often", "walk me through", "last thing you did"):
        assert banned not in first["say"].lower()
    turns.append({"said": first["say"], "heard": "Review needs sorting by what is most likely wrong"})
    dig = nxt()
    assert dig["topic"] == "Digging in" and dig["say"] == fbk.DIGS[0]
    turns.append({"said": dig["say"], "heard": "On Alpha I scrolled through 400 points to find the bad ones"})
    dig2 = nxt()
    assert dig2["topic"] == "Digging in" and dig2["say"] == fbk.DIGS[1]
    turns.append({"said": dig2["say"], "heard": "It costs me an hour per controller order"})
    check = nxt()  # the point played back for them to confirm
    assert check["topic"] == "Check it back" and "Review needs sorting by what is most likely wrong" in check["say"]
    assert check["say"].endswith("Did I get that right?")
    turns.append({"said": check["say"], "heard": "no"})  # a "no" here corrects the point, it doesn't end the interview
    more = nxt()
    assert more["topic"] == "Anything else" and not more["done"] and more["say"].endswith(fbk.NEXT_POINT)
    turns.append({"said": more["say"], "heard": "Nope"})  # to "what else?", it does
    end = nxt()
    assert end["done"] and "report" in end["say"]

    assert c.post("/api/feedback/interview/report", json={"turns": [{"said": "Hello"}]}).status_code == 422
    rep = c.post("/api/feedback/interview/report", json={"turns": turns, "seconds": 61}).json()
    assert rep["how"] == "interview" and rep["status"] == "draft" and rep["written_by"] is None and rep["seconds"] == 61
    assert [i["text"] for i in rep["items"]] == ["Review needs sorting by what is most likely wrong",
                                                 "On Alpha I scrolled through 400 points to find the bad ones",
                                                 "It costs me an hour per controller order"]


def test_interview_ends_when_they_say_so_and_the_prompt_rules_out_off_topic_questions():
    assert fbk.next_question([{"said": fbk.DIGS[0], "heard": "that's all"}], "Dana")["done"]
    assert not fbk.next_question([{"said": fbk.DIGS[0], "heard": "no"}], "Dana")["done"]
    system, ref = fbk.interviewer_prompt("Dana")
    assert ref == "feedback_interview@2" and "Hi Dana. I'm here to gather your feedback" in system
    assert "not who they are" in system and "Did I get that right?" in system


def test_a_model_writes_the_report_and_only_real_quotes_are_kept(tmp_path):
    s = Store(tmp_path / "pm.db")
    answer = {"title": "Review is the slow part", "summary": "Dana set up Alpha.", "quotes": ["Review was the slow part", "I never said this"],
              "items": [{"kind": "Problem", "text": "Review shows 400 points with no order.", "why": "An hour per order.", "area": "Review"}]}
    import json
    router = Router(providers={"claude": Scripted([json.dumps(answer)])})
    turns = [{"said": "Where did it slow you down?", "heard": "Review was the slow part, 400 points and no order"}]
    rep = fbk.write_up(turns, "Dana", store=s, router=router)
    assert rep["model"] == "opus" and rep["title"] == "Review is the slow part" and rep["quotes"] == ["Review was the slow part"]
    row = s.conn.execute("SELECT job, prompt, ok FROM llm_calls").fetchone()
    assert (row["job"], row["prompt"], row["ok"]) == ("feedback_report", "feedback_report@1", 1)  # logged like every call


def test_only_the_owner_and_the_admin_see_a_feedback_and_the_inbox_is_the_admins(tmp_path, monkeypatch):
    from test_auth_firebase import ADMIN, USER, FakeDirectory, login
    monkeypatch.setenv("PM_AUTH", "firebase")
    monkeypatch.setenv("PM_SESSION_KEY", "k")
    d = FakeDirectory()
    fb.use(d, fb.MemoryAudit())
    try:
        a = create_app(tmp_path / "pm.db", seed=False, serve_web=False)
        a.state.agent_router = Router(providers={})
        a.state.agent_router._given = False
        with TestClient(a, base_url="https://testserver") as dana, TestClient(a, base_url="https://testserver") as other, \
                TestClient(a, base_url="https://testserver") as admin:
            login(dana, d.add(USER, name="Kim, Dana"))
            login(other, d.add("someone.else@honeywell.com"))
            login(admin, d.add(ADMIN, admin=True))
            fid = dana.post("/api/feedback", json={"how": "mode"}).json()["id"]
            nid = dana.post(f"/api/feedback/{fid}/notes", json={"text": "The export is missing the terminals", "screen": SCREEN}).json()["note"]["id"]
            # a draft is the person's alone: not another tester's, not yet the admin's
            assert other.get(f"/api/feedback/{fid}").status_code == 404 and admin.get(f"/api/feedback/{fid}").status_code == 404
            assert other.post(f"/api/feedback/{fid}/notes", json={"text": "x"}).status_code == 404
            assert dana.get("/api/feedback/inbox").status_code == 403 and dana.get("/api/feedback").json()["admin"] is False
            assert dana.post(f"/api/feedback/{fid}/status", json={"status": "Shipped", "item": nid}).status_code == 403
            dana.post(f"/api/feedback/{fid}/send")
            assert other.get(f"/api/feedback/{fid}").status_code == 404

            box = admin.get("/api/feedback/inbox").json()
            assert box["counts"]["New"] == 1 and box["feedback"][0]["name"] == "Kim, Dana" and admin.get("/api/feedback").json()["new"] == 1
            seen = admin.get(f"/api/feedback/{fid}").json()
            assert seen["mine"] is False and seen["items"][0]["place"] == "Alpha › Review"
            assert admin.patch(f"/api/feedback/{fid}", json={"title": "x"}).status_code == 404  # the admin never edits it
            assert admin.post(f"/api/feedback/{fid}/status", json={"status": "Nope", "item": nid}).status_code == 422
            assert admin.post(f"/api/feedback/{fid}/seen").json()["items"][0]["status"] == "Seen"
            assert admin.post(f"/api/feedback/{fid}/status", json={"status": "Planned", "item": nid}).json()["items"][0]["status"] == "Planned"
            assert admin.post(f"/api/feedback/{fid}/reply", json={"text": "Planned for the next build."}).json()["reply"]["by"]
            mine = dana.get(f"/api/feedback/{fid}").json()
            assert mine["items"][0]["status"] == "Planned" and mine["reply"]["text"] == "Planned for the next build."
            assert dana.delete(f"/api/feedback/{fid}").status_code == 409  # picked up: it stays
    finally:
        fb.use(None)
