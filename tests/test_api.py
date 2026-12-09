"""The web API (src/projectmodel/api/) over a store with Alpha mapped in it: projects, the graph, review, documents,
the guided setup from start to finish, login, and the agent's streamed answer (with a scripted model).

Runs on SQLite, and on Postgres when PM_DATABASE_URL is set (scripts/test_postgres.sh)."""
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from projectmodel import library
from projectmodel.adapters.haystack import read_blind_export
from projectmodel.ai import Router, Scripted
from projectmodel.ai.config import AIConfig
from projectmodel.api.main import create_app
from projectmodel.db.store import Store
from projectmodel.intake import state
from projectmodel.knowledge_model import load_knowledge_model
from projectmodel.mapper.pipeline import Mapper

ROOT = Path(__file__).resolve().parents[1]
P = "alpha/names_paths"
API = f"/api/projects/{P}"


@pytest.fixture(scope="module")
def folders(tmp_path_factory):
    """The guided setup and added documents write to a temporary folder, not data/."""
    tmp = tmp_path_factory.mktemp("files")
    mp = pytest.MonkeyPatch()
    mp.setattr(state, "INTAKE_DIR", tmp / "intake")
    mp.setattr(state.Intake.__init__, "__defaults__", (tmp / "intake",))
    mp.setattr(state.Intake.create.__func__, "__defaults__", ("", tmp / "intake", False, None))
    mp.setattr(library, "LIBRARY", tmp / "library")
    mp.delenv("PM_BUCKET", raising=False)
    yield tmp
    mp.undo()


@pytest.fixture(scope="module")
def client(tmp_path_factory, folders):
    db = tmp_path_factory.mktemp("db") / "kg.sqlite"
    s = Store(db)
    Mapper(load_knowledge_model()).run(read_blind_export(ROOT / "data/blind/alpha/names_paths.csv"), s, P)
    s.conn.close()
    app = create_app(db, seed=False, serve_web=False)
    with TestClient(app) as c:
        yield c
    from projectmodel.db import backend
    backend.SQLITE_ANY_THREAD = False  # the rest of the suite keeps SQLite's default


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


# system and login --------------------------------------------------------------------------------------------

def test_health_and_me(client):
    h = client.get("/api/health").json()
    assert h["ok"] and h["auth"] == "dev"
    assert client.get("/api/me").json()["email"] == "dev@localhost"


def test_iap_login(client, monkeypatch):
    monkeypatch.setenv("PM_AUTH", "iap")
    monkeypatch.delenv("PM_IAP_AUDIENCE", raising=False)
    assert client.get("/api/projects").status_code == 401  # no proxy header: refused
    me = client.get("/api/me", headers={"X-Goog-Authenticated-User-Email": "accounts.google.com:ana.lopez@example.com"})
    assert me.json() == {"email": "ana.lopez@example.com", "name": "Ana Lopez", "via": "iap"}
    # with an audience, a header without a valid signed token is refused
    monkeypatch.setenv("PM_IAP_AUDIENCE", "/projects/1/locations/us-central1/services/projectmodel")
    r = client.get("/api/me", headers={"X-Goog-Authenticated-User-Email": "accounts.google.com:x@example.com",
                                       "X-Goog-IAP-JWT-Assertion": "not-a-token"})
    assert r.status_code == 401


# projects and the graph --------------------------------------------------------------------------------------

def test_projects_and_card(client):
    ps = client.get("/api/projects").json()["projects"]
    alpha = next(p for p in ps if p["id"] == P)
    assert alpha["numbers"]["points"] == 1842 and alpha["numbers"]["equipment"] > 100
    card = client.get(API).json()
    assert card["name"] == "Alpha" and card["completeness"]
    assert client.get("/api/projects/nope/names").status_code == 404


def test_twin_summaries_for_the_project_cards(client):
    t = client.get("/api/projects/twins").json()["twins"][P]
    assert t["source"] == "inferred" and t["equipment"] > 100  # Alpha's names carry no floors: laid out from the airside
    assert sum(lv["equipment"] for lv in t["levels"]) == t["equipment"]
    assert t["placed"] == 0 and not t["measured"]  # nothing placed from a fact: not measured, not a red 0%
    assert client.get("/api/projects/twins").json()["twins"][P] == t  # the second call is the cached one


def test_tree_nodes_and_provenance(client):
    tree = client.get(f"{API}/tree").json()
    assert tree["counts"]["points"] == 1842 and tree["roots"]
    vav = client.get(f"{API}/nodes", params={"kind": "equipment", "q": "vav", "limit": 5}).json()
    assert vav["nodes"] and all("vav" in (n["label"] + n["class"]).lower() for n in vav["nodes"])
    d = client.get(f"{API}/nodes/{vav['nodes'][0]['id']}").json()
    assert d["node"]["kind"] == "equipment"
    assert {"source_file", "method", "confidence", "status", "revision"} <= set(d["prov"])
    assert any(e["rel"] == "hasPoint" for e in d["out"])
    edges = client.get(f"{API}/edges", params={"rel": "feeds", "limit": 3}).json()
    assert edges["edges"] and edges["edges"][0]["prov"]["method"]


def test_viewers_are_served(client):
    for v in ("twin", "graph", "equipment"):
        r = client.get(f"{API}/views/{v}", params={"theme": "dark"})
        assert r.status_code == 200 and "<html" in r.text.lower()
    eq = client.get(f"{API}/equipment3d").json()
    assert eq["equipment"] and eq["types"]


# review ------------------------------------------------------------------------------------------------------

def test_review_accept_fix_reject(client):
    q = client.get(f"{API}/review").json()
    points = [i for i in q["items"] if i["target"] == "node" and i["kind"] == "point"]
    assert len(points) >= 3
    a, f, r = (p["id"] for p in points[:3])
    assert client.post(f"{API}/review/decide", json={"action": "accept", "ids": [a]}).json()["changed"] == 1
    assert client.post(f"{API}/review/decide", json={"action": "fix", "ids": [f],
                                                     "class": "Zone_Air_Temperature_Sensor"}).json()["changed"] == 1
    assert client.post(f"{API}/review/decide", json={"action": "reject", "ids": [r]}).json()["changed"] == 1
    for nid, status in ((a, "confirmed"), (f, "confirmed"), (r, "rejected")):
        d = client.get(f"{API}/nodes/{nid}").json()
        assert d["node"]["status"] == status and d["node"]["method"] == "human"
        assert d["review"]["by"] == "dev@localhost"  # the signed-in person
    assert client.get(f"{API}/nodes/{f}").json()["node"]["class"] == "Zone_Air_Temperature_Sensor"
    after = client.get(f"{API}/review").json()
    assert after["total"] == q["total"] - 3 and after["decided"] >= 3
    assert client.post(f"{API}/review/decide", json={"action": "fix", "ids": [a]}).status_code == 422
    classes = client.get(f"{API}/review/classes", params={"kind": "point"}).json()["classes"]
    assert any(c["id"] == "Zone_Air_Temperature_Sensor" for c in classes)


# documents ---------------------------------------------------------------------------------------------------

def test_documents_add_open_and_remove(client):
    before = client.get(f"{API}/documents").json()
    assert any(d["origin"] == "source" for d in before["documents"])  # the Haystack export, read-only
    r = client.post(f"{API}/documents", files=[("files", ("AHU-1 sequence.txt", b"Supply fan starts first.", "text/plain"))])
    doc = r.json()["added"][0]
    assert doc["origin"] == "library"
    assert client.get(f"{API}/documents/file", params={"id": doc["id"]}).content == b"Supply fan starts first."
    assert client.patch(f"{API}/documents", params={"id": doc["id"]}, json={"category": "Other"}).json()["category"] == "Other"
    src = next(d for d in before["documents"] if d["origin"] == "source")
    assert client.delete(f"{API}/documents", params={"id": src["id"]}).status_code == 422
    assert client.delete(f"{API}/documents", params={"id": doc["id"]}).json() == {"removed": doc["id"]}


def test_documents_replace_and_what_it_is(client, monkeypatch):
    """As in Streamlit's Documentation page: replace a file with a new version (source data stays read-only), and
    "What is this document?" asks a model once and keeps its answer."""
    from projectmodel import file_ai
    doc = client.post(f"{API}/documents", files=[("files", ("notes v1.txt", b"AHU-1 starts at 6.", "text/plain"))]).json()["added"][0]
    r = client.put(f"{API}/documents", params={"id": doc["id"]}, files={"file": ("notes v2.txt", b"AHU-1 starts at 5.", "text/plain")})
    assert r.status_code == 200, r.text
    new = r.json()["document"]
    assert new["name"] == "notes v2.txt" and new["id"] == doc["id"] and r.json()["reread"] is False
    assert client.get(f"{API}/documents/file", params={"id": doc["id"]}).content == b"AHU-1 starts at 5."
    src = next(d for d in client.get(f"{API}/documents").json()["documents"] if d["origin"] == "source")
    assert client.put(f"{API}/documents", params={"id": src["id"]}, files={"file": ("x.csv", b"a", "text/csv")}).status_code == 422

    assert client.get(f"{API}/documents/digest", params={"id": doc["id"]}).json() == {"digest": None}
    calls = []
    def fake(content, name, project, cats, store=None):
        calls.append(name)
        return {"title": "AHU-1 note", "summary": "When AHU-1 starts.", "equipment": ["AHU-1"], "useful_for": ["sequences"],
                "category": "Other", "model": "scripted", "cost_usd": 0.0}
    monkeypatch.setattr(file_ai, "digest", fake)
    got = client.post(f"{API}/documents/digest", params={"id": doc["id"]}).json()["digest"]
    assert got["title"] == "AHU-1 note"
    assert client.post(f"{API}/documents/digest", params={"id": doc["id"]}).json()["digest"] == got
    assert calls == ["notes v2.txt"]  # asked once, then kept
    client.delete(f"{API}/documents", params={"id": doc["id"]})


# the guided setup --------------------------------------------------------------------------------------------

def test_a_new_building_from_a_template_starts_with_its_documents(client):
    """Add a building (the wizard): an example preloads the steps it has on hand, another building's documents are
    copied in, and the type and floor area are kept."""
    from projectmodel.intake import examples
    b = client.post("/api/setup", json={"name": "Template test", "kind": "Laboratory", "area": "12,000",
                                        "example": "troop_d"}).json()
    assert (b["kind"], b["area"]) == ("Laboratory", "12,000")
    have = {s["id"]: len(s["files"]) for s in b["steps"]}
    on_hand = [s for s in ("plans", "schedules", "sequences", "submittal", "bms") if examples.available("troop_d", s)]
    assert on_hand and all(have[s] == 1 for s in on_hand)
    # a second building reuses the first one's documents, untouched
    c = client.post("/api/setup", json={"name": "Reuse test", "reuse": b["slug"]}).json()
    assert {s["id"]: len(s["files"]) for s in c["steps"]} == have
    assert c["reused_from"] == b["slug"] and c["example"] is None
    listed = {x["slug"]: x["files"] for x in client.get("/api/setup").json()["buildings"]}
    assert listed[c["slug"]] == {k: v for k, v in have.items() if v}
    assert client.post("/api/setup", json={"name": "Nope", "reuse": "no-such-building"}).status_code == 422
    for slug in (b["slug"], c["slug"]):
        client.delete(f"/api/setup/{slug}")


def test_step_0_finds_and_keeps_the_place_before_the_building_exists(client, monkeypatch):
    """Add a building's step 0: the map search works without a building, and the place confirmed there is saved with
    the new building (by the person, method human)."""
    from projectmodel import locate as loc_mod
    found = loc_mod.Location(address="425 East Phelps Street, Springfield, MO 65806", lat=37.21, lng=-93.29,
                             provider="openstreetmap", components={"city": "Springfield"}, kind="house")

    class Fake:
        name = "openstreetmap"

        def search(self, q):
            return [found] if "Phelps" in q else []

    monkeypatch.setattr(loc_mod, "get_geocoder", lambda key=None: Fake())
    r = client.get("/api/setup/locate", params={"q": "425 East Phelps Street"}).json()
    assert r["places"][0]["lat"] == 37.21 and r["broader"] is False
    place = r["places"][0]
    b = client.post("/api/setup", json={"name": "Step zero test", "address": place["address"], "location": place}).json()
    assert b["location"]["lat"] == 37.21 and b["location"]["method"] == "human"
    bad = client.post("/api/setup", json={"name": "Step zero bad", "location": {**place, "provider": "typed"}})
    assert bad.status_code == 422
    assert not any(x["name"] == "Step zero bad" for x in client.get("/api/setup").json()["buildings"])
    client.delete(f"/api/setup/{b['slug']}")


def test_guided_setup_from_start_to_project(client):
    idx = client.get("/api/setup").json()
    assert [s["id"] for s in idx["steps"]][:5] == ["plans", "schedules", "sequences", "submittal", "bms"]
    b = client.post("/api/setup", json={"name": "Api test building", "address": "1 Test Street"}).json()
    slug = b["slug"]
    assert client.post("/api/setup", json={"name": " "}).status_code == 422
    loc = {"address": "1 Test Street, Testville", "lat": 46.46, "lng": 6.34, "provider": "openstreetmap"}
    assert client.post(f"/api/setup/{slug}/location", json={"location": loc}).json()["location"]["lat"] == 46.46
    assert client.post(f"/api/setup/{slug}/location", json={"location": {**loc, "provider": "x"}}).status_code == 422
    assert client.post(f"/api/setup/{slug}/finish").status_code == 422  # nothing read yet

    csv = (ROOT / "test_packages/troop_d/5_bms_export.csv").read_bytes()
    up = client.post(f"/api/setup/{slug}/steps/bms/files", files=[("files", ("bms.csv", csv, "text/csv"))]).json()
    assert up["added"] == ["bms.csv"]
    bad = client.post(f"/api/setup/{slug}/steps/bms/files", files=[("files", ("x.pdf", b"%PDF-1.4", "application/pdf"))])
    assert bad.status_code == 422  # the BMS step takes CSV

    r = client.post(f"/api/setup/{slug}/steps/bms/read")
    assert r.headers["content-type"].startswith("text/event-stream")
    ev = events(r.text)
    assert any(n == "log" for n, _ in ev)
    done = ev[-1]
    assert done[0] == "done" and done[1]["facts"] > 0
    step = next(s for s in done[1]["building"]["steps"] if s["id"] == "bms")
    assert step["done"] and step["facts"] == done[1]["facts"]

    facts = client.get(f"/api/setup/{slug}/facts", params={"step": "bms"}).json()
    assert len(facts["facts"]) == facts["count"] == done[1]["facts"] and facts["facts"][0]["step"] == "bms"
    qs = client.get(f"/api/setup/{slug}/questions").json()["questions"]
    if qs:
        f = qs[0]
        out = client.post(f"/api/setup/{slug}/facts/{f['id']}/answer", json={"status": "confirmed"}).json()
        assert out["fact"]["status"] == "confirmed"
        undo = client.post(f"/api/setup/{slug}/facts/{f['id']}/answer", json={"status": "undo"}).json()
        assert undo["fact"]["status"] == "proposed"
    client.post(f"/api/setup/{slug}/questions/accept-all")

    fin = client.post(f"/api/setup/{slug}/finish").json()
    project = fin["project"]
    assert fin["building"]["published"]["project"] == project
    assert project in [p["id"] for p in client.get("/api/projects").json()["projects"]]
    # the BMS export alone: its controllers and networks (points need the equipment from the other documents)
    assert client.get(f"/api/projects/{project}").json()["nodes"].get("controller", 0) > 0
    assert client.get(f"/api/projects/{project}/tree").status_code == 200
    docs = client.get(f"/api/projects/{project}/documents").json()["documents"]
    assert any(d["origin"] == "setup" and d["name"] == "bms.csv" for d in docs)

    assert client.delete(f"/api/setup/{slug}").json() == {"removed": slug}
    assert client.get(f"/api/setup/{slug}").status_code == 404


# the agent ---------------------------------------------------------------------------------------------------

def test_agent_answer_streams_and_is_kept(client):
    vav = client.get(f"{API}/nodes", params={"kind": "equipment", "q": "vav", "limit": 1}).json()["nodes"][0]
    client.app.state.agent_router = Router(AIConfig(project="test-project"), providers={
        "claude": Scripted([f"That box is {vav['label']} [[{vav['id']}]] *sure*."] * 4)})
    try:
        assert client.get("/api/agent/status").json()["ready"]
        r = client.post("/api/agent/ask", json={"question": "What is this?", "screen": {
            "page": "tree", "title": "Tree", "project": P,
            "focus": {"kind": "equipment", "id": vav["id"], "label": vav["label"]}}})
        ev = events(r.text)
        names = [n for n, _ in ev]
        assert names[0] == "chat" and "text" in names and names[-1] == "done"
        done = ev[-1][1]
        assert done["turn"]["cited"] == [vav["id"]] and not done["turn"]["error"]
        assert done["turn"]["cite_labels"] == {vav["id"]: vav["label"]}  # the chip shows the name (ux-review C2)
        assert done["packet"]["looking_at"][0]["id"] == vav["id"]  # the agent knew what was on screen
        chat = client.get(f"/api/agent/chats/{done['chat_id']}").json()
        assert [t["role"] for t in chat["log"]] == ["user", "assistant"]
        assert any(c["id"] == done["chat_id"] for c in client.get("/api/agent/chats").json()["chats"])
        assert client.post("/api/agent/ask", json={"question": "  ", "screen": {"page": "tree"}}).status_code == 422
    finally:
        client.app.state.agent_router = None
