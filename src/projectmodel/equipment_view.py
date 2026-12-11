"""Data for the 3D equipment view (docs/spec-equipment-3d.md): which template slot each point fills, where that
slot sits on the 3D model (knowledge_model/templates/anchors.yaml), and which optional parts to draw.

    point class --(first template slot whose classes include it)--> slot role --(anchor map)--> part on the model

Sub-equipment without a template of its own (AHU-2's "SF VFD", "RF VFD") is drawn as part of its parent: its points
attach to the part the anchor map names for its class. Rejected points and rejected links are left out, as in the tree.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import yaml

from .db.store import Store
from .fonts import with_fonts
from .knowledge_model import KM_DIR, KnowledgeModel, Slot, Template
from .tree import TreeNode, build_tree
from .value_model import describe

ANCHORS = KM_DIR / "templates" / "anchors.yaml"
APP = Path(__file__).resolve().parent / "app"
THREE_VERSION = "0.180.0"  # three.js, pinned; the WebGPU build (three.webgpu.js) with its WebGL 2 fallback
CDN = f"https://cdn.jsdelivr.net/npm/three@{THREE_VERSION}"
IMPORTMAP = ('<script type="importmap">\n{ "imports": {\n'
             f'  "three": "{CDN}/build/three.webgpu.js",\n'
             f'  "three/webgpu": "{CDN}/build/three.webgpu.js",\n'
             f'  "three/tsl": "{CDN}/build/three.tsl.js",\n'
             f'  "three/addons/": "{CDN}/examples/jsm/"\n'
             '} }\n</script>')
MODULES = ("core.js", "commands.js", "shell.js", "parts.js", "sim.js", "ahu.js", "vav.js", "plant.js", "fcu.js", "chiller.js", "boiler.js", "pump.js",
           "fans.js", "rtu.js", "terminal.js", "waterside.js", "libparts.js", "coil.js", "lab.js", "humidifier.js", "drive.js", "specialties.js",
           "labels.js", "panels.js")  # inlined in this order into equipment3d.html


def load_anchors(path: Path = ANCHORS) -> dict:
    return yaml.safe_load(Path(path).read_text())


def anchor_problems(km: KnowledgeModel, anchors: dict) -> list[str]:
    """Every slot role of a drawn type has an anchor, every anchor names a real role and a declared part,
    and sub-equipment classes and parts exist."""
    problems = []
    for tid, spec in anchors.items():
        where = f"anchors.yaml: {tid}"
        problems += pin_rule_problems(where, spec)
        if tid.startswith("_"):  # not a template: the plant view's own section (_plant_system)
            continue
        if tid not in km.templates:
            problems.append(f"{where} is not a template")
            continue
        parts = set(spec.get("parts", []))
        roles = {s.role for s in km.templates[tid].slots}
        placed = spec.get("anchors", {})
        for role in sorted(roles - set(placed)):
            problems.append(f"{where}: slot {role} has no anchor")
        for role, a in placed.items():
            if role not in roles:
                problems.append(f"{where}: anchor {role} is not a slot of the template")
            if a.get("part") not in parts:
                problems.append(f"{where}: anchor {role} names part {a.get('part')!r}, which is not in parts")
            if "at" in a and not 0 <= a["at"] <= 1:
                problems.append(f"{where}: anchor {role} has at={a['at']}, must be 0-1")
        for cls, part in (spec.get("sub_equipment") or {}).items():
            if cls not in km.classes or km.classes[cls].kind != "equipment":
                problems.append(f"{where}: sub_equipment {cls} is not an equipment class in the model")
            if part not in parts:
                problems.append(f"{where}: sub_equipment {cls} -> {part!r} is not in parts")
    return problems


def pin_rule_problems(where: str, spec: dict) -> list[str]:
    """pin_rules and pin_fallback name declared parts; each rule has words and a valid `at`."""
    parts, out = set(spec.get("parts", [])), []
    fb = spec.get("pin_fallback")
    if fb is not None and fb not in parts:
        out.append(f"{where}: pin_fallback {fb!r} is not in parts")
    for i, r in enumerate(spec.get("pin_rules") or []):
        if not (r.get("all") or r.get("any")):
            out.append(f"{where}: pin rule {i + 1} has no words (all / any)")
        if r.get("part") not in parts:
            out.append(f"{where}: pin rule {i + 1} names part {r.get('part')!r}, which is not in parts")
        if "at" in r and not 0 <= r["at"] <= 1:
            out.append(f"{where}: pin rule {i + 1} has at={r['at']}, must be 0-1")
    return out


def pin_place(spec: dict, text: str, km: KnowledgeModel) -> tuple[str | None, float | None, str]:
    """Where a point that fits no slot sits on the model, for its pin (display only): the first pin rule whose words
    are in `text` (the point's name and description), else the fallback part. Returns (part, at, how)."""
    words = set(km.name_rules.words(text)) | {t.lower() for t in km.name_rules.tokenize(text)}
    for r in spec.get("pin_rules") or []:
        if set(r.get("all") or []) <= words and (not r.get("any") or words & set(r["any"])):
            return r["part"], r.get("at"), "pin rule"
    fb = spec.get("pin_fallback")
    return (fb, None, "fallback") if fb else (None, None, "")


def template_for(cls: str | None, label: str, attrs: dict | None, km: KnowledgeModel) -> Template | None:
    """The template an equipment is drawn and bound with, from the graph facts:

    1. its class: the template of the most specific class it is (an RVAV is a VAV: rvav wins over vav);
    2. else its name, when the class is generic (a mini-split typed HVAC_Equipment, named "MS01");
    3. else the template the mapper or the guided setup wrote on the node.
    """
    known = cls in km.classes if cls else False
    if known:
        fits = [t for t in km.templates.values() if t.brick_class in km.classes and km.is_a(cls, t.brick_class)]
        best = [t for t in fits if not any(u is not t and u.brick_class != t.brick_class
                                           and km.is_a(u.brick_class, t.brick_class) for u in fits)]
        if best:
            return sorted(best, key=lambda t: t.id)[0]
    named = [t for t in km.templates.values() if t.matches_name(label or "")
             and (not known or km.is_a(t.brick_class, cls))]
    if named:
        return sorted(named, key=lambda t: t.id)[0]
    return km.templates.get((attrs or {}).get("template") or "")


def node_template(node: TreeNode, km: KnowledgeModel) -> Template | None:
    return template_for(node.cls, node.label, node.attrs, km)


def slot_for(template: Template, cls: str | None, words: set[str], km: KnowledgeModel) -> Slot | None:
    """The first slot (template order) whose classes include `cls` (else one listing a parent of it). A slot with
    `words` is only taken when the name has one of them, and then wins over earlier slots without words
    ("RF Status" -> return_fan_status)."""
    if not cls or cls not in km.classes:
        return None
    fits = ([s for s in template.slots if cls in s.classes]
            or [s for s in template.slots if any(km.is_a(cls, c) for c in s.classes)])
    worded = [s for s in fits if s.words and words & set(s.words)]
    return worded[0] if worded else next((s for s in fits if not s.words), None)


def assign_slots(template: Template, points: list[dict], km: KnowledgeModel) -> tuple[dict[str, list[str]], list[str]]:
    """points: [{id, label, cls, context?}], `context` being extra name text such as a sub-equipment's label.
    Returns ({role: [point ids]}, [unplaced point ids]). A slot may hold several points (they stack)."""
    slots: dict[str, list[str]] = {}
    unplaced = []
    for p in points:
        words = set(km.name_rules.words(f"{p['label']} {p.get('context') or ''}"))
        s = slot_for(template, p["cls"], words, km)
        if s:
            slots.setdefault(s.role, []).append(p["id"])
        else:
            unplaced.append(p["id"])
    return slots, unplaced


MEDIUM_WORDS = {"condenser_water": {"condenser"}, "chilled_water": {"chilled", "cooling"},
                "hot_water": {"hot", "heating", "boiler"}}


def medium(*names: str, km: KnowledgeModel) -> str | None:
    """The water a pump moves, from the first of its names (own label, then its system's) that says it."""
    for name in names:
        words = set(km.name_rules.words(name or ""))
        found = [m for m, ws in MEDIUM_WORDS.items() if words & ws]
        if found:
            return found[0]
    return None


PUMP_CLASSES = {"Chilled_Water_Pump": "chilled_water", "Hot_Water_Pump": "hot_water",
                "Condenser_Water_Pump": "condenser_water"}
METER_KINDS = {"Electrical_Meter": "electric", "Gas_Meter": "gas", "Chilled_Water_Meter": "chilled_water",
               "Hot_Water_Meter": "hot_water"}


def variant(template: Template, slots: dict[str, list[str]], name: str, sub_parts: set[str],
            km: KnowledgeModel, parent_label: str = "", cls: str = "", attrs: dict | None = None,
            labels: tuple[str, ...] = ()) -> dict:
    """Optional parts to draw, from the slots found (and the name, for VAV box types and pump media; the class and
    the node's schedule attributes for meters, unit heaters and exhaust fans). True flags name a drawn option; a
    string value (a pump's medium) is shown as is."""
    has = lambda *roles: any(slots.get(r) for r in roles)  # noqa: E731
    attrs = attrs or {}
    tokens = set(km.name_rules.tokenize(name))
    words = set(km.name_rules.words(" ".join((name, *labels))))
    if template.id == "rvav":  # electric unless a hot water valve says otherwise; FVAV / FPB boxes have a fan
        hot = has("reheat_valve")
        return {"reheat": True, "electric": not hot, "hot_water": hot, "dual_duct": False,
                "fan_powered": has("fan_cmd", "fan_status") or bool(tokens & {"fvav", "fpb"})
                or attrs.get("family") == "fvav"}
    if template.id == "rtu":
        return {"economizer": has("economizer_damper", "mixed_temp"), "vfd": has("supply_fan_speed"),
                "heat": "electric" if "electric" in words else "gas"}
    if template.id == "exhaust_fan":  # a roof fan on the roof level, else inline in its duct
        roof = attrs.get("floor") in ("RF", "ROOF") or "roof" in words or not attrs.get("floor")
        return {"roof": roof, "inline": not roof, "vfd": has("speed", "frequency", "power"), "damper": has("damper")}
    if template.id == "unit_heater":
        hot = has("heating_valve") or "hot" in words
        return {"electric": not hot, "hot_water": hot}
    if template.id == "split_system":
        return {"ducted": "ducted" in words}
    if template.id == "cooling_tower":
        return {"vfd": has("fan_speed", "fan_freq")}
    if template.id == "heat_exchanger":
        return {"primary": "steam" if "steam" in words else "water"}
    if template.id == "meter":
        kind = next((k for c, k in METER_KINDS.items() if cls and cls in km.classes and km.is_a(cls, c)), None)
        return {"kind": kind or ("gas" if "gas" in words else "water" if "water" in words else "electric")}
    if template.id == "ahu":
        return {"heating_coil": has("heating_valve"), "mixing_box": has("economizer_damper"),
                "relief_outlet": has("relief_damper"),
                "return_fan": has("return_fan_cmd", "return_fan_speed", "return_fan_status") or "return_fan" in sub_parts}
    if template.id == "vav":
        tokens = set(km.name_rules.tokenize(name))
        return {"reheat": has("reheat_valve"), "fan_powered": has("fan_cmd") or "fpb" in tokens,
                "dual_duct": "dd" in tokens}
    if template.id == "fcu":  # 4-pipe: a coil per medium; 2-pipe: one coil, from the valve found (cooling if none)
        heat, cool = has("heating_valve"), has("cooling_valve")
        return {"four_pipe": heat and cool, "two_pipe": not (heat and cool),
                "cooling_coil": cool or not heat, "heating_coil": heat}
    if template.id == "chiller":
        water = (has("cw_entering_temp", "cw_leaving_temp", "cw_flow", "cond_iso_valve")
                 or "condenser" in km.name_rules.words(name))
        return {"water_cooled": water, "air_cooled": not water}
    if template.id == "pump":  # the class says the water when it can (Troop D's "CWP" is a chilled water pump)
        by_class = next((m for c, m in PUMP_CLASSES.items() if cls and cls in km.classes and km.is_a(cls, c)), None)
        return {"vfd": has("speed"), "medium": by_class or medium(name, parent_label, km=km) or "water"}
    return library_variant(template.id, name, words, has, attrs)


def library_variant(tid: str, name: str, words: set[str], has, attrs: dict) -> dict:
    """The equipment library families' drawn options, from the model code, the name's words and the schedule tags the
    unit is seen under (`attrs["units"]`, a library entry's seen_in): a project unit's own name is its tag."""
    text = " ".join((name, *(attrs.get("units") or [])))
    tags = {m.upper() for m in re.findall(r"\b([A-Za-z]{2,3})[-_ ]?\d", text)}
    if tid == "coil":  # Daikin 5B: a booster coil (small duct reheat); a cooling coil only when its name says so
        cool = bool(words & {"cooling", "chilled", "cold"})
        return {"medium": "chilled_water" if cool else "hot_water", "booster": bool(re.search(r"\b5B", name, re.I)),
                "freeze_stat": has("freeze_stat")}
    if tid == "lab_valve":  # Phoenix BSVA<n><dd>: n valve bodies (1 single, 2 dual) of dd inches; SAV supplies air
        m = re.search(r"\b[A-Z]{3,4}([12])(\d{2})", name.upper())
        service = "supply" if tags & {"SAV", "SV", "MAV"} or "supply" in words else \
            "exhaust" if tags & {"GEV", "SEV", "HEV", "EXV", "EV"} or "exhaust" in words else None
        return {"dual": bool(m and m.group(1) == "2"), "size": f"{int(m.group(2))} in" if m else "10 in",
                "service": service}
    if tid == "fume_hood":  # ITD's schedules: CH canopy hoods, SN snorkels (exhaust arms); else a bench fume hood
        kind = "snorkel" if tags & {"SN"} or words & {"snorkel", "arm"} or re.search(r"\bWXS", name, re.I) else \
            "canopy" if tags & {"CH"} or "canopy" in words else "bench"
        return {"kind": kind}
    if tid == "humidifier":  # Carel UG: gaSteam, gas-fired; else an electric (electrode or resistive) steam humidifier
        gas = bool(re.search(r"\bUG\d", name, re.I)) or "gas" in words
        return {"gas": gas, "electric": not gas}
    if tid == "hydronic_specialty":  # tanks: Taco CA, B&G D-nnV; air-and-dirt: Taco 49xxAD; else a tangential separator
        up = name.upper()
        if re.search(r"\bCA\d|\bD-?\d+V\b|TANK|EXPANSION", up):
            return {"kind": "expansion_tank"}
        return {"kind": "air_dirt_separator" if re.search(r"\b49\d\dAD|\bDIRT\b", up) else "air_separator"}
    if tid == "water_treatment":
        return {"kind": "shot_feeder" if re.search(r"\bSHOT|\bPOT\b", name.upper()) else "glycol_feed"}
    return {}


DECK_PARTS = ("damper", "flow_cross")
DECK_WORDS = {"hot": {"hot", "heating"}, "cold": {"cold", "cooling", "chilled"}}


def deck(name: str, km: KnowledgeModel) -> str | None:
    """The deck of a dual-duct point from its name ("Clg Dmpr Pos" -> cold), None when it doesn't say."""
    words = set(km.name_rules.words(name))
    found = [d for d, ws in DECK_WORDS.items() if words & ws]
    return found[0] if len(found) == 1 else None


def sub_equipment_part(node: TreeNode, spec: dict, km: KnowledgeModel) -> str | None:
    """The part an untemplated child equipment is drawn as: by its class, else by its name ("SF VFD" -> supply fan)."""
    table = spec.get("sub_equipment") or {}
    if node.cls in km.classes:
        for cls, part in table.items():
            if km.is_a(node.cls, cls):
                return part
    words = set(km.name_rules.words(node.label))
    for cls, part in table.items():
        if set(km.class_matching.class_words(cls)) <= words:
            return part
    return None


def _natural(label: str) -> list:
    """Sort key that orders "VAV 1-2-2" before "VAV 1-2-10"."""
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", label)]


def _point(p: TreeNode) -> dict:
    out = {"label": p.label, "cls": p.cls, "confidence": p.prov.get("confidence"), "status": p.prov.get("status"),
           "prov": p.prov, "via": p.via}
    if (p.attrs or {}).get("description"):
        out["description"] = p.attrs["description"]
    return out


def equipment_payload(store: Store, project: str, equip_id: str, km: KnowledgeModel,
                      anchors: dict | None = None, tree=None, pin_all: bool = False) -> dict:
    """`tree`: the project's tree when the caller already built it (one tree for a whole project's graphics).
    `pin_all`: give the points that fit no slot a place too (anchors.yaml pin_rules, else the type's fallback part),
    so every point has a pin; they stay in `unplaced` (no slot) and carry `pinned_by` ("pin rule" or "fallback")."""
    anchors = load_anchors() if anchors is None else anchors
    tree = build_tree(store, project) if tree is None else tree
    eq = tree.by_id.get(equip_id)
    if eq is None or eq.kind != "equipment":
        raise KeyError(f"{equip_id} is not an equipment of {project}")
    template = node_template(eq, km)
    if template is None or template.id not in anchors:
        raise ValueError(f"{eq.label} has no 3D model (template {template.id if template else None})")
    spec = anchors[template.id]
    fan_parts = set((spec.get("sub_equipment") or {}).values())

    live = lambda ps: [p for p in ps if p.prov.get("status") != "rejected"]  # noqa: E731
    points = {p.id: {**_point(p), "sub_equipment": None, "context": None} for p in live(eq.points)}
    sub_parts, sub_of = set(), {}
    for c in eq.children:
        if node_template(c, km):
            continue  # equipment in its own right (a VAV under its AHU folder), not a part of this one
        part = sub_equipment_part(c, spec, km)
        if part:
            sub_parts.add(part)
        for p in live(c.points):
            points[p.id] = {**_point(p), "sub_equipment": c.id, "context": c.label}
            sub_of[p.id] = part

    slots, unplaced = assign_slots(template, [{"id": i, **p} for i, p in points.items()], km)
    # Points of unmapped sub-equipment (e.g. exhaust fans) have no part on this model.
    for role in list(slots):
        for pid in [p for p in slots[role] if points[p]["sub_equipment"] and not sub_of[p]]:
            slots[role].remove(pid)
            unplaced.append(pid)
        if not slots[role]:
            del slots[role]

    for role, pids in slots.items():
        a = spec["anchors"][role]
        for pid in pids:
            part = a["part"]
            head, _, rest = part.partition(".")
            if sub_of.get(pid) and head in fan_parts:  # supply_fan.vfd on "RF VFD" -> return_fan.vfd
                part = sub_of[pid] + ("." + rest if rest else "")
            points[pid].update(role=role, part=part, at=a.get("at"))
    for pid in unplaced:
        points[pid].update(role=None, part=None, at=None)
        if pin_all:
            p = points[pid]
            part, at, how = pin_place(spec, f"{p['label']} {p.get('description', '')}", km)
            if part:
                p.update(part=part, at=at, pinned_by=how)
    parent = tree.by_id.get(tree.parent.get(eq.id, ""))
    var = variant(template, slots, eq.label, sub_parts, km, parent.label if parent else "", eq.cls, eq.attrs,
                  tuple(p["label"] for p in points.values()))
    if var.get("dual_duct"):  # each deck has its own damper and flow cross: "Htg Dmpr Cmnd" -> damper@hot
        for p in points.values():
            if p["part"] in DECK_PARTS:
                p["at"] = deck(p["label"], km)
    for p in points.values():
        del p["context"]
        p["sim"] = describe(p["cls"], p["role"], p["part"], p["at"] if p["part"] in DECK_PARTS else None,
                            template.id, p["label"])

    required = [s for s in template.slots if s.required]
    def _rel(nid):
        n = tree.by_id[nid]
        t = node_template(n, km)
        return {"id": n.id, "label": n.label, "cls": n.cls, "template": t.id if t else None}
    # Plant equipment often has no feeds links, only the plant folder it sits in: link it to that folder's other
    # drawn equipment. Not for equipment inside a drawn parent (a VAV under its AHU has the AHU as fed-by).
    tid = lambda n: getattr(node_template(n, km), "id", None)  # noqa: E731
    plant = parent is not None and tid(parent) not in anchors
    siblings = [c for c in parent.children if c.id != eq.id and tid(c) in anchors] if plant else []
    return {
        "project": project,
        "equipment": {"id": eq.id, "label": eq.label, "cls": eq.cls, "template": template.id,
                      "slot_fill": round(sum(1 for s in required if slots.get(s.role)) / len(required), 4)
                      if required else 1.0,
                      "prov": eq.prov},
        "variant": var,
        "slots": [{"role": s.role, "classes": list(s.classes), "required": s.required, "medium": s.medium or None,
                   "anchor": spec["anchors"][s.role], "points": slots.get(s.role, [])} for s in template.slots],
        "points": points,
        "unplaced": sorted(unplaced, key=lambda i: points[i]["label"]),
        "relations": {"fed_by": sorted((_rel(s) for s, _ in tree.fed_by(eq.id)), key=lambda r: _natural(r["label"])),
                      "feeds": sorted((_rel(d) for d, _ in tree.feeds_to(eq.id)), key=lambda r: _natural(r["label"])),
                      "part_of": _rel(parent.id) if plant else None,
                      "with": sorted((_rel(c.id) for c in siblings), key=lambda r: _natural(r["label"]))},
        "value_source": "simulated",
    }


DATA_SLOT = "/*__DATA__*/null"


def render_template(theme: str | None = None) -> str:
    """The 3D equipment page with the JS modules inlined and DATA_SLOT still open, for a host that fills in several
    payloads itself (the agent tour)."""
    modules = "\n".join([(APP / "viewer_controls.js").read_text()]
                        + [(APP / "equipment3d" / m).read_text() for m in MODULES])
    html = (APP / "equipment3d.html").read_text().replace("/*__MODULES__*/", modules).replace("<!--__IMPORTMAP__-->", IMPORTMAP)
    if theme in ("light", "dark"):
        html = html.replace('<html lang="en">', f'<html lang="en" data-theme="{theme}">', 1)
    return with_fonts(html)


def render_html(payload: dict, theme: str | None = None) -> str:
    """The 3D equipment page with the payload and the JS modules inlined, so it works in Streamlit's iframe and as a
    standalone file (three.js comes from the CDN). `theme` ("light" / "dark") pins the colours to the host app's
    theme; without it the page follows the system setting."""
    data = json.dumps(payload, separators=(",", ":")).replace("</", "<\\/")
    return render_template(theme).replace(DATA_SLOT, data)
