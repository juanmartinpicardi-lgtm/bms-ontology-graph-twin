"""The text agent (spec-agent §5, phase A2): Claude on Vertex AI with the graph's read tools, citing every fact.

    agent = Agent(router, tools=GraphTools(...), knowledge=kb, project="alpha/names_paths")
    turn = agent.run(history, "Why is zone 2-14 warm?", packet, emit=on_event)

`history` is the conversation so far in the Anthropic message shape (it grows by the turn's messages, append-only,
so thinking blocks stay valid). `emit` receives events as they happen, in the AG-UI spirit:

    Event("text", delta)                     answer text as it streams
    Event("tool", {"name", "input"})         a tool call starts
    Event("tool_result", {"name", "summary"})
    Event("model", {"model"})                the model changed (handover to Opus 5.5)
    Event("reset", {"why"})                  the answer so far is replaced (the citation check asked for a rewrite)
    Event("ui", {"tool", "args", "resolved"}) a screen action for the dock to run (agent/actions.py)
    Event("proposal", card)                  an edit proposal waits for a person to confirm (proposals.py)

Citations (spec-agent §9, plan §6.1 "candidates in, ids out"): every [[id]] in the answer must be an id a tool returned
in this conversation. After the answer, `check_citations` finds the ones that are not; when there are some, the model
is asked once to rewrite the answer with tool ids only. What is left unverified is in TurnResult.bad_cites.

Routing: Opus 5.5 (our only Claude model) at low effort by default; the reasoning job (high effort) when the person
asks to think it through, or once the turn needs more than HANDOVER tool hops (when that is another model). When the
GCP project has not enabled Opus,
the job's contender (Gemini 4 Argon) takes over, with the same tools and history. A model picked in the dock answers
the whole turn (when it is enabled). Every model call is logged by the router (job agent_chat or agent_reason).

Scope: the tools read one building. An opened project: `tools` (GraphTools). A building in the guided setup, not a
project yet: `setup` (agent/setup_tools.py), which reads what the setup's steps have read so far; the turn's context
packet then carries the building and the selected item as facts the answer may cite.

Attachments (agent/attachments.py): files the person attached are kept in the conversation as small placeholder
blocks; `expand` puts the PDF, image, table or text back in for every model call, so a follow-up still sees them.
"""

from __future__ import annotations

import json
import re
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from ..agent_tools import TOOLS, GraphTools
from . import actions, attachments
from .setup_tools import SETUP_NAMES, SETUP_TOOLS, SetupTools, call_setup
from ..agent_tools import MEMORY_TOOLS, MemoryTools, call_memory
from ..agent_tools import call as call_tool
from ..ai.calls import Router
from ..ai.jobs import get_job
from ..ai.models import get_model
from ..ai.prompts import load_prompt
from ..ai.providers import ModelError, ModelNotEnabled, ModelRequest, ModelUnavailable

MAX_STEPS = 14       # model calls in one turn
HANDOVER = 4         # tool hops on the chat model before the reasoning model takes over (when they differ)
RESULT_CHARS = 30000  # diagnose on a large unit is ~20k characters
REPAIRS = 1         # rewrites asked for when the answer cites ids no tool returned
THINK = re.compile(r"(?i)\b(think (it|this) (through|over)|think about it|reason (it|this) out|step by step|"
                   r"root cause|dig deeper)\b")

SKILL_TOOL = {"name": "skill_view",
              "description": "Read one of our skills (a procedure the team wrote, listed in 'Skills' in your "
                             "instructions). Read it before following it; cite it as [[skill:name]].",
              "input_schema": {"type": "object", "properties": {
                  "name": {"type": "string"},
                  "path": {"type": "string", "description": "Optional file inside the skill, e.g. rules/layouts.yaml"}},
                  "required": ["name"]}}


# Off during a slash command: confirming a proposal, and saving to memory (agent/commands.py).
COMMAND_OFF = {"decide_proposal", "propose_memory"}


@dataclass
class Event:
    type: str
    data: Any = None


@dataclass
class TurnResult:
    text: str
    model: str
    steps: list[dict] = field(default_factory=list)     # tool calls: name, input, summary, error
    cost_usd: float = 0.0
    seconds: float = 0.0
    calls: list[int] = field(default_factory=list)      # llm_calls rows
    cited: list[str] = field(default_factory=list)      # ids cited in the answer
    bad_cites: list[str] = field(default_factory=list)  # cited ids no tool returned in this conversation
    repaired: bool = False                              # the answer was rewritten after the citation check
    error: str | None = None
    note: str | None = None                             # e.g. the picked model was off, another answered


def citations(text: str) -> list[str]:
    return list(dict.fromkeys(re.findall(r"\[\[([^\]]+)\]\]", text)))


COMMAND_FACTS = re.compile(r"<(command|screen)_facts>(.*?)</\1_facts>", re.S)


def tool_text(history: list[dict]) -> str:
    """Every tool result in the conversation, as one string: the ids an answer may cite. The facts a slash command
    gathered by rules (<command_facts> in its question, agent/commands.py) count too: the same graph reads. So do
    the facts of a building in the setup that came with the question (<screen_facts>, setup_tools.screen_packet)."""
    out = []
    for m in history:
        if m["role"] == "user" and isinstance(m["content"], list):
            out += [b.get("content", "") for b in m["content"] if isinstance(b, dict) and b.get("type") == "tool_result"]
            for b in m["content"]:
                if isinstance(b, dict) and b.get("type") == "text":
                    out += [f[1] for f in COMMAND_FACTS.findall(b.get("text") or "")]
        elif m["role"] == "user" and isinstance(m["content"], str):
            out += [f[1] for f in COMMAND_FACTS.findall(m["content"])]
    return "\n".join(x if isinstance(x, str) else json.dumps(x) for x in out)


def check_citations(text: str, history: list[dict], tools=None) -> list[str]:
    """Cited ids that no tool result in the conversation contains (or, with `tools`, that resolve to nothing)."""
    seen = tool_text(history)
    resolve = getattr(tools, "resolve", None)
    files = attachments.attached_ids(history)
    bad = []
    for c in citations(text):
        if c.startswith(("m-", "skill:")):
            continue  # memory entries and skills come from the system prompt and skill_view
        if c.startswith("file:"):  # a file attached to this conversation, with an optional #p3 (page) or #r12 (row)
            if c[5:].split("#")[0] not in files:
                bad.append(c)
            continue
        if c.startswith(("lc-", "e-")):  # a rule or a journal episode: from memory_search or journal_search
            if json.dumps(c)[1:-1] not in seen and c not in seen:
                bad.append(c)
            continue
        if (json.dumps(c)[1:-1] not in seen and c not in seen) or (resolve is not None and resolve(c) is None):
            bad.append(c)
    return bad


def _summary(name: str, result: dict) -> str:
    if "error" in result:
        return f"error: {result['error']}"
    if name == "diagnose":
        return result.get("verdict", "done")
    if name == "run_check":
        fails = sum(v.get("fail", 0) for v in result.get("summary", {}).values())
        return f"{fails} failing" if fails else "all pass"
    if name == "read_sequence":
        return f"{len(result.get('sequences', []))} sequences, {len(result.get('relations', []))} relations"
    if name == "source_page":
        return " ".join(str(x) for x in (result.get("file"), result.get("sheet"), result.get("page") and
                                         f"page {result['page']}") if x) or "no document"
    if name == "show_graphic":
        return result.get("kind") or "no graphic"
    if name == "find_nodes":
        return f"{result.get('total', 0)} found"
    if name in ("upstream", "downstream"):
        return f"{result.get('total', 0)} linked"
    if name == "behaviour":
        return f"{len(result.get('facts', []))} sequence facts"
    if name == "describe":
        return f"{result.get('name')} · {result.get('class')} · {result.get('trust')}"
    if name == "skill_view":
        return "read"
    if name == "setup_find":
        return f"{result.get('total', 0)} found"
    if name == "setup_item":
        return f"{result.get('label')} · {result.get('status')}"
    if name == "setup_questions":
        return f"{result.get('total', 0)} waiting"
    if name == "setup_overview":
        return f"{len(result.get('steps_done', []))} steps read"
    if name == "read_attachment":
        return str(result.get("file") or "read")
    if "action" in result:
        return "on screen"
    if "proposal" in result:
        return f"proposed: {result['proposal']['summary']}"
    if "decided" in result:
        return f"{result['decided']['status']}: {result['decided']['summary']}"
    return "done"


class Agent:
    def __init__(self, router: Router, tools: GraphTools | None = None, knowledge=None, project: str | None = None,
                 person: str | None = None, store=None, app_context: str | None = None,
                 commands: list[dict] | None = None, setup: SetupTools | None = None):
        """`app_context`: what the agent knows about the app and every project (agent/foundations.py), so it can
        coach and answer questions about the app itself on any page. `commands`: the slash commands (name,
        description, usage), listed in the instructions so the agent can point a person to one. `setup`: the
        building in the guided setup the person is in (then `tools` is None: it has no graph yet)."""
        self.router, self.tools, self.kb, self.project, self.person = router, tools, knowledge, project, person
        self.store, self.app_context, self.commands = store, app_context, commands or []
        self.setup = setup
        self.chat_id: str | None = None  # the conversation: where its attached files are kept
        self._has_files = False
        # A slash command reads and explains (agent/commands.py): it cannot confirm a proposal or save to memory.
        self.command_mode = False
        # memory_search, journal_search, propose_memory (agent_tools.MemoryTools): need the store
        self.memory = MemoryTools(store, getattr(tools, "km", None), project, person) if store is not None else None
        self._emit: Callable[[Event], None] = lambda e: None
        self._question = ""
        self.source, self.source_ref = "agent", ""  # where proposals come from: agent (text) or voice; the chat id

    # prompt ------------------------------------------------------------------------------------------------------

    def system(self, prompt_id: str = "agent_chat") -> tuple[str, str]:
        """(system prompt, prompt ref). Stable for a project and person, so it is cached across turns."""
        p = load_prompt(prompt_id)
        parts = [p.render()[0]]
        if self.kb is not None:
            scopes = self.kb.scopes_for(self.project)
            if mem := self.kb.memory_text(scopes, self.person):
                parts.append("# Memory\nWhat the team knows, general first. Cite an entry as [[m-0001]] when it "
                             "shapes your answer.\n\n" + mem)
            if idx := self.kb.skills_index(scopes):
                parts.append("# Skills\nProcedures the team wrote. Read one with skill_view before you follow it.\n"
                             + "\n".join(f"- {s['name']} ({s['scope']}): {s['description']}" for s in idx))
        if self.commands:
            parts.append("# Commands\nSlash commands the person can type in this chat (or pick after typing /). When "
                         "one fits what they ask, mention it, e.g. `/check AHU-2`.\n"
                         + "\n".join(f"- /{c['name']}{(' ' + c['usage']) if c.get('usage') else ''}: "
                                     f"{c['description']}" for c in self.commands))
        if self.app_context:
            parts.append("# The app and your projects\nWhat you know about this app and every project in it. Use it "
                         "to answer questions about the app itself (what a page is for, how the pipeline works, where "
                         "to go next, which project is where) and to coach the person: name the page as Area › Page. "
                         "These answers need no citation; facts about one building still come from the tools.\n\n"
                         + self.app_context)
        if self.setup is not None:
            parts.append(
                f"# The building on screen: {self.setup.name} (in the guided setup)\n"
                f"The person is setting up {self.setup.name}. It is not a project yet, so there is no graph: your "
                "setup tools (setup_overview, setup_find, setup_item, setup_questions) read what the setup's steps "
                "have read from its documents so far, and the context carries the building, its steps, the item "
                "selected on screen and the items the question names.\n"
                f"- Answer about {self.setup.name} only. Never answer from another building or project, and do not "
                "list another project's equipment. If the person names another building, say you are reading "
                f"{self.setup.name}'s setup and that they need to open the other one.\n"
                "- \"This\", \"it\", \"this device\": the item in `selected_on_screen`, else the one in "
                "`named_in_question`. A tag may be typed any way (ef6, EF-6, EF 6): setup_find matches them all.\n"
                "- Say what the item is, where it was read (file, sheet and page), and its status in plain words: "
                "confirmed, or proposed by the reader and not confirmed yet. Never present a proposed item as a "
                "fact.\n"
                "- Then say what is not known yet and why: `not_known_yet` lists the steps not read and what each "
                "would add (a unit seen on a plan has no make, model, capacity or connections until the schedules "
                "are read). Do not fill the gap from how such units usually are.\n"
                "- Cite ids exactly as given ([[place:EF6]], [[room:1A01]], [[floor:RF]]). The trust word after a "
                "citation is the status: *verified* when a person decided it, *accepted* when confirmed by the "
                "auto-accept rule, *likely* when proposed.\n"
                "- For a first question on a new building, lead with where the setup stands: what the building "
                "is, which steps are read, what was found, and what waits for the person (questions in Review, "
                "the next step).")
        elif not self.tools:
            parts.append("# No project\nNo project is open, so the graph tools are not available. Answer from the "
                         "app context, the memory and skills, and say when a question needs a project open.")
        return "\n\n".join(parts), p.ref

    def tool_defs(self) -> list[dict]:
        out = list(TOOLS) if self.tools else []
        if self.setup is not None:
            out += SETUP_TOOLS
        if self._has_files:
            out.append(attachments.ATTACHMENT_TOOL)
        if self.kb is not None and self.kb.skills:
            out.append(SKILL_TOOL)
        if self.memory is not None:
            out += MEMORY_TOOLS
        out += actions.SCREEN_TOOLS  # drive the screen: the dock runs them (agent/actions.py)
        if self.tools is not None and self.store is not None:
            out += actions.PROPOSE_TOOLS  # edits, as proposals a person confirms
        if self.command_mode:
            out = [t for t in out if t["name"] not in COMMAND_OFF]
        return out

    def _run_tool(self, name: str, args: dict) -> dict:
        if self.command_mode and name in COMMAND_OFF:
            return {"error": f"{name} is not available in a slash command: commands read and explain. Make the "
                             "change a proposal (propose_*) for a person to confirm in Review."}
        if name in actions.SCREEN_NAMES:
            out = actions.screen_action(name, args, self.tools, getattr(self.tools, "km", None), heard=self._question)
            if "action" in out:
                self._emit(Event("ui", out["action"]))
            return out
        if name in actions.PROPOSE_NAMES:
            out = actions.propose(self.store, getattr(self.tools, "km", None), self.tools, self.project or "", name,
                                  args, person=self.person or "", source=self.source, source_ref=self.source_ref,
                                  heard=self._question)
            if card := out.get("proposal") or out.get("decided"):
                self._emit(Event("proposal", card))
            return out
        if self.memory is not None and name in {t["name"] for t in MEMORY_TOOLS}:
            return call_memory(self.memory, name, args)
        if name == "skill_view":
            if self.kb is None:
                return {"error": "no skills loaded"}
            try:
                return {"skill": args.get("name"), "text": self.kb.skill_view(args.get("name", ""), args.get("path"))}
            except KeyError as e:
                return {"error": str(e.args[0])}
        if name == "read_attachment":
            return attachments.read_attachment(self.chat_id, **{k: str(v) for k, v in (args or {}).items() if k in (
                "file", "pages", "rows", "sheet", "chars", "search")})
        if name in SETUP_NAMES:
            if self.setup is None:
                return {"error": "no building is being set up on screen"}
            return call_setup(self.setup, name, args)
        if self.tools is None:
            return {"error": "no project is open"}
        return call_tool(self.tools, name, args)

    def _messages(self, history: list[dict]) -> list[dict]:
        """The conversation as the model gets it: attached files put back in place of their placeholders."""
        return attachments.expand(history, self.chat_id) if self._has_files else history

    @property
    def _checker(self):
        """What resolves a cited id: the project's graph tools, or the setup's facts."""
        return self.tools if self.tools is not None else self.setup

    # the turn ----------------------------------------------------------------------------------------------------

    def run(self, history: list[dict], question: str, packet: dict,
            emit: Callable[[Event], None] = lambda e: None, model: str | None = None,
            effort: str | None = None, label: str | None = None, files: list[dict] | None = None) -> TurnResult:
        """One turn. `model` (a key in ai.models) pins the model for the whole turn: no handover; when this project
        cannot call it, the job's model answers and `note` says so.
        `effort` overrides the job's (low | medium | high). `label`: what the person typed, when the question is
        built for them (a slash command): the journal keeps it instead of the whole question. `files`: what the
        person attached to this message (attachments.accept's descriptions)."""
        t0 = time.perf_counter()
        self._emit, self._question = emit, question
        ctx = json.dumps(packet, ensure_ascii=False, default=str)
        if self.setup is not None:  # the building's facts came by rules: an answer may cite them (tool_text)
            ctx = f"<screen_facts>{ctx}</screen_facts>"
        user = f"<context>\n{ctx}\n</context>\n\n{question}"
        history.append({"role": "user", "content": user if not files else [
            *[attachments.placeholder(f) for f in files], {"type": "text", "text": user}]})
        self._has_files = bool(attachments.attached_ids(history))
        system, prompt_ref = self.system()
        tools = self.tool_defs()
        log_project = self.project or (f"intake:{self.setup.slug}" if self.setup is not None else "")
        job = "agent_reason" if THINK.search(label or question) else "agent_chat"
        pinned = model is not None
        asked = model
        model = model or pick_model(self.router, job)
        res = TurnResult(text="", model=model)
        emit(Event("model", {"model": model}))
        hops = 0
        for _ in range(MAX_STEPS):
            j = get_job(job)
            req = ModelRequest(system=system, messages=self._messages(history), tools=tools,
                               max_tokens=j.max_tokens, effort=effort or j.effort)
            try:
                resp = self.router.call(model, req, job=job, prompt=prompt_ref, store=self.store,
                                        project=log_project, on_text=lambda d: emit(Event("text", d)))
            except ModelNotEnabled as e:
                # This project cannot call that model: the job's contender takes the turn (the router remembers).
                # A picked model too: the person gets an answer, and the answer says which model gave it.
                if (nxt := pick_model(self.router, job)) == model:
                    res.error = str(e)
                    break
                pinned = False
                model = nxt
                emit(Event("model", {"model": model}))
                continue
            except (ModelError, ModelUnavailable) as e:
                res.error = str(e)
                break
            res.cost_usd += resp.cost_usd
            if resp.call_id:
                res.calls.append(resp.call_id)
            history.append({"role": "assistant", "content": resp.content})
            if resp.text:
                res.text += ("\n\n" if res.text else "") + resp.text
            if resp.stop_reason != "tool_use" or not resp.tool_calls:
                break
            results = []
            for tc in resp.tool_calls:
                emit(Event("tool", {"name": tc.name, "input": tc.input}))
                out = self._run_tool(tc.name, tc.input)
                text = json.dumps(out, ensure_ascii=False, default=str)
                if len(text) > RESULT_CHARS:
                    text = text[:RESULT_CHARS] + ' ... (cut: ask for less, e.g. describe one node)"'
                summary = _summary(tc.name, out)
                res.steps.append({"name": tc.name, "input": tc.input, "summary": summary, "error": "error" in out})
                emit(Event("tool_result", {"name": tc.name, "summary": summary}))
                results.append({"type": "tool_result", "tool_use_id": tc.id, "content": text,
                                **({"is_error": True} if "error" in out else {})})
            history.append({"role": "user", "content": results})
            hops += 1
            if job == "agent_chat" and hops >= HANDOVER and not pinned:
                # Hand over to the reasoning model. When that is the same model (no Opus in this project: Argon
                # both), stay on the chat job: thinking harder half way through costs time and adds little.
                # A family that already answered "not enabled" (Opus 404: Claude is off here) is not tried again.
                off = {get_model(k).family for k in self.router.not_enabled}
                if (nxt := pick_model(self.router, "agent_reason")) != model and get_model(nxt).family not in off:
                    job, model = "agent_reason", nxt
                    emit(Event("model", {"model": model}))
        else:
            res.error = f"stopped after {MAX_STEPS} steps"
        repairs = 0
        while not res.error and res.text and repairs < REPAIRS and history[-1]["role"] == "assistant" \
                and (bad := check_citations(res.text, history, self._checker)):
            # Ids out (plan §6.1): an id the tools never returned is not a citation. Ask once for a rewrite.
            repairs += 1
            history.append({"role": "user", "content": (
                "Citation check: these ids are not in any tool result of this conversation: "
                + ", ".join(bad[:20]) + ". Rewrite the whole answer citing only ids copied from tool results; drop "
                "any sentence you cannot cite that way. Do not call tools.")})
            emit(Event("reset", {"why": "citation check"}))
            j = get_job(job)
            try:
                resp = self.router.call(model, ModelRequest(system=system, messages=self._messages(history),
                                                            tools=tools, max_tokens=j.max_tokens,
                                                            effort=effort or j.effort),
                                        job=job, prompt=prompt_ref, store=self.store, project=log_project,
                                        on_text=lambda d: emit(Event("text", d)))
            except (ModelError, ModelUnavailable, ModelNotEnabled) as e:
                history.pop()
                res.error = str(e)
                break
            res.cost_usd += resp.cost_usd
            if resp.call_id:
                res.calls.append(resp.call_id)
            history.append({"role": "assistant", "content": resp.content})
            if resp.text:
                res.text, res.repaired = resp.text, True
            if resp.stop_reason == "tool_use":
                # it asked for a tool anyway: answer the call with an error so the history stays well formed
                history.append({"role": "user", "content": [
                    {"type": "tool_result", "tool_use_id": tc.id, "content": '{"error": "no tools in a rewrite"}',
                     "is_error": True} for tc in resp.tool_calls]})
                history.append({"role": "assistant", "content": [{"type": "text", "text": res.text}]})
        if history[-1]["role"] == "user":
            # The turn ended without an answer (error or step limit): close it so the next question starts cleanly.
            history.append({"role": "assistant", "content": [{"type": "text", "text": res.error or "(stopped)"}]})
        res.model = model
        if asked and model != asked and not res.error:
            res.note = (f"{get_model(asked).label} is not enabled in this Google Cloud project: "
                        f"{get_model(model).label} answered.")
        res.seconds = round(time.perf_counter() - t0, 2)
        res.cited = citations(res.text)
        res.bad_cites = check_citations(res.text, history, self._checker) if self._checker is not None else []
        self._journal(label or question, res)
        return res

    def _journal(self, question: str, res: "TurnResult") -> None:
        """The question and the answer as an episode in the person's journal, when they agreed (journal.py)."""
        if self.store is None or not self.person:
            return
        from .. import journal
        journal.record(self.store, "agent", self.person, f"Asked: {question.strip()[:200]}",
                       {"question": question, "answer": res.text[:4000], "model": res.model, "steps": [
                           {"name": s["name"], "input": s["input"], "summary": s["summary"]} for s in res.steps],
                        "cited": res.cited, "cost_usd": round(res.cost_usd, 5), "error": res.error},
                       project=self.project or "", action="ask")


def pick_model(router: Router, job: str) -> str:
    """The job's default model, or its contender when this GCP project has not enabled the default (Opus 5.5 ->
    Gemini 4 Argon for agent_chat)."""
    j = get_job(job)
    return router.first_enabled([m for m in (j.default, *j.contender) if m])


def model_label(key: str) -> str:
    return get_model(key).label
