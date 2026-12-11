"""Fixes: a library entry's alarms and fault finding, read from its service and troubleshooting documents.

Rules first, the model only on the pages they pick:
1. Documents (rule): the entry's read documents in the Service and troubleshooting slot (by type, or by a section
   sections.py found in an installation manual), then its other read manuals.
2. Pages (rule): pages with a troubleshooting heading, or with the words of a fault table (cause, remedy, corrective
   action...), never a table of contents. At most MAX_PAGES, best first. The codes printed at the start of a line on
   those pages (E01, F3, Code 12) are listed by rule too.
3. Read (model, job `library_fixes`): those pages only, with a short list of fault categories and the codes the rule
   saw. One row per alarm, fault code or symptom: what it means, its causes, what to check or do, and the document
   and page. The check refuses a row on a page we did not give, a category not on the list, and rows whose code or
   words are not on the page they cite.
4. File: library/entries/<id>/fixes.yaml, status proposed, with the job, model, calls, date and the pages read. A
   person confirms it on the Fixes tab.

An entry with no such document, or whose documents have no fault-finding page, gets `missing(...)`: what is missing
and which documents were searched. Nothing is invented.
"""
from __future__ import annotations

import re
import time
from pathlib import Path

import yaml

from .catalog import LIBRARY_DIR, ROOT, Entry, load_entry
from .sections import HEADINGS, headings, is_contents
from .workspace import SLOT_OF

FILE = "fixes.yaml"
MAX_PAGES = 16
CATEGORIES = {
    "flame_ignition": "Flame and ignition", "temperature_limit": "Temperature limit", "water_flow": "Water flow",
    "pressure": "Pressure", "refrigerant": "Refrigerant circuit", "airflow": "Airflow and filters",
    "sensor": "Sensor or probe", "electrical": "Power and electrical", "motor_drive": "Motor, fan, pump or drive",
    "communication": "Communication", "controls": "Controls and settings", "water_quality": "Water, drain and "
    "condensate", "mechanical": "Mechanical (noise, vibration, leaks)", "other": "Other",
}
FAULT_WORDS = re.compile(r"\b(possible causes?|probable causes?|corrective actions?|remed(y|ies)|solution|symptoms?"
                         r"|fault|alarm|error|lockout|trip(ped)?|check (the|that|for)|reset|troubleshoot\w*)\b", re.I)
CODE = re.compile(r"^\s*((?:[A-Z]{1,3}[ -]?\d{1,3}[A-Z]?)|(?:(?:Code|Fault|Alarm|Error)\s*#?\s*\d{1,3}))\b"
                  r"(?=\s+\S+\s+\S+)", re.M)
NOT_CODES = re.compile(r"^(UL|CSA|NEC|NFPA|ASME|ANSI|AHRI|ASHRAE|ISO|EN|IEC|R|PN|DN|NPT|PSI|VAC|VDC|HZ|GPM|CFM|FIG|"
                       r"PAGE|NO|REV|SEC|STEP|TABLE|ITEM)\b", re.I)


# ---------------------------------------------------------------------- rules


def service_documents(e: Entry) -> list:
    """The entry's read documents that may hold fault finding, service slot first."""
    def rank(d) -> int:
        if SLOT_OF.get(d.type) == "service":
            return 0
        if any(s.get("slot") == "service" for s in d.sections or []):
            return 1
        if d.type in ("iom_manual", "controls_manual", "protocol_guide"):
            return 2
        return 3
    read = [d for d in e.documents if d.fetched and (d.pages or d.sha256) and d.local_path]
    return sorted((d for d in read if rank(d) < 3), key=rank)


def page_score(text: str) -> int:
    """How much a page looks like fault finding: a troubleshooting heading counts 3, each fault word 1, each line
    that starts with a code 1 (capped)."""
    if is_contents(text):
        return 0
    score = 3 * bool(headings(text, HEADINGS["service"]))
    score += min(6, len({m.group(0).lower() for m in FAULT_WORDS.finditer(text)}))
    score += min(4, len(codes(text)))
    return score


def codes(text: str) -> list[str]:
    """Codes printed at the start of a line ("E01 Low water", "Code 12 ..."), by rule."""
    out = []
    for m in CODE.finditer(text):
        c = re.sub(r"\s+", " ", m.group(1)).strip()
        if not NOT_CODES.match(c) and c not in out:
            out.append(c)
    return out


def pick_pages(docs: list, texts: dict[str, list[str]]) -> list[tuple[str, int, int]]:
    """(document id, 1-based page, score) of the pages to read, best first, at most MAX_PAGES. A page needs a
    heading, or at least four fault words and codes together."""
    found = []
    for d in docs:
        for i, t in enumerate(texts.get(d.id, []), 1):
            s = page_score(t)
            if s >= 4 or (s >= 3 and headings(t, HEADINGS["service"])):
                found.append((d.id, i, s))
    found.sort(key=lambda x: -x[2])
    return found[:MAX_PAGES]


# ---------------------------------------------------------------------- the job's schema and check


def schema() -> dict:
    def obj(props, req=None):
        return {"type": "object", "properties": props, "required": req or list(props), "additionalProperties": False}
    return obj({
        "fixes": {"type": "array", "items": obj({
            "code": {"type": "string", "description": "The code or display message as printed, or '' when none."},
            "name": {"type": "string", "description": "The alarm, fault or symptom as the page words it."},
            "kind": {"type": "string", "enum": ["alarm", "symptom"]},
            "category": {"type": "string", "enum": list(CATEGORIES)},
            "meaning": {"type": "string"},
            "causes": {"type": "array", "items": {"type": "string"}},
            "actions": {"type": "array", "items": {"type": "string"}},
            "resets": {"type": "string", "enum": ["automatic", "manual", "not_stated"]},
            "document": {"type": "string"}, "page": {"type": "integer"},
            "confidence": {"type": "number"}})},
        "notes": {"type": "string"},
    })


SCHEMA = schema()


def _flat(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (s or "").lower()).strip()


def on_page(row: dict, text: str) -> bool:
    """The row's code, or two of its name's words, are on the page it cites."""
    t = _flat(text)
    code = _flat(row.get("code", ""))
    if code and (f" {code} " in f" {t} " or code.replace(" ", "") in t.replace(" ", "")):
        return True
    words = [w for w in _flat(row.get("name", "")).split() if len(w) > 3]
    hits = sum(1 for w in words if w in t)
    return hits >= min(2, len(words)) and hits > 0


def check_fixes(out, values: dict) -> str | None:
    pages: dict[str, str] = values["page_text"]
    rows = out["fixes"]
    not_seen = 0
    for r in rows:
        key = f"{r['document']} p{r['page']}"
        if key not in pages:
            return f"a row cites {key}, a page we did not give"
        if r["category"] not in CATEGORIES:
            return f"category {r['category']!r} is not on the list"
        if not 0 <= r["confidence"] <= 1:
            return "confidence must be between 0 and 1"
        if not on_page(r, pages[key]):
            not_seen += 1
    if rows and not_seen > 0.15 * len(rows):
        return f"{not_seen} of {len(rows)} rows are not on the page they cite"
    return None


# ---------------------------------------------------------------------- the job


def values_for(e: Entry, docs: list, texts: dict[str, list[str]], picked: list[tuple[str, int, int]]) -> dict:
    page_text = {f"{d} p{p}": texts[d][p - 1] for d, p, _ in picked}
    seen = sorted({c for d, p, _ in picked for c in codes(texts[d][p - 1])})
    return {"make": e.manufacturer, "model": ", ".join(e.model_codes) or e.model_family, "family": e.family,
            "categories": "\n".join(f"{k}: {v}" for k, v in CATEGORIES.items()),
            "codes": ", ".join(seen) or "(none: the pages may describe symptoms without codes)",
            "documents": "\n".join(f"{d.id}: {d.title}" for d in docs if any(x[0] == d.id for x in picked)),
            "pages": "\n\n".join(f"[{k}]\n{v}" for k, v in page_text.items()), "page_text": page_text}


def read(e: Entry, texts: dict[str, list[str]], *, router=None, store=None) -> dict | None:
    """Fault finding for an entry whose documents are read (texts: document id -> page texts). None when no page
    qualifies: the caller says what is missing."""
    from ..ai.jobs import run_job
    from .seek import call_store
    docs = [d for d in service_documents(e) if d.id in texts]
    picked = pick_pages(docs, texts)
    if not picked:
        return None
    values = values_for(e, docs, texts, picked)
    res = run_job("library_fixes", values, router=router, store=call_store(store), project="library")
    titles = {d.id: d.title for d in docs}
    rows = []
    for r in res.output["fixes"]:
        rows.append({**r, "code": r["code"].strip(), "confidence": round(float(r["confidence"]), 3),
                     "on_page": on_page(r, values["page_text"][f"{r['document']} p{r['page']}"])})
    rows.sort(key=lambda r: (list(titles).index(r["document"]) if r["document"] in titles else 99, r["page"]))
    return {"entry": e.id, "status": "proposed", "approved_by": None,
            "read": {"method": "llm", "job": "library_fixes", "model": res.model, "date": time.strftime("%Y-%m-%d"),
                     "calls": [a["call"] for a in res.attempts if a["call"]], "cost_usd": round(res.cost_usd, 4),
                     "pages": [{"document": d, "page": p, "picked_by": "rule", "score": s} for d, p, s in picked]},
            "notes": res.output.get("notes", ""), "fixes": rows}


# ---------------------------------------------------------------------- stored, and what the page shows


def load(entry_id: str, root: Path = LIBRARY_DIR) -> dict | None:
    p = root / "entries" / entry_id / FILE
    return yaml.safe_load(p.read_text()) if p.exists() else None


def write(data: dict, root: Path = LIBRARY_DIR) -> Path:
    p = root / "entries" / data["entry"] / FILE
    p.write_text("# Alarms and fault finding read from this entry's documents (equipment_library/fixes.py). Every row "
                 "cites its document and page; a person confirms it.\n"
                 + yaml.safe_dump(data, sort_keys=False, allow_unicode=True, width=120))
    return p


def missing(e: Entry, searched: bool = False) -> dict:
    """What the Fixes tab says when there is nothing to show: which documents are missing, or which were searched."""
    service = [d for d in e.documents if SLOT_OF.get(d.type) == "service"]
    read = service_documents(e)
    if e.kind == "representative":
        return {"why": "stand_in", "text": "This is our stand-in for the family, not a make and model: it has no "
                "manufacturer's documents to read alarms from."}
    if e.kind == "model" and not e.model_codes:
        return {"why": "no_model", "text": "The schedule names the make only. Once a person confirms the model from "
                "the nameplate or the submittal, the library can find its manuals and read the alarms from them."}
    if not e.documents:
        return {"why": "no_documents", "text": "No document is filed for this model yet. Attach its service or "
                "installation manual on the Documents tab; the library reads the alarms from it."}
    others = [d for d in e.documents if d.fetched and d.sha256]
    if not read and others:
        return {"why": "no_manual", "text": "The library read this model's documents, but none is a service, "
                "installation or controls manual, where alarms are listed. Attach one on the Documents tab.",
                "documents": [f"{d.title} ({d.pages} pages)" if d.pages else d.title for d in others]}
    if not read:
        linked = [d.title for d in service] or [d.title for d in e.documents]
        return {"why": "not_read", "text": "The library holds only links for this model, not the documents "
                "themselves, so it has nothing to read alarms from yet.", "documents": linked}
    text = ("The library read these documents and found no alarm or fault-finding page in them."
            if searched else "The library has not read alarms from these documents yet.")
    return {"why": "no_fault_pages" if searched else "not_run", "text": text,
            "documents": [f"{d.title} ({d.pages} pages)" if d.pages else d.title for d in read]}


def view(entry_id: str, root: Path = LIBRARY_DIR) -> dict:
    """The Fixes tab's data: the rows with their document's title, address and page, or what is missing."""
    e = load_entry(root / "entries" / entry_id)
    data = load(entry_id, root)
    docs = {d.id: d for d in e.documents}
    if not data or not data.get("fixes"):
        return {"entry": entry_id, "fixes": [], "missing": missing(e, searched=bool(data)), "read": (data or {})
                .get("read"), "categories": CATEGORIES}
    rows = []
    for r in data["fixes"]:
        d = docs.get(r["document"])
        rows.append({**r, "category_label": CATEGORIES.get(r["category"], r["category"]),
                     "document_title": d.title if d else r["document"], "url": d.url if d else None,
                     "file": f"/api/library/entries/{entry_id}/documents/{d.id}/file" if d and d.local_path else None})
    return {"entry": entry_id, "fixes": rows, "missing": None, "read": data.get("read"), "status": data.get("status"),
            "approved_by": data.get("approved_by"), "notes": data.get("notes", ""), "categories": CATEGORIES}


def local_texts(e: Entry) -> dict[str, list[str]]:
    """Page texts of the entry's read documents that are on this disk."""
    from .seek import pdf_pages
    out = {}
    for d in e.documents:
        p = ROOT / d.local_path if d.local_path else None
        if p and p.exists() and p.read_bytes()[:5] == b"%PDF-":
            out[d.id] = pdf_pages(p)
    return out
