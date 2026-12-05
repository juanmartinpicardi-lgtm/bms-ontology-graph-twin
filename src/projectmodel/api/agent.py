"""The agent dock: status, conversations, and an answer that streams (agent/chat.py does the work).

    GET    /api/agent/status             ready or not, which model answers, the models one may pick
    GET    /api/agent/chats              earlier conversations, newest first
    GET    /api/agent/chats/{id}         one conversation (what the dock shows)
    DELETE /api/agent/chats/{id}
    POST   /api/agent/ask                {question, chat_id?, project?, screen, model?, route?} -> server-sent events
    GET    /api/agent/commands           the slash commands for the / list: name, description, usage (help first)
    POST   /api/agent/command            {command, args?, chat_id?, screen, model?, route?, via?} -> the same events:
                                         one slash command run on the selection or its argument (agent/commands.py)

The events, as Agent.run emits them (the AG-UI pattern of spec-agent §7):

    chat        {id}                           the conversation this turn belongs to
    model       {model, label}                 who answers (changes on a handover)
    step        {name, text}                   a tool call starts, in plain words ("Reading AHU-2")
    step_done   {name, text, summary, error}
    text        {delta}                        answer text as it streams
    reset       {why}                          the answer so far is replaced (the citation check asked for a rewrite)
    ui          {tool, args, resolved}         a screen action for the dock to run (agent/actions.py), with Undo
    proposal    {id, summary, ops, status…}    an edit proposal: a Confirm card in the dock (proposals.py)
    command     {name, version, target, choices, ask}   a slash command: what it runs on, or the question it asks
    done        {turn}                         the finished turn, as stored in the conversation

`screen` is what the person is looking at: {page, title, project, project_label, focus: {kind, id, label},
selection: [...], floor, scenario, setup_step, document, view}. The agent gets a small context packet built from it by
rules (agent/context.py). Every model call is logged with its cost (ai/calls.py).
"""
from __future__ import annotations

import logging
import re
import time
import uuid
from functools import lru_cache

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from ..agent.actions import SCREEN_NAMES
from ..agent.chat import Agent, Event, model_label, pick_model
from ..agent.context import Ref, ScreenState, chips_for, context_packet
from ..ai.calls import default_router
from ..ai.models import LIVE
from ..db.store import Store
from ..projects import label as project_label, list_projects, site_of, summaries
from .auth import User, current_user
from .deps import graph_tools, knowledge_model, store
from .stream import sse

router = APIRouter(prefix="/api/agent", tags=["agent"])
slow = logging.getLogger("projectmodel.api.agent")
SLOW_READY_S = 2.0  # getting ready for a question (store, tools, memory) longer than this is logged

# Each tool step in plain words, while it runs and once done (as app/agent_ui.py's STEP_WORDS).
STEP_WORDS = {"find_nodes": ("Searching the graph", "Searched the graph"), "describe": ("Reading", "Read"),
              "upstream": ("Following what feeds", "Followed what feeds"),
              "downstream": ("Following what is fed by", "Followed what is fed by"),
              "behaviour": ("Reading the sequences for", "Read the sequences for"),
              "read_sequence": ("Reading the sequence for", "Read the sequence for"),
              "source_page": ("Opening the source page of", "Opened the source page of"),
              "run_check": ("Running the checks on", "Ran the checks on"),
              "show_graphic": ("Opening the graphic of", "Opened the graphic of"),
              "diagnose": ("Checking the design of", "Checked the design of"),
              "skill_view": ("Reading the skill", "Read the skill"),
              "navigate": ("Opening", "Opened"), "show_floor": ("Showing the floor", "Showed the floor"),
              "select": ("Selecting", "Selected"), "highlight": ("Highlighting", "Highlighted"),
              "focus": ("Focusing on", "Focused on"), "set_view": ("Changing the view", "Changed the view"),
              "open_document": ("Opening the document", "Opened the document"), "undo": ("Undoing", "Undid"),
              "propose_add": ("Proposing to add", "Proposed to add"),
              "propose_remove": ("Proposing to remove", "Proposed to remove"),
              "propose_swap_model": ("Proposing a model swap for", "Proposed a model swap for"),
              "propose_move_point": ("Proposing to move", "Proposed to move"),
              "propose_rename": ("Proposing to rename", "Proposed to rename"),
              "propose_add_point": ("Proposing a point on", "Proposed a point on"),
              "decide_proposal": ("Recording your decision", "Recorded your decision")}
RULE_STEPS = ("explain_rules", "troubleshoot_rules", "check_rules", "review_rules")  # a command's own reads
ROUTE_EFFORT = {"auto": None, "quick": "low", "thorough": "high"}
PICKS = ["auto", "argon", "hydrogen", "opus"]  # Opus 5.5 is the only Claude model we use (ai/models.py)
PICK_NOTE = {"argon": "Steady: 4 to 9 s a step", "hydrogen": "Cheaper; speed varies a lot",
             "opus": "Deepest reasoning"}


def get_router(db):
    """The app's router, told which models this GCP project could not call lately (from the call log in `db`)."""
    r = default_router()
    if r.ready and not r.learnt:
        try:
            r.learn(Store(db))
        except Exception:  # noqa: BLE001 - an old database: learn from the calls instead
            r.learnt = True
    return r


def label_of(key: str) -> str:
    return (LIVE.label if key == LIVE.key else model_label(key)).split(" (")[0]


def _short(key: str) -> str:
    return label_of(key).replace("Claude ", "").replace("Gemini 4 ", "").replace("Gemini ", "")


def step_text(name: str, args: dict, tools, done: bool = False) -> str:
    if name in RULE_STEPS:
        return str((args or {}).get("text") or "Reading the graph")
    verb = STEP_WORDS.get(name, (name.replace("_", " ").capitalize(),) * 2)[1 if done else 0]
    args = args or {}
    if node := args.get("node_id"):
        n = tools.tree.by_id.get(str(node)) if tools is not None else None
        return f"{verb} {n.label if n else node}"
    if what := (args.get("query") or args.get("cls") or args.get("name") or args.get("page") or args.get("floor")
                or args.get("target") or args.get("what") or args.get("equipment") or args.get("point")
                or args.get("file")):
        return f"{verb} for “{what}”" if name == "find_nodes" else f"{verb} {what}"
    return verb


def cite_label(tools, cite: str) -> str | None:
    """A citation in plain words for its chip in the dock: the node's name, "AHU-1 feeds VAV-12", a document page
    (ux-review C2: the chips showed `unit:AHU1|feeds|unit:VAV12` and `pt:TROOPD-NAE01/...`)."""
    from ..review import rel_words
    try:
        r = tools.resolve(cite) if tools is not None else None
    except Exception:  # noqa: BLE001 - a chip without a name keeps its id
        r = None
    if not r:
        return None
    if r.get("kind") == "relation" and cite.startswith("rel:"):
        src, rel, dst = cite[4:].split("|")
        name = lambda i: (tools.resolve(i) or {}).get("label") or i.split(":", 1)[-1]  # noqa: E731
        return f"{name(src)} {rel_words(rel)} {name(dst)}"
    if r.get("kind") == "page":
        where = f"page {r['page']}" if r.get("page") else f"row {r['row']}" if r.get("row") else ""
        return f"{r['file']}{', ' + where if where else ''}"
    if r.get("kind") == "issue":
        return str(r.get("text") or "")[:60] or None
    return r.get("label") or None


def cite_labels(tools, cited: list[str]) -> dict[str, str]:
    return {c: lab for c in dict.fromkeys(cited or []) if (lab := cite_label(tools, c))}


@lru_cache(maxsize=2)
def _knowledge(stamp: int):
    from ..memory import load_knowledge
    try:
        return load_knowledge(km=knowledge_model())
    except Exception:  # noqa: BLE001 - the agent answers without memory rather than not at all
        return None


def _app_context(s: Store) -> str:
    from ..agent.foundations import foundations_text, projects_text
    try:
        return foundations_text() + "\n\n" + projects_text(s)
    except Exception:  # noqa: BLE001
        return ""


@router.get("/status")
def status(request: Request) -> dict:
    r = getattr(request.app.state, "agent_router", None) or get_router(request.app.state.db)
    if not r.ready:
        return {"ready": False, "line": "Models off", "why": r.why_not_ready(), "models": []}
    key = pick_model(r, "agent_chat")
    off = sorted(r.not_enabled)
    return {"ready": True, "line": f"{_short(key)} · Vertex AI", "answering": key, "answering_label": label_of(key),
            "why": f"GCP project {r.config.project}, region {r.config.region}. Every call is logged with its cost.",
            "not_enabled": [{"key": k, "label": label_of(k)} for k in off],
            "models": [{"key": k, "label": "Auto" if k == "auto" else _short(k),
                        "note": f"Now {_short(key)}" if k == "auto" else PICK_NOTE.get(k, "")}
                       for k in PICKS if k not in off],
            "routes": [{"key": "auto", "label": "Auto-route"}, {"key": "quick", "label": "Quick"},
                       {"key": "thorough", "label": "Thorough"}]}


@router.get("/chats")
def chats(s: Store = Depends(store), limit: int = 30) -> dict:
    return {"chats": s.chats(limit)}


@router.get("/chats/{chat_id}")
def chat(chat_id: str, s: Store = Depends(store)) -> dict:
    c = s.chat(chat_id)
    if c is None:
        raise HTTPException(404, "No such conversation")
    return {"id": c["id"], "title": c["title"], "project": c["project"], "person": c["person"], "log": c["log"],
            "updated_at": c["updated_at"]}


@router.delete("/chats/{chat_id}")
def delete_chat(chat_id: str, s: Store = Depends(store), user: User = Depends(current_user)) -> dict:
    s.delete_chat(chat_id)
    return {"removed": chat_id}


class RefIn(BaseModel):
    kind: str
    id: str
    label: str = ""

    def ref(self) -> Ref:
        return Ref(self.kind, self.id, self.label or self.id)


class Screen(BaseModel):
    page: str = ""
    title: str = ""
    project: str | None = None
    focus: RefIn | None = None
    selection: list[RefIn] = Field(default_factory=list)
    floor: RefIn | None = None
    scenario: RefIn | None = None
    document: RefIn | None = None
    setup_step: RefIn | None = None
    view: dict = Field(default_factory=dict)


class Ask(BaseModel):
    question: str
    chat_id: str | None = None
    screen: Screen = Field(default_factory=Screen)
    model: str | None = None   # a key of PICKS; auto or None lets the job decide
    route: str = "auto"        # auto | quick | thorough
    via: str = "text"          # text | voice (ask_expert from a voice session: proposals say they came by voice)


def screen_state(sc: Screen, projects: list[str]) -> ScreenState:
    project = sc.project if sc.project in projects else None
    return ScreenState(page=sc.page, title=sc.title or sc.page, project=project,
                       project_label=project_label(project) if project else "",
                       focus=sc.focus.ref() if sc.focus else None, selection=[r.ref() for r in sc.selection],
                       floor=sc.floor.ref() if sc.floor else None,
                       scenario=sc.scenario.ref() if sc.scenario else None,
                       document=sc.document.ref() if sc.document else None,
                       setup_step=sc.setup_step.ref() if sc.setup_step else None, view=sc.view)


def make_agent(s: Store, tools, project: str | None, user: User, r) -> Agent:
    return Agent(r, tools=tools, knowledge=_knowledge(int(time.time() // 60)), project=project,
                 person=user.email, store=s, app_context=_app_context(s), commands=_command_index(s))


def _command_index(s: Store) -> list[dict]:
    from ..agent import commands as cm
    try:
        kb = _knowledge(int(time.time() // 60))
        return [c.brief() for c in cm.effective(s, skills=set(kb.skills) if kb else None).values()
                if c.status == "active"]
    except Exception:  # noqa: BLE001 - the agent answers without the list rather than not at all
        return []


class Turn:
    """What /ask and /command share: the store, the screen, the project's tools, the context packet, the
    conversation, and the events the agent's stream becomes."""

    def __init__(self, request: Request, screen: Screen, chat_id: str | None, emit):
        self.s = Store(request.app.state.db)
        self.state = screen_state(screen, list_projects(self.s))
        self.project = self.state.project
        self.tools = None
        if self.project:
            try:
                self.tools = graph_tools(request, self.s, self.project)
            except Exception:  # noqa: BLE001 - a project with no graph yet: the agent works without tools
                self.tools = None
        self.chips = chips_for(self.state)
        summary = None
        if self.project:
            n = summaries(self.s).get(self.project, {}).get("nodes", {})
            summary = {"points": n.get("point", 0), "equipment": n.get("equipment", 0),
                       "kind": site_of(self.project).kind}
        self.packet = context_packet(self.chips, self.state, self.tools, summary)
        self.chat_id = chat_id or uuid.uuid4().hex[:12]
        prior = self.s.chat(self.chat_id) or {"log": [], "api": []}
        self.log, self.api = prior["log"], prior["api"]
        self.emit = emit
        emit("chat", {"id": self.chat_id})

    def on(self, ev: Event) -> None:
        emit, tools = self.emit, self.tools
        if ev.type == "text":
            emit("text", {"delta": ev.data})
        elif ev.type == "tool":
            emit("step", {"name": ev.data["name"], "text": step_text(ev.data["name"], ev.data.get("input"), tools)})
        elif ev.type == "tool_result":
            emit("step_done", {"name": ev.data["name"], "summary": ev.data.get("summary")})
        elif ev.type == "model":
            emit("model", {"model": ev.data["model"], "label": label_of(ev.data["model"])})
        elif ev.type in ("reset", "ui", "proposal", "command"):
            emit(ev.type, ev.data)

    def steps(self, steps: list[dict]) -> list[dict]:
        return [dict(st, text=step_text(st["name"], st["input"], self.tools, done=True)) for st in steps]

    def save(self, user: User) -> None:
        first = next((t["text"] for t in self.log if t["role"] == "user" and t.get("text")), "Conversation")
        self.s.save_chat(self.chat_id, first[:90], self.log, self.api, self.project or "", user.email)


@router.post("/ask")
def ask(a: Ask, request: Request, user: User = Depends(current_user)):
    """One question; the answer streams as server-sent events (see the module docstring)."""
    question = a.question.strip()
    if not question:
        raise HTTPException(422, "Ask a question.")
    db = request.app.state.db
    agent_router = getattr(request.app.state, "agent_router", None) or get_router(db)  # tests hand in a scripted one

    def work(emit):
        t0 = time.perf_counter()
        tn = Turn(request, a.screen, a.chat_id, emit)
        s, project, tools, chips, packet, chat_id = tn.s, tn.project, tn.tools, tn.chips, tn.packet, tn.chat_id
        log, api = tn.log, tn.api
        user_turn = {"role": "user", "text": question, "context": [c.label for c in chips], "at": time.time()}
        log.append(user_turn)
        on = tn.on

        model = None if a.model in (None, "", "auto") or a.model not in PICKS else a.model
        agent = make_agent(s, tools, project, user, agent_router)
        if (ready_s := time.perf_counter() - t0) > SLOW_READY_S:
            # Before the model is called nothing should take time (main._warm loads it all at start). When it
            # does, the person waits in silence: say so in the server's log, where it can be found.
            slow.warning("agent: %.1f s to get ready before the model was called (project %s)", ready_s, project)
        agent.source, agent.source_ref = ("voice" if a.via == "voice" else "agent"), chat_id
        if not agent.router.ready:
            res_turn = {"role": "assistant", "text": "", "error": agent.router.why_not_ready(), "steps": []}
        else:
            res = agent.run(api, question, packet, emit=on, model=model, effort=ROUTE_EFFORT.get(a.route))
            res_turn = {"role": "assistant", "text": res.text, "model": res.model, "model_label": label_of(res.model),
                        "cost": res.cost_usd, "seconds": res.seconds, "error": res.error, "cited": res.cited,
                        "cite_labels": cite_labels(tools, res.cited),
                        "bad_cites": res.bad_cites, "note": res.note, "via": a.via,
                        "actions": [st["input"] | {"tool": st["name"]} for st in res.steps
                                    if st["name"] in SCREEN_NAMES],
                        "steps": [dict(st, text=step_text(st["name"], st["input"], tools, done=True))
                                  for st in res.steps]}
        log.append(res_turn)
        tn.save(user)
        return {"chat_id": chat_id, "turn": res_turn, "packet": packet}

    return sse(work)


# slash commands (backlog item 17, agent/commands.py) ----------------------------------------------------------------

@router.get("/commands")
def command_list(s: Store = Depends(store)) -> dict:
    """The / list: /help first, then the active commands by name, each with its one-line description."""
    from ..agent import commands as cm
    kb = _knowledge(int(time.time() // 60))
    try:
        cmds = cm.effective(s, skills=set(kb.skills) if kb else None)
    except cm.CommandError as e:
        raise HTTPException(500, "The command files do not load: " + "; ".join(e.problems)) from e
    return {"commands": [cm.HELP.brief()] + [c.brief() for c in sorted(cmds.values(), key=lambda c: c.name)
                                             if c.status == "active"],
            "selection": cm.SELECTION}


class CommandIn(BaseModel):
    command: str
    args: str = ""
    chat_id: str | None = None
    screen: Screen = Field(default_factory=Screen)
    model: str | None = None
    route: str = "auto"
    via: str = "text"          # text | voice: the same command, typed or spoken ("troubleshoot this")


@router.post("/command")
def command(a: CommandIn, request: Request, user: User = Depends(current_user)):
    """One slash command, run on its argument or the selection (agent/commands.run_command). The events are /ask's,
    plus `command` first: what it runs on, or the question it asks with its choices."""
    from ..agent import commands as cm
    name = a.command.strip().lstrip("/").lower()
    if not re.fullmatch(r"[a-z][a-z0-9-]{0,31}|", name):
        raise HTTPException(422, "A command is a word after /, e.g. /check.")
    db = request.app.state.db
    agent_router = getattr(request.app.state, "agent_router", None) or get_router(db)

    def work(emit):
        tn = Turn(request, a.screen, a.chat_id, emit)
        typed = f"/{name or 'help'}{(' ' + a.args.strip()) if a.args.strip() else ''}"
        tn.log.append({"role": "user", "text": typed, "command": name or "help", "via": a.via,
                       "context": [c.label for c in tn.chips], "at": time.time()})
        agent = make_agent(tn.s, tn.tools, tn.project, user, agent_router)
        agent.source, agent.source_ref = ("voice" if a.via == "voice" else "agent"), tn.chat_id
        ctx = cm.CommandContext(store=tn.s, project=tn.project, tools=tn.tools, agent=agent, screen=tn.state,
                                packet=tn.packet, person=user.email, via=a.via, chat_id=tn.chat_id,
                                skills=_knowledge(int(time.time() // 60)))
        model = None if a.model in (None, "", "auto") or a.model not in PICKS else a.model
        res = cm.run_command(name, a.args, ctx, emit=tn.on, history=tn.api, model=model,
                             effort=ROUTE_EFFORT.get(a.route))
        if res.outcome in ("rules", "asked", "unknown") or (res.outcome == "error" and not res.calls):
            # no model answered: keep the turn in the model's history too, so the next question can refer to it
            tn.api.append({"role": "user", "content": typed})
            tn.api.append({"role": "assistant", "content": [{"type": "text", "text": res.text or res.error or ""}]})
        turn = {"role": "assistant", "text": res.text, "model": res.model,
                "model_label": label_of(res.model) if res.model else "Rules", "cost": res.cost_usd,
                "seconds": res.seconds, "error": res.error, "cited": res.cited, "bad_cites": res.bad_cites,
                "cite_labels": cite_labels(tn.tools, res.cited),
                "note": res.note, "via": a.via, "steps": tn.steps(res.steps),
                "command": {"name": res.command, "version": res.version, "target": res.target.get("label", ""),
                            "via": res.target.get("via", ""), "outcome": res.outcome, "link": res.link},
                "choices": res.choices,
                "actions": [st["input"] | {"tool": st["name"]} for st in res.steps if st["name"] in SCREEN_NAMES]}
        tn.log.append(turn)
        tn.save(user)
        return {"chat_id": tn.chat_id, "turn": turn, "packet": tn.packet}

    return sse(work)
