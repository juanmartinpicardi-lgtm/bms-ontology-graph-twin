"""The building as it is being built, in 3D: each floor plan page becomes a floor plate, stacked in its level order,
with the rooms read from it and every unit placed where the documents put it. Colour says what kind of unit; the
ring says how sure: green confirmed, blue proposed, amber and pulsing waiting for you.

The floors are drawn from the PDF's own line work (intake/vectors.py), not from a picture of the page, so they stay
sharp at any zoom. The viewer (app/intake_twin.html, three.js) switches between the 3D stack and a 2D plan of one
floor; a click on a unit or room is sent back to the app, which opens its place in the document.
"""
from __future__ import annotations

from pathlib import Path
from ..fonts import with_fonts

FAMILY_COLOR = {"ahu": "#E8833A", "vav": "#64C3FF", "fvav": "#8E7CF0", "fcu": "#64C3FF", "chiller": "#2BB3A3",
                "pump": "#3C8DBC", "ef": "#A0A6AD", "split": "#D96BA6", "uh": "#E0B33A", "specialty": "#8A8F96",
                "boiler": "#D9534F", "vfd": "#6F8FA8", "other": "#8A8F96"}
FAMILY_NAME = {"ahu": "Air handler", "vav": "VAV box", "fvav": "Fan-powered box", "chiller": "Chiller", "pump": "Pump",
               "ef": "Exhaust fan", "split": "Mini-split", "uh": "Unit heater", "specialty": "Hydronic specialty",
               "fcu": "Fan coil", "boiler": "Boiler", "vfd": "Drive (VFD)", "other": "Other"}


TEMPLATE = Path(__file__).resolve().parents[1] / "app" / "intake_twin.html"


def _question(f: dict) -> dict:
    """An open question in the shape the viewer's card needs, to be answered in place."""
    ask, s = f["ask"], f["src"]
    proposed = f["data"].get(ask["field"]) if ask.get("field") else None
    if isinstance(proposed, list):
        proposed = f"{len(proposed)} units"
    where = (s.get("sheet") or s.get("file", "")) + (f" p{s['page'] + 1}" if s.get("page") is not None else "")
    spot = bool(ask.get("spot"))  # a spot check is blind: no proposed value, no confidence
    return {"id": f["id"], "q": ask["q"], "field": ask.get("field"), "options": ask.get("options", []),
            "proposed": None if spot else proposed, "where": where, "conf": None if spot else f["conf"],
            "issue": f["kind"] == "issue", "spot": spot}


STOREY_FT = 10.0   # a wall's height in the 3D view when no section gives it: drawn, never stated as a fact
OUTLINE_WORD = {"closed": "closed by its walls", "bridged": "closed across an opening",
                "shared": "shares its area with another room number", "open": "walls do not close",
                "leader": "its number is drawn outside the room"}


def _outline(o: dict | None, norm) -> dict:
    """A room's outline for the viewer: its corners as fractions of the plan, its area, and how it closed."""
    if not o or len(o.get("polygon") or []) < 3 or o["status"] == "open":
        return {"poly": None, "os": (o or {}).get("status")}
    return {"poly": [norm(p) for p in o["polygon"]], "area": o["area_sqft"], "os": o["status"],
            "ow": OUTLINE_WORD.get(o["status"], ""), "on": round(o.get("on_lines") or 0, 2)}


def _walls(geo: dict | None, width_pt: float) -> dict:
    """A floor's walls for the viewer (the packing of vectors.py), and how tall to draw them as a fraction of the
    plan's width."""
    if not geo or not geo.get("n_walls"):
        return {"walls": None, **_ducts(geo)}
    ft = width_pt / geo["scale"]["pt_per_ft"]  # the plan area's width in feet
    return {"walls": {"seg": geo["walls"], "n": geo["n_walls"], "height": round(STOREY_FT / ft, 5),
                      "scale": geo["scale"].get("text") or "", "width_ft": round(ft, 1),
                      "assumed": bool(geo["scale"].get("assumed")), "rooms": geo.get("rooms")}, **_ducts(geo)}


def _ducts(geo: dict | None) -> dict:
    """A floor's duct lines for the viewer (ducts.py), packed as the walls are, and how they were told from the rest."""
    if not geo or not geo.get("n_ducts"):
        return {"ducts": None}
    return {"ducts": {"seg": geo["ducts"], "n": geo["n_ducts"], "why": (geo.get("duct_group") or {}).get("why", ""),
                      "nets": [{"id": n["id"], "units": len(n["units"])} for n in geo.get("duct_nets", [])]}}


def payload(b: dict, plans: dict[str, dict], selected: str | None, needs_you: dict[str, dict], theme: str = "dark",
            notes: dict[str, list[dict]] | None = None) -> dict:
    """What the viewer draws. `plans` is vectors.plan() per floor id, each with a `key` that changes with the file.
    `needs_you` is the open questions by fact id; `notes` the tribal notes by target ("unit:VAV7", "room:101")."""
    notes = notes or {}
    said = lambda key: [f"{n['body']} ({n['author']})" for n in notes.get(key, [])]  # noqa: E731
    floors = []
    anchors = {r["number"]: (r["floor"], r["anchor"]) for r in b["rooms"]}
    placed = set()
    for f in b["floors"]:
        crop = f["crop"]
        if not crop or f["id"] not in plans:
            continue
        w, h = crop[2] - crop[0], crop[3] - crop[1]
        norm = lambda xy: [round((xy[0] - crop[0]) / w, 4), round((xy[1] - crop[1]) / h, 4)]  # noqa: E731
        rooms = [{"n": r["number"], "name": r["name"], "xy": norm(r["anchor"]), **_outline(r.get("outline"), norm),
                  "s": "ask" if r["fact"] in needs_you else r["status"], "units": r["units"], "id": r["fact"],
                  "q": [_question(needs_you[r["fact"]])] if r["fact"] in needs_you else [],
                  "notes": said(f"room:{r['number']}")}
                 for r in b["rooms"] if r["floor"] == f["id"]]
        units = []
        for e in b["equip"].values():
            xy = e["xy"] if e["floor"] == f["id"] else None
            if not xy and e["room"] in anchors and anchors[e["room"]][0] == f["id"] and (e["floor"] in (None, f["id"])):
                xy = anchors[e["room"]][1]  # no label on a plan: stand it at its room's number
            if not xy or e["normal"] in placed:
                continue
            placed.add(e["normal"])
            ask = [i for i in e["facts"] if i in needs_you]
            # a tag no rule knows has family None: it is drawn, coloured and listed as "other"
            units.append({"tag": e["tag"], "fam": e["family"] or "other", "cls": e["class"], "xy": norm(xy),
                          "up": bool(e.get("terminal")),  # a terminal unit hangs above the ceiling, not on the floor
                          "s": "ask" if ask else e["status"] if e["room_status"] in (None, "confirmed") else "proposed",
                          "room": e["room"], "rs": e.get("room_source"), "rel": e["rel"], "pts": e["points"],
                          "ctrl": (e["controller"] or {}).get("device"), "seq": e["sequence"], "bms": e["bms"],
                          "id": (ask or e["facts"])[0], "ids": e["facts"],
                          "q": [_question(needs_you[i]) for i in dict.fromkeys(ask)],
                          "notes": said(f"unit:{e['normal']}")})
        floors.append({"id": f["id"], "name": f["name"], "sheet": f["sheet"], "geo": plans[f["id"]],
                       "aspect": round(h / w, 4), "rooms": rooms, "units": units, **_walls(f.get("geo"), w)})
    legend = sorted({u["fam"] for f in floors for u in f["units"] if u["fam"]})  # a unit of no known family: no key
    return {"floors": floors, "selected": selected, "theme": theme, "unplaced": len(b["equip"]) - len(placed),
            "legend": [{"fam": k, "name": FAMILY_NAME.get(k, k), "color": FAMILY_COLOR.get(k, "#888")} for k in legend],
            "colors": FAMILY_COLOR}


def page() -> str:
    """The viewer page. It holds no data: the app posts the payload to it (the page protocol in docs/viewer-commands.md)."""
    controls = (TEMPLATE.parent / "viewer_controls.js").read_text()
    return with_fonts(TEMPLATE.read_text().replace("/*__CONTROLS__*/", controls))
