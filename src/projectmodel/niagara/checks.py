"""The checks every Niagara file D8 builds must pass without Workbench (plan-delivery §6.7), run in the test suite and
at every build, with the result shipped in the package (checks.json):

1. the file unzips and its XML parses as a station graph;
2. every component type is one Niagara ships (knowledge_model/niagara/types.yaml), and every module prefix is
   declared before use, every handle is unique and no two sibling slots share a name;
3. every confirmed point, and every tag we meant to place, is in the file;
4. reading the file back gives the same graph (model.station_graph equals what the builder meant to write).

    report = check_bog(data, expected)        # {"ok": bool, "checks": [{"id", "title", "ok", "problems"}], ...}
"""
from __future__ import annotations

import io
import zipfile
from functools import lru_cache
from pathlib import Path

import yaml

from . import bog
from .model import station_graph

TYPES_FILE = Path(__file__).resolve().parents[3] / "knowledge_model/niagara/types.yaml"


@lru_cache(maxsize=1)
def known_types() -> dict:
    return yaml.safe_load(TYPES_FILE.read_text())


def allowed(t: str) -> bool:
    mod, _, typ = t.partition(":")
    return typ in (known_types()["modules"].get(mod) or {})


def shipped_module(mod: str) -> bool:
    return mod in known_types()["shipped_modules"]


def type_problems(root: bog.Comp, strict: bool = True) -> list[str]:
    """Types outside the list (strict: what we write) or outside Niagara's own modules (a station we read)."""
    out = []
    for path, c in root.walk():
        if not c.type:
            continue
        if strict and not allowed(c.type):
            out.append(f"{path}: type {c.type} is not in knowledge_model/niagara/types.yaml")
        elif not strict and not shipped_module(c.module):
            out.append(f"{path}: type {c.type} comes from module {c.module}, which Niagara does not ship")
    return out


def structure_problems(root: bog.Comp) -> list[str]:
    out, handles = [], {}
    for path, c in root.walk():
        if c.handle:
            if c.handle in handles:
                out.append(f"{path}: handle {c.handle} also used by {handles[c.handle]}")
            handles[c.handle] = path
        names = [k.name for k in c.children]
        dup = {n for n in names if names.count(n) > 1}
        if dup:
            out.append(f"{path}: two slots named {', '.join(sorted(map(str, dup)))}")
    return out


def _cmp(expected: dict, got: dict) -> list[str]:
    out = []
    for section in ("equipment", "devices", "points"):
        e, g = expected.get(section, {}), got.get(section, {})
        for k in sorted(set(e) - set(g)):
            out.append(f"{section[:-1] if section != 'equipment' else 'equipment'} missing: {k}")
        for k in sorted(set(g) - set(e)):
            out.append(f"unexpected {section}: {k}")
        for k in sorted(set(e) & set(g)):
            for f in sorted(set(e[k]) | set(g[k])):
                if e[k].get(f) != g[k].get(f):
                    out.append(f"{k}: {f} is {g[k].get(f)!r}, meant {e[k].get(f)!r}")
    return out


def check_bog(data: bytes, expected: dict | None = None, *, strict: bool = True) -> dict:
    checks = []

    def add(cid: str, title: str, problems: list[str]) -> None:
        checks.append({"id": cid, "title": title, "ok": not problems, "problems": problems[:50],
                       "count": len(problems)})

    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            bad = z.testzip()
            names = z.namelist()
        p1 = [f"corrupt member {bad}"] if bad else ([] if "file.xml" in names else ["no file.xml in the zip"])
        root, meta = bog.read(data)
    except (zipfile.BadZipFile, bog.BogError) as e:
        add("parse", "The file unzips and the XML parses", [str(e)])
        return {"ok": False, "checks": checks}
    add("parse", "The file unzips and the XML parses", p1)
    add("types", "Every component type is one Niagara ships",
        type_problems(root, strict) + structure_problems(root))
    got = station_graph(root)
    if expected is not None:
        missing = []
        for p, pt in expected["points"].items():
            have = got["points"].get(p)
            if have is None:
                missing.append(f"point missing: {p}")
                continue
            for t, v in pt["tags"].items():
                if have["tags"].get(t) != v:
                    missing.append(f"{p}: tag {t} missing")
        for e, eq in expected["equipment"].items():
            for t, v in eq["tags"].items():
                if got["equipment"].get(e, {}).get("tags", {}).get(t) != v:
                    missing.append(f"{e}: equipment tag {t} missing")
        add("present", "Every confirmed point and tag is present", missing)
        add("roundtrip", "Reading the file back gives the same graph", _cmp(expected, got))
    n_tags = sum(len(p["tags"]) for p in got["points"].values()) + sum(len(e["tags"]) for e in got["equipment"].values())
    return {"ok": all(c["ok"] for c in checks), "checks": checks, "points": len(got["points"]),
            "equipment": len(got["equipment"]), "devices": len(got["devices"]), "tags": n_tags,
            "bytes": len(data), "meta": meta}
