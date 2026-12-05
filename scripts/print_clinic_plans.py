# /// script
# requires-python = ">=3.11"
# dependencies = ["ifcopenshell", "matplotlib", "numpy", "shapely"]
# ///
"""Print the buildingSMART Medical-Dental Clinic sample model as HVAC floor plans, with the answer key that comes with it.

    uv run scripts/print_clinic_plans.py          # writes the two outputs below

Source (data/raw/clinic/, see data/raw/SOURCES.md): Clinic_Architectural.ifc and Clinic_HVAC.ifc, a real two-storey
clinic whose information was redacted, published by buildingSMART International under CC BY 4.0.

Outputs:
    test_packages/clinic/Clinic_floor_plans.pdf    three 36x24" sheets: M-101 first floor, M-102 second floor,
                                                   M-103 roof. Walls and doors are cut at 1.2 m like a real plan;
                                                   ducts, pipes and air terminals are drawn in plan; every room has
                                                   its name above its number; every unit has its tag (bold).
    data/ground_truth/clinic/                      the answer key in the Troop D format (spaces, equipment,
                                                   relations, an empty points list) plus each room's outline in
                                                   metres and in page points (rooms_geometry.json).

Everything printed comes from the model: room numbers and names (IfcSpace Name and LongName), unit tags (Revit
"Mark"), the room each unit is in (its IfcSpace container) and which AHU feeds each VAV (shared "System Name").
Nothing is tuned to the plan reader: the clinic numbers rooms 1C18 and 2D05, a style the reader may not know yet.

What we changed (CC BY 4.0 asks us to say): the models are printed as drawings, the HVAC model's units are labelled
with their Mark, and a title block was added. The geometry and names are not edited.

Needs ifcopenshell, matplotlib and shapely, which the app does not: run it with uv as above. It takes a few minutes.
"""
from __future__ import annotations

import csv
import json
import multiprocessing
from collections import defaultdict
from pathlib import Path

import ifcopenshell
import ifcopenshell.geom
import ifcopenshell.util.element as ue
import matplotlib

matplotlib.use("pdf")
matplotlib.rcParams["pdf.fonttype"] = 42  # real text in the PDF, so the readers see words, not outlines
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib.backends.backend_pdf import PdfPages  # noqa: E402
from matplotlib.collections import LineCollection  # noqa: E402
from shapely.geometry import MultiPoint, Polygon  # noqa: E402
from shapely.ops import polygonize, unary_union  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data/raw/clinic"
OUT_PDF = ROOT / "test_packages/clinic/Clinic_floor_plans.pdf"
KEY = ROOT / "data/ground_truth/clinic"

PAGE_W, PAGE_H = 2592.0, 1728.0          # 36 x 24 in, in points
DRAW = (60.0, 2230.0, 110.0, 1668.0)     # x0, x1, y0, y1 of the drawing area (the title block is to the right)
SCALES = [(48, '1/4" = 1\'-0"'), (64, '3/16" = 1\'-0"'), (96, '1/8" = 1\'-0"'), (128, '3/32" = 1\'-0"'),
          (192, '1/16" = 1\'-0"')]
CUT = 1.2                                # plan cut height above the floor, m

FLOORS = [  # id, storey elevation (m), sheet, title
    ("L1", 0.0, "M-101", "FIRST FLOOR HVAC PLAN"),
    ("L2", 4.57, "M-102", "SECOND FLOOR HVAC PLAN"),
    ("RF", 9.25, "M-103", "HVAC ROOF PLAN"),
]
KIND = {  # Revit family -> (kind, Brick class) for the answer key
    "Air Handling Unit": ("ahu", "AHU"),
    "Screw Chiller": ("chiller", "Chiller"),
    "Centrifugal Fan": ("ef", "Exhaust_Fan"),
    "Exhaust Unit": ("ef", "Exhaust_Fan"),
    "VAV Unit": ("vav", "VAV"),
}


def floor_at(z: float) -> str:
    """The floor whose band holds height z (m): from 0.3 m below one storey to 0.3 m below the next."""
    fid = FLOORS[0][0]
    for f, elev, *_ in FLOORS:
        if z >= elev - 0.3:
            fid = f
    return fid


def shapes(model, elements) -> dict[int, np.ndarray]:
    """World-coordinate triangles (n x 3 x 3, metres) per element id."""
    st = ifcopenshell.geom.settings()
    st.set(st.USE_WORLD_COORDS, True)
    out = {}
    it = ifcopenshell.geom.iterator(st, model, multiprocessing.cpu_count(), include=elements)
    if it.initialize():
        while True:
            s = it.get()
            v = np.array(s.geometry.verts, dtype=float).reshape(-1, 3)
            f = np.array(s.geometry.faces, dtype=int).reshape(-1, 3)
            if len(f):
                out[s.id] = v[f]
            if not it.next():
                break
    return out


def section(tris: np.ndarray, z: float) -> list[tuple[tuple[float, float], tuple[float, float]]]:
    """Where the plane at height z cuts the triangles: one 2D segment per triangle it crosses."""
    segs = []
    d = tris[:, :, 2] - z
    cross = (d.min(axis=1) < 0) & (d.max(axis=1) > 0)
    for t, dd in zip(tris[cross], d[cross]):
        pts = []
        for i, j in ((0, 1), (1, 2), (2, 0)):
            if (dd[i] < 0) != (dd[j] < 0):
                k = dd[i] / (dd[i] - dd[j])
                p = t[i] + k * (t[j] - t[i])
                pts.append((p[0], p[1]))
        if len(pts) == 2:
            segs.append((pts[0], pts[1]))
    return segs


def hull(tris: np.ndarray):
    return MultiPoint(tris.reshape(-1, 3)[:, :2]).convex_hull


def storey_of(el) -> str:
    """The storey an element or a space belongs to, by name."""
    c = el
    for _ in range(6):
        c = ue.get_container(c) or ue.get_aggregate(c)
        if c is None:
            return ""
        if c.is_a("IfcBuildingStorey"):
            return c.Name
    return ""


def main() -> None:
    arch = ifcopenshell.open(str(RAW / "Clinic_Architectural.ifc"))
    hvac = ifcopenshell.open(str(RAW / "Clinic_HVAC.ifc"))

    walls = [*arch.by_type("IfcWall"), *arch.by_type("IfcCurtainWall")]  # IfcWall includes IfcWallStandardCase
    doors, windows = list(arch.by_type("IfcDoor")), list(arch.by_type("IfcWindow"))
    stairs = list(arch.by_type("IfcStairFlight"))
    spaces = list(hvac.by_type("IfcSpace"))
    ducts = [*hvac.by_type("IfcFlowSegment"), *hvac.by_type("IfcFlowFitting")]
    terminals = list(hvac.by_type("IfcFlowTerminal"))
    units = [e for e in [*hvac.by_type("IfcEnergyConversionDevice"), *hvac.by_type("IfcFlowMovingDevice"),
             *hvac.by_type("IfcFlowController")] if "VAV" in e.Name or not e.is_a("IfcFlowController")]

    print("geometry: architecture …")
    ga = shapes(arch, walls + doors + windows + stairs)
    print("geometry: HVAC …")
    gh = shapes(hvac, spaces + ducts + terminals + units)

    # rooms: outline from a cut 0.5 m above the floor, the largest closed area -----------------------------------
    rooms = []
    for sp in spaces:
        t = gh.get(sp.id())
        if t is None:
            continue
        z0 = float(t[:, :, 2].min())
        poly = max(polygonize([*section(t, z0 + 0.5)]), key=lambda p: p.area, default=None)
        if poly is None or poly.area < 0.5:
            poly = hull(t)
        rooms.append({"ifc": sp, "number": sp.Name, "name": (sp.LongName or "").strip(), "floor": floor_at(z0),
                      "storey": storey_of(sp), "poly": poly})

    # one transform for every sheet, so the floors stack ----------------------------------------------------------
    allxy = np.vstack([t.reshape(-1, 3)[:, :2] for t in list(ga.values())])
    lo, hi = allxy.min(axis=0), allxy.max(axis=0)
    w_in, h_in = (DRAW[1] - DRAW[0]) / 72, (DRAW[3] - DRAW[2]) / 72
    ratio, scale_txt = next((r, s) for r, s in SCALES if (hi - lo)[0] * 39.37 / r <= w_in and (hi - lo)[1] * 39.37 / r <= h_in)
    k = 39.37 / ratio * 72  # points per metre on paper
    off = np.array([(DRAW[0] + DRAW[1]) / 2, (DRAW[2] + DRAW[3]) / 2]) - (lo + hi) / 2 * k

    def P(x, y):
        return (x * k + off[0], y * k + off[1])

    # equipment and the answer key --------------------------------------------------------------------------------
    eq = []
    for e in units:
        t = gh.get(e.id())
        ps = ue.get_psets(e)
        mark = (ps.get("Identity Data", {}).get("Mark") or "").strip()
        fam = e.Name.split(":")[0].removeprefix("M_")
        kind, cls = next((v for key, v in KIND.items() if key in fam), ("other", "HVAC_Equipment"))
        sp = ue.get_container(e)
        c = hull(t).centroid if t is not None else None
        eq.append({"el": e, "tag": mark, "family": fam, "kind": kind, "class": cls, "tris": t,
                   "floor": floor_at(float(t[:, :, 2].min())) if t is not None else "",
                   "room": sp.Name if sp is not None and sp.is_a("IfcSpace") else "",
                   "systems": [s.strip() for s in str(ps.get("Mechanical", {}).get("System Name") or "").split(",") if s.strip()],
                   "xy": (c.x, c.y) if c is not None else None,
                   "flow": ps.get("Mechanical - Flow", {}).get("Air Flow") or ps.get("Mechanical - Flow", {}).get("Supply Airflow")})
    eq = [u for u in eq if u["tag"]]

    # draw --------------------------------------------------------------------------------------------------------
    OUT_PDF.parent.mkdir(parents=True, exist_ok=True)
    per_floor = defaultdict(lambda: defaultdict(list))
    for gid, t in ga.items():
        z0 = float(t[:, :, 2].min())
        per_floor[floor_at(z0)]["arch"].append(t)
    for e in ducts + terminals:
        if (t := gh.get(e.id())) is not None:
            z0 = float(t[:, :, 2].min())
            per_floor[floor_at(z0)]["terminal" if e.is_a("IfcFlowTerminal") else "duct"].append(t)

    with PdfPages(OUT_PDF, metadata={"Title": "Medical-Dental Clinic - HVAC floor plans (printed from the sample model)",
                                     "Author": "buildingSMART International sample model, CC BY 4.0"}) as pdf:
        for n, (fid, elev, sheet, title) in enumerate(FLOORS, 1):
            fig = plt.figure(figsize=(PAGE_W / 72, PAGE_H / 72))
            ax = fig.add_axes([0, 0, 1, 1])
            ax.set_xlim(0, PAGE_W)
            ax.set_ylim(0, PAGE_H)
            ax.axis("off")

            def lines(segs, **kw):
                if segs:
                    ax.add_collection(LineCollection([[P(*a), P(*b)] for a, b in segs], **kw))

            def outline(poly, **kw):
                for g in getattr(poly, "geoms", [poly]):
                    if isinstance(g, Polygon):
                        xs, ys = zip(*[P(x, y) for x, y in g.exterior.coords])
                        ax.plot(xs, ys, **kw)

            # the floor below, faint, on the roof sheet: where the building is
            if fid == "RF":
                for t in per_floor["L2"]["arch"]:
                    lines(section(t, FLOORS[1][1] + CUT), colors="0.8", linewidths=0.4)
            for t in per_floor[fid]["arch"]:
                lines(section(t, elev + CUT), colors="0.45", linewidths=0.7)
            for t in per_floor[fid]["duct"]:
                outline(hull(t), color="#1f4e9c", linewidth=0.35)
            for t in per_floor[fid]["terminal"]:
                h = hull(t)
                outline(h.envelope, color="#1f4e9c", linewidth=0.35)
                b = h.envelope.bounds
                ax.plot(*zip(P(b[0], b[1]), P(b[2], b[3])), color="#1f4e9c", linewidth=0.25)
                ax.plot(*zip(P(b[0], b[3]), P(b[2], b[1])), color="#1f4e9c", linewidth=0.25)

            # room labels: name above number, centred (the plan convention the reader expects)
            for r in rooms:
                if r["floor"] != fid or r["poly"].area < 1.0:
                    continue
                c = r["poly"].representative_point()
                x, y = P(c.x, c.y)
                if r["name"]:
                    ax.text(x, y + 4.0, r["name"], ha="center", va="bottom", fontsize=5.5, color="0.25")
                ax.text(x, y, r["number"], ha="center", va="top", fontsize=5.5, color="0.25")

            # units: outline and tag in bold
            for u in eq:
                if u["floor"] != fid or u["tris"] is None:
                    continue
                outline(hull(u["tris"]), color="black", linewidth=0.8)
                x, y = P(*u["xy"])
                ax.text(x + 6, y - 10, u["tag"], ha="left", va="top", fontsize=6.5, fontweight="bold")

            # view caption and title block
            ax.text(DRAW[0] + 30, 70, f"1   {title}", fontsize=14, fontweight="bold", va="bottom")
            ax.text(DRAW[0] + 52, 52, f"SCALE: {scale_txt}", fontsize=8, va="top")
            ax.plot([2262, 2262], [24, PAGE_H - 24], color="black", linewidth=1.2)
            ax.add_patch(plt.Rectangle((24, 24), PAGE_W - 48, PAGE_H - 48, fill=False, linewidth=1.5))
            tb = [(1640, "MEDICAL-DENTAL CLINIC", 13, "bold"),
                  (1618, "TWO-STOREY CLINIC (REDACTED)", 9, "normal"),
                  (1560, "SAMPLE MODEL - NOT AN ISSUED DRAWING", 9, "bold"),
                  (1540, "Printed from the buildingSMART", 8, "normal"),
                  (1528, "International sample IFC models", 8, "normal"),
                  (1516, "Clinic_Architectural.ifc + Clinic_HVAC.ifc", 8, "normal"),
                  (1500, "BSI (2020) Medical-Dental Test Files,", 7, "normal"),
                  (1490, "buildingSMART International, CC BY 4.0", 7, "normal"),
                  (1480, "Changed: printed as drawings, tags added", 7, "normal"),
                  (300, "SHEET TITLE:", 8, "normal"),
                  (270, title, 15, "bold"),
                  (130, "SHEET NUMBER:", 8, "normal")]
            for y, s, size, weight in tb:
                ax.text(2280, y, s, fontsize=size, fontweight=weight, va="top")
            ax.text(2280, 115, sheet, fontsize=44, va="top")
            ax.text(2280, 50, f"SHEET {n} OF {len(FLOORS)}", fontsize=8, va="top")
            pdf.savefig(fig)
            plt.close(fig)
    print("wrote", OUT_PDF.relative_to(ROOT))

    # the answer key ----------------------------------------------------------------------------------------------
    KEY.mkdir(parents=True, exist_ok=True)
    sheet_of = {f: s for f, _, s, _ in FLOORS}
    with (KEY / "spaces.csv").open("w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["space_id", "kind", "rec_class", "number", "name", "floor", "parent", "sheet"])
        w.writerow(["cl-site", "site", "rec:Building", "", "Medical-Dental Clinic", "", "", ""])
        for f, _, s, t in FLOORS:
            w.writerow([f"cl-{f}", "floor", "rec:Level" if f != "RF" else "rec:Roof", f,
                        {"L1": "Level 1", "L2": "Level 2", "RF": "Roof"}[f], f, "cl-site", s])
        for r in sorted(rooms, key=lambda r: r["number"]):
            w.writerow([f"cl-room-{r['number']}", "room", "rec:Room", r["number"], r["name"], r["floor"],
                        f"cl-{r['floor']}", sheet_of[r["floor"]]])
    with (KEY / "equipment.csv").open("w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["equip_id", "tag", "bms_name", "kind", "brick_class", "parent_equip_id", "floor", "space_id",
                    "location_confidence", "controller", "trunk", "mstp_address", "device_instance", "point_count",
                    "source_sheet", "attrs", "note"])
        for u in sorted(eq, key=lambda u: (u["kind"], len(u["tag"]), u["tag"])):
            w.writerow([f"cl-{u['tag']}", u["tag"], "", u["kind"], u["class"], "", u["floor"],
                        f"cl-room-{u['room']}" if u["room"] else "", "high", "", "", "", "", 0, sheet_of[u["floor"]],
                        json.dumps({"family": u["family"], "systems": u["systems"], "airflow": u["flow"]}), ""])
    ahus = [u for u in eq if u["kind"] == "ahu"]
    with (KEY / "relations.csv").open("w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["src", "rel", "dst", "medium", "source"])
        for u in eq:
            if u["room"]:
                w.writerow([f"cl-{u['tag']}", "hasLocation", f"cl-room-{u['room']}", "", "model: IfcSpace container"])
        for u in eq:
            if u["kind"] != "vav":
                continue
            for a in ahus:
                if set(u["systems"]) & {s for s in a["systems"] if "Supply Air" in s}:
                    w.writerow([f"cl-{a['tag']}", "feeds", f"cl-{u['tag']}", "air", "model: System Name"])
        for c in (u for u in eq if u["kind"] == "chiller"):
            for a in ahus:
                if set(c["systems"]) & {s for s in a["systems"] if "Hydronic" in s}:
                    w.writerow([f"cl-{c['tag']}", "feeds", f"cl-{a['tag']}", "chilled water", "model: System Name"])
    (KEY / "points.csv").write_text("point_id,equip_id,short_name,bms_name,description,io,object_type,instance,units,"
                                    "brick_class,role\n")
    geo = [{"number": r["number"], "name": r["name"], "floor": r["floor"], "area_m2": round(r["poly"].area, 2),
            "outline_m": [[round(x, 3), round(y, 3)] for x, y in getattr(r["poly"], "exterior", r["poly"]).coords],
            "outline_pt": [[round(a, 1), round(PAGE_H - b, 1)] for a, b in
                           (P(x, y) for x, y in getattr(r["poly"], "exterior", r["poly"]).coords)]}
           for r in sorted(rooms, key=lambda r: r["number"])]
    (KEY / "rooms_geometry.json").write_text(json.dumps(
        {"note": "Room outlines from the model's IfcSpace solids, cut 0.5 m above the floor. outline_pt is in PDF "
                 "points from the page's top-left corner, the same frame as the plan readers' words.",
         "scale": scale_txt, "points_per_metre": round(k, 4), "rooms": geo}, indent=1))
    by = defaultdict(int)
    for u in eq:
        by[u["kind"]] += 1
    (KEY / "summary.json").write_text(json.dumps(
        {"site": "Medical-Dental Clinic (buildingSMART sample model)", "generated_by": "scripts/print_clinic_plans.py",
         "equipment": len(eq), "equipment_on_bas": 0, "points": 0, "spaces": len(rooms),
         "rooms_per_floor": {f: sum(1 for r in rooms if r["floor"] == f) for f, *_ in FLOORS},
         "by_kind": dict(sorted(by.items())), "locations_medium_confidence": 0,
         "licence": "CC BY 4.0, BSI (2020) Medical-Dental Test Files, buildingSMART International"}, indent=2) + "\n")
    print("wrote", KEY.relative_to(ROOT), f"({len(rooms)} rooms, {len(eq)} units)")


if __name__ == "__main__":
    main()
