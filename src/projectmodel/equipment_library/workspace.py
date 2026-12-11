"""The equipment library page's data (React: pages/shared/EquipmentLibrary.tsx): one list of everything the library
holds (make-and-model entries, representative stand-ins and controller profiles), the filters over it, each item's
documents sorted into the same slots, and the 3D drawing of an entry.

    rows(root, km)                  every entry and every controller, a row each, with what the filters need
    facets(rows)                    the filter values with their counts: brand, type, kind, status, protocol
    slots(documents)                an item's documents in the slots every item has (DOC_SLOTS), empty ones included,
                                    so the page says what is missing instead of hiding it
    controller(id, root, km)        one controller profile: inputs and outputs with their pages, and its documents
    graphic(entry, km)              whether an entry has a drawing, and why not
    graphic_payload(entry, km)      the 3D equipment view's payload (equipment_view.py's shape) for a library entry:
                                    the family's template, drawn with the options the entry's point list shows, and
                                    each point pinned on its part
    attach(...)                     a person attaches a document link to an entry or a controller (method human)

Nothing here reads a manufacturer's site. A document a person attaches is a link until the reader has fetched it.
"""
from __future__ import annotations

import time
from pathlib import Path

import yaml

from .catalog import DOC_TYPES, LIBRARY_DIR, Document, Entry, load_entry, load_library, write_entry
from .controllers import IO_KINDS, ControllerProfile, load_controllers
from .seek import title_type

# The slots every item's documents are sorted into, in the order the page shows them. `for_` says which kinds of item
# need the slot: a missing document only counts as missing where the slot applies.
DOC_SLOTS = (
    {"key": "points", "label": "Point list and protocols", "types": ("protocol_guide", "bacnet_pics", "modbus_map"),
     "what": "BACnet objects, Modbus registers and how the unit talks", "for_": ("model", "controller")},
    {"key": "manual", "label": "Installation and operation manual", "types": ("iom_manual", "controls_manual"),
     "what": "How it is installed, started, set up and run", "for_": ("model", "controller")},
    {"key": "wiring", "label": "Wiring diagram", "types": ("wiring_diagram",),
     "what": "Terminals, field wiring and power", "for_": ("model", "controller")},
    {"key": "service", "label": "Service and troubleshooting", "types": ("service_schedule", "troubleshooting_guide"),
     "what": "Maintenance schedule, alarms and fault finding", "for_": ("model",)},
    {"key": "data", "label": "Data sheet and submittal", "types": ("data_sheet", "submittal", "spec_sheet"),
     "what": "Ratings, sizes, options and inputs and outputs", "for_": ("model", "controller")},
    {"key": "other", "label": "Other documents", "types": ("other",), "what": "Anything else kept with it",
     "for_": ()},
)
SLOT_OF = {t: s["key"] for s in DOC_SLOTS for t in s["types"]}
TYPE_LABELS = {"data_sheet": "Data sheet", "iom_manual": "Installation and operation manual",
               "controls_manual": "Controls manual", "protocol_guide": "Protocol guide", "bacnet_pics": "BACnet PICS",
               "modbus_map": "Modbus register map", "wiring_diagram": "Wiring diagram",
               "service_schedule": "Service manual or schedule", "troubleshooting_guide": "Troubleshooting guide",
               "submittal": "Submittal", "spec_sheet": "Specification sheet", "other": "Other"}
FAMILY_LABELS = {"ahu": "Air handling unit", "rtu": "Rooftop unit", "vav": "VAV box", "rvav": "VAV box with reheat",
                 "fcu": "Fan coil unit", "vfd": "Variable frequency drive"}
ROLE_LABELS = {"supervisory": "Supervisory controller", "field": "Field controller", "io_module": "I/O module"}
PROTOCOL_LABELS = {"bacnet_ip": "BACnet/IP", "bacnet_mstp": "BACnet MS/TP", "modbus_rtu": "Modbus RTU",
                   "modbus_tcp": "Modbus TCP", "lonworks": "LonWorks", "n2": "N2", "gateway": "Gateway", "none": "None"}
ATTACHED = "controller_documents.yaml"  # library/: the documents people attach to controller profiles


def family_label(family: str) -> str:
    return FAMILY_LABELS.get(family) or family.replace("_", " ").capitalize()


# ---------------------------------------------------------------------- documents


def _doc(d: dict) -> dict:
    """A document as the page shows it: its type's label, its slot, and whether we hold more than the link."""
    out = {k: v for k, v in d.items() if v not in ("", None)}
    out["type_label"] = TYPE_LABELS.get(d.get("type") or "other", "Other")
    out["slot"] = SLOT_OF.get(d.get("type") or "other", "other")
    out["read"] = bool(d.get("fetched")) and bool(d.get("pages") or d.get("sha256"))
    return out


def slots(documents: list[dict], kind: str) -> list[dict]:
    """The item's documents in every slot, empty slots included (the "other" slot only when it holds something). A
    read document also sits in each slot one of its sections fills (an IOM manual's wiring diagram pages), marked
    with those pages (`section`)."""
    docs = [_doc(d) for d in documents]
    out = []
    for s in DOC_SLOTS:
        mine = [d for d in docs if d["slot"] == s["key"]]
        mine += [{**d, "section": sec} for d in docs if d["slot"] != s["key"] and d["read"]
                 for sec in d.get("sections") or [] if sec.get("slot") == s["key"]]
        needed = kind in s["for_"]
        if not mine and not needed:
            continue
        out.append({"key": s["key"], "label": s["label"], "what": s["what"], "types": list(s["types"]),
                    "needed": needed, "documents": mine})
    return out


def _slot_keys(documents: list[dict]) -> list[str]:
    """The slots an item's documents fill: by each document's type, and by the sections of a read one."""
    keys = {SLOT_OF.get(d.get("type") or "other", "other") for d in documents}
    keys |= {sec["slot"] for d in documents if _doc(d)["read"] for sec in d.get("sections") or []}
    return sorted(keys)


def _attached(root: Path) -> dict[str, list[dict]]:
    path = root / ATTACHED
    return (yaml.safe_load(path.read_text()) or {}).get("controllers", {}) if path.exists() else {}


def controller_documents(p: ControllerProfile, root: Path = LIBRARY_DIR) -> list[dict]:
    """A controller's documents: the ones its profile cites (with the pages cited), then the ones people attached."""
    pages: dict[str, set[int]] = {}
    for s in p.sources():
        pages.setdefault(s["document"], set())
        if s["page"]:
            pages[s["document"]].add(s["page"])
    out = []
    for did, cited in pages.items():
        d = p.documents.get(did) or {}
        out.append({"id": did, "type": d.get("type") or title_type(d.get("title", "")), "title": d.get("title", did),
                    "url": d.get("url", ""), "fetched": d.get("fetched") or "", "note": d.get("note", ""),
                    "cited_pages": sorted(cited),
                    **{k: d[k] for k in ("sha256", "pages", "local_path", "gcs_path", "sections") if d.get(k)}})
    return out + [dict(d) for d in _attached(root).get(p.id, [])]


# ---------------------------------------------------------------------- the list and its filters


def graphic(e: Entry, km, anchors: dict | None = None) -> dict:
    """Whether the entry has a 3D drawing: its family's template must be one the 3D builder draws."""
    from ..equipment_view import load_anchors
    from ..graphics.coverage import DRAWN_3D
    anchors = load_anchors() if anchors is None else anchors
    t = km.templates.get(e.template or "")
    if t is None:
        return {"available": False, "template": None,
                "why": f"The {family_label(e.family).lower()} family has no template yet, so there is nothing to draw."}
    if t.id not in anchors or t.id not in DRAWN_3D:
        return {"available": False, "template": t.id, "why": f"The {t.id} template has no 3D model yet."}
    return {"available": True, "template": t.id, "why": None}


def rows(root: Path = LIBRARY_DIR, km=None) -> dict:
    """{"entries": [...], "controllers": [...]}: a row per library entry and per controller profile."""
    from ..equipment_view import load_anchors
    from .catalog import _km
    km = km or _km()
    lib = load_library(root, km=km)
    anchors = load_anchors()
    entries = []
    for e in sorted(lib.entries.values(), key=lambda e: (e.kind != "model", e.status != "proposed", e.id)):
        docs = [vars(d) for d in e.documents]
        entries.append({
            "id": e.id, "kind": e.kind, "manufacturer": e.manufacturer, "family": e.family,
            "type_label": family_label(e.family), "model_family": e.model_family, "model_codes": e.model_codes,
            "status": e.status, "approved_by": e.approved_by, "documents": len(docs), "slots": _slot_keys(docs),
            "points": len(e.points), "point_list": e.has_point_list,
            "protocols": sorted({p["protocol"] for p in e.protocols}), "seen_in": len(e.seen_in),
            "proposed_by": e.proposed_by.get("method"), "graphic": graphic(e, km, anchors)["available"]})
    controllers = []
    for p in load_controllers(km=km).values():
        docs = controller_documents(p, root)
        controllers.append({
            "id": p.id, "kind": "controller", "manufacturer": p.manufacturer, "family": p.role,
            "type_label": ROLE_LABELS.get(p.role, p.role), "model_family": p.model,
            "model_codes": p.raw.get("model_codes", []), "status": p.status, "approved_by": None,
            "documents": len(docs), "slots": _slot_keys(docs), "points": p.points, "point_list": False,
            "protocols": sorted(p.raw.get("protocols", [])), "seen_in": 0, "proposed_by": None, "graphic": False})
    return {"entries": entries, "controllers": controllers}


def facets(items: list[dict]) -> dict:
    """The filter values with how many items have each, most used first."""
    def count(values) -> list[dict]:
        n: dict[str, int] = {}
        for v in values:
            n[v] = n.get(v, 0) + 1
        return [{"value": k, "count": c} for k, c in sorted(n.items(), key=lambda kv: (-kv[1], kv[0].lower()))]
    types: dict[str, str] = {r["family"]: r["type_label"] for r in items}
    out = {"brand": count(r["manufacturer"] or "Ours (stand-in)" for r in items),
           "type": [{**c, "label": types[c["value"]]} for c in count(r["family"] for r in items)],
           "kind": count(r["kind"] for r in items), "status": count(r["status"] for r in items),
           "protocol": [{**c, "label": PROTOCOL_LABELS.get(c["value"], c["value"])}
                        for c in count(p for r in items for p in r["protocols"])]}
    return out


def controller(cid: str, root: Path = LIBRARY_DIR, km=None) -> dict:
    """One controller profile for the page: what it is, its inputs and outputs with the page each count is read from,
    what it takes as expansion, and its documents in slots."""
    p = load_controllers(km=km).get(cid)
    if p is None:
        raise KeyError(cid)
    raw = p.raw
    src = raw.get("io_src") or {}
    types = raw.get("io_types") or {}
    io = [{"kind": k, "count": p.io[k], "what": types.get(k, "")} for k in IO_KINDS if p.io.get(k)]
    head = {"id": p.id, "kind": "controller", "manufacturer": p.manufacturer, "model": p.model, "role": p.role,
            "type_label": ROLE_LABELS.get(p.role, p.role), "brick_class": p.brick_class, "status": p.status,
            "model_codes": raw.get("model_codes", []), "bacnet_vendor_id": raw.get("bacnet_vendor_id"),
            "protocols": raw.get("protocols", []), "power": raw.get("power", ""), "notes": raw.get("notes", ""),
            "io_open": raw.get("io_open", ""), "points": p.points, "parents": raw.get("parents", []),
            "expansion": raw.get("expansion", []),
            "io_source": {"document": src.get("document"), "page": src.get("page"), "confidence": src.get("confidence"),
                          "url": (p.documents.get(src.get("document")) or {}).get("url")} if src else None}
    docs = controller_documents(p, root)
    return {"controller": head, "io": io, "sources": p.sources(), "documents": [_doc(d) for d in docs],
            "slots": slots(docs, "controller")}


# ---------------------------------------------------------------------- a person attaches a document


METHOD_NOTES = {"human": "A link a person attached; not read by the library yet.",
                "llm": "A link a web search found and that opens; not read by the library yet. A person confirms it."}


def _new_document(existing: list[str], doc_type: str, title: str, url: str, by: str, note: str,
                  method: str = "human") -> dict:
    title, url = title.strip(), url.strip()
    if doc_type not in DOC_TYPES:
        raise ValueError(f"type must be one of {', '.join(DOC_TYPES)}")
    if not title:
        raise ValueError("give the document's title")
    if not url.startswith(("http://", "https://")):
        raise ValueError("give the document's web address (http or https)")
    if not by.strip():
        raise ValueError("say who attaches it")
    n = 1
    while f"a{n}" in existing:
        n += 1
    if method not in METHOD_NOTES:
        raise ValueError("a link is attached by a person (human) or found by a search (llm)")
    return {"id": f"a{n}", "type": doc_type, "title": title, "url": url, "method": method,
            "added_by": f"{by} ({time.strftime('%Y-%m-%d')})", "note": note.strip() or METHOD_NOTES[method]}


def attach(entry_id: str, doc_type: str, title: str, url: str, by: str, note: str = "",
           root: Path = LIBRARY_DIR, km=None, method: str = "human") -> dict:
    """A person attaches a document link to an entry (or a search files one it found: method llm). The library is
    checked again before the change is kept."""
    e = load_entry(root / "entries" / entry_id)
    if any(d.url == url.strip() for d in e.documents):
        raise ValueError("this entry already has that document")
    d = _new_document([x.id for x in e.documents], doc_type, title, url, by, note, method)
    e.documents.append(Document(**d))
    write_entry(e, root)
    try:
        load_library(root, km=km)
    except Exception:
        e.documents.pop()
        write_entry(e, root)
        raise
    return d


def attach_to_controller(cid: str, doc_type: str, title: str, url: str, by: str, note: str = "",
                         root: Path = LIBRARY_DIR, km=None, method: str = "human") -> dict:
    """A person attaches a document link to a controller profile (kept in library/controller_documents.yaml, so the
    profile files, with their notes, stay as written)."""
    p = load_controllers(km=km).get(cid)
    if p is None:
        raise KeyError(cid)
    have = controller_documents(p, root)
    if any(d.get("url") == url.strip() for d in have):
        raise ValueError("this controller already has that document")
    d = _new_document([x["id"] for x in have], doc_type, title, url, by, note, method)
    all_ = _attached(root)
    all_.setdefault(cid, []).append(d)
    (root / ATTACHED).write_text(
        "# Documents people attached to controller profiles (knowledge_model/controllers/), by controller id.\n"
        + yaml.safe_dump({"controllers": all_}, sort_keys=False, allow_unicode=True, width=120))
    return d


# ---------------------------------------------------------------------- the 3D drawing of an entry


def graphic_payload(e: Entry, km, anchors: dict | None = None) -> dict:
    """The 3D equipment view's payload for a library entry (the shape equipment_view.equipment_payload gives for a
    unit of a project). The drawing is the family's template; the entry's point list decides the options drawn and
    where each point is pinned: a point on the slot its class fills, else on the part a name rule gives it. Points
    that fit neither stay off the drawing and are listed. Values are simulated."""
    from ..equipment_view import DECK_PARTS, assign_slots, deck, load_anchors, pin_place, variant
    from ..value_model import describe
    anchors = load_anchors() if anchors is None else anchors
    g = graphic(e, km, anchors)
    if not g["available"]:
        raise ValueError(g["why"])
    t = km.templates[g["template"]]
    spec = anchors[t.id]
    roles = {s.role for s in t.slots}
    docs = {d.id: d for d in e.documents}
    points: dict[str, dict] = {}
    slots_: dict[str, list[str]] = {}
    free = []
    for i, p in enumerate(e.points, 1):
        pid = f"p{i}"
        d = docs.get(p.document)
        own = p.protocol == "template"  # a stand-in's point is the template's own slot, named by its role
        points[pid] = {
            "label": p.name.replace("_", " ") if own else p.name, "cls": p.cls, "confidence": p.confidence,
            "status": e.status, "via": None, "sub_equipment": None, "object": p.object, "access": p.access,
            "units": p.units, "description": p.description, "document": p.document, "page": p.page,
            "prov": {"method": e.proposed_by.get("method"), "confidence": p.confidence, "status": e.status,
                     "source_file": d.title if d else ("the template" if own else None),
                     "source_ref": f"p. {p.page}" if p.page else None, "revision": 1}}
        if own and p.name in roles:
            slots_.setdefault(p.name, []).append(pid)
        else:
            free.append({"id": pid, "label": p.name, "cls": p.cls, "context": p.description})
    found, unplaced = assign_slots(t, free, km)
    for role, ids in found.items():
        slots_.setdefault(role, []).extend(ids)
    for role, ids in slots_.items():
        a = spec["anchors"][role]
        for pid in ids:
            points[pid].update(role=role, part=a["part"], at=a.get("at"))
    for pid in unplaced:
        p = points[pid]
        part, at, how = pin_place(spec, f"{p['label']} {p.get('description') or ''}", km)
        # the fallback part (the unit's controller) would stack every unmatched point on one pin: those stay off
        p.update(role=None, part=part if how == "pin rule" else None, at=at if how == "pin rule" else None)
        if how == "pin rule":
            p["pinned_by"] = how
    # the schedule tags the entry is seen under say what kind of unit it is (ITD's SN snorkels, SAV supply valves)
    var = variant(t, slots_, e.model_family, set(), km, "", e.brick_class,
                  {"units": [s.get("unit") for s in e.seen_in if s.get("unit")]},
                  tuple(p["label"] for p in points.values()))
    # the entry's own variant.yaml wins: what the manufacturer's documents say the model is (an air-cooled chiller
    # has condenser points too, which the rule above reads as water-cooled)
    var.update({k: v for k, v in (e.variant or {}).items() if k in var})
    if var.get("dual_duct"):
        for p in points.values():
            if p["part"] in DECK_PARTS:
                p["at"] = deck(p["label"], km)
    for p in points.values():
        p["sim"] = describe(p["cls"], p["role"], p["part"], p["at"] if p["part"] in DECK_PARTS else None,
                            t.id, p["label"])
    required = [s for s in t.slots if s.required]
    return {
        "project": "Equipment library",
        "equipment": {"id": e.id, "label": e.model_family, "cls": e.brick_class, "template": t.id,
                      "slot_fill": round(sum(1 for s in required if slots_.get(s.role)) / len(required), 4)
                      if required else 1.0,
                      "prov": {"method": e.proposed_by.get("method"), "status": e.status}},
        "variant": var,
        "slots": [{"role": s.role, "classes": list(s.classes), "required": s.required, "medium": s.medium or None,
                   "anchor": spec["anchors"][s.role], "points": slots_.get(s.role, [])} for s in t.slots],
        "points": points,
        "unplaced": sorted(unplaced, key=lambda i: points[i]["label"]),
        "relations": {"fed_by": [], "feeds": [], "part_of": None, "with": []},
        "value_source": "simulated",
    }


def graphic_summary(e: Entry, km, anchors: dict | None = None) -> dict:
    """For the entry's page: whether it has a drawing, and how many of its points are on it."""
    g = graphic(e, km, anchors)
    if not g["available"]:
        return g
    p = graphic_payload(e, km, anchors)
    on = sum(1 for x in p["points"].values() if x["part"])
    return {**g, "points_on": on, "points_off": len(p["points"]) - on,
            "options": [k if v is True else str(v) for k, v in p["variant"].items() if v],
            # by the point's place in the list (0-based): the part it is pinned on; the view's point ids are p1, p2...
            "placed": {int(pid[1:]) - 1: x["part"] for pid, x in p["points"].items() if x["part"]}}
