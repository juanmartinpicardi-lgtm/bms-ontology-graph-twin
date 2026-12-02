"""Slash commands on the Memory page's Commands tab (backlog item 17; agent/commands.py does the work).

    GET  /api/commands                       every command: description, usage, linked skills, what it runs on,
                                             version, where its text comes from (file or an approved edit), usage
                                             count, last run, edits waiting
    GET  /api/commands/pending               every edit waiting for a person (the Pending tab lists them too)
    GET  /api/commands/{name}                one command: its text, its history (file and edits) and its last runs
    POST /api/commands/{name}/edits          {why, description?, usage?, skills?, context?, body?}: propose an edit
    POST /api/commands/edits/{id}            {decision: approve|reject, reason?}
    POST /api/commands/{name}/revert         back to the previous approved text (or the file in git)

Edits go the way skills' rules go: a person proposes, a person approves, and only then does the next run use it. The
signed-in person is who acts (IAP). Running a command is the agent's route: POST /api/agent/command.
"""
from __future__ import annotations

import time

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from ..agent import commands as cm
from ..db.store import Store
from .auth import User, current_user
from .deps import store

router = APIRouter(prefix="/api/commands", tags=["commands"])


def _skills() -> tuple[set[str] | None, list[dict]]:
    from .agent import _knowledge
    kb = _knowledge(int(time.time() // 60))
    if kb is None:
        return None, []
    return set(kb.skills), kb.skills_index()


def _effective(s: Store) -> dict[str, cm.Command]:
    names, _ = _skills()
    try:
        return cm.effective(s, skills=names)
    except cm.CommandError as e:
        raise HTTPException(500, "The command files do not load: " + "; ".join(e.problems)) from e


def _pending(s: Store, name: str | None = None) -> list[dict]:
    cm.ensure_schema(s)
    q, args = "SELECT * FROM command_versions WHERE status = 'pending'", []
    if name:
        q, args = q + " AND command = ?", [name]
    out = []
    cur = _effective(s)
    for r in s.conn.execute(q + " ORDER BY created_at", args):
        d = cm._row(r)
        c = cur.get(d["command"])
        d["stale"] = c is None or d["based_on"] != c.version or d["file_version"] != c.file_version
        out.append(d)
    return out


@router.get("")
def listing(s: Store = Depends(store)) -> dict:
    cmds = _effective(s)
    use = cm.usage(s)
    waiting: dict[str, int] = {}
    for p in _pending(s):
        waiting[p["command"]] = waiting.get(p["command"], 0) + 1
    _, skills = _skills()
    rows = [cm.HELP.brief() | {"usage_count": use.get("help", {}).get("runs", 0), "last_run": use.get("help", {})
                               .get("last"), "pending": 0, "status": "active", "approved_by": "", "method": "built in"}]
    for c in sorted(cmds.values(), key=lambda c: c.name):
        u = use.get(c.name, {})
        rows.append(c.brief() | {"usage_count": u.get("runs", 0), "last_run": u.get("last"),
                                 "outcomes": u.get("outcomes", {}), "cost_usd": u.get("cost_usd", 0.0),
                                 "pending": waiting.get(c.name, 0), "status": c.status, "gather": c.gather,
                                 "approved_by": c.approved_by, "method": c.method, "file_version": c.file_version,
                                 "edit_id": c.edit_id})
    return {"commands": rows, "skills": [{"name": k["name"], "description": k["description"], "scope": k["scope"]}
                                         for k in skills],
            "contexts": list(cm.CONTEXTS), "selection": cm.SELECTION}


@router.get("/pending")
def pending(s: Store = Depends(store)) -> dict:
    return {"pending": _pending(s)}


@router.get("/{name}")
def detail(name: str, s: Store = Depends(store)) -> dict:
    names, _ = _skills()
    try:
        c = cm.get_command(name, s, skills=names)
    except KeyError as e:
        raise HTTPException(404, str(e.args[0])) from e
    out = c.brief() | {"body": c.body, "text": c.text, "status": c.status, "gather": c.gather,
                       "approved_by": c.approved_by, "method": c.method, "file_version": c.file_version,
                       "edit_id": c.edit_id, "runs": cm.runs(s, name)}
    out["history"] = [] if c.builtin else cm.history(s, name, skills=names)
    return out


class EditIn(BaseModel):
    why: str
    description: str | None = None
    usage: str | None = None
    skills: list[str] | None = None
    context: list[str] | None = None
    body: str | None = None


@router.post("/{name}/edits")
def propose(name: str, e: EditIn, s: Store = Depends(store), user: User = Depends(current_user)) -> dict:
    names, _ = _skills()
    fields = {k: v for k, v in e.model_dump().items() if k != "why" and v is not None}
    try:
        row = cm.propose_edit(s, name, fields, user.email, e.why, skills=names)
    except KeyError as err:
        raise HTTPException(404, str(err.args[0])) from err
    except cm.CommandError as err:
        raise HTTPException(422, "; ".join(err.problems)) from err
    except ValueError as err:
        raise HTTPException(422, str(err)) from err
    return {"edit": row, "message": f"Proposed v{row['version']} of /{name}. It runs once a person approves it."}


class DecideIn(BaseModel):
    decision: str = Field(pattern="^(approve|reject)$")
    reason: str = ""


@router.post("/edits/{cid}")
def decide(cid: str, d: DecideIn, s: Store = Depends(store), user: User = Depends(current_user)) -> dict:
    names, _ = _skills()
    try:
        row = cm.decide(s, cid, d.decision, user.email, d.reason, skills=names)
    except KeyError as err:
        raise HTTPException(404, str(err.args[0])) from err
    except cm.CommandError as err:
        raise HTTPException(422, "; ".join(err.problems)) from err
    except ValueError as err:
        raise HTTPException(422, str(err)) from err
    msg = (f"Approved: /{row['command']} is now v{row['version']}; the next run uses it." if d.decision == "approve"
           else f"Rejected: /{row['command']} stays as it was.")
    return {"edit": row, "message": msg}


@router.post("/{name}/revert")
def revert(name: str, s: Store = Depends(store), user: User = Depends(current_user)) -> dict:
    names, _ = _skills()
    try:
        c = cm.revert(s, name, user.email, skills=names)
    except KeyError as err:
        raise HTTPException(404, str(err.args[0])) from err
    except ValueError as err:
        raise HTTPException(422, str(err)) from err
    where = "the file in git" if c.source == "file" else f"the edit approved by {c.approved_by or 'a person'}"
    return {"command": c.brief(), "message": f"/{name} is back to v{c.version} ({where})."}
