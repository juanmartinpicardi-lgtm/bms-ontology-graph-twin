"""The specification's basis of design and acceptable manufacturers, per equipment family (Division 23): the second
rung of the order of evidence (plan §6.1).

Rules:
1. A section starts at "SECTION 236423" or "SECTION 23 64 23"; its title is the next line. Its family comes from the
   section number (library/families.yaml, spec_sections).
2. A manufacturers list starts at a heading line: "MANUFACTURERS", "Manufacturers:", "Acceptable Manufacturers",
   "Manufacturer List", "Specified Manufacturers", "Basis of Design:". The list is the lettered or numbered items
   that follow ("A. Quantech", "1. Advantage Controls.", "a. Temtrol - basis of design"); it ends at the first line
   that is not a short list item.
3. An item that says "basis of design" (or follows a "Basis of Design:" heading alone) is the basis of design.
4. Only manufacturers of the section's own equipment count: lists under sensors, valves or accessories in the same
   section (a pump section's "Suction diffusers: Manufacturers:") are kept with their heading, so the resolver can
   leave them out.

The text is read once per file and cached under data/library/spec_cache/ (git-ignored).
"""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .catalog import ROOT, Library

CACHE = ROOT / "data/library/spec_cache"
SECTION = re.compile(r"^SECTION\s+(\d{2}\s?\d{2}\s?\d{2}(?:\.\d{1,2})?)\b\s*[-–]?\s*(.*)$")
HEAD = re.compile(r"^(?:[A-Z0-9]{1,3}[.)]\s+|\d\.\d{2}\s+)?(?:Specified\s+|Acceptable\s+|Approved\s+)?"
                  r"(MANUFACTURERS?(?:\s+LIST)?|Manufacturers?(?:\s+List)?|Basis[- ]of[- ]Design(?:\s+Products?)?)"
                  r"\s*(?:[:.]?\s*$|:\s*(.*)$)", re.I)
ITEM = re.compile(r"^(?:[A-Za-z]|\d{1,2}|\(\d{1,2}\)|\d{1,2}\))[.)]?\s+(.{2,70})$")
STOP = re.compile(r"^(PART \d|\d\.\d{2}\s|SECTION )", re.I)


@dataclass
class SpecList:
    heading: str
    page: int                          # 1-based page of the spec
    manufacturers: list[str]           # as written
    basis_of_design: list[str] = field(default_factory=list)
    lead: bool = True                  # the section's own equipment (the first list of PART 2), not an accessory's


@dataclass
class SpecSection:
    number: str
    title: str
    family: str | None
    page: int
    lists: list[SpecList] = field(default_factory=list)

    @property
    def lead(self) -> SpecList | None:
        return next((x for x in self.lists if x.lead), None)


def page_texts(path: Path) -> list[str]:
    """Every page's text, read once and cached by the file's hash."""
    digest = hashlib.sha256(path.read_bytes()).hexdigest()[:16]
    cache = CACHE / f"{digest}.json"
    if cache.exists():
        return json.loads(cache.read_text())
    import pdfplumber
    with pdfplumber.open(path) as pdf:
        pages = [p.extract_text() or "" for p in pdf.pages]
    CACHE.mkdir(parents=True, exist_ok=True)
    cache.write_text(json.dumps(pages))
    return pages


def read_spec(pages: list[str], lib: Library, division: str = "23") -> list[SpecSection]:
    """The Division 23 (by default) sections with their manufacturers lists."""
    sections: dict[str, SpecSection] = {}
    cur: SpecSection | None = None
    for pno, text in enumerate(pages, 1):
        lines = [ln.strip() for ln in text.splitlines()]
        i = 0
        while i < len(lines):
            ln = lines[i]
            m = SECTION.match(ln)
            if m:
                number = re.sub(r"\s", "", m.group(1))
                if number not in sections:
                    title = m.group(2).strip(" –-") or (lines[i + 1] if i + 1 < len(lines) else "")
                    title = re.sub(r"\s+\d+$|\s+Page \d.*$", "", title).strip()
                    sections[number] = SpecSection(number, title, lib.family_of_section(number), pno)
                cur = sections[number] if number.startswith(division) else None
                i += 1
                continue
            h = HEAD.match(ln) if cur else None
            if h and len(ln) < 80 and not re.search(r"\b(shall|must|other than|qualifications)\b", ln, re.I):
                items, j, bod_all = [], i + 1, False
                inline = (h.group(2) or "").strip()
                if inline and not inline.lower().startswith(("a company", "the ")):
                    items += [x.strip() for x in re.split(r",|\bor\b|\band\b", inline) if x.strip(" .")]
                while j < len(lines):
                    it = ITEM.match(lines[j])
                    if not it or STOP.match(lines[j]) or HEAD.match(lines[j]) and j > i + 1 or ":" in it.group(1):
                        if it and re.fullmatch(r"Basis[- ]of[- ]Design:?", it.group(1).strip(), re.I) and not items:
                            bod_all = True  # "B. Specified Manufacturers / 1. Basis of Design: / a. Krueger ..."
                            j += 1
                            continue
                        break
                    items.append(it.group(1))
                    j += 1
                names, bod = [], []
                bod_head = "basis" in h.group(1).lower() or bod_all
                for raw in items:
                    name = re.sub(r"\s*[-–]\s*basis of design.*$", "", raw, flags=re.I)
                    name = re.sub(r",\s*(?:(?:a|an)\s+)?(brand|division|company|subsidiary|\w+ Inc\.? brand).*$", "", name, flags=re.I)
                    name = re.sub(r"[\\.;,]+$|,?\s*(Inc|LLC|Co|Corp|Company)\.?$", "", name.strip()).strip()
                    if re.fullmatch(r"(general|approved equal|or equal|equal|recommendations|manufacturers? list)", name, re.I):
                        continue
                    if not name or len(name.split()) > 8:
                        continue
                    names.append(name)
                    if bod_head or re.search(r"basis of design", raw, re.I):
                        bod.append(name)
                if names:
                    heading = ln if len(ln) > 3 else h.group(1)
                    prior = lines[max(0, i - 2):i]
                    lead = not any(x.lead for x in cur.lists) and not re.search(
                        r"\b(sensor|valve|diffuser|strainer|gauge|thermometer|hanger|isolat|anchor|fasten|"
                        r"silencer|attenuat)", " ".join(prior[-1:] + [ln]), re.I)
                    cur.lists.append(SpecList(heading, pno, names, bod, lead))
                i = j
                continue
            i += 1
    return [s for s in sections.values() if s.number.startswith(division)]


def by_family(sections: list[SpecSection]) -> dict[str, SpecSection]:
    """The first section per family that has a lead manufacturers list."""
    out: dict[str, SpecSection] = {}
    for s in sections:
        if s.family and s.lead and s.family not in out:
            out[s.family] = s
    return out


def as_dict(s: SpecSection) -> dict:
    return asdict(s)
