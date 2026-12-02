"""Review: what waits for a person, and their decisions (review.py does the work; this only carries it).

    GET  /api/projects/{site}/{input}/review?kind=&for=   the queue: conflicts first, then the least confident;
                                                          `for`: only what waits on those items
    GET  /api/projects/{site}/{input}/review/classes?kind=point|equipment   classes a fix may pick
    POST /api/projects/{site}/{input}/review/decide       {action: accept|reject|fix|move|accept_agreed|undo, ...}
                                                          answers `ids`: what changed, for the toast's Undo

Every decision is stored method=human, source=review, with who decided (the signed-in person) and what the machine
had proposed, so it survives every re-read of the sources and the scoring sees it. Once the person agreed to be
recorded, each decision is in their journal; the answer carries `asks`, the "Save this as a rule?" lines due.
"""
from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field

from .. import review as rv
from ..db.store import Store
from .auth import User, current_user
from .deps import changed, graph_tools, knowledge_model, project_id, require_project, store

router = APIRouter(prefix="/api/projects", tags=["review"])


class Decision(BaseModel):
    action: Literal["accept", "reject", "fix", "move", "accept_agreed", "undo"]
    ids: list[str] = Field(default_factory=list, description="node ids, or edge ids src|rel|dst")
    cls: str | None = Field(None, alias="class", description="the new class (fix)")
    equipment: str | None = Field(None, description="where the points go (move)")
    min_confidence: float = 0.0

    model_config = {"populate_by_name": True}


@router.get("/{site}/{input}/review")
def queue(site: str, input: str, request: Request, s: Store = Depends(store), kind: str | None = None,
          for_: list[str] | None = Query(None, alias="for")) -> dict:
    """`for` (repeatable): only what waits on these items: each unit, its parts and their points, and the links
    that touch them (the /review command's link)."""
    p = require_project(s, project_id(site, input))
    items = rv.queue(s, p, kind)
    scope = None
    if for_:
        from ..agent.commands import scope_ids
        tools = graph_tools(request, s, p)
        keep = scope_ids(tools, for_)
        items = [i for i in items if (i["id"] in keep if i["target"] == "node" else (i["src"] in keep
                                                                                     or i["dst"] in keep))]
        scope = [{"id": i, "label": (tools.tree.by_id[i].label if i in tools.tree.by_id else i)} for i in for_]
    totals = {r[0]: r[1] for r in s.conn.execute(
        "SELECT status, COUNT(*) FROM nodes WHERE project = ? GROUP BY status", (p,))}
    decided = s.conn.execute("SELECT COUNT(*) FROM nodes WHERE project = ? AND method = 'human'", (p,)).fetchone()[0]
    return {"items": items, "total": len(items), "agreed": sum(1 for i in items if len(i["agree"]) > 1
                                                                and not i["conflict"]),
            "conflicts": sum(1 for i in items if i["conflict"]), "nodes": totals, "decided": decided, "for": scope}


@router.get("/{site}/{input}/review/classes")
def classes(site: str, input: str, kind: str = "point", s: Store = Depends(store)) -> dict:
    require_project(s, project_id(site, input))
    km = knowledge_model()
    kinds = {"point": ("point",), "equipment": ("equipment", "system")}.get(kind, (kind,))
    return {"classes": [{"id": c, "group": i.group, "kind": i.kind} for c, i in sorted(km.classes.items())
                        if i.kind in kinds and not i.replaced_by]}


@router.post("/{site}/{input}/review/decide")
def decide(site: str, input: str, d: Decision, request: Request, s: Store = Depends(store),
           user: User = Depends(current_user)) -> dict:
    p = require_project(s, project_id(site, input))
    nodes = [i for i in d.ids if "|" not in i]
    edges = [tuple(i.split("|", 2)) for i in d.ids if "|" in i]
    who = user.email
    try:
        if d.action == "accept":
            n = rv.accept(s, p, nodes, who) + rv.accept_edges(s, p, edges, who)
        elif d.action == "reject":
            n = rv.reject(s, p, nodes, who) + rv.reject_edges(s, p, edges, who)
        elif d.action == "fix":
            if not d.cls:
                raise HTTPException(422, "A fix needs the new class.")
            n = rv.fix_class(s, knowledge_model(), p, nodes, d.cls, who)
        elif d.action == "move":
            if not d.equipment:
                raise HTTPException(422, "A move needs the equipment the points go to.")
            n = rv.move_points(s, p, nodes, d.equipment, who)
        elif d.action == "undo":
            n = rv.undo(s, p, d.ids, who)
        else:
            done = [i["id"] for i in rv.agreed(s, p, d.min_confidence)]  # what the toast's Undo takes back
            n = rv.accept_agreed(s, p, who, d.min_confidence)
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
    changed(request)
    from ..memory_hooks import asks_for  # the journal took the decision (review.py); "save as a rule?" when due
    # the ids that changed, so the screen can offer Undo (a move is not undone: ux-review F8)
    undoable = [] if d.action in ("move", "undo") else done if d.action == "accept_agreed" else d.ids
    return {"changed": n, "by": who, "asks": asks_for(s, p, who), "ids": undoable}
