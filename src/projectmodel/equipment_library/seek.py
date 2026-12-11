"""library_seek: given a make and model, find the manufacturer's public documents, fetch them, sort them by type,
read the protocols and the point list with page citations, and file a proposed library entry for a person to approve.

Steps, cheapest first:
1. Where to look (rules): the manufacturer's sites in library/manufacturers.yaml; URLs a person gives; the site's
   sitemap, filtered by the model's words. Only those hosts are fetched, robots.txt is obeyed (fetch.py).
2. Fetch and sort (rules): each document's type from its title and first page (BACnet PICS, protocol guide, Modbus
   map, IOM manual, data sheet...).
3. Read (model, job `library_seek`): only the pages that hold point tables go to the model, with a short list of
   candidate Brick classes. The answer names pages and classes we gave; the check refuses objects that are not on
   the page they cite.
4. File: library/entries/<id>/ with status proposed, `proposed_by` naming the job, model and calls. A person approves
   it once; later projects reuse it at no model cost.
"""
from __future__ import annotations

import io
import re
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .catalog import DOC_TYPES, Document, Entry, Library, PointRow, slug, squash, write_entry
from .fetch import Fetcher, links

# Document type from its title and first page, first match wins.
DOC_RULES = [
    ("bacnet_pics", r"protocol implementation conformance|\bPICS\b"),
    ("modbus_map", r"modbus (register|memory) map|register map"),
    ("protocol_guide", r"protocol information|communication (instructions|manual|module)|integration (guide|manual)"
                       r"|bacnet|modbus"),
    ("controls_manual", r"controls? (manual|guide)|operation manual|controller"),
    ("iom_manual", r"installation,? operation|installation and operation|\bIOM\b|installation manual"),
    ("troubleshooting_guide", r"troubleshooting (guide|manual)|fault finding|alarm (codes?|guide)"),
    ("wiring_diagram", r"wiring diagram"),
    ("service_schedule", r"maintenance schedule|service schedule"),
    ("submittal", r"submittal"),
    ("data_sheet", r"data ?sheet|product data|specification sheet|catalog"),
]
# A document known by its title alone (a controller's data sheet, a link a person attaches): the kind of document
# first, since "controller" is in every controller document's title.
TITLE_RULES = [
    ("bacnet_pics", r"protocol implementation conformance|\bPICS\b"),
    ("modbus_map", r"modbus (register|memory) map|register map"),
    ("wiring_diagram", r"wiring (diagram|guide)|field wiring"),
    ("troubleshooting_guide", r"troubleshoot|fault (finding|codes?)|alarm (codes?|guide)|diagnostic"),
    ("service_schedule", r"(maintenance|service) (schedule|manual|instructions)"),
    ("submittal", r"submittal"),
    ("data_sheet", r"data ?sheet|product data|spec(ification)? sheet|catalog|brochure|technical data"),
    ("iom_manual", r"installation|\bIOM\b|operating instructions|owner'?s manual|user'?s? (manual|guide)|mounting"),
    ("protocol_guide", r"protocol|communication|integration|network|bacnet|modbus"),
    ("controls_manual", r"controls? (manual|guide)|operation|configuration|programming|application|controller"),
]
BACNET_OBJ = re.compile(r"\b(AI|AV|AO|BI|BV|BO|MSV|MSI|MSO|MV)\s?:?\s?\d{1,4}\b"  # av:100 too (Armstrong)
                        r"|\b(Analog|Binary|Multi-?State|(Positive)?Integer) ?(Input|Output|Value) \d{1,5}\b", re.I)
_LONG = {"AI": "Analog ?Input", "AO": "Analog ?Output", "AV": "Analog ?Value", "BI": "Binary ?Input",
         "BO": "Binary ?Output", "BV": "Binary ?Value", "MSI": "Multi-?State ?Input", "MSO": "Multi-?State ?Output",
         "MSV": "Multi-?State ?Value", "MI": "Multi-?State ?Input", "MO": "Multi-?State ?Output",
         "MV": "Multi-?State ?Value", "IV": "Integer ?Value", "PIV": "Positive ?Integer ?Value"}
MODBUS_REG = re.compile(r"\b[34]\d{4}\b|\b(holding|input) registers?\b", re.I)
GENERIC = ["Alarm", "Fault_Status", "Status", "Run_Status", "On_Off_Status", "Enable_Command", "Run_Enable_Command",
           "Start_Stop_Command", "Mode_Command", "Mode_Status", "Setpoint", "Temperature_Setpoint", "Current_Sensor",
           "Power_Sensor", "Pressure_Sensor", "Flow_Sensor", "Speed_Command", "Communication_Loss_Alarm",
           "Occupancy_Command", "Lead_Lag_Command", "Pressure_Setpoint"]
FAMILY_WORDS = {"chiller": ["Chilled_Water", "Condenser_Water"], "boiler": ["Hot_Water"], "pump": ["Pump", "Water"],
                "ahu": ["Air"], "rtu": ["Air"], "vav": ["Air_Flow", "Zone", "Damper"], "fcu": ["Zone", "Fan"],
                "split_system": ["Zone", "Fan"], "exhaust_fan": ["Fan", "Exhaust"]}
MAX_PAGES = 14


@dataclass
class SeekResult:
    entry: Entry | None
    documents: list[Document]
    pages_read: list[str]
    calls: list[int] = field(default_factory=list)
    cost_usd: float = 0.0
    latency_s: float = 0.0
    problems: list[str] = field(default_factory=list)

    def summary(self) -> dict:
        e = self.entry
        return {"entry": e.id if e else None, "status": e.status if e else None,
                "documents": [{"id": d.id, "type": d.type, "title": d.title, "url": d.url} for d in self.documents],
                "points": len(e.points) if e else 0, "protocols": [p["protocol"] for p in e.protocols] if e else [],
                "pages_read": self.pages_read, "calls": self.calls, "cost_usd": round(self.cost_usd, 4),
                "latency_s": round(self.latency_s, 1), "problems": self.problems}


# ---------------------------------------------------------------------- 1. where to look


def model_words(model: str) -> list[str]:
    """Search words for a model code: the code, its letter prefix (KHB285N -> KHB), its family form (AGZ008F -> AGZ)."""
    code = squash(model)
    words = [code]
    prefix = re.match(r"[A-Z]{2,}", code)
    if prefix:
        words.append(prefix.group())
    return list(dict.fromkeys(w for w in words if len(w) >= 2))


def find_documents(make: str, model: str, lib: Library, fetcher: Fetcher, urls: list[str] = ()) -> list[str]:
    """Candidate document URLs: the ones given, then the manufacturer's sitemap entries naming the model's words."""
    found = list(dict.fromkeys(urls))
    m = lib.manufacturer(make)
    if not m or len(found) >= 4:
        return found
    words = [w.lower() for w in model_words(model)]
    for site in m.sites:
        for base in (f"https://www.{site}", f"https://{site}"):
            try:
                _, body = fetcher.get(f"{base}/sitemap.xml")
            except Exception:  # noqa: BLE001  (no sitemap, refused, or offline: try the next)
                continue
            text = body.decode("utf-8", "replace")
            locs = re.findall(r"<loc>\s*([^<]+?)\s*</loc>", text)
            for loc in locs:
                low = loc.lower()
                if any(w in low for w in words) and (low.endswith(".pdf") or "document" in low or "literature" in low):
                    found.append(loc)
            break
    return list(dict.fromkeys(found))[:8]


def follow_pdf_links(page_url: str, html: str, model: str) -> list[str]:
    """PDF links on a product page whose link text or address names the model or a protocol."""
    words = [w.lower() for w in model_words(model)] + ["bacnet", "modbus", "pics", "protocol", "iom", "installation"]
    return [u for u, t in links(html, page_url) if u.lower().split("?")[0].endswith(".pdf")
            and any(w in (u + " " + t).lower() for w in words)]


# ---------------------------------------------------------------------- 2. fetch and sort


def pdf_pages(path: Path) -> list[str]:
    from .spec import page_texts  # read once, cached by the file's hash
    return page_texts(path)


def doc_type(title: str, first_page: str) -> str:
    text = f"{title}\n{first_page[:1500]}"
    return next((t for t, rx in DOC_RULES if re.search(rx, text, re.I)), "other")


def title_type(title: str) -> str:
    """A document's type from its title alone (no first page to read)."""
    return next((t for t, rx in TITLE_RULES if re.search(rx, title, re.I)), "other")


def doc_title(first_page: str, fallback: str) -> str:
    lines = [ln.strip() for ln in first_page.splitlines() if len(ln.strip()) > 3][:6]
    return " / ".join(lines[:3])[:160] or fallback


def point_pages(pages: list[str]) -> list[int]:
    """1-based pages that hold point tables. BACnet tables first: when a document has BACnet object tables, its
    Modbus register pages (the same points again) are left out."""
    bac = [i + 1 for i, t in enumerate(pages) if len(BACNET_OBJ.findall(t)) >= 6]
    if bac:
        return bac
    return [i + 1 for i, t in enumerate(pages) if len(MODBUS_REG.findall(t)) >= 6]


# ---------------------------------------------------------------------- 3. read


def candidate_classes(family: str | None, km) -> list[str]:
    tmpl = km.templates.get(family or "") if family else None
    out = [c for s in (tmpl.slots if tmpl else []) for c in s.classes]
    words = FAMILY_WORDS.get(family or "", [])
    out += [c for c in km.by_kind("point") if any(w in c for w in words)]
    out += GENERIC
    out += sorted(km.by_kind("point"))  # the knowledge model's point subset (about 100), never all of Brick
    return [c for c in dict.fromkeys(out) if c in km.classes][:150]


def check_seek(out: Any, values: dict) -> str | None:
    """The job's own check: pages and classes are ones we gave, objects are well formed and are on the page cited."""
    from .catalog import OBJECT
    pages: dict[str, str] = values["page_text"]
    cands = set(values["candidate_list"])
    bad_page = bad_obj = not_seen = 0
    for p in out["points"]:
        key = f"{p['document']} p{p['page']}"
        if key not in pages:
            bad_page += 1
            continue
        if not OBJECT.match(p["object"]):
            bad_obj += 1
        elif not _on_page(p["object"], p["name"], pages[key]):
            not_seen += 1
        if p["class"] is not None and p["class"] not in cands:
            return f"class {p['class']!r} is not a candidate"
    n = max(1, len(out["points"]))
    if bad_page:
        return f"{bad_page} points cite a page we did not give"
    if bad_obj > 0.05 * n:
        return f"{bad_obj} objects are not written like AI:3 or HR:40001"
    if not_seen > 0.15 * n:
        return f"{not_seen} of {n} points are not on the page they cite"
    for pr in out["protocols"]:
        if f"{pr['document']} p{pr['page']}" not in pages:
            return f"protocol {pr['protocol']} cites a page we did not give"
    return None


def _on_page(obj: str, name: str, text: str) -> bool:
    """The object (AI:9 as 'AI:9' or 'AI 9') or its name is on the page's text."""
    t = re.sub(r"\s+", " ", text)
    kind, num = obj.split(":")
    if re.search(rf"\b{kind}\s?:?\s?{num}\b", t, re.I):
        return True
    if kind in _LONG and re.search(rf"\b{_LONG[kind]} {num}\b", t, re.I):
        return True
    if kind in ("HR", "IR", "CO", "DI") and re.search(rf"\b{num}\b", t):
        return True
    return bool(name) and name.split()[0].lower() in t.lower()


def schema() -> dict:
    def obj(props, req=None):
        return {"type": "object", "properties": props, "required": req or list(props), "additionalProperties": False}
    return obj({
        "model_family": {"type": "string"},
        "model_codes": {"type": "array", "items": {"type": "string"}},
        "protocols": {"type": "array", "items": obj({
            "protocol": {"type": "string", "enum": ["bacnet_ip", "bacnet_mstp", "modbus_rtu", "modbus_tcp", "lonworks",
                                                    "n2"]},
            "how": {"type": "string", "enum": ["native", "option_card", "gateway"]},
            "document": {"type": "string"}, "page": {"type": "integer"}, "quote": {"type": "string"}})},
        "vendor_id": {"type": ["integer", "null"]},
        "points": {"type": "array", "items": obj({
            "name": {"type": "string"}, "object": {"type": "string"},
            "protocol": {"type": "string", "enum": ["bacnet", "modbus"]}, "units": {"type": "string"},
            "access": {"type": "string", "enum": ["R", "W", "RW"]}, "description": {"type": "string"},
            "document": {"type": "string"}, "page": {"type": "integer"},
            "class": {"type": ["string", "null"]}, "confidence": {"type": "number"}})},
        "notes": {"type": "string"},
    })


SCHEMA = schema()


# ---------------------------------------------------------------------- the job


def seek(make: str, model: str, lib: Library, *, family: str | None = None, urls: list[str] = (),
         fetcher: Fetcher | None = None, router=None, store=None, km=None, entry_id: str | None = None,
         seen_in: list[dict] = (), write: bool = True) -> SeekResult:
    """Find, fetch, sort and read a make and model's public documents into a proposed entry (written to library/
    when `write`). Raises nothing for a missing document: the result lists its problems."""
    if km is None:
        from .catalog import _km
        km = _km()
    m = lib.manufacturer(make)
    problems: list[str] = []
    if not m:
        return SeekResult(None, [], [], problems=[f"{make!r} is not a manufacturer the library knows"])
    eid = entry_id or slug(m.name, model_words(model)[-1])
    fetcher = fetcher or Fetcher({h for x in lib.manufacturers for h in x.sites})
    found = find_documents(m.name, model, lib, fetcher, list(urls))
    docs: list[Document] = []
    texts: dict[str, list[str]] = {}
    for i, url in enumerate(found, 1):
        try:
            got = fetcher.download(url, eid)
        except Exception as e:  # noqa: BLE001
            problems.append(f"{url}: {e}")
            continue
        if not got.path.name.lower().endswith(".pdf") and "pdf" not in got.content_type:
            html = got.path.read_text("utf-8", "replace")
            found += [u for u in follow_pdf_links(url, html, model) if u not in found][:4]
            continue
        try:
            pages = pdf_pages(got.path)
        except Exception as e:  # noqa: BLE001
            problems.append(f"{url}: not a readable PDF ({e})")
            continue
        did = f"d{len(docs) + 1}"
        title = doc_title(pages[0] if pages else "", got.path.name)
        docs.append(Document(did, doc_type(title, pages[0] if pages else ""), title, url, got.fetched,
                             _version(pages[0] if pages else ""), "Manufacturer's public document; stored for reading "
                             "only (plan §2.4)", len(pages), str(got.path.relative_to(lib.root.parent))
                             if got.path.is_relative_to(lib.root.parent) else str(got.path), got.gcs_path, got.sha256))
        texts[did] = pages
    if not docs:
        return SeekResult(None, [], [], problems=problems + ["no document found: give a URL"])
    out, res, page_text = read_pages(m.name, model, family, docs, texts, km, router=router, store=store)
    points = point_rows(out)
    points = _dedupe(points)
    fam = family or next((f for f in lib.families if f in (m.families or [])), "chiller")
    info = lib.families.get(fam, {})
    entry = Entry(eid, "model", m.name, fam, out["model_family"], info.get("brick_class", "Equipment"),
                  info.get("template"), out["model_codes"] or [squash(model)], {},
                  [{"protocol": p["protocol"], "how": p["how"], "document": p["document"], "page": p["page"],
                    "quote": p["quote"][:200]} for p in out["protocols"]],
                  out["vendor_id"] or m.bacnet_vendor_id, "proposed", None,
                  {"method": "llm", "job": "library_seek", "model": res.model,
                   "calls": [a["call"] for a in res.attempts if a["call"]], "date": time.strftime("%Y-%m-%d"),
                   "cost_usd": round(res.cost_usd, 4)},
                  list(seen_in), out["notes"], docs, points, {})
    if not any(entry.matches(model) for _ in [0]):
        entry.model_codes.append(squash(model))
    if write:
        write_entry(entry, lib.root)
    return SeekResult(entry, docs, list(page_text), [a["call"] for a in res.attempts if a["call"]], res.cost_usd,
                      res.latency_s, problems)


def pick_pages(docs: list[Document], texts: dict[str, list[str]]) -> dict[str, str]:
    """The pages the model reads, by rule: point-table pages (protocol documents first), then up to three early pages
    that name a protocol. Keyed "d1 p17"."""
    order = sorted(docs, key=lambda d: DOC_TYPES.index(d.type) if d.type in DOC_TYPES else 99)
    pick: list[tuple[str, int]] = []
    for d in sorted(order, key=lambda d: d.type not in ("protocol_guide", "bacnet_pics", "modbus_map")):
        pick += [(d.id, p) for p in point_pages(texts[d.id])]
    pick = pick[:MAX_PAGES]
    page_text = {f"{d} p{p}": texts[d][p - 1] for d, p in pick}
    proto_pages = [(d.id, p) for d in docs for p in range(1, min(len(texts[d.id]), 8) + 1)
                   if re.search(r"BACnet|Modbus|LonWorks|N2", texts[d.id][p - 1]) and (d.id, p) not in pick][:3]
    page_text.update({f"{d} p{p}": texts[d][p - 1] for d, p in proto_pages})
    return page_text


def call_store(store=None):
    """Where model calls are logged (ai/calls.py), under project "library": the app's store when there is one, else
    the library's own (never create an empty app store)."""
    if store is not None:
        return store
    from ..db.store import Store
    from .catalog import ROOT
    app = ROOT / "data" / "kg.sqlite"
    return Store(app if app.exists() else ROOT / "data" / "library" / "calls.sqlite")


def read_pages(make: str, model: str, family: str | None, docs: list[Document], texts: dict[str, list[str]], km,
               router=None, store=None):
    """Job `library_seek` on the pages `pick_pages` chooses: (output, job result, the pages sent). Every call is
    logged by the router."""
    from ..ai.jobs import JobResult, run_job
    page_text = pick_pages(docs, texts)
    cands = candidate_classes(family, km)
    outs, results = [], []
    for part in _batches(page_text):
        values = {"make": make, "model": model, "family": family or "unknown",
                  "candidates": "\n".join(cands),
                  "pages": "\n\n".join(f"[{k}]\n{v}" for k, v in part.items()),
                  "candidate_list": cands, "page_text": part}
        res = run_job("library_seek", values, router=router, store=call_store(store), project="library")
        outs.append(res.output)
        results.append(res)
    if len(results) == 1:
        return results[0].output, results[0], page_text
    first = outs[0]
    out = {**first, "points": [p for o in outs for p in o["points"]],
           "protocols": [p for o in outs for p in o["protocols"]],
           "notes": " ".join(dict.fromkeys(o["notes"] for o in outs if o.get("notes")))}
    res = JobResult("library_seek", out, results[-1].model, [a for r in results for a in r.attempts],
                    round(sum(r.cost_usd for r in results), 6), round(sum(r.latency_s for r in results), 3))
    return out, res, page_text


BATCH_OBJECTS = 60  # a model reading more objects than this in one answer leaves rows out (Carel: 40 of about 226)


def _batches(page_text: dict[str, str]) -> list[dict[str, str]]:
    """One call for a short point table; one call per table page when the tables are long (the other pages, which
    name the protocols, go with the first)."""
    count = {k: len(BACNET_OBJ.findall(v)) or len(MODBUS_REG.findall(v)) for k, v in page_text.items()}
    tables = [k for k, n in count.items() if n >= 6]
    if sum(count[k] for k in tables) <= BATCH_OBJECTS or len(tables) < 2:
        return [page_text]
    rest = {k: v for k, v in page_text.items() if k not in tables}
    return [{k: page_text[k], **(rest if i == 0 else {})} for i, k in enumerate(tables)]


def point_rows(out: dict) -> list[PointRow]:
    """The answer's rows as point rows; a row whose object is not one the library knows (AI:3, HR:40001) is left out
    rather than filed broken."""
    from .catalog import OBJECT
    return _dedupe([PointRow(p["name"], p["object"].replace(" ", ""), p["protocol"], p["class"], p["units"],
                             p["access"], p["description"], p["document"], p["page"], round(float(p["confidence"]), 3))
                    for p in out["points"] if OBJECT.match(p["object"].replace(" ", ""))])


def _dedupe(points: list[PointRow]) -> list[PointRow]:
    seen, out = set(), []
    for p in points:
        if (p.protocol, p.object) not in seen:
            seen.add((p.protocol, p.object))
            out.append(p)
    return out


def _version(first_page: str) -> str:
    m = re.search(r"\b(Rev(?:ision)?\.?\s*[A-Z0-9]+|ED\s?\d{4,5}-\d+|Form\s+[\d.]+-[A-Z0-9]+)\b", first_page, re.I)
    return m.group(1) if m else ""


__all__ = ["seek", "SCHEMA", "check_seek", "SeekResult", "io"]
