"""System test (D6): the scenario library, the logic read from the sequence, the simulation, the reports and the
scenario author. Troop D is built once from its test package (no model calls)."""
from __future__ import annotations

import csv
import json

import pytest

from projectmodel import systest
from projectmodel.ai import Router, Scripted
from projectmodel.ai.config import AIConfig
from projectmodel.intake import steps
from projectmodel.intake.state import Intake
from projectmodel.systest import author, building, library, logic, report

READY = AIConfig(project="test-project")


@pytest.fixture(scope="module")
def site(tmp_path_factory):
    if not steps.TEST_PACKAGE.exists():
        pytest.skip("test package missing")
    root = tmp_path_factory.mktemp("systest")
    it = Intake.create("Troop D systest", root=root)
    for s in steps.STEPS[:-1]:
        f = steps.TEST_PACKAGE / s.test_file
        it.add_file(s.id, f.name, f.read_bytes())
        steps.run(it, s.id, lambda m: None)
    return systest.site_of(it)


@pytest.fixture(scope="module")
def result(site):
    return systest.run(site)


# the library ------------------------------------------------------------------------------------------------

def test_library_loads_and_covers_the_kinds():
    lib = library.systems()
    assert {"ahu", "vav", "chw_plant", "hw_plant"} <= set(lib)
    kinds = set().union(*(library.kinds_covered(s) for s in lib.values()))
    for k in ("startup", "staging", "rotation", "failover", "changeover", "sensor_fault", "shutdown", "economizer",
              "freeze"):
        assert k in kinds, k
    for name, s in lib.items():
        assert len(s["scenarios"]) >= 5, name


def test_schema_rejects_malformed_scenarios():
    chw = library.load_system("chw_plant")
    good = chw["scenarios"][0]
    assert library.check_scenario(good, chw) == []

    def problems(**change):
        sc = json.loads(json.dumps(good)) | change
        return " ".join(library.check_scenario(sc, chw))

    assert "schema" in problems(kind="party")
    assert "id" in problems(id="ahu.startup")                                  # the wrong system's prefix
    bad_step = dict(good["steps"][0], expect="lag.running == 1")
    assert "not a signal or param" in problems(steps=[bad_step])
    nocite = {"id": "x", "text": "the lag chiller runs", "expect": "lag.run == 1"}
    assert "no citation" in problems(steps=[nocite])
    assert "changes nothing" in problems(events=[{"name": "call", "at": 60}])
    unknown_input = [{"name": "call", "at": 60, "set": {"callz": 1}}]
    assert "callz" in problems(events=unknown_input)


def test_param_and_behaviour_names_must_differ():
    chw = json.loads(json.dumps(library.load_system("chw_plant")))
    chw["behaviours"]["pump_off_delay"] = chw["behaviours"]["pumps_run_on"]
    assert any("both a param and a behaviour" in p for p in library.check_system(chw))


def test_conditions_are_evaluated_safely():
    env = {"a": 2, "lag.run": 1, "x": -3}
    assert library.evaluate("a > 1 and lag.run == 1", env)
    assert library.evaluate("abs(x) <= max(3, a)", env)
    assert library.names("abs(supply_t - supply_sp) <= 1.5") == {"supply_t", "supply_sp"}
    for bad in ("__import__('os').system('true')", "a.__class__", "[1, 2]", "lambda: 1", "open('f')"):
        with pytest.raises(ValueError):
            library.parse(bad)


def test_durations():
    assert library.seconds("10 min", {}) == 600
    assert library.seconds("p + 60", {"p": 30}) == 90
    assert library.seconds(5, {}) == 5


# logic read from the sequence -------------------------------------------------------------------------------

def test_numbers_in_sentences():
    n = logic.numbers("rotate every week (adj) and open to 25% at 32 degrees F after one minute")
    assert [(x["value"], x["unit"]) for x in n] == [(1, "week"), (25, "%"), (32, "°F"), (1, "min")]


def test_troop_d_values_come_from_its_sequence(result):
    facts = {s["system"]: s["facts"] for s in result["systems"]}
    chw, ahu = facts["chw_plant"], facts["ahu"]
    assert chw["supply_sp"]["value"] == 42 and chw["supply_sp"]["source"] == "sequence"
    assert chw["lag_on_flow"]["value"] == 140 and chw["lag_off_flow"]["value"] == 130
    assert chw["rotation_period"]["value"] == 7 * 86400
    assert chw["pump_off_delay"]["value"] == 600
    assert chw["stage_up_delay"]["source"] == "library"          # the sequence is silent: the default fills it
    assert ahu["sat_sp"]["value"] == 53 and ahu["proof_delay"]["value"] == 30
    assert ahu["high_static_limit"]["value"] == 3.0
    c = chw["lag_on_flow"]["cites"][0]
    assert c["source"] == "sequence" and c["sheet"] == "M-304" and "140 gpm" in c["text"]


# the runs ---------------------------------------------------------------------------------------------------

def test_troop_d_passes_with_five_scenarios_each(result):
    by = result["summary"]["by_system"]
    for name in ("ahu", "vav", "chw_plant"):
        assert by[name]["scenarios"] >= 5, name
        assert by[name]["fail"] == 0, name
    assert result["simulated"] is True and "Simulated" in result["label"]
    s = result["summary"]
    assert s["cited_steps"] == s["steps"] > 0


def test_cooling_only_boxes_skip_heating(result):
    na = [r for r in result["runs"] if r["status"] == "not_applicable"]
    assert na and all(r["scenario"] in ("vav.heating", "vav.changeover") for r in na)
    assert all("it needs" in r["why"] for r in na)


def test_a_broken_sequence_fails_the_staging_step(site):
    """The sequence says the lag chiller starts above 190 gpm, more than the pumps can move: staging fails, and
    nothing else does."""
    bad = systest.edit_sequence(site, "chw_plant", "above 140 gpm", "above 190 gpm")
    res = systest.run(bad, system="chw_plant")
    failed = {(r["scenario"], s["step"]) for r in res["runs"] for s in r["steps"] if s["status"] == "fail"}
    assert ("chw_plant.staging", "lag_runs") in failed
    assert {sc for sc, _ in failed} == {"chw_plant.staging"}
    step = next(s for r in res["runs"] for s in r["steps"] if s["step"] == "lag_runs")
    assert "190 gpm" in step["expected"] and any("190 gpm" in c["text"] for c in step["cites"])


def test_a_programmed_logic_error_fails_only_its_step(site):
    res = systest.run(site, system="ahu", overrides={"freeze_stops_supply_fan": False})
    failed = {(r["scenario"], s["step"]) for r in res["runs"] for s in r["steps"] if s["status"] == "fail"}
    assert ("ahu.freeze", "supply_fan_stops") in failed
    assert {sc for sc, _ in failed} == {"ahu.freeze"}
    assert res["overrides"] == {"freeze_stops_supply_fan": False}


def test_run_one_scenario_one_unit(site):
    res = systest.run(site, scenario="vav.cooling", unit="VAV01")
    assert len(res["runs"]) == 1 and res["runs"][0]["unit"].upper() == "VAV01"
    with pytest.raises(KeyError):
        systest.run(site, scenario="vav.nothing")


def test_trace_for_playback(site):
    res = systest.run(site, scenario="chw_plant.rotation", trace=True)
    tr = res["runs"][0]["trace"]
    assert "lead_index" in tr["signals"] and len(tr["t"]) == len(tr["signals"]["lead_index"])


# hot water plant, on a small made-up building ---------------------------------------------------------------

HW_SECTIONS = [
    {"letter": "A", "title": "Hot Water Pumps",
     "text": "The duty hot water pump shall enable upon a call for heat. The stand-by pump shall enable if the duty "
             "pump fails. Pumps shall be disabled after a 5 minute delay once the boilers stop."},
    {"letter": "B", "title": "Boilers",
     "text": "When the pumps prove flow, the lead boiler shall enable. The hot water supply setpoint shall reset "
             "between a maximum of 180 °F at 20 °F outdoor air and a minimum of 150 °F at 60 °F outdoor air. The lag "
             "boiler shall enable when the supply temperature is 5 °F below setpoint for 10 minutes. Lead/lag shall "
             "rotate every week. The boiler plant shall be locked out when the outdoor air temperature is above "
             "65 °F."},
]


def hw_site():
    equip = {"B1": {"tag": "B-1", "family": "boiler", "attrs": {"mbh": 1000, "gpm": 100}},
             "B2": {"tag": "B-2", "family": "boiler", "attrs": {"mbh": 1000, "gpm": 100}},
             "HWP1": {"tag": "HWP-1", "family": "pump", "attrs": {"gpm": 200}},
             "HWP2": {"tag": "HWP-2", "family": "pump", "attrs": {"gpm": 200}}}
    seq = {"id": "seq:hw", "status": "proposed", "src": {"file": "seq.pdf", "page": 0},
           "data": {"title": "Hot Water System", "family": "boiler", "applies_to": ["B-1", "B-2", "HWP-1", "HWP-2"],
                    "sections": HW_SECTIONS, "setpoints": []}}
    return building.from_building({"equip": equip, "points": [], "sequences": [seq]}, name="made up",
                                  project="test", source="test")


def test_hot_water_plant_runs():
    res = systest.run(hw_site(), system="hw_plant")
    f = res["systems"][0]["facts"]
    assert (f["supply_sp_max"]["value"], f["supply_sp_min"]["value"]) == (180, 150)
    assert (f["reset_oat_low"]["value"], f["reset_oat_high"]["value"]) == (20, 60)
    assert f["lockout_oat"]["value"] == 65 and f["stage_up_delay"]["value"] == 600
    assert res["summary"]["by_system"]["hw_plant"]["scenarios"] >= 5
    assert res["summary"]["fail"] == 0, [(r["scenario"], s["step"], s["observed"]) for r in res["runs"]
                                         for s in r["steps"] if s["status"] == "fail"]


# reports ----------------------------------------------------------------------------------------------------

def test_reports_export_with_every_step_cited(result, tmp_path):
    paths = report.write_all(result, tmp_path, "troop_d")
    data = json.loads(paths["json"].read_text())
    assert data["simulated"] is True
    with paths["csv"].open() as f:
        rows = list(csv.DictReader(f))
    steps_ = [r for r in rows if r["step"]]
    assert steps_ and all(r["citations"] and r["simulated"] == "yes" for r in steps_)
    assert any("M-304" in r["citations"] for r in steps_)
    pdf = paths["pdf"].read_bytes()
    assert pdf[:4] == b"%PDF" and len(pdf) > 10_000


# the scenario author ----------------------------------------------------------------------------------------

GOOD = {"name": "lead_trip_quick", "title": "Lag starts fast on a lead trip", "kind": "failover",
        "about": "The lag chiller replaces a tripped lead.", "requires": ["two_units"],
        "setup": [{"input": "call", "value": 1}, {"input": "load", "value": 0.4}, {"input": "oat", "value": 85}],
        "events": [{"name": "trip", "at": 1800, "set": [{"input": "lead_trip", "value": 1}], "days": 0}],
        "steps": [{"id": "lag_runs", "text": "The lag chiller runs within {failover_window}", "after": "trip",
                   "start": "", "within": "failover_window", "hold": "", "mode": "becomes", "expect": "lag.run == 1",
                   "uses": ["failover"]}],
        "why": "the sentence asks for the failover"}


def router(*answers):
    return Router(READY, providers={"claude": Scripted(list(answers)), "gemini": Scripted(list(answers))})


def test_author_adds_a_checked_scenario_to_the_project(site, tmp_path):
    r = author.add_scenario("check the lag chiller starts when the lead trips", project=site.project,
                            router=router(json.dumps(GOOD)), folder=tmp_path)
    assert r["ok"] and r["system"] == "chw_plant"
    sc = r["scenario"]
    assert sc["id"] == "chw_plant.lead_trip_quick" and sc["added_by"]["method"] == "llm"
    assert sc["added_by"]["status"] == "proposed"
    lib = library.with_project(site.project, folder=tmp_path)
    assert "chw_plant.lead_trip_quick" in {s["id"] for s in lib["chw_plant"]["scenarios"]}
    assert "chw_plant.lead_trip_quick" not in {s["id"] for s in library.load_system("chw_plant")["scenarios"]}
    res = systest.run(site, scenario="chw_plant.lead_trip_quick", library_systems=lib)
    assert res["runs"][0]["status"] == "pass"


def test_author_rejects_malformed_output(tmp_path):
    bad = json.loads(json.dumps(GOOD))
    bad["steps"][0] |= {"expect": "lag.running == 1", "uses": [], "text": "The lag chiller runs"}
    r = author.add_scenario("check the lag chiller starts when the lead trips", project="test",
                            router=router(*[json.dumps(bad)] * 4), folder=tmp_path)
    assert not r["ok"] and "lag.running" in r["problems"][0]
    assert not library.project_file("test", tmp_path).exists()


def test_author_asks_which_system_when_unclear(tmp_path):
    r = author.add_scenario("check the alarms", project="test", router=router(), folder=tmp_path)
    assert not r["ok"] and "which system" in r["problems"][0]


def test_agent_tool(tmp_path):
    assert author.TOOL["name"] == "systest_add_scenario"
    out = author.call({"sentence": "lag chiller on a lead trip", "system": "chw_plant"}, project="test",
                      router=router(json.dumps(GOOD)), folder=tmp_path)
    assert out["ok"] and out["steps"] and "proposed" in out["status"]
