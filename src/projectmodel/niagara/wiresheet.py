"""Step 3: wiresheet logic. From the building's sequences of operation, kitControl blocks and links per unit, written
into a station (.bog) as a generated output. Nothing is written into a station a person runs: the file is ours.

Rules only, no model call. For each sequence the system test runs (systest: the AHU sequence and its air handler,
the VAV sequences and their boxes, the chilled water sequence and its plant), the unit's logic facts are read the
way the system test reads them (systest/logic.py): every param and behaviour from a cited sentence of the sequence,
the unit's schedule, or the Guideline 36 / library default that fills the sequence's silence (cited too). The recipe
of the system (knowledge_model/niagara/logic.yaml) turns those facts into blocks and links:

    Logic/<unit>/<setpoint>   control:NumericWritable, fallback = the param's value (an adjustable setpoint)
    Logic/<unit>/<block>      kitControl block (LoopPoint, Reset, And, NumericSwitch, BooleanDelay...)
    links                     point -> block input, block -> block, block out -> a writable point's in10

Every block carries its trace in its own slots (metadata tags, like our pm:id): pm:block, pm:fact (the facts it
carries out), pm:source (sequence, schedule, g36, library), pm:cite (the cited sentence, short), pm:unit, and
pm:status=proposed when its sequence is not confirmed yet. The sidecar map (logic_map.json) holds the full
citations: file, sheet, page, section and sentence per fact.

    host = host.from_skeleton(st, doc)
    targets = targets_from_site(site, host)          # site: systest.site_of(intake), or site_from_package(...)
    out = build(host, targets, km)                   # {"bog", "plan", "map", "rows", "checks", "summary"}

Checks without Workbench (check_logic): the file unzips and parses; every type is one Niagara ships; every link
leaves from an existing output slot and lands on an existing input slot, one link per input; reading the file back
(read_logic) gives the same logic; the station is otherwise unchanged; every block is cited.
"""
from __future__ import annotations

import io
import json
import os
import tempfile
import zipfile
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import yaml

from . import bog
from .checks import structure_problems, type_problems
from .host import Host, HostPoint, HostUnit, logic_parent, norm
from .model import is_tag, tags_of

KM = Path(__file__).resolve().parents[3] / "knowledge_model/niagara"
LOGIC = "Logic"
TEMPLATE_SYSTEM = {"rvav": "vav"}  # a template whose id is no library family, and the system it runs


@lru_cache(maxsize=1)
def recipes() -> dict:
    return yaml.safe_load((KM / "logic.yaml").read_text())


def slots_of(t: str) -> dict | None:
    return recipes()["blocks"].get(t)


# what logic is built for ---------------------------------------------------------------------------------------------

@dataclass
class Target:
    """One logic folder: a unit (or a plant) and the sequence that runs it."""
    tag: str
    system: str                      # library system: ahu, vav, chw_plant, hw_plant
    label: str                       # the sequence's title, or why there is none
    sequence: object | None          # systest.logic.Sequence
    attrs: dict = field(default_factory=dict)
    members: list[str] = field(default_factory=list)
    status: str = "confirmed"        # the sequence fact's status (proposed: every block marked)


def targets_from_site(site, statuses: dict | None = None) -> list[Target]:
    """The units the system test runs, with their sequence: one target per unit, one per plant."""
    statuses = statuses or {}
    out = []
    for run in site.systems:
        st = statuses.get(run.sequence.id, "confirmed") if run.sequence else "default"
        for u in run.units:
            out.append(Target(u.tag, run.system, run.label, run.sequence, dict(u.attrs), list(u.members), st))
    return out


def targets_by_class(host: Host) -> list[Target]:
    """A station with no sequence (an existing station): each unit whose type has a recipe, logic from the
    Guideline 36 and library defaults alone, each block citing the default it rests on."""
    from ..systest import library
    lib = library.systems()
    fam = {f: name for name, s in lib.items() for f in s["families"]} | TEMPLATE_SYSTEM
    out = []
    for u in host.units:
        system = fam.get(u.family)
        if system and not lib[system]["model"].startswith("plant"):
            out.append(Target(u.tag, system, f"{u.tag}: no sequence of operation (defaults only)", None, {}, [],
                              "default"))
    return out


def site_from_intake(it):
    """The system test's site of a guided setup and its sequences' review status."""
    from .. import systest
    from ..intake import model
    site = systest.site_of(it)
    statuses = {f["id"]: f.get("status", "proposed") for f in model.building(it)["sequences"]}
    return site, statuses


def site_from_package(package: Path, name: str = "Niagara logic package"):
    """A test package's plans, schedules and sequences read with the setup's rules (no model), in a throwaway folder:
    the site its sequences run, as the system test sees it."""
    from ..ai.config import load_config
    from ..intake import steps as setup_steps
    from ..intake.state import Intake
    old = os.environ.get("PM_AI")
    os.environ["PM_AI"] = "off"
    load_config.cache_clear()
    try:
        with tempfile.TemporaryDirectory() as tmp:
            it = Intake.create(name, root=Path(tmp), test=True)
            for s in setup_steps.STEPS:
                if s.id in ("plans", "schedules", "sequences") and s.test_file:
                    it.add_file(s.id, s.test_file, (Path(package) / s.test_file).read_bytes())
                    setup_steps.run(it, s.id, lambda m: None)
            return site_from_intake(it)
    finally:
        if old is None:
            os.environ.pop("PM_AI", None)
        else:
            os.environ["PM_AI"] = old
        load_config.cache_clear()


def host_units(host: Host, t: Target) -> list[HostUnit]:
    """The station's equipment folders a target's logic reads and writes: the unit's own, or a plant's members and
    the plant's own folder (CHW-PLANT, whose parts are the members)."""
    if t.members:
        want = {norm(m) for m in t.members}
        return [u for u in host.units if norm(u.tag) in want or (u.parts and {norm(p) for p in u.parts} & want)]
    u = host.unit(t.tag)
    return [u] if u else []


# the plan ------------------------------------------------------------------------------------------------------------

@dataclass
class Block:
    unit: str
    name: str
    path: str
    type: str
    recipe: str                      # recipe block id, or "setpoint"
    facts: list[str]
    props: dict[str, str] = field(default_factory=dict)
    status: str = "confirmed"
    level: int = 0


@dataclass
class Link:
    src: str                         # slot path of the source (a block or a station point)
    src_slot: str
    dst: str
    dst_slot: str
    unit: str = ""

    def key(self) -> tuple:
        return (self.src, self.src_slot, self.dst, self.dst_slot)


@dataclass
class Plan:
    parent: str                      # slot path of the component holding Logic/
    blocks: list[Block]
    links: list[Link]
    units: list[dict]                # per target: what was built, what is open, what is not generated
    notes: list[str] = field(default_factory=list)

    def expected(self) -> dict:
        return {"blocks": {b.path: {"type": b.type, "block": b.recipe, "facts": ",".join(b.facts), "props": b.props,
                                    "unit": b.unit} for b in self.blocks},
                "links": sorted(lk.key() for lk in self.links)}


def _text(v) -> str:
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return f"{round(float(v), 6)}"
    return str(v)


def _match_points(matchers: list[dict], pts: list[tuple[HostUnit, HostPoint]]) -> list[HostPoint]:
    from ..systest.building import match_points
    shaped = [{"id": p.path, "label": p.name, "_family": u.family,
               "data": {"description": p.label, "class": p.cls or "", "short": p.name}} for u, p in pts]
    by = {p.path: p for _, p in pts}
    return [by[m["id"]] for m in match_points(matchers, shaped)]


def plan(host: Host, targets: list[Target], km=None) -> Plan:
    from ..systest import library, logic
    rc = recipes()
    root, _ = host.tree()
    _, parent = logic_parent(root)
    blocks: list[Block] = []
    links: list[Link] = []
    units: list[dict] = []
    notes: list[str] = []
    linked_inputs: dict[tuple[str, str], str] = {}
    taken_units: set[str] = set()
    lib = library.systems()  # loaded and schema-checked once
    for t in targets:
        recipe = rc["systems"].get(t.system)
        hus = host_units(host, t)
        if recipe is None or not hus:
            notes.append(f"{t.tag}: " + ("no recipe for the system " + t.system if recipe is None else
                                         "not in the station (no equipment folder)"))
            continue
        sysdef = lib[t.system]
        lg = logic.build(sysdef, t.sequence, t.attrs)
        facts = lg.facts
        on = lambda b: bool(b) and bool(facts[b].value)  # noqa: E731
        signals = {k: v.get("points", []) for k, v in sysdef["signals"].items()}
        signals |= {k: v.get("points", []) for k, v in (recipe.get("signals") or {}).items()}
        sig_text = {k: v.get("text", k) for k, v in sysdef["signals"].items()} | \
            {k: v.get("text", k) for k, v in (recipe.get("signals") or {}).items()}
        pts = [(u, p) for u in hus for p in u.points]
        matched: dict[str, list[HostPoint]] = {}

        def points_for(sig: str) -> list[HostPoint]:
            if sig not in matched:
                matched[sig] = _match_points(signals.get(sig, []), pts) if signals.get(sig) else []
            return matched[sig]

        slot = bog.safe_name(t.tag)
        while slot in taken_units:
            slot += "_2"
        taken_units.add(slot)
        folder = f"{parent}/{LOGIC}/{bog.escape(slot)}"
        status = "proposed" if t.status == "proposed" else "confirmed"
        mine: list[Block] = []
        open_: list[dict] = []
        out_notes: list[dict] = []
        by_id = {b["id"]: b for b in recipe["blocks"]}
        built = {b["id"] for b in recipe["blocks"] if not b.get("when") or on(b["when"])}
        sp_spec = [s if isinstance(s, dict) else {"param": s} for s in recipe.get("setpoints", [])]
        sp_by = {s["param"]: s for s in sp_spec}
        used_sp: dict[str, Block] = {}

        def setpoint(param: str) -> Block:
            if param not in used_sp:
                f = facts[param]
                b = Block(t.tag, param.upper(), f"{folder}/{bog.escape(param.upper())}", "control:NumericWritable",
                          "setpoint", [param], {"fallback": _text(float(f.value))}, status, 0)
                facet = _units_facet(f.unit)
                if facet:
                    b.props["facets"] = f"units={facet}|precision=i:1"
                used_sp[param] = b
                mine.append(b)
            return used_sp[param]

        def resolve(ref: str, seen=()) -> tuple[str, str] | str:
            """(source path, slot) or why the input stays open."""
            if ref.startswith("signal:"):
                sig = ref[7:]
                ps = points_for(sig)
                return (ps[0].path, "out") if ps else f"no point in the station for {sig_text.get(sig, sig)}"
            if ref.startswith("param:"):
                b = setpoint(ref[6:])
                return (b.path, "out")
            name, _, slot_ = ref.partition(".")
            if name in built:
                return (f"{folder}/{bog.escape(name)}", slot_ or "out")
            spec = by_id.get(name)
            if spec and spec.get("bypass") and name not in seen:
                return resolve(spec["in"][spec["bypass"]], (*seen, name))
            why = f"{name} is not built ({spec['when']} is off in this building's logic)" if spec else f"no {name}"
            return why

        made: dict[str, Block] = {}
        for spec in recipe["blocks"]:
            if spec["id"] not in built:
                continue
            path = f"{folder}/{bog.escape(spec['id'])}"
            props = {}
            for k, v in (spec.get("set") or {}).items():
                if isinstance(v, dict):
                    f = facts[v["param"]]
                    val = float(f.value) * float(v.get("scale", 1))
                    props[k] = str(int(round(val))) if k in ("onDelay", "offDelay") else _text(val)
                else:
                    props[k] = _text(v)
            b = Block(t.tag, spec["id"], path, spec["type"], spec["id"], list(spec["facts"]), props, status)
            made[spec["id"]] = b
            mine.append(b)
        for spec in recipe["blocks"]:
            if spec["id"] not in built:
                continue
            b = made[spec["id"]]
            for slot_in, ref in (spec.get("in") or {}).items():
                cond = (spec.get("in_when") or {}).get(slot_in)
                if cond and not on(cond):
                    open_.append({"block": b.name, "input": slot_in,
                                  "why": f"{cond} is off in this building's logic: not linked"})
                    continue
                r = resolve(ref)
                if isinstance(r, str):
                    open_.append({"block": b.name, "input": slot_in, "why": r})
                    continue
                links.append(Link(r[0], r[1], b.path, slot_in, t.tag))
                linked_inputs[(b.path, slot_in)] = r[0]
        # outputs: a block's own, a skipped block's moved to what bypasses it, a setpoint's
        outs: list[tuple[tuple[str, str], dict, str]] = []
        for spec in recipe["blocks"]:
            for o in spec.get("out") or []:
                o = o if isinstance(o, dict) else {"to": o}
                if spec["id"] in built:
                    outs.append(((made[spec["id"]].path, "out"), o, spec["id"]))
                elif spec.get("bypass") and not isinstance(r := resolve(spec["id"]), str):
                    outs.append((r, o, spec["id"]))
                else:
                    out_notes.append({"block": spec["id"], "to": o["to"],
                                      "why": f"{spec['id']} is not built ({spec.get('when')} is off)"})
        for s in sp_spec:
            for o in s.get("out") or []:
                o = o if isinstance(o, dict) else {"to": o}
                outs.append(((setpoint(s["param"]).path, "out"), o, s["param"].upper()))
        prio = rc.get("priority", "in10")
        for (src, src_slot), o, who in outs:
            if o.get("when") and not on(o["when"]):
                out_notes.append({"block": who, "to": o["to"], "why": f"{o['when']} is off: not linked"})
                continue
            sig = o["to"][7:]
            ps = [p for p in points_for(sig) if p.writable]
            if o.get("pick"):
                i = {"first": 0, "second": 1}[o["pick"]]
                ps = ps[i:i + 1]
            if not ps:
                out_notes.append({"block": who, "to": o["to"],
                                  "why": f"no writable point in the station for {sig_text.get(sig, sig)}"})
                continue
            for p in ps:
                if (p.path, prio) in linked_inputs:
                    out_notes.append({"block": who, "to": p.path, "why": f"{prio} already linked from "
                                      f"{linked_inputs[(p.path, prio)]}"})
                    continue
                links.append(Link(src, src_slot, p.path, prio, t.tag))
                linked_inputs[(p.path, prio)] = src
                owner = next((b for b in mine if b.path == src), None)
                if o.get("when") and owner is not None and o["when"] not in owner.facts:
                    owner.facts.append(o["when"])  # the behaviour that says to link it is one the block carries out
        _levels(mine, [lk for lk in links if lk.unit == t.tag])
        blocks += mine
        used = {f for b in mine for f in b.facts}
        not_generated = [{"fact": k, "kind": f.kind, "text": f.text, "shown": f.shown, "status": f.status,
                          "source": f.source, "cites": f.cites,
                          "why": ("the building's logic has it off: the sequence speaks of it but does not say it"
                                  if f.kind == "behaviour" and not f.value else
                                  "no block in the recipe for it: an integrator programs it")}
                         for k, f in facts.items() if k not in used]
        units.append({"tag": t.tag, "system": t.system, "sequence": t.label, "folder": folder, "status": t.status,
                      "src": (t.sequence.src if t.sequence is not None else {}),
                      "host_units": [u.tag for u in hus], "facts": {k: f.as_dict() for k, f in facts.items()},
                      "blocks": [b.path for b in mine], "open_inputs": open_, "outputs_not_linked": out_notes,
                      "not_generated": not_generated,
                      "signals": {k: [p.path for p in v] for k, v in matched.items()}})
    return Plan(parent, blocks, links, units, notes)


def _units_facet(unit: str | None) -> str | None:
    from .skeleton import unit_facets
    return unit_facets().get(unit or "", {}).get("facet")


def _levels(blocks: list[Block], links: list[Link]) -> None:
    """Wiresheet columns: a block one column right of its furthest source; setpoints in the first."""
    by = {b.path: b for b in blocks}
    for _ in range(len(blocks)):
        changed = False
        for lk in links:
            if lk.src in by and lk.dst in by and by[lk.dst].level <= by[lk.src].level:
                by[lk.dst].level = by[lk.src].level + 1
                changed = True
        if not changed:
            break
    for b in blocks:
        if b.recipe != "setpoint":
            b.level = max(b.level, 1)


# writing it ----------------------------------------------------------------------------------------------------------

def _cite_text(fact: dict) -> str:
    c = (fact.get("cites") or [{}])[0]
    where = " ".join(x for x in (c.get("sheet") or "", f"p{c['page']}" if c.get("page") else "",
                                 f"§{c['section']}" if c.get("section") else "") if x)
    src = c.get("source", fact.get("source", ""))
    return f"{fact['name']} ({fact['status']}, {src}{' ' + where if where else ''}): {c.get('text', '')}"


def apply(host: Host, p: Plan) -> tuple[bog.Comp, dict]:
    """The host's tree with the logic added: Logic/<unit>/<block>, links on their targets. Handles continue after the
    station's highest one."""
    root, meta = host.tree()
    parent = _at(root, p.parent)
    top = max((int(c.handle, 16) for _, c in root.walk() if c.handle and _hex(c.handle)), default=0)
    h = bog.Handles(top + 1)
    logic_folder = parent.child(LOGIC) or parent.add(bog.Comp(LOGIC, "baja:Folder", handle=h()))
    facts = {u["tag"]: u["facts"] for u in p.units}
    unit_of = {u["folder"]: u for u in p.units}
    comps: dict[str, bog.Comp] = {}
    rows = {}
    for b in p.blocks:
        folder_path = b.path.rsplit("/", 1)[0]
        if folder_path not in comps:
            u = unit_of[folder_path]
            fc = logic_folder.add(bog.Comp(bog.unescape(folder_path.rsplit("/", 1)[1]), "baja:Folder", handle=h()))
            for k, v in (("pm:unit", u["tag"]), ("pm:sequence", u["sequence"]), ("pm:method", "rule")):
                fc.add(bog.Comp(k, "baja:String", value=v, flags="m"))
            comps[folder_path] = fc
        c = comps[folder_path].add(bog.Comp(b.name, b.type, handle=h()))
        for k, v in b.props.items():
            if k == "facets":
                c.add(bog.Comp("facets", "baja:Facets", value=v))
            elif k in ("onDelay", "offDelay"):
                c.add(bog.Comp(k, "baja:RelTime", value=v))
            elif v in ("true", "false"):
                sb = c.add(bog.Comp(k, "baja:StatusBoolean"))
                sb.add(bog.Comp("value", value=v))
            elif _number(v):
                sn = c.add(bog.Comp(k, "baja:StatusNumeric"))
                sn.add(bog.Comp("value", value=v))
            else:
                c.add(bog.Comp(k, value=v))
        fs = [facts[b.unit][f] for f in b.facts]
        tags = {"pm:block": b.recipe, "pm:fact": ",".join(b.facts),
                "pm:source": ",".join(dict.fromkeys(f["source"] for f in fs)),
                "pm:cite": " | ".join(_cite_text(f) for f in fs)[:900], "pm:unit": b.unit, "pm:method": "rule"}
        if b.status != "confirmed":
            tags["pm:status"] = b.status
        for k, v in tags.items():
            c.add(bog.Comp(k, "baja:String", value=v, flags="m"))
        rows[b.path] = c
    # wiresheet positions, after the tags (Workbench writes wsAnnotation last)
    col_y: dict[tuple[str, int], int] = {}
    for b in p.blocks:
        key = (b.path.rsplit("/", 1)[0], b.level)
        y = col_y.get(key, 2)
        col_y[key] = y + (6 if b.recipe == "setpoint" else 10)
        rows[b.path].add(bog.Comp("wsAnnotation", "baja:WsAnnotation", value=f"{2 + 16 * b.level},{y},10"))
    handle_of = {path: c.handle for path, c in root.walk() if c.handle}
    for lk in p.links:
        tgt = rows.get(lk.dst) or _at(root, lk.dst)
        names = {k.name for k in tgt.children}
        n, i = "Link", 1
        while n in names:
            n, i = f"Link{i}", i + 1
        L = tgt.add(bog.Comp(n, "baja:Link"))
        L.add(bog.Comp("sourceOrd", value=f"h:{handle_of[lk.src]}"))
        L.add(bog.Comp("sourceSlotName", value=lk.src_slot))
        L.add(bog.Comp("targetSlotName", value=lk.dst_slot))
    return root, meta


def _hex(s: str) -> bool:
    try:
        int(s, 16)
        return True
    except ValueError:
        return False


def _number(v: str) -> bool:
    try:
        float(v)
        return True
    except ValueError:
        return False


def _at(root: bog.Comp, path: str) -> bog.Comp:
    from .model import find
    c = find(root, path) if path not in ("", "/") else root
    if c is None:
        raise KeyError(f"no component at {path}")
    return c


# reading it back -----------------------------------------------------------------------------------------------------

def _props(c: bog.Comp) -> dict[str, str]:
    out = {}
    for k in c.children:
        if k.tag != "p" or is_tag(k) or k.type in ("baja:Link", "baja:WsAnnotation"):
            continue
        v = k.child("value")
        out[k.name] = v.value if v is not None else k.value
    return out


def read_logic(root: bog.Comp) -> dict:
    """The logic a station holds: every block we generated (a component tagged pm:block) and every link that leaves
    or reaches one, by slot path. The same shape as Plan.expected()."""
    handles = {c.handle: path for path, c in root.walk() if c.handle}
    blocks = {}
    for path, c in root.walk():
        t = tags_of(c)
        if "pm:block" in t:
            blocks[path] = {"type": c.type, "block": t["pm:block"], "facts": t.get("pm:fact", ""),
                            "props": _props(c), "unit": t.get("pm:unit", "")}
    links = []
    for path, c in root.walk():
        for k in c.children:
            if k.type != "baja:Link":
                continue
            so = (k.child("sourceOrd").value if k.child("sourceOrd") else "") or ""
            src = handles.get(so[2:]) if so.startswith("h:") else None
            if src in blocks or path in blocks:
                links.append((src, _v(k, "sourceSlotName"), path, _v(k, "targetSlotName")))
    return {"blocks": blocks, "links": sorted(links, key=lambda x: tuple(str(y) for y in x))}


def _v(c: bog.Comp, name: str) -> str | None:
    k = c.child(name)
    return k.value if k is not None else None


def strip_logic(root: bog.Comp, parent: str, logic: dict | None = None) -> bog.Comp:
    """A copy of the tree without what step 3 adds (the Logic folder, the links to and from our blocks), to compare
    with the station it was built on. `logic`: read_logic(root), when already read."""
    blocks = set((logic or read_logic(root))["blocks"])
    handles = {c.handle: path for path, c in root.walk() if c.handle}
    parent = parent or ""

    def ours(k: bog.Comp, path: str) -> bool:
        if k.type != "baja:Link":
            return False
        so = _v(k, "sourceOrd") or ""
        return path in blocks or handles.get(so[2:]) in blocks

    def copy(c: bog.Comp, path: str) -> bog.Comp:
        out = bog.Comp(c.name, c.type, c.value, c.handle, c.flags, c.facets, c.tag, extra=dict(c.extra))
        for k in c.children:
            if (path == parent and k.name == LOGIC) or ours(k, path or "/"):
                continue
            out.children.append(copy(k, f"{path}/{bog.escape(k.name)}" if k.name is not None else path))
        return out

    return copy(root, "")


# checks --------------------------------------------------------------------------------------------------------------

def recipe_problems() -> list[str]:
    """logic.yaml against what it rests on: each system is a library system; each block type is in types.yaml and has
    the slots it is wired with; each fact, `when` and setpoint is a param or behaviour of that system; each reference
    names a signal, a param or a block of the same recipe with that output slot."""
    from ..systest import library
    from .checks import allowed
    rc = recipes()
    lib = library.systems()
    out = [f"blocks: {t} is not in types.yaml" for t in rc["blocks"] if not allowed(t)]
    for name, r in rc["systems"].items():
        if name not in lib:
            out.append(f"{name}: no such system in the scenario library")
            continue
        params, behs = set(lib[name]["params"]), set(lib[name]["behaviours"])
        sigs = set(lib[name]["signals"]) | set(r.get("signals") or {})
        by_id = {b["id"]: b for b in r["blocks"]}
        for s in r.get("setpoints", []):
            s = s if isinstance(s, dict) else {"param": s}
            if s["param"] not in params:
                out.append(f"{name}: setpoint {s['param']} is not a param")
            out += [f"{name}: setpoint {s['param']} writes to {o}, no such signal" for o in s.get("out", [])
                    if o.startswith("signal:") and o[7:] not in sigs]

        def ref_problem(ref: str) -> str | None:
            if ref.startswith("signal:"):
                return None if ref[7:] in sigs else f"no signal {ref[7:]}"
            if ref.startswith("param:"):
                return None if ref[6:] in params else f"no param {ref[6:]}"
            bid, _, slot = ref.partition(".")
            if bid not in by_id:
                return f"no block {bid}"
            st = slots_of(by_id[bid]["type"])
            return None if st and (slot or "out") in st["out"] else f"{bid} has no output {slot or 'out'}"

        for b in r["blocks"]:
            where = f"{name}.{b['id']}"
            st = slots_of(b["type"])
            if st is None:
                out.append(f"{where}: type {b['type']} has no slot list in logic.yaml")
                continue
            if not b.get("facts"):
                out.append(f"{where}: names no fact")
            out += [f"{where}: fact {f} is not a param or behaviour" for f in b.get("facts", [])
                    if f not in params | behs]
            for key in ("when",):
                if b.get(key) and b[key] not in behs:
                    out.append(f"{where}: {key} {b[key]} is not a behaviour")
            out += [f"{where}: in_when {v} is not a behaviour" for v in (b.get("in_when") or {}).values()
                    if v not in behs]
            for slot, ref in (b.get("in") or {}).items():
                if slot not in st["in"]:
                    out.append(f"{where}: {b['type']} has no input {slot}")
                if p := ref_problem(ref):
                    out.append(f"{where}.{slot}: {p}")
            if b.get("bypass") and b["bypass"] not in (b.get("in") or {}):
                out.append(f"{where}: bypass {b['bypass']} is not one of its inputs")
            for k, v in (b.get("set") or {}).items():
                if k not in st["in"] + st.get("props", []) and k != "facets":
                    out.append(f"{where}: {b['type']} has no slot {k} to set")
                if isinstance(v, dict) and v.get("param") not in params:
                    out.append(f"{where}: set {k} from {v.get('param')}, not a param")
            for o in b.get("out") or []:
                o = o if isinstance(o, dict) else {"to": o}
                if p := ref_problem(o["to"]):
                    out.append(f"{where} out: {p}")
                if o.get("when") and o["when"] not in behs:
                    out.append(f"{where} out: when {o['when']} is not a behaviour")
    return out


def check_logic(data: bytes, p: Plan, host: Host, cited: dict | None = None) -> dict:
    checks = []

    def add(cid: str, title: str, problems: list[str]) -> None:
        checks.append({"id": cid, "title": title, "ok": not problems, "problems": problems[:50],
                       "count": len(problems)})

    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            bad = z.testzip()
            names = z.namelist()
        root, meta = bog.read(data)
    except (zipfile.BadZipFile, bog.BogError) as e:
        add("parse", "The file unzips and the XML parses", [str(e)])
        return {"ok": False, "checks": checks}
    add("parse", "The file unzips and the XML parses",
        [f"corrupt member {bad}"] if bad else ([] if "file.xml" in names else ["no file.xml in the zip"]))
    got = read_logic(root)
    gen = _at(root, p.parent).child(LOGIC)
    problems = type_problems(gen, strict=True) if gen is not None else []
    problems += [f"{path}: link type {c.type} is not in types.yaml" for path, c in root.walk()
                 if c.type == "baja:Link" and type_problems(c, strict=True)]
    # the rest of the station is the host's own, compared slot by slot in "unchanged"
    add("types", "Every component type we add is one Niagara ships (types.yaml)", problems + structure_problems(root))
    add("links", "Every link leaves an existing output slot and lands on an existing input slot",
        link_problems(root))
    exp = p.expected()
    diff = []
    for path in sorted(set(exp["blocks"]) | set(got["blocks"])):
        e, g = exp["blocks"].get(path), got["blocks"].get(path)
        if e != g:
            diff.append(f"{path}: meant {e}, read {g}")
    el, gl = set(map(tuple, exp["links"])), set(map(tuple, got["links"]))
    diff += [f"link missing: {x}" for x in sorted(el - gl, key=str)] + \
        [f"unexpected link: {x}" for x in sorted(gl - el, key=str)]
    add("roundtrip", "Reading the file back gives the same logic", diff)
    base, _ = host.tree()
    add("unchanged", "The station is otherwise unchanged (logic only adds)",
        bog.same_tree(base, strip_logic(root, p.parent, got)))
    unc = []
    for path, b in got["blocks"].items():
        c = _at(root, path)
        t = tags_of(c)
        if not t.get("pm:fact") or not t.get("pm:cite"):
            unc.append(f"{path}: no pm:fact or pm:cite")
        for f in (t.get("pm:fact") or "").split(","):
            if cited is not None and not cited.get((b["unit"], f)):
                unc.append(f"{path}: fact {f} has no citation in the map")
    add("cited", "Every block names the facts it carries out, each with its citation", unc)
    return {"ok": all(c["ok"] for c in checks), "checks": checks, "blocks": len(got["blocks"]),
            "links": len(got["links"]), "bytes": len(data), "meta": meta}


def link_problems(root: bog.Comp) -> list[str]:
    """Every link: its source handle exists, it leaves from an output slot of the source's type and lands on an input
    slot of the target's type, and no input has two links."""
    comps = {c.handle: (path, c) for path, c in root.walk() if c.handle}
    out, seen = [], {}
    for path, c in root.walk():
        for k in c.children:
            if k.type != "baja:Link":
                continue
            so = _v(k, "sourceOrd") or ""
            src = comps.get(so[2:]) if so.startswith("h:") else None
            ss, ts = _v(k, "sourceSlotName"), _v(k, "targetSlotName")
            if src is None:
                out.append(f"{path}/{k.name}: source {so!r} is no component in the station")
                continue
            st, tt = slots_of(src[1].type or ""), slots_of(c.type or "")
            if st is None or ss not in st["out"]:
                out.append(f"{path}/{k.name}: {src[0]} ({src[1].type}) has no output slot {ss!r}")
            if tt is None or ts not in tt["in"]:
                out.append(f"{path}/{k.name}: {path} ({c.type}) has no input slot {ts!r}")
            if (path, ts) in seen:
                out.append(f"{path}: input {ts} has two links ({seen[(path, ts)]} and {src[0]})")
            seen[(path, ts)] = src[0]
    return out


# the whole step ------------------------------------------------------------------------------------------------------

MAP_COLUMNS = [("unit", "Unit"), ("block", "Block"), ("type", "Niagara type"), ("path", "Slot path"),
               ("fact", "Fact"), ("fact_text", "What it says"), ("value", "Value"), ("fact_status", "Read as"),
               ("source", "Source"), ("cite", "Citation"), ("file", "File"), ("sheet", "Sheet"), ("page", "Page"),
               ("section", "Section"), ("status", "Status")]


def build(host: Host, targets: list[Target], km=None) -> dict:
    p = plan(host, targets, km)
    root, meta = apply(host, p)
    data = bog.write(root, meta)
    facts = {u["tag"]: u["facts"] for u in p.units}
    cited = {(u, f): bool(fs[f]["cites"]) for u, fs in facts.items() for f in fs}
    report = check_logic(data, p, host, cited)
    rows = []
    for b in p.blocks:
        for f in b.facts:
            fd = facts[b.unit][f]
            for c in fd["cites"] or [{}]:
                rows.append({"unit": b.unit, "block": b.name, "type": b.type, "path": b.path, "fact": f,
                             "fact_text": fd["text"], "value": fd["shown"], "fact_status": fd["status"],
                             "source": c.get("source", fd["source"]), "cite": c.get("text", ""),
                             "file": c.get("file") or "", "sheet": c.get("sheet") or "", "page": c.get("page") or "",
                             "section": c.get("section") or "", "status": b.status})
    station_map = {
        "station": host.name, "built_from": host.source, "parent": p.parent, "notes": p.notes,
        "method": "rule (knowledge_model/niagara/logic.yaml); facts read as the system test reads them",
        "units": [u | {"blocks": [{"path": b.path, "ord": f"station:|slot:{b.path}", "name": b.name, "type": b.type,
                                   "facts": b.facts, "props": b.props, "status": b.status}
                                  for b in p.blocks if b.unit == u["tag"]]} for u in p.units],
        "links": [{"from": lk.src, "from_slot": lk.src_slot, "to": lk.dst, "to_slot": lk.dst_slot, "unit": lk.unit}
                  for lk in p.links]}
    n_open = sum(len(u["open_inputs"]) for u in p.units)
    defaults = sum(1 for b in p.blocks if all(facts[b.unit][f]["source"] in ("g36", "library") for f in b.facts))
    summary = {"units": len(p.units), "blocks": len(p.blocks), "links": len(p.links), "open_inputs": n_open,
               "setpoints": sum(b.recipe == "setpoint" for b in p.blocks), "on_defaults": defaults,
               "proposed": sum(b.status != "confirmed" for b in p.blocks),
               "not_generated": sum(len(u["not_generated"]) for u in p.units),
               "to_points": sum(1 for lk in p.links if not lk.dst.startswith(f"{p.parent}/{LOGIC}/")),
               "from_points": sum(1 for lk in p.links if not lk.src.startswith(f"{p.parent}/{LOGIC}/")),
               "checks_ok": report["ok"]}
    return {"bog": data, "plan": p, "map": station_map, "rows": rows, "checks": report, "summary": summary}


def map_json(out: dict) -> str:
    return json.dumps(out["map"], indent=1, default=str, ensure_ascii=False)
