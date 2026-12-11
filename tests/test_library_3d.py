"""3D drawings for every equipment library family: each entry draws, the families' options come from the model code
and the schedule tags, points land only on parts the builder draws (the rest stay listed as not on the drawing), and
the library-only templates stay out of the mapper. No browser, no model."""
import re
from dataclasses import replace
from pathlib import Path

import pytest

from projectmodel.equipment_library.catalog import load_library
from projectmodel.equipment_library.workspace import graphic, graphic_payload, rows
from projectmodel.equipment_view import MODULES, load_anchors
from projectmodel.graphics.coverage import DRAWN_3D
from projectmodel.knowledge_model import load_knowledge_model
from projectmodel.mapper.pipeline import Mapper

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "src/projectmodel/app"
LIBRARY_ONLY = {"coil", "lab_valve", "fume_hood", "humidifier", "vfd", "hydronic_specialty", "water_treatment"}


@pytest.fixture(scope="module")
def km():
    return load_knowledge_model()


@pytest.fixture(scope="module")
def lib(km):
    return load_library(km=km)


def test_every_library_entry_has_a_drawing(km):
    entries = rows(km=km)["entries"]
    assert entries and all(r["graphic"] for r in entries), [r["id"] for r in entries if not r["graphic"]]


def test_an_entry_without_a_template_says_why(lib, km):
    e = replace(lib.entries["car-mon-wxs-100"], template=None)
    g = graphic(e, km)
    assert not g["available"] and "no template" in g["why"]


def test_every_drawn_template_has_a_builder():
    html = (APP / "equipment3d.html").read_text()
    build = re.search(r"const BUILD = \{(.*?)\};", html, re.S).group(1)
    for t in DRAWN_3D:
        assert re.search(rf"\b{t}: \w+\.build", build), t
    for m in MODULES:
        assert (APP / "equipment3d" / m).exists(), m


@pytest.mark.parametrize("eid,expect", [
    ("phoenix-controls-bsva210", {"dual": True, "size": "10 in"}),
    ("phoenix-controls-bsva108", {"dual": False, "size": "8 in"}),
    ("car-mon-wxs-100", {"kind": "snorkel"}),
    ("carel-ug150h1105", {"gas": True}),
    ("taco-ca300-125", {"kind": "expansion_tank"}),
    ("bell-gossett-d40v", {"kind": "expansion_tank"}),
    ("taco-4905ad-125", {"kind": "air_dirt_separator"}),
    ("bell-gossett-crs-4", {"kind": "air_separator"}),
    ("daikin-applied-5bd1002b", {"booster": True, "medium": "hot_water"}),
    ("representative-humidifier", {"gas": False, "electric": True}),
])
def test_library_variants(lib, km, eid, expect):
    v = graphic_payload(lib.entries[eid], km)["variant"]
    assert {k: v.get(k) for k in expect} == expect


def test_points_land_only_on_drawn_parts(lib, km):
    """A point goes on a part the builder draws or stays listed as not on the drawing: never a guessed part."""
    anchors = load_anchors()
    for e in lib.entries.values():
        if e.template not in LIBRARY_ONLY:
            continue
        p = graphic_payload(e, km, anchors)
        parts = set(anchors[e.template]["parts"])
        for pid, pt in p["points"].items():
            if pid in p["unplaced"]:
                continue
            assert pt["part"] in parts, (e.id, pt["label"], pt["part"])


def test_library_only_templates_stay_out_of_the_mapper(km):
    for t in LIBRARY_ONLY:
        assert t in km.templates and not km.templates[t].mapper
        assert not km.templates[t].name_patterns
    mapped = {t.id for t in Mapper(km)._templates()}
    assert not mapped & LIBRARY_ONLY and {"ahu", "vav", "pump"} <= mapped
