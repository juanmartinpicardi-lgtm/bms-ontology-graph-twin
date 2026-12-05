"""Example projects for the guided setup (intake/examples.py) and a project's documents (library.py)."""

from pathlib import Path

import pytest

from projectmodel import library
from projectmodel.intake import examples, steps
from projectmodel.intake.state import Intake


def test_the_examples_and_never_the_held_out_set():
    assert set(examples.EXAMPLES) == {"troop_d", "msu_mbb", "itd_d1_lab", "mo_o2449", "mo_r2507", "mo_r2417", "clinic"}
    assert "liberty_boe" not in examples.EXAMPLES  # held out: never shown in the app (CLAUDE.md §5)


def test_floor_plan_only_examples_offer_the_plans_step_and_say_so():
    only = {s for s, ex in examples.EXAMPLES.items() if ex.plans_only}
    assert only == {"mo_o2449", "mo_r2507", "mo_r2417", "clinic"}
    for slug in only:
        ex = examples.get(slug)
        assert set(ex.docs) == {"plans"}
        assert "not a complete package" in ex.blurb
        assert "not a complete package" in examples.missing_note("schedules", slug)
        assert ex.drawings or (examples.package(slug) / ex.docs["plans"].file).exists()
    assert "not a complete package" not in examples.missing_note("bms", "msu_mbb")


def test_missouri_sets_are_recorded_in_sources():
    for slug in ("mo_o2449", "mo_r2507", "mo_r2417"):
        ex = examples.get(slug)
        assert len(examples._known_sha(slug, ex.drawings)) == 64
        assert ex.url.startswith("https://oa.mo.gov/")


def test_every_example_document_belongs_to_a_step():
    ids = {s.id for s in steps.STEPS}
    for ex in examples.EXAMPLES.values():
        assert set(ex.docs) <= ids
        for d in ex.docs.values():
            assert bool(d.file) != bool(d.pages)  # a test-package file, or pages of the drawings


def test_real_sets_have_no_bms_export_and_say_why():
    for slug in ("msu_mbb", "itd_d1_lab"):
        assert examples.doc(slug, "bms") is None
        assert examples.doc(slug, "submittal").stand_in
    assert "BMS export" in examples.missing_note("bms")


def test_a_building_remembers_its_example_across_a_restart(tmp_path):
    it = Intake.create("MSU", root=tmp_path, example="msu_mbb")
    assert it.example == "msu_mbb"
    it.reset()
    assert Intake(it.slug, root=tmp_path).example == "msu_mbb"
    assert Intake.create("Own", root=tmp_path).example is None


@pytest.mark.skipif(not steps.TEST_PACKAGE.exists(), reason="no test package")
def test_troop_d_files_come_from_the_test_package():
    assert examples.file_for("troop_d", "bms") == steps.TEST_PACKAGE / "5_bms_export.csv"
    assert examples.file_for("msu_mbb", "bms") is None


def test_category_guess():
    assert library.guess_category("M-101 Floor Plan Level 1.pdf") == "Floor plans"
    assert library.guess_category("Equipment schedules.pdf") == "Equipment schedules"
    assert library.guess_category("SOO AHU-1.docx") == "Sequences of operation"
    assert library.guess_category("site photo 3.jpg") == "Photos and site"
    assert library.guess_category("AHU-1 IOM manual.pdf") == "Manuals and datasheets"
    assert library.guess_category("random.bin") == "Other"


def test_library_add_list_recategorise_replace_delete(tmp_path, monkeypatch):
    monkeypatch.setattr(library, "LIBRARY", tmp_path / "library")
    monkeypatch.setattr(library, "RAW", tmp_path / "raw")
    monkeypatch.setattr(library, "DOCUMENTS", tmp_path / "documents")
    p = "nosuchsite/documents"
    d = library.add(p, "points list.csv", b"a,b\n1,2\n")
    assert d.category == "Points lists" and d.origin == "library"
    assert library.add(p, "copy.csv", b"a,b\n1,2\n").id == d.id  # the same content is kept once
    library.set_category(p, d.id, "BMS export")
    assert library.find(p, d.id).category == "BMS export"
    new = library.replace(p, library.find(p, d.id), "points list v2.csv", b"a,b\n3,4\n")
    assert new.name == "points list v2.csv" and new.path.read_bytes() == b"a,b\n3,4\n"
    assert new.category == "BMS export"
    library.delete(p, new)
    assert library.documents(p) == []


def test_source_data_is_read_only(tmp_path, monkeypatch):
    monkeypatch.setattr(library, "RAW", tmp_path / "raw")
    monkeypatch.setattr(library, "LIBRARY", tmp_path / "library")
    monkeypatch.setattr(library, "DOCUMENTS", tmp_path / "documents")
    (tmp_path / "raw/haystack").mkdir(parents=True)
    (tmp_path / "raw/haystack/site.json").write_text("{}")
    (d,) = library.documents("site/names_paths")
    assert d.origin == "source" and not d.editable
    with pytest.raises(ValueError):
        library.delete("site/names_paths", d)
    assert Path(tmp_path / "raw/haystack/site.json").exists()


def test_missing_copes_with_units_of_unknown_family():
    """A unit whose tag the rules do not know has family None: the sequences gap must not crash (hosted app, MSU)."""
    from projectmodel.intake.model import missing

    class It:
        def files(self, step): return ["x"]
        def open_questions(self, step): return []
        def done(self, step): return step == "sequences"

    eq = {"A": {"tag": "EF-1", "family": None, "sequence": None},
          "B": {"tag": "VAV-1", "family": "vav", "sequence": None},
          "C": {"tag": "AHU-1", "family": "ahu", "sequence": "s1"}}
    gaps = missing(It(), {"equip": eq})
    seq = [t for s, _, t in gaps if s == "sequences"]
    assert seq and "VAV" in seq[0]


def test_twin_copes_with_units_of_unknown_family():
    """A unit whose tag the rules do not know has family None: the building view (2D/3D) must draw it as "other",
    not crash sorting the legend (Troop D VFD-01, MSU FC-1.16)."""
    from projectmodel.intake import twin

    unit = lambda tag, fam: {"normal": tag, "tag": tag, "family": fam, "class": None, "floor": "L1",  # noqa: E731
                             "xy": [5, 5], "room": None, "facts": [tag], "status": "proposed", "room_status": None,
                             "rel": [], "points": [], "controller": None, "sequence": None, "bms": None}
    b = {"floors": [{"id": "L1", "name": "Level 1", "sheet": "M-101", "crop": [0, 0, 10, 10]}], "rooms": [],
         "equip": {"VFD-01": unit("VFD-01", None), "VAV-1": unit("VAV-1", "vav")}}
    d = twin.payload(b, {"L1": {}}, None, {})
    assert {u["fam"] for u in d["floors"][0]["units"]} == {"other", "vav"}
    assert [x["fam"] for x in d["legend"]] == ["other", "vav"]


@pytest.mark.skipif(not steps.TEST_PACKAGE.exists(), reason="no test package")
def test_a_building_from_an_example_lists_the_whole_example_set(tmp_path, monkeypatch):
    """Documents shows every document of the example the building was started from: the ones the setup read (as its
    own files, marked as the example's) and the ones it has not read yet (read-only, from the example)."""
    from projectmodel.intake import state
    monkeypatch.setattr(state.Intake.__init__, "__defaults__", (tmp_path / "intake",))
    monkeypatch.setattr(library, "LIBRARY", tmp_path / "library")
    monkeypatch.setattr(library, "RAW", tmp_path / "raw")
    monkeypatch.setattr(library, "DOCUMENTS", tmp_path / "documents")
    it = Intake.create("Troop D copy", root=tmp_path / "intake", example="troop_d")
    plans = examples.file_for("troop_d", "plans")
    it.add_file("plans", plans.name, plans.read_bytes())
    it.save()
    docs = library.documents(f"{it.slug}/documents")
    by_step = {d.step: d for d in docs}
    assert set(by_step) == set(examples.get("troop_d").docs)  # the whole set, each once
    assert by_step["plans"].origin == "setup" and "from the example Troop D Crime Lab" in by_step["plans"].note
    rest = [d for d in docs if d.step != "plans"]
    assert rest and all(d.origin == "example" and not d.editable and d.path.is_file() for d in rest)
    with pytest.raises(ValueError):
        library.delete(f"{it.slug}/documents", rest[0])
    # a building that was not started from an example lists only what it was given
    own = Intake.create("Own building", root=tmp_path / "intake")
    assert library.documents(f"{own.slug}/documents") == []
