"""Estimate mode: the point schedule from plans, schedules and sequences, before any submittal (plan-delivery §6.2).

Cheapest first:
1. Rules (knowledge_model/point_schedule.yaml): each unit family's rows, kept when their evidence holds. The unit's
   schedule attributes pick the variant (a heater, a fan-powered box), the unit's own sequence names the functions
   (each loop brings its sensor, setpoint and output: W8), the design drawings' notes and controls diagrams name the
   rest. Every row cites what it was read from.
2. The library (D2): a unit whose make and model has a page-cited point list confirms the network points it lists.
3. The model (job `point_schedule`, iolist/ai.py) fills only what is left: how many of a point (nine fan statuses
   for a fan wall), points the rules have no row for. It picks classes from a short candidate list and names its
   reason. Its rows are proposals: capped below auto-accept, a person confirms them.

Then the saved edit rules for this project (memory, area io_plan) are applied, and each row's status is set:
confirmed when its confidence is at least AUTO_ACCEPT (rules only), else proposed.
"""
from __future__ import annotations

import re
from collections.abc import Callable

from .inputs import Inputs, Unit, norm
from .kb import KB, RowRule, default_kb

AUTO_ACCEPT = 0.9


# ---------------------------------------------------------------- the unit's own sequence

def unit_sections(inp: Inputs, unit: Unit) -> list[dict]:
    """The sequence sections that apply to this unit: every sequence naming it, minus the sections titled with
    another of that sequence's units (EF-LAB's section is not EF-RR's)."""
    out = []
    n = norm(unit.tag)
    base = norm(re.sub(r"-\d+$", "", unit.tag)) if not unit.scheduled else n
    for s in inp.sequences:
        tags = {norm(t) for t in s.get("applies_to") or []}
        if n not in tags and base not in tags:
            continue
        for sec in s.get("sections") or []:
            title = norm(sec.get("title", ""))
            if title in tags and title not in (n, base):
                continue
            out.append({"sequence": s.get("title", ""), "letter": sec.get("letter", ""), "title": sec.get("title", ""),
                        "text": re.sub(r"\s+", " ", sec.get("text", "")).strip(), "sheet": s.get("sheet", ""),
                        "file": s.get("file", "")})
    return out


def _cite_seq(sections: list[dict], rx: str) -> dict | None:
    for sec in sections:
        m = re.search(rx, sec["text"], re.I)
        if m:
            a, b = max(0, m.start() - 60), min(len(sec["text"]), m.end() + 60)
            return {"source": "sequence", "ref": f"{sec['sequence']} §{sec['letter']} {sec['title']}".strip(),
                    "text": ("…" if a else "") + sec["text"][a:b] + ("…" if b < len(sec["text"]) else "")}
    return None


def _cite_docs(inp: Inputs, rx: str) -> dict | None:
    for p in inp.pages:
        m = re.search(rx, p.text, re.I)
        if m:
            a, b = max(0, m.start() - 50), min(len(p.text), m.end() + 50)
            return {"source": "diagram", "ref": f"{p.sheet or p.file} (page {p.page + 1})",
                    "text": ("…" if a else "") + p.text[a:b] + ("…" if b < len(p.text) else ""),
                    "file": p.file, "page": p.page}
    return None


def _attr(unit: Unit, name: str):
    v = unit.attrs.get(name)
    return v not in (None, "", 0, "0", False, "-")


def holds(cond: dict | None, unit: Unit, sections: list[dict], inp: Inputs) -> tuple[bool, list[dict]]:
    """Does the condition hold for this unit? With the evidence that says so."""
    if not cond:
        return True, []
    ev: list[dict] = []
    for k, v in cond.items():
        if k == "attr":
            names = v if isinstance(v, list) else [v]
            if not all(_attr(unit, a) for a in names):
                return False, []
            ev.append({"source": "template", "ref": f"schedule {unit.src.get('sheet') or ''}".strip(),
                       "text": ", ".join(f"{a} = {unit.attrs[a]}" for a in names)})
        elif k == "attr_match":
            for a, rx in v.items():
                if not _attr(unit, a) or not re.search(rx, str(unit.attrs[a]), re.I):
                    return False, []
                ev.append({"source": "template", "ref": f"schedule {unit.src.get('sheet') or ''}".strip(),
                           "text": f"{a} = {unit.attrs[a]}"})
        elif k == "seq":
            c = _cite_seq(sections, v)
            if not c:
                return False, []
            ev.append(c)
        elif k == "docs":
            c = _cite_docs(inp, v)
            if not c:
                return False, []
            ev.append(c)
        elif k == "any":
            for sub in v:
                ok, e = holds(sub, unit, sections, inp)
                if ok:
                    ev += e
                    break
            else:
                return False, []
    return True, ev


# ---------------------------------------------------------------- rows

def row_id(unit: str, key: str, n: int = 1) -> str:
    return f"{norm(unit)}:{key}:{n}"


def make_row(unit: Unit, *, key: str, name: str, label: str, brick_class: str, io: str, units: str = "",
             source: str, evidence: list[dict], method: str, confidence: float, n: int = 1, reason: str = "",
             model: str = "") -> dict:
    return {"id": row_id(unit.tag, key, n), "unit": unit.tag, "family": unit.family, "unit_class": unit.brick_class,
            "key": key, "n": n, "name": name if n == 1 else _nth(name, n), "label": label, "brick_class": brick_class,
            "io": io, "units": units, "source": source, "evidence": evidence, "method": method,
            "confidence": round(float(confidence), 3), "status": "proposed", "reason": reason, "model": model,
            "rules": [], "revision": 0, "controller": "", "terminal": ""}


def _nth(name: str, n: int) -> str:
    """SF-S, 3 -> SF3-S; ZN-T, 2 -> ZN-T2."""
    m = re.match(r"^([A-Z]+)(-.*)$", name)
    return f"{m.group(1)}{n}{m.group(2)}" if m else f"{name}{n}"


def rule_rows(kb: KB, unit: Unit, inp: Inputs) -> tuple[list[dict], str]:
    """The rows the rules give one unit, and a note when the unit is off the BAS or its family has no rules."""
    fam = kb.family(unit.family)
    if fam is None:
        return [], f"no point rules for family {unit.family or '?'}"
    sections = unit_sections(inp, unit)
    if fam.off_bas:
        c = _cite_seq(sections, fam.off_bas)
        if c:
            return [], f"not on the BAS: {c['ref']}: {c['text']}"
    rows = []
    for r in fam.rows:
        ok, ev = holds(r.when, unit, sections, inp)
        if not ok:
            continue
        rows.append(_rule_row(kb, unit, r, ev))
    return rows, ""


def _rule_row(kb: KB, unit: Unit, r: RowRule, ev: list[dict]) -> dict:
    kinds = {e["source"] for e in ev}
    source = "sequence" if "sequence" in kinds else "diagram" if "diagram" in kinds else "template"
    conf = kb.confidence.get("typical", 0.65) if r.typical else kb.confidence.get(source, 0.9)
    if not ev:
        ev = [{"source": "template", "ref": f"point_schedule.yaml {unit.family}.{r.key}",
               "text": "typical for this unit type" if r.typical else "every unit of this type has it"}]
    return make_row(unit, key=r.key, name=r.name, label=r.label, brick_class=r.brick_class, io=r.io, units=r.units,
                    source=source, evidence=ev, method="rule", confidence=conf)


# ---------------------------------------------------------------- library (D2)

def library_check(rows: list[dict], unit: Unit, lib) -> None:
    """A unit whose make and model has a library point list: each network row whose class the list has gets the
    library object as a second source (and the confidence of two sources)."""
    if lib is None or not unit.make:
        return
    try:
        entry = lib.find(unit.make, unit.model)
    except Exception:  # noqa: BLE001 - a library problem never stops the estimate
        return
    if entry is None or not entry.has_point_list:
        return
    by_class: dict[str, list] = {}
    for p in entry.points:
        if p.cls:
            by_class.setdefault(p.cls, []).append(p)
    for r in rows:
        if r["io"] == "NET" and by_class.get(r["brick_class"]):
            p = by_class[r["brick_class"]].pop(0)
            r["evidence"].append({"source": "library", "ref": f"library {entry.id}: {p.object} (page {p.page})",
                                  "text": p.name})
            r["confidence"] = max(r["confidence"], 0.92)


# ---------------------------------------------------------------- the estimate

def estimate(inp: Inputs, *, kb: KB | None = None, km=None, lib=None, ai: Callable | None = None,
             rules: list[dict] | None = None, log: Callable[[str], None] = lambda m: None) -> dict:
    """The point schedule for every unit of `inp`. `ai(groups)`: the model fill (iolist.ai.fill), or None for rules
    only. `rules`: saved edit rules (iolist.rules.load_rules). Returns {"rows", "units", "notes"}."""
    kb = kb or default_kb()
    rows: list[dict] = []
    notes: dict[str, str] = {}
    for u in inp.units:
        rs, note = rule_rows(kb, u, inp)
        library_check(rs, u, lib)
        if note:
            notes[u.tag] = note
        if u.note:
            notes[u.tag] = (notes.get(u.tag, "") + "; " if notes.get(u.tag) else "") + u.note
        rows += rs
    log(f"Rules: {len(rows)} points on {len({r['unit'] for r in rows})} units.")
    if ai is not None:
        added = ai(inp, rows, notes)
        log(f"Model: {len(added)} points added or multiplied.")
        rows += added
    for r in rows:
        if r.get("status") == "suggested":   # one model alone asked for it: not in the schedule until a person adds it
            continue
        r["status"] = "confirmed" if r["confidence"] >= AUTO_ACCEPT and r["method"] in ("rule", "parsed") \
            else "proposed"
        if r["status"] == "confirmed":
            r["confirmed_by"] = "rule"
    if rules:   # saved edit rules (a person's edit made twice) last: they win over the documents' rules
        from .rules import apply_rules
        rows = apply_rules(rows, rules, inp.units)
        log(f"Saved edit rules: {len(rules)} applied.")
    units = [{"tag": u.tag, "family": u.family, "class": u.brick_class, "floor": u.floor, "room": u.room,
              "scheduled": u.scheduled, "make": u.make, "model": u.model, "parts": u.parts,
              "note": notes.get(u.tag, ""),
              "points": sum(1 for r in rows if r["unit"] == u.tag and r["status"] not in ("suggested", "rejected"))}
             for u in inp.units]
    return {"rows": rows, "units": units, "notes": notes}
