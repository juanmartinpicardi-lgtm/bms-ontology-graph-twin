"""Revisions of a building's documents: upload a revised document, see what it changes, accept or reject it.

    rev = upload(store, "troop-d/documents", "schedules", "M-401 rev B.pdf", data, person="ana@example.com")
    rev["items"]     the diff: units, points and links added, removed, changed or renamed, and sequence setpoints,
                     each with its source (file, sheet, page) and its before and after values
    rev["impact"]    what it touches: point schedule rows, I/O plan devices, order lines, system-test scenarios,
                     graphics and 3D views, outputs (impact.py)
    decide(store, project, rev["revision"], "accept", person="ana@example.com")            accept everything
    decide(store, project, rev["revision"], "reject", ["a1b2c3d4e5f6"], person=...)        reject one item

Nothing changes in the graph at upload. The revised document is read in a copy of the setup (staging.py); its facts
wait here as `proposed` items under the revision number they will get. Accepting an item writes exactly the facts it
covers into the graph: each source's statement for that fact is replaced by the revised one (Store.write_source), the
rows it changes carry the revision number, every other row keeps its own. Rejecting an item leaves the graph as it is.
When no item is left proposed the revision closes:
    - something accepted: the revised setup becomes the building's setup (the old files and state stay readable under
      the revision's before/ folder), and each rejected item is kept out for good by a person's decision in the store
      (source review: a rejected new fact is stored rejected, a removal or change a person refused keeps the old row,
      confirmed by them), so publishing the setup again does not bring it back;
    - nothing accepted: the setup stays as it was.
Statuses then follow the store's rules (db/store.py): a fact the person accepted into the graph is settled like any
other source's fact.

The old revision stays readable: every item keeps the graph's values before it, and the revision keeps the setup as it
was (staging.before). Every upload, accept and reject is an episode in the person's journal (D5
memory_hooks.action, kind review), for people who agreed to be recorded.

Tables (created here, like outputs/state.py does its own): change_revisions, change_items.
"""
from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from pathlib import Path

from .. import memory_hooks
from ..db.store import REVIEW, Store
from . import diff as D
from . import impact as I
from . import staging

SCHEMA = """
CREATE TABLE IF NOT EXISTS change_revisions (
    project      TEXT NOT NULL,
    revision     INTEGER NOT NULL,            -- the graph revision its facts get when accepted
    step         TEXT NOT NULL,               -- the setup step the document belongs to
    file         TEXT NOT NULL,
    replaced     TEXT NOT NULL DEFAULT '',    -- the file it replaces
    status       TEXT NOT NULL,               -- proposed | accepted | partial | rejected | no_change
    base_revision INTEGER NOT NULL DEFAULT 0, -- the graph revision it was compared with
    uploaded_by  TEXT NOT NULL DEFAULT '',
    uploaded_at  TEXT NOT NULL,
    decided_by   TEXT,
    decided_at   TEXT,
    counts       TEXT NOT NULL DEFAULT '{}',
    impact       TEXT NOT NULL DEFAULT '{}',
    log          TEXT NOT NULL DEFAULT '[]',
    seconds      REAL NOT NULL DEFAULT 0,
    PRIMARY KEY (project, revision)
);
CREATE TABLE IF NOT EXISTS change_items (
    project      TEXT NOT NULL,
    revision     INTEGER NOT NULL,
    item         TEXT NOT NULL,
    n            INTEGER NOT NULL,            -- its place in the list
    area         TEXT NOT NULL,               -- graph | sequence
    element      TEXT NOT NULL,               -- node | edge | sequence
    kind         TEXT NOT NULL,               -- a node's kind, an edge's relation, sequence
    op           TEXT NOT NULL,               -- added | removed | changed | renamed
    label        TEXT NOT NULL,
    keys         TEXT NOT NULL,
    before       TEXT,
    after        TEXT,
    fields       TEXT NOT NULL DEFAULT '[]',
    source_file  TEXT NOT NULL DEFAULT '',
    source_ref   TEXT NOT NULL DEFAULT '',
    row_change   INTEGER NOT NULL DEFAULT 1,
    status       TEXT NOT NULL DEFAULT 'proposed',   -- proposed | accepted | rejected
    decided_by   TEXT,
    decided_at   TEXT,
    PRIMARY KEY (project, revision, item)
);
"""
DOC_INPUT = "documents"


class ChangeError(ValueError):
    pass


def ensure(store: Store) -> None:
    store.conn.executescript(SCHEMA)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def intake_of(project: str):
    """The guided setup a project was published from."""
    from ..intake import state
    site, _, inp = project.partition("/")
    if inp != DOC_INPUT:
        raise ChangeError(f"{project}: only a building set up from its documents can take a revised document")
    it = state.Intake(site, root=state.INTAKE_DIR)
    if it.s is None:
        raise ChangeError(f"{project}: its guided setup is not on this server")
    return it


def _graph_revision(store: Store, project: str) -> int:
    return store.conn.execute("SELECT COALESCE(MAX(revision), 0) FROM runs WHERE project = ?", (project,)).fetchone()[0]


def _next_revision(store: Store, project: str) -> int:
    ensure(store)
    mine = store.conn.execute("SELECT COALESCE(MAX(revision), 0) FROM change_revisions WHERE project = ?",
                              (project,)).fetchone()[0]
    return max(_graph_revision(store, project), mine) + 1


def _journal(store: Store, person: str | None, summary: str, project: str, action: str, detail: dict) -> dict:
    return memory_hooks.action(store, "review", person, summary, project=project, action=action, detail=detail)


# ---------------------------------------------------------------------------------------------------------- upload

def upload(store: Store, project: str, step: str, filename: str, data: bytes, *, person: str = "",
           log=lambda m: None) -> dict:
    """Read a revised document and record its diff and impact as a proposed revision. The graph does not change."""
    ensure(store)
    it = intake_of(project)
    if not store.conn.execute("SELECT 1 FROM nodes WHERE project = ? LIMIT 1", (project,)).fetchone():
        raise ChangeError(f"{project} has not been published yet: finish its guided setup first")
    open_ = store.conn.execute("SELECT revision FROM change_revisions WHERE project = ? AND status = 'proposed'",
                               (project,)).fetchone()
    if open_:
        raise ChangeError(f"Revision {open_[0]} is still waiting for a decision: accept or reject it first")
    t0 = time.perf_counter()
    rev = _next_revision(store, project)
    lines: list[str] = []

    def say(m: str) -> None:
        lines.append(m)
        log(m)

    replaced = [f["name"] for f in staging.replaced(it, step, filename)]
    base, st = staging.stage(it, step, filename, data, rev, say)
    before, after = D.statements_of(base), D.statements_of(st)
    items = D.graph_items(before, after, prefer=f"setup:{step}") + \
        D.sequence_items(base.facts(kind="sequence", live=True), st.facts(kind="sequence", live=True))
    say(f"Diff: {len(items)} items.")
    imp = I.compute(items, base, st, project, before, after) if items else \
        {a: [] for a, _ in I.AREAS} | {"notes": []}
    counts = D.counts(items) | {"impact": I.counts(imp)}
    with store.conn:
        store.conn.execute(
            "INSERT INTO change_revisions (project, revision, step, file, replaced, status, base_revision,"
            " uploaded_by, uploaded_at, counts, impact, log, seconds) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (project, rev, step, Path(filename).name, ", ".join(replaced), "proposed" if items else "no_change",
             _graph_revision(store, project), person or "", _now(), json.dumps(counts),
             json.dumps(imp, default=str), json.dumps(lines), round(time.perf_counter() - t0, 2)))
        store.conn.executemany(
            "INSERT INTO change_items (project, revision, item, n, area, element, kind, op, label, keys, before,"
            " after, fields, source_file, source_ref, row_change) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            [(project, rev, i["id"], n, i["area"], i["element"], i["kind"], i["op"], i["label"],
              json.dumps(i["keys"]), json.dumps(i["before"], default=str), json.dumps(i["after"], default=str),
              json.dumps(i["fields"], default=str), i["source_file"], i["source_ref"], int(i["row_change"]))
             for n, i in enumerate(items)])
    c = counts
    _journal(store, person, f"Uploaded {Path(filename).name} as revision {rev}: {c['added']} added, "
                            f"{c['removed']} removed, {c['changed'] + c['renamed']} changed", project,
             "revision_upload", {"revision": rev, "step": step, "file": Path(filename).name, "counts": counts})
    return get(store, project, rev)


# ----------------------------------------------------------------------------------------------------------- read

def _rev_row(store: Store, project: str, revision: int) -> dict:
    ensure(store)
    r = store.conn.execute("SELECT * FROM change_revisions WHERE project = ? AND revision = ?",
                           (project, revision)).fetchone()
    if r is None:
        raise ChangeError(f"No revision {revision} for {project}")
    d = dict(r)
    for k, empty in (("counts", "{}"), ("impact", "{}"), ("log", "[]")):
        d[k] = json.loads(d[k] or empty)
    return d


def items(store: Store, project: str, revision: int) -> list[dict]:
    ensure(store)
    out = []
    for r in store.conn.execute("SELECT * FROM change_items WHERE project = ? AND revision = ? ORDER BY n",
                                (project, revision)):
        d = dict(r)
        d["id"] = d.pop("item")
        for k in ("keys", "before", "after", "fields"):
            d[k] = json.loads(d[k]) if d[k] else None
        d["row_change"] = bool(d["row_change"])
        out.append(d)
    return out


def get(store: Store, project: str, revision: int) -> dict:
    r = _rev_row(store, project, revision)
    its = items(store, project, revision)
    r["items"] = its
    r["decided"] = {s: sum(i["status"] == s for i in its) for s in ("proposed", "accepted", "rejected")}
    return r


def listing(store: Store, project: str) -> list[dict]:
    """Every revision of the project, newest first (without its items)."""
    ensure(store)
    out = []
    for r in store.conn.execute("SELECT project, revision, step, file, replaced, status, base_revision, uploaded_by,"
                                " uploaded_at, decided_by, decided_at, counts FROM change_revisions WHERE project = ?"
                                " ORDER BY revision DESC", (project,)):
        d = dict(r)
        d["counts"] = json.loads(d["counts"] or "{}")
        out.append(d)
    return out


def latest(store: Store, project: str) -> int | None:
    ensure(store)
    r = store.conn.execute("SELECT MAX(revision) FROM change_revisions WHERE project = ?", (project,)).fetchone()
    return r[0] if r and r[0] is not None else None


# --------------------------------------------------------------------------------------------------------- decide

def decide(store: Store, project: str, revision: int, action: str, item_ids: list[str] | None = None, *,
           person: str = "", log=lambda m: None) -> dict:
    """Accept or reject items of a proposed revision (`item_ids` None: every item still proposed). Accepted items
    are written into the graph at once; the revision closes when none is left proposed."""
    if action not in ("accept", "reject"):
        raise ChangeError("action must be accept or reject")
    rev = get(store, project, revision)
    if rev["status"] != "proposed":
        raise ChangeError(f"Revision {revision} is {rev['status'].replace('_', ' ')}: nothing to decide")
    open_items = {i["id"]: i for i in rev["items"] if i["status"] == "proposed"}
    ids = list(open_items) if item_ids is None else list(dict.fromkeys(item_ids))
    unknown = [i for i in ids if i not in open_items]
    if unknown:
        raise ChangeError(f"Not proposed in revision {revision}: {', '.join(unknown[:5])}")
    if not ids:
        raise ChangeError("Nothing to decide")
    now = _now()
    status = "accepted" if action == "accept" else "rejected"
    with store.conn:
        store.conn.executemany("UPDATE change_items SET status = ?, decided_by = ?, decided_at = ? WHERE project = ?"
                               " AND revision = ? AND item = ?",
                               [(status, person or "", now, project, revision, i) for i in ids])
    it = intake_of(project)
    _, st = staging.staged(it, revision)
    if st is None:
        raise ChangeError(f"The documents of revision {revision} are no longer on this server")
    all_items = items(store, project, revision)
    if action == "accept" and any(open_items[i]["area"] == "graph" for i in ids):
        _apply(store, project, revision, it, st, [i for i in all_items if i["status"] == "accepted"], log)
    decided = [open_items[i] for i in ids]
    names = ", ".join(i["label"] for i in decided[:5]) + ("…" if len(decided) > 5 else "")
    res = _journal(store, person, f"{'Accepted' if action == 'accept' else 'Rejected'} {len(decided)} "
                                  f"{'change' if len(decided) == 1 else 'changes'} of revision {revision}: {names}",
                   project, f"revision_{action}",
                   {"revision": revision, "file": rev["file"],
                    "items": [{"id": i["id"], "op": i["op"], "label": i["label"], "kind": i["kind"]}
                              for i in decided[:200]]})
    if not any(i["status"] == "proposed" for i in all_items):
        _close(store, project, revision, it, st, all_items, person)
    out = get(store, project, revision)
    out["asks"] = res.get("asks", [])
    return out


def _snapshot_revisions(store: Store, project: str) -> dict[tuple, int]:
    snap = {("node", r[0]): r[1] for r in store.conn.execute("SELECT id, revision FROM nodes WHERE project = ?",
                                                             (project,))}
    snap |= {("edge", r[0], r[1], r[2]): r[3] for r in store.conn.execute(
        "SELECT src, rel, dst, revision FROM edges WHERE project = ?", (project,))}
    return snap


def _apply(store: Store, project: str, revision: int, it, st, accepted: list[dict], log) -> None:
    """Write the accepted graph items: for each fact they cover, every source's revised statement replaces its
    current one; nothing else changes."""
    keys = {D.key_parse(k) for i in accepted if i["area"] == "graph" for k in i["keys"]}
    live, new = D.statements_of(it), D.statements_of(st)
    snap = _snapshot_revisions(store, project)
    if _graph_revision(store, project) < revision:
        with store.conn:
            store.conn.execute("INSERT INTO runs (project, revision, source_file) VALUES (?, ?, ?)",
                               (project, revision, f"revision {revision}"))
    written = {}
    for source in sorted(set(live) | set(new)):
        old_st, new_st = live.get(source, {}), new.get(source, {})
        touches = any(D.key_of(w, o) in keys for x in (old_st, new_st) for w in ("nodes", "edges", "claims")
                      for o in x.get(w, []))
        if not touches:
            continue
        merged = {w: [o for o in old_st.get(w, []) if D.key_of(w, o) not in keys]
                  + [o for o in new_st.get(w, []) if D.key_of(w, o) in keys] for w in ("nodes", "edges", "claims")}
        written[source] = store.write_source(project, source, revision, merged["nodes"], merged["edges"],
                                             merged["claims"])
        log(f"{source}: {written[source]}")
    # rows the write touched but no accepted item covers keep the revision they had
    after = _snapshot_revisions(store, project)
    with store.conn:
        for k, r in after.items():
            if k in keys or k not in snap or snap[k] == r:
                continue
            if k[0] == "node":
                store.conn.execute("UPDATE nodes SET revision = ? WHERE project = ? AND id = ?", (snap[k], project, k[1]))
            else:
                store.conn.execute("UPDATE edges SET revision = ? WHERE project = ? AND src = ? AND rel = ? AND dst = ?",
                                   (snap[k], project, *k[1:]))
    store.finish_run(project, revision, 0.0, {"source": "revision", "revision": revision, "written": written,
                                              "items": len(accepted)})


def _guard(store: Store, project: str, revision: int, item: dict, person: str) -> None:
    """A rejected graph item stays rejected after the revised setup becomes the building's: a person's decision row
    (source review) for each fact it covers, which no source's re-read replaces."""
    note = {"action": "reject_revision", "by": person, "at": _now(), "revision": revision, "item": item["id"]}
    for k in item["keys"]:
        key = D.key_parse(k)
        table, where, args = (("nodes", "id = ?", [key[1]]) if key[0] == "node" else
                              ("edges", "src = ? AND rel = ? AND dst = ?", list(key[1:])))
        row = store.conn.execute(f"SELECT * FROM {table} WHERE project = ? AND {where}", [project, *args]).fetchone()
        if row is not None:
            if item["op"] == "added" or row["source"] == REVIEW:
                continue  # another source's row, or already a person's decision: left as it is
            # the revision would remove or change it: the person keeps it as it is
            attrs = json.loads(row["attrs"] or "{}")
            attrs["review"] = {**note, "previous": {"status": row["status"], "source": row["source"],
                                                    "method": row["method"], "confidence": row["confidence"]}}
            with store.conn:
                store.conn.execute(
                    f"UPDATE {table} SET method = 'human', source = ?, source_file = 'review', source_ref = ?,"
                    f" status = 'confirmed', confirmed_by = 'human', attrs = ? WHERE project = ? AND {where}",
                    [REVIEW, f"kept by {person or 'a person'}: revision {revision} rejected",
                     json.dumps(attrs, default=str), project, *args])
            continue
        # a fact the revision would add: stored rejected, so the revised setup's next publish leaves it out
        v = item["after"] or {}
        with store.conn:
            if key[0] == "node":
                store.conn.execute(
                    "INSERT INTO nodes (project, id, kind, label, class, source_file, source_ref, method, confidence,"
                    " status, revision, attrs, source) VALUES (?, ?, ?, ?, ?, 'review', ?, 'human', 1.0, 'rejected',"
                    " ?, ?, ?)",
                    (project, key[1], v.get("kind") or item["kind"], v.get("label") or key[1], v.get("class"),
                     f"rejected by {person or 'a person'}: revision {revision}", revision,
                     json.dumps({**(v.get("attrs") or {}), "review": note}, default=str), REVIEW))
            else:
                store.conn.execute(
                    "INSERT INTO edges (project, src, rel, dst, source_file, source_ref, method, confidence, status,"
                    " revision, attrs, source) VALUES (?, ?, ?, ?, 'review', ?, 'human', 1.0, 'rejected', ?, ?, ?)",
                    (project, *key[1:], f"rejected by {person or 'a person'}: revision {revision}", revision,
                     json.dumps({**(v.get("attrs") or {}), "review": note}, default=str), REVIEW))


def _close(store: Store, project: str, revision: int, it, st, all_items: list[dict], person: str) -> None:
    accepted = [i for i in all_items if i["status"] == "accepted"]
    rejected = [i for i in all_items if i["status"] == "rejected"]
    if accepted:
        restore: dict = {}
        if rejected:
            live = {f["id"]: f for f in it.facts()}
            for i in rejected:
                if i["area"] == "sequence":
                    fid = D.key_parse(i["keys"][0])[1]
                    if fid in live:
                        restore[fid] = live[fid]
        staging.promote(it, st, restore)
        it.s["published"] = {"project": project, "at": time.time(), "revision": revision}
        it.save()
        for i in rejected:
            if i["area"] == "graph":
                _guard(store, project, revision, i, person)
        if rejected:
            store.settle(project)
    status = "accepted" if not rejected else "rejected" if not accepted else "partial"
    with store.conn:
        store.conn.execute("UPDATE change_revisions SET status = ?, decided_by = ?, decided_at = ? WHERE project = ?"
                           " AND revision = ?", (status, person or "", _now(), project, revision))


# ------------------------------------------------------------------------------------------------- the change list

CHANGE_COLUMNS = [("revision", "Revision"), ("area", "Area"), ("op", "Change"), ("item", "Item"), ("kind", "Kind"),
                  ("field", "Field"), ("before", "Before"), ("after", "After"), ("source_file", "Source"),
                  ("source_ref", "Sheet and page"), ("status", "Status")]
IMPACT_COLUMNS = [("revision", "Revision"), ("area", "Touches"), ("op", "Change"), ("item", "Item"),
                  ("detail", "What changes"), ("status", "Status")]
AREA_WORDS = {"graph": "Graph", "sequence": "Sequence"}


def change_rows(rev: dict) -> tuple[list[dict], list[dict]]:
    """The change list of a revision as two tables: the diff (one row per changed field) and what it touches.
    `status` is the item's own (proposed | accepted | rejected); the hub marks proposed rows."""
    st = lambda s: "proposed" if s == "proposed" else "confirmed" if s == "accepted" else "rejected"  # noqa: E731
    diff_rows = []
    for i in rev["items"]:
        base = {"revision": rev["revision"], "area": AREA_WORDS.get(i["area"], i["area"]), "op": i["op"],
                "item": i["label"], "kind": i["kind"], "source_file": i["source_file"],
                "source_ref": i["source_ref"], "status": st(i["status"]), "decision": i["status"]}
        fl = i["fields"] or []
        if not fl:
            diff_rows.append(base | {"field": "", "before": "" if i["op"] == "added" else "present",
                                     "after": "" if i["op"] == "removed" else "present"})
        for f in fl:
            diff_rows.append(base | {"field": f["field"], "before": f["before"], "after": f["after"]})
    status = "proposed" if rev["status"] == "proposed" else "confirmed"
    impact_rows = []
    for area, title in I.AREAS:
        for x in rev["impact"].get(area) or []:
            detail = "; ".join(x.get("why") or []) or "; ".join(f"{f['field']}: {f['before']} → {f['after']}"
                                                                 for f in x.get("fields") or [])
            if area == "order":
                detail = f"qty {x.get('qty_before', 0)} → {x.get('qty_after', 0)}" + (f"; {detail}" if detail else "")
            if area == "outputs" and x.get("files"):
                detail += f" (files: {', '.join(x['files'])})"
            impact_rows.append({"revision": rev["revision"], "area": title, "op": x["op"], "item": x["label"],
                                "detail": detail, "status": status})
    return diff_rows, impact_rows


def change_list_files(ctx, rev: dict) -> list:
    """The change list in the contractor's format (the hub's BuildContext): CSV per table, one workbook, one PDF."""
    diff_rows, impact_rows = change_rows(rev)
    sheets = [ctx.sheet("changes", f"Revision {rev['revision']}: what {rev['file']} changes", CHANGE_COLUMNS,
                        diff_rows),
              ctx.sheet("change_impact", f"Revision {rev['revision']}: what it touches", IMPACT_COLUMNS, impact_rows)]
    about = [("Revision", str(rev["revision"])), ("Document", rev["file"]), ("Replaces", rev.get("replaced") or "–"),
             ("Uploaded", f"{rev['uploaded_at']} by {rev['uploaded_by'] or '–'}"),
             ("Decision", rev["status"] + (f" by {rev['decided_by']} {rev['decided_at']}" if rev.get("decided_at")
                                           else ""))]
    return ctx.tables("change_list", sheets, formats=("csv", "xlsx", "pdf"), about=about)
