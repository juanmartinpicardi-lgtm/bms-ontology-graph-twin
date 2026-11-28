"""Where a store lives: a SQLite file (the default, as before) or Postgres (Cloud SQL on GCP, or a local server).

    PM_DATABASE_URL=postgresql://user:pass@host:5432/projectmodel   every store goes to Postgres
    PM_DATABASE_URL unset                                           every store is the SQLite file it names

The code keeps naming stores by path (`Store(ROOT / "data/kg.sqlite")`, `Store(":memory:")`, a test's temporary
file). On Postgres each path is a schema of its own, so stores stay apart exactly as files do:

    data/kg.sqlite (the app's graph)   PM_DATABASE_SCHEMA, `public` by default
    any other file                     s_<file stem>_<8 hex of its full path>
    :memory:                           mem_<random>, dropped when the store is closed

A path can also be a Postgres URL itself (`Store("postgresql://...")`): its default schema.
"""
from __future__ import annotations

import hashlib
import os
import re
import sqlite3
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
MAIN_DB = ROOT / "data/kg.sqlite"
# The web API sets this: FastAPI may open a request's store in one worker thread and run the route in another. Each
# request still has its own connection. Everything else keeps SQLite's default (one thread per connection).
SQLITE_ANY_THREAD = False


def database_url() -> str | None:
    return os.environ.get("PM_DATABASE_URL") or None


def is_postgres(path: str) -> bool:
    return str(path).startswith(("postgres://", "postgresql://")) or database_url() is not None


def schema_for(path: str) -> str:
    """The Postgres schema a store path maps to (see the module docstring)."""
    if path == ":memory:":
        return f"mem_{uuid.uuid4().hex[:12]}"
    p = Path(path).expanduser().resolve()
    if p == MAIN_DB.resolve():
        return os.environ.get("PM_DATABASE_SCHEMA", "public")
    stem = re.sub(r"[^a-z0-9]+", "_", p.stem.lower()).strip("_")[:30] or "db"
    return f"s_{stem}_{hashlib.sha1(str(p).encode()).hexdigest()[:8]}"


def connect(path: str):
    """A DB-API connection for a store path: sqlite3's, or PgConnection (which behaves like it)."""
    path = str(path)
    if path.startswith(("postgres://", "postgresql://")):
        from .pg import PgConnection
        return PgConnection(path, os.environ.get("PM_DATABASE_SCHEMA", "public"))
    url = database_url()
    if url:
        from .pg import PgConnection
        return PgConnection(url, schema_for(path), drop_on_close=path == ":memory:")
    if path != ":memory:":
        Path(path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, check_same_thread=not SQLITE_ANY_THREAD)
    conn.row_factory = sqlite3.Row
    return conn


def describe() -> str:
    """Where stores live, in plain words, for the API's health check."""
    url = database_url()
    if not url:
        return "SQLite files under data/"
    host = re.sub(r"//[^@/]*@", "//", url)  # no password
    return f"Postgres {host}"
