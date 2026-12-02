"""Outputs (D12): every file a contractor ships or a tool imports, for one project (outputs/ does the work).

    GET   /api/projects/{site}/{input}/outputs                      every output's card, the profile, the settings
    POST  /api/projects/{site}/{input}/outputs/{output}/build        build one now
    POST  /api/projects/{site}/{input}/outputs/rebuild              {stale_only: true}: what a graph change made stale
    POST  /api/projects/{site}/{input}/outputs/rebuild/stream       the same, each output as an event as it is built
    GET   /api/projects/{site}/{input}/outputs/{output}/download?file=   one file, or every file of it in a zip
    PATCH /api/projects/{site}/{input}/outputs/settings             {profile?, auto_rebuild?}
    GET   /api/projects/{site}/{input}/outputs/profile/preview?profile=  a few points as that profile writes them
    GET   /api/outputs/profiles                                     every contractor output profile

Files are outputs, not write-back (CLAUDE.md §8): nothing here sends anything to a source tool.
"""
from __future__ import annotations

from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import Response
from pydantic import BaseModel

from .. import outputs as O
from ..db.store import Store
from ..outputs import state as ost
from ..outputs.builtin import POINT_COLUMNS, _graph_rows
from ..outputs.profile import ProfileError, list_profiles, profile_for
from ..outputs.writers import cell
from .auth import User, current_user
from .deps import knowledge_model, project_id, require_project, store
from .stream import sse

router = APIRouter(prefix="/api/projects", tags=["outputs"])
shared = APIRouter(prefix="/api/outputs", tags=["outputs"])


class Rebuild(BaseModel):
    stale_only: bool = True


class Settings(BaseModel):
    profile: str | None = None       # "" goes back to the project's own profile
    auto_rebuild: bool | None = None


@router.get("/{site}/{input}/outputs")
def list_outputs(site: str, input: str, s: Store = Depends(store)) -> dict:
    p = require_project(s, project_id(site, input))
    return ost.cards(s, p, knowledge_model())


@router.post("/{site}/{input}/outputs/rebuild")
def rebuild(site: str, input: str, body: Rebuild, request: Request, s: Store = Depends(store),
            user: User = Depends(current_user)) -> dict:
    p = require_project(s, project_id(site, input))
    with request.app.state.lock:
        done = ost.rebuild_stale(s, p, knowledge_model(), by=user.name, include_unbuilt=not body.stale_only)
    return done | ost.cards(s, p, knowledge_model())


@router.post("/{site}/{input}/outputs/rebuild/stream")
def rebuild_stream(site: str, input: str, body: Rebuild, request: Request, s: Store = Depends(store),
                   user: User = Depends(current_user)):
    """Build all, one `file` event per output as it starts and ends ({n, of, id, title, state, error}), then `done`
    with {built, failed} and the cards (ux-review S11: it was one silent request of about 20 s)."""
    p = require_project(s, project_id(site, input))

    def work(emit):
        def say(n, of, o, state, error):
            emit("file", {"n": n, "of": of, "id": o.id, "title": o.title, "state": state, "error": error})
        with request.app.state.lock:
            done = ost.rebuild_stale(s, p, knowledge_model(), by=user.name, include_unbuilt=not body.stale_only,
                                     progress=say)
        return done | ost.cards(s, p, knowledge_model())

    return sse(work)


@router.post("/{site}/{input}/outputs/{output}/build")
def build(site: str, input: str, output: str, request: Request, s: Store = Depends(store),
          user: User = Depends(current_user)) -> dict:
    p = require_project(s, project_id(site, input))
    try:
        O.get(output)
    except KeyError as e:
        raise HTTPException(404, str(e)) from None
    try:
        with request.app.state.lock:
            return ost.build(s, p, output, knowledge_model(), by=user.name)
    except O.OutputUnavailable as e:
        raise HTTPException(409, str(e)) from None
    except Exception as e:  # noqa: BLE001 - the card keeps the error; the page shows it
        raise HTTPException(500, f"Building {output} failed: {type(e).__name__}: {e}") from None


@router.get("/{site}/{input}/outputs/{output}/download")
def download(site: str, input: str, output: str, file: str | None = None, s: Store = Depends(store)) -> Response:
    p = require_project(s, project_id(site, input))
    try:
        name, data, media = ost.download(s, p, output, file)
    except FileNotFoundError as e:
        raise HTTPException(404, str(e)) from None
    return Response(data, media_type=media,
                    headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(name)}"})


@router.patch("/{site}/{input}/outputs/settings")
def save(site: str, input: str, body: Settings, s: Store = Depends(store)) -> dict:
    p = require_project(s, project_id(site, input))
    try:
        ost.save_settings(s, p, profile=body.profile, auto_rebuild=body.auto_rebuild)
    except ProfileError as e:
        raise HTTPException(400, str(e)) from None
    return ost.cards(s, p, knowledge_model())


@router.get("/{site}/{input}/outputs/profile/preview")
def preview(site: str, input: str, profile: str | None = None, rows: int = 8, s: Store = Depends(store)) -> dict:
    """The first points of the project as the profile writes them, and the file names it gives."""
    p = require_project(s, project_id(site, input))
    try:
        prof = profile_for(p, profile or ost.settings(s, p)["profile"])
    except ProfileError as e:
        raise HTTPException(400, str(e)) from None
    ctx = ost.context(s, p, knowledge_model())
    ctx.profile = prof
    points = _graph_rows(ctx)[0]
    # proposed rows first among the sample, so the preview shows how they are marked
    n = max(2, min(rows, 40))
    shown = [r for r in points if r["status"] == "proposed"][: n // 2]
    sample = shown + [r for r in points if r["status"] != "proposed"][: n - len(shown)]
    sheet = ctx.sheet("points", "Points", POINT_COLUMNS, sample)
    return {"profile": prof.as_dict(),
            "columns": [label for _, label in sheet.columns],
            "rows": [{"cells": [cell(prof, k, r.get(k)) for k, _ in sheet.columns], "proposed": r["status"] == "proposed"}
                     for r in sheet.rows],
            "file_names": [prof.name_for(p, o, ext, ctx.now, ctx.revision) for o, ext in
                           (("points", "csv"), ("data_tables", "xlsx"), ("point_list", "pdf"))],
            "date": prof.date(ctx.now)}


@shared.get("/profiles")
def profiles() -> dict:
    return {"profiles": [x.as_dict() for x in list_profiles()]}
