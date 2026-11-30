"""Scenario playback on the 3D views: a system test run (D6, `systest`) turned into what a viewer shows over time.

    scenarios(project, equip=None)              the scenarios that run on this project (or on one unit / plant)
    playback(project, scenario, unit)           one run as a timeline the viewer plays (docs/viewer-commands.md)

A run needs the building as a guided setup holds it (its sequences and schedules), so only projects published from a
guided setup (data/intake/<slug>, e.g. Troop D's troop-d/documents) have scenarios; an export-only project (Alpha)
says so. Results are always simulated. Each point the scenario's signals read gets a value per sample; role signals
(the lead chiller, the duty pump) are put on the unit that holds the role at that moment, so the pins read as on a
real front end. Nothing here writes to the graph or to a source.
"""
from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path

from . import systest
from .systest.engine import fmt

ON = {"RUN", "ON", "OPEN", "ENABLED", "OCCUPIED", "HEAT", "COOL"}
WARN = {"ALARM", "FAULT", "TRIPPED"}
ROLE = re.compile(r"^(lead|lag|duty_pump|standby_pump|unit(\d+)|pump(\d+))\.")


class NoSystemTests(LookupError):
    """The project has no guided setup, so no building to run system tests on."""


def _intakes(root: Path | None = None):
    from .intake.state import INTAKE_DIR, Intake
    root = root or INTAKE_DIR
    for f in sorted(Path(root).glob("*/state.json")):
        try:
            yield Intake(f.parent.name, root=root), f.stat().st_mtime
        except Exception:  # noqa: BLE001 - a broken setup folder does not hide the others
            continue


@lru_cache(maxsize=8)
def _site_cached(project: str, stamp: tuple, root: str | None):
    for it, _ in _intakes(Path(root) if root else None):
        if it.project == project:
            return systest.site_of(it)
    return None


def site_for(project: str, root: Path | None = None):
    """The systest site of a project published from a guided setup, or None."""
    stamp = tuple((it.slug, m) for it, m in _intakes(root))
    return _site_cached(project, stamp, str(root) if root else None)


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", (s or "").lower())


def scenarios(project: str, equip: str | None = None, equip_label: str | None = None, members: list[str] | None = None,
              site=None, root: Path | None = None) -> dict:
    """Scenarios that run on the project's units. `equip_label` keeps the unit of that tag; `members` (a plant's unit
    labels) keeps the plant systems whose members overlap them."""
    site = site or site_for(project, root)
    if site is None:
        return {"available": False, "why": "System tests need the building's sequences and schedules from a guided "
                                           "setup; this project was mapped from an export only.", "scenarios": []}
    lib = systest.library.systems()
    want = _norm(equip_label) if equip_label else None
    have = {_norm(m) for m in members or []}
    out = []
    for run in site.systems:
        sysdef = lib.get(run.system)
        if not sysdef:
            continue
        for u in run.units:
            if want and _norm(u.tag) != want:
                continue
            if members is not None and not ({_norm(m) for m in u.members} & have):
                continue
            for sc in sysdef["scenarios"]:
                missing = [r for r in sc.get("requires", []) if r not in u.caps]
                out.append({"id": sc["id"], "title": sc["title"], "kind": sc["kind"], "system": run.system,
                            "system_label": run.label, "unit": u.tag, "unit_id": u.id,
                            "applies": not missing,
                            "why": ("needs " + " and ".join(sysdef["requirements"].get(r, r) for r in missing))
                            if missing else None})
    return {"available": True, "simulated": True, "label": systest.LABEL, "scenarios": out}


def _state(text: str) -> str | None:
    t = text.upper()
    return "ok" if t in ON else "warn" if t in WARN else "off" if t in ("OFF", "CLOSED", "NORMAL", "STOP") else None


def _role_index(sig: str, row: dict) -> int | None:
    """Which of a role signal's points (0-based, in unit order) holds the role in this sample."""
    m = ROLE.match(sig)
    if not m:
        return None
    k = m.group(1)
    if m.group(2) or m.group(3):
        return int(m.group(2) or m.group(3)) - 1
    if k in ("lead", "lag"):
        lead = int(round(row.get("lead_index", 1) or 1)) - 1
        return lead if k == "lead" else 1 - lead if lead in (0, 1) else 0
    duty = int(round(row.get("duty_index", 1) or 1)) - 1
    return duty if k == "duty_pump" else 1 - duty if duty in (0, 1) else 0


def playback(project: str, scenario: str, unit: str | None = None, site=None, root: Path | None = None) -> dict:
    """One scenario run as a timeline: samples `t` (s), per point the value text and state at each sample, the steps
    with their windows, expected text, citations and pass/fail, and per unit tag whether it runs."""
    site = site or site_for(project, root)
    if site is None:
        raise NoSystemTests("this project has no guided setup, so no system tests")
    res = systest.run(site, scenario=scenario, unit=unit, trace="all")
    run = next((r for r in res["runs"] if r.get("trace")), None)
    if run is None:
        r0 = res["runs"][0] if res["runs"] else {}
        raise ValueError(r0.get("why") or f"{scenario} does not run on {unit or 'this project'}")
    sysdef = systest.library.systems()[run["system"]]
    sigs, tr = sysdef["signals"], run["trace"]
    ts = tr["t"]
    rows = [{s: v[i] for s, v in tr["signals"].items()} for i in range(len(ts))]
    # the points each signal reads, from the steps (the engine matched them on the graph)
    sig_points: dict[str, list[dict]] = {}
    for st in run["steps"]:
        for g in st.get("points", []):
            sig_points.setdefault(g["signal"], [])
            for p in g["points"]:
                if p["id"] not in {q["id"] for q in sig_points[g["signal"]]}:
                    sig_points[g["signal"]].append(p)
    u = next((x for r in site.systems for x in r.units if x.tag == run["unit"]), None)
    if u is not None:
        for s, pts in u.points.items():
            for p in pts:
                if p["id"] not in {q["id"] for q in sig_points.setdefault(s, [])}:
                    sig_points[s].append(p)
    points: dict[str, dict] = {}
    for sig, pts in sorted(sig_points.items(), key=lambda kv: (ROLE.match(kv[0]) is None, kv[0])):
        if sig not in tr["signals"] or not pts:
            continue
        spec = sigs.get(sig, {})
        for i, row in enumerate(rows):
            text = fmt(row[sig], spec)
            j = _role_index(sig, row)
            targets = [pts[j]] if j is not None and 0 <= j < len(pts) else [] if j is not None else pts
            for p in targets:
                d = points.setdefault(p["id"], {"label": p.get("label"), "signal": sig, "text": spec.get("text", sig),
                                                "v": [None] * len(ts), "s": [None] * len(ts)})
                if d["v"][i] is None or ROLE.match(sig):
                    d["v"][i], d["s"][i] = text, _state(text) if spec.get("states") else None
    for d in points.values():  # a role point holds its last value between the samples where it holds no role
        last_v, last_s = "—", None
        for i in range(len(ts)):
            if d["v"][i] is None:
                d["v"][i], d["s"][i] = last_v, last_s
            last_v, last_s = d["v"][i], d["s"][i]
    # run state per member unit (chillers, pumps), for the plant's tags and models
    runs: dict[str, list[bool]] = {}
    attrs = u.attrs if u else {}
    groups = {"unit": [x["tag"] for x in attrs.get("units") or []], "pump": [x["tag"] for x in attrs.get("pumps") or []]}
    for i, row in enumerate(rows):
        for sig, val in row.items():
            m = ROLE.match(sig)
            if not m or not sig.endswith(".run"):
                continue
            tags = groups["pump"] if "pump" in m.group(1) else groups["unit"]
            j = _role_index(sig, row)
            if j is not None and 0 <= j < len(tags):
                runs.setdefault(tags[j], [False] * len(ts))[i] |= bool(round(val))
    steps = [{"id": st["step"], "text": st["expected"], "window": st.get("window"), "after": st.get("after"),
              "at_s": st.get("at_s"), "status": st["status"], "observed": st.get("observed"),
              "points": [p["id"] for g in st.get("points", []) for p in g["points"]],
              "cites": [{k: c.get(k) for k in ("text", "file", "page", "sheet", "section_title", "status")}
                        for c in st.get("cites", [])][:3]} for st in run["steps"]]
    return {"id": f"{run['scenario']}@{run['unit']}", "scenario": run["scenario"], "title": run["title"],
            "unit": run["unit"], "system": run["system"], "system_label": run.get("system_label"),
            "status": run["status"], "duration": run["duration_s"], "t": ts, "points": points, "runs": runs,
            "steps": steps, "simulated": True, "label": systest.LABEL}
