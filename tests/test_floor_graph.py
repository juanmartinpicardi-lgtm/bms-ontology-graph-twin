"""Floors and rooms as drawn, in the knowledge graph and the digital twin (floor_geometry.in_metres, publish, twin_view).

Uses the synthetic plan of test_floor_model: four 20 ft rooms at 1/8 inch to the foot, a 3 ft door in every inner wall.
"""
import json

import pytest

from projectmodel import twin_view
from projectmodel.intake import floor_geometry, floor_model
from projectmodel.intake.model import _outline

from test_floor_model import FT, SIDE, X0, Y0, plan

M_PER_FT = 0.3048
CROP = [40.0, 40.0, 520.0, 520.0]


def drawn_floor():
    lw, labels = plan(noise=False)
    m = floor_model.build_from(lw, labels, '1/8" = 1\'-0"')
    geo = {"scale": m["scale"], "walls": floor_geometry.pack(m["walls"], CROP), "doors": "", "groups": m["groups"],
           "n_walls": len(m["walls"])}
    floor = {"id": "L1", "name": "Level 1", "crop": CROP, "geo": geo,
             "registration": {"method": "rule", "conf": 0.8, "why": "same place on sheets of one size and scale"}}
    return m, floor


def test_wall_pieces_on_one_line_become_one_and_nothing_moves():
    pieces = [(0, 0, 10, 0), (10, 0, 25, 0.01), (24, 0, 40, 0), (60, 0, 70, 0), (5, 5, 5, 30), (0, 0, 30, 30)]
    out = sorted(floor_geometry.merge(pieces, 0.5))
    assert (0, 0, 40, 0.0) in [tuple(round(v, 1) for v in s) for s in out]   # touching and overlapping: one line
    assert any(s[0] == 60 for s in out)                                         # a gap of 20 stays a gap
    assert (0, 0, 30, 30) in out and len(out) == 4                              # slanted lines are kept as drawn


def test_a_floor_goes_into_the_graph_in_metres_at_the_printed_scale():
    m, floor = drawn_floor()
    g = floor_geometry.in_metres(floor)
    ppm = FT / M_PER_FT
    assert g["pt_per_m"] == pytest.approx(ppm, rel=1e-3) and g["scale"]["text"] == '1/8" = 1\'-0"'
    assert g["frame_m"] == pytest.approx([480 / ppm, 480 / ppm], abs=0.01)
    assert g["lined_up"]["method"] == "rule" and g["wall_styles"][0]["role"] == "wall"
    # the outer walls are 40 ft = 12.19 m long, (X0 - crop) / ppm from the frame's corner
    xs = sorted({round(v, 1) for w in g["walls"] for v in (w[0], w[2])})
    assert xs[0] == pytest.approx((X0 - CROP[0]) / ppm, abs=0.05)
    assert xs[-1] - xs[0] == pytest.approx(40 * M_PER_FT, abs=0.05)
    assert len(g["walls"]) < len(m["walls"]) + 1          # merged, never more pieces than drawn
    assert floor_geometry.in_metres({**floor, "geo": {**floor["geo"], "n_walls": 0}}) is None


def test_a_room_carries_its_outline_in_metres_with_how_it_was_found():
    m, floor = drawn_floor()
    r = next(r for r in m["rooms"] if r["number"] == "101")
    o = floor_geometry.outline_in_metres({**r, "method": "rule"}, floor)
    assert o["status"] == "closed" and o["method"] == "rule" and o["on_lines"] > 0.9 and "walls" in o["why"]
    assert o["area_m2"] == pytest.approx(400 * M_PER_FT ** 2, rel=0.03)
    xs = [p[0] for p in o["polygon_m"]]
    ppm = FT / M_PER_FT
    assert min(xs) == pytest.approx((X0 - CROP[0]) / ppm, abs=0.05)
    assert max(xs) - min(xs) == pytest.approx(SIDE / ppm, abs=0.05)
    assert floor_geometry.outline_in_metres({"polygon": [], "status": "open"}, floor) is None


def test_a_number_that_is_not_a_room_gives_the_area_back_to_the_named_room():
    rooms = [{"number": "225", "status": "shared", "shares_with": ["300"], "polygon": [[0, 0], [1, 0], [1, 1]],
              "area_sqft": 160.0, "on_lines": 0.9, "conf": 0.6, "why": ""},
             {"number": "300", "status": "shared", "shares_with": ["225"], "polygon": [[0, 0], [1, 0], [1, 1]],
              "area_sqft": 160.0, "on_lines": 0.9, "conf": 0.6, "why": ""},
             {"number": "229", "status": "shared", "shares_with": ["231"], "polygon": [[0, 0], [1, 0], [1, 1]],
              "area_sqft": 200.0, "on_lines": 0.9, "conf": 0.6, "why": ""},
             {"number": "231", "status": "shared", "shares_with": ["229"], "polygon": [[0, 0], [1, 0], [1, 1]],
              "area_sqft": 200.0, "on_lines": 0.9, "conf": 0.6, "why": ""}]
    names = {"225": "Office", "300": "", "229": "Office", "231": "Lab"}
    assert floor_geometry.unshare(rooms, names) == 1
    by = {r["number"]: r for r in rooms}
    assert by["225"]["status"] == "closed" and "no room name" in by["225"]["why"]
    assert by["300"]["status"] == "open" and not by["300"]["polygon"]
    assert by["229"]["status"] == by["231"]["status"] == "shared"      # two named rooms: a person decides


def test_rooms_that_do_not_close_or_share_an_area_are_asked():
    m = {"spaces": [{"id": "U1", "area_sqft": 120.0}], "candidates": {"160": [["U1", 2.5]]}}
    q = floor_geometry.open_question({"data": {"number": "160", "name": "Lab"}}, {"status": "open"}, m, "M201")
    assert "do not close" in q["q"] and q["field"] == "outline_space"
    assert [o["value"] for o in q["options"]] == ["U1", None]
    lone = floor_geometry.open_question({"data": {"number": "163", "name": "Office"}}, {}, {"spaces": [], "candidates": {}}, "M201")
    assert [o["value"] for o in lone["options"]] == [None]
    s = floor_geometry.shared_question({"data": {"number": "229", "name": "Office"}},
                                       {"shares_with": ["231"], "area_sqft": 216.3}, {"231": "Lab"}, "M202")
    assert "231 Lab" in s["q"] and [o["value"] for o in s["options"]] == ["__shared__", "__none__"]


def test_a_persons_answer_about_a_shared_area_decides_the_outline():
    out = {"polygon": [[0, 0], [9, 0], [9, 9]], "status": "shared", "method": "rule", "conf": 0.6}
    room = lambda v: {"data": {"floor": "L1", "outline": out, "outline_space": v}}  # noqa: E731
    assert _outline(room("__none__"), []) is None
    kept = _outline(room("__shared__"), [])
    assert kept["method"] == "human" and kept["polygon"] == out["polygon"]
    assert _outline(room(None), []) is out


def test_the_twin_draws_a_floor_from_its_plan_and_rooms_from_their_outlines():
    m, floor = drawn_floor()
    plan_attrs = floor_geometry.in_metres(floor) | {"source": {"file": "plans.pdf", "ref": "M-101 page 1", "method": "parsed"}}
    r = next(r for r in m["rooms"] if r["number"] == "101")
    o = floor_geometry.outline_in_metres({**r, "method": "rule"}, floor)
    row = lambda i, cls, label, attrs: {"id": i, "kind": "location", "class": cls, "label": label,  # noqa: E731
                                        "attrs": json.dumps(attrs), "status": "proposed", "source_file": "plans.pdf",
                                        "source_ref": "M-101 page 1"}
    nodes = {"floor:L1": row("floor:L1", "Floor", "Level 1", {"level": "L1", "order": 0, "plan": plan_attrs}),
             "room:101": row("room:101", "Room", "101 Office", {"floor": "L1", "number": "101", "name": "Office",
                                                                "outline": o, "number_m": [3.0, 4.0]}),
             "room:102": row("room:102", "Room", "102 Lab", {"floor": "L1", "number": "102", "name": "Lab"})}
    levels, rooms, _ = twin_view.spaces(nodes)
    lv = levels[0]
    assert lv["plan"]["walls"] and lv["plan"]["frame"] == plan_attrs["frame_m"] and lv["plan"]["scale"] == '1/8" = 1\'-0"'
    by = {x["num"]: x for x in rooms["L1"]}
    assert by["101"]["poly"] == o["polygon_m"] and by["101"]["os"] == "closed" and by["101"]["at"] == [3.0, 4.0]
    assert "poly" not in by["102"]                            # no outline: the page shows it at its number, if any
