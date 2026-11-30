"""The Outputs hub (D12): the registry, staleness after a graph change, readiness counts, unconfirmed facts marked
inside every file, and the contractor output profile (columns, units, names, dates)."""
import csv
import io
import json
import re
import zlib
from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient

from projectmodel import outputs as O
from projectmodel import review
from projectmodel.db.blobs import LocalBlobs
from projectmodel.db.store import Edge, Node, Store
from projectmodel.equipment_library import choices
from projectmodel.knowledge_model import load_knowledge_model
from projectmodel.outputs import state as ost
from projectmodel.outputs.profile import PROFILE_DIR, ProfileError, list_profiles, load_profile
from projectmodel.outputs.writers import read_xlsx

P = "demo/documents"
METRIC = "contractor/sample-metric"


@pytest.fixture(scope="module")
def km():
    return load_knowledge_model()


def _node(id, kind, cls, conf, units=None, label=None):
    attrs = {"units": units} if units else {}
    return Node(id, kind, label or id.split(":")[-1], cls, "schedule.pdf", "page 1", "rule", conf, attrs)


def demo_store() -> Store:
    """An air handler (confirmed by the auto-accept rule) and a VAV (proposed), four points, their links."""
    s = Store(":memory:")
    rev = s.start_run(P, "test")
    s.write_source(P, "setup:schedules", rev, [
        _node("eq:AHU-1", "equipment", "AHU", 0.95, label="AHU-1"),
        _node("eq:VAV-1", "equipment", "VAV", 0.6, label="VAV-1"),
        _node("pt:AHU-1/SAT", "point", "Supply_Air_Temperature_Sensor", 0.95, "°F", "SA-T"),
        _node("pt:AHU-1/SF-S", "point", "Fan_Status", 0.95, None, "SF-S"),
        _node("pt:VAV-1/AF", "point", "Supply_Air_Flow_Sensor", 0.6, "cfm", "AF"),
        _node("pt:VAV-1/ZT", "point", "Zone_Air_Temperature_Sensor", 0.95, "°F", "ZN-T"),
    ], [Edge("eq:AHU-1", "hasPoint", "pt:AHU-1/SAT", "schedule.pdf", "page 1", "rule", 0.95),
        Edge("eq:AHU-1", "hasPoint", "pt:AHU-1/SF-S", "schedule.pdf", "page 1", "rule", 0.95),
        Edge("eq:VAV-1", "hasPoint", "pt:VAV-1/AF", "schedule.pdf", "page 1", "rule", 0.95),
        Edge("eq:VAV-1", "hasPoint", "pt:VAV-1/ZT", "schedule.pdf", "page 1", "rule", 0.6),
        Edge("eq:AHU-1", "feeds", "eq:VAV-1", "schedule.pdf", "page 1", "rule", 0.6)])
    return s


@pytest.fixture
def env(tmp_path):
    return demo_store(), LocalBlobs(tmp_path / "blobs")


def proposed_facts(s: Store) -> int:
    return sum(1 for r in [*s.nodes(P), *s.edges(P)] if r["status"] == "proposed")


def card(s, km, oid):
    return next(c for c in O.cards(s, P, km)["outputs"] if c["id"] == oid)


def text_of_pdf(data: bytes) -> str:
    """The page streams of a reportlab PDF, decompressed: enough to find the words it wrote."""
    import base64
    out = []
    for m in re.finditer(rb"(?<!end)stream\r?\n(.*?)endstream", data, re.S):
        raw = m.group(1).strip()
        try:  # reportlab: ASCII85, then Flate
            raw = base64.a85decode(raw.removesuffix(b"~>"))
        except ValueError:
            pass
        try:
            raw = zlib.decompress(raw)
        except zlib.error:
            pass
        out.append(raw.decode("latin-1"))
    return "\n".join(out)


# --------------------------------------------------------------------------------------------- registry

def test_the_outputs_on_main_are_registered_and_none_is_planned():
    ids = {o.id for o in O.outputs()}
    assert {"data_tables", "equipment_list", "brick", "systest", "graphics", "model_cost"} <= ids
    assert {"point_schedule", "io_plan", "controllers_to_order"} <= ids   # D3 (iolist/d12.py)
    assert "niagara_package" in ids                                        # D8 (niagara/d12.py)
    assert O.planned() == []
    for o in O.outputs():
        assert o.depends and o.formats and o.description
        for d in o.depends:  # every facet is one the hub can fingerprint
            ost.facet(demo_store(), P, d)


def test_a_package_that_registers_its_output_replaces_its_planned_card(env, km):
    s, blobs = env

    def build(ctx):
        rows = [{"tag": "AHU-1", "slot": "Drivers", "status": "confirmed"},
                {"tag": "VAV-1", "slot": "Drivers", "status": "proposed"}]
        files = ctx.tables("niagara_tags", [ctx.sheet("niagara_tags", "Niagara tags",
                                                      [("tag", "Tag"), ("slot", "Slot"), ("status", "Status")],
                                                      rows)], formats=("csv",))
        return O.Built(files, unconfirmed=1, total=2)

    O.register(O.Output(id="niagara_tags", title="Niagara tags", package="D8", group="Tool imports",
                        description="test", formats=("csv",), depends=("nodes:point",), build=build))
    try:
        assert O.planned() == []
        page = O.cards(s, P, km)
        assert "planned:D8" not in {c["id"] for c in page["outputs"]}
        c = O.build(s, P, "niagara_tags", km, blobs=blobs)
        assert (c["status"], c["built"]["unconfirmed"], c["built"]["total"]) == ("fresh", 1, 2)
    finally:
        O.unregister("niagara_tags")
    assert O.planned() == []   # D8's real output (niagara_package) still stands for the package


# ------------------------------------------------------------------------------------- readiness, marks

def test_readiness_counts_what_is_still_proposed_and_every_file_marks_it(env, km):
    s, blobs = env
    c = card(s, km, "data_tables")
    assert c["status"] == "not_built"
    assert c["readiness"] == {"unconfirmed": proposed_facts(s), "total": len(s.nodes(P)) + len(s.edges(P))}
    c = O.build(s, P, "data_tables", km, by="ana", blobs=blobs)
    assert c["status"] == "fresh" and c["built"]["unconfirmed"] == proposed_facts(s) > 0
    assert c["built"]["built_by"] == "ana" and c["built"]["revision"] == 1
    names = {f["name"] for f in c["built"]["files"]}
    assert names == {"points.csv", "equipment.csv", "links.csv", "data_tables.xlsx", "point_list.pdf"}

    _, data, _ = O.download(s, P, "data_tables", "points.csv", blobs=blobs)
    rows = list(csv.DictReader(io.StringIO(data.decode("utf-8-sig"))))
    by = {r["Point"]: r for r in rows}
    assert by["AF"]["Status"] == "PROPOSED (not confirmed)"       # its class is proposed
    assert by["ZN-T"]["Status"] == "PROPOSED (not confirmed)"     # its class is sure, its equipment is not
    assert by["SA-T"]["Status"] == "Confirmed"

    _, data, _ = O.download(s, P, "data_tables", "data_tables.xlsx", blobs=blobs)
    book = read_xlsx(data)
    assert list(book) == ["Points", "Equipment", "Links", "About"]
    assert any("still proposed" in r[0] for r in book["About"])
    import zipfile
    sheet = zipfile.ZipFile(io.BytesIO(data)).read("xl/worksheets/sheet1.xml").decode()
    assert sheet.count('s="2"') > 0  # proposed rows are shaded

    _, data, _ = O.download(s, P, "data_tables", "point_list.pdf", blobs=blobs)
    assert data.startswith(b"%PDF") and r"PROPOSED \(not confirmed\)" in text_of_pdf(data)

    name, data, media = O.download(s, P, "data_tables", blobs=blobs)  # every file, in a zip
    assert media == "application/zip" and name.endswith(".zip") and len(zipfile.ZipFile(io.BytesIO(data)).namelist()) == 5


def test_brick_export_marks_proposed_facts_and_ships_a_confirmed_only_file(env, km):
    s, blobs = env
    c = O.build(s, P, "brick", km, blobs=blobs)
    assert c["built"]["unconfirmed"] == proposed_facts(s)
    ttl = O.download(s, P, "brick", "brick.ttl", blobs=blobs)[1].decode()
    assert f"# {proposed_facts(s)} of" in ttl and '"proposed"' in ttl
    only = O.download(s, P, "brick", "brick.confirmed.ttl", blobs=blobs)[1].decode()
    assert "VAV-1" not in only.split("\n", 1)[1] or '"proposed"' not in only
    assert '"proposed"' not in only


def test_equipment_list_reads_the_library_choices(env, km):
    s, blobs = env
    O.build(s, P, "equipment_list", km, blobs=blobs)
    choices.decide(s, P, "AHU-1", manufacturer="Trane", model="M-Series", entry=None, by="ana")
    c = card(s, km, "equipment_list")
    assert c["status"] == "stale" and c["stale_because"] == ["make and model"]
    O.build(s, P, "equipment_list", km, blobs=blobs)
    rows = list(csv.DictReader(io.StringIO(O.download(s, P, "equipment_list", "equipment_list.csv",
                                                      blobs=blobs)[1].decode("utf-8-sig"))))
    ahu = next(r for r in rows if r["Tag"] == "AHU-1")
    assert (ahu["Manufacturer"], ahu["Model"], ahu["Make and model"]) == ("Trane", "M-Series", "Confirmed")


# ---------------------------------------------------------------------------------------------- staleness

def test_a_graph_change_marks_only_the_outputs_that_read_it_stale_and_a_rebuild_clears_it(env, km):
    s, blobs = env
    for oid in ("data_tables", "equipment_list", "model_cost"):
        O.build(s, P, oid, km, blobs=blobs)
    assert {c["id"]: c["status"] for c in O.cards(s, P, km)["outputs"]
            if c["id"] in ("data_tables", "equipment_list", "model_cost")} == dict.fromkeys(
        ("data_tables", "equipment_list", "model_cost"), "fresh")

    before = card(s, km, "data_tables")["readiness"]["unconfirmed"]
    review.accept(s, P, ["pt:VAV-1/AF"], "ana")  # a person confirms one point's class
    c = card(s, km, "data_tables")
    assert c["status"] == "stale" and c["stale_because"] == ["points"]
    assert c["readiness"]["unconfirmed"] == before - 1          # live readiness follows the graph
    assert c["built"]["unconfirmed"] == before                 # the file still holds what it was built with
    assert card(s, km, "equipment_list")["status"] == "fresh"  # it reads no points
    assert card(s, km, "model_cost")["status"] == "fresh"

    s.log_llm_call(P, 1, "vertex", "claude-opus-5-5", "q", "a", 0.12, 1.5, job="point_class")
    assert card(s, km, "model_cost")["stale_because"] == ["model calls"]

    done = O.rebuild_stale(s, P, km, by="auto", blobs=blobs)
    assert sorted(done["built"]) == ["data_tables", "model_cost"] and not done["failed"]
    page = O.cards(s, P, km)
    assert page["counts"]["stale"] == 0
    assert card(s, km, "data_tables")["built"]["unconfirmed"] == before - 1


def test_a_build_failure_is_kept_on_the_card_and_the_last_good_files_stay(env, km, monkeypatch):
    s, blobs = env
    O.build(s, P, "model_cost", km, blobs=blobs)
    out = O.get("model_cost")
    monkeypatch.setattr(out, "build", lambda ctx: (_ for _ in ()).throw(RuntimeError("boom")))
    with pytest.raises(RuntimeError):
        O.build(s, P, "model_cost", km, blobs=blobs)
    c = card(s, km, "model_cost")
    assert "boom" in c["error"] and c["built"]["files"]
    assert O.download(s, P, "model_cost", "model_cost.csv", blobs=blobs)[1]


def test_unavailable_outputs_say_why(env, km):
    s, _ = env
    c = card(s, km, "systest")
    assert c["status"] == "unavailable" and "guided setup" in c["unavailable"]
    with pytest.raises(O.OutputUnavailable):
        O.build(s, P, "systest", km)


# -------------------------------------------------------------------------------------------------- profile

def test_every_profile_on_disk_loads_and_neutral_comes_first():
    ps = list_profiles()
    assert ps[0].scope == "neutral" and {"contractor/ozark-valley-controls", METRIC} <= {p.scope for p in ps}
    ovc = load_profile("contractor/ozark-valley-controls")
    assert ovc.logo_path() is not None and ovc.units == "IP"


def test_a_project_uses_its_contractor_profile_else_neutral():
    assert O.profile_for("troop-d/documents").scope == "contractor/ozark-valley-controls"  # conventions/projects.yaml
    assert O.profile_for("alpha/names_paths").scope == "neutral"
    assert O.profile_for(P).scope == "neutral"


def test_a_profile_changes_columns_units_names_and_dates_of_csv_excel_and_pdf(env, km):
    s, blobs = env
    O.save_settings(s, P, profile=METRIC)
    c = O.build(s, P, "data_tables", km, blobs=blobs)
    downloads = {f["name"]: f["download"] for f in c["built"]["files"]}
    assert re.fullmatch(r"points_demo_\d\d\.\d\d\.\d{4}\.csv", downloads["points.csv"])  # {output}_{site}_{date}

    rows = list(csv.DictReader(io.StringIO(O.download(s, P, "data_tables", "points.csv", blobs=blobs)[1]
                                           .decode("utf-8-sig"))))
    assert list(rows[0]) == ["Anlage", "Datenpunkt", "Beschreibung", "Klasse", "Einheit", "Prüfstatus"]
    by = {r["Datenpunkt"]: r for r in rows}
    assert (by["SA-T"]["Einheit"], by["AF"]["Einheit"]) == ("°C", "L/s")  # SI
    assert by["AF"]["Prüfstatus"] == "NICHT BESTÄTIGT"

    book = read_xlsx(O.download(s, P, "data_tables", "data_tables.xlsx", blobs=blobs)[1])
    assert book["Points"][0] == ["Anlage", "Datenpunkt", "Beschreibung", "Klasse", "Einheit", "Prüfstatus"]
    assert "L/s" in [r[4] for r in book["Points"][1:]]
    assert any(r[:2] == ["Units", "SI (metric)"] for r in book["About"])

    pdf = text_of_pdf(O.download(s, P, "data_tables", "point_list.pdf", blobs=blobs)[1])
    assert "Datenpunkt" in pdf and "L/s" in pdf and "Beispiel" in pdf  # columns, units, title block

    cost = O.build(s, P, "model_cost", km, blobs=blobs)
    head = O.download(s, P, "model_cost", "model_cost.csv", blobs=blobs)[1].decode("utf-8-sig").splitlines()[0]
    assert head == "Aufteilung,Posten,Aufrufe,Kosten (EUR),Sekunden"
    assert cost["built"]["unconfirmed"] == 0

    # the neutral profile: source units, plain names
    O.save_settings(s, P, profile="neutral")
    O.build(s, P, "data_tables", km, blobs=blobs)
    rows = list(csv.DictReader(io.StringIO(O.download(s, P, "data_tables", "points.csv", blobs=blobs)[1]
                                           .decode("utf-8-sig"))))
    assert {r["Point"]: r["Units"] for r in rows}["AF"] == "cfm"


def test_changing_the_profile_marks_profile_aware_outputs_stale(env, km):
    s, blobs = env
    O.build(s, P, "data_tables", km, blobs=blobs)
    O.build(s, P, "brick", km, blobs=blobs)
    O.save_settings(s, P, profile=METRIC)
    assert card(s, km, "data_tables")["stale_because"] == ["the contractor profile"]
    assert card(s, km, "brick")["status"] == "fresh"  # Brick is the same whatever the contractor
    O.save_settings(s, P, profile="")  # back to the project's own
    assert card(s, km, "data_tables")["status"] == "fresh"


def test_a_profile_can_rename_the_status_column_but_never_drop_it(tmp_path):
    (tmp_path / "contractor").mkdir()
    (tmp_path / "contractor" / "x.yaml").write_text(yaml.safe_dump({
        "scope": "contractor/x", "units": "SI", "columns": {"points": [{"key": "label", "label": "Name"}]}}))
    p = load_profile("contractor/x", tmp_path)
    assert p.columns("points", [("label", "Point"), ("status", "Status")]) == [("label", "Name"),
                                                                                ("status", "Status")]


@pytest.mark.parametrize("bad, words", [({"units": "metric"}, "units"), ({"scope": "contractor/y"}, "scope"),
                                        ({"colour": 1}, "unknown key"), ({"file_name": "{nope}"}, "placeholder"),
                                        ({"columns": {"points": ["label"]}}, "columns.points")])
def test_a_bad_profile_names_the_file_and_the_key(tmp_path, bad, words):
    (tmp_path / "contractor").mkdir()
    (tmp_path / "contractor" / "x.yaml").write_text(yaml.safe_dump({"scope": "contractor/x"} | bad))
    with pytest.raises(ProfileError, match=words):
        load_profile("contractor/x", tmp_path)
    with pytest.raises(ProfileError):
        load_profile("../../etc/passwd", tmp_path)


def test_an_unknown_profile_cannot_be_chosen(env):
    s, _ = env
    with pytest.raises(ProfileError):
        O.save_settings(s, P, profile="contractor/nobody")


# ------------------------------------------------------------------------------------------------------ API

@pytest.fixture
def client(tmp_path, monkeypatch):
    from projectmodel.api.main import create_app
    db = tmp_path / "kg.sqlite"
    src = demo_store()
    disk = Store(db)
    src.conn.backup(disk.conn)
    disk.conn.close()
    monkeypatch.setattr(ost, "get_blobs", lambda: LocalBlobs(tmp_path / "blobs"))
    with TestClient(create_app(db, seed=False, serve_web=False)) as c:
        yield c


def test_api_lists_builds_downloads_and_switches_profile(client):
    base = "/api/projects/demo/documents/outputs"
    page = client.get(base).json()
    assert {c["id"] for c in page["outputs"]} >= {"data_tables", "point_schedule", "niagara_package"}
    assert page["profile"]["scope"] == "neutral" and page["settings"] == {"profile": None, "auto_rebuild": False}

    c = client.post(f"{base}/data_tables/build").json()
    assert c["status"] == "fresh" and c["built"]["unconfirmed"] > 0
    r = client.get(f"{base}/data_tables/download", params={"file": "points.csv"})
    assert r.status_code == 200 and "attachment" in r.headers["content-disposition"]
    assert "PROPOSED (not confirmed)" in r.content.decode("utf-8-sig")
    assert client.get(f"{base}/data_tables/download").headers["content-type"] == "application/zip"
    assert client.post(f"{base}/systest/build").status_code == 409
    assert client.post(f"{base}/nothing/build").status_code == 404

    prev = client.get(f"{base}/profile/preview", params={"profile": METRIC}).json()
    assert prev["columns"][:2] == ["Anlage", "Datenpunkt"] and any(r["proposed"] for r in prev["rows"])
    assert prev["file_names"][0].startswith("points_demo_")

    page = client.patch(f"{base}/settings", json={"profile": METRIC, "auto_rebuild": True}).json()
    assert page["profile"]["scope"] == METRIC and page["settings"]["auto_rebuild"] is True
    assert next(c for c in page["outputs"] if c["id"] == "data_tables")["status"] == "stale"
    assert client.patch(f"{base}/settings", json={"profile": "contractor/nobody"}).status_code == 400
    done = client.post(f"{base}/rebuild", json={"stale_only": True}).json()
    assert done["built"] == ["data_tables"] and done["counts"]["stale"] == 0
    assert {p["scope"] for p in client.get("/api/outputs/profiles").json()["profiles"]} >= {"neutral", METRIC}


# --------------------------------------------------------------------------------------- Troop D (slow)

@pytest.fixture(scope="module")
def troop_d(tmp_path_factory):
    from projectmodel.intake import state, steps
    from projectmodel.intake.publish import publish
    if not steps.TEST_PACKAGE.exists():
        pytest.skip("test package missing")
    root = tmp_path_factory.mktemp("outputs_td")
    mp = pytest.MonkeyPatch()
    mp.setattr(state, "INTAKE_DIR", root / "intake")
    it = state.Intake.create("Troop D", root=root / "intake", test=True)
    for st in steps.STEPS[:-1]:
        it.add_file(st.id, st.test_file, (steps.TEST_PACKAGE / st.test_file).read_bytes())
        steps.run(it, st.id, lambda m: None)
    s = Store(":memory:")
    project = publish(it, s)
    yield s, project, LocalBlobs(root / "blobs")
    mp.undo()


def test_troop_d_system_test_and_graphics_build_with_their_unconfirmed_facts_marked(troop_d, km):
    s, project, blobs = troop_d
    assert O.profile_for(project).scope == "contractor/ozark-valley-controls"
    c = O.build(s, project, "systest", km, blobs=blobs)
    assert c["status"] == "fresh" and {f["name"] for f in c["built"]["files"]} == {"systest.json", "systest.csv",
                                                                                  "systest.pdf"}
    res = json.loads(O.download(s, project, "systest", "systest.json", blobs=blobs)[1])
    assert res["unconfirmed"]["count"] == c["built"]["unconfirmed"]
    assert all(c["download"].startswith("OVC_troop-d_systest_") for c in c["built"]["files"])

    g = O.build(s, project, "graphics", km, blobs=blobs)
    names = {f["name"] for f in g["built"]["files"]}
    assert {"water_side.svg", "air_side.svg", "plant_view.html"} <= names and any(n.startswith("floor_") for n in names)
    svg = O.download(s, project, "graphics", "water_side.svg", blobs=blobs)[1].decode()
    assert ("still PROPOSED" in svg) == (g["built"]["unconfirmed"] > 0) and "graph revision" in svg

    d = O.build(s, project, "data_tables", km, blobs=blobs)
    head = O.download(s, project, "data_tables", "points.csv", blobs=blobs)[1].decode("utf-8-sig").splitlines()[0]
    assert head == "Equip Tag,Point Name,Point Description,Point Type,Eng Units,Reference,Review"
    assert d["built"]["unconfirmed"] == sum(1 for r in [*s.nodes(project, "point"), *s.nodes(project, "equipment"),
                                                         *s.edges(project)] if r["status"] == "proposed")


def test_the_live_count_on_each_card_matches_the_count_inside_its_files(troop_d, km):
    s, project, blobs = troop_d
    for oid in ("data_tables", "equipment_list", "systest", "graphics", "model_cost"):
        c = O.build(s, project, oid, km, blobs=blobs)
        assert c["readiness"] == {"unconfirmed": c["built"]["unconfirmed"], "total": c["built"]["total"]}, oid
    # confirming one point the system test reads lowers its live count by one, and makes it stale
    c = next(x for x in O.cards(s, project, km)["outputs"] if x["id"] == "systest")
    rec = ost.record(s, project, "systest")
    pid = next((i for i in rec["facts"] if any(r["id"] == i and r["status"] == "proposed" for r in s.nodes(project))),
               None)
    if pid:
        review.accept(s, project, [pid], "ana")
        after = next(x for x in O.cards(s, project, km)["outputs"] if x["id"] == "systest")
        assert after["readiness"]["unconfirmed"] == c["readiness"]["unconfirmed"] - 1
        assert after["status"] == "stale" and {"points", "equipment"} & set(after["stale_because"])
