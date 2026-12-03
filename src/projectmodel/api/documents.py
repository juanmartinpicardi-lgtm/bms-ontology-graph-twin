"""A project's documents (library.py): the files the setup read, the rest of the example set a building was started
from, files added by people, the tribal knowledge (interviews, dropped notes and the document written from them),
and the raw sources.

    GET    /api/projects/{site}/{input}/documents                     the list, by category
    GET    /api/projects/{site}/{input}/documents/file?id=            the file itself (inline: a PDF opens in the browser)
    GET    /api/projects/{site}/{input}/documents/page.png?id=&page=  one page of a PDF as an image (citations)
    POST   /api/projects/{site}/{input}/documents                     add files (multipart), category optional
    PATCH  /api/projects/{site}/{input}/documents?id=                 {category}
    PUT    /api/projects/{site}/{input}/documents?id=                 replace with a new version (multipart `file`): a
                                                                       setup file's step is read again
    GET    /api/projects/{site}/{input}/documents/digest?id=          what a model said the document is, when asked
    POST   /api/projects/{site}/{input}/documents/digest?id=          ask it: title, summary, equipment named, what it
                                                                       can feed, its category (file_ai.digest)
    DELETE /api/projects/{site}/{input}/documents?id=                 remove (a setup file: its step is read again)

Raw sources are read-only (CLAUDE.md §8), and so are an example's documents not read yet and what the app writes. A change a person makes (category, replace, delete) goes in their journal
through the memory hook (memory_hooks.action, D5). Added files go to Cloud Storage when a bucket is set (db/blobs.py).
"""
from __future__ import annotations

import mimetypes

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel

from .. import library, memory_hooks
from ..db.blobs import get_blobs
from ..db.store import Store
from .auth import User, current_user
from .deps import changed, project_id, require_project, store

router = APIRouter(prefix="/api/projects", tags=["documents"])


def _doc_json(d: library.Doc) -> dict:
    return {"id": d.id, "name": d.name, "category": d.category, "size": d.size, "added": d.added, "origin": d.origin,
            "step": d.step, "note": d.note, "ext": d.ext, "kind": d.kind, "editable": d.editable}


def _find(project: str, doc_id: str) -> library.Doc:
    d = library.find(project, doc_id)
    if d is None:
        raise HTTPException(404, f"No document {doc_id}")
    return d


def _saved(project: str) -> None:
    site = project.split("/")[0]
    get_blobs().save_dir(f"library/{site}")
    get_blobs().save_dir(f"intake/{site}")


@router.get("/{site}/{input}/documents")
def documents(site: str, input: str, s: Store = Depends(store)) -> dict:
    p = require_project(s, project_id(site, input))
    from .tribal import _sync
    _sync(s, p)  # the tribal knowledge document follows the notes, wherever they were written
    docs = library.documents(p)
    return {"documents": [_doc_json(d) for d in docs], "categories": list(library.CATEGORIES),
            "summary": library.summary(docs)}


@router.get("/{site}/{input}/documents/file")
def document_file(site: str, input: str, id: str, s: Store = Depends(store), download: bool = False):
    d = _find(require_project(s, project_id(site, input)), id)
    if not d.path.is_file():
        raise HTTPException(404, "The file is missing on this server.")
    media = mimetypes.guess_type(d.name)[0] or "application/octet-stream"
    return FileResponse(d.path, media_type=media, filename=d.name,
                        content_disposition_type="attachment" if download else "inline")


@router.get("/{site}/{input}/documents/page.png")
def document_page(site: str, input: str, id: str, page: int = 1, width: int = 1400, s: Store = Depends(store)):
    d = _find(require_project(s, project_id(site, input)), id)
    if d.ext != "pdf":
        raise HTTPException(422, "Only PDF pages can be drawn.")
    import io

    import pypdfium2 as pdfium

    from ..intake.pdfdoc import PDFIUM
    with PDFIUM:  # PDFium is not thread-safe
        pdf = pdfium.PdfDocument(str(d.path))
        if not 1 <= page <= len(pdf):
            raise HTTPException(404, f"The document has {len(pdf)} pages.")
        pg = pdf[page - 1]
        img = pg.render(scale=min(4.0, max(0.3, width / pg.get_width()))).to_pil()
    buf = io.BytesIO()
    img.save(buf, "PNG", optimize=True)
    return Response(buf.getvalue(), media_type="image/png", headers={"Cache-Control": "private, max-age=3600"})


@router.post("/{site}/{input}/documents")
def add(site: str, input: str, files: list[UploadFile] = File(...), category: str | None = Form(None),
              s: Store = Depends(store), user: User = Depends(current_user)) -> dict:
    p = require_project(s, project_id(site, input))
    # a plain def, like every route that uses the store: FastAPI runs it in one worker thread, and SQLite's
    # connection must stay in the thread that opened it
    out = [library.add(p, f.filename or "file", f.file.read(), category) for f in files]
    _saved(p)
    return {"added": [_doc_json(d) for d in out]}


class Category(BaseModel):
    category: str


@router.patch("/{site}/{input}/documents")
def set_category(site: str, input: str, id: str, c: Category, s: Store = Depends(store),
                 user: User = Depends(current_user)) -> dict:
    p = require_project(s, project_id(site, input))
    d = _find(p, id)
    if d.origin != "library":
        raise HTTPException(422, "Only files added here can change category.")
    library.set_category(p, id, c.category)
    _saved(p)
    _hook(s, user, p, "recategorize", f"Moved {d.name} to {c.category}", {"document": d.name, "from": d.category,
                                                                          "to": c.category})
    return _doc_json(_find(p, id))


def _hook(s: Store, user: User, project: str, action: str, summary: str, detail: dict) -> None:
    """The person's change, in their journal (D5); never stops the change itself."""
    try:
        memory_hooks.action(s, "edit", user.email, summary, project=project, action=action, detail=detail)
    except Exception:  # noqa: BLE001
        pass


@router.put("/{site}/{input}/documents")
def replace(site: str, input: str, id: str, request: Request, file: UploadFile = File(...), s: Store = Depends(store),
            user: User = Depends(current_user)) -> dict:
    p = require_project(s, project_id(site, input))
    d = _find(p, id)
    name = file.filename or d.name
    try:
        new = library.replace(p, d, name, file.file.read(), s)
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
    _saved(p)
    changed(request)
    _hook(s, user, p, "replace", f"Replaced {d.name} with {name}", {"document": d.name, "with": name,
                                                                    "step": d.step, "origin": d.origin})
    return {"replaced": id, "document": _doc_json(new) if new else None, "reread": d.origin == "setup"}


@router.get("/{site}/{input}/documents/digest")
def get_digest(site: str, input: str, id: str, s: Store = Depends(store)) -> dict:
    p = require_project(s, project_id(site, input))
    return {"digest": library.get_digest(p, _find(p, id))}


@router.post("/{site}/{input}/documents/digest")
def make_digest(site: str, input: str, id: str, s: Store = Depends(store), user: User = Depends(current_user)) -> dict:
    """What the document is, read by a model from any format; kept with the project so it is asked once per file."""
    from .. import file_ai, fileread
    p = require_project(s, project_id(site, input))
    d = _find(p, id)
    got = library.get_digest(p, d)
    if got:
        return {"digest": got}
    if not d.path.is_file():
        raise HTTPException(404, "The file is missing on this server.")
    content = fileread.read(d.name, d.path.read_bytes())
    if not content.readable:
        raise HTTPException(422, content.note or "Nothing readable in this file.")
    try:
        got = file_ai.digest(content, d.name, p, list(library.CATEGORIES), store=s)
    except Exception as e:  # noqa: BLE001 - AI off, or every model failed
        raise HTTPException(503, f"Could not be read by a model: {e}") from e
    library.save_digest(p, d, got)
    _saved(p)
    return {"digest": got}


@router.delete("/{site}/{input}/documents")
def delete(site: str, input: str, id: str, request: Request, s: Store = Depends(store),
           user: User = Depends(current_user)) -> dict:
    p = require_project(s, project_id(site, input))
    d = _find(p, id)
    try:
        library.delete(p, d, s)
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
    _saved(p)
    changed(request)
    _hook(s, user, p, "delete", f"Removed {d.name}", {"document": d.name, "step": d.step, "origin": d.origin})
    return {"removed": id}
