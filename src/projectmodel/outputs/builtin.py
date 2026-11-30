"""The outputs that exist on main, registered with the hub (registry.py).

    data_tables     points, equipment and links: CSV, Excel, PDF point list           (the Data tables page)
    equipment_list  each unit with its make, model and library entry: CSV, Excel, PDF  (D2)
    brick           Brick model (Turtle) with provenance, confirmed-only Turtle, SHACL report (W2)
    systest         full system test, simulated: PDF, JSON, CSV                       (D6)
    graphics        plant view (3D, HTML), water and air side, floor graphics (SVG)    (D7)
    model_cost      model cost and time for the building, per step, job and model     (D1)

Every one marks what is still proposed inside the file (registry.py) and counts it.
"""
from __future__ import annotations

import json
import re
import tempfile
from pathlib import Path

from ..tree import rel_source
from .context import BuildContext
from .registry import Built, Output, register
from .writers import csv_bytes

PROPOSED = "proposed"


def _attrs(row) -> dict:
    try:
        return json.loads(row["attrs"] or "{}")
    except (TypeError, ValueError):
        return {}


def _worst(*statuses) -> str:
    return PROPOSED if PROPOSED in statuses else "confirmed"


# ------------------------------------------------------------------------------------------- data tables

POINT_COLUMNS = [("id", "Id"), ("label", "Point"), ("equipment", "Equipment"), ("class", "Class"),
                 ("units", "Units"), ("source_units", "Source units"), ("description", "Description"),
                 ("confidence", "Confidence"), ("method", "Method"), ("status", "Status"),
                 ("confirmed_by", "Confirmed by"), ("source_file", "Source file"), ("source_ref", "Source ref"),
                 ("revision", "Revision")]
EQUIPMENT_COLUMNS = [("id", "Id"), ("label", "Equipment"), ("class", "Class"), ("template", "Template"),
                     ("parent", "Part of"), ("confidence", "Confidence"), ("method", "Method"), ("status", "Status"),
                     ("confirmed_by", "Confirmed by"), ("source_file", "Source file"), ("source_ref", "Source ref"),
                     ("revision", "Revision")]
LINK_COLUMNS = [("src", "From"), ("rel", "Relation"), ("dst", "To"), ("confidence", "Confidence"),
                ("method", "Method"), ("status", "Status"), ("confirmed_by", "Confirmed by"),
                ("source_ref", "Source ref")]


def _graph_rows(ctx: BuildContext):
    nodes = {n["id"]: n for n in ctx.store.nodes(ctx.project) if n["status"] != "rejected"}
    edges = [e for e in ctx.store.edges(ctx.project) if e["status"] != "rejected"]
    on = {}
    for e in edges:
        if e["rel"] == "hasPoint" and (e["dst"] not in on or e["method"] == "human"):
            on[e["dst"]] = e
    part = {e["src"]: e["dst"] for e in edges if e["rel"] == "isPartOf"}
    part |= {e["dst"]: e["src"] for e in edges if e["rel"] == "hasPart"}
    label = {i: n["label"] for i, n in nodes.items()}

    def base(n) -> dict:
        return {k: n[k] for k in ("id", "label", "class", "confidence", "method", "status", "confirmed_by",
                                  "source_ref", "revision")} | {"source_file": rel_source(n["source_file"])}

    points = []
    for n in nodes.values():
        if n["kind"] != "point":
            continue
        a, e = _attrs(n), on.get(n["id"])
        u = a.get("units")
        points.append(base(n) | {"equipment": label.get(e["src"], e["src"]) if e else "", "units": ctx.profile.unit(u),
                                 "source_units": u or "", "description": a.get("description") or "",
                                 # the row says proposed when its class or its equipment is still proposed
                                 "status": _worst(n["status"], e["status"] if e else "confirmed")})
    equipment = [base(n) | {"template": _attrs(n).get("template") or "", "parent": label.get(part.get(n["id"]), "")}
                 for n in nodes.values() if n["kind"] == "equipment"]
    links = [{k: e[k] for k in ("src", "rel", "dst", "confidence", "method", "status", "confirmed_by", "source_ref")}
             for e in edges if e["src"] in nodes and e["dst"] in nodes]
    key = lambda r: [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", str(r.get("label") or ""))]  # noqa: E731
    return sorted(points, key=lambda r: (str(r["equipment"]), key(r))), sorted(equipment, key=key), links, nodes, edges


def build_data_tables(ctx: BuildContext) -> Built:
    points, equipment, links, nodes, edges = _graph_rows(ctx)
    sheets = [ctx.sheet("points", "Points", POINT_COLUMNS, points),
              ctx.sheet("equipment", "Equipment", EQUIPMENT_COLUMNS, equipment),
              ctx.sheet("links", "Links", LINK_COLUMNS, links)]
    files = ctx.tables("data_tables", sheets, ("csv", "xlsx"))
    ctx.title = "Point list"
    files += ctx.tables("point_list", sheets[:1], ("pdf",))
    facts = [n for n in nodes.values() if n["kind"] in ("point", "equipment")] + \
        [e for e in edges if e["src"] in nodes and e["dst"] in nodes]
    return Built(files, unconfirmed=sum(f["status"] == PROPOSED for f in facts), total=len(facts))


def data_tables_readiness(ctx: BuildContext) -> tuple[int, int]:
    """The facts the tables hold, counted as the builder counts them: points, equipment and the links between
    nodes that are not rejected."""
    q = ctx.store.conn.execute
    n = dict(q("SELECT status, COUNT(*) FROM nodes WHERE project = ? AND kind IN ('point', 'equipment')"
               " AND status != 'rejected' GROUP BY status", (ctx.project,)).fetchall())
    e = dict(q("SELECT e.status, COUNT(*) FROM edges e JOIN nodes a ON a.project = e.project AND a.id = e.src"
               " JOIN nodes b ON b.project = e.project AND b.id = e.dst WHERE e.project = ? AND e.status != 'rejected'"
               " AND a.status != 'rejected' AND b.status != 'rejected' GROUP BY e.status", (ctx.project,)).fetchall())
    return n.get(PROPOSED, 0) + e.get(PROPOSED, 0), sum(n.values()) + sum(e.values())


register(Output(
    id="data_tables", title="Data tables", package="W", group="Graph", order=10,
    description="Points, equipment and links as tables: one CSV each, one Excel workbook, and a PDF point list.",
    formats=("csv", "xlsx", "pdf"), depends=("nodes:point", "nodes:equipment", "edges"), build=build_data_tables,
    readiness=data_tables_readiness))


# ------------------------------------------------------------------------------------- D2 equipment list

EQUIPMENT_LIST_COLUMNS = [("label", "Tag"), ("class", "Type"), ("manufacturer", "Manufacturer"), ("model", "Model"),
                          ("entry", "Library entry"), ("entry_status", "Library entry status"),
                          ("representative", "Representative"), ("make_model_status", "Make and model"),
                          ("make_model_source", "Make and model from"), ("make_model_confidence", "Confidence"),
                          ("status", "Status")]


def _equipment_rows(ctx: BuildContext, entries: dict) -> tuple[list[dict], int, int, bool]:
    """(rows, unconfirmed, facts, any make-and-model run): two facts per unit, the unit and its make and model."""
    from ..equipment_library import choices
    picks = {c["unit"]: c for c in choices.rows(ctx.store, ctx.project) if c["status"] != "rejected"}
    rows, facts, unconf = [], 0, 0
    for n in ctx.store.nodes(ctx.project, "equipment"):
        if n["status"] == "rejected":
            continue
        a = _attrs(n)
        c = picks.get(n["label"]) or picks.get(n["id"])
        if c:
            e = entries.get(c["entry"]) if c.get("entry") else None
            mm = {"manufacturer": c["manufacturer"] or "", "model": c["model"] or "", "entry": c["entry"] or "",
                  "entry_status": getattr(e, "status", "") if e else "",
                  "representative": ("yes" if not e or e.approved else "yes (unconfirmed)")
                  if c["representative"] else "no", "make_model_status": c["status"],
                  "make_model_source": ", ".join(x for x in (c["evidence"], rel_source(c["source_file"] or ""),
                                                             c["source_ref"]) if x),
                  "make_model_confidence": c["confidence"]}
        else:
            made, model = a.get("manufacturer") or "", a.get("model") or ""
            mm = {"manufacturer": made, "model": model, "entry": "", "entry_status": "",
                  "representative": "no" if made or model else "yes",
                  "make_model_status": n["status"] if made or model else PROPOSED,
                  "make_model_source": "equipment schedule (graph)" if made or model else "none: representative",
                  "make_model_confidence": n["confidence"] if made or model else None}
        status = _worst(n["status"], mm["make_model_status"])
        facts += 2
        unconf += (n["status"] == PROPOSED) + (mm["make_model_status"] == PROPOSED)
        rows.append({"label": n["label"], "class": n["class"] or "", **mm, "status": status})
    rows.sort(key=lambda r: [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", r["label"])])
    return rows, unconf, facts, bool(picks)


def equipment_list_readiness(ctx: BuildContext) -> tuple[int, int]:
    _, unconf, facts, _ = _equipment_rows(ctx, {})
    return unconf, facts


def build_equipment_list(ctx: BuildContext) -> Built:
    try:
        from ..equipment_library.catalog import load_library
        lib = load_library(validate=False)
        entries = getattr(lib, "entries", {}) or {}
    except Exception:  # noqa: BLE001 - the list still ships without the library's approval column
        entries = {}
    rows, unconf, facts, picks = _equipment_rows(ctx, entries)
    ctx.title = "Equipment list"
    files = ctx.tables("equipment_list", [ctx.sheet("equipment_list", "Equipment list", EQUIPMENT_LIST_COLUMNS,
                                                    rows)])
    return Built(files, unconfirmed=unconf, total=facts,
                 notes=[] if picks else ["No make-and-model run for this project yet: makes and models come from "
                                         "the equipment schedule in the graph, the rest is representative."])


register(Output(
    id="equipment_list", title="Equipment list with make and model", package="D2", group="Equipment", order=20,
    description="Each unit with its manufacturer, model and equipment library entry, or 'representative'.",
    formats=("csv", "xlsx", "pdf"), depends=("nodes:equipment", "table:library_choices"),
    build=build_equipment_list, readiness=equipment_list_readiness))


# ----------------------------------------------------------------------------------------------- Brick

def build_brick(ctx: BuildContext) -> Built:
    from ..export import export_project, validate
    full = export_project(ctx.store, ctx.project, ctx.km, include_proposed=True)
    confirmed = export_project(ctx.store, ctx.project, ctx.km, include_proposed=False)
    s = full.summary
    unconf = s["nodes_by_status"].get(PROPOSED, 0) + s["edges_by_status"].get(PROPOSED, 0)
    total = s["nodes"] + s["edges"]
    head = (f"# {ctx.project}: Brick model with provenance, built {ctx.profile.date(ctx.now)} from graph revision "
            f"{ctx.revision}.\n# {unconf} of {total} facts are still proposed: each carries pm:status \"proposed\" "
            f"(urn:projectmodel:prov#status). The .confirmed.ttl file holds only confirmed facts.\n")
    report = validate(full, ctx.km)
    report.update(project=ctx.project, scope="confirmed + proposed", unconfirmed=unconf, built=ctx.now.isoformat())
    files = [ctx.file("brick.ttl", head + full.turtle(), "Brick, every fact, proposed ones marked (Turtle)"),
             ctx.file("brick.confirmed.ttl",
                      f"# {ctx.project}: confirmed facts only ({confirmed.summary['nodes']} nodes, "
                      f"{confirmed.summary['edges']} edges), graph revision {ctx.revision}.\n" + confirmed.turtle(),
                      "Brick, confirmed facts only (Turtle)"),
             ctx.file("shacl_report.json", json.dumps(report, indent=1, default=str), "SHACL report (JSON)")]
    t = report.get("totals", {})
    return Built(files, unconfirmed=unconf, total=total,
                 notes=[f"SHACL: {t.get('building_failures', 0)} failing nodes on the building rules, "
                        f"{t.get('brick_violations', 0)} Brick violations."])


register(Output(
    id="brick", title="Brick model with SHACL report", package="W2", group="Graph", order=30,
    description="The knowledge graph in Brick (Turtle) with the provenance of every fact, a confirmed-only file, and "
                "the SHACL validation report.",
    formats=("ttl", "json"), depends=("nodes:point", "nodes:equipment", "nodes:location", "nodes:controller",
                                      "nodes:network", "edges"),
    build=build_brick, profile_aware=False))


# -------------------------------------------------------------------------------------- D6 system test

def _intake(ctx: BuildContext):
    from ..intake import state
    it = state.Intake(ctx.site, root=Path(state.INTAKE_DIR))
    return it if it.s else None


def systest_available(ctx: BuildContext) -> str | None:
    from .state import _intake_state
    p = _intake_state(ctx.site)
    if not p.is_file():
        return "Needs a building set up from its documents (the guided setup): there are no sequences to test."
    if '"sequence"' not in p.read_text(errors="ignore"):
        return "No sequences of operation read for this building yet."
    return None


def build_systest(ctx: BuildContext) -> Built:
    from .. import systest
    from ..systest.report import CSV_FIELDS, rows, to_json, to_pdf
    it = _intake(ctx)
    site = systest.site_of(it)
    if not site.systems:
        raise ValueError("no system with a sequence and units to test")
    result = systest.run(site, library_systems=systest.library.with_project(site.project))
    # the graph facts the test rests on: its units and the points its steps read, with their status in the graph
    status = {r["id"]: r["status"] for r in ctx.store.nodes(ctx.project)}
    used = {u.id for s in site.systems for u in s.units} | {m for s in site.systems for u in s.units
                                                             for m in u.members}
    used |= {p["id"] for r in result["runs"] for st in r["steps"] for g in st.get("points", []) for p in g["points"]}
    proposed = sorted(i for i in used if status.get(i) == PROPOSED)
    known = [i for i in used if i in status]
    result["unconfirmed"] = {"count": len(proposed), "of": len(known), "ids": proposed,
                             "note": "graph facts (units and points) this test rests on that are still proposed"}
    if proposed:
        result["source"] = (f"{result.get('source', '')}. {len(proposed)} of {len(known)} units and points it reads "
                            f"are still PROPOSED in review (listed in the JSON and CSV)")
    tmp = Path(tempfile.mkdtemp())
    ctx_cols = [(k, k.replace("_", " ").capitalize()) for k in CSV_FIELDS] + [("unconfirmed", "Unconfirmed points"),
                                                                              ("status", "Fact status")]
    prop = set(proposed)
    out_rows = []
    for r in rows(result):
        ids = [p["id"] for run in result["runs"] if run["unit"] == r["unit"] and run["scenario"] == r["scenario"]
               for st in run["steps"] if st["step"] == r["step"] for g in st.get("points", []) for p in g["points"]]
        bad = sorted({i for i in ids if i in prop})
        out_rows.append(r | {"unconfirmed": "; ".join(bad), "status": PROPOSED if bad else "confirmed"})
    files = [ctx.file("systest.json", to_json(result, tmp / "s.json").read_bytes(), "System test (JSON)"),
             ctx.file("systest.csv", csv_bytes(
                 ctx.sheet("systest", "System test", ctx_cols, out_rows), ctx.profile), "System test (CSV)"),
             ctx.file("systest.pdf", to_pdf(result, tmp / "s.pdf").read_bytes(), "System test report (PDF)")]
    s = result["summary"]
    return Built(files, unconfirmed=len(proposed), total=len(known), fact_ids=sorted(known),
                 notes=[f"Simulated: {s['pass']} pass, {s['fail']} fail of {s['scenarios']} runs."])


register(Output(
    id="systest", title="System test report (simulated)", package="D6", group="Commissioning", order=40,
    description="Every scenario step by step, expected (cited sequence) against observed (simulation), pass or fail.",
    formats=("pdf", "json", "csv"), depends=("intake", "nodes:point", "nodes:equipment", "edges"),
    build=build_systest, available=systest_available,
    readiness=lambda ctx: None))  # which facts it reads is known once it ran: the card counts those (fact_ids)


# ---------------------------------------------------------------------------------------- D7 graphics

def _svg_note(svg: str, text: str) -> str:
    """A visible line at the foot of a drawing (and a comment), saying what is still proposed."""
    m = re.search(r'viewBox="([-\d.]+) ([-\d.]+) ([\d.]+) ([\d.]+)"', svg)
    note = f"<!-- {text} -->"
    if m:
        x, y, w, h = map(float, m.groups())
        svg = svg.replace(m.group(0), f'viewBox="{x} {y} {w} {h + 22}"', 1)
        svg = re.sub(r'height="([\d.]+)(px)?"', lambda k: f'height="{float(k.group(1)) + 22:g}{k.group(2) or ""}"',
                     svg, count=1)
        note += (f'<text x="{x + 8}" y="{y + h + 15}" font-family="Helvetica, Arial, sans-serif" font-size="12" '
                 f'fill="#8A5A00">{text}</text>')
    return svg.replace("</svg>", note + "</svg>", 1) if "</svg>" in svg else svg + note


def graphics_readiness(ctx: BuildContext) -> tuple[int, int]:
    """What the drawings show as facts: the units (equipment not rejected) and the feeds links between them."""
    units = {n["id"]: n["status"] for n in ctx.store.nodes(ctx.project, "equipment") if n["status"] != "rejected"}
    feeds = [e["status"] for e in ctx.store.edges(ctx.project, "feeds") if e["status"] != "rejected"
             and e["src"] in units and e["dst"] in units]
    return sum(v == PROPOSED for v in units.values()) + feeds.count(PROPOSED), len(units) + len(feeds)


def build_graphics(ctx: BuildContext) -> Built:
    from ..graphics.floor import render_floor
    from ..graphics.system import render_air, render_water
    from ..plant_view import plant_payload, render_html
    from ..projects import site_of
    from ..twin_view import twin_payload
    twin = twin_payload(ctx.store, ctx.project, site_of(ctx.project).name)
    unconf, total = graphics_readiness(ctx)
    note = (f"{unconf} of {total} units and links in this drawing are still PROPOSED (not confirmed). Built "
            f"{ctx.profile.date(ctx.now)}, graph revision {ctx.revision}. Values are simulated." if unconf else
            f"Every unit and link confirmed. Built {ctx.profile.date(ctx.now)}, graph revision {ctx.revision}. "
            f"Values are simulated.")
    files, notes = [], []
    if twin["equip"]:
        files.append(ctx.file("water_side.svg", _svg_note(render_water(twin).svg("light", max_width=None), note),
                              "Water side (SVG)"))
        files.append(ctx.file("air_side.svg", _svg_note(render_air(twin).svg("light", max_width=None), note),
                              "Air side (SVG)"))
    if twin.get("source") == "graph":
        for lv in twin["levels"]:
            name = re.sub(r"[^A-Za-z0-9]+", "-", str(lv.get("name") or lv["id"])).strip("-").lower()
            files.append(ctx.file(f"floor_{name}.svg", _svg_note(render_floor(twin, lv["id"]).svg(
                "light", max_width=None), note), f"Floor: {lv.get('name') or lv['id']} (SVG)"))
    else:
        notes.append("No floors or rooms in this graph (a Haystack site): no floor graphics.")
    try:
        payload = plant_payload(ctx.store, ctx.project, ctx.km)
        html = render_html(payload)
        banner = (f'<div style="position:fixed;left:8px;bottom:8px;z-index:99;font:12px Helvetica,Arial,sans-serif;'
                  f'background:#FFF1C2;color:#5A3B00;padding:4px 8px;border-radius:4px">{note}</div>')
        html = html.replace("</body>", banner + "</body>", 1) if "</body>" in html else html + banner
        files.append(ctx.file("plant_view.html", html, "Plant view, 3D (HTML; needs a network for three.js)"))
    except (ValueError, KeyError) as e:
        notes.append(f"No plant view: {e}")
    if not files:
        raise ValueError("this project has no equipment to draw")
    return Built(files, unconfirmed=unconf, total=total, notes=notes)


register(Output(
    id="graphics", title="Graphics and 3D plant view", package="D7", group="Graphics", order=50,
    description="The plant in 3D (one HTML page), the water and air side, and a plan per floor, made from the graph.",
    formats=("html", "svg"), depends=("nodes:equipment", "nodes:point", "nodes:location", "edges"),
    build=build_graphics, readiness=graphics_readiness))


# ------------------------------------------------------------------------------------------- D1 cost

COST_COLUMNS = [("section", "Split"), ("label", "Item"), ("calls", "Calls"), ("failed", "Failed"),
                ("cost", "Cost"), ("seconds", "Seconds"), ("input_tokens", "Input tokens"),
                ("output_tokens", "Output tokens")]


def build_cost(ctx: BuildContext) -> Built:
    from ..costs import building_cost
    c = building_cost(ctx.store, ctx.project)
    cur = ctx.profile.currency

    def line(section, x) -> dict:
        return {"section": section, "label": x.label, "calls": x.calls, "failed": x.failed,
                "cost": ctx.profile.money(x.cost_usd), "seconds": round(x.seconds, 1),
                "input_tokens": x.input_tokens, "output_tokens": x.output_tokens}

    rows = [{"section": "Total", "label": c.building, "calls": c.calls, "failed": c.failed,
             "cost": ctx.profile.money(c.cost_usd), "seconds": round(c.seconds, 1), "input_tokens": c.input_tokens,
             "output_tokens": c.output_tokens}]
    rows += [line("Step", x) for x in c.by_step] + [line("Job", x) for x in c.by_job] + \
        [line("Model", x) for x in c.by_model]
    if c.per_1000_points is not None:
        rows.append({"section": "Per 1,000 points", "label": f"{c.points} points",
                     "cost": ctx.profile.money(c.per_1000_points)})
    about = [("Currency", cur + (f" at {ctx.profile.usd_rate} per USD ({ctx.profile.rate_note or 'the profile rate'})"
                                 if cur != "USD" else "")),
             ("Source", "the llm_calls log: every model call, never estimated")]
    ctx.title = "Model cost"
    sheet = ctx.sheet("cost", "Model cost", COST_COLUMNS, rows)
    # the currency is always in the cost column's header, whatever the profile calls the column
    sheet.columns = [(k, f"{label} ({cur})" if k == "cost" and cur not in label else label) for k, label in
                     sheet.columns]
    files = ctx.tables("model_cost", [sheet], ("csv", "xlsx"), about)
    return Built(files, unconfirmed=0, total=0,
                 notes=[f"{c.calls} calls, {cur} {ctx.profile.money(c.cost_usd):.2f}. Read from the call log: "
                        f"nothing to confirm."])


register(Output(
    id="model_cost", title="Model cost for this building", package="D1", group="Project", order=60,
    description="What the model calls cost and took, in total, per setup step, per job and per model, and per 1,000 "
                "points.",
    formats=("csv", "xlsx"), depends=("llm_calls",), build=build_cost))

