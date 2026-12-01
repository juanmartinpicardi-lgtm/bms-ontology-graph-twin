"""Slash commands in the agent chat (backlog item 17, agent/commands.py): the files load and are checked, a typed line
parses, the target follows the selection rules, edits wait for a person, and a command never confirms anything: what
it would change becomes a proposal in Review.

No network: models are scripted. Troop D is built from its test package with rules only (export.run.troop_d_store);
Alpha comes from its names-and-paths blind export."""
import json
import shutil
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from projectmodel import journal
from projectmodel import proposals as pr
from projectmodel.adapters.haystack import read_blind_export
from projectmodel.agent import commands as cm
from projectmodel.agent.chat import COMMAND_OFF, Agent
from projectmodel.agent.context import Ref, ScreenState
from projectmodel.agent_tools import GraphTools
from projectmodel.ai import ModelResponse, Router, Scripted
from projectmodel.ai.config import AIConfig
from projectmodel.ai.providers import ToolCall
from projectmodel.api.main import create_app
from projectmodel.db.store import Store
from projectmodel.knowledge_model import load_knowledge_model
from projectmodel.mapper.pipeline import Mapper
from projectmodel.memory import load_knowledge

ROOT = Path(__file__).resolve().parents[1]
ALPHA = "alpha/names_paths"
ME = "tester@example.com"
READY = AIConfig(project="test-project")


@pytest.fixture(scope="module")
def km():
    return load_knowledge_model()


@pytest.fixture(scope="module")
def kb(km):
    return load_knowledge(km=km)


@pytest.fixture(scope="module")
def cmds(kb):
    return cm.load_commands(skills=set(kb.skills))


@pytest.fixture(scope="module")
def td(km):
    """Troop D: (store, project, tools)."""
    from projectmodel.export.run import troop_d_store
    store, project = troop_d_store()
    return store, project, GraphTools(store, km, project)


@pytest.fixture(scope="module")
def alpha_db(tmp_path_factory, km):
    path = tmp_path_factory.mktemp("cmd") / "kg.sqlite"
    s = Store(path)
    Mapper(km).run(read_blind_export(ROOT / "data/blind/alpha/names_paths.csv"), s, ALPHA)
    journal.set_consent(s, ME, True)
    s.conn.close()
    return path


@pytest.fixture
def alpha(alpha_db, km):
    s = Store(alpha_db)
    yield s, GraphTools(s, km, ALPHA)
    s.conn.close()


@pytest.fixture(autouse=True)
def library_copy(tmp_path, monkeypatch):
    """A proposal may file a library entry: into a copy, never library/."""
    lib = tmp_path / "library"
    shutil.copytree(ROOT / "library", lib)
    monkeypatch.setattr(pr, "LIBRARY_ROOT", lib)


def screen(project, page="tree", focus=None, selection=()):
    return ScreenState(page=page, project=project, focus=focus, selection=list(selection))


def tool_use(*calls, text=""):
    content = ([{"type": "text", "text": text}] if text else []) + [
        {"type": "tool_use", "id": f"tu_{i}", "name": n, "input": a} for i, (n, a) in enumerate(calls)]
    return ModelResponse(text=text, content=content, stop_reason="tool_use", input_tokens=200, output_tokens=40,
                         tool_calls=[ToolCall(f"tu_{i}", n, a) for i, (n, a) in enumerate(calls)])


# the files ---------------------------------------------------------------------------------------------------------

def test_shipped_commands_load_with_their_skills(cmds, kb):
    assert set(cmds) == {"troubleshoot", "explain", "check", "review"}
    assert cmds["troubleshoot"].skills == ["troubleshoot-symptom"] and cmds["troubleshoot"].gather == "chain"
    assert cmds["check"].skills == ["commissioning-checks"] and cmds["check"].gather == "check"
    assert cmds["review"].answer == "rules" and cmds["explain"].gather == "describe"
    for c in cmds.values():
        assert c.description and len(c.description) <= 200 and "## Instructions" in c.body
        assert all(s in kb.skills for s in c.skills)
    assert "help" not in cmds and cm.HELP.builtin and not cm.HELP.brief()["editable"]


def test_bad_command_files_are_refused_with_every_problem(tmp_path, kb):
    d = tmp_path / "commands"
    shutil.copytree(ROOT / "knowledge/commands", d)
    good = (d / "explain.md").read_text()
    (d / "wrong.md").write_text(good.replace("name: explain", "name: other"))
    (d / "bad.md").write_text(good.replace("name: explain", "name: bad").replace("gather: describe", "gather: dream")
                              .replace("## Instructions", "## Steps"))
    (d / "linked.md").write_text(good.replace("name: explain", "name: linked").replace("skills: []",
                                                                                     "skills: [no-such-skill]"))
    (d / "help.md").write_text(good.replace("name: explain", "name: help"))
    (d / "plain.md").write_text("no frontmatter here")
    with pytest.raises(cm.CommandError) as e:
        cm.load_commands(d, skills=set(kb.skills))
    text = "; ".join(e.value.problems)
    assert "name 'other' must match its file name 'wrong'" in text
    assert "gather 'dream'" in text and "needs a '## Instructions' section" in text
    assert "/help is built in" in text and "commands/plain.md: needs YAML frontmatter" in text
    assert "linked skill 'no-such-skill' does not exist" in text


def test_a_typed_line_parses():
    assert cm.parse("/check AHU-2") == ("check", "AHU-2")
    assert cm.parse("  /Troubleshoot   too   cold ") == ("troubleshoot", "too cold")
    assert cm.parse("/") == ("", "")
    assert cm.parse("why is it warm?") is None and cm.parse("//comment") is None
    assert cm.closest("chek", ["check", "explain", "review"]) == "check"


# what a command runs on --------------------------------------------------------------------------------------------

def test_the_argument_wins_and_its_symptom_words_stay(td, cmds):
    _, p, tools = td
    t = cm.resolve_target(cmds["troubleshoot"], "room 335 too warm", screen(p, "projects"), tools)
    assert t.kind == "nodes" and t.via == "argument" and t.words == "too warm"
    assert [r["name"] for r in t.rooms] == ["335 Open Work Area"]
    assert {"FVAV11"} <= {n["name"] for n in t.nodes}  # a room runs on the units that serve it
    t = cm.resolve_target(cmds["check"], "the chillers", screen(p, "notes"), tools)
    assert [n["name"] for n in t.nodes] == ["CH01a", "CH01b"]


def test_no_argument_runs_on_the_focus_then_the_selection(td, cmds):
    _, p, tools = td
    fvav = Ref("equipment", "unit:FVAV11", "FVAV11")
    t = cm.resolve_target(cmds["troubleshoot"], "too cold", screen(p, "Equipment_3D", focus=fvav), tools)
    assert (t.kind, t.via, t.label, t.words) == ("nodes", "focus", "FVAV11", "too cold")
    ahu = Ref("equipment", "unit:AHU1", "AHU01")
    t = cm.resolve_target(cmds["check"], "", screen(p, "tree", selection=[ahu, fvav]), tools)
    assert t.via == "selection" and [n["id"] for n in t.nodes] == ["unit:AHU1", "unit:FVAV11"]
    # a Review link row counts as its two ends
    t = cm.resolve_target(cmds["review"], "", screen(p, "review", selection=[Ref("edge", "unit:FVAV11|serves|room:335",
                                                                                 "FVAV11 serves 335")]), tools)
    assert t.via == "selection" and "unit:FVAV11" in [n["id"] for n in t.nodes]
    # Sequences of a building read from documents name units by tag: found by name, punctuation aside
    t = cm.resolve_target(cmds["check"], "", screen(p, "sequences", selection=[
        Ref("equipment", "name:EF-CONT", "EF-CONT"), Ref("equipment", "name:FVAV-02", "FVAV-02")]), tools)
    assert [n["id"] for n in t.nodes] == ["unit:EFCONT", "unit:FVAV2"]
    # a floor or a sequence on screen is not a target
    t = cm.resolve_target(cmds["explain"], "", screen(p, "tree", focus=Ref("floor", "floor:L2", "Level 2")), tools)
    assert t.kind == "ask"


def test_nothing_selected_asks_with_choices_and_no_model(td, cmds):
    _, p, tools = td
    t = cm.resolve_target(cmds["explain"], "", screen(p, "notes"), tools)
    assert t.kind == "ask" and "Nothing is selected" in t.ask
    assert [c["label"] for c in t.choices][:3] == ["The whole building", "CHW-PLANT", "AHU01"]
    # a symptom with nothing selected keeps its words on every choice
    t = cm.resolve_target(cmds["troubleshoot"], "too cold", screen(p, "notes"), tools)
    assert t.kind == "ask" and all(c["args"].endswith("too cold") for c in t.choices)
    # a name the building does not have
    t = cm.resolve_target(cmds["check"], "xyz-99", screen(p, "notes"), tools)
    assert t.kind == "ask" and "could not find" in t.ask
    # the whole building, said in words
    t = cm.resolve_target(cmds["check"], "the whole building", screen(p, "notes"), tools)
    assert t.kind == "building" and t.label == "the whole building"


def test_a_large_selection_runs_on_the_first_20_and_says_so(alpha, cmds):
    _, tools = alpha
    vavs = [n for n in tools.tree.by_id.values() if n.kind == "equipment" and (n.cls or "").endswith("VAV")][:25]
    assert len(vavs) == 25
    t = cm.resolve_target(cmds["check"], "", screen(ALPHA, selection=[Ref("equipment", v.id, v.label) for v in vavs]),
                          tools)
    assert len(t.nodes) == cm.MAX_TARGETS and "first 20" in t.note


# running: rules first, the model explains --------------------------------------------------------------------------

def ctx_for(store, project, tools, kb, agent=None, page="tree", focus=None, selection=()):
    return cm.CommandContext(store=store, project=project, tools=tools, agent=agent, person=ME,
                             screen=screen(project, page, focus, selection), skills=kb)


def test_help_and_review_answer_by_rules(td, kb):
    s, p, tools = td
    seen = []
    res = cm.run_command("help", "", ctx_for(s, p, tools, kb, page="review"), emit=seen.append)
    assert res.outcome == "rules" and "/troubleshoot" in res.text and "/help" in res.text
    assert "rows you ticked" in res.text  # what the selection is on this page
    assert seen[0].type == "command"
    res = cm.run_command("review", "AHU01", ctx_for(s, p, tools, kb))
    assert res.outcome == "rules" and res.link and res.link.startswith(f"/p/{p}/review?for=")
    assert res.calls == [] and res.cost_usd == 0


def test_an_unknown_command_suggests_the_closest(td, kb):
    s, p, tools = td
    res = cm.run_command("chek", "", ctx_for(s, p, tools, kb))
    assert res.outcome == "unknown" and "/check" in res.text and res.choices[0]["command"] == "check"


def test_no_project_asks_to_open_one(kb):
    s = Store(":memory:")
    res = cm.run_command("check", "AHU-2", cm.CommandContext(store=s, project=None, tools=None, skills=kb))
    assert res.outcome == "asked" and "Open a project" in res.text


def test_check_gathers_findings_by_rules(alpha, cmds, kb):
    s, tools = alpha
    t = cm.resolve_target(cmds["check"], "AHU-2", screen(ALPHA), tools)
    assert t.nodes[0]["id"] == "eq:Airside AHU-2"
    f = cm.gather(cmds["check"], t, s, ALPHA, tools, lambda *a: None)
    assert "findings" in f and isinstance(f["findings"], list)
    # Alpha has no controller rows: binding is not checked, and the facts say why instead of 2,000 lines
    assert not any(x.get("check") == "binding" for x in f["findings"])
    assert f["binding"].startswith("Not checked")
    res = cm.run_command("check", "AHU-2", ctx_for(s, ALPHA, tools, kb))  # no agent: the rules' facts
    assert res.outcome == "rules" and "Airside AHU-2" in res.text


def test_the_agent_gets_the_command_its_skill_and_the_facts(alpha, kb):
    s, tools = alpha
    scripted = Scripted(["AHU-2 is mostly ready [[eq:Airside AHU-2]]."])
    agent = Agent(Router(READY, providers={"claude": scripted}), tools=tools, knowledge=kb, project=ALPHA, store=s,
                  person=ME)
    res = cm.run_command("check", "AHU-2", ctx_for(s, ALPHA, tools, kb, agent=agent))
    assert res.outcome == "answered" and res.cited == ["eq:Airside AHU-2"] and not res.bad_cites
    sent = json.dumps(scripted.requests[0][1].messages, default=str)
    assert '<command name=\\"check\\"' in sent and '<skill name=\\"commissioning-checks\\"' in sent
    assert "<command_facts>" in sent
    runs = cm.runs(s, "check")
    assert runs[0]["outcome"] == "answered" and runs[0]["person"] == ME


def test_a_command_never_confirms_changes_become_proposals(alpha, kb):
    s, tools = alpha
    before = {r["id"]: r["label"] for r in s.conn.execute("SELECT id, label FROM nodes WHERE project = ?", (ALPHA,))}
    open_before = len(pr.listing(s, ALPHA))
    scripted = Scripted([
        tool_use(("decide_proposal", {"id": "x", "decision": "confirm"}),
                 ("propose_memory", {"text": "remember this", "kind": "fact"})),
        tool_use(("propose_rename", {"target": "CH-3", "new_name": "CH-3 East"})),
        "I proposed renaming CH-3 [[eq:CH-3]]: confirm it in Review."])
    agent = Agent(Router(READY, providers={"claude": scripted}), tools=tools, knowledge=kb, project=ALPHA, store=s,
                  person=ME)
    agent.command_mode = True
    assert not COMMAND_OFF & {t["name"] for t in agent.tool_defs()}
    seen = []
    res = cm.run_command("explain", "CH-3", ctx_for(s, ALPHA, tools, kb, agent=agent), emit=seen.append)
    errs = [st for st in res.steps if st["name"] in COMMAND_OFF]
    assert len(errs) == 2 and all(st["error"] for st in errs)
    cards = [e.data for e in seen if e.type == "proposal"]
    assert len(cards) == 1 and cards[0]["status"] == "proposed"
    open_now = pr.listing(s, ALPHA)
    assert len(open_now) == open_before + 1 and open_now[0]["method"] == "llm"
    after = {r["id"]: r["label"] for r in s.conn.execute("SELECT id, label FROM nodes WHERE project = ?", (ALPHA,))}
    assert after == before  # the graph did not change


# edits: propose, approve, reject, revert ---------------------------------------------------------------------------

def test_an_edit_runs_only_once_approved_and_can_be_reverted(tmp_path, kb):
    s = Store(tmp_path / "e.sqlite")
    names = set(kb.skills)
    file_v = cm.get_command("explain", s, skills=names).version
    with pytest.raises(ValueError):
        cm.propose_edit(s, "explain", {"description": "x"}, ME, "  ", skills=names)  # a reason is needed
    with pytest.raises(ValueError):
        cm.propose_edit(s, "help", {"description": "x"}, ME, "why", skills=names)    # built in
    with pytest.raises(cm.CommandError):
        cm.propose_edit(s, "explain", {"skills": ["no-such-skill"]}, ME, "why", skills=names)
    e = cm.propose_edit(s, "explain", {"description": "Explain an item in three lines."}, ME, "shorter",
                        skills=names)
    assert e["status"] == "pending" and e["version"] == file_v + 1
    assert cm.get_command("explain", s, skills=names).description != "Explain an item in three lines."
    other = cm.propose_edit(s, "explain", {"usage": "[unit or point]"}, "b@example.com", "simpler", skills=names)
    d = cm.decide(s, e["id"], "approve", "boss@example.com", skills=names)
    assert d["status"] == "approved" and d["decided_by"] == "boss@example.com"
    now = cm.get_command("explain", s, skills=names)
    assert now.description == "Explain an item in three lines." and now.source == "edit"
    assert now.version == file_v + 1 and now.approved_by == "boss@example.com"
    # the other edit was made on the old text: it cannot be approved over this one
    with pytest.raises(ValueError, match="changed since"):
        cm.decide(s, other["id"], "approve", "boss@example.com", skills=names)
    assert cm.decide(s, other["id"], "reject", "boss@example.com", "stale", skills=names)["status"] == "rejected"
    hist = cm.history(s, "explain", skills=names)
    assert {"approved", "rejected"} <= {h["status"] for h in hist}
    back = cm.revert(s, "explain", ME, skills=names)
    assert back.source == "file" and back.version == file_v
    with pytest.raises(ValueError, match="no edit to revert"):
        cm.revert(s, "explain", ME, skills=names)


def test_a_new_file_version_supersedes_older_edits(tmp_path, kb):
    names = set(kb.skills)
    d = tmp_path / "commands"
    shutil.copytree(ROOT / "knowledge/commands", d)
    s = Store(tmp_path / "e.sqlite")
    e = cm.propose_edit(s, "check", {"usage": "[unit]"}, ME, "clearer", root=d, skills=names)
    cm.decide(s, e["id"], "approve", ME, root=d, skills=names)
    assert cm.get_command("check", s, d, names).usage == "[unit]"
    f = d / "check.md"
    v = cm.get_command("check", None, d, names).version
    f.write_text(f.read_text().replace(f"version: {v}\n", f"version: {v + 1}\n", 1))
    now = cm.get_command("check", s, d, names)
    assert now.source == "file" and now.version == v + 1  # git moved on: the old edit no longer runs


# the API -----------------------------------------------------------------------------------------------------------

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


@pytest.fixture
def client(alpha_db, monkeypatch):
    monkeypatch.setenv("PM_DEV_USER", ME)
    app = create_app(alpha_db, seed=False, serve_web=False)
    app.state.agent_router = Router(AIConfig(project="test-project"), providers={})
    with TestClient(app) as c:
        yield c
    from projectmodel.db import backend
    backend.SQLITE_ANY_THREAD = False


def test_the_list_for_the_slash_menu(client):
    d = client.get("/api/agent/commands").json()
    names = [c["name"] for c in d["commands"]]
    assert names[0] == "help" and {"troubleshoot", "explain", "check", "review"} <= set(names)
    assert all(c["description"] for c in d["commands"]) and "review" in d["selection"]


def test_a_command_streams_and_is_kept_in_the_chat(client):
    # nothing selected: a question with choices, answered by rules
    r = client.post("/api/agent/command", json={"command": "check", "screen": {"page": "tree", "project": ALPHA}})
    ev = events(r.text)
    assert [n for n, _ in ev][0] == "chat" and "command" in [n for n, _ in ev]
    done = ev[-1][1]
    assert done["turn"]["command"]["outcome"] == "asked" and done["turn"]["choices"]
    assert done["turn"]["model_label"] == "Rules"
    # on the selection, with the model off: the rules' facts
    r = client.post("/api/agent/command", json={"command": "review", "args": "", "chat_id": done["chat_id"],
                                                "screen": {"page": "tree", "project": ALPHA, "focus": {
                                                    "kind": "equipment", "id": "eq:Airside AHU-2",
                                                    "label": "Airside AHU-2"}}})
    turn = events(r.text)[-1][1]["turn"]
    assert turn["command"]["target"] == "Airside AHU-2" and turn["command"]["via"] == "focus"
    assert turn["command"]["link"].startswith(f"/p/{ALPHA}/review?for=")
    chat = client.get(f"/api/agent/chats/{done['chat_id']}").json()
    users = [t for t in chat["log"] if t.get("role") == "user"]
    assert [u.get("command") for u in users][-2:] == ["check", "review"]
    assert client.post("/api/agent/command", json={"command": "rm -rf", "screen": {}}).status_code == 422


def test_the_review_link_filters_the_queue(client):
    everything = client.get(f"/api/projects/{ALPHA}/review").json()
    only = client.get(f"/api/projects/{ALPHA}/review", params={"for": "eq:Airside AHU-2"}).json()
    assert only["for"] == [{"id": "eq:Airside AHU-2", "label": "Airside AHU-2"}]
    assert 0 < only["total"] < everything["total"]


def test_commands_tab_edit_approve_then_the_next_run_uses_it(client):
    rows = client.get("/api/commands").json()["commands"]
    help_row = next(r for r in rows if r["name"] == "help")
    assert not help_row["editable"]
    r = client.post("/api/commands/review/edits", json={"why": "say it shorter",
                                                       "description": "What waits for a person on an item."})
    assert r.status_code == 200, r.text
    cid = r.json()["edit"]["id"]
    assert client.get("/api/commands/pending").json()["pending"][0]["id"] == cid
    assert client.post(f"/api/commands/edits/{cid}", json={"decision": "approve"}).status_code == 200
    menu = {c["name"]: c for c in client.get("/api/agent/commands").json()["commands"]}
    assert menu["review"]["description"] == "What waits for a person on an item." and menu["review"]["source"] == "edit"
    r = client.post("/api/agent/command", json={"command": "review", "args": "AHU-2",
                                                "screen": {"page": "tree", "project": ALPHA}})
    assert events(r.text)[-1][1]["turn"]["command"]["version"] == menu["review"]["version"]
    detail = client.get("/api/commands/review").json()
    assert detail["runs"][0]["version"] == menu["review"]["version"] and detail["history"]
    assert client.post("/api/commands/review/revert").status_code == 200
    assert {c["name"]: c for c in client.get("/api/agent/commands").json()["commands"]}["review"]["source"] == "file"
    assert client.post("/api/commands/help/edits", json={"why": "x", "description": "y"}).status_code == 422
