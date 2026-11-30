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

One project (This project > Tribal knowledge):
    GET  /api/projects/{site}/{input}/tribal              its notes, conventions in force, setup rules, review
                                                          decisions, proposals waiting, and the interview's questions
    POST /api/projects/{site}/{input}/tribal/interview    {person, answers: {question id: text}}: each answer becomes a
                                                          note; a naming rule in the shape asked for becomes a proposal
"""
from __future__ import annotations

from collections import Counter
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from .. import curator, interview, memory_hooks, notes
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

@router.get("/api/projects/{site}/{input}/tribal")
def project_tribal(site: str, input: str, s: Store = Depends(store)) -> dict:
    project = require_project(s, project_id(site, input))
    every = notes.notes_by_project(s, project, status=None)
    active = [x for x in every if x["status"] == "active"]
    scopes = scopes_for(project)
    try:
        conventions = layer_table(load_layers(scopes)) if scopes else []
    except ConventionError:
        conventions = []
    rules = {"tags": [], "terms": []}
    if project.endswith("/documents"):
        from ..intake import knowledge
        from ..intake.state import Intake
        it = Intake(site)
        if it.s:
            k = knowledge.get(it)
            rules = {"tags": k["tags"], "terms": k["terms"]}
    taught = ([{"kind": "tag", "says": f"{t['prefix']} is a {t['class']}", "by": t.get("by")} for t in rules["tags"]]
              + [{"kind": "term", "says": f"{t['phrase']} is a {t['class']}", "by": t.get("by")} for t in rules["terms"]])
    waiting = _waiting(s, project)
    return {"project": project, "label": label(project),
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
    hook = memory_hooks.action(
        s, "note", user.email, f"Filed an interview with {body.person.strip()}: {len(res['notes'])} notes, "
        f"{len(res['proposals'])} conventions proposed", project=project, action="interview",
        detail={"interview": res["interview"], "person": body.person.strip(), "notes": len(res["notes"]),
                "proposals": res["proposals"], "method": "human"})
    return {**res, "notes": len(res["notes"]), "episode": hook["episode"]}
