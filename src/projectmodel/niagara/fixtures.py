"""Stand-in existing stations for step 1 (tags written back into an owner's station), until a real one is available.

`from_bms_export` turns a BMS point export (Troop D's 5_bms_export.csv: reference, name, description, object type,
instance, units, device, device instance, trunk) into the untagged station an owner would have: one BacnetDevice per
device with its instance, a folder per device, its points as proxy points with the export's objects and units, and no
tags. Point slots are named from the export's description, as many integrators name them ("Supply Fan Wall
Start/Stop" -> Supply_Fan_Wall_Start_Stop), so the mapper reads the same words a person would.

It is a test fixture, not an output: the real stations in data/raw/niagara/ are the reference for the format.
"""
from __future__ import annotations

import csv
import io
import re
from collections import defaultdict
from pathlib import Path

from . import bog
from .skeleton import META, POINT, PROXY, unit_facets

OBJECT_TYPES = {"analog-input": ("analogInput", "numeric", False), "analog-output": ("analogOutput", "numeric", True),
                "analog-value": ("analogValue", "numeric", True), "binary-input": ("binaryInput", "boolean", False),
                "binary-output": ("binaryOutput", "boolean", True), "binary-value": ("binaryValue", "boolean", True),
                "multi-state-value": ("multiStateValue", "enum", True),
                "multi-state-input": ("multiStateInput", "enum", False)}


def _device_slot(device: str) -> str:
    return bog.safe_name(re.sub(r"\s*\(.*\)$", "", device))


def from_bms_export(path: Path) -> bytes:
    rows = list(csv.DictReader(io.StringIO(Path(path).read_text(encoding="utf-8-sig"))))
    h = bog.Handles(1)
    root = bog.Comp(None, "baja:Station", handle=h())
    drivers = root.add(bog.Comp("Drivers", "driver:DriverContainer", handle=h()))
    net = drivers.add(bog.Comp("BacnetNetwork", "bacnet:BacnetNetwork", handle=h()))
    trunks: dict[str, bog.Comp] = {}
    devices: dict[str, bog.Comp] = {}
    taken: dict[str, set] = defaultdict(set)
    for r in rows:
        trunk = bog.safe_name(r.get("Trunk") or "Unassigned")
        if trunk not in trunks:
            trunks[trunk] = net.add(bog.Comp(trunk, "bacnet:BacnetDeviceFolder", handle=h()))
        dkey = r["Device"]
        if dkey not in devices:
            slot = _device_slot(dkey)
            dc = trunks[trunk].add(bog.Comp(slot, "bacnet:BacnetDevice", handle=h()))
            if r.get("Device Instance"):
                cfg = dc.add(bog.Comp("config", "bacnet:BacnetConfigDeviceExt", handle=h()))
                do = cfg.add(bog.Comp("deviceObject", "bacnet:BacnetDeviceObject", handle=h()))
                do.add(bog.Comp("objectId", value=f"device:{r['Device Instance']}"))
            pts = dc.add(bog.Comp("points", "bacnet:BacnetPointDeviceExt", handle=h()))
            devices[dkey] = pts.add(bog.Comp(slot, "bacnet:BacnetPointFolder", handle=h()))
        folder = devices[dkey]
        obj, kind, writable = OBJECT_TYPES.get(r["Object Type"], ("analogValue", "numeric", True))
        name = bog.safe_name(r.get("Description") or r["Name"])
        while name in taken[id(folder)]:
            name += "_2"
        taken[id(folder)].add(name)
        pc = folder.add(bog.Comp(name, POINT[(kind, writable)], handle=h()))
        if kind == "numeric":
            facet = unit_facets().get((r.get("Units") or "").strip(), {}).get("facet")
            pc.add(bog.Comp("facets", "baja:Facets", value=(f"units={facet}|" if facet else "") + "precision=i:1"))
        px = pc.add(bog.Comp("proxyExt", PROXY[kind], handle=h()))
        px.add(bog.Comp("objectId", value=f"{obj}:{r['Instance']}"))
    return bog.write(root, META)
