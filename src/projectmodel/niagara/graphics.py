"""Step 4: graphics per unit for the station, bound to its point ords. A generated output: copied into a station's
file space by a person, never written into a running station by the app.

Each unit is drawn with the graphics creation of W9: its template (equipment_view.template_for), its points put on
the template's slots (assign_slots) and so on the parts the anchor map names (knowledge_model/templates/anchors.yaml),
the rest by the anchor map's pin rules. Parts become columns, left to right in the template's order, with each point
as a card under its part: what it is, and its live value. One drawing (graphics/drawing.py), two files:

    px/<unit>.px     Niagara Px (XML): Label and Rect widgets, a BoundLabel per point bound to the point's ord. Opens
                     in Workbench, and in a browser through the station's HTML5 Hx profile
    html/<unit>.html a plain HTML5 page with the same drawing (SVG). Opened from the station's file space it binds
                     every value through BajaScript; opened anywhere else it says "not connected" and shows the ords

Every ord a graphic uses is a point slot in the station the graphics were built for (check_graphics). Built from
`host.Host`, so a point the station does not hold cannot be drawn.

    g = build(host, km)        # {"units": [...], "files": {path: bytes}, "rows": [...], "checks": {...}}
"""
from __future__ import annotations

import html
import io
import json
import re
import zipfile
from xml.etree import ElementTree as ET

from ..graphics.drawing import PALETTES, Drawing, text_width
from ..graphics.qa import check_drawing
from . import bog
from .checks import known_types
from .host import Host, HostPoint, HostUnit
from .model import find, is_point

COL_W, GAP, MARGIN, HEAD, PART_H, CARD_H, CARD_GAP = 190, 14, 20, 64, 34, 42, 6
SKIP_PARTS = {"casing", "building_ref"}
PX_MEDIA = "workbench:WbPxMedia"
FONT = "Arial"


def _human(part: str) -> str:
    return part.replace("_", " ").replace(".", " ").capitalize()


def _units_text(p: HostPoint) -> str:
    return p.units or ""


def placement(u: HostUnit, km, anchors: dict) -> tuple[list[tuple[str, list[HostPoint]]], str | None]:
    """Columns of the unit's graphic: [(part, points)], in the template's part order, then "Other points"; and the
    template's id (None: no template, one grid of points)."""
    from ..equipment_view import assign_slots, pin_place, template_for
    t = template_for(u.cls, u.tag, None, km)
    spec = anchors.get(t.id) if t else None
    if t is None or spec is None:
        return [("Points", list(u.points))], None
    slots, unplaced = assign_slots(t, [{"id": p.path, "label": f"{p.name} {p.label}", "cls": p.cls}
                                       for p in u.points], km)
    part_of: dict[str, str] = {}
    for role, ids in slots.items():
        a = (spec.get("anchors") or {}).get(role) or {}
        for i in ids:
            part_of[i] = (a.get("part") or "controller").split(".")[0]
    by = {p.path: p for p in u.points}
    for i in unplaced:
        part, _, _ = pin_place(spec, f"{by[i].name} {by[i].label}", km)
        part_of[i] = (part or "other").split(".")[0]
    order = [p for p in spec.get("parts", []) if "." not in p and p not in SKIP_PARTS]
    cols: dict[str, list[HostPoint]] = {}
    for p in u.points:
        part = part_of.get(p.path, "other")
        cols.setdefault(part if part in order else "other", []).append(p)
    out = [(part, cols[part]) for part in order if part in cols]
    if "other" in cols:
        out.append(("other", cols["other"]))
    return out, t.id


def drawing(u: HostUnit, km, anchors: dict, station: str = "") -> tuple[Drawing, dict]:
    """The unit's graphic as a W9 drawing: parts in a row (kind "part"), a card per point under its part (kind "card",
    ref = the point's ord) with its label and its value (kind "value", ref = the ord)."""
    cols, tid = placement(u, km, anchors)
    grid = tid is None
    if grid:  # no template: three columns of points
        pts = cols[0][1]
        per = max(1, -(-len(pts) // 3))
        cols = [(f"Points {i + 1}" if len(pts) > per else "Points", pts[i * per:(i + 1) * per])
                for i in range(min(3, max(1, -(-len(pts) // per))))]
    n = max(1, len(cols))
    rows = max((len(ps) for _, ps in cols), default=0)
    w = max(640, MARGIN * 2 + n * COL_W + (n - 1) * GAP)
    h = HEAD + PART_H + 18 + rows * (CARD_H + CARD_GAP) + 40
    title = f"{u.tag}"
    d = Drawing(w, h, f"{title} ({u.cls or 'equipment'})")
    d.text(MARGIN, 28, title, size=18, weight=700, kind="title")
    sub = f"{u.cls or 'Equipment'}" + (f" · template {tid}" if tid else " · no template: points in a grid") + \
        (f" · station {station}" if station else "")
    d.text(MARGIN + text_width(title, 18) + 12, 28, sub, size=11, fill="muted", kind="title")
    d.text(MARGIN, 48, "Values live from the station when opened from it; generated from the knowledge graph.",
           size=10, fill="muted", kind="title")
    y0 = HEAD
    flow = [i for i, (part, _) in enumerate(cols) if part not in ("controller", "control_panel", "other")]
    if not grid and len(flow) > 1:  # the air or water path through the unit's parts (not its controller)
        d.line(MARGIN + flow[0] * (COL_W + GAP) + COL_W / 2, y0 + PART_H / 2,
               MARGIN + flow[-1] * (COL_W + GAP) + COL_W / 2, y0 + PART_H / 2, stroke="supply", width=4, kind="flow")
    where = {}
    for i, (part, ps) in enumerate(cols):
        x = MARGIN + i * (COL_W + GAP)
        if not grid:
            d.rect(x, y0, COL_W, PART_H, rx=6, fill="part", stroke="line", width=1.2, kind="part", ref=part)
            d.text(x + COL_W / 2, y0 + PART_H / 2 + 4, _human(part) if part != "other" else "Other points", size=12,
                   weight=600, anchor="middle", kind="label")
        y = y0 + (PART_H + 18 if not grid else 0)
        for p in ps:
            d.rect(x, y, COL_W, CARD_H, rx=4, fill="card", stroke="card_line", width=1, kind="card", ref=p.ord,
                   title=f"{p.label} ({p.cls or 'no class'})")
            label = p.label if text_width(p.label, 10) < COL_W - 12 else p.label[: int((COL_W - 12) / 5.6) - 1] + "…"
            d.text(x + 6, y + 14, label, size=10, fill="muted", kind="point_label", ref=p.ord)
            d.text(x + 6, y + 33, "--", size=13, weight=700, kind="value", ref=p.ord)
            d.text(x + COL_W - 6, y + 33, p.name, size=9, fill="muted", anchor="end", kind="point_name", ref=p.ord)
            where[p.path] = {"part": part, "x": x, "y": y}
            y += CARD_H + CARD_GAP
    return d, {"template": tid, "columns": [(part, [p.path for p in ps]) for part, ps in cols], "where": where}


# Px -------------------------------------------------------------------------------------------------------------------

def _color(c: str | None) -> str:
    P = PALETTES["light"]
    v = P.get(c, c) if c else None
    return f"#ff{v.lstrip('#')}" if v and v.startswith("#") and len(v) == 7 else "#00000000"


def to_px(d: Drawing) -> str:
    """The drawing as a Niagara Px file: a CanvasPane the drawing's size, a Rect per box, a Label per text, a
    BoundLabel per value bound to its point's ord."""
    root = ET.Element("px", {"version": "1.0", "media": PX_MEDIA})
    imp = ET.SubElement(root, "import")
    for m in known_types()["px_modules"]:
        ET.SubElement(imp, "module", {"name": m})
    content = ET.SubElement(root, "content")
    sp = ET.SubElement(content, "ScrollPane")
    cp = ET.SubElement(sp, "CanvasPane", {"name": "content", "viewSize": f"{d.width:.1f},{d.height:.1f}",
                                          "background": _color("bg")})
    for s in d.shapes:
        g = s.geo
        if s.type == "rect":
            ET.SubElement(cp, "Rect", {"layout": f"{g['x']:.1f},{g['y']:.1f},{g['w']:.1f},{g['h']:.1f}",
                                       "fill": _color(s.style.get("fill")),
                                       "stroke": _color(s.style.get("stroke", "line"))})
        elif s.type == "text":
            size = float(s.style.get("size", 11))
            x0, y0, x1, y1 = s.bbox()
            layout = f"{x0:.1f},{g['y'] - size:.1f},{max(x1 - x0, 8) + 4:.1f},{size * 1.4:.1f}"
            font = f"{'bold ' if s.style.get('weight', 400) >= 600 else ''}{size:.1f}pt {FONT}"
            halign = {"middle": "center", "end": "right"}.get(s.style.get("anchor", "start"), "left")
            fg = _color(s.style.get("fill", "ink"))
            if s.kind == "value":
                bl = ET.SubElement(cp, "BoundLabel", {"layout": f"{x0:.1f},{g['y'] - size:.1f},{COL_W - 60:.1f},"
                                                                f"{size * 1.4:.1f}", "font": font, "foreground": fg,
                                                      "halign": "left"})
                b = ET.SubElement(bl, "BoundLabelBinding", {"ord": s.ref, "statusEffect": "color"})
                ET.SubElement(b, "ObjectToString", {"name": "text", "format": "%out.value%"})
            else:
                ET.SubElement(cp, "Label", {"layout": layout, "text": g["text"], "font": font, "foreground": fg,
                                            "halign": halign})
    ET.indent(root, " ")
    return '<?xml version="1.0" encoding="UTF-8"?>\n<!-- Niagara Presentation XML -->\n' + \
        ET.tostring(root, encoding="unicode") + "\n"


# HTML5 ----------------------------------------------------------------------------------------------------------------

BAJA = """
(function () {
  var values = document.querySelectorAll('[data-kind="value"]');
  var state = document.getElementById('live');
  function offline(why) {
    state.textContent = 'Not connected to a station (' + why + '): open this page from the station to see live values.';
    state.className = 'live off';
  }
  function bind() {
    require(['baja!'], function (baja) {
      state.textContent = 'Live from the station'; state.className = 'live on';
      values.forEach(function (el) {
        var ord = el.getAttribute('data-ref');
        var sub = new baja.Subscriber();
        var show = function (c) { el.textContent = c.getDisplay ? c.getDisplay('out') : String(c.get('out')); };
        sub.attach('changed', function (prop) { if (prop.getName() === 'out') { show(this); } });
        baja.Ord.make(ord).get({ subscriber: sub }).then(show, function () { el.textContent = '?'; });
      });
    }, function () { offline('BajaScript did not load'); });
  }
  function load(src, next) {
    var s = document.createElement('script'); s.src = src; s.onload = next;
    s.onerror = function () { offline('no BajaScript at ' + src); }; document.head.appendChild(s);
  }
  if (location.protocol === 'file:') { offline('opened as a file'); return; }
  load('/requirejs/config.js', function () { load('/module/js/rc/require.min.js', bind); });
})();
"""


def to_html(d: Drawing, u: HostUnit, station: str, binding: list[dict], theme: str = "light") -> str:
    """The unit's HTML5 page. `theme` dark is for the app's own preview only; the file for the station is light."""
    from ..graphics.drawing import PALETTES
    theme = theme if theme in PALETTES else "light"
    pal = PALETTES[theme]
    rows = "".join(f"<tr><td>{html.escape(b['label'])}</td><td>{html.escape(b['class'] or '')}</td>"
                   f"<td>{html.escape(b['part'])}</td><td><code>{html.escape(b['ord'])}</code></td></tr>"
                   for b in binding)
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(u.tag)} graphic</title>
<style>
:root {{ --ink: {pal["ink"]}; --muted: {pal["muted"]}; --line: {pal["card_line"]}; --bg: {pal["bg"]};
  --warn: {pal["warn"]}; --ok: {pal["ok"]}; }}
body {{ margin: 0; padding: 16px; font: 14px Arial, Helvetica, sans-serif; color: var(--ink); background: var(--bg); }}
.live {{ display: inline-block; padding: 4px 8px; border-radius: 4px; font-size: 12px; }}
.live.off {{ border: 1px solid var(--warn); color: var(--warn); }}
.live.on {{ border: 1px solid var(--ok); color: var(--ok); }}
svg {{ max-width: 100%; height: auto; display: block; margin: 12px 0; }}
table {{ border-collapse: collapse; font-size: 12px; }} td, th {{ border-bottom: 1px solid var(--line); padding: 4px 8px;
text-align: left; }} code {{ font-size: 11px; overflow-wrap: anywhere; }} details {{ margin-top: 12px; }}
</style></head>
<body data-station="{html.escape(station)}" data-unit="{html.escape(u.tag)}">
<span id="live" class="live off">Connecting…</span>
{d.svg(theme, max_width=None)}
<details><summary>Bindings ({len(binding)} points, every ord a point of station {html.escape(station)})</summary>
<table><thead><tr><th>Point</th><th>Class</th><th>Part</th><th>Ord</th></tr></thead><tbody>{rows}</tbody></table>
</details>
<script>{BAJA}</script>
</body></html>
"""


# checks ---------------------------------------------------------------------------------------------------------------

PX_STRUCTURE = {"px", "import", "module", "content"}


def px_ords(px: str) -> list[str]:
    root = ET.fromstring(px.encode("utf-8"))
    return [e.get("ord") for e in root.iter() if e.get("ord") is not None]


def html_ords(page: str) -> list[str]:
    return [html.unescape(m) for m in re.findall(r'data-kind="value" data-ref="([^"]+)"', page)]


def _ord_problem(root: bog.Comp, ord_: str) -> str | None:
    if not ord_.startswith("station:|slot:"):
        return f"{ord_}: not a station slot ord"
    c = find(root, ord_.split("|slot:", 1)[1])
    if c is None:
        return f"{ord_}: no such slot in the station"
    if not is_point(c):
        return f"{ord_}: {c.type} is not a point"
    return None


def check_graphics(files: dict[str, bytes], station: bytes, host: Host, graphic_of: dict[str, str]) -> dict:
    """Every Px parses and uses only known widgets; every ord in a Px or HTML page is a point of the station; every
    point of a unit is on its graphic. `graphic_of`: equipment folder path -> its graphic's file stem."""
    root, _ = bog.read(station)
    widgets = set(known_types()["px_widgets"]) | PX_STRUCTURE
    parse, ords, missing = [], [], []
    by_unit = {}
    for name, data in files.items():
        unit = name.rsplit("/", 1)[-1].rsplit(".", 1)[0]
        if name.endswith(".px"):
            try:
                x = ET.fromstring(data)
            except ET.ParseError as e:
                parse.append(f"{name}: {e}")
                continue
            if x.tag != "px":
                parse.append(f"{name}: root <{x.tag}>, not <px>")
            parse += [f"{name}: <{e.tag}> is not a known Px widget" for e in x.iter() if e.tag not in widgets]
            found = px_ords(data.decode("utf-8"))
        elif name.endswith(".html") and name.startswith("html/"):
            found = html_ords(data.decode("utf-8"))
        else:
            continue
        by_unit.setdefault(unit, set()).update(found)
        ords += [f"{name}: {p}" for o in found if (p := _ord_problem(root, o))]
    for u in host.units:
        have = by_unit.get(graphic_of.get(u.path, ""), set())
        missing += [f"{u.tag}: {p.path} is not on its graphic" for p in u.points if p.ord not in have]
    checks = [{"id": "parse", "title": "Every Px file parses and uses only known Px widgets", "problems": parse},
              {"id": "ords", "title": "Every ord on a graphic is a point of the station", "problems": ords},
              {"id": "bound", "title": "Every point of a unit is on its graphic", "problems": missing}]
    for c in checks:
        c |= {"ok": not c["problems"], "count": len(c["problems"])}
        c["problems"] = c["problems"][:50]
    return {"ok": all(c["ok"] for c in checks), "checks": checks,
            "ords": sum(len(v) for v in by_unit.values()), "graphics": len(by_unit)}


# the whole step ------------------------------------------------------------------------------------------------------

BINDING_COLUMNS = [("unit", "Unit"), ("graphic", "Graphic"), ("label", "Point"), ("name", "Slot name"),
                   ("class", "Class"), ("part", "Drawn on"), ("ord", "Ord"), ("status", "Status")]


def build(host: Host, km, station: bytes | None = None) -> dict:
    """Graphics for every equipment folder of the host. `station`: the file the ords must resolve in (default the
    host's own; step 3's logic station holds the same points)."""
    from ..equipment_view import load_anchors
    anchors = load_anchors()
    files: dict[str, bytes] = {}
    units, rows, qa = [], [], []
    taken: set[str] = set()
    for u in sorted(host.units, key=lambda u: [int(t) if t.isdigit() else t.lower()
                                                for t in re.split(r"(\d+)", u.tag)]):
        if not u.points:
            continue
        name = bog.safe_name(u.tag)
        while name in taken:
            name += "_2"
        taken.add(name)
        d, lay = drawing(u, km, anchors, host.name)
        part = {p: part for part, ps in lay["columns"] for p in ps}
        binding = [{"unit": u.tag, "graphic": f"px/{name}.px", "label": p.label, "name": p.name, "class": p.cls,
                    "part": part.get(p.path, ""), "ord": p.ord, "status": p.status} for p in u.points]
        rows += binding
        files[f"px/{name}.px"] = to_px(d).encode("utf-8")
        files[f"html/{name}.html"] = to_html(d, u, host.name, binding).encode("utf-8")
        q = check_drawing(d)
        qa.append({"unit": u.tag, **q})
        units.append({"unit": u.tag, "file": name, "path": u.path, "class": u.cls, "template": lay["template"],
                      "points": len(u.points), "parts": [p for p, _ in lay["columns"]], "qa": q["status"],
                      "proposed": sum(p.status != "confirmed" for p in u.points)})
    files["index.html"] = _index(host, units).encode("utf-8")
    files["bindings.csv"] = _csv(rows)
    report = check_graphics(files, station or host.data, host, {u["path"]: u["file"] for u in units})
    fails = [f"{x['unit']}: {c['detail']}" for x in qa for c in x["checks"] if c["level"] == "fail"]
    report["checks"].append({"id": "qa", "title": "Every drawing passes the graphics QA (nothing off the drawing)",
                             "ok": not fails, "problems": fails[:50], "count": len(fails)})
    report["ok"] = report["ok"] and not fails
    files["checks.json"] = json.dumps(report, indent=1).encode("utf-8")
    summary = {"units": len(units), "points": len(rows), "with_template": sum(1 for u in units if u["template"]),
               "proposed": sum(u["proposed"] for u in units), "checks_ok": report["ok"]}
    return {"units": units, "files": files, "rows": rows, "checks": report, "summary": summary}


def _csv(rows: list[dict]) -> bytes:
    import csv
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow([h for _, h in BINDING_COLUMNS])
    w.writerows([[r.get(k) or "" for k, _ in BINDING_COLUMNS] for r in rows])
    return buf.getvalue().encode("utf-8")


def _index(host: Host, units: list[dict]) -> str:
    items = "".join(f'<li><a href="html/{html.escape(u["file"])}.html">{html.escape(u["unit"])}</a> '
                    f'<small>{html.escape(u["class"] or "")} · {u["points"]} points'
                    f'{" · template " + html.escape(u["template"]) if u["template"] else ""}</small></li>'
                    for u in units)
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(host.name)} graphics</title>
<style>body {{ margin: 0; padding: 16px; font: 14px Arial, Helvetica, sans-serif; color: #1f2328; background: #fff; }}
small {{ color: #6b7178; }} li {{ margin: 4px 0; }}</style></head>
<body><h1 style="font-size:18px">{html.escape(host.name)}: one graphic per unit</h1>
<p>Px files in <code>px/</code> (Workbench, or a browser through the HTML5 Hx profile); HTML5 pages in
<code>html/</code>, live when opened from the station. Every ord is a point of the station.</p>
<ul>{items}</ul></body></html>
"""


def zip_files(files: dict[str, bytes], top: str) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name in sorted(files):
            info = zipfile.ZipInfo(f"{top}/{name}", date_time=(2026, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(info, files[name])
    return buf.getvalue()
