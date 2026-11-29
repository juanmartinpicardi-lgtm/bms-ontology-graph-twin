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

# letters, a dash, a number, maybe a floor-dotted or dashed second number: FC-1.16, SAV-3, CHWP-2.1, EH-9
CODE_NAMES = {"CSD-1", "NFPA-70", "NFPA-90A", "UL-1995", "UL-181", "UL-555"}
LOOSE_TAG = re.compile(r"^(?:\(E\))?[A-Z]{1,4}-\d{1,3}(?:[.-]\d{1,3})?[A-Za-z]?$")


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
            title = schedules._title_for(r, titles) or _title_above(r, titles)
            ttext = re.sub(r"\s+\d+\.\s.*$", "", title.text).strip() if title else ""
            family = lib.family_of_title(ttext) if ttext else None
            if not ttext or not lib.is_unit_family(family):
                continue
            tag = r.words[0].text.strip(",.;:")
            if tag.upper() in CODE_NAMES:  # a code cited in a note (ASME CSD-1), not a unit
                continue
            fact = schedules._row_fact(r, title, {}) if tags.parse(tag) else None
            layout = (fact or {}).get("data", {}).get("attrs", {})
            if lib.manufacturer(layout.get("make")):  # the schedule reader's own layout (Troop D's columns)
                got = {"manufacturer": layout["make"],
                       "model": layout.get("model") or layout.get("outdoor_model")}
                how = "layout"
            else:
                got = schedules.make_model(ws, r.words[0], rows=starts)
                how = "column" if got else "none"
            make, model = got.get("manufacturer"), got.get("model")
            if model and model.strip().upper() in ("MODEL", "NONE", "N/A"):
                model = None  # the cell's first word only: the row text below has the model
            known = lib.manufacturer(make)
            if make and not known:  # "LOCHINVAR KHB285N" or "265 LOCHINVAR KHB285N" in one cell
                for i in range(len(make.split())):
                    m, rest = lib.manufacturer_prefix(" ".join(make.split()[i:]))
                    if m:
                        known, make, model = m, m.name, (model if model and re.search(r"\d", model) else rest or model)
                        break
            if not known or not model:  # elsewhere in the row ("COOK MODEL GC-148" left of its header), or on
                m, model_text = _make_in_row(_band(ws, r, starts), lib)  # the row's second line (PHOENIX BSVA108M)
                if m and (not known or m.name == known.name):
                    known, make, model = m, m.name, model or model_text
                    how = how if how != "none" else "row text"
            if known:
                make = known.name
            elif make and (not re.search(r"[A-Za-z]{3}", make) or len(make.split()) > 3):
                make = None  # a number or a sentence of a note read under the header, not a name
            if model:  # stop at the next column's number: "FHP 10 900" -> FHP, "KV 3007D" stays
                model = re.sub(r"^MODEL\s+(?=\S)", "", model, flags=re.I)  # "MODEL 3420 SERIES" -> 3420 SERIES
                toks = model.split()
                keep = toks[:1] + [x for x in toks[1:3]]
                cut = next((i for i, x in enumerate(keep) if i and re.fullmatch(r"[\d,.\"]+", x)), len(keep))
                model = " ".join(keep[:cut])
            if model and (model.upper() in ("MODEL", "NONE", "N/A")
                          or (not re.search(r"\d", model) and not re.fullmatch(r"[A-Z]{2,6}", model))):
                model = None  # a header word, or words with no code in them
            if model and " " not in model and re.search(r"\d", model) and re.search(r"[a-z]", model) \
                    and re.search(r"[A-Z]", model):
                model = model.upper()  # "Khb285N" -> KHB285N: model codes are written in capitals
            src = {"file": name, "page": page + 1, "sheet": sheet, "bbox": r.bbox}
            unit = ScheduleUnit(tag, family, ttext, make, model, got.get("basis_of_design"), how, src,
                                notes.get(id(title), []))
            key = tag.upper()
            if key not in out or (unit.has_make_or_model and not out[key].has_make_or_model):
                out[key] = unit
    return list(out.values())


def _title_above(row, titles):
    """A schedule's title when the row's cells are too far apart for its span to sit under the title: the nearest
    title above whose centre is over the table the row starts (within 1,100 points to its right)."""
    x0, top = row.bbox[0], row.words[0].top
    above = [t for t in titles if t.words[0].top < top and x0 - 50 <= (t.bbox[0] + t.bbox[2]) / 2 <= x0 + 1100]
    return min(above, key=lambda t: top - t.words[0].top, default=None)


def _band(ws, row, starts):
    """The row's words on every line down to the next row of its column, across its table (to the next table on
    the same baseline, at most 1,100 points)."""
    t = row.words[0]
    nxt = min((s.top for s in starts if s.top > t.top + 3 and abs(s.x0 - t.x0) < 15), default=t.top + 3 * t.size)
    x_end = min([s.x0 for s in starts if abs(s.top - t.top) < 3 and s.x0 > t.x0 + 5] + [t.x0 + 1100])
    return sorted((w for w in ws if t.top - 2 <= w.top < nxt - 1 and t.x1 < w.x0 < x_end),
                  key=lambda w: (round(w.top), w.x0))


def _make_in_row(band, lib: Library):
    """A known manufacturer's name among the row's words, and the model after it ("COOK MODEL GC-148")."""
    words = [w.text.strip(",;") for w in band]
    for i in range(len(words)):
        for n in (3, 2, 1):
            m = lib.manufacturer(" ".join(words[i:i + n]))
            if m:
                return m, _model_after([w for w in words[i + n:i + n + 5]
                                        if w.upper() not in ("MODEL", "MODEL:", "NO.", "#")])
    return None, None


def _model_after(rest: list[str]) -> str | None:
    """The model code among the words after a make: MAGNA 3, 3420 SERIES, BSVA108M (after MEDIUM PRESSURE)."""
    for j, w in enumerate(rest):
        nxt = rest[j + 1] if j + 1 < len(rest) else ""
        if re.search(r"\d", w) and re.search(r"[A-Za-z]", w) or (j == 0 and re.fullmatch(r"\d{4}[A-Za-z]?", w)):
            return f"{w} {nxt}" if nxt.upper() == "SERIES" else w
        if w.isalpha() and re.fullmatch(r"\d{1,2}", nxt) and j == 0:
            return f"{w} {nxt}"
        if re.fullmatch(r"[\d,.\"/%]+", w):  # a number of the next column: the model is not in this cell
            return None
    return None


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
