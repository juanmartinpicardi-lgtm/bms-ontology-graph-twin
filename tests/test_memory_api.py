"""The memory pages' API and triggers (plan-delivery §6.4, D5): consent asked once; every review decision, setup answer
and agent question lands in the person's journal once they agreed; the same fix made twice comes back as a "Save this
as a rule?" ask; once saved, the next project applies it and the screen can say "used rule X"; every entry can be
edited, paused and forgotten; the D3/D4 hook (POST /api/memory/episodes, memory_hooks.action) works with a stub.
Models are off for the mapper; the agent is scripted; every write goes to a copy of knowledge/."""
import json
import shutil
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from projectmodel import journal, memory, memory_hooks
from projectmodel.adapters.haystack import read_blind_export
from projectmodel.ai import Router, Scripted
from projectmodel.ai.config import AIConfig
from projectmodel.api.main import create_app
from projectmodel.conventions import scopes_for
from projectmodel.db.store import Store
from projectmodel.intake import state
from projectmodel.knowledge_model import load_knowledge_model
from projectmodel.mapper.pipeline import Mapper
from projectmodel.memory import KNOWLEDGE_DIR

ROOT = Path(__file__).resolve().parents[1]
P = "alpha/names_paths"
API = f"/api/projects/{P}"
WANT = "Occupancy_Command"     # the key's class for VAV "Occupied status"; the rules say Occupancy_Status
ME = "dev@localhost"


@pytest.fixture(scope="module")
def env(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("mem")
    kdir = tmp / "knowledge"
    shutil.copytree(KNOWLEDGE_DIR, kdir)
    mp = pytest.MonkeyPatch()
    mp.setenv("PM_KNOWLEDGE_DIR", str(kdir))
    mp.setattr(state, "INTAKE_DIR", tmp / "intake")
    mp.setattr(state.Intake.__init__, "__defaults__", (tmp / "intake",))
    mp.setattr(state.Intake.create.__func__, "__defaults__", ("", tmp / "intake", False, None))
    mp.delenv("PM_BUCKET", raising=False)
    yield {"tmp": tmp, "kdir": kdir}
    mp.undo()


@pytest.fixture(scope="module")
def client(env):
    db = env["tmp"] / "kg.sqlite"
    s = Store(db)
    Mapper(load_knowledge_model(conventions=scopes_for(P))).run(
        read_blind_export(ROOT / "data/blind/alpha/names_paths.csv"), s, P)
    s.conn.close()
    app = create_app(db, seed=False, serve_web=False)
    with TestClient(app) as c:
        c.db = db
        yield c
    from projectmodel.db import backend
    backend.SQLITE_ANY_THREAD = False


def occupied(c, n=2):
    nodes = c.get(f"{API}/nodes", params={"kind": "point", "q": "Occupied status", "limit": 50}).json()["nodes"]
    return [x["id"] for x in nodes if x["label"] == "Occupied status"][:n]


def mine(c, **params):
    return c.get("/api/memory/journal", params=params).json()["episodes"]


# consent, and every action in the journal ----------------------------------------------------------------------------

def test_consent_is_asked_once_and_nothing_is_recorded_before(client):
    c = client.get("/api/memory/consent").json()
    assert c["asked"] is False and c["recording"] is False and c["why"] and c["how"]
    a = occupied(client, 1)
    assert client.post(f"{API}/review/decide", json={"action": "accept", "ids": a}).status_code == 200
    assert mine(client) == []                                    # not asked yet: nothing written
    c = client.post("/api/memory/consent", json={"recording": True}).json()
    assert c["asked"] and c["recording"] and c["consent"]["history"][-1]["recording"] is True


def test_review_setup_and_agent_actions_are_in_the_journal(client):
    client.post("/api/memory/consent", json={"recording": True})
    rows = client.get(f"{API}/review").json()["items"]
    keep = ("Occupied status", "Space Temperature")            # left for the rule tests: no person decided them
    nodes = [r["id"] for r in rows if r["target"] == "node" and r["label"] not in keep]
    edges = [r["id"] for r in rows if r["target"] == "edge"]
    client.post(f"{API}/review/decide", json={"action": "accept", "ids": nodes[:2]})
    client.post(f"{API}/review/decide", json={"action": "reject", "ids": nodes[2:3] + edges[:1]})
    client.post(f"{API}/review/decide", json={"action": "accept_agreed"})
    acts = {e["action"] for e in mine(client, kind="review")}
    assert {"accept", "reject"} <= acts

    # the guided setup: an answer, a bulk accept, publishing
    it = state.Intake.create("Journal Lab")
    it.set_step("schedules", [{"id": "f1", "kind": "unit", "label": "Unit FVAV", "data": {"type": "FVAV"},
                               "src": {"file": "m.pdf"}, "method": "parsed", "conf": 0.5, "step": "schedules",
                               "ask": {"q": "Type?", "field": "type", "options": []}},
                              {"id": "f2", "kind": "unit", "label": "Unit VAV", "data": {"type": "VAV"},
                               "src": {"file": "m.pdf"}, "method": "parsed", "conf": 0.5, "step": "schedules",
                               "ask": {"q": "Type?", "field": "type", "options": []}}], [])
    r = client.post(f"/api/setup/{it.slug}/facts/f1/answer", json={"status": "confirmed"}).json()
    assert r["asks"] == []
    assert client.post(f"/api/setup/{it.slug}/questions/accept-all").json()["confirmed"] == 1
    setup = mine(client, kind="setup_answer")
    assert [e["action"] for e in setup] == ["confirmed_all", "confirmed"]
    assert setup[0]["project"] == it.project

    # the agent dock: the request and its answer
    client.app.state.agent_router = Router(AIConfig(project="t"), providers={"claude": Scripted(["It is AHU-1."] * 4)})
    try:
        client.post("/api/agent/ask", json={"question": "Which unit feeds VAV 1?", "screen": {"page": "tree",
                                                                                           "project": P}})
    finally:
        client.app.state.agent_router = None
    [ask] = mine(client, kind="agent")
    assert ask["summary"] == "Asked: Which unit feeds VAV 1?" and ask["detail"]["answer"] == "It is AHU-1."

    # word search, and one episode open
    assert any(e["kind"] == "agent" for e in mine(client, q="feeds VAV"))
    assert client.get(f"/api/memory/journal/{ask['id']}").json()["own"] is True


def test_recording_off_stops_the_journal_and_a_person_deletes_their_own(client):
    client.post("/api/memory/consent", json={"recording": True})
    n = len(mine(client))
    client.post("/api/memory/consent", json={"recording": False})
    client.post(f"{API}/review/decide", json={"action": "accept", "ids": occupied(client, 1)})
    assert len(mine(client)) == n                                # off: nothing new
    one = mine(client)[0]["id"]
    assert client.post("/api/memory/journal/forget", json={"ids": [one]}).json()["deleted"] == 1
    assert client.get(f"/api/memory/journal/{one}").status_code == 404
    s = Store(client.db)
    other = journal.set_consent(s, "ben", True) and journal.record(s, "teach", "ben", "Ben's own note")
    s.conn.close()
    assert client.get(f"/api/memory/journal/{other}").status_code == 404   # someone else's, not evidence: hidden
    assert client.post("/api/memory/journal/forget", json={"all": True}).json()["deleted"] == n - 1
    assert mine(client) == []
    client.post("/api/memory/consent", json={"recording": True})


# the same fix twice -> "save as a rule?" -> the next project uses it ---------------------------------------------------

def test_a_fix_made_twice_asks_and_once_saved_the_next_project_says_used_rule_x(client, env):
    client.post("/api/memory/consent", json={"recording": True})
    a, b = occupied(client, 2)
    r1 = client.post(f"{API}/review/decide", json={"action": "fix", "ids": [a], "class": WANT}).json()
    assert r1["asks"] == []
    r2 = client.post(f"{API}/review/decide", json={"action": "fix", "ids": [b], "class": WANT}).json()
    [ask] = r2["asks"]
    assert ask["question"] == "Save this as a rule?"
    assert [c["key"] for c in ask["choices"]] == ["project", "everywhere", "no"]
    assert client.get("/api/memory/asks", params={"project": P}).json()["asks"][0]["id"] == ask["id"]
    assert any(p["id"] == ask["id"] for p in client.get("/api/memory/pending").json()["pending"])

    saved = client.post(f"/api/memory/asks/{ask['id']}", json={"choice": "everywhere"}).json()
    assert saved["saved"] and saved["proposal"]["scope"] == "global"
    assert client.get("/api/memory/asks", params={"project": P}).json()["asks"] == []

    # The next run: mapped after the click, the rule decides the other occupied points and is named in the
    # provenance. (The names-only export groups no point on VAV equipment, so a VAV rule changes nothing there: the
    # dev check says 0 changed. The next *building* is tested with setup answers below.)
    s = Store(client.db)
    Mapper(load_knowledge_model(conventions=scopes_for(P))).run(
        read_blind_export(ROOT / "data/blind/alpha/names_paths.csv"), s, P)
    s.conn.close()
    other = next(x for x in occupied(client, 10) if x not in (a, b))
    d = client.get(f"{API}/nodes/{other}").json()
    assert d["node"]["class"] == WANT and d["node"]["method"] == "rule"
    refs = d["attrs"]["convention"]
    assert f"global:{ask['id']}" in refs
    used = client.get("/api/memory/rules/used", params={"refs": refs}).json()["used"]
    rule = next(u for u in used if u["id"] == ask["id"])
    assert rule["lane"] == "rule" and WANT in rule["text"]

    # On the Memory pages: the rule, who saved it, its uses, the evidence that taught it, what the project taught.
    items = client.get("/api/memory/items", params={"project": P}).json()
    it = next(i for i in items["items"] if i["id"] == ask["id"])
    assert it["lane"] == "rule" and it["taught_here"] and it["used"] > 0 and it["author"] == ME
    one = client.get(f"/api/memory/items/{ask['id']}", params={"project": P}).json()
    assert {e["id"] for e in one["evidence"]} == {a, b}
    assert all(e["link"].startswith(f"/p/{P}/tree?node=") for e in one["evidence"])
    assert one["proposal"]["dev_score"]["ok"] and one["history"][0]["action"] == "saved"
    act = client.get("/api/memory/activity").json()["activity"]
    assert act[0]["what"] == "saved" and act[0]["id"] == ask["id"]


def test_no_refuses_and_a_bad_everywhere_is_refused_with_its_reason(client):
    client.post("/api/memory/consent", json={"recording": True})
    pts = client.get(f"{API}/nodes", params={"kind": "point", "q": "Space Temperature", "limit": 50}).json()["nodes"]
    for x in [x["id"] for x in pts if x["label"] == "Space Temperature"][:2]:   # wrong: they are temperature sensors
        r = client.post(f"{API}/review/decide", json={"action": "fix", "ids": [x], "class": WANT})
    [ask] = r.json()["asks"]
    bad = client.post(f"/api/memory/asks/{ask['id']}", json={"choice": "everywhere"})
    assert bad.status_code == 422 and "lowers the dev-set score" in bad.json()["detail"]
    no = client.post(f"/api/memory/asks/{ask['id']}", json={"choice": "no"}).json()
    assert no["saved"] is False and no["proposal"]["status"] == "rejected"


def unit(fid, value):
    return {"id": fid, "kind": "unit", "label": f"Unit {value}", "data": {"type": value}, "src": {"file": "m.pdf"},
            "method": "parsed", "conf": 0.5, "step": "schedules",
            "ask": {"q": "Which type?", "field": "type", "options": []}}


def test_a_setup_answer_given_twice_is_saved_for_the_contractor_and_the_next_building_uses_it(client):
    client.post("/api/memory/consent", json={"recording": True})
    first = state.Intake.create("Troop D")                  # Ozark Valley Controls (conventions/projects.yaml)
    assert first.project == "troop-d/documents"
    first.set_step("schedules", [unit("u1", "FVAV"), unit("u2", "FVAV")], [])
    fix = {"status": "fixed", "value": "Fan-powered VAV", "field": "type"}
    assert client.post(f"/api/setup/{first.slug}/facts/u1/answer", json=fix).json()["asks"] == []
    [ask] = client.post(f"/api/setup/{first.slug}/facts/u2/answer", json=fix).json()["asks"]
    assert [c["key"] for c in ask["choices"]] == ["project", "designer", "contractor", "no"]
    assert client.post(f"/api/memory/asks/{ask['id']}", json={"choice": "contractor"}).json()["saved"]

    nxt = state.Intake.create("Crime Lab Demo")              # the same contractor's next building
    nxt.set_step("schedules", [unit("v1", "FVAV")], [])
    f = client.get(f"/api/setup/{nxt.slug}/facts").json()["facts"]
    v1 = next(x for x in f if x["id"] == "v1")
    assert v1["data"]["type"] == "Fan-powered VAV" and v1["method"] == "rule"
    [u] = client.get("/api/memory/rules/used", params={"refs": v1["rules"]}).json()["used"]
    assert u["id"] == ask["id"] and u["scope"] == "contractor/ozark-valley-controls"


# every entry: edit, pause, forget --------------------------------------------------------------------------------------

def test_every_entry_can_be_taught_edited_paused_and_forgotten(client, env):
    client.post("/api/memory/consent", json={"recording": True})
    t = client.post("/api/memory/remember", json={"scope": "site/alpha", "text": "The owner calls the plant room MER-1",
                                                  "project": P}).json()["item"]
    iid = t["id"]
    e = client.patch(f"/api/memory/items/{iid}", json={"text": "The owner calls the plant room MER-1 (level B1)"})
    assert e.json()["item"]["text"].endswith("(level B1)")
    assert client.post(f"/api/memory/items/{iid}/pause").json()["item"]["status"] == "paused"
    assert client.post(f"/api/memory/items/{iid}/resume").json()["item"]["status"] == "active"
    assert client.delete(f"/api/memory/items/{iid}").json() == {"forgotten": iid}
    assert client.get(f"/api/memory/items/{iid}").status_code == 404
    acts = [x["action"] for x in mine(client, kind="memory")]
    assert acts[:5] == ["forgot", "resumed", "paused", "edited", "remember"]
    assert client.patch(f"/api/memory/items/{iid}", json={"text": "x"}).status_code == 404
    bad = client.post("/api/memory/remember", json={"scope": "nowhere", "text": "x"})
    assert bad.status_code == 422

    # a saved rule too: pause it (the next run does not use it), resume, edit its class
    rule = next(i for i in client.get("/api/memory/items", params={"lane": "rule"}).json()["items"]
                if i["scope"] == "global")
    assert client.post(f"/api/memory/items/{rule['id']}/pause").json()["item"]["status"] == "paused"
    km = load_knowledge_model(conventions=scopes_for(P))
    assert not any(h.origin == f"global:{rule['id']}" for h in km.class_hints)
    assert client.post(f"/api/memory/items/{rule['id']}/resume").json()["item"]["status"] == "active"
    wrong = client.patch(f"/api/memory/items/{rule['id']}", json={"changes": {"class": "Not_A_Class"}})
    assert wrong.status_code == 422
    assert client.get(f"/api/memory/items/{rule['id']}").json()["fields"]["class"] == WANT


def test_skills_and_tribal_knowledge(client):
    sk = client.get("/api/memory/skills").json()["skills"]
    assert any(x["name"] == "classify-vav-points" for x in sk)
    assert "## Procedure" in client.get("/api/memory/skills/classify-vav-points").json()["body"]
    assert client.get("/api/memory/skills/nope").status_code == 404
    s = Store(client.db)
    from projectmodel import notes
    notes.add_note(s, P, "project", "", "Alpha", "naming", "The owner calls the boiler room BR-2.", "Ana")
    s.conn.close()
    r = client.post("/api/memory/learn", json={"project": P}).json()
    assert r["remembered"] >= 1
    texts = [i["text"] for i in client.get("/api/memory/items", params={"project": P}).json()["items"]]
    assert any("BR-2" in t for t in texts)


# the hook for D3 (I/O plan) and D4 (agent proposals), with a stub step -------------------------------------------------

def stub_io_plan(project: str, rows: list[dict]) -> list[dict]:
    """What D3's reader does with saved I/O plan rules: apply each, name it in the row's provenance."""
    out = []
    for r in rows:
        for rule in memory.edit_rules(project, "io_plan"):
            w = rule["when"]
            if r.get(w["field"]) == w["value"]:
                r = r | {w["field"]: rule["then"]["value"], "rules": [f"{rule['scope']}:{rule['id']}"]}
        out.append(r)
    return out


def test_the_d3_hook_records_asks_and_a_saved_edit_rule_is_applied(client):
    client.post("/api/memory/consent", json={"recording": True})
    q = "troop-d/documents"
    rule = {"area": "io_plan", "when": {"field": "spare_pct", "value": 10}, "then": {"value": 20}}
    body = {"kind": "io_plan", "summary": "Spare I/O 10% → 20% on AHU-1", "project": q, "action": "edit",
            "detail": {"row": "AHU-1"}, "rule": rule}
    r1 = client.post("/api/memory/episodes", json=body).json()
    assert r1["episode"] and r1["asks"] == []
    r2 = client.post("/api/memory/episodes", json=body | {"summary": "Spare I/O 10% → 20% on AHU-2"}).json()
    [ask] = r2["asks"]
    assert ask["payload"]["kind"] == "edits"
    # D3 registers the io_plan area: everywhere is offered, checked on Troop D's point schedule first
    assert [c["key"] for c in ask["choices"]] == ["project", "designer", "contractor", "everywhere", "no"]
    client.post(f"/api/memory/asks/{ask['id']}", json={"choice": "contractor"})
    # The next project of the same contractor gets it; the row names the rule; the screen says it in words.
    [row] = stub_io_plan("crime-lab-demo/documents", [{"unit": "AHU-1", "spare_pct": 10}])
    assert row["spare_pct"] == 20 and row["rules"] == [f"contractor/ozark-valley-controls:{ask['id']}"]
    [u] = client.get("/api/memory/rules/used", params={"refs": row["rules"]}).json()["used"]
    assert u["id"] == ask["id"] and "io_plan" in u["text"]
    assert client.post("/api/memory/episodes", json=body | {"kind": "gossip"}).status_code == 422
    assert client.post("/api/memory/episodes", json=body | {"rule": {"area": "io_plan"}}).status_code == 422


def test_the_python_hook_records_nothing_without_consent(tmp_path):
    s = Store(":memory:")
    assert memory_hooks.action(s, "edit", "zoe", "Moved AHU-1 to controller 2", project="x/documents") == \
        {"episode": None, "asks": []}
    journal.set_consent(s, "zoe", True)
    res = memory_hooks.action(s, "edit", "zoe", "Moved AHU-1 to controller 2", project="x/documents",
                              rule={"area": "io_plan", "when": {"field": "controller", "value": 1},
                                    "then": {"value": 2}})
    ep = journal.episode(s, res["episode"])
    assert ep["signature"] == memory_hooks.signature(ep["detail"]["rule"]) and res["asks"] == []
    assert memory_hooks.asks_for(s, "x/documents", "nobody") == []
    assert json.loads(json.dumps(res))
