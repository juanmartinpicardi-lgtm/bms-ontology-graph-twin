"""The sketch test set (plan-delivery D10): sketches we draw, each with its answer key.

    uv run python scripts/build_sketches.py        # writes tests/fixtures/sketches/<name>.png|jpg and <name>.key.json

Each fixture is written here twice over: the drawing (shapes, lines, words at pixel positions) and the key (units with
their tag and knowledge-model class, links with their relation). The renderer draws the first; the key is saved next
to the image for scoring only. The reader never sees the key: it gets the image alone.

Three styles:
    hand    a pen on paper: wobbly strokes that overshoot at corners, a handwriting font, graph paper on some
    clean   a CAD-like single line or riser: straight lines, arrowheads, a legend
    photo   a hand sketch photographed: the paper on a table, seen in perspective, uneven light, blur and JPEG noise.
            Simulated from the hand drawing (we have no camera here), so the key's regions follow the same warp.

Conventions the key follows (the reader's prompt states the same ones):
    feeds        every drawn pipe or duct between two units, in the direction of flow (the arrow). Where lines meet at
                 a header, every unit upstream of the header feeds every unit downstream of it.
    hasPart      a unit drawn inside another unit (a fan in an air handler), or inside a system's boundary.
    isOnNetwork  a controller (field or supervisory) drawn on a network trunk.
    controls     a controller and the unit it controls, joined by a thin (dotted) line.
Rooms, zones, notes, legends and title text are not units.
"""
from __future__ import annotations

import json
import math
import random
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / "tests/fixtures/sketches"

FONTS = {
    "hand": ["/System/Library/Fonts/Noteworthy.ttc", "/System/Library/Fonts/Supplemental/Bradley Hand Bold.ttf"],
    "hand2": ["/System/Library/Fonts/Supplemental/Bradley Hand Bold.ttf", "/System/Library/Fonts/Noteworthy.ttc"],
    "hand3": ["/System/Library/Fonts/MarkerFelt.ttc", "/System/Library/Fonts/Noteworthy.ttc"],
    "clean": ["/System/Library/Fonts/Helvetica.ttc", "/System/Library/Fonts/Supplemental/Arial.ttf"],
}


@dataclass
class U:
    """A unit: its tag, its class (the key), how it is drawn and where (x0, y0, x1, y1 in pixels)."""
    tag: str
    cls: str
    shape: str                       # box chiller boiler tower pump fan controller network system
    box: tuple[int, int, int, int]
    text: list[str] = field(default_factory=list)   # more words written with it (CHILLER, AIR-COOLED...)
    label: str = "in"                # where the tag is written: in, below, above, left, top-left
    parent: str | None = None        # drawn inside this unit (hasPart): key only, nothing extra is drawn


@dataclass
class L:
    """A link of the key. `path`: the drawn polyline (absolute points), None: an elbow from box to box, [] : not drawn
    on its own (a header line in `lines` stands for it)."""
    src: str
    rel: str
    dst: str
    medium: str = ""                 # chw cw hw air net ctl
    path: list | None = None
    style: str = "solid"             # solid dashed dashdot dotted
    arrow: bool = True
    note: str = ""                   # words written along the line (CHWS)


@dataclass
class Line:
    """A drawn line that is not a key link on its own: a header, a trunk branch, a stub."""
    path: list
    style: str = "solid"
    arrow: bool = False
    note: str = ""
    hop: int | None = None           # the y where it crosses another line: that line breaks there (single lines)


@dataclass
class Fixture:
    name: str
    style: str                       # hand clean photo
    kind: str                        # hand_sketch single_line riser
    title: str
    units: list[U]
    links: list[L]
    lines: list[Line] = field(default_factory=list)
    texts: list[tuple] = field(default_factory=list)   # (x, y, text, size)
    legend: list[tuple] = field(default_factory=list)  # (style, words), drawn in a box at legend_at
    legend_at: tuple[int, int] = (40, 820)
    size: tuple[int, int] = (1600, 1000)
    works: bool = True
    problems: list[dict] = field(default_factory=list)  # {kind, units}
    font: str = "hand"
    paper: str = "plain"             # plain grid


def _c(b):  # centre of a box
    return ((b[0] + b[2]) / 2, (b[1] + b[3]) / 2)


# ---------------------------------------------------------------------------------------------------------------------
# The set. 14 sketches: 7 hand-drawn (3 of them photographed), 5 clean single lines, 2 risers; 3 do not work.

def fixtures() -> list[Fixture]:
    out = []

    # 1. hand: a chilled water plant with its condenser side
    out.append(Fixture(
        "hand_chw_plant", "hand", "hand_sketch", "CHW plant - sketch", paper="grid", units=[
            U("CHWP-1", "Chilled_Water_Pump", "pump", (200, 250, 290, 340), label="below"),
            U("CH-1", "Chiller", "chiller", (560, 220, 840, 380), ["CHILLER"]),
            U("AHU-1", "AHU", "box", (1150, 220, 1400, 380), ["CHW COIL"]),
            U("CDWP-1", "Condenser_Water_Pump", "pump", (400, 660, 490, 750), label="left"),
            U("CT-1", "Cooling_Tower", "tower", (1150, 580, 1400, 760)),
        ], links=[
            L("CHWP-1", "feeds", "CH-1", "chw"),
            L("CH-1", "feeds", "AHU-1", "chw", note="CHWS"),
            L("AHU-1", "feeds", "CHWP-1", "chw", [(1275, 220), (1275, 130), (245, 130), (245, 250)], "dashed",
              note="CHWR"),
            L("CDWP-1", "feeds", "CH-1", "cw", [(490, 705), (640, 705), (640, 380)], note="CWS"),
            L("CH-1", "feeds", "CT-1", "cw", [(780, 380), (780, 670), (1150, 670)], note="CWR"),
            L("CT-1", "feeds", "CDWP-1", "cw", [(1275, 760), (1275, 860), (445, 860), (445, 750)], note="CWS"),
        ], texts=[(60, 930, "mech rm B-12  /  check pump sizes w/ Dave", 26)]))

    # 2. hand: an air handler and its VAV boxes
    out.append(Fixture(
        "hand_ahu_vav", "hand", "hand_sketch", "AHU-1 air side", font="hand2", units=[
            U("AHU-1", "AHU", "box", (120, 330, 480, 570), label="top-left"),
            U("SF-1", "Supply_Fan", "fan", (300, 410, 400, 510), label="below", parent="AHU-1"),
            U("VAV-1", "VAV", "box", (800, 190, 980, 290)),
            U("VAV-2", "VAV", "box", (800, 420, 980, 520)),
            U("VAV-3", "VAV", "box", (800, 650, 980, 750)),
            U("EF-1", "Exhaust_Fan", "fan", (1300, 150, 1400, 250), label="below"),
        ], links=[
            L("AHU-1", "hasPart", "SF-1", path=[]),
            L("AHU-1", "feeds", "VAV-1", "air", []), L("AHU-1", "feeds", "VAV-2", "air", []),
            L("AHU-1", "feeds", "VAV-3", "air", []),
        ], lines=[
            Line([(480, 470), (600, 470)], note="SA"), Line([(600, 240), (600, 700)]),
            Line([(600, 240), (800, 240)], arrow=True), Line([(600, 470), (800, 470)], arrow=True),
            Line([(600, 700), (800, 700)], arrow=True),
            Line([(1350, 150), (1350, 60)], arrow=True, note="to roof"),
        ], texts=[(1040, 225, "Rm 101", 30), (1040, 455, "Rm 102", 30), (1040, 685, "Rm 103", 30),
                  (1180, 330, "toilet exh", 26)]))

    # 3. hand: a hot water loop with two fan coils
    out.append(Fixture(
        "hand_hw_loop", "hand", "hand_sketch", "HW loop", font="hand3", units=[
            U("HWP-1", "Hot_Water_Pump", "pump", (200, 450, 290, 540), label="above"),
            U("B-1", "Boiler", "boiler", (450, 400, 700, 590), ["BOILER"]),
            U("FCU-1", "FCU", "box", (1100, 220, 1320, 330)),
            U("FCU-2", "FCU", "box", (1100, 640, 1320, 750)),
        ], links=[
            L("HWP-1", "feeds", "B-1", "hw"),
            L("B-1", "feeds", "FCU-1", "hw", []), L("B-1", "feeds", "FCU-2", "hw", []),
            L("FCU-1", "feeds", "HWP-1", "hw", []), L("FCU-2", "feeds", "HWP-1", "hw", []),
        ], lines=[
            Line([(700, 495), (880, 495)], note="HWS"), Line([(880, 275), (880, 695)]),
            Line([(880, 275), (1100, 275)], arrow=True), Line([(880, 695), (1100, 695)], arrow=True),
            Line([(1320, 275), (1450, 275), (1450, 880)], "dashed"), Line([(1320, 695), (1450, 695)], "dashed"),
            Line([(1450, 880), (245, 880), (245, 540)], "dashed", arrow=True, note="HWR"),
        ]))

    # 4. hand, does not work: the pump has no loop (nothing comes back)
    out.append(Fixture(
        "hand_pump_no_loop", "hand", "hand_sketch", "HW to AHU-1", works=False,
        problems=[{"kind": "pump_no_loop", "units": ["HWP-1"]}], units=[
            U("HWP-1", "Hot_Water_Pump", "pump", (200, 420, 290, 510), label="below"),
            U("B-1", "Boiler", "boiler", (480, 370, 730, 560), ["BOILER"]),
            U("AHU-1", "AHU", "box", (1050, 370, 1300, 560), ["HW COIL"]),
        ], links=[
            L("HWP-1", "feeds", "B-1", "hw"), L("B-1", "feeds", "AHU-1", "hw", note="HWS"),
        ], lines=[Line([(1300, 465), (1420, 465)])],
        texts=[(1435, 440, "?", 44), (900, 620, "return??", 28)]))

    # 5. hand, does not work: one VAV box has no air source
    out.append(Fixture(
        "hand_vav_no_source", "hand", "hand_sketch", "2nd floor east", font="hand2", works=False,
        problems=[{"kind": "vav_no_air_source", "units": ["VAV-3"]}], units=[
            U("AHU-1", "AHU", "box", (120, 300, 420, 500)),
            U("VAV-1", "VAV", "box", (700, 180, 880, 280)),
            U("VAV-2", "VAV", "box", (700, 420, 880, 520)),
            U("VAV-3", "VAV", "box", (1150, 650, 1330, 750)),
        ], links=[L("AHU-1", "feeds", "VAV-1", "air", []), L("AHU-1", "feeds", "VAV-2", "air", [])],
        lines=[Line([(420, 400), (560, 400)], note="SA"), Line([(560, 230), (560, 470)]),
               Line([(560, 230), (700, 230)], arrow=True), Line([(560, 470), (700, 470)], arrow=True)],
        texts=[(930, 215, "Rm 201", 30), (930, 455, "Rm 202", 30), (1150, 780, "Rm 205 (new)", 30)]))

    # 6. photo of a hand sketch: an air-cooled chiller and two fan coils (works: no condenser water needed)
    out.append(Fixture(
        "photo_chw_aircooled", "photo", "hand_sketch", "CHW - FCUs", units=[
            U("CHWP-1", "Chilled_Water_Pump", "pump", (180, 420, 270, 510), label="above"),
            U("CH-1", "Chiller", "chiller", (420, 360, 700, 570), ["AIR-COOLED", "CHILLER"]),
            U("FCU-1", "FCU", "box", (1050, 200, 1270, 300)),
            U("FCU-2", "FCU", "box", (1050, 640, 1270, 740)),
        ], links=[
            L("CHWP-1", "feeds", "CH-1", "chw"),
            L("CH-1", "feeds", "FCU-1", "chw", []), L("CH-1", "feeds", "FCU-2", "chw", []),
            L("FCU-1", "feeds", "CHWP-1", "chw", []), L("FCU-2", "feeds", "CHWP-1", "chw", []),
        ], lines=[
            Line([(700, 465), (880, 465)], note="CHWS"), Line([(880, 250), (880, 690)]),
            Line([(880, 250), (1050, 250)], arrow=True), Line([(880, 690), (1050, 690)], arrow=True),
            Line([(1270, 250), (1400, 250), (1400, 860)], "dashed"), Line([(1270, 690), (1400, 690)], "dashed"),
            Line([(1400, 860), (225, 860), (225, 510)], "dashed", arrow=True, note="CHWR"),
        ]))

    # 7. photo of a hand riser: a supervisory controller and three field controllers on one MS/TP trunk
    out.append(Fixture(
        "photo_riser", "photo", "riser", "BAS riser", font="hand2", units=[
            U("JACE-1", "Supervisory_Controller", "controller", (650, 90, 900, 190)),
            U("MSTP-1", "Field_Network", "network", (150, 330, 1450, 350), label="above-left"),
            U("DDC-1", "Field_Controller", "controller", (250, 470, 420, 560)),
            U("DDC-2", "Field_Controller", "controller", (700, 470, 870, 560)),
            U("DDC-3", "Field_Controller", "controller", (1150, 470, 1320, 560)),
            U("AHU-1", "AHU", "box", (230, 720, 440, 820)),
            U("VAV-1", "VAV", "box", (690, 720, 880, 820)),
            U("VAV-2", "VAV", "box", (1140, 720, 1330, 820)),
        ], links=[
            L("JACE-1", "isOnNetwork", "MSTP-1", "net", [(775, 190), (775, 340)], arrow=False),
            L("DDC-1", "isOnNetwork", "MSTP-1", "net", [(335, 470), (335, 340)], arrow=False),
            L("DDC-2", "isOnNetwork", "MSTP-1", "net", [(785, 470), (785, 340)], arrow=False),
            L("DDC-3", "isOnNetwork", "MSTP-1", "net", [(1235, 470), (1235, 340)], arrow=False),
            L("DDC-1", "controls", "AHU-1", "ctl", [(335, 560), (335, 720)], "dotted", arrow=False),
            L("DDC-2", "controls", "VAV-1", "ctl", [(785, 560), (785, 720)], "dotted", arrow=False),
            L("DDC-3", "controls", "VAV-2", "ctl", [(1235, 560), (1235, 720)], "dotted", arrow=False),
        ], texts=[(160, 365, "BACnet MS/TP 38.4k", 26)]))

    # 8. clean single line: a two-chiller plant, dedicated pumps, supply and return headers, two towers
    out.append(Fixture(
        "sl_chw_plant", "clean", "single_line", "CHILLED WATER PLANT - SINGLE LINE", size=(1800, 1050), font="clean",
        legend_at=(40, 760), legend=[("solid", "CHWS"), ("dashed", "CHWR"), ("dashdot", "CWS / CWR")], units=[
            U("CT-1", "Cooling_Tower", "tower", (500, 60, 720, 200)),
            U("CT-2", "Cooling_Tower", "tower", (900, 60, 1120, 200)),
            U("CDWP-1", "Condenser_Water_Pump", "pump", (615, 245, 705, 335), label="left"),
            U("CDWP-2", "Condenser_Water_Pump", "pump", (1015, 245, 1105, 335), label="left"),
            U("CH-1", "Chiller", "chiller", (500, 380, 760, 520), ["500 TONS"]),
            U("CH-2", "Chiller", "chiller", (900, 380, 1160, 520), ["500 TONS"]),
            U("CHWP-1", "Chilled_Water_Pump", "pump", (585, 640, 675, 730), label="left"),
            U("CHWP-2", "Chilled_Water_Pump", "pump", (985, 640, 1075, 730), label="left"),
            U("AHU-1", "AHU", "box", (1400, 260, 1650, 380)),
            U("AHU-2", "AHU", "box", (1400, 500, 1650, 620)),
        ], links=[
            L("CDWP-1", "feeds", "CH-1", "cw", [(660, 335), (660, 380)], "dashdot"),
            L("CH-1", "feeds", "CT-1", "cw", [(540, 380), (540, 200)], "dashdot"),
            L("CT-1", "feeds", "CDWP-1", "cw", [(660, 200), (660, 245)], "dashdot"),
            L("CDWP-2", "feeds", "CH-2", "cw", [(1060, 335), (1060, 380)], "dashdot"),
            L("CH-2", "feeds", "CT-2", "cw", [(940, 380), (940, 200)], "dashdot"),
            L("CT-2", "feeds", "CDWP-2", "cw", [(1060, 200), (1060, 245)], "dashdot"),
            L("CHWP-1", "feeds", "CH-1", "chw", [(630, 640), (630, 520)]),
            L("CHWP-2", "feeds", "CH-2", "chw", [(1030, 640), (1030, 520)]),
            *[L(a, "feeds", b, "chw", []) for a in ("CH-1", "CH-2") for b in ("AHU-1", "AHU-2")],
            *[L(a, "feeds", b, "chw", []) for a in ("AHU-1", "AHU-2") for b in ("CHWP-1", "CHWP-2")],
        ], lines=[
            Line([(730, 520), (730, 800), (1330, 800)], note="CHWS"), Line([(1130, 520), (1130, 800)]),
            Line([(1330, 800), (1330, 320)]), Line([(1330, 320), (1400, 320)], arrow=True),
            Line([(1330, 560), (1400, 560)], arrow=True),
            Line([(1650, 320), (1720, 320), (1720, 950)], "dashed"), Line([(1650, 560), (1720, 560)], "dashed"),
            Line([(1720, 950), (630, 950), (630, 730)], "dashed", arrow=True, note="CHWR"),
            Line([(1030, 950), (1030, 730)], "dashed", arrow=True, hop=800),
        ]))

    # 9. clean single line: a heating hot water system (a boundary: its parts), two boilers, two loads
    out.append(Fixture(
        "sl_hw_plant", "clean", "single_line", "HEATING HOT WATER - SINGLE LINE", size=(1700, 1000), font="clean",
        legend_at=(1180, 760), legend=[("solid", "HWS"), ("dashed", "HWR")], units=[
            U("HWS-1", "Hot_Water_System", "system", (60, 120, 900, 860), ["HEATING HOT WATER SYSTEM"],
              label="top-left"),
            U("B-1", "Boiler", "boiler", (450, 200, 700, 360), parent="HWS-1"),
            U("B-2", "Boiler", "boiler", (450, 560, 700, 720), parent="HWS-1"),
            U("HWP-1", "Hot_Water_Pump", "pump", (200, 235, 290, 325), label="below", parent="HWS-1"),
            U("HWP-2", "Hot_Water_Pump", "pump", (200, 595, 290, 685), label="below", parent="HWS-1"),
            U("AHU-1", "AHU", "box", (1150, 200, 1400, 340), ["HW COIL"]),
            U("UH-1", "Unit_Heater", "box", (1150, 560, 1350, 680), ["UNIT HEATER"]),
        ], links=[
            *[L("HWS-1", "hasPart", t, path=[]) for t in ("B-1", "B-2", "HWP-1", "HWP-2")],
            L("HWP-1", "feeds", "B-1", "hw"), L("HWP-2", "feeds", "B-2", "hw"),
            *[L(a, "feeds", b, "hw", []) for a in ("B-1", "B-2") for b in ("AHU-1", "UH-1")],
            *[L(a, "feeds", b, "hw", []) for a in ("AHU-1", "UH-1") for b in ("HWP-1", "HWP-2")],
        ], lines=[
            Line([(700, 280), (800, 280)]), Line([(700, 640), (800, 640)]), Line([(800, 280), (800, 640)]),
            Line([(800, 460), (1000, 460)], note="HWS"), Line([(1000, 270), (1000, 620)]),
            Line([(1000, 270), (1150, 270)], arrow=True), Line([(1000, 620), (1150, 620)], arrow=True),
            Line([(1400, 270), (1550, 270), (1550, 940)], "dashed"), Line([(1350, 620), (1550, 620)], "dashed"),
            Line([(1550, 940), (130, 940), (130, 280)], "dashed", note="HWR"),
            Line([(130, 280), (200, 280)], "dashed", arrow=True), Line([(130, 640), (200, 640)], "dashed", arrow=True),
        ]))

    # 10. clean single line: the air side, two air handlers with their fans and six VAV boxes
    vav = [(60, 140), (180, 260), (300, 380), (420, 500)]
    out.append(Fixture(
        "sl_air_side", "clean", "single_line", "AIR SIDE - SINGLE LINE", size=(1700, 1000), font="clean",
        legend_at=(1180, 820), legend=[("solid", "SUPPLY AIR")], units=[
            U("AHU-1", "AHU", "box", (80, 120, 520, 440), label="top-left"),
            U("RF-1", "Return_Fan", "fan", (130, 220, 230, 320), label="below", parent="AHU-1"),
            U("SF-1", "Supply_Fan", "fan", (360, 220, 460, 320), label="below", parent="AHU-1"),
            *[U(f"VAV-{i + 1}", "VAV", "box", (800, a, 960, b)) for i, (a, b) in enumerate(vav)],
            U("AHU-2", "AHU", "box", (80, 600, 520, 900), label="top-left"),
            U("SF-2", "Supply_Fan", "fan", (360, 700, 460, 800), label="below", parent="AHU-2"),
            U("VAV-5", "VAV", "box", (800, 610, 960, 690)),
            U("VAV-6", "VAV", "box", (800, 810, 960, 890)),
            U("EF-1", "Exhaust_Fan", "fan", (1350, 400, 1450, 500), label="below"),
        ], links=[
            L("AHU-1", "hasPart", "RF-1", path=[]), L("AHU-1", "hasPart", "SF-1", path=[]),
            L("AHU-2", "hasPart", "SF-2", path=[]),
            *[L("AHU-1", "feeds", f"VAV-{i}", "air", []) for i in (1, 2, 3, 4)],
            L("AHU-2", "feeds", "VAV-5", "air", []), L("AHU-2", "feeds", "VAV-6", "air", []),
        ], lines=[
            Line([(520, 270), (650, 270)]), Line([(650, 100), (650, 460)]),
            *[Line([(650, (a + b) // 2), (800, (a + b) // 2)], arrow=True) for a, b in vav],
            Line([(520, 750), (650, 750)]), Line([(650, 650), (650, 850)]),
            Line([(650, 650), (800, 650)], arrow=True), Line([(650, 850), (800, 850)], arrow=True),
            Line([(1400, 400), (1400, 300)], arrow=True), Line([(1200, 450), (1350, 450)], arrow=True),
        ], texts=[(1000, 85, "ZONE 1-01", 22), (1000, 205, "ZONE 1-02", 22), (1000, 325, "ZONE 1-03", 22),
                  (1000, 445, "ZONE 1-04", 22), (1000, 635, "ZONE 2-01", 22), (1000, 835, "ZONE 2-02", 22),
                  (1120, 470, "TOILET EXH", 20)]))

    # 11. clean single line, does not work: a water-cooled chiller with no condenser side
    out.append(Fixture(
        "sl_chiller_no_condenser", "clean", "single_line", "CHILLER CH-1 - SINGLE LINE", size=(1600, 900),
        font="clean", works=False, problems=[{"kind": "chiller_no_condenser", "units": ["CH-1"]}],
        legend_at=(1180, 740), legend=[("solid", "CHWS"), ("dashed", "CHWR")], units=[
            U("CHWP-1", "Chilled_Water_Pump", "pump", (200, 370, 290, 460), label="above"),
            U("CH-1", "Chiller", "chiller", (500, 320, 800, 510), ["WATER-COOLED", "400 TONS"]),
            U("AHU-1", "AHU", "box", (1100, 320, 1350, 510)),
        ], links=[
            L("CHWP-1", "feeds", "CH-1", "chw"), L("CH-1", "feeds", "AHU-1", "chw", note="CHWS"),
            L("AHU-1", "feeds", "CHWP-1", "chw", [(1225, 510), (1225, 700), (245, 700), (245, 460)], "dashed",
              note="CHWR"),
        ], lines=[Line([(580, 320), (580, 230)], "dashdot", note="CWS"),
                  Line([(720, 320), (720, 230)], "dashdot", note="CWR")]))

    # 12. clean controls riser: a supervisory controller on two MS/TP trunks, five field controllers
    eq = [("DDC-1", 180, "AHU-1", "AHU"), ("DDC-2", 500, "AHU-2", "AHU"), ("DDC-3", 960, "VAV-1", "VAV"),
          ("DDC-4", 1190, "VAV-2", "VAV"), ("DDC-5", 1420, "VAV-3", "VAV")]
    out.append(Fixture(
        "riser_bacnet", "clean", "riser", "BAS NETWORK RISER", size=(1700, 1000), font="clean",
        legend_at=(40, 840), legend=[("solid", "BACNET MS/TP"), ("dotted", "CONTROLS")], units=[
            U("JACE-1", "Supervisory_Controller", "controller", (700, 60, 1040, 160), ["SUPERVISORY CONTROLLER"]),
            U("MSTP-1", "Field_Network", "network", (100, 300, 800, 320), label="above-left"),
            U("MSTP-2", "Field_Network", "network", (900, 300, 1600, 320), label="above-left"),
            *[U(d, "Field_Controller", "controller", (x, 450, x + 180, 540)) for d, x, _, _ in eq],
            *[U(t, c, "box", (x, 700, x + 180, 790)) for _, x, t, c in eq],
        ], links=[
            L("JACE-1", "isOnNetwork", "MSTP-1", "net", [(760, 160), (760, 310)], arrow=False),
            L("JACE-1", "isOnNetwork", "MSTP-2", "net", [(1010, 160), (1010, 310)], arrow=False),
            *[L(d, "isOnNetwork", "MSTP-1" if x < 850 else "MSTP-2", "net", [(x + 90, 450), (x + 90, 310)],
                arrow=False) for d, x, _, _ in eq],
            *[L(d, "controls", t, "ctl", [(x + 90, 540), (x + 90, 700)], "dotted", arrow=False) for d, x, t, _ in eq],
        ], texts=[(105, 330, "EOL", 18), (1560, 330, "EOL", 18)]))

    # 13. photo of a hand sketch: a rooftop unit and two VAV boxes
    out.append(Fixture(
        "photo_rtu_vav", "photo", "hand_sketch", "RTU-1 zones", font="hand3", units=[
            U("RTU-1", "RTU", "box", (150, 380, 450, 600), ["ROOFTOP"]),
            U("VAV-1", "VAV", "box", (800, 250, 980, 350)),
            U("VAV-2", "VAV", "box", (800, 620, 980, 720)),
            U("EF-1", "Exhaust_Fan", "fan", (1250, 150, 1350, 250), label="below"),
        ], links=[L("RTU-1", "feeds", "VAV-1", "air", []), L("RTU-1", "feeds", "VAV-2", "air", [])],
        lines=[Line([(450, 490), (600, 490)], note="SA"), Line([(600, 300), (600, 670)]),
               Line([(600, 300), (800, 300)], arrow=True), Line([(600, 670), (800, 670)], arrow=True)],
        texts=[(1030, 285, "office", 30), (1030, 655, "conf rm", 30)]))

    # 14. hand: a plant where the pump tag alone is ambiguous (CWP); the legend says the dash-dot lines are CW
    out.append(Fixture(
        "hand_cw_legend", "hand", "hand_sketch", "plant w/ tower", font="hand3", paper="grid",
        legend_at=(40, 810), legend=[("solid", "CHWS"), ("dashed", "CHWR"), ("dashdot", "CW")], units=[
            U("CHWP-1", "Chilled_Water_Pump", "pump", (200, 250, 290, 340), label="below"),
            U("CH-1", "Chiller", "chiller", (560, 220, 840, 380)),
            U("AHU-1", "AHU", "box", (1150, 220, 1400, 380)),
            U("CWP-1", "Condenser_Water_Pump", "pump", (400, 600, 490, 690), label="left"),
            U("CT-1", "Cooling_Tower", "tower", (1150, 560, 1400, 740)),
        ], links=[
            L("CHWP-1", "feeds", "CH-1", "chw"),
            L("CH-1", "feeds", "AHU-1", "chw"),
            L("AHU-1", "feeds", "CHWP-1", "chw", [(1275, 220), (1275, 130), (245, 130), (245, 250)], "dashed"),
            L("CWP-1", "feeds", "CH-1", "cw", [(490, 645), (640, 645), (640, 380)], "dashdot"),
            L("CH-1", "feeds", "CT-1", "cw", [(780, 380), (780, 650), (1150, 650)], "dashdot"),
            L("CT-1", "feeds", "CWP-1", "cw", [(1275, 740), (1275, 790), (445, 790), (445, 690)], "dashdot"),
        ]))
    return out


# ---------------------------------------------------------------------------------------------------------------------
# Drawing

def _font(kind: str, size: int):
    from PIL import ImageFont
    for p in FONTS.get(kind, FONTS["clean"]):
        try:
            return ImageFont.truetype(p, size)
        except OSError:
            continue
    return ImageFont.load_default(size)


def _anchor(b, toward):
    """The point on box b's edge facing `toward` (orthogonal when `toward` lines up with the box)."""
    x, y = toward
    if x < b[0]:
        return (b[0], min(max(y, b[1]), b[3]))
    if x > b[2]:
        return (b[2], min(max(y, b[1]), b[3]))
    if y < b[1]:
        return (min(max(x, b[0]), b[2]), b[1])
    return (min(max(x, b[0]), b[2]), b[3])


def link_path(link: L, units: dict[str, U]) -> list:
    if link.path is not None:
        return link.path
    a, b = units[link.src].box, units[link.dst].box
    (ax, ay), (bx, by) = _c(a), _c(b)
    if abs(ay - by) < 25:  # level: a straight line between the facing edges
        y = (max(a[1], b[1]) + min(a[3], b[3])) / 2
        return [(a[2], y), (b[0], y)] if ax < bx else [(a[0], y), (b[2], y)]
    mx = (a[2] + b[0]) / 2 if ax < bx else (a[0] + b[2]) / 2
    return [_anchor(a, (mx, ay)), (mx, ay), (mx, by), _anchor(b, (mx, by))]


class Pen:
    """Draws strokes in one of two hands: `hand` (wobbly, overshooting, pressure varies) or `clean` (straight)."""

    def __init__(self, img, style: str, rng: random.Random, font: str):
        from PIL import ImageDraw
        self.img, self.d, self.style, self.rng, self.font = img, ImageDraw.Draw(img), style, rng, font
        self.hand = style != "clean"
        self.ink = (38, 44, 70) if self.hand else (20, 20, 20)
        self.w = 4 if self.hand else 3

    def _wobble(self, pts):
        if not self.hand:
            return [tuple(map(float, p)) for p in pts]
        out = []
        for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
            dx, dy = x1 - x0, y1 - y0
            n_len = math.hypot(dx, dy) or 1
            nx, ny = -dy / n_len, dx / n_len
            n = max(2, int(n_len / 9))
            amp = min(3.2, 0.9 + n_len / 220)
            p1, p2, f = self.rng.uniform(0, 6.28), self.rng.uniform(0, 6.28), self.rng.uniform(0.6, 1.4)
            for i in range(n + 1):
                t = i / n
                off = amp * (0.65 * math.sin(6.28 * f * t + p1) + 0.35 * math.sin(6.28 * 2.6 * t + p2))
                out.append((x0 + dx * t + nx * off, y0 + dy * t + ny * off))
        return out

    def stroke(self, pts, style="solid", width=None):
        w = width or self.w
        pts = self._wobble(pts)
        if style == "solid":
            segs = [pts]
        else:
            pattern = {"dashed": [22, 14], "dotted": [4, 10], "dashdot": [26, 10, 4, 10],
                       "phantom": [44, 9, 7, 9, 7, 9]}[style]
            segs, cur, i, left, on = [], [pts[0]], 0, pattern[0], True
            for p, q in zip(pts, pts[1:]):
                seg = math.dist(p, q)
                pos = 0.0
                while seg - pos > left:
                    pos += left
                    t = pos / seg
                    m = (p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t)
                    if on:
                        cur.append(m)
                        segs.append(cur)
                    cur = [m]
                    on = not on
                    i = (i + 1) % len(pattern)
                    left = pattern[i]
                left -= seg - pos
                if on:
                    cur.append(q)
                else:
                    cur = [q]
            if on and len(cur) > 1:
                segs.append(cur)
        for s in segs:
            if len(s) < 2:
                continue
            if self.hand:
                for a, b in zip(s, s[1:]):
                    self.d.line([a, b], fill=self.ink, width=max(2, w + self.rng.choice((-1, 0, 0, 1))))
            else:
                self.d.line(s, fill=self.ink, width=w, joint="curve")

    def line(self, pts, style="solid", arrow=False, width=None):
        pts = [tuple(map(float, p)) for p in pts]
        if self.hand and len(pts) >= 2:  # a hand overshoots the start a little
            (x0, y0), (x1, y1) = pts[0], pts[1]
            d = math.hypot(x1 - x0, y1 - y0) or 1
            k = self.rng.uniform(-4, 6)
            pts[0] = (x0 - (x1 - x0) / d * k, y0 - (y1 - y0) / d * k)
        self.stroke(pts, style, width)
        if arrow:
            self.arrow(pts[-2], pts[-1])

    def arrow(self, p, q, size=20):
        ang = math.atan2(q[1] - p[1], q[0] - p[0])
        a1, a2 = ang + math.radians(152), ang - math.radians(152)
        l1 = (q[0] + size * math.cos(a1), q[1] + size * math.sin(a1))
        l2 = (q[0] + size * math.cos(a2), q[1] + size * math.sin(a2))
        if self.hand:
            self.stroke([l1, q])
            self.stroke([q, l2])
        else:
            self.d.polygon([q, l1, l2], fill=self.ink)

    def rect(self, b, style="solid", width=None):
        x0, y0, x1, y1 = b
        if self.hand:
            o = lambda: self.rng.uniform(2, 9)  # noqa: E731 - corners overshoot
            self.stroke([(x0 - o(), y0), (x1 + o(), y0)], style, width)
            self.stroke([(x1, y0 - o()), (x1, y1 + o())], style, width)
            self.stroke([(x1 + o(), y1), (x0 - o(), y1)], style, width)
            self.stroke([(x0, y1 + o()), (x0, y0 - o())], style, width)
        else:
            self.stroke([(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)], style, width)

    def circle(self, b):
        cx, cy = _c(b)
        r = (b[2] - b[0]) / 2
        n = 40
        start = self.rng.uniform(0, 6.28)
        turn = 1.08 if self.hand else 1.0
        pts = []
        for i in range(n + 1):
            a = start + 6.28 * turn * i / n
            rr = r * (1 + (self.rng.uniform(-0.03, 0.03) if self.hand else 0))
            pts.append((cx + rr * math.cos(a), cy + rr * math.sin(a)))
        if self.hand:
            self.stroke(pts)
        else:
            self.d.ellipse(b, outline=self.ink, width=self.w)

    def text(self, xy, s, size=30, anchor="la", rotate=None):
        from PIL import Image, ImageDraw
        f = _font(self.font, size)
        rot = rotate if rotate is not None else (self.rng.uniform(-2.5, 2.5) if self.hand else 0)
        if not rot:
            self.d.text(xy, s, fill=self.ink, font=f, anchor=anchor)
            return self.d.textbbox(xy, s, font=f, anchor=anchor)
        bb = self.d.textbbox((0, 0), s, font=f, anchor="la")
        w, h = bb[2] - bb[0] + 12, bb[3] - bb[1] + 16
        layer = Image.new("L", (w, h), 0)
        ImageDraw.Draw(layer).text((6, 6 - bb[1]), s, fill=255, font=f)
        layer = layer.rotate(rot, expand=True, resample=Image.BICUBIC)
        ox = {"l": 0, "m": layer.width / 2, "r": layer.width}[anchor[0]]
        oy = {"a": 0, "m": layer.height / 2, "b": layer.height, "s": layer.height}[anchor[1]]
        x, y = int(xy[0] - ox), int(xy[1] - oy)
        self.img.paste(Image.new("RGB", layer.size, self.ink), (x, y), layer)
        return (x, y, x + layer.width, y + layer.height)


def _draw_unit(pen: Pen, u: U) -> tuple:
    """Draw one unit; returns the region it covers (shape and its words), in pixels."""
    x0, y0, x1, y1 = u.box
    cx, cy = _c(u.box)
    boxes = [u.box]
    big = 30 if pen.hand else 24
    small = 24 if pen.hand else 18
    if u.shape in ("box", "chiller", "boiler", "controller"):
        pen.rect(u.box)
        if u.shape == "chiller":  # the two barrels
            pen.line([(x0 + 18, y1 - 34), (x1 - 18, y1 - 34)], width=2)
            pen.line([(x0 + 18, y0 + 30), (x1 - 18, y0 + 30)], width=2)
        if u.shape == "boiler":  # a flame
            pen.line([(cx - 30, y1 - 18), (cx - 15, y1 - 45), (cx, y1 - 22), (cx + 15, y1 - 50), (cx + 30, y1 - 18)],
                     width=2)
    elif u.shape == "tower":
        inset = (x1 - x0) * 0.18
        pen.stroke([(x0 + inset, y0), (x1 - inset, y0), (x1, y1), (x0, y1), (x0 + inset, y0)])
        pen.circle((cx - 26, y0 + 8, cx + 26, y0 + 60))
    elif u.shape in ("pump", "fan"):
        pen.circle(u.box)
        if u.shape == "pump":
            r = (x1 - x0) / 2
            pen.line([(cx - r * 0.45, cy - r * 0.6), (cx + r * 0.7, cy), (cx - r * 0.45, cy + r * 0.6),
                      (cx - r * 0.45, cy - r * 0.6)], width=2)
        else:
            r = (x1 - x0) / 2
            for a in (0, 2.09, 4.19):
                pen.line([(cx, cy), (cx + r * 0.75 * math.cos(a), cy + r * 0.75 * math.sin(a))], width=2)
    elif u.shape == "network":
        pen.line([(x0, cy), (x1, cy)], width=pen.w + 2)
        pen.line([(x0, cy - 12), (x0, cy + 12)])
        pen.line([(x1, cy - 12), (x1, cy + 12)])
    elif u.shape == "system":
        pen.rect(u.box, "phantom", width=2)
    words = [u.tag, *u.text]
    if u.label == "in":
        h = (big + 6) + (small + 6) * (len(words) - 1)
        y = cy - h / 2 + (6 if u.shape == "chiller" else 28 if u.shape == "tower" else 0)
        for i, w in enumerate(words):
            sz = big if i == 0 else small
            boxes.append(pen.text((cx, y), w, sz, "ma"))
            y += sz + 6
    else:
        if u.label == "below":
            pos, anchor = (cx, y1 + 8), "ma"
        elif u.label == "above":
            pos, anchor = (cx, y0 - 8), "md"
        elif u.label == "left":
            pos, anchor = (x0 - 12, cy - big / 2), "ra"
        elif u.label == "above-left":
            pos, anchor = (x0 + 4, y0 - 44), "la"
        else:  # top-left, inside
            pos, anchor = (x0 + 14, y0 + 10), "la"
        anchor = "ra" if anchor == "ra" else "ma" if anchor in ("ma", "md") else "la"
        if u.label == "above":
            pos = (pos[0], pos[1] - big)
        boxes.append(pen.text(pos, u.tag, big, anchor))
        for i, w in enumerate(u.text):
            boxes.append(pen.text((pos[0] + (10 if anchor == "la" else 0), pos[1] + (big + 6) * (i + 1)), w, small,
                                  anchor))
    return (min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes))


def _paper(img, kind: str, rng: random.Random) -> None:
    from PIL import ImageDraw
    d = ImageDraw.Draw(img)
    if kind == "grid":
        for x in range(0, img.width, 40):
            d.line([(x, 0), (x, img.height)], fill=(214, 226, 238), width=1)
        for y in range(0, img.height, 40):
            d.line([(0, y), (img.width, y)], fill=(214, 226, 238), width=1)


def render(fx: Fixture):
    """The fixture's image (PIL) and its key's regions in pixels of that image."""
    from PIL import Image
    rng = random.Random(fx.name)
    bg = (252, 250, 244) if fx.style != "clean" else (255, 255, 255)
    img = Image.new("RGB", fx.size, bg)
    _paper(img, fx.paper, rng)
    pen = Pen(img, "clean" if fx.style == "clean" else "hand", rng, fx.font)
    units = {u.tag: u for u in fx.units}
    regions = {u.tag: _draw_unit(pen, u) for u in fx.units}
    link_regions = []
    for ln in fx.links:
        pts = link_path(ln, units)
        if pts:
            pen.line(pts, ln.style, ln.arrow)
            if ln.note:
                m = len(pts) // 2
                (ax, ay), (bx, by) = pts[m - 1], pts[m]
                pen.text(((ax + bx) / 2 + 8, (ay + by) / 2 - 34 if ay == by else (ay + by) / 2), ln.note,
                         22 if pen.hand else 18, "la")
            xs, ys = [p[0] for p in pts], [p[1] for p in pts]
            link_regions.append((min(xs) - 10, min(ys) - 10, max(xs) + 10, max(ys) + 10))
        else:
            link_regions.append(None)
    for ln in fx.lines:
        if ln.hop:  # a single line breaks where it crosses another
            pen.d.rectangle((ln.path[0][0] - 9, ln.hop - 10, ln.path[0][0] + 9, ln.hop + 10), fill=bg)
        pen.line(ln.path, ln.style, ln.arrow)
        if ln.note:
            (ax, ay), (bx, by) = ln.path[0], ln.path[1]
            pen.text(((ax + bx) / 2 - 10, (ay + by) / 2 - 34 if ay == by else (ay + by) / 2), ln.note,
                     22 if pen.hand else 18, "la")
    for x, y, s, size in fx.texts:
        pen.text((x, y), s, size if pen.hand else int(size * 0.8), "la")
    pen.text((40, 24), fx.title, 34 if pen.hand else 28, "la", rotate=0 if not pen.hand else None)
    if fx.legend:
        lx, ly = fx.legend_at
        h = 40 * len(fx.legend) + 50
        pen.rect((lx, ly, lx + 330, ly + h))
        pen.text((lx + 14, ly + 8), "LEGEND", 20 if not pen.hand else 24, "la")
        for i, (style, words) in enumerate(fx.legend):
            y = ly + 60 + 40 * i
            pen.line([(lx + 16, y), (lx + 110, y)], style)
            pen.text((lx + 128, y - 14), words, 20 if not pen.hand else 24, "la")
    return img, regions, link_regions


def _homography(src, dst):
    import numpy as np
    a = []
    for (x, y), (u, v) in zip(src, dst):
        a.append([x, y, 1, 0, 0, 0, -u * x, -u * y, -u])
        a.append([0, 0, 0, x, y, 1, -v * x, -v * y, -v])
    _, _, vt = np.linalg.svd(np.array(a, float))
    h = vt[-1].reshape(3, 3)
    return h / h[2, 2]


def photograph(img, rng: random.Random):
    """The sketch as a phone photo of the paper: on a table, in perspective, light from one side, a little blur and
    JPEG noise. Returns the photo and a function mapping a point of the drawing to the photo."""
    import numpy as np
    from PIL import Image, ImageFilter
    w, h = img.size
    W, H = int(w * 1.1), int(h * 1.12)
    j = lambda s: rng.uniform(-s, s)  # noqa: E731
    quad = [(W * 0.07 + j(25), H * 0.06 + j(20)), (W * 0.94 + j(25), H * 0.04 + j(20)),
            (W * 0.97 + j(20), H * 0.95 + j(15)), (W * 0.03 + j(20), H * 0.93 + j(15))]
    corners = [(0, 0), (w, 0), (w, h), (0, h)]
    fwd = _homography(corners, quad)
    inv = np.linalg.inv(fwd)
    coeffs = (inv / inv[2, 2]).flatten()[:8]
    paper = img.convert("RGBA")
    warped = paper.transform((W, H), Image.PERSPECTIVE, tuple(coeffs), Image.BICUBIC)
    table = Image.new("RGB", (W, H), (96, 78, 62))
    grain = (np.random.default_rng(rng.randrange(1 << 30)).normal(0, 9, (H, W, 1))).astype(np.int16)
    table = Image.fromarray(np.clip(np.asarray(table, np.int16) + grain, 0, 255).astype(np.uint8))
    table.paste(warped, (0, 0), warped)
    arr = np.asarray(table, np.float32)
    yy, xx = np.mgrid[0:H, 0:W]
    light = 0.78 + 0.28 * (1 - xx / W) * (0.7 + 0.3 * (1 - yy / H))  # brighter from the left
    shadow = np.clip((xx / W - 0.55) * 2.2, 0, 1) * np.clip((yy / H - 0.45) * 2.2, 0, 1) * 0.22
    arr = arr * (light - shadow)[..., None] * np.array([1.0, 0.97, 0.9])
    arr += np.random.default_rng(rng.randrange(1 << 30)).normal(0, 4, arr.shape)
    photo = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(0.9))

    def to_photo(x, y):
        p = fwd @ np.array([x, y, 1.0])
        return float(p[0] / p[2]), float(p[1] / p[2])
    return photo, to_photo


def build(out: Path = OUT, only: list[str] | None = None) -> list[Path]:
    """Draw every fixture and write its image and key. Returns the image paths."""
    out.mkdir(parents=True, exist_ok=True)
    written = []
    for fx in fixtures():
        if only and fx.name not in only:
            continue
        img, regions, link_regions = render(fx)
        mapper = None
        if fx.style == "photo":
            img, mapper = photograph(img, random.Random(fx.name + "/photo"))
        W, H = img.size

        def norm(b):
            if b is None:
                return None
            if mapper:
                pts = [mapper(b[0], b[1]), mapper(b[2], b[1]), mapper(b[2], b[3]), mapper(b[0], b[3])]
                b = (min(p[0] for p in pts), min(p[1] for p in pts), max(p[0] for p in pts), max(p[1] for p in pts))
            return [round(max(0, b[0]) / W, 4), round(max(0, b[1]) / H, 4), round(min(W, b[2]) / W, 4),
                    round(min(H, b[3]) / H, 4)]
        ext = "jpg" if fx.style == "photo" else "png"
        path = out / f"{fx.name}.{ext}"
        if ext == "jpg":
            img.save(path, quality=72)
        else:
            img.save(path, optimize=True)
        kinds = {"Field_Controller": "controller", "Supervisory_Controller": "controller", "Field_Network": "network",
                 "Hot_Water_System": "system", "Chilled_Water_System": "system"}
        key = {"name": fx.name, "image": path.name, "style": fx.style, "kind": fx.kind, "title": fx.title,
               "size": [W, H], "works": fx.works, "problems": fx.problems,
               "units": [{"tag": u.tag, "class": u.cls, "kind": kinds.get(u.cls, "equipment"),
                          "region": norm(regions[u.tag])} for u in fx.units],
               "links": [{"src": ln.src, "rel": ln.rel, "dst": ln.dst, "medium": ln.medium,
                          "region": norm(r)} for ln, r in zip(fx.links, link_regions)],
               "note": ("simulated photo of the hand drawing (perspective, light, blur, JPEG)"
                        if fx.style == "photo" else "")}
        (out / f"{fx.name}.key.json").write_text(json.dumps(key, indent=1) + "\n")
        written.append(path)
    return written


def load_keys(folder: Path = OUT) -> list[dict]:
    """Every key in the set, with `path` to its image."""
    keys = []
    for p in sorted(folder.glob("*.key.json")):
        k = json.loads(p.read_text())
        k["path"] = str(folder / k["image"])
        keys.append(k)
    return keys
