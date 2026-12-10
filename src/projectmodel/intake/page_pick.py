"""Which pages of an upload each step reads: one large submittal, many steps.

People upload one package (drawings, schedules, sequences and points lists in one PDF), not a file per step. Every
document step can take a file already in the building and pick its own pages from it:

1. The file is sorted once (`sort_file`, kept in the building's state by the file's content hash). The page rules of
   pages.py go first; pages they leave unsorted then take the kind of the PDF's bookmark that covers them, or of their
   line in the drawing set's sheet index, or of the pages on both sides (a schedule's continuation sheet without a
   title).
2. Each step is offered the pages of its kinds (`STEP_KINDS`) in the trades it reads (`TRADES`: HVAC and controls,
   so an electrical panel schedule is not a mechanical schedule). Pages under CHECK_BELOW, demolition plans and pages
   found only from their neighbours are marked "check": ticked, and shown to the person first.
3. The person confirms the pages (method human, saved with who and when, `Intake.set_pick`). The step's reader then
   reads only those pages (`pdfdoc.only`), and every fact keeps the file's own page number.

A file added straight to a step that is mostly that step's document (at most a quarter of its pages sorted to other
steps) is ticked in full, its pages of other kinds marked check: a dedicated document reads as it did before.

A step whose file has no confirmed pick reads every page, as before (the API, the evaluation, the tests).
"""
from __future__ import annotations

import re
from pathlib import Path

from . import pages as page_sort
from . import pdfdoc

STEP_KINDS: dict[str, tuple[str, ...]] = {
    "plans": ("plan",), "schedules": ("schedule", "flow"), "sequences": ("sequence",),
    "submittal": ("submittal", "riser", "controls"),
}
# kinds a step also offers, marked check: a controls sheet without a clearer title often carries sequences
MAYBE: dict[str, tuple[str, ...]] = {"sequences": ("controls",)}
PICK_STEPS = tuple(STEP_KINDS)
NOUN = {"plans": "floor plans", "schedules": "equipment schedules and flow diagrams",
        "sequences": "sequences of operation", "submittal": "points lists, controls drawings and network risers"}
# The disciplines the steps read: mechanical, HVAC, mechanical-electrical sets, controls; "" when a page has no sheet
# number. Other trades' plans and schedules (A, E, P, FA, FX...) are shown but not ticked.
TRADES = {"M", "H", "ME", "MH", "HV", "MC", "C", "TC", "BA", "BAS", ""}  # C: controls drawings (C-100 riser)
CHECK_BELOW = 0.8
DEDICATED = 0.25  # a file added to a step with at most this share of pages for other steps is that step's document
# kinds the drawing titles name beyond the page rules' (pages.py): flow diagrams go with the schedules (the schedules
# step reads them for what feeds what), controls drawings with the submittal
EXTRA = {
    "flow": re.compile(r"\bFLOW DIAGRAMS?\b|\bPIPING (?:DIAGRAMS?|SCHEMATICS?)\b|\bFLOW SCHEMATICS?\b"),
    "controls": re.compile(r"\bCONTROLS?$|\bCONTROL (?:DIAGRAMS?|LEGEND|DETAILS|SCHEMATICS?|DRAWINGS?)\b|"
                           r"\bTEMPERATURE CONTROLS?\b|\b(?:BAS|BMS|DDC)\b"),
}
# when a title names several kinds, the most telling wins ("CONTROL LEGEND AND SEQUENCE OF OPERATIONS" is a sequence)
PRIORITY = ("sequence", "submittal", "controls", "flow", "schedule", "riser", "plan", "other")
BOOKMARK_SHEET = re.compile(r"^([A-Z]{1,4}[-.]?\d[\w.]*)\s*[-–:]?\s+(.*)$")
SHEET_AT_START = re.compile(r"^([A-Z]{1,3}[-.]?\d[\d.]*[A-Z]?)\s+(.{4,})$")
INDEX_PAGE = re.compile(r"\b(SHEET|DRAWING) (INDEX|LIST)\b|\bINDEX OF (DRAWINGS|SHEETS)\b|\bLIST OF DRAWINGS\b")
PREFIX = re.compile(r"^([A-Z]+)")


def kind_of_title(text: str) -> str | None:
    """The kind a sheet title names, the most telling when it names several; None when it names none."""
    t = re.sub(r"\s+", " ", text.upper()).strip(" .:-")
    found = set()
    for kind, rx in [*page_sort.SIGNALS.items(), *EXTRA.items()]:
        if not rx.search(t):
            continue
        if kind == "plan" and page_sort.NOT_PLAN.search(t):
            found.add("other")  # a site plan or a key plan is not a floor plan
            continue
        if kind == "schedule" and "POINT" in t:
            continue
        found.add(kind)
    return next((k for k in PRIORITY if k in found), None)


def _bookmarks(path: Path) -> dict[int, list[str]]:
    """The PDF's bookmarks (outline): page → titles, in order; {} when it has none."""
    import pypdfium2 as pdfium
    out: dict[int, list[str]] = {}
    try:
        with pdfdoc.PDFIUM:
            doc = pdfium.PdfDocument(path)
            for item in doc.get_toc(max_depth=4):
                dest = item.get_dest()
                idx = dest.get_index() if dest is not None else None
                title = (item.get_title() or "").strip()
                if idx is not None and title:
                    out.setdefault(int(idx), []).append(title)
    except Exception:  # a damaged outline is no reason to stop: the page rules still sort the file
        return {}
    return out


def _own_bookmark(titles: list[str]) -> tuple[str, str] | None:
    """The page's own sheet bookmark, "M5.0 - MECHANICAL SCHEDULES" → ("M5.0", "MECHANICAL SCHEDULES")."""
    for t in titles:
        m = BOOKMARK_SHEET.match(t.strip().upper())
        if m and m.group(2).strip():
            return m.group(1), m.group(2).strip(" -–")
    return None


def _sheet_index(path: Path, sorted_pages: list[page_sort.PageSort]) -> dict[str, str]:
    """Sheet number → title from the drawing set's sheet index (on its first pages)."""
    out: dict[str, str] = {}
    for s in sorted_pages[:6]:
        ws = pdfdoc.quick_words(path, s.page)
        if not INDEX_PAGE.search(" ".join(w.text for w in ws).upper()):
            continue
        for line in pdfdoc.lines(ws, gap=60):
            m = SHEET_AT_START.match(line.text.strip().upper())
            if m and m.group(1) != s.sheet.upper():
                out.setdefault(_norm_sheet(m.group(1)), m.group(2).strip())
    return out


def _norm_sheet(sheet: str) -> str:
    return sheet.upper().replace(".", "-")


def sort_file(path: Path, progress=None) -> list[dict]:
    """Every page of the PDF: its sheet, kind, `also` (a second kind it carries), how that was found (rule, bookmark,
    index, section, neighbours) and how sure. `progress(done, of)` hears each page. The words come from PDFium
    (`quick_words`, a few hundredths of a second a page), so a 100-page package sorts in seconds."""
    path = Path(path)
    n = pdfdoc.page_count(path)
    sorted_pages = []
    for i in range(n):  # the whole file, whatever step is reading
        sorted_pages.append(page_sort.classify_words(pdfdoc.quick_words(path, i), i))
        if progress:
            progress(i + 1, n)
    marks = _bookmarks(path)
    index = _sheet_index(path, sorted_pages)
    out = []
    section = None  # the last bookmark seen: the section a page without its own bookmark sits in
    for s in sorted_pages:
        own = _own_bookmark(marks.get(s.page, []))
        if marks.get(s.page):
            section = marks[s.page][-1]
        sheet = own[0] if own else s.sheet
        disc = (m.group(1) if (m := PREFIX.match(sheet)) else "") if own else s.discipline
        title = own[1] if own else (index.get(_norm_sheet(s.sheet)) if s.sheet else None) or ""
        row = {"page": s.page, "sheet": sheet, "discipline": disc, "kind": s.kind, "by": s.by, "conf": s.confidence,
               "why": s.why, "title": title or (s.titles[0] if s.titles else ""), "also": []}
        named = kind_of_title(own[1]) if own else None
        if named == "controls" and s.kind in ("sequence", "submittal", "riser"):
            named = None  # a controls sheet whose own titles say more (a sequence, a points list): the titles win
        if named:
            row |= {"kind": named, "by": "bookmark", "conf": 0.9,
                    "why": f"its bookmark is “{' '.join(own)}”"}
        elif s.kind == "unsorted":
            for by, t, conf in (("index", index.get(_norm_sheet(s.sheet)) if s.sheet else None, 0.85),
                                ("section", section, 0.7)):
                if t and (k := kind_of_title(t)) and k != "other":
                    row |= {"kind": k, "by": by, "conf": conf,
                            "why": f"the {'sheet index' if by == 'index' else 'bookmark of its section'} says “{t}”"}
                    break
        # a page can carry a second kind: a points list on a sequence sheet feeds both steps
        row["also"] = sorted(k for k, v in s.scores.items()
                             if k != row["kind"] and k in ("sequence", "submittal") and v >= 2)
        out.append(row)
    # an unsorted page between two pages of one kind continues them (a schedule's second sheet without a title)
    for i in range(1, len(out) - 1):
        a, b, c = out[i - 1], out[i], out[i + 1]
        if b["kind"] == "unsorted" and a["kind"] == c["kind"] and a["kind"] in KINDS_READ:
            b |= {"kind": a["kind"], "by": "neighbours", "conf": 0.6,
                  "why": f"no title says what it is; the pages before and after are {a['kind']} pages"}
    return out


KINDS_READ = {k for ks in STEP_KINDS.values() for k in ks}


def step_of_kind(kind: str) -> str | None:
    return next((st for st, ks in STEP_KINDS.items() if kind in ks), None)


def suggest(sorted_rows: list[dict], step: str, own: bool = False) -> list[dict]:
    """The step's view of a sorted file: every page with `suggested`, `check` and a `note` saying why. `own`: the file
    was added to this step itself, so a file with none of the step's pages offers all its pages not sorted to another
    step."""
    kinds, maybe = STEP_KINDS.get(step, ()), MAYBE.get(step, ())
    rows = []
    for r in sorted_rows:
        title = (r.get("title") or "").upper()
        trade = (r.get("discipline") or "") in TRADES
        mine = r["kind"] in kinds
        extra = not mine and (r["kind"] in maybe or any(k in kinds for k in r.get("also", [])))
        sug, check, note = False, False, r["why"]
        if (mine or extra) and not trade:
            note = f"a {r['discipline']} sheet: another trade, not ticked"
        elif mine and step == "plans" and "DEMO" in title:
            note = "a demolition plan: it shows what is removed, not what is built; not ticked"
        elif mine:
            sug, check = True, r["conf"] < CHECK_BELOW
            if step == "plans" and re.search(r"\bENLARGED\b|\bPIPING\b|\bHOT WATER PLAN|\bHYDRONIC\b", title):
                check, note = True, "an enlarged or piping plan: the HVAC plans may already show these units"
        elif extra:
            sug, check = True, True
            note = (f"a controls sheet: it may carry {NOUN[step]}" if r["kind"] in maybe
                    else f"a {r['kind']} page that also has {NOUN[step]} titles")
        rows.append({**r, "suggested": sug, "check": check, "note": note})
    if own and _dedicated(rows, step):
        for r in rows:
            if r["suggested"]:
                continue
            other = step_of_kind(r["kind"])
            r |= {"suggested": True, "check": other is not None, "fallback": True,
                  "note": (f"looks like a {r['kind']} page; it came in this step's own document, so it is read here "
                           "too" if other else f"part of this step's own document ({NOUN.get(step, step)})")}
    return rows


def _dedicated(rows: list[dict], step: str) -> bool:
    """A file added to this step that is mostly this step's document: few pages for other steps or of other trades
    (an electrical plan in a mechanical plans file). Then it is read in full."""
    others = sum(1 for r in rows if step_of_kind(r["kind"]) not in (None, step)
                 or (step_of_kind(r["kind"]) == step and (r.get("discipline") or "") not in TRADES))
    return others <= DEDICATED * len(rows)


def ranges(pages: list[int]) -> str:
    """1-based page ranges for a person: [4, 5, 6, 10] → "5–7, 11"."""
    out, run = [], []
    for p in sorted(set(pages)):
        if run and p == run[-1] + 1:
            run.append(p)
            continue
        if run:
            out.append(run)
        run = [p]
    if run:
        out.append(run)
    return ", ".join(f"{r[0] + 1}" if len(r) == 1 else f"{r[0] + 1}–{r[-1] + 1}" for r in out)
