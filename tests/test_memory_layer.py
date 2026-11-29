"""The memory layer (plan-delivery §6.4, D5): the journal records a person's actions only after they agree; the same
fix made twice asks "Save this as a rule?" with scope choices; a saved rule is applied on the next run and named in the
provenance; a rule for everywhere must not lower the dev-set score; every entry and rule can be edited, paused and
forgotten. Models are off; every write goes to a copy of knowledge/."""
import json
import shutil
from pathlib import Path

import pytest

from projectmodel import curator, journal, memory, notes, review
from projectmodel.adapters.haystack import read_blind_export
from projectmodel.agent.chat import Agent
from projectmodel.agent_tools import MEMORY_TOOLS, MemoryTools, call_memory
from projectmodel.ai import Router, Scripted
from projectmodel.ai.config import AIConfig
from projectmodel.conventions import scopes_for
from projectmodel.db.store import Store
from projectmodel.intake.state import Intake
from projectmodel.knowledge_model import load_knowledge_model
from projectmodel.mapper.pipeline import Mapper
from projectmodel.memory import KNOWLEDGE_DIR
from projectmodel.scoring.score import load_ground_truth, score_project

ROOT = Path(__file__).resolve().parents[1]
P = "alpha/names_paths"
WANT = "Occupancy_Command"   # the key's class for VAV "Occupied status"; the rules say Occupancy_Status


@pytest.fixture(scope="module")
def km():
    return load_knowledge_model()


@pytest.fixture(scope="module")
def records():
    return read_blind_export(ROOT / "data/blind/alpha/names_paths.csv")


@pytest.fixture(scope="module")
def base(records):
    """Alpha mapped once; each test gets its own copy."""
    st = Store(":memory:")
    Mapper(load_knowledge_model(conventions=scopes_for(P))).run(records, st, P)
    return st


@pytest.fixture
def kdir(tmp_path, monkeypatch):
    d = tmp_path / "knowledge"
    shutil.copytree(KNOWLEDGE_DIR, d)
    monkeypatch.setenv("PM_KNOWLEDGE_DIR", str(d))
    return d


@pytest.fixture
def store(base, kdir):
    st = Store(":memory:")
    base.conn.backup(st.conn)
    return st


def rerun(store, records):
    km = load_knowledge_model(conventions=scopes_for(P))
    Mapper(km).run(records, store, P)
    return km


def occupied(store, n=None):
    ids = [r["id"] for r in store.nodes(P, "point") if r["label"] == "Occupied status"]
    return ids[:n] if n else ids


def node(store, nid):
    return store.conn.execute("SELECT * FROM nodes WHERE project = ? AND id = ?", (P, nid)).fetchone()


def every_review_action(store, km, who):
    a, b, c, d = occupied(store, 4)
    review.accept(store, P, [a], who)
    review.fix_class(store, km, P, [b], WANT, who)
    review.reject(store, P, [c], who)
    on = next(e["src"] for e in store.edges(P, "hasPoint") if e["dst"] == d)
    to = next(r["id"] for r in store.nodes(P, "equipment") if r["id"] != on)
    review.move_points(store, P, [d], to, who)
    edge = next((e["src"], e["rel"], e["dst"]) for e in store.edges(P, "feeds") if e["status"] == "proposed")
    review.accept_edges(store, P, [edge], who)
    edge = next((e["src"], e["rel"], e["dst"]) for e in store.edges(P, "feeds") if e["status"] == "proposed")
    review.reject_edges(store, P, [edge], who)


# the journal and consent ---------------------------------------------------------------------------------------------

def test_review_actions_land_in_the_journal_only_after_consent(store, km):
    assert journal.ask_consent(store, "Ana")
    every_review_action(store, km, "Ana")
    assert journal.episodes(store) == []                       # never asked: nothing recorded

    journal.set_consent(store, "Ana", False)
    every_review_action(store, km, "ana")
    assert journal.episodes(store) == [] and not journal.ask_consent(store, "ana")   # said no: asked once only

    journal.set_consent(store, "ana", True)
    every_review_action(store, km, "Ana ")
    eps = journal.episodes(store, person="ANA")
    assert sorted(e["action"] for e in eps) == sorted(
        ["accept", "fix", "reject", "move", "accept_edges", "reject_edges"])
    assert all(e["kind"] == "review" and e["project"] == P and e["person"] == "ana" for e in eps)
    fix = next(e for e in eps if e["action"] == "fix")
    assert fix["detail"]["cls"] == WANT and fix["detail"]["items"][0]["before"] == "Occupancy_Status"

    every_review_action(store, km, "ben")                      # Ben never agreed
    assert journal.episodes(store, person="ben") == []

    journal.set_consent(store, "ana", False)                   # switched off: nothing more
    review.accept(store, P, occupied(store, 1), "ana")
    assert len(journal.episodes(store, person="ana")) == 6
    assert [h["recording"] for h in journal.consent(store, "ana")["history"]] == [False, True, False]


def test_a_person_searches_and_deletes_only_their_own_episodes(store, km):
    for who in ("ana", "ben"):
        journal.set_consent(store, who, True)
        review.fix_class(store, km, P, occupied(store)[:1] if who == "ana" else occupied(store)[1:2], WANT, who)
    [mine] = journal.search(store, "occupied status", person="ana")
    assert mine["person"] == "ana" and "Occupancy_Command" in mine["summary"]
    assert journal.search(store, "occu", person="ben")[0]["person"] == "ben"      # prefix match
    assert journal.search(store, "no such words", person="ana") == []
    [theirs] = journal.episodes(store, person="ben")
    assert journal.forget(store, "ana", [theirs["id"]]) == 0                     # not hers
    assert journal.forget(store, "ana", [mine["id"]]) == 1
    assert journal.search(store, "occupied", person="ana") == []                 # gone from the index too
    assert journal.forget_all(store, "ben") == 1 and journal.episodes(store) == []
    assert journal.summary(store, "ana")["consent"]["recording"] is True


def test_record_refuses_unknown_kinds(store):
    journal.set_consent(store, "ana", True)
    with pytest.raises(ValueError, match="kind"):
        journal.record(store, "gossip", "ana", "x")
    assert journal.record(store, "teach", "ana", "Remember that MER-1 is the plant room")


# the same fix twice -> "save this as a rule?" -> applied, named in the provenance, dev score kept -------------------

def test_the_same_fix_twice_asks_and_a_rule_for_everywhere_is_applied_without_lowering_the_score(store, km,
                                                                                                 records, kdir):
    gt = load_ground_truth("alpha")
    before = score_project(store, P, gt, km, 0.8)
    journal.set_consent(store, "ana", True)
    a, b = occupied(store, 2)
    review.fix_class(store, km, P, [a], WANT, "ana")
    assert curator.asks(store, P, "ana") == []
    review.fix_class(store, km, P, [b], WANT, "ana")
    [ask] = curator.asks(store, P, "ana")
    assert ask["question"] == "Save this as a rule?"
    assert [c["key"] for c in ask["choices"]] == ["project", "everywhere", "no"]
    assert curator.asks(store, P, "ben") == []                 # Ben's edits did not teach it

    # Not used before the click.
    rerun(store, records)
    assert node(store, occupied(store)[5])["class"] == "Occupancy_Status"

    p = curator.answer(store, km, ask["id"], "ana", "everywhere", knowledge=kdir)
    assert p["status"] == "approved" and p["scope"] == "global"
    dev = p["checks"]["dev_score"]
    assert dev["ok"] and {r["project"] for r in dev["sets"]} == {"alpha/names_paths", "alpha/names_only"}
    assert all(r["after"][m] >= r["before"][m] for r in dev["sets"] for m in curator.DEV_MEASURES)
    paths = next(r for r in dev["sets"] if r["project"] == P)["rule"]
    assert paths["broke"] == 0 and paths["fixed"] > paths["still_wrong"]
    assert (kdir / "skills/global/learned-conventions-global/rules/conventions.yaml").exists()
    memory.load_knowledge(km=km)                               # the new skill validates
    assert scopes_for(P) == ["global", "site/alpha"]

    km2 = rerun(store, records)
    others = [node(store, x) for x in occupied(store) if x not in (a, b)]
    assert others and all(n["class"] == WANT and n["method"] == "rule" for n in others)
    assert all(f"global:{p['id']}" in json.loads(n["attrs"])["convention"] for n in others)
    after = score_project(store, P, gt, km2, 0.8)
    assert after["H2_exact_pct"] >= before["H2_exact_pct"]
    assert after["H2_auto_accepted_exact_pct"] >= before["H2_auto_accepted_exact_pct"]
    [saved] = journal.episodes(store, person="ana", kind="rule")
    assert saved["action"] == "saved" and saved["scopes"] == ["global"]
    [item] = [i for i in memory.items(P, store=store) if i["id"] == p["id"]]
    assert item["lane"] == "rule" and item["used"] == len(others)


def test_a_rule_that_lowers_the_dev_score_is_not_saved_everywhere(store, km, kdir):
    journal.set_consent(store, "ana", True)
    for x in occupied(store, 2):
        review.fix_class(store, km, P, [x], "Temperature_Sensor", "ana")   # wrong: the key says Occupancy_Command
    [ask] = curator.asks(store, P, "ana")
    with pytest.raises(ValueError, match="lowers the dev-set score"):
        curator.answer(store, km, ask["id"], "ana", "everywhere", knowledge=kdir)
    p = curator.proposal(store, ask["id"])
    assert p["status"] == "pending" and not p["checks"]["dev_score"]["ok"]
    assert "only 0 become right" in p["checks"]["dev_score"]["why"]
    assert not (kdir / "skills/global/learned-conventions-global").exists()
    curator.answer(store, km, ask["id"], "ana", "project", knowledge=kdir)  # the person's call for their own site
    assert curator.proposal(store, ask["id"])["scope"] == "site/alpha"


def test_no_refuses_and_is_journaled(store, km):
    journal.set_consent(store, "ana", True)
    review.fix_class(store, km, P, occupied(store, 2), WANT, "ana")
    [ask] = curator.asks(store, P)
    assert curator.answer(store, km, ask["id"], "ana", "no")["status"] == "rejected"
    assert journal.episodes(store, person="ana", kind="rule")[0]["action"] == "refused"
    assert curator.asks(store, P) == []


# edit, pause and forget ----------------------------------------------------------------------------------------------

def test_remembered_entries_can_be_added_edited_paused_and_forgotten(kdir, store):
    journal.set_consent(store, "ana", True)
    it = memory.remember("site/alpha", "The owner calls the plant room MER-1.", "ana", store=store, project=P)
    assert it["lane"] == "remembered" and it["status"] == "active" and it["id"].startswith("m-")
    assert memory.remember("site/alpha", "the owner calls the plant room  MER-1.", "ana")["id"] == it["id"]
    kb = memory.load_knowledge()
    assert "MER-1" in kb.memory_text(kb.scopes_for(P))

    assert memory.edit(it["id"], "ana", text="The owner calls the plant room MER-1 (basement).", store=store)["text"].endswith(
        "(basement).")
    assert memory.pause(it["id"], "ana", store=store)["status"] == "paused"
    kb = memory.load_knowledge()
    assert "MER-1" not in kb.memory_text(kb.scopes_for(P))     # paused: not used
    assert memory.resume(it["id"], "ana", store=store)["status"] == "active"
    memory.forget(it["id"], "ana", store=store)
    assert memory.get(it["id"]) is None
    assert [e["action"] for e in reversed(journal.episodes(store, person="ana", kind="memory"))] == [
        "remember", "edited", "paused", "resumed", "forgot"]

    pref = memory.remember("person/ana", "Reviews by equipment.", "ana", "preference")
    assert (kdir / "people/ana.yaml").exists() and memory.get(pref["id"])["scope"] == "person/ana"


def test_memory_writes_are_checked(kdir):
    with pytest.raises(memory.MemoryWriteError, match="scope"):
        memory.remember("planet/mars", "x", "ana")
    with pytest.raises(memory.MemoryWriteError, match="only a person"):
        memory.remember("site/alpha", "Always ask first.", "agent", "principle", actor="agent")
    with pytest.raises(memory.MemoryWriteError, match="cap"):
        memory.remember("site/alpha", "x" * 2600, "ana")
    assert "x" * 50 not in (kdir / "memory/site/alpha.yaml").read_text()      # left as it was
    with pytest.raises(memory.MemoryWriteError, match="locked"):
        memory.edit("m-0001", "curator", text="changed", actor="curator")
    with pytest.raises(KeyError):
        memory.pause("m-9999", "ana")


def test_a_rule_can_be_edited_paused_and_forgotten_and_a_paused_rule_is_not_applied(store, km, records, kdir):
    review.fix_class(store, km, P, occupied(store, 2), WANT, "ana")   # no consent needed for the W10 path
    [p] = curator.propose(store, km, P, use_model=False)
    curator.approve(store, km, p["id"], "ana", knowledge=kdir)
    rule = memory.get(p["id"])
    assert rule["lane"] == "rule" and rule["scope"] == "site/alpha" and rule["status"] == "active"

    with pytest.raises(memory.MemoryWriteError, match="not a point class"):
        memory.edit(p["id"], "ana", changes={"class": "Nope"})
    assert memory.get(p["id"])["entry"]["class"] == WANT          # the file is as it was
    with pytest.raises(memory.MemoryWriteError, match="only a person"):
        memory.pause(p["id"], "agent", actor="agent")

    memory.pause(p["id"], "ana")
    rerun(store, records)
    assert node(store, occupied(store)[5])["class"] == "Occupancy_Status"
    assert [x["status"] for x in curator.learned() if x["id"] == p["id"]] == ["paused"]
    memory.resume(p["id"], "ana")
    rerun(store, records)
    assert node(store, occupied(store)[5])["class"] == WANT

    memory.edit(p["id"], "ana", changes={"pattern": "(?i)^occupied status$"})
    assert memory.get(p["id"])["entry"]["edited_by"] == "ana"
    memory.forget(p["id"], "ana")
    assert memory.get(p["id"]) is None
    rerun(store, records)
    assert node(store, occupied(store)[5])["class"] == "Occupancy_Status"


# setup answers: the same edit twice -> an edit rule, applied on the next read ------------------------------------------

def fact(fid, value):
    return {"id": fid, "kind": "unit", "label": f"Unit {value}", "data": {"type": value}, "src": {"file": "m.pdf"},
            "method": "parsed", "conf": 0.7, "step": "schedules"}


def test_the_same_setup_fix_twice_becomes_an_edit_rule_applied_on_the_next_read(tmp_path, store, km, kdir):
    journal.set_consent(store, "ana", True)
    it = Intake.create("Memory Test Lab", root=tmp_path).attach(store, "ana")
    it.set_step("schedules", [fact("f1", "FVAV"), fact("f2", "FVAV"), fact("f3", "VAV")], [])
    it.decide("f1", "fixed", "Fan-powered VAV", "type")
    assert curator.asks(store, it.project) == []
    it.decide("f2", "fixed", "Fan-powered VAV", "type")
    [ask] = curator.asks(store, it.project, "ana")
    assert ask["payload"]["kind"] == "edits"
    assert [c["key"] for c in ask["choices"]] == ["project", "no"]   # no dev-set score for edit rules: no everywhere
    eps = journal.episodes(store, person="ana", kind="setup_answer")
    assert len(eps) == 2 and eps[0]["signature"] == eps[1]["signature"]

    curator.answer(store, km, ask["id"], "ana", "project", knowledge=kdir)
    [rule] = memory.edit_rules(it.project, "setup_answer")
    assert rule["then"] == {"value": "Fan-powered VAV"} and rule["scope"] == f"site/{it.slug}"

    it.set_step("schedules", [fact("f4", "FVAV"), fact("f5", "VAV")], [])
    f4, f5 = it.fact("f4"), it.fact("f5")
    assert f4["data"]["type"] == "Fan-powered VAV" and f4["method"] == "rule"
    assert f4["rules"] == [f"site/{it.slug}:{ask['id']}"]
    assert f5["data"]["type"] == "VAV" and "rules" not in f5

    it.undo("f1")
    assert journal.episodes(store, person="ana", kind="setup_answer")[0]["action"] == "undo"


# tribal knowledge -> memory ------------------------------------------------------------------------------------------

def test_naming_notes_become_facts_or_proposed_abbreviations(store, km, kdir):
    journal.set_consent(store, "ana", True)
    notes.add_note(store, P, "project", "", "", "naming", "The owner calls the plant room MER-1.", "ana")
    notes.add_note(store, P, "project", "", "", "naming", "DA means discharge air", "ben")
    notes.add_note(store, P, "project", "", "", "history", "Chiller 2 was replaced in 2019.", "ana")
    assert journal.episodes(store, person="ana", kind="note")             # adding a note is an episode
    out = curator.learn_from_notes(store, km, P, knowledge=kdir)
    [fact_] = out["remembered"]
    assert "MER-1" in fact_["text"] and fact_["scope"] == "site/alpha" and fact_["author"] == "ana"
    [pid] = out["proposals"]
    assert curator.proposal(store, pid)["payload"]["entry"] == {"token": "da", "words": ["discharge", "air"]}
    again = curator.learn_from_notes(store, km, P, knowledge=kdir)
    assert again["remembered"] == []                                       # remembered once


def test_conventions_files_are_already_remembered_for_alpha(store, km, kdir):
    out = curator.learn_from_conventions(store, km, P, knowledge=kdir)
    assert out == {"remembered": [], "proposals": [], "skipped": []}      # m-0301 holds alpha's description


# the agent -----------------------------------------------------------------------------------------------------------

def test_agent_memory_tools(store, km, kdir):
    journal.set_consent(store, "ana", True)
    review.fix_class(store, km, P, occupied(store, 1), WANT, "ana")
    journal.set_consent(store, "ben", True)
    review.fix_class(store, km, P, occupied(store)[1:2], WANT, "ben")
    t = MemoryTools(store, km, P, "ana")
    found = call_memory(t, "memory_search", {"query": "intent submittal"})
    assert found["results"][0]["cite"] == "m-0001"
    [ep] = call_memory(t, "journal_search", {"query": "occupied"})["results"]
    assert ep["cite"].startswith("e-") and ep["kind"] == "review"          # Ana's only, not Ben's
    assert MemoryTools(store, km, P, "cy").journal_search("occupied")["results"] == []

    saved = call_memory(t, "propose_memory", {"text": "Ana wants plain-English labels.", "kind": "preference"})
    assert saved["saved"] and memory.get(saved["cite"])["scope"] == "person/ana"
    assert journal.episodes(store, person="ana", kind="memory")[0]["action"] == "remember"
    wide = call_memory(t, "propose_memory", {"text": "x", "scope": "global"})
    assert "error" in wide

    rule = call_memory(t, "propose_memory", {"text": "SAT means supply air temperature", "lane": "rule",
                                             "rule": {"kind": "abbreviations", "token": "sat",
                                                      "words": ["supply", "air", "temperature"]}})
    assert rule["saved"] is False and curator.proposal(store, rule["proposal"])["status"] == "pending"
    bad = call_memory(t, "propose_memory", {"text": "x", "lane": "rule",
                                            "rule": {"kind": "class_hints", "pattern": "x", "class": "Nope"}})
    assert "not a point class" in bad["error"]


def test_an_agent_turn_is_an_episode_and_has_the_memory_tools(store):
    a = Agent(Router(AIConfig(project="t"), providers={"claude": Scripted(["MER-1 is the plant room."] * 2)}),
              project=P, person="ana", store=store)
    assert {t["name"] for t in MEMORY_TOOLS} <= {t["name"] for t in a.tool_defs()}
    a.run([], "Where is the plant room?", {})
    assert journal.episodes(store) == []                                   # no consent yet
    journal.set_consent(store, "ana", True)
    a.run([], "Where is the plant room?", {})
    [ep] = journal.episodes(store, person="ana", kind="agent")
    assert ep["detail"]["answer"] == "MER-1 is the plant room." and ep["action"] == "ask"
