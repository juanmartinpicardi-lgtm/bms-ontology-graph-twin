"""One submittal, many steps (intake/page_pick.py): each step's pages are found in a whole package, a person confirms
them, and the step's reader reads only those pages with the file's own page numbers. Through the API as the React
app drives it: upload once, share the file with a second step, sort, pick, read."""
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from projectmodel import library
from projectmodel.api.main import create_app
from projectmodel.intake import examples, page_pick, pdfdoc, state, steps
from projectmodel.intake.state import Intake

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = steps.TEST_PACKAGE


def test_ranges_are_one_based():
    assert page_pick.ranges([4, 5, 6, 10]) == "5–7, 11"
    assert page_pick.ranges([]) == ""


@pytest.mark.parametrize("title, kind", [
    ("M5.0 MECHANICAL SCHEDULES", "schedule"), ("CONTROL LEGEND AND SEQUENCE OF OPERATIONS", "sequence"),
    ("FLOW DIAGRAMS", "flow"), ("CONTROLS", "controls"), ("LEVEL 1 - HVAC PLANS", "plan"),
    ("MECHANICAL & ELECTRICAL SITE PLAN", "other"), ("PLUMBING LEGEND, SCHEDULES, & DETAILS", "schedule"),
    ("AHU01 POINT SCHEDULE", "submittal"), ("GENERAL NOTES", None),
])
def test_kind_of_title(title, kind):
    assert page_pick.kind_of_title(title) == kind


def test_only_reads_the_picked_pages():
    f = PACKAGE / "4_controls_submittal.pdf"
    if not f.exists():
        pytest.skip("test package missing")
    n = pdfdoc.page_count(f)
    assert pdfdoc.pages(f) == list(range(n))
    with pdfdoc.only({f: [5, 2, 99]}):
        assert pdfdoc.pages(f) == [2, 5]  # sorted, and a page past the end is dropped
        with pdfdoc.only({}):
            assert pdfdoc.pages(f) == list(range(n))
    assert pdfdoc.pages(f) == list(range(n))


def test_a_steps_own_document_is_read_in_full():
    """A document dropped on its own step (Troop D's controls submittal) is ticked in full; its pages of other kinds
    (a sequence sheet, the room schedule) are marked Check, not dropped."""
    f = PACKAGE / "4_controls_submittal.pdf"
    if not f.exists():
        pytest.skip("test package missing")
    rows = page_pick.suggest(page_pick.sort_file(f), "submittal", own=True)
    assert all(r["suggested"] for r in rows)
    assert any(r["check"] for r in rows) and not all(r["check"] for r in rows)


def test_finds_each_steps_pages_in_a_whole_drawing_set():
    """The ITD bid set's steps were cut from the full set by hand (examples.py): the pick finds every one of those
    pages, and an electrical or plumbing plan is not ticked for the floor plans."""
    ex = examples.get("itd_d1_lab")
    path = ROOT / "data/raw" / ex.slug / ex.drawings
    if not path.is_file():
        pytest.skip("the ITD drawing set is not on this machine")
    rows = page_pick.sort_file(path)
    for step, doc in ex.docs.items():
        got = {r["page"] for r in page_pick.suggest(rows, step) if r["suggested"]}
        assert {p - 1 for p in doc.pages} <= got, step
    plans = {r["page"]: r for r in page_pick.suggest(rows, "plans")}
    assert not any(r["suggested"] for r in plans.values() if r["discipline"] in ("P", "FS"))


def test_a_step_reads_only_its_pick_and_keeps_page_numbers(tmp_path):
    f = PACKAGE / "2_equipment_schedules.pdf"
    if not f.exists():
        pytest.skip("test package missing")
    it = Intake.create("Pick test", root=tmp_path)
    it.add_file("schedules", f.name, f.read_bytes())
    steps.run(it, "schedules", lambda m: None)
    every = [x for x in it.facts("schedules", kind="equipment")]
    assert len(every) >= 70 and {x["src"]["page"] for x in every} == {0}  # the units are on the schedule sheet
    it.set_pick("schedules", f.name, [1, 2], [0, 1, 2, 3], by="tester")
    assert steps.stale(it, "schedules") == ["The pages you picked"]
    lines = []
    steps.run(it, "schedules", lines.append)
    assert not it.facts("schedules", kind="equipment")  # the schedule sheet was left out: no unit is read
    assert any("reading pages 2–3 (2 of 4), picked by tester" in line for line in lines)
    it.set_pick("schedules", f.name, [0], [0, 1, 2, 3], by="tester")
    steps.run(it, "schedules", lambda m: None)
    assert len(it.facts("schedules", kind="equipment")) == len(every)  # page numbers are the file's own
    assert not steps.stale(it, "schedules")


def _events(text: str) -> list[tuple[str, dict]]:
    out = []
    for block in text.split("\n\n"):
        name, data = "message", ""
        for line in block.splitlines():
            if line.startswith("event: "):
                name = line[7:]
            elif line.startswith("data: "):
                data += line[6:]
        if data:
            out.append((name, json.loads(data)))
    return out


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(state, "INTAKE_DIR", tmp_path / "intake")
    monkeypatch.setattr(state.Intake.__init__, "__defaults__", (tmp_path / "intake",))
    monkeypatch.setattr(state.Intake.create.__func__, "__defaults__", ("", tmp_path / "intake", False, None))
    monkeypatch.setattr(library, "LIBRARY", tmp_path / "library")
    monkeypatch.delenv("PM_BUCKET", raising=False)
    monkeypatch.delenv("PM_DATABASE_URL", raising=False)
    app = create_app(tmp_path / "kg.sqlite", seed=False, serve_web=False)
    with TestClient(app) as c:
        yield c
    from projectmodel.db import backend
    backend.SQLITE_ANY_THREAD = False


def test_one_file_two_steps_through_the_api(client):
    f = PACKAGE / "4_controls_submittal.pdf"
    if not f.exists():
        pytest.skip("test package missing")
    slug = client.post("/api/setup", json={"name": "Package once"}).json()["slug"]
    up = client.post(f"/api/setup/{slug}/steps/submittal/files", files={"files": (f.name, f.read_bytes(), "application/pdf")})
    assert up.status_code == 200
    # the pages are not known before the file is sorted
    assert client.get(f"/api/setup/{slug}/steps/submittal/pages", params={"file": f.name}).json()["sorted"] is False
    ev = _events(client.post(f"/api/setup/{slug}/files/sort", params={"file": f.name}).text)
    assert ev[-1] == ("done", {"pages": 24}) and any(n == "progress" for n, _ in ev)
    # the schedules step is offered the file, with the pages that look like schedules
    b = client.get(f"/api/setup/{slug}").json()
    sched = next(s for s in b["steps"] if s["id"] == "schedules")
    offer = next(o for o in sched["offers"] if o["file"] == f.name)
    assert offer["pages"] == 24 and offer["match"] >= 1
    assert client.post(f"/api/setup/{slug}/steps/schedules/share", json={"file": f.name}).status_code == 200
    view = client.get(f"/api/setup/{slug}/steps/schedules/pages", params={"file": f.name}).json()
    assert not view["own"] and view["pick"] is None and 0 < len(view["suggested"]) < 24
    # the submittal confirms its pages; the schedules view now shows them as read there
    sub = client.get(f"/api/setup/{slug}/steps/submittal/pages", params={"file": f.name}).json()
    assert sub["own"] and len(sub["suggested"]) == 24
    keep = [p for p in sub["suggested"] if p not in view["suggested"]]
    b = client.post(f"/api/setup/{slug}/steps/submittal/pages", json={"file": f.name, "pages": keep}).json()
    files = next(s for s in b["steps"] if s["id"] == "submittal")["files"]
    assert files[0]["picked"] == len(keep) and files[0]["pages"] == 24
    view = client.get(f"/api/setup/{slug}/steps/schedules/pages", params={"file": f.name}).json()
    assert {r["page"] for r in view["pages"] if "submittal" in r["picked_in"]} == set(keep)
    assert client.post(f"/api/setup/{slug}/steps/submittal/pages", json={"file": f.name, "pages": [99]}).status_code == 422
    # removing it from one step keeps the stored file for the other
    client.delete(f"/api/setup/{slug}/steps/schedules/files/{f.name}")
    assert client.get(f"/api/setup/{slug}/file", params={"file": f.name}).status_code == 200
