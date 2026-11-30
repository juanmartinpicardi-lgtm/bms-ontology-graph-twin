"""Memory: what the app has learned, the person's own journal, and the "Save this as a rule?" asks (plan-delivery §6.4,
D5). memory.py, journal.py and curator.py do the work; this only carries it. The signed-in person is who acts.

    GET  /api/memory/consent                       has this person been asked; is their work recorded
    POST /api/memory/consent                       {recording: true|false}: the answer, or switching it off later
    GET  /api/memory/journal?q=&kind=&project=&limit=   the person's own episodes (word search with q)
    GET  /api/memory/journal/{id}                  one episode: in full when it is the person's own; its summary when it
                                                   is the evidence of a rule; else 404
    POST /api/memory/journal/forget                {ids: [...]} or {all: true}: delete the person's own episodes
    POST /api/memory/episodes                      {kind, summary, project?, action?, detail?, rule?}: record an action
                                                   and ask the curator (memory_hooks.action) -> {episode, asks}

    GET  /api/memory/items?project=&lane=&status=  every entry and rule (global down to the project's site), each with
                                                   who taught it, uses, and `taught_here` for the project's own lessons
    GET  /api/memory/items/{id}?project=           one item, its evidence (the review fixes or journal episodes that
                                                   taught it, with links) and its history
    PATCH  /api/memory/items/{id}                  {text?, kind?, changes?}: edit (checked before it is kept)
    POST   /api/memory/items/{id}/pause · /resume
    DELETE /api/memory/items/{id}                  forget
    POST /api/memory/remember                      {scope, text, kind?, project?}: Teach ("remember that …")
    POST /api/memory/learn                         {project}: read the project's tribal knowledge (naming notes,
                                                   conventions files) into memory: facts now, rules as asks
    GET  /api/memory/rules/used?refs=a&refs=b      what a fact's provenance names ("site/alpha:lc-1a2b3c"), in words:
                                                   the screens' "used rule X"

    GET  /api/memory/skills · /skills/{name}       the skills, and one skill's text
    GET  /api/memory/pending?project=              every rule waiting for a person, with its question and choices
    GET  /api/memory/asks?project=                 the ones this person's own edits taught (the inline line)
    POST /api/memory/asks/{id}                     {choice: project|designer|contractor|customer|everywhere|no}
    GET  /api/memory/activity?project=&limit=      what was learned, saved, refused, edited or forgotten, newest first
"""
from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from .. import curator, journal, memory, memory_hooks
from ..db.store import Store
from .auth import User, current_user
from .deps import knowledge_model, store

router = APIRouter(prefix="/api/memory", tags=["memory"])

WHY = ("So the same fix is never made twice, and each building costs less than the last.")
HOW = ("It learns from your edits, asks before saving a rule, and you can see and change everything it knows.")


# consent and the person's own journal ------------------------------------------------------------------------------

class Consent(BaseModel):
    recording: bool


@router.get("/consent")
def get_consent(s: Store = Depends(store), user: User = Depends(current_user)) -> dict:
    c = journal.consent(s, user.email)
    return {"person": journal.person_key(user.email), "name": user.name, "asked": c is not None,
            "recording": bool(c and c["recording"]), "consent": c, "journal": journal.summary(s, user.email),
            "why": WHY, "how": HOW}


@router.post("/consent")
def set_consent(c: Consent, s: Store = Depends(store), user: User = Depends(current_user)) -> dict:
    journal.set_consent(s, user.email, c.recording)
    return get_consent(s, user)


@router.get("/journal")
def own_journal(q: str = "", kind: str | None = None, project: str | None = None, limit: int = 100,
                s: Store = Depends(store), user: User = Depends(current_user)) -> dict:
    limit = max(1, min(limit, 500))
    rows = journal.search(s, q, person=user.email, project=project, kind=kind, limit=limit) if q.strip() else \
        journal.episodes(s, user.email, project, kind, limit=limit)
    return {"episodes": rows, "recording": journal.recording(s, user.email)}


def _cited(s: Store, eid: str) -> bool:
    """Is episode `eid` the evidence of a proposal (pending, saved or refused)?"""
    curator.ensure_schema(s)
    return s.conn.execute("SELECT 1 FROM proposals WHERE evidence LIKE ? LIMIT 1", (f'%"{eid}"%',)).fetchone() \
        is not None


@router.get("/journal/{eid}")
def episode(eid: str, s: Store = Depends(store), user: User = Depends(current_user)) -> dict:
    e = journal.episode(s, eid)
    if e is None:
        raise HTTPException(404, f"No episode {eid}")
    if e["person"] == journal.person_key(user.email):
        return e | {"own": True}
    if _cited(s, eid):  # the evidence of a rule: what was done, not the person's whole record
        return {k: e[k] for k in ("id", "kind", "action", "project", "person", "summary", "created_at")} | {
            "own": False}
    raise HTTPException(404, f"No episode {eid} in your journal")


class Forget(BaseModel):
    ids: list[str] = Field(default_factory=list)
    all: bool = False


@router.post("/journal/forget")
def forget_episodes(f: Forget, s: Store = Depends(store), user: User = Depends(current_user)) -> dict:
    n = journal.forget_all(s, user.email) if f.all else journal.forget(s, user.email, f.ids)
    return {"deleted": n}


class EpisodeIn(BaseModel):
    kind: str
    summary: str
    project: str = ""
    action: str = ""
    detail: dict[str, Any] = Field(default_factory=dict)
    rule: dict[str, Any] | None = None


@router.post("/episodes")
def record_episode(e: EpisodeIn, s: Store = Depends(store), user: User = Depends(current_user)) -> dict:
    """An action a screen did not save through its own route (D3's I/O plan, D4's proposals): see memory_hooks."""
    try:
        return memory_hooks.action(s, e.kind, user.email, e.summary, project=e.project, action=e.action,
                                   detail=e.detail, rule=e.rule, km=knowledge_model())
    except ValueError as err:
        raise HTTPException(422, str(err)) from err


# entries and rules -------------------------------------------------------------------------------------------------

def _taught_here(s: Store, project: str | None) -> set[str]:
    """Rule ids whose proposal came from `project` (saved from its fixes or answers)."""
    if not project:
        return set()
    curator.ensure_schema(s)
    return {r[0] for r in s.conn.execute("SELECT id FROM proposals WHERE project = ?", (project,))}


def _shape(it: dict, here: set[str], project: str | None) -> dict:
    src = it.get("source") or {}
    out = {k: v for k, v in it.items() if k != "entry"}
    out["editable"] = {"class_hints": ["pattern", "class", "template", "instead_of"], "abbreviations": ["words"],
                       "terms": ["class"], "edits": ["when", "then"]}.get(it["kind"], []) if it["lane"] == "rule" \
        else ["text", "kind"]
    out["fields"] = {k: it["entry"].get(k) for k in out["editable"]} if it["lane"] == "rule" else {}
    out["taught_here"] = bool(project) and (it["id"] in here or src.get("project") == project)
    out["taught_by"] = (f"{it['author']} (saved a rule)" if it["lane"] == "rule"
                        else f"{it['author']}" + {"curator": " (the curator)", "import": " (imported)"}.get(
                            it.get("method"), ""))
    return out


@router.get("/items")
def items(project: str | None = None, lane: str | None = None, status: str | None = None,
          s: Store = Depends(store)) -> dict:
    try:
        rows = memory.items(project, store=s, status=status)
    except memory.KnowledgeError as e:
        raise HTTPException(500, str(e)) from e
    here = _taught_here(s, project)
    rows = [_shape(i, here, project) for i in rows if not lane or i["lane"] == lane]
    scopes = memory.load_knowledge().scopes_for(project) if project else None
    return {"items": rows, "scopes": scopes, "why": WHY, "how": HOW, "caps": memory.CAPS}


def _evidence(s: Store, it: dict) -> list[dict]:
    """What taught an item, each with where to click: a review fix opens the node in the tree, an episode its page."""
    out = []
    pid = (it.get("source") or {}).get("proposal") if it["lane"] == "rule" else None
    p = curator.proposal(s, pid) if pid else None
    if p:
        for x in p["evidence"]:
            if x.get("episode"):
                e = journal.episode(s, x["episode"])
                out.append({"kind": "episode", "id": x["episode"], "person": x.get("person", ""),
                            "text": e["summary"] if e else "(deleted from the journal by its author)",
                            "link": f"/memory/journal/{x['episode']}" if e else None})
            elif x.get("node"):
                out.append({"kind": "fix", "id": x["node"], "person": x.get("by", ""),
                            "text": f"“{x.get('name')}”: {x.get('before')} → {x.get('after')}",
                            "link": f"/p/{p['project']}/tree?node={x['node']}"})
            else:
                out.append({"kind": "source", "id": x.get("source", ""), "person": x.get("by", ""),
                            "text": x.get("name") or x.get("source", ""), "link": None})
    src = it.get("source") or {}
    if src.get("note"):
        out.append({"kind": "note", "id": str(src["note"]), "person": it["author"],
                    "text": f"Note {src['note']} on {src.get('project', '')}", "link": None})
    if src.get("conventions"):
        out.append({"kind": "conventions", "id": src["conventions"], "person": it["author"],
                    "text": f"conventions/{src['conventions']}.yaml", "link": None})
    if src.get("agent"):
        out.append({"kind": "agent", "id": "", "person": src["agent"], "text": "Taught in a chat with the agent",
                    "link": None})
    return out


def _history(s: Store, item_id: str) -> list[dict]:
    journal.ensure_schema(s)
    rows = s.conn.execute("SELECT id, kind, action, person, summary, created_at FROM episodes"
                          " WHERE kind IN ('memory', 'rule') AND (detail LIKE ? OR detail LIKE ?)"
                          " ORDER BY created_at DESC LIMIT 50", (f'%"item": "{item_id}"%', f'%"proposal": "{item_id}"%'))
    return [dict(r) for r in rows]


def _item_or_404(item_id: str) -> dict:
    it = memory.get(item_id)
    if it is None:
        raise HTTPException(404, f"No memory entry or rule {item_id}")
    return it


@router.get("/items/{item_id}")
def item(item_id: str, project: str | None = None, s: Store = Depends(store)) -> dict:
    it = _item_or_404(item_id)
    if it["lane"] == "rule":
        it["used"] = memory.rule_uses(s).get(f"{it['scope']}:{it['id']}", 0)
    pid = (it.get("source") or {}).get("proposal")
    p = curator.proposal(s, pid) if pid else None
    return _shape(it, _taught_here(s, project), project) | {
        "evidence": _evidence(s, it), "history": _history(s, item_id),
        "proposal": {k: p[k] for k in ("id", "project", "why", "decided_by", "decided_at")} | {
            "title": p["payload"].get("title"), "dev_score": p["checks"].get("dev_score")} if p else None}


class Edit(BaseModel):
    text: str | None = None
    kind: str | None = None
    changes: dict[str, Any] | None = None
    project: str = ""


def _change(fn, item_id: str, s: Store, user: User, project: str = "", **kw):
    _item_or_404(item_id)
    try:
        return fn(item_id, user.email, store=s, km=knowledge_model(), project=project, **kw)
    except memory.MemoryWriteError as e:
        raise HTTPException(422, str(e)) from e
    except KeyError as e:
        raise HTTPException(404, str(e)) from e


@router.patch("/items/{item_id}")
def edit(item_id: str, e: Edit, s: Store = Depends(store), user: User = Depends(current_user)) -> dict:
    return {"item": _change(memory.edit, item_id, s, user, e.project, text=e.text, kind=e.kind, changes=e.changes)}


@router.post("/items/{item_id}/pause")
def pause(item_id: str, project: str = "", s: Store = Depends(store), user: User = Depends(current_user)) -> dict:
    return {"item": _change(memory.pause, item_id, s, user, project)}


@router.post("/items/{item_id}/resume")
def resume(item_id: str, project: str = "", s: Store = Depends(store), user: User = Depends(current_user)) -> dict:
    return {"item": _change(memory.resume, item_id, s, user, project)}


@router.delete("/items/{item_id}")
def forget(item_id: str, project: str = "", s: Store = Depends(store), user: User = Depends(current_user)) -> dict:
    _change(memory.forget, item_id, s, user, project)
    return {"forgotten": item_id}


class Teach(BaseModel):
    scope: str
    text: str
    kind: str = "fact"
    project: str = ""


@router.post("/remember")
def remember(t: Teach, s: Store = Depends(store), user: User = Depends(current_user)) -> dict:
    try:
        it = memory.remember(t.scope, t.text, user.name, t.kind, store=s, project=t.project, person=user.email,
                             source={"taught": user.email, **({"project": t.project} if t.project else {})})
    except memory.MemoryWriteError as e:
        raise HTTPException(422, str(e)) from e
    return {"item": it}


class Learn(BaseModel):
    project: str


@router.post("/learn")
def learn(b: Learn, s: Store = Depends(store), user: User = Depends(current_user)) -> dict:
    """Memory learns from tribal knowledge: naming notes and the conventions files of the project's scopes."""
    km = knowledge_model()
    a = curator.learn_from_notes(s, km, b.project)
    c = curator.learn_from_conventions(s, km, b.project)
    return {"remembered": len(a["remembered"]) + len(c["remembered"]),
            "proposals": sorted(set(a["proposals"]) | set(c["proposals"])), "skipped": a["skipped"] + c["skipped"]}


def used(refs: list[str]) -> list[dict]:
    """Each provenance ref ("<scope>:<rule id>", "<scope>:abbreviations.<token>", "<scope>:class_hints[0]") in words,
    with the Memory item it is when it is one (a saved rule) so the screen can link to it."""
    out = []
    rules = {(i["scope"], i["id"]): i for i in memory.items() if i["lane"] == "rule"}
    tokens = {(i["scope"], i["entry"].get("token")): i for i in rules.values() if i["kind"] == "abbreviations"}
    for ref in dict.fromkeys(r for r in refs if r):
        scope, _, key = ref.partition(":")
        hit = rules.get((scope, key))
        if hit is None and key.startswith("abbreviations."):
            hit = tokens.get((scope, key.split(".", 1)[1]))
        if hit:
            out.append({"ref": ref, "id": hit["id"], "scope": scope, "text": hit["text"], "status": hit["status"],
                        "lane": "rule"})
        else:
            what = f"“{key.split('.', 1)[1]}” in a name" if key.startswith("abbreviations.") else key
            out.append({"ref": ref, "id": None, "scope": scope, "text": f"{what} (conventions of {scope})",
                        "status": "active", "lane": "convention"})
    return out


@router.get("/rules/used")
def rules_used(refs: list[str] = Query(default_factory=list)) -> dict:
    return {"used": used(refs)}


# skills, pending asks, activity ------------------------------------------------------------------------------------

@router.get("/skills")
def skills() -> dict:
    kb = memory.load_knowledge()
    order = {k: i for i, k in enumerate(memory.LAYERS)}
    return {"skills": [{"name": sk.name, "description": sk.description, "scope": sk.scope, "version": sk.version,
                        "status": sk.status, "method": sk.method, "approved_by": sk.approved_by, "rules": sk.rules,
                        "references": sk.references(), "locked": sk.locked}
                       for sk in sorted(kb.skills.values(), key=lambda x: (order[memory.scope_kind(x.scope)], x.name))]}


@router.get("/skills/{name}")
def skill(name: str) -> dict:
    kb = memory.load_knowledge()
    if name not in kb.skills:
        raise HTTPException(404, f"No skill {name}")
    sk = kb.skills[name]
    return {"name": sk.name, "scope": sk.scope, "version": sk.version, "body": sk.body,
            "rules": {r: sk.skill_view(name, r) for r in sk.rules if (sk.path / r).exists()}}


@router.get("/pending")
def pending(project: str | None = None, s: Store = Depends(store)) -> dict:
    return {"pending": [curator._ask(p) for p in curator.pending(s, project)]}


@router.get("/asks")
def asks(project: str | None = None, s: Store = Depends(store), user: User = Depends(current_user)) -> dict:
    return {"asks": memory_hooks.asks_for(s, project, user.email)}


class AnswerIn(BaseModel):
    choice: str
    entry: dict[str, Any] | None = None


@router.post("/asks/{pid}")
def answer(pid: str, a: AnswerIn, s: Store = Depends(store), user: User = Depends(current_user)) -> dict:
    try:
        p = curator.answer(s, knowledge_model(), pid, user.email, a.choice, entry=a.entry)
    except KeyError as e:
        raise HTTPException(404, str(e)) from e
    except ValueError as e:  # a rule for everywhere that lowers the dev score, a bad class, a decided proposal
        raise HTTPException(422, str(e)) from e
    saved = p["status"] == "approved"
    return {"proposal": {k: p[k] for k in ("id", "status", "scope", "project", "decided_by")},
            "saved": saved, "title": p["payload"].get("title"),
            "message": (f"Saved for {p['scope']}: the next run applies it and names it where it is used."
                        if saved else "Not saved: it will not be asked again.")}


@router.get("/activity")
def activity(project: str | None = None, limit: int = 100, s: Store = Depends(store)) -> dict:
    """Rules decided (from the proposals, whoever decided) and memory changes (from the journals), newest first."""
    curator.ensure_schema(s)
    journal.ensure_schema(s)
    limit = max(1, min(limit, 500))
    out = []
    q, args = "SELECT * FROM proposals WHERE status != 'pending'", []
    if project:
        q, args = q + " AND project = ?", [project]
    for r in s.conn.execute(q + " ORDER BY decided_at DESC LIMIT ?", [*args, limit]):
        pay = json.loads(r["payload"] or "{}")
        out.append({"at": r["decided_at"] or r["created_at"], "what": "saved" if r["status"] == "approved"
                    else "refused", "id": r["id"], "scope": r["scope"], "project": r["project"],
                    "by": r["decided_by"] or "", "text": pay.get("title", "")})
    q, args = "SELECT * FROM episodes WHERE kind IN ('memory', 'teach')", []
    if project:
        q, args = q + " AND project = ?", [project]
    for r in s.conn.execute(q + " ORDER BY created_at DESC LIMIT ?", [*args, limit]):
        d = json.loads(r["detail"] or "{}")
        out.append({"at": r["created_at"], "what": r["action"] or r["kind"], "id": d.get("item", r["id"]),
                    "scope": d.get("scope", ""), "project": r["project"], "by": r["person"], "text": r["summary"]})
    out.sort(key=lambda x: str(x["at"] or ""), reverse=True)
    return {"activity": out[:limit]}
