"""The point schedule and I/O plan of a project (iolist/ does the work; this only carries it).

    GET  /api/projects/{site}/{input}/iolist                     the schedule, units, plan, analytics (null: not built)
    POST /api/projects/{site}/{input}/iolist/build               {mode: estimate|as_built, profile?, use_ai?}
    POST /api/projects/{site}/{input}/iolist/edit                {id, field, value}            one cell
    POST /api/projects/{site}/{input}/iolist/accept              {ids?} or {band}              confirm rows
    POST /api/projects/{site}/{input}/iolist/delete              {ids}
    POST /api/projects/{site}/{input}/iolist/add                 {unit, brick_class, io, label?, name?, units?, why?}
    POST /api/projects/{site}/{input}/iolist/profile             {profile}: the controller count before and after
    POST /api/projects/{site}/{input}/iolist/contractor          {contractor}
    GET  /api/projects/{site}/{input}/iolist/asks                "Save this as a rule?" waiting for the signed-in person
    POST /api/projects/{site}/{input}/iolist/asks/{pid}          {choice: project|contractor|everywhere|no|…}
    GET  /api/projects/{site}/{input}/iolist/outputs             each output and its count of unconfirmed facts
    GET  /api/projects/{site}/{input}/iolist/download/{kind}     one output file

Every edit is stored method=human with the signed-in person, journaled for people who agreed to be recorded, and
answers with the asks it raised (an edit made twice: "Save this as a rule?").
"""
from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, Field

from .. import curator
from ..db.store import Store
from ..iolist import outputs as out
from ..iolist import project as io
from ..iolist.kb import IO_TYPES, default_kb
from ..iolist.score import BANDS
from .auth import User, current_user
from .deps import knowledge_model, project_id, store

router = APIRouter(prefix="/api/projects", tags=["iolist"])


class Build(BaseModel):
    mode: Literal["estimate", "as_built"] = "estimate"
    profile: str | None = None
    use_ai: bool = True


class Edit(BaseModel):
    id: str
    field: str
    value: Any


class Accept(BaseModel):
    ids: list[str] = Field(default_factory=list)
    band: str | None = None


class Ids(BaseModel):
    ids: list[str]


class Add(BaseModel):
    unit: str
    brick_class: str
    io: str = "AV"
    label: str | None = None
    name: str | None = None
    units: str = ""
    why: str | None = None


class Profile(BaseModel):
    profile: str


class Contractor(BaseModel):
    contractor: str


class Choice(BaseModel):
    choice: str


def _view(doc: dict | None) -> dict:
    kb = default_kb()
    meta = {"profiles": [{"id": p["id"], "label": p.get("label", p["id"])} for p in kb.plan["profiles"]],
            "bands": [b[2] for b in BANDS], "io_types": list(IO_TYPES), "editable": list(io.EDITABLE)}
    if doc is None:
        return {"doc": None, **meta}
    slim = {k: v for k, v in doc.items() if k != "docs_text"}
    return {"doc": slim, "analytics": io.analytics(doc), "outputs": out.listing(doc), **meta}


def _run(fn, *a, **kw) -> dict:
    try:
        return fn(*a, **kw)
    except io.IOListError as e:
        raise HTTPException(422, str(e)) from e


def _result(r: dict) -> dict:
    return {**_view(r["doc"]), "asks": r.get("asks") or [],
            **{k: r[k] for k in ("changed", "before", "after") if k in r}}


@router.get("/{site}/{input}/iolist")
def get_schedule(site: str, input: str) -> dict:
    return _view(io.load(project_id(site, input)))


@router.post("/{site}/{input}/iolist/build")
def build(site: str, input: str, b: Build, s: Store = Depends(store)) -> dict:
    p = project_id(site, input)
    if b.profile and b.profile not in default_kb().profile_ids:
        raise HTTPException(422, f"No profile set {b.profile}")
    doc = _run(io.build, p, mode=b.mode, profile=b.profile, use_ai=b.use_ai, store=s)
    return _view(doc)


@router.post("/{site}/{input}/iolist/edit")
def edit(site: str, input: str, e: Edit, s: Store = Depends(store), user: User = Depends(current_user)) -> dict:
    return _result(_run(io.edit, project_id(site, input), e.id, e.field, e.value, person=user.email, store=s,
                        km=knowledge_model()))


@router.post("/{site}/{input}/iolist/accept")
def accept(site: str, input: str, a: Accept, s: Store = Depends(store), user: User = Depends(current_user)) -> dict:
    if not a.ids and not a.band:
        raise HTTPException(422, "Name the rows or a band.")
    return _result(_run(io.accept, project_id(site, input), ids=a.ids or None, band=a.band, person=user.email,
                        store=s, km=knowledge_model()))


@router.post("/{site}/{input}/iolist/delete")
def delete(site: str, input: str, d: Ids, s: Store = Depends(store), user: User = Depends(current_user)) -> dict:
    return _result(_run(io.delete, project_id(site, input), d.ids, person=user.email, store=s, km=knowledge_model()))


@router.post("/{site}/{input}/iolist/add")
def add(site: str, input: str, a: Add, s: Store = Depends(store), user: User = Depends(current_user)) -> dict:
    if a.io not in IO_TYPES:
        raise HTTPException(422, f"io must be one of {', '.join(IO_TYPES)}")
    return _result(_run(io.add, project_id(site, input), a.unit, a.model_dump(exclude={"unit"}), person=user.email,
                        store=s, km=knowledge_model()))


@router.post("/{site}/{input}/iolist/profile")
def profile(site: str, input: str, b: Profile, s: Store = Depends(store), user: User = Depends(current_user)) -> dict:
    return _result(_run(io.set_profile, project_id(site, input), b.profile, person=user.email, store=s,
                        km=knowledge_model()))


@router.post("/{site}/{input}/iolist/contractor")
def contractor(site: str, input: str, b: Contractor, s: Store = Depends(store),
               user: User = Depends(current_user)) -> dict:
    if not b.contractor.strip():
        raise HTTPException(422, "Name the contractor.")
    return _result(_run(io.set_contractor, project_id(site, input), b.contractor, person=user.email, store=s,
                        km=knowledge_model()))


@router.get("/{site}/{input}/iolist/asks")
def asks(site: str, input: str, s: Store = Depends(store), user: User = Depends(current_user)) -> dict:
    p = project_id(site, input)
    return {"asks": [a for a in curator.asks(s, p, user.email)
                     if (a["payload"].get("entry") or {}).get("area") == "io_plan"]}


@router.post("/{site}/{input}/iolist/asks/{pid}")
def answer(site: str, input: str, pid: str, c: Choice, s: Store = Depends(store),
           user: User = Depends(current_user)) -> dict:
    try:
        return {"proposal": curator.answer(s, knowledge_model(), pid, user.email, c.choice)}
    except KeyError as e:
        raise HTTPException(404, str(e)) from e
    except ValueError as e:   # saving for everywhere was refused by the dev-set check: say why
        raise HTTPException(422, str(e)) from e


@router.get("/{site}/{input}/iolist/outputs")
def outputs(site: str, input: str) -> dict:
    return {"outputs": _run(out.outputs, project_id(site, input), write=False)}


@router.get("/{site}/{input}/iolist/download/{kind}")
def download(site: str, input: str, kind: str) -> Response:
    doc = io.load(project_id(site, input))
    if doc is None:
        raise HTTPException(404, "No point schedule yet.")
    if kind not in out.FILES:
        raise HTTPException(404, f"No output {kind}")
    name, data, ctype = out.render(doc, kind)
    return Response(data, media_type=ctype, headers={"Content-Disposition": f'attachment; filename="{name}"'})
