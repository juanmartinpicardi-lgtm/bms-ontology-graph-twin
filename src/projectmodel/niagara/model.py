"""A station as a graph: its points, equipment folders, devices and tags, read from a .bog component tree.

The same shape is what step 2 means to write (skeleton.expected), so "reading the file back gives the same graph" is a
plain comparison, and what the Niagara adapter turns into raw records. Infrastructure (services, the driver tree's
own slots) is left out; a point is a control point (`control:*Point`, `control:*Writable`, or anything with a
`proxyExt`).

    g = station_graph(root)
    g["points"]["/Drivers/BacnetNetwork/MSTP_1/AHU01_C/points/AHU01/SF_C"]
        {"name": "SF-C" ..., "kind": "boolean", "writable": True, "units": None, "tags": {"hs:fan": "M", ...},
         "equipment": "/Drivers/.../points/AHU01", "device": "/Drivers/.../AHU01_C", "trunk": "MSTP_1",
         "object": "binaryOutput:1", "history": {"type": "BooleanCovHistoryExt"}, "alarm": None}
"""
from __future__ import annotations

import re

from .bog import Comp

TAG_VALUE_TYPES = {"baja:Marker", "baja:String", "baja:Double", "baja:Integer", "baja:Boolean", "baja:Ord"}
POINT_TYPES = re.compile(r"^control:\w+(Point|Writable)$")
EXTRA_POINT_TYPES = {"kitControl:SineWave"}  # kitControl blocks that are numeric points (seen in real stations)


def is_tag(c: Comp) -> bool:
    return c.name is not None and ":" in c.name and c.type in TAG_VALUE_TYPES


def tags_of(c: Comp) -> dict[str, str]:
    return {k.name: (k.value if k.value is not None else "") for k in c.children if is_tag(k)}


def is_point(c: Comp) -> bool:
    if not c.type or c.tag != "p":
        return False
    return bool(POINT_TYPES.match(c.type)) or c.type in EXTRA_POINT_TYPES or (
        c.child("proxyExt") is not None and c.child("proxyExt").type is not None)


def kind_of(t: str) -> str:
    typ = t.split(":", 1)[1]
    for k in ("Numeric", "Boolean", "Enum", "String"):
        if typ.startswith(k):
            return k.lower()
    return "numeric" if t in EXTRA_POINT_TYPES else "other"


def units_of(facets: str | None) -> str | None:
    if not facets:
        return None
    m = re.search(r"units=u:[^;]*;([^;]*);", facets)
    return m.group(1) if m else None


def _value(c: Comp | None, *path: str) -> str | None:
    for p in path:
        if c is None:
            return None
        c = c.child(p)
    return c.value if c is not None else None


def _is_device(c: Comp) -> bool:
    return bool(c.type) and (c.type.endswith("Device") and c.module in ("bacnet", "modbusTcp", "modbusAsync")
                             or c.type == "niagaraDriver:NiagaraStation")


def _is_folder(c: Comp) -> bool:
    return bool(c.type) and (c.type == "baja:Folder" or c.type.endswith("PointFolder"))


def station_graph(root: Comp) -> dict:
    points: dict[str, dict] = {}
    equipment: dict[str, dict] = {}
    devices: dict[str, dict] = {}

    def visit(c: Comp, path: str, chain: list[tuple[str, Comp]]) -> None:
        here = "/" if c.name is None else f"{path.rstrip('/')}/{_esc(c.name)}"
        if c.name is not None and _is_device(c):
            trunk = next((n.name for p, n in reversed(chain) if n.type and n.type.endswith("DeviceFolder")), None)
            devices[here] = {"name": c.name, "type": c.type, "trunk": trunk,
                             "instance": _value(c, "config", "deviceObject", "objectId"), "tags": tags_of(c)}
        if c.name is not None and is_point(c):
            parent_path, parent = chain[-1]
            eq = parent_path if _is_folder(parent) else None
            if eq and eq not in equipment:
                equipment[eq] = {"name": parent.name, "tags": tags_of(parent)}
            dev = next(((p, n) for p, n in reversed(chain) if _is_device(n)), None)
            hist = next((k for k in c.children if k.module == "history" and (k.type or "").endswith("HistoryExt")), None)
            alarm = next((k for k in c.children if k.type == "alarm:AlarmSourceExt"), None)
            algo = alarm.child("offnormalAlgorithm") if alarm else None
            proxy = c.child("proxyExt")
            points[here] = {
                "name": c.name, "type": c.type, "kind": kind_of(c.type), "writable": c.type.endswith("Writable"),
                "units": units_of(_value(c, "facets")), "tags": tags_of(c), "equipment": eq,
                "device": dev[0] if dev else None, "trunk": devices.get(dev[0], {}).get("trunk") if dev else None,
                "object": _value(proxy, "objectId"), "proxy": proxy.type if proxy is not None else None,
                "history": ({"type": hist.type.split(":")[1], "interval": _value(hist, "interval")}
                            if hist else None),
                "alarm": ({"algorithm": algo.type.split(":")[1] if algo is not None and algo.type else None,
                           "low": _value(algo, "lowLimit"), "high": _value(algo, "highLimit"),
                           "alarm_class": _value(alarm, "alarmClass")} if alarm else None),
            }
            return  # nothing inside a point is a point
        for k in c.children:
            if k.tag == "p" and k.type:
                visit(k, here, [*chain, (here, c)])

    visit(root, "", [])
    return {"points": points, "equipment": equipment, "devices": devices}


def _esc(name: str) -> str:
    from .bog import escape
    return escape(name)


def without_tags(root: Comp, keep=lambda tag: False) -> Comp:
    """A copy of the tree with the tag slots `keep` says no to removed: what a tag write-back may change, taken out,
    so the rest of two stations can be compared (`bog.same_tree`)."""
    out = Comp(root.name, root.type, root.value, root.handle, root.flags, root.facets, root.tag,
               extra=dict(root.extra))
    out.children = [without_tags(k, keep) for k in root.children if not is_tag(k) or keep(k.name)]
    return out


def find(root: Comp, path: str) -> Comp | None:
    """The component at a slot path ("/Drivers/BacnetNetwork/..."), escaped names as in the path."""
    from .bog import unescape
    c = root
    for part in [p for p in path.split("/") if p]:
        c = c.child(unescape(part)) if c else None
    return c
