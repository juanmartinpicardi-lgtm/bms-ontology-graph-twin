"""D4, agent actions (plan-delivery §6.3): screen tools, edit proposals that wait for a person, and the voice routes.

No network: the text agent runs on a scripted model, the voice token is stubbed. The real Gemini Live runs are in
scripts/voice_harness.py (reports/voice/)."""
import json
import re
import shutil
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from projectmodel import journal
from projectmodel import proposals as pr
from projectmodel.adapters.haystack import read_blind_export
from projectmodel.agent import actions
from projectmodel.agent.chat import Agent
from projectmodel.agent_tools import GraphTools
from projectmodel.ai import ModelResponse, Router, Scripted
from projectmodel.ai.config import AIConfig
from projectmodel.ai.providers import ToolCall
from projectmodel.api.main import create_app
from projectmodel.db.store import REVIEW, Store
from projectmodel.knowledge_model import load_knowledge_model
from projectmodel.mapper.pipeline import Mapper

ROOT = Path(__file__).resolve().parents[1]
P = "alpha/names_paths"
ME = "tester@example.com"


@pytest.fixture(scope="module")
def km():
    return load_knowledge_model()


@pytest.fixture(scope="module")
def db(tmp_path_factory, km):
    path = tmp_path_factory.mktemp("d4") / "kg.sqlite"
    s = Store(path)
    Mapper(km).run(read_blind_export(ROOT / "data/blind/alpha/names_paths.csv"), s, P)
    journal.set_consent(s, ME, True)
    s.conn.close()
    return path


@pytest.fixture(autouse=True)
def library_copy(tmp_path, monkeypatch):
    """Swaps may file a library entry: into a copy, never library/."""
    lib = tmp_path / "library"
    shutil.copytree(ROOT / "library", lib)
    monkeypatch.setattr(pr, "LIBRARY_ROOT", lib)
    return lib


@pytest.fixture
def s(db):
    st = Store(db)
    yield st
    st.conn.close()


@pytest.fixture
def tools(s, km):
    return GraphTools(s, km, P)


# resolving names ---------------------------------------------------------------------------------------------------

def test_spoken_names_resolve_to_classes_and_nodes(km, tools):
    assert pr.class_of(km, "heat exchanger") == "Heat_Exchanger"
    assert pr.class_of(km, "chillers", "equipment") == "Chiller"
    assert pr.class_of(km, "chilled water loop") == "Chilled_Water_System"
    chillers = pr.resolve(tools, km, "the chillers", many=True)
    assert sorted(n["name"] for n in chillers) == ["CH-1", "CH-2", "CH-3"]
    assert [n["name"] for n in pr.resolve(tools, km, "chilled water loop")] == ["Waterside Chilled Water Plant"]
    with pytest.raises(pr.ProposalError) as e:
        pr.resolve(tools, km, "nothing like this")
    assert "No equipment" in str(e.value)
    assert pr.many("the chillers") and pr.many("all VAVs") and not pr.many("CH-1") and not pr.many("chilled water loop")


def test_only_a_clear_yes_confirms():
    assert pr.is_yes("Yes, go ahead") and pr.is_yes("confirm") and pr.is_yes("yeah do it")
    assert not pr.is_yes("") and not pr.is_yes("no") and not pr.is_yes("yes, but wait") and not pr.is_yes("maybe")
    assert not pr.is_yes("yes but") and not pr.is_yes("yes, but not CH-3") and not pr.is_yes("yes, change it to York")


# proposals ----------------------------------------------------------------------------------------------------------

def test_add_heat_exchanger_waits_then_confirm_applies(s, km, tools):
    p = pr.propose_add(s, km, tools, P, "heat exchanger", on="chilled water loop", person=ME, source="voice")
    assert p["status"] == "proposed" and p["method"] == "llm" and p["kind"] == "add"
    nid = p["ops"][0]["id"]
    assert p["ops"][0]["class"] == "Heat_Exchanger" and p["ops"][1] == {
        "op": "add_edge", "src": "eq:Waterside Chilled Water Plant", "rel": "hasPart", "dst": nid, "attrs": {}}
    # nothing in the graph yet; it waits in the proposals list
    assert s.conn.execute("SELECT 1 FROM nodes WHERE project = ? AND id = ?", (P, nid)).fetchone() is None
    assert p["id"] in [x["id"] for x in pr.listing(s, P)]
    # a voice confirmation that is not a clear yes is refused
    with pytest.raises(pr.ProposalError, match="clear yes"):
        pr.decide(s, km, P, p["id"], "confirm", ME, via="voice", heard="hmm")
    done = pr.decide(s, km, P, p["id"], "confirm", ME, via="voice", heard="yes please")
    assert done["status"] == "confirmed" and done["heard"] == "yes please" and done["decided_via"] == "voice"
    row = s.conn.execute("SELECT * FROM nodes WHERE project = ? AND id = ?", (P, nid)).fetchone()
    assert (row["method"], row["status"], row["source"], row["class"]) == ("human", "confirmed", REVIEW, "Heat_Exchanger")
    assert '"assisted_by": "agent"' in row["attrs"] and p["id"] in row["attrs"]
    edge = s.conn.execute("SELECT * FROM edges WHERE project = ? AND dst = ? AND rel = 'hasPart'", (P, nid)).fetchone()
    assert edge["status"] == "confirmed" and edge["method"] == "human"
    with pytest.raises(pr.ProposalError, match="already confirmed"):
        pr.decide(s, km, P, p["id"], "reject", ME)
    # proposal and decision are both in the journal
    eps = [e for e in journal.episodes(s, person=ME, kind="edit") if e["detail"].get("proposal") == p["id"]]
    assert sorted(e["action"] for e in eps) == ["confirm", "propose"]


def test_scoring_skips_points_a_person_added(s, km, tools):
    """A point added by a confirmed proposal has no export record and no answer: scoring and the learning loop skip
    it instead of failing (they read source_id of every point)."""
    from projectmodel.scoring.learning import truth
    from projectmodel.scoring.score import load_ground_truth, score_project
    p = pr.propose_add_point(s, km, tools, P, "VAV-1-2-14", "zone air humidity sensor", person=ME)
    pr.decide(s, km, P, p["id"], "confirm", ME)
    gt = load_ground_truth("alpha")
    out = score_project(s, P, gt, km, accept=0.9)
    assert out["points"] == len(gt.key)
    assert p["ops"][0]["id"] not in truth(s, P, gt)


def test_the_same_edit_confirmed_twice_asks_to_save_a_rule(s, km, tools, library_copy):
    """D5: a confirmed proposal is a signed edit (by class), so the second identical one asks "save as a rule?"."""
    first = pr.propose_swap_model(s, km, tools, P, "CH-1", "York", "YLAA0070SJ46XFB", person=ME)
    assert pr.rule_of(first) == {"area": "equipment_model", "when": {"class": ["Chiller"]},
                                 "then": {"make": "York", "model": "YLAA0070SJ46XFB"}}
    assert pr.decide(s, km, P, first["id"], "confirm", ME)["asks"] == []
    second = pr.propose_swap_model(s, km, tools, P, "CH-2", "York", "YLAA0070SJ46XFB", person=ME)
    done = pr.decide(s, km, P, second["id"], "confirm", ME)
    assert done["asks"] and actions.card(done)["asks"] == done["asks"]
    # a rejection teaches nothing
    third = pr.propose_swap_model(s, km, tools, P, "CH-3", "York", "YLAA0070SJ46XFB", person=ME)
    assert pr.decide(s, km, P, third["id"], "reject", ME)["asks"] == []
    ep = journal.episodes(s, person=ME, kind="edit", action="confirm")[0]
    assert ep["detail"]["rule"]["area"] == "equipment_model"


def test_swap_chillers_checks_the_library_and_files_an_entry(s, km, tools, library_copy):
    p = pr.propose_swap_model(s, km, tools, P, "the chillers", "Carrier", "30XV", person=ME)
    assert [o["op"] for o in p["ops"]] == ["set_attrs"] * 3
    lib = p["detail"]["library"]
    assert lib["entry"] is None and lib["make"] == "Carrier" and "in the library yet" in lib["why"]
    card = actions.card(p)
    assert card["notes"] and "Library" in card["notes"][0]
    out = pr.decide(s, km, P, p["id"], "confirm", ME)
    assert any("carrier-30xv" in a for a in out["applied"])
    entry = (library_copy / "entries/carrier-30xv/entry.yaml").read_text()
    assert "status: proposed" in entry and "Chiller" in entry
    ch = s.conn.execute("SELECT attrs FROM nodes WHERE project = ? AND label = 'CH-2'", (P,)).fetchone()
    assert '"model": "30XV"' in ch["attrs"] and '"make": "Carrier"' in ch["attrs"]
    # known make and model: the library entry is named and the swap is more confident
    q = pr.propose_swap_model(s, km, tools, P, "CH-1", "York", "YLAA0070SJ46XFB", person=ME)
    assert q["detail"]["library"]["entry"] == "york-ylaa0070sj46xfb" and q["confidence"] == 0.8
    pr.decide(s, km, P, q["id"], "reject", ME)


def test_remove_rename_move_and_add_point(s, km, tools):
    rm = pr.propose_remove(s, km, tools, P, "CT-2", person=ME)
    rn = pr.propose_rename(s, km, tools, P, "CT-1", "CT-1 North", person=ME)
    pts = tools.find_nodes("Leaving Temp", kind="point")["nodes"]
    pid = next(x["id"] for x in pts if x["equipment"]["name"] == "CH-1")
    mv = pr.propose_move_point(s, km, tools, P, pid, "CH-2", person=ME)
    ap = pr.propose_add_point(s, km, tools, P, "CH-1", "chilled water supply flow sensor", person=ME)
    assert ap["ops"][0]["class"] and ap["ops"][1]["rel"] == "hasPoint"
    for p in (rm, rn, mv, ap):
        pr.decide(s, km, P, p["id"], "confirm", ME)
    q = lambda nid: s.conn.execute("SELECT * FROM nodes WHERE project = ? AND id = ?", (P, nid)).fetchone()  # noqa: E731
    assert q(rm["ops"][0]["id"])["status"] == "rejected"
    assert q(rn["ops"][0]["id"])["label"] == "CT-1 North"
    edge = s.conn.execute("SELECT src FROM edges WHERE project = ? AND rel = 'hasPoint' AND dst = ? AND status != "
                          "'rejected'", (P, pid)).fetchall()
    assert [e["src"] for e in edge] == ["eq:Waterside Chilled Water Plant/CH-2"]
    assert q(ap["ops"][0]["id"])["kind"] == "point"
    # a rejected proposal writes nothing
    x = pr.propose_add(s, km, tools, P, "pump", on="chilled water loop", person=ME)
    pr.decide(s, km, P, x["id"], "reject", ME)
    assert q(x["ops"][0]["id"]) is None


def test_ambiguous_or_unknown_names_ask_instead_of_guessing(s, km, tools):
    out = actions.propose(s, km, tools, P, "propose_add", {"what": "flux capacitor"}, person=ME)
    assert "No equipment class" in out["error"]
    out = actions.propose(s, km, tools, P, "propose_rename", {"target": "AHU", "new_name": "X"}, person=ME)
    assert "which one" in out["error"] and out["candidates"]
    out = actions.propose(s, km, tools, P, "decide_proposal", {"decision": "confirm"}, person=ME, heard="")
    assert "error" in out
    # "all" on its own (a real Live API call did this for "swap the chillers") never means every node
    for vague in ("all", "the", "everything all"):
        out = actions.propose(s, km, tools, P, "propose_swap_model",
                              {"target": vague, "make": "Carrier", "model": "30XV"}, person=ME)
        assert "Which equipment" in out["error"], vague


# the text agent ----------------------------------------------------------------------------------------------------

def tool_use(*calls, text=""):
    content = ([{"type": "text", "text": text}] if text else []) + [
        {"type": "tool_use", "id": f"tu_{i}", "name": n, "input": a} for i, (n, a) in enumerate(calls)]
    return ModelResponse(text=text, content=content, stop_reason="tool_use", input_tokens=200, output_tokens=40,
                         tool_calls=[ToolCall(f"tu_{i}", n, a) for i, (n, a) in enumerate(calls)])


def test_text_agent_drives_the_screen_and_proposes(s, km, tools):
    scripted = Scripted([tool_use(("show_floor", {"floor": "2"}), ("set_view", {"xray": True})), "Floor 2, X-ray on.",
                         tool_use(("propose_add", {"what": "heat exchanger", "on": "chilled water loop"})),
                         "I proposed HX: confirm?"])
    a = Agent(Router(AIConfig(project="t"), providers={"claude": scripted}), tools=tools, project=P, store=s, person=ME)
    names = [t["name"] for t in a.tool_defs()]
    assert {"navigate", "show_floor", "set_view", "propose_add", "decide_proposal"} <= set(names)
    seen = []
    res = a.run([], "go to floor 2 and X-ray it", {}, emit=seen.append)
    ui = [e.data for e in seen if e.type == "ui"]
    assert ui == [{"tool": "show_floor", "args": {"floor": "2"}}, {"tool": "set_view", "args": {"xray": True}}]
    assert [st["summary"] for st in res.steps] == ["on screen", "on screen"]
    seen.clear()
    a.run([], "add a heat exchanger on the chilled water loop", {}, emit=seen.append)
    cards = [e.data for e in seen if e.type == "proposal"]
    assert len(cards) == 1 and cards[0]["status"] == "proposed" and cards[0]["summary"].startswith("Add HX-")


def test_screen_action_resolves_names(km, tools):
    out = actions.screen_action("navigate", {"page": "equipment", "equipment": "AHU-2"}, tools, km)
    assert out["action"]["resolved"]["equipment"]["id"] == "eq:Airside AHU-2"
    assert "error" in actions.screen_action("navigate", {"page": "nowhere"}, tools, km)
    assert "error" in actions.screen_action("show_floor", {}, tools, km)


# coverage: every viewer command and every twin control has a tool call -------------------------------------------

def test_every_viewer_command_and_control_is_covered():
    doc = (ROOT / "docs/viewer-commands.md").read_text()
    table = re.findall(r"^\| `(\w+)` \|", doc, re.M)
    read_only = {"stats", "state", "list", "parts", "points", "values"}  # they read the view, they change nothing
    assert set(table) - read_only <= actions.VIEWER_COMMANDS_COVERED, set(table) - read_only
    # the twin's toolbar buttons (app/digital_twin.html) each map to a COVERAGE row
    twin = (ROOT / "src/projectmodel/app/digital_twin.html").read_text()
    buttons = set(re.findall(r'id="(\w+Btn|resetCam|timeRange|dateIn|modeSeg|explodeSeg|cutRange)"', twin))
    keys = " ".join(actions.COVERAGE)
    want = {"overlayBtn": "data overlay", "surrBtn": "surroundings", "systemsBtn": "systems", "labelsBtn": "labels",
            "cutBtn": "section", "planBtn": "floor plan", "resetCam": "reset view", "timeRange": "time of day",
            "hqBtn": "high quality", "modeSeg": "analysis", "explodeSeg": "exploded", "notesBtn": None,
            "cutRange": "section", "nowBtn": "twin: now", "dateIn": "time of year", "seasonBtn": "twin: season",
            "weatherBtn": "twin: weather"}
    for b in buttons:
        assert b in want, f"twin control {b} has no voice mapping"
        assert want[b] is None or want[b] in keys, b
    # every tool named in COVERAGE exists, and every page in the menu is a navigate target
    names = {t["name"] for t in actions.SCREEN_TOOLS} | actions.PROPOSE_NAMES  # D10: a page's propose buttons
    assert {tool for tool, _ in actions.COVERAGE.values()} <= names
    nav = (ROOT / "web/src/nav.ts").read_text()
    for key in re.findall(r'\{ key: "([\w-]+)"', nav):
        assert key in actions.PAGES, f"menu page {key} has no navigate key"


def test_live_declarations_shape():
    decl = actions.live_declarations(actions.tool_defs(voice=True))
    assert {d["name"] for d in decl} >= {"navigate", "set_view", "propose_swap_model", "ask_expert"}
    assert all("parametersJsonSchema" in d and d["description"] for d in decl)


# the API -------------------------------------------------------------------------------------------------------------

@pytest.fixture
def client(db, monkeypatch):
    monkeypatch.setenv("PM_DEV_USER", ME)
    app = create_app(db, seed=False, serve_web=False)
    app.state.agent_router = Router(AIConfig(project="test-project"), providers={})
    app.state.live_token = lambda cfg: {"token": "tok-123", "expires_at": 2e9, "kind": "test"}
    with TestClient(app) as c:
        yield c
    from projectmodel.db import backend
    backend.SQLITE_ANY_THREAD = False


def test_live_session_config(client):
    r = client.get("/api/agent/live", params={"project": P})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["token"] == "tok-123" and d["model"] == "gemini-3.8-live" and d["regions"][:2] == ["us", "us-central1"]
    assert d["endpoints"][0]["url"].startswith("wss://aiplatform.us.rep.googleapis.com/ws/")
    assert d["endpoints"][1]["url"].startswith("wss://us-central1-aiplatform.googleapis.com/ws/")
    assert d["endpoints"][0]["model"] == "projects/test-project/locations/us/publishers/google/models/gemini-3.8-live"
    names = {t["name"] for t in d["tools"]}
    assert {"navigate", "propose_add", "ask_expert", "find_nodes"} <= names
    # the project's own sequences, the simulation and dictated forms are the voice model's too
    assert {"read_sequence", "simulate", "fill_form"} <= names
    assert "Edits" in d["system"] and "Simulation" in d["system"] and "fill_form" in d["system"]
    # one voice for every session (it changed between sessions when Live picked it)
    assert d["voice"] == "Charon" and d["language"] == "en-US"
    # no project open: no proposals, no graph reads; forms still (a new building has no project yet)
    names = {t["name"] for t in client.get("/api/agent/live").json()["tools"]}
    assert "propose_add" not in names and "navigate" in names and "fill_form" in names
    assert "read_sequence" not in names


def test_voice_tool_route_and_proposals(client):
    r = client.post("/api/agent/tool", json={"name": "propose_swap_model", "project": P,
                                             "args": {"target": "the chillers", "make": "Carrier", "model": "30XV"}})
    card = r.json()["result"]["proposal"]
    assert card["source"] == "voice" and card["status"] == "proposed"
    listed = client.get(f"/api/projects/{P}/proposals").json()["proposals"]
    assert card["id"] in [p["id"] for p in listed]
    # the model cannot confirm on its own: the person's words must be a yes
    r = client.post("/api/agent/tool", json={"name": "decide_proposal", "project": P, "heard": "what about CH-4",
                                             "args": {"id": card["id"], "decision": "confirm"}})
    assert "not confirmed" in r.json()["result"]["error"]
    r = client.post("/api/agent/tool", json={"name": "decide_proposal", "project": P, "heard": "yes",
                                             "args": {"id": card["id"], "decision": "confirm"}})
    assert r.json()["result"]["decided"]["status"] == "confirmed"
    # a click on the card
    c2 = client.post("/api/agent/tool", json={"name": "propose_rename", "project": P,
                                              "args": {"target": "CH-3", "new_name": "CH-3 East"}}).json()["result"]["proposal"]
    r = client.post(f"/api/projects/{P}/proposals/{c2['id']}/decide", json={"decision": "reject"})
    assert r.json()["proposal"]["status"] == "rejected" and r.json()["proposal"]["decided_by"] == ME
    r = client.post(f"/api/projects/{P}/proposals/{c2['id']}/decide", json={"decision": "confirm"})
    assert r.status_code == 422
    # read tools and name resolution
    r = client.post("/api/agent/tool", json={"name": "find_nodes", "project": P, "args": {"query": "CH-1"}})
    assert r.json()["result"]["total"] >= 1
    r = client.get(f"/api/projects/{P}/resolve", params={"q": "AHU-2"})
    assert r.json()["nodes"][0]["id"] == "eq:Airside AHU-2"
    assert r.json()["ambiguous"] is False
    # "the AHU" when there are several: the dock asks which (voice-and-actions.md: ask when unclear)
    r = client.get(f"/api/projects/{P}/resolve", params={"q": "the AHU"}).json()
    assert r["ambiguous"] is True and len(r["nodes"]) > 1
    # "the AHUs": all of them, no question
    r = client.get(f"/api/projects/{P}/resolve", params={"q": "the AHUs"}).json()
    assert r["ambiguous"] is False and len(r["nodes"]) > 1


def test_live_session_is_logged_with_cost(client, db):
    r = client.post("/api/agent/live/log", json={
        "project": P, "region": "us", "seconds": 12.5, "input_tokens": 3000, "output_tokens": 800,
        "turns": [{"heard": "go to floor 2", "said": "Floor two.", "latency_ms": 900,
                   "tools": [{"name": "show_floor", "ok": True, "ms": 40}]}], "screen_notes": 3, "reconnects": 1})
    assert r.status_code == 200 and r.json()["cost_usd"] > 0
    st = Store(db)
    row = st.conn.execute("SELECT * FROM llm_calls WHERE id = ?", (r.json()["call_id"],)).fetchone()
    st.conn.close()
    assert row["job"] == "agent_voice_live" and row["model"] == "gemini-3.8-live" and "not stored" in row["input"]
    assert json.loads(row["input"])["screen_notes"] == 3
    assert "900" in row["output"]
    st = Store(db)
    eps = journal.episodes(st, person=ME, kind="agent")
    st.conn.close()
    assert any(e["action"] == "voice" and "floor 2" in e["summary"] for e in eps)


def test_twin_takes_viewer_commands():
    """The twin registers its commands with the shared command API (run for real in scripts/voice_harness.py)."""
    src = (ROOT / "src/projectmodel/app/digital_twin/main.js").read_text()
    assert 'viewer: "digital_twin"' in src and all(f"{c}:" in src for c in ("show_floor", "select", "highlight",
                                                                          "set_view", "focus"))
    tv = (ROOT / "src/projectmodel/twin_view.py").read_text()
    assert "commands.js" in tv and "window.Commands = Commands" in tv
