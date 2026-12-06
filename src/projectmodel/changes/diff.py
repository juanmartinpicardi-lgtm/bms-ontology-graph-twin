"""The diff of a revision: what a building's sources state before and after a document is re-read, fact by fact.

A guided-setup building is written into the store by `publish` as one statement per source (setup step): nodes,
edges and claims (intake/publish.py). Re-reading a revised document gives new statements. The diff compares the two,
keyed by the graph fact a statement is about:

    ("node", id)              a unit, point, controller, network, floor or room
    ("edge", src, rel, dst)   a link (hasPoint, feeds, serves, isHostedBy...)
    ("sequence", fact id)     a sequence of operation (its setpoints and the units it applies to; not a graph row)

Each key that changes is one item: added, removed, changed, or renamed (a point whose name changed while its BACnet
object stayed: one item, its links with it). What counts as a change is meaning only: label, class, attributes, the
names sources give (aliases), a link's medium. Where a fact was read (page, box) and how sure the reader was do not
count, so the same sheet uploaded again gives an empty diff; a row moving down a sheet is not a change.

Every item carries its source (file, sheet, page) from the newest statement that states it, and the before and after
values a person sees side by side. `keys` lists the statement keys an item covers, so accepting it applies exactly
those (revisions.py merges statements key by key).
"""
from __future__ import annotations

import hashlib
import json
from collections import defaultdict

SKIP_ATTRS = ("sources", "agree", "agree_confidence", "conflict", "review")  # written by the store, not a source
NAME_SCHEMES = {"schedule_tag": "schedule tag", "bms_name": "BMS name", "bms_path": "BMS path",
                "device_object": "BACnet object", "bacnet_device": "BACnet device", "submittal_ref": "submittal name",
                "haystack_id": "Haystack id", "export_id": "export id"}
RENAME_SCHEMES = ("device_object",)  # a point keeps its BACnet object when only its name changes
REL_WORDS = {"hasPoint": "has point", "feeds": "feeds", "serves": "serves", "hasLocation": "is in", "hasPart": "has part",
             "isHostedBy": "is hosted by", "controls": "controls", "isOnNetwork": "is on network"}


def statements_of(it) -> dict[str, dict[str, list]]:
    """Every source's statement for a guided-setup building, exactly as publish writes them."""
    from ..intake import knowledge, sequence_ai
    from ..intake.publish import statements
    knowledge.apply(it)
    out = statements(it)
    out.update(sequence_ai.statements(it, out))
    return {k: {w: list(v.get(w, [])) for w in ("nodes", "edges", "claims")} for k, v in out.items()}


# ------------------------------------------------------------------------------------------------ facts by key

def key_of(what: str, obj) -> tuple:
    if what == "nodes":
        return ("node", obj.id)
    if what == "edges":
        return ("edge", obj.src, obj.rel, obj.dst)
    return ("node", obj.src) if not obj.rel else ("edge", obj.src, obj.rel, obj.dst)


def key_str(key: tuple) -> str:
    return "|".join(key)


def key_parse(s: str) -> tuple:
    return tuple(s.split("|"))


def _attrs(a: dict | None) -> dict:
    return {k: v for k, v in (a or {}).items() if k not in SKIP_ATTRS}


def _sig(what: str, obj) -> str:
    """What a statement means, without where it was read or how sure the reader was."""
    if what == "nodes":
        body = [obj.kind, obj.label, obj.cls, _attrs(obj.attrs), sorted(map(list, obj.aliases))]
    elif what == "edges":
        body = [_attrs(obj.attrs)]
    else:
        body = [obj.value, sorted(map(list, obj.aliases))]
    return json.dumps([what, body], sort_keys=True, default=str)


def index(stmts: dict[str, dict[str, list]]) -> dict[tuple, dict[str, list]]:
    """key -> source -> [(what, obj)], in statement order."""
    out: dict[tuple, dict[str, list]] = defaultdict(lambda: defaultdict(list))
    for source, st in stmts.items():
        for what in ("nodes", "edges", "claims"):
            for obj in st.get(what, []):
                out[key_of(what, obj)][source].append((what, obj))
    return out


def _meaning(by_source: dict[str, list]) -> dict[str, list[str]]:
    return {s: sorted(_sig(w, o) for w, o in xs) for s, xs in by_source.items() if xs}


def _row(by_source: dict[str, list], what: str):
    """The statement that writes the row (the first source to state it, in publish order), or None."""
    from ..intake.publish import _order
    for s in sorted(by_source, key=_order):
        for w, o in by_source[s]:
            if w == what:
                return s, o
    return None


def _names(by_source: dict[str, list]) -> dict[str, list[str]]:
    names = defaultdict(set)
    for xs in by_source.values():
        for _w, o in xs:
            for scheme, value in getattr(o, "aliases", []) or []:
                if value not in (None, ""):
                    names[NAME_SCHEMES.get(scheme, scheme)].add(str(value))
    return {k: sorted(v) for k, v in sorted(names.items())}


def _view(by_source: dict[str, list], kind: str) -> dict | None:
    """What a person sees of a fact: its row's values, the names every source gives, who states it."""
    row = _row(by_source, "nodes" if kind == "node" else "edges")
    if row is None:
        return None
    src, o = row
    out = {"source": src, "file": o.source_file, "ref": o.source_ref, "method": o.method,
           "confidence": round(float(o.confidence), 4), "stated_by": sorted(s for s, xs in by_source.items() if xs)}
    if kind == "node":
        out |= {"kind": o.kind, "label": o.label, "class": o.cls, "attrs": _attrs(o.attrs), "names": _names(by_source)}
    else:
        out |= {"attrs": _attrs(o.attrs)}
    return json.loads(json.dumps(out, default=str))


def _fmt(v) -> str:
    if v is None or v == "" or v == [] or v == {}:
        return "–"
    if isinstance(v, (list, tuple)):
        return ", ".join(_fmt(x) for x in v)
    if isinstance(v, dict):
        return ", ".join(f"{k}: {_fmt(x)}" for k, x in v.items())
    return str(v)


def fields(before: dict | None, after: dict | None) -> list[dict]:
    """Field by field: [{field, before, after}] for what differs (attributes and names one level down)."""
    b, a = before or {}, after or {}
    out = []
    for f in ("label", "class", "kind"):
        if b.get(f) != a.get(f) and (f in b or f in a):
            out.append({"field": f, "before": _fmt(b.get(f)), "after": _fmt(a.get(f))})
    for group, prefix in (("attrs", ""), ("names", "")):
        ba, aa = b.get(group) or {}, a.get(group) or {}
        for k in sorted(set(ba) | set(aa), key=str):
            if json.dumps(ba.get(k), sort_keys=True, default=str) != json.dumps(aa.get(k), sort_keys=True, default=str):
                out.append({"field": f"{prefix}{k}", "before": _fmt(ba.get(k)), "after": _fmt(aa.get(k))})
    if b.get("stated_by") != a.get("stated_by") and b and a:
        out.append({"field": "stated by", "before": _fmt(b.get("stated_by")), "after": _fmt(a.get("stated_by"))})
    return out


# ------------------------------------------------------------------------------------------------------ the diff

def _item_id(keys: list[tuple]) -> str:
    return hashlib.sha1("\n".join(sorted(key_str(k) for k in keys)).encode()).hexdigest()[:12]


def _labels(*indexes) -> dict[str, str]:
    """Node id -> its label (a point with its unit: VAVE20 · DA-T)."""
    lab, owner = {}, {}
    for ix in indexes:
        for key, by in ix.items():
            if key[0] == "node":
                r = _row(by, "nodes")
                if r:
                    lab.setdefault(key[1], r[1].label)
            elif key[0] == "edge" and key[2] == "hasPoint":
                owner.setdefault(key[3], key[1])
    return {i: (f"{lab.get(owner[i], owner[i].split(':', 1)[-1])} · {v}" if i in owner else v) for i, v in lab.items()}


def _prov(by_source: dict[str, list], prefer: str | None) -> tuple[str, str] | None:
    for _w, o in by_source.get(prefer, []) if prefer else []:
        return o.source_file, o.source_ref
    return None


def graph_items(old: dict, new: dict, prefer: str | None = None) -> list[dict]:
    """The graph items between two statement sets (statements_of before and after). `prefer`: the source whose
    page an item cites when it states the fact (the step of the revised document), else the row's own source."""
    oi, ni = index(old), index(new)
    labels = _labels(ni, oi)
    raw = []
    for key in sorted(set(oi) | set(ni)):
        ob, nb = oi.get(key, {}), ni.get(key, {})
        if _meaning(ob) == _meaning(nb):
            continue
        kind = key[0]
        before, after = _view(ob, kind), _view(nb, kind)
        if before is None and after is None:
            continue  # claims only, on a row no setup source writes: nothing changes in the graph
        op = "added" if before is None else "removed" if after is None else "changed"
        raw.append({"key": key, "op": op, "before": before, "after": after,
                    "prov": _prov(nb, prefer) or _prov(ob, prefer)})

    # a point renamed: removed and added with the same BACnet object -> one item, its links with it
    removed = {r["key"][1]: r for r in raw if r["key"][0] == "node" and r["op"] == "removed"}
    added = {r["key"][1]: r for r in raw if r["key"][0] == "node" and r["op"] == "added"}
    rename: dict[str, str] = {}
    for oid, r in removed.items():
        objs = {v for s in RENAME_SCHEMES for v in (r["before"]["names"].get(NAME_SCHEMES[s]) or [])}
        hits = [nid for nid, a in added.items() if nid not in rename.values()
                and objs & {v for s in RENAME_SCHEMES for v in (a["after"]["names"].get(NAME_SCHEMES[s]) or [])}
                and a["after"]["kind"] == r["before"]["kind"]]
        if len(hits) == 1:
            rename[oid] = hits[0]
    folded: dict[str, list[dict]] = defaultdict(list)
    rest = []
    for r in raw:
        k = r["key"]
        if k[0] == "edge" and (k[1] in rename or k[3] in rename or k[1] in rename.values() or k[3] in rename.values()):
            end = next(e for e in (k[1], k[3]) if e in rename or e in rename.values())
            folded[end if end in rename else next(o for o, n in rename.items() if n == end)].append(r)
        elif k[0] == "node" and (k[1] in rename or k[1] in rename.values()):
            continue
        else:
            rest.append(r)

    items = []
    for oid, nid in rename.items():
        b, a = removed[oid]["before"], added[nid]["after"]
        keys = [("node", oid), ("node", nid)] + [r["key"] for r in folded[oid]]
        items.append(_item(keys, "node", b["kind"], "renamed", f"{labels.get(oid, oid)} → {labels.get(nid, nid)}",
                           b, a, fields(b, a), links=len(folded[oid]), prov=added[nid]["prov"]))
    for r in rest:
        k = r["key"]
        b, a = r["before"], r["after"]
        if k[0] == "node":
            v = a or b
            flds = fields(b, a)  # an added or removed node: what it says, shown all on one side
            # only its name changed (its label, or the name a source gives it): a rename
            op = "renamed" if r["op"] == "changed" and flds and all(f["field"] == "label" or f["field"] in NAME_SCHEMES.values()
                                            for f in flds) else r["op"]
            items.append(_item([k], "node", v["kind"], op, labels.get(k[1], v["label"]), b, a, flds, prov=r["prov"]))
        else:
            label = f"{labels.get(k[1], k[1])} {REL_WORDS.get(k[2], k[2])} {labels.get(k[3], k[3])}"
            items.append(_item([k], "edge", k[2], r["op"], label, b, a,
                               fields(b, a) if r["op"] == "changed" else [], prov=r["prov"]))
    order = {"added": 0, "changed": 1, "renamed": 1, "removed": 2}
    kinds = ["equipment", "point", "controller", "network", "location", "sequence"]
    items.sort(key=lambda i: (i["area"] != "graph", i["element"] != "node",
                              kinds.index(i["kind"]) if i["kind"] in kinds else 9, order[i["op"]], i["label"]))
    return items


def _item(keys, element, kind, op, label, before, after, flds, links: int = 0, prov=None) -> dict:
    v = after or before or {}
    file, ref = prov or (v.get("file", ""), v.get("ref", ""))
    # whether the graph's rows change, or only the names sources give a node (aliases): no output reads those
    row = op in ("added", "removed") or len(keys) > 1 or any(
        f["field"] not in NAME_SCHEMES.values() and f["field"] != "stated by" for f in flds)
    return {"id": _item_id(keys), "area": "graph", "element": element, "kind": kind, "op": op, "label": label,
            "keys": [key_str(k) for k in keys], "before": before, "after": after, "fields": flds,
            "source_file": file, "source_ref": ref, "links": links, "row_change": row}


# ------------------------------------------------------------------------------------------------ sequences

def _seq_view(f: dict) -> dict:
    d = f["data"]
    return {"label": d.get("title") or f["label"], "family": d.get("family"),
            "applies_to": sorted(d.get("applies_to") or []),
            "setpoints": [{"section": s.get("section"), "value": s.get("value"), "unit": s.get("unit"),
                           "text": s.get("text")} for s in d.get("setpoints") or []],
            "file": (f.get("src") or {}).get("file", ""),
            "ref": " ".join(x for x in ((f.get("src") or {}).get("sheet") or "",
                                        f"page {(f.get('src') or {}).get('page', 0) + 1}") if x)}


def _sp(s: dict) -> str:
    v = s.get("value")
    v = int(v) if isinstance(v, float) and v.is_integer() else v
    return f"{v} {s.get('unit') or ''}".strip()


def sequence_fields(b: dict | None, a: dict | None) -> list[dict]:
    b, a = b or {}, a or {}
    out = []
    if b.get("label") != a.get("label"):
        out.append({"field": "title", "before": _fmt(b.get("label")), "after": _fmt(a.get("label"))})
    gone = sorted(set(b.get("applies_to") or []) - set(a.get("applies_to") or []))
    new = sorted(set(a.get("applies_to") or []) - set(b.get("applies_to") or []))
    if gone or new:
        out.append({"field": "applies to", "before": _fmt(gone) if gone else "–",
                    "after": _fmt(new) if new else "–"})
    bs, as_ = b.get("setpoints") or [], a.get("setpoints") or []
    for i in range(max(len(bs), len(as_))):
        x, y = (bs[i] if i < len(bs) else None), (as_[i] if i < len(as_) else None)
        if x == y:
            continue
        sec = (y or x).get("section") or ""
        out.append({"field": f"setpoint {sec}{'.' if sec else ''}{i + 1}", "before": _sp(x) if x else "–",
                    "after": _sp(y) if y else "–", "text": (y or x).get("text")})
    return out


def sequence_items(old_facts: list[dict], new_facts: list[dict]) -> list[dict]:
    """Sequence facts (intake kind `sequence`) that differ: their setpoints and the units they apply to."""
    ob = {f["id"]: f for f in old_facts}
    nb = {f["id"]: f for f in new_facts}
    items = []
    for fid in sorted(set(ob) | set(nb)):
        b = _seq_view(ob[fid]) if fid in ob else None
        a = _seq_view(nb[fid]) if fid in nb else None
        cmp = lambda v: None if v is None else {k: v[k] for k in ("label", "family", "applies_to", "setpoints")}  # noqa: E731
        if cmp(b) == cmp(a):
            continue
        op = "added" if b is None else "removed" if a is None else "changed"
        v = a or b
        key = ("sequence", fid)
        items.append({"id": _item_id([key]), "area": "sequence", "element": "sequence", "kind": "sequence", "op": op,
                      "label": v["label"], "keys": [key_str(key)], "before": b, "after": a,
                      "fields": sequence_fields(b, a) if op == "changed" else [], "source_file": v["file"],
                      "source_ref": v["ref"], "links": 0, "row_change": False})
    return items


def counts(items: list[dict]) -> dict:
    out = {"items": len(items), "added": 0, "removed": 0, "changed": 0, "renamed": 0}
    for i in items:
        out[i["op"]] += 1
    return out
