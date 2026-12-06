"""Check and revisit: a model settles what the floor model's rules left open (job `plan_rooms`).

The rules trace the walls and close the rooms (floor_model.py). What they cannot know from lines alone is which room
a number names when it is drawn outside the room, and whether a number that never closed is a corridor or not a room
at all. So the floor is drawn for a model with the open questions marked on it by id:

    U1, U2...   closed rooms with no number inside (purple outline)
    N1, N2...   room numbers inside no closed room (red box)

and the model answers by id: N3 names U7; N4 is an open area; N5 is not a room. No coordinates come back, so nothing
it says can move a wall. Its answers are checked (ids we gave, one room per number), capped under the auto-accept
line, logged like every model call, and where it contradicts the rules' own proposal a person is asked.
"""
from __future__ import annotations

from pathlib import Path

from PIL import ImageDraw, ImageFont

from . import pdfdoc

JOB = "plan_rooms"
DPI = 110.0
MAX_PX = 3600
CAP = 0.85          # as plan_ai.AI_CAP: a model's reading of a plan is a proposal
AGREE_CONF = 0.8    # the rule and the model name the same room
MODEL_CONF = 0.7    # the model alone


def questions(model: dict) -> tuple[dict[str, str], dict[str, dict]]:
    """The ids for this floor: ({N id: room number}, {N id: {number, seed, near, rule}}). Numbers with no unnumbered
    room near them and no proposal are still asked (open area or not a room), up to a sensible page."""
    rooms = {r["number"]: r for r in model["rooms"]}
    ids, items = {}, {}
    for number in sorted(n for n, r in rooms.items() if r["status"] in ("open", "leader")):
        r = rooms[number]
        nid = f"N{len(ids) + 1}"
        ids[nid] = number
        near = [list(c) for c in model["candidates"].get(number, [])]
        if r["status"] == "leader" and all(c[0] != r["space"] for c in near):
            near.insert(0, [r["space"], 0.0])
        items[nid] = {"number": number, "seed": r["seed"], "near": near,
                      "rule": r["space"] if r["status"] == "leader" else None}
    return ids, items


def image(path: Path, model: dict, items: dict[str, dict]) -> pdfdoc.PageImage:
    img = pdfdoc.page_image(path, model["page"], dpi=DPI, crop=model["crop"], max_px=MAX_PX)
    dr = ImageDraw.Draw(img.image, "RGBA")
    font = ImageFont.load_default(size=max(11, round(8 * img.scale)))
    shown = {c[0] for it in items.values() for c in it["near"]}
    for s in model["spaces"]:
        if s["id"] not in shown:
            continue
        pts = [img.to_px(x, y) for x, y in s["polygon"]]
        dr.polygon(pts, fill=(150, 60, 200, 45), outline=(130, 30, 190, 255))
        dr.line(pts + pts[:1], fill=(130, 30, 190, 255), width=2)
        x, y = img.to_px(*s["centre"])
        w = dr.textlength(s["id"], font=font)
        dr.rectangle([x - w / 2 - 2, y - font.size / 2 - 1, x + w / 2 + 2, y + font.size / 2 + 2], fill=(255, 255, 255, 235))
        dr.text((x - w / 2, y - font.size / 2), s["id"], fill=(130, 30, 190, 255), font=font)
    for nid, it in items.items():
        x, y = img.to_px(it["seed"][0], it["seed"][1] + 4)   # the seed is just above the printed number's middle
        half = 11 * img.scale
        dr.rectangle([x - half, y - half * 0.6, x + half, y + half * 0.6], outline=(215, 30, 30, 255), width=2)
        w = dr.textlength(nid, font=font)
        dr.rectangle([x + half + 2, y - half * 0.6, x + half + w + 5, y - half * 0.6 + font.size + 3], fill=(255, 255, 255, 235))
        dr.text((x + half + 3, y - half * 0.6), nid, fill=(215, 30, 30, 255), font=font)
    return img


def prompt_values(model: dict, items: dict[str, dict], sheet: str, floor: str) -> dict:
    area = {s["id"]: s["area_sqft"] for s in model["spaces"]}
    lines = []
    for nid, it in items.items():
        near = "; ".join(f"{u} {d:g} ft away, {area.get(u, 0):g} sq ft" for u, d in it["near"]) or "none near"
        lines.append(f"- {nid} (printed {it['number']}): {near}" + (f"; rule: {it['rule']}" if it["rule"] else ""))
    shown = sorted({c[0] for it in items.values() for c in it["near"]}, key=lambda u: int(u[1:]))
    return {"sheet": sheet, "floor": floor, "scale": model["scale"].get("text") or "not printed",
            "numbers": "\n".join(lines), "spaces": ", ".join(shown) or "none",
            "number_ids": list(items), "near": {nid: [c[0] for c in it["near"]] for nid, it in items.items()}}


def ask(path: Path, model: dict, sheet: str, floor: str, *, router, store, project: str, key: str | None = None) -> dict:
    """One floor through the job. Returns {answers: {room number: {...}}, model, calls, cost_usd} or {error} or {}
    when there is nothing to ask."""
    from ..ai.jobs import run_job
    from ..ai.providers import ModelError

    ids, items = questions(model)
    if not items:
        return {}
    values = prompt_values(model, items, sheet, floor)
    try:
        res = run_job(JOB, values, router=router, store=store, project=project, model=key,
                      user_content=[image(path, model, items).block()])
    except ModelError as e:
        return {"error": str(e)[:300]}
    return {"answers": checked(res.output, items), "model": res.model, "cost_usd": res.cost_usd,
            "calls": [a["call"] for a in res.attempts if a["call"]], "latency_s": res.latency_s}


def checked(out: dict, items: dict[str, dict]) -> dict[str, dict]:
    """The model's answers by room number, with anything it may not say dropped: ids we did not give, a room not
    listed for that number, a room given twice (the less sure one is dropped)."""
    best: dict[str, dict] = {}
    for a in sorted(out.get("numbers", []), key=lambda a: -float(a.get("confidence", 0))):
        it = items.get(a.get("id"))
        if not it or it["number"] in best:
            continue
        space = a.get("space") if a.get("kind") == "room" else None
        if a.get("kind") == "room" and (space not in [c[0] for c in it["near"]]
                                        or any(b["space"] == space for b in best.values())):
            continue
        best[it["number"]] = {"kind": a["kind"], "space": space, "why": str(a.get("why", ""))[:200],
                              "conf": round(min(CAP, max(0.0, float(a.get("confidence", 0)))), 3),
                              "rule": it["rule"]}
    return best


def settle(answers: dict[str, dict]) -> tuple[dict[str, str | None], dict[str, dict]]:
    """What the answers change: ({room number: U id, or None to take back the rule's proposal}, {room number: note}).
    Rule and model agree: the room stands, surer. The model names a room the rule did not: taken, as a model's
    proposal. They disagree: the rule's proposal is taken back and a person is asked."""
    spaces: dict[str, str | None] = {}
    notes: dict[str, dict] = {}
    for number, a in answers.items():
        rule = a["rule"]
        if a["kind"] == "room" and a["space"] == rule:
            notes[number] = {"conf": max(AGREE_CONF, min(CAP, a["conf"])), "method": "rule",
                             "why": f"the number is drawn outside the room; a model agrees ({a['why']})"}
        elif a["kind"] == "room" and a["conf"] >= 0.6 and not rule:
            spaces[number] = a["space"]
            notes[number] = {"conf": min(MODEL_CONF, a["conf"]), "method": "llm",
                             "why": f"a model matched the number to this room: {a['why']}"}
        elif rule and a["conf"] >= 0.6:
            spaces[number] = None
            alt = f"room {a['space']}" if a["kind"] == "room" else a["kind"].replace("_", " ")
            notes[number] = {"conf": 0.4, "method": "llm", "ask": True,
                             "why": f"the rules gave it the unnumbered room beside it; a model reads it as {alt}: {a['why']}"}
        elif a["kind"] != "room" and a["conf"] >= 0.6:
            notes[number] = {"conf": a["conf"], "method": "llm", "kind": a["kind"],
                             "why": ("no walls close it: " if a["kind"] == "open_area" else "not a room number here: ")
                                    + a["why"]}
    return spaces, notes
