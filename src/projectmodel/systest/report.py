"""System test reports: JSON (everything), CSV (one row per step per unit) and PDF (for a commissioning file).

    to_json(result, path)   the whole result of engine.run, as is
    to_csv(result, path)    one row per step and unit: expected, observed, pass/fail, its citations
    to_pdf(result, path)    a summary, then each system's scenarios step by step with their citations

Every report says it is simulated, on every page, and every step carries its citation: the sequence sentence (sheet,
section, page) or the default (Guideline 36 or the library) that fills the sequence's silence.
"""
from __future__ import annotations

import csv
import json
from pathlib import Path

from .engine import LABEL

STATUS = {"pass": "Pass", "fail": "Fail", "not_applicable": "Not for this unit"}


def cite_line(c: dict) -> str:
    """One citation in a line: where it comes from, then the words."""
    src = c.get("source")
    if src == "sequence":
        where = ", ".join(x for x in (c.get("sheet"), f"section {c['section']}" if c.get("section") else "",
                                      f"page {c['page']}" if c.get("page") else "") if x)
        return f"{c.get('sequence') or 'Sequence'} ({where}): \"{c.get('text', '')}\""
    if src == "schedule":
        return f"Schedule: {c.get('text', '')}"
    if src == "logic":
        return f"Sequence logic: {c.get('text', '')}"
    return c.get("text", "")


def cite_short(c: dict) -> str:
    src = c.get("source")
    if src == "sequence":
        return f"{c.get('sheet') or c.get('file') or 'sequence'} §{c.get('section') or '?'}"
    return {"g36": "Guideline 36", "library": "library default", "schedule": "schedule",
            "logic": "sequence logic"}.get(src, src or "")


def _write(path: Path | str, text: str) -> Path:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text)
    return p


def to_json(result: dict, path: Path | str) -> Path:
    return _write(path, json.dumps(result, indent=1, default=str))


CSV_FIELDS = ["simulated", "system", "unit", "scenario", "scenario_title", "scenario_status", "step", "expected",
              "condition", "mode", "status", "observed", "points", "citations", "cited_from"]


def rows(result: dict) -> list[dict]:
    out = []
    for r in result["runs"]:
        steps = r["steps"] or [{"step": "", "expected": "", "condition": "", "mode": "", "status": r["status"],
                                "observed": r.get("why", ""), "cites": [], "points": []}]
        for s in steps:
            out.append({"simulated": "yes", "system": r["system"], "unit": r["unit"], "scenario": r["scenario"],
                        "scenario_title": r["title"], "scenario_status": r["status"], "step": s["step"],
                        "expected": s["expected"], "condition": s["condition"], "mode": s["mode"],
                        "status": s["status"], "observed": s["observed"],
                        "points": "; ".join(p["label"] for g in s.get("points", []) for p in g["points"]),
                        "citations": " | ".join(cite_line(c) for c in s["cites"]),
                        "cited_from": "; ".join(dict.fromkeys(cite_short(c) for c in s["cites"]))})
    return out


def to_csv(result: dict, path: Path | str) -> Path:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=CSV_FIELDS)
        w.writeheader()
        w.writerows(rows(result))
    return p


# ---------------------------------------------------------------------------------------------------------- PDF

def grouped(result: dict) -> list[dict]:
    """Runs grouped by system and scenario: a system with many units (VAV boxes) shows each scenario once, with how
    many units passed and which failed, instead of one page per box."""
    out: dict = {}
    for r in result["runs"]:
        g = out.setdefault((r["system"], r.get("system_label"), r["scenario"]), {"system": r["system"], "label": r.get("system_label"),
                                                          "scenario": r["scenario"], "title": r["title"],
                                                          "runs": []})
        g["runs"].append(r)
    return list(out.values())


def to_pdf(result: dict, path: Path | str) -> Path:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import landscape, letter
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import inch
    from reportlab.platypus import KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    ss = getSampleStyleSheet()
    body = ParagraphStyle("b", parent=ss["BodyText"], fontSize=8, leading=10)
    small = ParagraphStyle("s", parent=body, fontSize=7, leading=8.5, textColor=colors.HexColor("#444444"))
    h1, h2, h3 = ss["Title"], ss["Heading2"], ParagraphStyle("h3", parent=ss["Heading4"], spaceBefore=8)
    colour = {"pass": colors.HexColor("#1E7B34"), "fail": colors.HexColor("#B3261E"),
              "not_applicable": colors.HexColor("#6B6B6B")}

    def esc(s) -> str:
        return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

    def footer(canvas, doc):
        canvas.saveState()
        canvas.setFont("Helvetica-Bold", 8)
        canvas.setFillColor(colors.HexColor("#B3261E"))
        canvas.drawString(0.5 * inch, 0.35 * inch, "SIMULATED: not a test of the real building")
        canvas.setFillColor(colors.black)
        canvas.setFont("Helvetica", 8)
        canvas.drawRightString(10.5 * inch, 0.35 * inch, f"{result['site']}: system test, page {doc.page}")
        canvas.restoreState()

    doc = SimpleDocTemplate(str(p), pagesize=landscape(letter), leftMargin=0.5 * inch, rightMargin=0.5 * inch,
                            topMargin=0.5 * inch, bottomMargin=0.6 * inch,
                            title=f"System test (simulated): {result['site']}")
    s = result["summary"]
    story = [Paragraph(f"System test: {esc(result['site'])}", h1),
             Paragraph(f"<b>{esc(LABEL)}</b>", ParagraphStyle("lab", parent=body, fontSize=10, leading=13,
                                                              textColor=colour["fail"])),
             Paragraph(f"Generated {esc(result['generated'])} from {esc(result['source'])}. "
                       f"{s['scenarios']} runs: {s['pass']} pass, {s['fail']} fail, {s['not_applicable']} not for "
                       f"their unit. {s['steps']} steps checked, {s['steps_pass']} pass, {s['steps_fail']} fail; "
                       f"{s['cited_steps']} of {s['steps']} cite the sequence or the default they rest on.", body)]
    if result.get("overrides"):
        story.append(Paragraph("Programmed-logic changes tested (the simulation runs these instead of the sequence): "
                               + esc(", ".join(f"{k} = {v}" for k, v in result["overrides"].items())), body))
    story.append(Spacer(1, 6))
    tab = [["System", "Units", "Scenarios", "Runs", "Pass", "Fail", "Not for the unit"]]
    units: dict[str, int] = {}
    for x in result["systems"]:
        units[x["system"]] = units.get(x["system"], 0) + len(x["units"])
    for name, b in s["by_system"].items():
        tab.append([name, units.get(name, ""), b["scenarios"], b["runs"], b["pass"], b["fail"], b["not_applicable"]])
    t = Table(tab, hAlign="LEFT")
    t.setStyle(TableStyle([("FONT", (0, 0), (-1, -1), "Helvetica", 8), ("FONT", (0, 0), (-1, 0), "Helvetica-Bold", 8),
                           ("GRID", (0, 0), (-1, -1), 0.3, colors.grey),
                           ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#EEEEEE"))]))
    story += [t, Spacer(1, 8)]

    # what the test reads from each sequence: the values the steps check against, with their source
    for x in result["systems"]:
        story.append(Paragraph(f"{esc(x['label'])}: what the test reads from the sequence", h2))
        if x.get("sequence"):
            src = x["sequence"].get("src") or {}
            story.append(Paragraph(f"Sequence: {esc(x['sequence']['title'])} ({esc(src.get('file') or '')}"
                                   f"{', sheet ' + esc(src['sheet']) if src.get('sheet') else ''}). Units: "
                                   f"{esc(', '.join(x['units'][:12]))}{' …' if len(x['units']) > 12 else ''}", small))
        tab = [["Value or behaviour", "Used", "From", "Citation"]]
        for name, f in x["facts"].items():
            c = f["cites"][0] if f["cites"] else {}
            tab.append([Paragraph(esc(f["text"]), small), Paragraph(esc(f["shown"]), small),
                        Paragraph(esc(f"{f['status']}, {cite_short(c)}"), small), Paragraph(esc(cite_line(c)), small)])
        t = Table(tab, colWidths=[2.4 * inch, 1.0 * inch, 1.3 * inch, 5.3 * inch], repeatRows=1, hAlign="LEFT")
        t.setStyle(TableStyle([("FONT", (0, 0), (-1, 0), "Helvetica-Bold", 8), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                               ("GRID", (0, 0), (-1, -1), 0.25, colors.lightgrey),
                               ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#EEEEEE"))]))
        story += [t, Spacer(1, 6)]

    # each scenario, step by step
    for g in grouped(result):
        runs = g["runs"]
        ran = [r for r in runs if r["status"] != "not_applicable"]
        first = ran[0] if ran else runs[0]
        npass = sum(r["status"] == "pass" for r in ran)
        head = f"{esc(g['label'] or g['system'])}: {esc(g['title'])} <font size=8 color='#666666'>({esc(g['scenario'])})" \
               f"</font>"
        res = (f"{npass} of {len(ran)} units pass" if len(runs) > 1 else STATUS[first["status"]]) + \
              (f"; {len(runs) - len(ran)} not for their unit" if len(runs) > len(ran) else "")
        block = [Paragraph(head, h3), Paragraph(f"Result (simulated): <b>{esc(res)}</b>", body)]
        if not ran:
            block.append(Paragraph(esc(first.get("why", "")), small))
            story.append(KeepTogether(block))
            continue
        tab = [["", "Step: expected (from the sequence)", "Observed (simulation)" +
                (f", on {first['unit']}" if len(runs) > 1 else ""), "Citation"]]
        styles = []
        for st in first["steps"]:
            mine = [x for r in ran for x in r["steps"] if x["step"] == st["step"]]
            fails = [r["unit"] for r in ran if any(x["step"] == st["step"] and x["status"] == "fail" for x in r["steps"])]
            applies = [x for x in mine if x["status"] != "not_applicable"]
            shown = applies[0] if applies else st          # observed on the first unit the step applies to
            status = "fail" if fails else "pass" if applies else "not_applicable"
            obs = shown["observed"]
            if len(runs) > 1 and shown is not st:
                obs = f"{next(r['unit'] for r in ran if shown in r['steps'])}: {obs}"
            if len(runs) > 1 and len(applies) < len(mine):
                obs += f" (not for {len(mine) - len(applies)} units)"
            if len(runs) > 1 and fails:
                obs += f" — fails on {len(fails)}: {', '.join(fails[:8])}{' …' if len(fails) > 8 else ''}"
            tab.append([Paragraph(f"<b>{STATUS[status]}</b>", ParagraphStyle("st", parent=small,
                                                                            textColor=colour[status])),
                        Paragraph(esc(st["expected"]), body), Paragraph(esc(obs), small),
                        Paragraph("<br/>".join(esc(cite_line(c)) for c in st["cites"]) or "none", small)])
        t = Table(tab, colWidths=[0.75 * inch, 2.9 * inch, 2.75 * inch, 3.6 * inch], repeatRows=1, hAlign="LEFT")
        t.setStyle(TableStyle([("FONT", (0, 0), (-1, 0), "Helvetica-Bold", 8), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                               ("GRID", (0, 0), (-1, -1), 0.25, colors.lightgrey),
                               ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#EEEEEE"))] + styles))
        block.append(t)
        story.append(KeepTogether(block[:2]))
        story.append(t)
    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return p


def write_all(result: dict, folder: Path | str, stem: str) -> dict[str, Path]:
    folder = Path(folder)
    return {"json": to_json(result, folder / f"{stem}.json"), "csv": to_csv(result, folder / f"{stem}.csv"),
            "pdf": to_pdf(result, folder / f"{stem}.pdf")}
