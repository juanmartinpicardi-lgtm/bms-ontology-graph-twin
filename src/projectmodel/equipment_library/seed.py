"""Seed the library from the dev document sets, and resolve every unit's make and model.

    1. Read each set's equipment schedules (schedule_scan) and, for Troop D, its specification (spec).
    2. File a proposed entry for each make and model the schedules name (rule, no model call). A make with no model
       gets a "make only" proposal: the model is still to confirm.
    3. Keep one representative entry per family, built from the knowledge model's template: what a unit with no make
       or model stands on (controls diagrams, estimates; not field wiring).
    4. Resolve every unit with the order of evidence (resolve.py) and count it against the done-when.

Only the dev sets are read. liberty_boe is held out: this module refuses it.
Entries already reviewed by a person (approved, rejected) or written by library_seek are never overwritten; only their
`seen_in` list grows.
"""
from __future__ import annotations

import shutil
import time
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from ..intake import tags
from .catalog import ROOT, Entry, Library, PointRow, load_library, slug, squash, write_entry
from .resolve import Choice, as_fact, from_schedule, from_spec, resolve
from .schedule_scan import ScheduleUnit, scan
from .spec import by_family, page_texts, read_spec

HELD_OUT = {"liberty_boe"}
DEV_SETS = {
    "troop_d": {"schedules": ["test_packages/troop_d/2_equipment_schedules.pdf"],
                "spec": "data/raw/troop_d/R2517-01_Final_Bid_Specs.pdf",
                "units": "data/documents/troop_d/building.yaml"},
    "msu_mbb": {"schedules": ["data/examples/msu_mbb/MSU_schedules_M101-M102_M401.pdf"]},
    "itd_d1_lab": {"schedules": ["data/examples/itd_d1_lab/ITD_schedules_M5.0-M5.3.pdf"]},
}
# building.yaml lists -> family (Troop D's unit list: units that have no schedule row still need a choice)
TROOP_D_LISTS = {"ahu": "ahu", "chillers": "chiller", "pumps": "pump", "vav": "vav", "vave": "vav", "fvav": "vav",
                 "exhaust_fans": "exhaust_fan", "mini_splits": "split_system", "unit_heaters": "unit_heater",
                 "hydronic_specialties": "hydronic_specialty"}


def data_file(rel: str) -> Path | None:
    """A dev-set file: in this checkout, or in the main checkout when this is a worktree (raw data is not in git)."""
    for base in (ROOT, *(p for p in ROOT.parents if (p / ".git").is_dir())):
        if (base / rel).exists():
            return base / rel
    return None


@dataclass
class SetResult:
    name: str
    units: list[ScheduleUnit]
    choices: list[Choice]
    files: list[str]
    missing: list[str] = field(default_factory=list)


# ---------------------------------------------------------------------- 2-3. entries


def representative_entries(lib: Library, km) -> list[Entry]:
    """One representative entry per unit family, from its knowledge-model template (no template: no points)."""
    out = []
    for fam, info in lib.families.items():
        if not lib.is_unit_family(fam):
            continue
        tmpl = km.templates.get(info.get("template") or "")
        points = [PointRow(s.role, "", "template", s.classes[0] if s.classes else None,
                           description=("required" if s.required else "optional") + (f", {s.medium}" if s.medium else ""))
                  for s in (tmpl.slots if tmpl else [])]
        out.append(Entry(
            f"representative-{fam.replace('_', '-')}", "representative", "", fam, f"Representative {fam.replace('_', ' ')}",
            info["brick_class"], info.get("template"), [], {}, [], None, "proposed", None,
            {"method": "template", "by": "seed", "date": time.strftime("%Y-%m-%d"),
             "template": info.get("template") if tmpl else None}, [],
            "Stands in for a unit with no make or model in its documents. Good for controls diagrams and estimates; "
            "not for field wiring. Built by rule from the knowledge model's template; a person approves it."
            if tmpl else "Stands in for a unit with no make or model in its documents. This family has no template "
            "yet, so no points; a person approves it.", [], points, {}))
    return out


def proposals(units: list[tuple[str, ScheduleUnit]], lib: Library) -> dict[str, Entry]:
    """Proposed entries for the makes and models the schedules name, keyed by entry id. A make and model an entry
    already covers adds to that entry's `seen_in`."""
    out: dict[str, Entry] = {}
    for project, u in units:
        m = lib.manufacturer(u.manufacturer)
        if not m or not lib.is_unit_family(u.family):
            continue
        seen = {"project": project, "unit": u.tag, "file": u.src.get("file"), "page": u.src.get("page")}
        have = lib.find(m.name, u.model) if u.model else lib.make_only(m.name, u.family)
        eid = have.id if have else slug(m.name, u.model) if u.model else slug(m.name, u.family, "model-to-confirm")
        e = out.get(eid) or have
        if e is None:
            info = lib.families[u.family]
            e = Entry(eid, "model", m.name, u.family, f"{m.name} {u.model or u.family.replace('_', ' ')}",
                      info["brick_class"], info.get("template"), [u.model] if u.model else [], {}, [],
                      m.bacnet_vendor_id, "proposed", None,
                      {"method": "rule", "by": "seed: equipment schedule", "date": time.strftime("%Y-%m-%d")}, [],
                      "From the equipment schedule; no manufacturer document yet: library_seek can read them."
                      if u.model else "The schedule names the make only: the model is still to confirm.")
        if not any(s["project"] == project and s["unit"] == u.tag for s in e.seen_in):
            e.seen_in.append(seen)
        out[eid] = e
    return out


# ---------------------------------------------------------------------- 1 and 4. read and resolve


def read_set(name: str, lib: Library) -> tuple[list[ScheduleUnit], dict, list[str], list[str]]:
    if name in HELD_OUT:
        raise ValueError(f"{name} is held out: the library is never seeded or tuned on it")
    cfg = DEV_SETS[name]
    units, files, missing = [], [], []
    for rel in cfg["schedules"]:
        p = data_file(rel)
        if p is None:
            missing.append(rel)
            continue
        files.append(rel)
        units += scan(p, lib, p.name)
    spec = {}
    if cfg.get("spec"):
        p = data_file(cfg["spec"])
        if p is None:
            missing.append(cfg["spec"])
        else:
            files.append(cfg["spec"])
            spec = by_family(read_spec(page_texts(p), lib))
    return units, spec, files, missing


def unit_list(name: str, scanned: list[ScheduleUnit]) -> list[tuple[str, str | None, ScheduleUnit | None]]:
    """(tag, family, schedule row) for every unit of the set: Troop D's building list, else the schedule rows."""
    by_tag = {tags.normal(u.tag) or u.tag.upper(): u for u in scanned}
    cfg = DEV_SETS[name]
    p = data_file(cfg["units"]) if cfg.get("units") else None
    if not p:
        return [(u.tag, u.family, u) for u in scanned]
    data = yaml.safe_load(p.read_text())
    out = []
    for key, fam in TROOP_D_LISTS.items():
        for item in data.get(key, []):
            tag = item["tag"] if isinstance(item, dict) else item[0]
            out.append((tag, fam, by_tag.get(tags.normal(tag) or tag.upper())))
    return out


def resolve_set(name: str, scanned: list[ScheduleUnit], spec: dict, lib: Library) -> list[Choice]:
    out = []
    for tag, fam, row in unit_list(name, scanned):
        ev = (from_schedule(row) if row else []) + from_spec(spec.get(fam))
        out.append(resolve(tag, fam, ev, lib))
    return out


def seed(sets: list[str] = tuple(DEV_SETS), root: Path | None = None, km=None, write: bool = True) -> dict:
    """Seed the library from the dev sets and resolve their units. Returns the report (done-when numbers)."""
    if km is None:
        from .catalog import _km
        km = _km()
    lib = load_library(root, km=km) if root else load_library(km=km)
    read = {s: read_set(s, lib) for s in sets}
    reps = {e.id: e for e in representative_entries(lib, km)}
    props = proposals([(s, u) for s, (units, *_rest) in read.items() for u in units], lib)
    if write:
        for e in reps.values():
            old = lib.entries.get(e.id)
            # A person's decision (approved or rejected) is kept; a stand-in still waiting is rebuilt from its template.
            if old is None or (old.status == "proposed" and old.proposed_by.get("method") == "template"):
                write_entry(e, lib.root)
        for e in props.values():
            old = lib.entries.get(e.id)
            if old is not None and (old.status != "proposed" or old.proposed_by.get("method") != "rule"):
                old.seen_in = e.seen_in  # reviewed or read by library_seek: only seen_in grows
                write_entry(old, lib.root)
            else:
                write_entry(e, lib.root)
        for old in lib.entries.values():  # a rule's proposal no schedule names any more: gone with the next run
            if old.kind == "model" and old.status == "proposed" and old.proposed_by.get("method") == "rule" \
                    and old.id not in props and old.path:
                shutil.rmtree(old.path)
        lib = load_library(lib.root, km=km)
    else:
        lib.entries.update({**reps, **props})
    results = {s: SetResult(s, units, resolve_set(s, units, spec, lib), files, missing)
               for s, (units, spec, files, missing) in read.items()}
    return report(results, lib)


def report(results: dict[str, SetResult], lib: Library) -> dict:
    sets = {}
    for s, r in results.items():
        named = [c for c in r.choices if c.manufacturer or c.model]
        covered = [c for c in named if (c.entry and not c.representative) or c.pending]
        sets[s] = {
            "files": r.files, "missing_files": r.missing,
            "units": len(r.choices), "with_make_or_model": len(named),
            "covered_by_entry_or_proposal": len(covered),
            "not_covered": [c.unit for c in named if c not in covered],
            "to_model_card": sum(1 for c in r.choices if c.entry and not c.representative),
            "make_only_pending": sum(1 for c in r.choices if c.pending and c.representative),
            "representative": sum(1 for c in r.choices if c.representative and not c.manufacturer),
            "unresolved": [c.unit for c in r.choices if not c.entry],
            "choices": [as_fact(c) for c in r.choices],
        }
    entries = list(lib.entries.values())
    return {
        "sets": sets,
        "entries": {"model": sum(e.kind == "model" for e in entries),
                    "representative": sum(e.kind == "representative" for e in entries),
                    "approved": sum(e.approved for e in entries),
                    "representative_proposed": sum(e.kind == "representative" and e.status == "proposed"
                                                   for e in entries),
                    "proposed": sum(e.status == "proposed" for e in entries)},
        "point_templates": [{"entry": e.id, "points": len(e.points),
                             "protocols": sorted({p.protocol for p in e.points})} for e in lib.point_templates()],
    }


def markdown(rep: dict) -> str:
    """The report in short plain words."""
    lines = ["# Equipment library: seed report", "",
             "Dev sets only (liberty_boe is held out). Generated by `scripts/seed_library.py`.", ""]
    for s, r in rep["sets"].items():
        lines += [f"## {s}", "",
                  f"- Units: {r['units']}. With a make or model in the documents: {r['with_make_or_model']}.",
                  f"- Of those, with an entry or a pending proposal: {r['covered_by_entry_or_proposal']}"
                  + (f" (not yet: {', '.join(r['not_covered'])})" if r["not_covered"] else "") + ".",
                  f"- Resolved to a model entry: {r['to_model_card']}. Make known, model to confirm: "
                  f"{r['make_only_pending']}. Representative (no make or model): {r['representative']}.",
                  f"- Not resolved: {', '.join(r['unresolved']) or 'none'}.", ""]
        if r["missing_files"]:
            lines += [f"- Files not found here: {', '.join(r['missing_files'])}.", ""]
    e = rep["entries"]
    lines += ["## Library", "",
              f"- Entries: {e['model']} model, {e['representative']} representative. "
              f"Approved by a person: {e['approved']}. Waiting for a person: {e['proposed']} "
              f"({e['representative_proposed']} of them representative stand-ins, still usable but unconfirmed).",
              f"- Point-list templates (BACnet or Modbus, page-cited): {len(rep['point_templates'])}: "
              + ", ".join(f"{t['entry']} ({t['points']} points)" for t in rep["point_templates"]) + ".", ""]
    return "\n".join(lines)


__all__ = ["seed", "report", "markdown", "DEV_SETS", "HELD_OUT", "squash"]
