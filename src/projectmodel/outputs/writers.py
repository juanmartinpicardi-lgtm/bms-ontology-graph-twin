"""Table files in a contractor's format: CSV, Excel (.xlsx) and PDF, every unconfirmed row marked in the file.

    sheets = [Sheet("points", "Points", [("label", "Point"), ("status", "Status")], rows)]
    csv_bytes(sheets[0], profile); xlsx_bytes(sheets, profile, about); pdf_bytes(sheets, profile, header)

Marks (plan-delivery §2.3, nothing unconfirmed ships unmarked):
    CSV    the status column, in the profile's words ("PROPOSED (not confirmed)")
    Excel  the same column, the row shaded amber, and an About sheet with the counts
    PDF    the same column, the row shaded, a count under the title and a line on every page

The .xlsx is written here (Office Open XML, inline strings), so no spreadsheet library is needed.
"""
from __future__ import annotations

import csv
import io
import re
import zipfile
from dataclasses import dataclass
from xml.sax.saxutils import escape

from .profile import STATUS_KEY, OutputProfile


@dataclass
class Sheet:
    key: str                          # the profile's table name: points, equipment, links...
    title: str                        # a sheet or section name: "Points"
    columns: list[tuple[str, str]]    # (key, label), already in the profile's order and words
    rows: list[dict]                  # raw values; "status" is the fact's status (proposed | confirmed)

    @property
    def unconfirmed(self) -> int:
        return sum(1 for r in self.rows if r.get(STATUS_KEY) == "proposed")


def cell(profile: OutputProfile, key: str, value):
    if key == STATUS_KEY or (key.endswith("_status") and value in profile.status_labels):
        return profile.status(value)
    if value is None:
        return ""
    if isinstance(value, float):
        return round(value, 4)
    if isinstance(value, (list, tuple)):
        return "; ".join(map(str, value))
    return value


def csv_bytes(sheet: Sheet, profile: OutputProfile) -> bytes:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow([label for _, label in sheet.columns])
    for r in sheet.rows:
        w.writerow([cell(profile, k, r.get(k)) for k, _ in sheet.columns])
    return buf.getvalue().encode("utf-8-sig")  # Excel opens UTF-8 CSV right with the BOM


# ---------------------------------------------------------------------------------------------------- Excel

_BAD_XML = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")


def _col(i: int) -> str:
    s = ""
    i += 1
    while i:
        i, r = divmod(i - 1, 26)
        s = chr(65 + r) + s
    return s


def _xcell(ref: str, value, style: int) -> str:
    s = f' s="{style}"' if style else ""
    if isinstance(value, bool):
        value = "yes" if value else "no"
    if isinstance(value, (int, float)):
        return f'<c r="{ref}"{s}><v>{value}</v></c>'
    text = escape(_BAD_XML.sub("", str(value)))
    return f'<c r="{ref}" t="inlineStr"{s}><is><t xml:space="preserve">{text}</t></is></c>'


def _sheet_xml(header: list[str], rows: list[list], shaded: list[bool], widths: list[int]) -> str:
    out = ['<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
           '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">',
           '<sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" '
           'state="frozen"/></sheetView></sheetViews>', "<cols>"]
    out += [f'<col min="{i + 1}" max="{i + 1}" width="{w}" customWidth="1"/>' for i, w in enumerate(widths)]
    out.append("</cols><sheetData>")
    out.append('<row r="1">' + "".join(_xcell(f"{_col(i)}1", h, 1) for i, h in enumerate(header)) + "</row>")
    for n, (row, shade) in enumerate(zip(rows, shaded), start=2):
        out.append(f'<row r="{n}">' + "".join(_xcell(f"{_col(i)}{n}", v, 2 if shade else 0)
                                              for i, v in enumerate(row)) + "</row>")
    out.append("</sheetData>")
    if rows:
        out.append(f'<autoFilter ref="A1:{_col(len(header) - 1)}{len(rows) + 1}"/>')
    out.append("</worksheet>")
    return "".join(out)


STYLES = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
          '<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
          '<fonts count="2"><font><sz val="10"/><name val="Calibri"/></font>'
          '<font><b/><sz val="10"/><name val="Calibri"/></font></fonts>'
          '<fills count="4"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/>'
          '</fill><fill><patternFill patternType="solid"><fgColor rgb="FFEDEDED"/></patternFill></fill>'
          '<fill><patternFill patternType="solid"><fgColor rgb="FFFFF1C2"/></patternFill></fill></fills>'
          '<borders count="1"><border/></borders><cellStyleXfs count="1"><xf/></cellStyleXfs>'
          '<cellXfs count="3"><xf/><xf fontId="1" fillId="2" applyFont="1" applyFill="1"/>'
          '<xf fillId="3" applyFill="1"/></cellXfs></styleSheet>')


def xlsx_bytes(sheets: list[Sheet], profile: OutputProfile, about: list[tuple[str, str]] | None = None) -> bytes:
    """One workbook: a sheet per table, unconfirmed rows shaded, then an About sheet (what, when, from which
    revision, how many rows are still proposed)."""
    names, xml = [], []
    for s in sheets:
        header = [label for _, label in s.columns]
        rows = [[cell(profile, k, r.get(k)) for k, _ in s.columns] for r in s.rows]
        widths = [min(60, max(8, len(str(h)) + 2, *(len(str(v)) + 1 for v in col[:300]))) for h, col in
                  zip(header, zip(*rows) if rows else [[] for _ in header])]
        xml.append(_sheet_xml(header, rows, [r.get(STATUS_KEY) == "proposed" for r in s.rows], widths))
        names.append(s.title[:31])
    about = list(about or []) + [(f"{s.title}: rows still proposed", f"{s.unconfirmed} of {len(s.rows)}")
                                 for s in sheets]
    about.append(("Marking", f"Rows still proposed say \"{profile.status('proposed')}\" and are shaded amber."))
    xml.append(_sheet_xml(["", ""], [[k, v] for k, v in about], [False] * len(about), [34, 90]))
    names.append("About")

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml",
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                   '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                   '<Default Extension="xml" ContentType="application/xml"/>'
                   '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.'
                   'spreadsheetml.sheet.main+xml"/><Override PartName="/xl/styles.xml" ContentType="application/'
                   'vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
                   + "".join(f'<Override PartName="/xl/worksheets/sheet{i + 1}.xml" ContentType="application/'
                             f'vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>' for i in range(len(xml)))
                   + "</Types>")
        z.writestr("_rels/.rels",
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/'
                   'officeDocument" Target="xl/workbook.xml"/></Relationships>')
        z.writestr("xl/workbook.xml",
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
                   'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets>'
                   + "".join(f'<sheet name="{escape(n)}" sheetId="{i + 1}" r:id="rId{i + 1}"/>'
                             for i, n in enumerate(names)) + "</sheets></workbook>")
        z.writestr("xl/_rels/workbook.xml.rels",
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   + "".join(f'<Relationship Id="rId{i + 1}" Type="http://schemas.openxmlformats.org/officeDocument/'
                             f'2006/relationships/worksheet" Target="worksheets/sheet{i + 1}.xml"/>'
                             for i in range(len(xml)))
                   + f'<Relationship Id="rId{len(xml) + 1}" Type="http://schemas.openxmlformats.org/officeDocument/'
                     f'2006/relationships/styles" Target="styles.xml"/></Relationships>')
        z.writestr("xl/styles.xml", STYLES)
        for i, x in enumerate(xml):
            z.writestr(f"xl/worksheets/sheet{i + 1}.xml", x)
    return buf.getvalue()


def read_xlsx(data: bytes) -> dict[str, list[list[str]]]:
    """The sheets of a workbook written here, as text (for tests and previews)."""
    out = {}
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        names = re.findall(r'<sheet name="([^"]*)"', z.read("xl/workbook.xml").decode())
        for i, n in enumerate(names):
            x = z.read(f"xl/worksheets/sheet{i + 1}.xml").decode()
            rows = []
            for row in re.findall(r"<row [^>]*>(.*?)</row>", x):
                rows.append([re.sub(r"<[^>]+>", "", c) for c in re.findall(r"<c [^>]*>(.*?)</c>", row)])
            out[n.replace("&amp;", "&")] = [[v.replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">")
                                             for v in r] for r in rows]
    return out


# ------------------------------------------------------------------------------------------------------ PDF

def pdf_bytes(sheets: list[Sheet], profile: OutputProfile, *, title: str, project: str, built: str,
              revision: int, max_rows: int = 5000) -> bytes:
    """A landscape document: the profile's title block (logo, company, project, date, revision), then each table
    with its unconfirmed rows shaded and marked, and on every page a line saying so."""
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import landscape, letter
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import inch
    from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    ss = getSampleStyleSheet()
    body = ParagraphStyle("b", parent=ss["BodyText"], fontSize=8, leading=10)
    amber = colors.HexColor("#FFF1C2")
    tb = profile.title_block or {}
    company = str(tb.get("company") or "")
    width = 10.0 * inch

    def esc(s) -> str:
        return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

    total = sum(len(s.rows) for s in sheets)
    unconf = sum(s.unconfirmed for s in sheets)

    def footer(canvas, doc):
        canvas.saveState()
        canvas.setFont("Helvetica", 7.5)
        canvas.setFillColor(colors.HexColor("#8A5A00") if unconf else colors.HexColor("#444444"))
        canvas.drawString(0.5 * inch, 0.35 * inch,
                          f"{unconf} of {total} rows still proposed: marked \"{profile.status('proposed')}\" and "
                          f"shaded" if unconf else "Every row confirmed")
        canvas.setFillColor(colors.black)
        canvas.drawRightString(10.5 * inch, 0.35 * inch,
                               f"{company + ' · ' if company else ''}{project} · {title} · page {doc.page}")
        canvas.restoreState()

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=landscape(letter), leftMargin=0.5 * inch, rightMargin=0.5 * inch,
                            topMargin=0.5 * inch, bottomMargin=0.6 * inch, title=f"{title}: {project}",
                            author=company or "Project Model")
    # title block: logo on the left, the profile's lines on the right
    left = []
    if (logo := profile.logo_path()) is not None:
        try:
            img = Image(str(logo))
            ratio = img.imageWidth / max(1, img.imageHeight)
            img.drawHeight, img.drawWidth = 0.6 * inch, 0.6 * inch * ratio
            left.append(img)
        except Exception:  # noqa: BLE001 - a broken logo file never stops the output
            pass
    left.append(Paragraph(f"<b>{esc(title)}</b>", ParagraphStyle("t", parent=ss["Title"], alignment=0,
                                                                 fontSize=16, leading=19)))
    lines = [("Project", tb.get("project_name") or project)]
    lines += [(str(k).replace("_", " ").capitalize(), v) for k, v in tb.items()
              if k not in ("company", "project_name") and v]
    lines += [("Date", built), ("Graph revision", str(revision))]
    right = [Paragraph(f"<b>{esc(company)}</b>", body)] if company else []
    right += [Paragraph(f"{esc(k)}: {esc(v)}", body) for k, v in lines]
    head = Table([[left, right]], colWidths=[width * 0.6, width * 0.4])
    head.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LINEBELOW", (0, 0), (-1, 0), 0.8, colors.black),
                              ("BOTTOMPADDING", (0, 0), (-1, -1), 6)]))
    story = [head, Spacer(1, 6),
             Paragraph(f"{unconf} of {total} rows are still proposed: they say "
                       f"\"{esc(profile.status('proposed'))}\" and are shaded. Confirm them in Review before this "
                       f"ships." if unconf else "Every row in this document is confirmed.", body), Spacer(1, 8)]
    for s in sheets:
        cols = s.columns
        # column widths by content, capped; text is cut to fit (plain strings keep a 2,000-row table fast)
        lens = [max(len(label), *(len(str(cell(profile, k, r.get(k)))) for r in s.rows[:400])) if s.rows else
                len(label) for k, label in cols]
        lens = [min(max(4, n), 46) for n in lens]
        cw = [width * n / sum(lens) for n in lens]
        chars = [max(4, int(w / 4.1)) for w in cw]

        def cut(v, n):
            v = str(v)
            return v if len(v) <= n else v[: n - 1] + "…"

        data = [[cut(label, chars[i]) for i, (_, label) in enumerate(cols)]]
        rows = s.rows[:max_rows]
        data += [[cut(cell(profile, k, r.get(k)), chars[i]) for i, (k, _) in enumerate(cols)] for r in rows]
        style = [("FONT", (0, 0), (-1, -1), "Helvetica", 6.8), ("FONT", (0, 0), (-1, 0), "Helvetica-Bold", 6.8),
                 ("GRID", (0, 0), (-1, -1), 0.25, colors.lightgrey),
                 ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#EEEEEE")), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                 ("TOPPADDING", (0, 0), (-1, -1), 1.5), ("BOTTOMPADDING", (0, 0), (-1, -1), 1.5)]
        style += [("BACKGROUND", (0, i + 1), (-1, i + 1), amber) for i, r in enumerate(rows)
                  if r.get(STATUS_KEY) == "proposed"]
        story.append(Paragraph(f"<b>{esc(s.title)}</b> · {len(s.rows)} rows, {s.unconfirmed} still proposed", body))
        story.append(Spacer(1, 3))
        if rows:
            t = Table(data, colWidths=cw, repeatRows=1, hAlign="LEFT")
            t.setStyle(TableStyle(style))
            story.append(t)
        if len(s.rows) > max_rows:
            story.append(Paragraph(f"… {len(s.rows) - max_rows} more rows in the CSV and Excel files.", body))
        story.append(Spacer(1, 10))
    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return buf.getvalue()
