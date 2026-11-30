"""What a revision touches beyond the graph: the point schedule rows, the I/O plan's controllers and modules, the order
list, the system-test scenarios, the graphics and 3D views, and the outputs.

Each area is computed twice, from the setup before and after the revision (staging.py's baseline and staged copies),
the same way both times, and compared. So a touched row is one whose content differs, never one that merely sits near
a change: "exactly the rows, tests and outputs it touches, with nothing missed and nothing extra".

    points     D3 point schedule rows (estimate mode: rules plus the models' saved answers; no new model call is made
               for a preview), keyed by row id; a row a person edited on the Point schedule page is flagged
    io_plan    D3 devices (controllers, expansion modules, gateways), keyed by name
    order      D3 order lines (item and role), with the quantity before and after
    tests      D6 scenario runs (system, unit, scenario): added or removed with a unit; changed when a fact the
               scenario reads (a setpoint, a timing, a behaviour, the points a signal is tied to) differs, or the
               unit's schedule data or capabilities change
    graphics   D7 views: the digital twin's floors, the plant view's water and air sides, the equipment pages, and
               the graphics output's files, from the graph items
    outputs    D12 outputs: D3's three and D8's Niagara outputs from the D3 areas, the system test and the Niagara
               logic from the tests area, the others from the
               graph facets their `depends` names (an item of that kind or relation)
"""
from __future__ import annotations

import json
import re

PLANT_WATER = {"chiller", "pump", "boiler", "hx", "tower", "specialty"}
PLANT_AIR = {"ahu", "vav", "fvav", "fcu", "ef", "rtu", "erv"}
ROW_FIELDS = ("unit", "name", "label", "brick_class", "io", "units", "controller", "terminal")
DEVICE_FIELDS = ("role", "model", "manufacturer", "units", "parent", "trunk", "used", "free", "spare")
TEXT_KEYS = {"title", "text", "about", "why", "note", "id", "kind"}
D3_OUTPUTS = {"point_schedule": "points", "io_plan": "io_plan", "controllers_to_order": "order"}
# Outputs built from D3's point schedule and I/O plan: stale when either changes (D8: the Niagara station and tag file,
# the wiresheet logic and graphics built on that station). The logic also goes stale when a scenario run changes, as
# its blocks rest on the same sequence facts the system test reads.
FROM_D3 = {"niagara_package": ("points", "io_plan"), "niagara_logic": ("points", "io_plan"),
           "niagara_graphics": ("points", "io_plan")}
FROM_TESTS = {"systest", "niagara_logic"}
AREAS = [("points", "Point schedule rows"), ("io_plan", "Controllers and modules (I/O plan)"),
         ("order", "Controllers and modules to order"), ("tests", "System-test scenarios"),
         ("graphics", "Graphics and 3D"), ("outputs", "Outputs")]


# ------------------------------------------------------------------------------------------------------- D3

def d3_state(it, project: str) -> dict | None:
    """The point schedule, I/O plan and order list the setup gives, offline (rules and saved model answers)."""
    from ..db.blobs import get_blobs
    from ..iolist import project as io
    from ..iolist.ai import fill
    from ..iolist.estimate import estimate
    from ..iolist.inputs import from_intake
    from ..iolist.kb import default_kb
    from ..iolist.plan import assign, pick_profile
    if not it.done("schedules"):
        return None
    from ..iolist.asbuilt import as_built
    kb = default_kb()
    inp = from_intake(it)
    doc = io.load(project) or {}
    site = io.site_of(project)  # the dev answer key's saved model answers, as io.key_site finds them
    ks = site if site in io.TEST_PACKAGES else it.example if it.example in io.TEST_PACKAGES else None
    cache = dict(io.saved_answers(ks)) if ks else {}
    raw = get_blobs().get(io._answers_key(project))
    cache |= json.loads(raw) if raw else {}
    if doc.get("mode") == "as_built":  # the schedule the project keeps is read from the submittal and the BMS
        est = as_built(inp)
    else:
        est = estimate(inp, kb=kb, ai=fill(project=project, cache=cache, router=io._Offline(), kb=kb))
    pid = doc.get("profile") or pick_profile(kb, inp.docs_text)
    plan = assign(est["rows"], est["units"], kb=kb, profile=pid, docs_text=inp.docs_text,
                  conventions=doc.get("conventions"))
    rows = {r["id"]: {k: r.get(k) for k in ROW_FIELDS} for r in est["rows"]
            if r.get("status") not in ("suggested", "rejected")}
    devices = {d["name"]: {k: d.get(k) for k in DEVICE_FIELDS} for d in plan["devices"]}
    order = {f"{o['item']}|{o.get('role') or ''}": {"qty": o["qty"], "item": o["item"], "role": o.get("role"),
                                                   "manufacturer": o.get("manufacturer"), "for": sorted(o.get("for") or [])}
             for o in plan["order"]}
    edited = {e.get("id") for e in doc.get("edits") or [] if e.get("id")} | \
        {i for e in doc.get("edits") or [] for i in e.get("ids") or []}
    return {"rows": rows, "devices": devices, "order": order, "edited": sorted(edited), "built": bool(doc)}


def _diff_map(before: dict, after: dict, label, fields_of=None) -> list[dict]:
    out = []
    for k in sorted(set(before) | set(after), key=str):
        b, a = before.get(k), after.get(k)
        if b == a:
            continue
        op = "added" if b is None else "removed" if a is None else "changed"
        flds = []
        if op == "changed":
            for f in (fields_of or sorted(set(b) | set(a))):
                x, y = b.get(f), a.get(f)
                if x == y:
                    continue
                if isinstance(x, list) and isinstance(y, list):  # a long list: only what left and what came
                    gone, new = [v for v in x if v not in y], [v for v in y if v not in x]
                    flds.append({"field": f, "before": _s(gone) if gone else "–", "after": _s(new) if new else "–"})
                else:
                    flds.append({"field": f, "before": _s(x), "after": _s(y)})
        out.append({"key": k, "op": op, "label": label(k, a or b), "before": b, "after": a, "fields": flds})
    return out


def _s(v) -> str:
    if v in (None, "", [], {}):
        return "–"
    if isinstance(v, dict):
        return ", ".join(f"{x} {k.upper()}" for k, x in v.items())
    if isinstance(v, (list, tuple)):
        return ", ".join(map(str, v))
    return str(v)


def d3_impact(before: dict | None, after: dict | None) -> dict:
    if before is None or after is None:
        return {"points": [], "io_plan": [], "order": [], "note": "No point schedule: the building has no schedules."}
    points = _diff_map(before["rows"], after["rows"], lambda k, r: f"{r['unit']} · {r['name']}", ROW_FIELDS)
    edited = set(before["edited"])
    for p in points:
        p["edited"] = p["key"] in edited
        p["unit"] = (p["after"] or p["before"])["unit"]
    devices = _diff_map(before["devices"], after["devices"], lambda k, d: f"{k} ({d['model']})", DEVICE_FIELDS)
    order = _diff_map(before["order"], after["order"], lambda k, o: o["item"] + (f" ({o['role']})" if o["role"] else ""),
                      ("qty", "for"))
    for o in order:
        o["qty_before"] = (o["before"] or {}).get("qty", 0)
        o["qty_after"] = (o["after"] or {}).get("qty", 0)
    note = "" if after.get("built") else "No point schedule built yet on the Point schedule page: these are the rows " \
                                          "it would get."
    return {"points": points, "io_plan": devices, "order": order, "note": note}


# ------------------------------------------------------------------------------------------------------- D6

def _refs(sc) -> set[str]:
    """The names a scenario reads: in its expressions, setup, events, `uses` and `requires`, and the {placeholders}
    of its texts (not the words of its texts)."""
    names: set[str] = set()

    def walk(x, key=None):
        if isinstance(x, dict):
            for k, v in x.items():
                if isinstance(k, str) and key in ("setup", "set"):
                    names.add(k)
                walk(v, k)
        elif isinstance(x, (list, tuple)):
            for v in x:
                walk(v, key)
        elif isinstance(x, str):
            if key in TEXT_KEYS:
                names.update(re.findall(r"\{([A-Za-z_][A-Za-z0-9_]*)", x))
            else:
                names.update(re.findall(r"[A-Za-z_][A-Za-z0-9_]*", x))
    walk(sc)
    return names


def systest_state(it) -> dict:
    """(system, unit) -> what the scenarios of that unit read: logic facts, signal points, capabilities, schedule data."""
    from ..systest import building, library
    from ..systest import logic as logic_mod
    lib = library.systems()
    site = building.from_intake(it, library_systems=lib)
    out = {}
    for sr in site.systems:
        sysdef = lib[sr.system]
        for u in sr.units:
            lg = logic_mod.build(sysdef, sr.sequence, u.attrs | {"tag": u.tag})
            facts = {k: {"value": f.value, "shown": f.shown, "status": f.status, "source": f.source,
                         "cites": [c.get("text") or c.get("quote") or json.dumps(c, sort_keys=True, default=str)
                                   for c in f.cites]}
                     for k, f in lg.facts.items()}
            out[f"{sr.system}|{u.tag}"] = {
                "system": sr.system, "system_label": sr.label, "unit": u.tag, "facts": facts,
                "points": {s: sorted(p["id"] for p in ps) for s, ps in (u.points or {}).items()},
                "caps": sorted(u.caps), "attrs": json.loads(json.dumps(
                    {k: v for k, v in (u.attrs or {}).items() if k not in ("schedule", "tag")}, default=str)),
                "scenarios": [{"id": sc["id"], "title": sc["title"], "requires": list(sc.get("requires") or [])}
                              for sc in sysdef["scenarios"]]}
    return out


def tests_impact(before: dict, after: dict) -> list[dict]:
    from ..systest import library
    lib = library.systems()
    refs = {sc["id"]: _refs(sc) for s in lib.values() for sc in s["scenarios"]}
    out = []

    def runs(u: dict, op: str, why: str) -> None:
        for sc in u["scenarios"]:
            if set(sc["requires"]) - set(u["caps"]):
                continue  # not for this unit: no run in the report changes
            out.append({"key": f"{u['system']}|{u['unit']}|{sc['id']}", "op": op, "system": u["system"],
                        "system_label": u["system_label"], "unit": u["unit"], "scenario": sc["id"],
                        "label": f"{u['unit']} · {sc['title']}", "why": [why]})

    for k in sorted(set(before) | set(after)):
        b, a = before.get(k), after.get(k)
        if b is None:
            runs(a, "added", f"{a['unit']} is new to the {a['system_label']} sequence")
            continue
        if a is None:
            runs(b, "removed", f"{b['unit']} is no longer in the {b['system_label']} sequence")
            continue
        if b == a:
            continue
        changed = {n for n in set(b["facts"]) | set(a["facts"]) if b["facts"].get(n) != a["facts"].get(n)}
        changed |= {n for n in set(b["points"]) | set(a["points"]) if b["points"].get(n) != a["points"].get(n)}
        whole = []
        if b["caps"] != a["caps"]:
            whole.append(f"its capabilities change ({', '.join(b['caps']) or '–'} → {', '.join(a['caps']) or '–'})")
        if b["attrs"] != a["attrs"]:
            keys = sorted(x for x in set(b["attrs"]) | set(a["attrs"]) if b["attrs"].get(x) != a["attrs"].get(x))
            whole.append("its schedule data changes (" + ", ".join(keys[:6]) + ")")

        def why_of(n: str) -> str:
            fb, fa = b["facts"].get(n), a["facts"].get(n)
            if fb and fa and fb["shown"] != fa["shown"]:
                return f"{n}: {fb['shown'] or fb['value']} → {fa['shown'] or fa['value']}"
            if fb and fa and fb["cites"] != fa["cites"]:
                return f"{n}: the sentence it cites changes"
            if n in b["points"] or n in a["points"]:
                return f"the points tied to {n} change"
            return f"{n} is read differently"
        for sc in a["scenarios"]:
            applies_b = not set(sc["requires"]) - set(b["caps"])
            applies_a = not set(sc["requires"]) - set(a["caps"])
            if not applies_a and not applies_b:
                continue
            hit = sorted(changed & refs.get(sc["id"], set()))
            why = whole + [why_of(n) for n in hit]
            if not why:
                continue
            op = "changed" if applies_a and applies_b else "added" if applies_a else "removed"
            out.append({"key": f"{a['system']}|{a['unit']}|{sc['id']}", "op": op, "system": a["system"],
                        "system_label": a["system_label"], "unit": a["unit"], "scenario": sc["id"],
                        "label": f"{a['unit']} · {sc['title']}", "why": why})
    return out


# ------------------------------------------------------------------------------------------------------- D7

def _floor_file(name: str) -> str:
    return "floor_" + re.sub(r"[^A-Za-z0-9]+", "-", name).strip("-").lower() + ".svg"


def graphics_impact(items: list[dict], floor_names: dict[str, str], families: dict[str, str],
                    unit_labels: dict[str, str] | None = None) -> list[dict]:
    """The views and graphics files the graph items change. `floor_names`: floor id -> its name; `families`: unit id
    -> its family (the setup's family: vav, ahu, chiller...). Items that only rename a node for one source (an alias)
    change no view."""
    unit_labels = unit_labels or {}
    views: dict[str, dict] = {}

    def touch(key: str, label: str, area: str, why: str, file: str | None = None) -> None:
        v = views.setdefault(key, {"key": key, "op": "changed", "label": label, "view": area, "why": [],
                                   "file": file})
        if why not in v["why"]:
            v["why"].append(why)

    def unit_views(uid: str, why: str, floor: str | None, points_only: bool = False) -> None:
        fam = families.get(uid, "")
        tag = unit_labels.get(uid) or uid.split(":", 1)[-1]
        touch(f"equipment|{uid}", f"Equipments · {tag}", "equipment", why)
        if fam in PLANT_WATER:
            touch("plant|water", "Plant view · water side", "plant", why, "water_side.svg")
            touch("plant|3d", "Plant view · 3D", "plant", why, "plant_view.html")
        if fam in PLANT_AIR:
            touch("plant|air", "Plant view · air side", "plant", why, "air_side.svg")
            touch("plant|3d", "Plant view · 3D", "plant", why, "plant_view.html")
        if floor and not points_only:
            name = floor_names.get(floor, floor)
            touch(f"floor|{floor}", f"Digital twin · {name}", "twin", why, _floor_file(name))

    owner = {}
    for i in items:
        for k in i["keys"]:
            p = k.split("|")
            if p[0] == "edge" and p[2] == "hasPoint":
                owner[p[3]] = p[1]
    for i in items:
        if i["area"] != "graph" or not i.get("row_change", True):
            continue
        why = f"{i['label']} {i['op']}"
        v = i["after"] or i["before"] or {}
        if i["element"] == "node" and i["kind"] == "equipment":
            uid = i["keys"][0].split("|")[1]
            floors = {x for x in ((i["before"] or {}).get("attrs", {}).get("floor"),
                                  (i["after"] or {}).get("attrs", {}).get("floor")) if x}
            for f in floors or [None]:
                unit_views(uid, why, f)
        elif i["element"] == "node" and i["kind"] == "point":
            pid = i["keys"][0].split("|")[1]
            if uid := owner.get(pid) or _owner_of(v):
                unit_views(uid, why, None, points_only=True)
        elif i["element"] == "node" and i["kind"] == "location":
            fid = i["keys"][0].split("|")[1]
            if fid.startswith("floor:"):
                name = floor_names.get(fid.split(":", 1)[1], v.get("label") or fid)
                touch(f"floor|{fid.split(':', 1)[1]}", f"Digital twin · {name}", "twin", why, _floor_file(name))
        elif i["element"] == "edge" and i["kind"] in ("feeds", "hasPart"):
            k = i["keys"][0].split("|")
            for uid in (k[1], k[3]):
                if uid.startswith("unit:"):
                    unit_views(uid, why, None, points_only=True)
    return sorted(views.values(), key=lambda v: (v["view"], v["label"]))


def _owner_of(v: dict) -> str | None:
    path = (v.get("attrs") or {}).get("path")
    return f"unit:{path}" if path else None


# ------------------------------------------------------------------------------------------------------- D12

def outputs_impact(items: list[dict], d3: dict, tests: list[dict], graphics: list[dict]) -> list[dict]:
    """Every registered output the revision changes, with why (the change list itself is left out)."""
    from ..outputs.registry import FACET_LABELS, outputs
    graph = [i for i in items if i["area"] == "graph" and i.get("row_change", True)]
    out = []
    for o in outputs():
        if o.id == "change_list":
            continue
        why: list[str] = []
        if o.id in D3_OUTPUTS:
            n = len(d3.get(D3_OUTPUTS[o.id]) or [])
            if n:
                why.append(f"{n} {dict(AREAS)[D3_OUTPUTS[o.id]].lower()} change")
        elif o.id in FROM_D3 or o.id in FROM_TESTS:
            for area in FROM_D3.get(o.id, ()):
                if n := len(d3.get(area) or []):
                    why.append(f"{n} {dict(AREAS)[area].lower()} change")
            if o.id in FROM_TESTS and tests:
                why.append(f"{len(tests)} scenario runs change")
        else:
            for d in o.depends:
                hits = []
                if d.startswith("nodes:"):
                    hits = [i for i in graph if i["element"] == "node" and i["kind"] == d.split(":", 1)[1]]
                elif d == "edges":
                    hits = [i for i in graph if i["element"] == "edge"]
                elif d.startswith("edges:"):
                    hits = [i for i in graph if i["element"] == "edge" and i["kind"] == d.split(":", 1)[1]]
                elif d == "intake":
                    hits = [i for i in items if i.get("row_change", True) or i["area"] != "graph"]
                if hits:
                    why.append(f"{FACET_LABELS.get(d, d)}: {len(hits)} changed")
        if why:
            files = sorted({g["file"] for g in graphics if g.get("file")}) if o.id == "graphics" else []
            out.append({"key": o.id, "op": "stale", "label": o.title, "package": o.package, "why": why,
                        "files": files})
    return out


# ------------------------------------------------------------------------------------------------------ all

def compute(items: list[dict], base, staged, project: str, stmts_before: dict, stmts_after: dict) -> dict:
    """Every area's impact list for a revision. `base`/`staged`: the setup before and after (Intake)."""
    d3 = d3_impact(d3_state(base, project), d3_state(staged, project))
    tests = tests_impact(systest_state(base), systest_state(staged))
    floor_names, families, unit_labels = {}, {}, {}
    for stmts in (stmts_before, stmts_after):
        for st in stmts.values():
            for n in st.get("nodes", []):
                if n.id.startswith("floor:"):
                    floor_names.setdefault(n.id.split(":", 1)[1], n.label)
                if n.kind == "equipment":
                    unit_labels.setdefault(n.id, n.label)
                    if (n.attrs or {}).get("family"):
                        families.setdefault(n.id, n.attrs["family"])
    graphics = graphics_impact(items, floor_names, families, unit_labels)
    outputs = outputs_impact(items, d3, tests, graphics)
    return {"points": d3["points"], "io_plan": d3["io_plan"], "order": d3["order"], "tests": tests,
            "graphics": graphics, "outputs": outputs, "notes": [n for n in (d3.get("note"),) if n]}


def counts(impact: dict) -> dict:
    return {a: len(impact.get(a) or []) for a, _ in AREAS}
