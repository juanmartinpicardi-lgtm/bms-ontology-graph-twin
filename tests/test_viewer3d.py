"""3D views in the React shell (D7 wave 5): the plant API, system test playback on the viewers, the shell hooks in the
viewer pages. Troop D is built from its test package into a temporary guided-setup folder (no model calls). The
headless part runs only with PM_HEADLESS=1 (Chrome, a GPU and the network for three.js)."""
import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from projectmodel import viewer_playback as vp
from projectmodel.db.store import Store
from projectmodel.intake import state

ROOT = Path(__file__).resolve().parents[1]
TD = "troop-d/documents"


@pytest.fixture(scope="module")
def troop_d(tmp_path_factory):
    """(intake root, db path) with Troop D published from its guided setup."""
    from projectmodel.intake import steps
    from projectmodel.intake.publish import publish
    mp = pytest.MonkeyPatch()
    mp.setenv("PM_AI", "off")
    root = tmp_path_factory.mktemp("intake")
    it = state.Intake.create("Troop D", root=root, test=True)
    for s in steps.STEPS[:-1]:
        it.add_file(s.id, s.test_file, (steps.TEST_PACKAGE / s.test_file).read_bytes())
        steps.run(it, s.id, lambda m: None)
    db = tmp_path_factory.mktemp("db") / "kg.sqlite"
    s = Store(db)
    assert publish(it, s) == TD
    s.conn.close()
    yield root, db
    mp.undo()


def test_scenarios_for_the_plant_and_a_unit(troop_d):
    root, _ = troop_d
    plant = vp.scenarios(TD, members=["CH01a", "CH01b", "CWP01", "CWP02"], root=root)
    assert plant["available"] and plant["simulated"]
    ids = {s["id"] for s in plant["scenarios"]}
    assert {"chw_plant.startup", "chw_plant.failover", "chw_plant.pump_failover"} <= ids
    assert all(s["unit"] == "Chilled Water System" for s in plant["scenarios"])
    ahu = vp.scenarios(TD, equip_label="AHU01", root=root)
    assert {s["system"] for s in ahu["scenarios"]} == {"ahu"} and len(ahu["scenarios"]) >= 5
    assert vp.scenarios("alpha/names_paths", root=root)["available"] is False


def test_playback_puts_role_signals_on_the_unit_holding_the_role(troop_d):
    root, _ = troop_d
    p = vp.playback(TD, "chw_plant.failover", root=root)
    assert p["simulated"] and p["status"] == "pass" and len(p["t"]) > 100
    n = len(p["t"])
    for d in p["points"].values():
        assert len(d["v"]) == len(d["s"]) == n and None not in d["v"]
    # the lead chiller trips at 30 min: CH-1A stops, CH-1B (the lag) takes over
    end = n - 1
    ch_a = p["points"]["pt:TROOPD-NAE01/FC-1.CH-1A.CH-E"]
    ch_b = p["points"]["pt:TROOPD-NAE01/FC-1.CH-1B.CH-E"]
    assert ch_a["v"][end] == "OFF" and ch_b["v"][end] == "RUN" and ch_b["s"][end] == "ok"
    assert p["runs"]["CH01b"][end] and not p["runs"]["CH01a"][end]
    assert all(s["window"] and s["points"] for s in p["steps"])
    with pytest.raises(KeyError):
        vp.playback(TD, "chw_plant.nope", root=root)


def test_api_plant_and_playback(troop_d, monkeypatch):
    root, db = troop_d
    from projectmodel.api.main import create_app
    monkeypatch.setattr(state, "INTAKE_DIR", root)
    app = create_app(db, seed=False, serve_web=False)
    with TestClient(app) as c:
        api = f"/api/projects/{TD}"
        plants = c.get(f"{api}/plant3d").json()["plants"]
        assert plants and plants[0]["medium"] == "chilled_water"
        page = c.get(f"{api}/plant3d/page", params={"system": plants[0]["id"], "theme": "light"})
        assert page.status_code == 200 and "const Shell3D" in page.text and 'data-theme="light"' in page.text
        assert c.get(f"{api}/plant3d/page", params={"system": "nope"}).status_code == 404
        sc = c.get(f"{api}/systest/scenarios", params={"system": plants[0]["id"]}).json()
        assert any(s["id"] == "chw_plant.failover" for s in sc["scenarios"])
        pb = c.get(f"{api}/systest/playback", params={"scenario": "chw_plant.failover"}).json()
        assert pb["title"] and pb["points"] and pb["steps"]
        assert c.get(f"{api}/systest/playback", params={"scenario": "chw_plant.nope"}).status_code == 422
        eq = c.get(f"{api}/nodes", params={"kind": "equipment", "q": "AHU01"}).json()["nodes"][0]["id"]
        ahu = c.get(f"{api}/systest/scenarios", params={"equip": eq}).json()
        assert {s["system"] for s in ahu["scenarios"]} == {"ahu"}
        from projectmodel.api.graph import equipment_models  # noqa: F401 - the equipment page still serves
        assert "const Shell3D" in c.get(f"{api}/views/equipment", params={"equip": eq}).text
    from projectmodel.db import backend
    backend.SQLITE_ANY_THREAD = False


@pytest.mark.skipif(os.environ.get("PM_HEADLESS") != "1", reason="set PM_HEADLESS=1 to render in headless Chrome")
def test_scenario_plays_on_the_plant_page(troop_d, tmp_path):
    from projectmodel.headless import Browser, file_url
    from projectmodel.knowledge_model import load_knowledge_model
    from projectmodel.plant_view import plant_payload, render_html
    root, db = troop_d
    page_path = tmp_path / "plant.html"
    page_path.write_text(render_html(plant_payload(Store(db), TD, load_knowledge_model())))
    pb = vp.playback(TD, "chw_plant.failover", root=root)
    with Browser() as b:
        p = b.open(file_url(page_path, shell=1))
        p.wait_ready(settle=0.5)
        r = p.command("scenario", {"playback": pb, "play": False})
        assert r["state"]["playback"]["title"] == pb["title"] and r["state"]["playing"] is False
        s = p.command("seek", {"t": pb["duration"]})["state"]["playback"]
        assert s["t"] == round(pb["duration"]) and s["step"] == len(pb["steps"]) - 1
        assert p.eval("document.querySelector('.ucard[data-u=\"unit:CH1A\"] .s').textContent") == "STANDBY"
        bad = p.eval("window.viewerApi.run('seek', {step: 'nope'})")
        assert bad["ok"] is False and "no step" in bad["error"]
        assert p.command("scenario", {"clear": True})["state"]["playback"] is None
        assert p.errors() == []
