"""The floor model: walls and room outlines from a plan's own lines (intake/floor_model.py, floor_geometry.py).

The synthetic plan is four rooms in a 2 x 2 block at 1/8 inch to the foot (9 points a foot), each 20 ft square, with
a 3 ft door opening in every inner wall, and a busy group of short lines (furniture) that closes nothing.
"""
import numpy as np
import pytest

from projectmodel.intake import floor_geometry, floor_model
from projectmodel.intake.floor_model import Group, Linework

FT = 9.0
X0, Y0 = 100.0, 100.0
SIDE = 20 * FT


def _wall(x0, y0, x1, y1, gap_at=None):
    """A wall line, broken by a 3 ft opening centred at `gap_at` (a fraction of its length)."""
    if gap_at is None:
        return [(x0, y0, x1, y1)]
    length = float(np.hypot(x1 - x0, y1 - y0))
    a, b = gap_at - 1.5 * FT / length, gap_at + 1.5 * FT / length
    p = lambda t: (x0 + t * (x1 - x0), y0 + t * (y1 - y0))  # noqa: E731
    return [(*p(0), *p(a)), (*p(b), *p(1))]


def plan(noise: bool = True, layers: bool = False) -> tuple[Linework, list]:
    x1, y1, xm, ym = X0 + 2 * SIDE, Y0 + 2 * SIDE, X0 + SIDE, Y0 + SIDE
    walls = (_wall(X0, Y0, x1, Y0) + _wall(x1, Y0, x1, y1) + _wall(x1, y1, X0, y1) + _wall(X0, y1, X0, Y0)
             + _wall(xm, Y0, xm, ym, 0.5) + _wall(xm, ym, xm, y1, 0.5)
             + _wall(X0, ym, xm, ym, 0.5) + _wall(xm, ym, x1, ym, 0.5))
    rng = np.random.default_rng(7)
    desks = []
    for _ in range(120 if noise else 0):
        x, y = rng.uniform(X0 + 10, x1 - 30), rng.uniform(Y0 + 10, y1 - 30)
        desks.append((x, y, x + 12, y))
    segs = np.array(walls + desks, dtype=np.float32).reshape(-1, 4)
    gid = np.array([0] * len(walls) + [1] * len(desks), dtype=np.int32)
    length = lambda s: float(sum(np.hypot(c - a, d - b) for a, b, c, d in s))  # noqa: E731
    groups = [Group("G1", "A-WALL" if layers else "", (0.0,), 0.7, False, len(walls), length(walls)),
              Group("G2", "I-FURN" if layers else "", (0.6,), 0.2, False, len(desks), length(desks))]
    lw = Linework(segs, gid, groups, (X0 - 60, Y0 - 60, x1 + 60, y1 + 60), layered=layers)
    labels = [("101", X0 + SIDE / 2, Y0 + SIDE / 2), ("102", xm + SIDE / 2, Y0 + SIDE / 2),
              ("103", X0 + SIDE / 2, ym + SIDE / 2), ("104", xm + SIDE / 2, ym + SIDE / 2)]
    return lw, labels


def test_scale_is_read_from_the_sheet():
    assert floor_model.scale_of('SCALE: 1/8" = 1\'-0"')["pt_per_ft"] == 9.0
    assert floor_model.scale_of('1/4" = 1\'-0"')["pt_per_ft"] == 18.0
    assert floor_model.scale_of("no scale here") is None
    two = floor_model.scale_of('1/8" = 1\'-0"  1/8" = 1\'-0"  1/2" = 1\'-0"')
    assert two["pt_per_ft"] == 9.0 and two["others"] and two["conf"] < 0.9  # the more frequent scale, and it says so


def test_the_lines_that_close_the_rooms_are_the_walls():
    lw, labels = plan()
    m = floor_model.build_from(lw, labels, '1/8" = 1\'-0"')
    role = {g["id"]: g for g in m["groups"]}
    assert role["G1"]["role"] == "wall" and role["G1"]["method"] == "rule"
    assert role["G2"]["role"] == "other"            # busy lines that close nothing are not walls
    assert len(m["walls"]) == lw.groups[0].n


def test_each_room_is_closed_on_its_walls_with_its_true_area():
    lw, labels = plan()
    m = floor_model.build_from(lw, labels, '1/8" = 1\'-0"')
    assert len(m["openings"]) == 4 and all(abs(o[4] - 3.0) < 0.2 for o in m["openings"])
    for r in m["rooms"]:
        assert r["status"] == "closed", r
        assert r["area_sqft"] == pytest.approx(400, rel=0.03)   # 20 ft x 20 ft, from the drawn lines
        assert r["on_lines"] > 0.9
        xs, ys = [p[0] for p in r["polygon"]], [p[1] for p in r["polygon"]]
        # every corner is on a wall line, to within a point
        assert all(min(abs(x - v) for v in (X0, X0 + SIDE, X0 + 2 * SIDE)) < 1.0 for x in xs)
        assert all(min(abs(y - v) for v in (Y0, Y0 + SIDE, Y0 + 2 * SIDE)) < 1.0 for y in ys)


def test_layers_name_the_walls_and_are_marked_parsed():
    lw, labels = plan(layers=True)
    m = floor_model.build_from(lw, labels, "")
    role = {g["id"]: g for g in m["groups"]}
    assert (role["G1"]["role"], role["G1"]["method"]) == ("wall", "parsed")
    assert (role["G2"]["role"], role["G2"]["method"]) == ("furniture", "parsed")
    assert m["scale"]["assumed"] and all(r["status"] == "closed" for r in m["rooms"])


def test_a_remembered_style_and_a_persons_answer_outrank_the_rule():
    lw, labels = plan()
    style = lw.groups[0].style
    m = floor_model.build_from(lw, labels, "", known_styles={style: "wall"})
    assert m["groups"][0]["why"] == "this drawing style was named before"
    m = floor_model.build_from(lw, labels, "", human_roles={"G1": "grid"})
    assert m["groups"][0]["method"] == "human" and not m["walls"]
    assert all(r["status"] == "open" for r in m["rooms"])     # no walls, no rooms: nothing is invented


def test_a_models_answer_is_capped_and_used_as_given():
    lw, labels = plan()
    m = floor_model.build_from(lw, labels, "", model_roles={"G1": {"role": "wall", "conf": 0.99, "why": "heavy lines"},
                                                           "G2": {"role": "furniture", "conf": 0.9}})
    g1, g2 = m["groups"][0], m["groups"][1]
    assert (g1["role"], g1["method"], g1["conf"]) == ("wall", "llm", floor_model.MODEL_CAP)
    assert g2["role"] == "furniture" and all(r["status"] == "closed" for r in m["rooms"])


def test_two_numbers_with_no_wall_between_share_and_a_closure_separates_them():
    lw, labels = plan(noise=False)
    xm, ym = X0 + SIDE, Y0 + SIDE
    keep = ~((np.abs(lw.segs[:, 0] - xm) < 0.1) & (np.abs(lw.segs[:, 2] - xm) < 0.1) & (lw.segs[:, 3] <= ym + 0.1)
             & (lw.segs[:, 1] <= ym + 0.1))
    lw = Linework(lw.segs[keep], lw.gid[keep], lw.groups, lw.crop)      # the wall between 101 and 102 is gone
    by = {r["number"]: r for r in floor_model.build_from(lw, labels, '1/8" = 1\'-0"')["rooms"]}
    assert by["101"]["status"] == "shared" and by["101"]["shares_with"] == ["102"]
    assert by["103"]["status"] == "closed"
    closed = floor_model.build_from(lw, labels, '1/8" = 1\'-0"', closures=[(xm, Y0, xm, ym)])["rooms"]
    assert all(r["status"] == "closed" for r in closed)


def test_a_unit_goes_to_the_room_its_thermostat_is_inside():
    lw, labels = plan()
    rooms = floor_model.build_from(lw, labels, '1/8" = 1\'-0"')["rooms"]
    assert floor_geometry.room_at(rooms, X0 + 30, Y0 + 30, FT) == ("101", "inside")
    assert floor_geometry.room_at(rooms, X0 + SIDE + 30, Y0 + SIDE + 30, FT) == ("104", "inside")
    assert floor_geometry.room_at(rooms, X0 - 50, Y0 - 50, FT) == (None, "")

    def placement(room, conf, ask=None, method="rule"):
        return {"kind": "placement", "method": method, "conf": conf, "ask": ask, "label": "",
                "data": {"tag": "VAV-1", "rel": "serves", "room": room, "by": "thermostat"}}

    agree = placement("101", 0.7, ask={"q": "?"})
    floor_geometry._by_outline(agree, "101", "inside", {}, "M-101")
    assert agree["ask"] is None and agree["conf"] == floor_geometry.OUTLINE_CAP

    unsure = placement("102", 0.7, ask={"q": "?"})
    floor_geometry._by_outline(unsure, "101", "inside", {}, "M-101")
    assert unsure["data"]["room"] == "101" and unsure["data"]["rule_room"] == "102" and unsure["ask"] is None
    assert unsure["conf"] < 0.85                                   # never auto-accepted from a plan alone

    sure = placement("102", 0.85, method="llm")
    floor_geometry._by_outline(sure, "101", "inside", {"101": "Lab", "102": "Office"}, "M-101")
    assert sure["data"]["room"] == "102" and sure["ask"] and len(sure["ask"]["options"]) == 3

    near = placement("102", 0.7, ask={"q": "?"})
    floor_geometry._by_outline(near, "101", "near", {}, "M-101")
    assert near["data"]["room"] == "102" and near["ask"] and "outline_note" in near["data"]


def test_packed_walls_are_fractions_of_the_floor_crop():
    import base64
    from array import array

    out = array("h")
    out.frombytes(base64.b64decode(floor_geometry.pack([(10, 20, 110, 20), (500, 500, 600, 600)], (10, 20, 110, 120))))
    assert list(out) == [0, 0, 32767, 0]                           # the second segment is outside the crop


# ---------------------------------------------------------------- numbers drawn outside their room, and the model check

def leader_plan():
    """The 2 x 2 block, with room 104's number drawn outside the building, 5 ft from its room."""
    lw, labels = plan(noise=False)
    labels[3] = ("104", X0 + 2 * SIDE + 5 * FT, Y0 + 1.5 * SIDE)
    return lw, labels


def test_a_number_drawn_outside_its_room_takes_the_unnumbered_room_beside_it():
    lw, labels = leader_plan()
    m = floor_model.build_from(lw, labels, '1/8" = 1\'-0"')
    r = {r["number"]: r for r in m["rooms"]}["104"]
    assert r["status"] == "leader" and r["space"] == "U1" and r["area_sqft"] == pytest.approx(400, rel=0.03)
    assert r["conf"] < 0.6 and m["leaders"] == 1 and m["spaces"][0]["taken"]
    # taken back when a person or a model says it is not that room
    back = floor_model.build_from(lw, labels, '1/8" = 1\'-0"', room_spaces={"104": None})
    assert {r["number"]: r for r in back["rooms"]}["104"]["status"] == "open"


def test_the_model_check_answers_by_id_and_cannot_invent_a_room():
    from projectmodel.ai import jobs
    from projectmodel.intake import plan_rooms

    lw, labels = leader_plan()
    m = floor_model.build_from(lw, labels, '1/8" = 1\'-0"')
    ids, items = plan_rooms.questions(m)
    assert ids == {"N1": "104"} and items["N1"]["rule"] == "U1" and items["N1"]["near"][0][0] == "U1"
    values = plan_rooms.prompt_values(m, items, "M-101", "Level 1")
    ok = {"numbers": [{"id": "N1", "kind": "room", "space": "U1", "confidence": 0.9, "why": "leader"}]}
    assert jobs.check_output("plan_rooms", ok, values) is None
    bad = {"numbers": [{"id": "N1", "kind": "room", "space": "U9", "confidence": 0.9, "why": ""}]}
    assert "not listed" in jobs.check_output("plan_rooms", bad, values)
    assert "answered once" in jobs.check_output("plan_rooms", {"numbers": []}, values)
    assert plan_rooms.checked(bad, items) == {}                      # dropped, not trusted

    agree = plan_rooms.checked(ok, items)
    spaces, notes = plan_rooms.settle(agree)
    assert spaces == {} and notes["104"]["conf"] >= plan_rooms.AGREE_CONF and notes["104"]["method"] == "rule"
    no = {"numbers": [{"id": "N1", "kind": "open_area", "space": None, "confidence": 0.8, "why": "a yard"}]}
    spaces, notes = plan_rooms.settle(plan_rooms.checked(no, items))
    assert spaces == {"104": None} and notes["104"]["ask"]           # rule and model disagree: a person decides
    assert max(n["conf"] for n in (notes["104"], agree["104"])) <= plan_rooms.CAP


def test_floors_on_sheets_of_one_size_and_scale_share_one_frame(monkeypatch, tmp_path):
    from projectmodel.intake import pdfdoc

    monkeypatch.setattr(pdfdoc, "page_size", lambda path, page: (3024.0, 2160.0))
    monkeypatch.setattr(pdfdoc, "text", lambda path, page: '1/4" = 1\'-0"' if page == 9 else '1/8" = 1\'-0"')

    def floor(fl, page, crop):
        return {"kind": "floor", "src": {"file": "plans.pdf", "page": page}, "data": {"floor": fl, "name": fl, "crop": crop}}

    facts = [floor("L1", 0, [400, 300, 2000, 1500]), floor("L2", 1, [450, 320, 1900, 1480]),
             floor("RF", 2, [700, 500, 1500, 1200]), floor("L9", 9, [400, 300, 2000, 1500])]   # L9: another scale
    said = []
    assert floor_geometry.register(tmp_path / "plans.pdf", "plans.pdf", facts, said.append) == 3
    assert facts[0]["data"]["crop"] == facts[1]["data"]["crop"] == facts[2]["data"]["crop"] == [400, 300, 2000, 1500]
    assert facts[1]["data"]["registration"]["own_crop"] == [450, 320, 1900, 1480]
    assert facts[1]["data"]["registration"]["method"] == "rule" and "lined up" in said[0]
    assert "registration" not in facts[3]["data"]                    # a sheet at another scale keeps its own frame


# ---------------------------------------------------------------- IFC export

def test_the_building_exports_as_ifc_with_true_areas_and_its_sources():
    import re

    from projectmodel.intake import ifc

    lw, labels = plan(noise=False)
    m = floor_model.build_from(lw, labels, '1/8" = 1\'-0"')
    crop = [40.0, 40.0, 520.0, 520.0]
    geo = {"scale": m["scale"], "walls": floor_geometry.pack(m["walls"], crop), "groups": m["groups"]}
    rooms = [{"number": r["number"], "name": f"Room {r['number']}", "floor": "L1", "units": ["VAV-1"], "status": "proposed",
              "outline": {"polygon": r["polygon"], "status": r["status"], "area_sqft": r["area_sqft"], "method": "rule",
                          "conf": r["conf"], "on_lines": r["on_lines"], "why": r["why"], "shares_with": []}}
             for r in m["rooms"]]
    b = {"floors": [{"id": "L1", "name": "Level 1", "crop": crop, "file": "plans.pdf", "page": 0, "sheet": "M-101",
                     "geo": geo},
                    {"id": "RF", "name": "Roof", "crop": crop, "file": "plans.pdf", "page": 1, "sheet": "M-102", "geo": None}],
         "rooms": rooms}
    text, counts = ifc.export(b, "Test's building")
    assert counts == {"storeys": 1, "spaces": 4, "wall_lines": len(m["walls"]), "skipped_floors": ["Roof"]}
    assert text.startswith("ISO-10303-21;") and "FILE_SCHEMA(('IFC4'))" in text and text.rstrip().endswith("END-ISO-10303-21;")
    assert "Test''s building" in text and "assumed 10 ft" in text          # quoted, and the assumption is stated
    assert text.count("IFCSPACE(") == 4 and text.count("IFCEXTRUDEDAREASOLID(") == 4
    ids = re.findall(r"^#(\d+)=", text, re.M)
    assert ids == [str(i) for i in range(1, len(ids) + 1)]                 # every line numbered once, in order
    assert set(re.findall(r"#(\d+)", text)) <= set(ids)                    # and every reference points at a line
    guids = re.findall(r"\('([0-9A-Za-z_$]{22})'", text)
    assert len(guids) == len(set(guids)) and all(g[0] in "0123" for g in guids)
    assert ifc.export(b, "Test's building")[0].split("DATA;")[1] == text.split("DATA;")[1]   # the same ids every time
    back = ifc.unpack(geo["walls"], crop)
    assert len(back) == len(m["walls"]) and abs(back[0][0] - m["walls"][0][0]) < 0.05
