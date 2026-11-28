"""Plant view (docs/spec-plant-view.md, D7): Troop D's chilled water plant from its graph, pin rules for points with
no anchor slot, the page, and the command API. The headless render runs only with PM_HEADLESS=1 (it needs Chrome,
a GPU and the network for three.js)."""

import os
from pathlib import Path

import pytest

from projectmodel.equipment_view import load_anchors, pin_place, pin_rule_problems
from projectmodel.knowledge_model import load_knowledge_model
from projectmodel.plant_view import pin_coverage, plant_payload, render_html

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def km():
    return load_knowledge_model()


@pytest.fixture(scope="module")
def troop_d(km):
    from projectmodel.export.run import troop_d_store
    store, project = troop_d_store()
    return plant_payload(store, project, km)


def test_pin_rules_place_points_by_their_words(km):
    a = load_anchors()
    assert pin_place(a["chiller"], "CH-1 Evaporator Flow Status", km)[:2] == ("chw_entering_pipe", 0.75)
    assert pin_place(a["chiller"], "CH-1 Cond Ambient Temp", km)[0] == "condenser"
    assert pin_place(a["chiller"], "CH-1 Something Odd", km) == ("control_panel", None, "fallback")
    assert pin_place(a["pump"], "CWP-1 VFD Speed", km)[0] == "vfd"
    assert pin_place(a["_plant_system"], "CHW Plant Lead Chiller", km)[0] == "plant_controller"
    assert pin_place(a["_plant_system"], "CWS-T", km)[0] == "supply_header"


def test_pin_rule_problems_catch_bad_parts():
    spec = {"parts": ["a", "b"], "pin_fallback": "c", "pin_rules": [{"any": ["x"], "part": "z"}, {"part": "a", "at": 2}]}
    probs = pin_rule_problems("t", spec)
    assert len(probs) == 4 and any("pin_fallback 'c'" in p for p in probs)
    for name, spec in load_anchors().items():
        assert pin_rule_problems(name, spec) == []


def test_troop_d_plant_units_stages_and_links(troop_d):
    units = {u["label"]: u for u in troop_d["units"]}
    assert troop_d["system"]["label"] == "CHW-PLANT" and troop_d["system"]["medium"] == "chilled_water"
    assert set(units) == {"CH01a", "CH01b", "CWP01", "CWP02", "AHU01"}
    assert {units[k]["role"] for k in ("CH01a", "CH01b")} == {"source"}
    assert {units[k]["role"] for k in ("CWP01", "CWP02")} == {"pump"}
    assert units["AHU01"]["role"] == "consumer" and units["AHU01"]["payload"]["plant_mode"]
    assert units["CWP01"]["stage"] < units["CH01a"]["stage"] < units["AHU01"]["stage"]
    assert units["CWP01"]["payload"]["variant"].get("medium", "chilled_water") == "chilled_water"
    assert troop_d["links"] and all(link["method"] for link in troop_d["links"])
    assert troop_d["value_source"] == "simulated"


def test_troop_d_every_point_is_pinned(troop_d):
    cov = pin_coverage(troop_d)
    assert sum(a for a, _ in cov.values()) == sum(b for _, b in cov.values()) == 93
    places = {p["label"]: p["part"] for p in troop_d["points"].values()}
    assert places["CWS-T"] == "supply_header" and places["CWR-T"] == "return_header"
    assert places["CW-F"] == "flow_meter" and places["CH-LEAD"] == "plant_controller"
    assert all(p["sim"] for p in troop_d["points"].values())


def test_troop_d_air_side(troop_d):
    [air] = troop_d["air"]
    assert air["count"] == 56 and len(air["terminals"]) == 56
    assert {t["floor"] for t in air["terminals"]} >= {"L1", "L2", "L3"}


def test_plant_page_inlines_viewer_and_commands(troop_d):
    html = render_html(troop_d, "dark")
    assert 'data-theme="dark"' in html and "three@0.180.0/build/three.webgpu.js" in html
    assert "const PlantView" in html and "const Commands" in html and 'viewer: "plant3d"' in html
    assert "/*__DATA__*/null" not in html and "CHW-PLANT" in html


@pytest.mark.skipif(os.environ.get("PM_HEADLESS") != "1", reason="set PM_HEADLESS=1 to render in headless Chrome")
def test_plant_page_renders_headless(troop_d, tmp_path):
    from projectmodel.headless import Browser, file_url
    page_path = tmp_path / "plant.html"
    page_path.write_text(render_html(troop_d))
    with Browser() as b:
        p = b.open(file_url(page_path))
        assert p.wait_ready() < 10
        stats = p.command("stats")["result"]
        assert stats["pinned"] == stats["points"] == 93 and stats["terminals"] == 56
        r = p.command("explode", {"amount": 0.5})
        assert r["state"]["explode"] == 0.5
        assert p.command("undo")["state"]["explode"] == 0
        bad = p.eval("window.viewerApi.run('focus', {point: 'nope'})")
        assert bad["ok"] is False and "no point" in bad["error"]
        assert p.errors() == []
