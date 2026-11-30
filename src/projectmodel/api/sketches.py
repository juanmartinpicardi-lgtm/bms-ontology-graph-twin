"""Sketches, single lines and risers as input (plan-delivery D10): upload, photograph or draw one; it is read as a
topology; its units and links wait in Review as D4 proposals.

    GET    /api/projects/{site}/{input}/sketches                      the project's sketches
    POST   /api/projects/{site}/{input}/sketches                      multipart: file, name, origin (upload | photo |
                                                                      drawn); read at once (about 15-30 s)
    POST   /api/projects/{site}/{input}/sketches/example              {name}: one of the test set's sketches, as an upload
    GET    /api/projects/{site}/{input}/sketches/{id}                 the sketch: topology, problems, ask, proposals
    GET    /api/projects/{site}/{input}/sketches/{id}/image           the image, as uploaded
    POST   /api/projects/{site}/{input}/sketches/{id}/read            read it again
    POST   /api/projects/{site}/{input}/sketches/{id}/gaps            {choice: interpret | keep}: the answer to "it does
                                                                      not look like a working system"
    POST   /api/projects/{site}/{input}/sketches/{id}/propose         {as_system?, gaps?}: units and links -> Review
    POST   /api/projects/{site}/{input}/sketches/{id}/decide          {decision, ids?}: confirm or reject in bulk
    DELETE /api/projects/{site}/{input}/sketches/{id}                 only while nothing of it is in Review
    GET    /api/sketches/examples                                     the test set (tests/fixtures/sketches)
"""
from __future__ import annotations

import json
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel

from .. import proposals as pr
from ..sketch import propose as sp
from ..sketch import store as st
from ..sketch.fixtures import OUT as EXAMPLES
from .auth import User, current_user
from .deps import changed, graph_tools, knowledge_model, project_id, require_project, store

router = APIRouter(tags=["sketches"])
MAX_BYTES = 15 * 1024 * 1024


def _router(request: Request):
    r = getattr(request.app.state, "agent_router", None)  # tests hand in a scripted one
    if r is not None:
        return r
    from .agent import get_router
    return get_router(request.app.state.db)


def _one(s, p: str, sid: str) -> dict:
    x = st.get(s, sid)
    if not x or x["project"] != p:
        raise HTTPException(404, f"No sketch {sid}")
    return x


def _err(e: pr.ProposalError) -> HTTPException:
    return HTTPException(409 if isinstance(e, sp.NeedsAnswer) else 400,
                         {"error": str(e), "needs_answer": isinstance(e, sp.NeedsAnswer), "choices": e.candidates})


@router.get("/api/sketches/examples")
def examples() -> dict:
    out = []
    for k in sorted(EXAMPLES.glob("*.key.json")):
        d = json.loads(k.read_text())
        out.append({"name": d["name"], "title": d["title"], "style": d["style"], "kind": d["kind"],
                    "works": d["works"], "units": len(d["units"]), "links": len(d["links"])})
    return {"examples": out}


@router.get("/api/projects/{site}/{input}/sketches")
def listing(site: str, input: str, s=Depends(store)) -> dict:
    p = require_project(s, project_id(site, input))
    return {"sketches": [sp.view(s, x) for x in st.listing(s, p)]}


def _add_and_read(request: Request, s, p: str, name: str, data: bytes, mime: str, origin: str, user: User) -> dict:
    if len(data) > MAX_BYTES:
        raise HTTPException(413, "The image is over 15 MB")
    try:
        x = st.add(s, p, name, data, mime, user.email, origin)
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    x = sp.read(s, knowledge_model(), x["id"], router=_router(request))
    return sp.view(s, x)


@router.post("/api/projects/{site}/{input}/sketches")
async def upload(site: str, input: str, request: Request, file: UploadFile = File(...), name: str = Form(""),
                 origin: str = Form("upload"), s=Depends(store), user: User = Depends(current_user)) -> dict:
    p = require_project(s, project_id(site, input))
    data = await file.read()
    nm = (name or Path(file.filename or "sketch").stem).strip()[:120]
    return _add_and_read(request, s, p, nm, data, file.content_type or "", origin if origin in (
        "upload", "photo", "drawn") else "upload", user)


class Example(BaseModel):
    name: str


@router.post("/api/projects/{site}/{input}/sketches/example")
def example(site: str, input: str, body: Example, request: Request, s=Depends(store),
            user: User = Depends(current_user)) -> dict:
    p = require_project(s, project_id(site, input))
    key = EXAMPLES / f"{Path(body.name).name}.key.json"
    if not key.exists():
        raise HTTPException(404, f"No example {body.name}")
    img = EXAMPLES / json.loads(key.read_text())["image"]
    mime = "image/jpeg" if img.suffix == ".jpg" else "image/png"
    return _add_and_read(request, s, p, body.name, img.read_bytes(), mime, "example", user)


@router.get("/api/projects/{site}/{input}/sketches/{sid}")
def one(site: str, input: str, sid: str, s=Depends(store)) -> dict:
    p = require_project(s, project_id(site, input))
    return sp.view(s, _one(s, p, sid))


@router.get("/api/projects/{site}/{input}/sketches/{sid}/image")
def image(site: str, input: str, sid: str, s=Depends(store)) -> Response:
    p = require_project(s, project_id(site, input))
    _one(s, p, sid)
    got = st.image(s, sid)
    if not got:
        raise HTTPException(404, "The image is gone")
    return Response(got[0], media_type=got[1], headers={"Cache-Control": "private, max-age=3600"})


@router.post("/api/projects/{site}/{input}/sketches/{sid}/read")
def reread(site: str, input: str, sid: str, request: Request, s=Depends(store)) -> dict:
    p = require_project(s, project_id(site, input))
    x = _one(s, p, sid)
    if x["status"] == "proposed":
        raise HTTPException(400, "Already in Review: decide its proposals there")
    return sp.view(s, sp.read(s, knowledge_model(), sid, router=_router(request)))


class Gaps(BaseModel):
    choice: str
    via: str = "click"
    heard: str = ""


@router.post("/api/projects/{site}/{input}/sketches/{sid}/gaps")
def gaps(site: str, input: str, sid: str, body: Gaps, s=Depends(store), user: User = Depends(current_user)) -> dict:
    p = require_project(s, project_id(site, input))
    try:
        out = sp.answer_gaps(s, knowledge_model(), p, sid, body.choice, user.email, via=body.via, heard=body.heard)
    except pr.ProposalError as e:
        raise _err(e) from e
    return {"sketch": sp.view(s, out["sketch"]), "asks": out["asks"], "added": out["added"]}


class Propose(BaseModel):
    as_system: str = ""
    gaps: str | None = None


@router.post("/api/projects/{site}/{input}/sketches/{sid}/propose")
def propose(site: str, input: str, sid: str, body: Propose, request: Request, s=Depends(store),
            user: User = Depends(current_user)) -> dict:
    p = require_project(s, project_id(site, input))
    try:
        tools = graph_tools(request, s, p)
    except Exception:  # noqa: BLE001 - a project with no graph yet: new nodes only
        tools = None
    try:
        out = sp.to_proposals(s, knowledge_model(), tools, p, sid, user.email, as_system=body.as_system,
                              gaps=body.gaps)
    except pr.ProposalError as e:
        raise _err(e) from e
    return {"sketch": sp.view(s, out["sketch"]), "summary": out["summary"], "rule": out["rule"],
            "matched": out["matched"]}


class Decide(BaseModel):
    decision: str
    ids: list[str] | None = None


@router.post("/api/projects/{site}/{input}/sketches/{sid}/decide")
def decide(site: str, input: str, sid: str, body: Decide, request: Request, s=Depends(store),
           user: User = Depends(current_user)) -> dict:
    p = require_project(s, project_id(site, input))
    if body.decision not in ("confirm", "reject"):
        raise HTTPException(400, "confirm or reject")
    try:
        out = sp.decide_all(s, knowledge_model(), p, sid, body.decision, user.email, body.ids)
    except pr.ProposalError as e:
        raise _err(e) from e
    if any(d["status"] == "confirmed" for d in out["decided"]):
        changed(request)
    return {"sketch": sp.view(s, out["sketch"]), "decided": out["decided"], "failed": out["failed"]}


@router.delete("/api/projects/{site}/{input}/sketches/{sid}")
def delete(site: str, input: str, sid: str, s=Depends(store)) -> dict:
    p = require_project(s, project_id(site, input))
    x = _one(s, p, sid)
    if x["status"] == "proposed":
        raise HTTPException(400, "Its units and links are in Review: reject them there first")
    st.delete(s, sid)
    return {"deleted": sid}
