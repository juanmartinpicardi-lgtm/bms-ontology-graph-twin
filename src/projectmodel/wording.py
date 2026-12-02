"""Small helpers for words the person reads (ux-review C7): a count with the right plural, and a name read off a
drawing in capitals put in normal case without breaking its acronyms ("DNA EXTRACTION ROOM" -> "DNA Extraction Room",
where str.title() gave "Dna Extraction Room")."""
from __future__ import annotations

import re

# Words that stay in capitals when a name in capitals is put in normal case.
ACRONYMS = {
    "AHU", "AV", "BAS", "BMS", "CCTV", "CRAC", "CRAH", "DDC", "DNA", "DOAS", "EF", "ERV", "FCU", "HRV", "HVAC", "ID",
    "IDF", "IT", "LAN", "MCC", "MDF", "MEP", "MER", "MRI", "OR", "PC", "PCR", "RFI", "RTU", "UPS", "US", "VAV", "VFD",
    "WC", "TV", "ICU", "EMS", "ADA", "HR", "QA", "QC", "AC", "DC", "IO", "NMR", "BSL", "EMR",
}
_SMALL = {"and", "of", "the", "to", "for", "in", "on", "at", "a", "an", "or", "with"}


def plural(n: int, word: str, many: str | None = None) -> str:
    """'1 room', '2 rooms'; `many` for an irregular plural ('1 entry', '3 entries')."""
    return f"{n} {word if n == 1 else (many or word + 's')}"


def _word(w: str, first: bool) -> str:
    core = re.sub(r"[^A-Za-z]", "", w)
    if not core or any(c.isdigit() for c in w) or core.upper() in ACRONYMS:
        return w  # a number, a tag (2B, B-12) or an acronym stays as written
    if not first and core.lower() in _SMALL:
        return w.lower()
    return w[:1].upper() + w[1:].lower()


def proper(name: str) -> str:
    """A name in normal case, only when it is all in capitals: a name already written with care keeps its case."""
    s = (name or "").strip()
    if not s or s != s.upper() or not re.search(r"[A-Z]", s):
        return s
    parts = re.split(r"(\s+|[-/])", s)
    out, first = [], True
    for p in parts:
        if not p or p.isspace() or p in "-/":
            out.append(p)
            continue
        out.append(_word(p, first))
        first = False
    return "".join(out)
