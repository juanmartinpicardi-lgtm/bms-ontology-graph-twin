"""The building a system test runs on: its systems, their sequences and their units with points, read from the
knowledge graph a guided setup built (intake/model.building), plus the structured sequence logic of W8 when the setup
has it.

    from_intake(it)      a guided setup (Troop D, or any building set up from its documents)
    from_building(b)     the same from an already-built building dict (what intake/model.building returns)

A system is one sequence of operation and the units it applies to: the AHU sequence and its air handlers (one run per
unit), the VAV sequences and their boxes (one run per box), the chilled water sequence and its chillers and pumps
(one run for the whole plant). Signals are tied to the graph's points by the signal's `points` matchers in the
library (words of the point's description, its class, its short name), so each step names the points it checks.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from . import library
from .engine import Unit, capabilities
from .logic import Sequence

PLANT_DEVICE = re.compile(r"(CHW|HW|CW|PLANT)", re.I)


@dataclass
class SystemRun:
    system: str                  # library system: ahu, vav, chw_plant, hw_plant
    label: str                   # the sequence's title, or the system's
    sequence: Sequence | None
    units: list[Unit] = field(default_factory=list)


@dataclass
class Site:
    name: str
    project: str
    source: str
    systems: list[SystemRun] = field(default_factory=list)

    def as_dict(self) -> dict:
        return {"name": self.name, "project": self.project, "source": self.source,
                "systems": [{"system": s.system, "label": s.label, "sequence": s.sequence.id if s.sequence else None,
                             "units": [u.tag for u in s.units]} for s in self.systems]}


def _words(s: str) -> str:
    return " ".join(re.sub(r"[^a-z0-9%]+", " ", (s or "").lower()).split())


def match_points(matchers: list[dict], points: list[dict]) -> list[dict]:
    """The points a signal stands for: a matcher hits when every one of its words is in the description, the class
    is one of its classes and the short name matches its pattern (each test only when the matcher has it)."""
    out = []
    for p in points:
        d = p["data"]
        desc, cls, short = _words(d.get("description") or ""), d.get("class") or "", d.get("short") or ""
        for m in matchers:
            if m.get("family") and m["family"] != p.get("_family"):
                continue
            if m.get("words") and not all(_words(w) in desc for w in m["words"]):
                continue
            if m.get("none") and any(_words(w) in desc for w in m["none"]):
                continue
            if m.get("classes") and cls not in m["classes"]:
                continue
            if m.get("short") and not re.search(m["short"], short, re.I):
                continue
            out.append({"id": p["id"], "label": p.get("label") or short, "class": cls,
                        "description": d.get("description")})
            break
    return out


def _sequence(fact: dict, logic: dict | None) -> Sequence:
    d = fact["data"]
    rels = (logic or {}).get("relations", [])
    return Sequence(fact["id"], d["title"], d.get("sections", []), d.get("setpoints", []), fact.get("src") or {},
                    rels)


def _system_for(family: str | None, lib: dict) -> str | None:
    return next((k for k, s in lib.items() if family in s["families"]), None)


def _num(x) -> float | None:
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def from_building(b: dict, *, name: str = "", project: str = "", source: str = "", sequence_logic: dict | None = None,
                  library_systems: dict | None = None) -> Site:
    lib = library_systems if library_systems is not None else library.systems()
    equip = b["equip"]
    by_tag = {e["tag"].upper(): n for n, e in equip.items()}
    by_device = {e["controller"]["device"]: n for n, e in equip.items() if e.get("controller")}
    points_of: dict[str, list[dict]] = {}
    loose: dict[str, list[dict]] = {}
    for p in b["points"]:
        if p.get("status") == "rejected":
            continue
        dev = p["data"].get("device") or ""
        if (n := by_device.get(dev)) is not None:
            points_of.setdefault(n, []).append(p | {"_family": equip[n]["family"]})
        else:
            loose.setdefault(dev, []).append(p | {"_family": "plant"})
    site = Site(name, project, source)
    logic = (sequence_logic or {}).get("logic", {})
    for fact in b["sequences"]:
        if fact.get("status") == "rejected":
            continue
        d = fact["data"]
        sysname = _system_for(d.get("family"), lib)
        if not sysname:
            continue
        sysdef = lib[sysname]
        seq = _sequence(fact, logic.get(fact["id"]))
        tags = [t for t in d.get("applies_to", []) if t.upper() in by_tag]
        nodes = [by_tag[t.upper()] for t in tags]
        run = SystemRun(sysname, d["title"], seq)
        if sysdef["model"].startswith("plant"):
            run.units.append(_plant_unit(sysdef, d["title"], nodes, equip, points_of, loose))
        else:
            for n in nodes:
                e = equip[n]
                attrs = dict(e.get("attrs") or {}) | {"tag": e["tag"], "schedule": e.get("schedule")}
                pts = points_of.get(n, [])
                u = Unit(e["tag"], f"unit:{n}", attrs, {}, capabilities(sysdef, attrs))
                u.points = {s: match_points(spec.get("points", []), pts) for s, spec in sysdef["signals"].items()}
                run.units.append(u)
        if run.units:
            site.systems.append(run)
    return site


def _plant_unit(sysdef: dict, title: str, nodes: list[str], equip: dict, points_of: dict, loose: dict) -> Unit:
    chw = sysdef["model"] == "plant_chw"
    units, pumps, members = [], [], []
    for n in sorted(nodes, key=lambda n: equip[n]["tag"]):
        e, a = equip[n], equip[n].get("attrs") or {}
        members.append(e["tag"])
        if e["family"] == "pump":
            pumps.append({"tag": e["tag"], "gpm": _num(a.get("gpm"))})
        else:
            tons, mbh = _num(a.get("tons")), _num(a.get("output_mbh") or a.get("mbh") or a.get("capacity_mbh"))
            cap = tons * 12000 if tons else mbh * 1000 if mbh else None
            units.append({"tag": e["tag"], "cap_btuh": cap, "gpm": _num(a.get("gpm"))})
    # the design load: the coils the plant serves (air handlers' cooling MBH), else 80 % of the plant's capacity
    coil = [_num((e.get("attrs") or {}).get("cooling_mbh" if chw else "heating_mbh")) for e in equip.values()
            if e["family"] == "ahu"]
    design = sum(c for c in coil if c) * 1000 if any(coil) else None
    attrs = {"units": units, "pumps": pumps, "design_btuh": design, "tag": title}
    pts = [p for n in nodes for p in points_of.get(n, [])]
    pts += [p for dev, ps in loose.items() if PLANT_DEVICE.search(dev) for p in ps]
    u = Unit(title, f"system:{title}", attrs, {}, capabilities(sysdef, attrs), members)
    u.points = {s: match_points(spec.get("points", []), pts) for s, spec in sysdef["signals"].items()}
    return u


def from_intake(it, library_systems: dict | None = None) -> Site:
    """The site of a guided setup: its building as the setup holds it, and the W8 logic when the setup has one."""
    from ..intake import model
    from ..intake.sequence_ai import LOGIC_KEY

    b = model.building(it)
    return from_building(b, name=it.name, project=f"intake:{it.slug}", source="guided setup",
                         sequence_logic=it.s.get(LOGIC_KEY), library_systems=library_systems)


def edit_sequence(site: Site, system: str, old: str, new: str) -> Site:
    """The same site with one phrase of a system's sequence replaced (sections and full sentences): a sequence written
    differently, for "what if" runs and for the broken-sequence test. Raises if the phrase is not there."""
    import copy

    out = copy.deepcopy(site)
    hit = False
    for s in out.systems:
        if s.system != system or s.sequence is None:
            continue
        for sec in s.sequence.sections:
            if old in sec["text"]:
                sec["text"] = sec["text"].replace(old, new)
                hit = True
        for x in s.sequence.extra:
            if old in x["text"]:
                x["text"] = x["text"].replace(old, new)
                hit = True
    if not hit:
        raise KeyError(f"{old!r} is not in the {system} sequence")
    return out
