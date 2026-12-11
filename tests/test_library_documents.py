"""Equipment library documents (11 Dec 2026): sections a read document fills by rule (sections.py), the Fixes tab's
rules, check and scripted run (fixes.py), the coverage table (coverage.py), a fetched PDF kept as a PDF whatever its
address says (fetch.py), and the API's Fixes and file routes. No network, no real model."""
import json
import shutil
from pathlib import Path

import pytest
import yaml

from projectmodel.ai import Router, Scripted
from projectmodel.ai.config import AIConfig
from projectmodel.db.store import Store
from projectmodel.equipment_library import coverage, fixes, sections, workspace
from projectmodel.equipment_library.catalog import LIBRARY_DIR, Document, load_entry, load_library, write_entry
from projectmodel.equipment_library.fetch import Fetcher
from projectmodel.knowledge_model import load_knowledge_model

ROOT = Path(__file__).resolve().parents[1]

FAULT_PAGE = """TROUBLESHOOTING
Fault codes
E01 Low water cutoff open  Possible cause: low system pressure  Corrective action: fill the system, check for leaks
E02 Flame failure  Possible cause: gas supply off  Corrective action: open the gas valve and reset the control
Symptom: Pump runs but no heat. Check the thermostat call and the outdoor reset curve.
"""
WIRING_PAGE = "Figure 12 - Wiring diagram\nL1 L2 G TB1 TB2 24 VAC\n"
TOC_PAGE = "Contents\nTroubleshooting ........ 41\nWiring diagram ........ 22\nMaintenance schedule ........ 50\n" * 2


@pytest.fixture(scope="module")
def km():
    return load_knowledge_model()


@pytest.fixture
def tmp_lib(tmp_path):
    root = tmp_path / "library"
    shutil.copytree(LIBRARY_DIR, root)
    return root


# ---------------------------------------------------------------------- sections (rules)


def test_sections_find_wiring_and_service_pages_but_not_the_contents():
    found = {s["slot"]: s for s in sections.sections([TOC_PAGE, "Introduction", WIRING_PAGE, FAULT_PAGE])}
    assert found["wiring"]["pages"] == [3] and found["wiring"]["method"] == "rule"
    assert found["service"]["pages"] == [4]
    assert "Wiring diagram" in found["wiring"]["why"][0]
    assert sections.is_contents(TOC_PAGE)
    assert sections.page_ranges([3, 4, 5, 9]) == "3-5, 9"
    w = sections.HEADINGS["wiring"]  # a controller's install guide, spaces dropped by the text layer
    for line in ("Wiring", "WIRING AND SET-UP", "Figure4:FCBusTerminalBlockWiring",
                 "Table 5. I/O Module and Wiring Adapter Terminals"):
        assert sections.headings(line, w), line
    for line in ("Mounting the Wiring Adapter", "wiring can interfere with the bus"):
        assert not sections.headings(line, w), line


def test_a_read_document_fills_the_slots_of_its_sections():
    docs = [{"id": "d1", "type": "iom_manual", "title": "IOM", "fetched": "2026-12-11", "pages": 60, "sha256": "x",
             "sections": [{"slot": "wiring", "pages": [22, 23], "more": 0, "why": ["Wiring diagram"], "method": "rule"}]},
            {"id": "a1", "type": "data_sheet", "title": "Link", "url": "https://x", "method": "llm",
             "sections": [{"slot": "service", "pages": [3], "more": 0, "why": [], "method": "rule"}]}]
    by = {s["key"]: s for s in workspace.slots(docs, "model")}
    assert [d["id"] for d in by["wiring"]["documents"]] == ["d1"]
    assert by["wiring"]["documents"][0]["section"]["pages"] == [22, 23]
    assert not by["service"]["documents"]  # a link only is never searched: its sections do not count
    assert "wiring" in workspace._slot_keys(docs) and "service" not in workspace._slot_keys(docs)


# ---------------------------------------------------------------------- Fixes (rules, check, scripted run)


def test_fix_rules_pick_fault_pages_and_codes():
    assert fixes.codes(FAULT_PAGE)[:2] == ["E01", "E02"]
    assert fixes.page_score(FAULT_PAGE) >= 4 and fixes.page_score(TOC_PAGE) == 0
    assert "UL 1995" not in fixes.codes("UL 1995 listed for use in the US\n")
    d = Document("d1", "service_schedule", "Service manual")
    assert fixes.pick_pages([d], {"d1": ["Intro", WIRING_PAGE, FAULT_PAGE]}) == [("d1", 3, fixes.page_score(FAULT_PAGE))]


def _row(**kw):
    r = {"code": "E01", "name": "Low water cutoff open", "kind": "alarm", "category": "water_flow",
         "meaning": "The low water cutoff opened.", "causes": ["low system pressure"],
         "actions": ["fill the system", "check for leaks"], "resets": "not_stated", "document": "d1", "page": 3,
         "confidence": 0.9}
    r.update(kw)
    return r


def test_fix_check_refuses_rows_off_the_page_or_the_list():
    values = {"page_text": {"d1 p3": FAULT_PAGE}}
    assert fixes.check_fixes({"fixes": [_row()], "notes": ""}, values) is None
    assert "did not give" in fixes.check_fixes({"fixes": [_row(page=9)], "notes": ""}, values)
    assert "not on the list" in fixes.check_fixes({"fixes": [_row(category="weather")], "notes": ""}, values)
    off = _row(code="E77", name="Compressor overload")
    assert "not on the page" in fixes.check_fixes({"fixes": [off], "notes": ""}, values)
    assert fixes.on_page(_row(code="", name="Pump runs but no heat"), FAULT_PAGE)


def _entry_with_service_doc(tmp_lib, tmp_path):
    e = load_entry(tmp_lib / "entries" / "lochinvar-knight")
    pdf = tmp_path / "svc.pdf"
    pdf.write_bytes(b"%PDF-1.7 fake")
    e.documents = [Document("d9", "service_schedule", "Knight service manual", "https://assets.lochinvar.com/x.pdf",
                            "2026-12-11", pages=3, local_path=str(pdf), sha256="abc")]
    e.points, e.protocols = [], []
    write_entry(e, tmp_lib)
    return load_entry(tmp_lib / "entries" / "lochinvar-knight")


def test_fixes_scripted_run_files_rows_with_their_page(tmp_lib, tmp_path):
    e = _entry_with_service_doc(tmp_lib, tmp_path)
    out = {"fixes": [_row(document="d9"), _row(document="d9", code="E02", name="Flame failure",
                                               category="flame_ignition", resets="manual")],
           "notes": "E02 needs a manual reset."}
    router = Router(AIConfig(project="test-project"), providers={"claude": Scripted([json.dumps(out)]),
                                                                  "gemini": Scripted([json.dumps(out)])})
    texts = {"d9": ["Intro", WIRING_PAGE, FAULT_PAGE]}
    data = fixes.read(e, texts, router=router, store=Store(":memory:"))
    assert data["status"] == "proposed" and data["read"]["job"] == "library_fixes" and data["read"]["calls"]
    assert data["read"]["pages"][0] == {"document": "d9", "page": 3, "picked_by": "rule",
                                       "score": fixes.page_score(FAULT_PAGE)}
    assert [r["code"] for r in data["fixes"]] == ["E01", "E02"] and all(r["on_page"] for r in data["fixes"])
    fixes.write(data, tmp_lib)
    v = fixes.view("lochinvar-knight", tmp_lib)
    assert v["missing"] is None and v["fixes"][1]["category_label"] == "Flame and ignition"
    assert v["fixes"][0]["file"].endswith("/documents/d9/file")


def test_fixes_say_what_is_missing_and_invent_nothing(tmp_lib):
    v = fixes.view("representative-boiler", tmp_lib)
    assert v["fixes"] == [] and v["missing"]["why"] == "stand_in"
    v = fixes.view("car-mon-wxs-100", tmp_lib)
    assert v["fixes"] == [] and v["missing"]["why"] in ("no_documents", "not_read")
    assert fixes.view("temtrol-ahu-model-to-confirm", tmp_lib)["missing"]["why"] == "no_model"
    v = fixes.view("lg-electronics-kusxb181a", tmp_lib)  # read, but only an engineering manual
    assert v["missing"]["why"] == "no_manual" and v["missing"]["documents"]
    e = load_entry(tmp_lib / "entries" / "lochinvar-knight")
    for d in e.documents:  # links only: nothing to read
        d.fetched, d.sha256, d.pages, d.local_path = "", "", None, ""
    write_entry(e, tmp_lib)
    (tmp_lib / "entries" / "lochinvar-knight" / fixes.FILE).unlink(missing_ok=True)
    assert fixes.view("lochinvar-knight", tmp_lib)["missing"]["why"] == "not_read"


def test_every_filed_fix_cites_a_read_document_page():
    for folder in sorted((LIBRARY_DIR / "entries").glob("*/")):
        data = fixes.load(folder.name)
        if not data:
            continue
        e = load_entry(folder)
        docs = {d.id: d for d in e.documents}
        assert data["status"] in ("proposed", "approved", "rejected"), folder.name
        for r in data["fixes"]:
            d = docs.get(r["document"])
            assert d is not None and d.fetched and d.sha256, (folder.name, r["document"])
            assert 1 <= r["page"] <= (d.pages or 10_000), (folder.name, r)
            assert r["category"] in fixes.CATEGORIES and r["kind"] in ("alarm", "symptom")
        if data["fixes"]:
            assert data["read"]["method"] == "llm" and data["read"]["job"] == "library_fixes"


# ---------------------------------------------------------------------- coverage, fetch


def test_coverage_counts_every_model_and_controller(km):
    t = coverage.table(km=km)
    lib = load_library(km=km)
    assert t["models"]["items"] == sum(e.kind == "model" for e in lib.entries.values())
    for s in t["models"]["slots"].values():
        assert s["filled"] + len(s["missing"]) == t["models"]["items"]
        assert s["read"] + s["link_only"] == s["filled"]
    assert "service" not in t["controllers"]["slots"]  # a controller has no service slot
    assert "| Wiring diagram |" in coverage.markdown(t)


def test_a_pdf_without_pdf_in_its_address_is_kept_as_a_pdf(tmp_path):
    class Web:
        def __call__(self, url):
            if url.endswith("robots.txt"):
                return 404, "", b""
            return 200, "application/octet-stream", b"%PDF-1.7 body"
    f = Fetcher({"carel.com"}, cache=tmp_path, opener=Web(), delay_s=0)
    got = f.download("https://www.carel.com/documents/10191/0/+0300090EN/abc?version=1.6", "carel-x")
    assert got.path.suffix == ".pdf" and got.content_type == "application/pdf" and got.gcs_path.endswith(".pdf")
    old = tmp_path / "carel-y" / "abc_12345678.html"
    old.parent.mkdir()
    old.write_bytes(b"%PDF-1.7 old")
    f2 = Fetcher({"carel.com"}, cache=tmp_path, opener=Web(), delay_s=0)
    assert f2.download("https://www.carel.com/x/abc", "carel-y").path.suffix == ".pdf"


def test_bucket_restore_skips_the_library_pdfs(tmp_path):
    from projectmodel.db import blobs

    class B:
        def __init__(self, name):
            self.name = name

        def download_to_filename(self, p):
            Path(p).write_text("x")

    class Bucket:
        def list_blobs(self, prefix):
            return [B("library/oem/e/a.pdf"), B("library/site/doc.pdf")]

        def blob(self, k):
            return B(k)

    g = blobs.GcsBlobs.__new__(blobs.GcsBlobs)
    g.bucket, g.root = Bucket(), tmp_path
    assert g.restore("library") == 1 and not (tmp_path / "library/oem/e/a.pdf").exists()


# ---------------------------------------------------------------------- point lists: long tables, long object names


def test_a_long_point_table_is_read_page_by_page_and_long_object_names_count():
    from projectmodel.equipment_library import seek
    page = "\n".join(f"AnalogValue {i} Setpoint_{i} RW" for i in range(40))
    assert seek.point_pages([page]) == [1] and seek._on_page("AV:7", "", page)
    assert seek._on_page("PIV:2", "", "PositiveIntegerValue 2 RegTyp")
    short = {"a1 p1": page, "a1 p3": "BACnet MS/TP on the BMS port"}
    assert seek._batches(short) == [short]  # one table of 40 objects: one call
    long = {"a1 p1": page, "a1 p2": page.replace("Analog", "Binary"), "a1 p3": "BACnet MS/TP on the BMS port"}
    parts = seek._batches(long)
    assert [sorted(p) for p in parts] == [["a1 p1", "a1 p3"], ["a1 p2"]]
    out = {"points": [{"name": "x", "object": "AV:1", "protocol": "bacnet", "class": None, "units": "",
                       "access": "R", "description": "", "document": "a1", "page": 1, "confidence": 0.9},
                      {"name": "y", "object": "XYZ:1", "protocol": "bacnet", "class": None, "units": "",
                       "access": "R", "description": "", "document": "a1", "page": 1, "confidence": 0.9}]}
    assert [p.object for p in seek.point_rows(out)] == ["AV:1"]  # an object the library cannot file is left out
