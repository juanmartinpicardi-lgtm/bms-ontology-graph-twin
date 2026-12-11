"""The voice demo on Alpha, rehearsed without a model (twin_state.py, the twin's trace, the spoken-name resolver).

The script, as agreed on 11 Dec 2026 (docs/voice-demo.md):

    1  "Show me level 2."                                   show_floor 2: AHU-2's zones
    2  "What is air handler 2 feeding?"                     trace from AHU-2, down: 88 VAV boxes on Level 2
    3  "Run a simulation of air handler 2 on a hot afternoon."   set_view target AHU-2, play, scenario hot, hour 15
    4  "What's wrong with chiller 2?"                       /troubleshoot chiller 2: its condenser valve
    5  "How do I troubleshoot it?"                          ask_expert (the model, with the conversation)
    6  "Zone 1-2-72 is too hot. What's going on?"           /troubleshoot: the walk to CH-2, drawn on the twin
    7  "What should I do first?"                            ask_expert

Everything a rule decides is checked here: the names as they are said, the floors, what the values say, the likely
cause, and the path drawn on the twin. Lines 5 and 7, and the wording of every answer, are the model's: the voice
harness (scripts/voice_demo.py) runs those against the real agent.
"""
import json
import re
from pathlib import Path

import pytest

from projectmodel import proposals as pr
from projectmodel.adapters.haystack import read_blind_export
from projectmodel.agent import actions
from projectmodel.agent import commands as cm
from projectmodel.agent.context import ScreenState
from projectmodel.agent_tools import GraphTools
from projectmodel.db.store import Store
from projectmodel.knowledge_model import load_knowledge_model
from projectmodel.mapper.pipeline import Mapper
from projectmodel.memory import load_knowledge
from projectmodel.twin_state import TwinState
from projectmodel.twin_view import twin_payload

ROOT = Path(__file__).resolve().parents[1]
ALPHA = "alpha/names_paths"
CH2, AHU2, ZONE = "CH-2", "AHU-2", "VAV 1-2-72"


@pytest.fixture(scope="module")
def km():
    return load_knowledge_model()


@pytest.fixture(scope="module")
def kb(km):
    return load_knowledge(km=km)


@pytest.fixture(scope="module")
def alpha(tmp_path_factory, km):
    path = tmp_path_factory.mktemp("demo") / "kg.sqlite"
    s = Store(path)
    Mapper(km).run(read_blind_export(ROOT / "data/blind/alpha/names_paths.csv"), s, ALPHA)
    yield s, GraphTools(s, km, ALPHA)
    s.conn.close()


def unit(tools, name: str) -> str:
    return next(n.id for n in tools.tree.by_id.values()
                if n.kind == "equipment" and re.sub(r"^(Airside|Waterside) ", "", n.label) == name)


def run(kb, store, tools, args: str, page: str = "digital-twin"):
    seen = []
    ctx = cm.CommandContext(store=store, project=ALPHA, tools=tools, agent=None, person="demo@example.com",
                            screen=ScreenState(page=page, project=ALPHA), skills=kb)
    res = cm.run_command("troubleshoot", args, ctx, emit=seen.append)
    return res, seen


# the names, as they are said --------------------------------------------------------------------------------------

@pytest.mark.parametrize("said,want", [
    ("chiller 2", CH2), ("chiller two", CH2), ("air handler 2", AHU2), ("air handling unit two", AHU2),
    ("AHU 2", AHU2), ("zone 1-2-72", ZONE), ("zone 1 272", ZONE), ("zone one two seventy two", ZONE),
    ("VAV 1-2-72", ZONE)])
def test_spoken_names_resolve(alpha, km, said, want):
    _, tools = alpha
    hits = pr.resolve(tools, km, said, "equipment")
    assert [re.sub(r"^(Airside|Waterside) ", "", h["name"]) for h in hits] == [want]


def test_number_words():
    assert pr.number_words("zone one two seventy two") == "zone 1 2 72"
    assert pr.number_words("chiller two") == "chiller 2"
    assert pr.number_words("VAV 1-2-72") == "VAV 1-2-72"


# 1-2: the floor, and what air handler 2 feeds ---------------------------------------------------------------------

def test_line_1_level_2_holds_ahu_2s_zones(alpha):
    store, tools = alpha
    p = twin_payload(store, ALPHA, "Alpha")
    levels = {lv["id"]: lv for lv in p["levels"]}
    assert levels["L2"]["name"] == "Level 2" and "AHU-2" in levels["L2"]["long"]
    floor = {e["name"]: e["floor"] for e in p["equip"]}
    assert floor[ZONE] == "L2" and floor["VAV 1-2-81"] == "L2" and floor[CH2] == "B1"
    assert {e["floor"] for e in p["equip"] if e["name"].startswith("VAV 1-3-")} == {"L3"}


def test_line_2_air_handler_2_feeds_its_boxes(alpha, km):
    _, tools = alpha
    ahu = pr.resolve(tools, km, "air handler 2", "equipment")[0]["id"]
    down = tools.downstream(ahu)["nodes"]
    assert len(down) >= 80 and any(d["name"] == ZONE for d in down)
    # the screen tool exists for the voice model and the text agent, and resolves the spoken name
    assert "trace" in actions.SCREEN_NAMES
    out = actions.screen_action("trace", {"from": "air handler 2", "direction": "down"}, tools, km)
    assert out["action"]["resolved"]["from"]["id"] == ahu


def test_line_3_the_hot_afternoon_is_a_scenario_on_the_unit():
    spec = next(t for t in actions.SCREEN_TOOLS if t["name"] == "set_view")["input_schema"]["properties"]
    assert "hot" in spec["scenario"]["enum"] and "target" in spec
    sim = (ROOT / "src/projectmodel/app/equipment3d/sim.js").read_text()
    assert re.search(r"\bhot:\s*\{", sim)


# 4: what's wrong with chiller 2 ------------------------------------------------------------------------------------

def test_line_4_chiller_2_its_condenser_valve(alpha, kb):
    store, tools = alpha
    res, seen = run(kb, store, tools, "what's wrong with chiller 2")
    assert res.outcome == "rules" and res.target["nodes"][0]["name"] == CH2
    op = res.facts["operating"]
    assert op["simulated"] is True
    cause = op["walks"][0]["likely_cause"]
    assert cause["name"] == CH2 and cause["finding"]["kind"] == "valve_not_proven_open"
    kinds = {f["kind"] for link in op["walks"][0]["links"] for f in link["findings"]}
    assert {"chw_above_setpoint", "condenser_flow_low", "valve_not_proven_open"} <= kinds
    says = " ".join(f["says"] for link in op["walks"][0]["links"] for f in link["findings"])
    assert "47.8" in says and "44" in says and "16.2" in says
    # on the twin, the cause is the unit itself: it is selected, not traced to itself
    ui = [e.data for e in seen if e.type == "ui"]
    assert ui == [{"tool": "select", "args": {"target": unit(tools, CH2)}}]
    # every finding is citable, and the citation says the values are simulated
    for link in op["walks"][0]["links"]:
        for f in link["findings"]:
            assert "simulated" in tools.resolve(f["cite"])["text"]


def test_read_values_says_simulated(alpha):
    _, tools = alpha
    out = tools.read_values(unit(tools, CH2))
    assert out["simulated"] is True and "SIMULATED" in out["note"]
    by = {r["name"]: r["text"] for r in out["readings"]}
    assert by["Chilled Water Leaving Temp"] == "47.8 °F" and by["Chilled Water Temp Setpoint"] == "44.0 °F"
    assert by["CH-2 Cond ISO Valve OPEN"] == "OFF"


# 6: zone 1-2-72 is too hot -----------------------------------------------------------------------------------------

@pytest.mark.parametrize("said", ["zone 1-2-72 is too hot, what is going on", "zone 1 272 is too hot"])
def test_line_6_the_hot_zone_walks_to_chiller_2(alpha, kb, said):
    store, tools = alpha
    res, seen = run(kb, store, tools, said)
    assert res.target["nodes"][0]["name"] == ZONE
    walk = res.facts["operating"]["walks"][0]
    names = [x["name"] for x in walk["links"]]
    assert names[0] == ZONE and AHU2 in names and names[-1] == CH2
    assert walk["likely_cause"]["name"] == CH2
    first = walk["links"][0]["findings"][0]
    assert first["kind"] == "zone_warm_box_at_full" and first["cause_is"] == "upstream"
    ahu = next(x for x in walk["links"] if x["name"] == AHU2)
    assert ahu["findings"][0]["kind"] == "coil_at_full"
    # the neighbours on the same air handler: warm too, so the cause is upstream
    sib = walk["same_air_handler"]
    assert sib["air_handler"] == AHU2 and "VAV 1-2-81" in [z["name"] for z in sib["warm"]]
    # on the twin, the walk is drawn: zone -> AHU-2 -> ... -> CH-2
    ui = [e.data for e in seen if e.type == "ui"]
    assert ui and ui[0]["tool"] == "trace"
    assert ui[0]["args"]["from"] == unit(tools, ZONE) and ui[0]["args"]["to"] == unit(tools, CH2)


def test_off_the_twin_nothing_is_drawn(alpha, kb):
    store, tools = alpha
    _, seen = run(kb, store, tools, "zone 1-2-72 is too hot", page="tree")
    assert not [e for e in seen if e.type == "ui"]


def test_a_quiet_zone_points_nowhere(alpha, kb):
    store, tools = alpha
    st = TwinState.for_tools(tools)
    quiet = unit(tools, "VAV 1-3-9")
    assert st.findings(quiet) == [] and st.unit(quiet).status == "normal"


def test_the_twin_and_the_agent_read_the_same_numbers(alpha):
    _, tools = alpha
    st = TwinState.for_tools(tools).twin()
    ch2, zone = unit(tools, CH2), unit(tools, ZONE)
    assert st["units"][ch2]["status"] == "warning" and "47.8" in st["units"][ch2]["note"]
    assert st["units"][zone]["temp"] == 77.9 and st["units"][zone]["damper"] == 100
    vals = tools.read_values(zone)
    assert {r["id"]: r["text"] for r in vals["readings"]}.items() <= st["values"].items()


def test_projects_without_a_state_have_no_values(tmp_path, km):
    s = Store(tmp_path / "kg.sqlite")
    Mapper(km).run(read_blind_export(ROOT / "data/blind/alpha/names_paths.csv"), s, "other/names_paths")
    tools = GraphTools(s, km, "other/names_paths")
    assert TwinState.for_tools(tools) is None
    out = tools.read_values(next(n.id for n in tools.tree.by_id.values() if n.kind == "equipment"))
    assert out["simulated"] is False


# the twin page knows the trace command and the state ----------------------------------------------------------------

def test_the_twin_draws_a_trace():
    main = (ROOT / "src/projectmodel/app/digital_twin/main.js").read_text()
    data = (ROOT / "src/projectmodel/app/digital_twin/data.js").read_text()
    assert "trace: ({ from, to, direction, clear })" in main and "export function route(" in data
    assert "STATE.values[p.i]" in data
    prompt = (ROOT / "src/projectmodel/ai/prompts/agent_voice.md").read_text()
    for words in ("what's wrong with chiller 2", "what is air handler 2 feeding", "hot afternoon"):
        assert words in prompt.lower()
    assert json.loads(json.dumps(actions.COVERAGE["twin: what a unit feeds"]))[0] == "trace"
