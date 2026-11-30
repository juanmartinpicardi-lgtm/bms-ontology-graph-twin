"""Niagara (D8): the package for a new station, and tags written back into a copy of an existing one (niagara/).

    GET  /api/projects/{site}/{input}/niagara                         the package's summary and checks, the site's
                                                                       stations, the write-back log
    POST /api/projects/{site}/{input}/niagara/stations                 upload an existing station (.bog, .ntpl, .xml):
                                                                       kept as the original, its points mapped for review
    POST /api/projects/{site}/{input}/niagara/stations/example         {which}: register a stand-in station to try it
    GET  /api/projects/{site}/{input}/niagara/stations/{name}/preview  the diff a write would make (writes nothing)
    POST /api/projects/{site}/{input}/niagara/stations/{name}/apply    {hash, confirm: true}: write the previewed tags
                                                                       into the copy, logged with the signed-in person
    POST /api/projects/{site}/{input}/niagara/stations/{name}/undo     {write_id}: put the copy back, logged
    GET  /api/projects/{site}/{input}/niagara/stations/{name}/download ?which=copy|original
    GET  /api/projects/{site}/{input}/niagara/history                  every write and undo, with what was sent

The app never writes on its own initiative: apply needs the hash of a preview the person saw and `confirm: true`, and
only ever writes into the station's copy. Each write and undo is also in the person's journal (D5), when recording.
"""
from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel

from .. import memory_hooks
from ..db.store import Store
from ..iolist.project import load
from ..niagara import bog, fixtures, package
from ..niagara import writeback as wb
from .auth import User, current_user
from .deps import ROOT, knowledge_model, project_id, store

router = APIRouter(prefix="/api/projects", tags=["niagara"])

EXAMPLES = {
    "troop_d_owner": ("Troop D owner's station (stand-in, from the BMS export)",
                      lambda: fixtures.from_bms_export(ROOT / "test_packages/troop_d/5_bms_export.csv")),
    "nhaystack_simple": ("nhaystack_simple (a real Niagara 4 station template, data/raw/niagara)",
                         lambda: (ROOT / "data/raw/niagara/nhaystack/templates/nhaystack_simple.ntpl").read_bytes()),
}


class Apply(BaseModel):
    hash: str
    confirm: bool = False


class Undo(BaseModel):
    write_id: str


class Example(BaseModel):
    which: str = "troop_d_owner"


def _err(e: Exception) -> HTTPException:
    return HTTPException(409 if isinstance(e, wb.WriteBackError) else 400, str(e))


def _journal(s: Store, user: User, project: str, summary: str, action: str, detail: dict) -> None:
    try:
        memory_hooks.action(s, "niagara", user.email, summary, project=project, action=action, detail=detail)
    except Exception:  # noqa: BLE001 - the journal never blocks the write-back log, which is the record that counts
        pass


def _package_summary(project: str) -> dict | None:
    doc = load(project)
    if not doc:
        return None
    pk = package.build(doc, knowledge_model())
    st = pk["station"]
    return {"points": len(st.rows), "equipment": len(st.equipment), "devices": len(st.devices),
            "trunks": sorted({d["trunk"] for d in st.devices}), "left_out": len(st.left_out),
            "unconfirmed": pk["unconfirmed"], "total": pk["total"], "checks": pk["checks"], "notes": pk["notes"],
            "histories": sum(bool(r["history"]) for r in st.rows), "alarms": sum(bool(r["alarm"]) for r in st.rows)}


@router.get("/{site}/{input}/niagara")
def page(site: str, input: str, s: Store = Depends(store)) -> dict:
    return {"package": _package_summary(project_id(site, input)), "stations": wb.stations(site),
            "history": wb.history(s, site), "examples": [{"id": k, "label": v[0]} for k, v in EXAMPLES.items()]}


def _register(s: Store, user: User, site: str, input: str, name: str, data: bytes, source: str) -> dict:
    try:
        rec = wb.register(s, knowledge_model(), site, name, data, person=user.email, source=source)
    except (wb.WriteBackError, bog.BogError) as e:
        raise _err(e) from e
    _journal(s, user, project_id(site, input), f"Added the station {rec['name']} ({rec['points']} points) for "
             f"write-back", "niagara_register", {"station": rec["name"], "points": rec["points"]})
    return rec


@router.post("/{site}/{input}/niagara/stations")
async def upload(site: str, input: str, files: list[UploadFile] = File(...), s: Store = Depends(store),
                 user: User = Depends(current_user)) -> dict:
    if len(files) != 1:
        raise HTTPException(400, "upload one station file at a time")
    data = await files[0].read()
    return _register(s, user, site, input, Path(files[0].filename or "station.bog").name, data, "upload")


@router.post("/{site}/{input}/niagara/stations/example")
def example(site: str, input: str, e: Example, s: Store = Depends(store), user: User = Depends(current_user)) -> dict:
    if e.which not in EXAMPLES:
        raise HTTPException(404, f"no example {e.which!r}")
    return _register(s, user, site, input, f"{e.which}.bog", EXAMPLES[e.which][1](), f"example: {EXAMPLES[e.which][0]}")


@router.get("/{site}/{input}/niagara/stations/{name}/preview")
def preview(site: str, input: str, name: str, s: Store = Depends(store)) -> dict:
    try:
        return wb.preview(s, knowledge_model(), site, name)
    except (wb.WriteBackError, bog.BogError) as e:
        raise _err(e) from e


@router.post("/{site}/{input}/niagara/stations/{name}/apply")
def apply(site: str, input: str, name: str, a: Apply, s: Store = Depends(store),
          user: User = Depends(current_user)) -> dict:
    if not a.confirm:
        raise HTTPException(400, "a write-back needs confirm: true from the person who saw the preview")
    try:
        w = wb.apply(s, knowledge_model(), site, name, a.hash, person=user.email)
    except (wb.WriteBackError, bog.BogError) as e:
        raise _err(e) from e
    _journal(s, user, project_id(site, input), f"Wrote {w['changes']} tags into the copy of {name}",
             "niagara_write", {"write": w["id"], "station": name, "changes": w["changes"], "target": w["target"]})
    return w


@router.post("/{site}/{input}/niagara/stations/{name}/undo")
def undo(site: str, input: str, name: str, u: Undo, s: Store = Depends(store),
         user: User = Depends(current_user)) -> dict:
    try:
        w = wb.undo(s, site, name, u.write_id, person=user.email)
    except wb.WriteBackError as e:
        raise _err(e) from e
    _journal(s, user, project_id(site, input), f"Undid write {u.write_id} on the copy of {name}", "niagara_undo",
             {"undo": w["id"], "undoes": u.write_id, "station": name})
    return w


@router.get("/{site}/{input}/niagara/stations/{name}/download")
def download(site: str, input: str, name: str, which: str = "copy") -> Response:
    try:
        data = wb.copy(site, name) if which == "copy" else wb.original(site, name)
    except wb.WriteBackError as e:
        raise _err(e) from e
    if data is None:
        raise HTTPException(404, "no copy yet: nothing has been written")
    fname = f"{wb.station_slug(name)}{'_tagged_copy' if which == 'copy' else ''}.bog"
    return Response(data, media_type="application/octet-stream",
                    headers={"content-disposition": f'attachment; filename="{fname}"'})


@router.get("/{site}/{input}/niagara/history")
def history(site: str, input: str, s: Store = Depends(store)) -> list[dict]:
    return wb.history(s, site, with_sent=True)
