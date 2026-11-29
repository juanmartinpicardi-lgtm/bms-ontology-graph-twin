"""What the routes share: the store, the knowledge model, the agent's graph tools, and the project id in a URL.

A store is opened per request (a SQLite file or a Postgres schema, db/backend.py) and closed after it. The knowledge
model is loaded once. GraphTools (the tree and indexes the agent and the views read) are kept per project and rebuilt
when the graph changes: every route that writes calls `changed(request)`.
"""
from __future__ import annotations

import threading
import time
from collections.abc import Iterator
from functools import lru_cache
from pathlib import Path

from fastapi import HTTPException, Request

from ..db.store import Store
from ..knowledge_model import KnowledgeModel, load_knowledge_model
from ..projects import list_projects

ROOT = Path(__file__).resolve().parents[3]
DB = ROOT / "data/kg.sqlite"
TOOLS_TTL_S = 120  # a change made outside the API (a script) shows within this time


@lru_cache(maxsize=1)
def knowledge_model() -> KnowledgeModel:
    return load_knowledge_model()


def store(request: Request) -> Iterator[Store]:
    s = Store(request.app.state.db)
    try:
        yield s
    finally:
        try:
            s.conn.close()
        except Exception:  # noqa: BLE001
            pass


def project_id(site: str, input: str) -> str:
    return f"{site}/{input}"


def require_project(s: Store, project: str) -> str:
    if project not in list_projects(s):
        raise HTTPException(404, f"No project {project}")
    return project


def changed(request: Request) -> None:
    """The graph was written: views and the agent's tools read it again."""
    with request.app.state.lock:
        request.app.state.version += 1


_tools: dict = {}
_tools_lock = threading.Lock()


def graph_tools(request: Request, s: Store, project: str):
    """The project's GraphTools, cached until the graph changes (or TOOLS_TTL_S)."""
    from ..agent_tools import GraphTools
    key = (str(request.app.state.db), project)
    version = request.app.state.version
    with _tools_lock:
        hit = _tools.get(key)
        if hit and hit[0] == version and time.time() - hit[1] < TOOLS_TTL_S:
            return hit[2]
    tools = GraphTools(Store(request.app.state.db), knowledge_model(), project)
    with _tools_lock:
        _tools[key] = (version, time.time(), tools)
        if len(_tools) > 8:
            _tools.pop(next(iter(_tools)))
    return tools
