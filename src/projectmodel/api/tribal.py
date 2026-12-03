"""Tribal knowledge in the React app (F1): what people know that no document says, shared and per project.
curator.py, interview.py, notes.py and conventions.py do the work; this only carries it. The signed-in person is
who decides, and every action that changes something goes in their journal (memory_hooks.action, D5).

Shared (Shared knowledge > Tribal knowledge):
    GET  /api/tribal                              where it lives, the proposed conventions (from repeated review fixes)
                                                  with their evidence, the learned ones, what is captured per project,
                                                  and the conventions in use
    POST /api/tribal/scan                         look for patterns in every project's review fixes now
    POST /api/tribal/proposals/{id}/approve       a person approves a proposed convention: saved under knowledge/skills/
                                                  and applied from the next run, never over a person's decision
    POST /api/tribal/proposals/{id}/reject        {why?}: the reason is kept; the curator does not propose it again
    POST /api/tribal/remap                        re-run the mapper on the mapped projects, with the approved conventions

One project (This project > Tribal knowledge; tribal_capture.py):
    GET  /api/projects/{site}/{input}/tribal              its notes, conventions in force, setup rules, review
                                                          decisions, proposals waiting, the interview's questions,
                                                          what was captured (documents, transcripts) and the document
    POST /api/projects/{site}/{input}/tribal/interview    {person, answers: {question id: text}}: each answer becomes a
                                                          note; a naming rule in the shape asked for becomes a proposal
    POST /api/projects/{site}/{input}/tribal/file         a dropped document (multipart `file`): kept with the
                                                          project's documents and read by a model, which proposes
                                                          notes and naming rules, each with its quote
    GET  /api/projects/{site}/{input}/tribal/live         a voice interview: the Live session's token, endpoints and
                                                          the interviewer's instructions (no tools: it only listens
                                                          and asks). The browser talks to Gemini Live directly
    POST /api/projects/{site}/{input}/tribal/interview/voice  {person, turns: [{heard, said}]}: the transcript is kept
                                                          as a Markdown document and read the same way
    POST /api/projects/{site}/{input}/tribal/proposals    {file, person, source, ref, items: [{kind, row}]}: file what
                                                          the person ticked (notes on their unit, rules as proposals)
    GET  /api/projects/{site}/{input}/tribal/document.md  the tribal knowledge document, as it is now

Nothing a model proposed is filed until a person ticks it. The document is written again whenever the notes change.
"""
from __future__ import annotations

from collections import Counter
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field

from .. import curator, interview, library, memory_hooks, notes, tribal_capture
from ..conventions import ConventionError, layer_table, load_layers, scopes_for
from ..db.store import Store
from ..projects import label, list_projects, main_projects, summaries
from .auth import User, current_user
from .deps import ROOT, changed, knowledge_model, project_id, require_project, store

router = APIRouter(tags=["tribal"])

WHERE = [
    {"kind": "Contractor / customer conventions", "example": "“This integrator writes CC for chiller condenser”",
     "scope": "Shared across projects", "changes_mapping": "Yes"},
    {"kind": "Site conventions", "example": "“On Alpha, ZN means zone”", "scope": "One project",
     "changes_mapping": "Yes"},
    {"kind": "Notes", "example": "“AHU-3 replaced in 2022; its RF VFD points are unused”",
     "scope": "One project", "changes_mapping": "No, context only"},
    {"kind": "Learned from corrections", "example": "Reviewers fixed the same name twice → proposed convention",
     "scope": "Proposed per site, approved by a person", "changes_mapping": "Once approved"},
]


class Reject(BaseModel):
    why: str = ""


class Interview(BaseModel):
    person: str
    answers: dict[str, str] = Field(default_factory=dict)


def _proposal(p: dict) -> dict:
    pay, chk, entry = p["payload"], p["checks"], p["payload"].get("entry") or {}
    return {"id": p["id"], "project": p["project"], "project_label": label(p["project"]), "scope": p["scope"],
            "title": pay.get("title"), "why": p.get("why"), "phrased_by": chk.get("phrased_by", "rules"),
            "rule": {"says": entry.get("pattern") or entry.get("phrase"), "class": entry.get("class"),
                     "template": entry.get("template"), "instead_of": entry.get("instead_of")},
            "evidence": [{"point": e.get("name"), "was": e.get("before"), "fixed_to": e.get("after"),
                          "by": e.get("by"), "equipment": e.get("equipment") or "", "source": e.get("source")}
                         for e in p.get("evidence", [])],
            "would_change": chk.get("would_change", 0), "examples": chk.get("examples") or [],
            "dropped": len(chk.get("dropped") or [])}


def _waiting(s: Store, project: str | None = None) -> list[dict]:
    """Naming conventions learned from review fixes; edit rules have their own place, the Memory pages."""
    return [p for p in curator.pending(s, project) if p["payload"].get("kind") != "edits"]


def _mapped(projects: list[str]) -> list[str]:
    return [p for p in projects if p.split("/")[1] in ("names_paths", "names_only")]


# shared -------------------------------------------------------------------------------------------------------------

@router.get("/api/tribal")
def shared(s: Store = Depends(store)) -> dict:
    projects = list_projects(s)
    every = summaries(s)
    captured = [{"project": p, "label": label(p), "human_decisions": every.get(p, {}).get("human", 0),
                 "fixes": len(curator.fixes(s, p)), "active_notes": len(notes.notes_by_project(s, p)),
                 "conventions": " ← ".join(scopes_for(p)) or "none"} for p in main_projects(projects)]
    try:
        conventions = layer_table(load_layers(sorted({sc for p in every for sc in scopes_for(p)})))
    except ConventionError as e:
        conventions, problems = [], e.problems
    else:
        problems = []
    return {"where": WHERE, "proposals": [_proposal(p) for p in _waiting(s)], "min_fixes": curator.MIN_FIXES,
            "learned": curator.learned(), "captured": captured, "conventions": conventions,
            "convention_problems": problems, "mapped": _mapped(projects)}


@router.post("/api/tribal/scan")
def scan(s: Store = Depends(store), user: User = Depends(current_user)) -> dict:
    km = knowledge_model()
    found = []
    for p in list_projects(s):
        found += curator.propose(s, km, p)
    waiting = _waiting(s)
    res = memory_hooks.action(s, "rule", user.email, f"Looked for patterns in the review fixes: {len(waiting)} waiting",
                              action="scan", detail={"proposed": [p.get("id") for p in found if isinstance(p, dict)],
                                                     "waiting": len(waiting)})
    return {"waiting": len(waiting), "proposals": [_proposal(p) for p in waiting], "episode": res["episode"]}


@router.post("/api/tribal/proposals/{pid}/approve")
def approve(pid: str, s: Store = Depends(store), user: User = Depends(current_user)) -> dict:
    p = curator.proposal(s, pid)
    if p is None:
        raise HTTPException(404, f"No proposal {pid}")
    try:
        path = curator.approve(s, knowledge_model(), pid, user.email)
    except (ValueError, ConventionError) as e:
        raise HTTPException(422, "; ".join(getattr(e, "problems", None) or [str(e)])) from e
    saved = str(path.relative_to(ROOT)) if Path(path).is_relative_to(ROOT) else str(path)
    res = memory_hooks.action(s, "rule", user.email, f"Approved the convention: {p['payload'].get('title')}",
                              project=p["project"], action="approve",
                              detail={"proposal": pid, "saved": saved, "method": "human"})
    return {"saved": saved, "message": f"Saved to {saved}. It applies from the next run.", "episode": res["episode"]}


@router.post("/api/tribal/proposals/{pid}/reject")
def reject(pid: str, r: Reject, s: Store = Depends(store), user: User = Depends(current_user)) -> dict:
    p = curator.proposal(s, pid)
    if p is None:
        raise HTTPException(404, f"No proposal {pid}")
    try:
        curator.reject(s, pid, user.email, r.why.strip())
    except (KeyError, ValueError) as e:
        raise HTTPException(422, str(e)) from e
    res = memory_hooks.action(s, "rule", user.email, f"Rejected the convention: {p['payload'].get('title')}",
                              project=p["project"], action="reject",
                              detail={"proposal": pid, "why": r.why.strip(), "method": "human"})
    return {"rejected": pid, "episode": res["episode"]}


@router.post("/api/tribal/remap")
def remap(request: Request, s: Store = Depends(store), user: User = Depends(current_user)) -> dict:
    from ..build import map_project
    done = []
    for p in _mapped(list_projects(s)):
        map_project(*p.split("/"), request.app.state.db)
        done.append(p)
    changed(request)
    res = memory_hooks.action(s, "rule", user.email, f"Mapped {len(done)} projects again with the approved conventions",
                              action="remap", detail={"projects": done})
    return {"mapped": done, "episode": res["episode"]}


# one project -------------------------------------------------------------------------------------------------------

def _rule_lines(conventions: list[dict], taught: list[dict]) -> list[str]:
    """The naming rules in force, one plain line each, for the document."""
    out = [f"{t['says']} (taught in the guided setup{', by ' + t['by'] if t.get('by') else ''})" for t in taught]
    for c in conventions:
        kind, key, value = c.get("kind"), c.get("key"), c.get("value")
        where = f" ({c['scope']})" if c.get("scope") else ""
        if kind == "class_hints" and key and value:
            out.append(f"A name matching `{key}` is read as {value}{where}")
        elif kind == "abbreviations" and key:
            out.append(f"`{key}` in a name " + (f"means {value}" if value and value != "(no meaning)"
                                                 else "carries no meaning") + where)
        else:
            cells = [f"{k}: {v}" for k, v in c.items() if v not in (None, "", [])]
            if cells:
                out.append(" · ".join(cells))
    return out


def _state(s: Store, project: str) -> tuple[list[dict], list[dict], list[dict]]:
    """(conventions in force, rules taught in the setup, proposals waiting) for one project."""
    scopes = scopes_for(project)
    try:
        conventions = layer_table(load_layers(scopes)) if scopes else []
    except ConventionError:
        conventions = []
    rules = {"tags": [], "terms": []}
    if project.endswith("/documents"):
        from ..intake import knowledge
        from ..intake.state import Intake
        it = Intake(project.split("/")[0])
        if it.s:
            k = knowledge.get(it)
            rules = {"tags": k["tags"], "terms": k["terms"]}
    taught = ([{"kind": "tag", "says": f"{t['prefix']} is a {t['class']}", "by": t.get("by")} for t in rules["tags"]]
              + [{"kind": "term", "says": f"{t['phrase']} is a {t['class']}", "by": t.get("by")} for t in rules["terms"]])
    return conventions, taught, _waiting(s, project)


def _sync(s: Store, project: str, conventions: list[dict] | None = None, taught: list[dict] | None = None,
          waiting: list[dict] | None = None):
    """The tribal knowledge document, written again if what it says changed. Never stops the request."""
    try:
        if conventions is None or taught is None or waiting is None:
            conventions, taught, waiting = _state(s, project)
        doc = tribal_capture.sync_document(s, project, _rule_lines(conventions, taught),
                                           [p["payload"].get("title") or "" for p in waiting])
        from ..db.blobs import get_blobs
        get_blobs().save_dir(f"library/{project.split('/')[0]}")
        return doc
    except Exception:  # noqa: BLE001
        return None


@router.get("/api/projects/{site}/{input}/tribal")
def project_tribal(site: str, input: str, s: Store = Depends(store)) -> dict:
    project = require_project(s, project_id(site, input))
    every = notes.notes_by_project(s, project, status=None)
    active = [x for x in every if x["status"] == "active"]
    scopes = scopes_for(project)
    conventions, taught, waiting = _state(s, project)
    doc = _sync(s, project, conventions, taught, waiting)
    captured = [d for d in library.documents(project)
                if d.category == tribal_capture.CATEGORY and d.origin != "generated"]
    return {"project": project, "label": label(project),
            "document": None if doc is None else {"id": doc.id, "name": doc.name, "size": doc.size, "added": doc.added},
            "captured": [{"id": d.id, "name": d.name, "size": d.size, "added": d.added, "ext": d.ext,
                          "interview": d.name.startswith("Interview - ")} for d in captured],
            "notes": [{k: x.get(k) for k in ("id", "topic", "body", "author", "source", "source_ref", "updated_at",
                                             "target_kind", "target_id", "target_label", "status")}
                      for x in sorted(active, key=lambda x: (x["topic"], -x["id"]))],
            "notes_closed": len(every) - len(active),
            "topics": Counter(x["topic"] for x in active).most_common(),
            "conventions": conventions, "scopes": scopes, "taught": taught,
            "human_decisions": summaries(s).get(project, {}).get("human", 0),
            "proposals": [{"id": p["id"], "says": p["payload"].get("title"), "fixes": len(p.get("evidence", [])),
                           "would_change": p["checks"].get("would_change", 0)} for p in waiting],
            "questions": [{"id": q, "topic": t, "text": text} for q, t, text in interview.QUESTIONS]}


@router.post("/api/projects/{site}/{input}/tribal/interview")
def file_interview(site: str, input: str, body: Interview, request: Request, s: Store = Depends(store),
                   user: User = Depends(current_user)) -> dict:
    project = require_project(s, project_id(site, input))
    if not body.person.strip():
        raise HTTPException(422, "Say who is answering.")
    try:
        res = interview.capture(s, knowledge_model(), project, body.answers, body.person.strip())
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
    changed(request)
    _sync(s, project)
    hook = memory_hooks.action(
        s, "note", user.email, f"Filed an interview with {body.person.strip()}: {len(res['notes'])} notes, "
        f"{len(res['proposals'])} conventions proposed", project=project, action="interview",
        detail={"interview": res["interview"], "person": body.person.strip(), "notes": len(res["notes"]),
                "proposals": res["proposals"], "method": "human"})
    return {**res, "notes": len(res["notes"]), "episode": hook["episode"]}


# capture: a dropped document, a voice interview, and filing what the person ticked ---------------------------------

class Turn(BaseModel):
    heard: str = ""
    said: str = ""


class Voice(BaseModel):
    person: str
    turns: list[Turn] = Field(default_factory=list)


class Picked(BaseModel):
    file: str = ""
    person: str = ""
    source: str = "document"          # document | interview
    ref: str = ""
    items: list[dict] = Field(default_factory=list)


def _read(s: Store, project: str, name: str, data: bytes) -> dict:
    """What the file teaches, for the person to tick; when no model can read it, the file is kept and it says why."""
    empty = {"file": name, "notes": [], "terms": [], "tags": [], "model": None, "cost_usd": 0.0}
    try:
        return {**tribal_capture.read(s, knowledge_model(), project, name, data), "problem": None}
    except ValueError as e:
        return {**empty, "problem": str(e)}
    except Exception as e:  # noqa: BLE001 - AI off, or every model failed
        return {**empty, "problem": f"{name} was kept, but could not be read by a model: {e}"}


@router.post("/api/projects/{site}/{input}/tribal/file")
def drop_file(site: str, input: str, file: UploadFile = File(...), s: Store = Depends(store),
              user: User = Depends(current_user)) -> dict:
    project = require_project(s, project_id(site, input))
    name, data = file.filename or "document", file.file.read()
    if not data:
        raise HTTPException(422, "The file is empty.")
    doc = library.add(project, name, data, tribal_capture.CATEGORY)
    out = _read(s, project, doc.name, data)
    _sync(s, project)
    memory_hooks.action(s, "note", user.email, f"Dropped {doc.name} as tribal knowledge", project=project,
                        action="tribal_file", detail={"file": doc.name, "notes": len(out["notes"]),
                                                      "rules": len(out["terms"]) + len(out["tags"])})
    return {**out, "document": doc.id, "source": "document", "ref": doc.name}


@router.get("/api/projects/{site}/{input}/tribal/live")
def interview_live(site: str, input: str, request: Request, s: Store = Depends(store),
                   user: User = Depends(current_user)) -> dict:
    """The Live session for a voice interview: as the agent's (api/actions.py live), with the interviewer's
    instructions and no tools. What is already known and the main units go in, so it asks for what is missing."""
    from ..ai.models import LIVE, LIVE_LANGUAGE, LIVE_VOICE
    from ..ai.prompts import load_prompt
    from .actions import live_regions, mint_token, ws_url
    from .agent import get_router
    project = require_project(s, project_id(site, input))
    r = getattr(request.app.state, "agent_router", None) or get_router(request.app.state.db)
    if not r.ready:
        raise HTTPException(503, r.why_not_ready())
    try:
        tok = (getattr(request.app.state, "live_token", None) or mint_token)(r.config)
    except Exception as e:  # noqa: BLE001 - no credentials here: say why, the written interview still works
        raise HTTPException(503, f"Could not mint a voice token: {e}") from e
    active = notes.notes_by_project(s, project)
    known = "\n".join(f"- {x['target_label'] or 'the building'} ({x['topic']}): {' '.join(x['body'].split())[:220]}"
                      for x in active[:40]) or "Nothing yet."
    units = s.conn.execute(
        "SELECT label, class FROM nodes WHERE project = ? AND kind = 'equipment' AND status != 'rejected'"
        " ORDER BY label LIMIT 400", (project,)).fetchall()
    by_class = Counter(u["class"] or "unclassified" for u in units)
    big = [u["label"] for u in units if by_class[u["class"] or "unclassified"] <= 12][:80]
    equipment = ("; ".join(f"{n} {c}" for c, n in by_class.most_common(14)) + ".\nNamed units: " + ", ".join(big)
                 ) if units else "The graph has no equipment yet."
    p = load_prompt("tribal_interview")
    regions = live_regions(r.config)
    return {"model": LIVE.id, "label": LIVE.label, "project_id": r.config.project, "regions": regions,
            "endpoints": [{"region": g, "url": ws_url(g),
                           "model": f"projects/{r.config.project}/locations/{g}/publishers/google/models/{LIVE.id}"}
                          for g in regions],
            "token": tok["token"], "expires_at": tok["expires_at"], "token_kind": tok["kind"],
            "system": p.render(building=tribal_capture.building(project), known=known, equipment=equipment,
                               topics="\n".join(f"- {text}" for _, _, text in interview.QUESTIONS))[0],
            "prompt": p.ref, "voice": LIVE_VOICE, "language": LIVE_LANGUAGE, "tools": [],
            "price": {"in_per_m": LIVE.price_in, "out_per_m": LIVE.price_out}}


@router.post("/api/projects/{site}/{input}/tribal/interview/voice")
def file_voice(site: str, input: str, body: Voice, s: Store = Depends(store),
               user: User = Depends(current_user)) -> dict:
    """The transcript of a voice interview: kept as a Markdown document with the project's documents, then read by a
    model that proposes the notes and rules it holds, for the person to tick. The audio never reaches the server."""
    import time
    project = require_project(s, project_id(site, input))
    person = body.person.strip()
    if not person:
        raise HTTPException(422, "Say who is answering.")
    turns = [t.model_dump() for t in body.turns if t.heard.strip() or t.said.strip()]
    if not any(t["heard"].strip() for t in turns):
        raise HTTPException(422, "Nothing was heard in this interview.")
    iid = f"i-{int(time.time())}"
    text = tribal_capture.transcript_md(tribal_capture.building(project), person, turns, iid, user.email)
    safe = "".join(c if c.isalnum() or c in " _-" else " " for c in person).strip()[:40] or "interview"
    name = f"Interview - {safe} - {time.strftime('%Y-%m-%d %H%M', time.gmtime())}.md"
    doc = library.add(project, name, text.encode("utf-8"), tribal_capture.CATEGORY)
    out = _read(s, project, doc.name, text.encode("utf-8"))
    _sync(s, project)
    memory_hooks.action(s, "note", user.email, f"Held a voice interview with {person}: {len(turns)} turns",
                        project=project, action="interview_voice",
                        detail={"interview": iid, "person": person, "file": doc.name, "turns": len(turns),
                                "notes": len(out["notes"])})
    return {**out, "document": doc.id, "source": "interview", "ref": iid, "person": person}


@router.post("/api/projects/{site}/{input}/tribal/proposals")
def file_proposals(site: str, input: str, p: Picked, request: Request, s: Store = Depends(store),
                   user: User = Depends(current_user)) -> dict:
    project = require_project(s, project_id(site, input))
    if p.source not in ("document", "interview"):
        raise HTTPException(422, "source is document or interview")
    person = p.person.strip() or user.email or "you"
    try:
        res = tribal_capture.file_items(s, knowledge_model(), project, p.items, person, source=p.source,
                                        ref=p.ref or p.file)
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
    changed(request)
    _sync(s, project)
    hook = memory_hooks.action(
        s, "note", user.email, f"Filed {len(res['notes'])} notes and proposed {len(res['proposals'])} conventions "
        f"from {p.file or 'an interview'}", project=project, action="tribal_proposals",
        detail={"file": p.file, "source": p.source, "ref": p.ref, "notes": len(res["notes"]),
                "proposals": res["proposals"], "method": "human"})
    return {**res, "notes": len(res["notes"]), "episode": hook["episode"]}


@router.get("/api/projects/{site}/{input}/tribal/document.md")
def document(site: str, input: str, s: Store = Depends(store), download: bool = False) -> Response:
    project = require_project(s, project_id(site, input))
    doc = _sync(s, project)
    if doc is None or not doc.path.is_file():
        raise HTTPException(404, "No tribal knowledge yet: add a note, drop a document or hold an interview.")
    head = {"Cache-Control": "no-store"}
    if download:
        head["Content-Disposition"] = f'attachment; filename="{doc.name}"'
    return Response(doc.path.read_text(encoding="utf-8"), media_type="text/markdown; charset=utf-8", headers=head)
