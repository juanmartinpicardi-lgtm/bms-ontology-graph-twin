"""The scenario library (`knowledge_model/tests/<system>.yaml`): scenarios as data, one file per system type.

A system file holds:
    system, title, families    which sequences and units it applies to (the sequence reader's families)
    signals                    what the simulation exposes, each with its unit and the graph points it stands for
    inputs                     what a scenario's events may set (load, outdoor temperature, a fault, a sensor fault)
    params                     numbers a scenario uses (setpoints, timers, limits): where to find them in this
                               building's sequence, and the Guideline 36 or library default when the sequence is silent
    behaviours                 things the sequence must say the controls do ("the freezestat stops the supply fan")
    scenarios                  each with a setup, timed events and steps

A step is a condition on signals and params, checked on the simulated trace:
    after    the event it is timed from (default: the start)
    within   how long it has, a param name, a number of seconds or "10 min"
    expect   the condition, e.g. "lag.run == 1" or "abs(supply_t - supply_sp) <= 1.5"
    mode     becomes (true at some time in the window, default), holds (true all through it), never (never true)
    text     the expectation in plain words, with {param} filled in
    uses     the params and behaviours it rests on: their citations are the step's citations

`check_scenario` is the schema check: the loader and the add-a-scenario-from-a-sentence function (author.py) both use
it, so a malformed scenario never runs.
"""
from __future__ import annotations

import ast
import functools
import re
from pathlib import Path

import jsonschema
import yaml

ROOT = Path(__file__).resolve().parents[3]
TESTS_DIR = ROOT / "knowledge_model/tests"
KINDS = ("startup", "staging", "rotation", "failover", "changeover", "sensor_fault", "shutdown", "economizer",
         "freeze", "alarm", "control", "safety", "other")
MODES = ("becomes", "holds", "never")

STEP_SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["id", "text", "expect"],
    "properties": {
        "id": {"type": "string", "pattern": r"^[a-z0-9_]+$"},
        "text": {"type": "string", "minLength": 8},
        "after": {"type": "string"},
        "start": {"type": ["number", "string"]},
        "within": {"type": ["number", "string"]},
        "hold": {"type": ["number", "string"]},
        "expect": {"type": "string", "minLength": 3},
        "mode": {"enum": list(MODES)},
        "uses": {"type": "array", "items": {"type": "string"}},
        "requires": {"type": "array", "items": {"type": "string"}},
    },
}
SCENARIO_SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["id", "title", "kind", "steps"],
    "properties": {
        "id": {"type": "string", "pattern": r"^[a-z0-9_]+\.[a-z0-9_]+$"},
        "title": {"type": "string", "minLength": 3},
        "kind": {"enum": list(KINDS)},
        "about": {"type": "string"},
        "requires": {"type": "array", "items": {"type": "string"}},
        "setup": {"type": "object"},
        "events": {"type": "array", "items": {
            "type": "object", "additionalProperties": False, "required": ["name", "at"],
            "properties": {"name": {"type": "string", "pattern": r"^[a-z0-9_]+$"},
                           "at": {"type": ["number", "string"]},
                           "set": {"type": "object"},
                           "days": {"type": "number", "minimum": 0}}}},
        "duration": {"type": ["number", "string"]},
        "steps": {"type": "array", "minItems": 1, "items": STEP_SCHEMA},
        "added_by": {"type": "object"},
    },
}
SOURCES = ("g36", "library")
DEFAULT_SCHEMA = {"type": "object", "required": ["source", "cite"],
                  "properties": {"value": {}, "source": {"enum": list(SOURCES)}, "cite": {"type": "string"}}}
SYSTEM_SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["system", "title", "families", "model", "signals", "inputs", "params", "behaviours", "scenarios"],
    "properties": {
        "system": {"type": "string"}, "title": {"type": "string"}, "about": {"type": "string"}, "dt": {"type": "number"},
        "families": {"type": "array", "items": {"type": "string"}},
        "model": {"type": "string"},
        "signals": {"type": "object", "additionalProperties": {
            "type": "object", "required": ["text"],
            "properties": {"text": {"type": "string"}, "unit": {"type": "string"},
                           "states": {"type": "array", "items": {"type": "string"}},
                           "points": {"type": "array"}, "of": {"type": "string"}}}},
        "inputs": {"type": "object"},
        "params": {"type": "object", "additionalProperties": {
            "type": "object", "required": ["text", "unit", "default"],
            "properties": {"text": {"type": "string"}, "unit": {"type": "string"}, "find": {"type": "object"},
                           "attr": {"type": "string"}, "default": DEFAULT_SCHEMA}}},
        "behaviours": {"type": "object", "additionalProperties": {
            "type": "object", "required": ["text", "default"],
            "properties": {"text": {"type": "string"}, "find": {"type": "object"}, "default": DEFAULT_SCHEMA}}},
        "requirements": {"type": "object"},
        "scenarios": {"type": "array", "items": SCENARIO_SCHEMA},
    },
}

# durations -------------------------------------------------------------------------------------------------------

DURATION = re.compile(r"^\s*(?P<v>\d+(?:\.\d+)?)\s*(?P<u>s|sec|seconds?|min|minutes?|h|hours?|days?)?\s*$", re.I)
SUM = re.compile(r"^\s*(?P<a>[a-z0-9_]+)\s*(?P<op>[+-])\s*(?P<b>[0-9.]+\s*[a-z]*)\s*$")
TIME_UNITS = {"s": 1, "min": 60, "h": 3600, "day": 86400, "week": 604800}


def seconds(x, params: dict | None = None) -> float:
    """A duration in seconds: a number (seconds), "10 min", a param name whose value is a time, or a param plus or
    minus a duration ("pump_off_delay + 60")."""
    if isinstance(x, (int, float)):
        return float(x)
    if params is not None and x in params:
        return float(params[x])
    if m := SUM.match(str(x)):
        base = seconds(m.group("a"), params)
        return base + seconds(m.group("b")) * (1 if m.group("op") == "+" else -1)
    m = DURATION.match(str(x))
    if not m:
        raise ValueError(f"not a duration or a time param: {x!r}")
    u = (m.group("u") or "s").lower()
    return float(m.group("v")) * (60 if u.startswith("min") else 3600 if u.startswith("h") else
                                  86400 if u.startswith("day") else 1)


def is_duration(x, time_params: set[str]) -> bool:
    if isinstance(x, (int, float)):
        return x >= 0
    if (m := SUM.match(str(x))) and m.group("a") in time_params:
        return bool(DURATION.match(m.group("b")))
    return x in time_params or bool(DURATION.match(str(x)))


# the condition language ------------------------------------------------------------------------------------------

FUNCS = {"abs": abs, "min": min, "max": max}
_CMP = {ast.Eq: lambda a, b: a == b, ast.NotEq: lambda a, b: a != b, ast.Lt: lambda a, b: a < b,
        ast.LtE: lambda a, b: a <= b, ast.Gt: lambda a, b: a > b, ast.GtE: lambda a, b: a >= b}
_BIN = {ast.Add: lambda a, b: a + b, ast.Sub: lambda a, b: a - b, ast.Mult: lambda a, b: a * b,
        ast.Div: lambda a, b: a / b if b else float("inf")}


def _dotted(node) -> str | None:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute) and (base := _dotted(node.value)):
        return f"{base}.{node.attr}"
    return None


@functools.lru_cache(maxsize=4096)
def parse(expr: str) -> ast.Expression:
    """Parse a condition; only comparisons, and/or/not, + - * /, abs/min/max, numbers and dotted names."""
    tree = ast.parse(expr, mode="eval")
    for node in ast.walk(tree):
        if isinstance(node, (ast.Expression, ast.Compare, ast.BoolOp, ast.And, ast.Or, ast.Not, ast.USub,
                             ast.Load, ast.Name, ast.Attribute, ast.Constant, *_CMP, *_BIN)):
            if isinstance(node, ast.Constant) and not isinstance(node.value, (int, float)):
                raise ValueError(f"only numbers are allowed as constants: {node.value!r}")
            name = node.attr if isinstance(node, ast.Attribute) else node.id if isinstance(node, ast.Name) else ""
            if name.startswith("_"):
                raise ValueError(f"names may not start with _: {name!r}")
            continue
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.Not, ast.USub)):
            continue
        if isinstance(node, ast.BinOp) and type(node.op) in _BIN:
            continue
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in FUNCS \
                and not node.keywords:
            continue
        raise ValueError(f"not allowed in a condition: {type(node).__name__}")
    return tree


def names(expr: str) -> set[str]:
    """The dotted names a condition reads (signals and params), not the function names."""
    out: set[str] = set()

    def walk(n):
        if isinstance(n, (ast.Name, ast.Attribute)):
            out.add(_dotted(n))
        elif isinstance(n, ast.Call):
            for a in n.args:
                walk(a)
        else:
            for c in ast.iter_child_nodes(n):
                walk(c)
    walk(parse(expr))
    return out


def evaluate(expr: str, env: dict) -> float | bool:
    def ev(n):
        if isinstance(n, ast.Expression):
            return ev(n.body)
        if isinstance(n, ast.Constant):
            return n.value
        if isinstance(n, (ast.Name, ast.Attribute)):
            return env[_dotted(n)]
        if isinstance(n, ast.UnaryOp):
            v = ev(n.operand)
            return (not v) if isinstance(n.op, ast.Not) else -v
        if isinstance(n, ast.BinOp):
            return _BIN[type(n.op)](ev(n.left), ev(n.right))
        if isinstance(n, ast.BoolOp):
            vals = (ev(v) for v in n.values)
            return all(vals) if isinstance(n.op, ast.And) else any(vals)
        if isinstance(n, ast.Compare):
            left = ev(n.left)
            for op, c in zip(n.ops, n.comparators):
                right = ev(c)
                if not _CMP[type(op)](left, right):
                    return False
                left = right
            return True
        if isinstance(n, ast.Call):
            return FUNCS[n.func.id](*[ev(a) for a in n.args])
        raise ValueError(type(n).__name__)
    return ev(parse(expr))


# loading and checking --------------------------------------------------------------------------------------------

TEXT_PARAM = re.compile(r"\{([a-z0-9_]+)\}")


def timing_param(x) -> str | None:
    """The param a step's timing names ("lag_delay", "pump_off_delay + 60"), or None."""
    if not isinstance(x, str):
        return None
    m = SUM.match(x)
    return m.group("a") if m else x


def time_params(system: dict) -> set[str]:
    return {k for k, p in system["params"].items() if p["unit"] in ("s", "min", "h", "day", "week")}


def check_scenario(sc: dict, system: dict) -> list[str]:
    """Every reason a scenario cannot run on this system (empty when it is fine): the schema, then the meaning:
    events set known inputs, steps are timed from known events, conditions parse and read known signals and params,
    every {param} in the text is known, and every step ends up with at least one citation."""
    problems = []
    try:
        jsonschema.validate(sc, SCENARIO_SCHEMA)
    except jsonschema.ValidationError as e:
        where = "/".join(str(p) for p in e.absolute_path)
        return [f"schema{' at ' + where if where else ''}: {e.message}"]
    sid = sc["id"]
    if sid.split(".")[0] != system["system"]:
        problems.append(f"{sid}: the id must start with '{system['system']}.'")
    inputs, signals, params, behaviours = (system["inputs"], system["signals"], system["params"],
                                           system["behaviours"])
    tparams = time_params(system)
    known = set(signals) | set(params)
    requirements = set(system.get("requirements", {}))
    for r in sc.get("requires", []):
        if r not in requirements:
            problems.append(f"{sid}: unknown requirement {r!r} (known: {sorted(requirements)})")
    for k in (sc.get("setup") or {}):
        if k not in inputs:
            problems.append(f"{sid}: setup sets {k!r}, which is not an input")
    events = {"start"}
    for ev in sc.get("events", []):
        if ev["name"] in events:
            problems.append(f"{sid}: event {ev['name']!r} is named twice")
        events.add(ev["name"])
        if not is_duration(ev["at"], tparams):
            problems.append(f"{sid}: event {ev['name']!r} has a bad time {ev['at']!r}")
        for k in (ev.get("set") or {}):
            if k not in inputs:
                problems.append(f"{sid}: event {ev['name']!r} sets {k!r}, which is not an input")
        if not ev.get("set") and not ev.get("days"):
            problems.append(f"{sid}: event {ev['name']!r} changes nothing")
    if "duration" in sc and not is_duration(sc["duration"], tparams):
        problems.append(f"{sid}: bad duration {sc['duration']!r}")
    seen = set()
    for st in sc["steps"]:
        where = f"{sid}/{st['id']}"
        if st["id"] in seen:
            problems.append(f"{where}: step id used twice")
        seen.add(st["id"])
        if st.get("after", "start") not in events:
            problems.append(f"{where}: timed from unknown event {st.get('after')!r}")
        for k in ("start", "within", "hold"):
            if k in st and not is_duration(st[k], tparams):
                problems.append(f"{where}: {k} must be a duration or a time param, not {st[k]!r}")
        try:
            used = names(st["expect"])
        except (SyntaxError, ValueError) as e:
            problems.append(f"{where}: the condition does not parse ({e})")
            used = set()
        for n in sorted(used - known):
            problems.append(f"{where}: {n!r} is not a signal or param of {system['system']}")
        for n in TEXT_PARAM.findall(st["text"]):
            if n not in params:
                problems.append(f"{where}: the text names {{{n}}}, which is not a param")
        for u in st.get("uses", []):
            if u not in params and u not in behaviours:
                problems.append(f"{where}: uses {u!r}, which is not a param or behaviour")
        for r in st.get("requires", []):
            if r not in requirements:
                problems.append(f"{where}: unknown requirement {r!r}")
        cited = set(st.get("uses", [])) | (used & set(params)) | set(TEXT_PARAM.findall(st["text"]))
        cited |= {timing_param(st[k]) for k in ("within", "start", "hold") if timing_param(st.get(k)) in params}
        if not cited:
            problems.append(f"{where}: no citation: name the params or behaviours it rests on in `uses`")
    return problems


def check_system(system: dict) -> list[str]:
    try:
        jsonschema.validate(system, SYSTEM_SCHEMA)
    except jsonschema.ValidationError as e:
        return [f"{system.get('system', '?')}: schema at {'/'.join(map(str, e.absolute_path))}: {e.message}"]
    problems = [f"{system['system']}: {n!r} is both a signal and a param"
                for n in sorted(set(system["signals"]) & set(system["params"]))]
    problems += [f"{system['system']}: {n!r} is both a param and a behaviour"
                 for n in sorted(set(system["params"]) & set(system["behaviours"]))]
    for name, s in system["signals"].items():
        if s.get("of") and s["of"] not in ("unit", "units", "lead", "lag"):
            problems.append(f"{system['system']}: signal {name!r} has an unknown `of`")
    ids = [sc["id"] for sc in system["scenarios"]]
    problems += [f"{system['system']}: scenario {i!r} is defined twice" for i in sorted({i for i in ids
                                                                                      if ids.count(i) > 1})]
    for sc in system["scenarios"]:
        problems += check_scenario(sc, system)
    return problems


@functools.cache
def _load(path: str, mtime: float) -> dict:
    return yaml.safe_load(Path(path).read_text())


def load_system(name: str, tests_dir: Path = TESTS_DIR) -> dict:
    path = tests_dir / f"{name}.yaml"
    system = _load(str(path), path.stat().st_mtime)
    if problems := check_system(system):
        raise ValueError(f"{path.name}: " + "; ".join(problems[:5]))
    return system


def systems(tests_dir: Path = TESTS_DIR) -> dict[str, dict]:
    """Every system file of the library, checked."""
    return {p.stem: load_system(p.stem, tests_dir) for p in sorted(tests_dir.glob("*.yaml"))}


def kinds_covered(system: dict) -> list[str]:
    return sorted({sc["kind"] for sc in system["scenarios"]})


# a project's own scenarios ------------------------------------------------------------------------------------
# Scenarios added for one building (systest.author: from a sentence) live in that project's file, never in the shared
# library: data/systest/<project>.yaml, {system: [scenario, ...]}. They run alongside the library's.

PROJECT_DIR = ROOT / "data/systest"


def project_file(project: str, folder: Path | None = None) -> Path:
    slug = re.sub(r"[^a-z0-9_-]+", "_", project.lower()).strip("_") or "project"
    return (folder or PROJECT_DIR) / f"{slug}.yaml"


def project_scenarios(project: str, folder: Path | None = None) -> dict[str, list[dict]]:
    p = project_file(project, folder)
    return (yaml.safe_load(p.read_text()) or {}) if p.exists() else {}


def save_project_scenario(project: str, system: str, scenario: dict, folder: Path | None = None) -> Path:
    """Add (or replace, by id) one scenario in the project's file."""
    p = project_file(project, folder)
    data = project_scenarios(project, folder)
    data[system] = [s for s in data.get(system, []) if s["id"] != scenario["id"]] + [scenario]
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True, width=120))
    return p


def with_project(project: str, lib: dict | None = None, folder: Path | None = None) -> dict[str, dict]:
    """The library with the project's own scenarios added to their systems. A project scenario that no longer passes
    the checks (the library changed under it) is left out with its problems listed in system['skipped']."""
    lib = dict(lib if lib is not None else systems())
    for name, extra in project_scenarios(project, folder).items():
        if name not in lib:
            continue
        base = lib[name]
        have = {s["id"] for s in base["scenarios"]}
        keep, skipped = [], []
        for sc in extra:
            problems = check_scenario(sc, base) + ([f"{sc['id']}: the library has this id"] if sc["id"] in have else [])
            (skipped.append({"id": sc.get("id"), "problems": problems}) if problems else keep.append(sc))
        lib[name] = base | {"scenarios": base["scenarios"] + keep, "skipped": skipped}
    return lib
