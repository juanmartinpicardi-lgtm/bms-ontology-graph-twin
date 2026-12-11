"""F1 part 2: the pages that moved from Streamlit to the React app, through their API, over a store with Alpha mapped:
the Overview pages (api/overview.py), the knowledge model (km.py), tribal knowledge shared and per project (tribal.py),
the equipment library with a person's approve and reject (library.py), and the accuracy page (accuracy.py, Q1).

Every action that changes data is checked for its trace: who (the signed-in person), how (method human) and the
journal episode (memory_hooks.action, D5). The library and knowledge/ are copies; the repo's files never change."""
import json
import re
import shutil
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from projectmodel.adapters.haystack import read_blind_export
from projectmodel.api import accuracy, library
from projectmodel.api.main import create_app
from projectmodel.conventions import scopes_for
from projectmodel.db.store import Store
from projectmodel.equipment_library.catalog import LIBRARY_DIR
from projectmodel.intake import state
from projectmodel.knowledge_model import load_knowledge_model
from projectmodel.mapper.pipeline import Mapper
from projectmodel.memory import KNOWLEDGE_DIR
from projectmodel.story_html import ROUTES, route

ROOT = Path(__file__).resolve().parents[1]
P = "alpha/names_paths"
API = f"/api/projects/{P}"
ME = "dev@localhost"


@pytest.fixture(scope="module")
def env(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("f1")
    shutil.copytree(KNOWLEDGE_DIR, tmp / "knowledge")
    shutil.copytree(LIBRARY_DIR, tmp / "library")
    mp = pytest.MonkeyPatch()
    mp.setenv("PM_KNOWLEDGE_DIR", str(tmp / "knowledge"))
    mp.setenv("PM_DEV_USER", ME)
    mp.setattr(library, "LIBRARY", tmp / "library")
    from projectmodel import library as doclib  # the projects' documents: this module's own folder
    mp.setattr(doclib, "LIBRARY", tmp / "documents")
    mp.setattr(state, "INTAKE_DIR", tmp / "intake")
    mp.setattr(state.Intake.__init__, "__defaults__", (tmp / "intake",))
    mp.delenv("PM_BUCKET", raising=False)
    yield tmp
    mp.undo()


@pytest.fixture(scope="module")
def client(env):
    db = env / "kg.sqlite"
    s = Store(db)
    Mapper(load_knowledge_model(conventions=scopes_for(P))).run(
        read_blind_export(ROOT / "data/blind/alpha/names_paths.csv"), s, P)
    s.conn.close()
    app = create_app(db, seed=False, serve_web=False)
    with TestClient(app) as c:
        c.post("/api/memory/consent", json={"recording": True})
        yield c
    from projectmodel.db import backend
    backend.SQLITE_ANY_THREAD = False


def journal(c, **params) -> list[dict]:
    return c.get("/api/memory/journal", params=params).json()["episodes"]


# Overview ------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("key,title", [("ontology", "Brick at the core"), ("idea", ""),
                                       ("flow", "First the graph. Then the agents.")])
@pytest.mark.parametrize("theme", ["dark", "light"])
def test_overview_pages_are_documents_in_both_themes(client, key, title, theme):
    r = client.get(f"/api/overview/{key}/page", params={"theme": theme})
    assert r.status_code == 200, r.text
    html = r.text
    assert html.startswith("<!doctype html>") and f'data-theme="{theme}"' in html and title.replace("'", "&#x27;") in html
    # every link opens a page of the React app (data-to), never a Streamlit file
    for to in re.findall(r'data-to="([^"]+)"', html):
        assert to.startswith("/") and ".py" not in to, to


def test_overview_page_list_and_unknown_page(client):
    keys = {p["key"] for p in client.get("/api/overview").json()["pages"]}
    assert keys == {"flow", "idea", "ontology", "tour"}
    for gone in ("architecture", "roadmap", "why", "how"):
        assert client.get(f"/api/overview/{gone}/page").status_code == 404
    assert client.get("/api/overview/nope/page").status_code == 404


def test_links_route_to_the_react_app():
    assert route("views/workflow.py") == "/flow"
    assert route("views/equipment_3d.py", {"project": P, "equip": "eq:Airside AHU-2", "scenario": "chw_warm"}) == \
        "/p/alpha/names_paths/equipment?equip=eq%3AAirside+AHU-2&scenario=chw_warm"
    assert route("tree_app.py") == "/p/{project}/tree"
    nav = (ROOT / "web/src/nav.ts").read_text()
    keys = set(re.findall(r'\{ key: "([\w-]+)"', nav))
    for page, to in ROUTES.items():   # each target is a page of the menu
        assert to.strip("/") in keys | {"projects", "setup"}, page


def test_complete_graph_page_is_gone(client):
    """Round 2, item 11: the Complete graph section left the React app (Overview, nav, routes, agent actions)."""
    assert client.get("/api/overview/complete").status_code in (404, 405)
    assert "complete" not in {p["key"] for p in client.get("/api/overview").json()["pages"]}


def test_agent_tours(client):
    d = client.get("/api/overview/tour").json()
    assert d["mapped"] and [c["key"] for c in d["cases"]] == ["root", "test", "impact", "tribal"]
    r = client.get("/api/overview/tour/page", params={"case": "impact", "theme": "dark"})
    assert r.status_code == 200 and 'data-theme="dark"' in r.text
    assert client.get("/api/overview/tour/page", params={"case": "nope"}).status_code == 404


# Knowledge model -----------------------------------------------------------------------------------------------------

def test_knowledge_model_explorer(client):
    s = client.get("/api/km").json()
    assert s["classes"] > 100 and s["templates"] >= 6 and s["project"] == P and s["ground_truth"]
    e = client.get("/api/km/explore", params={"project": P, "accept": 0.8}).json()
    vav = next(c for c in e["classes"] if c["class"] == "VAV")
    assert vav["instances"] > 0 and vav["kind"] == "equipment"
    assert any(t["template"] == "vav" for t in e["templates"]) and e["relations"] and e["missing"] is not None
    d = client.get("/api/km/classes/VAV", params={"project": P}).json()
    assert d["ancestors"][0] == "Terminal_Unit" and "RVAV" in d["children"] and d["examples"]
    assert client.get("/api/km/classes/Not_A_Class").status_code == 404
    c = client.get("/api/km/conventions", params={"project": P}).json()
    assert c["scopes"] == [x for x in c["configured"] if x in c["available"]] and not c["problems"]
    assert client.get("/api/km/explore", params={"project": "nope/x"}).status_code == 404


# Equipment library ---------------------------------------------------------------------------------------------------

def test_library_lists_and_opens_entries(client):
    d = client.get("/api/library").json()
    assert d["entries"] and d["counts"]["waiting"] == sum(r["status"] == "proposed" for r in d["entries"])
    one = d["entries"][0]["id"]
    e = client.get(f"/api/library/entries/{one}").json()
    assert e["entry"]["id"] == one and "points" in e and "documents" in e
    assert client.get("/api/library/entries/..%2F..%2Fetc").status_code == 404
    assert client.get("/api/library/controllers").json()["controllers"]


def test_library_lists_controllers_filters_and_document_slots(client):
    d = client.get("/api/library").json()
    assert d["controllers"] and all(c["kind"] == "controller" for c in d["controllers"])
    f = d["facets"]
    assert {"brand", "type", "kind", "status", "protocol"} <= set(f)
    assert sum(x["count"] for x in f["kind"]) == len(d["entries"]) + len(d["controllers"])
    assert all(x["label"] for x in f["type"])  # a family or a controller role, in words
    # every make-and-model entry shows the same slots, the empty ones too, so the page says what is missing
    e = client.get("/api/library/entries/daikin-dps").json()
    keys = [s["key"] for s in e["slots"]]
    assert keys[:5] == ["points", "manual", "wiring", "service", "data"]
    have = {s["key"]: s["documents"] for s in e["slots"]}
    assert have["points"] and have["points"][0]["type_label"] == "Protocol guide"
    # a wiring slot is filled only by a wiring diagram, or by the pages of a read manual a rule found (a section)
    assert all(x["type"] == "wiring_diagram" or x.get("section", {}).get("pages") for x in have["wiring"])
    # a controller: its inputs and outputs with the page they are read from, and its documents in the same slots
    c = client.get(f"/api/library/controllers/{d['controllers'][0]['id']}").json()
    assert c["io"] and c["controller"]["io_source"]["document"] and c["documents"]
    assert {s["key"] for s in c["slots"]} >= {"points", "manual", "wiring", "data"}
    assert client.get("/api/library/controllers/nope").status_code == 404


def test_library_pictures_are_listed_served_and_marked_as_illustrations(client):
    d = client.get("/api/library").json()
    have = [r for r in d["entries"] + d["controllers"] if r["picture"]]
    assert d["counts"]["pictured"] == len(have)
    if not have:
        pytest.skip("no picture kept yet")
    r = have[0]
    path = "controllers" if r["kind"] == "controller" else "entries"
    meta = client.get(f"/api/library/{path}/{r['id']}").json()["picture"]
    assert meta["illustration"] and meta["method"] in ("llm", "human") and meta["url"].startswith("/api/library/pictures/")
    img = client.get(meta["url"])
    assert img.status_code == 200 and img.headers["content-type"] == "image/webp"
    assert client.get("/api/library/pictures/..%2Fentries%2Fdaikin-dps%2Fentry").status_code == 404
    assert client.get("/api/library/pictures/nope").status_code == 404


def test_library_fixes_tab_and_document_files(client):
    # the Fixes tab: rows citing a document page, or what is missing; never invented rows
    f = client.get("/api/library/entries/representative-boiler/fixes").json()
    assert f["fixes"] == [] and f["missing"]["why"] == "stand_in" and f["categories"]
    f = client.get("/api/library/entries/car-mon-wxs-100/fixes").json()
    assert f["fixes"] == [] and f["missing"]["text"]
    assert client.get("/api/library/entries/nope/fixes").status_code == 404
    # a link-only document has no file here; a read one opens from the library's copy (or 404 when not on disk)
    e = client.get("/api/library/entries/lochinvar-knight").json()
    for d in e["documents"]:
        r = client.get(f"/api/library/entries/lochinvar-knight/documents/{d['id']}/file")
        assert r.status_code == (200 if d.get("file") and r.status_code == 200 else 404)
        if r.status_code == 200:
            assert r.headers["content-type"] == "application/pdf" and r.content[:5] == b"%PDF-"
    assert client.get("/api/library/entries/lochinvar-knight/documents/zz/file").status_code == 404
    review = client.post("/api/library/entries/representative-boiler/fixes/review", json={"decision": "approved"})
    assert review.status_code == 404  # nothing read: nothing to confirm


def test_library_entry_is_drawn_from_its_template_and_point_list(client):
    e = client.get("/api/library/entries/daikin-dps").json()
    g = e["graphic"]
    assert g["available"] and g["template"] == "rtu" and g["points_on"] > 0
    assert g["points_on"] + g["points_off"] == len(e["points"])
    page = client.get("/api/library/entries/daikin-dps/view?theme=dark")
    assert page.status_code == 200 and "Rebel Packaged Rooftop" in page.text and '"value_source":"simulated"' in page.text
    # an air-cooled chiller is drawn air-cooled (its variant.yaml), though it has condenser points
    assert "air_cooled" in client.get("/api/library/entries/daikin-agz-f").json()["graphic"]["options"]
    # every family has a template and a 3D builder now: no entry says "no drawing" (tests/test_library_3d.py checks
    # that one without a template says why)
    rows = client.get("/api/library").json()["entries"]
    assert all(r["graphic"] for r in rows), [r["id"] for r in rows if not r["graphic"]]
    assert client.get("/api/library/entries/car-mon-wxs-100/view").status_code == 200


def test_a_person_attaches_a_document_link(client, env):
    rows = client.get("/api/library").json()
    one = next(r["id"] for r in rows["entries"] if r["kind"] == "model" and not r["documents"])
    doc = {"type": "wiring_diagram", "title": "Field wiring diagram", "url": "https://example.com/wiring.pdf"}
    assert client.post(f"/api/library/entries/{one}/documents", json={**doc, "type": "poster"}).status_code == 422
    assert client.post(f"/api/library/entries/{one}/documents", json={**doc, "url": "wiring.pdf"}).status_code == 422
    r = client.post(f"/api/library/entries/{one}/documents", json=doc)
    assert r.status_code == 200, r.text
    d = r.json()
    got = next(s for s in d["slots"] if s["key"] == "wiring")["documents"][0]
    assert got["method"] == "human" and got["added_by"].startswith(ME) and not got["read"]
    assert "wiring.pdf" in (env / "library/entries" / one / "documents.yaml").read_text()
    ep = next(e for e in journal(client, kind="review") if e["id"] == d["episode"])
    detail = ep["detail"] if isinstance(ep["detail"], dict) else json.loads(ep["detail"])
    assert ep["action"] == "library_document_attached" and detail["method"] == "human" and detail["target"] == one
    assert client.post(f"/api/library/entries/{one}/documents", json=doc).status_code == 422  # once
    # a controller keeps what people attach beside its profile, which stays as written
    cid = rows["controllers"][0]["id"]
    r = client.post(f"/api/library/controllers/{cid}/documents", json={**doc, "title": "Controller wiring"})
    assert r.status_code == 200, r.text
    assert next(s for s in r.json()["slots"] if s["key"] == "wiring")["documents"][0]["method"] == "human"
    assert cid in (env / "library/controller_documents.yaml").read_text()


def test_a_person_approves_and_rejects_library_entries(client, env):
    rows = client.get("/api/library").json()["entries"]
    stand_in = next(r["id"] for r in rows if r["kind"] == "representative" and r["status"] == "proposed")
    r = client.post(f"/api/library/entries/{stand_in}/review", json={"decision": "approved", "why": "template checked"})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["entry"]["status"] == "approved" and d["entry"]["approved_by"].startswith(ME)
    assert f"Approved by {ME} (method human" in d["entry"]["notes"] and "template checked" in d["entry"]["notes"]
    assert d["episode"]
    ep = next(e for e in journal(client, kind="review") if e["id"] == d["episode"])
    detail = ep["detail"] if isinstance(ep["detail"], dict) else json.loads(ep["detail"])
    assert ep["action"] == "library_approved" and detail["method"] == "human" and detail["entry"] == stand_in
    # decided once: a second decision is refused; the file under the library copy holds it
    assert client.post(f"/api/library/entries/{stand_in}/review", json={"decision": "rejected"}).status_code == 409
    assert "status: approved" in (env / "library/entries" / stand_in / "entry.yaml").read_text()
    other = next(r["id"] for r in rows if r["status"] == "proposed" and r["id"] != stand_in)
    d = client.post(f"/api/library/entries/{other}/review", json={"decision": "rejected"}).json()
    assert "entry" in d, (other, d)
    assert d["entry"]["status"] == "rejected" and d["entry"]["approved_by"] is None
    assert f"Rejected by {ME} (method human" in d["entry"]["notes"]
    assert client.post(f"/api/library/entries/{other}/review", json={"decision": "maybe"}).status_code == 422
    # the repo's library is untouched
    assert (LIBRARY_DIR / "entries" / stand_in / "entry.yaml").read_text().count("status: proposed") == 1


# Tribal knowledge ----------------------------------------------------------------------------------------------------

def _fix_twice(c, label: str, cls: str):
    pts = c.get(f"{API}/nodes", params={"kind": "point", "q": label, "limit": 50}).json()["nodes"]
    ids = [x["id"] for x in pts if x["label"] == label][:2]
    for i in ids:
        c.post(f"{API}/review/decide", json={"action": "fix", "ids": [i], "class": cls})
    return ids


def test_shared_tribal_knowledge_approve_and_reject(client, env):
    _fix_twice(client, "Occupied status", "Occupancy_Command")
    _fix_twice(client, "Clg Dmpr Pos. %", "Damper_Command")
    d = client.get("/api/tribal").json()
    assert d["where"] and d["min_fixes"] == 2 and any(r["project"] == P for r in d["captured"])
    props = {p["rule"]["class"]: p for p in d["proposals"]}
    assert {"Occupancy_Command", "Damper_Command"} <= set(props)
    occ = props["Occupancy_Command"]
    assert len(occ["evidence"]) >= 2 and all(e["by"] == ME for e in occ["evidence"])
    r = client.post(f"/api/tribal/proposals/{occ['id']}/reject", json={"why": "the key is wrong here"})
    assert r.status_code == 200 and r.json()["episode"]
    flow = props["Damper_Command"]
    r = client.post(f"/api/tribal/proposals/{flow['id']}/approve")
    assert r.status_code == 200, r.text
    assert "learned-conventions" in r.json()["saved"] and not r.json()["saved"].startswith(str(KNOWLEDGE_DIR))
    left = {p["id"] for p in client.get("/api/tribal").json()["proposals"]}
    assert occ["id"] not in left and flow["id"] not in left
    assert any(x.get("id") == flow["id"] or flow["id"] in json.dumps(x) for x in client.get("/api/tribal").json()["learned"])
    acts = {e["action"] for e in journal(client, kind="rule")}
    assert {"approve", "reject"} <= acts
    assert client.post("/api/tribal/proposals/nope/approve").status_code == 404
    assert client.post("/api/tribal/scan").json()["waiting"] >= 0


def test_project_tribal_knowledge_and_interview(client):
    d = client.get(f"{API}/tribal").json()
    assert d["project"] == P and [q["id"] for q in d["questions"]][:2] == ["contractor", "abbreviations"]
    r = client.post(f"{API}/tribal/interview", json={"person": "Sam, facilities lead",
                                                      "answers": {"contractor": "Acme Controls; they use CC for "
                                                                                "chiller condenser."}})
    assert r.status_code == 200, r.text
    assert r.json()["notes"] == 1 and r.json()["episode"]
    d = client.get(f"{API}/tribal").json()
    note = next(n for n in d["notes"] if n["source"] == "interview")
    assert note["author"] == "Sam, facilities lead" and "Acme Controls" in note["body"]
    assert client.post(f"{API}/tribal/interview", json={"person": " ", "answers": {}}).status_code == 422
    assert client.get("/api/projects/nope/x/tribal").status_code == 404


# Accuracy (Q1) -------------------------------------------------------------------------------------------------------

def test_accuracy_reads_the_report_as_is(client):
    d = client.get("/api/accuracy").json()
    raw = json.loads((ROOT / "reports/eval/accuracy.json").read_text())
    assert [j["job"] for j in d["jobs"]] == [j["job"] for j in raw["jobs"]] and d["floor_pct"] == raw["floor_pct"]
    for j, r in zip(d["jobs"], raw["jobs"]):
        assert j["machine_pct"] == r["machine_pct"] and j["auto"]["n"] == r["auto"].get("n")
        assert j["below_floor"] == (r["machine_pct"] < r["floor_pct"]) and bool(j["note"]) == j["below_floor"]
        assert j["model_label"]


def test_accuracy_model_cost_and_floor_note(client, monkeypatch, tmp_path):
    rep = {"date": "2026-11-30", "floor_pct": 85.0, "auto_target_pct": 98.0, "summary": {"jobs": 3},
           "cost_per_building": {"per_job": {"point_class:x": {"opus": 0.25, "vote:opus+argon": 0.37},
                                             "sketch_read (per sketch)": {"opus": 0.03}}},
           "jobs": [
               {"job": "point_class:x", "title": "X", "best": "x · rules + vote:opus+argon", "machine_pct": 97.2,
                "floor_pct": 85.0, "models": ["opus", "argon", "vote:opus+argon"],
                "auto": {"threshold": 0.9, "n": 811, "share_pct": 95.7, "right_pct": 98.2},
                "opus": {"default_today": "vote:opus+argon"}},
               {"job": "point_class:y", "title": "Y", "best": "y · rules alone", "machine_pct": 71.0, "floor_pct": 85.0,
                "models": ["opus"], "auto": {"n": 195, "share_pct": 11.6, "right_pct": 99.0}},
               {"job": "sketch_read", "title": "S", "best": "opus + rules", "machine_pct": 100.0, "floor_pct": 85.0,
                "models": ["opus"], "auto": {"n": 0, "note": "every unit waits in Review"}}]}
    f = tmp_path / "accuracy.json"
    f.write_text(json.dumps(rep))
    monkeypatch.setattr(accuracy, "REPORT", f)
    x, y, s = client.get("/api/accuracy").json()["jobs"]
    assert x["model"] == "vote:opus+argon" and x["cost_usd"] == 0.37 and x["cost_unit"] == "per building"
    assert x["model_label"] == "Vote: Claude Opus 5.5 + Gemini 4 Argon (price unconfirmed)" and not x["below_floor"]
    assert y["model"] is None and y["model_label"] == "Rules alone" and y["below_floor"]
    assert "Below the 85% floor" in y["note"] and "71.0%" in y["note"]
    assert s["model"] == "opus" and s["cost_usd"] == 0.03 and s["cost_unit"] == "per sketch"
    assert accuracy.model_of("rules + opus and argon vote", ["opus", "argon"]) == "vote:opus+argon"
    monkeypatch.setattr(accuracy, "REPORT", tmp_path / "none.json")
    assert client.get("/api/accuracy").status_code == 404


# The Streamlit pages still draw the same pages ------------------------------------------------------------------------

@pytest.mark.parametrize("view", ["ontology", "pitch", "workflow"])
def test_streamlit_overview_views_run(view):
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(str(ROOT / f"src/projectmodel/app/views/{view}.py"), default_timeout=120).run()
    assert not at.exception


def test_twin_is_realistic_with_its_place_and_weather(client, monkeypatch):
    """Round 2 items 5-7: the twin opens realistic, knows where the building is, and asks the app for the weather;
    the app reads it from Open-Meteo (no key, only coordinates), cached and logged."""
    from projectmodel import weather
    weather._cache.clear()
    sent = []
    def http(url):
        sent.append(url)
        if url.startswith(weather.FORECAST_URL):
            return {"timezone": "Europe/Zurich", "utc_offset_seconds": 3600, "current": {
                "weather_code": 61, "cloud_cover": 90, "rain": 1.2, "temperature_2m": 7.5, "is_day": 1}}
        return {"daily": {"time": [], "snowfall_sum": []}}
    monkeypatch.setattr(weather, "_http", http)
    page = client.get(f"{API}/views/twin").text
    assert f'"weather_url":"{API}/weather"' in page and '"label":"Rolle, Switzerland"' in page
    assert 'data-m="realistic" class="on"' in page and "env.js" in page
    env = client.get(f"{API}/weather").json()
    assert env["place"]["label"] == "Rolle, Switzerland"
    assert env["weather"]["kind"] == "rain" and env["weather"]["rain_mm"] == 1.2
    assert env["climate"]["from"].startswith("latitude")  # the archive answered nothing: the latitude rule
    assert all("Rolle" not in u and "latitude=46.46&longitude=6.32" in u for u in sent)
    client.get(f"{API}/weather")
    assert len(sent) == 2  # forecast and archive once each: the second visit is cached
    weather._cache.clear()


# Tribal knowledge capture: a dropped document, a voice interview, the document (tribal_capture.py) -------------------

READ = {"notes": [{"target_label": "AHU-2", "topic": "history", "body": "The supply fan motor was replaced in 2022.",
                   "quote": "AHU-2 supply fan motor replaced 2022"},
                  {"target_label": "the building", "topic": "operations", "body": "Night setback starts at 19:00.",
                   "quote": "setback from 7pm"}],
        "terms": [{"phrase": "Occupied status", "class": "Occupancy_Command", "quote": "OccSts is the command"}],
        "tags": [{"prefix": "crac", "class": "Computer_Room_Air_Conditioning", "family": "ahu", "quote": "CRAC units"}],
        "model": "opus", "cost_usd": 0.01}


def test_a_dropped_document_is_kept_read_and_filed_only_when_ticked(client, monkeypatch):
    from projectmodel import file_ai, library as doclib
    monkeypatch.setattr(file_ai, "propose_knowledge", lambda *a, **k: dict(READ))
    before = len(client.get(f"{API}/tribal").json()["notes"])
    r = client.post(f"{API}/tribal/file", files={"file": ("handover notes.txt", b"AHU-2 supply fan motor replaced 2022")})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["problem"] is None and len(d["notes"]) == 2 and d["source"] == "document" and d["ref"] == "handover notes.txt"
    # kept with the documents, in its own category; nothing filed yet
    docs = client.get(f"{API}/documents").json()["documents"]
    kept = next(x for x in docs if x["name"] == "handover notes.txt")
    assert kept["category"] == "Tribal knowledge" and kept["origin"] == "library"
    assert len(client.get(f"{API}/tribal").json()["notes"]) == before
    # the person ticks: notes on the unit they name, the term as a proposal or a note, the tag as a naming note
    items = ([{"kind": "note", "row": n} for n in READ["notes"]] + [{"kind": "term", "row": READ["terms"][0]}]
             + [{"kind": "tag", "row": READ["tags"][0]}])
    f = client.post(f"{API}/tribal/proposals", json={"file": "handover notes.txt", "person": "Sam, facilities lead",
                                                     "source": "document", "ref": "handover notes.txt", "items": items})
    assert f.status_code == 200, f.text
    assert f.json()["notes"] >= 3 and f.json()["episode"]
    t = client.get(f"{API}/tribal").json()
    fan = next(n for n in t["notes"] if "replaced in 2022" in n["body"])
    assert fan["target_kind"] == "node" and fan["target_label"].endswith("AHU-2") and fan["source"] == "document"
    assert fan["author"] == "Sam, facilities lead" and "“AHU-2 supply fan motor replaced 2022”" in fan["body"]
    assert any(n["target_kind"] == "project" and "Night setback" in n["body"] for n in t["notes"])
    assert any("CRAC is a Computer_Room_Air_Conditioning" in n["body"] for n in t["notes"])
    assert [c["name"] for c in t["captured"]] == ["handover notes.txt"]
    # the document: written from the notes, listed with the documents, read-only, and it follows the notes
    doc = t["document"]
    assert doc and doc["name"] == "Tribal knowledge - Alpha.md"
    md = client.get(f"{API}/tribal/document.md").text
    assert md.startswith("# Tribal knowledge: Alpha") and "## By unit" in md and "replaced in 2022" in md
    assert "handover notes.txt" in md and "Sam, facilities lead" in md
    listed = next(x for x in client.get(f"{API}/documents").json()["documents"] if x["id"] == doc["id"])
    assert listed["origin"] == "generated" and listed["category"] == "Tribal knowledge" and not listed["editable"]
    assert client.delete(f"{API}/documents", params={"id": doc["id"]}).status_code == 422
    assert doclib.find(P, doc["id"]).path.read_text() == md
    # nothing readable, or no model: the file is kept and the answer says why
    monkeypatch.setattr(file_ai, "propose_knowledge", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("AI is off")))
    r = client.post(f"{API}/tribal/file", files={"file": ("email.txt", b"hello")}).json()
    assert "could not be read by a model" in r["problem"] and r["notes"] == []
    assert client.post(f"{API}/tribal/file", files={"file": ("empty.txt", b"")}).status_code == 422


def test_a_voice_interview_is_kept_as_a_document_and_read(client, monkeypatch):
    from projectmodel import file_ai
    seen = {}

    def fake(content, name, *a, **k):
        seen["text"], seen["name"] = content.text, name
        return {"notes": [READ["notes"][1]], "terms": [], "tags": [], "model": "opus", "cost_usd": 0.0}
    monkeypatch.setattr(file_ai, "propose_knowledge", fake)
    turns = [{"heard": "", "said": "Thanks for your time. Who are you, and what do you do here?"},
             {"heard": "I'm Sam, I run facilities. We set back at seven.", "said": "Seven in the evening, every day?"}]
    r = client.post(f"{API}/tribal/interview/voice", json={"person": "Sam", "turns": turns})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["source"] == "interview" and d["ref"].startswith("i-") and d["person"] == "Sam" and len(d["notes"]) == 1
    assert d["file"].startswith("Interview - Sam - ") and d["file"].endswith(".md") and seen["name"] == d["file"]
    assert "**Sam:** I'm Sam, I run facilities." in seen["text"] and "**Interviewer:** Seven in the evening" in seen["text"]
    assert "the audio is not kept" in seen["text"]
    cap = client.get(f"{API}/tribal").json()["captured"]
    assert any(c["name"] == d["file"] and c["interview"] for c in cap)
    f = client.post(f"{API}/tribal/proposals", json={"file": d["file"], "person": "Sam", "source": "interview",
                                                     "ref": d["ref"], "items": [{"kind": "note", "row": d["notes"][0]}]})
    assert f.json()["notes"] == 1
    note = next(n for n in client.get(f"{API}/tribal").json()["notes"] if n["source_ref"] == d["ref"])
    assert note["source"] == "interview" and note["author"] == "Sam"
    assert client.post(f"{API}/tribal/interview/voice", json={"person": "Sam", "turns": [{"said": "Hello?"}]}).status_code == 422
    assert client.post(f"{API}/tribal/interview/voice", json={"person": " ", "turns": turns}).status_code == 422


def test_the_interviewer_live_session_listens_and_has_no_tools(client):
    from projectmodel.ai.config import AIConfig
    from projectmodel.ai import Router
    app = client.app
    app.state.agent_router = Router(AIConfig(project="test-project"), providers={})
    app.state.live_token = lambda cfg: {"token": "tok-123", "expires_at": 2e9, "kind": "test"}
    try:
        r = client.get(f"{API}/tribal/live")
        assert r.status_code == 200, r.text
        d = r.json()
    finally:
        del app.state.agent_router, app.state.live_token
    assert d["token"] == "tok-123" and d["tools"] == [] and d["voice"] == "Charon" and d["prompt"].startswith("tribal_interview")
    assert d["endpoints"][0]["url"].startswith("wss://")
    sys = d["system"]
    assert "The building is Alpha" in sys and "One short question at a time" in sys and "$" not in sys
    assert "Night setback" in sys           # what is already written down goes in, so it asks for what is missing
    assert "AHU" in sys                     # and the units by their names in the graph
