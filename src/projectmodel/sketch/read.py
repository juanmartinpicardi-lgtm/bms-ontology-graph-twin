"""Read a sketch: a vision model reads the drawing, the rules check and complete it (plan-delivery D10, W6/W7).

    topo = read_sketch(image_bytes, km, router=router, store=store, project=project)
    topo["units"]    [{tag, class, kind, region [x0,y0,x1,y1] 0..1, confidence, method, why, words, attrs}]
    topo["links"]    [{src, rel, dst, medium, style, region, confidence, method, why}]
    topo["problems"] what keeps it from being a working system (checks.py), each with the pieces that would fix it
    topo["read"]     the model, its cost and latency, the call ids in llm_calls, what the rules changed

1. The model (job `sketch_read`, prompt ai/prompts/sketch_read.md) gets the image and a short list of candidate classes
   from the knowledge model (name_rules/sketch.yaml `candidates`), never the whole Brick list. It answers with refs,
   tags, classes, boxes and links; every call is logged in llm_calls (ai/calls.py).
2. The rules (rules.py) settle what they can: one spelling per tag, a class from the tag's prefix, the medium of
   each line from the words along it or the legend entry of its style, a pump's class from its medium, and a link's
   relation and direction from the classes at its ends.
3. The checks (checks.py) ask whether it is a working system.
"""
from __future__ import annotations

import base64
import hashlib
import io
import json

from . import checks
from .rules import CONTROLLERS, NETWORKS, RELS, SYSTEMS, SketchRules, kind_of, normal

MAX_PX = 1600  # the long side sent to the model

_BOX = {"type": ["array", "null"], "items": {"type": "number"}, "minItems": 4, "maxItems": 4}
_STYLE = {"type": "string", "enum": ["solid", "dashed", "dotted", "dashdot", "other"]}


def _obj(props: dict) -> dict:
    return {"type": "object", "properties": props, "required": list(props), "additionalProperties": False}


SCHEMA = _obj({
    "kind": {"type": "string", "enum": ["hand_sketch", "single_line", "riser", "other"]},
    "title": {"type": "string"},
    "legend": {"type": "array", "items": _obj({"style": _STYLE, "label": {"type": "string"}})},
    "notes": {"type": "array", "items": {"type": "string"}},
    "units": {"type": "array", "items": _obj({
        "ref": {"type": "string", "description": "U1, U2..."},
        "tag": {"type": "string", "description": "As written on the drawing."},
        "words": {"type": "string", "description": "Other words written with it, or \"\"."},
        "class": {"type": ["string", "null"], "description": "One of the candidate classes, or null."},
        "box": _BOX,
        "confidence": {"type": "number"},
    })},
    "links": {"type": "array", "items": _obj({
        "src": {"type": "string", "description": "A unit ref."},
        "rel": {"type": "string", "enum": list(RELS)},
        "dst": {"type": "string", "description": "A unit ref."},
        "style": _STYLE,
        "label": {"type": "string"},
        "box": _BOX,
        "confidence": {"type": "number"},
        "why": {"type": "string"},
    })},
})


def check(out: dict, values: dict) -> str | None:
    """A reading that names refs it never listed (beyond a stray one) or has confidences outside 0..1 fails and goes
    to the next model in the chain."""
    refs = {u["ref"] for u in out["units"]}
    bad = [x for ln in out["links"] for x in (ln["src"], ln["dst"]) if x not in refs]
    if out["links"] and len(bad) > max(1, 0.1 * 2 * len(out["links"])):
        return f"{len(bad)} link ends are not unit refs (e.g. {bad[:3]})"
    if any(not 0 <= x["confidence"] <= 1 for x in [*out["units"], *out["links"]]):
        return "confidence must be between 0 and 1"
    return None


# the image ---------------------------------------------------------------------------------------------------------

def image_block(data: bytes) -> tuple[dict, dict]:
    """The image as the model gets it (long side at most MAX_PX, PNG or JPEG) and its size and hash."""
    from PIL import Image, ImageOps
    img = ImageOps.exif_transpose(Image.open(io.BytesIO(data)))  # a phone photo keeps its orientation
    w, h = img.size
    if max(w, h) > MAX_PX:
        k = MAX_PX / max(w, h)
        img = img.resize((round(w * k), round(h * k)), Image.LANCZOS)
    buf = io.BytesIO()
    photo = img.mode not in ("1", "L", "P") and len(img.getcolors(1 << 16) or ()) == 0
    if photo:
        img.convert("RGB").save(buf, "JPEG", quality=88)
        mime = "image/jpeg"
    else:
        img.convert("RGB").save(buf, "PNG", optimize=True)
        mime = "image/png"
    raw = buf.getvalue()
    return ({"type": "image", "source": {"type": "base64", "media_type": mime,
                                         "data": base64.b64encode(raw).decode("ascii")}},
            {"width": w, "height": h, "sent": list(img.size), "sha": hashlib.sha256(data).hexdigest()[:16]})


def prompt_values(rules: SketchRules, km, hint: str = "") -> dict:
    cands = [c for c in rules.candidates if c in km.classes]
    return {"candidates": "\n".join(f"- {c}" for c in cands), "candidate_list": cands,
            "hint": f" ({hint})" if hint else ""}


def ask(data: bytes, km, *, router=None, store=None, project: str = "", model: str | None = None,
        hint: str = "") -> dict:
    """The model's reading of the image, as the job answered it, with the model, cost and call ids."""
    from ..ai.jobs import run_job
    rules = SketchRules.load()
    block, meta = image_block(data)
    values = prompt_values(rules, km, hint)
    res = run_job("sketch_read", values, router=router, store=store, project=project, model=model,
                  user_content=[block])
    return {"answer": res.output, "model": res.model, "cost_usd": round(res.cost_usd, 5),
            "latency_s": round(res.latency_s, 2), "attempts": res.attempts, "image": meta}


# the rules on the reading -----------------------------------------------------------------------------------------

def _region(box) -> list[float] | None:
    if not box or len(box) != 4:
        return None
    x0, y0, x1, y1 = (max(0.0, min(1000.0, float(v))) / 1000 for v in box)
    if x1 < x0:
        x0, x1 = x1, x0
    if y1 < y0:
        y0, y1 = y1, y0
    return [round(x0, 4), round(y0, 4), round(x1, 4), round(y1, 4)]


def _inside(a, b) -> bool:
    """Region a inside region b (with a little slack)."""
    return bool(a and b) and a[0] >= b[0] - 0.01 and a[1] >= b[1] - 0.01 and a[2] <= b[2] + 0.01 and a[3] <= b[3] + 0.01


STRONG_ENDS = {"Cooling_Tower": "cw", "Condenser_Water_Pump": "cw", "Condenser_Water_System": "cw", "Boiler": "hw",
               "Hot_Water_Pump": "hw", "Unit_Heater": "hw", "Hot_Water_System": "hw"}


def _strong_medium(a: str | None, b: str | None) -> str | None:
    """The medium a unit at one end settles on its own (a tower's lines are condenser water)."""
    return STRONG_ENDS.get(a or "") or STRONG_ENDS.get(b or "")


def _medium_by_ends(a: str | None, b: str | None) -> str | None:
    ends = {a, b}
    if ends & {"Cooling_Tower", "Condenser_Water_Pump", "Condenser_Water_System"}:
        return "cw"
    if ends & {"Boiler", "Hot_Water_Pump", "Unit_Heater", "Hot_Water_System"}:
        return "hw"
    if ends & {"Chilled_Water_Pump", "Chilled_Water_System"}:
        return "chw"
    if ends & {"VAV", "RVAV", "Supply_Fan", "Return_Fan", "Exhaust_Fan"}:
        return "air"
    if "Chiller" in ends:
        return "chw"
    return None


def topology(answer: dict, km, rules: SketchRules | None = None) -> dict:
    """The model's answer with the rules applied (module docstring). Pure: no model, no store."""
    rules = rules or SketchRules.load()
    notes = list(answer.get("notes") or [])
    changed: list[str] = []
    units: dict[str, dict] = {}
    ref_tag: dict[str, str] = {}
    for u in answer.get("units") or []:
        tag = normal(u.get("tag") or "")
        if not tag:
            changed.append(f"dropped unit {u.get('ref')}: no tag")
            continue
        ref_tag[u["ref"]] = tag
        region = _region(u.get("box"))
        if tag in units:  # the same tag twice: one unit
            have = units[tag]
            have["confidence"] = max(have["confidence"], float(u["confidence"]))
            have["words"] = " ".join(x for x in (have["words"], u.get("words") or "") if x)
            changed.append(f"merged a second {tag}")
            continue
        mc = u.get("class") if u.get("class") in km.classes else None
        if u.get("class") and not mc:
            changed.append(f"{tag}: {u['class']} is not a class in the knowledge model")
        units[tag] = {"tag": tag, "written": u.get("tag"), "model_class": mc, "class": mc, "words": u.get("words") or "",
                      "region": region, "confidence": round(float(u["confidence"]), 3), "method": "llm", "why": "",
                      "attrs": {}}

    legend = {}
    for e in answer.get("legend") or []:
        if (m := rules.medium_of(e.get("label"))) and e.get("style") not in legend:
            legend[e["style"]] = m

    links: list[dict] = []
    for ln in answer.get("links") or []:
        s, d = ref_tag.get(ln["src"]), ref_tag.get(ln["dst"])
        if not s or not d:
            changed.append(f"dropped a link from {ln['src']} to {ln['dst']}: not a unit on the drawing")
            continue
        if s == d:
            continue
        medium, how = rules.medium_of(ln.get("label")), "words along the line"
        if not medium and ln.get("style") in legend:
            medium, how = legend[ln["style"]], f"legend: {ln['style']} lines"
        links.append({"src": s, "rel": ln["rel"], "dst": d, "medium": medium, "medium_from": how if medium else "",
                      "style": ln.get("style"), "label": ln.get("label") or "", "region": _region(ln.get("box")),
                      "confidence": round(float(ln["confidence"]), 3), "method": "llm", "why": ln.get("why") or ""})

    # classes: the tag's prefix first (no medium yet), then the medium settles the ambiguous pumps
    def settle(u: dict, medium: str | None = None) -> None:
        rc, why = rules.tag_class(u["tag"], medium)
        mc = u["model_class"]
        if rc and rc in km.classes:
            if mc and mc != rc and km.is_a(mc, rc) and not why.endswith("decides)"):
                u["class"], u["method"], u["why"] = mc, "llm", f"the model's {mc} is a kind of {rc} ({why})"
            elif mc and mc != rc and km.is_a(mc, rc):  # ambiguous prefix: keep the model's more specific pump
                u["class"], u["method"], u["why"] = mc, "llm", f"{why}; the model read {mc}"
            else:
                if mc and mc != rc:
                    changed.append(f"{u['tag']}: {mc} -> {rc} ({why})")
                u["class"], u["method"], u["why"] = rc, "rule", why
                u["confidence"] = round(1 - (1 - u["confidence"]) * 0.1, 3) if mc == rc else max(0.85, u["confidence"])
        elif mc:
            u["why"] = "the model's reading of the symbol and words"

    for u in units.values():
        settle(u)
    for ln in links:  # the units at their ends: a tower's or a boiler's lines first, then lines with no medium yet
        if ln["rel"] != "feeds":
            continue
        strong = _strong_medium(units[ln["src"]]["class"], units[ln["dst"]]["class"])
        if strong and strong != ln["medium"]:
            if ln["medium"]:
                changed.append(f"{ln['src']} to {ln['dst']}: {ln['medium']} -> {strong} (the units it joins)")
            ln["medium"], ln["medium_from"] = strong, "the units it joins"
        if not ln["medium"]:
            ln["medium"] = _medium_by_ends(units[ln["src"]]["class"], units[ln["dst"]]["class"])
            ln["medium_from"] = "the units it joins" if ln["medium"] else ""
    for u in units.values():  # pumps: the medium they move
        cls = u["class"]
        if cls and (cls == "Pump" or (rules.prefix(u["tag"]) and not isinstance(rules.prefix(u["tag"])[1], str))):
            media = [ln["medium"] for ln in links if ln["rel"] == "feeds" and u["tag"] in (ln["src"], ln["dst"])
                     and ln["medium"]]
            if media:
                m = max(set(media), key=media.count)
                before = u["class"]
                settle(u, m)
                if u["class"] == "Pump" and m in rules.pumps:
                    u["class"], u["method"], u["why"] = rules.pumps[m], "rule", f"a pump on {m} lines"
                if u["class"] != before:
                    changed.append(f"{u['tag']}: {before} -> {u['class']} (on {m} lines)")
    for u in units.values():
        if rules.has_words(u["words"], "air_cooled"):
            u["attrs"]["air_cooled"] = True
        if rules.has_words(u["words"], "water_cooled"):
            u["attrs"]["water_cooled"] = True
        u["kind"] = kind_of(u["class"])

    # links: the relation and direction the classes allow
    out, seen = [], set()
    for ln in links:
        a, b = units[ln["src"]], units[ln["dst"]]
        ca, cb = a["class"], b["class"]
        rel, src, dst = ln["rel"], ln["src"], ln["dst"]
        if ca in NETWORKS and cb in CONTROLLERS:
            rel, src, dst = "isOnNetwork", dst, src
        elif ca in CONTROLLERS and cb in NETWORKS:
            rel = "isOnNetwork"
        elif ca in CONTROLLERS and cb not in CONTROLLERS + NETWORKS:
            rel = "controls"
        elif cb in CONTROLLERS and ca not in CONTROLLERS + NETWORKS:
            rel, src, dst = "controls", dst, src
        elif rel == "hasPart":
            if _inside(units[src]["region"], units[dst]["region"]) or (cb in SYSTEMS and ca not in SYSTEMS):
                src, dst = dst, src
        elif rel in ("isOnNetwork", "controls"):
            changed.append(f"dropped {src} {rel} {dst}: {ca} and {cb} cannot have it")
            continue
        if (cb in SYSTEMS or ca in SYSTEMS) and rel == "feeds":
            changed.append(f"dropped {src} feeds {dst}: a system boundary does not carry flow")
            continue
        if (rel, src, dst) != (ln["rel"], ln["src"], ln["dst"]):
            changed.append(f"{ln['src']} {ln['rel']} {ln['dst']} -> {src} {rel} {dst} (the classes at its ends)")
            ln = {**ln, "method": "rule", "why": (ln["why"] + " " if ln["why"] else "") + "relation from the classes"}
        key = (src, rel, dst)
        if key in seen:
            continue
        seen.add(key)
        out.append({**ln, "src": src, "rel": rel, "dst": dst})

    topo = {"kind": answer.get("kind") or "other", "title": answer.get("title") or "", "notes": notes,
            "legend": [{**e, "medium": rules.medium_of(e.get("label"))} for e in answer.get("legend") or []],
            "units": list(units.values()), "links": out, "rules_changed": changed}
    if any(rules.has_words(n, "air_cooled") for n in notes):
        for u in topo["units"]:
            if u["class"] == "Chiller" and not u["attrs"].get("water_cooled"):
                u["attrs"].setdefault("air_cooled", True)
    topo["problems"] = checks.problems(topo, km)
    return topo


def read_sketch(data: bytes, km, *, router=None, store=None, project: str = "", model: str | None = None,
                hint: str = "") -> dict:
    """The model's reading of a sketch with the rules and checks applied (module docstring)."""
    a = ask(data, km, router=router, store=store, project=project, model=model, hint=hint)
    topo = topology(a["answer"], km)
    topo["read"] = {k: a[k] for k in ("model", "cost_usd", "latency_s", "attempts", "image")}
    topo["answer"] = a["answer"]
    return topo


def dumps(x) -> str:
    return json.dumps(x, ensure_ascii=False, default=str)
