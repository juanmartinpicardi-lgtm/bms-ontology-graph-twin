"""The building's operating state: what each unit and point reads now, for the digital twin and the agent.

No project has a BMS connection yet, so the state is SIMULATED, and only where a state file says so
(`twin_states/<site>.yaml`, today Alpha's demo state). Every value carries `simulated: true`, every screen that shows
one says "simulated", and the agent says so when it uses one.

    st = TwinState.for_tools(tools)          # None: this project has no state file
    st.unit(eq_id)                           # {status, note, kpi, readings: [{id, name, role, value, unit, text}]}
    st.findings(eq_id)                       # what the values say, by rules (below), each citing its points
    st.walk(eq_id)                           # the chain from a unit up to the plant's machines, with the findings
    st.twin()                                # what the twin page needs: per unit status/note/kpi, per point text

Values come from three places, in order: the state file (by template slot role, else by the point's exact name),
then, for the zones of an air handler that cannot reach its supply setpoint, a warm-side default, then the slot role's
typical value (value_model.describe) with a small fixed jitter, so the same page shows the same numbers every time.

The findings are fault-detection rules on slot roles, the same for every project (zone warm with its box wide open,
an air handler's coil at full without reaching its setpoint, a chiller not making its setpoint, a condenser warming too
much, a valve commanded open and not proven open). They are rules, not a model: each says which points it read.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import yaml

from .value_model import DECIMALS, describe

STATES = Path(__file__).resolve().parent / "twin_states"
PREFIX = re.compile(r"^(Airside|Waterside|Utility Bills) ")
WARM = 2.0          # °F over its setpoint: a zone or a supply air temperature is "warm"
FULL = 95           # % open: a valve or damper is "at full"
COND_DT = 14.0      # °F: a condenser warming more than this is short of water (about 10 °F is normal at full load)


def short(label: str) -> str:
    """A unit's name as people say it: "Airside AHU-2" -> "AHU-2"."""
    return PREFIX.sub("", label or "")


def _key(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", (s or "").lower())


@lru_cache(maxsize=8)
def _spec_file(site: str) -> dict | None:
    f = STATES / f"{site}.yaml"
    return yaml.safe_load(f.read_text()) if f.exists() else None


def spec_for(project: str) -> dict | None:
    """The state file for a project's site (both of Alpha's inputs share alpha.yaml), or None."""
    return _spec_file(project.split("/")[0]) if project else None


def _jitter(seed: str, spread: float) -> float:
    h = int(hashlib.sha1(seed.encode()).hexdigest()[:8], 16) / 0xFFFFFFFF
    return (h - 0.5) * 2 * spread


@dataclass
class Reading:
    id: str
    name: str
    role: str | None
    value: float | int | str
    unit: str | None
    text: str
    set_by: str            # "state" (the state file), "warm side", "typical"
    keyed: str = ""        # how the state file named it: "role" or "name"

    def to_dict(self) -> dict:
        return {"id": self.id, "name": self.name, "role": self.role, "value": self.value, "unit": self.unit,
                "text": self.text, "set_by": self.set_by}


@dataclass
class UnitState:
    id: str
    name: str
    template: str | None
    status: str = "normal"
    note: str = ""
    kpi: dict = field(default_factory=dict)
    readings: list[Reading] = field(default_factory=list)

    def by_role(self, role: str) -> Reading | None:
        hits = [r for r in self.readings if r.role == role]
        set_ = [r for r in hits if r.keyed == "role"]
        return (set_ or [r for r in hits if r.keyed != "name"] or hits or [None])[0]

    def num(self, role: str) -> float | None:
        r = self.by_role(role)
        return float(r.value) if r is not None and isinstance(r.value, (int, float)) else None

    def by_name(self, *words: str) -> list[Reading]:
        return [r for r in self.readings if all(w in r.name.lower() for w in words)]


def _fmt(value, unit: str | None) -> str:
    if isinstance(value, str):
        return value
    d = DECIMALS.get(unit or "", 1 if unit else 1)
    txt = f"{value:.{d}f}" if d else f"{round(value)}"
    return f"{txt} {unit}" if unit else txt


class TwinState:
    def __init__(self, spec: dict, tools):
        self.spec, self.tools = spec, tools
        self.title = spec.get("title", "")
        self.units: dict[str, UnitState] = {}
        self._findings: dict[str, list[dict]] = {}
        by_name = {_key(k): v or {} for k, v in (spec.get("units") or {}).items()}
        eqs = [n for n in tools.tree.by_id.values() if n.kind == "equipment"]
        # the air handlers that cannot hold their supply air: their zones run on the warm side
        warm_ahus = set()
        for n in eqs:
            vals = (by_name.get(_key(short(n.label))) or {}).get("values") or {}
            st, sp = vals.get("supply_temp"), vals.get("supply_temp_sp")
            if isinstance(st, (int, float)) and isinstance(sp, (int, float)) and st - sp > WARM:
                warm_ahus.add(n.id)
        fed_by = {}
        for s, d, _m, _p in tools.feeds:
            fed_by.setdefault(d, []).append(s)
        for n in eqs:
            u = by_name.get(_key(short(n.label))) or {}
            warm = any(a in warm_ahus for a in fed_by.get(n.id, []))
            self.units[n.id] = self._unit(n, u, warm)

    @classmethod
    def for_tools(cls, tools) -> "TwinState | None":
        spec = spec_for(getattr(tools, "project", "") or "")
        if spec is None:
            return None
        cached = getattr(tools, "_twin_state", None)
        if cached is None:
            cached = cls(spec, tools)
            tools._twin_state = cached
        return cached

    # building the state ------------------------------------------------------------------------------------------

    def _unit(self, n, u: dict, warm: bool) -> UnitState:
        tpl = n.attrs.get("template")
        roles, _ = self.tools._slot_roles(n)
        vals = {(_key(k)): v for k, v in (u.get("values") or {}).items()}
        st = UnitState(n.id, short(n.label), tpl, u.get("status", "normal"), u.get("note", ""))
        zone = u.get("zone") or {}
        for p, _ctx in self.tools._points(n):
            role = roles.get(p.id)
            spec = describe(p.cls, role, template=tpl, label=p.label)
            unit = spec.get("unit")
            keyed = "name" if _key(p.label) in vals else "role" if _key(role or "~") in vals else ""
            given = vals.get(_key(p.label)) if keyed == "name" else vals.get(_key(role or "~"))
            text = None
            if given is not None:
                if isinstance(given, dict):
                    text, given = given.get("text"), given.get("value")
                value, by = given, "state"
            else:
                value, by = self._typical(n, p, role, spec, warm), ("warm side" if warm and tpl == "vav" else "typical")
            if spec.get("kind") == "binary" and isinstance(value, (int, float)) and spec.get("states") and text is None:
                value = spec["states"][1 if value else 0]
            st.readings.append(Reading(p.id, p.label, role, value, unit if not isinstance(value, str) else None,
                                       text or _fmt(value, unit if not isinstance(value, str) else None), by,
                                       keyed))
        if tpl == "vav" or zone:
            t = zone.get("temp", st.num("zone_temp") if st.num("zone_temp") is not None else 72.0)
            sp = zone.get("sp", st.num("occ_cooling_sp") or 72)
            st.kpi = {"temp": round(t, 1), "sp": sp,
                      "flow": round(zone.get("flow", st.num("airflow") or 600)),
                      "damper": round(zone.get("damper", st.num("damper") or 50))}
            if "status" not in u:
                d = abs(t - sp)
                st.status = "alarm" if d > 4 else "warning" if d > 2.2 else "normal"
                st.note = "" if st.status == "normal" else (
                    f"Zone {t:.1f} °F vs setpoint {sp} °F" + (", damper 100 % open" if st.kpi["damper"] >= 100 else ""))
        else:
            seed = n.id
            st.kpi = {"load": u.get("load", round(45 + _jitter(seed + "load", 20))),
                      "speed": u.get("speed", round(0.7 + _jitter(seed + "speed", 0.2), 2))}
        return st

    def _typical(self, n, p, role, spec, warm: bool):
        seed = n.id + "|" + p.id
        base = spec.get("base", 0)
        if spec.get("kind") == "binary":
            return base
        unit = spec.get("unit")
        if role == "outside_temp" and self.spec.get("outside_air") is not None:
            return self.spec["outside_air"]
        if warm and role == "zone_temp":
            return round(73.2 + _jitter(seed, 0.6), 1)
        if warm and role == "damper":
            return round(84 + _jitter(seed, 8))
        if role in ("occ_cooling_sp",):
            return 72
        if unit == "°F":
            return round(base + _jitter(seed, 0.8 if role == "zone_temp" else 0.4), 1)
        if unit == "%":
            return max(0, min(100, round(base + _jitter(seed, 15))))
        lo, hi = (spec.get("range") or [0, 0])[:2]
        v = base + _jitter(seed, max(0.0, (hi - lo) * 0.05))
        d = DECIMALS.get(unit or "", 1)
        return round(v, d) if d else round(v)

    # reading it --------------------------------------------------------------------------------------------------

    def unit(self, eq_id: str) -> UnitState | None:
        return self.units.get(eq_id)

    def findings(self, eq_id: str) -> list[dict]:
        """What the values say about one unit, by the rules in the module docstring. Each finding: kind, says (one
        sentence), points (ids it read), cause_is (here | upstream | controls | downstream)."""
        if eq_id in self._findings:
            return self._findings[eq_id]
        st = self.units.get(eq_id)
        out: list[dict] = []
        if st is None:
            return out
        ids = lambda *rs: [r.id for r in rs if r is not None]  # noqa: E731
        if st.template == "vav" or "temp" in st.kpi:
            t, sp = st.num("zone_temp") or st.kpi.get("temp"), st.num("occ_cooling_sp") or st.kpi.get("sp")
            d, af, afsp = st.num("damper"), st.num("airflow"), st.num("airflow_sp")
            if t is not None and sp is not None and t - sp > WARM:
                base = ids(st.by_role("zone_temp"), st.by_role("occ_cooling_sp"))
                if d is not None and d >= FULL and af is not None and (afsp is None or af >= 0.9 * afsp):
                    out.append({"kind": "zone_warm_box_at_full", "cause_is": "upstream", "points": base + ids(
                        st.by_role("damper"), st.by_role("airflow"), st.by_role("airflow_sp")),
                        "says": f"{st.name} is {t:.1f} °F against {sp:g} °F with its damper {d:.0f} % open and "
                                f"{af:.0f}" + (f" of {afsp:.0f}" if afsp else "") + " cfm: the box is doing its job, "
                                "so the air it gets is not cold enough (look upstream)."})
                elif d is not None and d >= FULL and af is not None and afsp and af < 0.8 * afsp:
                    out.append({"kind": "zone_warm_airflow_short", "cause_is": "here", "points": base + ids(
                        st.by_role("damper"), st.by_role("airflow"), st.by_role("airflow_sp")),
                        "says": f"{st.name} is {t:.1f} °F with its damper {d:.0f} % open but only {af:.0f} of "
                                f"{afsp:.0f} cfm: the damper or its actuator, or the duct pressure."})
                elif d is not None and d < 60:
                    out.append({"kind": "zone_warm_box_not_opening", "cause_is": "controls",
                                "points": base + ids(st.by_role("damper")),
                                "says": f"{st.name} is {t:.1f} °F but its damper is only {d:.0f} % open: the box's "
                                        "control (setpoint, sensor or loop), not the air supply."})
                else:
                    out.append({"kind": "zone_warm", "cause_is": "upstream", "points": base,
                                "says": f"{st.name} is {t:.1f} °F against {sp:g} °F."})
        if st.template == "ahu":
            sat, sp, cv = st.num("supply_temp"), st.num("supply_temp_sp"), st.num("cooling_valve")
            if sat is not None and sp is not None and sat - sp > WARM:
                pts = ids(st.by_role("supply_temp"), st.by_role("supply_temp_sp"), st.by_role("cooling_valve"))
                if cv is not None and cv >= FULL:
                    out.append({"kind": "coil_at_full", "cause_is": "upstream", "points": pts,
                                "says": f"{st.name}'s supply air is {sat:.1f} °F against {sp:g} °F with its cooling "
                                        f"valve {cv:.0f} % open: the coil is at full, so the chilled water is too warm "
                                        "or too little (look at the plant)."})
                else:
                    out.append({"kind": "supply_warm_valve_not_open", "cause_is": "controls", "points": pts,
                                "says": f"{st.name}'s supply air is {sat:.1f} °F against {sp:g} °F but its cooling "
                                        f"valve is only {cv or 0:.0f} % open: the valve, its actuator or the loop."})
            elif cv is not None and cv >= 90 and sat is not None and sp is not None:
                out.append({"kind": "coil_near_limit", "cause_is": "upstream", "points": ids(
                    st.by_role("supply_temp"), st.by_role("cooling_valve")),
                    "says": f"{st.name} still holds {sat:.1f} °F but its cooling valve is {cv:.0f} % open: little "
                            "cooling left."})
        if st.template == "chiller":
            run = st.by_role("status")
            on = run is not None and str(run.value).upper() in ("RUN", "ON", "1")
            lvg, sp, ent = st.num("chw_leaving_temp"), st.num("chw_leaving_sp"), st.num("chw_entering_temp")
            ce, cl = st.num("cw_entering_temp"), st.num("cw_leaving_temp")
            if on and lvg is not None and sp is not None and lvg - sp > WARM:
                out.append({"kind": "chw_above_setpoint", "cause_is": "here", "points": ids(
                    st.by_role("chw_leaving_temp"), st.by_role("chw_leaving_sp"), st.by_role("chw_entering_temp"), run),
                    "says": f"{st.name} runs and leaves water at {lvg:.1f} °F against {sp:g} °F"
                            + (f" (it comes back at {ent:.1f} °F, so it is loaded)" if ent else "") + "."})
            if on and ce is not None and cl is not None and cl - ce > COND_DT:
                out.append({"kind": "condenser_flow_low", "cause_is": "here", "points": ids(
                    st.by_role("cw_entering_temp"), st.by_role("cw_leaving_temp")),
                    "says": f"The water through {st.name}'s condenser warms {cl - ce:.1f} °F ({ce:.1f} to {cl:.1f} °F); "
                            "about 10 °F is normal at full load, so too little condenser water flows."})
            # a valve commanded open whose "… OPEN" end switch says it is not
            for cmd in st.readings:
                if not re.search(r"\biso\b|isolation", cmd.name, re.I) or cmd.name.upper().endswith(" OPEN"):
                    continue
                sw = next((r for r in st.readings if _key(r.name) == _key(cmd.name + " OPEN")), None)
                opened = isinstance(cmd.value, (int, float)) and cmd.value >= 50 or str(cmd.value).upper().startswith(
                    ("OPEN", "ON"))
                proven = sw is not None and (str(sw.value).upper().startswith(("ON", "OPEN", "RUN"))
                                             or (isinstance(sw.value, (int, float)) and sw.value >= 1))
                if on and opened and sw is not None and not proven:
                    side = "condenser" if re.search(r"cond", cmd.name, re.I) else "evaporator" if re.search(
                        r"evap", cmd.name, re.I) else "isolation"
                    out.append({"kind": "valve_not_proven_open", "cause_is": "here", "points": [cmd.id, sw.id],
                                "side": side,
                                "says": f"{cmd.name} is commanded open but its open switch ({sw.name}) says it is not: "
                                        f"the {side} isolation valve is stuck or only partly open."})
        self._findings[eq_id] = out
        return out

    def walk(self, eq_id: str) -> dict:
        """From a unit up its feeds to the plant, then the plant's running machines: each link with its findings, and
        the likely cause: the deepest link whose finding is its own (cause_is here or controls), else the deepest
        with any finding."""
        tools = self.tools
        chain = [eq_id] + [x["id"] for x in tools.upstream(eq_id)["nodes"]]
        # a plant feeds the air handler; its machines are its parts (a chiller is part of the chilled water plant)
        extra = []
        for i in chain:
            n = tools.tree.by_id.get(i)
            for c in (n.children if n is not None else []):
                zone = "temp" in (self.units.get(c.id) or UnitState("", "", None)).kpi
                if c.kind == "equipment" and not zone and c.id not in chain and self.findings(c.id):
                    extra.append(c.id)
        links = []
        for i in chain + extra:
            st = self.units.get(i)
            if st is None:
                continue
            links.append({"id": i, "name": st.name, "status": st.status, "note": st.note,
                          "findings": self.findings(i)})
        own = [x for x in links if any(f["cause_is"] in ("here", "controls") for f in x["findings"])]
        any_ = [x for x in links if x["findings"]]
        cause = (own or any_)[-1] if (own or any_) else None
        root = None
        if cause is not None:
            f = next((f for f in cause["findings"] if f["kind"] == "valve_not_proven_open"),
                     next((f for f in cause["findings"] if f["cause_is"] in ("here", "controls")), cause["findings"][0]))
            root = {"id": cause["id"], "name": cause["name"], "finding": f}
        path = [x["id"] for x in links if x["findings"] or x["id"] == eq_id]
        if root and root["id"] not in path:
            path.append(root["id"])
        # neighbours: the other zones on the same air handler, when the start is a zone
        siblings = None
        st0 = self.units.get(eq_id)
        if st0 is not None and "temp" in st0.kpi:
            ahu = next((x["id"] for x in tools.upstream(eq_id)["nodes"]
                        if (self.units.get(x["id"]) or UnitState("", "", None)).template == "ahu"), None)
            if ahu:
                zones = [d["id"] for d in tools.downstream(ahu)["nodes"] if "temp" in (self.units.get(d["id"]) or
                                                                                      UnitState("", "", None)).kpi]
                warm = [z for z in zones if z != eq_id and self.units[z].kpi["temp"] - self.units[z].kpi["sp"] > WARM]
                siblings = {"air_handler": self.units[ahu].name, "zones": len(zones),
                            "warm": [{"id": z, "name": self.units[z].name, "temp": self.units[z].kpi["temp"]}
                                     for z in sorted(warm, key=lambda z: -self.units[z].kpi["temp"])][:8],
                            "warm_count": len(warm)}
        return {"simulated": True, "state": self.title, "links": links, "likely_cause": root, "path": path,
                "same_air_handler": siblings}

    def twin(self) -> dict:
        """What the twin page shows: per unit its status, note and tiles; per point the reading's text."""
        return {"title": self.title, "simulated": True, "hour": self.spec.get("hour"),
                "units": {i: {"status": s.status, "note": s.note, **s.kpi} for i, s in self.units.items()},
                "values": {r.id: r.text for s in self.units.values() for r in s.readings}}


def read_values(tools, node_id: str) -> dict:
    """The agent's read_values tool (agent_tools.GraphTools.read_values): one unit's readings and findings."""
    st = TwinState.for_tools(tools)
    if st is None:
        return {"simulated": False, "note": "This project has no operating values: no BMS is connected and it has no "
                                            "demo state. Say what the graph and the sequences state, and what to "
                                            "check on site."}
    n = tools._get(node_id)
    eq = n if n.kind == "equipment" else tools._equipment_of(n)
    if eq is None or eq.id not in st.units:
        return {"error": f"{node_id} is not a unit with values"}
    u = st.units[eq.id]
    roles = [r for r in u.readings if r.role or r.set_by == "state"]
    return {"simulated": True, "state": st.title,
            "note": "SIMULATED demo values, not a BMS reading. Say they are simulated.",
            "unit": {"id": u.id, "name": u.name, "status": u.status, "note": u.note, **u.kpi},
            "readings": [r.to_dict() for r in (roles or u.readings)[:40]],
            "findings": st.findings(eq.id)}
