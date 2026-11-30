"""Step 1 write-back: Haystack and Brick tags into a COPY of an existing station, only when a person asks (CLAUDE.md §8).

The flow, each step a separate call so the app never writes on its own:

    register(store, km, site, "owner.bog", data, person=...)   keep the original (never written again), read its points
                                                                (adapters/niagara.py) and map them into the graph
                                                                project "<site>/station-<name>", where people review them
    p = preview(store, km, site, "owner")                       what would change: one line per tag added or changed,
                                                                the points skipped (not confirmed) and why, a hash
    w = apply(store, km, site, "owner", p["hash"], person=...)  only with the hash of the preview the person saw; writes
                                                                into the copy (made from the original the first time),
                                                                after a backup of the copy as it was; logged
    undo(store, site, "owner", w["id"], person=...)             puts the copy back as it was before that write; logged
    history(store, site)                                        every write and undo: what was sent, where, when, by whom

What a write may change: tags in the Haystack namespace and brick:class on the station's points and their equipment
folders. Nothing is removed, and before the copy is saved the rest of the station is compared with the copy as it
was (model.without_tags + bog.same_tree): any other difference stops the write. The original's sha256 is checked
before and after. Only confirmed points get tags; a proposed one is listed as skipped until a person reviews it.

Files go through db/blobs (data/niagara/... locally, the bucket on GCP): niagara/<site>/<station>/original.bog,
copy.bog, backups/<write id>.bog, station.json.
"""
from __future__ import annotations

import hashlib
import json
import re
import uuid
from datetime import datetime, timezone

from ..db.store import Store
from ..knowledge_model import KnowledgeModel
from . import bog
from .model import find, station_graph, without_tags
from .tags import MARKER, Tagger, managed

SCHEMA = """
CREATE TABLE IF NOT EXISTS niagara_writes (
    id TEXT PRIMARY KEY,
    project TEXT NOT NULL,          -- the site's graph project the tags came from
    site TEXT NOT NULL,
    station TEXT NOT NULL,
    action TEXT NOT NULL,           -- write | undo
    target TEXT NOT NULL,           -- where: the copy's storage key
    backup TEXT,                    -- the copy as it was before (write), or the backup restored (undo)
    changes INTEGER NOT NULL,
    sent TEXT NOT NULL,             -- what was sent: the changes, JSON
    diff_hash TEXT,
    person TEXT NOT NULL,           -- by whom
    at TEXT NOT NULL,               -- when (UTC)
    original_sha TEXT NOT NULL,
    before_sha TEXT NOT NULL,
    after_sha TEXT NOT NULL,
    undone_by TEXT,
    undoes TEXT
);
"""


class WriteBackError(ValueError):
    pass


def ensure_schema(store: Store) -> None:
    try:
        store.conn.execute("SELECT 1 FROM niagara_writes LIMIT 0")
    except Exception:  # noqa: BLE001 - sqlite3.OperationalError, or Postgres' own error for a missing table
        try:
            store.conn.rollback()
        except Exception:  # noqa: BLE001
            pass
        store.conn.executescript(SCHEMA)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def station_slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", re.sub(r"\.(bog|ntpl|xml)$", "", name.lower())).strip("_") or "station"


def graph_project(site: str, station: str) -> str:
    return f"{site}/station-{station_slug(station)}"


def _key(site: str, station: str, *rest: str) -> str:
    return "/".join(["niagara", station_slug(site), station_slug(station), *rest])


def _blobs():
    from ..db.blobs import get_blobs
    return get_blobs()


def info(site: str, station: str) -> dict | None:
    raw = _blobs().get(_key(site, station, "station.json"))
    return json.loads(raw) if raw else None


def stations(site: str) -> list[dict]:
    out = []
    for k in _blobs().list(f"niagara/{station_slug(site)}/"):
        if k.endswith("/station.json"):
            out.append(json.loads(_blobs().get(k)))
    return sorted(out, key=lambda s: s["name"])


def original(site: str, station: str) -> bytes:
    data = _blobs().get(_key(site, station, "original.bog"))
    if data is None:
        raise WriteBackError(f"no station {station!r} for {site}: upload it first")
    return data


def copy(site: str, station: str) -> bytes | None:
    return _blobs().get(_key(site, station, "copy.bog"))


# register: keep the original, read and map its points ---------------------------------------------------------------

def register(store: Store, km: KnowledgeModel, site: str, name: str, data: bytes, *, person: str,
             source: str = "", mapper=None) -> dict:
    """Keep an existing station's file as the untouchable original and map its points into the graph project
    `<site>/station-<name>` (method parsed/rule/template, statuses by the usual auto-accept), for review."""
    from ..adapters.niagara import read_station
    from ..mapper.pipeline import Mapper
    slug = station_slug(name)
    root, meta = bog.read(data)  # raises BogError when it is not a station
    prev = info(site, slug)
    if prev and prev["original_sha"] != sha(data):
        raise WriteBackError(f"a different station is already kept as {slug!r}: give this one another name")
    b = _blobs()
    if not prev:
        b.put(_key(site, slug, "original.bog"), data, "application/octet-stream")
    project = graph_project(site, slug)
    records = read_station(data, f"{slug}.bog")
    summary = (mapper or Mapper(km)).run(records, store, project) if records else {"points": 0}
    store.settle(project)
    rec = {"name": slug, "file": name, "site": site, "project": project, "source": source,
           "original_sha": sha(data), "bytes": len(data), "points": len(records),
           "registered_by": prev["registered_by"] if prev else person, "registered_at": prev["registered_at"] if prev
           else _now(), "mapped": summary, "meta": meta}
    b.put(_key(site, slug, "station.json"), json.dumps(rec, default=str).encode(), "application/json")
    return rec


# preview ----------------------------------------------------------------------------------------------------------

def _proposals(store: Store, km: KnowledgeModel, project: str, root: bog.Comp) -> tuple[list[dict], list[dict]]:
    tagger = Tagger(km)
    graph = station_graph(root)
    nodes = {r["id"]: r for r in store.nodes(project)}
    point_eq = {e["dst"]: e["src"] for e in store.edges(project, "hasPoint") if e["status"] != "rejected"}
    changes, skipped = [], []
    eq_done: set[str] = set()

    def diff(path: str, comp: bog.Comp, target: dict[str, str], what: str, node: dict) -> None:
        have = {k.name: k.value for k in comp.children if k.name and managed(k.name)}
        for t, v in target.items():
            if have.get(t) != v:
                changes.append({"path": path, "what": what, "name": comp.name, "tag": t, "old": have.get(t),
                                "new": v, "op": "change" if t in have else "add", "node": node["id"],
                                "class": node["class"]})

    for path, pt in sorted(graph["points"].items()):
        n = nodes.get(f"pt:{path}")
        if n is None:
            skipped.append({"path": path, "name": pt["name"], "why": "not in the graph: register the station again"})
            continue
        if n["status"] != "confirmed":
            skipped.append({"path": path, "name": pt["name"], "class": n["class"], "status": n["status"],
                            "why": "rejected" if n["status"] == "rejected" else "not confirmed yet: review it first"})
            continue
        if not n["class"]:
            skipped.append({"path": path, "name": pt["name"], "why": "no class"})
            continue
        diff(path, find(root, path), tagger.point(n["class"]), "point", dict(n))
        eq_id = point_eq.get(n["id"])
        eq_path = pt["equipment"]
        eq = nodes.get(eq_id) if eq_id else None
        if eq is not None and eq_path and eq_path not in eq_done and eq["status"] == "confirmed" and eq["class"]:
            eq_done.add(eq_path)
            diff(eq_path, find(root, eq_path), tagger.equipment(eq["class"]), "equipment", dict(eq))
    return changes, skipped


def _hash(changes: list[dict], base_sha: str) -> str:
    return sha((base_sha + json.dumps(changes, sort_keys=True, default=str)).encode())[:16]


def preview(store: Store, km: KnowledgeModel, site: str, station: str) -> dict:
    """What a write would change in the copy, as the person sees it before confirming. Writes nothing."""
    st = info(site, station)
    if st is None:
        raise WriteBackError(f"no station {station!r} for {site}: upload it first")
    base = copy(site, station) or original(site, station)
    root, _ = bog.read(base)
    changes, skipped = _proposals(store, km, st["project"], root)
    by_reason: dict[str, int] = {}
    for s in skipped:
        by_reason[s["why"]] = by_reason.get(s["why"], 0) + 1
    return {"station": st["name"], "site": site, "project": st["project"],
            "target": _key(site, station, "copy.bog"),
            "target_label": f"a copy of {st['file']} (the original is never written)",
            "copy_exists": copy(site, station) is not None, "base_sha": sha(base),
            "changes": changes, "skipped": skipped,
            "summary": {"tags": len(changes), "points": len({c["path"] for c in changes if c["what"] == "point"}),
                        "equipment": len({c["path"] for c in changes if c["what"] == "equipment"}),
                        "skipped": len(skipped), "skipped_by_reason": by_reason},
            "hash": _hash(changes, sha(base))}


# apply ------------------------------------------------------------------------------------------------------------

def _apply_tags(root: bog.Comp, changes: list[dict]) -> None:
    for c in changes:
        comp = find(root, c["path"])
        if comp is None:
            raise WriteBackError(f"{c['path']} is not in the station")
        slot = comp.child(c["tag"])
        if slot is None:
            comp.add(bog.Comp(c["tag"], "baja:Marker" if c["new"] == MARKER else "baja:String", value=c["new"],
                              flags="m"))
        else:
            slot.value = c["new"]
            slot.type = "baja:Marker" if c["new"] == MARKER else "baja:String"


def apply(store: Store, km: KnowledgeModel, site: str, station: str, confirmed_hash: str, *, person: str) -> dict:
    """Write the previewed tags into the station's copy. `confirmed_hash` is the preview's hash: the person confirmed
    exactly that diff; if the graph or the copy changed since, nothing is written."""
    ensure_schema(store)
    if not person:
        raise WriteBackError("a write-back needs the name of the person who confirmed it")
    st = info(site, station)
    p = preview(store, km, site, station)
    if not confirmed_hash or confirmed_hash != p["hash"]:
        raise WriteBackError("the station or the graph changed since the preview: preview again and confirm")
    if not p["changes"]:
        raise WriteBackError("nothing to write: every confirmed point already has its tags")
    orig = original(site, station)
    if sha(orig) != st["original_sha"]:
        raise WriteBackError("the kept original does not match its recorded sha256: stopping")
    base = copy(site, station) or orig
    root, meta = bog.read(base)
    _apply_tags(root, p["changes"])
    new = bog.write(root, meta)
    # nothing but managed tags changed: compare the station before and after with those tags taken out
    before_root, _ = bog.read(base)
    after_root, _ = bog.read(new)
    keep = lambda t: not managed(t)  # noqa: E731
    other = bog.same_tree(without_tags(before_root, keep), without_tags(after_root, keep))
    if other:
        raise WriteBackError(f"the write would change more than tags ({other[0]}): stopping")
    wid = uuid.uuid4().hex[:12]
    b = _blobs()
    backup_key = _key(site, station, "backups", f"{wid}.bog")
    b.put(backup_key, base, "application/octet-stream")
    target = _key(site, station, "copy.bog")
    b.put(target, new, "application/octet-stream")
    if sha(original(site, station)) != st["original_sha"]:
        raise WriteBackError("the original changed during the write: this must never happen")
    row = {"id": wid, "project": st["project"], "site": site, "station": st["name"], "action": "write",
           "target": target, "backup": backup_key, "changes": len(p["changes"]),
           "sent": json.dumps(p["changes"], default=str), "diff_hash": p["hash"], "person": person, "at": _now(),
           "original_sha": st["original_sha"], "before_sha": sha(base), "after_sha": sha(new),
           "undone_by": None, "undoes": None}
    _log(store, row)
    return {k: v for k, v in row.items() if k != "sent"} | {"summary": p["summary"]}


def _log(store: Store, row: dict) -> None:
    cols = ", ".join(row)
    store.conn.execute(f"INSERT INTO niagara_writes ({cols}) VALUES ({', '.join('?' for _ in row)})",
                       tuple(row.values()))
    store.conn.commit()


def undo(store: Store, site: str, station: str, write_id: str, *, person: str) -> dict:
    """Put the copy back as it was before write `write_id` (the latest write not undone yet), and log it."""
    ensure_schema(store)
    if not person:
        raise WriteBackError("an undo needs the name of the person who asked for it")
    st = info(site, station)
    if st is None:
        raise WriteBackError(f"no station {station!r} for {site}")
    rows = [dict(r) for r in store.conn.execute(
        "SELECT * FROM niagara_writes WHERE site = ? AND station = ? AND action = 'write' AND undone_by IS NULL "
        "ORDER BY at DESC", (site, st["name"])).fetchall()]
    if not rows:
        raise WriteBackError("no write to undo")
    if rows[0]["id"] != write_id:
        raise WriteBackError(f"undo the latest write first ({rows[0]['id']} at {rows[0]['at']})")
    w = rows[0]
    b = _blobs()
    cur = b.get(w["target"])
    if cur is None or sha(cur) != w["after_sha"]:
        raise WriteBackError("the copy changed after that write: it cannot be undone safely")
    back = b.get(w["backup"])
    if back is None or sha(back) != w["before_sha"]:
        raise WriteBackError("the backup is missing or changed")
    b.put(w["target"], back, "application/octet-stream")
    uid = uuid.uuid4().hex[:12]
    row = {"id": uid, "project": w["project"], "site": site, "station": st["name"], "action": "undo",
           "target": w["target"], "backup": w["backup"], "changes": w["changes"],
           "sent": json.dumps({"restored": w["backup"], "undoes": w["id"]}), "diff_hash": w["diff_hash"],
           "person": person, "at": _now(), "original_sha": w["original_sha"], "before_sha": w["after_sha"],
           "after_sha": sha(back), "undone_by": None, "undoes": w["id"]}
    _log(store, row)
    store.conn.execute("UPDATE niagara_writes SET undone_by = ? WHERE id = ?", (uid, w["id"]))
    store.conn.commit()
    return {k: v for k, v in row.items() if k != "sent"}


def history(store: Store, site: str, station: str | None = None, *, with_sent: bool = False) -> list[dict]:
    ensure_schema(store)
    q, args = "SELECT * FROM niagara_writes WHERE site = ?", [site]
    if station:
        q, args = q + " AND station = ?", args + [station_slug(station)]
    rows = [dict(r) for r in store.conn.execute(q + " ORDER BY at DESC", args).fetchall()]
    for r in rows:
        r["sent"] = json.loads(r["sent"]) if with_sent else None
    return rows
