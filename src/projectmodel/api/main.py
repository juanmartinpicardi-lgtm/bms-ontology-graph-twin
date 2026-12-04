"""The API and, when it is built, the React app, from one server.

    uv run uvicorn projectmodel.api.main:app --reload --port 8000     the API (React dev server: cd web; npm run dev)
    docker compose up                                                 both, with Postgres (docs/deploy_gcp.md)

Routes, by area (each module's docstring lists its own):
    /api/health, /api/me                         is it up, where the data lives, who is signed in
    /api/auth/..., /api/admin/...                Firebase login, the admin page, the access log (auth_firebase.py, admin.py)
    /api/projects/...                            projects, the graph, the 3D viewers (graph.py), review (review.py),
                                                 documents (documents.py)
    /api/setup/...                               the guided setup (setup.py), its viewers and documents (setup_views.py), knowledge (setup_knowledge.py)
    /api/agent/...                               the agent dock, streaming (agent.py); voice, tools, proposals
                                                 (actions.py)
    /api/memory/...                              memory, the person's journal, "save as a rule?" (memory.py)
    /api/projects/.../outputs, /api/outputs/...  the Outputs hub: build, staleness, download, profiles (outputs.py)
    /api/projects/.../niagara                    the Niagara package, tag write-back into a station copy (niagara.py)
    /api/projects/.../changes                    a revised document: its diff, impact, accept/reject, change list
    /api/projects/.../graphics, sequences, tables, location, notes   the pages moved from Streamlit (F1), one module each
    /api/overview/..., /api/accuracy             the Overview pages (overview.py), the accuracy page (accuracy.py)
    /api/km/..., /api/library/..., /api/tribal   the knowledge model, the equipment library, tribal knowledge (shared;
                                                 a project's own: /api/projects/.../tribal)
    /api/costs, /api/costs/{building}            model cost per building, per step, job and model (costs.py)
    /api/feedback/...                            testers' feedback: notes with their screen, the interview, files, and
                                                 the admin's inbox (feedback.py)
    everything else                              the React app (web/dist), so a deep link like /p/alpha/names_paths/tree
                                                 opens the app on that page

At start: files kept in Cloud Storage come back to disk (db/blobs.py), and an empty database gets the Alpha site mapped
into it in the background (about a minute; /api/health says "preparing" until then).
"""
from __future__ import annotations

import logging
import threading
import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from ..db import backend
from ..db.blobs import get_blobs, restore_all
from ..db.store import Store
from ..projects import list_projects
from . import actions, agent, changes, documents, graph, iolist, memory, niagara, outputs, review, setup, viewer3d
from . import costs, setup_knowledge, setup_views, sketches, sources
from . import graphics, location, notes, sequences, tables  # F1: pages moved from Streamlit
from . import accuracy, km, library, overview, tribal  # F1 part 2: Overview, shared knowledge, accuracy (Q1)
from . import commands  # slash commands' Commands tab (backlog item 17)
from . import feedback  # testers' feedback: feedback mode, the interview, files, the inbox
from . import collab  # "Come build with us": a signed-in person offers to help
from .auth import User, current_user, mode, page_user
from .auth_firebase import install as install_login  # PM_AUTH=firebase: sign-in, admin, access log
from .deps import DB

ROOT = Path(__file__).resolve().parents[3]
WEB = ROOT / "web/dist"
FONTS = ROOT / "src/projectmodel/app/static/fonts"
log = logging.getLogger("projectmodel.api")

# How long a browser keeps a file without asking again (ux-review S2). The app's scripts and styles carry a hash in
# their name, so a new build has new names: keep them a year. The fonts keep their name: a month. "private": the app
# sits behind a sign-in, so only the person's own browser keeps them, never a shared cache.
IMMUTABLE = "private, max-age=31536000, immutable"
FONT_CACHE = "private, max-age=2592000"


class CachedFiles(StaticFiles):
    """Static files with a Cache-Control header, so a repeat visit opens from the browser's cache."""

    def __init__(self, *a, cache: str, **kw):
        super().__init__(*a, **kw)
        self.cache = cache

    async def get_response(self, path, scope):
        r = await super().get_response(path, scope)
        if r.status_code in (200, 304):
            r.headers["Cache-Control"] = self.cache
        return r


def _seed(app: FastAPI) -> None:
    """An empty database (a fresh Postgres, a fresh checkout): map the Alpha site into it, as Streamlit does on its
    first start (build.py)."""
    try:
        s = Store(app.state.db)
        if list_projects(s):
            return
        app.state.preparing = "Mapping the Alpha site into the knowledge graph (about a minute)"
        from ..build import build_all
        build_all(app.state.db)
    except Exception as e:  # noqa: BLE001 - the app still serves; health says what went wrong
        log.exception("seeding failed")
        app.state.seed_error = str(e)
    finally:
        app.state.preparing = None
        app.state.version += 1


def _warm() -> None:
    """Load what the first visit to a tab used to wait for (ux-review S5): the knowledge model (Brick parsed once,
    about 3 s) and the I/O plan's rules. In the background, so the server answers at once."""
    try:
        from ..iolist.kb import default_kb
        from ..knowledge_model import shared_knowledge_model
        shared_knowledge_model()
        default_kb()
    except Exception:  # noqa: BLE001 - only a warm-up: the request that needs it loads it and reports the error
        log.exception("warming the knowledge model failed")


def create_app(db: Path | str = DB, seed: bool = True, serve_web: bool = True) -> FastAPI:
    backend.SQLITE_ANY_THREAD = True  # see backend.py: a request's store may move between worker threads
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        try:
            app.state.restored = restore_all()
        except Exception as e:  # noqa: BLE001
            log.exception("restoring files from the bucket failed")
            app.state.seed_error = f"Cloud Storage: {e}"
        if seed:
            threading.Thread(target=_seed, args=(app,), daemon=True).start()
            threading.Thread(target=_warm, daemon=True).start()
        yield

    # The API's own reference lives under /api: /docs is the app's user guide (web/src/docs), and a shared link to
    # /docs/<section> must open the React app, not Swagger.
    app = FastAPI(title="Graph Builder API", version="0.1", lifespan=lifespan,
                  description="The knowledge graph of a building project, from its documents and exports.",
                  docs_url="/api/docs", redoc_url="/api/redoc", openapi_url="/api/openapi.json")
    app.state.db = str(db)
    app.state.version = 0
    app.state.lock = threading.Lock()
    app.state.preparing = None
    app.state.seed_error = None
    app.state.restored = 0
    app.state.started = time.time()
    # Compress every answer bigger than 1 KB: the main script goes from 988 to 291 KB, the review data from 558 to
    # 16 KB (ux-review S1). Server-sent events (the agent, long jobs) are left alone by the middleware itself.
    app.add_middleware(GZipMiddleware, minimum_size=1024, compresslevel=6)

    @app.get("/api/health", tags=["system"])
    def health(request: Request) -> dict:
        st = request.app.state
        return {"ok": st.seed_error is None, "preparing": st.preparing, "error": st.seed_error,
                "database": backend.describe(), "files": get_blobs().describe(), "auth": mode(),
                "restored_files": st.restored, "up_s": round(time.time() - st.started)}

    @app.get("/api/me", tags=["system"])
    def me(user: User = Depends(current_user)) -> dict:
        return user.to_dict()

    for r in (graph.router, review.router, documents.router, setup_views.router, setup_knowledge.router, setup.router, agent.router, actions.router,
              memory.router, outputs.router, outputs.shared, viewer3d.router, iolist.router, changes.router,
              niagara.router,
              sketches.router, costs.router,
              graphics.router, sequences.router, sources.router, tables.router, location.router, notes.router,
              accuracy.router, km.router, library.router, overview.router, tribal.router, commands.router,
              feedback.router, collab.router):
        app.include_router(r, dependencies=[Depends(current_user)])
    install_login(app)

    @app.exception_handler(HTTPException)
    async def http_error(request: Request, exc: HTTPException):
        return JSONResponse({"detail": exc.detail}, status_code=exc.status_code, headers=exc.headers)

    if FONTS.is_dir():  # the app's typeface, shared with the Streamlit app and the viewers
        app.mount("/fonts", CachedFiles(directory=FONTS, cache=FONT_CACHE), name="fonts")
    if serve_web and WEB.is_dir():
        app.mount("/assets", CachedFiles(directory=WEB / "assets", cache=IMMUTABLE), name="assets")

        @app.get("/{path:path}", include_in_schema=False)
        def spa(path: str, user: User | None = Depends(page_user)):  # Firebase login: the app shows its login page
            if path.startswith("api/"):
                raise HTTPException(404, "No such API route")
            f = WEB / path
            if path and f.is_file() and WEB in f.resolve().parents:
                return FileResponse(f)
            return FileResponse(WEB / "index.html", headers={"Cache-Control": "no-cache"})
    return app


app = create_app()
