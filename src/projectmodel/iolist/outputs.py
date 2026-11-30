"""The point schedule's outputs: CSV, Excel and PDF point schedule, the order list, the estimate summary.

Files the app generates for people (and other tools) to use: outputs, not write-back (CLAUDE.md §8). Each output says
how many of its facts no one has confirmed yet; D12 reads that through `outputs(project)`.

The Excel file is written by hand (a minimal OOXML workbook with inline strings): no new dependency.
"""
from __future__ import annotations

import csv
import io
import json
import zipfile
from xml.sax.saxutils import escape

from .project import get, slug

COLUMNS = [("unit", "Unit"), ("controller", "Controller"), ("terminal", "Terminal"), ("name", "Point"),
           ("label", "Description"), ("brick_class", "Class"), ("io", "I/O"), ("units", "Units"),
           ("source", "Source"), ("method", "Method"), ("confidence", "Confidence"), ("status", "Status"),
           ("confirmed_by", "Confirmed by"), ("evidence", "Where it comes from")]
ORDER_COLUMNS = [("qty", "Qty"), ("item", "Item"), ("manufacturer", "Manufacturer"), ("role", "Role"),
                 ("for", "For")]


def schedule_rows(doc: dict) -> list[dict]:
    """The schedule's rows (no suggestions, no rejected rows), by unit, controller and terminal."""
    rows = [r for r in doc["rows"] if r["status"] not in ("suggested", "rejected")]
    order = {u["tag"]: i for i, u in enumerate(doc["units"])}
    return sorted(rows, key=lambda r: (order.get(r["unit"], 10**6), r.get("controller") or "", r["io"],
                                       r.get("terminal") or "", r["name"]))


def _cell(r: dict, k: str):
    v = r.get(k)
    if k == "evidence":
        return "; ".join(f"{e.get('source')}: {e.get('ref')}" for e in (v or [])[:2])
    if k == "for":
        return ", ".join(v or [])
    return "" if v is None else v


def unconfirmed(doc: dict) -> dict:
    rows = schedule_rows(doc)
    wired = [r for r in rows if r["io"] in ("AI", "AO", "BI", "BO")]
    return {"schedule": sum(r["status"] != "confirmed" for r in rows),
            "order": sum(r["status"] != "confirmed" for r in wired) + len(doc["plan"]["summary"]["open_profiles"]),
            "summary": sum(r["status"] != "confirmed" for r in rows)}


# CSV -----------------------------------------------------------------------------------------------------------------

def to_csv(rows: list[dict], columns: list[tuple[str, str]]) -> bytes:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow([h for _, h in columns])
    for r in rows:
        w.writerow([_cell(r, k) for k, _ in columns])
    return buf.getvalue().encode("utf-8-sig")


# Excel (minimal OOXML) -----------------------------------------------------------------------------------------------

def _col(i: int) -> str:
    s = ""
    i += 1
    while i:
        i, r = divmod(i - 1, 26)
        s = chr(65 + r) + s
    return s


def _sheet(table: list[list]) -> str:
    out = ['<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
           '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>']
    for i, row in enumerate(table, 1):
        cells = []
        for j, v in enumerate(row):
            ref = f"{_col(j)}{i}"
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                cells.append(f'<c r="{ref}"><v>{v}</v></c>')
            else:
                bold = ' s="1"' if i == 1 else ""
                cells.append(f'<c r="{ref}" t="inlineStr"{bold}><is><t xml:space="preserve">'
                             f'{escape(str(v))}</t></is></c>')
        out.append(f'<row r="{i}">{"".join(cells)}</row>')
    out.append("</sheetData></worksheet>")
    return "".join(out)


def to_xlsx(sheets: dict[str, list[list]]) -> bytes:
    names = list(sheets)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml",
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                   '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                   '<Default Extension="xml" ContentType="application/xml"/>'
                   '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.'
                   'spreadsheetml.sheet.main+xml"/>'
                   '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.'
                   'spreadsheetml.styles+xml"/>'
                   + "".join(f'<Override PartName="/xl/worksheets/sheet{i}.xml" ContentType="application/vnd.'
                             f'openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
                             for i in range(1, len(names) + 1)) + "</Types>")
        z.writestr("_rels/.rels",
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/'
                   'officeDocument" Target="xl/workbook.xml"/></Relationships>')
        z.writestr("xl/workbook.xml",
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
                   'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets>'
                   + "".join(f'<sheet name="{escape(n[:31])}" sheetId="{i}" r:id="rId{i}"/>'
                             for i, n in enumerate(names, 1)) + "</sheets></workbook>")
        z.writestr("xl/_rels/workbook.xml.rels",
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   + "".join(f'<Relationship Id="rId{i}" Type="http://schemas.openxmlformats.org/officeDocument/2006/'
                             f'relationships/worksheet" Target="worksheets/sheet{i}.xml"/>'
                             for i in range(1, len(names) + 1))
                   + f'<Relationship Id="rId{len(names) + 1}" Type="http://schemas.openxmlformats.org/officeDocument/'
                     f'2006/relationships/styles" Target="styles.xml"/></Relationships>')
        z.writestr("xl/styles.xml",
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   '<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
                   '<fonts count="2"><font><sz val="11"/><name val="Calibri"/></font>'
                   '<font><b/><sz val="11"/><name val="Calibri"/></font></fonts>'
                   '<fills count="2"><fill><patternFill patternType="none"/></fill>'
                   '<fill><patternFill patternType="gray125"/></fill></fills>'
                   '<borders count="1"><border/></borders>'
                   '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
                   '<cellXfs count="2"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>'
                   '<xf numFmtId="0" fontId="1" fillId="0" borderId="0" xfId="0" applyFont="1"/></cellXfs>'
                   '</styleSheet>')
        for i, n in enumerate(names, 1):
            z.writestr(f"xl/worksheets/sheet{i}.xml", _sheet(sheets[n]))
    return buf.getvalue()


def _table(rows: list[dict], columns: list[tuple[str, str]]) -> list[list]:
    return [[h for _, h in columns], *[[_cell(r, k) for k, _ in columns] for r in rows]]


# summary -------------------------------------------------------------------------------------------------------------

def summary(doc: dict) -> dict:
    s = doc["plan"]["summary"]
    return {"project": doc["project"], "mode": doc["mode"], "revision": doc["revision"],
            "profile": s["profile_label"], "contractor": doc.get("contractor") or "",
            "points": s["points"], "points_by_type": s["points_by_type"], "wired_points": s["wired_points"],
            "controllers": s["controllers"], "modules": s["modules"], "gateways": s["gateways"],
            "network_devices": s["network_devices"], "third_party_devices": s["third_party_devices"],
            "spare_by_type": s["spare_by_type"], "spare_pct": s["spare_pct"], "trunk": s["trunk"],
            "supervisory": s["supervisory"], "unconfirmed": unconfirmed(doc)["schedule"],
            "suggestions_waiting": sum(r["status"] == "suggested" for r in doc["rows"]),
            "order": doc["plan"]["order"]}


def _summary_table(doc: dict) -> list[list]:
    s = summary(doc)
    out = [["What", "Value"], ["Project", s["project"]], ["Mode", s["mode"]], ["Controller profile", s["profile"]],
           ["Contractor", s["contractor"]], ["Points in the schedule", s["points"]],
           ["Wired points", s["wired_points"]]]
    out += [[f"Points {k}", v] for k, v in s["points_by_type"].items()]
    out += [[f"Controllers: {k}", v] for k, v in s["controllers"].items()]
    out += [["Expansion modules", s["modules"]], ["Gateways", s["gateways"]],
            ["Network devices the contractor supplies", s["network_devices"]],
            ["Makers' own controllers on the trunk", s["third_party_devices"]],
            [f"Trunks ({s['trunk']['label']}, at most {s['trunk']['max_devices'] or 'any'} devices)",
             s["trunk"]["trunks"]]]
    out += [[f"Spare {k} ({s['spare_pct']}% kept free)", v] for k, v in s["spare_by_type"].items()]
    out += [["Supervisory", ("existing: " if s["supervisory"]["existing"] else "new: ") + str(s["supervisory"]["model"])],
            ["Rows not yet confirmed by a person or a rule", s["unconfirmed"]],
            ["Suggestions waiting (one model only)", s["suggestions_waiting"]]]
    return out


# PDF -----------------------------------------------------------------------------------------------------------------

def to_pdf(doc: dict) -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import landscape, letter
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import inch
    from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    styles = getSampleStyleSheet()
    small = styles["BodyText"].clone("small", fontSize=7, leading=8.5)
    buf = io.BytesIO()
    pdf = SimpleDocTemplate(buf, pagesize=landscape(letter), leftMargin=0.4 * inch, rightMargin=0.4 * inch,
                            topMargin=0.4 * inch, bottomMargin=0.4 * inch, title=f"Point schedule {doc['project']}")
    grid = TableStyle([("GRID", (0, 0), (-1, -1), 0.25, colors.grey), ("BACKGROUND", (0, 0), (-1, 0), colors.lightgrey),
                       ("FONTSIZE", (0, 0), (-1, -1), 7), ("VALIGN", (0, 0), (-1, -1), "TOP")])
    story = [Paragraph(f"Point schedule and I/O plan: {escape(doc['project'])}", styles["Title"]),
             Paragraph(f"Mode {doc['mode']}, revision {doc['revision']}. Rows not confirmed by a person or a rule are "
                       "marked “proposed”.", styles["BodyText"]), Spacer(1, 8)]
    story.append(Table(_summary_table(doc), colWidths=[3.5 * inch, 4 * inch], style=grid))
    story += [Spacer(1, 8), Paragraph("Order list", styles["Heading2"])]
    story.append(Table([[Paragraph(escape(str(c)), small) for c in row]
                        for row in _table(doc["plan"]["order"], ORDER_COLUMNS)],
                       colWidths=[0.5 * inch, 2.4 * inch, 1.4 * inch, 1.1 * inch, 4.6 * inch], style=grid,
                       repeatRows=1))
    cols = [c for c in COLUMNS if c[0] not in ("unit", "method", "evidence")]
    widths = [1.1, 0.7, 0.9, 2.3, 1.9, 0.4, 0.5, 0.7, 0.6, 0.7, 0.9]
    by_unit: dict[str, list[dict]] = {}
    for r in schedule_rows(doc):
        by_unit.setdefault(r["unit"], []).append(r)
    for unit, rs in by_unit.items():
        story += [PageBreak() if len(story) > 6 and len(rs) > 30 else Spacer(1, 10),
                  Paragraph(f"{escape(unit)}: {len(rs)} points", styles["Heading3"])]
        story.append(Table([[Paragraph(escape(str(c)), small) for c in row] for row in _table(rs, cols)],
                           colWidths=[w * inch for w in widths], style=grid, repeatRows=1))
    pdf.build(story)
    return buf.getvalue()


# all outputs ---------------------------------------------------------------------------------------------------------

FILES = {
    "schedule_csv": ("point_schedule.csv", "text/csv"),
    "schedule_xlsx": ("point_schedule.xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
    "schedule_pdf": ("point_schedule.pdf", "application/pdf"),
    "order_csv": ("order_list.csv", "text/csv"),
    "summary_json": ("estimate_summary.json", "application/json"),
}


def render(doc: dict, kind: str) -> tuple[str, bytes, str]:
    """(file name, bytes, content type) of one output."""
    if kind not in FILES:
        raise ValueError(f"no output {kind!r} (one of {', '.join(FILES)})")
    name, ctype = FILES[kind]
    if kind == "schedule_csv":
        data = to_csv(schedule_rows(doc), COLUMNS)
    elif kind == "schedule_xlsx":
        data = to_xlsx({"Point schedule": _table(schedule_rows(doc), COLUMNS),
                        "Order list": _table(doc["plan"]["order"], ORDER_COLUMNS),
                        "Summary": _summary_table(doc)})
    elif kind == "schedule_pdf":
        data = to_pdf(doc)
    elif kind == "order_csv":
        data = to_csv(doc["plan"]["order"], ORDER_COLUMNS)
    else:
        data = json.dumps(summary(doc), indent=1, ensure_ascii=False).encode()
    return f"{slug(doc['project'])}-{name}", data, ctype


def listing(doc: dict) -> list[dict]:
    """Each output's file name and its unconfirmed count, without rendering the files."""
    un = unconfirmed(doc)
    return [{"output": k, "file": f"{slug(doc['project'])}-{name}",
             "unconfirmed": un["order"] if k == "order_csv" else un["schedule"]} for k, (name, _) in FILES.items()]


def outputs(project: str, *, write: bool = True) -> list[dict]:
    """D12: each output of the project's point schedule, its file and how many of its facts are unconfirmed.
    `write`: store the files (data/iolist/<project>/… through db/blobs) and give their path."""
    from ..db.blobs import DATA, get_blobs
    doc = get(project, build_if_missing=False)
    un = unconfirmed(doc)
    out = []
    for kind in FILES:
        name, data, ctype = render(doc, kind)
        key = f"iolist/{slug(project)}/{name}"
        if write:
            get_blobs().put(key, data, ctype)
        out.append({"output": kind, "file": name, "key": key, "path": str(DATA / key), "bytes": len(data),
                    "unconfirmed": un["order"] if kind == "order_csv" else un["schedule"]})
    return out
