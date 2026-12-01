"""The guided setup's knowledge step and Review extras through the API, as the React app drives them (Streamlit had
them in views/add_building.py): rules and notes added, listed, exported and removed, each in the person's journal;
the facts that wait for the expert accepted in one click; the spot-check report; the graph downloaded."""
import json

import pytest
from fastapi.testclient import TestClient

from projectmodel import library
from projectmodel.api.main import create_app
from projectmodel.intake import state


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


def _fact(fid, conf, agree=False):
    return {"id": fid, "kind": "room", "label": f"Room {fid}", "data": {"number": fid, "name": "Office",
            **({"agree": True, "agree_confidence": 0.8} if agree else {})},
            "src": {"file": "plans.pdf", "page": 1}, "method": "llm", "conf": conf, "step": "plans", "ask": None}


def test_knowledge_rules_notes_and_review_extras(client):
    assert client.post("/api/memory/consent", json={"recording": True}).status_code == 200
    slug = client.post("/api/setup", json={"name": "Knowledge test"}).json()["slug"]

    k = client.get(f"/api/setup/{slug}/knowledge").json()
    assert k["tags"] == [] and k["prompts"] and "building" in k["targets"]
    assert "VAV" in k["classes"]["equipment"] and k["families"]

    bad = client.post(f"/api/setup/{slug}/knowledge/tag", json={"prefix": "XV", "cls": "Not_A_Class", "family": "vav"})
    assert bad.status_code == 422
    k = client.post(f"/api/setup/{slug}/knowledge/tag",
                    json={"prefix": "xv-", "cls": "VAV", "family": "vav", "terminal": True}).json()
    assert k["tags"][0]["prefix"] == "XV" and k["tags"][0]["terminal"]
    pt = k["classes"]["point"][0]
    k = client.post(f"/api/setup/{slug}/knowledge/term", json={"phrase": "Disch Temp", "cls": pt}).json()
    assert k["terms"][0]["class"] == pt
    k = client.post(f"/api/setup/{slug}/knowledge/note", json={"target": "building", "topic": "operations",
                                                                 "body": "Night setback is off in July.",
                                                                 "author": "Facility manager"}).json()
    assert k["notes"][0]["body"].startswith("Night setback")
    assert client.post(f"/api/setup/{slug}/knowledge/note", json={"target": "unit:nope", "topic": "other",
                                                                  "body": "x", "author": "y"}).status_code == 422

    y = client.get(f"/api/setup/{slug}/knowledge.yaml")
    assert y.status_code == 200 and "XV" in y.text and "Night setback" in y.text

    # every addition is in the person's journal (D5)
    eps = client.get("/api/memory/journal").json()
    actions = {e.get("action") for e in eps["episodes"]}
    assert {"knowledge_tag", "knowledge_term", "knowledge_note"} <= actions

    k = client.delete(f"/api/setup/{slug}/knowledge/terms/0").json()
    assert k["terms"] == []
    assert client.delete(f"/api/setup/{slug}/knowledge/terms/5").status_code == 404

    # a YAML file in the export's shape is added as it is
    files = {"file": ("rules.yaml", y.text.encode(), "application/x-yaml")}
    out = client.post(f"/api/setup/{slug}/knowledge/file", files=files).json()
    assert out["proposals"] is None and not out["problems"]

    # facts no document contradicted wait for the expert: two groups, accepted in one click
    it = state.Intake(slug)
    it.set_step("plans", [_fact("101", 0.6, agree=True), _fact("102", 0.6), _fact("103", 0.99)], [])
    w = client.get(f"/api/setup/{slug}/waiting").json()
    assert [r["id"] for r in w["agree"]] == ["101"] and [r["id"] for r in w["single"]] == ["102"]
    assert client.post(f"/api/setup/{slug}/waiting/accept", json={"ids": ["101", "103", "nope"]}).json() == {"confirmed": 1}
    w = client.get(f"/api/setup/{slug}/waiting").json()
    assert w["agree"] == [] and len(w["single"]) == 1

    sc = client.get(f"/api/setup/{slug}/spotcheck").json()
    assert "total" in sc and "rate" in sc

    g = client.get(f"/api/setup/{slug}/export.json")
    assert g.status_code == 200 and "attachment" in g.headers["content-disposition"]
    data = json.loads(g.text)
    assert data["building"] == "Knowledge test" and {f["id"] for f in data["facts"]} == {"101", "102", "103"}
    assert all(f["src"]["file"] == "plans.pdf" for f in data["facts"])  # provenance travels with it
