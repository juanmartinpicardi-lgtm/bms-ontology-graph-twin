"""The Equipment library's Logic tab (equipment_library/logic.py, knowledge_model/sequences/): every sequence file
loads and is cited, every family with a template has one, binding to an entry's own points (missing is never
invented), options, an entry's own llm and human changes, the layout reading left to right, and the API route.
No network, no model."""
import copy
import shutil

import pytest
import yaml
from fastapi import FastAPI
from fastapi.testclient import TestClient

from projectmodel.api import library as library_api
from projectmodel.equipment_library import logic
from projectmodel.equipment_library.catalog import LIBRARY_DIR, PointRow, load_entry, load_library
from projectmodel.knowledge_model import load_knowledge_model


@pytest.fixture(scope="module")
def km():
    return load_knowledge_model()


@pytest.fixture(scope="module")
def lib(km):
    return load_library(km=km)


@pytest.fixture
def tmp_lib(tmp_path):
    root = tmp_path / "library"
    shutil.copytree(LIBRARY_DIR, root)
    return root


def nodes(p):
    return {n["id"]: n for n in p["nodes"]}


# the drawing-only templates (`mapper: false`) with a typical sequence, and the one with none (a passive vessel)
DRAWING_ONLY = ["lab_valve", "humidifier", "vfd", "fume_hood", "coil", "water_treatment"]
NO_SEQUENCE = {"hydronic_specialty"}


# ---------------------------------------------------------------------- the sequence files


def test_every_file_loads_and_every_templated_family_has_a_sequence(km):
    seqs = logic.load_sequences(km)
    families = yaml.safe_load((LIBRARY_DIR / "families.yaml").read_text())["families"]
    # every family with a template has a typical sequence: the 12 the mapper uses, and the drawing-only ones
    # (`mapper: false`) that have real control. A hydronic specialty (an air separator, an expansion tank) is a
    # passive vessel with no control of its own: its Logic tab says no sequence is written (sequences/README.md)
    templated = {f["template"] for f in families.values() if f.get("template")}
    covered = {t for s in seqs.values() for t in s["templates"]}
    assert templated - covered == NO_SEQUENCE, templated - covered
    assert len({t for t in templated if km.templates[t].mapper}) == 12
    assert {t for t in covered if not km.templates[t].mapper} == set(DRAWING_ONLY)


def test_every_block_and_param_cites_a_source_and_g36_names_a_section(km):
    for sid, seq in logic.load_sequences(km).items():
        for kind in ("params", "blocks"):
            for n in seq.get(kind, []):
                s = seq["sources"][n["source"]]
                assert s["ref"] in ("ashrae-g36", "lbnl-g36-modelica", "library", "template"), (sid, n["id"])
                if s["ref"] == "ashrae-g36":
                    assert s["section"], (sid, n["id"])
        assert seq["sources"][seq["basis"]]


def test_the_check_finds_broken_wires_roles_sources_and_loops(km):
    seq = copy.deepcopy(logic.load_sequences(km)["vav"])
    seq["blocks"][0]["in"].append("nowhere")
    seq["inputs"][0]["roles"] = ["not_a_slot"]
    seq["blocks"][1]["source"] = "nobody"
    seq["blocks"][1]["type"] = "magic"
    seq["blocks"][0]["in"].append(seq["blocks"][1]["id"])  # clg_loop feeds active_sp, which feeds clg_loop
    seq["options"]["reheat"][False] = "a yes/no key"
    # `{label: Power, current or energy}`: an unquoted comma cuts the label and leaves a stray key
    seq["inputs"][1]["current or energy"] = None
    problems = " | ".join(logic.check_sequence(seq, km))
    for words in ("unknown node nowhere", "unknown role not_a_slot", "unknown source nobody", "unknown block type magic",
                  "the wires loop", "yes/no key", "unknown key 'current or energy'"):
        assert words in problems, words


def test_g36_basis_where_g36_has_the_sequence(km):
    seqs = logic.load_sequences(km)
    sections = {sid: seqs[sid]["sources"][seqs[sid]["basis"]].get("section") for sid in seqs}
    assert sections["vav"] == "5.6" and sections["ahu"] == "5.16" and sections["rtu"] == "5.18"
    assert sections["boiler"] == "5.21" and sections["chiller"] == "5.20"
    assert seqs["fcu"]["basis"] == "library"  # Guideline 36-2021 has no fan coil sequence
    # nor a lab, humidifier, drive, fume hood or glycol make-up one: our typical sequences, cited as such
    assert all(seqs[t]["basis"] == "library" for t in DRAWING_ONLY)


# ---------------------------------------------------------------------- the payload


@pytest.mark.parametrize("family", ["ahu", "vav", "pump", "boiler", "chiller", "rtu", "fcu", "exhaust_fan",
                                    "split_system", "unit_heater", "heat_exchanger", "cooling_tower"] + DRAWING_ONLY)
def test_a_stand_in_draws_its_whole_sequence_with_nothing_missing(lib, km, family):
    e = lib.entries[f"representative-{family.replace('_', '-')}"]
    p = logic.logic_payload(e, km)
    assert p["available"] and p["stand_in"]
    assert p["counts"]["missing"] == 0 and p["counts"]["unknown"] == 0
    assert all(o["state"] == "on" for o in p["options"])
    kinds = {n["kind"] for n in p["nodes"]}
    assert kinds == {"input", "block", "output"}  # values sit inside the blocks they feed
    values = [v for n in p["nodes"] for v in n["params"]]
    assert values and all(v["source"] and v["state"] in ("on_unit", "typical") for v in values)
    assert all(n["method"] == "rule" for n in p["nodes"]) and all(v["method"] == "rule" for v in values)
    assert all(n["source"] for n in p["nodes"] if n["kind"] == "block")
    assert p["values"] == "typical"


def test_layout_reads_left_to_right(lib, km):
    for e in lib.entries.values():
        p = logic.logic_payload(e, km)
        if not p["available"]:
            continue
        col = {n["id"]: n["col"] for n in p["nodes"]}
        last = p["columns"] - 1
        assert all(col[w["from"]] < col[w["to"]] for w in p["wires"]), e.id
        assert all(n["col"] == 0 for n in p["nodes"] if n["kind"] == "input"), e.id
        assert all(n["col"] == last for n in p["nodes"] if n["kind"] == "output"), e.id
        for c in range(p["columns"]):
            ys = sorted(n["row"] for n in p["nodes"] if n["col"] == c)
            assert all(b - a >= 0.99 for a, b in zip(ys, ys[1:])), (e.id, c, ys)


def test_no_point_list_means_unknown_never_missing(lib, km):
    e = lib.entries["taco-1915"]  # a pump from a schedule, no manufacturer document read yet
    assert not e.points
    p = logic.logic_payload(e, km)
    states = {n["state"] for n in p["nodes"] if n["kind"] in ("input", "output")}
    assert "missing" not in states and "bound" not in states and "unknown" in states
    assert all(o["state"] == "unknown" for o in p["options"])
    assert all(n["if_fitted"] for n in p["nodes"] if n["id"] in ("dp_loop", "speed"))


def test_a_point_the_logic_needs_and_the_list_lacks_is_missing(lib, km):
    e = copy.deepcopy(lib.entries["representative-vav"])
    e.points = [p for p in e.points if p.name != "airflow"]
    p = logic.logic_payload(e, km)
    n = nodes(p)
    assert n["airflow"]["state"] == "missing" and n["airflow"]["points"] == []
    assert n["zone_t"]["state"] == "bound"
    assert p["counts"]["missing"] == 1


def test_a_vav_without_reheat_is_the_cooling_only_sequence(lib, km):
    e = copy.deepcopy(lib.entries["representative-vav"])
    e.points = [p for p in e.points if not p.name.startswith(("reheat", "discharge", "fan"))]
    p = logic.logic_payload(e, km)
    n = nodes(p)
    assert {o["id"]: o["state"] for o in p["options"]} == {"reheat": "off", "fan": "off"}
    assert "dat_loop" not in n and "reheat" not in n and "dat" not in n
    assert {d["id"] for d in p["dropped"]} >= {"dat_sp", "dat_loop", "fan_on"}
    assert "5.5" in p["sequence"]["variant"]


def test_a_humidifier_without_a_space_sensor_holds_the_duct(lib, km):
    e = copy.deepcopy(lib.entries["representative-humidifier"])
    e.points = [p for p in e.points if p.name != "space_humidity"]
    p = logic.logic_payload(e, km)
    n = nodes(p)
    assert {o["id"]: o["state"] for o in p["options"]} == {"space": "off"}
    assert "duct_loop" in n and "space_loop" not in n and "space_rh" not in n
    assert n["high_limit"]["in"] == ["duct_loop", "hl_rh"]  # the high limit still caps the demand
    assert n["demand"]["in"] == ["high_limit"]
    assert "Duct control" in p["sequence"]["variant"]


def test_a_real_humidifier_writes_its_supervisor_points(lib, km):
    n = nodes(logic.logic_payload(lib.entries["carel-ug150h1105"], km))  # Carel heaterSteam, a read BACnet list
    assert [x["name"] for x in n["demand"]["points"]] == ["SV_PwrReq"]
    assert [x["name"] for x in n["enable_out"]["points"]] == ["OnBySV"]
    # its "Humidity limit set point" is the high-limit setpoint, not the duct humidity setpoint
    hl = {v["id"]: v for v in n["high_limit"]["params"]}["hl_sp"]
    assert hl["state"] == "on_unit" and [x["name"] for x in hl["points"]] == ["GlbSetPLim_Hum"]


@pytest.mark.parametrize("family, values", [("humidifier", {"space_sp", "hl_sp", "duct_sp"}),
                                            ("lab-valve", {"offset", "vmin_vmax"})])
def test_the_setpoints_a_sequence_reads_are_on_the_stand_ins_point_list(lib, km, family, values):
    # each value the typical sequence reads from the unit has a template slot and a row on the stand-in's list
    p = logic.logic_payload(lib.entries[f"representative-{family}"], km)
    params = {v["id"]: v for n in p["nodes"] for v in n["params"]}
    dropped = {"duct_sp"} if family == "humidifier" else set()  # duct control is the variant without a space sensor
    assert all(params[v]["state"] == "on_unit" for v in values - dropped), {v: params[v]["state"] for v in values - dropped}


def test_lab_valves_track_with_an_offset_and_report_their_flow(lib, km):
    p = logic.logic_payload(lib.entries["phoenix-controls-bsva110"], km)  # no point list read yet
    n = nodes(p)
    assert {"hood", "room"} <= set(n["flow_sp"]["in"]) and "offset" in {v["id"] for v in n["flow_sp"]["params"]}
    assert n["command"]["in"] == ["own"] and n["own"]["type"] == "built_in"
    assert n["mode_in"]["if_fitted"] and n["flow"]["state"] == "unknown"


def test_a_drive_without_hand_off_auto_on_the_network(lib, km):
    e = copy.deepcopy(lib.entries["representative-vfd"])
    e.points = [p for p in e.points if p.name != "hand_auto"]
    p = logic.logic_payload(e, km)
    n = nodes(p)
    assert "hoa_alarm" not in n and "hoa" not in n and n["auto"]["in"] == ["request"]
    assert n["speed_cmd"]["in"] == ["speed_limit"] and n["run_cmd"]["in"] == ["permissive"]


def test_a_constant_volume_hood_exhausts_its_balanced_flow(lib, km):
    e = copy.deepcopy(lib.entries["representative-fume-hood"])
    e.points = [p for p in e.points if p.name not in ("sash_position", "occupancy")]
    n = nodes(logic.logic_payload(e, km))
    assert "cv_sp" in n and "flow_sp" not in n and "sash_alarm" not in n
    assert n["valve"]["in"] == ["cv_sp"] and "cv_sp" in n["flow_alarm"]["in"]


def test_real_points_bind_by_class_and_words(lib, km):
    e = lib.entries["daikin-dps"]  # a rooftop unit with a read point list
    n = nodes(logic.logic_payload(e, km))
    assert n["zone_t"]["state"] == "bound"
    assert all("exhaust" not in x["name"].lower() for x in n["sf_status"]["points"])
    assert all("return" not in x["name"].lower() for x in n["sf_speed"]["points"])


def test_the_entrys_variant_wins_over_its_point_list(lib, km):
    p = logic.logic_payload(lib.entries["daikin-agz-f"], km)  # air-cooled, says its variant.yaml
    assert {o["id"]: o["state"] for o in p["options"]}["water_cooled"] == "off"
    assert "cw_proven" not in nodes(p)
    assert "Air-cooled" in p["sequence"]["variant"]


def test_a_family_with_no_sequence_says_so(lib, km):
    e = lib.entries["representative-hydronic-specialty"]  # a passive vessel: no typical sequence written for it
    p = logic.logic_payload(e, km)
    assert not km.templates[e.template].mapper
    assert not p["available"] and "No typical sequence" in p["why"]
    e = copy.deepcopy(e)
    e.template = None  # and a family with no template at all
    p = logic.logic_payload(e, km)
    assert not p["available"] and "no template" in p["why"]


def test_a_new_point_row_on_a_real_entry_binds(lib, km):
    e = copy.deepcopy(lib.entries["taco-1915"])
    e.points = [PointRow(name="Pump Status", object="BI:1", protocol="bacnet", cls="Run_Status")]
    n = nodes(logic.logic_payload(e, km))
    assert n["status"]["state"] == "bound" and n["status"]["points"][0]["object"] == "BI:1"
    assert n["cmd"]["state"] == "missing"  # it has a point list now, and no start/stop in it


# ---------------------------------------------------------------------- an entry's own changes


def _own(root, entry_id, data):
    (root / "entries" / entry_id / logic.OWN).write_text(yaml.safe_dump(data, sort_keys=False))
    return load_entry(root / "entries" / entry_id)


def test_a_persons_change_is_human_and_says_who(tmp_lib, km):
    e = _own(tmp_lib, "representative-vav", {
        "params": [{"id": "occ_clg_sp", "value": 74, "method": "human", "by": "a@b.c", "date": "2026-12-11",
                    "why": "owner standard"}],
        "drop": [{"id": "fan_on", "method": "human", "by": "a@b.c", "why": "no fan on this model"}]})
    p = logic.logic_payload(e, km, root=tmp_lib)
    n = nodes(p)
    v = next(v for v in n["active_sp"]["params"] if v["id"] == "occ_clg_sp")
    assert v["value"] == 74 and v["method"] == "human" and v["by"] == "a@b.c" and v["state"] == "set"
    assert "fan_on" not in n and "fan" not in n  # the fan output had only the dropped block to draw from
    assert any(d["id"] == "fan_on" and d["by"] == "a@b.c" for d in p["dropped"])
    assert p["sequence"]["own_file"].endswith("representative-vav/logic.yaml")
    assert "human" in p["methods"]


def test_a_model_read_block_cites_the_document_and_page(tmp_lib, km, lib):
    e0 = lib.entries["lochinvar-knight"]
    doc = e0.documents[0].id
    block = {"id": "own", "type": "built_in", "label": "Boiler's own control", "in": ["enable", "hw_reset", "hwst"],
             "does": "Modulates the burner from 20 % to 100 % to hold the outlet setpoint.", "method": "llm",
             "document": doc, "page": 12, "confidence": 0.8}
    e = _own(tmp_lib, "lochinvar-knight", {"blocks": [block]})
    n = nodes(logic.logic_payload(e, km, root=tmp_lib))
    assert n["own"]["method"] == "llm" and n["own"]["source"]["page"] == 12
    assert n["own"]["source"]["document"] == doc and n["own"]["confidence"] == 0.8
    e = _own(tmp_lib, "lochinvar-knight", {"blocks": [{**block, "page": None}]})
    with pytest.raises(logic.LogicError, match="cite one of the entry's documents"):
        logic.logic_payload(e, km, root=tmp_lib)


def test_an_unsigned_or_rule_change_is_refused(tmp_lib, km):
    e = _own(tmp_lib, "representative-pump", {"drop": [{"id": "dp_loop", "method": "human"}]})
    with pytest.raises(logic.LogicError, match="say who"):
        logic.logic_payload(e, km, root=tmp_lib)
    e = _own(tmp_lib, "representative-pump", {"drop": [{"id": "dp_loop", "method": "rule"}]})
    with pytest.raises(logic.LogicError, match="llm or human"):
        logic.logic_payload(e, km, root=tmp_lib)


# ---------------------------------------------------------------------- the API


def test_a_setpoint_on_the_unit_is_shown_as_such(lib, km):
    n = nodes(logic.logic_payload(lib.entries["representative-vav"], km))
    v = {x["id"]: x for x in n["active_sp"]["params"]}
    assert v["occ_clg_sp"]["state"] == "on_unit" and v["occ_clg_sp"]["points"][0]["name"] == "occ cooling sp"
    assert {x["id"]: x for x in n["flow_sp"]["params"]}["vmax"]["state"] == "typical"


def test_the_route(tmp_lib, monkeypatch):
    monkeypatch.setattr(library_api, "LIBRARY", tmp_lib)
    app = FastAPI()
    app.include_router(library_api.router)
    c = TestClient(app)
    r = c.get("/api/library/entries/representative-ahu/logic")
    assert r.status_code == 200 and r.json()["available"] and r.json()["sequence"]["basis"]["section"] == "5.16"
    r = c.get("/api/library/entries/representative-hydronic-specialty/logic")
    assert r.status_code == 200 and not r.json()["available"]
    assert c.get("/api/library/entries/nope/logic").status_code == 404
