"""The guided setup from the first step to a project, through the API, as the React app drives it: an example
project's document at every step, read, a question answered by a person who agreed to be recorded, Finish, and the
project's pages open. On SQLite, and on Postgres when one is given (PM_TEST_DATABASE_URL), since the live app runs on
Postgres: there Finish failed with "relation episodes_fts does not exist" (the memory journal's SQLite-only index).

The same flow in the browser is tests/test_setup_ui.py."""
import json
import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from projectmodel import library
from projectmodel.api.main import create_app
from projectmodel.intake import examples, state

ROOT = Path(__file__).resolve().parents[1]
PG = os.environ.get("PM_TEST_DATABASE_URL")
BACKENDS = ["sqlite", pytest.param("postgres", marks=pytest.mark.skipif(not PG, reason="no Postgres: set "
                                                                                    "PM_TEST_DATABASE_URL"))]


def events(text: str) -> list[tuple[str, dict]]:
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


@pytest.fixture(params=BACKENDS)
def client(request, tmp_path, monkeypatch):
    monkeypatch.setattr(state, "INTAKE_DIR", tmp_path / "intake")
    monkeypatch.setattr(state.Intake.__init__, "__defaults__", (tmp_path / "intake",))
    monkeypatch.setattr(state.Intake.create.__func__, "__defaults__", ("", tmp_path / "intake", False, None))
    monkeypatch.setattr(library, "LIBRARY", tmp_path / "library")
    monkeypatch.delenv("PM_BUCKET", raising=False)
    if request.param == "postgres":
        monkeypatch.setenv("PM_DATABASE_URL", PG)
    else:
        monkeypatch.delenv("PM_DATABASE_URL", raising=False)
    app = create_app(tmp_path / "kg.sqlite", seed=False, serve_web=False)
    with TestClient(app) as c:
        yield c
    from projectmodel.db import backend
    backend.SQLITE_ANY_THREAD = False


def test_troop_d_from_the_first_step_to_a_project(client):
    if not all(examples.available("troop_d", s) for s in ("plans", "schedules", "sequences", "submittal", "bms")):
        pytest.skip("the Troop D package is not on this machine")
    # the person agreed to be recorded: every answer and Finish write to the journal (the path that failed live)
    assert client.post("/api/memory/consent", json={"recording": True}).status_code == 200
    b = client.post("/api/setup", json={"name": "Troop D e2e", "example": "troop_d"}).json()
    slug = b["slug"]
    loc = {"address": "425 East Phelps Street, Springfield, MO", "lat": 37.21, "lng": -93.29, "provider": "openstreetmap"}
    assert client.post(f"/api/setup/{slug}/location", json={"location": loc}).status_code == 200

    for step in ("plans", "schedules", "sequences", "submittal", "bms"):
        add = client.post(f"/api/setup/{slug}/steps/{step}/example")
        assert add.status_code == 200, add.text
        ev = events(client.post(f"/api/setup/{slug}/steps/{step}/read").text)
        assert ev[-1][0] == "done", ev[-3:]
        assert ev[-1][1]["facts"] > 0
        # each stage of the reading is said as it runs, with what reads it (rules or a named model)
        stages = [d for n, d in ev if n == "stage"]
        assert stages and all(s["by"] for s in stages), stages

    qs = client.get(f"/api/setup/{slug}/questions").json()["questions"]
    plain = [f for f in qs if not f["ask"].get("spot")]
    assert plain
    out = client.post(f"/api/setup/{slug}/facts/{plain[0]['id']}/answer", json={"status": "confirmed"})
    assert out.status_code == 200, out.text
    assert client.post(f"/api/setup/{slug}/questions/accept-all").status_code == 200

    fin = client.post(f"/api/setup/{slug}/finish")
    assert fin.status_code == 200, fin.text
    project = fin.json()["project"]
    assert fin.json()["building"]["published"]["project"] == project
    card = client.get(f"/api/projects/{project}").json()
    assert card["numbers"]["equipment"] > 20 and card["numbers"]["points"] > 100
    for page in ("tree", "documents", "sequences", "graphics"):
        assert client.get(f"/api/projects/{project}/{page}").status_code == 200, page
    assert client.get(f"/api/projects/{project}/views/twin").status_code == 200
    # the person's journal kept the answer and the publication
    kinds = {e["kind"] for e in client.get("/api/memory/journal").json()["episodes"]}
    assert {"setup_answer", "setup_published"} <= kinds
    assert client.get("/api/memory/journal", params={"q": "Published"}).json()["episodes"]
