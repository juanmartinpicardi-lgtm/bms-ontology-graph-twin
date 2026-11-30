"""The engineering checklists for the 3D viewers and their scoring (scoring/engineering.py)."""

import pytest

from projectmodel.equipment_view import load_anchors, variant
from projectmodel.knowledge_model import load_knowledge_model
from projectmodel.scoring import engineering as eng

VIEWERS = {"ahu", "vav", "rvav", "fcu", "chiller", "boiler", "pump", "cooling_tower", "heat_exchanger", "exhaust_fan",
           "unit_heater", "split_system", "meter", "rtu", "plant"}


@pytest.fixture(scope="module")
def km():
    return load_knowledge_model()


@pytest.fixture(scope="module")
def lists():
    return eng.load_checklists()


def test_one_checklist_per_viewer(lists):
    assert set(lists) == VIEWERS
    assert set(lists) - {"plant"} <= set(load_anchors())


def test_items_are_well_formed(lists):
    for v, cl in lists.items():
        ids = [it["id"] for it in cl["items"]]
        assert len(ids) == len(set(ids)), v
        for it in cl["items"]:
            assert it["check"].strip() and it.get("basis"), it["id"]
            assert it.get("how", "render") in ("render", "data"), it["id"]


def test_when_facts_exist(lists, km):
    """Every `has:` names a slot of the template; every flag is one the viewer derives (no fact that never holds)."""
    plant_ok = {f"unit:{t}" for t in ("chiller", "boiler", "pump", "cooling_tower", "heat_exchanger", "ahu", "fcu", "rtu")}
    for v, cl in lists.items():
        if v == "plant":
            chiller = km.templates["chiller"]
            flags = {f"chiller:{k}" for k in variant(chiller, {}, "", set(), km)}
            for it in cl["items"]:
                for f in eng._when(it):
                    assert f in plant_ok | flags, (it["id"], f)
            continue
        t = km.templates[v]
        roles = {s.role for s in t.slots}
        keys = set(variant(t, {}, "", set(), km))
        for it in cl["items"]:
            for f in eng._when(it):
                if f.startswith("has:"):
                    assert f[4:] in roles, (it["id"], f)
                else:
                    assert f.split("=")[0] in keys, (it["id"], f)


def test_per_source_entries_name_real_items_with_evidence(lists):
    for v, entries in eng.load_per_source().items():
        ids = {it["id"] for it in lists[v]["items"]}
        for item, e in entries.items():
            assert item in ids, (v, item)
            assert e.get("reason") and e.get("evidence"), (v, item)


def test_facts_from_payload():
    payload = {"variant": {"air_cooled": True, "water_cooled": False, "medium": "chilled_water"},
               "slots": [{"role": "chw_leaving_temp", "points": ["p1"]}, {"role": "cw_flow", "points": []}]}
    assert eng.unit_facts(payload) == {"air_cooled", "medium=chilled_water", "has:chw_leaving_temp"}
    plant = {"units": [{"template": "chiller", "payload": payload}, {"template": "pump", "payload": {}}]}
    assert eng.plant_facts(plant) == {"unit:chiller", "unit:pump", "chiller:air_cooled", "chiller:medium=chilled_water"}


def test_applies():
    assert eng.applies({"id": "a"}, set())
    assert eng.applies({"id": "a", "when": ["x", "y"]}, {"y"})
    assert not eng.applies({"id": "a", "when": "x"}, {"y"})


def test_missing_or_odd_verdict_is_a_fail():
    items = [{"id": "a"}, {"id": "b"}, {"id": "c"}]
    v = eng.read_verdicts({"items": [{"id": "a", "verdict": "pass", "why": "ok"},
                                     {"id": "b", "verdict": "cannot tell", "why": "hidden"}]}, items)
    assert [v[i]["verdict"] for i in "abc"] == ["pass", "fail", "fail"]
    assert eng.read_verdicts(None, items)["a"]["verdict"] == "fail"


def test_score_leaves_out_not_applicable_and_per_source():
    cl = {"title": "T", "items": [{"id": "d", "check": "c", "how": "data"}, {"id": "r1", "check": "c"},
                                  {"id": "r2", "check": "c", "when": "x"}, {"id": "r3", "check": "c"}]}
    data = {"d": {"verdict": "pass", "why": ""}}
    judged = {"m": {"r1": {"verdict": "pass", "why": ""}, "r3": {"verdict": "fail", "why": "no"}}}
    res = eng.viewer_result("v", cl, set(), {"r3": {"reason": "source says so", "evidence": "file"}}, data, judged)
    assert res["scores"]["m"] == {"passed": 2, "scored": 2, "pct": 100.0}
    assert res["per_source"] == 1 and res["not_applicable"] == 1


def test_data_checks():
    pts = [{"label": "SAT", "prov": {"source_file": "f.csv", "source_ref": "row 2", "method": "rule"}},
           {"label": "X", "prov": {"source_file": "f.csv", "source_ref": None, "method": "rule"}}]
    parts = [{"name": "casing", "points": []}, {"name": "pre_filter", "points": []},
             {"name": "supply_fan", "points": ["p1"]}, {"name": "supply_duct", "points": []}]
    d = eng.data_checks(pts, parts, None)
    assert d["trace.points"]["verdict"] == "fail" and "X" in d["trace.points"]["why"]
    assert d["trace.assumed"]["verdict"] == "fail" and d["trace.assumed"]["assumed"] == ["pre_filter"]
    assert eng.data_checks(pts[:1], parts, ["pre_filter"])["trace.assumed"]["verdict"] == "pass"
    assert eng.data_checks(pts[:1], None, None)["trace.assumed"]["verdict"] == "fail"


def test_prompt_lists_checks_and_points():
    p = eng.judge_prompt("AHU", "AHU-1", "AHU", {"mixing_box"}, [{"label": "SAT", "cls": "Supply_Air_Temperature_Sensor"}],
                         [{"id": "ahu.dat", "check": "DAT after the fan."}], ["hero", "xray"])
    assert "ahu.dat: DAT after the fan." in p and "SAT [Supply_Air_Temperature_Sensor]" in p and "mixing_box" in p
    assert "Image 2: X-ray" in p


def test_accuracy_page_row(tmp_path):
    """The accuracy page reads the report: its measure is the lowest viewer score over both judges."""
    import json

    from projectmodel.scoring import accuracy
    viewers = {"ahu": eng.viewer_result("ahu", {"title": "AHU", "items": [{"id": "a", "check": "c"}, {"id": "b", "check": "c"}]},
                                        set(), {}, {}, {"opus": {"a": {"verdict": "pass", "why": ""}},
                                                        "hydrogen": {"a": {"verdict": "pass", "why": ""},
                                                                     "b": {"verdict": "pass", "why": ""}}})}
    eng.write({"viewers": viewers, "judges": ["hydrogen", "opus"]}, tmp_path / "engineering_3d.json")
    [row] = accuracy.engineering_3d(tmp_path)
    assert row["machine_pct"] == 50.0 and row["status"] == "below" and row["why"] == ["opus: ahu 50.0%"]
    assert row["judges"]["hydrogen"]["machine_pct"] == 100.0 and "rows" not in row
    assert json.loads((tmp_path / "engineering_3d.json").read_text())["summary"]["opus"]["below"] == ["ahu"]


def test_lenient_answer_reads_a_malformed_reply():
    text = ('{"items":[{"id":"fcu.dat","verdict":"pass","why":"at the \\"outlet\\""},'
            '{"id":"fcu.fan_points":"","verdict":"fail","why":"not on the fan"}],"realism":3,"legibility":2}')
    a = eng.lenient_answer(text)
    assert a["items"][0] == {"id": "fcu.dat", "verdict": "pass", "why": 'at the "outlet"'}
    assert a["realism"] == 3 and a["legibility"] == 2


def test_context_parts_match_the_page():
    """The page marks assumed parts with the same rule the data check uses (labels.js and scoring/engineering.py)."""
    import re
    from pathlib import Path

    js = (Path(__file__).resolve().parents[1] / "src/projectmodel/app/equipment3d/labels.js").read_text()
    body = re.search(r"const CONTEXT_PARTS = new Set\(\[(.*?)\]\)", js, re.S).group(1)
    assert set(re.findall(r'"([^"]+)"', body)) == eng.CONTEXT_PARTS
    assert "/_(duct|pipe|header|main)$/" in js and 'startsWith("unit:")' in js
