"""Data for the plant view (docs/spec-plant-view.md): a water plant assembled from the knowledge graph, then its air
side.

    plant system node (e.g. Troop D's CHW-PLANT) ─ its drawn units (chillers, pumps, boilers, towers)
        + drawn units linked to them by `feeds` edges with no system of their own
    stages:    the order water runs through the plant's units, from the `feeds` edges (pumps → chillers)
    consumers: drawn units outside the plant that plant units feed (the AHU whose coil the chillers serve)
    air side:  each consumer AHU and the terminal units it feeds (VAVs), by floor

Every unit carries its own 3D payload (equipment_view.equipment_payload with pin_all), so its points sit where its
builder puts them; the plant's own points (supply and return temperature, flow, lead/lag) are placed on the shared
pipes by the `_plant_system` rules in anchors.yaml. The geometry (positions, pipe routes, headers, riser) is laid out
in the page from the stages and links given here; nothing is invented that the graph does not say.
"""
from __future__ import annotations

import json
from pathlib import Path

from .db.store import Store
from .equipment_view import (APP, DATA_SLOT, IMPORTMAP, MODULES, _natural, _point, equipment_payload, load_anchors,
                             node_template, pin_place)
from .fonts import with_fonts
from .knowledge_model import KnowledgeModel
from .tree import build_tree
from .value_model import describe

PLANT_TEMPLATES = {"chiller", "boiler", "pump", "cooling_tower", "heat_exchanger"}
CONSUMER_TEMPLATES = {"ahu", "fcu", "rtu"}
TERMINAL_TEMPLATES = {"vav", "rvav", "fcu"}
PLANT_MODULES = ("plant3d.js",)  # after the equipment modules (it uses their builders)
MEDIUM_WORDS = {"chilled_water": ("chilled", "chw", "cooling"), "hot_water": ("hot", "heating", "hw", "boiler"),
                "condenser_water": ("condenser", "tower")}


def _medium(node, units) -> str:
    text = " ".join([node.label, node.cls or "", str((node.attrs or {}).get("medium") or "")]).lower()
    for m, words in MEDIUM_WORDS.items():
        if any(w in text for w in words):
            return m
    if any(u["template"] == "chiller" for u in units):
        return "chilled_water"
    if any(u["template"] == "boiler" for u in units):
        return "hot_water"
    return "water"


def plant_systems(tree, km: KnowledgeModel, anchors: dict) -> list[dict]:
    """The plants in a project: equipment nodes with no 3D template of their own whose children include drawn plant
    units. Chilled water first, then by name."""
    tid = lambda n: getattr(node_template(n, km), "id", None)  # noqa: E731
    out = []
    for n in tree.by_id.values():
        if n.kind != "equipment" or tid(n) in anchors:
            continue
        kids = [c for c in n.children if tid(c) in PLANT_TEMPLATES]
        if kids:
            med = _medium(n, [{"template": tid(c)} for c in kids])
            out.append({"id": n.id, "label": n.label, "medium": med, "units": len(kids)})
    order = {"chilled_water": 0, "hot_water": 1, "condenser_water": 2}
    return sorted(out, key=lambda s: (order.get(s["medium"], 9), _natural(s["label"])))


def _stages(ids: list[str], links: list[tuple[str, str]]) -> dict[str, int]:
    """Longest path from a unit nothing in the plant feeds, along the feeds edges inside the plant (cycles cut)."""
    stage = {i: 0 for i in ids}
    for _ in range(len(ids)):
        changed = False
        for s, d in links:
            if s in stage and d in stage and stage[d] < stage[s] + 1 <= len(ids):
                stage[d] = stage[s] + 1
                changed = True
        if not changed:
            break
    return stage


def plant_payload(store: Store, project: str, km: KnowledgeModel, system: str | None = None,
                  anchors: dict | None = None, tree=None, max_terminals: int = 200) -> dict:
    anchors = load_anchors() if anchors is None else anchors
    tree = build_tree(store, project) if tree is None else tree
    systems = plant_systems(tree, km, anchors)
    if not systems:
        raise ValueError(f"{project} has no plant (no system node with drawn chillers, boilers or pumps)")
    sys_id = system or systems[0]["id"]
    if sys_id not in tree.by_id:
        raise KeyError(f"{sys_id} is not in {project}")
    sysnode = tree.by_id[sys_id]
    tid = lambda n: getattr(node_template(n, km), "id", None)  # noqa: E731
    feeds = [(s, d, p) for s, d, p in tree.feeds]

    members = [c.id for c in sysnode.children if tid(c) in PLANT_TEMPLATES]
    # drawn plant units linked to a member by feeds that sit in no other plant (a pump filed elsewhere)
    plant_ids = {x["id"] for x in systems}
    for s, d, _ in feeds:
        for a, b in ((s, d), (d, s)):
            if a in members and b not in members and tid(tree.by_id[b]) in PLANT_TEMPLATES \
                    and tree.parent.get(b) not in plant_ids:
                members.append(b)
    members = sorted(set(members), key=lambda i: _natural(tree.by_id[i].label))
    inner = [(s, d) for s, d, _ in feeds if s in members and d in members]
    stage = _stages(members, inner)
    consumers = sorted({d for s, d, _ in feeds if s in members and d not in members
                        and tid(tree.by_id[d]) in CONSUMER_TEMPLATES}, key=lambda i: _natural(tree.by_id[i].label))

    units = []
    for i in members + consumers:
        n = tree.by_id[i]
        pl = equipment_payload(store, project, i, km, anchors, tree, pin_all=True)
        t = pl["equipment"]["template"]
        role = ("consumer" if i in consumers else "pump" if t == "pump" else "rejection" if t == "cooling_tower"
                else "exchange" if t == "heat_exchanger" else "source")
        if i in consumers:
            pl["plant_mode"] = True  # the AHU draws its riser for the air side, not its own branch manifold
        units.append({"id": i, "label": n.label, "template": t, "role": role,
                      "stage": stage.get(i, max(stage.values(), default=0) + 1),
                      "make": (n.attrs or {}).get("make"), "model": (n.attrs or {}).get("model"),
                      "payload": pl})
    medium = _medium(sysnode, units)

    links = [{"src": s, "dst": d, "medium": (p.get("attrs") or {}).get("medium") or p.get("medium") or medium,
              "source": p.get("source_file") or p.get("source") or "", "method": p.get("method"),
              "status": p.get("status")}
             for s, d, p in feeds if s in members + consumers and d in members + consumers]

    spec = anchors.get("_plant_system", {})
    live = [p for p in sysnode.points if p.prov.get("status") != "rejected"]
    points = {}
    for p in live:
        d = _point(p)
        part, at, how = pin_place(spec, f"{d['label']} {d.get('description', '')}", km)
        d.update(role=None, part=part, at=at, pinned_by=how, sub_equipment=None)
        d["sim"] = describe(d["cls"], None, part, None, "plant")
        points[p.id] = d

    air = []
    for c in consumers:
        if tid(tree.by_id[c]) != "ahu":
            continue
        terms = [tree.by_id[d] for d, _ in tree.feeds_to(c) if tid(tree.by_id[d]) in TERMINAL_TEMPLATES]
        terms.sort(key=lambda n: (str((n.attrs or {}).get("floor") or ""), _natural(n.label)))
        air.append({"ahu": c, "count": len(terms), "terminals": [
            {"id": n.id, "label": n.label, "template": tid(n), "floor": (n.attrs or {}).get("floor"),
             "family": (n.attrs or {}).get("family"), "points": len([p for p in n.points if p.prov.get("status") != "rejected"]),
             "fan_powered": (n.attrs or {}).get("family") == "fvav" or "FVAV" in n.label.upper(),
             "space": (n.attrs or {}).get("room")}
            for n in terms[:max_terminals]]})

    return {
        "project": project,
        "systems": systems,
        "system": {"id": sysnode.id, "label": sysnode.label, "cls": sysnode.cls, "medium": medium, "prov": sysnode.prov},
        "units": units,
        "links": links,
        "points": points,
        "air": air,
        "value_source": "simulated",
    }


def pin_coverage(payload: dict) -> dict:
    """Points in the plant view and how many have a pin (a part to sit on): per unit and for the plant's own."""
    out = {"plant": (sum(1 for p in payload["points"].values() if p["part"]), len(payload["points"]))}
    for u in payload["units"]:
        pts = u["payload"]["points"].values()
        out[u["label"]] = (sum(1 for p in pts if p["part"]), len(pts))
    return out


def render_html(payload: dict, theme: str | None = None) -> str:
    """The plant page with the equipment modules, the plant module and the payload inlined (three.js from the CDN)."""
    modules = "\n".join([(APP / "viewer_controls.js").read_text()]
                        + [(APP / "equipment3d" / m).read_text() for m in MODULES]
                        + [(APP / "plant3d" / m).read_text() for m in PLANT_MODULES])
    html = ((APP / "plant3d.html").read_text().replace("/*__MODULES__*/", modules)
            .replace("<!--__IMPORTMAP__-->", IMPORTMAP))
    if theme in ("light", "dark"):
        html = html.replace('<html lang="en">', f'<html lang="en" data-theme="{theme}">', 1)
    data = json.dumps(payload, separators=(",", ":"), default=str).replace("</", "<\\/")
    return with_fonts(html).replace(DATA_SLOT, data)


def write_html(payload: dict, out: Path, theme: str | None = None) -> Path:
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render_html(payload, theme))
    return out
