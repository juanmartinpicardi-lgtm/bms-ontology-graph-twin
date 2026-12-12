"""What the guided setup shows beside each step, as the Streamlit app did (app/views/add_building.py): the building
being built (its floors in 2D/3D), its knowledge graph and the sequences linked to it, each in its viewer page; and
every document as pages a person can open, page through and zoom, with what was read from it outlined (each outline
links back to its fact, and each fact to its page and place).

    GET /api/setup/{slug}/views/{view}/page?theme=          the viewer page (twin, graph, sequences), app/*.html as is
    GET /api/setup/{slug}/views/{view}/data?sel=&theme=     what the page is sent over postMessage (the page protocol in docs/viewer-commands.md)
    GET /api/setup/{slug}/doc?file=                         a document's pages (size in PDF points, sheet number) and
                                                            the facts read on each page (box, status, label)
    GET /api/setup/{slug}/doc/page.jpg?file=&page=&width=   one page as an image (page from 0)
    GET /api/setup/{slug}/file?file=                        the file itself (a PDF opens in the browser's viewer)
    GET /api/setup/{slug}/building.ifc                      the floors, rooms and wall lines read from the plans, as
                                                            an IFC4 file for a BIM tool (intake/ifc.py)
    GET /api/setup/examples/{example}/{step}/doc            an example project's document for a step, before it is
    GET /api/setup/examples/{example}/{step}/page.jpg       added: its pages, to look through before using it

Read only. Pages are drawn by pypdfium2 (intake/pdfdoc.py), the same renderer as the readers use.
"""
from __future__ import annotations

import io
import mimetypes
from functools import lru_cache
from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse, HTMLResponse, Response

from ..intake import examples, graph as intake_graph, knowledge, pdfdoc, sequence_links, submittal, twin, vectors
from ..intake.model import building
from ..intake.state import Intake
from ..knowledge_model import shared_knowledge_model

router = APIRouter(prefix="/api/setup", tags=["setup"])
APP = Path(__file__).resolve().parents[1] / "app"
VIEWS = ("twin", "graph", "sequences")


@lru_cache(maxsize=1)
def _km():
    return shared_knowledge_model()  # the copy the API already holds: a second load takes seconds


def _open(slug: str) -> Intake:
    it = Intake(slug)
    if not it.s:
        raise HTTPException(404, f"No building {slug} in the setup")
    return it


def _sha(it: Intake, name: str) -> str:
    return next((f["sha256"] for fs in it.s["files"].values() for f in fs if f["name"] == name), "")


@lru_cache(maxsize=24)
def _plan(path: str, page: int, crop: tuple, sha: str) -> dict:  # sha: a new upload refreshes it
    return dict(vectors.plan(Path(path), page, list(crop)), key=f"{sha[:12]}:{page}:{crop}")


def status_of(f: dict) -> str:
    """confirmed, proposed, rejected, or ask (proposed with a question for a person)."""
    return "ask" if f["status"] == "proposed" and f.get("ask") else f["status"]


# the viewers -----------------------------------------------------------------------------------------------------

def _theme(theme: str) -> str:
    return theme if theme in ("light", "dark") else "dark"


@router.get("/{slug}/views/{view}/page", response_class=HTMLResponse)
def view_page(slug: str, view: str, theme: str = "dark") -> HTMLResponse:
    from ..fonts import with_fonts
    from ..viz import render_html
    it = _open(slug)
    if view == "twin":
        html = twin.page()
    elif view == "sequences":
        html = with_fonts((APP / "intake_sequences.html").read_text())
    elif view == "graph":
        knowledge.apply(it)
        g = intake_graph.payload(it, building(it), _km())
        n = g["counts"]["nodes"]
        g["burst"] = f"{it.slug}:{n.get('location', 0)}:{n.get('equipment', 0)}:{n.get('point', 0)}:{len(g['links'])}"
        html = render_html(g, _theme(theme))
    else:
        raise HTTPException(404, f"No view {view}; one of {', '.join(VIEWS)}")
    return HTMLResponse(html, headers={"Cache-Control": "no-store"})


@router.get("/{slug}/views/{view}/data")
def view_data(slug: str, view: str, sel: str | None = None, theme: str = "dark") -> dict:
    it = _open(slug)
    knowledge.apply(it)
    b = building(it)
    if view == "twin":
        plans = {}
        for f in b["floors"]:
            path = it.file_by_name(f["file"])
            if path and f["crop"]:
                plans[f["id"]] = _plan(str(path), f["page"], tuple(f["crop"]), _sha(it, f["file"]))
        needs = {f["id"]: f for f in it.open_questions()}
        return twin.payload(b, plans, sel, needs, _theme(theme), knowledge.notes_for(it)) | {"only_ask": False}
    if view == "graph":
        g = intake_graph.payload(it, b, _km())
        return {"select": sel, "counts": g["counts"]}
    if view == "sequences":
        data = sequence_links.payload(b, submittal.classify)
        f = it.fact(sel) if sel else None
        data.update(theme=_theme(theme), start=f["id"] if f and f["kind"] == "sequence" else
                    (data["sequences"][0]["id"] if data["sequences"] else None))
        return data
    raise HTTPException(404, f"No view {view}; one of {', '.join(VIEWS)}")


# documents -------------------------------------------------------------------------------------------------------

def _pages(path: Path) -> list[dict]:
    import pypdfium2 as pdfium
    with pdfdoc.PDFIUM:
        pdf = pdfium.PdfDocument(str(path))
        sizes = [pdf[i].get_size() for i in range(len(pdf))]
    out = []
    for i, (w, h) in enumerate(sizes):
        try:
            label = pdfdoc.sheet_id(pdfdoc.words(path, i)) or pdfdoc.sheet_number(pdfdoc.words(path, i))
        except Exception:  # noqa: BLE001 - a scanned page has no words
            label = ""
        out.append({"w": round(w, 1), "h": round(h, 1), "label": label})
    return out


@lru_cache(maxsize=48)
def _pages_cached(path: str, sha: str) -> tuple:
    return tuple(_pages(Path(path)))


def _jpeg(path: Path, page: int, width: int) -> Response:
    n = pdfdoc.page_count(path)
    if not 0 <= page < n:
        raise HTTPException(404, f"The document has {n} pages.")
    img = pdfdoc.render(path, page, width=max(200, min(4000, width)))
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=86, optimize=True)
    return Response(buf.getvalue(), media_type="image/jpeg", headers={"Cache-Control": "private, max-age=3600"})


def _file(it: Intake, name: str) -> Path:
    path = it.file_by_name(name)
    if path is None or not path.is_file():
        raise HTTPException(404, f"No file {name} in {it.name}")
    return path


@router.get("/{slug}/doc")
def document(slug: str, file: str) -> dict:
    """The pages, and every fact read from this file: its page, box (PDF points), status and label."""
    it = _open(slug)
    path = _file(it, file)
    facts: dict[int, list[dict]] = {}
    rows: dict[int, list[dict]] = {}
    for f in it.facts():
        s = f.get("src") or {}
        if s.get("file") != file:
            continue
        item = {"id": f["id"], "kind": f["kind"], "label": f["label"], "status": status_of(f), "step": f.get("step"),
                "method": f["method"], "conf": f["conf"]}
        if s.get("page") is not None and s.get("bbox") and f["kind"] not in ("floor", "sequence"):
            facts.setdefault(s["page"], []).append(item | {"bbox": [round(v, 1) for v in s["bbox"]]})
        elif s.get("row"):
            rows.setdefault(s["row"], []).append(item)
    if path.suffix.lower() != ".pdf":
        return {"file": file, "kind": path.suffix.lower().lstrip("."), "pages": [], "facts": {}, "row_facts": rows,
                **_csv(path)}
    return {"file": file, "kind": "pdf", "pages": list(_pages_cached(str(path), _sha(it, file))), "facts": facts}


@router.get("/{slug}/doc/page.jpg")
def document_page(slug: str, file: str, page: int = 0, width: int = 1400):
    return _jpeg(_file(_open(slug), file), page, width)


@router.get("/{slug}/file")
def raw_file(slug: str, file: str, download: bool = False):
    path = _file(_open(slug), file)
    return FileResponse(path, media_type=mimetypes.guess_type(path.name)[0] or "application/octet-stream",
                        filename=path.name, content_disposition_type="attachment" if download else "inline")


@router.get("/{slug}/building.ifc")
def building_ifc(slug: str) -> Response:
    """The building as read so far, for a BIM tool: an output file (CLAUDE.md §8), generated on request."""
    from ..intake import ifc
    it = _open(slug)
    knowledge.apply(it)
    text, counts = ifc.export(building(it), it.s.get("name") or slug)
    if not counts["spaces"] and not counts["wall_lines"]:
        raise HTTPException(404, "No walls or room outlines have been read from this building's plans yet.")
    return Response(text, media_type="application/x-step",
                    headers={"Content-Disposition": f'attachment; filename="{slug}.ifc"', "Cache-Control": "no-store"})


def _csv(path: Path, limit: int = 2000) -> dict:
    import csv
    with path.open(newline="", encoding="utf-8-sig", errors="replace") as fh:
        rows = list(csv.reader(fh))
    return {"rows": rows[:limit], "total_rows": len(rows)}


# an example project's documents, before they are added ------------------------------------------------------------

def _example_file(example: str, step: str) -> Path:
    if example == "liberty_boe":  # the held-out set is never opened here (CLAUDE.md §5)
        raise HTTPException(404, "The held-out set is not shown.")
    if not examples.get(example) or not examples.doc(example, step):
        raise HTTPException(404, f"The example {example} has no document for {step}")
    try:
        path = examples.file_for(example, step)
    except examples.ExampleError as e:
        raise HTTPException(404, str(e)) from e
    if path is None or not path.is_file():
        raise HTTPException(404, "The file is not on this server.")
    return path


@router.get("/examples/{example}/{step}/doc")
def example_document(example: str, step: str) -> dict:
    path = _example_file(example, step)
    d = examples.doc(example, step)
    kind = path.suffix.lower().lstrip(".")
    out = {"file": path.name, "kind": kind, "what": d.what, "stand_in": d.stand_in, "facts": {}}
    if kind != "pdf":
        return out | {"pages": []} | _csv(path)
    return out | {"pages": list(_pages_cached(str(path), str(path.stat().st_mtime)))}


@router.get("/examples/{example}/{step}/page.jpg")
def example_page(example: str, step: str, page: int = 0, width: int = 1400):
    return _jpeg(_example_file(example, step), page, width)


@router.get("/examples/{example}/{step}/file")
def example_file(example: str, step: str):
    path = _example_file(example, step)
    return FileResponse(path, media_type=mimetypes.guess_type(path.name)[0] or "application/octet-stream",
                        filename=path.name, content_disposition_type="inline")
