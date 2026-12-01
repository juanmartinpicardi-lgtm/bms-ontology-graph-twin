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
    GET  /api/projects/{site}/{input}/niagara/steps34                  step 3 (wiresheet logic) and step 4 (graphics):
                                                                       per unit, with the checks
    GET  /api/projects/{site}/{input}/niagara/steps34/units/{tag}      one unit's blocks with the facts and citations
                                                                       they came from, its links and graphic bindings
    GET  /api/projects/{site}/{input}/niagara/graphics/{file}          a unit's HTML5 page (<unit>.html) or Px (.px)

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


_STEPS34: dict = {}


def _steps34(site: str, project: str) -> dict | None:
    """Steps 3 and 4 on the project's station, built once per state of its I/O plan and guided setup."""
    import hashlib
    import json

    from ..niagara import d12
    from ..niagara import graphics as G
    from ..niagara import wiresheet as W
    from ..outputs.state import _intake_state
    doc = load(project)
    if not doc:
        return None
    p = _intake_state(site)
    key = (project, hashlib.sha1(json.dumps(doc, sort_keys=True, default=str).encode()).hexdigest(),
           hashlib.sha1(p.read_bytes()).hexdigest() if p.is_file() else "none")
    if key not in _STEPS34:
        km = knowledge_model()
        host = d12.host_of(project, km, doc)
        targets, notes = d12.logic_targets(site, host)
        lg = W.build(host, targets, km)
        gx = G.build(host, km, lg["bog"])
        _STEPS34.clear()  # one project's at a time: the logic of a big station is a few MB
        _STEPS34[key] = {"logic": lg, "graphics": gx, "host": host, "notes": notes + list(lg["plan"].notes)}
    return _STEPS34[key]


def _unit_row(u: dict) -> dict:
    return {"tag": u["tag"], "system": u["system"], "sequence": u.get("sequence") or "", "status": u["status"],
            "blocks": len(u["blocks"]), "open_inputs": len(u["open_inputs"]),
            "not_generated": len(u["not_generated"]), "proposed": sum(b["status"] != "confirmed" for b in u["blocks"])}


@router.get("/{site}/{input}/niagara/steps34")
def steps34(site: str, input: str) -> dict:
    """Step 3's logic and step 4's graphics: per unit, with the checks (summary; a unit's detail below)."""
    r = _steps34(site, project_id(site, input))
    if r is None:
        return {"ready": False, "why": "no point schedule yet: build it on the Point schedule page"}
    lg, gx = r["logic"], r["graphics"]
    return {"ready": True, "notes": r["notes"], "built_from": lg["map"]["built_from"],
            "logic": {"summary": lg["summary"], "checks": lg["checks"], "units": [_unit_row(u) for u in
                                                                                    lg["map"]["units"]]},
            "graphics": {"summary": gx["summary"], "checks": gx["checks"],
                         "units": [{k: u[k] for k in ("unit", "file", "class", "template", "points", "parts", "qa",
                                                      "proposed")} for u in gx["units"]]}}


@router.get("/{site}/{input}/niagara/steps34/units/{tag}")
def steps34_unit(site: str, input: str, tag: str) -> dict:
    """One unit's logic: every block with the facts it came from (text, value, source, citation), its links, the
    inputs left open and the facts not turned into blocks; and its graphic's bindings."""
    r = _steps34(site, project_id(site, input))
    if r is None:
        raise HTTPException(404, "no point schedule yet")
    lg, gx = r["logic"], r["graphics"]
    u = next((x for x in lg["map"]["units"] if x["tag"] == tag), None)
    g = [x for x in gx["units"] if x["unit"] == tag]
    if u is None and not g:
        raise HTTPException(404, f"no unit {tag!r} in the logic or the graphics")
    out: dict = {"tag": tag, "logic": None, "graphics": g,
                 "bindings": [b for b in gx["rows"] if b["unit"] == tag]}
    if u is not None:
        paths = {b["path"] for b in u["blocks"]}
        out["logic"] = _unit_row(u) | {
            "folder": u["folder"], "facts": u["facts"], "open_inputs": u["open_inputs"],
            "not_generated": u["not_generated"], "outputs_not_linked": u["outputs_not_linked"],
            "blocks": u["blocks"],
            "links": [lk for lk in lg["map"]["links"] if lk["to"] in paths or lk["from"] in paths]}
    return out


@router.get("/{site}/{input}/niagara/graphics/{file}")
def graphic(site: str, input: str, file: str, theme: str = "light") -> Response:
    """A unit's HTML5 page (html/<file>.html) or Px file (px/<file>.px), as step 4 writes it. `theme=dark` redraws the
    HTML page in the app's dark theme for the in-page preview (the file for the station stays light)."""
    from ..equipment_view import load_anchors
    from ..niagara import graphics as G
    r = _steps34(site, project_id(site, input))
    if r is None:
        raise HTTPException(404, "no point schedule yet")
    stem, _, ext = file.rpartition(".")
    data = r["graphics"]["files"].get(f"{ext}/{stem}.{ext}") if ext in ("html", "px") else None
    if data is None:
        raise HTTPException(404, f"no graphic {file!r}")
    if ext == "html" and theme == "dark":
        g = next(u for u in r["graphics"]["units"] if u["file"] == stem)
        host = r["host"]
        u = next(x for x in host.units if x.path == g["path"])
        d, _ = G.drawing(u, knowledge_model(), load_anchors(), host.name)
        rows = [b for b in r["graphics"]["rows"] if b["graphic"] == f"px/{stem}.px"]
        data = G.to_html(d, u, host.name, rows, theme="dark").encode("utf-8")
    return Response(data, media_type="text/html; charset=utf-8" if ext == "html" else "application/xml")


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
