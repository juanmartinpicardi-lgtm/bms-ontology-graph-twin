"""Niagara adapter: a station file (.bog, .ntpl template or exported station .xml) -> raw records.

Thin on purpose (CLAUDE.md §8): one control point becomes one RawRecord, with nothing interpreted. What the station
says is passed through:

    source_id   the point's slot path ("/Drivers/BacnetNetwork/MSTP_1/AHU1/points/AHU1/DA_T"), unique per station
    name        the slot name, unescaped ("DA-T", "SineWave1")
    path        the equipment chain: the folders under the device's `points` (or, outside a driver, the folders from
                the station root), "/"-joined, so the mapper groups points by folder as it does for any export
    device_id   the device's BACnet instance ("device:3104") or name;  object_id  the proxy's object ("analogInput:3")
    units       the facets' unit symbol ("°F");  kind  numeric | boolean | enum | string
    extra       the Niagara type, the trunk, the handle, the tags already on the point, its history and alarm
                extensions

    records = read_station(Path("data/raw/niagara/nhaystack/nhaystack_simple__config.bog"))
"""
from __future__ import annotations

from pathlib import Path

from ..niagara import bog
from ..niagara.model import station_graph
from ..records import RawRecord

INFRA = {"Drivers", "points", "Services", "Config"}


def _equipment_path(slot_path: str, graph: dict, point: dict) -> str | None:
    parts = [bog.unescape(p) for p in slot_path.split("/") if p][:-1]
    if point["device"]:
        dev_depth = len([p for p in point["device"].split("/") if p])
        rest = parts[dev_depth:]
        if rest and rest[0] == "points":
            rest = rest[1:]
        rest = rest or [graph["devices"][point["device"]]["name"]]
    else:
        rest = [p for p in parts if p not in INFRA]
    return "/".join(rest) or None


def read_station(source: Path | bytes, name: str | None = None) -> list[RawRecord]:
    root, _ = bog.read(source)
    graph = station_graph(root)
    src = name or (Path(source).name if isinstance(source, (str, Path)) else "station.bog")
    out = []
    for i, (path, p) in enumerate(sorted(graph["points"].items()), 1):
        dev = graph["devices"].get(p["device"]) if p["device"] else None
        out.append(RawRecord(
            source_id=path, source_system="niagara", source_file=src, source_row=i, name=p["name"],
            display_name=None, path=_equipment_path(path, graph, p),
            device_id=(dev["instance"] or dev["name"]) if dev else None, object_id=p["object"], units=p["units"],
            kind=p["kind"],
            extra={"type": p["type"], "trunk": p["trunk"], "tags": p["tags"], "history": p["history"],
                   "alarm": p["alarm"], "equipment_folder": p["equipment"]}))
    return out
