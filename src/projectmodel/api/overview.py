"""The Overview pages in the React app (F1): the same pages as the Streamlit app, built once in projectmodel/overview/
and served here as standalone documents the React page shows in a frame (like the viewers). Nothing here writes.

    GET  /api/overview                               the pages: key, title, kind (story, html, frame) and their sources
    GET  /api/overview/{key}/page?theme=             one page as a document: idea, why, how, architecture, ontology,
                                                     roadmap. A link inside posts {pm: "event", value: {name: "go", to}}
    GET  /api/overview/tour                          the agent tours: which project they run on, and the use cases
    GET  /api/overview/tour/page?case=&theme=        one tour as a document (agent_tour.html, use_cases.html)

The Complete graph page was taken out of the React app (round 2, item 11); the Streamlit app keeps its own.

Pages that read the graph (how, roadmap, tour) are cached until the graph changes (deps.changed) or for
TOOLS_TTL_S, as the agent's tools are.
"""
from __future__ import annotations

import threading
import time

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse

from ..db.store import Store
from ..projects import label, list_projects
from ..story_html import COLORS, render_page
from .deps import TOOLS_TTL_S, knowledge_model, store

router = APIRouter(prefix="/api/overview", tags=["overview"])

STORIES = ("why", "how", "ontology", "roadmap")
PAGES = {  # key -> (title, kind)
    "idea": ("The idea", "frame"), "why": ("Why it matters", "story"), "how": ("How it works", "story"),
    "architecture": ("Architecture", "html"), "ontology": ("Ontology", "story"), "roadmap": ("Roadmap", "story"),
    "tour": ("Agent tour", "frame"),
}
TOURS = [  # key, label, caption (as in app/views/agent_tour.py)
    ("root", "Root cause", "A scripted agent on Alpha's real graph: values are simulated with the \"Chilled water "
                           "running warm\" scenario and the agent's script is fixed. Space plays or pauses, the arrow "
                           "keys move between steps."),
    ("test", "Functional test", "Points, template slots and the sequence come from Alpha's graph and project "
                                "documents; values come from the equipment simulator (hot afternoon)."),
    ("impact", "Impact before maintenance", "Units, feeds links and zones come from Alpha's graph; floors are "
                                            "inferred and the schedule is simulated."),
    ("tribal", "Tribal knowledge", "AHU-2 and its points come from Alpha's graph; the technician, the voice note and "
                                   "the photo are an example."),
]

_cache: dict = {}
_lock = threading.Lock()


def _cached(request: Request, key: tuple, make):
    version = request.app.state.version
    key = (str(request.app.state.db), *key)
    with _lock:
        hit = _cache.get(key)
        if hit and hit[0] == version and time.time() - hit[1] < TOOLS_TTL_S:
            return hit[2]
    value = make()
    with _lock:
        _cache[key] = (version, time.time(), value)
        if len(_cache) > 32:
            _cache.pop(next(iter(_cache)))
    return value


def _theme(theme: str) -> str:
    return theme if theme in ("light", "dark") else "dark"


def _html(doc: str) -> HTMLResponse:
    return HTMLResponse(doc, headers={"Cache-Control": "no-store"})


def build(key: str, s: Store, theme: str = "dark"):
    """One page as a story_html.Page (idea is a finished document: it is not a Page)."""
    from ..overview import architecture, how, ontology, roadmap, why
    km = knowledge_model()
    if key == "architecture":
        return architecture.build(COLORS[_theme(theme)])
    return {"why": why, "how": how, "ontology": ontology, "roadmap": roadmap}[key].build(s, km)


@router.get("")
def pages() -> dict:
    return {"pages": [{"key": k, "title": t, "kind": kind} for k, (t, kind) in PAGES.items()]}


@router.get("/tour")
def tour(s: Store = Depends(store)) -> dict:
    from ..agent_tour import PROJECT
    return {"project": PROJECT, "project_label": label(PROJECT), "mapped": PROJECT in list_projects(s),
            "cases": [{"key": k, "label": lb, "caption": c} for k, lb, c in TOURS],
            "map_command": f".venv/bin/python scripts/run_mapper.py {PROJECT.replace('/', ' ')}"}


@router.get("/tour/page", response_class=HTMLResponse)
def tour_page(request: Request, case: str = "root", theme: str = "dark", s: Store = Depends(store)) -> HTMLResponse:
    from .. import use_cases
    from ..agent_tour import PROJECT, render_html, tour_payload
    if case not in {k for k, _, _ in TOURS}:
        raise HTTPException(404, f"No tour {case}")
    if PROJECT not in list_projects(s):
        raise HTTPException(404, f"The tours run on {PROJECT}, which is not mapped yet")
    th = _theme(theme)

    def make() -> str:
        if case == "root":
            return render_html(tour_payload(s, knowledge_model()), th)
        return use_cases.render_html(use_cases.cases_payload(s, knowledge_model(), theme=th), case, th)
    return _html(_cached(request, ("tour", case, th), make))


@router.get("/{key}/page", response_class=HTMLResponse)
def page(key: str, request: Request, theme: str = "dark", s: Store = Depends(store)) -> HTMLResponse:
    if key == "idea":
        from ..overview.pitch import render
        return _html(render(_theme(theme)))
    if key not in STORIES and key != "architecture":
        raise HTTPException(404, f"No overview page {key}")
    th = _theme(theme)
    return _html(_cached(request, ("page", key, th), lambda: render_page(build(key, s, th), th)))
