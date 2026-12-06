"""The floor as geometry: walls, doors and room outlines taken from the plan page's own line work.

The geometry is copied from the PDF, never estimated: a room's outline is the set of wall lines around its number.
What has to be judged is what each line *is*. Lines are put in groups by how they are drawn (CAD layer when the PDF
kept it, else colour, weight and dash), and each group gets a role (wall, door, other). Several readers can name the
roles; each says how it knows (docs/research-floor-plans.md §5):

    layers   the CAD layer name says it (A-WALL, A-DOOR): parsed
    closes   the groups that close the most numbered rooms are the walls, the groups that then seal them are the
             doors: rule
    memory   a drawing style named before (by a model or a person) is named the same way again: rule
    model    the `plan_lines` job looks at the groups drawn in colours and names them by id: llm (plan_lines.py)
    human    a person's answer in Review

Then, with the walls and doors as barriers, each room number is filled outward until the barriers stop it. The
filled area's outline is put back on the wall lines it ran into (`snap`), so its corners are the PDF's own
coordinates. A room that leaks through an opening without a door is closed across the narrowest gap and says so.

Coordinates are PDF points from the page's top-left corner. `pt_per_ft` (from the printed scale) turns them into
feet. Nothing here calls a model.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import numpy as np
import pdfplumber
from PIL import Image, ImageDraw

RES = 1.0            # raster cells per PDF point: a cell is 2/3 inch at 1/4" = 1'-0"
LINE_PX = 2          # barrier lines are drawn this wide, which seals joints that miss by a hair
MIN_GROUP_LEN = 400  # points of line: smaller groups cannot be a building's walls
MAX_CANDIDATES = 14
DOOR_FT = 3.5        # an opening up to this wide may be bridged to finish a room (and the room says so)
OPENING_MIN_FT = 1.5  # a break in a wall line between these widths is a door opening, closed on the wall's line
OPENING_MAX_FT = 4.2
WIDE_OPENING_FT = 8.0  # a double door or a cased opening: closed only where that gives a numbered room of its own
MIN_ROOM_SQFT = 12.0
MIN_SPACE_SQFT = 20.0   # a closed area with no number in it is a room only from this size...
MIN_SPACE_WIDTH_FT = 2.5  # ...and this wide: the gap between a wall's two lines is not a room
LEADER_FT = 14.0        # a room number drawn outside its room (on a leader) is at most this far from it
LAYER_ROLE = [  # CAD layer names (US National CAD Standard and common variants) -> role
    (re.compile(r"(^|[-_ ])(WALL|WALLS|PRTN|PARTITION)([-_ ]|$)", re.I), "wall"),
    (re.compile(r"(^|[-_ ])(DOOR|DOORS)([-_ ]|$)", re.I), "door"),
    (re.compile(r"(^|[-_ ])(GLAZ|WINDOW|WNDW|CURT)([-_ ]|$)", re.I), "glazing"),
    (re.compile(r"(^|[-_ ])(GRID)([-_ ]|$)", re.I), "grid"),
    (re.compile(r"(^|[-_ ])(COLS|COLUMN)([-_ ]|$)", re.I), "column"),
    (re.compile(r"(^|[-_ ])(FURN|CASE|EQPM|FIXT)([-_ ]|$)", re.I), "furniture"),
]
BARRIER = {"wall", "glazing", "column"}  # roles a room cannot extend through; doors are handled apart
ROLES = ("wall", "door", "glazing", "grid", "column", "furniture", "other")
MODEL_CAP = 0.85     # a model's reading of a drawing style never confirms itself (plan_ai.AI_CAP)
SCALE_IMPERIAL = re.compile(r"(\d+)\s*/\s*(\d+)\s*\"\s*=\s*1\s*'\s*-?\s*0?\s*\"?")
SCALE_WHOLE = re.compile(r"(?<![/\d])(\d+)\s*\"\s*=\s*1\s*'\s*-?\s*0?\s*\"?")
SCALE_METRIC = re.compile(r"\b1\s*:\s*(\d{2,4})\b")


# ---------------------------------------------------------------- line work

@dataclass
class Group:
    id: str                 # G1, G2... by total length, longest first
    layer: str
    color: tuple
    weight: float
    dashed: bool
    n: int = 0
    length: float = 0.0
    curves: int = 0
    role: str = "unknown"   # wall | door | glazing | grid | column | furniture | other | unknown
    method: str = ""        # parsed | rule | llm | human
    conf: float = 0.0
    why: str = ""

    @property
    def style(self) -> str:
        """The drawing style as text, the key the knowledge model remembers a role under."""
        c = "/".join(f"{v:.2f}" for v in self.color) if self.color else "none"
        return f"{self.layer or '-'}|{c}|{self.weight:.2f}|{'dash' if self.dashed else 'solid'}"

    def as_dict(self) -> dict:
        return {"id": self.id, "layer": self.layer, "color": list(self.color), "weight": self.weight,
                "dashed": self.dashed, "n": self.n, "length": round(self.length, 1), "curves": self.curves,
                "role": self.role, "method": self.method, "conf": round(self.conf, 3), "why": self.why,
                "style": self.style}


@dataclass
class Linework:
    segs: np.ndarray        # (n, 4) float32: x0, y0, x1, y1 in PDF points
    gid: np.ndarray         # (n,) int: index into groups
    groups: list[Group]
    crop: tuple[float, float, float, float]
    layered: bool = False

    def of(self, ids) -> np.ndarray:
        idx = [i for i, g in enumerate(self.groups) if g.id in ids]
        return self.segs[np.isin(self.gid, idx)]


def _color(c) -> tuple:
    if c is None:
        return ()
    if isinstance(c, (int, float)):
        return (round(float(c), 2),)
    try:
        return tuple(round(float(v), 2) for v in c)
    except (TypeError, ValueError):
        return ()


def _layer_names(page) -> dict[str, str]:
    """The page's marked-content property names (/MC0...) that are optional content groups -> the layer's name."""
    from pdfminer.pdftypes import resolve1

    out = {}
    try:
        props = resolve1((page.page_obj.resources or {}).get("Properties")) or {}
        for key, ref in props.items():
            d = resolve1(ref)
            if isinstance(d, dict) and d.get("Name") is not None:
                n = d["Name"]
                n = n.decode("utf-8", "replace") if isinstance(n, bytes) else str(n)
                out[key] = n.rpartition("|")[2].strip()  # "Sheet - FA111 ...|A-WALL" -> "A-WALL"
    except Exception:  # noqa: BLE001 - a page with odd resources simply has no layers
        return {}
    return out


class _LayerTags:
    """While open, pdfplumber's objects carry the name of the layer they were drawn on in their `tag`."""

    def __init__(self, names: dict[str, str]):
        self.names = names

    def __enter__(self):
        from pdfplumber import page as pp

        cls = pp.PDFPageAggregatorWithMarkedContent
        self.cls, self.begin, self.end = cls, cls.begin_tag, cls.end_tag
        names, stack = self.names, []

        def begin_tag(dev, tag, props=None):
            key = getattr(props, "name", None)
            stack.append(names.get(key) if getattr(tag, "name", "") == "OC" else None)
            layer = next((s for s in reversed(stack) if s), None)
            dev.cur_tag, dev.cur_mcid = (f"OC|{layer}" if layer else None), None

        def end_tag(dev):
            if stack:
                stack.pop()
            layer = next((s for s in reversed(stack) if s), None)
            dev.cur_tag, dev.cur_mcid = (f"OC|{layer}" if layer else None), None

        cls.begin_tag, cls.end_tag = begin_tag, end_tag
        return self

    def __exit__(self, *exc):
        self.cls.begin_tag, self.cls.end_tag = self.begin, self.end


def read_linework(path: Path, page: int, crop: list[float] | tuple | None = None) -> Linework:
    """Every stroked segment inside `crop` (the whole page when None), grouped by layer, colour, weight and dash."""
    return _linework(str(path), page, tuple(round(float(v), 1) for v in crop) if crop else None)


@lru_cache(maxsize=8)
def _linework(path: str, page: int, crop: tuple | None) -> Linework:
    with pdfplumber.open(path) as pdf:
        pg = pdf.pages[page]
        box = crop or (0.0, 0.0, float(pg.width), float(pg.height))
        names = _layer_names(pg)
        if names:
            with _LayerTags(names):
                objs = pg.lines + pg.curves + pg.rects
        else:
            objs = pg.lines + pg.curves + pg.rects
    x0, y0, x1, y1 = box
    keys: dict[tuple, int] = {}
    groups: list[Group] = []
    segs, gid = [], []
    for o in objs:
        pts = o.get("pts") or []
        if len(pts) < 2 or (o["object_type"] == "rect" and not o.get("stroke")):
            continue
        if not o.get("stroke") and not o.get("fill"):
            continue
        tag = o.get("tag") or ""
        layer = tag[3:] if isinstance(tag, str) and tag.startswith("OC|") else ""
        dash = o.get("dash")
        dashed = bool(dash and dash[0]) if isinstance(dash, (list, tuple)) else False
        key = (layer, _color(o.get("stroking_color") if o.get("stroke") else o.get("non_stroking_color")),
               round(float(o.get("linewidth") or 0), 2), dashed)
        gi = keys.get(key)
        if gi is None:
            gi = keys[key] = len(groups)
            groups.append(Group("", key[0], key[1], key[2], key[3]))
        g = groups[gi]
        chain = list(pts)
        if o["object_type"] == "rect" or (o.get("fill") and not o.get("stroke") and len(pts) > 2):
            chain.append(pts[0])
        curve = o["object_type"] == "curve" and len(pts) > 2
        used = False
        for a, b in zip(chain, chain[1:]):
            if a == b or min(a[0], b[0]) > x1 or max(a[0], b[0]) < x0 or min(a[1], b[1]) > y1 or max(a[1], b[1]) < y0:
                continue
            segs.append((a[0], a[1], b[0], b[1]))
            gid.append(gi)
            g.n += 1
            g.length += math.hypot(b[0] - a[0], b[1] - a[1])
            used = True
        if used and curve:
            g.curves += 1
    order = sorted(range(len(groups)), key=lambda i: -groups[i].length)
    remap = {old: new for new, old in enumerate(order)}
    groups = [groups[i] for i in order]
    for i, g in enumerate(groups):
        g.id = f"G{i + 1}"
    arr = np.array(segs, dtype=np.float32).reshape(-1, 4)
    gids = np.array([remap[i] for i in gid], dtype=np.int32)
    return Linework(arr, gids, groups, box, layered=any(g.layer for g in groups))


# ---------------------------------------------------------------- scale

def scale_of(text: str) -> dict | None:
    """Points per foot from the scale printed on the sheet. The most frequent scale wins (an enlarged plan or a
    detail on the same sheet has its own); `others` lists the rest so a reviewer can see the choice."""
    found: dict[float, list[str]] = {}
    for m in SCALE_IMPERIAL.finditer(text):
        num, den = int(m.group(1)), int(m.group(2))
        if den:
            found.setdefault(round(72.0 * num / den, 4), []).append(m.group(0).strip())
    for m in SCALE_WHOLE.finditer(text):
        found.setdefault(round(72.0 * int(m.group(1)), 4), []).append(m.group(0).strip())
    if not found:
        for m in SCALE_METRIC.finditer(text):
            ratio = int(m.group(1))
            found.setdefault(round(72.0 / 25.4 * 304.8 / ratio, 4), []).append(m.group(0).strip())
    if not found:
        return None
    best = max(found, key=lambda k: (len(found[k]), -k))
    return {"pt_per_ft": best, "text": found[best][0], "method": "parsed",
            "conf": 0.95 if len(found) == 1 else 0.75, "others": sorted({v[0] for k, v in found.items() if k != best})}


# ---------------------------------------------------------------- raster tools

class Grid:
    """The plan area as cells, RES cells per point."""

    def __init__(self, crop):
        self.x0, self.y0 = crop[0], crop[1]
        self.w = max(8, int(math.ceil((crop[2] - crop[0]) * RES)) + 2)
        self.h = max(8, int(math.ceil((crop[3] - crop[1]) * RES)) + 2)

    def px(self, x: float, y: float) -> tuple[int, int]:
        return (min(self.w - 1, max(0, int(round((x - self.x0) * RES)))),
                min(self.h - 1, max(0, int(round((y - self.y0) * RES)))))

    def draw(self, segs: np.ndarray, width: int = LINE_PX) -> np.ndarray:
        im = Image.new("1", (self.w, self.h), 0)
        dr = ImageDraw.Draw(im)
        for x0, y0, x1, y1 in segs:
            dr.line([((x0 - self.x0) * RES, (y0 - self.y0) * RES), ((x1 - self.x0) * RES, (y1 - self.y0) * RES)],
                    fill=1, width=width)
        return np.array(im, dtype=bool)


def dilate(mask: np.ndarray, r: int) -> np.ndarray:
    """Grow a mask by r cells in every direction (a square brush)."""
    if r <= 0:
        return mask
    out = mask.copy()
    for axis in (0, 1):
        acc = out.copy()
        for s in range(1, r + 1):
            a = np.zeros_like(out)
            b = np.zeros_like(out)
            if axis == 0:
                a[s:, :], b[:-s, :] = out[:-s, :], out[s:, :]
            else:
                a[:, s:], b[:, :-s] = out[:, :-s], out[:, s:]
            acc |= a | b
        out = acc
    return out


def components(free: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Label the connected free areas (4-connected). Returns (labels, cells per label, touches the edge per label);
    label 0 is 'not free'."""
    h, w = free.shape
    lab = np.zeros((h, w), dtype=np.int32)
    parent = [0]

    def find(a: int) -> int:
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    prev: list[tuple[int, int, int]] = []
    rows: list[list[tuple[int, int, int]]] = []
    pad = np.zeros(w + 2, dtype=np.int8)
    for y in range(h):
        pad[1:-1] = free[y]
        d = np.diff(pad)
        starts, ends = np.flatnonzero(d == 1), np.flatnonzero(d == -1)
        cur = []
        j = 0
        for s, e in zip(starts.tolist(), ends.tolist()):
            while j < len(prev) and prev[j][1] <= s:
                j += 1
            k, label = j, 0
            while k < len(prev) and prev[k][0] < e:
                r = find(prev[k][2])
                if not label:
                    label = r
                elif r != label:
                    parent[max(r, label)] = min(r, label)
                    label = min(r, label)
                k += 1
            if not label:
                label = len(parent)
                parent.append(label)
            cur.append((s, e, label))
        rows.append(cur)
        prev = cur
    roots = np.array([find(i) for i in range(len(parent))], dtype=np.int32)
    ids = np.unique(roots)
    dense = np.zeros(len(parent), dtype=np.int32)
    dense[ids] = np.arange(len(ids), dtype=np.int32)
    size = np.zeros(len(ids), dtype=np.int64)
    edge = np.zeros(len(ids), dtype=bool)
    for y, cur in enumerate(rows):
        for s, e, label in cur:
            k = dense[roots[label]]
            lab[y, s:e] = k
            size[k] += e - s
            if y == 0 or y == h - 1 or s == 0 or e == w:
                edge[k] = True
    return lab, size, edge


def regrow(seed: np.ndarray, free: np.ndarray, steps: int) -> np.ndarray:
    """Grow `seed` back by `steps` cells but only through free cells, so it stops at the real lines."""
    out = seed & free
    for _ in range(steps):
        g = out.copy()
        g[1:, :] |= out[:-1, :]
        g[:-1, :] |= out[1:, :]
        g[:, 1:] |= out[:, :-1]
        g[:, :-1] |= out[:, 1:]
        g &= free
        if (g == out).all():
            break
        out = g
    return out


# ---------------------------------------------------------------- outline

def outline(mask: np.ndarray) -> list[tuple[float, float]]:
    """The outer boundary of a filled area as a closed loop of cell corners (holes are left out)."""
    m = np.pad(mask, 1)
    nxt: dict[tuple[int, int], list[tuple[int, int]]] = {}

    def add(ax, ay, bx, by):
        nxt.setdefault((ax, ay), []).append((bx, by))

    ys, xs = np.nonzero(m & ~np.roll(m, 1, axis=0))      # top edges: walk right
    for y, x in zip(ys.tolist(), xs.tolist()):
        add(x, y, x + 1, y)
    ys, xs = np.nonzero(m & ~np.roll(m, -1, axis=0))     # bottom edges: walk left
    for y, x in zip(ys.tolist(), xs.tolist()):
        add(x + 1, y + 1, x, y + 1)
    ys, xs = np.nonzero(m & ~np.roll(m, 1, axis=1))      # left edges: walk up
    for y, x in zip(ys.tolist(), xs.tolist()):
        add(x, y + 1, x, y)
    ys, xs = np.nonzero(m & ~np.roll(m, -1, axis=1))     # right edges: walk down
    for y, x in zip(ys.tolist(), xs.tolist()):
        add(x + 1, y, x + 1, y + 1)
    best: list[tuple[int, int]] = []
    best_area = 0.0
    while nxt:
        start = next(iter(nxt))
        loop = [start]
        cur, came = start, None
        while True:
            outs = nxt.get(cur)
            if not outs:
                break
            if len(outs) > 1 and came is not None:  # two areas touching at a corner: keep turning the same way
                dx, dy = cur[0] - came[0], cur[1] - came[1]
                outs.sort(key=lambda p: -((p[0] - cur[0]) * -dy + (p[1] - cur[1]) * dx))
            n = outs.pop(0)
            if not outs:
                del nxt[cur]
            came, cur = cur, n
            if cur == start:
                break
            loop.append(cur)
        a = abs(_area(loop))
        if a > best_area:
            best, best_area = loop, a
    return [(x - 1.0, y - 1.0) for x, y in best]


def _area(poly) -> float:
    s = 0.0
    for (x0, y0), (x1, y1) in zip(poly, list(poly[1:]) + [poly[0]]):
        s += x0 * y1 - x1 * y0
    return s / 2.0


def simplify(poly: list[tuple[float, float]], tol: float) -> list[tuple[float, float]]:
    """Douglas-Peucker on a closed loop."""
    if len(poly) < 5:
        return poly
    pts = np.array(poly, dtype=float)
    far = int(np.argmax(((pts - pts[0]) ** 2).sum(1)))

    def dp(a: int, b: int, keep: set):
        stack = [(a, b)]
        while stack:
            i, j = stack.pop()
            if j <= i + 1:
                continue
            p, q = pts[i], pts[j]
            seg = q - p
            n = math.hypot(*seg) or 1.0
            d = np.abs((pts[i + 1:j, 0] - p[0]) * seg[1] - (pts[i + 1:j, 1] - p[1]) * seg[0]) / n
            k = int(np.argmax(d))
            if d[k] > tol:
                keep.add(i + 1 + k)
                stack += [(i, i + 1 + k), (i + 1 + k, j)]

    keep = {0, far}
    dp(0, far, keep)
    ext = np.vstack([pts, pts[:1]])
    pts_all, pts = pts, ext
    dp(far, len(ext) - 1, keep)
    pts = pts_all
    return [tuple(pts[i]) for i in sorted(k for k in keep if k < len(pts))]


def snap(poly: list[tuple[float, float]], segs: np.ndarray, tol: float = 3.0) -> tuple[list[tuple[float, float]], float]:
    """Put each edge of an outline back on the drawn line it ran along, and its corners where those lines meet.
    Returns the outline and the share of its length that lies on a drawn line (1.0: every edge is the PDF's own)."""
    n = len(poly)
    if n < 3 or not len(segs):
        return poly, 0.0
    sx0, sy0, sx1, sy1 = segs[:, 0], segs[:, 1], segs[:, 2], segs[:, 3]
    sdx, sdy = sx1 - sx0, sy1 - sy0
    slen = np.hypot(sdx, sdy)
    ok = slen > 0.5
    lines: list[tuple[float, float, float, float] | None] = []
    on = total = 0.0
    for i in range(n):
        (ax, ay), (bx, by) = poly[i], poly[(i + 1) % n]
        ex, ey = bx - ax, by - ay
        el = math.hypot(ex, ey)
        total += el
        if el < 2.5:
            lines.append(None)
            continue
        ux, uy = ex / el, ey / el
        cross = np.abs(sdx * uy - sdy * ux) / np.where(ok, slen, 1.0)          # sin of the angle between them
        mx, my = (ax + bx) / 2, (ay + by) / 2
        dist = np.abs((mx - sx0) * sdy - (my - sy0) * sdx) / np.where(ok, slen, 1.0)
        t0 = (sx0 - ax) * ux + (sy0 - ay) * uy
        t1 = (sx1 - ax) * ux + (sy1 - ay) * uy
        over = np.minimum(np.maximum(t0, t1), el) - np.maximum(np.minimum(t0, t1), 0.0)
        cand = ok & (cross < 0.035) & (dist <= tol) & (over > min(2.0, el * 0.3))
        if not cand.any():
            lines.append(None)
            continue
        idx = np.flatnonzero(cand)
        k = idx[np.argmax(over[idx] - dist[idx] * 0.5)]
        covered = float(np.clip(over[idx], 0, None).sum())
        on += min(el, covered)
        lines.append((float(sx0[k]), float(sy0[k]), float(sdx[k] / slen[k]), float(sdy[k] / slen[k])))
    out = []
    for i in range(n):
        p = poly[i]
        a, b = lines[i - 1], lines[i]
        if a and b:
            den = a[2] * b[3] - a[3] * b[2]
            if abs(den) > 0.05:
                t = ((b[0] - a[0]) * b[3] - (b[1] - a[1]) * b[2]) / den
                q = (a[0] + a[2] * t, a[1] + a[3] * t)
                if math.hypot(q[0] - p[0], q[1] - p[1]) <= tol * 2.5:
                    p = q
        elif a or b:
            ln = a or b
            t = (p[0] - ln[0]) * ln[2] + (p[1] - ln[1]) * ln[3]
            q = (ln[0] + ln[2] * t, ln[1] + ln[3] * t)
            if math.hypot(q[0] - p[0], q[1] - p[1]) <= tol:
                p = q
        out.append((round(p[0], 2), round(p[1], 2)))
    dedup = [p for i, p in enumerate(out) if p != out[i - 1]]
    return (dedup if len(dedup) >= 3 else out), (on / total if total else 0.0)


def inside(poly, x: float, y: float) -> bool:
    """Is the point inside the outline? (even-odd rule)"""
    hit = False
    n = len(poly)
    for i in range(n):
        (x0, y0), (x1, y1) = poly[i], poly[(i + 1) % n]
        if (y0 > y) != (y1 > y) and x < (x1 - x0) * (y - y0) / (y1 - y0) + x0:
            hit = not hit
    return hit


# ---------------------------------------------------------------- openings

def openings(wall_segs: np.ndarray, pt_per_ft: float, lo_ft: float = OPENING_MIN_FT,
             hi_ft: float = OPENING_MAX_FT) -> np.ndarray:
    """Door-wide breaks in a wall, found on the wall's own lines: two pieces of wall on the same straight line with
    an empty stretch between them that is as wide as a door. Returns (n, 5): the closing segment x0, y0, x1, y1 on
    that line, and its width in feet. A wider break (a corridor crossing, a double door) is left for `find_rooms`
    to bridge and flag."""
    if not len(wall_segs):
        return np.zeros((0, 5), dtype=np.float32)
    x0, y0, x1, y1 = (wall_segs[:, i].astype(float) for i in range(4))
    dx, dy = x1 - x0, y1 - y0
    ln = np.hypot(dx, dy)
    keep = ln >= 0.4 * pt_per_ft  # shorter pieces are hatch, hardware and arrowheads
    x0, y0, dx, dy, ln = x0[keep], y0[keep], dx[keep], dy[keep], ln[keep]
    flip = (dx < 0) | ((np.abs(dx) < 1e-6) & (dy < 0))
    ux, uy = np.where(flip, -dx, dx) / ln, np.where(flip, -dy, dy) / ln
    ang = np.round(np.degrees(np.arctan2(uy, ux)) / 0.5).astype(int) % 360
    rho = np.round((x0 * -uy + y0 * ux) / 0.8).astype(int)        # distance of the line from the origin
    t0 = x0 * ux + y0 * uy
    t1 = t0 + np.where(flip, -ln, ln)
    lo, hi = np.minimum(t0, t1), np.maximum(t0, t1)
    order = np.lexsort((lo, rho, ang))
    out = []
    i, n = 0, len(order)
    while i < n:
        j = i
        k0 = order[i]
        while j < n and ang[order[j]] == ang[k0] and rho[order[j]] == rho[k0]:
            j += 1
        if j - i >= 2:
            idx = order[i:j]
            end = hi[idx[0]]
            for k in idx[1:]:
                gap = lo[k] - end
                if lo_ft * pt_per_ft <= gap <= hi_ft * pt_per_ft:
                    cx, cy = ux[k0], uy[k0]
                    nx, ny = -cy, cx
                    r = (x0[k0] * nx + y0[k0] * ny)
                    out.append((cx * end + nx * r, cy * end + ny * r, cx * lo[k] + nx * r, cy * lo[k] + ny * r,
                                gap / pt_per_ft))
                end = max(end, hi[k])
        i = j
    return np.array(out, dtype=np.float32).reshape(-1, 5)


# ---------------------------------------------------------------- roles

def roles_from_layers(lw: Linework) -> int:
    """Name the groups whose CAD layer says what they are. Returns how many were named."""
    n = 0
    for g in lw.groups:
        if not g.layer or g.method == "human":
            continue
        for rx, role in LAYER_ROLE:
            if rx.search(g.layer):
                g.role, g.method, g.conf, g.why = role, "parsed", 0.99, f"CAD layer {g.layer}"
                n += 1
                break
    return n


def roles_from_memory(lw: Linework, known: dict[str, str]) -> int:
    """Name the groups whose drawing style was named before (`known`: style -> role)."""
    n = 0
    for g in lw.groups:
        role = known.get(g.style)
        if role and g.method not in ("human", "parsed"):
            g.role, g.method, g.conf, g.why = role, "rule", 0.9, "this drawing style was named before"
            n += 1
    return n


def _closed(barrier: np.ndarray, seeds: list[tuple[int, int]], r: int, min_cells: float, max_cells: float):
    """Which seeds sit in an area closed by `barrier` grown by r cells. Returns ({seed index: label}, labels, sizes)."""
    blocked = dilate(barrier, r)
    lab, size, edge = components(~blocked)
    out = {}
    for i, (x, y) in enumerate(seeds):
        k = int(lab[y, x])
        if k and not edge[k] and min_cells <= size[k] + 0 <= max_cells:
            out[i] = k
    return out, lab, size, edge


def _score(closed: dict[int, int]) -> float:
    """Rooms closed, counting two numbers in one area as one and a half: walls should separate rooms."""
    areas = set(closed.values())
    return len(areas) + 0.5 * (len(closed) - len(areas))


def roles_from_closure(lw: Linework, seeds_pt: list[tuple[float, float]], pt_per_ft: float, log=None) -> dict:
    """The 'closes' reader: the walls are the groups of lines that close the numbered rooms. Add, one at a time, the
    group that closes the most rooms (with its door openings closed on its own lines); stop when nothing helps.
    Groups already named by a layer, memory or a person are kept and used as given."""
    grid = Grid(lw.crop)
    seeds = [grid.px(x, y) for x, y in seeds_pt]
    if not seeds:
        return {"walls": [], "score": 0.0}
    cell_ft = 1.0 / (pt_per_ft * RES)
    min_cells = MIN_ROOM_SQFT / cell_ft ** 2
    max_cells = 0.6 * grid.w * grid.h
    fixed = {g.id for g in lw.groups if g.method in ("human", "parsed", "rule", "llm") and g.role != "unknown"}
    walls = [g.id for g in lw.groups if g.id in fixed and g.role in BARRIER | {"door"}]
    cands = [g for g in lw.groups if g.id not in fixed and g.length >= MIN_GROUP_LEN][:MAX_CANDIDATES]

    def score(ids) -> float:
        segs = lw.of(set(ids))
        gaps = openings(segs, pt_per_ft)
        barrier = grid.draw(np.vstack([segs, gaps[:, :4]]) if len(gaps) else segs)
        return _score(_closed(barrier, seeds, 1, min_cells, max_cells)[0])

    best = score(walls) if walls else 0.0
    start = best
    pool = list(cands)
    while pool:
        s, _, g = max((score(walls + [g.id]), -i, g) for i, g in enumerate(pool))
        # one more room is not evidence: a busy group (ducts, furniture) closes a room somewhere by accident
        if s < best + max(2.0, 0.05 * len(seeds)) and (walls or s < 2.0):
            break
        best = s
        walls.append(g.id)
        pool.remove(g)
        g.role, g.method, g.conf = "wall", "rule", round(min(0.9, 0.5 + 0.4 * s / max(1, len(seeds))), 3)
        g.why = f"with these lines {s:g} of {len(seeds)} numbered rooms close"
        if log:
            log(f"  {g.id} ({g.style}) read as walls: {g.why}")
    for g in pool:
        if g.role == "unknown":
            g.role, g.method, g.conf, g.why = "other", "rule", 0.6, "these lines close no room"
    return {"walls": walls, "score": best, "before": start, "rooms": len(seeds)}


# ---------------------------------------------------------------- rooms

@dataclass
class Room:
    number: str
    seed: tuple[float, float]
    polygon: list[tuple[float, float]] = field(default_factory=list)
    area_sqft: float | None = None
    status: str = "open"      # closed | bridged | shared | leader | open
    space: str = ""           # leader: the unnumbered area (U1...) this number was given
    on_lines: float = 0.0     # share of the outline that lies on drawn lines
    bridge_ft: float = 0.0    # the widest opening that had to be closed
    shares_with: list[str] = field(default_factory=list)
    conf: float = 0.0
    why: str = ""

    def as_dict(self) -> dict:
        return {"number": self.number, "seed": [round(v, 1) for v in self.seed],
                "polygon": [[round(x, 2), round(y, 2)] for x, y in self.polygon], "area_sqft": self.area_sqft,
                "status": self.status, "on_lines": round(self.on_lines, 3), "bridge_ft": round(self.bridge_ft, 2),
                "shares_with": self.shares_with, "conf": round(self.conf, 3), "why": self.why,
                "space": self.space}


def find_rooms(lw: Linework, labels: list[tuple[str, float, float]], pt_per_ft: float,
               closures: list[tuple[float, float, float, float]] | None = None,
               spaces: list[dict] | None = None) -> list[Room]:
    """Fill each room number out to the walls. Three passes, each only for the rooms the one before left unsettled:
    1. door openings closed on the wall lines (`openings`): closed;
    2. wider openings (a double door, a cased opening) closed the same way, kept only where that gives a room of its
       own: bridged, with the width;
    3. any opening up to a door's width bridged, wherever it is: bridged.
    `closures` are extra segments that close an opening (a person's or a model's answer). Two numbers left in one
    area are `shared`; a number whose walls never close is `open`. `spaces`, when given, is filled with the closed
    areas that hold no number ({id, polygon, area_sqft, on_lines, centre}): a small room whose number is drawn
    outside it on a leader, a shaft, a room the plan does not number."""
    grid = Grid(lw.crop)
    cell_ft = 1.0 / (pt_per_ft * RES)
    wall_segs = lw.of({g.id for g in lw.groups if g.role in BARRIER})
    door_segs = lw.of({g.id for g in lw.groups if g.role == "door"})
    extra = np.array(closures or [], dtype=np.float32).reshape(-1, 4)
    min_cells = MIN_ROOM_SQFT / cell_ft ** 2
    max_cells = 0.6 * grid.w * grid.h
    rooms = [Room(n, (x, y)) for n, x, y in labels]
    seeds = [grid.px(x, y) for _, x, y in labels]
    r_max = max(3, int(round(DOOR_FT / 2 / cell_ft)))

    last: dict = {}

    def run(gaps: np.ndarray, r: int):
        snap_segs = np.vstack([wall_segs, gaps[:, :4], extra])
        barrier = grid.draw(np.vstack([snap_segs, door_segs]))
        closed, lab, size, edge = _closed(barrier, seeds, r, min_cells * (0.25 if r > 3 else 1.0), max_cells)
        last["size"], last["edge"] = size, edge
        by_area: dict[int, list[int]] = {}
        for i, k in closed.items():
            by_area.setdefault(k, []).append(i)
        return snap_segs, ~barrier, lab, by_area

    def shape(k, lab, free0, snap_segs, r):
        ys, xs = np.nonzero(lab == k)
        pad = r + 3
        y0, y1 = max(0, ys.min() - pad), min(grid.h, ys.max() + pad + 1)
        x0, x1 = max(0, xs.min() - pad), min(grid.w, xs.max() + pad + 1)
        region = regrow((lab[y0:y1, x0:x1] == k), free0[y0:y1, x0:x1], r + LINE_PX)
        if region.sum() < min_cells:
            return None
        loop = [(x + x0, y + y0) for x, y in outline(region)]
        poly = [(x / RES + grid.x0, y / RES + grid.y0) for x, y in simplify(loop, 1.2)]
        return snap(poly, snap_segs, tol=3.0)

    def widest(poly, gaps) -> float:
        """The widest closed opening on this outline, in feet."""
        w = 0.0
        for x0, y0, x1, y1, ft in gaps:
            mx, my = (x0 + x1) / 2, (y0 + y1) / 2
            if any(_near_edge(mx, my, poly[i], poly[(i + 1) % len(poly)], 3.0) for i in range(len(poly))):
                w = max(w, float(ft))
        return w

    def settle(i, poly, on, status, bridge_ft, others, why):
        rm = rooms[i]
        rm.polygon, rm.on_lines, rm.bridge_ft = poly, on, round(bridge_ft, 2)
        rm.area_sqft = round(abs(_area(poly)) / pt_per_ft ** 2, 1)
        rm.shares_with, rm.status, rm.why = others, status, why
        rm.conf = {"closed": round(0.7 + 0.29 * min(1.0, on / 0.9), 3), "bridged": round(0.45 + 0.3 * on, 3),
                   "shared": 0.5, "leader": 0.55}[status]

    # 1. door openings on the wall lines
    gaps = openings(wall_segs, pt_per_ft)
    snap_segs, free0, lab, by_area = run(gaps, 1)
    shared: list[int] = []
    for k, members in by_area.items():
        got = shape(k, lab, free0, snap_segs, 1)
        if not got:
            continue
        poly, on = got
        for i in members:
            others = [rooms[j].number for j in members if j != i]
            if others:
                settle(i, poly, on, "shared", 0.0, others, f"no wall separates it from {', '.join(others)}")
                shared.append(i)
            else:
                settle(i, poly, on, "closed", 0.0, [], f"its walls close it; {on:.0%} of the outline is on drawn lines")
    if spaces is not None:
        size, edge = last["size"], last["edge"]
        lo = MIN_SPACE_SQFT / cell_ft ** 2
        for k in np.nonzero((size >= lo) & (size <= max_cells) & ~edge)[0]:
            if k == 0 or int(k) in by_area:
                continue
            ys, xs = np.nonzero(lab == k)
            if size[k] / max(np.ptp(xs) + 1, np.ptp(ys) + 1) * cell_ft < MIN_SPACE_WIDTH_FT:
                continue
            got = shape(int(k), lab, free0, snap_segs, 1)
            if not got or len(got[0]) < 3:
                continue
            poly, on = got
            spaces.append({"id": f"U{len(spaces) + 1}", "polygon": [[round(x, 2), round(y, 2)] for x, y in poly],
                           "area_sqft": round(abs(_area(poly)) / pt_per_ft ** 2, 1), "on_lines": round(on, 3),
                           "centre": [round(float(xs.mean()) / RES + grid.x0, 1),
                                      round(float(ys.mean()) / RES + grid.y0, 1)]})
    # 2. wider openings, kept where they give a room of its own
    unsettled = set(shared) | {i for i, r in enumerate(rooms) if r.status == "open"}
    if unsettled:
        wide = openings(wall_segs, pt_per_ft, hi_ft=WIDE_OPENING_FT)
        snap_segs, free0, lab, by_area = run(wide, 1)
        for k, members in by_area.items():
            if len(members) != 1 or members[0] not in unsettled:
                continue
            got = shape(k, lab, free0, snap_segs, 1)
            if not got:
                continue
            poly, on = got
            ft = widest(poly, wide)
            settle(members[0], poly, on, "bridged", ft, [],
                   f"closed across an opening {ft:.1f} ft wide on its wall line" if ft > OPENING_MAX_FT
                   else f"its walls close it once a wider opening nearby is closed; {on:.0%} on drawn lines")
            unsettled.discard(members[0])
        for i in list(unsettled):  # a room that was sharing with one that now stands alone
            rm = rooms[i]
            if rm.status == "shared":
                left = [n for n in rm.shares_with if any(r.number == n and r.status == "shared" for r in rooms)]
                if left != rm.shares_with:
                    rm.shares_with = left
                    rm.why = (f"no wall separates it from {', '.join(left)}" if left
                              else "the room it shared with was closed off; check this outline")
    # 3. any door-wide opening, wherever it is
    todo = {i for i, r in enumerate(rooms) if r.status == "open"}
    snap_segs, free0, _, _ = run(gaps, 1)
    barrier = ~free0
    for r in sorted({2, 3, 5, 8, max(8, r_max // 2), r_max}):
        if not todo:
            break
        closed, lab, _, _ = _closed(barrier, seeds, r, min_cells * (0.25 if r > 3 else 1.0), max_cells)
        by: dict[int, list[int]] = {}
        for i, k in closed.items():
            if i in todo:
                by.setdefault(k, []).append(i)
        for k, members in by.items():
            if len(members) != 1:
                continue
            got = shape(k, lab, free0, snap_segs, r)
            if not got:
                continue
            poly, on = got
            ft = 2 * r * cell_ft
            settle(members[0], poly, on, "bridged", ft, [],
                   f"closed across an opening up to {ft:.1f} ft wide with no door drawn")
            todo.discard(members[0])
    for i in todo:
        rooms[i].why = "the walls around it do not close, even across a door-wide opening"
    return rooms


def _poly_dist(poly, x: float, y: float) -> float:
    if inside(poly, x, y):
        return 0.0
    best = float("inf")
    for i in range(len(poly)):
        a, b = poly[i], poly[(i + 1) % len(poly)]
        ex, ey = b[0] - a[0], b[1] - a[1]
        el2 = ex * ex + ey * ey
        t = 0.0 if el2 < 1e-9 else max(0.0, min(1.0, ((x - a[0]) * ex + (y - a[1]) * ey) / el2))
        best = min(best, math.hypot(x - (a[0] + t * ex), y - (a[1] + t * ey)))
    return best


def leader_candidates(rooms: list[Room], spaces: list[dict], pt_per_ft: float, far_ft: float = 3 * LEADER_FT):
    """For each number whose walls never closed: the unnumbered areas near it, nearest first, as (id, feet)."""
    out: dict[str, list[tuple[str, float]]] = {}
    taken = {r.space for r in rooms if r.space}
    for r in rooms:
        if r.status != "open":
            continue
        near = sorted((round(_poly_dist(s["polygon"], *r.seed) / pt_per_ft, 1), s["id"]) for s in spaces
                      if s["id"] not in taken)
        out[r.number] = [(i, d) for d, i in near if d <= far_ft][:4]
    return out


def give_space(room: Room, space: dict, why: str, conf: float = 0.55) -> None:
    room.polygon = [tuple(p) for p in space["polygon"]]
    room.area_sqft, room.on_lines, room.space = space["area_sqft"], space["on_lines"], space["id"]
    room.status, room.conf, room.why = "leader", conf, why


def rooms_on_leaders(rooms: list[Room], spaces: list[dict], pt_per_ft: float) -> int:
    """A number that sits in no closed area, next to exactly one unnumbered room: the number was drawn outside the
    room it names. Taken only when one area is clearly the nearest and no other number wants it."""
    cands = leader_candidates(rooms, spaces, pt_per_ft)
    by_id = {s["id"]: s for s in spaces}
    want: dict[str, list[str]] = {}
    for number, near in cands.items():
        if near and near[0][1] <= LEADER_FT and (len(near) == 1 or near[1][1] >= 1.6 * near[0][1] + 2.0):
            want.setdefault(near[0][0], []).append(number)
    n = 0
    for r in rooms:
        for sid, numbers in want.items():
            if numbers == [r.number]:
                d = cands[r.number][0][1]
                give_space(r, by_id[sid], f"the number is drawn {d:g} ft outside the only unnumbered room next to it")
                n += 1
    return n


def _near_edge(x: float, y: float, a, b, tol: float) -> bool:
    ex, ey = b[0] - a[0], b[1] - a[1]
    el2 = ex * ex + ey * ey
    if el2 < 1e-9:
        return math.hypot(x - a[0], y - a[1]) <= tol
    t = max(0.0, min(1.0, ((x - a[0]) * ex + (y - a[1]) * ey) / el2))
    return math.hypot(x - (a[0] + t * ex), y - (a[1] + t * ey)) <= tol


# ---------------------------------------------------------------- the model

def build(path: Path, page: int, crop, labels: list[tuple[str, float, float]], page_text: str,
          known_styles: dict[str, str] | None = None, human_roles: dict[str, str] | None = None,
          closures: list | None = None, log=None, **more) -> dict:
    """One floor's model from one plan page. `labels`: (room number, x, y) of each room number. `known_styles`: the
    knowledge model's memory of drawing styles; `human_roles`: a person's answers by group id."""
    return build_from(read_linework(path, page, crop), labels, page_text, known_styles, human_roles, closures, log,
                      page=page, **more)


def build_from(lw: Linework, labels: list[tuple[str, float, float]], page_text: str = "",
               known_styles: dict[str, str] | None = None, human_roles: dict[str, str] | None = None,
               closures: list | None = None, log=None, page: int = 0, model_roles: dict[str, dict] | None = None,
               room_spaces: dict[str, str] | None = None) -> dict:
    """The floor model from line work already read: every reader in turn, then the rooms. `model_roles`: a model's
    answers by group id, {"role", "conf", "why"}; they rank under a layer, memory and a person, and the 'closes'
    rule still checks them (a group a model calls a wall is used as one; the rule may add more)."""
    for g in lw.groups:  # a cached Linework is shared: start from a clean slate each time
        g.role, g.method, g.conf, g.why = "unknown", "", 0.0, ""
    scale = scale_of(page_text) or {"pt_per_ft": 18.0, "text": "", "method": "rule", "conf": 0.3, "others": [],
                                    "assumed": True}
    for g in lw.groups:
        if human_roles and g.id in human_roles:
            g.role, g.method, g.conf, g.why = human_roles[g.id], "human", 1.0, "answered in review"
    n_layer = roles_from_layers(lw)
    n_mem = roles_from_memory(lw, known_styles or {})
    for g in lw.groups:
        a = (model_roles or {}).get(g.id)
        if a and g.method == "" and a.get("role") in ROLES:
            g.role, g.method, g.conf, g.why = a["role"], "llm", min(MODEL_CAP, float(a.get("conf", 0.7))), a.get("why", "")
    seeds = [(x, y) for _, x, y in labels]
    sel = roles_from_closure(lw, seeds, scale["pt_per_ft"], log)
    spaces: list[dict] = []
    rooms = find_rooms(lw, labels, scale["pt_per_ft"], closures, spaces)
    n_lead = rooms_on_leaders(rooms, spaces, scale["pt_per_ft"])
    for number, sid in (room_spaces or {}).items():  # a model's or a person's answer: number -> unnumbered area
        if sid is None:  # the rule's own proposal is taken back
            for r in rooms:
                if r.number == number and r.status == "leader":
                    r.polygon, r.area_sqft, r.on_lines, r.space, r.status, r.conf = [], None, 0.0, "", "open", 0.0
                    r.why = "the unnumbered room beside it may not be the room this number names"
            continue
        r = next((r for r in rooms if r.number == number and r.status == "open"), None)
        sp = next((s for s in spaces if s["id"] == sid), None)
        if r and sp and not any(o.space == sid for o in rooms):
            give_space(r, sp, "a model matched the number to this unnumbered room; check it", 0.6)
    cands = leader_candidates(rooms, spaces, scale["pt_per_ft"])
    wall_ids = {g.id for g in lw.groups if g.role in BARRIER}
    door_ids = {g.id for g in lw.groups if g.role == "door"}
    gaps = openings(lw.of(wall_ids), scale["pt_per_ft"])
    if log:
        n_ok = sum(r.status == "closed" for r in rooms)
        log(f"  {len(lw.segs)} line segments in {len(lw.groups)} drawing styles"
            + (f", {n_layer} named by CAD layer" if n_layer else "") + (f", {n_mem} from memory" if n_mem else "")
            + f"; {n_ok} of {len(rooms)} rooms closed by their walls")
    return {"page": page, "crop": [round(float(v), 1) for v in lw.crop], "scale": scale, "layered": lw.layered,
            "groups": [g.as_dict() for g in lw.groups[:40]],
            "walls": np.round(lw.of(wall_ids), 2).tolist(), "doors": np.round(lw.of(door_ids), 2).tolist(),
            "openings": np.round(gaps, 2).tolist(),
            "rooms": [r.as_dict() for r in rooms], "selection": sel,
            "spaces": [s | {"taken": any(r.space == s["id"] for r in rooms)} for s in spaces],
            "leaders": n_lead, "candidates": {k: [list(c) for c in v] for k, v in cands.items()}}
