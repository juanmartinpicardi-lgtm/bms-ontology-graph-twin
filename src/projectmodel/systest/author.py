"""Add a system test scenario from a sentence ("check that the lag chiller starts when the lead trips").

The model gets the system's short candidate lists (its signals, values, behaviours and inputs: ids only, never a
free vocabulary) and proposes the steps. The library's schema check rejects anything malformed (an unknown signal,
a step with no citation, an event that changes nothing...); a rejected answer goes to the next model, and when every
model fails nothing is saved. An accepted scenario is saved to the project's own file (library.project_file), never
to the shared library, marked `method: llm, status: proposed` until a person confirms it.

    add_scenario("...", project="intake:troop-d", system="chw_plant")    -> {ok, scenario, saved_to, problems}
    TOOL, call(args, project=...)                                         the same for an agent
"""
from __future__ import annotations

import re
from typing import Any

from . import library

JOB = "systest_scenario"

_PAIR = {"type": "object", "additionalProperties": False, "required": ["input", "value"],
         "properties": {"input": {"type": "string"}, "value": {"type": "number"}}}
# typed and flat, so every provider's structured output can hold it; "" means "not given"
SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["name", "title", "kind", "about", "requires", "setup", "events", "steps", "why"],
    "properties": {
        "name": {"type": "string", "description": "Short id for the scenario: lowercase words joined by _."},
        "title": {"type": "string"},
        "kind": {"type": "string", "enum": list(library.KINDS)},
        "about": {"type": "string", "description": "One sentence: what the scenario checks."},
        "requires": {"type": "array", "items": {"type": "string"}, "description": "Requirement ids, or empty."},
        "setup": {"type": "array", "items": _PAIR, "description": "Inputs at the start."},
        "events": {"type": "array", "items": {
            "type": "object", "additionalProperties": False, "required": ["name", "at", "set", "days"],
            "properties": {"name": {"type": "string"}, "at": {"type": "number", "description": "Seconds from start."},
                           "set": {"type": "array", "items": _PAIR},
                           "days": {"type": "number", "description": "Days the controller's clock jumps (0: none)."}}}},
        "steps": {"type": "array", "minItems": 1, "items": {
            "type": "object", "additionalProperties": False,
            "required": ["id", "text", "after", "start", "within", "hold", "mode", "expect", "uses"],
            "properties": {
                "id": {"type": "string"}, "text": {"type": "string"},
                "after": {"type": "string", "description": "An event name, or \"\" for the start."},
                "start": {"type": "string", "description": "Window start after the event: seconds, \"10 min\", a "
                                                           "value id, or \"\"."},
                "within": {"type": "string", "description": "Window end after the event, same forms, or \"\"."},
                "hold": {"type": "string", "description": "How long the condition must hold once true, or \"\"."},
                "mode": {"type": "string", "enum": list(library.MODES)},
                "expect": {"type": "string", "description": "Condition on signal and value ids."},
                "uses": {"type": "array", "items": {"type": "string"},
                         "description": "Value and behaviour ids the step rests on (its citation)."}}}},
        "why": {"type": "string"},
    },
}


def to_scenario(out: dict, system: dict) -> dict:
    """The model's typed answer as a library scenario."""
    name = re.sub(r"[^a-z0-9_]+", "_", (out.get("name") or out.get("title") or "added").lower()).strip("_")
    sc: dict[str, Any] = {"id": f"{system['system']}.{name}", "title": out["title"], "kind": out["kind"]}
    if out.get("about"):
        sc["about"] = out["about"]
    if out.get("requires"):
        sc["requires"] = list(out["requires"])
    if out.get("setup"):
        sc["setup"] = {p["input"]: p["value"] for p in out["setup"]}
    if out.get("events"):
        sc["events"] = []
        for e in out["events"]:
            ev: dict[str, Any] = {"name": e["name"], "at": e["at"]}
            if e.get("set"):
                ev["set"] = {p["input"]: p["value"] for p in e["set"]}
            if e.get("days"):
                ev["days"] = e["days"]
            sc["events"].append(ev)
    sc["steps"] = []
    for st in out["steps"]:
        s: dict[str, Any] = {"id": st["id"], "text": st["text"], "expect": st["expect"]}
        for k in ("after", "start", "within", "hold"):
            v = (st.get(k) or "").strip() if isinstance(st.get(k), str) else st.get(k)
            if v not in ("", None):
                s[k] = float(v) if isinstance(v, str) and re.fullmatch(r"\d+(\.\d+)?", v) else v
        if st.get("mode") and st["mode"] != "becomes":
            s["mode"] = st["mode"]
        if st.get("uses"):
            s["uses"] = list(st["uses"])
        sc["steps"].append(s)
    return sc


def check(out: Any, values: dict) -> str | None:
    """The job's check: the answer as a scenario must pass the library's checks for its system."""
    system = library.load_system(values["system"])
    problems = library.check_scenario(to_scenario(out, system), system)
    left_out = values.get("_left_out")  # the bake-off's leave-one-out: that scenario is not in the model's library
    if any(s["id"] == f"{system['system']}.{out.get('name')}" and s["id"] != left_out for s in system["scenarios"]):
        problems.append(f"the library already has a scenario named {out.get('name')!r}: pick another name")
    return "; ".join(problems[:6]) or None


def pick_system(sentence: str, lib: dict) -> str | None:
    """The system a sentence is about, by words (rules first); None when it is unclear."""
    words = {"ahu": r"\b(ahu|air handl\w*|economi[sz]\w*|supply fan|mixed air|freezestat)\b",
             "vav": r"\b(vav|box(es)?|terminal|zone|reheat)\b",
             "chw_plant": r"\b(chiller\w*|chilled water)\b",
             "hw_plant": r"\b(boiler\w*|hot water)\b"}
    hits = [k for k, rx in words.items() if k in lib and re.search(rx, sentence, re.I)]
    return hits[0] if len(hits) == 1 else None


def _lines(d: dict, fmt) -> str:
    return "\n".join(f"- {k}: {fmt(v)}" for k, v in d.items())


def values_for(sentence: str, system: dict) -> dict:
    """The prompt's values: the sentence and the system's candidate ids (signals, values, behaviours, inputs)."""
    def sig(s):
        return s["text"] + (f" ({' / '.join(f'{i} = {x}' for i, x in enumerate(s['states']))})" if s.get("states")
                            else f" [{s.get('unit', '')}]")

    def param(p):
        d = (p.get("default") or {}).get("value")
        return f"{p['text']} [{p['unit']}]" + (f" (library default {d:g})" if isinstance(d, (int, float)) and
                                                not (p.get("default") or {}).get("shown") else "")

    import yaml
    return {"sentence": sentence, "system": system["system"], "title": system["title"], "about": system["about"],
            "signals": _lines(system["signals"], sig),
            "params": _lines(system["params"], param),
            "behaviours": _lines(system["behaviours"], lambda b: b["text"]),
            "inputs": _lines(system["inputs"], str),
            "requirements": _lines(system.get("requirements") or {}, str) or "- none",
            "kinds": ", ".join(library.KINDS), "existing": ", ".join(s["id"] for s in system["scenarios"]),
            # every scenario the system has, so the model copies the inputs, magnitudes and windows that work
            "examples": yaml.safe_dump(system["scenarios"], sort_keys=False, allow_unicode=True, width=110)}


def add_scenario(sentence: str, *, project: str, system: str | None = None, router=None, store=None,
                 folder=None, save: bool = True, lib: dict | None = None) -> dict:
    """Ask the model for a scenario from a sentence; keep it only when it passes the checks."""
    from ..ai.jobs import run_job
    from ..ai.providers import ModelError

    lib = lib if lib is not None else library.systems()
    name = system or pick_system(sentence, lib)
    if name not in lib:
        return {"ok": False, "problems": [f"which system? one of {sorted(lib)}" if not system
                                          else f"unknown system {system!r}; known: {sorted(lib)}"]}
    sysdef = lib[name]
    try:
        res = run_job(JOB, values_for(sentence, sysdef), router=router, store=store, project=project)
    except ModelError as e:
        return {"ok": False, "system": name, "problems": [str(e)]}
    sc = to_scenario(res.output, sysdef)
    sc["added_by"] = {"method": "llm", "status": "proposed", "sentence": sentence, "model": res.model,
                      "calls": [a["call"] for a in res.attempts if a.get("call")], "why": res.output.get("why", "")}
    problems = library.check_scenario(sc, sysdef)  # the job checked it already; a second look costs nothing
    if problems:
        return {"ok": False, "system": name, "scenario": sc, "problems": problems}
    out = {"ok": True, "system": name, "scenario": sc, "problems": [], "model": res.model,
           "cost_usd": round(res.cost_usd, 5)}
    if save:
        out["saved_to"] = str(library.save_project_scenario(project, name, sc, folder))
    return out


TOOL = {
    "name": "systest_add_scenario",
    "description": "Add a system test scenario to this building's own scenarios from one sentence (e.g. 'check that "
                   "the lag chiller starts within 10 minutes when the lead trips'). The scenario is checked against "
                   "the system's signals and values; a malformed one is rejected and nothing is saved. Results of "
                   "system tests are always simulated.",
    "input_schema": {"type": "object", "properties": {
        "sentence": {"type": "string", "description": "What to test, in plain words."},
        "system": {"type": "string", "enum": ["ahu", "vav", "chw_plant", "hw_plant"],
                   "description": "Optional: the system type; read from the sentence when left out."}},
        "required": ["sentence"]},
}


def call(args: dict, *, project: str, router=None, store=None, folder=None) -> dict:
    """The agent tool: TOOL's arguments in, a short JSON-ready answer out."""
    r = add_scenario(args["sentence"], project=project, system=args.get("system"), router=router, store=store,
                     folder=folder)
    if not r["ok"]:
        return {"ok": False, "problems": r["problems"]}
    sc = r["scenario"]
    return {"ok": True, "id": sc["id"], "title": sc["title"], "steps": [s["text"] for s in sc["steps"]],
            "saved_to": r.get("saved_to"), "status": "proposed: a person confirms it before it counts"}
