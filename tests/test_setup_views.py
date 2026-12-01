"""What the guided setup shows beside each step (api/setup_views.py): an example's document to look through before
it is used (pages, sizes, sheet names, each page as an image, many at once as the viewer asks for them), the held-out
set never shown, and a building's document with what was read outlined on its page."""
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from projectmodel import library
from projectmodel.api.main import create_app
from projectmodel.intake import examples, state


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(state, "INTAKE_DIR", tmp_path / "intake")
    monkeypatch.setattr(state.Intake.__init__, "__defaults__", (tmp_path / "intake",))
    monkeypatch.setattr(state.Intake.create.__func__, "__defaults__", ("", tmp_path / "intake", False, None))
    monkeypatch.setattr(library, "LIBRARY", tmp_path / "library")
    monkeypatch.delenv("PM_BUCKET", raising=False)
    monkeypatch.delenv("PM_DATABASE_URL", raising=False)
    with TestClient(create_app(tmp_path / "kg.sqlite", seed=False, serve_web=False)) as c:
        yield c


def _example_with_pdf():
    for ex in ("troop_d", "msu_mbb", "itd_d1_lab"):
        if examples.available(ex, "plans"):
            return ex
    pytest.skip("no example floor plans on this machine")


def test_an_example_document_opens_before_it_is_used(client):
    ex = _example_with_pdf()
    d = client.get(f"/api/setup/examples/{ex}/plans/doc").json()
    assert d["kind"] == "pdf" and d["pages"] and all(p["w"] > 0 and p["h"] > 0 for p in d["pages"])
    # the viewer asks for several pages at once: PDFium is not thread-safe, so each must still draw
    n = min(4, len(d["pages"]))
    with ThreadPoolExecutor(8) as pool:
        got = list(pool.map(lambda i: client.get(f"/api/setup/examples/{ex}/plans/page.jpg?page={i % n}&width=600"),
                            range(12)))
    assert all(r.status_code == 200 and r.headers["content-type"] == "image/jpeg" for r in got)
    assert client.get(f"/api/setup/examples/{ex}/plans/page.jpg?page=999").status_code == 404


def test_the_held_out_set_is_never_shown(client):
    for path in ("doc", "page.jpg", "file"):
        assert client.get(f"/api/setup/examples/liberty_boe/plans/{path}").status_code == 404


def test_a_building_document_outlines_what_was_read(client):
    ex = _example_with_pdf()
    b = client.post("/api/setup", json={"name": "Views check", "example": ex}).json()
    slug = b["slug"]
    client.post(f"/api/setup/{slug}/steps/plans/example")
    b = client.get(f"/api/setup/{slug}").json()
    name = next(s for s in b["steps"] if s["id"] == "plans")["files"][0]["name"]
    d = client.get(f"/api/setup/{slug}/doc", params={"file": name}).json()
    assert d["kind"] == "pdf" and len(d["pages"]) >= 1
    assert client.get(f"/api/setup/{slug}/doc/page.jpg", params={"file": name, "page": 0, "width": 500}).status_code == 200
    assert client.get(f"/api/setup/{slug}/file", params={"file": name}).headers["content-type"] == "application/pdf"
    assert client.get(f"/api/setup/{slug}/doc", params={"file": "nope.pdf"}).status_code == 404
    # the viewer pages are served for the building as it stands (empty before anything is read)
    for view in ("twin", "graph", "sequences"):
        assert client.get(f"/api/setup/{slug}/views/{view}/page").status_code == 200
    assert client.get(f"/api/setup/{slug}/views/graph/data?sel=x").json()["select"] == "x"
