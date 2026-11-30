"""Controller profiles (knowledge_model/controllers/*.yaml): what a supervisory controller, field controller or I/O
module offers, each count citing the OEM document and page it is read from. D3 (the I/O plan) sizes controllers with
these: how many universal inputs, relays and analog outputs a unit's points need, and which modules give them.

    role         supervisory | field | io_module
    io           counts by kind: ui (universal input), uio (universal in or out), di, do (relay), ao, triac, si (sensor),
                 co (configurable output, analog or binary)
    expansion    modules or cards a controller takes, with their limits
    status       proposed until a person approves the profile
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import yaml

from .catalog import ROOT, LibraryError

DIR = ROOT / "knowledge_model" / "controllers"
ROLES = ("supervisory", "field", "io_module")
IO_KINDS = ("ui", "uio", "di", "do", "ao", "triac", "si", "co")  # co: configurable output (analog or binary, JCI)
ROLE_CLASS = {"supervisory": "Supervisory_Controller", "field": "Field_Controller", "io_module": "IO_Module"}


@dataclass
class ControllerProfile:
    id: str
    manufacturer: str
    model: str
    role: str
    brick_class: str
    io: dict[str, int]
    documents: dict[str, dict]
    raw: dict = field(default_factory=dict)
    status: str = "proposed"

    @property
    def points(self) -> int:
        return sum(self.io.values())

    def sources(self) -> list[dict]:
        """Every {document, page} the profile cites, with the document's URL."""
        out = []
        for k, v in self.raw.items():
            items = v if isinstance(v, list) else [v]
            for it in items:
                if isinstance(it, dict) and "document" in it:
                    d = self.documents.get(it["document"], {})
                    out.append({"field": k, "document": it["document"], "page": it.get("page"), "url": d.get("url")})
        return out


def load_controllers(folder: Path = DIR, km=None, validate: bool = True) -> dict[str, ControllerProfile]:
    profiles: dict[str, ControllerProfile] = {}
    problems: list[str] = []
    for path in sorted(folder.glob("*.yaml")):
        data = yaml.safe_load(path.read_text()) or {}
        docs = {d["id"]: d for d in data.get("documents", [])}
        for c in data.get("controllers", []):
            where = f"{path.name}: {c.get('id')}"
            p = ControllerProfile(c.get("id", ""), c.get("manufacturer", ""), c.get("model", ""), c.get("role", ""),
                                  c.get("brick_class", ""), dict(c.get("io") or {}), docs, c, c.get("status", "proposed"))
            if p.id in profiles:
                problems.append(f"{where}: duplicate id")
            profiles[p.id] = p
            if validate:
                problems += [f"{where}: {m}" for m in _check(p, km)]
    if validate:
        for p in profiles.values():
            for parent in p.raw.get("parents", []):
                if parent not in profiles:
                    problems.append(f"{p.id}: parent {parent!r} has no profile")
            for x in p.raw.get("expansion", []):
                if "module" in x and x["module"] not in profiles:
                    problems.append(f"{p.id}: expansion module {x['module']!r} has no profile")
    if problems:
        raise LibraryError(problems)
    return profiles


def _check(p: ControllerProfile, km) -> list[str]:
    out = []
    if not p.id or not p.manufacturer or not p.model:
        out.append("id, manufacturer and model are needed")
    if p.role not in ROLES:
        out.append(f"role {p.role!r} is not one of {ROLES}")
    elif p.brick_class != ROLE_CLASS[p.role]:
        out.append(f"a {p.role} controller is a {ROLE_CLASS[p.role]}, not {p.brick_class}")
    if km is not None and p.brick_class not in km.classes:
        out.append(f"class {p.brick_class!r} is not in the knowledge model")
    if p.status not in ("proposed", "approved"):
        out.append(f"status {p.status!r}")
    for k, n in p.io.items():
        if k not in IO_KINDS or not isinstance(n, int) or n < 0:
            out.append(f"io {k}: {n!r}")
    if p.role == "io_module" and not p.io:
        out.append("an I/O module needs its io counts")
    if p.io and "io_src" not in p.raw:
        out.append("io counts need a source (io_src)")
    for s in p.sources():
        if s["document"] not in p.documents:
            out.append(f"{s['field']} cites unknown document {s['document']!r}")
        elif s["page"] is not None and not (isinstance(s["page"], int) and s["page"] >= 1):
            out.append(f"{s['field']} page {s['page']!r}")
    return out


def as_rows(profiles: dict[str, ControllerProfile]) -> list[dict]:
    """A plain table (for the API and the page): one row per profile."""
    return [{"id": p.id, "manufacturer": p.manufacturer, "model": p.model, "role": p.role, "points": p.points,
             **{k: p.io.get(k, 0) for k in IO_KINDS}, "status": p.status,
             "sources": len({(s["document"], s["page"]) for s in p.sources()})} for p in profiles.values()]
