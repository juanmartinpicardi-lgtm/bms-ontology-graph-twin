"""The journal (plan-delivery §6.4, spec-memory-skills M4): every action and decision a person makes, once that
person has agreed to be recorded. It is the evidence memory learns from.

    ask_consent(store, "ana")                    True when the app should ask Ana (she was never asked)
    set_consent(store, "ana", True)              Ana agrees; False switches recording off (and keeps what is there)
    recording(store, "ana")                      is Ana's work recorded now?
    record(store, "review", "ana", "Fixed 2 points to Occupancy_Command", {...}, project=P, action="fix")
                                                 -> episode id, or None when Ana has not agreed (nothing is written)
    episodes(store, person="ana")                her journal, newest first
    search(store, "occupied status", person="ana")   FTS5 word search over summary and detail
    forget(store, "ana", [ids]) · forget_all(store, "ana")   a person deletes her own episodes, nobody else's

Consent is per person: nothing is recorded for a person until that person says yes, and nothing more once they say
no. A person is a free-text name, as on the review screen (no login yet); names are compared without case.

What lands here (each hook writes one episode; `kind` is the area, `action` what was done):
    review          accept, fix, reject, move, accept_edges, reject_edges, accept_agreed   (review.py)
    setup_answer    confirmed, fixed, rejected, spot, undo                                 (intake/state.py)
    agent           a question to the agent and its answer                                  (agent/chat.py)
    rule            a rule saved (with its scope) or refused                                (curator.py)
    memory          an entry remembered, edited, paused, resumed or forgotten               (memory.py)
    note            a note added (tribal knowledge)                                         (notes hooks)
    teach           "remember that ..." typed by a person
    io_plan, edit   later: I/O plan edits, swaps and adds (D3, D4)

An episode may carry a `signature`: what makes two edits "the same edit" (for example a setup fix of the field
"name" from "AHU" to "Air handler"). The curator counts signatures to ask "Save this as a rule?" (curator.py).

Tables (kept apart from the graph tables, so the Postgres layer can move them on their own):
    journal_consent   person -> recording on or off, when asked, when changed, history
    episodes          id, kind, action, project, scopes, person, summary, detail (JSON), signature, created_at,
                      curated
    episodes_fts      FTS5 over summary and detail, kept in step by triggers (SQLite only; Postgres searches
                      with ILIKE)
"""

from __future__ import annotations

import json
import re
import sqlite3
import uuid
from datetime import datetime, timezone

from .db.store import Store

KINDS = ("review", "setup_answer", "setup_published", "agent", "rule", "memory", "note", "teach", "io_plan", "edit",
         "niagara")

SCHEMA = """
CREATE TABLE IF NOT EXISTS journal_consent (
    person      TEXT PRIMARY KEY,               -- the name, lower case
    name        TEXT NOT NULL,                  -- as the person wrote it
    recording   INTEGER NOT NULL CHECK (recording IN (0, 1)),
    asked_at    TEXT NOT NULL,
    changed_at  TEXT NOT NULL,
    history     TEXT NOT NULL DEFAULT '[]'      -- JSON: [{recording, at}]
);
CREATE TABLE IF NOT EXISTS episodes (
    id          TEXT PRIMARY KEY,
    kind        TEXT NOT NULL,
    action      TEXT NOT NULL DEFAULT '',
    project     TEXT NOT NULL DEFAULT '',
    scopes      TEXT NOT NULL DEFAULT '[]',     -- JSON list of the scopes the episode touches
    person      TEXT NOT NULL,                  -- lower case, as in journal_consent
    summary     TEXT NOT NULL,
    detail      TEXT NOT NULL DEFAULT '{}',     -- JSON: before/after, ids, refs
    signature   TEXT NOT NULL DEFAULT '',       -- what makes two edits the same edit (curator.py)
    created_at  TEXT NOT NULL,
    curated     INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS episodes_person ON episodes (person, created_at);
CREATE INDEX IF NOT EXISTS episodes_signature ON episodes (signature);
CREATE VIRTUAL TABLE IF NOT EXISTS episodes_fts USING fts5(summary, detail, content='episodes', content_rowid='rowid');
CREATE TRIGGER IF NOT EXISTS episodes_ai AFTER INSERT ON episodes BEGIN
    INSERT INTO episodes_fts (rowid, summary, detail) VALUES (new.rowid, new.summary, new.detail);
END;
CREATE TRIGGER IF NOT EXISTS episodes_ad AFTER DELETE ON episodes BEGIN
    INSERT INTO episodes_fts (episodes_fts, rowid, summary, detail) VALUES ('delete', old.rowid, old.summary,
                                                                            old.detail);
END;
CREATE TRIGGER IF NOT EXISTS episodes_au AFTER UPDATE OF summary, detail ON episodes BEGIN
    INSERT INTO episodes_fts (episodes_fts, rowid, summary, detail) VALUES ('delete', old.rowid, old.summary,
                                                                            old.detail);
    INSERT INTO episodes_fts (rowid, summary, detail) VALUES (new.rowid, new.summary, new.detail);
END;
"""

# On Postgres there is no FTS5: the two tables without the index and its triggers. `search` then matches every word
# with ILIKE over summary and detail (a journal holds thousands of episodes, not millions).
PG_SCHEMA = SCHEMA.split("CREATE VIRTUAL TABLE", 1)[0]


def _on_postgres(store: Store) -> bool:
    return type(store.conn).__name__ == "PgConnection"


def ensure_schema(store: Store) -> None:
    """The journal's tables, made on first use. On Postgres a missing table raises psycopg's own error (not
    sqlite3.OperationalError), and the FTS5 index does not exist there: the guided setup's answers and Finish
    failed with "relation episodes_fts does not exist" until this checked the backend first."""
    pg = _on_postgres(store)
    try:
        store.conn.execute("SELECT 1 FROM episodes LIMIT 0" if pg else "SELECT 1 FROM episodes_fts LIMIT 0")
        store.conn.execute("SELECT 1 FROM journal_consent LIMIT 0")
    except sqlite3.OperationalError:
        store.conn.executescript(SCHEMA)
    except Exception:  # noqa: BLE001 - Postgres: psycopg.errors.UndefinedTable
        if not pg:
            raise
        store.conn.rollback()
        store.conn.executescript(PG_SCHEMA)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def person_key(name: str | None) -> str:
    return " ".join((name or "").split()).lower()


# consent -----------------------------------------------------------------------------------------------------------

def consent(store: Store, person: str) -> dict | None:
    """The person's answer: {recording, asked_at, changed_at, history}, or None when never asked."""
    ensure_schema(store)
    r = store.conn.execute("SELECT * FROM journal_consent WHERE person = ?", (person_key(person),)).fetchone()
    if r is None:
        return None
    return dict(r) | {"recording": bool(r["recording"]), "history": json.loads(r["history"])}


def ask_consent(store: Store, person: str) -> bool:
    """True when the app should ask this person whether their work may be recorded (asked once, ever)."""
    return bool(person_key(person)) and consent(store, person) is None


def set_consent(store: Store, person: str, recording: bool) -> dict:
    """The person's yes (True) or no (False). A no stops recording; what is already there stays until the person
    deletes it (forget, forget_all)."""
    key = person_key(person)
    if not key:
        raise ValueError("consent needs the person's name")
    ensure_schema(store)
    now = _now()
    old = consent(store, person)
    history = (old["history"] if old else []) + [{"recording": bool(recording), "at": now}]
    with store.conn:
        store.conn.execute(
            "INSERT INTO journal_consent (person, name, recording, asked_at, changed_at, history)"
            " VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT (person) DO UPDATE SET recording = excluded.recording,"
            " changed_at = excluded.changed_at, history = excluded.history, name = excluded.name",
            (key, " ".join(person.split()), int(bool(recording)), now, now, json.dumps(history)))
    return consent(store, person)


def recording(store: Store, person: str | None) -> bool:
    c = consent(store, person) if person_key(person) else None
    return bool(c and c["recording"])


# write -------------------------------------------------------------------------------------------------------------

def record(store: Store, kind: str, person: str | None, summary: str, detail: dict | None = None, *,
           project: str = "", action: str = "", scopes: list[str] | None = None, signature: str = "") -> str | None:
    """One episode, only when `person` agreed to be recorded. Returns its id, or None (nothing written)."""
    if kind not in KINDS:
        raise ValueError(f"kind must be one of {', '.join(KINDS)}, not {kind!r}")
    if not summary.strip():
        raise ValueError("an episode needs a summary")
    if not recording(store, person):
        return None
    eid = "e-" + uuid.uuid4().hex[:10]
    with store.conn:
        store.conn.execute(
            "INSERT INTO episodes (id, kind, action, project, scopes, person, summary, detail, signature, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (eid, kind, action, project or "", json.dumps(scopes or []), person_key(person), summary.strip(),
             json.dumps(detail or {}, ensure_ascii=False, default=str), signature, _now()))
    return eid


def mark_curated(store: Store, ids: list[str]) -> None:
    ensure_schema(store)
    with store.conn:
        store.conn.executemany("UPDATE episodes SET curated = 1 WHERE id = ?", [(i,) for i in ids])


# read --------------------------------------------------------------------------------------------------------------

def _row(r) -> dict:
    d = dict(r)
    d["scopes"] = json.loads(d["scopes"] or "[]")
    d["detail"] = json.loads(d["detail"] or "{}")
    d["curated"] = bool(d["curated"])
    return d


def _where(person: str | None, project: str | None, kind: str | None, action: str | None,
           signature: str | None) -> tuple[str, list]:
    q, args = [], []
    for col, val in (("person", person_key(person) if person else None), ("project", project), ("kind", kind),
                     ("action", action), ("signature", signature)):
        if val:
            q.append(f"e.{col} = ?")
            args.append(val)
    return (" AND ".join(q) or "1 = 1"), args


def episodes(store: Store, person: str | None = None, project: str | None = None, kind: str | None = None, *,
             action: str | None = None, signature: str | None = None, limit: int = 200) -> list[dict]:
    """Episodes, newest first. A person's own journal: person=<their name>."""
    ensure_schema(store)
    where, args = _where(person, project, kind, action, signature)
    return [_row(r) for r in store.conn.execute(
        f"SELECT e.* FROM episodes e WHERE {where} ORDER BY e.created_at DESC, e.rowid DESC LIMIT ?",
        [*args, limit])]


def episode(store: Store, eid: str) -> dict | None:
    ensure_schema(store)
    r = store.conn.execute("SELECT * FROM episodes WHERE id = ?", (eid,)).fetchone()
    return _row(r) if r else None


WORD = re.compile(r"[\w%-]+", re.UNICODE)


def fts_query(text: str) -> str:
    """Words as an FTS5 query: every word must appear (prefix match on the last), quoted so no word is an operator."""
    words = [w.replace('"', "") for w in WORD.findall(text or "")]
    if not words:
        return ""
    return " ".join(f'"{w}"' for w in words[:-1]) + (" " if len(words) > 1 else "") + f'"{words[-1]}"*'


def search(store: Store, query: str, person: str | None = None, project: str | None = None,
           kind: str | None = None, limit: int = 20) -> list[dict]:
    """Episodes whose summary or detail has every word of `query`, best match first."""
    ensure_schema(store)
    q = fts_query(query)
    if not q:
        return episodes(store, person, project, kind, limit=limit)
    where, args = _where(person, project, kind, None, None)
    if _on_postgres(store):
        words = [w.replace('"', "") for w in WORD.findall(query or "")]
        like = " AND ".join("(summary LIKE ? OR detail LIKE ?)" for _ in words)  # LIKE is ILIKE on Postgres
        pat = [x for w in words for x in (f"%{w}%", f"%{w}%")]
        rows = store.conn.execute(f"SELECT * FROM episodes e WHERE {like} AND {where} ORDER BY created_at DESC LIMIT ?",
                                  [*pat, *args, limit])
        return [_row(r) for r in rows]
    rows = store.conn.execute(
        f"SELECT e.*, bm25(episodes_fts) AS rank FROM episodes_fts f JOIN episodes e ON e.rowid = f.rowid"
        f" WHERE episodes_fts MATCH ? AND {where} ORDER BY rank LIMIT ?", [q, *args, limit])
    return [{k: v for k, v in _row(r).items() if k != "rank"} for r in rows]


def signature_count(store: Store, signature: str, project: str | None = None) -> int:
    ensure_schema(store)
    q, args = "SELECT COUNT(*) FROM episodes WHERE signature = ?", [signature]
    if project:
        q, args = q + " AND project = ?", args + [project]
    return store.conn.execute(q, args).fetchone()[0]


def repeated(store: Store, kind: str | None = None, project: str | None = None, at_least: int = 2) -> list[dict]:
    """Signatures seen `at_least` times: {signature, n, episodes (ids, oldest first), people, project}."""
    ensure_schema(store)
    q, args = "SELECT * FROM episodes WHERE signature != ''", []
    if kind:
        q, args = q + " AND kind = ?", args + [kind]
    if project:
        q, args = q + " AND project = ?", args + [project]
    groups: dict[tuple[str, str], list] = {}
    for r in store.conn.execute(q + " ORDER BY created_at, rowid", args):
        groups.setdefault((r["signature"], r["project"]), []).append(r)
    return [{"signature": sig, "project": proj, "n": len(rows), "episodes": [r["id"] for r in rows],
             "people": sorted({r["person"] for r in rows}), "detail": json.loads(rows[-1]["detail"] or "{}"),
             "kind": rows[-1]["kind"]}
            for (sig, proj), rows in groups.items() if len(rows) >= at_least]


# a person's control over their own journal -------------------------------------------------------------------------

def forget(store: Store, person: str, ids: list[str]) -> int:
    """Delete some of the person's own episodes. Episodes of other people are left alone. Returns how many went."""
    ensure_schema(store)
    key = person_key(person)
    if not key:
        raise ValueError("forget needs the person's name")
    with store.conn:
        cur = store.conn.executemany("DELETE FROM episodes WHERE id = ? AND person = ?", [(i, key) for i in ids])
    return cur.rowcount if cur.rowcount >= 0 else 0


def forget_all(store: Store, person: str) -> int:
    """Delete every episode of the person."""
    ensure_schema(store)
    key = person_key(person)
    if not key:
        raise ValueError("forget_all needs the person's name")
    with store.conn:
        cur = store.conn.execute("DELETE FROM episodes WHERE person = ?", (key,))
    return cur.rowcount


def summary(store: Store, person: str) -> dict:
    """What the person's journal page shows at the top: consent, how many episodes per kind, first and last."""
    ensure_schema(store)
    key = person_key(person)
    rows = store.conn.execute("SELECT kind, COUNT(*) n, MIN(created_at) first, MAX(created_at) last FROM episodes"
                              " WHERE person = ? GROUP BY kind", (key,)).fetchall()
    return {"person": key, "consent": consent(store, person), "total": sum(r["n"] for r in rows),
            "by_kind": {r["kind"]: r["n"] for r in rows},
            "first": min((r["first"] for r in rows), default=None), "last": max((r["last"] for r in rows), default=None)}
