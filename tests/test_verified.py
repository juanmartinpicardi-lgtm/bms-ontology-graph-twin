"""The verified point-class score (scoring/verified.py): the key's class, or a narrower Brick class the point's hidden
Haystack tags agree with. Alpha's key was converted from those tags, so it is often coarser than the answer."""

import json

import pytest

from projectmodel.knowledge_model import load_knowledge_model
from projectmodel.scoring import accuracy
from projectmodel.scoring import eval as ev
from projectmodel.scoring.verified import class_tags, point_tags, verify


@pytest.fixture(scope="module")
def km():
    return load_knowledge_model()


def test_a_subclass_that_contradicts_the_tags_counts_as_wrong(km):
    # A return air temperature (the tags say so) keyed Air_Temperature_Sensor: Supply_Air_Temperature_Sensor is a
    # subclass of the key's class, but the point is not supply air.
    tags = "air return sensor temp point his cur"
    right, why = verify(km, "Supply_Air_Temperature_Sensor", "Air_Temperature_Sensor", tags)
    assert not right and "supply" in why
    assert verify(km, "Return_Air_Temperature_Sensor", "Air_Temperature_Sensor", tags) == (True, "narrower, the tags agree")


def test_a_subclass_needs_every_tag_haystack_can_say(km):
    # "SF VFD S/S" tagged fan run cmd: Fan_Speed_Command is a Fan_Command, but nothing on the point says speed.
    assert not verify(km, "Fan_Speed_Command", "Fan_Command", "air cmd discharge fan point run")[0]
    # Haystack has no position tag: a damper cmd keyed Damper_Command may be the damper's position command.
    assert verify(km, "Damper_Position_Command", "Damper_Command", "air cmd coldDeck damper point")[0]
    # A hot deck is the duct that supplies heated air (Haystack): its air is supply air.
    assert verify(km, "Supply_Air_Temperature_Sensor", "Air_Temperature_Sensor", "air hotDeck point sensor temp")[0]
    # The key's tags say nothing about a building: a zone pressure is not verified as the building's static pressure.
    assert not verify(km, "Building_Air_Static_Pressure_Sensor", "Pressure_Sensor", "air point pressure sensor zone")[0]


def test_exact_equivalent_broader_and_other_classes(km):
    assert verify(km, "Valve_Command", "Valve_Command", "") == (True, "exact")
    # Brick 1.4 declares the two one class (owl:equivalentClass).
    assert verify(km, "Supply_Air_Temperature_Sensor", "Discharge_Air_Temperature_Sensor", "") == (True, "equivalent")
    assert not verify(km, "Air_Temperature_Sensor", "Supply_Air_Temperature_Sensor", "air temp sensor supply")[0]
    assert not verify(km, "Occupancy_Status", "Occupancy_Command", "cmd occupied point zone")[0]
    assert not verify(km, None, "Sensor", "sensor point")[0]
    assert not verify(km, "Damper_Position_Command", "Damper_Command", None)[0]  # no tags: nothing to check


def test_tags_are_brick_tags_of_the_class_and_the_point(km):
    # Brick 1.4 gives the class both Supply and Discharge (the two are one class there)
    assert class_tags(km, "Supply_Air_Temperature_Sensor") == {"supply", "discharge", "air", "temperature", "sensor",
                                                               "point"}
    assert {"temperature", "setpoint", "occupancy", "supply"} <= point_tags("temp sp occupied discharge")


def test_alpha_items_carry_the_hidden_tags_and_the_verified_check():
    tags = ev.haystack_tags("alpha")
    assert len(tags) == 1842 and all(k.startswith("pt:pt-") for k in tags)
    item = ev._item(0.9, "Damper_Position_Command", "Damper_Command", (), "g", tags="air cmd damper point")
    assert item["verified"] and not item["ok"]
    assert "verified" not in ev._item(0.9, "Fan_Status", "Fan_Status", (), "g")  # Troop D: no tags, no verified


def _row(model, exact, verified, auto_exact, auto_verified):
    return {"label": f"alpha/names_paths · rules + {model}", "kind": "system", "set": "alpha/names_paths",
            "model": model, "n": 1000, "exact_pct": exact, "right_or_broader_pct": exact, "verified_pct": verified,
            "rules_alone_exact_pct": exact, "asked": 10, "review": 100, "wrong": 1000 - 10 * exact,
            "auto": {"threshold": 0.9, "n": 900, "pct": 90.0, "right_pct": auto_exact, "wrong": 20, "unverified": 5},
            "auto_verified_pct": auto_verified, "wrong_narrower_than_key": 0, "exact_or_narrower_pct": exact,
            "top_wrong": [], "top_unverified": [["Occupied status", "Occupancy_Status", "Occupancy_Command", 138]]}


def test_accuracy_page_scores_a_tag_converted_key_verified(tmp_path):
    (tmp_path / "point_class.json").write_text(json.dumps({"rows": [_row("argon", 83.0, 86.0, 97.8, 99.4)],
                                                           "skipped": []}))
    (tmp_path / "mapper.json").write_text(json.dumps({"rows": [{
        "label": "alpha/names_paths · rules", "set": "alpha/names_paths", "n": 1000, "exact_pct": 84.0,
        "verified_pct": 85.0, "right_or_broader_pct": 84.0, "top_unverified": [],
        "auto_accept": {"threshold": 0.9, "calibrated": {"n": 800, "pct": 80.0, "wrong": 30, "unverified": 4}}}]}))
    page = accuracy.build(tmp_path)
    alpha = next(j for j in page["jobs"] if j["job"] == "point_class:alpha/names_paths")
    # The machine number is verified; exact is kept next to it. The auto band is judged verified too.
    assert alpha["machine_pct"] == 86.0 and alpha["exact_pct"] == 83.0 and alpha["verified_pct"] == 86.0
    assert alpha["meets_floor"] and alpha["auto"]["right_pct"] == 99.4 and alpha["auto"]["exact_right_pct"] == 97.8
    assert alpha["rules_alone_pct"] == 85.0 and "verified" in alpha["metric"]
    assert alpha["rows"]["argon"]["exact_pct"] == 83.0 and alpha["rows"]["rules alone"]["machine_pct"] == 85.0


def test_no_switch_to_opus_where_rules_alone_beat_every_model(tmp_path):
    (tmp_path / "point_class.json").write_text(json.dumps({"rows": [
        _row("argon", 70.0, 84.0, 98.5, 99.5), _row("opus", 80.0, 86.0, 98.5, 99.5)], "skipped": []}))
    (tmp_path / "mapper.json").write_text(json.dumps({"rows": [{
        "label": "alpha/names_paths · rules", "set": "alpha/names_paths", "n": 1000, "exact_pct": 84.0,
        "verified_pct": 86.5, "right_or_broader_pct": 84.0, "top_unverified": [],
        "auto_accept": {"threshold": 0.9, "calibrated": {"n": 800, "pct": 80.0, "wrong": 10, "unverified": 4}}}]}))
    page = accuracy.build(tmp_path)
    alpha = next(j for j in page["jobs"] if j["job"] == "point_class:alpha/names_paths")
    assert alpha["best"].endswith("rules alone") and not alpha["opus"]["switch"] and page["switch_to_opus"] == []
