"""Make and model per unit, from a project's schedule sheets: the first rung of the order of evidence (plan §6.1).

The guided setup's schedule reader (intake/schedules.py) reads rows whose tag the knowledge model knows. The library
also needs units whose tag form the rules don't read yet (MSU's floor-dotted FC-1.16, ITD's SAV-3), so this scan
takes any tag-shaped first cell, finds the unit's family from its schedule title (library/families.yaml), and reads
the manufacturer, model and basis of design with the same column-header rules (schedules.make_model). When no column
header gives the make, a known manufacturer's name in the row is used ("COOK MODEL GC-148", "LOCHINVAR KHB285N").

Rows of schedules that are not units (grilles, louvers, attenuators) are skipped. Notes naming a basis of design or
approved manufacturers are kept per schedule, as candidates.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from ..intake import pdfdoc, schedules, tags
from .catalog import Library

LOOSE_TAG = re.compile(r"^(?:\(E\))?[A-Z]{1,5}-?\d{1,3}(?:[.-]\d{1,3})?[A-Za-z]?$")


@dataclass
class ScheduleUnit:
    tag: str
    family: str | None
    schedule: str
    manufacturer: str | None
    model: str | None
    basis_of_design: str | None
    how: str                       # column | row text | none
    src: dict
    notes: list[str] = field(default_factory=list)  # the schedule's basis-of-design / approved-manufacturers notes

    @property
    def has_make_or_model(self) -> bool:
        return bool(self.manufacturer or self.model)


def is_tag(text: str) -> bool:
    return bool(tags.parse(text)) or bool(LOOSE_TAG.match(text.strip(",.;:")))


def scan(path: Path, lib: Library, name: str | None = None) -> list[ScheduleUnit]:
    """Every unit row in a schedule PDF, with what its row says about make and model."""
    out: dict[str, ScheduleUnit] = {}
    name = name or path.name
    for page in range(pdfdoc.page_count(path)):
        ws = pdfdoc.words(path, page)
        lines = pdfdoc.lines(ws, gap=45)
        titles = [ln for ln in lines if "SCHEDULE" in ln.text.upper() and ln.words[0].size >= 8
                  and not is_tag(ln.words[0].text)]
        rows = schedules._rows(ws, is_start=is_tag)
        starts = [r.words[0] for r in rows]
        notes = _notes_by_title(ws, titles)
        sheet = pdfdoc.sheet_number(ws)
        for r in rows:
            title = schedules._title_for(r, titles)
            ttext = re.sub(r"\s+\d+\.\s.*$", "", title.text).strip() if title else ""
            family = lib.family_of_title(ttext) if ttext else None
            if not ttext or not lib.is_unit_family(family):
                continue
            tag = r.words[0].text.strip(",.;:")
            got = schedules.make_model(ws, r.words[0], rows=starts)
            how = "column" if got else "none"
            make, model = got.get("manufacturer"), got.get("model")
            if make:  # "PRICE FHP" in one MFGR cell, "LOCHINVAR KHB285N" in a MANUFACTURER/MODEL cell
                m, rest = lib.manufacturer_prefix(make)
                if m and rest and not model:
                    make, model = m.name, rest
            if not make:
                m, model_text = _make_in_row(r, lib)
                if m:
                    make, model, how = m.name, model or model_text, "row text"
            src = {"file": name, "page": page + 1, "sheet": sheet, "bbox": r.bbox}
            unit = ScheduleUnit(tag, family, ttext, make, model, got.get("basis_of_design"), how, src,
                                notes.get(id(title), []))
            key = tag.upper()
            if key not in out or (unit.has_make_or_model and not out[key].has_make_or_model):
                out[key] = unit
    return list(out.values())


def _make_in_row(row, lib: Library):
    """A known manufacturer's name among the row's words, and the model after it ("COOK MODEL GC-148")."""
    words = [w.text for w in row.words[1:]]
    for i in range(len(words)):
        for n in (3, 2, 1):
            m = lib.manufacturer(" ".join(words[i:i + n]))
            if m:
                rest = [w for w in words[i + n:i + n + 3] if w.upper() not in ("MODEL", "MODEL:", "NO.", "#")]
                model = rest[0] if rest and re.search(r"\d", rest[0]) else None
                return m, model
    return None, None


def _notes_by_title(ws, titles) -> dict[int, list[str]]:
    """Basis-of-design and approved-manufacturer notes, given to the schedule whose title is nearest above them in
    the same column of the sheet."""
    out: dict[int, list[str]] = {}
    for ln in pdfdoc.lines(ws, gap=45):
        text = ln.text.strip()
        if not (schedules.BOD.search(text) or re.search(r"\b(ACCEPTABLE|APPROVED|ALTERNATE)\b.*\bMANUFACTURERS?\b",
                                                         text, re.I)):
            continue
        x0, top = ln.bbox[0], ln.words[0].top
        above = [t for t in titles if t.words[0].top < top and t.bbox[0] - 400 <= x0 <= t.bbox[2] + 50]
        t = min(above, key=lambda t: top - t.words[0].top, default=None)
        if t is not None:
            out.setdefault(id(t), []).append(text)
    return out


def note_manufacturers(notes: list[str], lib: Library) -> list[str]:
    """Manufacturers named in schedule notes ("APPROVED ALTERNATE MANUFACTURERS: LENNOX, MITSUBISHI, ... LG")."""
    found: list[str] = []
    for n in notes:
        after = re.split(r"MANUFACTURERS?\s*:|BASIS OF DESIGN\s*:?", n, flags=re.I)[-1]
        for part in re.split(r",|\bOR\b|\bAND\b|;", after, flags=re.I):
            m = lib.manufacturer(part.strip(" .:"))
            if m and m.name not in found:
                found.append(m.name)
    return found
