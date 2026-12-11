"""Slash commands in the agent chat (backlog item 17): `/troubleshoot`, `/explain`, `/check`, `/review`, and the built-in
`/help`. A command is the trigger a person types; a skill is the procedure behind it.

    cmds = load_commands(skills=set(kb.skills))            # knowledge/commands/<name>.md, checked
    cmds = effective(store, skills=...)                    # the files, with the edits people approved on top
    name, args = parse("/troubleshoot too cold on AHU-2")  # ("troubleshoot", "too cold on AHU-2")
    res = run_command("check", "AHU-2", ctx, emit=on)      # one entry point: the chat, the API and voice

A command file has the frontmatter style of a skill's SKILL.md:

    ---
    name: check
    description: One line, shown in the / list.
    usage: "[item]"                     the argument hint
    version: 1
    metadata:
      projectmodel:
        skills: [commissioning-checks]  linked skills: their text goes to the model with the command's
        context: [equipment, point, room, building]   what it can run on
        gather: check                   the facts rules collect first (describe | chain | check | review)
        answer: agent                   agent: the model explains the facts | rules: the facts are the answer
        status: active
        locked: false
        method: human
        approved_by: project-model-team
    ---
    ## When to use ...
    ## Instructions ...                 what the model is told to do with the facts

How a command runs (rules first, the model last):
1. The target. An argument names an item ("AHU-2", "the chillers", "room 335") or the whole building ("building");
   with none, the selection on the page is used (SELECTION says what that is per page). With neither, the answer is a
   question with buttons (the whole building, or one of the main units), and no model is called.
2. The facts, gathered by rules from the graph (GraphTools): the same reads the agent's tools make, so every id in
   them can be cited.
3. The answer. `answer: rules` (/review, /help): the facts are the answer, no model call. `answer: agent`: the agent
   gets the command's instructions, its linked skills and the facts, and answers with citations, with the graph
   tools at hand. When models are off, the facts are shown as they are.

Commands read and explain. During a command the agent cannot confirm a proposal or save to memory
(`Agent.command_mode`): anything it would change becomes an edit proposal (status proposed, method llm) waiting in
Review. No write-back to a source. Every model call is logged by the router, and every run in `command_runs` (usage
count and history on the Memory page's Commands tab).

Edits: the files in git are the defaults. A person proposes an edit on the Commands tab, a person approves it, and it
is kept in the database (`command_versions`), which is durable on Cloud SQL where Cloud Run's disk is not. The newest
approved edit wins until the file's own version is raised in git. Revert puts the previous approved text back.
"""
from __future__ import annotations

import json
import re
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml

NAME = re.compile(r"^[a-z][a-z0-9]*(-[a-z0-9]+)*$")
CONTEXTS = ("equipment", "point", "room", "building")
GATHERS = ("describe", "chain", "check", "review")
TWIN_PAGES = ("digital-twin", "Digital_Twin", "twin")
ANSWERS = ("agent", "rules")
STATUS = ("active", "draft", "retired")
SECTIONS = ("When to use", "Instructions")
EDITABLE = ("description", "usage", "skills", "context", "body")
LIKELY = 0.8         # below this a proposed fact is "low confidence" (the score report's threshold)
FACT_CHARS = 24000   # the facts the model gets, at most (a whole-building check is cut, with a note)
MAX_TARGETS = 20     # a selection of more items runs on the first 20, and says so

BUILDING_WORDS = re.compile(r"(?i)\b(the\s+)?(whole\s+)?(building|site|project|everything|all units|everywhere)\b")
SYMPTOM = re.compile(
    r"(?i)\b(too|very|a bit|running|runs|is|are|feels?|it'?s|"
    r"warm|hot|heat(?:ing)?|cold|cool(?:ing)?|chilly|freezing|humid|humidity|damp|dry|stuffy|drafty|draughty|noisy|"
    r"loud|quiet|smell\w*|odou?r|airflow|no air|low air|high|low|pressure|alarm\w*|fault\w*|trip\w*|off|on|"
    r"not|cannot|can'?t|won'?t|doesn'?t|reach\w*|setpoint|comfort\w*|uncomfortable|complain\w*|swing\w*|hunting|"
    r"cycling|short-cycling|why|what|the|a|an|in|at|for|of|with|and|or|but)\b")
FILLER = re.compile(r"(?i)^\s*(on|for|of|in|at|about|the|this|that)\b\s*")
TAGLIKE = re.compile(r"(?i)\b[a-z]{1,8}[- ]?\d+(?:[-.]\d+)*[a-z]?\b")

# What "the selection" is on each page (the screen the dock sends; web/src pages publish it with usePublishScreen).
SELECTION = {
    "Equipment_3D": "the unit on screen",
    "tree": "the selected equipment or point",
    "Plant_view": "the machine you clicked, else the plant on screen",
    "digital-twin": "the unit or room you clicked (a floor alone is not a target)",
    "Graph_3D": "the node you clicked",
    "review": "the rows you ticked (the first 20)",
    "points": "the I/O plan rows you ticked (the first 20)",
    "sequences": "the units the chosen sequence names",
    "*": "what the page has in focus, if anything; else name an item, or pick one when asked",
}


class CommandError(ValueError):
    def __init__(self, problems: list[str]):
        super().__init__("; ".join(problems))
        self.problems = problems


@dataclass
class Command:
    name: str
    description: str
    usage: str = ""
    version: int = 1
    skills: list[str] = field(default_factory=list)
    context: list[str] = field(default_factory=list)
    gather: str = "describe"
    answer: str = "agent"
    status: str = "active"
    locked: bool = False
    method: str = "human"
    approved_by: str = ""
    body: str = ""
    text: str = ""                 # the whole file (frontmatter + body), as it is kept
    path: Path | None = None
    builtin: bool = False
    source: str = "file"           # file | edit (an approved edit in command_versions)
    edit_id: str | None = None
    file_version: int = 1          # the version of the file in git

    def brief(self) -> dict:
        return {"name": self.name, "description": self.description, "usage": self.usage, "version": self.version,
                "builtin": self.builtin, "editable": not self.builtin and not self.locked, "context": self.context,
                "skills": self.skills, "answer": self.answer, "source": self.source}


HELP = Command(name="help", description="List the commands and what each one does.", usage="", builtin=True,
               answer="rules", context=[], gather="", locked=True,
               body="Built in: lists every command with its one-line description. Not editable.")


# files -------------------------------------------------------------------------------------------------------------

def commands_dir(root: Path | None = None) -> Path:
    from ..memory import knowledge_dir
    return Path(root) if root is not None else knowledge_dir() / "commands"


def _frontmatter(text: str) -> tuple[dict, str] | None:
    if not text.startswith("---\n") or "\n---\n" not in text[4:]:
        return None
    front, body = text[4:].split("\n---\n", 1)
    try:
        data = yaml.safe_load(front) or {}
    except yaml.YAMLError:
        return None
    return (data, body.strip()) if isinstance(data, dict) else None


def parse_text(text: str, where: str, skills: set[str] | None = None, expect: str | None = None
               ) -> tuple[Command | None, list[str]]:
    """One command file's text -> (Command, problems). `skills`: the skill names that exist (linked skills are
    checked against them); `expect`: the name the file must carry (its file name)."""
    problems: list[str] = []
    parsed = _frontmatter(text)
    if parsed is None:
        return None, [f"{where}: needs YAML frontmatter between --- lines"]
    front, body = parsed
    pm = ((front.get("metadata") or {}).get("projectmodel")) or {}
    c = Command(name=str(front.get("name") or ""), description=" ".join(str(front.get("description") or "").split()),
                usage=str(front.get("usage") or ""), version=front.get("version", 1),
                skills=[str(s) for s in pm.get("skills") or []], context=[str(x) for x in pm.get("context") or []],
                gather=str(pm.get("gather") or ""), answer=str(pm.get("answer") or "agent"),
                status=str(pm.get("status") or "active"), locked=bool(pm.get("locked", False)),
                method=str(pm.get("method") or "human"), approved_by=str(pm.get("approved_by") or ""), body=body,
                text=text)
    if not NAME.match(c.name) or len(c.name) > 32:
        problems.append(f"{where}: name {c.name!r} must be one lowercase word (hyphens allowed), at most 32 characters")
    elif expect and c.name != expect:
        problems.append(f"{where}: name {c.name!r} must match its file name {expect!r}")
    if c.name == "help":
        problems.append(f"{where}: /help is built in and cannot be a file")
    if not c.description or len(c.description) > 200:
        problems.append(f"{where}: description must be one line of 1 to 200 characters")
    if len(c.usage) > 60:
        problems.append(f"{where}: usage must be at most 60 characters")
    if not isinstance(c.version, int) or c.version < 1:
        problems.append(f"{where}: version must be a positive integer")
    if c.gather not in GATHERS:
        problems.append(f"{where}: gather {c.gather!r} must be one of {', '.join(GATHERS)}")
    if c.answer not in ANSWERS:
        problems.append(f"{where}: answer {c.answer!r} must be one of {', '.join(ANSWERS)}")
    if c.status not in STATUS:
        problems.append(f"{where}: status {c.status!r} must be one of {', '.join(STATUS)}")
    if not c.context or any(x not in CONTEXTS for x in c.context):
        problems.append(f"{where}: context must list what it runs on, from {', '.join(CONTEXTS)}")
    if skills is not None:
        problems += [f"{where}: linked skill {s!r} does not exist" for s in c.skills if s not in skills]
    for s in SECTIONS:
        if f"## {s}" not in body:
            problems.append(f"{where}: needs a '## {s}' section")
    if len(body) > 8000:
        problems.append(f"{where}: the text is over 8,000 characters; keep a command short and put a procedure in a "
                        "skill")
    return (None if problems else c), problems


def load_commands(root: Path | None = None, skills: set[str] | None = None) -> dict[str, Command]:
    """Every command file under knowledge/commands/, checked. Raises CommandError listing every problem."""
    d = commands_dir(root)
    out: dict[str, Command] = {}
    problems: list[str] = []
    for p in sorted(d.glob("*.md")):
        if p.name.upper() == "README.MD":
            continue
        c, probs = parse_text(p.read_text(), f"commands/{p.name}", skills, expect=p.stem)
        problems += probs
        if c:
            c.path, c.file_version = p, c.version
            out[c.name] = c
    if problems:
        raise CommandError(problems)
    return out


def compose(c: Command, fields: dict, version: int, approved_by: str = "") -> str:
    """The file text for `c` with `fields` changed (description, usage, skills, context, body)."""
    parsed = _frontmatter(c.text) or ({}, c.body)
    front, body = dict(parsed[0]), fields.get("body", parsed[1])
    meta = dict(front.get("metadata") or {})
    pm = dict(meta.get("projectmodel") or {})
    if "description" in fields:
        front["description"] = " ".join(str(fields["description"]).split())
    if "usage" in fields:
        front["usage"] = str(fields["usage"]).strip()
    front["version"] = version
    if "skills" in fields:
        pm["skills"] = list(fields["skills"])
    if "context" in fields:
        pm["context"] = list(fields["context"])
    pm["method"] = "human"
    pm["approved_by"] = approved_by
    meta["projectmodel"] = pm
    front["metadata"] = meta
    order = ["name", "description", "usage", "version", "metadata"]
    front = {k: front[k] for k in order if k in front} | {k: v for k, v in front.items() if k not in order}
    return "---\n" + yaml.safe_dump(front, sort_keys=False, allow_unicode=True, width=120) + "---\n" + \
        str(body).strip() + "\n"


# edits: propose, approve, reject, revert (the database keeps them) ------------------------------------------------

SCHEMA = """
CREATE TABLE IF NOT EXISTS command_versions (
    id           TEXT PRIMARY KEY,
    command      TEXT NOT NULL,
    version      INTEGER NOT NULL,
    based_on     INTEGER NOT NULL,
    file_version INTEGER NOT NULL,
    text         TEXT NOT NULL,
    changed      TEXT NOT NULL DEFAULT '[]',
    why          TEXT NOT NULL DEFAULT '',
    status       TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'approved', 'rejected', 'reverted')),
    proposed_by  TEXT NOT NULL DEFAULT '',
    created_at   TEXT NOT NULL,
    decided_by   TEXT,
    decided_at   TEXT,
    reason       TEXT
);
CREATE INDEX IF NOT EXISTS command_versions_command ON command_versions (command, status);
CREATE TABLE IF NOT EXISTS command_runs (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    command   TEXT NOT NULL,
    version   INTEGER NOT NULL,
    project   TEXT NOT NULL DEFAULT '',
    person    TEXT NOT NULL DEFAULT '',
    args      TEXT NOT NULL DEFAULT '',
    target    TEXT NOT NULL DEFAULT '',
    via       TEXT NOT NULL DEFAULT 'text',
    chat_id   TEXT NOT NULL DEFAULT '',
    outcome   TEXT NOT NULL,
    llm_calls TEXT NOT NULL DEFAULT '[]',
    cost_usd  REAL NOT NULL DEFAULT 0,
    seconds   REAL NOT NULL DEFAULT 0,
    at        TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS command_runs_command ON command_runs (command, at);
"""


def ensure_schema(store) -> None:
    store.conn.executescript(SCHEMA)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _row(r) -> dict:
    d = dict(r)
    d["changed"] = json.loads(d.get("changed") or "[]")
    return d


def effective(store=None, root: Path | None = None, skills: set[str] | None = None) -> dict[str, Command]:
    """The commands as they run now: each file, or the newest approved edit made on the file's current version."""
    files = load_commands(root, skills)
    if store is None:
        return files
    ensure_schema(store)
    out = dict(files)
    for r in store.conn.execute("SELECT * FROM command_versions WHERE status = 'approved' ORDER BY version DESC, "
                                "decided_at DESC"):
        name = r["command"]
        f = files.get(name)
        if f is None or out[name].source == "edit" or r["file_version"] != f.file_version:
            continue
        c, _ = parse_text(r["text"], f"edit {r['id']}", None, expect=name)
        if c is None:  # an edit that no longer reads (a skill it links was removed): the file runs
            continue
        c.path, c.source, c.edit_id, c.file_version = f.path, "edit", r["id"], f.file_version
        if skills is not None and any(s not in skills for s in c.skills):
            continue
        out[name] = c
    return out


def get_command(name: str, store=None, root: Path | None = None, skills: set[str] | None = None) -> Command:
    if name == "help":
        return HELP
    cmds = effective(store, root, skills)
    if name not in cmds:
        raise KeyError(f"no command /{name}")
    return cmds[name]


def propose_edit(store, name: str, fields: dict, by: str, why: str, *, root: Path | None = None,
                 skills: set[str] | None = None) -> dict:
    """A person proposes new text for a command (fields from EDITABLE). Checked now, kept pending until a person
    approves it. Returns the pending row."""
    if not by.strip():
        raise ValueError("an edit needs the name of the person proposing it")
    if not why.strip():
        raise ValueError("say in a few words why the command should change")
    bad = sorted(set(fields) - set(EDITABLE))
    if bad:
        raise ValueError(f"these cannot be edited here: {', '.join(bad)} (only {', '.join(EDITABLE)})")
    cur = get_command(name, store, root, skills)
    if cur.builtin or cur.locked:
        raise ValueError(f"/{name} is {'built in' if cur.builtin else 'locked'} and cannot be edited")
    changed = [k for k in EDITABLE if k in fields and _field(cur, k) != _norm_field(k, fields[k])]
    if not changed:
        raise ValueError("nothing changed")
    text = compose(cur, {k: fields[k] for k in changed}, cur.version + 1)
    c, problems = parse_text(text, f"/{name}", skills, expect=name)
    if c is None:
        raise CommandError(problems)
    ensure_schema(store)
    cid = "cv-" + uuid.uuid4().hex[:10]
    with store.conn:
        store.conn.execute(
            "INSERT INTO command_versions (id, command, version, based_on, file_version, text, changed, why, status,"
            " proposed_by, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'pending', ?, ?)",
            (cid, name, cur.version + 1, cur.version, cur.file_version, text, json.dumps(changed), why.strip(),
             by, _now()))
    _journal(store, by, "propose", name, f"Proposed an edit to /{name}: {why.strip()[:160]}", {"edit": cid,
             "changed": changed})
    return edit(store, cid)


def _field(c: Command, k: str):
    return {"description": c.description, "usage": c.usage, "skills": c.skills, "context": c.context,
            "body": c.body}[k]


def _norm_field(k: str, v):
    if k == "description":
        return " ".join(str(v).split())
    if k in ("skills", "context"):
        return [str(x) for x in v]
    return str(v).strip()


def edit(store, cid: str) -> dict | None:
    ensure_schema(store)
    r = store.conn.execute("SELECT * FROM command_versions WHERE id = ?", (cid,)).fetchone()
    return _row(r) if r else None


def decide(store, cid: str, decision: str, by: str, reason: str = "", *, root: Path | None = None,
           skills: set[str] | None = None) -> dict:
    """approve | reject a pending edit. Approving one made on an older version is refused: edit the current one."""
    if not by.strip():
        raise ValueError("a decision needs the approver's name")
    if decision not in ("approve", "reject"):
        raise ValueError("decide with approve or reject")
    e = edit(store, cid)
    if e is None:
        raise KeyError(f"no edit {cid}")
    if e["status"] != "pending":
        raise ValueError(f"edit {cid} is already {e['status']}")
    if decision == "approve":
        cur = get_command(e["command"], store, root, skills)
        if cur.version != e["based_on"] or cur.file_version != e["file_version"]:
            raise ValueError(f"/{e['command']} changed since this edit was proposed (it was made on v{e['based_on']}, "
                             f"the command is now v{cur.version}): propose it again on the current text")
        c, problems = parse_text(e["text"], f"/{e['command']}", skills, expect=e["command"])
        if c is None:
            raise CommandError(problems)
        text = compose(c, {}, e["version"], approved_by=by)
        with store.conn:
            store.conn.execute("UPDATE command_versions SET status = 'approved', decided_by = ?, decided_at = ?,"
                               " reason = ?, text = ? WHERE id = ?", (by, _now(), reason, text, cid))
    else:
        with store.conn:
            store.conn.execute("UPDATE command_versions SET status = 'rejected', decided_by = ?, decided_at = ?,"
                               " reason = ? WHERE id = ?", (by, _now(), reason, cid))
    _journal(store, by, "approved" if decision == "approve" else "rejected", e["command"],
             f"{'Approved' if decision == 'approve' else 'Rejected'} the edit to /{e['command']} (v{e['version']})",
             {"edit": cid, "reason": reason})
    return edit(store, cid)


def revert(store, name: str, by: str, *, root: Path | None = None, skills: set[str] | None = None) -> Command:
    """Put the previous text back: the approved edit now in use is marked reverted. Returns the command now in use.
    No approval: it goes back to text a person approved before (or to the file in git)."""
    if not by.strip():
        raise ValueError("a revert needs the person's name")
    cur = get_command(name, store, root, skills)
    if cur.source != "edit" or not cur.edit_id:
        raise ValueError(f"/{name} runs the file in git (v{cur.version}): there is no edit to revert")
    with store.conn:
        store.conn.execute("UPDATE command_versions SET status = 'reverted', reason = ? WHERE id = ?",
                           (f"reverted by {by} on {_now()}", cur.edit_id))
    now = get_command(name, store, root, skills)
    _journal(store, by, "reverted", name, f"Reverted /{name} from v{cur.version} to v{now.version}",
             {"edit": cur.edit_id})
    return now


def history(store, name: str, root: Path | None = None, skills: set[str] | None = None) -> list[dict]:
    """Every version of a command, newest first: edits (pending, approved, rejected, reverted) and the file."""
    ensure_schema(store)
    cur = get_command(name, store, root, skills)
    rows = [_row(r) for r in store.conn.execute(
        "SELECT * FROM command_versions WHERE command = ? ORDER BY created_at DESC, version DESC", (name,))]
    for r in rows:
        r["in_use"] = r["id"] == cur.edit_id
        r["stale"] = r["status"] == "pending" and (r["based_on"] != cur.version or
                                                   r["file_version"] != cur.file_version)
        r["superseded"] = r["status"] == "approved" and r["file_version"] != cur.file_version
    files = load_commands(root, None)
    f = files.get(name)
    if f:
        rows.append({"id": "file", "command": name, "version": f.file_version, "status": "file", "text": f.text,
                     "why": "The file in git (knowledge/commands/" + f"{name}.md)", "proposed_by": f.approved_by,
                     "in_use": cur.source == "file", "created_at": None, "changed": []})
    return rows


def _journal(store, person: str, action: str, name: str, summary: str, detail: dict) -> None:
    from .. import journal
    try:
        journal.record(store, "memory", person, summary, {"item": f"command:{name}", "command": name, **detail},
                       action=action)
    except Exception:  # noqa: BLE001 - the journal is a record of work, never a reason for an edit to fail
        pass


def record_run(store, c: Command, *, project: str, person: str, args: str, target: str, via: str, chat_id: str,
               outcome: str, calls: list[int] | None = None, cost: float = 0.0, seconds: float = 0.0) -> None:
    ensure_schema(store)
    with store.conn:
        store.conn.execute(
            "INSERT INTO command_runs (command, version, project, person, args, target, via, chat_id, outcome,"
            " llm_calls, cost_usd, seconds, at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (c.name, c.version, project or "", person or "", args or "", target[:300], via, chat_id or "", outcome,
             json.dumps(calls or []), round(cost, 6), round(seconds, 2), _now()))


def usage(store) -> dict[str, dict]:
    """Per command: runs, the last run, runs per outcome."""
    ensure_schema(store)
    out: dict[str, dict] = {}
    for r in store.conn.execute("SELECT command, outcome, COUNT(*) AS n, MAX(at) AS last, SUM(cost_usd) AS cost "
                                "FROM command_runs GROUP BY command, outcome"):
        u = out.setdefault(r["command"], {"runs": 0, "last": None, "outcomes": {}, "cost_usd": 0.0})
        u["runs"] += r["n"]
        u["outcomes"][r["outcome"]] = r["n"]
        u["cost_usd"] = round(u["cost_usd"] + (r["cost"] or 0), 5)
        u["last"] = max(filter(None, [u["last"], r["last"]]), default=None)
    return out


def runs(store, name: str, limit: int = 20) -> list[dict]:
    ensure_schema(store)
    return [dict(r) for r in store.conn.execute(
        "SELECT * FROM command_runs WHERE command = ? ORDER BY at DESC, id DESC LIMIT ?", (name, limit))]


# parsing what was typed ------------------------------------------------------------------------------------------

def parse(line: str) -> tuple[str, str] | None:
    """"/check AHU-2" -> ("check", "AHU-2"); "/Troubleshoot  too cold" -> ("troubleshoot", "too cold");
    "/" -> ("", ""); not a command -> None."""
    s = (line or "").strip()
    if not s.startswith("/") or s.startswith("//"):
        return None
    m = re.match(r"^/([A-Za-z][\w-]*)?\s*(.*)$", s, re.S)
    if not m:
        return None
    return (m.group(1) or "").lower(), " ".join(m.group(2).split())


def closest(name: str, names: list[str]) -> str | None:
    import difflib
    hit = difflib.get_close_matches(name, names, n=1, cutoff=0.5)
    return hit[0] if hit else next((n for n in names if n.startswith(name[:2])), None) if name else None


# the target: what a command runs on ---------------------------------------------------------------------------------

@dataclass
class Target:
    kind: str                                   # nodes | building | ask
    nodes: list[dict] = field(default_factory=list)   # {id, name, kind, class}
    via: str = ""                               # argument | focus | selection | building
    words: str = ""                             # what is left of the argument once the item is taken (a symptom)
    ask: str = ""                               # the question, when kind is ask
    choices: list[dict] = field(default_factory=list)  # {label, args}
    note: str = ""
    rooms: list[dict] = field(default_factory=list)    # rooms named, with the units serving each

    @property
    def label(self) -> str:
        if self.kind == "building":
            return "the whole building"
        names = [n["name"] for n in self.nodes]
        return ", ".join(names[:3]) + (f" and {len(names) - 3} more" if len(names) > 3 else "")

    def to_dict(self) -> dict:
        return {"kind": self.kind, "label": self.label if self.kind != "ask" else "", "via": self.via,
                "nodes": self.nodes[:MAX_TARGETS], "words": self.words, "note": self.note, "rooms": self.rooms}


def _node(tools, node_id: str) -> dict | None:
    n = tools.tree.by_id.get(node_id)
    if n is not None and n.kind in ("equipment", "point"):
        return {"id": n.id, "name": n.label, "kind": n.kind, "class": n.cls}
    return None


def _by_name(tools, name: str) -> str | None:
    """The equipment or point whose label is `name`, ignoring case and punctuation ("FVAV-02" is FVAV02)."""
    want = re.sub(r"[^a-z0-9]", "", name.lower())
    for n in tools.tree.by_id.values():
        if n.kind in ("equipment", "point") and re.sub(r"[^a-z0-9]", "", (n.label or "").lower()) == want:
            return n.id
    return None


def _room(tools, node_id: str) -> dict | None:
    r = tools.rows.get(node_id)
    # a room or space only: a floor, the building or the site is not one target (the whole building is said in words)
    if r is None or r["kind"] != "location" or r["class"] in ("Floor", "Building", "Site", "Storey"):
        return None
    serving = sorted({e["src"] for e in tools.live_edges if e["dst"] == node_id and e["rel"] in ("serves", "feeds")
                      and e["src"] in tools.tree.by_id})
    return {"id": node_id, "name": r["label"], "class": r["class"],
            "served_by": [x for s in serving if (x := _node(tools, s))]}


def _from_refs(tools, refs: list) -> tuple[list[dict], list[dict]]:
    """Screen refs -> (graph nodes, rooms). An edge row "a|rel|b" (Review) counts as its two ends."""
    nodes, rooms, seen = [], [], set()
    for ref in refs:
        rid = getattr(ref, "id", None) or (ref.get("id") if isinstance(ref, dict) else None)
        if not rid:
            continue
        ids = rid.split("|")[::2] if rid.count("|") == 2 else [rid]
        for i in ids:
            if i.startswith("name:"):  # a unit named by its tag (Sequences of a building read from documents)
                i = _by_name(tools, i[5:]) or i
            if i in seen:
                continue
            seen.add(i)
            if n := _node(tools, i):
                nodes.append(n)
            elif r := _room(tools, i):
                rooms.append(r)
    return nodes, rooms


def main_units(tools, n: int = 3) -> list[dict]:
    """The units a person most likely means when nothing is selected: plants and air handlers first."""
    km = tools.km
    from ..tree import UNPLACED
    roots = [r for r in tools.tree.roots if r.kind == "equipment" and r.id != UNPLACED]

    def rank(r):
        cls = r.cls or ""
        is_ = lambda want: cls in km.classes and want in km.classes and km.is_a(cls, want)  # noqa: E731
        order = 0 if is_("Water_System") or cls.endswith("_System") else 1 if is_("AHU") else 2 if r.children else 3
        return order, -len(r.children), r.label
    return [{"id": r.id, "name": r.label, "kind": r.kind, "class": r.cls} for r in sorted(roots, key=rank)[:n]]


def _strip(text: str, part: str) -> str:
    out = re.sub(re.escape(part), " ", text, count=1, flags=re.I) if part else text
    out = " ".join(out.split())
    while (m := FILLER.match(out)) and m.group(0):
        out = out[m.end():]
    return re.sub(r"(?i)\s+\b(on|for|of|in|at)$", "", out).strip(" ,.;")


def _find_item(tools, km, text: str, symptom_ok: bool) -> tuple[list[dict], list[dict], str, list[dict]]:
    """An item named in `text`: (nodes, rooms, the words that named it, candidates when several match)."""
    from ..proposals import ProposalError, many, resolve

    tries: list[str] = []
    if symptom_ok:
        rest = " ".join(SYMPTOM.sub(" ", text).split())
        tries += [t for t in [rest] if t]
    else:
        tries.append(text)
    tries += [m.group(0) for m in TAGLIKE.finditer(text)]
    seen: set[str] = set()
    best_candidates: list[dict] = []
    for t in tries:
        t = t.strip(" ,.;")
        if not t or t.lower() in seen:
            continue
        seen.add(t.lower())
        # a room: "room 335", "zone 2-14", or a bare room number "335"
        m = re.search(r"(?i)\b(?:room|space|zone|office|lab)\s+([\w-]+)", t)
        key = m.group(1) if m else (t if re.fullmatch(r"\d{2,4}[a-z]?", t) else "")
        if key:
            hits = [r for r in tools.rows.values() if r["kind"] == "location"
                    and re.search(rf"(?i)(^|\W){re.escape(key)}(\W|$)", r["label"] or "")]
            if len(hits) == 1:
                return [], [_room(tools, hits[0]["id"])], t, []
        for kind in ("equipment", "point"):
            try:
                found = resolve(tools, km, t, kind, many=many(t))
            except ProposalError as e:
                if e.candidates and not best_candidates:
                    best_candidates = [{"id": c["id"], "name": c.get("name") or c.get("label") or c["id"],
                                        "kind": c.get("kind", kind), "class": c.get("class")}
                                       for c in e.candidates]
                continue
            if found:
                return [{"id": f["id"], "name": f["name"], "kind": f["kind"], "class": f.get("class")}
                        for f in found], [], t, []
    return [], [], "", best_candidates


def resolve_target(c: Command, args: str, screen, tools, km=None) -> Target:
    """What the command runs on. See the module docstring and SELECTION."""
    km = km if km is not None else getattr(tools, "km", None)
    args = (args or "").strip()
    symptom_ok = c.gather == "chain"
    words = args
    if args:
        if BUILDING_WORDS.search(args) and "building" in c.context:
            rest = " ".join(BUILDING_WORDS.sub(" ", args).split())
            return Target("building", via="argument", words=_strip(rest, ""))
        nodes, rooms, named, cands = _find_item(tools, km, args, symptom_ok)
        if nodes or rooms:
            t = Target("nodes", nodes=nodes, rooms=rooms, via="argument", words=_strip(args, named) if symptom_ok
                       else "")
            return _expand_rooms(t)
        if cands:
            return Target("ask", via="argument", words=args,
                          ask=f"“{args}” matches several items here. Which one?",
                          choices=[{"label": x["name"], "args": x["name"]} for x in cands[:6]])
        if not symptom_ok:
            return Target("ask", via="argument", words=args,
                          ask=f"I could not find “{args}” in this building. Which item did you mean?",
                          choices=_choices(c, tools, ""))
        # a symptom only ("too cold"): the selection says where
    focus = getattr(screen, "focus", None)
    sel = list(getattr(screen, "selection", None) or [])
    for refs, via in (([focus] if focus else [], "focus"), (sel, "selection")):
        nodes, rooms = _from_refs(tools, refs)
        if nodes or rooms:
            note = f"{len(nodes)} items are selected; this runs on the first {MAX_TARGETS}." \
                if len(nodes) > MAX_TARGETS else ""
            return _expand_rooms(Target("nodes", nodes=nodes[:MAX_TARGETS], rooms=rooms, via=via,
                                        words=words if symptom_ok else "", note=note))
    what = {"chain": "Which zone or unit should I troubleshoot", "check": "Which item should I check",
            "describe": "Which item should I explain", "review": "Which item's review should I show"}.get(c.gather,
                                                                                                       "Which item")
    page = getattr(screen, "page", "") or "*"
    return Target("ask", via="none", words=words if symptom_ok else "",
                  ask=f"{what}? Nothing is selected on this page. Select one, type it after the command "
                      f"(/{c.name} AHU-2), or pick:", choices=_choices(c, tools, words if symptom_ok else ""),
                  note=SELECTION.get(page, SELECTION["*"]))


def _expand_rooms(t: Target) -> Target:
    """A room is served by units: they are what the command walks from."""
    for r in t.rooms:
        for u in r.get("served_by") or []:
            if u["id"] not in {n["id"] for n in t.nodes}:
                t.nodes.append(u)
    if t.rooms and not t.nodes:
        t.note = "No unit in the graph serves " + ", ".join(r["name"] for r in t.rooms) + "."
    return t


def _choices(c: Command, tools, words: str) -> list[dict]:
    tail = f" {words}" if words else ""
    out = [{"label": "The whole building", "args": f"building{tail}"}] if "building" in c.context else []
    return out + [{"label": u["name"], "args": f"{u['name']}{tail}"} for u in main_units(tools)]


# gathering facts by rules ------------------------------------------------------------------------------------------

def _unconfirmed(n) -> bool:
    return (n.prov or {}).get("status") == "proposed"


def scope_ids(tools, ids: list[str]) -> set[str]:
    """The ids a review of these items covers: each unit, its parts and their points; a point alone."""
    out: set[str] = set()
    for i in ids:
        n = tools.tree.by_id.get(i)
        if n is None:
            out.add(i)
            continue
        for x in (n.walk() if n.kind == "equipment" else [n]):
            out.add(x.id)
            out.update(p.id for p in x.points)
    return out


def review_items(store, project: str, tools, ids: list[str] | None) -> list[dict]:
    """The review queue (conflicts first, then least sure), limited to the items about `ids` (None: all)."""
    from .. import review as rv
    items = rv.queue(store, project)
    if ids is None:
        return items
    keep = scope_ids(tools, ids)
    return [i for i in items if (i["id"] in keep if i["target"] == "node" else (i["src"] in keep or i["dst"] in keep))]


def review_link(project: str, ids: list[str] | None) -> str:
    from urllib.parse import quote
    base = f"/p/{project}/review"
    return base if not ids else base + "?" + "&".join(f"for={quote(i, safe='')}" for i in ids[:MAX_TARGETS])


def _describe(tools, nid: str) -> dict:
    d = tools.describe(nid)
    n = tools.tree.by_id[nid]
    keep = {k: d.get(k) for k in ("id", "kind", "name", "class", "trust", "confidence", "source", "stated_by",
                                  "template", "part_of", "role", "io", "units", "description",
                                  "other_candidate_classes", "data", "missing_required_points") if d.get(k)}
    keep["status"] = (n.prov or {}).get("status")
    if n.kind == "equipment":
        pts = d.get("points") or []
        by_trust: dict[str, int] = {}
        for p in pts:
            by_trust[p.get("trust") or "?"] = by_trust.get(p.get("trust") or "?", 0) + 1
        unsure = sorted([p for p in pts if (tools.tree.by_id.get(p["id"]) and _unconfirmed(tools.tree.by_id[p["id"]]))],
                        key=lambda p: (p.get("confidence") or 0))
        keep["points"] = {"total": len(pts), "by_trust": by_trust, "unconfirmed": len(unsure),
                          "least_sure": [{k: p.get(k) for k in ("id", "name", "class", "role", "confidence", "trust")}
                                         for p in unsure[:12]],
                          "examples": [{k: p.get(k) for k in ("id", "name", "class", "role")} for p in pts[:12]]}
        keep["fed_by"] = d.get("fed_by", [])[:8]
        keep["feeds"] = {"total": len(d.get("feeds", [])), "first": d.get("feeds", [])[:8]}
        keep["parts"] = [{"id": p["id"], "name": p["name"], "class": p["class"]} for p in d.get("parts", [])[:12]]
    else:
        keep["equipment"] = d.get("equipment")
        keep["behaviour"] = (d.get("behaviour") or [])[:6]
    b = tools.behaviour(nid)
    keep["sequence_facts"] = len(b["facts"])
    return keep


def _medium(words: str) -> str:
    w = words.lower()
    if re.search(r"\b(cold|chilly|freezing|heat(ing)?|not warm)\b", w):
        return "hot_water"
    if re.search(r"\b(warm|hot|humid|damp|cool(ing)?|not cold)\b", w):
        return "chilled_water"
    if re.search(r"\b(stuffy|draft|draught|noisy|loud|airflow|no air|low air|pressure|smell|odou?r)\b", w):
        return "air"
    return ""


def gather(c: Command, t: Target, store, project: str, tools, emit: Callable[[str, str, str], None]) -> dict:
    """The facts a command's answer rests on, collected by rules. `emit(name, text, summary)` reports each step."""
    fn = {"describe": _g_describe, "chain": _g_chain, "check": _g_check, "review": _g_review}[c.gather]
    return fn(t, store, project, tools, emit)


def _g_describe(t: Target, store, project, tools, emit) -> dict:
    if t.kind == "building":
        emit("explain_rules", "Reading the building's graph", "")
        return _building_summary(store, project, tools)
    out = []
    for n in t.nodes[:5]:
        out.append(_describe(tools, n["id"]))
        emit("explain_rules", f"Read {n['name']}", out[-1].get("class") or "")
    waiting = review_items(store, project, tools, [n["id"] for n in t.nodes])
    return {"items": out, "more": max(0, len(t.nodes) - 5), "rooms": t.rooms,
            "waiting_for_review": {"total": len(waiting), "conflicts": sum(1 for i in waiting if i["conflict"]),
                                   "first": [_waiting(i) for i in waiting[:6]],
                                   "link": review_link(project, [n["id"] for n in t.nodes])}}


def _waiting(i: dict) -> dict:
    """One review row, short: what it is, what is proposed, how sure, and what a disagreeing source says."""
    out = {"cite": i["id"] if i["target"] == "node" else f"rel:{i['id']}", "label": i["label"], "kind": i["kind"],
           "proposed": i.get("class") or i.get("rel"), "confidence": i.get("confidence"), "method": i.get("method"),
           "source": i.get("source_ref") or i.get("source_file")}
    if i["conflict"]:
        out["sources_disagree"] = [{k: c.get(k) for k in ("source", "class", "dst", "source_ref") if c.get(k)}
                                   for c in i["conflict"][:3]]
    return out


def _building_summary(store, project, tools) -> dict:
    from ..tree import UNPLACED
    counts: dict[str, dict] = {}
    methods: dict[str, int] = {}
    files: dict[str, int] = {}
    for r in tools.rows.values():
        k = counts.setdefault(r["kind"], {})
        k[r["status"]] = k.get(r["status"], 0) + 1
        methods[r["method"]] = methods.get(r["method"], 0) + 1
        f = (r["source_file"] or "").split("/")[-1] or "(none)"
        files[f] = files.get(f, 0) + 1
    systems = []
    for r in tools.tree.roots:
        if r.kind != "equipment" or r.id == UNPLACED:
            continue
        systems.append({"id": r.id, "name": r.label, "class": r.cls, "parts": len(r.children),
                        "points": sum(len(x.points) for x in r.walk()),
                        "feeds": sum(1 for s, _, _, _ in tools.feeds if s == r.id)})
    waiting = review_items(store, project, tools, None)
    return {"building": True, "nodes": counts, "methods": methods,
            "sources": dict(sorted(files.items(), key=lambda x: -x[1])[:12]),
            "systems": systems[:25], "more_systems": max(0, len(systems) - 25),
            "feeds_links": len(tools.feeds),
            "waiting_for_review": {"total": len(waiting), "conflicts": sum(1 for i in waiting if i["conflict"]),
                                   "link": review_link(project, None)}}


def _g_chain(t: Target, store, project, tools, emit) -> dict:
    medium = _medium(t.words)
    facts: dict[str, Any] = {"symptom": t.words or "(not said)", "medium_hint": medium or "any", "rooms": t.rooms}
    if t.kind == "building":
        emit("troubleshoot_rules", "Reading the plants and air handlers", "")
        facts["building"] = _building_summary(store, project, tools)["systems"]
        return facts
    chains = []
    starts, seen = [], set()
    for n in t.nodes:
        node = tools.tree.by_id[n["id"]]
        eq = node if node.kind == "equipment" else tools._equipment_of(node)
        if eq is not None and eq.id not in seen:
            seen.add(eq.id)
            starts.append((eq, n if node.kind == "point" else None))
    for eq, point in starts[:3]:
        up = tools.upstream(eq.id)
        links = [{"step": 0, "id": eq.id, "name": eq.label, "class": eq.cls, "via": None}] + [
            {k: x.get(k) for k in ("steps", "id", "name", "class", "medium", "trust", "via", "cite")}
            for x in up["nodes"][:14]]
        for link in links:
            n = tools.tree.by_id[link["id"]]
            roles, missing = tools._slot_roles(n)
            chk = tools.run_check(n.id, ["template", "binding", "class", "conflicts"])
            link["trust"] = link.get("trust") or (tools._brief(n).get("trust"))
            link["missing_required_points"] = missing[:6]
            link["checks_failing"] = {k: v["fail"] for k, v in chk["summary"].items() if v.get("fail")}
            link["first_failures"] = [{"cite": r["cite"], "message": r["message"][:220]}
                                      for r in chk["results"] if r["status"] == "fail"][:3]
            link["sequence_facts"] = len(tools.behaviour(n.id)["facts"])
            link["points"] = len(tools._points(n))
        emit("troubleshoot_rules", f"Walked the chain from {eq.label}", f"{len(links)} links")
        chains.append({"from": {"id": eq.id, "name": eq.label, "class": eq.cls},
                       "point": point, "links": links, "upstream_total": up["total"]})
    facts["chains"] = chains
    if len(starts) > 3:
        facts["more_units"] = [u.label for u, _ in starts[3:12]]
    _operating(facts, starts, tools, emit)
    return facts


def _operating(facts: dict, starts: list, tools, emit) -> None:
    """Where the project has operating values (a simulated demo state, twin_state.py): the walk from each start with
    what the values say at each link, and the likely cause. Each finding gets a citation the answer can carry."""
    from ..twin_state import TwinState
    st = TwinState.for_tools(tools) if hasattr(tools, "tree") else None
    if st is None or not starts:
        return
    walks = []
    for eq, _point in starts[:3]:
        w = st.walk(eq.id)
        for link in w["links"]:
            for f in link["findings"]:
                f["cite"] = tools._issue(f"check:fault:{f['kind']}|{link['id']}", kind="check", status="fail",
                                         text=f["says"] + " (simulated values)", label=link["name"])
        if w["likely_cause"]:
            f = w["likely_cause"]["finding"]
            f.setdefault("cite", tools._issue(f"check:fault:{f['kind']}|{w['likely_cause']['id']}", kind="check",
                                              status="fail", text=f["says"] + " (simulated values)",
                                              label=w["likely_cause"]["name"]))
        w["links"] = [x for x in w["links"] if x["findings"] or x["id"] == eq.id]
        w["from"] = eq.label
        walks.append(w)
        cause = w["likely_cause"]
        emit("troubleshoot_values", f"Read the values from {eq.label}",
             f"likely cause: {cause['name']}" if cause else "nothing off")
    facts["operating"] = {"simulated": True, "state": st.title,
                          "note": "SIMULATED demo values, not a BMS reading: say so once.", "walks": walks}
    first = walks[0]
    if first["likely_cause"]:
        facts["trace"] = {"from": starts[0][0].id, "to": first["likely_cause"]["id"], "path": first["path"]}


def _g_check(t: Target, store, project, tools, emit) -> dict:
    severity = {"conflict": 0, "template": 1, "binding": 2, "class": 3, "shacl": 4}
    if t.kind == "building":
        from ..tree import UNPLACED
        units = [n for n in tools.tree.by_id.values() if n.kind == "equipment" and n.id != UNPLACED]
        emit("check_rules", f"Running the checks on {len(units)} units", "")
    else:
        units = []
        for n in t.nodes:
            node = tools.tree.by_id[n["id"]]
            units.append(node)
    # A project with no controllers or BMS objects at all (Alpha: a names-only export) cannot be bound yet: one line
    # says so, instead of a "not bound" finding on every point.
    has_bms = any(r["kind"] == "controller" for r in tools.rows.values())
    checks = None if has_bms else ["shacl", "template", "class", "conflicts"]
    totals: dict[str, int] = {}
    per_unit, findings = [], []
    for u in units:
        chk = tools.run_check(u.id, checks)
        fails = [r for r in chk["results"] if r["status"] == "fail"]
        for k, v in chk["summary"].items():
            totals[k] = totals.get(k, 0) + v.get("fail", 0)
        per_unit.append({"id": u.id, "name": u.label, "class": u.cls, "template": u.attrs.get("template"),
                         "points_checked": chk["points_checked"], "failing": len(fails) + chk.get("more", 0),
                         "passed": [r["message"][:160] for r in chk["results"] if r["status"] == "pass"][:5]})
        for r in fails:
            findings.append({"check": r["check"], "cite": r["cite"], "node": r["node"], "message": r["message"][:300],
                             "unit": u.label, **({"relation": r["relation"]} if r.get("relation") else {})})
    findings.sort(key=lambda f: (severity.get(f["check"].split(".")[0], 9), f["unit"], f["node"]["name"]))
    if t.kind != "building":
        emit("check_rules", "Ran the checks on " + t.label, f"{len(findings)} failing")
    seq = []
    if t.kind == "building":
        try:
            for s in tools.docs.sequences():
                for i in s.issues:
                    seq.append({"sequence": s.title, "cite": tools._issue(i["id"], kind="issue", text=i["text"],
                                                                          src=i.get("src")),
                                "kind": i["kind"], "text": i["text"][:260], "by": i["by"]})
        except Exception:  # noqa: BLE001 - a project without documents has no sequence issues to list
            pass
    else:
        for u in units[:8]:
            eq = u if u.kind == "equipment" else tools._equipment_of(u)
            if eq is None:
                continue
            try:
                rs = tools.read_sequence(eq.id)
            except Exception:  # noqa: BLE001
                continue
            for s in rs["sequences"]:
                if not s.get("applies_to_unit"):
                    continue
                entry = {"unit": eq.label, "sequence": s.get("title"), "cite": s.get("cite"),
                         "issues": [{k: i.get(k) for k in ("cite", "kind", "text", "by")} for i in s.get("issues", [])],
                         "missing_in_graph": s.get("missing_in_graph", [])[:12]}
                seq.append(entry)
            if not any(x.get("unit") == eq.label for x in seq):
                seq.append({"unit": eq.label, "sequence": None,
                            "note": rs.get("note") or "No sequence of operations names this unit."})
        emit("check_rules", "Compared with the sequences", f"{len(seq)} sequences")
    ids = None if t.kind == "building" else [n["id"] for n in t.nodes]
    waiting = review_items(store, project, tools, ids)
    low = [i for i in waiting if i["target"] == "node" and (i["confidence"] or 0) < LIKELY]
    out = {"totals_failing": totals, "units_checked": len(units),
           **({} if has_bms else {"binding": "Not checked: this project has no controllers or BMS objects yet (no "
                                             "BMS export or submittal was read), so no point can be bound."}),
           "findings": findings[:40], "more_findings": max(0, len(findings) - 40),
           "sequences": seq[:20],
           "low_confidence": {"total": len(low), "covers": "the whole building" if t.kind == "building" else
                              "each unit, its parts (an air handler's terminal units too) and their points",
                              "least_sure": [
               {k: i.get(k) for k in ("id", "label", "kind", "class", "confidence", "method", "source_file",
                                      "source_ref")} for i in low[:15]]},
           "review_link": review_link(project, ids)}
    if t.kind == "building":
        worst = sorted(per_unit, key=lambda u: -u["failing"])
        out["units_most_failing"] = [u for u in worst if u["failing"]][:15]
        out["units_passing"] = sum(1 for u in per_unit if not u["failing"])
    else:
        out["units"] = per_unit
    return out


def _g_review(t: Target, store, project, tools, emit) -> dict:
    from .. import proposals as pr
    ids = None if t.kind == "building" else [n["id"] for n in t.nodes]
    items = review_items(store, project, tools, ids)
    emit("review_rules", "Gathering what waits for review", f"{len(items)} items")
    keep = scope_ids(tools, ids) if ids else None
    props = [p for p in pr.listing(store, project)
             if keep is None or any(o.get(k) in keep for o in p.get("ops", []) for k in ("id", "src", "dst", "point"))]
    kinds: dict[str, int] = {}
    for i in items:
        kinds[i["kind"]] = kinds.get(i["kind"], 0) + 1
    for i in items[:15]:
        if i["target"] == "edge":  # names, not ids: "FVAV11 serves 335 Open Work Area"
            i["label"] = f"{tools._label(i['src'])} {i['rel']} {tools._label(i['dst'])}"
            for x in i["conflict"]:
                if x.get("dst"):
                    x["dst_label"] = tools._label(x["dst"])
    return {"total": len(items), "conflicts": sum(1 for i in items if i["conflict"]),
            "agreed": sum(1 for i in items if len(i["agree"]) > 1 and not i["conflict"]), "by_kind": kinds,
            "items": items[:15], "more": max(0, len(items) - 15), "link": review_link(project, ids),
            "edit_proposals": [{"id": p["id"], "summary": p["summary"], "confidence": p["confidence"]}
                               for p in props[:10]]}


# answers written by rules (no model) --------------------------------------------------------------------------------

def help_text(cmds: dict[str, Command], page: str = "") -> str:
    # a list, not a table: it reads in the narrow dock
    rows = ["- `/help` " + HELP.description]
    for c in sorted(cmds.values(), key=lambda c: c.name):
        if c.status != "active":
            continue
        rows.append(f"- `/{c.name}{(' ' + c.usage) if c.usage else ''}` {c.description}")
    here = SELECTION.get(page or "*", SELECTION["*"])
    return ("**Commands.** Type `/` to pick one; add an item or words after it, or leave it empty to use what is "
            "selected.\n\n" + "\n".join(rows) +
            f"\n\nOn this page, “the selection” is {here}. Type `building` after a command for the whole building. "
            "Commands read and explain: anything they would change waits in Review as a proposal.\n\n"
            "[Edit the commands](/memory?tab=commands) (Shared knowledge › Memory › Commands).")


def _cite(i: dict) -> str:
    return f"[[{i['id']}]]" if i.get("target") == "node" else f"[[rel:{i['id']}]]"


def review_text(f: dict, t: Target) -> str:
    where = t.label
    if not f["total"]:
        head = f"**Nothing on {where} waits for a person.** Every fact about it is confirmed or rejected."
    else:
        extra = [x for x in [f"{f['conflicts']} where sources disagree" if f["conflicts"] else "",
                             f"{f['agreed']} that two or more documents agree on" if f["agreed"] else ""] if x]
        head = (f"**{f['total']} {'item waits' if f['total'] == 1 else 'items wait'} for a person on {where}**"
                + (f" ({', '.join(extra)})" if extra else "") + ". Sources that disagree come first, then the least "
                "sure:")
    rows = []
    if f["items"]:
        # a list, not a table: the dock is narrow (a six-column table wrapped one letter per line)
        rows = [""]
        for i in f["items"]:
            what = i.get("class") or i.get("rel") or ""
            if i["conflict"]:
                what += " · or " + ", ".join(str(c.get("class") or c.get("dst_label") or c.get("dst") or "")
                                             for c in i["conflict"])
            src = i.get("source_ref") or (i.get("source_file") or "").split("/")[-1]
            rows.append(f"- **{i['label']}** · {i['kind']} · {what} · {round((i['confidence'] or 0) * 100)}% sure "
                        f"({i['method']}{', ' + src if src else ''}) {_cite(i)}")
        if f["more"]:
            rows.append(f"\n…and {f['more']} more.")
    props = ""
    if f["edit_proposals"]:
        props = ("\n\n**Edit proposals waiting** (top of Review): " +
                 "; ".join(f"{p['summary']} ({round(p['confidence'] * 100)}%)" for p in f["edit_proposals"]) + ".")
    link = f"\n\n[Open the review for {where}]({f['link']})" if f["total"] or f["edit_proposals"] else ""
    return head + "\n".join(rows) + props + link + (f"\n\n{t.note}" if t.note else "")


def facts_text(c: Command, f: dict, t: Target, why: str) -> str:
    """When the model is off: the facts the rules found, readable."""
    lines = [f"**{why}** Here is what the rules found for /{c.name} on {t.label}."]
    if c.gather == "check":
        tot = ", ".join(f"{k} {v}" for k, v in f["totals_failing"].items() if v) or "none"
        lines.append(f"\nChecked {f['units_checked']} units. Failing checks: {tot}.")
        if f.get("binding"):
            lines.append(f"Binding: {f['binding']}")
        for x in f["findings"][:15]:
            lines.append(f"- {x['check']}: {x['message']} [[{x['cite']}]]")
        if f["low_confidence"]["total"]:
            lines.append(f"\n{f['low_confidence']['total']} proposed items are below {round(LIKELY * 100)}% sure. "
                         f"[Open the review]({f['review_link']})")
    elif c.gather == "chain":
        for ch in f.get("chains", []):
            lines.append(f"\nFrom **{ch['from']['name']}** [[{ch['from']['id']}]]:")
            for link in ch["links"]:
                bad = ", ".join(f"{k} {v}" for k, v in link["checks_failing"].items()) or "checks pass"
                lines.append(f"- {link['name']} ({link.get('class') or '?'}) [[{link['id']}]]: {bad}"
                             + (f"; missing {', '.join(link['missing_required_points'])}"
                                if link["missing_required_points"] else ""))
        for s in f.get("building", [])[:12]:
            lines.append(f"- {s['name']} ({s['class']}) [[{s['id']}]]: {s['points']} points, feeds {s['feeds']}")
    elif c.gather == "describe":
        if f.get("building"):
            lines.append("\n" + ", ".join(f"{k}: {sum(v.values())}" for k, v in f["nodes"].items()))
            for s in f["systems"][:12]:
                lines.append(f"- {s['name']} ({s['class']}) [[{s['id']}]]: {s['parts']} parts, {s['points']} points")
        for it in f.get("items", []):
            src = it.get("source") or {}
            lines.append(f"\n- **{it['name']}** [[{it['id']}]]: {it.get('class')}, {it.get('trust')}, read by "
                         f"{src.get('method')} from {(src.get('source_file') or '').split('/')[-1]}")
            if isinstance(it.get("points"), dict):
                p = it["points"]
                lines.append(f"  {p['total']} points, {p['unconfirmed']} not yet confirmed")
        w = f.get("waiting_for_review") or {}
        if w.get("total"):
            lines.append(f"\n{w['total']} items wait for review. [Open the review]({w['link']})")
    return "\n".join(lines)


# the run ---------------------------------------------------------------------------------------------------------

@dataclass
class CommandContext:
    store: Any
    project: str | None
    tools: Any                      # GraphTools, or None without a project
    agent: Any = None               # chat.Agent for answer: agent (the API makes it); None: rules only
    screen: Any = None              # context.ScreenState
    packet: dict = field(default_factory=dict)
    person: str = ""
    via: str = "text"
    chat_id: str = ""
    root: Path | None = None        # knowledge/commands (tests use a copy)
    skills: Any = None              # memory.Knowledge, for linked skills' text


@dataclass
class CommandResult:
    command: str
    version: int = 0
    text: str = ""
    target: dict = field(default_factory=dict)
    choices: list[dict] = field(default_factory=list)
    outcome: str = "answered"       # answered | rules | asked | unknown | error
    link: str | None = None
    facts: dict | None = None
    model: str | None = None
    cost_usd: float = 0.0
    seconds: float = 0.0
    calls: list[int] = field(default_factory=list)
    steps: list[dict] = field(default_factory=list)
    cited: list[str] = field(default_factory=list)
    bad_cites: list[str] = field(default_factory=list)
    error: str | None = None
    note: str | None = None

    def to_dict(self) -> dict:
        return {k: v for k, v in self.__dict__.items() if k != "facts"}


def question(c: Command, t: Target, facts: dict, args: str, kb=None) -> str:
    """What the agent is asked for an `answer: agent` command: the command's text, its linked skills, the target and
    the facts (ids in <command_facts> may be cited like tool results, see chat.tool_text)."""
    parts = [f"/{c.name}{(' ' + args) if args else ''}",
             f"Run the command /{c.name} (v{c.version}) on {t.label}, following its instructions. Do not run other "
             "commands. You may call the graph tools for more facts. You cannot confirm or save anything: a change "
             "you would make (a class, a link, a point) is a proposal with the propose tools, for a person to "
             "confirm in Review.",
             f'<command name="{c.name}" version="{c.version}">\n{c.body}\n</command>']
    link = facts.get("link") or facts.get("review_link") or (facts.get("waiting_for_review") or {}).get("link")
    if link:
        parts.insert(2, f"Give the review link as a Markdown link, exactly: [Open the review for {t.label}]({link})")
    for s in c.skills:
        try:
            body = kb.skill_view(s) if kb is not None else ""
        except KeyError:
            body = ""
        if body:
            parts.append(f'<skill name="{s}">\n{body}\n</skill>')
    parts.append("<target>\n" + json.dumps(t.to_dict(), ensure_ascii=False) + "\n</target>")
    text = json.dumps(facts, ensure_ascii=False, default=str)
    if len(text) > FACT_CHARS:
        text = text[:FACT_CHARS] + ' ... (cut: ask the tools for the rest)"'
    parts.append("<command_facts>\n" + text + "\n</command_facts>")
    return "\n\n".join(parts)


def run_command(name: str, args: str, ctx: CommandContext, emit: Callable[..., None] = lambda *a, **k: None,
                history: list[dict] | None = None, model: str | None = None, effort: str | None = None
                ) -> CommandResult:
    """The one entry point (chat, API, voice). `emit(type, data)` gets the same events as the agent's stream: step,
    step_done, text, model, reset, ui, proposal, plus `command` ({name, version, target, choices}) first."""
    t0 = time.perf_counter()
    from .chat import Event

    def say(ev_type: str, data) -> None:
        emit(Event(ev_type, data))

    skills = set(ctx.skills.skills) if ctx.skills is not None else None
    name = (name or "").lower().lstrip("/")
    try:
        cmds = effective(ctx.store, ctx.root, skills)
    except CommandError as e:
        return CommandResult(name, outcome="error", error="The command files do not load: " + "; ".join(e.problems))
    page = getattr(ctx.screen, "page", "") or ""
    if name in ("", "help"):
        res = CommandResult("help", outcome="rules", text=help_text(cmds, page))
        say("command", {"name": "help", "version": 0, "target": {}, "choices": []})
        say("text", res.text)
        record_run(ctx.store, HELP, project=ctx.project or "", person=ctx.person, args=args, target="",
                   via=ctx.via, chat_id=ctx.chat_id, outcome="rules", seconds=time.perf_counter() - t0)
        return res
    c = cmds.get(name)
    if c is None or c.status != "active":
        near = closest(name, sorted(cmds))
        res = CommandResult(name, outcome="unknown", text=f"There is no command /{name}."
                            + (f" Did you mean `/{near}`?" if near else "") + " Type `/help` for the list.",
                            choices=[{"label": f"/{near}", "args": "", "command": near}] if near else [])
        say("command", {"name": name, "version": 0, "target": {}, "choices": res.choices})
        say("text", res.text)
        return res
    if not ctx.project or ctx.tools is None:
        res = CommandResult(name, c.version, outcome="asked", text=f"/{name} runs on a building's graph. Open a "
                            "project first (Projects), then select an item or type its name after the command.")
        say("command", {"name": name, "version": c.version, "target": {}, "choices": []})
        say("text", res.text)
        record_run(ctx.store, c, project="", person=ctx.person, args=args, target="", via=ctx.via,
                   chat_id=ctx.chat_id, outcome="asked", seconds=time.perf_counter() - t0)
        return res

    steps: list[dict] = []

    def step(sname: str, text: str, summary: str) -> None:
        say("tool", {"name": sname, "input": {"text": text}})
        say("tool_result", {"name": sname, "summary": summary or "done", "text": text})
        steps.append({"name": sname, "input": {"text": text}, "summary": summary or "done", "error": False})

    t = resolve_target(c, args, ctx.screen, ctx.tools)
    say("command", {"name": c.name, "version": c.version, "target": t.to_dict(), "choices": t.choices,
                    "ask": t.ask or None})
    if t.kind == "ask":
        res = CommandResult(c.name, c.version, outcome="asked", text=t.ask, choices=t.choices, target=t.to_dict())
        if t.note and t.via == "none":
            res.note = f"The selection on this page: {t.note}."
        say("text", res.text)
        record_run(ctx.store, c, project=ctx.project, person=ctx.person, args=args, target="", via=ctx.via,
                   chat_id=ctx.chat_id, outcome="asked", seconds=time.perf_counter() - t0)
        return res
    if t.kind == "nodes" and not t.nodes:
        res = CommandResult(c.name, c.version, outcome="asked", text=t.note or "Nothing to run on.",
                            choices=_choices(c, ctx.tools, t.words), target=t.to_dict())
        say("text", res.text)
        record_run(ctx.store, c, project=ctx.project, person=ctx.person, args=args, target=t.label, via=ctx.via,
                   chat_id=ctx.chat_id, outcome="asked", seconds=time.perf_counter() - t0)
        return res
    try:
        facts = gather(c, t, ctx.store, ctx.project, ctx.tools, step)
    except KeyError as e:
        res = CommandResult(c.name, c.version, outcome="error", error=str(e.args[0]) if e.args else str(e),
                            target=t.to_dict(), steps=steps)
        record_run(ctx.store, c, project=ctx.project, person=ctx.person, args=args, target=t.label, via=ctx.via,
                   chat_id=ctx.chat_id, outcome="error", seconds=time.perf_counter() - t0)
        return res
    link = facts.get("link") or facts.get("review_link") or (facts.get("waiting_for_review") or {}).get("link")
    res = CommandResult(c.name, c.version, target=t.to_dict(), facts=facts, link=link, steps=steps)
    if facts.get("trace") and page in TWIN_PAGES:
        # on the twin, the walk is drawn: the start, the links it went through and the likely cause, lit up
        tr = facts["trace"]
        if tr["from"] == tr["to"]:  # the cause is the unit itself (chiller 2): select it
            say("ui", {"tool": "select", "args": {"target": tr["from"]}})
        else:
            say("ui", {"tool": "trace", "args": {"from": tr["from"], "to": tr["to"], "path": tr["path"]}})
    agent = ctx.agent
    ready = agent is not None and getattr(agent.router, "ready", False)
    if c.answer == "rules" or not ready:
        res.outcome = "rules"
        res.text = review_text(facts, t) if c.gather == "review" else facts_text(
            c, facts, t, "Models are off, so no model explains this." if agent is not None else
            "No model was asked.")
        say("text", res.text)
    else:
        agent.command_mode = True
        q = question(c, t, facts, args, ctx.skills)
        turn = agent.run(history if history is not None else [], q, ctx.packet, emit=emit, model=model,
                         effort=effort, label=f"/{c.name}{(' ' + args) if args else ''}")
        res.text, res.model, res.cost_usd, res.calls = turn.text, turn.model, turn.cost_usd, turn.calls
        res.cited, res.bad_cites, res.error, res.note = turn.cited, turn.bad_cites, turn.error, turn.note
        res.steps = steps + turn.steps
        res.outcome = "error" if turn.error and not turn.text else "answered"
    res.seconds = round(time.perf_counter() - t0, 2)
    record_run(ctx.store, c, project=ctx.project, person=ctx.person, args=args, target=t.label, via=ctx.via,
               chat_id=ctx.chat_id, outcome=res.outcome, calls=res.calls, cost=res.cost_usd, seconds=res.seconds)
    return res
