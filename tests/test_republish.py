"""Back to the build phase (round 2, item 1): a finished project offers its guided setup again, with its documents
and answers loaded; reading more and publishing again writes a new revision of the same project, never a second
project. And Finish streams its whole plan first, then each real stage it runs (the finish animation, item 4)."""
import pytest
from fastapi.testclient import TestClient

from projectmodel import library
from projectmodel.api.main import create_app
from projectmodel.intake import examples, state

from test_setup_e2e import events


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
    from projectmodel.db import backend
    backend.SQLITE_ANY_THREAD = False


def _read(client, slug: str, step: str) -> None:
    assert client.post(f"/api/setup/{slug}/steps/{step}/example").status_code == 200
    ev = events(client.post(f"/api/setup/{slug}/steps/{step}/read").text)
    assert ev[-1][0] == "done", ev[-3:]


def _finish(client, slug: str) -> tuple[str, list[tuple[str, dict]]]:
    ev = events(client.post(f"/api/setup/{slug}/finish/stream").text)
    assert ev[-1][0] == "done", ev[-3:]
    return ev[-1][1]["project"], ev


def test_publish_again_from_the_project_makes_a_new_revision(client):
    if not all(examples.available("troop_d", s) for s in ("schedules", "plans")):
        pytest.skip("the Troop D package is not on this machine")
    slug = client.post("/api/setup", json={"name": "Republish test", "example": "troop_d"}).json()["slug"]
    _read(client, slug, "schedules")

    project, ev = _finish(client, slug)
    # the plan comes first and names every stage; each then runs, in that order, and ends done
    plan = [d for n, d in ev if n == "plan"]
    assert len(plan) == 1 and ev[0][0] == "plan"
    titles = plan[0]["stages"]
    assert {"Writing the knowledge graph", "Binding points to the graphics", "Building the graphics",
            "Setting up the 3D render", "Preparing the agent"} <= set(titles)
    done = [d for n, d in ev if n == "stage" and d["state"] == "done"]
    assert [d["title"] for d in done] == titles
    assert len({d["id"] for d in done}) == len(done)  # one id per stage, so the browser keeps each one
    assert all(d["seconds"] is not None for d in done)
    written = next(d for d in done if d["title"] == "Writing the knowledge graph")
    assert written["detail"].startswith("revision ")  # what the stage did, said when it ends

    # the project points back to the setup it came from, with that revision
    card = client.get(f"/api/projects/{project}").json()
    assert card["setup"]["slug"] == slug and card["setup"]["revision"]
    first = card["setup"]["revision"]
    units = card["numbers"]["equipment"]

    # back in the build: the setup is as it was left (the documents read, the publication noted)
    b = client.get(f"/api/setup/{slug}").json()
    assert b["published"]["project"] == project
    assert next(s for s in b["steps"] if s["id"] == "schedules")["done"]

    # read one more document, publish again: the same project, a newer revision, no second project
    _read(client, slug, "plans")
    again, _ = _finish(client, slug)
    assert again == project
    card = client.get(f"/api/projects/{project}").json()
    assert card["setup"]["revision"] > first
    assert card["numbers"]["equipment"] >= units
    listed = [p["id"] for p in client.get("/api/projects", params={"all_inputs": True}).json()["projects"]]
    assert listed.count(project) == 1 and sum(p.startswith(f"{slug}/") for p in listed) == 1


def test_a_project_not_from_the_setup_has_no_way_back(client):
    from projectmodel.api.graph import setup_of
    assert setup_of("alpha/names_paths") is None   # a Haystack site: no guided setup behind it
    assert setup_of("nobody/documents") is None    # the setup was removed: nothing to go back to
