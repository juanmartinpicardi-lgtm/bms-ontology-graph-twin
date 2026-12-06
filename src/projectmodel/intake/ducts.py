"""Ducts and unit symbols, read from a plan page's own lines.

Three things, each copied from the drawing, never estimated:

1. Unit symbol. A bold tag labels a unit, and the tag is printed beside the unit, not on it. The unit is the small
   closed shape drawn next to the tag. Its centre, not the tag's, says which room the unit is in.
2. Duct lines. The drawing style (CAD layer, else colour and weight) that is the ducts: the layer name says so
   (M-DUCT), else it is the style whose lines run into the most unit symbols. Walls, doors and the style the unit
   symbols themselves are drawn in are left out.
3. Duct networks. Duct lines that touch are one network. The units a network touches are connected by it. Which air
   handler feeds a network is read only when exactly one is drawn on it; otherwise a person is asked once per
   network (supply and return cross on a plan, so two air handlers on one sheet cannot be told apart by lines).

Coordinates are PDF points from the page's top-left corner. Nothing here calls a model.
"""
from __future__ import annotations

import math
import re
from functools import lru_cache

import numpy as np
import pdfplumber
from PIL import Image, ImageDraw

from . import floor_model

DUCT_LAYER = re.compile(r"(^|[-_ ])(DUCT|DUCTS|DUCTWORK|HVAC[-_ ]?SPLY|HVAC[-_ ]?RETN)([-_ ]|$)", re.I)
SOURCE_FAMILIES = {"ahu"}   # the families that feed terminal units with air (AHU, RTU, MAU, DOAS are all "ahu")
SHAPE_MIN_FT = 0.7          # a unit symbol is at least this wide and deep...
SHAPE_MAX_FT = 40.0         # ...and no larger than a big air handler
LABEL_FT = 4.5              # the tag is printed within this distance of its unit's symbol
TOUCH_PT = 2.0              # a duct line this close to a unit symbol runs into it
MIN_SHARE = 0.5             # the duct style runs into at least this share of the unit symbols
MIN_UNITS = 3
NET_MIN_PT = 60.0           # shorter runs of duct line are a diffuser or a stub, not a network


@lru_cache(maxsize=8)
def _shapes(path: str, page: int) -> tuple:
    out = []
    with pdfplumber.open(path) as pdf:
        pg = pdf.pages[page]
        for o in pg.curves + pg.rects:
            pts = o.get("pts") or []
            if not o.get("stroke") or len(pts) < 3:
                continue
            if o["object_type"] != "rect" and pts[0] != pts[-1]:
                continue
            poly = tuple((float(x), float(y)) for x, y in (pts[:-1] if pts[0] == pts[-1] else pts))
            if len(poly) < 3:
                continue
            xs, ys = [p[0] for p in poly], [p[1] for p in poly]
            out.append({"poly": poly, "bbox": (min(xs), min(ys), max(xs), max(ys)),
                        "style": (floor_model._color(o.get("stroking_color")), round(float(o.get("linewidth") or 0), 2))})
    return tuple(out)


def shapes(path, page: int, crop, pt_per_ft: float) -> list[dict]:
    """The closed outlines of unit size drawn inside `crop`."""
    lo, hi = SHAPE_MIN_FT * pt_per_ft, SHAPE_MAX_FT * pt_per_ft
    x0, y0, x1, y1 = crop
    out = []
    for s in _shapes(str(path), page):
        b = s["bbox"]
        w, h = b[2] - b[0], b[3] - b[1]
        if lo <= w <= hi and lo <= h <= hi and b[0] >= x0 and b[1] >= y0 and b[2] <= x1 and b[3] <= y1:
            out.append(s)
    return out


def centre(s: dict) -> tuple[float, float]:
    b = s["bbox"]
    return (b[0] + b[2]) / 2, (b[1] + b[3]) / 2


def _gap(a, b) -> float:
    """Distance between two boxes (0 when they overlap)."""
    return math.hypot(max(a[0] - b[2], b[0] - a[2], 0.0), max(a[1] - b[3], b[1] - a[3], 0.0))


def unit_style(found: list[dict], label_bboxes: list, pt_per_ft: float):
    """The drawing style the unit symbols are drawn in: the one that puts a closed shape beside at least half of
    the bold tags with the fewest shapes to do it. Ducts and diffusers are closed shapes too, and there are far
    more of them than tags; unit symbols come about one per tag."""
    reach = LABEL_FT * pt_per_ft
    by: dict[tuple, list[dict]] = {}
    for s in found:
        by.setdefault(s["style"], []).append(s)
    best = None
    for style, group in by.items():
        beside = sum(any(_gap(s["bbox"], lb) <= reach for s in group) for lb in label_bboxes)
        if beside >= max(1, 0.5 * len(label_bboxes)):
            score = beside / len(group)
            if best is None or score > best[0]:
                best = (score, style)
    return best[1] if best else None


def unit_shape(found: list[dict], label_bbox, pt_per_ft: float) -> dict | None:
    """The unit symbol a bold tag labels: the closed shape nearest the tag, within LABEL_FT, when no other shape
    is nearly as near. `found` holds the shapes of the unit symbols' style only (`unit_style`). A shape that holds the tag (a tag bubble, a room) is not one."""
    near = []
    for s in found:
        b = s["bbox"]
        if b[0] <= label_bbox[0] and b[1] <= label_bbox[1] and b[2] >= label_bbox[2] and b[3] >= label_bbox[3]:
            continue
        d = _gap(b, label_bbox)
        if d <= LABEL_FT * pt_per_ft:
            near.append((d, s))
    if not near:
        return None
    near.sort(key=lambda t: t[0])
    d1, s1 = near[0]
    rivals = [d for d, s in near[1:] if _gap(s["bbox"], s1["bbox"]) > 0]
    if rivals and rivals[0] < 1.3 * d1 + 1.0:
        return None  # two symbols about as near: the tag does not say which
    return s1


def _touches(segs: np.ndarray, bbox, tol: float) -> bool:
    """Whether any segment enters the box (grown by `tol`)."""
    if not len(segs):
        return False
    x0, y0, x1, y1 = bbox[0] - tol, bbox[1] - tol, bbox[2] + tol, bbox[3] + tol
    ax, ay, bx, by = segs[:, 0], segs[:, 1], segs[:, 2], segs[:, 3]
    near = (np.minimum(ax, bx) <= x1) & (np.maximum(ax, bx) >= x0) & (np.minimum(ay, by) <= y1) & (np.maximum(ay, by) >= y0)
    for a, b, c, d in segs[near].tolist():  # the few whose own box overlaps: clip each to the box (Liang-Barsky)
        t0, t1, ok = 0.0, 1.0, True
        for p, q in ((a - c, a - x0), (c - a, x1 - a), (b - d, b - y0), (d - b, y1 - b)):
            if p == 0:
                ok = ok and q >= 0
            elif p < 0:
                t0 = max(t0, q / p)
            else:
                t1 = min(t1, q / p)
        if ok and t0 <= t1:
            return True
    return False


def duct_group(lw: floor_model.Linework, unit_shapes: list[dict], skip_ids: set[str]) -> tuple[str | None, dict]:
    """The id of the drawing style that is the ducts, and how it is known."""
    for g in lw.groups:
        if g.layer and DUCT_LAYER.search(g.layer) and g.id not in skip_ids:
            return g.id, {"method": "parsed", "conf": 0.95, "why": f"the CAD layer is named {g.layer}"}
    if len(unit_shapes) < MIN_UNITS:
        return None, {}
    own = {s["style"] for s in unit_shapes}
    best = (0, None)
    for g in lw.groups:
        if g.id in skip_ids or (g.color, g.weight) in own or g.length < floor_model.MIN_GROUP_LEN:
            continue
        segs = lw.of({g.id})
        n = sum(_touches(segs, s["bbox"], TOUCH_PT) for s in unit_shapes)
        if n > best[0]:
            best = (n, g.id)
    n, gid = best
    if gid and n >= max(MIN_UNITS, MIN_SHARE * len(unit_shapes)):
        return gid, {"method": "rule", "conf": 0.8,
                     "why": f"its lines run into {n} of the {len(unit_shapes)} unit symbols on the sheet"}
    return None, {}


def networks(segs: np.ndarray, crop, units: list[dict], pt_per_ft: float) -> list[dict]:
    """Duct lines that touch are one network. `units`: {normal, bbox}. Returns the networks that touch a unit,
    largest first: {id, units: [normal], bbox, length}."""
    x0, y0, x1, y1 = crop
    w, h = int(math.ceil(x1 - x0)) + 2, int(math.ceil(y1 - y0)) + 2
    img = Image.new("L", (w, h), 0)
    d = ImageDraw.Draw(img)
    for a, b, c, e in segs.tolist():
        d.line([(a - x0, b - y0), (c - x0, e - y0)], fill=1, width=2)
    lab, cells, _ = floor_model.components(np.array(img) > 0)
    on: dict[int, list[str]] = {}
    for u in units:
        b = u["bbox"]
        i0, j0 = max(0, int(b[1] - y0 - TOUCH_PT)), max(0, int(b[0] - x0 - TOUCH_PT))
        i1, j1 = min(h, int(b[3] - y0 + TOUCH_PT) + 1), min(w, int(b[2] - x0 + TOUCH_PT) + 1)
        ids, counts = np.unique(lab[i0:i1, j0:j1], return_counts=True)
        best = max(((int(cells[i]), int(i)) for i in ids if i > 0 and cells[i] >= NET_MIN_PT), default=None)
        if best:
            on.setdefault(best[1], []).append(u["normal"])
    out = []
    for k, (i, names) in enumerate(sorted(on.items(), key=lambda t: -len(t[1])), 1):
        ys, xs = np.nonzero(lab == i)
        out.append({"id": f"D{k}", "units": sorted(names), "length_ft": round(float(cells[i]) / 2 / pt_per_ft),
                    "bbox": [round(float(xs.min() + x0), 1), round(float(ys.min() + y0), 1),
                             round(float(xs.max() + x0), 1), round(float(ys.max() + y0), 1)]})
    return out
