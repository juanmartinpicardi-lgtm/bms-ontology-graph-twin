"""The agent answers from the building on screen (agent/setup_tools.py, api/agent.py), with scripted models.

The fault this guards: inside a building's guided setup the dock sent the last opened project, so "what is this EF-6"
was answered from another building. Now the screen's `building` scopes the turn to that setup: its own tools, its own
facts in the context, and no graph tools of any project. An opened project behaves as before."""
import json

import pytest
from fastapi.testclient import TestClient

from projectmodel import library
from projectmodel.agent.chat import Agent, check_citations
from projectmodel.agent.setup_tools import SETUP_NAMES, SetupTools, call_setup, norm, tags_in
from projectmodel.ai import ModelResponse, Router, Scripted
from projectmodel.ai.config import AIConfig
from projectmodel.ai.providers import ToolCall
from projectmodel.api.main import create_app
from projectmodel.db.store import Store
from projectmodel.intake import state
from projectmodel.intake.state import Intake
from projectmodel.knowledge_model import load_knowledge_model
from projectmodel.mapper.pipeline import Mapper
from projectmodel.adapters.haystack import read_blind_export
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
P = "alpha/names_paths"
READY = AIConfig(project="test-project")


def fact(fid, kind, label, data, page, sheet, conf=0.85, ask=None):
    return {"id": fid, "kind": kind, "label": label, "data": data, "method": "rule", "conf": conf, "step": "plans",
            "ask": ask, "src": {"file": "Clinic_floor_plans.pdf", "page": page, "sheet": sheet, "bbox": [1, 2, 3, 4]}}


def clinic(root) -> Intake:
    """A building with its floor plans read, shaped like the Clinic sample: a roof fan that waits for its schedule
    row, a fan with a question, a confirmed room and floor."""
    it = Intake.create("Medical-Dental Clinic (sample model)", root=root)
    it.add_file("plans", "Clinic_floor_plans.pdf", b"%PDF-1.4 stand-in")
    it.set_step("plans", [
        fact("floor:RF", "floor", "Roof", {"floor": "RF", "name": "Roof", "rooms": 1}, 2, "M-103", conf=0.97),
        fact("room:1C06", "room", "1C06 Janitor", {"number": "1C06", "name": "Janitor", "floor": "L1"}, 0, "M-101",
             conf=0.95),
        fact("place:EF6", "placement", "EF-6 located in roof",
             {"tag": "EF-6", "normal": "EF6", "class": "Exhaust_Fan", "family": "ef", "floor": "RF", "room": None,
              "unit_xy": [1.0, 2.0], "occurrences": [{"bbox": [1, 2, 3, 4]}],
              "ai": {"why": "Exhaust fan EF-6 is drawn on the HVAC roof plan."}}, 2, "M-103"),
        fact("place:EF1", "placement", "EF-1 located in L1",
             {"tag": "EF-1", "normal": "EF1", "class": "Exhaust_Fan", "family": "ef", "floor": "L1", "room": None},
             0, "M-101", conf=0.6, ask={"q": "Which room does EF-1 sit in?", "field": "room",
                                        "options": [{"value": "1C06", "label": "1C06"}]}),
        fact("place:VAV106", "placement", "VAV-1-06 serves 1C06",
             {"tag": "VAV-1-06", "normal": "VAV106", "class": "VAV", "family": "vav", "floor": "L1", "room": "1C06"},
             0, "M-101", conf=0.95),
    ], ["Page 3 · M-103: Roof"])
    return it


@pytest.fixture
def intake_dir(tmp_path, monkeypatch):
    root = tmp_path / "intake"
    monkeypatch.setattr(state, "INTAKE_DIR", root)
    monkeypatch.setattr(state.Intake.__init__, "__defaults__", (root,))
    monkeypatch.setattr(state.Intake.create.__func__, "__defaults__", ("", root, False, None))
    return root


@pytest.fixture
def tools(intake_dir):
    return SetupTools(clinic(intake_dir))


# tag lookup -----------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("typed", ["ef6", "EF-6", "EF 6", "Ef_6", "ef-06", "EF.6"])
def test_a_tag_is_found_however_it_is_typed(tools, typed):
    assert norm(typed) == "EF6"
    r = tools.find(typed)
    assert r["exact"] == ["place:EF6"] and [i["id"] for i in r["items"]] == ["place:EF6"]
    assert r["items"][0]["read_in"] == {"file": "Clinic_floor_plans.pdf", "sheet": "M-103", "page": 3}


def test_tags_named_in_a_question():
    assert tags_in("what is this ef6 device") == ["EF6"]
    assert tags_in("is EF 6 the same as EF-06?") == ["EF6"]
    assert tags_in("compare VAV-1-06 and ahu 2") == ["VAV106", "AHU2"]
    assert tags_in("what is on the roof") == []


def test_find_by_class_floor_and_status(tools):
    assert {i["id"] for i in tools.find("exhaust fan")["items"]} == {"place:EF1", "place:EF6"}
    assert [i["id"] for i in tools.find(kind="placement", floor="roof")["items"]] == ["place:EF6"]
    assert {i["id"] for i in tools.find(status="confirmed")["items"]} == {"floor:RF", "room:1C06", "place:VAV106"}
    nothing = tools.find("chiller")
    assert nothing["total"] == 0 and "Medical-Dental Clinic" in nothing["searched"] and "Floor plans" in nothing["note"]


def test_an_item_says_where_it_was_read_its_status_and_what_is_not_known(tools):
    d = tools.item("place:EF6")
    assert d["tag"] == "EF-6" and d["class"] == "Exhaust_Fan" and d["floor"] == "roof"
    assert d["read_in"] == {"file": "Clinic_floor_plans.pdf", "sheet": "M-103", "page": 3}  # page 3, as a person counts
    assert d["status"] == "proposed" and "not confirmed" in d["status_means"]
    assert d["waits_for"] == "another document to agree" and "0.9" in d["why_proposed"]
    assert d["reader_note"] == "Exhaust fan EF-6 is drawn on the HVAC roof plan."
    assert "unit_xy" not in d["details"] and "occurrences" not in d["details"] and "ai" not in d["details"]
    steps = [x["step"] for x in d["not_known_yet"]]
    assert steps[0] == "Equipment schedules" and "Floor plans" not in steps
    assert "make, model" in d["not_known_yet"][0]["would_add"]
    # by tag too, in any spelling; an unknown id says so and names the building
    assert tools.item("ef 6")["id"] == "place:EF6"
    assert "Medical-Dental Clinic" in tools.item("place:EF99")["error"]
    # a unit with a room brings the room; one with a question brings the question
    assert tools.item("place:VAV106")["room"]["id"] == "room:1C06"
    assert tools.item("place:EF1")["question_for_you"]["q"] == "Which room does EF-1 sit in?"


def test_overview_and_questions(tools):
    ov = tools.overview()
    assert ov["building"] == "Medical-Dental Clinic (sample model)" and "not a project yet" in ov["state"]
    assert ov["steps_done"] == ["Floor plans"] and ov["steps_not_done"][0] == "Equipment schedules"
    assert ov["steps"][0]["found"] == {"floor": 1, "room": 1, "placement": 3}
    assert ov["steps"][0]["files"] == [{"name": "Clinic_floor_plans.pdf"}]
    assert ov["units_on_the_plans"] == {"Exhaust_Fan": 2, "VAV": 1}
    assert ov["questions_for_you"] == len(tools.it.open_questions())
    qs = tools.questions()
    assert qs["total"] == ov["questions_for_you"] and any(q["id"] == "place:EF1" for q in qs["questions"])
    assert call_setup(tools, "setup_find", {"query": "EF 6", "limit": 5})["exact"] == ["place:EF6"]
    assert "error" in call_setup(tools, "nope", {})


def test_the_standing_context_names_the_selected_and_the_mentioned_item(tools):
    p = tools.screen_packet([], "what is this ef6 device")
    assert p["scope"] == {"kind": "setup", "building": "Medical-Dental Clinic (sample model)",
                          "note": "Your tools read this building's setup only. It is not a project yet."}
    assert [c["id"] for c in p["named_in_question"]] == ["place:EF6"]
    assert p["named_in_question"][0]["read_in"]["sheet"] == "M-103" and "selected_on_screen" not in p
    assert p["building"]["steps_done"] == ["Floor plans"] and p["not_known_yet"][0]["step"] == "Equipment schedules"
    picked = tools.screen_packet(["place:EF6"], "what is this device")
    assert [c["id"] for c in picked["selected_on_screen"]] == ["place:EF6"] and "named_in_question" not in picked
    both = tools.screen_packet(["place:EF6"], "what is EF-6")  # selected and named: said once
    assert "named_in_question" not in both


# the agent loop -------------------------------------------------------------------------------------------------------

def tool_use(*calls):
    content = [{"type": "tool_use", "id": f"tu_{i}", "name": n, "input": a} for i, (n, a) in enumerate(calls)]
    return ModelResponse(text="", content=content, stop_reason="tool_use", input_tokens=200, output_tokens=40,
                         tool_calls=[ToolCall(f"tu_{i}", n, a) for i, (n, a) in enumerate(calls)])


def test_the_agent_in_a_setup_has_the_setup_tools_and_no_graph_tools(tools):
    scripted = Scripted([tool_use(("setup_find", {"query": "EF 6"})),
                         "EF-6 is an exhaust fan on the roof, read on M-103 page 3 [[place:EF6]] *likely*."])
    a = Agent(Router(READY, providers={"claude": scripted}), setup=tools)
    history: list[dict] = []
    res = a.run(history, "what is this ef6 device", tools.screen_packet([], "what is this ef6 device"))
    names = {t["name"] for t in scripted.requests[0][1].tools}
    assert SETUP_NAMES <= names and not {"find_nodes", "describe", "diagnose"} & names
    assert not {"propose_add", "decide_proposal"} & names  # nothing to edit: there is no graph yet
    system = scripted.requests[0][1].system
    assert "The building on screen: Medical-Dental Clinic (sample model)" in system and "# No project" not in system
    assert "Never answer from another building" in system
    assert res.steps[0]["name"] == "setup_find" and res.steps[0]["summary"] == "1 found"
    assert res.cited == ["place:EF6"] and res.bad_cites == [] and not res.repaired


def test_a_fact_in_the_context_may_be_cited_without_a_tool_call(tools):
    """The selected item came with the question (by rules): citing it is not an invented id."""
    scripted = Scripted(["It is exhaust fan EF-6 [[place:EF6]] *likely*, on the roof [[floor:RF]] *accepted*."])
    a = Agent(Router(READY, providers={"claude": scripted}), setup=tools)
    history: list[dict] = []
    res = a.run(history, "what is this device", tools.screen_packet(["place:EF6"], "what is this device"))
    assert len(scripted.requests) == 1 and res.bad_cites == [] and res.cited == ["place:EF6", "floor:RF"]
    assert "<screen_facts>" in history[0]["content"]
    # an id that is in neither the context nor a tool result is still caught
    assert check_citations("See [[place:EF7]].", history, tools) == ["place:EF7"]
    assert check_citations("See [[unit:AHU1]].", history, tools) == ["unit:AHU1"]


# the API: the scope follows the screen ----------------------------------------------------------------------------------

def events(text: str) -> list[tuple[str, dict]]:
    out = []
    for block in text.split("\n\n"):
        name, data = "message", ""
        for line in block.splitlines():
            if line.startswith("event: "):
                name = line[7:]
            elif line.startswith("data: "):
                data += line[6:]
        if data:
            out.append((name, json.loads(data)))
    return out


@pytest.fixture
def client(tmp_path, monkeypatch, intake_dir):
    monkeypatch.setattr(library, "LIBRARY", tmp_path / "library")
    monkeypatch.delenv("PM_BUCKET", raising=False)
    monkeypatch.delenv("PM_DATABASE_URL", raising=False)
    db = tmp_path / "kg.sqlite"
    s = Store(db)
    Mapper(load_knowledge_model()).run(read_blind_export(ROOT / "data/blind/alpha/names_paths.csv"), s, P)
    s.conn.close()
    app = create_app(db, seed=False, serve_web=False)
    with TestClient(app) as c:
        c.db = db
        yield c
    from projectmodel.db import backend
    backend.SQLITE_ANY_THREAD = False


def scripted_router(client, *answers):
    sc = Scripted(list(answers))
    client.app.state.agent_router = Router(READY, providers={"claude": sc})
    return sc


def test_in_a_setup_the_turn_reads_that_building_and_not_the_opened_project(client, intake_dir):
    slug = clinic(intake_dir).slug
    sc = scripted_router(client, "EF-6 is the exhaust fan on the roof, read on sheet M-103, page 3 "
                                 "[[place:EF6]] *likely*. Its make and model are not known: the schedules are not "
                                 "read yet.")
    # the dock used to send the last opened project from a setup page; even if it still did, the building wins
    r = client.post("/api/agent/ask", json={"question": "what is this ef6 device", "screen": {
        "page": "Add_building", "title": "Add a building · Medical-Dental Clinic (sample model)", "building": slug,
        "project": P, "setup_step": {"kind": "setup_step", "id": "plans", "label": "Floor plans"}}})
    done = events(r.text)[-1][1]
    turn, packet = done["turn"], done["packet"]
    assert not turn["error"] and turn["cited"] == ["place:EF6"] and turn["bad_cites"] == []
    assert turn["cite_labels"] == {"place:EF6": "EF-6"}
    assert turn["scope"] == {"kind": "setup", "building": slug, "name": "Medical-Dental Clinic (sample model)"}
    assert packet["scope"]["kind"] == "setup" and "project" not in packet
    assert packet["named_in_question"][0]["id"] == "place:EF6"
    assert packet["named_in_question"][0]["read_in"] == {"file": "Clinic_floor_plans.pdf", "sheet": "M-103", "page": 3}
    assert packet["on_screen"]["step"] == "Floor plans"
    req = sc.requests[0][1]
    names = {t["name"] for t in req.tools}
    assert SETUP_NAMES <= names and "find_nodes" not in names
    said = json.dumps(req.messages)
    assert "Medical-Dental Clinic" in said and "alpha" not in said.lower().replace("alphabet", "")
    # the conversation and the model call are filed under the building's setup, not under a project
    chat = client.get(f"/api/agent/chats/{done['chat_id']}").json()
    assert chat["project"] == f"setup:{slug}" and chat["log"][0]["context"][0] == "Medical-Dental Clinic (sample model)"
    s = Store(client.db)
    assert [r["project"] for r in s.conn.execute("SELECT project FROM llm_calls")] == [f"intake:{slug}"]
    s.conn.close()


def test_the_selected_item_resolves_this_device(client, intake_dir):
    slug = clinic(intake_dir).slug
    scripted_router(client, "It is EF-6 [[place:EF6]] *likely*.")
    r = client.post("/api/agent/ask", json={"question": "what is this device", "screen": {
        "page": "Add_building", "title": "Add a building", "building": slug,
        "selection": [{"kind": "placement", "id": "place:EF6", "label": "EF-6"}],
        "document": {"kind": "document", "id": "Clinic_floor_plans.pdf", "label": "M-103 p3"}}})
    packet = events(r.text)[-1][1]["packet"]
    assert [c["id"] for c in packet["selected_on_screen"]] == ["place:EF6"]
    assert packet["selected_on_screen"][0]["status"] == "proposed"
    assert packet["on_screen"]["document"] == "M-103 p3"


def test_an_opened_project_behaves_as_before(client, intake_dir):
    clinic(intake_dir)
    sc = scripted_router(client, "No citation needed.", "No citation needed.")
    r = client.post("/api/agent/ask", json={"question": "what is here", "screen": {"page": "tree", "title": "Tree",
                                                                                 "project": P}})
    done = events(r.text)[-1][1]
    names = {t["name"] for t in sc.requests[0][1].tools}
    assert "find_nodes" in names and not SETUP_NAMES & names
    assert done["packet"]["project"]["id"] == P and done["packet"]["scope"]["kind"] == "project"
    assert done["turn"]["scope"] == {"kind": "project", "project": P}
    assert "The building on screen" not in sc.requests[0][1].system
    # a building slug that names no setup changes nothing
    r = client.post("/api/agent/ask", json={"question": "and here", "screen": {"page": "tree", "project": P,
                                                                               "building": "no-such-building"}})
    assert events(r.text)[-1][1]["packet"]["project"]["id"] == P
    assert "find_nodes" in {t["name"] for t in sc.requests[1][1].tools}
