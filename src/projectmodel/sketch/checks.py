"""Does the sketch show a working system? Rules on the topology a sketch was read as (plan-delivery D10).

Each problem names the units it is about, says what is missing in plain words, and carries the pieces that would fix
it (`fix`: units and links to add, every one marked assumed). The agent then asks the person: interpret it (the
pieces become proposals, marked assumed) or keep it as drawn? The answer goes to the D5 journal (propose.py).

    pump_no_loop           a pump that nothing comes back to: it is on no closed loop of feeds links
    vav_no_air_source      a VAV box that no air handler, rooftop unit or fan feeds
    chiller_no_condenser   a chiller not marked air-cooled, with no cooling tower or condenser water pump on it
    boiler_no_pump         a boiler that no pump is on the loop of
    controller_no_network  a field controller on no network trunk, on a drawing that shows controllers
    network_no_supervisor  a trunk with controllers and no supervisory controller on it

Flow checks (the first four) are skipped on a riser: a controls riser shows the network, not the pipes and ducts.
"""
from __future__ import annotations

import re

from .rules import CONTROLLERS, NETWORKS

AIR_SOURCES = ("AHU", "RTU", "Supply_Fan", "Fan", "FCU")
TERMINALS = ("VAV", "RVAV")
KINDS = ("pump_no_loop", "vav_no_air_source", "chiller_no_condenser", "boiler_no_pump", "controller_no_network",
         "network_no_supervisor")
QUESTION = ("Interpret it (I'll add the missing pieces as proposals, marked as assumed), or keep it as drawn?")


def _is(km, cls: str | None, *of: str) -> bool:
    return bool(cls) and any(cls == o or (cls in km.classes and o in km.classes and km.is_a(cls, o)) for o in of)


def _next_tag(tags: set[str], prefix: str) -> str:
    nums = [int(m.group(1)) for t in tags if (m := re.match(rf"^{re.escape(prefix)}-(\d+)$", t))]
    return f"{prefix}-{max(nums, default=0) + 1}"


def _cycle_through(start: str, out: dict[str, set[str]]) -> bool:
    seen, stack = set(), list(out.get(start, ()))
    while stack:
        n = stack.pop()
        if n == start:
            return True
        if n in seen:
            continue
        seen.add(n)
        stack.extend(out.get(n, ()))
    return False


def _reach(start: str, out: dict[str, set[str]]) -> list[str]:
    seen, order, stack = {start}, [], list(out.get(start, ()))
    while stack:
        n = stack.pop(0)
        if n in seen:
            continue
        seen.add(n)
        order.append(n)
        stack.extend(out.get(n, ()))
    return order


def _component(start: str, links: list[dict]) -> set[str]:
    adj: dict[str, set[str]] = {}
    for ln in links:
        if ln["rel"] == "feeds":
            adj.setdefault(ln["src"], set()).add(ln["dst"])
            adj.setdefault(ln["dst"], set()).add(ln["src"])
    return set(_reach(start, adj)) | {start}


def _centre(r):
    return ((r[0] + r[2]) / 2, (r[1] + r[3]) / 2) if r else (0.5, 0.5)


def _near(u: dict, others: list[dict]) -> dict:
    cx, cy = _centre(u.get("region"))
    return min(others, key=lambda o: (_centre(o.get("region"))[0] - cx) ** 2 + (_centre(o.get("region"))[1] - cy) ** 2)


def _unit(tag, cls, kind="equipment", why=""):
    return {"tag": tag, "class": cls, "kind": kind, "assumed": True, "why": why}


def _link(src, rel, dst, medium="", why=""):
    return {"src": src, "rel": rel, "dst": dst, "medium": medium, "assumed": True, "why": why}


def problems(topo: dict, km) -> list[dict]:
    units = {u["tag"]: u for u in topo["units"]}
    links = topo["links"]
    tags = set(units)
    feeds_out: dict[str, set[str]] = {}
    feeds_in: dict[str, set[str]] = {}
    for ln in links:
        if ln["rel"] == "feeds":
            feeds_out.setdefault(ln["src"], set()).add(ln["dst"])
            feeds_in.setdefault(ln["dst"], set()).add(ln["src"])
    has_ctl = any(u["class"] in CONTROLLERS + NETWORKS for u in units.values())
    flow = topo.get("kind") != "riser" and not (has_ctl and not feeds_out)
    found: list[dict] = []
    added: set[str] = set()

    def new_tag(prefix: str) -> str:
        t = _next_tag(tags | added, prefix)
        added.add(t)
        return t

    if flow:
        for t, u in units.items():
            if not _is(km, u["class"], "Pump") or _cycle_through(t, feeds_out):
                continue
            down = _reach(t, feeds_out)
            sinks = [n for n in down if not feeds_out.get(n)] or down[-1:]
            fix = {"units": [], "links": [_link(s, "feeds", t, "", f"the return from {s} back to {t}, to close the "
                                               "loop") for s in sinks]}
            if not down:  # a pump on its own: it feeds the one source of its medium on the sheet, if there is one
                src = [o for o in units.values() if _is(km, o["class"], "Chiller", "Boiler", "Heat_Exchanger")]
                if len(src) == 1:
                    s = src[0]["tag"]
                    fix["links"] = [_link(t, "feeds", s, "", f"{t} pumps through {s}"),
                                    _link(s, "feeds", t, "", f"the return from {s}")]
            found.append({"kind": "pump_no_loop", "units": [t],
                          "message": f"{t} is a pump with no loop: nothing comes back to it.", "fix": fix})
        for t, u in units.items():
            if not _is(km, u["class"], *TERMINALS) or feeds_in.get(t):
                continue
            sources = [o for o in units.values() if _is(km, o["class"], "AHU", "RTU")]
            if sources:
                by_feeds = sorted(sources, key=lambda o: -len([d for d in feeds_out.get(o["tag"], ())
                                                               if _is(km, units[d]["class"], *TERMINALS)]))
                best = by_feeds[0] if len(sources) == 1 or feeds_out.get(by_feeds[0]["tag"]) else _near(u, sources)
                fix = {"units": [], "links": [_link(best["tag"], "feeds", t, "air", f"{best['tag']} is the air "
                                                    "handler on this sheet")]}
            else:
                a = new_tag("AHU")
                fix = {"units": [_unit(a, "AHU", why=f"an air handler to feed {t}")],
                       "links": [_link(a, "feeds", t, "air", f"the supply air to {t}")]}
            found.append({"kind": "vav_no_air_source", "units": [t],
                          "message": f"{t} is a VAV box with no air source: nothing feeds it.", "fix": fix})
        for t, u in units.items():
            if not _is(km, u["class"], "Chiller") or u.get("attrs", {}).get("air_cooled"):
                continue
            comp = _component(t, links)
            cw = any(ln["medium"] == "cw" and t in (ln["src"], ln["dst"]) for ln in links)
            if cw or any(_is(km, units[n]["class"], "Cooling_Tower", "Condenser_Water_Pump") for n in comp if n in units):
                continue
            ct, p = new_tag("CT"), new_tag("CDWP")
            fix = {"units": [_unit(ct, "Cooling_Tower", why=f"the condenser side of {t}"),
                             _unit(p, "Condenser_Water_Pump", why=f"the condenser water pump of {t}")],
                   "links": [_link(p, "feeds", t, "cw", "condenser water supply"),
                             _link(t, "feeds", ct, "cw", "condenser water return to the tower"),
                             _link(ct, "feeds", p, "cw", "from the tower basin to the pump")]}
            found.append({"kind": "chiller_no_condenser", "units": [t],
                          "message": f"{t} is a chiller with no condenser side (no tower or condenser water pump), "
                                     "and nothing says it is air-cooled.", "fix": fix})
        for t, u in units.items():
            if not _is(km, u["class"], "Boiler"):
                continue
            comp = _component(t, links)
            if any(_is(km, units[n]["class"], "Pump") for n in comp if n in units):
                continue
            p = new_tag("HWP")
            back = [n for n in _reach(t, feeds_out) if not feeds_out.get(n)] or [t]
            fix = {"units": [_unit(p, "Hot_Water_Pump", why=f"the pump of {t}'s loop")],
                   "links": [_link(p, "feeds", t, "hw", f"{p} pumps through {t}"),
                             *[_link(s, "feeds", p, "hw", f"the return from {s}") for s in back if s != t]]}
            if back == [t]:
                fix["links"].append(_link(t, "feeds", p, "hw", "the loop back to the pump"))
            found.append({"kind": "boiler_no_pump", "units": [t],
                          "message": f"{t} is a boiler with no pump on its loop.", "fix": fix})

    on_net: dict[str, set[str]] = {}
    for ln in links:
        if ln["rel"] == "isOnNetwork":
            on_net.setdefault(ln["dst"], set()).add(ln["src"])
    nets = [u for u in units.values() if u["class"] in NETWORKS]
    for t, u in units.items():
        if u["class"] != "Field_Controller" or any(t in v for v in on_net.values()):
            continue
        if nets:
            n = _near(u, nets)["tag"]
            fix = {"units": [], "links": [_link(t, "isOnNetwork", n, "net", f"{n} is the trunk nearest to {t}")]}
        else:
            n = new_tag("MSTP")
            fix = {"units": [_unit(n, "Field_Network", "network", f"a trunk for {t}")],
                   "links": [_link(t, "isOnNetwork", n, "net", f"{t} on {n}")]}
        found.append({"kind": "controller_no_network", "units": [t],
                      "message": f"{t} is a field controller on no network trunk.", "fix": fix})
    sups = [u for u in units.values() if u["class"] == "Supervisory_Controller"]
    for n in nets:
        members = on_net.get(n["tag"], set())
        if not members or any(units[m]["class"] == "Supervisory_Controller" for m in members if m in units):
            continue
        if sups:
            s = _near(n, sups)["tag"]
            fix = {"units": [], "links": [_link(s, "isOnNetwork", n["tag"], "net", f"{s} is the supervisory "
                                                "controller on this sheet")]}
        else:
            s = new_tag("JACE")
            fix = {"units": [_unit(s, "Supervisory_Controller", "controller", f"a supervisory controller for "
                                                                                f"{n['tag']}")],
                   "links": [_link(s, "isOnNetwork", n["tag"], "net", f"{s} on {n['tag']}")]}
        found.append({"kind": "network_no_supervisor", "units": [n["tag"]],
                      "message": f"{n['tag']} has controllers on it and no supervisory controller.", "fix": fix})
    return found


def ask_text(problems: list[dict]) -> str:
    """The question the agent asks when the sketch does not look like a working system."""
    if not problems:
        return ""
    what = " ".join(p["message"] for p in problems[:4]) + (f" (and {len(problems) - 4} more)" if len(problems) > 4
                                                            else "")
    return f"It does not look like a working system. {what} {QUESTION}"
