"""Where each item of a project was read, opened at the exact page and place (the source panel in every project page).

    GET /api/projects/{site}/{input}/source?ref=             what `ref` was read from: its file, page (from 1), sheet,
                                                              box (PDF points), the page sizes to draw, the section's
                                                              text for a sequence, the other documents that state it
    GET /api/projects/{site}/{input}/source/page.jpg?file=&page=&width=   one page as an image (page from 0)
    GET /api/projects/{site}/{input}/source/file?file=       the file itself
    GET /api/projects/{site}/{input}/source/rows?file=       a table export's rows (the BMS CSV)

`ref` is anything the app links (a whole document opens as src:<name>#p1): a node id (eq:, pt:, loc:, ctrl:), a relation (rel:src|rel|dst), a sequence or one
of its sections (seq:id, seq:id/B), a reader's issue (issue:), or a page citation (src:file#p3). It is resolved by the
agent's own `source_page` (agent_tools.py), so a chat citation, a tree node and a twin unit open the same page with the
same box. The box is the one the setup's reader saw the fact in; when there is none, where its name is on the page.

Read only.
"""
from __future__ import annotations

import mimetypes
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse

from .. import library
from ..db.store import Store
from .deps import graph_tools, project_id, require_project, store
from .setup_views import _csv, _jpeg, _pages_cached

router = APIRouter(prefix="/api/projects", tags=["sources"])


def _doc_path(tools, file: str) -> Path | None:
    """A document the readers saw (docs.path), else one of the project's documents by name (library.py)."""
    path = tools.docs.path(file)
    if path is None or not path.is_file():
        name = Path(file).name
        d = next((d for d in library.documents(tools.project) if d.name == name), None)
        path = d.path if d is not None else None
    return path if path is not None and path.is_file() else None


def _path(tools, file: str) -> Path:
    path = _doc_path(tools, file)
    if path is None:
        raise HTTPException(404, f"{file} is not on this server")
    return path


@router.get("/{site}/{input}/source")
def source(site: str, input: str, ref: str, request: Request, s: Store = Depends(store)) -> dict:
    p = require_project(s, project_id(site, input))
    tools = graph_tools(request, s, p)
    try:
        out = dict(tools.source_page(ref))
    except KeyError as e:
        raise HTTPException(404, str(e.args[0]) if e.args else "not found") from e
    node = tools.tree.by_id.get(ref)
    plain = ref[4:].replace("#p", ", page ").replace("#r", ", row ") if ref.startswith("src:") else ref
    out["label"] = node.label if node is not None else out.get("of") or plain
    out["kind"] = node.kind if node is not None else ref.split(":", 1)[0]
    file = out.get("file")
    path = _doc_path(tools, file) if file else None
    out["found"] = bool(path and path.is_file())
    out["ext"] = path.suffix.lower().lstrip(".") if path else None
    if out["found"] and out["ext"] == "pdf":
        out["pages"] = list(_pages_cached(str(path), str(path.stat().st_mtime)))
    # every box the citation collected (a sequence's sections, the node's own box), on its page
    issued = tools.issued.get(out.get("cite") or "", {})
    boxes = [b for b in issued.get("boxes", []) if b]
    if out.get("bbox") and out["bbox"] not in boxes:
        boxes.insert(0, out["bbox"])
    out["boxes"] = boxes
    return out


@router.get("/{site}/{input}/source/page.jpg")
def source_page(site: str, input: str, file: str, request: Request, page: int = 0, width: int = 1400,
                s: Store = Depends(store)):
    tools = graph_tools(request, s, require_project(s, project_id(site, input)))
    return _jpeg(_path(tools, file), page, width)


@router.get("/{site}/{input}/source/file")
def source_file(site: str, input: str, file: str, request: Request, s: Store = Depends(store)):
    path = _path(graph_tools(request, s, require_project(s, project_id(site, input))), file)
    return FileResponse(path, media_type=mimetypes.guess_type(path.name)[0] or "application/octet-stream",
                        filename=path.name, content_disposition_type="inline")


@router.get("/{site}/{input}/source/rows")
def source_rows(site: str, input: str, file: str, request: Request, s: Store = Depends(store)) -> dict:
    path = _path(graph_tools(request, s, require_project(s, project_id(site, input))), file)
    if path.suffix.lower() not in (".csv", ".txt"):
        raise HTTPException(422, "Only a table export has rows.")
    return _csv(path)
