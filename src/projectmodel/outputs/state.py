"""Builds, staleness and readiness of a project's outputs.

    build(store, project, "data_tables", km, by="ana")     builds it, keeps its files, records what it read
    cards(store, project, km)                               every output's card for the page
    rebuild_stale(store, project, km, by="auto")            rebuilds what a graph change made stale
    download(store, project, "data_tables", file=None)      (name, bytes, media) of one file, or a zip of them all

Staleness. Each output names the parts of the graph it reads (registry `depends`: nodes:point, edges,
table:library_choices, llm_calls, intake...). At build time the hub records a fingerprint of each part; a card is
`stale` when one of them no longer matches (a review decision, a rerun of a source, a new model call) or when the
contractor profile changed. Only the outputs that read the changed part go stale. A rebuild records the new
fingerprints and clears it. Fingerprints hash the rows themselves, so a change made anywhere (the API, Streamlit, a
script) is seen.

Readiness. `readiness` counts, live, the facts the output reads that are still proposed (rejected ones are never
shipped). The build record keeps the count that is inside the files.

Where things are kept: the build records in the store's `output_builds` table (this package creates it, as
equipment_library/choices.py does its own), the files under data/outputs/<project>/<output>/ through db/blobs.py, so
on Cloud Run they live in the bucket. A person's choices per project (the profile, auto-rebuild) in
`output_settings`.
"""
from __future__ import annotations

import hashlib
import io
import json
import re
import time
import zipfile
from datetime import datetime, timezone
from pathlib import Path

from ..db.blobs import get_blobs
from ..db.store import KINDS, Store
from ..knowledge_model import KnowledgeModel
from .context import BuildContext
from .profile import ProfileError, load_profile, profile_for
from .registry import FACET_LABELS, Output, get, outputs, planned

SCHEMA = """
CREATE TABLE IF NOT EXISTS output_builds (
    project        TEXT NOT NULL,
    output         TEXT NOT NULL,
    built_at       TEXT NOT NULL,
    revision       INTEGER NOT NULL DEFAULT 0,
    fingerprint    TEXT NOT NULL DEFAULT '{}',
    profile        TEXT NOT NULL DEFAULT 'neutral',
    profile_digest TEXT NOT NULL DEFAULT '',
    unconfirmed    INTEGER NOT NULL DEFAULT 0,
    total          INTEGER NOT NULL DEFAULT 0,
    files          TEXT NOT NULL DEFAULT '[]',
    notes          TEXT NOT NULL DEFAULT '[]',
    facts          TEXT NOT NULL DEFAULT '[]',
    seconds        REAL NOT NULL DEFAULT 0,
    built_by       TEXT NOT NULL DEFAULT '',
    error          TEXT,
    PRIMARY KEY (project, output)
);
CREATE TABLE IF NOT EXISTS output_settings (
    project      TEXT PRIMARY KEY,
    profile      TEXT,
    auto_rebuild INTEGER NOT NULL DEFAULT 0
);
"""


class OutputUnavailable(ValueError):
    pass


def _ensure(store: Store) -> None:
    store.conn.executescript(SCHEMA)
    try:  # a table made before `facts` was added
        store.conn.execute("SELECT facts FROM output_builds LIMIT 1").fetchall()
    except Exception:  # noqa: BLE001
        try:
            store.conn.rollback()
        except Exception:  # noqa: BLE001
            pass
        with store.conn:
            store.conn.execute("ALTER TABLE output_builds ADD COLUMN facts TEXT NOT NULL DEFAULT '[]'")


def _now() -> datetime:
    return datetime.now(timezone.utc)


def project_key(project: str) -> str:
    return project.replace("/", "__")


def blob_prefix(project: str, output: str) -> str:
    return f"outputs/{project_key(project)}/{output}"


def revision(store: Store, project: str) -> int:
    return store.conn.execute("SELECT COALESCE(MAX(revision), 0) FROM runs WHERE project = ?",
                              (project,)).fetchone()[0]


# ------------------------------------------------------------------------------------------------- facets

def _hash(rows) -> str:
    h = hashlib.sha1()
    for r in rows:
        h.update(json.dumps([v if not isinstance(v, float) else round(v, 6) for v in tuple(r)], default=str)
                 .encode())
        h.update(b"\n")
    return h.hexdigest()[:16]


def _table_exists(store: Store, table: str) -> bool:
    try:
        store.conn.execute(f"SELECT 1 FROM {table} LIMIT 1").fetchall()
        return True
    except Exception:  # noqa: BLE001 - sqlite3.OperationalError or the Postgres equivalent
        try:
            store.conn.rollback()
        except Exception:  # noqa: BLE001
            pass
        return False


def _intake_state(site: str) -> Path:
    from ..intake import state
    return Path(state.INTAKE_DIR) / site / "state.json"


def facet(store: Store, project: str, name: str) -> str:
    """The fingerprint of one part of the project's graph (see registry.FACET_LABELS)."""
    if name.startswith("nodes:"):
        kind = name.split(":", 1)[1]
        if kind not in KINDS:
            raise ValueError(f"unknown node kind in facet {name!r}")
        return _hash(store.conn.execute(
            "SELECT id, label, class, status, method, confidence, attrs FROM nodes WHERE project = ? AND kind = ?"
            " ORDER BY id", (project, kind)))
    if name == "edges" or name.startswith("edges:"):
        q, args = "SELECT src, rel, dst, status, method, confidence, attrs FROM edges WHERE project = ?", [project]
        if ":" in name:
            q, args = q + " AND rel = ?", args + [name.split(":", 1)[1]]
        return _hash(store.conn.execute(q + " ORDER BY src, rel, dst", args))
    if name.startswith("table:"):
        table = name.split(":", 1)[1]
        if not re.fullmatch(r"[a-z_][a-z0-9_]*", table):
            raise ValueError(f"bad table in facet {name!r}")
        if not _table_exists(store, table):
            return _hash([])  # the same as an empty table: a builder that creates it changes nothing
        rows = store.conn.execute(f"SELECT * FROM {table} WHERE project = ?", (project,)).fetchall()
        return _hash(sorted((tuple(r) for r in rows), key=lambda t: json.dumps(t, default=str)))
    if name == "llm_calls":
        from ..costs import building_of
        b = building_of(project)
        rows = [r for r in store.conn.execute(
            "SELECT project, COUNT(*), SUM(cost_usd), MAX(id) FROM llm_calls GROUP BY project ORDER BY project")
            if building_of(r[0]) == b]
        return _hash(rows)
    if name == "intake":
        p = _intake_state(project.split("/")[0])
        return hashlib.sha1(p.read_bytes()).hexdigest()[:16] if p.is_file() else "none"
    raise ValueError(f"unknown facet {name!r}")


def fingerprint(store: Store, project: str, depends, cache: dict | None = None) -> dict[str, str]:
    cache = {} if cache is None else cache
    out = {}
    for d in depends:
        if d not in cache:
            cache[d] = facet(store, project, d)
        out[d] = cache[d]
    return out


def readiness(store: Store, project: str, depends, cache: dict | None = None) -> dict:
    """Facts the output reads, live: how many, and how many still proposed (rejected ones are left out)."""
    cache = {} if cache is None else cache
    unconfirmed = total = 0
    for d in depends:
        key = ("ready", d)
        if key not in cache:
            if d.startswith("nodes:"):
                q, a = "SELECT status, COUNT(*) FROM nodes WHERE project = ? AND kind = ? GROUP BY status", \
                    (project, d.split(":", 1)[1])
            elif d == "edges" or d.startswith("edges:"):
                q, a = "SELECT status, COUNT(*) FROM edges WHERE project = ?", [project]
                if ":" in d:
                    q, a = q + " AND rel = ?", a + [d.split(":", 1)[1]]
                q += " GROUP BY status"
            elif d.startswith("table:") and _table_exists(store, d[6:]) and _has_status(store, d[6:]):
                q, a = f"SELECT status, COUNT(*) FROM {d[6:]} WHERE project = ? GROUP BY status", (project,)
            else:
                cache[key] = (0, 0)
                continue
            counts = dict(store.conn.execute(q, a).fetchall())
            cache[key] = (counts.get("proposed", 0), counts.get("proposed", 0) + counts.get("confirmed", 0))
        u, t = cache[key]
        unconfirmed += u
        total += t
    return {"unconfirmed": unconfirmed, "total": total}


def _has_status(store: Store, table: str) -> bool:
    try:
        store.conn.execute(f"SELECT status FROM {table} LIMIT 1").fetchall()
        return True
    except Exception:  # noqa: BLE001
        try:
            store.conn.rollback()
        except Exception:  # noqa: BLE001
            pass
        return False


# ------------------------------------------------------------------------------------------------ settings

def settings(store: Store, project: str) -> dict:
    _ensure(store)
    r = store.conn.execute("SELECT profile, auto_rebuild FROM output_settings WHERE project = ?",
                           (project,)).fetchone()
    return {"profile": (r["profile"] if r else None) or None, "auto_rebuild": bool(r["auto_rebuild"]) if r else False}


def save_settings(store: Store, project: str, profile: str | None = None, auto_rebuild: bool | None = None) -> dict:
    """A person's choices for the project: a profile ("" goes back to the project's own) and auto-rebuild."""
    _ensure(store)
    cur = settings(store, project)
    if profile is not None:
        if profile:
            load_profile(profile)  # raises ProfileError when it does not exist or is invalid
        cur["profile"] = profile or None
    if auto_rebuild is not None:
        cur["auto_rebuild"] = bool(auto_rebuild)
    with store.conn:
        store.conn.execute("DELETE FROM output_settings WHERE project = ?", (project,))
        store.conn.execute("INSERT INTO output_settings (project, profile, auto_rebuild) VALUES (?, ?, ?)",
                           (project, cur["profile"], int(cur["auto_rebuild"])))
    return cur


def project_profile(store: Store, project: str):
    chosen = settings(store, project)["profile"]
    try:
        return profile_for(project, chosen)
    except ProfileError:
        return profile_for(project)  # a chosen profile that went away: the project's own


# --------------------------------------------------------------------------------------------------- build

def context(store: Store, project: str, km: KnowledgeModel, output: Output | None = None) -> BuildContext:
    return BuildContext(store, project, km, project_profile(store, project), revision(store, project),
                        title=output.title if output else "")


def record(store: Store, project: str, output: str) -> dict | None:
    _ensure(store)
    r = store.conn.execute("SELECT * FROM output_builds WHERE project = ? AND output = ?",
                           (project, output)).fetchone()
    if not r:
        return None
    d = dict(r)
    for k in ("fingerprint", "files", "notes", "facts"):
        d[k] = json.loads(d[k] or ("{}" if k == "fingerprint" else "[]"))
    return d


def build(store: Store, project: str, output_id: str, km: KnowledgeModel, by: str = "", blobs=None) -> dict:
    """Build one output, keep its files, record what it read. Returns its card. A builder's error is recorded on
    the card (the last good files stay) and raised."""
    _ensure(store)
    blobs = blobs or get_blobs()
    out = get(output_id)
    ctx = context(store, project, km, out)
    if why := out.available(ctx):
        raise OutputUnavailable(why)
    fp = fingerprint(store, project, out.depends)  # before the build: a change made meanwhile shows as stale
    t0 = time.perf_counter()
    try:
        built = out.build(ctx)
    except Exception as e:  # noqa: BLE001
        with store.conn:
            if record(store, project, output_id):
                store.conn.execute("UPDATE output_builds SET error = ? WHERE project = ? AND output = ?",
                                   (f"{type(e).__name__}: {e}", project, output_id))
            else:
                store.conn.execute(
                    "INSERT INTO output_builds (project, output, built_at, error, built_by) VALUES (?, ?, ?, ?, ?)",
                    (project, output_id, ctx.now.isoformat(timespec="seconds"), f"{type(e).__name__}: {e}", by))
        raise
    seconds = round(time.perf_counter() - t0, 2)
    prefix = blob_prefix(project, output_id)
    for key in blobs.list(prefix):
        blobs.delete(key)
    files = []
    for f in built.files:
        stem, _, ext = f.name.rpartition(".")
        blobs.put(f"{prefix}/{f.name}", f.data, f.media)
        files.append({"name": f.name, "label": f.label, "media": f.media, "size": len(f.data),
                      "download": ctx.profile.name_for(project, stem, ext, ctx.now, ctx.revision)})
    with store.conn:
        store.conn.execute("DELETE FROM output_builds WHERE project = ? AND output = ?", (project, output_id))
        store.conn.execute(
            "INSERT INTO output_builds (project, output, built_at, revision, fingerprint, profile, profile_digest,"
            " unconfirmed, total, files, notes, facts, seconds, built_by, error)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,NULL)",
            (project, output_id, ctx.now.isoformat(timespec="seconds"), ctx.revision, json.dumps(fp),
             ctx.profile.scope, ctx.profile.digest(), built.unconfirmed, built.total, json.dumps(files),
             json.dumps(built.notes), json.dumps(built.fact_ids), seconds, by))
    return card(store, project, out, km)


def live_readiness(store: Store, project: str, out: Output, rec: dict | None, ctx: BuildContext,
                   cache: dict) -> dict | None:
    """What the output would ship now that is still proposed: counted as its builder counts (its `readiness`), or
    over the facts its last build named, or over its `depends`. None: known once it is built."""
    if rec and rec.get("files") and rec.get("facts"):
        ids = rec["facts"]
        status: dict = {}
        for i in range(0, len(ids), 500):
            chunk = ids[i:i + 500]
            status |= dict(store.conn.execute(
                f"SELECT id, status FROM nodes WHERE project = ? AND id IN ({','.join('?' * len(chunk))})",
                (project, *chunk)).fetchall())
        live = [v for v in status.values() if v != "rejected"]
        return {"unconfirmed": live.count("proposed"), "total": len(live)}
    if out.readiness is not None:
        r = out.readiness(ctx)
        return None if r is None else {"unconfirmed": r[0], "total": r[1]}
    return readiness(store, project, out.depends, cache)


def stale_because(store: Store, project: str, out: Output, rec: dict | None, profile=None,
                  cache: dict | None = None) -> list[str]:
    """What changed since the output was built, in words ("points", "links", "the contractor profile"); [] when
    it is up to date or was never built."""
    if not rec or not rec.get("files"):
        return []
    now = fingerprint(store, project, out.depends, cache)
    why = [FACET_LABELS.get(k, k.split(":", 1)[-1].replace("_", " ")) for k, v in now.items()
           if rec["fingerprint"].get(k) != v]
    profile = profile or project_profile(store, project)
    if out.profile_aware and (rec["profile"] != profile.scope or rec["profile_digest"] != profile.digest()):
        why.append("the contractor profile")
    return why


def card(store: Store, project: str, out: Output, km: KnowledgeModel, cache: dict | None = None,
         ctx: BuildContext | None = None) -> dict:
    cache = {} if cache is None else cache
    ctx = ctx or context(store, project, km, out)
    ctx.title = out.title
    rec = record(store, project, out.id)
    why_not = out.available(ctx)
    stale = stale_because(store, project, out, rec, ctx.profile, cache) if not why_not else []
    if why_not:
        status = "unavailable"
    elif not rec or not rec.get("files"):
        status = "failed" if rec and rec.get("error") else "not_built"
    else:
        status = "stale" if stale else "fresh"
    built = None
    if rec and rec.get("files"):
        built = {k: rec[k] for k in ("built_at", "revision", "unconfirmed", "total", "files", "notes", "seconds",
                                     "built_by", "profile", "error")}
    return {"id": out.id, "title": out.title, "package": out.package, "group": out.group,
            "description": out.description, "formats": list(out.formats), "status": status,
            "unavailable": why_not, "stale_because": stale, "error": rec.get("error") if rec else None,
            "readiness": live_readiness(store, project, out, rec, ctx, cache), "built": built,
            "profile_aware": out.profile_aware}


def cards(store: Store, project: str, km: KnowledgeModel) -> dict:
    """The page: every output's card, the planned ones, the profile and the settings."""
    cache: dict = {}
    ctx = context(store, project, km)
    items = [card(store, project, o, km, cache, ctx) for o in outputs()]
    items += [{"id": f"planned:{p.package}", "title": p.title, "package": p.package, "group": p.group,
               "description": p.description, "formats": list(p.formats), "status": "planned",
               "unavailable": f"Not built yet: {p.package} adds it ({p.wave}).", "stale_because": [],
               "error": None, "readiness": None, "built": None, "profile_aware": True} for p in planned()]
    return {"project": project, "revision": ctx.revision, "outputs": items,
            "profile": ctx.profile.as_dict(), "settings": settings(store, project),
            "counts": {s: sum(1 for c in items if c["status"] == s) for s in
                       ("fresh", "stale", "not_built", "failed", "unavailable", "planned")}}


def rebuild_stale(store: Store, project: str, km: KnowledgeModel, by: str = "", include_unbuilt: bool = False,
                  blobs=None, progress=None) -> dict:
    """Rebuild every stale output (and the never-built ones with include_unbuilt). Returns {built, failed}.
    `progress(n, of, output, state, error)` hears each one start (state "building") and end ("built" or "failed"),
    so a long rebuild says how far it is (ux-review S11)."""
    built, failed = [], {}
    cache: dict = {}
    ctx = context(store, project, km)
    say = progress or (lambda *a: None)
    todo = [o for o in outputs()
            if (c := card(store, project, o, km, cache, ctx))["status"] == "stale"
            or (include_unbuilt and c["status"] in ("not_built", "failed"))]
    for n, o in enumerate(todo, 1):
        say(n, len(todo), o, "building", None)
        try:
            build(store, project, o.id, km, by=by, blobs=blobs)
            built.append(o.id)
            say(n, len(todo), o, "built", None)
        except Exception as e:  # noqa: BLE001 - one output failing does not stop the others
            failed[o.id] = f"{type(e).__name__}: {e}"
            say(n, len(todo), o, "failed", failed[o.id])
    return {"built": built, "failed": failed}


def download(store: Store, project: str, output_id: str, file: str | None = None, blobs=None) -> tuple[str, bytes, str]:
    """(download name, bytes, media type): one file of the last build, or every file in a zip."""
    blobs = blobs or get_blobs()
    rec = record(store, project, output_id)
    if not rec or not rec.get("files"):
        raise FileNotFoundError(f"{output_id} has not been built for {project}")
    files = rec["files"]
    if file is None and len(files) == 1:
        file = files[0]["name"]
    if file is not None:
        f = next((x for x in files if x["name"] == file), None)
        data = blobs.get(f"{blob_prefix(project, output_id)}/{file}") if f else None
        if data is None:
            raise FileNotFoundError(f"no file {file!r} in the last build of {output_id}")
        return f["download"], data, f["media"]
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for f in files:
            data = blobs.get(f"{blob_prefix(project, output_id)}/{f['name']}")
            if data is not None:
                z.writestr(f["download"], data)
    try:
        prof = load_profile(rec["profile"])
    except ProfileError:
        prof = load_profile()
    when = datetime.fromisoformat(rec["built_at"])
    return prof.name_for(project, output_id, "zip", when, rec["revision"]), buf.getvalue(), "application/zip"
