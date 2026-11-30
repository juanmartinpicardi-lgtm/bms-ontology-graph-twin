"""Step 2: a new station skeleton (.bog) from the confirmed point schedule and I/O plan (D3, iolist/).

Rules only, no model call. The tree, as an integrator lays out a BACnet station:

    Services/AlarmService/defaultAlarmClass, Services/HistoryService
    Drivers/BacnetNetwork/<trunk>/<controller>/points/<equipment>/<point>
        trunk       MSTP_1, MSTP_2...: the plan's trunk count, its devices in plan order, split evenly
        controller  one BacnetDevice per network device of the plan; an expansion module's points are on its
                    controller (it has no address of its own); a unit's own controller (a chiller's card) is a device
                    of its own, named after the unit
        equipment   a BacnetPointFolder per unit on that controller, tagged hs:equip and the unit's kind
        point       a control point with a BACnet proxy extension: AI/AO/BI/BO/AV/BV/MV give the object type, the
                    instance counts up per controller and type; outputs, setpoints and commands are writable;
                    units as facets; Haystack and Brick tags (tags.py) and pm:id (our row id)
                    histories and alarms where knowledge_model/niagara/extensions.yaml puts them

Only confirmed rows go in by default: proposed ones are left out and listed (`left_out`), or, with
include_proposed=True, go in marked with the tag pm:status=proposed. Rejected and suggested rows never do.

    st = build(doc, km)            # doc: iolist.project.load(project)
    st.data                        # the .bog bytes
    st.expected                    # the graph the file must read back as (checks.check_bog)
    st.rows                        # one dict per point: where it went, its tags, its history and alarm
"""
from __future__ import annotations

import math
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import yaml

from ..knowledge_model import KnowledgeModel
from . import bog
from .model import units_of
from .tags import MARKER, Tagger, as_text

KM = Path(__file__).resolve().parents[3] / "knowledge_model/niagara"
META = {"version": "4.0", "reversibleEncodingKeySource": "none", "reversibleEncodingValidator": "[null.1]="}
OBJECT = {"AI": "analogInput", "AO": "analogOutput", "AV": "analogValue", "BI": "binaryInput", "BO": "binaryOutput",
          "BV": "binaryValue", "MV": "multiStateValue"}
PROXY = {"numeric": "bacnet:BacnetNumericProxyExt", "boolean": "bacnet:BacnetBooleanProxyExt",
         "enum": "bacnet:BacnetEnumProxyExt"}
POINT = {("numeric", False): "control:NumericPoint", ("numeric", True): "control:NumericWritable",
         ("boolean", False): "control:BooleanPoint", ("boolean", True): "control:BooleanWritable",
         ("enum", False): "control:EnumPoint", ("enum", True): "control:EnumWritable"}
BINARY_COMMANDS = ("Start_Stop_Command", "Enable_Command", "Occupancy_Command", "Lead_Lag_Command", "On_Off_Command",
                   "Run_Enable_Command", "Heating_Enable_Command", "Cooling_Enable_Command")
OWN = " (own controller)"


@lru_cache(maxsize=1)
def extension_rules() -> dict:
    return yaml.safe_load((KM / "extensions.yaml").read_text())


@lru_cache(maxsize=1)
def unit_facets() -> dict:
    return yaml.safe_load((KM / "types.yaml").read_text())["units"]


@dataclass
class Station:
    name: str
    root: bog.Comp
    expected: dict
    rows: list[dict]
    equipment: list[dict]
    left_out: list[dict]
    devices: list[dict]
    notes: list[str] = field(default_factory=list)

    @property
    def data(self) -> bytes:
        return bog.write(self.root, META)


def _is(km: KnowledgeModel, cls: str | None, anc: str) -> bool:
    return bool(cls) and cls in km.classes and anc in km.classes and km.is_a(cls, anc)


def point_kind(km: KnowledgeModel, io: str, cls: str | None) -> tuple[str, bool, str]:
    """(kind, writable, BACnet object type) for a schedule row."""
    io = (io or "").upper()
    commandish = _is(km, cls, "Setpoint") or _is(km, cls, "Command") or _is(km, cls, "Parameter")
    if io in ("AI", "BI"):
        return ("numeric" if io == "AI" else "boolean"), False, OBJECT[io]
    if io in ("AO", "BO"):
        return ("numeric" if io == "AO" else "boolean"), True, OBJECT[io]
    if io in ("AV", "BV", "MV"):
        return {"AV": "numeric", "BV": "boolean", "MV": "enum"}[io], commandish, OBJECT[io]
    # NET (read over the network, a unit's own controller or a gateway) or unknown: from the class
    if cls == "Mode_Status" or _is(km, cls, "Mode_Status"):
        return "enum", False, "multiStateValue"
    if _is(km, cls, "Alarm") or (_is(km, cls, "Status") and not _is(km, cls, "Position_Status")) or \
            any(_is(km, cls, c) for c in BINARY_COMMANDS):
        return "boolean", commandish, "binaryValue"
    return "numeric", commandish, "analogValue"


def history_for(km: KnowledgeModel, cls: str | None, kind: str) -> dict | None:
    for r in extension_rules()["history"]:
        if r["kind"] == ("numeric" if kind == "numeric" else "boolean") and _is(km, cls, r["class"]):
            if kind == "enum":
                return {"rule": r["id"], "type": "EnumCovHistoryExt", "interval": None}
            if r.get("cov"):
                return {"rule": r["id"], "type": f"{kind.capitalize()}CovHistoryExt", "interval": None}
            return {"rule": r["id"], "type": "NumericIntervalHistoryExt", "interval": str(r["interval"] * 60000)}
    return None


def alarm_for(km: KnowledgeModel, cls: str | None, kind: str, units: str | None) -> dict | None:
    for r in extension_rules()["alarm"]:
        if not _is(km, cls, r["class"]):
            continue
        if r.get("out_of_range") and kind == "numeric" and (units or "") == r.get("units", units or ""):
            return {"rule": r["id"], "algorithm": "OutOfRangeAlgorithm", "low": f"{float(r['out_of_range']['low'])}",
                    "high": f"{float(r['out_of_range']['high'])}", "alarm_class": "defaultAlarmClass"}
        if r.get("change_of_state") and kind == "boolean":
            return {"rule": r["id"], "algorithm": "BooleanChangeOfStateAlgorithm", "low": None, "high": None,
                    "alarm_class": "defaultAlarmClass"}
    return None


def _unique(name: str, taken: set[str]) -> str:
    n, i = name, 2
    while n in taken:
        n, i = f"{name}_{i}", i + 1
    taken.add(n)
    return n


def build(doc: dict, km: KnowledgeModel, *, include_proposed: bool = False, name: str | None = None) -> Station:
    tagger = Tagger(km)
    plan = doc["plan"]
    unit_cls = {u["tag"]: u.get("class") for u in doc.get("units", [])}
    keep = ("confirmed", "proposed") if include_proposed else ("confirmed",)
    rows = [r for r in doc["rows"] if r.get("status") in keep]
    left_out = [{"id": r["id"], "unit": r["unit"], "name": r["name"], "status": r["status"],
                 "why": "not confirmed yet: confirm it on the Point schedule page"}
                for r in doc["rows"] if r.get("status") == "proposed" and not include_proposed]
    notes: list[str] = []

    # devices: plan order, modules folded into their controller, a unit's own controller as a device of its own
    devs: dict[str, dict] = {}
    host: dict[str, str] = {}
    for d in plan["devices"]:
        if d["role"] == "module" and d.get("parent"):
            host[d["name"]] = d["parent"]
            continue
        devs[d["name"]] = {"name": d["name"], "role": d["role"], "model": d.get("model", ""),
                           "manufacturer": d.get("manufacturer", ""), "trunk": d.get("trunk"), "units": []}
    for r in rows:
        c = r.get("controller") or ""
        if c and c not in devs and c not in host:
            devs[c] = {"name": c, "role": "third_party" if c.endswith(OWN) else "other", "model": "", "manufacturer": "",
                       "trunk": (plan["summary"].get("trunk") or {}).get("kind"), "units": []}
    on_trunk = [d for d in devs.values() if d["trunk"]]
    tk = plan["summary"].get("trunk") or {}
    n_trunks = max(1, int(tk.get("trunks") or math.ceil(len(on_trunk) / max(1, int(tk.get("max_devices") or 32)))))
    per = max(1, math.ceil(len(on_trunk) / n_trunks))
    label = {"mstp": "MSTP", "ip": "IP", "bacnet_ip": "IP"}.get(str(tk.get("kind") or "mstp").lower(), "MSTP")
    for i, d in enumerate(on_trunk):
        d["trunk_folder"] = f"{label}_{i // per + 1}"
    for d in devs.values():
        d.setdefault("trunk_folder", "Unassigned")
        d["slot"] = bog.safe_name(d["name"].replace(OWN, ""))
    if any(d["trunk_folder"] == "Unassigned" for d in devs.values()):
        notes.append("Some devices have no trunk in the I/O plan: they are under Drivers/BacnetNetwork/Unassigned.")

    h = bog.Handles(1)
    root = bog.Comp(None, "baja:Station", handle=h())
    services = root.add(bog.Comp("Services", "baja:ServiceContainer", handle=h()))
    alarm_svc = services.add(bog.Comp("AlarmService", "alarm:AlarmService", handle=h()))
    alarm_svc.add(bog.Comp("defaultAlarmClass", "alarm:AlarmClass", handle=h()))
    services.add(bog.Comp("HistoryService", "history:HistoryService", handle=h()))
    drivers = root.add(bog.Comp("Drivers", "driver:DriverContainer", handle=h()))
    net = drivers.add(bog.Comp("BacnetNetwork", "bacnet:BacnetNetwork", handle=h()))
    net_path = "/Drivers/BacnetNetwork"

    trunks: dict[str, bog.Comp] = {}
    dev_comp: dict[str, tuple[bog.Comp, str]] = {}
    expected = {"points": {}, "equipment": {}, "devices": {}}
    taken_dev: dict[str, set] = defaultdict(set)
    for d in devs.values():
        tf = d["trunk_folder"]
        if tf not in trunks:
            trunks[tf] = net.add(bog.Comp(tf, "bacnet:BacnetDeviceFolder", handle=h()))
        slot = _unique(d["slot"], taken_dev[tf])
        dc = trunks[tf].add(bog.Comp(slot, "bacnet:BacnetDevice", handle=h()))
        pts = dc.add(bog.Comp("points", "bacnet:BacnetPointDeviceExt", handle=h()))
        path = f"{net_path}/{tf}/{bog.escape(slot)}"
        dev_comp[d["name"]] = (pts, path)
        expected["devices"][path] = {"name": slot, "type": "bacnet:BacnetDevice", "trunk": tf, "instance": None,
                                     "tags": {}}

    folders: dict[tuple[str, str], tuple[bog.Comp, str]] = {}
    taken_pt: dict[str, set] = defaultdict(set)
    inst: dict[tuple[str, str], int] = Counter()
    out_rows, equipment = [], []
    for r in rows:
        c = r.get("controller") or ""
        dname = host.get(c, c)
        if dname not in dev_comp:
            left_out.append({"id": r["id"], "unit": r["unit"], "name": r["name"], "status": r["status"],
                             "why": "the I/O plan puts it on no controller"})
            continue
        pts, dpath = dev_comp[dname]
        devs[dname]["units"].append(r["unit"]) if r["unit"] not in devs[dname]["units"] else None
        key = (dname, r["unit"])
        if key not in folders:
            fslot = _unique(bog.safe_name(r["unit"]), taken_pt[dpath])
            fc = pts.add(bog.Comp(fslot, "bacnet:BacnetPointFolder", handle=h()))
            ucls = unit_cls.get(r["unit"])
            etags = tagger.equipment(ucls) | {"pm:id": r["unit"]}
            for t, v in etags.items():
                fc.add(_tag(t, v))
            fpath = f"{dpath}/points/{bog.escape(fslot)}"
            folders[key] = (fc, fpath)
            expected["equipment"][fpath] = {"name": fslot, "tags": etags}
            equipment.append({"unit": r["unit"], "class": ucls, "device": dname, "path": fpath,
                              "tags": as_text(etags)})
        fc, fpath = folders[key]
        kind, writable, obj = point_kind(km, r.get("io"), r.get("brick_class"))
        inst[(dname, obj)] += 1
        object_id = f"{obj}:{inst[(dname, obj)]}"
        slot = _unique(bog.safe_name(r["name"] or r["key"]), taken_pt[fpath])
        ptype = POINT[(kind, writable)]
        pc = fc.add(bog.Comp(slot, ptype, handle=h()))
        units = (r.get("units") or "").strip() or None
        facet = unit_facets().get(units, {}).get("facet") if units else None
        fv = None
        if kind == "numeric":
            fv = (f"units={facet}|" if facet else "") + "precision=i:1"
            pc.add(bog.Comp("facets", "baja:Facets", value=fv))
        if units and not facet:
            notes.append(f"No Niagara unit for {units!r}: {r['id']} has no units facet.")
        proxy = pc.add(bog.Comp("proxyExt", PROXY[kind], handle=h()))
        proxy.add(bog.Comp("objectId", value=object_id))
        hist = history_for(km, r.get("brick_class"), kind)
        if hist:
            hc = pc.add(bog.Comp(hist["type"].replace("HistoryExt", ""), f"history:{hist['type']}", handle=h()))
            hc.add(bog.Comp("enabled", value="true"))
            if hist["interval"]:
                hc.add(bog.Comp("interval", value=hist["interval"]))
        alarm = alarm_for(km, r.get("brick_class"), kind, units)
        if alarm:
            ext = "OutOfRangeAlarmExt" if alarm["algorithm"] == "OutOfRangeAlgorithm" else "BooleanChangeOfStateAlarmExt"
            ac = pc.add(bog.Comp(ext, "alarm:AlarmSourceExt", handle=h()))
            al = ac.add(bog.Comp("offnormalAlgorithm", f"alarm:{alarm['algorithm']}", handle=h()))
            if alarm["algorithm"] == "OutOfRangeAlgorithm":
                al.add(bog.Comp("highLimit", value=alarm["high"]))
                al.add(bog.Comp("lowLimit", value=alarm["low"]))
            else:
                al.add(bog.Comp("alarmValue", value="true"))
            ac.add(bog.Comp("alarmClass", value=alarm["alarm_class"]))
        ptags = tagger.point(r.get("brick_class")) | {"pm:id": r["id"]}
        if r["status"] != "confirmed":
            ptags["pm:status"] = r["status"]
        for t, v in ptags.items():
            pc.add(_tag(t, v))
        ppath = f"{fpath}/{bog.escape(slot)}"
        expected["points"][ppath] = {
            "name": slot, "type": ptype, "kind": kind, "writable": writable,
            "units": units_of(fv) if kind == "numeric" else None, "tags": ptags, "equipment": fpath, "device": dpath,
            "trunk": devs[dname]["trunk_folder"], "object": object_id, "proxy": PROXY[kind],
            "history": {"type": hist["type"], "interval": hist["interval"]} if hist else None,
            "alarm": ({k: alarm[k] for k in ("algorithm", "low", "high", "alarm_class")} if alarm else None)}
        out_rows.append({
            "id": r["id"], "unit": r["unit"], "name": r["name"], "label": r.get("label", ""),
            "brick_class": r.get("brick_class") or "", "io": r.get("io", ""), "units": units or "",
            "controller": c, "device": dname, "trunk": devs[dname]["trunk_folder"], "object": object_id,
            "type": ptype, "ord": f"station:|slot:{ppath}", "haystack": as_text({k: v for k, v in ptags.items()
                                                                             if k.startswith("hs:")}),
            "brick": r.get("brick_class") or "", "history": hist["type"] if hist else "",
            "history_rule": hist["rule"] if hist else "", "alarm": alarm["algorithm"] if alarm else "",
            "alarm_rule": alarm["rule"] if alarm else "", "status": r["status"],
            "confidence": r.get("confidence", ""), "method": r.get("method", "")})
    devices = [{"name": d["name"], "role": d["role"], "model": d["model"], "trunk": d["trunk_folder"],
                "path": dev_comp[d["name"]][1], "units": ", ".join(d["units"])} for d in devs.values()]
    st_name = name or bog.safe_name(doc.get("project", "station").split("/")[0])
    return Station(st_name, root, expected, out_rows, equipment, left_out, devices, sorted(set(notes)))


def _tag(name: str, value: str) -> bog.Comp:
    if value == MARKER:
        return bog.Comp(name, "baja:Marker", value=MARKER, flags="m")
    return bog.Comp(name, "baja:String", value=value, flags="m")
