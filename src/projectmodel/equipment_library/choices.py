"""Make-and-model choices per project, kept in the project's SQLite store (table `library_choices`), one row per unit.

Each row is a fact: the unit, its manufacturer, model and library entry, and its source (file and page), method
(parsed | rule | llm | human), confidence and status (proposed | confirmed | rejected). A machine run replaces the
machine rows of a project; a person's decision (method human, status confirmed) stays until the person changes it.
The table belongs to this package: it is created here, next to the store's own tables, and nothing else writes it.
"""
from __future__ import annotations

import json

from ..db.store import Store

SCHEMA = """
CREATE TABLE IF NOT EXISTS library_choices (
    project      TEXT NOT NULL,
    unit         TEXT NOT NULL,
    family       TEXT,
    manufacturer TEXT,
    model        TEXT,
    entry        TEXT,
    representative INTEGER NOT NULL DEFAULT 0,
    needs_seek   INTEGER NOT NULL DEFAULT 0,
    evidence     TEXT NOT NULL,
    candidates   TEXT NOT NULL DEFAULT '[]',
    source_file  TEXT NOT NULL DEFAULT '',
    source_ref   TEXT NOT NULL DEFAULT '',
    method       TEXT NOT NULL CHECK (method IN ('parsed', 'rule', 'template', 'llm', 'human', 'document')),
    confidence   REAL NOT NULL CHECK (confidence BETWEEN 0 AND 1),
    status       TEXT NOT NULL DEFAULT 'proposed' CHECK (status IN ('proposed', 'confirmed', 'rejected')),
    why          TEXT NOT NULL DEFAULT '',
    decided_by   TEXT,
    revision     INTEGER NOT NULL DEFAULT 0,
    updated_at   TEXT NOT NULL DEFAULT (datetime('now')),
    PRIMARY KEY (project, unit)
);
"""


def _ensure(store: Store) -> None:
    store.conn.executescript(SCHEMA)


def save(store: Store, project: str, facts: list[dict], revision: int = 0) -> dict:
    """Write a run's choices (resolve.as_fact). People's decisions are kept; other machine rows are replaced."""
    _ensure(store)
    kept = {r["unit"] for r in store.conn.execute(
        "SELECT unit FROM library_choices WHERE project = ? AND method = 'human'", (project,))}
    written = 0
    with store.conn:
        store.conn.execute("DELETE FROM library_choices WHERE project = ? AND method != 'human'", (project,))
        for f in facts:
            d = f["data"]
            if d["unit"] in kept:
                continue
            src = f.get("src") or {}
            ref = ", ".join(f"{k} {src[k]}" for k in ("sheet", "page", "section", "row") if src.get(k))
            store.conn.execute(
                "INSERT INTO library_choices (project, unit, family, manufacturer, model, entry, representative, "
                "needs_seek, evidence, candidates, source_file, source_ref, method, confidence, status, why, revision)"
                " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (project, d["unit"], d.get("family"), d.get("manufacturer"), d.get("model"), d.get("entry"),
                 int(d.get("representative", False)), int(d.get("needs_seek", False)), d["evidence"],
                 json.dumps(d.get("candidates", [])), src.get("file", ""), ref, f["method"], f["conf"],
                 f.get("status", "proposed"), d.get("why", ""), revision))
            written += 1
    return {"written": written, "kept_human": len(kept)}


def rows(store: Store, project: str) -> list[dict]:
    _ensure(store)
    out = []
    for r in store.conn.execute("SELECT * FROM library_choices WHERE project = ? ORDER BY unit", (project,)):
        d = dict(r)
        d["candidates"] = json.loads(d["candidates"])
        d["representative"], d["needs_seek"] = bool(d["representative"]), bool(d["needs_seek"])
        out.append(d)
    return out


def decide(store: Store, project: str, unit: str, *, manufacturer: str | None, model: str | None,
           entry: str | None, by: str, status: str = "confirmed", why: str = "") -> dict:
    """A person's choice for a unit (pick a candidate, type a model, reject): method human, kept across runs."""
    _ensure(store)
    if status not in ("confirmed", "rejected"):
        raise ValueError("a person confirms or rejects")
    old = next((r for r in rows(store, project) if r["unit"] == unit), None)
    with store.conn:
        store.conn.execute(
            "INSERT OR REPLACE INTO library_choices (project, unit, family, manufacturer, model, entry, "
            "representative, needs_seek, evidence, candidates, source_file, source_ref, method, confidence, status, "
            "why, decided_by, revision, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,'human',1.0,?,?,?,?,datetime('now'))",
            (project, unit, old["family"] if old else None, manufacturer, model, entry, int(entry is None),
             int(bool(manufacturer and model and entry is None)), old["evidence"] if old else "none",
             json.dumps(old["candidates"] if old else []), old["source_file"] if old else "",
             old["source_ref"] if old else "", status, why or f"chosen by {by}", by,
             old["revision"] if old else 0))
    return next(r for r in rows(store, project) if r["unit"] == unit)
