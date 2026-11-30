"""The sketches of a project: the image, what it was read as, and what became of it (plan-delivery D10).

One row per sketch in `sketches`; the image itself in the blob store (db/blobs.py: Cloud Storage when PM_BUCKET is
set, data/sketches/ otherwise), under sketches/<site>/<input>/<id>.<ext>. The bytes are kept as uploaded.

    status   uploaded   the image is in, not read yet
             read       read as a topology (`read`: units, links, problems, the model and its cost)
             failed     the model could not read it (`error` says why)
             proposed   its units and links wait in Review as D4 proposals (`proposals`: their ids)
    gaps     the person's answer when it did not look like a working system: interpret | keep, by whom, when, and
             the saved rule that answered for them, if one did
"""
from __future__ import annotations

import json
import sqlite3
import uuid
from datetime import datetime, timezone

from ..db.store import Store

SCHEMA = """
CREATE TABLE IF NOT EXISTS sketches (
    id          TEXT PRIMARY KEY,
    project     TEXT NOT NULL,
    name        TEXT NOT NULL,
    mime        TEXT NOT NULL,
    image_key   TEXT NOT NULL,
    sha         TEXT NOT NULL DEFAULT '',
    width       INTEGER NOT NULL DEFAULT 0,
    height      INTEGER NOT NULL DEFAULT 0,
    origin      TEXT NOT NULL DEFAULT 'upload',     -- upload | photo | drawn | example
    status      TEXT NOT NULL DEFAULT 'uploaded',
    read        TEXT NOT NULL DEFAULT '{}',
    error       TEXT,
    as_system   TEXT,
    proposals   TEXT NOT NULL DEFAULT '[]',
    gaps        TEXT NOT NULL DEFAULT '{}',
    created_by  TEXT NOT NULL DEFAULT '',
    created_at  TEXT NOT NULL,
    updated_at  TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS sketches_project ON sketches (project, created_at);
"""
EXT = {"image/png": "png", "image/jpeg": "jpg", "image/webp": "webp", "image/gif": "gif", "image/heic": "heic"}
JSON_COLS = ("read", "proposals", "gaps")


def ensure_schema(store: Store) -> None:
    try:
        store.conn.execute("SELECT 1 FROM sketches LIMIT 0")
    except sqlite3.OperationalError:
        store.conn.executescript(SCHEMA)
    except Exception:  # noqa: BLE001 - Postgres raises its own error type for a missing table
        store.conn.rollback() if hasattr(store.conn, "rollback") else None
        store.conn.executescript(SCHEMA)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _row(r) -> dict:
    d = dict(r)
    for k in JSON_COLS:
        d[k] = json.loads(d[k] or ("[]" if k == "proposals" else "{}"))
    return d


def blobs():
    from ..db.blobs import get_blobs
    return get_blobs()


def add(store: Store, project: str, name: str, data: bytes, mime: str, person: str = "", origin: str = "upload"
        ) -> dict:
    """Keep the image as uploaded and make its row (status uploaded)."""
    import hashlib
    import io

    from PIL import Image, UnidentifiedImageError
    try:
        with Image.open(io.BytesIO(data)) as im:
            w, h = im.size
            fmt = (im.format or "").lower()
    except (UnidentifiedImageError, OSError) as e:
        raise ValueError(f"{name} is not an image this app can read ({e})") from e
    mime = mime if mime in EXT else {"png": "image/png", "jpeg": "image/jpeg", "webp": "image/webp",
                                     "gif": "image/gif"}.get(fmt, "image/png")
    ensure_schema(store)
    sid = "sk-" + uuid.uuid4().hex[:10]
    key = f"sketches/{project}/{sid}.{EXT.get(mime, 'png')}"
    blobs().put(key, data, mime)
    now = _now()
    with store.conn:
        store.conn.execute(
            "INSERT INTO sketches (id, project, name, mime, image_key, sha, width, height, origin, status, created_by,"
            " created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'uploaded', ?, ?, ?)",
            (sid, project, name or sid, mime, key, hashlib.sha256(data).hexdigest()[:16], w, h, origin, person or "",
             now, now))
    return get(store, sid)


def image(store: Store, sid: str) -> tuple[bytes, str] | None:
    s = get(store, sid)
    if not s:
        return None
    data = blobs().get(s["image_key"])
    return (data, s["mime"]) if data is not None else None


def get(store: Store, sid: str) -> dict | None:
    ensure_schema(store)
    r = store.conn.execute("SELECT * FROM sketches WHERE id = ?", (sid,)).fetchone()
    return _row(r) if r else None


def listing(store: Store, project: str) -> list[dict]:
    ensure_schema(store)
    return [_row(r) for r in store.conn.execute("SELECT * FROM sketches WHERE project = ? ORDER BY created_at DESC",
                                                (project,))]


def update(store: Store, sid: str, **fields) -> dict:
    sets, args = [], []
    for k, v in fields.items():
        sets.append(f"{k} = ?")
        args.append(json.dumps(v, default=str) if k in JSON_COLS else v)
    with store.conn:
        store.conn.execute(f"UPDATE sketches SET {', '.join(sets)}, updated_at = ? WHERE id = ?",
                           (*args, _now(), sid))
    return get(store, sid)


def delete(store: Store, sid: str) -> None:
    s = get(store, sid)
    if s:
        blobs().delete(s["image_key"])
        with store.conn:
            store.conn.execute("DELETE FROM sketches WHERE id = ?", (sid,))


def latest(store: Store, project: str, *, waiting: bool = True) -> dict | None:
    """The newest sketch of a project; with waiting, the newest one read and not yet proposed (what "this sketch"
    means to the agent when the page does not say)."""
    for s in listing(store, project):
        if not waiting or s["status"] == "read":
            return s
    return None


def find(store: Store, project: str, words: str) -> dict | None:
    """A sketch by id or by words of its name ("the riser"); None when nothing matches."""
    words = (words or "").strip()
    if not words or words.lower() in ("this", "this sketch", "the sketch", "it", "latest", "last"):
        return None
    s = get(store, words)
    if s and s["project"] == project:
        return s
    ws = [w for w in words.lower().replace("_", " ").split() if w not in ("the", "this", "sketch", "a")]
    for s in listing(store, project):
        if ws and all(w in s["name"].lower().replace("_", " ") for w in ws):
            return s
    return None
