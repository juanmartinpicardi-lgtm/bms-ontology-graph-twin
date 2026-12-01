"""D8, Niagara output and write-back (src/projectmodel/niagara/): offline, no Workbench, no model call.

The checks plan-delivery §6.7 asks for, on the dev sets only:
- the real reference stations (data/raw/niagara/, SOURCES.md) read and write back to the same tree and graph;
- Troop D's confirmed points give a step 1 tag file and a step 2 station .bog that unzip and parse, use only types
  Niagara ships, carry every confirmed point and tag, and read back as the same graph;
- a write-back into a copy of an existing station shows its diff, needs the previewed hash, changes nothing but tags,
  never touches the original, is logged (what, where, when, who) and can be undone;
- steps 3 and 4 on Troop D (logic from its sequences) and on the real nhaystack station: the logic .bog unzips and
  parses, every link joins existing slots, reading it back gives the same logic, the station is otherwise unchanged,
  every block cites the statement it came from; the graphics bind only ords the station holds.
"""
import io
import json
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from projectmodel import review
from projectmodel.adapters.niagara import read_station
from projectmodel.db import blobs
from projectmodel.db.store import Store
from projectmodel.iolist import project
from projectmodel.knowledge_model import load_knowledge_model
from projectmodel.niagara import bog, checks, fixtures, package, skeleton, tags
from projectmodel.niagara import writeback as wb
from projectmodel.niagara.model import station_graph, without_tags

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data/raw/niagara/nhaystack"
REFERENCE = sorted(p for p in RAW.rglob("*") if p.suffix in (".bog", ".xml", ".ntpl"))
P = "troop_d/documents"


@pytest.fixture(scope="module")
def km():
    return load_knowledge_model()


@pytest.fixture(scope="module")
def doc(tmp_path_factory):
    """Troop D's point schedule and I/O plan, built offline (rules + the saved model answers), as D3's tests do."""
    mp = pytest.MonkeyPatch()
    mp.setattr(blobs, "get_blobs", lambda: blobs.LocalBlobs(tmp_path_factory.mktemp("iolist")))
    try:
        yield project.build(P, use_ai=False)
    finally:
        mp.undo()


@pytest.fixture(scope="module")
def pk(doc, km):
    return package.build(doc, km)


@pytest.fixture(scope="module")
def troop_site():
    """Troop D's sequences read from its test package with the setup's rules (no model), as the system test reads
    them: what step 3 turns into logic."""
    from projectmodel.niagara.wiresheet import site_from_package
    return site_from_package(ROOT / "test_packages/troop_d")


@pytest.fixture(scope="module")
def troop_host(doc, pk):
    from projectmodel.niagara import host as H
    return H.from_skeleton(pk["station"], doc)


@pytest.fixture(scope="module")
def troop_logic(troop_host, troop_site, km):
    from projectmodel.niagara import wiresheet as W
    return W.build(troop_host, W.targets_from_site(*troop_site), km)


@pytest.fixture(scope="module")
def nh_host(km):
    """The real nhaystack station, mapped as an uploaded station is, its classified points confirmed."""
    from projectmodel.niagara import host as H
    r, m = bog.read(RAW / "templates/nhaystack_simple.ntpl")
    return H.mapped(km, "nhaystack_simple", bog.write(r, m))


@pytest.fixture()
def tmp_blobs(tmp_path, monkeypatch):
    monkeypatch.setattr(blobs, "get_blobs", lambda: blobs.LocalBlobs(tmp_path / "blobs"))
    return tmp_path


# ----------------------------------------------------------------------------------- the format, on real stations

def test_reference_stations_are_present_and_recorded():
    assert len(REFERENCE) == 8
    sources = (ROOT / "data/raw/SOURCES.md").read_text()
    for p in REFERENCE:
        assert str(p.relative_to(ROOT / "data/raw")) in sources
    assert "Reflow demo station" in sources and "sign-in" in sources


@pytest.mark.parametrize("path", REFERENCE, ids=lambda p: p.name)
def test_a_real_station_round_trips(path):
    root, meta = bog.read(path)
    data = bog.write(root, meta)
    rep = checks.check_bog(data, strict=False)
    assert rep["checks"][0]["ok"]                                       # unzips, parses
    root2, meta2 = bog.read(data)
    assert bog.same_tree(root, root2) == [] and meta2 == meta            # same tree, attribute for attribute
    assert station_graph(root2) == station_graph(root)                   # same graph
    assert bog.read(bog.write(root2, meta2))[0] == root2                 # stable
    # the only modules outside Niagara's own are the nhaystack module and its test services
    others = {p.split("comes from module ")[1].split(",")[0] for p in checks.type_problems(root, strict=False)}
    assert others <= {"nhaystack", "J2Services"}


def test_slot_names_escape_as_niagara_does():
    assert bog.escape("hs:equip") == "hs$3aequip"
    assert bog.escape("AHU-1") == "AHU$2d1" and bog.escape("1st") == "$31st"
    assert bog.unescape("$25lexicon$28bajaui$3adialog$2eyes$29$25") == "%lexicon(bajaui:dialog.yes)%"
    for s in ("ZN-T", "°F", "a b/c", "ünïcode ✓"):
        assert bog.unescape(bog.escape(s)) == s


def test_tags_come_from_niagaras_own_haystack_dictionary(km):
    vocab = tags.haystack_dictionary()
    assert len(vocab) == 152 and {"discharge", "air", "temp", "sensor", "sp", "cmd", "equip", "vav"} <= vocab
    t = tags.Tagger(km)
    assert t.haystack("Discharge_Air_Temperature_Sensor") == ["discharge", "air", "temp", "sensor", "point"]
    assert set(t.haystack("Occupied_Cooling_Zone_Air_Temperature_Setpoint")) == {"occupied", "cooling", "zone", "air",
                                                                                  "temp", "sp", "point"}
    assert t.equipment("VAV") == {"hs:equip": "M", "hs:vav": "M", "brick:class": "VAV"}
    for cls in km.by_kind("point"):
        hs = t.haystack(cls)
        assert "point" in hs and set(hs) <= vocab
        assert sum(k in hs for k in ("sensor", "sp", "cmd")) <= 1, cls
    rules = tags.rules()
    for cls in [*rules["classes"], *rules["equipment"]]:
        assert cls in km.classes, f"tagging.yaml names {cls}, not a class of the knowledge model"
    for r in [*skeleton.extension_rules()["history"], *skeleton.extension_rules()["alarm"]]:
        assert r["class"] in km.classes, f"extensions.yaml names {r['class']}"


# ------------------------------------------------------------------------------------- step 2: Troop D's station

def test_troop_d_station_passes_every_check(doc, pk):
    confirmed = [r for r in doc["rows"] if r["status"] == "confirmed"]
    proposed = [r for r in doc["rows"] if r["status"] == "proposed"]
    rep = pk["checks"]
    assert rep["ok"], [c for c in rep["checks"] if not c["ok"]]
    assert [c["id"] for c in rep["checks"]] == ["parse", "types", "present", "roundtrip"]
    assert rep["points"] == len(confirmed) == 722
    st = pk["station"]
    assert len(st.left_out) == len(proposed) == 126            # unconfirmed points are left out, and listed
    got = station_graph(bog.read(pk["bog"])[0])
    ids = {p["tags"]["pm:id"] for p in got["points"].values()}
    assert ids == {r["id"] for r in confirmed}                  # every confirmed point is in, by our id
    # the shape an integrator expects: trunks, a device per controller, a folder per unit
    assert sorted({d["trunk"] for d in st.devices}) == ["MSTP_1", "MSTP_2", "MSTP_3"]
    assert len(got["devices"]) == 67                           # 65 network devices + the two chillers' own cards
    units = {e["unit"] for e in st.equipment}
    assert {"AHU01", "VAV01", "FVAV18", "VAVE19", "CHW-PLANT", "CWP01"} <= units
    ahu = [p for p in got["points"].values() if p["tags"].get("pm:id", "").startswith("AHU")]
    assert {p["device"].rsplit("/", 1)[1] for p in ahu} == {"AHU01_C"}   # the IOMs' points are on their controller
    zone = next(p for p in got["points"].values() if p["tags"].get("brick:class") == "Zone_Air_Temperature_Sensor")
    assert zone["type"] == "control:NumericPoint" and zone["proxy"] == "bacnet:BacnetNumericProxyExt"
    assert zone["object"].startswith("analogInput:") and zone["units"] == "°F"
    assert zone["history"] == {"type": "NumericIntervalHistoryExt", "interval": "900000"}
    assert zone["alarm"]["algorithm"] == "OutOfRangeAlgorithm" and (zone["alarm"]["low"], zone["alarm"]["high"]) == \
        ("60.0", "85.0")
    assert all(p["writable"] for p in got["points"].values() if p["object"].split(":")[0] in
               ("analogOutput", "binaryOutput"))


def test_the_station_xml_looks_like_workbenchs(pk):
    with zipfile.ZipFile(io.BytesIO(pk["bog"])) as z:
        assert z.namelist() == ["file.xml"]
        xml = z.read("file.xml").decode()
    assert xml.startswith('<?xml version="1.0" encoding="UTF-8"?>\n<bajaObjectGraph version="4.0"')
    assert '<p h="1" m="b=baja" t="b:Station">' in xml
    assert xml.count('m="bac=bacnet"') == 1 and xml.count('m="c=control"') == 1   # each module declared once
    assert '<p n="hs$3azone" f="m" t="b:Marker" v="M"/>' in xml
    assert "<!-- /Drivers/BacnetNetwork/MSTP_1 -->" in xml


def test_the_checks_catch_a_broken_file(pk):
    st = pk["station"]
    assert not checks.check_bog(b"not a zip", st.expected)["ok"]
    root, meta = bog.read(pk["bog"])
    # a tag lost
    p = next(c for _, c in root.walk() if c.child("hs:zone") is not None)
    p.children = [k for k in p.children if k.name != "hs:zone"]
    rep = checks.check_bog(bog.write(root, meta), st.expected)
    assert [c["id"] for c in rep["checks"] if not c["ok"]] == ["present", "roundtrip"]
    # a type Niagara does not ship
    root, meta = bog.read(pk["bog"])
    next(c for _, c in root.walk() if c.type == "control:NumericPoint").type = "control:MadeUpPoint"
    rep = checks.check_bog(bog.write(root, meta), st.expected)
    assert not next(c for c in rep["checks"] if c["id"] == "types")["ok"]
    # a point missing
    root, meta = bog.read(pk["bog"])
    folder = next(c for _, c in root.walk() if c.type == "bacnet:BacnetPointFolder")
    folder.children = [k for k in folder.children if not (k.type or "").startswith("control:")][:0] + \
        [k for k in folder.children if not (k.type or "").startswith("control:")]
    assert not checks.check_bog(bog.write(root, meta), st.expected)["ok"]


def test_proposed_points_can_go_in_marked(doc, km):
    st = skeleton.build(doc, km, include_proposed=True)
    rep = checks.check_bog(st.data, st.expected)
    assert rep["ok"] and rep["points"] == 722 + 126 - len(st.left_out)
    marked = [p for p in station_graph(bog.read(st.data)[0])["points"].values() if p["tags"].get("pm:status")]
    assert len(marked) == 126 - len(st.left_out) and {p["tags"]["pm:status"] for p in marked} == {"proposed"}


# --------------------------------------------------------------------------------------- step 1: Troop D's tag file

def test_troop_d_tag_file(pk, doc):
    rows = pk["tag_rows"]
    pts = [r for r in rows if r["kind"] == "point"]
    assert len(pts) == 722 + 126
    for r in pts:
        if r["status"] == "confirmed":
            assert r["ord"].startswith("station:|slot:/Drivers/BacnetNetwork/") and "hs:point" in r["haystack"]
            assert r["brick"]
        else:
            assert r["status"] == "proposed" and r["ord"] == ""   # marked, and not in the station
    assert pk["unconfirmed"] == 126 and pk["total"] == 848
    eq = [r for r in rows if r["kind"] == "equipment"]
    assert len(eq) == 68 and all("hs:equip" in r["haystack"] for r in eq)


# -------------------------------------------------------------------------- the adapter: a station -> raw records

def test_adapter_reads_a_station(pk):
    recs = read_station(pk["bog"], "troop_d.bog")
    assert len(recs) == 722 and len({r.source_id for r in recs}) == 722
    r = next(r for r in recs if r.name == "ZN_T" and r.path == "VAV01")
    assert (r.source_system, r.kind, r.units, r.object_id) == ("niagara", "numeric", "°F", "analogInput:1")
    assert r.extra["tags"]["brick:class"] == "Zone_Air_Temperature_Sensor" and r.extra["trunk"] == "MSTP_1"
    real = read_station(RAW / "templates/nhaystack_simple.ntpl")
    assert {x.name for x in real} >= {"SineWave1", "BooleanWritable"} and all(x.path for x in real)


# ------------------------------------------------------------------- write-back into a copy of an existing station

OWNER = ROOT / "test_packages/troop_d/5_bms_export.csv"


def test_write_back_shows_its_diff_is_confirmed_logged_and_undone(tmp_blobs, km):
    st = Store(":memory:")
    data = fixtures.from_bms_export(OWNER)
    rec = wb.register(st, km, "troop_d", "owner.bog", data, person="ana@example.com", source="fixture")
    assert rec["points"] == 847 and rec["project"] == "troop_d/station-owner"

    p = wb.preview(st, km, "troop_d", "owner")
    assert p["summary"]["tags"] > 500 and p["summary"]["points"] > 100   # what the mapper confirmed on its own
    assert p["summary"]["skipped"] > 0 and set(p["summary"]["skipped_by_reason"]) == {
        "not confirmed yet: review it first"}
    assert all(tags.managed(c["tag"]) and c["op"] in ("add", "change") for c in p["changes"])
    assert wb.copy("troop_d", "owner") is None and wb.history(st, "troop_d") == []   # a preview writes nothing

    with pytest.raises(wb.WriteBackError, match="preview again"):
        wb.apply(st, km, "troop_d", "owner", "not-the-hash", person="ana@example.com")
    with pytest.raises(wb.WriteBackError, match="name of the person"):
        wb.apply(st, km, "troop_d", "owner", p["hash"], person="")
    w = wb.apply(st, km, "troop_d", "owner", p["hash"], person="ana@example.com")

    assert wb.original("troop_d", "owner") == data                    # the original is never written
    cp = wb.copy("troop_d", "owner")
    assert wb.sha(cp) == w["after_sha"] and w["before_sha"] == wb.sha(data)
    a, b = bog.read(data)[0], bog.read(cp)[0]
    assert bog.same_tree(without_tags(a), without_tags(b)) == []      # nothing but tags changed
    got = station_graph(b)["points"]
    for c in p["changes"]:
        if c["what"] == "point":
            assert got[c["path"]]["tags"][c["tag"]] == c["new"]       # every previewed tag is in the copy
    log = wb.history(st, "troop_d", with_sent=True)
    assert len(log) == 1 and log[0]["person"] == "ana@example.com" and log[0]["target"].endswith("owner/copy.bog")
    assert log[0]["sent"] == p["changes"] and log[0]["at"] and log[0]["diff_hash"] == p["hash"]

    # reviewing more points makes a second write; undo goes newest first and gives back the exact bytes
    ids = [n["id"] for n in st.nodes(rec["project"], "point") if n["status"] == "proposed" and n["class"]][:20]
    review.accept(st, rec["project"], ids, "ana@example.com")
    p2 = wb.preview(st, km, "troop_d", "owner")
    assert p2["summary"]["points"] == 20 and p2["copy_exists"]
    w2 = wb.apply(st, km, "troop_d", "owner", p2["hash"], person="ben@example.com")
    with pytest.raises(wb.WriteBackError, match="latest write first"):
        wb.undo(st, "troop_d", "owner", w["id"], person="ana@example.com")
    wb.undo(st, "troop_d", "owner", w2["id"], person="ana@example.com")
    assert wb.copy("troop_d", "owner") == cp
    u = wb.undo(st, "troop_d", "owner", w["id"], person="ana@example.com")
    assert wb.copy("troop_d", "owner") == data and u["undoes"] == w["id"]
    log = wb.history(st, "troop_d")
    assert [(r["action"], r["person"]) for r in log] == [("undo", "ana@example.com"), ("undo", "ana@example.com"),
                                                        ("write", "ben@example.com"), ("write", "ana@example.com")]
    assert all(r["undone_by"] for r in log if r["action"] == "write")
    with pytest.raises(wb.WriteBackError, match="no write to undo"):
        wb.undo(st, "troop_d", "owner", w["id"], person="ana@example.com")


def test_write_back_into_a_copy_of_a_real_station(tmp_blobs, km):
    """The reference station (in place of the Reflow demo): its points are read, classified, reviewed by a person,
    and the tags go into a copy, nothing else changing."""
    st = Store(":memory:")
    data = (RAW / "templates/nhaystack_simple.ntpl").read_bytes()
    rec = wb.register(st, km, "nhaystack", "nhaystack_simple.ntpl", data, person="ana@example.com", source="nhaystack")
    nodes = st.nodes(rec["project"], "point")
    assert rec["points"] == len(nodes) >= 6
    sw1 = next(n["id"] for n in nodes if n["id"].endswith("/Equip1/SineWave1"))
    assert wb.preview(st, km, "nhaystack", "nhaystack_simple")["summary"]["tags"] == 0   # nothing confirmed yet
    review.fix_class(st, km, rec["project"], [sw1], "Discharge_Air_Temperature_Sensor", "ana@example.com")
    p = wb.preview(st, km, "nhaystack", "nhaystack_simple")
    assert {c["path"] for c in p["changes"]} == {sw1[3:]} and p["summary"]["skipped"] == len(nodes) - 1
    wb.apply(st, km, "nhaystack", "nhaystack_simple", p["hash"], person="ana@example.com")
    before, _ = bog.read(data)
    after, _ = bog.read(wb.copy("nhaystack", "nhaystack_simple"))
    assert bog.same_tree(without_tags(before, lambda t: not tags.managed(t)),
                         without_tags(after, lambda t: not tags.managed(t))) == []
    sw = station_graph(after)["points"][sw1[3:]]
    assert sw["tags"]["brick:class"] == "Discharge_Air_Temperature_Sensor" and sw["tags"]["hs:discharge"] == "M"
    assert wb.original("nhaystack", "nhaystack_simple") == data


def test_a_station_name_cannot_be_reused_for_other_bytes(tmp_blobs, km):
    st = Store(":memory:")
    real = (RAW / "nhaystack_jace1__config.bog").read_bytes()
    wb.register(st, km, "s", "j.bog", real, person="a")
    wb.register(st, km, "s", "j.bog", real, person="a")       # the same file again: fine
    with pytest.raises(wb.WriteBackError, match="another name"):
        wb.register(st, km, "s", "j.bog", (RAW / "nhaystack_jace2__config.bog").read_bytes(), person="a")
    with pytest.raises(bog.BogError):
        wb.register(st, km, "s", "x.bog", b"PK\x03\x04 broken", person="a")


# ----------------------------------------------------------------------------------- the API and the Outputs hub

def test_api_preview_confirm_log_undo(tmp_blobs, tmp_path, doc, monkeypatch):
    from projectmodel.api.main import create_app
    from projectmodel.iolist import project as io
    monkeypatch.setattr(io, "load", lambda p: doc)
    monkeypatch.setattr("projectmodel.api.niagara.load", lambda p: doc)
    db = tmp_path / "kg.sqlite"
    Store(db).conn.close()
    base = f"/api/projects/{P}/niagara"
    with TestClient(create_app(db, seed=False, serve_web=False)) as c:
        page = c.get(base).json()
        assert page["package"]["checks"]["ok"] and page["package"]["points"] == 722
        assert page["package"]["left_out"] == 126 and page["stations"] == [] and page["history"] == []
        st = c.post(f"{base}/stations/example", json={"which": "troop_d_owner"}).json()
        assert st["points"] == 847
        p = c.get(f"{base}/stations/{st['name']}/preview").json()
        assert p["summary"]["tags"] > 0
        r = c.post(f"{base}/stations/{st['name']}/apply", json={"hash": p["hash"]})
        assert r.status_code == 400 and "confirm" in r.json()["detail"]         # never without confirm
        r = c.post(f"{base}/stations/{st['name']}/apply", json={"hash": "stale", "confirm": True})
        assert r.status_code == 409
        w = c.post(f"{base}/stations/{st['name']}/apply", json={"hash": p["hash"], "confirm": True}).json()
        assert w["person"] == "dev@localhost" and w["changes"] == p["summary"]["tags"]
        d = c.get(f"{base}/stations/{st['name']}/download", params={"which": "copy"})
        assert d.status_code == 200 and wb.sha(d.content) == w["after_sha"]
        h = c.get(f"{base}/history").json()
        assert h[0]["id"] == w["id"] and len(h[0]["sent"]) == w["changes"]
        u = c.post(f"{base}/stations/{st['name']}/undo", json={"write_id": w["id"]}).json()
        assert u["action"] == "undo"
        d = c.get(f"{base}/stations/{st['name']}/download", params={"which": "copy"})
        assert d.content == c.get(f"{base}/stations/{st['name']}/download", params={"which": "original"}).content


def test_the_outputs_hub_builds_the_niagara_package(tmp_blobs, doc, km, monkeypatch):
    from projectmodel import outputs as O
    from projectmodel.niagara import d12
    from projectmodel.outputs import state as ost
    monkeypatch.setattr(d12, "load", lambda p: doc)
    s = Store(":memory:")
    o = O.get("niagara_package")
    assert (o.package, o.group) == ("D8", "Tool imports") and "D8" not in {p.package for p in O.planned()}
    c = ost.build(s, P, "niagara_package", km, blobs=blobs.LocalBlobs(tmp_blobs / "out"))
    assert c["status"] == "fresh" and (c["built"]["unconfirmed"], c["built"]["total"]) == (126, 848)
    names = {f["name"] for f in c["built"]["files"]}
    assert {"troop_d_station.bog", "niagara_tags.csv", "niagara_points.csv", "niagara_checks.json"} <= names
    assert any("left out of the station" in n for n in c["built"]["notes"])


def test_the_colleague_test_pack_builds(tmp_blobs, doc, km, troop_site):
    from projectmodel.niagara import testpack
    out = tmp_blobs / "pack"
    s = testpack.build(doc, km, out, logic_site=troop_site)
    names = {p.name for p in (out / "files").iterdir()}
    assert {"troop_d_station.bog", "troop_d_tags.csv", "troop_d_points.csv", "troop_d_folder_counts.csv",
            "checks.json"} <= names
    for st in ("owner_station", "nhaystack_simple"):
        assert {f"writeback_{st}_original.bog", f"writeback_{st}_tagged_copy.bog", f"writeback_{st}_diff.csv"} <= names
        a = bog.read(out / "files" / f"writeback_{st}_original.bog")[0]
        b = bog.read(out / "files" / f"writeback_{st}_tagged_copy.bog")[0]
        assert bog.same_tree(without_tags(a), without_tags(b)) == []  # the copy differs only by tags
        assert s["writeback"][st]["tags"] > 0
    assert s["checks_ok"] and s["points"] == 722 and s["left_out"] == 126
    assert all(x["expected"] > 0 for x in s["searches"])
    checklist = (out / "CHECKLIST.md").read_text()
    for n in range(1, 7):
        assert f"**{n}." in checklist  # follows plan-delivery §6.7 points 1 to 6
    assert "| 5c |" in (out / "RESULTS.md").read_text() and (out / "returned").is_dir()
    assert checks.check_bog((out / "files/troop_d_station.bog").read_bytes())["ok"]
    # point 6: steps 3 and 4 on Troop D (from its sequences) and on the real nhaystack station
    for st in ("troop_d", "nhaystack_simple"):
        assert {f"{st}_logic.bog", f"{st}_logic_map.json", f"{st}_logic_blocks.csv", f"{st}_graphics.zip"} <= names
        assert s["steps34"][st]["logic"]["blocks"] > 0 and s["steps34"][st]["graphics"]["points"] > 0
    assert s["steps34_ok"] and "steps34_checks.json" in names
    assert s["steps34"]["troop_d"]["from"].startswith("Troop D's sequences")
    assert "Not in this pack" not in checklist and "kitControl" in checklist and "| 6f |" in (out / "RESULTS.md").read_text()


# ----------------------------------------------------------------------------------- steps 3 and 4: logic, graphics

def _check(report: dict, cid: str) -> dict:
    return next(c for c in report["checks"] if c["id"] == cid)


def test_logic_recipes_rest_on_known_types_slots_and_facts(monkeypatch):
    import copy

    from projectmodel.niagara import wiresheet as W
    assert W.recipe_problems() == []
    bad = copy.deepcopy(W.recipes())
    ahu = bad["systems"]["ahu"]["blocks"]
    ahu[0]["facts"] = ["no_such_fact"]
    ahu[1]["in"] = {"inSwitch": "Nowhere"}
    ahu[4]["type"] = "kitControl:NoSuchBlock"
    monkeypatch.setattr(W, "recipes", lambda: bad)
    found = " ".join(W.recipe_problems())
    assert "no_such_fact" in found and "no block Nowhere" in found and "NoSuchBlock" in found


def test_troop_d_logic_passes_every_check(troop_logic):
    out = troop_logic
    assert out["checks"]["ok"], [c for c in out["checks"]["checks"] if not c["ok"]]
    assert {c["id"] for c in out["checks"]["checks"]} == {"parse", "types", "links", "roundtrip", "unchanged", "cited"}
    sm = out["summary"]
    assert sm["units"] >= 50 and sm["blocks"] > 1000 and sm["links"] > 1000 and sm["to_points"] > 100
    with zipfile.ZipFile(io.BytesIO(out["bog"])) as z:  # unzips, and its XML parses
        assert z.testzip() is None
        assert ET.fromstring(z.read("file.xml")).tag == "bajaObjectGraph"
    assert {"ahu", "vav", "chw_plant"} <= {u["system"] for u in out["map"]["units"]}


def test_every_block_traces_to_the_statement_it_came_from(troop_logic):
    from projectmodel.niagara import wiresheet as W
    from projectmodel.niagara.model import tags_of
    root, _ = bog.read(troop_logic["bog"])
    units = {u["tag"]: u for u in troop_logic["map"]["units"]}
    from_sequence = 0
    for b in troop_logic["plan"].blocks:
        t = tags_of(W._at(root, b.path))
        assert t["pm:fact"] == ",".join(b.facts) and t["pm:cite"] and t["pm:source"] and t["pm:method"] == "rule"
        assert (t.get("pm:status") or "confirmed") == b.status
        for f in b.facts:
            fact = units[b.unit]["facts"][f]
            assert fact["cites"], (b.path, f)
            for ct in fact["cites"]:
                if ct["source"] == "sequence":
                    from_sequence += 1
                    assert ct["file"] and ct["page"] and ct["text"], (b.path, f)
    assert from_sequence > 500  # most of Troop D's logic rests on its own sequences, not on defaults
    # the sidecar map holds every block the station holds
    assert {b["path"] for u in units.values() for b in u["blocks"]} == set(W.read_logic(root)["blocks"])
    # a block from a sequence nobody confirmed yet is marked proposed, in the station and the map
    assert troop_logic["summary"]["proposed"] == sum(b.status == "proposed" for b in troop_logic["plan"].blocks)


def test_the_logic_checks_catch_a_broken_link_a_lost_block_and_a_changed_point(troop_logic, troop_host):
    from projectmodel.niagara import wiresheet as W
    p = troop_logic["plan"]

    def tampered(change) -> dict:
        root, meta = bog.read(troop_logic["bog"])
        change(root)
        return W.check_logic(bog.write(root, meta), p, troop_host)

    def links(root):
        return [k for _, c in root.walk() for k in c.children if k.type == "baja:Link"]

    def bad_slot(root):
        links(root)[0].child("sourceSlotName").value = "noSuchSlot"

    def dangling(root):
        links(root)[0].child("sourceOrd").value = "h:fffff"

    def lost_block(root):
        path = p.blocks[0].path
        folder = W._at(root, path.rsplit("/", 1)[0])
        folder.children.remove(W._at(root, path))

    def renamed_point(root):
        W._at(root, troop_host.units[0].points[0].path).name = "Renamed"

    r = tampered(bad_slot)
    assert not _check(r, "links")["ok"] and "noSuchSlot" in " ".join(_check(r, "links")["problems"])
    assert not _check(tampered(dangling), "links")["ok"]
    assert not _check(tampered(lost_block), "roundtrip")["ok"]
    assert not _check(tampered(renamed_point), "unchanged")["ok"]
    assert not W.check_logic(b"not a zip", p, troop_host)["ok"]


def test_troop_d_graphics_bind_only_ords_the_station_holds(troop_logic, troop_host, km):
    from projectmodel.niagara import graphics as G
    from projectmodel.niagara.model import station_graph
    gx = G.build(troop_host, km, troop_logic["bog"])
    assert gx["checks"]["ok"], [c for c in gx["checks"]["checks"] if not c["ok"]]
    assert gx["summary"]["units"] == 68 and gx["summary"]["points"] == 722
    points = set(station_graph(bog.read(troop_logic["bog"])[0])["points"])
    ords = set()
    for name, data in gx["files"].items():
        if name.endswith(".px"):
            ords |= set(G.px_ords(data.decode()))
        elif name.startswith("html/"):
            ords |= set(G.html_ords(data.decode()))
    assert len(ords) == 722 and {o.split("|slot:", 1)[1] for o in ords} <= points
    # a graphic naming a slot the station does not hold is caught
    files = dict(gx["files"])
    name = next(n for n in files if n.endswith(".px"))
    files[name] = files[name].replace(b'ord="station:|slot:/Drivers', b'ord="station:|slot:/Nowhere', 1)
    r = G.check_graphics(files, troop_logic["bog"], troop_host, {u["path"]: u["file"] for u in gx["units"]})
    assert not _check(r, "ords")["ok"]


def test_steps_3_and_4_on_a_real_niagara_station(nh_host, km):
    from projectmodel.niagara import graphics as G
    from projectmodel.niagara import wiresheet as W
    targets = W.targets_by_class(nh_host)
    assert [(t.tag, t.system) for t in targets] == [("AHU2", "ahu")]
    out = W.build(nh_host, targets, km)
    assert out["checks"]["ok"], [c for c in out["checks"]["checks"] if not c["ok"]]
    assert out["summary"]["blocks"] > 10 and out["summary"]["links"] > 10
    # no sequence in an existing station: every block rests on a default, and says so
    assert out["summary"]["on_defaults"] == out["summary"]["blocks"]
    assert all(c["source"] in ("g36", "library") for u in out["map"]["units"] for f in u["facts"].values()
               for c in f["cites"])
    gx = G.build(nh_host, km, out["bog"])
    assert gx["checks"]["ok"] and gx["summary"]["points"] == 10


def test_the_outputs_hub_builds_the_logic_and_graphics(tmp_blobs, doc, km, troop_site, monkeypatch):
    from projectmodel import outputs as O
    from projectmodel.niagara import d12
    from projectmodel.niagara import wiresheet as W
    from projectmodel.outputs import state as ost
    # a building with no sequence read: defaults only, and the output says so
    host = d12.host_of(P, km, doc)
    targets, notes = d12.logic_targets("no_such_building", host)
    assert targets and all(t.status == "default" for t in targets) and "defaults alone" in notes[0]
    monkeypatch.setattr(d12, "load", lambda p: doc)
    monkeypatch.setattr(d12, "logic_targets", lambda site, h: (W.targets_from_site(*troop_site), []))
    s = Store(":memory:")
    want = {"niagara_logic": {"troop_d_logic.bog", "niagara_logic.csv", "logic_map.json", "logic_checks.json"},
            "niagara_graphics": {"troop_d_graphics.zip", "niagara_graphics.csv", "graphics_checks.json"}}
    for oid, files in want.items():
        o = O.get(oid)
        assert (o.package, o.group) == ("D8", "Tool imports")
        c = ost.build(s, P, oid, km, blobs=blobs.LocalBlobs(tmp_blobs / "out"))
        assert c["status"] == "fresh", c
        assert files <= {f["name"] for f in c["built"]["files"]}
        assert not any(n.startswith("A check failed") for n in c["built"]["notes"])
        if oid == "niagara_logic":
            assert c["built"]["unconfirmed"] > 0 and c["built"]["total"] > 1000  # proposed sequences, counted


def test_api_steps34_units_and_graphics(tmp_path, doc, troop_site, monkeypatch):
    from projectmodel.api.main import create_app
    from projectmodel.niagara import d12
    from projectmodel.niagara import wiresheet as W
    monkeypatch.setattr("projectmodel.api.niagara.load", lambda p: doc)
    monkeypatch.setattr(d12, "logic_targets", lambda site, h: (W.targets_from_site(*troop_site), []))
    db = tmp_path / "kg.sqlite"
    Store(db).conn.close()
    base = f"/api/projects/{P}/niagara"
    with TestClient(create_app(db, seed=False, serve_web=False)) as c:
        r = c.get(f"{base}/steps34").json()
        assert r["ready"] and r["logic"]["checks"]["ok"] and r["graphics"]["checks"]["ok"]
        assert r["logic"]["summary"]["units"] == len(r["logic"]["units"])
        u = c.get(f"{base}/steps34/units/AHU01").json()
        assert u["logic"]["blocks"] and all(b["facts"] for b in u["logic"]["blocks"]) and u["logic"]["links"]
        assert all(u["logic"]["facts"][f]["cites"] for b in u["logic"]["blocks"] for f in b["facts"])
        assert c.get(f"{base}/steps34/units/NOPE").status_code == 404
        g = u["graphics"][0]["file"]
        page = c.get(f"{base}/graphics/{g}.html", params={"theme": "dark"})
        assert page.status_code == 200 and 'data-ref="station:|slot:' in page.text
        assert "<px " in c.get(f"{base}/graphics/{g}.px").text
        assert c.get(f"{base}/graphics/nope.html").status_code == 404
