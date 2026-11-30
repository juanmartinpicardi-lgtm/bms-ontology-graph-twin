"""Equipment library (src/projectmodel/equipment_library, library/, knowledge_model/controllers): loading and checks,
make-and-model matching and resolution, the choices store, the polite fetcher, library_seek's check and a scripted
run, controller profiles, the seed's guard on the held-out set, and the BMS reader's model name. No network, no model."""
import json
import shutil
from pathlib import Path

import pytest
import yaml

from projectmodel.ai import Router, Scripted
from projectmodel.ai.config import AIConfig
from projectmodel.db.store import Store
from projectmodel.equipment_library import api, choices, controllers, seed
from projectmodel.equipment_library.catalog import (LIBRARY_DIR, Entry, LibraryError, PointRow, load_library,
                                                    write_entry)
from projectmodel.equipment_library.fetch import FetchRefused, Fetcher
from projectmodel.equipment_library.resolve import Evidence, as_fact, from_bms, resolve
from projectmodel.equipment_library.seek import SCHEMA, check_seek, doc_type, point_pages, seek
from projectmodel.equipment_library.spec import read_spec
from projectmodel.knowledge_model import load_knowledge_model

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def km():
    return load_knowledge_model()


@pytest.fixture(scope="module")
def lib(km):
    return load_library(km=km)


@pytest.fixture
def tmp_lib(tmp_path, km):
    """A copy of library/ to change freely."""
    root = tmp_path / "library"
    shutil.copytree(LIBRARY_DIR, root)
    return root


# ---------------------------------------------------------------------- catalog


def test_library_loads_and_validates(lib):
    assert lib.entries and lib.manufacturers and lib.references
    assert {r["id"] for r in lib.references} >= {"ashrae-g36", "ashrae-135", "ashrae-223p", "brick", "haystack"}
    paid = [r for r in lib.references if r.get("access") == "paid"]
    assert paid and all("url" not in r or "ashrae.org" in r["url"] for r in paid)  # reference and notes only


def test_manufacturer_names_and_vendor_ids(lib):
    assert lib.manufacturer("BELL & GOSSET").name == "Bell & Gossett"
    assert lib.manufacturer("daikin").name == "Daikin Applied"
    m, rest = lib.manufacturer_prefix("LOCHINVAR KHB285N")
    assert m.name == "Lochinvar" and rest == "KHB285N"
    assert lib.by_vendor_id(36).name == "Tridium" and lib.by_vendor_id(5).name == "Johnson Controls"


def test_find_matches_model_codes_with_wildcards(lib):
    assert lib.find("Daikin", "AGZ008F").id == "daikin-agz-f"
    assert lib.find("Daikin", "AGZ-008-F").id == "daikin-agz-f"  # dashes and spaces do not matter
    assert lib.find("Daikin", "WGZ100") is None
    assert lib.find("Lochinvar", "KHB285N").id == "lochinvar-knight"


def test_point_templates_cite_pages(lib):
    temps = lib.point_templates()
    assert len(temps) >= 2
    for e in temps:
        docs = {d.id: d for d in e.documents}
        for p in e.points:
            assert p.document in docs and 1 <= p.page <= docs[p.document].pages


def test_check_refuses_bad_entries(tmp_lib, km):
    bad = Entry("bad-one", "model", "Daikin Applied", "chiller", "x", "Chiller", "chiller", ["X1"], status="approved",
                points=[PointRow("T", "AX:1", "bacnet", "Chiller", document="d9", page=3)])
    write_entry(bad, tmp_lib)
    with pytest.raises(LibraryError) as e:
        load_library(tmp_lib, km=km)
    text = "\n".join(e.value.problems)
    assert "approved but no approved_by" in text
    assert "is not like AI:3" in text and "cites no document" in text and "not a point class" in text or "point" in text


# ---------------------------------------------------------------------- resolution


def test_schedule_decides_over_spec(lib):
    ev = [Evidence("spec", candidates=["Trane", "York"], src={"page": 198}),
          Evidence("schedule", "DAIKIN", "AGZ008F", src={"file": "s.pdf", "page": 2})]
    c = resolve("CH-1", "chiller", ev, lib)
    assert (c.manufacturer, c.entry, c.evidence, c.representative) == ("Daikin Applied", "daikin-agz-f", "schedule", False)
    assert c.src == {"file": "s.pdf", "page": 2}
    assert c.candidates == ["Trane", "York"] and not c.field_wiring  # proposed entry: not for field wiring yet


def test_no_make_gives_representative_with_spec_candidates(lib):
    c = resolve("EF-9", "exhaust_fan", [Evidence("spec", candidates=["Greenheck", "COOK"], src={"page": 5})], lib)
    assert c.representative and c.entry == "representative-exhaust-fan" and c.evidence == "none"
    assert c.candidates == ["Greenheck", "Loren Cook"]
    f = as_fact(c)
    assert f["status"] == "proposed" and f["method"] == "rule" and f["ask"]["options"][0]["value"] == "Greenheck"


def test_single_spec_basis_of_design_decides(lib):
    c = resolve("AHU-9", "ahu", [Evidence("spec", candidates=["Temtrol", "York"], basis_of_design=["Temtrol"])], lib)
    assert c.manufacturer == "Temtrol" and c.evidence == "spec"


def test_unknown_model_needs_seek(lib):
    c = resolve("P-1", "pump", [Evidence("schedule", "TACO", "KV3007D")], lib)
    assert c.needs_seek and c.manufacturer == "Taco"


def test_bms_controller_vendor_is_not_the_units_make(lib):
    assert from_bms({"vendor_id": 5, "model_name": "FAC4911"}, lib, family="ahu") == []  # JCI makes controllers
    ev = from_bms({"vendor_id": 3}, lib, family="chiller")
    assert ev and ev[0].manufacturer == "Daikin Applied"


def test_choices_keep_a_persons_decision():
    store = Store(":memory:")
    facts = [as_fact(resolve("CH-1", "chiller", [Evidence("schedule", "DAIKIN", "AGZ008F")], load_library()))]
    assert choices.save(store, "p", facts)["written"] == 1
    choices.decide(store, "p", "CH-1", manufacturer="Trane", model="CGAM", entry=None, by="engineer")
    choices.save(store, "p", facts)  # a new machine run
    row = choices.rows(store, "p")[0]
    assert (row["manufacturer"], row["method"], row["status"], row["decided_by"]) == ("Trane", "human", "confirmed",
                                                                                       "engineer")


# ---------------------------------------------------------------------- fetcher


class FakeWeb:
    def __init__(self, robots="User-agent: *\nDisallow: /private/\n"):
        self.robots, self.calls = robots, []

    def __call__(self, url):
        self.calls.append(url)
        if url.endswith("/robots.txt"):
            return (200, "text/plain", self.robots.encode()) if self.robots is not None else (404, "", b"")
        return 200, "application/pdf", b"%PDF-1.4 fake"


def test_fetcher_refuses_unknown_hosts_and_robots(tmp_path):
    web = FakeWeb()
    f = Fetcher({"example-oem.com"}, cache=tmp_path, opener=web, delay_s=0)
    with pytest.raises(FetchRefused):
        f.get("https://elsewhere.com/a.pdf")
    with pytest.raises(FetchRefused):
        f.get("ftp://example-oem.com/a.pdf")
    with pytest.raises(FetchRefused):
        f.get("https://www.example-oem.com/private/a.pdf")
    got = f.download("https://docs.example-oem.com/lit/a.pdf", "e1")
    assert got.path.read_bytes().startswith(b"%PDF") and got.gcs_path.endswith("/e1/a.pdf")
    n = len(web.calls)
    f.download("https://docs.example-oem.com/lit/a.pdf", "e1")  # cached: no new request
    assert len(web.calls) == n


def test_fetcher_user_agent_names_no_person():
    from projectmodel.equipment_library.fetch import USER_AGENT
    assert "@" not in USER_AGENT and "public documents" in USER_AGENT


# ---------------------------------------------------------------------- library_seek


PAGES = {"d1 p11": "Point Name Object ... Evaporator Leaving Fluid Temperature AI:2 °F R ... Chiller Enable BV:2 W"}


def _out(**kw):
    base = {"model_family": "AGZ-F", "model_codes": ["AGZ*F"], "vendor_id": 3, "notes": "",
            "protocols": [{"protocol": "bacnet_ip", "how": "option_card", "document": "d1", "page": 11, "quote": "x"}],
            "points": [{"name": "Evaporator Leaving Fluid Temperature", "object": "AI:2", "protocol": "bacnet",
                        "units": "°F", "access": "R", "description": "", "document": "d1", "page": 11,
                        "class": "Leaving_Chilled_Water_Temperature_Sensor", "confidence": 0.9}]}
    base.update(kw)
    return base


def test_seek_check():
    values = {"page_text": PAGES, "candidate_list": ["Leaving_Chilled_Water_Temperature_Sensor"]}
    assert check_seek(_out(), values) is None
    p = _out()["points"][0]
    assert "page we did not give" in check_seek(_out(points=[p | {"page": 40}]), values)
    assert "not on the page" in check_seek(_out(points=[p | {"object": "AI:77", "name": "Nothing here"}]), values)
    assert "not a candidate" in check_seek(_out(points=[p | {"class": "Zone_Air_Temperature_Sensor"}]), values)


def test_document_sorting_and_point_pages():
    assert doc_type("Protocol Implementation Conformance Statement", "") == "bacnet_pics"
    assert doc_type("x", "MicroTech Unit Controller Protocol Information BACnet") == "protocol_guide"
    pages = ["intro", " ".join(f"AI:{i}" for i in range(9)), " ".join(f"4{i:04d}" for i in range(9))]
    assert point_pages(pages) == [2]  # BACnet tables first; the Modbus copy of the same points is left out


def test_seek_scripted_run_files_a_proposed_entry(tmp_lib, tmp_path, km, monkeypatch):
    pdf = tmp_path / "oem" / "daikin-test" / "guide.pdf"
    pdf.parent.mkdir(parents=True)
    pdf.write_bytes(b"%PDF fake")
    from projectmodel.equipment_library import seek as seek_mod
    pages = ["MicroTech Protocol Information BACnet IP", "x"] + [""] * 8 + [PAGES["d1 p11"] + " AI:1 AI:3 AI:4 AV:1 AV:2"]
    monkeypatch.setattr(seek_mod, "pdf_pages", lambda path: pages)
    router = Router(AIConfig(project="test-project"), providers={"gemini": Scripted([json.dumps(_out())])})
    lib = load_library(tmp_lib, km=km)
    r = seek("Daikin", "AGZ030F", lib, family="chiller", urls=["https://www.daikinapplied.com/guide.pdf"],
             fetcher=Fetcher({"daikinapplied.com"}, cache=tmp_path / "oem", opener=FakeWeb(), delay_s=0),
             router=router, store=Store(":memory:"), km=km, entry_id="daikin-test")
    assert r.entry.status == "proposed" and r.entry.proposed_by["job"] == "library_seek" and r.calls
    assert r.entry.points[0].object == "AI:2" and r.entry.points[0].page == 11
    assert load_library(tmp_lib, km=km).entries["daikin-test"].has_point_list
    assert SCHEMA["required"]


# ---------------------------------------------------------------------- spec, controllers, seed, BMS


def test_spec_reads_manufacturers_and_basis_of_design(lib):
    pages = ["SECTION 236423 - SCROLL WATER CHILLERS\nPART 2 - PRODUCTS\n2.1 MANUFACTURERS\n"
             "A. Basis-of-Design Product: York\nB. Trane\nC. Carrier\n2.2 CHILLERS"]
    secs = read_spec(pages, lib)
    assert secs and secs[0].family == "chiller"
    names = [*secs[0].lead.manufacturers, *secs[0].lead.basis_of_design]
    assert "Trane" in names and "Carrier" in names


def test_controller_profiles_load_and_validate(km):
    ps = controllers.load_controllers(km=km)
    assert {"tridium-jace-9000", "tridium-io-r-16", "honeywell-n-adv-134", "distech-ecy-ptu-207"} <= set(ps)
    assert ps["tridium-io-r-34"].io == {"ui": 16, "do": 10, "ao": 8}
    assert all(p.sources() for p in ps.values() if p.io)


def test_controller_check_refuses_bad_counts(tmp_path, km):
    (tmp_path / "x.yaml").write_text(yaml.safe_dump({"documents": [{"id": "d"}], "controllers": [
        {"id": "x", "manufacturer": "M", "model": "X", "role": "io_module", "brick_class": "IO_Module",
         "io": {"zz": 3}, "io_src": {"document": "nope", "page": 1}}]}))
    with pytest.raises(LibraryError) as e:
        controllers.load_controllers(tmp_path, km=km)
    assert any("io zz" in p for p in e.value.problems) and any("unknown document" in p for p in e.value.problems)


def test_seed_refuses_the_held_out_set(lib):
    with pytest.raises(ValueError, match="held out"):
        seed.read_set("liberty_boe", lib)


def test_representatives_come_from_templates(lib, km):
    reps = {e.family: e for e in seed.representative_entries(lib, km)}
    assert reps["vav"].template == "vav" and reps["vav"].points
    assert all(p.protocol == "template" for p in reps["vav"].points)
    # a person approves stand-ins too: the seed proposes them, it never approves them
    assert all(e.status == "proposed" and e.approved_by is None for e in reps.values())


def test_stored_representatives_wait_for_a_person(lib):
    reps = [e for e in lib.entries.values() if e.kind == "representative"]
    assert len(reps) >= 19 and all(e.status != "approved" or not str(e.approved_by).startswith("rule") for e in reps)


def test_a_rule_cannot_approve_an_entry(tmp_lib, km):
    lib = load_library(tmp_lib, km=km)
    rep = lib.entries["representative-vav"]
    rep.status, rep.approved_by = "approved", "rule: built from knowledge model template vav"
    write_entry(rep, tmp_lib)
    with pytest.raises(LibraryError) as e:
        load_library(tmp_lib, km=km)
    assert any("approved by a rule" in p for p in e.value.problems)


def test_unconfirmed_stand_in_is_used_and_says_so(tmp_lib, km):
    lib = load_library(tmp_lib, km=km)
    c = resolve("EF-9", "exhaust_fan", [], lib)
    assert c.entry == "representative-exhaust-fan" and c.entry_status == "proposed"
    assert "unconfirmed" in c.why and as_fact(c)["label"].endswith("(unconfirmed)")
    api.review("representative-exhaust-fan", "approved", "Engineer", "template checked", root=tmp_lib, km=km)
    c = resolve("EF-9", "exhaust_fan", [], load_library(tmp_lib, km=km))
    assert c.entry_status == "approved" and "unconfirmed" not in c.why and "(unconfirmed)" not in as_fact(c)["label"]


def test_a_rejected_stand_in_is_not_used(tmp_lib, km):
    api.review("representative-pump", "rejected", "Engineer", "wrong template", root=tmp_lib, km=km)
    c = resolve("P-9", "pump", [], load_library(tmp_lib, km=km))
    assert c.representative and c.entry is None


def test_review_approves_with_a_name(tmp_lib, km):
    es = load_library(tmp_lib, km=km).entries.values()
    eid = next(e.id for e in es if e.status == "proposed" and e.model_codes)
    with pytest.raises(ValueError):
        api.review(eid, "approved", " ", root=tmp_lib, km=km)
    d = api.review(eid, "approved", "Engineer", "checked against the PDF", root=tmp_lib, km=km)
    assert d["entry"]["status"] == "approved" and d["entry"]["approved_by"].startswith("Engineer")
    make_only = next(e.id for e in es if e.status == "proposed" and not e.model_codes)
    with pytest.raises(LibraryError):  # approving needs a model code: the change is undone
        api.review(make_only, "approved", "Engineer", root=tmp_lib, km=km)
    assert api.entry(make_only, tmp_lib)["entry"]["status"] == "proposed"


def test_bms_device_model_from_parentheses():
    from projectmodel.intake.bms import _bacnet_device
    col = {k: None for k in ("device_instance", "trunk", "address", "vendor_id", "model_name")} | {"device": "Device"}
    assert _bacnet_device({"Device": "AHU-1 (FAC4911 + IOM4711)"}, col)["model_name"] == "FAC4911 + IOM4711"
    col |= {"vendor_id": "Vendor ID"}
    assert _bacnet_device({"Device": "X", "Vendor ID": "5"}, col)["vendor_id"] == 5


@pytest.mark.skipif(not (ROOT / "test_packages/troop_d/2_equipment_schedules.pdf").exists(), reason="no package")
def test_troop_d_schedule_scan_reads_make_and_model(lib):
    from projectmodel.equipment_library.schedule_scan import scan
    units = {u.tag.upper(): u for u in scan(ROOT / "test_packages/troop_d/2_equipment_schedules.pdf", lib)}
    ch = units.get("CH01A") or units.get("CH01a".upper())
    assert ch and ch.manufacturer == "York" and ch.model.replace(" ", "") == "YLAA0070SJ46XFB"
    assert ch.src["page"] >= 1


def test_library_page_runs():
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(str(ROOT / "src/projectmodel/app/views/equipment_library.py"), default_timeout=120).run()
    assert not at.exception
    assert at.button(key="el_ok").disabled  # the first entry is a proposal; no approver named yet


def test_library_page_queues_the_stand_ins():
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(str(ROOT / "src/projectmodel/app/views/equipment_library.py"), default_timeout=120).run()
    at.radio(key="el_kind").set_value("Representative stand-ins").run()
    assert not at.exception
    assert at.selectbox(key="el_pick").value.startswith("representative-")
    assert any("stand-in waiting for a person" in i.value for i in at.info)
    assert at.button(key="el_ok").disabled  # no approver named yet
