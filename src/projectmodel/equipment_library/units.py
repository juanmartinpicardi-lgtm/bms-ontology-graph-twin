"""A project's units and their make and model, read from the project's own graph (D2, plan §6.1), as model cards.

    ensure(store, project)            resolve every unit once per graph revision; saved in library_choices
    cards(store, project)             every unit's card: its model entry, or "representative", with citations
    point_lists(units, lib)           unit -> library entry with a BACnet or Modbus point list (for point binding)

The evidence is what the graph already holds for each equipment node: the make and model the guided setup read from
the equipment schedule (attrs make, manufacturer, model, outdoor_model, basis_of_design), with the node's source
file and page. resolve.py applies the order of evidence and finds the library entry. A swap the person confirmed
(proposals.py writes attrs library_entry) is the person's choice: method human, confirmed.

A run is a rule (no model call). Its rows go to library_choices (choices.py) with the graph revision they were read
from; the next read after the graph changes resolves again. People's decisions (method human) are kept.

Library entries stay `proposed` (shown "pending") until a person approves them, representative stand-ins too. A card
says so, and cites its pages: where the make and model were read, and the entry's documents, protocols and point
list pages.
"""
from __future__ import annotations

import json
import os
import re
import threading

from ..db.store import Store
from ..tree import rel_source
from . import choices
from . import pictures
from .catalog import LIBRARY_DIR, Entry, Library, load_library
from .resolve import Evidence, as_fact, resolve

# The family the guided setup gives a unit (tags rules) -> the library's family (library/families.yaml).
FAMILY = {"ef": "exhaust_fan", "fvav": "vav", "vave": "vav", "split": "split_system", "uh": "unit_heater",
          "specialty": "hydronic_specialty"}
NOT_UNITS = {"system"}  # a plant group (CHW-PLANT) is a set of units, not one: no make or model
EVIDENCE_WORDS = {"schedule": "Equipment schedule", "spec": "Specification", "submittal": "Controls submittal",
                  "bms": "BMS export", "nameplate": "Nameplate", "none": "The unit only, with no make or model",
                  "person": "A person's choice"}
DOC_WORDS = {"data_sheet": "Data sheet", "iom_manual": "IOM manual", "controls_manual": "Controls manual",
             "protocol_guide": "Protocol guide", "bacnet_pics": "BACnet PICS", "modbus_map": "Modbus register map",
             "wiring_diagram": "Wiring diagram", "service_schedule": "Service schedule", "submittal": "Submittal",
             "spec_sheet": "Spec sheet", "other": "Document"}
PROTOCOL_WORDS = {"bacnet_ip": "BACnet/IP", "bacnet_mstp": "BACnet MS/TP", "modbus_rtu": "Modbus RTU",
                  "modbus_tcp": "Modbus TCP", "lonworks": "LonWorks", "n2": "N2", "gateway": "Gateway",
                  "none": "None"}
SHORT = {"ahu": "AHU", "vav": "VAV", "rtu": "RTU", "fcu": "FCU", "vfd": "VFD"}
HOW_WORDS = {"native": "native", "option_card": "option card", "gateway": "gateway", "not_available": "not available"}

_lock = threading.Lock()
_cache: dict = {}


def library(root=LIBRARY_DIR) -> Library:
    """The library, read again only when one of its files changed (a person approved an entry, a seek filed one)."""
    stamp = max((os.stat(p).st_mtime_ns for p in root.rglob("*.yaml")), default=0)
    with _lock:
        hit = _cache.get(str(root))
        if hit and hit[0] == stamp:
            return hit[1]
    lib = load_library(root, validate=False)  # the library page validates; a card never fails on a bad entry
    with _lock:
        _cache[str(root)] = (stamp, lib)
    return lib


def family_of(attrs: dict, cls: str | None, lib: Library) -> str | None:
    """The library family of a unit: its setup family, else the one family whose class is the node's class."""
    fam = attrs.get("family")
    if fam in NOT_UNITS:
        return None
    fam = FAMILY.get(fam, fam)
    if fam in lib.families:
        return fam
    hits = [f for f, info in lib.families.items() if cls and info.get("brick_class") == cls]
    return hits[0] if len(hits) == 1 else None


def _src(row) -> dict:
    """The node's source as a citation: file, sheet and page ("M-401 page 1")."""
    ref = row["source_ref"] or ""
    m = re.match(r"^(.*?)\s*page\s+(\d+)$", ref.strip(), re.I)
    out = {"file": rel_source(row["source_file"]) if row["source_file"] else ""}
    if m:
        if m.group(1):
            out["sheet"] = m.group(1).strip(" ,·")
        out["page"] = int(m.group(2))
    elif ref:
        out["section"] = ref
    return out


def evidence(row, attrs: dict) -> list[Evidence]:
    """What the graph says about the unit's make and model."""
    make = attrs.get("make") or attrs.get("manufacturer")
    model = attrs.get("model") or attrs.get("outdoor_model")
    bod = attrs.get("basis_of_design")
    if not (make or model or bod):
        return []
    return [Evidence("schedule", make, model, basis_of_design=[bod] if bod else [], src=_src(row),
                     method=row["method"] if row["method"] in ("parsed", "rule", "llm") else "rule",
                     note=attrs.get("schedule") or "")]


def _revision(store: Store, project: str) -> int:
    return store.conn.execute("SELECT COALESCE(MAX(revision), 0) FROM runs WHERE project = ?",
                              (project,)).fetchone()[0]


def units(store: Store, project: str, lib: Library) -> list[tuple]:
    """(node row, attrs, family) for every equipment node that is a unit (not rejected, not a plant group)."""
    out = []
    for r in store.nodes(project, "equipment"):
        if r["status"] == "rejected":
            continue
        attrs = json.loads(r["attrs"] or "{}")
        if attrs.get("family") in NOT_UNITS:
            continue
        fam = family_of(attrs, r["class"], lib)
        if fam is not None and not lib.is_unit_family(fam):
            continue
        out.append((r, attrs, fam))
    return out


def resolve_project(store: Store, project: str, lib: Library | None = None, write: bool = True) -> list[dict]:
    """Every unit's make-and-model choice as a fact (resolve.as_fact), saved in library_choices when `write`."""
    lib = lib or library()
    facts = []
    for r, attrs, fam in units(store, project, lib):
        c = resolve(r["label"], fam, evidence(r, attrs), lib)
        if not c.src:  # no make or model anywhere: cite where the unit itself was read
            c.src = _src(r)
        if attrs.get("library_entry") and r["confirmed_by"]:  # a swap a person confirmed (proposals.py)
            e = lib.entries.get(attrs["library_entry"])
            c.manufacturer, c.model = e.manufacturer if e else attrs.get("make"), attrs.get("model") or c.model
            c.entry, c.representative, c.entry_status = attrs["library_entry"], False, e.status if e else None
            c.method, c.status, c.confidence, c.evidence = "human", "confirmed", 1.0, "person"
            c.why = f"Swapped to {c.manufacturer} {c.model} by {r['confirmed_by']}"
        facts.append(as_fact(c))
    if write:
        choices.save(store, project, facts, revision=_revision(store, project))
    return facts


def ensure(store: Store, project: str, lib: Library | None = None) -> list[dict]:
    """The project's choices, resolved again when the graph has a newer revision than the machine rows (or none)."""
    rows = choices.rows(store, project)
    machine = [r["revision"] for r in rows if r["method"] != "human"]
    if machine:
        stale = max(machine) < _revision(store, project)
    else:  # nothing yet, or only people's rows: a unit with no row still needs the machine's choice
        stale = _missing(store, project, rows, lib)
    if stale:
        resolve_project(store, project, lib)
        rows = choices.rows(store, project)
    return rows


def _missing(store: Store, project: str, rows: list[dict], lib: Library | None) -> bool:
    have = {r["unit"] for r in rows}
    return any(r["label"] not in have for r, _a, _f in units(store, project, lib or library()))


# ---------------------------------------------------------------------- cards


def _cite(src_file: str, ref: str) -> str:
    return " · ".join(x for x in (src_file, ref) if x)


def entry_card(e: Entry) -> dict:
    """An entry as the card shows it: status (approved or pending), documents, protocols and point list pages."""
    docs = {d.id: d for d in e.documents}
    pages: dict[str, set] = {}
    for p in e.points:
        if p.protocol in ("bacnet", "modbus") and p.document:
            pages.setdefault(p.document, set()).add(p.page)
    return {
        "id": e.id, "kind": e.kind, "manufacturer": e.manufacturer, "family": e.family,
        "model_family": e.model_family, "model_codes": e.model_codes, "brick_class": e.brick_class,
        "template": e.template, "status": e.status,
        "status_label": "approved" if e.approved else "rejected" if e.status == "rejected" else "pending",
        "approved_by": e.approved_by, "proposed_by": e.proposed_by.get("method"),
        "built_from": e.proposed_by.get("template") or e.proposed_by.get("by") or e.proposed_by.get("job"),
        "notes": e.notes.strip(),
        "documents": [{"id": d.id, "type": d.type, "type_label": DOC_WORDS.get(d.type, d.type), "title": d.title,
                       "url": d.url, "pages": d.pages, "version": d.version, "fetched": d.fetched} for d in e.documents],
        "protocols": [{"protocol": p.get("protocol"), "label": PROTOCOL_WORDS.get(p.get("protocol"), p.get("protocol")),
                       "how": HOW_WORDS.get(p.get("how"), p.get("how")), "document": p.get("document"),
                       "document_title": docs[p["document"]].title if p.get("document") in docs else None,
                       "page": p.get("page")} for p in e.protocols],
        "points": len(e.points), "point_list": e.has_point_list,
        "point_protocols": sorted({p.protocol for p in e.points if p.protocol in ("bacnet", "modbus")}),
        "point_pages": [{"document": d, "title": docs[d].title if d in docs else d,
                         "pages": sorted(x for x in pg if isinstance(x, int))} for d, pg in sorted(pages.items())],
        "seen_in": e.seen_in[:12],
        "picture": e.id in pictures.index(),  # an illustration of the model (pictures.py), never evidence
    }


def card(row: dict, lib: Library, node_id: str | None = None) -> dict:
    """One unit's model card from its library_choices row."""
    e = lib.entries.get(row["entry"]) if row.get("entry") else None
    rep = bool(row["representative"])
    # a make with no model: the make-only proposal waiting for its model, while the representative serves
    pending = lib.make_only(row["manufacturer"], row["family"]) if rep and row["manufacturer"] else None
    if rep:
        fam = row["family"] or "unit"
        title = f"Representative {SHORT.get(fam, fam.replace('_', ' '))}"
    else:
        title = " ".join(x for x in (row["manufacturer"], row["model"]) if x) or (e.model_family if e else row["unit"])
    src_file = rel_source(row["source_file"]) if row["source_file"] else ""
    return {
        "unit": row["unit"], "node": node_id, "family": row["family"], "title": title,
        "representative": rep, "manufacturer": row["manufacturer"], "model": row["model"],
        "make_known": bool(row["manufacturer"]),
        "choice": {"evidence": row["evidence"], "evidence_label": EVIDENCE_WORDS.get(row["evidence"], row["evidence"]),
                   "source_file": src_file, "source_ref": row["source_ref"], "cite": _cite(src_file, row["source_ref"]),
                   "method": row["method"], "confidence": row["confidence"], "status": row["status"],
                   "why": row["why"], "candidates": row["candidates"], "needs_seek": row["needs_seek"],
                   "decided_by": row.get("decided_by"), "revision": row["revision"]},
        "entry": entry_card(e) if e else None,
        "pending_entry": entry_card(pending) if pending else None,
        "status_label": (entry_card(e)["status_label"] if e else "no entry"),
        "field_wiring": bool(e and e.approved and e.has_point_list and not rep),
    }


def cards(store: Store, project: str, lib: Library | None = None) -> dict:
    """Every unit's model card, keyed by equipment node id, with counts."""
    lib = lib or library()
    rows = {r["unit"]: r for r in ensure(store, project, lib)}
    out = {}
    for r, _attrs, _fam in units(store, project, lib):
        row = rows.get(r["label"])
        if row:
            out[r["id"]] = card(row, lib, r["id"])
    vals = list(out.values())
    return {"units": out, "counts": {
        "units": len(vals), "model": sum(not c["representative"] for c in vals),
        "representative": sum(c["representative"] for c in vals),
        "approved": sum(c["status_label"] == "approved" for c in vals),
        "pending": sum(c["status_label"] == "pending" for c in vals),
        "point_list": sum(bool(c["entry"] and c["entry"]["point_list"]) for c in vals)},
        "note": "Library entries stay pending until a person approves them in the Equipment library."}


# ---------------------------------------------------------------------- point binding


def point_lists(units_ev: dict[str, tuple[str | None, list[Evidence]]], lib: Library | None = None) -> dict[str, Entry]:
    """unit -> its library entry, when that entry has a BACnet or Modbus point list (resolve.py's order of evidence).
    A pending entry counts: what binds through it stays below auto-accept until a person approves the entry."""
    lib = lib or library()
    out = {}
    for unit, (fam, ev) in units_ev.items():
        c = resolve(unit, fam, ev, lib)
        e = lib.entries.get(c.entry) if c.entry and not c.representative else None
        if e and e.has_point_list and e.status != "rejected":
            out[unit] = e
    return out
