"""D10, sketches, single lines and risers as input (plan-delivery §5): the test set and its keys, the rules on a
model's reading, the checks for drawings that cannot work, the proposals that wait in Review, the API and the agent.

No network: the model's answers are scripted, built from each sketch's key the way a perfect reader would answer, or
spoiled on purpose to show what the rules fix. The real model runs are scripts/eval.py sketch_read
(reports/eval/sketch_read.json)."""
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from projectmodel import journal
from projectmodel.adapters.haystack import read_blind_export
from projectmodel.agent import actions
from projectmodel.agent_tools import GraphTools
from projectmodel.ai import Router, Scripted
from projectmodel.ai.config import AIConfig
from projectmodel.ai.jobs import get_job
from projectmodel.api.main import create_app
from projectmodel.db import blobs as blobs_mod
from projectmodel.db.blobs import LocalBlobs
from projectmodel.db.store import Store
from projectmodel.knowledge_model import load_knowledge_model
from projectmodel.mapper.pipeline import Mapper
from projectmodel.sketch import checks, evaluate, rules
from projectmodel.sketch import propose as sp
from projectmodel.sketch import store as st
from projectmodel.sketch.fixtures import OUT, fixtures, load_keys
from projectmodel.sketch.read import read_sketch, topology

ROOT = Path(__file__).resolve().parents[1]
P = "alpha/names_paths"
ME = "tester@example.com"
READY = AIConfig(project="test-project")
KEYS = {k["name"]: k for k in load_keys(OUT)}
# The words written with each unit besides its tag ("AIR-COOLED"), as the drawing has them.
WORDS = {(f.name, u.tag): " ".join(t for t in (u.text or []) if t != u.tag) for f in fixtures() for u in f.units}


@pytest.fixture(scope="module")
def km():
    return load_knowledge_model()


def answer_from_key(key: dict, spoil=None) -> dict:
    """What a reader that gets everything right would answer: refs, tags as written, classes, boxes in 0..1000."""
    refs = {u["tag"]: f"U{i + 1}" for i, u in enumerate(key["units"])}
    box = lambda r: [round(v * 1000) for v in r] if r else None  # noqa: E731
    a = {"kind": key["kind"], "title": key["title"], "legend": [], "notes": [],
         "units": [{"ref": refs[u["tag"]], "tag": u["tag"], "words": WORDS.get((key["name"], u["tag"]), ""), "class": u["class"], "box": box(u["region"]),
                    "confidence": 0.9} for u in key["units"]],
         "links": [{"src": refs[ln["src"]], "rel": ln["rel"], "dst": refs[ln["dst"]], "style": "solid",
                    "label": (ln.get("medium") or "").upper() if ln.get("medium") in ("chw", "cw", "hw") else "",
                    "box": box(ln.get("region")), "confidence": 0.85, "why": ""} for ln in key["links"]]}
    if spoil:
        spoil(a)
    return a


def router_for(*answers) -> Router:
    return Router(READY, providers={"claude": Scripted([json.dumps(a) for a in answers])})


def image(name: str) -> bytes:
    return (OUT / KEYS[name]["image"]).read_bytes()


# the test set ------------------------------------------------------------------------------------------------------

def test_the_set_has_twelve_or_more_sketches_of_every_kind_with_keys():
    keys = list(KEYS.values())
    assert len(keys) >= 12
    assert all((OUT / k["image"]).exists() and k["units"] and k["links"] for k in keys)
    styles = {k["style"] for k in keys}
    assert {"hand", "photo", "clean"} <= styles, styles
    kinds = {k["kind"] for k in keys}
    assert {"hand_sketch", "single_line", "riser"} <= kinds
    # plant, air side and a controls network riser
    classes = {u["class"] for k in keys for u in k["units"]}
    assert {"Chiller", "Cooling_Tower", "Boiler", "AHU", "VAV", "Supervisory_Controller", "Field_Network"} <= classes
    broken = [k for k in keys if not k["works"]]
    assert len(broken) >= 3
    assert {p["kind"] for k in broken for p in k["problems"]} >= {"pump_no_loop", "vav_no_air_source",
                                                                   "chiller_no_condenser"}
    # every key's classes are in the knowledge model, and the regions are shares of the image
    km = load_knowledge_model()
    assert all(u["class"] in km.classes for k in keys for u in k["units"])
    assert all(0 <= v <= 1 for k in keys for u in k["units"] for v in u["region"])


def test_the_sketch_rules_load_and_name_known_classes(km):
    assert rules.check(km) == []
    assert rules.normal("CHWP 1") == "CHWP-1" and rules.normal("ahu-01") == "AHU-1"
    r = rules.SketchRules.load()
    assert r.tag_class("CHWP-2", None)[0] == "Chilled_Water_Pump"
    assert r.tag_class("JACE-1", None)[0] == "Supervisory_Controller"
    # an ambiguous prefix waits for the medium of its lines
    assert r.tag_class("P-1", "hw")[0] == "Hot_Water_Pump"
    assert r.tag_class("P-1", "cw")[0] == "Condenser_Water_Pump"
    assert r.medium_of("CHWS") == "chw"


# the rules and checks on a reading -------------------------------------------------------------------------------

@pytest.mark.parametrize("name", sorted(KEYS))
def test_a_right_reading_scores_full_and_only_broken_sketches_are_flagged(km, name):
    key = KEYS[name]
    topo = topology(answer_from_key(key), km)
    s = evaluate.score_one(topo, key, km)
    assert s["units"]["right"] == s["units"]["key"] == s["units"]["found"], s
    assert s["links"]["right"] == s["links"]["key"] == s["links"]["found"], s
    if key["works"]:
        assert not topo["problems"], topo["problems"]
    else:
        assert {p["kind"] for p in topo["problems"]} == {p["kind"] for p in key["problems"]}
        assert s["works"]["caught"] and s["works"]["left_after_interpret"] == []


def test_the_rules_fix_spellings_classes_and_directions(km):
    key = KEYS["hand_cw_legend"]

    def spoil(a):
        for u in a["units"]:
            if u["tag"] == "CWP-1":
                u["tag"], u["class"] = "CWP 1", None          # spelled loosely, no class
            if u["tag"] == "CH-1":
                u["class"] = "Boiler"                          # the tag says chiller
        for ln in a["links"]:
            ln["label"] = ""
            ln["style"] = "dashdot" if "U4" in (ln["src"], ln["dst"]) or ln["dst"] == "U5" else "solid"
        a["legend"] = [{"style": "dashdot", "label": "CW"}, {"style": "solid", "label": "CHW"}]

    topo = topology(answer_from_key(key, spoil), km)
    units = {u["tag"]: u for u in topo["units"]}
    assert units["CWP-1"]["class"] == "Condenser_Water_Pump"
    assert units["CH-1"]["class"] == "Chiller"
    assert topo["rules_changed"]
    s = evaluate.score_one(topo, key, km)
    assert s["units"]["right"] == s["units"]["key"]
    assert s["links"]["right"] == s["links"]["key"]


def test_the_question_is_asked_word_for_word():
    probs = checks.problems(topology(answer_from_key(KEYS["hand_pump_no_loop"]), load_knowledge_model()),
                            load_knowledge_model())
    q = checks.ask_text(probs)
    assert q.startswith("It does not look like a working system.")
    assert q.endswith("Interpret it (I'll add the missing pieces as proposals, marked as assumed), or keep it as "
                      "drawn?")
    assert all(p["fix"]["units"] or p["fix"]["links"] for p in probs)


def test_the_eval_totals_reach_the_floor_on_right_readings(km):
    scores = [evaluate.score_one(topology(answer_from_key(k), km), k, km) for k in KEYS.values()]
    t = evaluate._totals(scores)
    assert t["lowest_pct"] == 100.0 and t["region_pct"] == 100.0
    n = sum(not k["works"] for k in KEYS.values())
    assert t["not_working_caught"] == f"{n}/{n}" and t["false_alarms"] == f"0/{len(KEYS) - n}"


# reading with a model ----------------------------------------------------------------------------------------------

def test_reading_calls_the_sketch_job_once_and_logs_it(tmp_path, km):
    assert get_job("sketch_read").chain[0] == "opus"
    s = Store(tmp_path / "kg.sqlite")
    prov = Scripted([json.dumps(answer_from_key(KEYS["riser_bacnet"]))])
    r = Router(READY, providers={"claude": prov})
    topo = read_sketch(image("riser_bacnet"), km, router=r, store=s, project=P)
    assert topo["read"]["model"] == "opus"
    assert len(topo["units"]) == len(KEYS["riser_bacnet"]["units"])
    (_, req), = prov.requests
    assert any(b.get("type") == "image" for m in req.messages for b in (m["content"] if isinstance(
        m["content"], list) else []))
    n = s.conn.execute("SELECT COUNT(*) FROM llm_calls WHERE job = 'sketch_read'").fetchone()[0]
    assert n == 1


# proposals, the answer, Review --------------------------------------------------------------------------------------

@pytest.fixture(scope="module")
def db(tmp_path_factory, km):
    path = tmp_path_factory.mktemp("d10") / "kg.sqlite"
    s = Store(path)
    Mapper(km).run(read_blind_export(ROOT / "data/blind/alpha/names_paths.csv"), s, P)
    journal.set_consent(s, ME, True)
    s.conn.close()
    return path


@pytest.fixture(autouse=True)
def local_blobs(tmp_path, monkeypatch):
    monkeypatch.setattr(blobs_mod, "get_blobs", lambda: LocalBlobs(tmp_path / "blobs"))


@pytest.fixture
def s(db):
    x = Store(db)
    yield x
    x.conn.close()


def _added(s, km, name: str) -> dict:
    sk = st.add(s, P, name, image(name), "image/png" if KEYS[name]["image"].endswith(".png") else "image/jpeg", ME,
                "example")
    return sp.read(s, km, sk["id"], router=router_for(answer_from_key(KEYS[name])))


def test_a_sketch_that_cannot_work_asks_first_then_adds_assumed_pieces(s, km):
    sk = _added(s, km, "hand_pump_no_loop")
    assert sk["status"] == "read" and sk["read"]["problems"]
    tools = GraphTools(s, km, P)
    with pytest.raises(sp.NeedsAnswer):
        sp.to_proposals(s, km, tools, P, sk["id"], ME)
    out = sp.answer_gaps(s, km, P, sk["id"], "interpret", ME)
    assert out["sketch"]["gaps"]["choice"] == "interpret"
    made = sp.to_proposals(s, km, tools, P, sk["id"], ME, as_system="hot water plant")
    rows = sp.view(s, made["sketch"])["proposal_rows"]
    assumed = [r for r in rows if r["detail"]["assumed"]]
    assert assumed and all(r["confidence"] <= sp.ASSUMED_CONFIDENCE for r in assumed)
    assert all(r["status"] == "proposed" and r["detail"].get("region") or r["detail"]["assumed"] for r in rows)
    # the answer is in the journal (D5), with the rule it could become
    assert out["asks"] is not None
    eps = [e for e in journal.episodes(s, ME, P) if e["action"] == "sketch_interpret"]
    assert eps and eps[0]["detail"]["rule"] == {"area": sp.AREA, "when": {"problem": "pump_no_loop"},
                                                "then": {"choice": "interpret"}}


def test_confirming_puts_units_and_links_in_the_graph_as_human(s, km):
    sk = _added(s, km, "sl_air_side")
    tools = GraphTools(s, km, P)
    made = sp.to_proposals(s, km, tools, P, sk["id"], ME)
    assert made["proposals"]
    out = sp.decide_all(s, km, P, sk["id"], "confirm", ME)
    assert not out["failed"], out["failed"]
    v = sp.view(s, out["sketch"])
    assert v["counts"]["proposed"] == 0 and v["counts"]["confirmed"] == len(made["proposals"])
    assert v["topology"]["matched"] == made["matched"]  # the page shows them as already in the graph
    tags = {u["tag"] for u in KEYS["sl_air_side"]["units"]}
    rows = s.conn.execute("SELECT label, method, status FROM nodes WHERE project = ?", (P,)).fetchall()
    found = {r["label"]: r for r in rows if r["label"] in tags}
    assert set(found) == tags or len(found) + len(made["matched"]) >= len(tags)
    assert all(r["method"] == "human" and r["status"] == "confirmed" for t, r in found.items()
               if t not in made["matched"]), ({t: dict(r) for t, r in found.items()}, made["matched"])


# API ---------------------------------------------------------------------------------------------------------------

@pytest.fixture
def client(db, monkeypatch, tmp_path):
    monkeypatch.setenv("PM_DEV_USER", ME)
    app = create_app(db, seed=False, serve_web=False)
    with TestClient(app) as c:
        yield c, app


def test_the_api_upload_read_ask_propose_decide(client):
    c, app = client
    base = f"/api/projects/{P}/sketches"
    assert len(c.get("/api/sketches/examples").json()["examples"]) == len(KEYS)
    app.state.agent_router = router_for(answer_from_key(KEYS["hand_vav_no_source"]))
    with open(OUT / KEYS["hand_vav_no_source"]["image"], "rb") as f:
        r = c.post(base, files={"file": ("vav.png", f, "image/png")}, data={"origin": "photo"})
    assert r.status_code == 200, r.text
    sk = r.json()
    assert sk["status"] == "read" and sk["origin"] == "photo" and sk["ask"].endswith("keep it as drawn?")
    assert c.get(f"{base}/{sk['id']}/image").content[:4] == b"\x89PNG"
    r = c.post(f"{base}/{sk['id']}/propose", json={})
    assert r.status_code == 409 and r.json()["detail"]["needs_answer"]
    r = c.post(f"{base}/{sk['id']}/gaps", json={"choice": "keep"})
    assert r.status_code == 200 and r.json()["sketch"]["gaps"]["choice"] == "keep"
    r = c.post(f"{base}/{sk['id']}/propose", json={"as_system": ""})
    assert r.status_code == 200, r.text
    v = r.json()["sketch"]
    assert v["status"] == "proposed" and v["counts"]["proposed"] == len(v["proposal_rows"])
    assert not any(x["detail"]["assumed"] for x in v["proposal_rows"])  # kept as drawn: nothing assumed
    # the proposals show in Review's list, grouped by sketch
    cards = c.get(f"/api/projects/{P}/proposals").json()["proposals"]
    assert any(p.get("sketch") == sk["id"] for p in cards)
    one = v["proposal_rows"][0]["id"]
    r = c.post(f"{base}/{sk['id']}/decide", json={"decision": "reject", "ids": [one]})
    assert r.status_code == 200 and r.json()["sketch"]["counts"]["rejected"] == 1
    assert c.delete(f"{base}/{sk['id']}").status_code == 400  # still in Review


def test_the_api_refuses_what_is_not_an_image(client):
    c, _ = client
    r = c.post(f"/api/projects/{P}/sketches", files={"file": ("x.png", b"not an image", "image/png")})
    assert r.status_code == 400


# the agent ---------------------------------------------------------------------------------------------------------

def test_the_sketches_page_and_its_agent_tool_are_gone():
    """The Sketches section was removed (2 Dec 2026): no page to open, no tool that sends people to it."""
    assert "sketches" not in actions.PAGES
    assert "propose_from_sketch" not in {t["name"] for t in actions.PROPOSE_TOOLS}
    assert not [k for k in actions.COVERAGE if k.startswith("sketches:")]


def test_the_agent_asks_the_question_then_proposes(s, km):
    sk = _added(s, km, "sl_chiller_no_condenser")
    tools = GraphTools(s, km, P)
    a = actions.sketch_proposals(s, km, tools, P, {"sketch": sk["id"], "as_system": "chilled water plant"}, ME,
                                 "voice", "add this sketch as the chilled water plant")
    assert a["ask"].endswith("keep it as drawn?") and a["choices"] == ["interpret", "keep"]
    a = actions.sketch_proposals(s, km, tools, P, {"sketch": sk["id"], "as_system": "chilled water plant",
                                                   "gaps": "interpret"}, ME, "voice", "interpret it")
    assert a["proposals"] > 0 and a["gaps"] == "interpret", a
