"""Change impact on re-upload (D9): a revised Troop D document gives a diff of the graph and the exact list of what it
touches (point schedule rows, controllers, the order, system tests, graphics, outputs), and nothing changes in the graph
until a person accepts.

The revised documents are built from the test package (changes/fixtures.py): one unit added to the schedule sheet, one
removed, a setpoint changed in the sequences, a point renamed in the BMS export, and the same sheet again.

Slow: the guided setup runs once per module (about a minute), and each upload reads the document twice (old and new).
"""
import csv
import io
import shutil
import zipfile

import pytest
from fastapi.testclient import TestClient

from projectmodel import journal
from projectmodel.changes import fixtures as F
from projectmodel.changes import impact as I
from projectmodel.changes import revisions as R
from projectmodel.changes import staging
from projectmodel.db import blobs as blobs_mod
from projectmodel.db.blobs import LocalBlobs
from projectmodel.db.store import Store
from projectmodel.outputs import state as ost

ANA = "ana@example.com"
VAV_TESTS = ["vav.startup", "vav.cooling", "vav.heating", "vav.changeover", "vav.unoccupied", "vav.sensor_fault",
             "vav.airflow_fault"]


@pytest.fixture(scope="module")
def template(tmp_path_factory):
    """Troop D set up from its five test documents and published: the building every test starts from."""
    from projectmodel.intake import state, steps
    from projectmodel.intake.publish import publish
    if not steps.TEST_PACKAGE.exists():
        pytest.skip("test package missing")
    root = tmp_path_factory.mktemp("changes_td")
    mp = pytest.MonkeyPatch()
    mp.setattr(state, "INTAKE_DIR", root / "intake")
    mp.setattr(blobs_mod, "get_blobs", lambda: LocalBlobs(root / "blobs"))
    it = state.Intake.create("Troop D", root=root / "intake", test=True)
    for st in [x for x in steps.STEPS if x.test_file]:
        it.add_file(st.id, st.test_file, (steps.TEST_PACKAGE / st.test_file).read_bytes())
        steps.run(it, st.id, lambda m: None)
    s = Store(":memory:")
    project = publish(it, s)
    yield root, s, project
    mp.undo()


@pytest.fixture
def env(template, tmp_path, monkeypatch):
    """A copy of the published building (setup folder and graph) of its own."""
    from projectmodel.intake import state
    root, src, project = template
    shutil.copytree(root / "intake", tmp_path / "intake")
    monkeypatch.setattr(state, "INTAKE_DIR", tmp_path / "intake")
    monkeypatch.setattr(blobs_mod, "get_blobs", lambda: LocalBlobs(tmp_path / "blobs"))
    monkeypatch.setattr(ost, "get_blobs", lambda: LocalBlobs(tmp_path / "blobs"))
    s = Store(":memory:")
    src.conn.backup(s.conn)
    return s, project


def _upload(s, project, fixture):
    fx = F.FIXTURES[fixture]
    name, data = F.make(fixture)
    return R.upload(s, project, fx.step, name, data, person=ANA)


def _keys(rev, area):
    return {(x["op"], x["key"]) for x in rev["impact"][area]}


def _items(rev):
    return {(i["op"], i["element"], i["kind"], i["label"]) for i in rev["items"]}


def _graph(s, project):
    return (sorted(tuple(r) for r in s.conn.execute(
                "SELECT id, status, revision, source FROM nodes WHERE project = ?", (project,))),
            sorted(tuple(r) for r in s.conn.execute(
                "SELECT src, rel, dst, status, revision, source FROM edges WHERE project = ?", (project,))))


# ------------------------------------------------------------------------------------------- the five revisions

def test_one_unit_added_lists_exactly_the_rows_tests_and_outputs_it_touches(env):
    s, project = env
    graph_before = _graph(s, project)
    rev = _upload(s, project, "unit_added")
    assert rev["status"] == "proposed" and rev["step"] == "schedules"
    assert _items(rev) == {("added", "node", "equipment", "VAVE20"), ("added", "edge", "feeds", "AHU01 feeds VAVE20"),
                           ("changed", "sequence", "sequence", "VAV Terminal Units")}
    added = next(i for i in rev["items"] if i["kind"] == "equipment")
    assert added["source_file"] == F.FIXTURES["unit_added"].file and added["source_ref"]  # sheet and page
    assert _graph(s, project) == graph_before  # nothing changes until a person accepts

    # the point schedule: VAVE20 gets the rows VAVE19 has (the fixture copies its schedule row), no more, no fewer
    it = R.intake_of(project)
    base_rows = I.d3_state(it, project)["rows"]
    want = {r.replace("VAVE19:", "VAVE20:", 1) for r in base_rows if r.startswith("VAVE19:")}
    assert len(want) == 13
    assert _keys(rev, "points") == {("added", r) for r in want}
    assert _keys(rev, "io_plan") == {("added", "VAVE20-C")}
    (order,) = rev["impact"]["order"]
    assert order["op"] == "changed" and (order["qty_before"], order["qty_after"]) == (56, 57)
    assert set(order["after"]["for"]) - set(order["before"]["for"]) == {"VAVE20"}
    assert _keys(rev, "tests") == {("added", f"vav|VAVE20|{t}") for t in VAV_TESTS}
    assert _keys(rev, "graphics") == {("changed", k) for k in ("equipment|unit:AHU1", "equipment|unit:VAVE20",
                                                               "plant|3d", "plant|air")}
    assert _keys(rev, "outputs") == {("stale", k) for k in ("data_tables", "equipment_list", "brick", "point_schedule",
                                                            "io_plan", "controllers_to_order", "systest", "graphics",
                                                            "niagara_package", "niagara_logic", "niagara_graphics")}


def test_one_unit_removed_from_the_schedule(env):
    s, project = env
    rev = _upload(s, project, "unit_removed")
    # VAVE19 stays a unit (the plans and the submittal still show it): it loses what the schedule said about it
    assert _items(rev) == {("changed", "node", "equipment", "VAVE19")}
    (item,) = rev["items"]
    assert item["fields"] and all(f["after"] in (None, "", "–") for f in item["fields"] if f["field"].startswith("attrs"))
    assert _keys(rev, "points") == {("removed", "VAVE19:reheat_cmd:1"), ("removed", "VAVE19:reheat_enable:1")}
    assert _keys(rev, "io_plan") == {("changed", "VAVE19-C")} and rev["impact"]["order"] == []
    assert {k for _, k in _keys(rev, "tests")} == {f"vav|VAVE19|{t}" for t in VAV_TESTS}
    assert {k for op, k in _keys(rev, "tests") if op == "removed"} == {"vav|VAVE19|vav.heating",
                                                                       "vav|VAVE19|vav.changeover"}
    assert {k for _, k in _keys(rev, "graphics")} == {"equipment|unit:VAVE19", "plant|3d", "plant|air", "floor|L2"}
    assert {k for _, k in _keys(rev, "outputs")} == {"data_tables", "equipment_list", "brick", "point_schedule",
                                                     "io_plan", "systest", "graphics", "niagara_package",
                                                     "niagara_logic", "niagara_graphics"}


def test_a_changed_setpoint_in_the_sequences(env):
    s, project = env
    rev = _upload(s, project, "setpoint_changed")
    (item,) = rev["items"]
    assert (item["op"], item["element"], item["label"]) == ("changed", "sequence", "Chilled Water System")
    (f,) = item["fields"]
    assert f["field"].startswith("setpoint") and "42" in str(f["before"]) and "44" in str(f["after"])
    for area in ("points", "io_plan", "order", "graphics"):
        assert rev["impact"][area] == [], area
    tests = {k for op, k in _keys(rev, "tests")}
    assert tests and all(k.startswith("chw_plant|") for k in tests)
    assert "chw_plant|Chilled Water System|chw_plant.startup" in tests
    assert _keys(rev, "outputs") == {("stale", "systest"), ("stale", "niagara_logic")}


def test_a_renamed_point_in_the_bms_export(env):
    s, project = env
    rev = _upload(s, project, "point_renamed")
    (item,) = rev["items"]
    assert (item["op"], item["element"], item["kind"]) == ("renamed", "node", "point")
    assert any("DISCH-T" in str(f["after"]) for f in item["fields"])
    # a new BMS name for the same object: no row, controller, test, graphic or output reads it
    assert all(rev["impact"][a] == [] for a, _ in I.AREAS)


def test_the_same_document_again_gives_an_empty_diff(env):
    s, project = env
    rev = _upload(s, project, "unchanged")
    assert rev["status"] == "no_change" and rev["items"] == []
    assert all(rev["impact"][a] == [] for a, _ in I.AREAS)
    assert R.listing(s, project)[0]["status"] == "no_change"  # recorded, and it does not block the next upload


# ------------------------------------------------------------------------------------------- deciding

def test_accept_and_reject_item_by_item_with_revisions_and_journal(env):
    s, project = env
    journal.set_consent(s, ANA, True)
    run_before = R._graph_revision(s, project)
    rev = _upload(s, project, "unit_added")
    n = rev["revision"]
    assert n > run_before
    with pytest.raises(R.ChangeError):  # one revision at a time
        _upload(s, project, "unchanged")

    unit = next(i["id"] for i in rev["items"] if i["kind"] == "equipment")
    rev = R.decide(s, project, n, "accept", [unit], person=ANA)
    assert rev["status"] == "proposed" and rev["decided"] == {"proposed": 2, "accepted": 1, "rejected": 0}
    (row,) = s.conn.execute("SELECT status, revision FROM nodes WHERE project = ? AND id = 'unit:VAVE20'",
                            (project,)).fetchall()
    (sibling,) = s.conn.execute("SELECT status FROM nodes WHERE project = ? AND id = 'unit:VAVE19'",
                                (project,)).fetchall()
    # in the graph at the new revision, under the same review rules as the unit it was copied from
    assert tuple(row) == (sibling[0], n)
    assert s.conn.execute("SELECT COUNT(*) FROM nodes WHERE project = ? AND revision = ? AND id != 'unit:VAVE20'",
                          (project, n)).fetchone()[0] == 0  # nothing else moved to the new revision

    rev = R.decide(s, project, n, "reject", None, person=ANA)
    assert rev["status"] == "partial" and rev["decided"]["proposed"] == 0
    feeds = s.conn.execute("SELECT status, source FROM edges WHERE project = ? AND dst = 'unit:VAVE20'",
                           (project,)).fetchall()
    assert [tuple(r) for r in feeds] == [("rejected", "review")]
    with pytest.raises(R.ChangeError):
        R.decide(s, project, n, "accept", None, person=ANA)

    # the setup now reads the revised sheet; the old one stays readable under the revision's before/ folder
    it = R.intake_of(project)
    assert any(f["data"].get("tag") == "VAVE20" for f in it.facts("schedules", kind="equipment"))
    assert (staging.revision_dir(it, n) / "before" / "state.json").is_file()
    assert len(R.get(s, project, n)["items"]) == 3  # the revision's own record stays as decided

    acts = [e["action"] for e in journal.episodes(s, ANA, project=project)]
    assert acts.count("revision_upload") == 1 and acts.count("revision_accept") == 1 \
        and acts.count("revision_reject") == 1

    # a re-publish keeps the rejected link rejected; uploading the original sheet again shows VAVE20 going away
    from projectmodel.intake.publish import publish
    publish(it, s)
    assert [tuple(r) for r in s.conn.execute("SELECT status FROM edges WHERE project = ? AND dst = 'unit:VAVE20'",
                                             (project,))] == [("rejected",)]
    from projectmodel.intake import steps
    rev2 = R.upload(s, project, "schedules", "2_equipment_schedules.pdf",
                    (steps.TEST_PACKAGE / "2_equipment_schedules.pdf").read_bytes(), person=ANA)
    assert rev2["revision"] > n and ("removed", "node", "equipment", "VAVE20") in _items(rev2)


# ------------------------------------------------------------------------------------------- API and change list

@pytest.fixture
def client(env, tmp_path):
    from projectmodel.api.main import create_app
    s, project = env
    db = tmp_path / "kg.sqlite"
    disk = Store(db)
    s.conn.backup(disk.conn)
    disk.conn.close()
    with TestClient(create_app(db, seed=False, serve_web=False)) as c:
        yield c, project


def test_api_upload_decide_and_export_the_change_list(client):
    c, project = client
    base = f"/api/projects/{project}/changes"
    page = c.get(base).json()
    assert page["available"] and page["open"] is None
    sched = next(st for st in page["steps"] if st["id"] == "schedules")
    assert {t["id"] for t in sched["tests"]} == {"unit_added", "unit_removed", "unchanged"}
    assert c.post(f"{base}/test", json={"fixture": "nothing"}).status_code == 404

    rev = c.post(f"{base}/test", json={"fixture": "unit_added"}).json()
    n = rev["revision"]
    assert rev["counts"]["impact"]["points"] == 13 and c.get(base).json()["open"] == n
    assert c.post(f"{base}/test", json={"fixture": "unchanged"}).status_code == 409
    assert c.get(f"{base}/{n}").json()["revision"] == n and c.get(f"{base}/999").status_code == 404

    r = c.get(f"{base}/{n}/export", params={"file": "changes.csv"})
    assert r.status_code == 200 and "attachment" in r.headers["content-disposition"]
    rows = list(csv.DictReader(io.StringIO(r.content.decode("utf-8-sig"))))
    assert any("VAVE20" in (row.get("Item") or "") for row in rows)
    undecided = {row["Status"] for row in rows}
    assert len(undecided) == 1 and undecided != {""}  # every row marked not confirmed, in the profile's words
    z = zipfile.ZipFile(io.BytesIO(c.get(f"{base}/{n}/export").content))
    assert {n_.rsplit(".", 1)[1] for n_ in z.namelist()} >= {"csv", "xlsx", "pdf"}

    # the Outputs hub shows the latest revision's change list, with its undecided items counted
    card = next(x for x in c.get(f"/api/projects/{project}/outputs").json()["outputs"] if x["id"] == "change_list")
    assert card["readiness"] == {"unconfirmed": 3, "total": 3}

    done = c.post(f"{base}/{n}/accept", json={}).json()
    assert done["status"] == "accepted" and done["decided"]["accepted"] == 3
    rows = list(csv.DictReader(io.StringIO(
        c.get(f"{base}/{n}/export", params={"file": "changes.csv"}).content.decode("utf-8-sig"))))
    decided = {row["Status"] for row in rows}
    assert len(decided) == 1 and decided != undecided
    assert c.post(f"{base}/{n}/reject", json={}).status_code == 409
