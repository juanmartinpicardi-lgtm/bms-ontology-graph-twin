"""Schemas, checks and prompt values for the jobs that were only planned until Q1 (plan-delivery §6.8): each now has a
prompt, a typed answer and a check, so a bake-off can measure it (scoring/model_jobs.py).

Candidates in, ids out, as everywhere (spec-ai-architecture §4): the model picks from what the rules give it (BMS
devices, entities, field names, flags) and a check refuses anything else, so a refused answer goes to the next model.

    schedule_layout    the columns of one equipment schedule, as field ids, once per engineer's layout
    submittal_read     a controls submittal's network riser drawn as an image: device, controller, trunk, address
    bms_headers        which header of a BMS export holds the reference, device, description... (rules: by name)
    same_unit          one tag from a drawing and the BMS devices that may be the same unit
    equipment_variant  the optional parts a 3D builder draws for one unit, from its point names
    name_resolve       the entity a person's words name, among the entities the rules found
    snapshot_question  a question about a picture (a drawing, a screenshot, a photo of a label)
"""
from __future__ import annotations

import re
from typing import Any


def _obj(props: dict, required: list[str] | None = None) -> dict:
    return {"type": "object", "properties": props, "required": required or list(props), "additionalProperties": False}


_S = {"type": "string"}
_CONF = {"type": "number", "description": "Probability the answer is right, 0 to 1."}


def _conf_ok(*xs: float) -> str | None:
    return None if all(0 <= float(x) <= 1 for x in xs) else "confidence must be between 0 and 1"


def lines(items: dict[str, str] | list[str]) -> str:
    if isinstance(items, dict):
        return "\n".join(f"- {k}: {v}" for k, v in items.items())
    return "\n".join(f"- {x}" for x in items)


# schedule_layout ---------------------------------------------------------------------------------------------------

SKIP = "skip"
SCHEDULE_LAYOUT_SCHEMA = _obj({
    "columns": {"type": "array", "items": _S,
                "description": "One field id per column after the tag, left to right; \"skip\" for a column no field "
                               "fits."},
    "confidence": _CONF, "why": _S,
})


def schedule_fields() -> list[str]:
    """The field vocabulary: every column the schedule layouts know (intake/schedules.py LAYOUTS)."""
    from ..intake.schedules import LAYOUTS
    return list(dict.fromkeys(f for _, cols in LAYOUTS for f in cols))


def check_schedule_layout(out: Any, values: dict) -> str | None:
    ok = set(values["_fields"]) | {SKIP}
    bad = [c for c in out["columns"] if c not in ok]
    if bad:
        return f"{bad[:3]} are not fields in the list"
    if not out["columns"]:
        return "no columns"
    used = [c for c in out["columns"] if c != SKIP]
    if len(used) != len(set(used)):
        return "a field is used for two columns"
    return _conf_ok(out["confidence"])


def schedule_layout_values(title: str, header: str, rows: list[str], fields: list[str] | None = None) -> dict:
    fields = fields or schedule_fields()
    return {"title": title, "header": header or "(no header text found)", "rows": "\n".join(rows),
            "fields": ", ".join(fields), "_fields": fields}


# submittal_read ----------------------------------------------------------------------------------------------------

SUBMITTAL_READ_SCHEMA = _obj({
    "devices": {"type": "array", "items": _obj({
        "name": {"type": "string", "description": "The device name as written (AHU-1, VAV-01)."},
        "controller": _S,
        "trunk": {"type": "string", "description": "The trunk or network it is on, as written (FC-1)."},
        "address": {"type": ["integer", "null"]},
        "instance": {"type": ["integer", "null"], "description": "The BACnet device instance."},
        "location": _S,
        "confidence": _CONF,
    })},
})


def check_submittal_read(out: Any, values: dict) -> str | None:
    if not out["devices"]:
        return "no devices read"
    return _conf_ok(*[d["confidence"] for d in out["devices"]])


# bms_headers -------------------------------------------------------------------------------------------------------

BMS_FIELDS = {
    "ref": "the full object reference or path that names one object uniquely",
    "device": "the controller or device the object is on",
    "description": "the object's plain-words description",
    "units": "engineering units",
    "object": "the BACnet object type (analog-input, BO...)",
    "instance": "the object instance number",
    "device_instance": "the BACnet device instance of the controller",
    "trunk": "the field bus, trunk or network the device is on",
    "address": "the device's MS/TP (or network) address",
}
BMS_HEADERS_SCHEMA = _obj({"columns": {"type": "array", "items": _obj({
    "field": {"type": "string"},
    "header": {"type": ["string", "null"], "description": "A header exactly as given, or null when none holds it."},
    "confidence": _CONF,
})}})


def check_bms_headers(out: Any, values: dict) -> str | None:
    headers = set(values["_headers"])
    seen = set()
    for c in out["columns"]:
        if c["field"] not in BMS_FIELDS:
            return f"{c['field']!r} is not a field"
        if c["header"] is not None and c["header"] not in headers:
            return f"{c['header']!r} is not a header of the file"
        seen.add(c["field"])
    if seen != set(BMS_FIELDS):
        return f"fields missing: {sorted(set(BMS_FIELDS) - seen)}"
    return _conf_ok(*[c["confidence"] for c in out["columns"]])


def bms_headers_values(headers: list[str], rows: list[dict]) -> dict:
    sample = "\n".join(" | ".join(f"{h}={r.get(h, '')}" for h in headers) for r in rows[:4])
    return {"headers": "\n".join(f"- {h}" for h in headers), "rows": sample, "fields": lines(BMS_FIELDS),
            "_headers": headers}


# one id from a candidate list: same_unit, name_resolve --------------------------------------------------------------

PICK_SCHEMA = _obj({
    "pick": {"type": ["string", "null"], "description": "The id of one candidate, or null when none is, or when the "
                                                       "words fit more than one equally."},
    "confidence": _CONF, "why": _S,
})


def check_pick(out: Any, values: dict) -> str | None:
    if out["pick"] is not None and out["pick"] not in values["candidate_list"]:
        return f"pick {out['pick']!r} is not one of the candidates"
    return _conf_ok(out["confidence"])


def candidates_text(cands: list[tuple[str, str]]) -> tuple[str, list[str]]:
    return "\n".join(f"- {i}: {t}" for i, t in cands), [i for i, _ in cands]


# equipment_variant -------------------------------------------------------------------------------------------------

VARIANT_FLAGS = {  # the options the 3D builders draw (equipment_view.variant), per template
    "ahu": {"heating_coil": "a heating (preheat or hot water) coil, shown by a heating valve or heating command",
            "mixing_box": "a mixing box with outside and return air dampers (an economizer)",
            "relief_outlet": "a relief or exhaust air damper and outlet",
            "return_fan": "a return fan (its command, speed or status)"},
    "vav": {"reheat": "a reheat coil, shown by a reheat or heating valve or heating command",
            "fan_powered": "a fan-powered box (a fan command or status)",
            "dual_duct": "a dual-duct box (hot and cold decks)"},
    "chiller": {"water_cooled": "water-cooled: condenser water points (condenser temperatures, flow, valve)"},
    "pump": {"vfd": "a variable speed drive (a speed command or feedback)"},
}
VARIANT_SCHEMA = _obj({
    "options": {"type": "array", "items": _obj({"flag": _S, "value": {"type": "boolean"}})},
    "confidence": _CONF, "why": _S,
})


def check_variant(out: Any, values: dict) -> str | None:
    flags = set(VARIANT_FLAGS[values["template"]])
    got = [o["flag"] for o in out["options"]]
    if set(got) != flags or len(got) != len(flags):
        return f"give each of {sorted(flags)} once"
    return _conf_ok(out["confidence"])


def variant_values(name: str, template: str, cls: str, points: list[str]) -> dict:
    return {"name": name, "template": template, "class": cls, "points": lines(sorted(points)) or "- (none)",
            "flags": lines(VARIANT_FLAGS[template])}


def variant_of(out: dict) -> dict[str, bool]:
    return {o["flag"]: bool(o["value"]) for o in out["options"]}


# snapshot_question -------------------------------------------------------------------------------------------------

SNAPSHOT_SCHEMA = _obj({
    "answer": {"type": "string", "description": "The answer in a few words, as the picture writes it."},
    "value": {"type": ["number", "null"], "description": "The number, when the answer is a quantity; else null."},
    "unit": {"type": "string", "description": "Its unit as written (CFM, kW, GPM), or \"\"."},
    "confidence": _CONF, "why": _S,
})


def check_snapshot(out: Any, values: dict) -> str | None:
    if not out["answer"].strip():
        return "empty answer"
    return _conf_ok(out["confidence"])


def norm_text(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", (s or "").lower())
