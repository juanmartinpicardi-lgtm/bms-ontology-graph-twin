"""A realistic picture for every library item (entries and controller profiles): an illustration, never evidence.

Nano Banana 3 (`ai/images.py`) draws each item as a studio product picture on a transparent background. For a named
make and model it may look the product up first (web and image search), so the picture has that product's form. A
second model then checks the picture (job `library_picture_check`): no logo, brand or readable text, the right kind
of equipment, one product on an empty background. A picture that fails is drawn again with the reason, up to three
times; one that never passes is kept only if it has no text, and is marked as not checked.

What the library keeps, in git:
    library/pictures/<key>.webp     640 px on the long side, transparent; key is the entry id, or `c--<id>` for a
                                    controller profile
    library/pictures/pictures.yaml  per key: the subject drawn, whether search was used, the model, the date, the
                                    cost, and the check's answer (method `llm`). A person who replaces a picture
                                    leaves method `human`.

Decision of 28 Nov (evidence order): a picture is the last kind of evidence there is, below a nameplate photo. These
pictures are not evidence of anything: the page marks every one as an illustration.

    item_of_entry(entry) / item_of_controller(profile)   what to draw
    prompt_for(item)                                      the drawing prompt
    make(item, router=, store=)                           draw, check, keep; returns the index row
    index(root) / picture_path(key, root)                 what is kept
"""
from __future__ import annotations

import base64
import io
import threading
import time
from pathlib import Path

import yaml
from PIL import Image

from .catalog import LIBRARY_DIR

PICTURES = "pictures"
INDEX = "pictures.yaml"
SIZE = 640
TRIES = 3
_LOCK = threading.Lock()  # pictures are drawn in parallel; the index is written one at a time

# What each family looks like, so the drawing and the check agree on the kind of equipment. The model may refine the
# form from the make and model; it never changes the kind.
LOOK = {
    "ahu": "an indoor air handling unit: a long sheet-metal cabinet in sections (dampers, filters, coils, supply fan) "
           "with hinged access doors and duct connections",
    "rtu": "a packaged rooftop unit: a weatherproof cabinet on a roof curb with condenser coils, fans on top and "
           "service panels",
    "vav": "a VAV terminal box: a sheet-metal box with a round inlet holding a damper and airflow sensor, a "
           "rectangular outlet and a small controller enclosure on the side",
    "rvav": "a VAV terminal box with a hot-water reheat coil on its outlet",
    "fcu": "a fan coil unit: a compact cabinet with a fan, a coil, a drain pan and pipe connections",
    "chiller": "a chiller: a large packaged machine with compressors and heat exchangers; air-cooled ones have "
               "condenser coils and fans on top",
    "boiler": "a commercial boiler: a floor-standing cabinet with a flue connection and water connections",
    "pump": "a hydronic pump with its motor: an inline circulator, an inline pump or an end-suction pump on a base",
    "hydronic_specialty": "a hydronic specialty in a pipe system: an air and dirt separator, an expansion tank, a "
                          "chemical pot feeder or a similar vessel with pipe connections",
    "coil": "an HVAC water coil: aluminium fins on copper tubes in a steel casing, with supply and return headers",
    "exhaust_fan": "an exhaust fan: a roof-mounted, inline or utility fan with its motor",
    "unit_heater": "a unit heater: a compact heater with a fan and louvres, hung from a ceiling or wall",
    "split_system": "a split-system unit: an outdoor condensing unit or an indoor fan coil (wall, ceiling or ducted), "
                    "as the model is",
    "fume_hood": "an exhaust capture device: a laboratory fume hood, or for vehicle exhaust a hose reel or drop with "
                 "its nozzle, as the model is",
    "lab_valve": "a laboratory venturi air valve: a round sheet-metal valve body with an inner cone and a mounted "
                 "actuator",
    "humidifier": "a humidifier: a wall-mounted steam humidifier cabinet with its steam hose connections",
    "cooling_tower": "a cooling tower: a boxy tower with louvres on the sides and a fan stack on top",
    "heat_exchanger": "a plate heat exchanger: a frame holding a pack of plates, with four pipe connections",
    "vfd": "a variable frequency drive: a wall-mounted electrical enclosure with a keypad",
    "water_treatment": "a water treatment station: a chemical feed pump, a controller and a pot feeder on a panel",
    "meter": "a flow or energy meter installed on a pipe, with its transmitter",
}
ROLE_LOOK = {
    "supervisory": "a supervisory building controller: a small DIN-rail controller housing with network ports and "
                   "status lights",
    "field": "a building automation field controller: a DIN-rail or panel-mounted plastic housing with terminal "
             "blocks along the edges and status lights",
    "io_module": "a building automation I/O expansion module: a DIN-rail plastic housing with rows of terminal blocks",
}
STYLE = ("Studio product photograph: three-quarter view from slightly above, soft even light, realistic materials and "
         "proportions, the whole product in frame, isolated on a transparent background, no floor, no shadow, no "
         "scene. No logos, no brand names, no model numbers, no labels with legible text: every plate and sticker "
         "blank.")


def key_of(kind: str, item_id: str) -> str:
    return f"c--{item_id}" if kind == "controller" else item_id


def _dir(root: Path) -> Path:
    return Path(root) / PICTURES


_cache: dict[str, tuple[int, dict]] = {}


def index(root: Path = LIBRARY_DIR) -> dict[str, dict]:
    """Every kept picture's row, by key (read again only when the file changes)."""
    f = _dir(root) / INDEX
    if not f.exists():
        return {}
    stamp = f.stat().st_mtime_ns
    hit = _cache.get(str(f))
    if hit and hit[0] == stamp:
        return dict(hit[1])
    rows = yaml.safe_load(f.read_text()) or {}
    _cache[str(f)] = (stamp, rows)
    return dict(rows)


def picture_path(key: str, root: Path = LIBRARY_DIR) -> Path | None:
    f = _dir(root) / f"{key}.webp"
    return f if f.exists() and "/" not in key and ".." not in key else None


def item_of_entry(e) -> dict:
    confirmed = e.kind == "model" and not e.id.endswith("model-to-confirm")
    return {"key": key_of(e.kind, e.id), "kind": e.kind, "family": e.family, "manufacturer": e.manufacturer or "",
            "model": e.model_family or "", "codes": list(e.model_codes or []), "variant": dict(e.variant or {}),
            "confirmed": confirmed}


def item_of_controller(p) -> dict:
    return {"key": key_of("controller", p.id), "kind": "controller", "family": p.role, "manufacturer": p.manufacturer,
            "model": p.model, "codes": [], "variant": {}, "confirmed": True}


def look_of(item: dict) -> str:
    if item["kind"] == "controller":
        return ROLE_LOOK.get(item["family"], "a building automation controller")
    return LOOK.get(item["family"], item["family"].replace("_", " "))


def subject_of(item: dict) -> str:
    """What the picture shows, in words a person reads under it."""
    kind = item["family"].replace("_", " ")
    if item["kind"] == "representative":
        return f"a typical {kind}"
    if not item["confirmed"]:
        return f"a typical {kind} of the kind {item['manufacturer']} makes (model not confirmed)"
    name = item["model"] if item["manufacturer"].lower() in item["model"].lower() else f"{item['manufacturer']} {item['model']}"
    codes = [c for c in item["codes"] if c.replace("*", "") and c.replace("*", "") not in name]
    return name + (f" ({', '.join(codes)})" if codes else "")


def searched(item: dict) -> bool:
    """Look the product up only when there is a real make and model to look up."""
    return item["kind"] in ("model", "controller") and item["confirmed"] and bool(item["manufacturer"])


def prompt_for(item: dict, fix: str = "") -> str:
    opts = ", ".join(k.replace("_", " ") for k, v in item["variant"].items() if v is True)
    if searched(item):
        what = (f"{subject_of(item)}, which is {look_of(item)}. Look up what this exact product looks like and draw "
                f"its real form, configuration and proportions.")
    else:
        what = f"{subject_of(item)}: {look_of(item)}. A generic, typical example."
    return " ".join(x for x in (what, f"Options: {opts}." if opts else "", STYLE,
                                f"The last picture was refused: {fix}. Avoid that." if fix else "") if x)


def _on_grey(png: bytes) -> dict:
    """The picture flattened on mid grey (a transparent background reads as black to some models), as an image block."""
    im = Image.open(io.BytesIO(png)).convert("RGBA")
    bg = Image.new("RGBA", im.size, (128, 128, 128, 255))
    bg.alpha_composite(im)
    buf = io.BytesIO()
    bg.convert("RGB").save(buf, "JPEG", quality=90)
    return {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                        "data": base64.b64encode(buf.getvalue()).decode("ascii")}}


def problem_of(check: dict) -> str:
    out = []
    if check.get("logo_or_text"):
        out.append(f"it shows text or a logo ({check.get('text_seen') or 'unnamed'})")
    if not check.get("shows_expected", True):
        out.append(f"it does not show the right kind of equipment ({check.get('why', '')})")
    if not check.get("single_object", True):
        out.append("it is not one product on an empty background")
    return "; ".join(out)


def _webp(png: bytes) -> bytes:
    im = Image.open(io.BytesIO(png)).convert("RGBA")
    bbox = im.getchannel("A").point(lambda a: 255 if a > 8 else 0).getbbox()
    if bbox:  # trim the empty margin, keep a little air
        pad = round(max(im.size) * 0.03)
        im = im.crop((max(0, bbox[0] - pad), max(0, bbox[1] - pad), min(im.width, bbox[2] + pad),
                      min(im.height, bbox[3] + pad)))
    im.thumbnail((SIZE, SIZE), Image.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, "WEBP", quality=86, method=6)
    return buf.getvalue()


def make(item: dict, *, router=None, store=None, root: Path = LIBRARY_DIR, draw=None, check=None) -> dict:
    """Draw the item, check it, keep the first picture that passes (or the best clean one). Returns its index row.
    `draw(prompt, search) -> ImageResult` and `check(png, values) -> (answer, model, cost)` stand in for the models in
    tests."""
    from ..ai import images
    from ..ai.jobs import run_job

    def _draw(prompt: str, search: bool):
        return images.interaction(prompt, aspect="4:3", background="transparent", search=search,
                                  job="library_picture", store=store, project="library")

    def _check(png: bytes, values: dict):
        res = run_job("library_picture_check", values, router=router, store=store, project="library",
                      user_content=[_on_grey(png)])
        return res.output, res.model, res.cost_usd

    draw, check = draw or _draw, check or _check
    values = {"subject": subject_of(item), "kind": item["family"].replace("_", " "), "look": look_of(item)}
    tries, fix, best, spent = [], "", None, 0.0
    for n in range(1, TRIES + 1):
        prompt = prompt_for(item, fix)
        res = draw(prompt, searched(item))
        spent += res.cost_usd
        answer, model, cost = check(res.images[0], values)
        spent += cost
        problem = problem_of(answer)
        tries.append({"try": n, "problem": problem or None, "seen": answer.get("why", "")})
        if not problem:
            best = (res, answer, model, True)
            break
        if not answer.get("logo_or_text") and best is None:
            best = (res, answer, model, False)   # wrong in some other way but clean: kept if nothing passes
        fix = problem
    if best is None:
        raise RuntimeError(f"{item['key']}: no clean picture in {TRIES} tries ({tries[-1]['problem']})")
    res, answer, model, passed = best
    d = _dir(root)
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{item['key']}.webp").write_bytes(_webp(res.images[0]))
    row = {"subject": values["subject"], "kind": values["kind"], "method": "llm", "illustration": True,
           "drawn_by": images.MODEL_ID, "searched": searched(item), "checked_by": model, "checked": passed,
           "check": {k: answer.get(k) for k in ("logo_or_text", "shows_expected", "single_object", "why")},
           "tries": len(tries), "cost_usd": round(spent, 4), "made": time.strftime("%Y-%m-%d")}
    save(item["key"], row, root)
    return row


def save(key: str, row: dict, root: Path = LIBRARY_DIR) -> None:
    with _LOCK:
        rows = index(root)
        rows[key] = row
        _dir(root).mkdir(parents=True, exist_ok=True)
        (_dir(root) / INDEX).write_text(yaml.safe_dump(dict(sorted(rows.items())), sort_keys=False, allow_unicode=True,
                                                       width=120))
