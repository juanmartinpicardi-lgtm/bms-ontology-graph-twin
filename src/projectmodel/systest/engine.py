"""Run scenarios on a building's systems and judge every step: expected (the cited sequence text, or the default
that fills its silence) against observed (the simulation), pass or fail.

    run_scenario(system, scenario, logic, unit)   one scenario on one unit (an AHU, a VAV box, a plant)
    run(site, system=, scenario=, unit=)          one scenario, one system or everything the site has

Every result says `simulated: true`. Nothing here reads or writes a real controller.
"""
from __future__ import annotations

import math
import time
from dataclasses import dataclass, field

from . import library, logic as logic_mod
from .library import TEXT_PARAM, evaluate, names, seconds, timing_param
from .models import MODELS

LABEL = "Simulated: results come from a simulation of the sequence, not from the building."


@dataclass
class Unit:
    """One thing a scenario runs on, as the graph has it."""
    tag: str
    id: str                                      # the graph node (unit:AHU1), or the plant system's node
    attrs: dict                                  # schedule data the model needs (cfm, kW, tons, gpm, units, pumps)
    points: dict[str, list[dict]] = field(default_factory=dict)   # signal -> [{id, label}]
    caps: set[str] = field(default_factory=set)  # what it has: reheat, fan, two_units...
    members: list[str] = field(default_factory=list)  # a plant's chillers and pumps


def fmt(value, signal: dict | None) -> str:
    if signal and signal.get("states"):
        st = signal["states"]
        i = int(round(float(value)))
        return st[i] if 0 <= i < len(st) else f"{value:g}"
    if isinstance(value, bool):
        return "true" if value else "false"
    unit = (signal or {}).get("unit", "")
    v = float(value)
    s = f"{v:.0f}" if unit in ("cfm", "gpm", "s") or abs(v) >= 100 else f"{v:.2f}" if unit == "in.wc" else f"{v:.1f}"
    return f"{s} {unit}".strip() if unit and unit not in ("-",) else s


def clock(seconds_: float) -> str:
    s = int(round(seconds_))
    return f"{s // 60}:{s % 60:02d}" if s < 3600 else f"{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}"


def _text(template: str, lg: logic_mod.Logic) -> str:
    return TEXT_PARAM.sub(lambda m: lg.facts[m.group(1)].shown if m.group(1) in lg.facts else m.group(0), template)


def step_cites(st: dict, system: dict, lg: logic_mod.Logic) -> list[dict]:
    """The step's citations: the facts it uses, the params its condition, text and timing name."""
    used = list(st.get("uses", []))
    used += [n for n in sorted(names(st["expect"])) if n in system["params"]]
    used += TEXT_PARAM.findall(st["text"])
    used += [timing_param(st.get(k)) for k in ("within", "start", "hold")
             if timing_param(st.get(k)) in system["params"]]
    out, seen = [], set()
    for name in dict.fromkeys(used):
        f = lg.facts[name]
        for c in f.cites:
            key = (c.get("source"), c.get("text"), c.get("section"))
            if key in seen:
                continue
            seen.add(key)
            out.append({"fact": name, "status": f.status, "value": f.shown, **c})
    return out


def capabilities(system: dict, attrs: dict) -> set[str]:
    m = system["model"]
    if m == "vav":
        caps = {"reheat"} if float(attrs.get("heat_kw") or 0) > 0 else {"cooling_only"}
        caps.add("fan" if str(attrs.get("fan_type") or "").upper() == "PARALLEL" else "no_fan")
        return caps
    if m == "ahu":
        return {"economizer"} | ({"preheat"} if float(attrs.get("preheat_kw") or 0) > 0 else set())
    if m.startswith("plant"):
        caps = set()
        if len(attrs.get("units") or []) >= 2:
            caps.add("two_units")
        if len(attrs.get("pumps") or []) >= 2:
            caps.add("two_pumps")
        return caps
    return set()


def run_scenario(system: dict, sc: dict, lg: logic_mod.Logic, unit: Unit, *, dt: float | None = None,
                 trace: bool = False) -> dict:
    head = {"scenario": sc["id"], "title": sc["title"], "kind": sc["kind"], "system": system["system"],
            "unit": unit.tag, "unit_id": unit.id, "simulated": True, "about": sc.get("about", "")}
    missing = [r for r in sc.get("requires", []) if r not in unit.caps]
    if missing:
        return head | {"status": "not_applicable", "why": f"Not for {unit.tag}: it needs " + " and ".join(
            system["requirements"].get(r, r) for r in missing), "steps": []}
    dt = dt or float(system.get("dt", 1.0))
    expected = lg.params()                  # the sequence's values: what the steps check against
    prog = lg.programmed                    # what the simulated controller runs (overrides included)
    P = {k: float(v) for k, v in prog.items() if lg.facts[k].kind == "param"}
    B = {k: bool(v) for k, v in prog.items() if lg.facts[k].kind == "behaviour"}
    model = MODELS[system["model"]](P, B, unit.attrs, sc.get("setup") or {})
    events = sorted(({"name": e["name"], "t": seconds(e["at"], expected), "set": e.get("set") or {},
                      "days": e.get("days", 0)} for e in sc.get("events", [])), key=lambda e: e["t"])
    at = {"start": 0.0} | {e["name"]: e["t"] for e in events}
    windows = []
    for st in sc["steps"]:
        a = at[st.get("after", "start")]
        end = a + seconds(st["within"], expected) if "within" in st else None
        windows.append((a + seconds(st.get("start", 0), expected), end,
                        seconds(st["hold"], expected) if "hold" in st else 0.0))
    if "duration" in sc:
        duration = seconds(sc["duration"], expected)
    else:
        duration = max([e["t"] for e in events] + [w[1] + w[2] for w in windows if w[1] is not None] + [600.0]) + 30
    t0 = time.perf_counter()
    ts, rows, k = [], [], 0
    t = 0.0
    n = int(math.ceil(duration / dt))
    for _ in range(n + 1):
        while k < len(events) and events[k]["t"] <= t + 1e-9:
            for key, v in events[k]["set"].items():
                model.set(key, v)
            if events[k]["days"]:
                model.advance(events[k]["days"] * 86400)
            k += 1
        model.step(dt)
        ts.append(t)
        rows.append(model.signals())
        t += dt
    sim_s = time.perf_counter() - t0
    steps = []
    for st, (w0, w1, hold) in zip(sc["steps"], windows):
        steps.append(judge(system, st, lg, unit, ts, rows, w0, duration if w1 is None else w1, hold, at))
    status = "pass" if all(s["status"] in ("pass", "not_applicable") for s in steps) else "fail"
    out = head | {"status": status, "steps": steps, "duration_s": duration, "dt_s": dt,
                  "sim_seconds": round(sim_s, 3)}
    if trace:
        out["trace"] = trace_of(system, sc, ts, rows, all_signals=trace == "all")
    return out


def judge(system, st, lg, unit, ts, rows, w0, w1, hold, at) -> dict:
    sigs = system["signals"]
    used = names(st["expect"])
    head = {"step": st["id"], "expected": _text(st["text"], lg), "condition": st["expect"],
            "mode": st.get("mode", "becomes"), "after": st.get("after", "start"),
            "window": [w0, w1], "cites": step_cites(st, system, lg),
            "points": [{"signal": s, "text": sigs[s]["text"], "points": unit.points.get(s, [])}
                       for s in sorted(used) if s in sigs]}
    missing = [r for r in st.get("requires", []) if r not in unit.caps]
    if missing:
        return head | {"status": "not_applicable", "observed": f"Not for {unit.tag}: it needs " + " and ".join(
            system["requirements"].get(r, r) for r in missing)}
    env_base = lg.params()
    anchor = at[st.get("after", "start")]
    mode = head["mode"]
    # becomes: the end of the window counts; holds and never: the window is [start, end), so "for 10 min" means
    # up to the 10th minute, not one sample past it
    idx = [i for i, t in enumerate(ts) if w0 - 1e-9 <= t and (t <= w1 + 1e-9 if mode == "becomes" else t < w1 - 1e-9)]

    def ok(i):
        return bool(evaluate(st["expect"], env_base | rows[i]))

    def values(i):
        return {s: fmt(rows[i][s], sigs.get(s)) for s in sorted(used) if s in rows[i]}

    def when(i):
        return f"{clock(ts[i] - anchor)} after {head['after'].replace('_', ' ')}" if head["after"] != "start" \
            else f"at {clock(ts[i])}"

    def show(v):
        return ", ".join(f"{k} = {x}" for k, x in v.items())

    if not idx:
        return head | {"status": "fail", "observed": "the window is outside the simulated time"}
    if mode == "becomes":
        for j, i in enumerate(idx):
            if ok(i):
                if hold:
                    span = [x for x in range(i, len(ts)) if ts[x] <= ts[i] + hold]
                    bad = next((x for x in span if not ok(x)), None)
                    if bad is not None:
                        continue
                    if ts[span[-1]] < ts[i] + hold - 1e-9:
                        continue
                return head | {"status": "pass", "at_s": ts[i] - anchor, "values": values(i),
                               "observed": f"true {when(i)}" + (f", held {clock(hold)}" if hold else "") +
                                           f" ({show(values(i))})"}
        last = idx[-1]
        return head | {"status": "fail", "values": values(last),
                       "observed": f"not true by {clock(ts[last] - anchor)}"
                                   f"{' after ' + head['after'].replace('_', ' ') if head['after'] != 'start' else ''}"
                                   f"; at the end of the window {show(values(last))}"}
    if mode == "holds":
        bad = next((i for i in idx if not ok(i)), None)
        if bad is None:
            return head | {"status": "pass", "values": values(idx[-1]),
                           "observed": f"true all through {clock(ts[idx[0]] - anchor)} to {clock(ts[idx[-1]] - anchor)}"
                                       f" ({show(values(idx[-1]))} at the end)"}
        return head | {"status": "fail", "at_s": ts[bad] - anchor, "values": values(bad),
                       "observed": f"false {when(bad)} ({show(values(bad))})"}
    hit = next((i for i in idx if ok(i)), None)  # never
    if hit is None:
        return head | {"status": "pass", "values": values(idx[-1]),
                       "observed": f"never true from {clock(ts[idx[0]] - anchor)} to {clock(ts[idx[-1]] - anchor)}"}
    return head | {"status": "fail", "at_s": ts[hit] - anchor, "values": values(hit),
                   "observed": f"true {when(hit)} ({show(values(hit))})"}


def trace_of(system: dict, sc: dict, ts: list, rows: list, every: float = 10.0, all_signals: bool = False) -> dict:
    """The signals the steps read (every signal the model gives with `all_signals`, as the 3D playback wants),
    sampled every `every` seconds, for playback on a view. run(..., trace="all") asks for every signal."""
    used = sorted({n for st in sc["steps"] for n in names(st["expect"]) if n in system["signals"]}
                  | ({n for n in system["signals"] if rows and n in rows[0]} if all_signals else set()))
    keep = [i for i, t in enumerate(ts) if abs(t / every - round(t / every)) < 1e-6]
    return {"t": [ts[i] for i in keep], "signals": {s: [round(float(rows[i][s]), 3) for i in keep] for s in used}}


# a whole site --------------------------------------------------------------------------------------------------

def run(site, *, system: str | None = None, scenario: str | None = None, unit: str | None = None,
        overrides: dict | None = None, library_systems: dict | None = None, trace: bool = False) -> dict:
    """Run the library on a site (building.Site): every system it has, or one system, one scenario, one unit.
    `overrides` (param or behaviour -> value) are programmed-logic errors to test; they change the simulation only.
    Returns a JSON-ready result with every step's expected text, citations, observed value and pass/fail."""
    lib = library_systems if library_systems is not None else library.systems()
    if scenario and not system:
        system = scenario.split(".")[0]
    t0 = time.perf_counter()
    runs, logics = [], []
    for sys_run in site.systems:
        sysdef = lib.get(sys_run.system)
        if sysdef is None or (system and sys_run.system != system):
            continue
        scs = [s for s in sysdef["scenarios"] if not scenario or s["id"] == scenario]
        if scenario and not scs:
            raise KeyError(f"no scenario {scenario!r} in {sys_run.system}")
        seq = sys_run.sequence
        seq_logic = logic_mod.build(sysdef, seq, {}, overrides)
        logics.append({"system": sys_run.system, "title": sysdef["title"], "label": sys_run.label,
                       "sequence": {"id": seq.id, "title": seq.title, "src": seq.src} if seq else None,
                       "units": [u.tag for u in sys_run.units],
                       "facts": {k: f.as_dict() for k, f in seq_logic.facts.items()
                                 if not sysdef["params"].get(k, {}).get("attr")},
                       "overrides": overrides or {}})
        for u in sys_run.units:
            if unit and u.tag.upper() != unit.upper():
                continue
            lg = logic_mod.build(sysdef, seq, u.attrs | {"tag": u.tag}, overrides)
            for sc in scs:
                r = run_scenario(sysdef, sc, lg, u, trace=trace)
                r["sequence"] = seq.title if seq else None
                r["system_label"] = sys_run.label
                runs.append(r)
    if (system or scenario or unit) and not runs:
        raise KeyError(f"nothing to run for system={system!r} scenario={scenario!r} unit={unit!r} on {site.name}")
    return {"site": site.name, "project": site.project, "source": site.source, "simulated": True, "label": LABEL,
            "generated": time.strftime("%Y-%m-%d %H:%M"), "scope": {"system": system, "scenario": scenario,
                                                                     "unit": unit},
            "overrides": overrides or {}, "systems": logics, "runs": runs, "summary": summary(runs),
            "seconds": round(time.perf_counter() - t0, 2)}


def summary(runs: list[dict]) -> dict:
    out = {"scenarios": 0, "pass": 0, "fail": 0, "not_applicable": 0, "steps": 0, "steps_pass": 0, "steps_fail": 0,
           "cited_steps": 0, "by_system": {}}
    for r in runs:
        out["scenarios"] += 1
        out[r["status"]] += 1
        b = out["by_system"].setdefault(r["system"], {"scenarios": set(), "runs": 0, "pass": 0, "fail": 0,
                                                       "not_applicable": 0})
        b["scenarios"].add(r["scenario"])
        b["runs"] += 1
        b[r["status"]] += 1
        for s in r["steps"]:
            if s["status"] == "not_applicable":
                continue
            out["steps"] += 1
            out["steps_pass" if s["status"] == "pass" else "steps_fail"] += 1
            out["cited_steps"] += bool(s["cites"])
    for b in out["by_system"].values():
        b["scenarios"] = len(b["scenarios"])
    return out
