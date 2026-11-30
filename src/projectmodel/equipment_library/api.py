"""Plain functions over the library for screens and a future HTTP API: lists and details as dicts, and a person's
review (approve or reject an entry). No Streamlit here, so the React + FastAPI screens can call the same functions."""
from __future__ import annotations

import time
from pathlib import Path

from .catalog import LIBRARY_DIR, load_entry, load_library, write_entry
from .controllers import as_rows, load_controllers


def entries(root: Path = LIBRARY_DIR, km=None) -> list[dict]:
    lib = load_library(root, km=km)
    return [{"id": e.id, "kind": e.kind, "manufacturer": e.manufacturer, "family": e.family,
             "model_family": e.model_family, "model_codes": e.model_codes, "status": e.status,
             "approved_by": e.approved_by, "documents": len(e.documents), "points": len(e.points),
             "point_list": e.has_point_list, "protocols": sorted({p["protocol"] for p in e.protocols}),
             "seen_in": len(e.seen_in), "proposed_by": e.proposed_by.get("method")}
            for e in sorted(lib.entries.values(), key=lambda e: (e.kind != "model", e.status != "proposed", e.id))]


def entry(entry_id: str, root: Path = LIBRARY_DIR) -> dict:
    e = load_entry(root / "entries" / entry_id)
    return {"entry": {k: getattr(e, k) for k in ("id", "kind", "manufacturer", "family", "model_family", "brick_class",
                                                  "template", "model_codes", "protocols", "bacnet_vendor_id", "status",
                                                  "approved_by", "proposed_by", "seen_in", "notes")},
            "documents": [vars(d) for d in e.documents],
            "points": [{("class" if k == "cls" else k): v for k, v in vars(p).items()} for p in e.points]}


def review(entry_id: str, decision: str, by: str, why: str = "", root: Path = LIBRARY_DIR, km=None) -> dict:
    """A person approves or rejects an entry. The library is checked again before the change is kept."""
    if decision not in ("approved", "rejected"):
        raise ValueError("a person approves or rejects")
    if not by.strip():
        raise ValueError("say who decides")
    folder = root / "entries" / entry_id
    e = load_entry(folder)
    old = (e.status, e.approved_by, e.notes)
    e.status = decision
    day = time.strftime('%Y-%m-%d')
    e.approved_by = f"{by} ({day})" if decision == "approved" else None
    # every decision is kept with who made it and how (a person: method human), with the reason when given
    e.notes = (e.notes + f"\n{decision.title()} by {by} (method human, {day})" + (f": {why}" if why else "")).strip()
    write_entry(e, root)
    try:
        load_library(root, km=km)
    except Exception:
        e.status, e.approved_by, e.notes = old
        write_entry(e, root)
        raise
    return entry(entry_id, root)


def controllers(km=None) -> list[dict]:
    return as_rows(load_controllers(km=km))
