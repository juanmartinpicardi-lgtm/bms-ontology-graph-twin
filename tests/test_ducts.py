"""Unit symbols, duct lines and duct networks read from a plan's lines (intake/ducts.py), on a drawn-up example."""
import numpy as np

from projectmodel.intake import ducts, floor_model


def box(x, y, w=10, h=8, style=((0.0,), 0.8)):
    return {"poly": ((x, y), (x + w, y), (x + w, y + h), (x, y + h)), "bbox": (x, y, x + w, y + h), "style": style}


def test_the_unit_symbol_is_the_shape_beside_the_tag_not_the_tag():
    units = [box(100, 100), box(300, 100), box(500, 100)]
    duct = [box(x, 104, 12, 3, style=((0.1, 0.3, 0.6), 0.35)) for x in range(60, 560, 12)]
    labels = [(b["bbox"][2] + 4, b["bbox"][3] + 2, b["bbox"][2] + 30, b["bbox"][3] + 9) for b in units]
    style = ducts.unit_style(units + duct, labels, pt_per_ft=6.75)
    assert style == ((0.0,), 0.8)  # one shape per tag, where the duct style has dozens
    found = [s for s in units + duct if s["style"] == style]
    assert ducts.unit_shape(found, labels[1], 6.75) is units[1]
    assert ducts.centre(units[1]) == (305, 104)


def test_a_tag_between_two_symbols_names_neither():
    a, b = box(100, 100), box(140, 100)
    assert ducts.unit_shape([a, b], (118, 112, 132, 119), 6.75) is None


def test_a_shape_that_holds_the_tag_is_not_its_unit():
    bubble = box(100, 100, 40, 20)
    assert ducts.unit_shape([bubble], (105, 105, 130, 112), 6.75) is None


def _linework(groups):
    segs, gid, gs = [], [], []
    for i, (color, weight, lines) in enumerate(groups):
        g = floor_model.Group(f"G{i + 1}", "", color, weight, False)
        for s in lines:
            segs.append(s)
            gid.append(i)
            g.n += 1
            g.length += float(np.hypot(s[2] - s[0], s[3] - s[1]))
        gs.append(g)
    return floor_model.Linework(np.array(segs, dtype=np.float32), np.array(gid, dtype=np.int32), gs, (0, 0, 700, 300))


def test_the_duct_style_runs_into_the_units_and_networks_join_what_touches():
    units = [box(100, 100), box(300, 100), box(500, 100), box(300, 220)]
    main = [(60.0, 104.0, 560.0, 104.0)]                   # one run through the first three units
    stub = [(240.0, 224.0, 330.0, 224.0)]                  # a separate run at the fourth
    walls = [(0.0, 50.0, 700.0, 50.0), (0.0, 280.0, 700.0, 280.0)]
    lw = _linework([((0.45,), 0.7, walls), ((0.1, 0.3, 0.6), 0.35, main + stub)])
    gid, how = ducts.duct_group(lw, units, skip_ids={"G1"})
    assert gid == "G2" and how["method"] == "rule" and "4 of the 4" in how["why"]
    named = [{"normal": f"VAV{i}", "bbox": u["bbox"]} for i, u in enumerate(units, 1)]
    nets = ducts.networks(lw.of({gid}), lw.crop, named, pt_per_ft=6.75)
    assert [n["units"] for n in nets] == [["VAV1", "VAV2", "VAV3"], ["VAV4"]]


def test_no_duct_style_without_unit_symbols():
    lw = _linework([((0.1, 0.3, 0.6), 0.35, [(0.0, 10.0, 600.0, 10.0)])])
    assert ducts.duct_group(lw, [], set()) == (None, {})
