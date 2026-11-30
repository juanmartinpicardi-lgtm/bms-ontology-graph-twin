"""D2: the equipment library's point lists feed point binding (intake/binding.py, intake/bms.py).

Three units whose make and model the schedules name: a Daikin AGZ chiller, a Daikin Rebel rooftop unit and a
Lochinvar Knight boiler. Their BMS objects carry names that say nothing (OBJ_1...), so no other rule can bind them.
The library entry of each unit has a page-cited BACnet point list: an object with the same object id (AI:2) means
what the list says, and the submittal point that meaning fits is bound to it, citing the list's page. The entries
are pending (no person approved them), so every binding through them stays below auto-accept.
"""
import csv
import io

from projectmodel.equipment_library.units import library
from projectmodel.intake import binding as B
from projectmodel.intake import bms

# unit tag, family, make, model, library entry, BMS device, [(point description, the list's object)]
UNITS = [
    ("CH-1", "chiller", "Daikin", "AGZ030F", "daikin-agz-f", "CH-1",
     [("Evaporator Leaving Fluid Temperature", "AI:2"), ("Evaporator Entering Fluid Temperature", "AI:1"),
      ("Outdoor Air Temperature", "AI:5"), ("Condenser Flow Rate", "AI:147")]),
    ("RTU-1", "rtu", "Daikin", "DPS015", "daikin-dps", "RTU-1",
     [("Cooling Capacity", "AV:1"), ("Heating Capacity", "AV:2"), ("Supply Fan Capacity", "AI:8"),
      ("Economizer Status", "MSV:3")]),
    ("B-1", "boiler", "Lochinvar", "KHB285N", "lochinvar-knight", "B-1",
     [("Flow Switch", "BI:1"), ("Flame Status", "BI:7"), ("Boiler Pump Status", "BI:34"),
      ("Gas Pressure Switch", "BI:2")]),
]
TYPES = {"AI": "analog-input", "AV": "analog-value", "BI": "binary-input", "MSV": "multi-state-value"}


def _scramble(objects: list[str]) -> dict[str, str]:
    """The BMS export lists the objects in another order, under names that say nothing."""
    return {o: f"OBJ_{i + 1}" for i, o in enumerate(sorted(objects, reverse=True))}


def _inputs():
    points, objs, devices, inst, cls = [], [], {}, {}, {}
    for tag, fam, make, model, eid, dev, pts in UNITS:
        names = _scramble([o for _, o in pts])
        devices[dev] = (dev, "same name")
        inst[dev] = None
        cls[dev] = fam
        for i, (desc, obj) in enumerate(pts):
            points.append(B.Point(f"pt:{dev}.P{chr(65 + i)}", f"SUB/{dev}.P{chr(65 + i)}", dev, f"P{chr(65 + i)}",
                                  desc, ""))
            kind, n = obj.split(":")
            objs.append(B.Obj(f"NAE/{dev}.{names[obj]}", dev, names[obj], "", TYPES[kind], int(n)))
    return points, objs, devices, inst, cls


def _expected():
    out = {}
    for _tag, _fam, _make, _model, _eid, dev, pts in UNITS:
        names = _scramble([o for _, o in pts])
        for i, (_desc, obj) in enumerate(pts):
            out[f"pt:{dev}.P{chr(65 + i)}"] = f"NAE/{dev}.{names[obj]}"
    return out


def test_three_library_models_have_point_lists():
    lib = library()
    for *_rest, eid, _dev, pts in UNITS:
        e = lib.entries[eid]
        assert e.has_point_list and e.status == "proposed"  # pending until a person approves it
        assert {o for _, o in pts} <= {p.object for p in e.points}
        assert all(p.page for p in e.points if p.protocol == "bacnet")


def test_point_lists_resolve_from_the_schedules_make_and_model():
    from projectmodel.equipment_library.resolve import Evidence
    from projectmodel.equipment_library.units import point_lists
    got = point_lists({dev: (fam, [Evidence("schedule", make, model)]) for _t, fam, make, model, _e, dev, _p in UNITS})
    assert {d: e.id for d, e in got.items()} == {dev: eid for *_r, eid, dev, _p in UNITS}
    # no make or model, or a model the library has no point list for: nothing to bind with
    assert point_lists({"X": ("chiller", [])}) == {}
    assert point_lists({"Y": ("chiller", [Evidence("schedule", "York", "YLAA0070SJ46XFB")])}) == {}


def test_without_the_library_the_rules_cannot_bind_these_objects():
    points, objs, devices, inst, _ = _inputs()
    bound, left = B.bind_rules(points, objs, devices, inst)
    assert not bound and len(left) == len(points)


def test_binding_uses_the_library_point_lists():
    from projectmodel.equipment_library.resolve import Evidence
    from projectmodel.equipment_library.units import point_lists
    points, objs, devices, inst, _ = _inputs()
    lists = point_lists({dev: (fam, [Evidence("schedule", make, model)]) for _t, fam, make, model, _e, dev, _p in UNITS})
    bound, left = B.bind_rules(points, objs, devices, inst, lists)
    want = _expected()
    assert {p: b.obj for p, b in bound.items()} == want  # every point, on the right object
    assert all(b.rule == "library point list" for b in bound.values())
    assert all(b.conf <= B.AI_CAP for b in bound.values())  # pending entries: a person checks
    used = {b.why.split("point list says")[0] for b in bound.values()}
    assert len(used) == 3  # three models' lists
    assert all("page " in b.why and "waits for a person's approval" in b.why for b in bound.values())
    assert not left


def test_what_is_left_reaches_the_model_with_the_lists_meaning():
    """A point the list cannot settle goes to the point_bind job with what the list says each candidate is."""
    from projectmodel.equipment_library.resolve import Evidence
    from projectmodel.equipment_library.units import point_lists
    points, objs, devices, inst, cls = _inputs()
    points = [p for p in points if p.device == "CH-1"]
    points.append(B.Point("pt:CH-1.PZ", "SUB/CH-1.PZ", "CH-1", "PZ", "Chiller enable", ""))  # not in the export
    objs = [o for o in objs if o.device == "CH-1"]
    objs.append(B.Obj("NAE/CH-1.OBJ_9", "CH-1", "OBJ_9", "", "analog-input", 3))  # AI:3: condenser entering
    lists = point_lists({"CH-1": ("chiller", [Evidence("schedule", "Daikin", "AGZ030F")])})
    bound, left = B.bind_rules(points, objs, devices, inst, lists)
    assert "pt:CH-1.PZ" in left
    qs = B.questions(points, left, devices, cls, "point_bind@test")
    text = qs[0].values["candidates"]
    assert "library point list: Condenser Entering Fluid Temperature (AI:3, page 11)" in text


def test_the_bms_step_binds_through_the_library(tmp_path):
    """End to end through the BMS reader: the schedules' make and model pick each unit's list."""
    points, objs, *_ = _inputs()
    equipment = [{"data": {"tag": t, "normal": t.replace("-", ""), "class": None, "family": fam,
                           "attrs": {"make": make, "model": model}}, "src": {"file": "schedules.pdf", "page": 1}}
                 for t, fam, make, model, _e, _d, _p in UNITS]
    controllers = [{"data": {"device": dev, "equip": t.replace("-", "")}} for t, *_r, dev, _p in UNITS]
    sub = [{"id": p.id, "data": {"ref": p.ref, "device": p.device, "short": p.short, "description": p.description}}
           for p in points]
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(["Item Reference", "Name", "Description", "Object Type", "Instance", "Device"])
    for o in objs:
        w.writerow([o.ref, o.name, "", o.object_type, o.object_instance, o.device])
    logs = []
    f = tmp_path / "bms.csv"
    f.write_text(out.getvalue())
    facts = bms.read(f, "bms.csv", equipment, controllers, sub, logs.append)
    got = {f["data"]["point"]: f["label"] for f in facts if f["kind"] == "bms_object" and f["data"]["matched"]}
    assert got == _expected()
    rules = {f["data"]["bind"]["rule"] for f in facts if f["kind"] == "bms_object" and f["data"]["matched"]}
    assert rules == {"library point list"}
    assert any("Library point lists (daikin-agz-f, daikin-dps, lochinvar-knight)" in m for m in logs)
