"""The Clinic's printed plans end to end (floor plans only): units stand on their drawn symbols, the ducts are read
and grouped into networks, and one answer per network says which air handler feeds its boxes. Scored against the
key made from the model (data/ground_truth/clinic)."""
import csv

import pytest

from projectmodel.intake import examples, model, steps, twin
from projectmodel.intake.state import Intake

PLANS = examples.package("clinic") / "Clinic_floor_plans.pdf"


@pytest.fixture(scope="module")
def clinic(tmp_path_factory):
    if not PLANS.exists():
        pytest.skip("clinic plans missing: run scripts/print_clinic_plans.py")
    it = Intake.create("Clinic test", root=tmp_path_factory.mktemp("intake"))
    it.add_file("plans", PLANS.name, PLANS.read_bytes())
    steps.run(it, "plans", lambda msg: None)
    return it


def _key(name):
    from projectmodel.intake.state import ROOT
    with open(ROOT / "data" / "ground_truth" / "clinic" / name) as f:
        return list(csv.DictReader(f))


def test_boxes_are_in_the_room_their_symbol_is_in(clinic):
    truth = {r["tag"]: r["space_id"].removeprefix("cl-room-") for r in _key("equipment.csv") if r["kind"] == "vav"}
    placed = {p["data"]["tag"]: p["data"] for p in clinic.facts(kind="placement")}
    on_symbol = [d for d in placed.values() if d.get("symbol")]
    assert len(on_symbol) >= 105
    right = sum(placed[t].get("room") == room for t, room in truth.items() if t in placed)
    assert right >= 78, right  # 81 of 115 on 6 Dec 2026; 49 when a box was placed at its tag


def test_ducts_are_read_and_one_answer_feeds_a_floor(clinic):
    floors = {f["data"]["floor"]: f["data"].get("geo") or {} for f in clinic.facts(kind="floor")}
    assert floors["L1"]["n_ducts"] > 5000 and floors["L1"]["duct_group"]["method"] == "rule"
    nets = {n["data"]["floor"]: n for n in clinic.facts(kind="duct_network")}
    assert set(nets) == {"L1", "L2"}
    l1 = nets["L1"]
    assert len(l1["data"]["units"]) >= 50 and l1["ask"]["field"] == "source"  # no air handler on that sheet: asked
    assert {o["label"] for o in l1["ask"]["options"]} >= {"AHU-1", "AHU-2"}
    assert not [r for r in model.building(clinic)["relations"] if r["data"]["rel"] == "feeds"]

    clinic.decide(l1["id"], "fixed", "AHU1", "source")
    feeds = {(r["data"]["src"], r["data"]["dst"]) for r in model.building(clinic)["relations"]
             if r["data"]["rel"] == "feeds"}
    ids = {r["equip_id"]: r["tag"].replace("-", "") for r in _key("equipment.csv")}
    truth = {(ids[r["src"]], ids[r["dst"]]) for r in _key("relations.csv") if r["rel"] == "feeds"}
    assert len(feeds) >= 50 and feeds <= truth
    clinic.undo(l1["id"])


def test_the_viewer_gets_ducts_and_hung_boxes(clinic):
    b = model.building(clinic)
    plans = {f["id"]: {"key": f["id"]} for f in b["floors"]}
    d = twin.payload(b, plans, None, {})
    l1 = next(f for f in d["floors"] if f["id"] == "L1")
    assert l1["ducts"]["n"] > 5000 and l1["ducts"]["seg"]
    assert all(u["up"] for u in l1["units"] if u["fam"] == "vav")
    assert not any(u["up"] for f in d["floors"] for u in f["units"] if u["fam"] == "ahu")
