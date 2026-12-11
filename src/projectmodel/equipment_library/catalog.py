"""The equipment library on disk (library/ in git): load it, check it against the knowledge model, find an entry for a
make and model, and write a proposed entry.

    library/
      manufacturers.yaml      names, aliases, BACnet vendor ids, the sites library_seek may read
      families.yaml           equipment families: Brick class, template, schedule words, spec sections
      references.yaml         ASHRAE, BACnet, Brick, Haystack...: the reference and our notes only
      entries/<id>/
        entry.yaml            manufacturer, model family, model codes, class and template, protocols, status
        documents.yaml        each document: type, URL, date fetched, version, licence note, local and bucket path
        points.yaml           the point list template: BACnet object or Modbus register, Brick class, units, page
        variant.yaml          what the 3D builder needs: shape, fans, compressors, coils

An entry is `proposed` until a person approves it (`approved_by`), representative ones too. Representative entries
(kind: representative) stand in for a family when no make or model is known: built by rule from the knowledge model's
template, usable while proposed, but shown as unconfirmed until a person approves them.
Every fact in a point list keeps the document and page it was read from.
"""
from __future__ import annotations

import fnmatch
import functools
import re
from dataclasses import dataclass, field
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[3]
LIBRARY_DIR = ROOT / "library"

KINDS = ("model", "representative")
STATUSES = ("proposed", "approved", "rejected")
PROTOCOLS = ("bacnet_ip", "bacnet_mstp", "modbus_rtu", "modbus_tcp", "lonworks", "n2", "gateway", "none")
PROTOCOL_HOW = ("native", "option_card", "gateway", "not_available")
DOC_TYPES = ("data_sheet", "iom_manual", "controls_manual", "protocol_guide", "bacnet_pics", "modbus_map",
             "wiring_diagram", "service_schedule", "troubleshooting_guide", "submittal", "spec_sheet", "other")
OBJECT = re.compile(r"^(AI|AO|AV|BI|BO|BV|MI|MO|MV|MSI|MSO|MSV|CSV|IV|PIV|LAV|DEV):\d+$|^(IR|HR|CO|DI):\d+$")
ACCESS = ("R", "W", "RW")


@dataclass
class Document:
    id: str
    type: str
    title: str
    url: str = ""
    fetched: str = ""
    version: str = ""
    licence: str = ""
    pages: int | None = None
    local_path: str = ""          # data/library/oem/<entry>/<file>, git-ignored
    gcs_path: str = ""            # where it will live in our Cloud Storage bucket
    sha256: str = ""
    method: str = ""              # how the document got here when not by library_seek: human (a person attached it),
    added_by: str = ""            # llm (a web search found the link), with who and when
    note: str = ""                # what a reader should know: "link only, not read yet", "covers the whole series"
    sections: list = field(default_factory=list)  # other slots this read document fills, by rule (sections.py):
                                                   # [{slot, pages, why, method}], e.g. an IOM's wiring diagrams


@dataclass
class PointRow:
    name: str                     # as the document writes it
    object: str                   # BACnet AI:3 / AV:12, or Modbus IR:5 / HR:40001 (type:address)
    protocol: str                 # bacnet | modbus
    cls: str | None               # Brick class from the knowledge model, or None when no candidate fits
    units: str = ""
    access: str = "R"
    description: str = ""
    document: str = ""            # Document.id
    page: int | None = None       # 1-based page of that document
    confidence: float = 1.0
    io: str = ""                  # for D3: AI/AO/BI/BO/network


@dataclass
class Entry:
    id: str
    kind: str
    manufacturer: str
    family: str                   # our family (families.yaml)
    model_family: str             # the manufacturer's product name
    brick_class: str
    template: str | None = None
    model_codes: list[str] = field(default_factory=list)   # patterns, '*' wildcard, matched without spaces/dashes
    capacity: dict = field(default_factory=dict)
    protocols: list[dict] = field(default_factory=list)    # {protocol, how, document, page}
    bacnet_vendor_id: int | None = None
    status: str = "proposed"
    approved_by: str | None = None
    proposed_by: dict = field(default_factory=dict)        # {method, job, date, calls}
    seen_in: list[dict] = field(default_factory=list)      # {project, unit, file, page}
    notes: str = ""
    documents: list[Document] = field(default_factory=list)
    points: list[PointRow] = field(default_factory=list)
    variant: dict = field(default_factory=dict)
    path: Path | None = None

    @property
    def approved(self) -> bool:
        return self.status == "approved"

    @property
    def has_point_list(self) -> bool:
        return any(p.protocol in ("bacnet", "modbus") for p in self.points)

    def matches(self, model: str) -> bool:
        code = squash(model)
        return bool(code) and any(fnmatch.fnmatchcase(code, squash(p)) for p in self.model_codes)


@dataclass
class Manufacturer:
    name: str
    aliases: list[str]
    sites: list[str]
    families: list[str]
    bacnet_vendor_id: int | None = None
    note: str = ""


@dataclass
class Library:
    manufacturers: list[Manufacturer]
    families: dict[str, dict]
    references: list[dict]
    entries: dict[str, Entry]
    root: Path = LIBRARY_DIR

    # ------------------------------------------------------------------ lookups

    def manufacturer(self, text: str | None) -> Manufacturer | None:
        """The manufacturer a document's words name ("BELL & GOSSET", "Daikin"), or None."""
        if not text:
            return None
        t = " ".join(text.upper().replace(",", " ").split())
        for m in self.manufacturers:
            if t == m.name.upper() or t in m.aliases:
                return m
        return None

    def manufacturer_prefix(self, text: str) -> tuple[Manufacturer | None, str]:
        """(manufacturer, the rest) when `text` starts with a known name ("LOCHINVAR KHB285N" -> Lochinvar, KHB285N)."""
        t = " ".join(text.upper().split())
        best = None
        for m in self.manufacturers:
            for a in [m.name.upper(), *m.aliases]:
                if (t == a or t.startswith(a + " ")) and (best is None or len(a) > len(best[1])):
                    best = (m, a)
        if not best:
            return None, text
        return best[0], text.strip()[len(best[1]):].strip()

    def by_vendor_id(self, vendor_id: int | None) -> Manufacturer | None:
        return next((m for m in self.manufacturers if vendor_id is not None and m.bacnet_vendor_id == vendor_id), None)

    def find(self, manufacturer: str | None, model: str | None) -> Entry | None:
        """The model entry for this make and model: same manufacturer, a model code that matches. Approved first."""
        m = self.manufacturer(manufacturer)
        if not m or not model:
            return None
        hits = [e for e in self.entries.values()
                if e.kind == "model" and e.status != "rejected" and e.manufacturer == m.name and e.matches(model)]
        return min(hits, key=lambda e: (not e.approved, -max((len(p) for p in e.model_codes), default=0)), default=None)

    def make_only(self, manufacturer: str | None, family: str | None) -> Entry | None:
        """A proposal that names only a make for a family ("Temtrol air handler, model to confirm")."""
        m = self.manufacturer(manufacturer)
        return next((e for e in self.entries.values() if m and e.kind == "model" and not e.model_codes
                     and e.manufacturer == m.name and e.family == family and e.status != "rejected"), None)

    def representative(self, family: str | None) -> Entry | None:
        """The family's stand-in: approved first, else the one still waiting for a person; never a rejected one."""
        reps = [e for e in self.entries.values()
                if e.kind == "representative" and e.family == family and e.status != "rejected"]
        return min(reps, key=lambda e: not e.approved, default=None)

    def family_of_title(self, title: str) -> str | None:
        """The family a schedule title names: the longest matching word wins ("FAN COIL" over "FAN")."""
        t = f" {' '.join(title.upper().split())} "
        best = None
        for fam, info in self.families.items():
            for w in info.get("schedule_words", []):
                if f" {w} " in t or t.strip().startswith(w):
                    if best is None or len(w) > len(best[1]):
                        best = (fam, w)
        return best[0] if best else None

    def family_of_section(self, number: str) -> str | None:
        """The family a specification section is about (MasterFormat number, prefixes match: 236423 -> chiller)."""
        n = re.sub(r"[^\d.]", "", number)
        best = None
        for fam, info in self.families.items():
            for s in info.get("spec_sections", []):
                if n.startswith(s) and (best is None or len(s) > len(best[1])):
                    best = (fam, s)
        return best[0] if best else None

    def is_unit_family(self, family: str | None) -> bool:
        return bool(family) and self.families.get(family, {}).get("unit", True)

    def candidates(self, family: str | None) -> list[str]:
        """Manufacturers the library knows for a family, for a representative model's list when the spec gives none."""
        return [m.name for m in self.manufacturers if family in m.families]

    def point_templates(self) -> list[Entry]:
        """Entries whose BACnet or Modbus point list can feed binding and the point schedule."""
        return [e for e in self.entries.values() if e.kind == "model" and e.has_point_list and e.status != "rejected"]


def squash(code: str | None) -> str:
    return re.sub(r"[\s\-_/.]", "", (code or "").upper())


# ---------------------------------------------------------------------- loading


class LibraryError(ValueError):
    def __init__(self, problems: list[str]):
        super().__init__("equipment library has problems:\n  " + "\n  ".join(problems))
        self.problems = problems


def _yaml(path: Path) -> dict:
    return yaml.safe_load(path.read_text()) or {} if path.exists() else {}


def load_entry(folder: Path) -> Entry:
    e = _yaml(folder / "entry.yaml")
    docs = [Document(**d) for d in _yaml(folder / "documents.yaml").get("documents", [])]
    pts = _yaml(folder / "points.yaml")
    rows = [PointRow(**{("cls" if k == "class" else k): v for k, v in p.items()}) for p in pts.get("points", [])]
    return Entry(**{k: v for k, v in e.items() if k in Entry.__dataclass_fields__},
                 documents=docs, points=rows, variant=_yaml(folder / "variant.yaml"), path=folder)


def load_library(root: Path = LIBRARY_DIR, km=None, validate: bool = True) -> Library:
    """Read library/. With `validate` (the default), raise LibraryError listing every problem; `km` is the knowledge
    model to check classes and templates against (loaded when not given)."""
    mans = [Manufacturer(**m) for m in _yaml(root / "manufacturers.yaml").get("manufacturers", [])]
    fams = _yaml(root / "families.yaml").get("families", {})
    refs = _yaml(root / "references.yaml").get("references", [])
    entries = {}
    for folder in sorted(p for p in (root / "entries").glob("*") if p.is_dir()):
        entries[folder.name] = load_entry(folder)
    lib = Library(mans, fams, refs, entries, root)
    if validate:
        problems = check(lib, km)
        if problems:
            raise LibraryError(problems)
    return lib


@functools.cache
def _km():
    from ..knowledge_model import load_knowledge_model
    return load_knowledge_model()


def check(lib: Library, km=None) -> list[str]:
    """Every problem in the library, checked against the knowledge model: classes, templates, vocabularies, document
    and page citations, approvals."""
    km = km or _km()
    out: list[str] = []
    names = set()
    for m in lib.manufacturers:
        if m.name in names:
            out.append(f"manufacturers: {m.name} twice")
        names.add(m.name)
        if any(a != a.upper() for a in m.aliases):
            out.append(f"manufacturers: {m.name}: aliases are written in upper case")
        for f in m.families:
            if f not in lib.families:
                out.append(f"manufacturers: {m.name}: unknown family {f!r}")
        if m.bacnet_vendor_id is not None and not isinstance(m.bacnet_vendor_id, int):
            out.append(f"manufacturers: {m.name}: bacnet_vendor_id must be a number")
    for fam, info in lib.families.items():
        if info.get("brick_class") not in km.classes:
            out.append(f"families: {fam}: {info.get('brick_class')!r} is not a knowledge-model class")
        if info.get("template") and info["template"] not in km.templates:
            out.append(f"families: {fam}: no template {info['template']!r}")
    for r in lib.references:
        for k in ("id", "title", "publisher", "kind", "access", "notes"):
            if not r.get(k):
                out.append(f"references: {r.get('id', '?')}: missing {k}")
        if r.get("access") not in ("paid", "open"):
            out.append(f"references: {r.get('id')}: access is paid or open")
        if r.get("access") == "paid" and (r.get("text") or r.get("local_path")):
            out.append(f"references: {r.get('id')}: a paid document keeps the reference and our notes, not its text")
    for eid, e in lib.entries.items():
        out += [f"entries/{eid}: {p}" for p in _check_entry(e, eid, lib, km)]
    return out


def _check_entry(e: Entry, eid: str, lib: Library, km) -> list[str]:
    out = []
    if e.id != eid:
        out.append(f"id {e.id!r} differs from the folder name")
    if e.kind not in KINDS:
        out.append(f"kind {e.kind!r} not in {KINDS}")
    if e.status not in STATUSES:
        out.append(f"status {e.status!r} not in {STATUSES}")
    if e.status == "approved" and not e.approved_by:
        out.append("approved but no approved_by")
    elif e.status == "approved" and str(e.approved_by).lower().startswith("rule"):
        out.append("approved by a rule: a person approves an entry, representative ones too")
    if e.family not in lib.families:
        out.append(f"unknown family {e.family!r}")
    info = km.classes.get(e.brick_class)
    if not info:
        out.append(f"{e.brick_class!r} is not a knowledge-model class")
    elif info.kind != "equipment":
        out.append(f"{e.brick_class!r} is a {info.kind} class, not equipment")
    if e.template and e.template not in km.templates:
        out.append(f"no template {e.template!r}")
    if e.kind == "model":
        if not lib.manufacturer(e.manufacturer):
            out.append(f"manufacturer {e.manufacturer!r} is not in manufacturers.yaml")
        if not e.model_codes and e.status == "approved":  # a rejected make-only proposal is fine
            out.append("an approved model entry needs model_codes (a proposal may name only the make)")
    elif e.model_codes:
        out.append("a representative entry has no model codes")
    docs = {d.id: d for d in e.documents}
    if len(docs) != len(e.documents):
        out.append("two documents with one id")
    for d in e.documents:
        if d.type not in DOC_TYPES:
            out.append(f"document {d.id}: type {d.type!r} not in {DOC_TYPES}")
        if d.url and not d.url.startswith(("http://", "https://")):
            out.append(f"document {d.id}: url is not a web address")
    for p in e.protocols:
        if p.get("protocol") not in PROTOCOLS:
            out.append(f"protocol {p.get('protocol')!r} not in {PROTOCOLS}")
        if p.get("how") not in PROTOCOL_HOW:
            out.append(f"protocol {p.get('protocol')}: how {p.get('how')!r} not in {PROTOCOL_HOW}")
        if e.kind == "model" and p.get("document") not in docs:
            out.append(f"protocol {p.get('protocol')}: cites no document of the entry")
    seen = set()
    for p in e.points:
        where = f"point {p.name!r}"
        if p.protocol in ("bacnet", "modbus"):
            if not OBJECT.match(p.object or ""):
                out.append(f"{where}: object {p.object!r} is not like AI:3 or HR:40001")
            if (p.protocol, p.object) in seen:
                out.append(f"{where}: object {p.object} twice")
            seen.add((p.protocol, p.object))
            if p.document not in docs:
                out.append(f"{where}: cites no document of the entry")
            elif not isinstance(p.page, int) or p.page < 1 or (docs[p.document].pages and p.page > docs[p.document].pages):
                out.append(f"{where}: page {p.page!r} is not a page of {p.document}")
        elif p.protocol != "template":
            out.append(f"{where}: protocol {p.protocol!r} is bacnet, modbus or template")
        if p.cls is not None:
            ci = km.classes.get(p.cls)
            if not ci:
                out.append(f"{where}: {p.cls!r} is not a knowledge-model class")
            elif ci.kind != "point":
                out.append(f"{where}: {p.cls!r} is not a point class")
        if p.access not in ACCESS:
            out.append(f"{where}: access {p.access!r} not in {ACCESS}")
        if not 0 <= p.confidence <= 1:
            out.append(f"{where}: confidence must be between 0 and 1")
    return out


# ---------------------------------------------------------------------- writing


def _dump(path: Path, data: dict) -> None:
    path.write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True, width=120))


def write_entry(e: Entry, root: Path = LIBRARY_DIR) -> Path:
    """Write an entry's four files under library/entries/<id>/ (replacing what was there)."""
    folder = root / "entries" / e.id
    folder.mkdir(parents=True, exist_ok=True)
    head = {k: getattr(e, k) for k in ("id", "kind", "manufacturer", "family", "model_family", "brick_class",
                                        "template", "model_codes", "capacity", "protocols", "bacnet_vendor_id",
                                        "status", "approved_by", "proposed_by", "seen_in", "notes")}
    _dump(folder / "entry.yaml", head)
    _dump(folder / "documents.yaml", {"documents": [{k: v for k, v in vars(d).items() if v not in ("", None, [])}
                                                    for d in e.documents]})
    _dump(folder / "points.yaml", {"points": [
        {("class" if k == "cls" else k): v for k, v in vars(p).items() if v not in ("", None) or k in ("name", "object", "protocol", "cls")}
        for p in e.points]})
    _dump(folder / "variant.yaml", e.variant or {})
    e.path = folder
    return folder


def slug(*parts: str) -> str:
    return re.sub(r"-+", "-", re.sub(r"[^a-z0-9]+", "-", " ".join(p for p in parts if p).lower())).strip("-")
