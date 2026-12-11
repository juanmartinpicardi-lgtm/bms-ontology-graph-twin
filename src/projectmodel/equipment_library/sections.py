"""Sections of a read document that fill other slots (rules only, no model).

A manufacturer's installation manual usually holds the unit's wiring diagrams and a troubleshooting chapter; a
controls manual holds the BACnet object table. Once the library has read a document, these rules find those pages, so
the Wiring diagram slot can say "IOM manual, pages 22-25" instead of "missing". Each section keeps the pages and the
words that matched (method rule); the page shows them and opens the document at the first page.

    sections(pages)   [{slot, pages, why, method: "rule"}] for one document's page texts

A page counts only when the words are a heading or a caption on it (a short line), never on a table of contents.
"""
from __future__ import annotations

import re

# slot -> heading words. A heading is a short line (a title, a figure caption) that holds them.
HEADINGS = {
    "wiring": re.compile(r"wiring diagram|wiring schematic|field wiring|electrical (connections|wiring)|ladder diagram"
                         r"|power wiring|control wiring|typical wiring|connection diagram|terminal (designations?|layout)"
                         # a controller's install guide: "Wiring", "Wiring and set-up", "FC Bus Terminal Block Wiring",
                         # "I/O Module and Wiring Adapter Terminals" (text layers may drop the spaces)
                         r"|wiring\s*$|wiring (and|terminals|connections)\b|[\w ]{0,30}?terminal ?blocks? ?wiring"
                         r"|[\w/ ]{0,40}\bterminals\s*$",
                         re.I),
    "service": re.compile(r"troubleshoot|fault (codes?|finding|messages?|list)|alarm (codes?|list|messages?|table)"
                          r"|error (codes?|messages?)|lockout codes?|diagnostic codes?|service (schedule|checklist)"
                          r"|maintenance (schedule|checklist|procedures?)|preventive maintenance|periodic maintenance",
                          re.I),
    "points": re.compile(r"bacnet objects?|object (list|table)|points? list|modbus (register|map|points?)"
                         r"|protocol implementation conformance|\bPICS\b|network points|integration points"
                         r"|(table of )?(modbus|bacnet) variables", re.I),
}
LABELS = {"wiring": "Wiring diagram", "service": "Service and troubleshooting", "points": "Point list and protocols"}
_TOC = re.compile(r"\.{4,}\s*\d+\s*$|\s\d{1,3}\s*$")
_CONTENTS = re.compile(r"^\s*(table of )?contents\s*$", re.I | re.M)
MAX_LINE = 70
MAX_PAGES = 12


def is_contents(text: str) -> bool:
    """A table of contents (or an index): a "Contents" title, or many lines ending in dot leaders and a page."""
    lines = [ln for ln in text.splitlines() if ln.strip()]
    leaders = sum(1 for ln in lines if re.search(r"\.{4,}\s*\d+\s*$", ln))
    return bool(_CONTENTS.search(text)) or leaders >= 5


# what may stand before a heading's words: a section number, "Figure 12 -", "Table 3:", "Section 5"
_PREFIX = re.compile(r"^((section|chapter|part)\s+)?(\d+(\.\d+)*\.?|[A-Z]\.|fig(ure)?\.?\s*[\w.-]+|table\s*[\w.-]+)?"
                     r"\s*[-–—:.]?\s*", re.I)


def headings(text: str, rx: re.Pattern) -> list[str]:
    """Short lines that start with the words, after a section number or a figure or table label: headings and
    captions, not a sentence or a bullet that mentions them."""
    out = []
    for ln in text.splitlines():
        s = ln.strip()
        if not (3 < len(s) <= MAX_LINE) or re.search(r"\.{4,}", s):
            continue
        rest = _PREFIX.sub("", s, count=1)
        m = rx.search(rest)
        if m and m.start() == 0 and not s.endswith((",", ";")):
            out.append(s)
    return out


def sections(pages: list[str]) -> list[dict]:
    """The slots this document also fills, with the pages: a heading on the page names it. Consecutive pages after a
    heading page that hold no other heading and little text (the rest of a drawing) are not guessed: only pages with
    the words are cited."""
    out = []
    for slot, rx in HEADINGS.items():
        hits: list[int] = []
        why: list[str] = []
        for i, text in enumerate(pages, 1):
            if is_contents(text):
                continue
            h = headings(text, rx)
            if h:
                hits.append(i)
                if len(why) < 3 and h[0] not in why:
                    why.append(h[0])
        if hits:
            out.append({"slot": slot, "pages": hits[:MAX_PAGES], "more": max(0, len(hits) - MAX_PAGES),
                        "why": why, "method": "rule"})
    return out


def page_ranges(pages: list[int]) -> str:
    """[3, 4, 5, 9] -> "3-5, 9"."""
    out, run = [], []
    for p in sorted(pages):
        if run and p == run[-1] + 1:
            run.append(p)
            continue
        if run:
            out.append(f"{run[0]}-{run[-1]}" if len(run) > 1 else str(run[0]))
        run = [p]
    if run:
        out.append(f"{run[0]}-{run[-1]}" if len(run) > 1 else str(run[0]))
    return ", ".join(out)
