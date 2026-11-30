"""The pages moved from Streamlit into the React shell in F1 (Graphics, Sequences, Data tables, Location, Notes): their
API routes, over a store with Alpha (names + paths) mapped in it. Every fact they return carries its provenance; every
change a person makes goes through the memory hook (an episode in their journal once they agreed)."""
import csv
import io
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from projectmodel import journal, locate
from projectmodel.adapters.haystack import read_blind_export
from projectmodel.api import location as location_api
from projectmodel.api.main import create_app
from projectmodel.db.store import Store
from projectmodel.knowledge_model import load_knowledge_model
from projectmodel.mapper.pipeline import Mapper

ROOT = Path(__file__).resolve().parents[1]
P = "alpha/names_paths"
API = f"/api/projects/{P}"
ME = "ana.tester@example.com"
PROV = {"source_file", "source_ref", "method", "confidence", "status", "revision"}


@pytest.fixture(scope="module")
def db(tmp_path_factory):
    db = tmp_path_factory.mktemp("db") / "kg.sqlite"
    s = Store(db)
    Mapper(load_knowledge_model()).run(read_blind_export(ROOT / "data/blind/alpha/names_paths.csv"), s, P)
    journal.set_consent(s, ME, True)
    s.conn.close()
    return db


@pytest.fixture(scope="module")
def client(db):
    mp = pytest.MonkeyPatch()
    mp.setenv("PM_DEV_USER", ME)
    mp.delenv("GOOGLE_MAPS_API_KEY", raising=False)
    mp.delenv("GOOGLE_MAPS_BROWSER_KEY", raising=False)
    app = create_app(db, seed=False, serve_web=False)
    with TestClient(app) as c:
        yield c
    mp.undo()
    from projectmodel.db import backend
    backend.SQLITE_ANY_THREAD = False


def test_graphics_coverage_and_drawings(client):
    d = client.get(f"{API}/graphics").json()
    t = d["totals"]
    assert t["types_needing"] > 0 and 0 < t["bound"] <= t["points"] and t["units_pass"] <= t["units_qa"]
    ahu = next(ty for ty in d["types"] if ty["class"] == "AHU")
    unit = ahu["units"][0]
    assert ahu["has_graphic"] and unit["has_3d"] and PROV <= set(unit["prov"])
    # Alpha is a Haystack site: no floors, and the page says why
    assert d["levels"] == [] and "no floors" in d["floors_why"]
    assert client.get(f"{API}/graphics/drawing", params={"kind": "floor"}).status_code == 404
    for kind in ("water", "air"):
        g = client.get(f"{API}/graphics/drawing", params={"kind": kind, "theme": "light"}).json()
        assert g["svg"].startswith("<svg") and g["qa"]["status"] in ("pass", "warn", "fail")
        assert g["placed"] and all(PROV <= set(p["prov"]) for p in g["placed"])
        # every feeds link drawn is listed with its provenance
        assert g["links"] and all(lk["rel"] == "feeds" and PROV <= set(lk["prov"]) for lk in g["links"])
        assert g["simulated"]
    assert client.get(f"{API}/graphics/drawing", params={"kind": "nope"}).status_code == 422


def test_sequences_resolve_against_the_graph(client):
    d = client.get(f"{API}/sequences").json()
    assert d["kind"] == "document" and d["source_file"] == "data/documents/alpha/sequences.yaml"
    assert len(d["sequences"]) >= 1
    for q in d["sequences"]:
        assert q["counts"].get("ok", 0) > 0
        assert all(f["status"] in ("conflict", "gap") for f in q["findings"])
        assert all(PROV <= set(n["prov"]) for n in q["nodes"])
    found = [f for q in d["sequences"] for f in q["findings"]]
    assert any(f["status"] == "gap" for f in found)
    conflict = next(f for f in found if f["status"] == "conflict")
    assert conflict["expected"] and conflict["node"]["class"] != conflict["expected"]
    page = client.get(f"{API}/sequences/page", params={"theme": "light", "mode": "sim"})
    assert page.status_code == 200 and 'data-theme="light"' in page.text and '"start_mode":"sim"' in page.text


def test_data_tables_carry_provenance_and_download(client):
    t = {x["name"]: x["rows"] for x in client.get(f"{API}/tables").json()["tables"]}
    assert t["points"] == 1842 and t["equipment"] > 0 and t["links"] > 0
    pts = client.get(f"{API}/tables/points").json()
    assert len(pts["rows"]) == 1842 and {"equipment", *PROV} <= set(pts["columns"])
    assert sum(1 for r in pts["rows"] if r["equipment"]) > 1500  # names + paths places most points on equipment
    links = client.get(f"{API}/tables/links").json()["rows"]
    assert {"src", "rel", "dst"} <= set(links[0]) and PROV <= set(links[0])
    assert client.get(f"{API}/tables/nope").status_code == 404
    r = client.get(f"{API}/tables/links/csv", params={"q": "feeds AHU-2"})
    assert r.headers["content-type"].startswith("text/csv") and "alpha_names_paths_links.csv" in r.headers["content-disposition"]
    rows = list(csv.DictReader(io.StringIO(r.text)))
    assert rows and all(x["rel"] == "feeds" and "AHU-2" in (x["src"] + x["dst"]) for x in rows)


class FakeGeocoder:
    name = "openstreetmap"

    def __init__(self):
        self.asked = []

    def search(self, q):
        self.asked.append(q)
        return [locate.Location("Main St 1, Testville", 46.5, 6.6, "openstreetmap", "way/1", {"city": "Testville"},
                                "building", q)]


def test_location_search_save_and_journal(client, db, monkeypatch):
    g = FakeGeocoder()
    monkeypatch.setattr(location_api, "geocoder", lambda: g)
    before = client.get(f"{API}/location").json()
    assert before["provider"] == "openstreetmap" and before["name"] == "Alpha"
    found = client.get(f"{API}/location/search", params={"q": "Main St 1"}).json()
    assert g.asked == ["Main St 1"]  # only the typed text goes out
    place = found["places"][0]
    assert place["map"]["kind"] == "openstreetmap" and "openstreetmap.org" in place["map"]["url"]
    assert client.post(f"{API}/location", json={"location": {"address": "x", "lat": 1, "lng": 2}}).status_code == 422
    r = client.post(f"{API}/location", json={"location": place}).json()
    s = r["saved"]
    assert s["address"] == "Main St 1, Testville" and s["provider"] == "openstreetmap" and s["query"] == "Main St 1"
    assert s["confirmed_by"] == "Ana Tester" and s["method"] == "human" and s["confirmed_at"]
    assert r["map"]["kind"] == "openstreetmap" and r["episode"]
    st = Store(db)
    ep = journal.episode(st, r["episode"])
    st.conn.close()
    assert ep["kind"] == "edit" and ep["action"] == "locate" and "Main St 1" in ep["summary"]
    # with a Google key the map is Google's page, served here
    monkeypatch.setenv("GOOGLE_MAPS_BROWSER_KEY", "browser-key")
    m = client.get(f"{API}/location").json()["map"]
    assert m["kind"] == "google"
    page = client.get(m["url"])
    assert page.status_code == 200 and "browser-key" in page.text


def test_notes_add_edit_resolve_and_orphaned(client, db):
    assert client.get(f"{API}/notes").json()["notes"] == []
    r = client.post(f"{API}/notes", json={"target_kind": "node", "target_id": "eq:Airside AHU-2", "topic": "history",
                                          "body": "Supply fan replaced in 2019"}).json()
    n = r["note"]
    assert n["author"] == "Ana Tester" and n["source"] == "manual" and n["status"] == "active" and r["episode"]
    assert n["target"]["class"] == "AHU" and PROV <= set(n["target"]["prov"])
    st = Store(db)
    assert journal.episode(st, r["episode"])["kind"] == "note"
    st.conn.close()
    assert client.post(f"{API}/notes", json={"target_kind": "node", "target_id": "eq:nope", "body": "x"}).status_code == 404
    assert client.post(f"{API}/notes", json={"topic": "weather", "body": "x"}).status_code == 422
    client.post(f"{API}/notes", json={"topic": "operations", "body": "Night setback starts at 8 pm"})
    # a note whose target leaves the graph is orphaned, and listed first
    st = Store(db)
    st.conn.execute("INSERT INTO notes (project, target_kind, target_id, target_label, topic, body, author)"
                    " VALUES (?, 'node', 'pt:gone', 'Old sensor', 'naming', 'It was called T1', 'Bo')", (P,))
    st.conn.commit()
    st.conn.close()
    d = client.get(f"{API}/notes").json()
    assert d["orphaned"] == 1 and d["notes"][0]["orphaned"] and d["notes"][0]["target"] is None
    assert d["notes"][1]["target_kind"] == "project" and set(d["authors"]) == {"Ana Tester", "Bo"}
    nid = n["id"]
    r = client.patch(f"{API}/notes/{nid}", json={"body": "Supply fan replaced in 2019, motor in 2022"}).json()
    assert r["note"]["body"].endswith("2022") and r["note"]["status"] == "active"
    r = client.patch(f"{API}/notes/{nid}", json={"status": "resolved"}).json()
    assert r["note"]["status"] == "resolved"
    st = Store(db)
    eps = journal.episodes(st, ME, project=P, kind="note")
    st.conn.close()
    assert {"add", "edit", "resolve"} <= {e["action"] for e in eps}
    assert client.patch(f"{API}/notes/{nid}", json={"status": "deleted"}).status_code == 422
    assert client.patch(f"{API}/notes/99999", json={"status": "active"}).status_code == 404


def test_menu_entries_moved(client):
    nav = (ROOT / "web/src/nav.ts").read_text()
    main = (ROOT / "web/src/main.tsx").read_text()
    from projectmodel.agent import actions
    for key in ("graphics", "sequences", "data", "location", "notes"):
        line = next(x for x in nav.splitlines() if f'key: "{key}"' in x)
        assert "later" not in line, key
        assert f'path: "{key}"' in main, key
        assert any(k.startswith(f"{key}:") and v == ("navigate", {"page": key}) for k, v in actions.COVERAGE.items()), key
