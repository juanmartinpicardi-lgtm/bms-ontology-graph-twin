"""Changes (D9): a revised document's diff of the graph and what it touches, accepted or rejected item by item, and the
change list for a change order (changes/ does the work; this only carries it).

    GET  /api/projects/{site}/{input}/changes                      the steps that take a revised document, the test
                                                                   revisions that fit, and every revision so far
    POST /api/projects/{site}/{input}/changes/upload               multipart: step, files (one): read it, diff it
    POST /api/projects/{site}/{input}/changes/test                 {fixture}: a revised Troop D test document
    GET  /api/projects/{site}/{input}/changes/{revision}           its items (the diff) and its impact list
    POST /api/projects/{site}/{input}/changes/{revision}/accept    {items?}: every proposed item when none are named
    POST /api/projects/{site}/{input}/changes/{revision}/reject    {items?}
    GET  /api/projects/{site}/{input}/changes/{revision}/export?file=   the change list in the contractor's format
                                                                   (one file, or every file in a zip)

Nothing changes in the graph until a person accepts; every upload, accept and reject is in that person's journal
(D5), once they agreed to be recorded. The change list of the latest revision is also an output on the Outputs page.
"""
from __future__ import annotations

import io
import zipfile
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field

from ..changes import fixtures
from ..changes import revisions as R
from ..db.store import Store
from ..intake import steps as setup_steps
from ..outputs import get as get_output
from ..outputs import state as ost
from .auth import User, current_user
from .deps import changed, knowledge_model, project_id, require_project, store

router = APIRouter(prefix="/api/projects", tags=["changes"])


class Items(BaseModel):
    items: list[str] | None = Field(default=None, description="item ids; none: every item still proposed")


class Test(BaseModel):
    fixture: str


def _err(e: Exception) -> HTTPException:
    return HTTPException(409 if isinstance(e, R.ChangeError) else 422, str(e))


def _intake(p: str):
    try:
        return R.intake_of(p)
    except R.ChangeError:
        return None


@router.get("/{site}/{input}/changes")
def overview(site: str, input: str, s: Store = Depends(store)) -> dict:
    p = require_project(s, project_id(site, input))
    it = _intake(p)
    steps = []
    if it is not None:
        for st in setup_steps.STEPS:
            if not st.types or not it.done(st.id):
                continue
            files = it.files(st.id)
            tests = [{"id": f.id, "title": f.title, "what": f.what} for f in fixtures.FIXTURES.values()
                     if f.step == st.id and any(fixtures.matches_package(st.id, x["sha256"]) for x in files)]
            steps.append({"id": st.id, "title": st.title, "types": list(st.types),
                          "files": [x["name"] for x in files], "tests": tests})
    revs = R.listing(s, p)
    return {"project": p, "available": it is not None,
            "why": None if it is not None else CHANGES_WHY,
            "steps": steps, "revisions": revs,
            "open": next((r["revision"] for r in revs if r["status"] == "proposed"), None)}


CHANGES_WHY = ("Changes compares a revised document with the one the building was built from. This building was not "
               "built from documents.")


def _upload(request: Request, s: Store, p: str, step: str, name: str, data: bytes, user: User) -> dict:
    try:
        with request.app.state.lock:
            rev = R.upload(s, p, step, name, data, person=user.email)
    except (R.ChangeError, ValueError) as e:
        raise _err(e) from None
    return rev


@router.post("/{site}/{input}/changes/upload")
def upload(site: str, input: str, request: Request, step: str = Form(...), files: list[UploadFile] = File(...),
           s: Store = Depends(store), user: User = Depends(current_user)) -> dict:
    from .. import fileread
    p = require_project(s, project_id(site, input))
    if step not in setup_steps.BY_ID or not setup_steps.BY_ID[step].types:
        raise HTTPException(404, f"No document step {step}")
    if len(files) != 1:
        raise HTTPException(422, "Upload one revised document at a time")
    f = files[0]
    try:
        name, data = fileread.for_step(f.filename or "upload", f.file.read(), setup_steps.BY_ID[step].types)
    except fileread.NotForThisStep as e:
        raise HTTPException(422, str(e)) from e
    return _upload(request, s, p, step, name, data, user)


@router.post("/{site}/{input}/changes/test")
def use_test(site: str, input: str, body: Test, request: Request, s: Store = Depends(store),
             user: User = Depends(current_user)) -> dict:
    p = require_project(s, project_id(site, input))
    fx = fixtures.FIXTURES.get(body.fixture)
    if fx is None:
        raise HTTPException(404, f"No test revision {body.fixture}")
    it = _intake(p)
    if it is None or not any(fixtures.matches_package(fx.step, x["sha256"]) for x in it.files(fx.step)):
        raise HTTPException(422, "The test revisions fit a building set up from the Troop D test package only")
    name, data = fixtures.make(fx.id)
    return _upload(request, s, p, fx.step, name, data, user)


@router.get("/{site}/{input}/changes/{revision}")
def revision(site: str, input: str, revision: int, s: Store = Depends(store)) -> dict:
    p = require_project(s, project_id(site, input))
    try:
        return R.get(s, p, revision)
    except R.ChangeError as e:
        raise HTTPException(404, str(e)) from None


def _decide(action: str, site: str, input: str, revision: int, body: Items, request: Request, s: Store,
            user: User) -> dict:
    p = require_project(s, project_id(site, input))
    try:
        with request.app.state.lock:
            out = R.decide(s, p, revision, action, body.items, person=user.email)
    except R.ChangeError as e:
        raise _err(e) from None
    changed(request)
    return out


@router.post("/{site}/{input}/changes/{revision}/accept")
def accept(site: str, input: str, revision: int, body: Items, request: Request, s: Store = Depends(store),
           user: User = Depends(current_user)) -> dict:
    return _decide("accept", site, input, revision, body, request, s, user)


@router.post("/{site}/{input}/changes/{revision}/reject")
def reject(site: str, input: str, revision: int, body: Items, request: Request, s: Store = Depends(store),
           user: User = Depends(current_user)) -> dict:
    return _decide("reject", site, input, revision, body, request, s, user)


@router.get("/{site}/{input}/changes/{revision}/export")
def export(site: str, input: str, revision: int, file: str | None = None, s: Store = Depends(store)) -> Response:
    """The change list as the Outputs hub writes it (the project's contractor profile), for any revision."""
    p = require_project(s, project_id(site, input))
    try:
        rev = R.get(s, p, revision)
    except R.ChangeError as e:
        raise HTTPException(404, str(e)) from None
    ctx = ost.context(s, p, knowledge_model(), get_output("change_list"))
    ctx.revision = rev["revision"]
    files = R.change_list_files(ctx, rev)
    if file:
        f = next((x for x in files if x.name == file), None)
        if f is None:
            raise HTTPException(404, f"No file {file}: {', '.join(x.name for x in files)}")
        stem, _, ext = f.name.rpartition(".")
        name = ctx.profile.name_for(p, stem, ext, ctx.now, ctx.revision)
        return Response(f.data, media_type=f.media,
                        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(name)}"})
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for f in files:
            stem, _, ext = f.name.rpartition(".")
            z.writestr(ctx.profile.name_for(p, stem, ext, ctx.now, ctx.revision), f.data)
    name = ctx.profile.name_for(p, "change_list", "zip", ctx.now, ctx.revision)
    return Response(buf.getvalue(), media_type="application/zip",
                    headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(name)}"})
