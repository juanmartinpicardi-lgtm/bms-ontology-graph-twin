"""The plans step's geometry: each floor's walls and each room's outline, added to the plan facts.

`floor_model.build` does the work on one page. Here its answer is written into the facts the plans step already has:

    floor fact      data.geo      the scale, the drawing styles with their roles, the walls and door openings
    room fact       data.outline  the room's outline in PDF points, with its area, how it closed and how much of it
                                  lies on drawn lines
    placement fact  data.outline_room   the room whose outline holds the unit's thermostat or label

A unit's room was "the nearest room number" (floorplans.py). With outlines it is "the room the thermostat is inside".
Where the two agree the question the rules asked is settled; where the rules were unsure and the outline is clear,
the outline's room is taken and the rules' answer is kept beside it (`rule_room`); where a model had answered
otherwise, both are shown and a person decides. Nothing here confirms a room on its own: the confidence stays under
the auto-accept line, as for every reading of a plan.
"""
from __future__ import annotations

import base64
import math
import os
from array import array
from functools import lru_cache
from pathlib import Path

import yaml

from ..wording import plural
from . import ducts, floor_model, ifc, pdfdoc, plan_rooms

ROOT = Path(__file__).resolve().parents[3]
STYLES = ROOT / "knowledge_model" / "drawing_styles.yaml"
MARGIN = 150.0          # points around the room numbers: the outer walls are beyond the outermost number
OUTLINE_CAP = 0.88      # under AUTO_ACCEPT: a plan alone does not confirm a room
LEADER_SURE = 0.8       # plan_rooms.AGREE_CONF: the rule and a model name the same room for the number
SCAN_MAX_LINES = 300    # a plan drawn in CAD has thousands of lines in its crop; a scan has next to none
NEAR_FT = 2.0           # a thermostat drawn on the wall belongs to the room whose outline is this close


@lru_cache(maxsize=1)
def known_styles() -> dict[str, str]:
    """Drawing styles the knowledge model already knows (style -> role), from knowledge_model/drawing_styles.yaml."""
    try:
        doc = yaml.safe_load(STYLES.read_text()) or {}
    except (OSError, yaml.YAMLError):
        return {}
    return {str(k): str(v) for k, v in (doc.get("styles") or {}).items()}


def geometry_crop(crop, size) -> list[float]:
    w, h = size
    return [max(0.0, crop[0] - MARGIN), max(0.0, crop[1] - MARGIN), min(w, crop[2] + MARGIN), min(h, crop[3] + MARGIN)]


def pack(segs, crop) -> str:
    """Segments as int16 fractions of `crop` (0..32767), base64: the shape vectors.py uses for the plan's lines."""
    x0, y0, x1, y1 = crop
    w, h = (x1 - x0) or 1.0, (y1 - y0) or 1.0
    out = array("h")
    for a, b, c, d in segs:
        p = ((a - x0) / w, (b - y0) / h, (c - x0) / w, (d - y0) / h)
        if min(p) < -0.002 or max(p) > 1.002:
            continue
        out.extend(max(0, min(32767, round(v * 32767))) for v in p)
    return base64.b64encode(out.tobytes()).decode()


def merge(segs, tol: float) -> list[tuple[float, float, float, float]]:
    """Wall lines as few segments as they are drawn: CAD draws a wall as many short pieces (between doors, at every
    hatch). Level or plumb pieces on one line (within `tol`) that touch or overlap become one; slanted pieces are
    kept as they are. Nothing is moved by more than `tol`."""
    lines: dict[tuple[str, int], list[list[float]]] = {}
    out = []
    for a, b, c, d in segs:
        if abs(b - d) <= tol and abs(c - a) > tol:
            lines.setdefault(("h", round((b + d) / 2 / tol)), []).append([min(a, c), max(a, c), (b + d) / 2])
        elif abs(a - c) <= tol and abs(d - b) > tol:
            lines.setdefault(("v", round((a + c) / 2 / tol)), []).append([min(b, d), max(b, d), (a + c) / 2])
        elif math.hypot(c - a, d - b) > tol:
            out.append((a, b, c, d))
    for (axis, _), runs in lines.items():
        runs.sort()
        cur = runs[0][:]
        for lo, hi, at in runs[1:] + [[math.inf, math.inf, 0.0]]:
            if lo <= cur[1] + tol:
                cur[1] = max(cur[1], hi)
                continue
            out.append((cur[0], cur[2], cur[1], cur[2]) if axis == "h" else (cur[2], cur[0], cur[2], cur[1]))
            cur = [lo, hi, at]
    return out


def in_metres(floor: dict) -> dict | None:
    """One floor's drawing in the knowledge graph's terms: metres east and south of the floor's frame corner (the
    top left of its plan area; floors lined up on their sheets share it, so a point above another on two floors is
    the same x, y), the walls copied from the drawn lines, the printed scale that turns points into metres, and how
    the floor was lined up. `floor` is a floor of model.building(). None without walls (a scan, a roof plan)."""
    geo, crop = floor.get("geo") or {}, floor.get("crop")
    if not geo.get("n_walls") or not crop:
        return None
    sc = geo["scale"]
    ppm = sc["pt_per_ft"] / 0.3048
    m = lambda x, y: (round((x - crop[0]) / ppm, 2), round((y - crop[1]) / ppm, 2))  # noqa: E731  centimetres
    walls = [m(a, b) + m(c, d) for a, b, c, d in merge(ifc.unpack(geo["walls"], crop), 0.02 * ppm)]
    doors = [m(a, b) + m(c, d) for a, b, c, d in merge(ifc.unpack(geo.get("doors", ""), crop), 0.02 * ppm)]
    if not walls:
        return None
    reg = floor.get("registration") or None
    return {"frame_m": [round((crop[2] - crop[0]) / ppm, 2), round((crop[3] - crop[1]) / ppm, 2)],
            "origin_pt": [round(crop[0], 1), round(crop[1], 1)], "pt_per_m": round(ppm, 4),
            "scale": {"text": sc.get("text") or "", "assumed": bool(sc.get("assumed")), "method": sc.get("method", "rule"),
                      "conf": sc.get("conf")},
            "lined_up": {"method": reg["method"], "conf": reg["conf"], "why": reg["why"]} if reg else None,
            "walls": walls, "doors": doors, "layered": bool(geo.get("layered")),
            "wall_styles": [{"id": g["id"], "style": g.get("style"), "role": g["role"], "method": g.get("method"),
                             "why": g.get("why", "")} for g in geo.get("groups", []) if g["role"] in floor_model.BARRIER]}


def outline_in_metres(outline: dict | None, floor: dict) -> dict | None:
    """A room's outline for the knowledge graph: its corners in metres in the floor's frame (in_metres), with how it
    was found: closed by its walls, across an opening, a number drawn outside, shared, or a person's pick."""
    geo, crop = floor.get("geo") or {}, floor.get("crop")
    if not outline or len(outline.get("polygon") or []) < 3 or not geo.get("scale") or not crop:
        return None
    ppm = geo["scale"]["pt_per_ft"] / 0.3048
    poly = [[round((x - crop[0]) / ppm, 3), round((y - crop[1]) / ppm, 3)] for x, y in outline["polygon"]]
    return {"polygon_m": poly, "area_m2": round((outline.get("area_sqft") or 0) * 0.092903, 2),
            "status": outline["status"], "on_lines": outline.get("on_lines"), "shares_with": outline.get("shares_with") or [],
            "method": outline.get("method", "rule"), "conf": outline.get("conf"), "why": outline.get("why", "")}


def register(path: Path, file_name: str, facts: list[dict], log) -> int:
    """Line the floors of one file up, so the storeys stack true in 3D. A drawing set puts every level's plan at the
    same place on its sheet (the plans share one background drawing), so where the sheets have the same size and
    the same printed scale and the plans cover much the same area, every floor is given one common frame: the union
    of their crops. Then a point above another on the sheets is above it in the building. Returns the floors lined
    up; each says how in `data.registration` (a rule's assumption, shown as such)."""
    floors = [f for f in facts if f["kind"] == "floor" and f["src"].get("file") == file_name and f["data"].get("crop")]
    by: dict[tuple, list[dict]] = {}
    for f in floors:
        page = f["src"]["page"]
        w, h = pdfdoc.page_size(path, page)
        sc = floor_model.scale_of(pdfdoc.text(path, page))
        by.setdefault((round(w), round(h), sc["pt_per_ft"] if sc else None), []).append(f)
    n = 0
    for (_, _, ppf), group in by.items():
        if len(group) < 2 or ppf is None:
            continue
        levels = [f for f in group if f["data"]["floor"] != "RF"] or group
        # the levels must cover much the same area: a part plan or an enlarged plan is not lined up with the rest
        ref = max(levels, key=lambda f: _box_area(f["data"]["crop"]))["data"]["crop"]
        same = [f for f in group if _overlap(f["data"]["crop"], ref) >= (0.2 if f["data"]["floor"] == "RF" else 0.55)]
        if len(same) < 2:
            continue
        crops = [f["data"]["crop"] for f in same if f["data"]["floor"] != "RF"] or [f["data"]["crop"] for f in same]
        frame = [round(min(c[0] for c in crops), 1), round(min(c[1] for c in crops), 1),
                 round(max(c[2] for c in crops), 1), round(max(c[3] for c in crops), 1)]
        for f in same:
            f["data"]["registration"] = {"method": "rule", "conf": 0.8, "own_crop": f["data"]["crop"],
                                         "why": "the plans sit at the same place on sheets of the same size and scale"}
            f["data"]["crop"] = list(frame)
            n += 1
        log(f"{plural(len(same), 'floor')} of {file_name} lined up for the 3D stack: same sheet size, same scale, "
            f"same place on the sheet ({', '.join(f['data']['name'] for f in same)}).")
    return n


def _box_area(c) -> float:
    return max(0.0, c[2] - c[0]) * max(0.0, c[3] - c[1])


def _overlap(a, b) -> float:
    """How much of the smaller box lies in the other."""
    inter = _box_area([max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])])
    return inter / max(1.0, min(_box_area(a), _box_area(b)))


def _dist_to(poly, x: float, y: float) -> float:
    return min(_seg_dist(x, y, poly[i], poly[(i + 1) % len(poly)]) for i in range(len(poly)))


def _seg_dist(x, y, a, b) -> float:
    ex, ey = b[0] - a[0], b[1] - a[1]
    el2 = ex * ex + ey * ey
    t = 0.0 if el2 < 1e-9 else max(0.0, min(1.0, ((x - a[0]) * ex + (y - a[1]) * ey) / el2))
    return math.hypot(x - (a[0] + t * ex), y - (a[1] + t * ey))


def room_at(rooms: list[dict], x: float, y: float, pt_per_ft: float) -> tuple[str | None, str]:
    """The room whose outline holds the point: (number, 'inside') when its own walls close it, (number, 'within')
    when the outline needed an opening closed (it may be too large); or the one outline within NEAR_FT when no
    other is nearly as close (number, 'near'), else (None, '')."""
    with_poly = [r for r in rooms if len(r.get("polygon") or []) >= 3
                 and r["status"] in ("closed", "bridged", "leader")]
    # a room whose number is drawn outside it is closed by its own walls; it counts once the number is checked
    sure = lambda r: r["status"] == "closed" or (r["status"] == "leader" and r["conf"] >= LEADER_SURE)  # noqa: E731
    for r in sorted(with_poly, key=lambda r: not sure(r)):
        if floor_model.inside(r["polygon"], x, y):
            return r["number"], "inside" if sure(r) else "within"
    near = sorted((_dist_to(r["polygon"], x, y), r["number"]) for r in with_poly)
    if near and near[0][0] <= NEAR_FT * pt_per_ft and (len(near) == 1 or near[1][0] >= 1.5 * near[0][0] + 1.0):
        return near[0][1], "near"
    return None, ""


def _by_outline(p: dict, number: str, how: str, names: dict[str, str], sheet: str) -> None:
    """Settle one placement with the room its outline gives."""
    d = p["data"]
    d["outline_room"], d["outline_by"] = number, how
    if how != "inside":
        # next to an outline, or inside one that needed an opening closed: on Troop D that was wrong as often as
        # right, so it is kept as a note for the reviewer and changes nothing
        d["outline_note"] = f"its {d.get('by', 'label')} is {'next to' if how == 'near' else 'within'} room {number}'s outline"
        return
    cap = OUTLINE_CAP
    if d.get("room") == number:
        p["conf"] = max(p["conf"], cap)
        p["ask"] = None
        d["outline_note"] = f"its {d.get('by', 'label')} is {how} room {number}'s outline"
        return
    if p["method"] == "rule" and (p.get("ask") or p["conf"] <= 0.75):
        d["rule_room"], d["room"] = d.get("room"), number
        p["conf"], p["ask"] = cap - 0.08, None
        d["outline_note"] = (f"its {d.get('by', 'label')} is {how} room {number}'s outline; the nearest room number "
                             f"was {d['rule_room']}")
        where = f"room {number}"
        p["label"] = f"{d['tag']} {d['rel']} {where}"
        return
    was = d.get("room")
    verb = "serve" if d.get("rel") == "serves" else "sit in"
    options = [{"value": n, "label": f"{n} {names.get(n, '')}".strip()} for n in dict.fromkeys([was, number]) if n]
    options.append({"value": None, "label": "None of these / outside"})
    p["conf"] = min(p["conf"], 0.6)
    p["ask"] = {"q": f"Which room does {d['tag']} {verb}? Its {d.get('by', 'label')} on {sheet} is {how} room "
                     f"{number}'s walls, but it was read as room {was}.", "field": "room", "options": options}


def unshare(rooms: list[dict], names: dict[str, str]) -> int:
    """An area two numbers share, where only one of them has a room name: the other number is an airflow or a note
    printed in the room (BALANCE TO 180 CFM, (E)E 300), so the area is the named room's. Returns the rooms settled."""
    n = 0
    for r in rooms:
        others = r.get("shares_with") or []
        if r["status"] != "shared" or not names.get(r["number"]) or not others or any(names.get(o) for o in others):
            continue
        r["status"], r["shares_with"] = "closed", []
        r["why"] = (f"closed by its walls; the other number{'s' if len(others) > 1 else ''} in it "
                    f"({', '.join(others)}) {'have' if len(others) > 1 else 'has'} no room name")
        n += 1
        for o in rooms:
            if o["number"] in others:
                o.update(status="open", polygon=[], area_sqft=None, on_lines=0.0, shares_with=[], conf=0.0,
                         why=f"inside room {r['number']}'s outline, with no room name of its own")
    return n


def open_question(room: dict, o: dict, m: dict, sheet: str) -> dict:
    """The question for a room number whose walls do not close: which drawn area it is, from the unnumbered areas
    near it, or none (the room stays a point on the plan and in 3D)."""
    d = room["data"]
    area = {s["id"]: s["area_sqft"] for s in m["spaces"]}
    near = [c for c in m["candidates"].get(d["number"], []) if c[0] in area]
    q = (f"The walls around room {d['number']} {d.get('name', '')}".rstrip() + f" on {sheet} do not close, so it has "
         "no outline. " + ("Is it one of these drawn areas?" if near else "Leave it as a point on the plan?"))
    return {"q": q, "field": "outline_space",
            "options": [{"value": u, "label": f"{u}, {area[u]:g} sq ft, {ft:g} ft away"} for u, ft in near[:4]]
                       + [{"value": None, "label": "None of these: keep it as a point" if near else
                           "Yes, keep it as a point"}]}


KEEP_SHARED, NO_OUTLINE = "__shared__", "__none__"   # answers to shared_question (model._outline reads them)


def shared_question(room: dict, o: dict, names: dict[str, str], sheet: str) -> dict:
    """The question for a number whose outline holds another room number too: one open area, or a wall the
    drawing's lines do not close (then the room keeps no outline until it is drawn)."""
    d, others = room["data"], o.get("shares_with") or []
    them = ", ".join(f"{n} {names.get(n, '')}".strip() for n in others)
    return {"q": f"Room {d['number']} {d.get('name', '')}".rstrip() + f" on {sheet} came out as one area with {them}"
                 f" ({o.get('area_sqft') or 0:g} sq ft): no wall between them closes. Is it one open area?",
            "field": "outline_space",
            "options": [{"value": KEEP_SHARED, "label": "Yes, one open area: keep this outline"},
                        {"value": NO_OUTLINE, "label": "No, a wall is missing: keep the room as a point"}]}


def _router(project: str | None):
    """The model router and call log when the app's AI is on, else (None, None): the rules alone."""
    if not project:
        return None, None
    try:
        from ..ai.calls import default_router
        router = default_router()
        if not router.ready:
            return None, None
        from projectmodel.db.store import Store
        return router, Store(ROOT / "data/kg.sqlite")
    except Exception:  # noqa: BLE001 - no model, no check: the floor keeps the rules' reading
        return None, None


def _revisit(path: Path, m: dict, sheet: str, floor_name: str, router, store, project: str, log) -> tuple[dict, dict, dict]:
    """Check and revisit (plan_rooms): returns (room_spaces, notes, ai) for this floor, empty when nothing was asked."""
    try:
        res = plan_rooms.ask(path, m, sheet, floor_name, router=router, store=store, project=project)
    except Exception as e:  # noqa: BLE001 - ModelUnavailable and anything else: the rules' reading stands
        log(f"{floor_name}: the room outlines were not checked by a model ({type(e).__name__}: {str(e)[:120]})")
        return {}, {}, {}
    if not res or res.get("error"):
        if res:
            log(f"{floor_name}: the room outlines were not checked by a model ({res['error'][:160]})")
        return {}, {}, {}
    spaces, notes = plan_rooms.settle(res["answers"])
    return spaces, notes, {"job": plan_rooms.JOB, "model": res["model"], "calls": res["calls"],
                           "cost_usd": round(res["cost_usd"], 4)}


def add(path: Path, file_name: str, facts: list[dict], log, styles: dict[str, str] | None = None,
        human_roles: dict[str, dict[str, str]] | None = None, project: str | None = None,
        room_answers: dict[str, dict[str, str | None]] | None = None) -> dict:
    """Add the geometry of every floor read from this file to `facts`, in place. `styles`: drawing styles named
    before in this building (style -> role), on top of the knowledge model's; `human_roles`: a person's answers,
    {floor id: {group id: role}}. Returns the styles named this time, to remember."""
    learned: dict[str, str] = {}
    if os.environ.get("PM_FLOOR_GEOMETRY", "").lower() in ("off", "0", "false"):
        return learned  # the plans step as it was: room numbers as points, units by the nearest number
    known = known_styles() | (styles or {})
    router, store = _router(project)
    try:
        register(path, file_name, facts, log)
    except Exception as e:  # noqa: BLE001 - lining up is an addition: without it each floor keeps its own frame
        log(f"{file_name}: the floors were not lined up ({type(e).__name__}: {e})")
    floors = [f for f in facts if f["kind"] == "floor" and f["src"].get("file") == file_name
              and f["data"].get("crop") and f["data"]["floor"] != "RF"]
    for f in floors:
        fl, page = f["data"]["floor"], f["src"]["page"]
        rooms = [r for r in facts if r["kind"] == "room" and r["data"].get("floor") == fl
                 and r["src"].get("file", file_name) == file_name and r["src"].get("page") == page
                 and r["data"].get("anchor")]
        if not rooms:
            continue
        own = (f["data"].get("registration") or {}).get("own_crop") or f["data"]["crop"]
        crop = geometry_crop(own, pdfdoc.page_size(path, page))
        labels = [(r["data"]["number"], r["data"]["anchor"][0], r["data"]["anchor"][1] + 6) for r in rooms]
        sheet = f["src"].get("sheet") or f"page {page + 1}"
        notes, ai = {}, {}
        try:
            args = dict(known_styles=known | learned, human_roles=(human_roles or {}).get(fl), log=None)
            m = floor_model.build(path, page, crop, labels, pdfdoc.text(path, page), **args)
            given = dict((room_answers or {}).get(fl) or {})   # a person's answers: room number -> U id
            if router is not None:
                spaces, notes, ai = _revisit(path, m, sheet, f["data"]["name"], router, store, project, log)
                given = spaces | given
            if given:
                m = floor_model.build(path, page, crop, labels, pdfdoc.text(path, page), room_spaces=given, **args)
        except Exception as e:  # noqa: BLE001 - the geometry is an addition: a page it cannot take apart keeps its facts
            log(f"{f['data']['name']}: the walls could not be read from the lines ({type(e).__name__}: {e})")
            continue
        for r in m["rooms"]:
            if r["number"] in notes and r["status"] == "leader":
                r["conf"] = notes[r["number"]]["conf"]
        names = {r["data"]["number"]: r["data"].get("name", "") for r in rooms}
        unshare(m["rooms"], names)
        count = {s: sum(r["status"] == s for r in m["rooms"])
                 for s in ("closed", "bridged", "shared", "leader", "open")}
        named = [g for g in m["groups"] if g["role"] in floor_model.BARRIER | {"door"}]
        for g in named:
            if g["conf"] >= 0.8:
                learned[g["style"]] = g["role"]
        f["data"]["geo"] = {
            "crop": m["crop"], "scale": m["scale"], "layered": m["layered"], "rooms": count,
            "groups": [g for g in m["groups"] if g["role"] not in ("unknown", "other")][:12],
            "walls": pack(m["walls"], f["data"]["crop"]), "n_walls": len(m["walls"]),
            "doors": pack(m["doors"], f["data"]["crop"]),
            "openings": [[round(float(v), 2) for v in o] for o in m["openings"]],
            # closed rooms the plan does not number (a shaft, a closet): drawn, and offered when a number needs a room
            "spaces": [{"id": s["id"], "polygon": s["polygon"], "area_sqft": s["area_sqft"]}
                       for s in m["spaces"] if not s["taken"]][:60],
        }
        if ai:
            f["data"]["geo"]["ai"] = ai
        drawn = sum(g["n"] for g in m["groups"])
        if not m["walls"] and drawn < SCAN_MAX_LINES:
            # a scanned sheet is a picture: there are no lines to copy. Reading walls off a picture needs the scanned
            # plan reader (GPT-6 Astra, ai/models.py), which this project cannot call yet; nothing is guessed here
            f["data"]["geo"]["scan"] = True
            f["data"]["geo"]["note"] = ("this sheet looks like a scan (a picture, with no drawn lines to copy): its "
                                        "walls and room outlines were not read")
            log(f"{f['data']['name']}: {f['data']['geo']['note']}.")
            continue
        if m["scale"].get("assumed"):
            f["data"]["geo"]["note"] = "no scale is printed on the sheet: 1/4 inch to the foot is assumed"
        by_number = {r["number"]: r for r in m["rooms"]}
        for r in rooms:
            o = by_number.get(r["data"]["number"])
            if not o:
                continue
            if o["status"] == "open" and not r.get("ask"):
                r["ask"] = open_question(r, o, m, sheet)
            elif o["status"] == "shared" and not r.get("ask"):
                r["ask"] = shared_question(r, o, names, sheet)
            r["data"]["outline"] = {"polygon": o["polygon"], "area_sqft": o["area_sqft"], "status": o["status"],
                                    "on_lines": o["on_lines"], "bridge_ft": o["bridge_ft"],
                                    "shares_with": o["shares_with"], "conf": o["conf"], "why": o["why"],
                                    "method": "rule", "space": o.get("space", "")}
            note = notes.get(r["data"]["number"])
            if note:
                out = r["data"]["outline"]
                out["conf"], out["why"], out["method"] = note["conf"], note["why"], note["method"]
                if note.get("kind"):
                    out["kind"] = note["kind"]   # open_area | not_a_room, by a model
                if note.get("ask") and not r.get("ask"):
                    near = [c[0] for c in m["candidates"].get(r["data"]["number"], [])]
                    area = {s["id"]: s["area_sqft"] for s in m["spaces"]}
                    r["ask"] = {"q": f"Which room on {sheet} is {r['data']['number']} {r['data'].get('name', '')}".strip()
                                     + "? Its number is drawn outside the room, and the rules and a model disagree.",
                                "field": "outline_space",
                                "options": [{"value": u, "label": f"{u}, {area.get(u, 0):g} sq ft"} for u in near[:4]]
                                           + [{"value": None, "label": "None of these"}]}
        try:
            duct_note = _units_and_ducts(path, file_name, f, page, m, facts, named)
        except Exception as e:  # noqa: BLE001 - an addition, as the walls are: without it units stay at their tags
            duct_note = ""
            log(f"{f['data']['name']}: the unit symbols and ducts could not be read ({type(e).__name__}: {e})")
        moved = agreed = asked = 0
        for p in facts:
            if p["kind"] != "placement" or p["data"].get("floor") != fl or p["src"].get("page") != page:
                continue
            xy = p["data"].get("at_xy") or p["data"].get("unit_xy")
            if not xy:
                continue
            number, how = room_at(m["rooms"], xy[0], xy[1], m["scale"]["pt_per_ft"])
            if not number:
                continue
            before = (p["data"].get("room"), bool(p.get("ask")))
            _by_outline(p, number, how, names, f["src"].get("sheet") or f"page {page + 1}")
            if p["data"].get("rule_room") is not None and before[0] != p["data"].get("room"):
                moved += 1
            elif p.get("ask") and not before[1]:
                asked += 1
            elif before[0] == number:
                agreed += 1
        walls = ", ".join(f"{g['id']} ({g['method']})" for g in named) or "none found"
        log(f"{f['data']['name']}: walls from {plural(len(m['walls']), 'line')} [{walls}], scale "
            f"{m['scale']['text'] or 'assumed'}; {count['closed']} of {plural(len(m['rooms']), 'room')} closed by "
            f"their walls, {count['bridged']} across an opening, {count['leader']} whose number is drawn outside "
            f"the room, {count['shared']} sharing an area, {count['open']} not closed"
            + (f" (checked by {ai['model']}, ${ai['cost_usd']:.3f})" if ai else "") + f". Units: {agreed} agree with the outlines, {moved} moved to the room they "
            f"are inside, {asked} asked." + duct_note)
    return learned


def _units_and_ducts(path: Path, file_name: str, f: dict, page: int, m: dict, facts: list[dict], named: list[dict]) -> str:
    """Stand each unit on its own drawn symbol instead of its tag, read the duct lines, and group the units by the
    duct network that touches them (ducts.py). Adds `data.geo.ducts` to the floor, `data.symbol` and `data.duct_net`
    to placements, and one `duct_network` fact per network that reaches a terminal unit. Returns a line for the log."""
    fl, ppf = f["data"]["floor"], m["scale"]["pt_per_ft"]
    own = (f["data"].get("registration") or {}).get("own_crop") or f["data"]["crop"]
    crop = geometry_crop(own, pdfdoc.page_size(path, page))
    found = ducts.shapes(path, page, crop, ppf)
    here = [p for p in facts if p["kind"] == "placement" and p["data"].get("floor") == fl
            and p["src"].get("page") == page and p["src"].get("file", file_name) == file_name]
    label_of = lambda p: next((o for o in p["data"].get("occurrences", [])  # noqa: E731
                               if o["role"] in ("label", "unit label")), None)
    style = ducts.unit_style(found, [o["bbox"] for p in here if (o := label_of(p))], ppf)
    found = [s for s in found if s["style"] == style]
    on_symbol, styled = 0, []
    for p in here:
        d = p["data"]
        label = label_of(p)
        s = ducts.unit_shape(found, label["bbox"], ppf) if label else None
        if not s:
            continue
        c = ducts.centre(s)
        d["symbol"] = {"bbox": [round(v, 1) for v in s["bbox"]], "tag_xy": d.get("unit_xy")}
        d["unit_xy"] = c
        if d.get("by") == "unit label":  # no thermostat: the unit's own place says its room
            d["at_xy"], d["by"] = c, "unit symbol"
        on_symbol += 1
        styled.append(s)
    note = f" {on_symbol} of {plural(len(here), 'unit')} stand on their drawn symbol." if on_symbol else ""
    lw = floor_model.read_linework(path, page, crop)
    gid, how = ducts.duct_group(lw, styled, {g["id"] for g in named})
    if not gid:
        return note
    segs = lw.of({gid})
    g = next(x for x in lw.groups if x.id == gid)
    units = []
    for p in here:
        d = p["data"]
        if d.get("symbol"):
            units.append({"normal": d["normal"], "bbox": d["symbol"]["bbox"]})
        elif d.get("unit_xy"):
            x, y = d["unit_xy"]
            units.append({"normal": d["normal"], "bbox": [x - ppf, y - ppf, x + ppf, y + ppf]})
    nets = ducts.networks(segs, crop, units, ppf)
    by_normal = {p["data"]["normal"]: p for p in here}
    sheet = f["src"].get("sheet") or f"page {page + 1}"
    every_source = [p for p in facts if p["kind"] == "placement" and p["data"].get("family") in ducts.SOURCE_FAMILIES]
    made = 0
    for n in nets:
        on = [by_normal[u] for u in n["units"]]
        for p in on:
            p["data"]["duct_net"] = n["id"]
        fed = [p for p in on if p["data"].get("rel") == "serves"]
        sources = [p for p in on if p["data"].get("family") in ducts.SOURCE_FAMILIES]
        n["sources"] = [p["data"]["normal"] for p in sources]
        if not fed:
            continue
        ask, conf, source = None, 0.75, None
        if len(sources) == 1:
            source = sources[0]["data"]["normal"]
        else:
            options = sources or every_source
            why = ("no air handler is drawn on them" if not sources else
                   f"{len(sources)} air handlers are drawn on them ({', '.join(p['data']['tag'] for p in sources)})")
            ask = {"q": f"The ducts on {sheet} connect {plural(len(fed), 'terminal unit')}, and {why}. "
                        "Which unit feeds them?", "field": "source",
                   "options": [{"value": p["data"]["normal"], "label": p["data"]["tag"]} for p in options]
                              + [{"value": None, "label": "None of these / more than one"}]}
            conf = 0.5
        facts.append({"id": f"ducts:{fl}:{n['id']}", "kind": "duct_network",
                      "label": f"{f['data']['name']} ducts: {plural(len(fed), 'terminal unit')} on one network"
                               + (f", fed by {sources[0]['data']['tag']}" if source else ""),
                      "data": {"floor": fl, "net": n["id"], "units": [p["data"]["normal"] for p in fed],
                               "sources": n["sources"], "source": source, "medium": "air",
                               "length_ft": n["length_ft"], "sheet": sheet},
                      "src": {"file": file_name, "page": page, "sheet": f["src"].get("sheet"), "bbox": n["bbox"]},
                      "method": "rule", "conf": conf, "step": "plans", "ask": ask})
        made += 1
    f["data"]["geo"] |= {"ducts": pack(segs, f["data"]["crop"]), "n_ducts": int(len(segs)),
                         "duct_group": {"id": gid, "style": g.style, **how},
                         "duct_nets": [{k: n[k] for k in ("id", "units", "sources", "length_ft")} for n in nets]}
    joined = sum(len(n["units"]) for n in nets)
    return note + (f" Ducts from {plural(len(segs), 'line')} [{gid} ({how['method']})]: {plural(joined, 'unit')} on "
                   f"{plural(len(nets), 'duct network')}.")
