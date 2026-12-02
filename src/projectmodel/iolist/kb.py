"""The I/O plan's knowledge: point schedule rules per unit family (knowledge_model/point_schedule.yaml), the packing
rules and profile sets (knowledge_model/io_plan.yaml), and the controller profiles (knowledge_model/controllers/).

Loaded once and checked: every class is in the knowledge model, every regex compiles, every profile names a
controller that has a profile. A problem raises IOPlanError naming the file and the key.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[3]
KM = ROOT / "knowledge_model"
SCHEDULE_FILE = KM / "point_schedule.yaml"
PLAN_FILE = KM / "io_plan.yaml"

IO_TYPES = ("AI", "AO", "BI", "BO", "AV", "BV", "MV", "NET")
WIRED = ("AI", "AO", "BI", "BO")
SOURCES = ("submittal", "bms", "template", "sequence", "diagram", "library", "model", "human")
COND_KEYS = {"attr", "attr_match", "seq", "docs", "any"}


class IOPlanError(ValueError):
    def __init__(self, problems: list[str]):
        super().__init__("; ".join(problems))
        self.problems = problems


@dataclass
class RowRule:
    family: str
    key: str
    name: str
    label: str
    brick_class: str
    io: str
    units: str = ""
    when: dict | None = None
    typical: bool = False


@dataclass
class Family:
    id: str
    templates: list[str]
    candidates: list[str]
    rows: list[RowRule]
    off_bas: str | None = None


@dataclass
class KB:
    families: dict[str, Family]
    confidence: dict[str, float]
    io_by_class: dict[str, str]
    plan: dict
    controllers: dict = field(default_factory=dict)   # id -> ControllerProfile

    def family(self, fam: str | None) -> Family | None:
        return self.families.get(fam or "")

    def profile_set(self, pid: str | None) -> dict:
        sets = self.plan["profiles"]
        return next((p for p in sets if p["id"] == pid), sets[0])

    @property
    def profile_ids(self) -> list[str]:
        return [p["id"] for p in self.plan["profiles"]]


def _cond_problems(c, where: str, km) -> list[str]:
    out = []
    if not isinstance(c, dict):
        return [f"{where}: a condition is a mapping"]
    for k, v in c.items():
        if k not in COND_KEYS:
            out.append(f"{where}: unknown condition {k!r}")
        elif k in ("seq", "docs"):
            try:
                re.compile(v)
            except re.error as e:
                out.append(f"{where}.{k}: {e}")
        elif k == "attr_match":
            for a, rx in v.items():
                try:
                    re.compile(rx)
                except re.error as e:
                    out.append(f"{where}.attr_match.{a}: {e}")
        elif k == "any":
            for i, sub in enumerate(v):
                out += _cond_problems(sub, f"{where}.any[{i}]", km)
    return out


def load(km=None, controllers: dict | None = None) -> KB:
    """Read and check both files. `km`: the knowledge model to check classes against (loaded when None)."""
    if km is None:
        from ..knowledge_model import shared_knowledge_model
        km = shared_knowledge_model()
    if controllers is None:
        from ..equipment_library.controllers import load_controllers
        controllers = load_controllers(km=km)
    data = yaml.safe_load(SCHEDULE_FILE.read_text())
    plan = yaml.safe_load(PLAN_FILE.read_text())
    problems: list[str] = []
    fams: dict[str, Family] = {}
    raw = data["families"]
    for fid, f in raw.items():
        src = raw[f["same_as"]] if f.get("same_as") else f
        rows = []
        keys = set()
        for i, r in enumerate(src.get("rows") or []):
            where = f"point_schedule.yaml: {fid}.rows[{i}]"
            if r.get("key") in keys:
                problems.append(f"{where}: duplicate key {r.get('key')!r}")
            keys.add(r.get("key"))
            if r.get("class") not in km.classes:
                problems.append(f"{where}: class {r.get('class')!r} is not in the knowledge model")
            if r.get("io") not in IO_TYPES:
                problems.append(f"{where}: io {r.get('io')!r}")
            if r.get("when"):
                problems += _cond_problems(r["when"], where, km)
            rows.append(RowRule(fid, r["key"], r.get("name", r["key"]), r.get("label", r["key"]), r.get("class", ""),
                                r.get("io", "AV"), str(r.get("units") or ""), r.get("when"), bool(r.get("typical"))))
        cands = list(dict.fromkeys([*(src.get("candidates") or []), *(r.brick_class for r in rows)]))
        for c in cands:
            if c not in km.classes:
                problems.append(f"point_schedule.yaml: {fid}.candidates: {c!r} is not in the knowledge model")
        for t in f.get("templates") or src.get("templates") or []:
            if t not in km.templates:
                problems.append(f"point_schedule.yaml: {fid}.templates: no template {t!r}")
        fams[fid] = Family(fid, list(f.get("templates") or src.get("templates") or []), cands, rows,
                           src.get("off_bas"))
    io_by = data.get("io_by_class") or {}
    for c, io in io_by.items():
        if c not in km.classes or io not in IO_TYPES:
            problems.append(f"point_schedule.yaml: io_by_class {c}: {io}")
    for p in plan.get("profiles") or []:
        if p.get("trunk") and p["trunk"] not in (plan.get("trunks") or {}):
            problems.append(f"io_plan.yaml: {p['id']}.trunk: no trunk {p['trunk']!r}")
        for role in ("ahu", "plant", "terminal", "remote_io", "supervisory"):
            spec = p.get(role) or {}
            c = spec.get("controller")
            if c and c != "supervisory" and c not in controllers:
                problems.append(f"io_plan.yaml: {p['id']}.{role}: no controller profile {c!r}")
            for m in spec.get("modules") or []:
                if m not in controllers:
                    problems.append(f"io_plan.yaml: {p['id']}.{role}: no module profile {m!r}")
    for io in WIRED:
        if io not in plan.get("io_map", {}):
            problems.append(f"io_plan.yaml: io_map has no {io}")
    if problems:
        raise IOPlanError(problems)
    return KB(fams, data.get("confidence") or {}, io_by, plan, controllers)


@lru_cache(maxsize=1)
def default_kb() -> KB:
    return load()


def io_for_class(kb: KB, km, cls: str) -> str:
    """The I/O a class takes when nothing else says: the class itself, else its nearest listed ancestor."""
    if cls in kb.io_by_class:
        return kb.io_by_class[cls]
    best, depth = "AV", 10**6
    for c, io in kb.io_by_class.items():
        if c in km.classes and km.is_a(cls, c):
            d = _depth(km, cls, c)
            if d < depth:
                best, depth = io, d
    return best


def _depth(km, cls: str, anc: str) -> int:
    n, c = 0, cls
    while c and c != anc and n < 30:
        c = km.classes[c].subset_parent if c in km.classes else None
        n += 1
    return n if c == anc else 100
