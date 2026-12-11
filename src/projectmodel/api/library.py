"""The equipment library in the React app (F1): what we know about each make and model, the representative stand-ins,
and the controller profiles (equipment_library/api.py does the work; this only carries it).

    GET  /api/library                          every entry and every controller (a row each), the filters with their
                                               counts, and the counts the page shows on top
    GET  /api/library/entries/{id}             one entry: its head, documents (with pages, and sorted into the
                                               slots every item has), protocols, point list, and whether it is drawn
    GET  /api/library/entries/{id}/view        the entry's 3D drawing (the equipment viewer page, data inlined)
    GET  /api/library/entries/{id}/logic       the entry's typical control logic as a wiresheet bound to its own
                                               point list (equipment_library/logic.py), or why there is none
    POST /api/library/entries/{id}/documents   {type, title, url, note?}: a person attaches a document link
    GET  /api/library/controllers/{id}         one controller: inputs and outputs with their pages, its documents
    POST /api/library/controllers/{id}/documents   the same, for a controller
    POST /api/library/entries/{id}/review      {decision: approved|rejected, why?}: a person approves or rejects a
                                               proposed entry. The signed-in person is who decides (method human);
                                               the library is checked again before the change is kept, and the
                                               decision goes in the person's journal (memory_hooks.action, D5)
    GET  /api/library/controllers              inputs and outputs of controllers and I/O modules, from their datasheets
    GET  /api/library/pictures/{key}           an item's picture (WebP, transparent): an illustration drawn by Nano
                                               Banana 3 and checked by a second model, never evidence
                                               (equipment_library/pictures.py). key: entry id, or c--<controller id>
    GET  /api/library/entries/{id}/fixes       the Fixes tab: alarms and fault finding read from the entry's service and
                                               installation documents, each row with its document and page, or what
                                               is missing (equipment_library/fixes.py)
    POST /api/library/entries/{id}/fixes/review   {decision: approved|rejected, why?}: a person confirms the fixes
    GET  /api/library/entries/{id}/documents/{doc}/file        a read document's PDF (open it at a page with #page=N)
    GET  /api/library/controllers/{id}/documents/{doc}/file    the same, for a controller

A machine proposes an entry; nothing here approves one on its own.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse, HTMLResponse, Response
from pydantic import BaseModel

from .. import memory_hooks
from ..db.store import Store
from ..equipment_library import api as lib
from ..equipment_library import pictures
from ..equipment_library import fixes as lib_fixes
from ..equipment_library import workspace
from ..equipment_library.catalog import LIBRARY_DIR, LibraryError, load_entry
from .auth import User, current_user
from .deps import knowledge_model, store

router = APIRouter(prefix="/api/library", tags=["library"])

LIBRARY = LIBRARY_DIR  # tests point this at a copy


class Review(BaseModel):
    decision: str
    why: str = ""


class NewDocument(BaseModel):
    type: str
    title: str
    url: str
    note: str = ""


def _entries() -> list[dict]:
    return workspace.rows(LIBRARY, km=knowledge_model())["entries"]


def _known(entry_id: str) -> str:
    if entry_id not in {r["id"] for r in _entries()}:
        raise HTTPException(404, f"No library entry {entry_id}")
    return entry_id


@router.get("")
def entries() -> dict:
    both = workspace.rows(LIBRARY, km=knowledge_model())
    rows, ctl = both["entries"], both["controllers"]
    items = rows + ctl
    kept = pictures.index(LIBRARY)
    for r in items:
        r["picture"] = pictures.key_of(r["kind"], r["id"]) in kept
    return {"entries": rows, "controllers": ctl, "facets": workspace.facets(items),
            "slots": [{"key": s["key"], "label": s["label"]} for s in workspace.DOC_SLOTS],
            "doc_types": [{"value": t, "label": workspace.TYPE_LABELS[t], "slot": workspace.SLOT_OF[t]}
                          for t in workspace.DOC_TYPES],
            "counts": {
                "models": sum(r["kind"] == "model" for r in rows),
                "with_point_list": sum(bool(r["point_list"]) for r in rows),
                "waiting": sum(r["status"] == "proposed" for r in rows),
                "stand_ins_waiting": sum(r["kind"] == "representative" and r["status"] == "proposed" for r in rows),
                "controllers": len(ctl), "with_documents": sum(r["documents"] > 0 for r in items),
                "documents": sum(r["documents"] for r in items), "drawn": sum(r["graphic"] for r in rows),
                "pictured": sum(r["picture"] for r in items)}}


def _picture(kind: str, item_id: str) -> dict | None:
    """The item's picture as the page shows it: where to get it and how it was made, or None."""
    key = pictures.key_of(kind, item_id)
    row = pictures.index(LIBRARY).get(key)
    return {**row, "key": key, "url": f"/api/library/pictures/{key}"} if row else None


def _detail(entry_id: str) -> dict:
    d = lib.entry(entry_id, LIBRARY)
    e = load_entry(LIBRARY / "entries" / entry_id)
    d["entry"]["type_label"] = workspace.family_label(e.family)
    d["documents"] = [workspace._doc(x) for x in d["documents"]]
    for x in d["documents"]:
        if x["read"] and x.get("local_path"):
            x["file"] = f"/api/library/entries/{entry_id}/documents/{x['id']}/file"
    d["slots"] = workspace.slots(d["documents"], e.kind)
    d["graphic"] = workspace.graphic_summary(e, knowledge_model())
    d["picture"] = _picture(e.kind, entry_id)
    return d


@router.get("/entries/{entry_id}")
def entry(entry_id: str) -> dict:
    return _detail(_known(entry_id))


@router.get("/entries/{entry_id}/view", response_class=HTMLResponse)
def view(entry_id: str, theme: str = "dark") -> HTMLResponse:
    """The entry's 3D drawing: the equipment viewer page (app/equipment3d.html, as a project's units use it) with
    the entry's payload inlined. The React app puts it in a frame and drives it over postMessage."""
    import time

    from ..equipment_view import render_html
    e = load_entry(LIBRARY / "entries" / _known(entry_id))
    try:
        payload = workspace.graphic_payload(e, knowledge_model())
    except ValueError as err:
        raise HTTPException(404, str(err)) from err
    payload["sim"] = {"scenario": "normal", "started": time.time()}
    return HTMLResponse(render_html(payload, theme if theme in ("light", "dark") else None),
                        headers={"Cache-Control": "no-store"})


@router.get("/entries/{entry_id}/logic")
def logic(entry_id: str) -> dict:
    """The Logic tab: inputs, blocks and outputs, each bound to the entry's points or marked missing, each cited."""
    from ..equipment_library import logic as wiresheet
    e = load_entry(LIBRARY / "entries" / _known(entry_id))
    try:
        return wiresheet.logic_payload(e, knowledge_model(), LIBRARY)
    except wiresheet.LogicError as err:
        raise HTTPException(422, str(err)) from err


def _attached(s: Store, user: User, what: str, target: str, d: dict, file: str) -> dict:
    res = memory_hooks.action(
        s, "review", user.email, f"Attached a document to {what} {target}: {d['title']}",
        action="library_document_attached",
        detail={"target": target, "document": d["id"], "type": d["type"], "url": d["url"], "method": "human",
                "file": file})
    return {"episode": res["episode"], "asks": res["asks"]}


@router.post("/entries/{entry_id}/documents")
def attach(entry_id: str, b: NewDocument, s: Store = Depends(store), user: User = Depends(current_user)) -> dict:
    _known(entry_id)
    try:
        d = workspace.attach(entry_id, b.type, b.title, b.url, user.email, b.note, LIBRARY, km=knowledge_model())
    except (ValueError, LibraryError) as e:
        raise HTTPException(422, str(e)) from e
    return {**_detail(entry_id), **_attached(s, user, "library entry", entry_id, d,
                                             f"library/entries/{entry_id}/documents.yaml")}


@router.post("/entries/{entry_id}/review")
def review(entry_id: str, r: Review, s: Store = Depends(store), user: User = Depends(current_user)) -> dict:
    if r.decision not in ("approved", "rejected"):
        raise HTTPException(422, "decision must be approved or rejected")
    before = lib.entry(_known(entry_id), LIBRARY)["entry"]
    if before["status"] != "proposed":
        raise HTTPException(409, f"{entry_id} is already {before['status']}")
    try:
        d = lib.review(entry_id, r.decision, user.email, r.why.strip(), LIBRARY, km=knowledge_model())
    except (ValueError, LibraryError) as e:
        raise HTTPException(422, str(e)) from e
    verb = "Approved" if r.decision == "approved" else "Rejected"
    res = memory_hooks.action(
        s, "review", user.email, f"{verb} library entry {entry_id} ({before['model_family']})",
        action=f"library_{r.decision}",
        detail={"entry": entry_id, "decision": r.decision, "why": r.why.strip(), "method": "human",
                "was": before["status"], "file": f"library/entries/{entry_id}/entry.yaml"})
    return {**d, "episode": res["episode"], "asks": res["asks"]}


@router.get("/controllers")
def controllers() -> dict:
    return {"controllers": lib.controllers(km=knowledge_model())}


@router.get("/controllers/{controller_id}")
def controller(controller_id: str) -> dict:
    try:
        d = workspace.controller(controller_id, LIBRARY, km=knowledge_model())
    except KeyError as e:
        raise HTTPException(404, f"No controller {controller_id}") from e
    return {**_with_files(d, controller_id), "picture": _picture("controller", controller_id)}


@router.get("/pictures/{key}")
def picture(key: str) -> FileResponse:
    f = pictures.picture_path(key, LIBRARY)
    if f is None:
        raise HTTPException(404, f"No picture {key}")
    return FileResponse(f, media_type="image/webp", headers={"Cache-Control": "public, max-age=86400"})


def _with_files(d: dict, controller_id: str) -> dict:
    """A read document opens from the library's copy: its file address, in the list and in every slot."""
    for x in [*d["documents"], *(y for s in d["slots"] for y in s["documents"])]:
        if x.get("read") and x.get("local_path"):
            x["file"] = f"/api/library/controllers/{controller_id}/documents/{x['id']}/file"
    return d


@router.post("/controllers/{controller_id}/documents")
def attach_to_controller(controller_id: str, b: NewDocument, s: Store = Depends(store),
                         user: User = Depends(current_user)) -> dict:
    try:
        d = workspace.attach_to_controller(controller_id, b.type, b.title, b.url, user.email, b.note, LIBRARY,
                                           km=knowledge_model())
    except KeyError as e:
        raise HTTPException(404, f"No controller {controller_id}") from e
    except (ValueError, LibraryError) as e:
        raise HTTPException(422, str(e)) from e
    return {**_with_files(workspace.controller(controller_id, LIBRARY, km=knowledge_model()), controller_id),
            **_attached(s, user, "controller", controller_id, d, f"library/{workspace.ATTACHED}")}


# ---------------------------------------------------------------------- the Fixes tab


@router.get("/entries/{entry_id}/fixes")
def entry_fixes(entry_id: str) -> dict:
    return lib_fixes.view(_known(entry_id), LIBRARY)


@router.post("/entries/{entry_id}/fixes/review")
def review_fixes(entry_id: str, r: Review, s: Store = Depends(store), user: User = Depends(current_user)) -> dict:
    """A person confirms (approved) or rejects what the reader proposed for the Fixes tab. Kept with who and when."""
    import time
    if r.decision not in ("approved", "rejected"):
        raise HTTPException(422, "decision must be approved or rejected")
    data = lib_fixes.load(_known(entry_id), LIBRARY)
    if not data or not data.get("fixes"):
        raise HTTPException(404, f"{entry_id} has no fixes read yet")
    if data.get("status") != "proposed":
        raise HTTPException(409, f"the fixes of {entry_id} are already {data.get('status')}")
    day = time.strftime("%Y-%m-%d")
    data["status"] = r.decision
    data["approved_by"] = f"{user.email} ({day})" if r.decision == "approved" else None
    data.setdefault("decisions", []).append({"decision": r.decision, "by": user.email, "method": "human",
                                             "date": day, "why": r.why.strip()})
    lib_fixes.write(data, LIBRARY)
    memory_hooks.action(s, "review", user.email, f"{r.decision.title()} the fixes of library entry {entry_id}",
                        action=f"library_fixes_{r.decision}",
                        detail={"entry": entry_id, "decision": r.decision, "why": r.why.strip(), "method": "human",
                                "file": f"library/entries/{entry_id}/{lib_fixes.FILE}"})
    return lib_fixes.view(entry_id, LIBRARY)


# ---------------------------------------------------------------------- a read document's file


def _pdf(local_path: str | None) -> Response:
    """The PDF the reader fetched: from this disk, else from the app's bucket (data/ is mirrored there, db/blobs.py)."""
    from ..db.blobs import DATA, get_blobs
    if not local_path or not local_path.startswith("data/library/oem/"):
        raise HTTPException(404, "The library has not read this document: it is a link only")
    key = local_path.removeprefix("data/")
    p = DATA / key
    body = p.read_bytes() if p.is_file() else get_blobs().get(key)
    if body is None:
        raise HTTPException(404, "The document's file is not on this server")
    return Response(body, media_type="application/pdf", headers={
        "Content-Disposition": f'inline; filename="{p.name}"', "Cache-Control": "private, max-age=86400"})


@router.get("/entries/{entry_id}/documents/{doc_id}/file")
def entry_document_file(entry_id: str, doc_id: str) -> Response:
    e = load_entry(LIBRARY / "entries" / _known(entry_id))
    d = next((x for x in e.documents if x.id == doc_id), None)
    if d is None:
        raise HTTPException(404, f"{entry_id} has no document {doc_id}")
    return _pdf(d.local_path)


@router.get("/controllers/{controller_id}/documents/{doc_id}/file")
def controller_document_file(controller_id: str, doc_id: str) -> Response:
    from ..equipment_library.controllers import load_controllers
    p = load_controllers(km=knowledge_model()).get(controller_id)
    if p is None:
        raise HTTPException(404, f"No controller {controller_id}")
    d = next((x for x in workspace.controller_documents(p, LIBRARY) if x["id"] == doc_id), None)
    if d is None:
        raise HTTPException(404, f"{controller_id} has no document {doc_id}")
    return _pdf(d.get("local_path"))
