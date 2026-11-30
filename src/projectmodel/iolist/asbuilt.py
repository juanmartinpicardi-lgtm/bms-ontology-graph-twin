"""As-built mode: the point schedule from the controls submittal's point list, bound to the BMS export.

Each submittal point is one row on the unit its device controls (the submittal's controller facts and the BMS
aliases say which unit). Its class is the setup's reading of the point (method parsed, with the reader's
confidence); the BMS object bound to it is added to the row's evidence. The controller and terminal are the
submittal's own: the device and the object (BO1 = binary output 1).
"""
from __future__ import annotations

from .estimate import AUTO_ACCEPT, row_id
from .inputs import Inputs, Unit, norm

OBJ = {"analog-input": "AI", "analog-output": "AO", "binary-input": "BI", "binary-output": "BO", "analog-value": "AV",
       "binary-value": "BV", "multi-state-value": "MV"}


def as_built(inp: Inputs) -> dict:
    by_device: dict[str, dict] = {}
    for c in inp.controllers:
        by_device[c["data"]["device"]] = c["data"]
    for a in inp.aliases:
        by_device.setdefault(a["data"]["device"], {}).setdefault("equip", a["data"].get("equip"))
    bms = {b["data"]["point"]: b["data"] for b in inp.bms if b["data"].get("matched")}
    units: dict[str, Unit] = {}
    rows: list[dict] = []
    seen: dict[tuple, int] = {}
    for p in inp.points:
        d = p["data"]
        ctl = by_device.get(d["device"], {})
        u = inp.unit(ctl.get("equip") or d["device"]) or units.get(norm(d["device"]))
        if u is None:
            u = Unit(d["device"], "other", "Equipment", scheduled=False, note="on the submittal only")
        units[norm(u.tag)] = u
        io = "NET" if d.get("io") in ("BN", "NET") else (d.get("io") or OBJ.get(d.get("object") or "", "AV"))
        k = (u.tag, d.get("short") or d["ref"])
        seen[k] = seen.get(k, 0) + 1
        ev = [{"source": "submittal", "ref": f"{p['src'].get('file', '')} p{p['src'].get('page', '?')}",
               "text": f"{d['ref']}: {d.get('description', '')}"}]
        b = bms.get(f"pt:{d['ref']}") or bms.get(d["ref"])
        if b:
            ev.append({"source": "bms", "ref": f"{b.get('object_type')} {b.get('object_instance')} on device "
                                               f"{b.get('device_instance')}", "text": (b.get("bind") or {}).get("why", "")})
        conf = float(d.get("class_conf") or p.get("conf") or 0.7)
        if p.get("method") == "human":
            conf = 1.0
        row = {"id": row_id(u.tag, d.get("short") or d["ref"], seen[k]), "unit": u.tag, "family": u.family,
               "unit_class": u.brick_class, "key": d.get("short") or "", "n": seen[k], "name": d.get("short") or "",
               "label": d.get("description") or d.get("short") or "", "brick_class": d.get("class") or "Point",
               "io": io, "units": d.get("units") or "", "source": "submittal", "evidence": ev,
               "method": "human" if p.get("method") == "human" else "parsed", "confidence": round(conf, 3),
               "status": "confirmed" if conf >= AUTO_ACCEPT or p.get("status") == "confirmed" else "proposed",
               "reason": "", "model": "", "rules": [], "revision": 0,
               "controller": f"{d['device']} ({ctl.get('controller', '?')})",
               "terminal": f"{OBJ.get(d.get('object') or '', 'OBJ')}{d.get('object_instance', '')}",
               "bms": b.get("ref") if b else "", "fact": p["id"]}
        if row["status"] == "confirmed":
            row["confirmed_by"] = "submittal reader" if p.get("method") != "human" else "a person (setup)"
        rows.append(row)
    unit_list = [{"tag": u.tag, "family": u.family, "class": u.brick_class, "floor": u.floor, "room": u.room,
                  "scheduled": u.scheduled, "make": u.make, "model": u.model, "parts": u.parts, "note": u.note,
                  "points": sum(r["unit"] == u.tag for r in rows)} for u in units.values()]
    devices = [{"device": c["data"]["device"], "controller": c["data"].get("controller"), "trunk": c["data"].get("trunk"),
                "address": c["data"].get("address"), "unit": c["data"].get("equip")} for c in inp.controllers]
    return {"rows": rows, "units": unit_list, "notes": {}, "submittal_devices": devices}
