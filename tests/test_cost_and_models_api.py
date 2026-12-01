"""D1 and D2 through the web API, on Troop D built by the guided setup (offline) and published as a project.

D1: /api/costs gives the building's total and per-step model cost, equal to the sums in `llm_calls`.
D2: /api/projects/.../models gives every Troop D unit its model card, or "representative", read from library_choices,
with the library entry's status (approved or pending) and page citations.
"""
import pytest
from fastapi.testclient import TestClient

from projectmodel.api.main import create_app
from projectmodel.db.store import Store
from projectmodel.equipment_library import choices
from projectmodel.equipment_library.units import library
from projectmodel.intake import steps
from projectmodel.intake.publish import publish
from projectmodel.intake.state import Intake

TROOP = "troop-d-crime-lab"
# (project as logged, job, cost, seconds): what a setup and a few agent answers log
CALLS = [(f"intake:{TROOP}", "plan_meaning", 0.12, 40.0), (f"intake:{TROOP}", "plan_meaning", 0.09, 30.0),
         (f"intake:{TROOP}", "sequence_read", 0.30, 20.0), (f"intake:{TROOP}:submittal", "point_class", 0.004, 1.5),
         (f"intake:{TROOP}:bms", "point_class", 0.002, 2.0), (f"intake:{TROOP}:bms", "point_bind", 0.011, 0.5),
         (f"{TROOP}/documents", "agent_chat", 0.05, 6.0), ("alpha/names_paths", "point_class", 0.5, 9.0)]


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    if not steps.TEST_PACKAGE.exists():
        pytest.skip("test package missing: run scripts/build_troop_d.py")
    tmp = tmp_path_factory.mktemp("troop")
    it = Intake.create("Troop D Crime Lab", root=tmp / "intake")
    assert it.slug == TROOP
    for s in steps.STEPS[:-1]:
        f = steps.TEST_PACKAGE / s.test_file
        it.add_file(s.id, f.name, f.read_bytes())
        steps.run(it, s.id, lambda m: None)
    db = tmp / "kg.sqlite"
    store = Store(db)
    project = publish(it, store)
    for project_id, job, cost, secs in CALLS:
        store.log_llm_call(project_id, 0, "scripted", "claude-opus-5-5", "{}", "{}", cost, secs, job=job,
                           prompt=f"{job}@1", input_tokens=100, output_tokens=20, cached_tokens=0)
    store.conn.close()
    app = create_app(db, seed=False, serve_web=False)
    with TestClient(app) as c:
        c.project = project
        c.db = db
        yield c
    from projectmodel.db import backend
    backend.SQLITE_ANY_THREAD = False


def sql(db, where: str, args=()) -> tuple:
    s = Store(db)
    try:
        return tuple(s.conn.execute(f"SELECT COUNT(*), COALESCE(SUM(cost_usd), 0), COALESCE(SUM(latency_s), 0)"
                                    f" FROM llm_calls WHERE {where}", args).fetchone())
    finally:
        s.conn.close()


# D1 ------------------------------------------------------------------------------------------------------------

def test_troop_d_total_and_per_step_cost_equal_llm_calls(client):
    c = client.get(f"/api/costs/{TROOP}").json()
    n, usd, secs = sql(client.db, "project LIKE ? OR project LIKE ?", (f"intake:{TROOP}%", f"{TROOP}/%"))
    assert (c["calls"], round(c["cost_usd"], 6), round(c["seconds"], 6)) == (n, round(usd, 6), round(secs, 6)) \
        == (7, 0.577, 100.0)
    by = {s["key"]: s for s in c["by_step"]}
    for step, where, args in [
        ("plans", "project = ? AND job = 'plan_meaning'", (f"intake:{TROOP}",)),
        ("sequences", "project = ? AND job = 'sequence_read'", (f"intake:{TROOP}",)),
        ("submittal", "project = ?", (f"intake:{TROOP}:submittal",)),
        ("bms", "project = ?", (f"intake:{TROOP}:bms",)),
        ("agent", "project = ? AND job = 'agent_chat'", (f"{TROOP}/documents",)),
    ]:
        k, cost, t = sql(client.db, where, args)
        assert (by[step]["calls"], round(by[step]["cost_usd"], 6), round(by[step]["seconds"], 6)) == \
               (k, round(cost, 6), round(t, 6)), step
    assert sum(s["cost_usd"] for s in c["by_step"]) == pytest.approx(usd)
    assert by["plans"]["summary"] == "2 calls, $0.21, 1 min 10 s" and c["cost"] == "$0.58"
    assert c["points"] and c["per_1000_points"] == pytest.approx(usd / c["points"] * 1000, abs=1e-4)
    # the same building from its project id, and in the list of every building
    assert client.get(f"/api/costs/{client.project}").json()["cost_usd"] == pytest.approx(usd)
    every = client.get("/api/costs").json()["buildings"]
    assert every[TROOP]["cost_usd"] == pytest.approx(usd) and every["alpha"]["calls"] == 1


def test_a_building_with_no_calls_is_zero(client):
    c = client.get("/api/costs/nowhere").json()
    assert (c["calls"], c["cost_usd"], c["by_step"], c["summary"]) == (0, 0, [], "no model calls")


# D2 ------------------------------------------------------------------------------------------------------------

def test_every_troop_d_unit_shows_its_model_card_or_representative(client):
    p = client.project
    out = client.get(f"/api/projects/{p}/models").json()
    cards = out["units"]
    eq = client.get(f"/api/projects/{p}/nodes", params={"kind": "equipment", "limit": 500}).json()["nodes"]
    plant = {n["id"] for n in eq if n["class"] == "Chilled_Water_System"}  # a plant group: its units have cards
    units = {n["id"] for n in eq if n["status"] != "rejected"} - plant
    assert len(units) >= 75 and set(cards) == units
    lib = library()
    for nid, c in cards.items():
        e = c["entry"]
        assert e is not None, nid  # a model card, or the representative stand-in
        assert (e["kind"] == "representative") == c["representative"], nid
        assert c["title"].startswith("Representative") if c["representative"] else c["manufacturer"] in c["title"]
        assert e["status"] == lib.entries[e["id"]].status
        assert e["status_label"] == {"approved": "approved", "proposed": "pending", "rejected": "rejected"}[e["status"]]
        assert c["choice"]["cite"] and c["choice"]["method"] in ("rule", "parsed", "human"), nid  # where it was read
    n = out["counts"]
    assert n["units"] == len(units) and n["model"] >= 60 and n["representative"] >= 6
    assert n["approved"] + n["pending"] == n["units"]  # entries stay pending until a person approves them

    ch = next(c for c in cards.values() if c["unit"] == "CH01a")
    assert (ch["manufacturer"], ch["model"], ch["representative"]) == ("York", "YLAA0070SJ46XFB", False)
    assert ch["entry"]["id"] == "york-ylaa0070sj46xfb" and ch["status_label"] == "pending"
    assert ch["choice"]["evidence"] == "schedule" and "page 1" in ch["choice"]["cite"]
    assert "2_equipment_schedules.pdf" in ch["choice"]["cite"]
    ef = next(c for c in cards.values() if c["unit"] == "EF-LAB")
    assert ef["representative"] and ef["title"] == "Representative exhaust fan" and ef["choice"]["evidence"] == "none"
    assert "page" in ef["choice"]["cite"]  # where the unit itself was read
    assert ef["choice"]["candidates"]  # makes a person can pick from
    ahu = next(c for c in cards.values() if c["unit"] == "AHU01")
    assert ahu["representative"] and ahu["manufacturer"] == "Temtrol"  # make known, model to confirm
    assert ahu["pending_entry"]["id"] == "temtrol-ahu-model-to-confirm"


def test_cards_come_from_library_choices_with_provenance(client):
    p = client.project
    cards = client.get(f"/api/projects/{p}/models").json()["units"]
    s = Store(client.db)
    try:
        rows = {r["unit"]: r for r in choices.rows(s, p)}
    finally:
        s.conn.close()
    assert {c["unit"] for c in cards.values()} == set(rows)
    for c in cards.values():
        r = rows[c["unit"]]
        assert (r["entry"], r["method"], r["status"]) == (c["entry"]["id"], c["choice"]["method"], c["choice"]["status"])
        assert r["source_file"] and r["revision"] >= 1
    # a second read resolves nothing again: the same rows
    again = client.get(f"/api/projects/{p}/models").json()["units"]
    assert again == cards


def test_one_units_card_and_a_non_unit(client):
    p = client.project
    nodes = client.get(f"/api/projects/{p}/nodes", params={"kind": "equipment", "limit": 500}).json()["nodes"]
    ch = next(n for n in nodes if n["label"] == "CH01b")
    one = client.get(f"/api/projects/{p}/models/{ch['id']}").json()
    assert one["card"]["unit"] == "CH01b" and one["card"]["entry"]["id"] == "york-ylaa0070sj46xfb"
    plant = next(n for n in nodes if n["class"] == "Chilled_Water_System")
    none = client.get(f"/api/projects/{p}/models/{plant['id']}").json()
    assert none["card"] is None and "not one unit" in none["why"]
    assert client.get(f"/api/projects/{p}/models/eq:nothing").status_code == 404
    # the Equipments page's units each have a card
    for e in client.get(f"/api/projects/{p}/equipment3d").json()["equipment"]:
        assert client.get(f"/api/projects/{p}/models/{e['id']}").json()["card"], e["label"]
