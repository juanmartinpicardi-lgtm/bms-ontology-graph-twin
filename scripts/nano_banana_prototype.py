"""Prototype: what Nano Banana 3 does for this app (11 Dec 2026). Writes reports/nano-banana-3/.

    .venv/bin/python scripts/nano_banana_prototype.py            # all four parts
    .venv/bin/python scripts/nano_banana_prototype.py --only scans,masks

Four parts, each scored where a score is possible:
  scans    CAD plan tiles from the dev sets made to look scanned. The walls are known from the PDF's own lines, so
           we measure how far the model moved them (it redraws every pixel) and how much ink it added.
  masks    the model asked for a wall mask from each scanned tile (and from the clean tile), scored against the
           known walls: precision and recall within a tolerance.
  library  generic, unbranded equipment pictures on a transparent background, for the equipment library.
  explain  explainer drawings in the app's colours, and one layered SVG.

Dev sets only (msu_mbb and Troop D). Never run on liberty_boe (held out). Every call is logged in llm_calls.
"""
from __future__ import annotations

import argparse
import io
import json
import math
import sys
import threading
import time
import traceback
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pypdfium2 as pdfium
from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from floor_model import floors_of  # noqa: E402
from projectmodel.ai import images  # noqa: E402
from projectmodel.db.store import Store  # noqa: E402
from projectmodel.intake import floor_model, pdfdoc  # noqa: E402

OUT = ROOT / "reports" / "nano-banana-3"
PROJECT = "nano-banana-prototype"
W, H = 1536, 1024          # every plan tile, 3:2
TILE_PT = (900.0, 600.0)   # tile size on the sheet, PDF points

PLANS = [
    ("msu_l1", "MSU Molecular Bioscience, level 1 (M201)",
     ROOT / "data/intake/msu-molecular-bioscience-building/uploads/plans/MSU_floor_plans_M201-M203.pdf", 0),
    ("troopd_l1", "Troop D Crime Lab, level 1 (M-101)",
     ROOT / "data/intake/troop-d-crime-lab/uploads/plans/1_floor_plans.pdf", 0),
]

SCAN_STYLES = {
    "photocopy": ("Make this exact drawing look like a sheet that was photocopied and then scanned in an office: grey "
                  "toner speckle, slightly uneven exposure, a darker band along the top edge from the scanner lid, "
                  "a faint coffee ring in an empty area, lines a little thicker and broken in places. "
                  "Keep every drawn line, letter and number exactly where it is: no rotation, no crop, no zoom, no "
                  "new drawing content. Same framing as the input."),
    "blueprint": ("Make this exact drawing look like an old diazo blueprint print that was scanned: blue-white paper "
                  "yellowed at the edges, faded uneven blue lines, two fold creases, a round red 'APPROVED' stamp in "
                  "one corner and a few hand-written red pencil notes in empty space. Keep every drawn line, letter "
                  "and number exactly where it is: no rotation, no crop, no zoom. Same framing as the input."),
}

MASK_PROMPT = ("This is an architectural floor plan. Return a segmentation mask of the same size and framing: every "
               "wall pure white (both faces of each wall, the wall's full length, including short wall stubs), "
               "everything else pure black: text, numbers, dimensions, doors and door swings, windows, furniture, "
               "ducts, pipes, grid lines, stamps, hand-written notes and the paper itself. No grey, no outlines, "
               "no labels. Do not move, scale or rotate anything.")

LIBRARY = {
    "ahu": "air handling unit (packaged indoor AHU with access doors, filter section and supply fan section)",
    "vav": "VAV terminal box with hot-water reheat coil, round inlet, rectangular outlet and a small controller enclosure",
    "fcu": "horizontal ceiling-concealed fan coil unit with exposed piping connections and a condensate pan",
    "chiller": "air-cooled scroll chiller with V-shaped condenser coils and fans on top",
    "boiler": "commercial condensing gas boiler, floor-standing cabinet with flue connection on top",
    "pump": "end-suction centrifugal pump on a base plate with a coupled electric motor",
}
LIBRARY_PROMPT = ("Studio product picture of a generic, unbranded {what}, three-quarter view from slightly above, "
                  "neutral light-grey painted metal, realistic proportions, soft even studio light, isolated object, "
                  "no floor, no shadow, no logos, no brand names, no text, no labels.")

EXPLAIN = {
    "fpvav": ("16:9", "Clean technical explainer diagram on a flat #202020 background, thin #7cc1fa outlines, labels in "
              "#f0f0f0 in a geometric sans-serif (like Roobert), no shadows, no gradients, square corners. Title: "
              "'Series fan-powered VAV box'. Show a cut-away box: primary air inlet with damper and airflow sensor on "
              "the left, plenum air inlet with filter at the back, a small fan, a hot-water reheat coil, discharge "
              "to the room on the right. Arrows for primary air (light blue), plenum air (grey) and supply air "
              "(white). Label each part once. Under it, one line: 'The fan runs whenever the zone is occupied; the "
              "damper sets how much primary air mixes in.'"),
    "chw_plant": ("16:9", "Clean schematic on a flat #202020 background, thin #7cc1fa lines, labels in #f0f0f0 in a "
                  "geometric sans-serif, no shadows, square corners. Title: 'Primary-secondary chilled water plant'. "
                  "Two chillers each with its own primary pump, a decoupler bypass, two secondary pumps with VFDs, "
                  "a differential pressure sensor at the far end of the loop, and three air handler coils with "
                  "two-way valves. Supply lines light blue, return lines grey, flow arrows. Label each item once, "
                  "use standard abbreviations (CH-1, P-1, DP)."),
}


class Calls:
    """Collects the llm_calls rows from worker threads; the main thread writes them (SQLite stays on one thread)."""

    def __init__(self):
        self.rows, self.lock, self.next = [], threading.Lock(), 0

    def log_llm_call(self, *a, **kw) -> int:
        with self.lock:
            self.rows.append((a, kw))
            self.next += 1
            return -self.next

    def flush(self, store: Store) -> None:
        for a, kw in self.rows:
            store.log_llm_call(*a, **kw)
        self.rows.clear()


CALLS = Calls()


def png(im: Image.Image) -> bytes:
    b = io.BytesIO()
    im.save(b, "PNG")
    return b.getvalue()


def open_png(data: bytes) -> Image.Image:
    return Image.open(io.BytesIO(data))


# ------------------------------------------------------------------ plan tiles and the answer key

def best_tile(walls: list, crop: list[float]) -> tuple[float, float]:
    """The tile window inside the floor's crop with the most wall length."""
    tw, th = TILE_PT
    segs = np.array(walls, dtype=float).reshape(-1, 4)
    mx, my = (segs[:, 0] + segs[:, 2]) / 2, (segs[:, 1] + segs[:, 3]) / 2
    ln = np.hypot(segs[:, 2] - segs[:, 0], segs[:, 3] - segs[:, 1])
    best, at = -1.0, (crop[0], crop[1])
    for x in np.arange(crop[0], max(crop[0] + 1, crop[2] - tw), 75):
        for y in np.arange(crop[1], max(crop[1] + 1, crop[3] - th), 75):
            inside = (mx >= x) & (mx < x + tw) & (my >= y) & (my < y + th)
            s = float(ln[inside].sum())
            if s > best:
                best, at = s, (float(x), float(y))
    return at


def plan_tile(key: str, path: Path, page: int) -> dict:
    f, page, crop, labels = next(iter(floors_of(path, {page})))
    m = floor_model.build(path, page, crop, labels, pdfdoc.text(path, page), log=None)
    x0, y0 = best_tile(m["walls"], crop)
    s = W / TILE_PT[0]                               # pixels per PDF point
    pdf = pdfium.PdfDocument(str(path))
    full = pdf[page].render(scale=s).to_pil().convert("L")
    tile = full.crop((round(x0 * s), round(y0 * s), round(x0 * s) + W, round(y0 * s) + H))
    truth = Image.new("L", (W, H), 0)
    d = ImageDraw.Draw(truth)
    for a, b, c, e in m["walls"]:
        pts = [((a - x0) * s, (b - y0) * s), ((c - x0) * s, (e - y0) * s)]
        d.line(pts, fill=255, width=2)   # lines outside the tile are clipped by the canvas
    ppf = m["scale"]["pt_per_ft"]
    return {"key": key, "page": page, "tile_pt": [round(x0, 1), round(y0, 1), TILE_PT[0], TILE_PT[1]],
            "scale": m["scale"].get("text") or "assumed", "pt_per_ft": ppf, "px_per_pt": s,
            "inch_per_px": round(12 / (ppf * s), 3), "wall_px": int(np.count_nonzero(np.array(truth))),
            "image": tile.convert("RGB"), "truth": truth}


# ------------------------------------------------------------------ scoring

def ink(im: Image.Image) -> np.ndarray:
    """Marks on the sheet: a pixel darker than the paper around it. Mechanical sheets draw the walls light grey
    (about 200 on 255 paper) under the ductwork, so the paper level is local (white paper, blue paper, a shadow)."""
    gi = im.convert("L")
    g = np.asarray(gi, dtype=np.float32)
    paper = np.asarray(gi.filter(ImageFilter.MaxFilter(15)).filter(ImageFilter.BoxBlur(8)), dtype=np.float32)
    return g < paper - 16


def white(im: Image.Image) -> np.ndarray:
    return np.asarray(im.convert("L")) > 127


def shift(mask: np.ndarray, dx: int, dy: int) -> np.ndarray:
    out = np.zeros_like(mask)
    h, w = mask.shape
    out[max(0, dy):h + min(0, dy), max(0, dx):w + min(0, dx)] = mask[max(0, -dy):h - max(0, dy), max(0, -dx):w - max(0, dx)]
    return out


def align(moving: np.ndarray, fixed: np.ndarray, r: int = 12) -> tuple[int, int]:
    """The whole-pixel shift of `moving` that best lies on `fixed` (the model may nudge the whole picture)."""
    fixed_d = floor_model.dilate(fixed, 1)
    best, at = -1, (0, 0)
    for dx in range(-r, r + 1, 2):
        for dy in range(-r, r + 1, 2):
            s = int((shift(moving, dx, dy) & fixed_d).sum())
            if s > best:
                best, at = s, (dx, dy)
    bx, by = at
    for dx in (bx - 1, bx, bx + 1):
        for dy in (by - 1, by, by + 1):
            s = int((shift(moving, dx, dy) & fixed_d).sum())
            if s > best:
                best, at = s, (dx, dy)
    return at


def within(target: np.ndarray, probe: np.ndarray, r: int) -> float:
    """Share of `target` pixels with a `probe` pixel within r pixels."""
    n = int(target.sum())
    return float((target & floor_model.dilate(probe, r)).sum()) / n if n else 0.0


def score_scan(original: Image.Image, truth: Image.Image, out: Image.Image, inch_per_px: float) -> dict:
    o_ink, t = ink(original), np.asarray(truth) > 0
    s_ink = ink(out)
    dx, dy = align(s_ink, o_ink)
    s_ink = shift(s_ink, dx, dy)
    radii = [1, 2, 3, 5, 8]
    walls = {r: round(within(t, s_ink, r), 3) for r in radii}
    lines = {r: round(within(o_ink, s_ink, r), 3) for r in radii}
    added = round(1 - within(s_ink, o_ink, 3), 3)
    return {"shift_px": [dx, dy], "walls_within": walls, "lines_within": lines, "added_ink": added,
            "radii_inches": {r: round(r * inch_per_px, 1) for r in radii}}


def score_mask(truth: Image.Image, mask: Image.Image, original: Image.Image) -> dict:
    t = np.asarray(truth) > 0
    m = white(mask)
    if m.mean() > 0.5:                     # answered black walls on white
        m = ~m
    dx, dy = align(m, t)
    m = shift(m, dx, dy)
    out = {"shift_px": [dx, dy], "white_share": round(float(m.mean()), 3)}
    for r in (2, 4, 8):
        rec, prec = within(t, m, r), within(m, t, r)
        f1 = 2 * rec * prec / (rec + prec) if rec + prec else 0.0
        out[f"r{r}"] = {"recall": round(rec, 3), "precision": round(prec, 3), "f1": round(f1, 3)}
    return out


def overlay(original: Image.Image, truth: Image.Image, other: np.ndarray, shift_px, sheet: np.ndarray | None = None
            ) -> Image.Image:
    """The model's marks on a pale copy of the sheet. Grey: its marks that lie on the original's ink. Orange: its marks
    that are not on the original (stains, stamps, notes, lines it drew). Green: a known wall it marked. Blue: a known
    wall with none of its marks nearby. `sheet`: the original's ink; without it every mark off a wall is orange."""
    base = original.convert("L").point(lambda v: 225 + v // 10).convert("RGB")
    arr = np.array(base)
    other = shift(other, *shift_px)
    t = np.asarray(truth) > 0
    on_sheet = other & floor_model.dilate(sheet, 3) if sheet is not None else np.zeros_like(other)
    arr[on_sheet] = (150, 150, 150)
    arr[other & ~on_sheet] = (218, 138, 57)
    near = floor_model.dilate(other, 2)
    arr[t & ~near] = (40, 120, 220)
    arr[t & near] = (20, 150, 90)
    return Image.fromarray(arr)


def rescore() -> None:
    """Score again from the pictures already saved (no model calls): after a change to the scoring or the check images."""
    R = json.loads((OUT / "results.json").read_text())
    for k, p in R.get("plans", {}).items():
        clean = Image.open(OUT / f"plan_{k}_clean.png").convert("RGB")
        truth = Image.open(OUT / f"plan_{k}_walls.png").convert("L")
        sheet = ink(clean)
        for row in p.get("scans", []):
            f = OUT / f"scan_{k}_{row['style']}.png"
            if "error" in row or not f.exists():
                continue
            im = Image.open(f).convert("RGB")
            row["score"] = score_scan(clean, truth, im, p["inch_per_px"])
            overlay(clean, truth, ink(im), row["score"]["shift_px"], sheet).save(OUT / f"scan_{k}_{row['style']}_check.png")
        for row in p.get("masks", []):
            f = OUT / f"mask_{k}_{row['from']}.png"
            if "error" in row or not f.exists():
                continue
            m = Image.open(f).convert("RGB")
            row["score"] = score_mask(truth, m, clean)
            mm = white(m)
            if mm.mean() > 0.5:
                mm = ~mm
            overlay(clean, truth, mm, row["score"]["shift_px"]).save(OUT / f"mask_{k}_{row['from']}_check.png")
    (OUT / "results.json").write_text(json.dumps(R, indent=1, default=str))


# ------------------------------------------------------------------ the four parts

def run(job: str, fn, *a, **kw):
    t0 = time.perf_counter()
    try:
        return {"ok": True, "res": fn(*a, job=job, store=CALLS, project=PROJECT, **kw)}
    except Exception as e:  # noqa: BLE001 - a failed call is a result too
        return {"ok": False, "error": f"{type(e).__name__}: {e}"[:600], "latency_s": round(time.perf_counter() - t0, 1),
                "trace": traceback.format_exc(limit=2)[-600:]}


def to_size(data: bytes, size=(W, H)) -> Image.Image:
    im = open_png(data).convert("RGB")
    return im if im.size == size else im.resize(size, Image.LANCZOS)


def part_scans_and_masks(pool: ThreadPoolExecutor, do_masks: bool) -> dict:
    out = {}
    tiles = {}
    for key, label, path, page in PLANS:
        t = plan_tile(key, path, page)
        t["label"] = label
        t["image"].save(OUT / f"plan_{key}_clean.png")
        t["truth"].save(OUT / f"plan_{key}_walls.png")
        tiles[key] = t
    jobs = {(k, st): pool.submit(run, "nb_scan", images.generate, prompt, [png(t["image"])], aspect="3:2", size="2K")
            for k, t in tiles.items() for st, prompt in SCAN_STYLES.items()}
    clean_masks = {k: pool.submit(run, "nb_mask", images.generate, MASK_PROMPT, [png(t["image"])], aspect="3:2",
                                  size="2K") for k, t in tiles.items()} if do_masks else {}
    scan_masks = {}
    for (k, st), fut in jobs.items():
        t, r = tiles[k], fut.result()
        row = {"style": st}
        if r["ok"]:
            res = r["res"]
            im = to_size(res.images[0])
            im.save(OUT / f"scan_{k}_{st}.png")
            row |= {"cost_usd": res.cost_usd, "latency_s": res.latency_s, "native_size": list(open_png(res.images[0]).size)}
            row["score"] = score_scan(t["image"], t["truth"], im, t["inch_per_px"])
            overlay(t["image"], t["truth"], ink(im), row["score"]["shift_px"], ink(t["image"])).save(OUT / f"scan_{k}_{st}_check.png")
            # the deliberate warp is ours, not the model's: a known transform keeps the answer key exact
            ang = 1.2 if st == "photocopy" else -0.8
            im.rotate(ang, resample=Image.BICUBIC, fillcolor=(235, 235, 230)).save(OUT / f"scan_{k}_{st}_warped.png")
            row["warp"] = {"rotate_deg": ang, "about": "centre"}
            if do_masks:
                scan_masks[(k, st)] = pool.submit(run, "nb_mask", images.generate, MASK_PROMPT, [png(im)],
                                                  aspect="3:2", size="2K")
        else:
            row |= {"error": r["error"]}
        out.setdefault(k, {"label": t["label"], "scale": t["scale"], "inch_per_px": t["inch_per_px"],
                           "tile_pt": t["tile_pt"], "scans": [], "masks": []})["scans"].append(row)
    for (k, src), fut in [((k, "clean"), f) for k, f in clean_masks.items()] + list(scan_masks.items()):
        t, r = tiles[k], fut.result()
        row = {"from": src}
        if r["ok"]:
            res = r["res"]
            m = to_size(res.images[0])
            m.save(OUT / f"mask_{k}_{src}.png")
            row |= {"cost_usd": res.cost_usd, "latency_s": res.latency_s, "score": score_mask(t["truth"], m, t["image"])}
            mm = white(m)
            if mm.mean() > 0.5:
                mm = ~mm
            overlay(t["image"], t["truth"], mm, row["score"]["shift_px"]).save(OUT / f"mask_{k}_{src}_check.png")
        else:
            row |= {"error": r["error"]}
        out[k]["masks"].append(row)
    return out


def part_library(pool: ThreadPoolExecutor) -> list:
    futs = {k: pool.submit(run, "nb_library", images.interaction, LIBRARY_PROMPT.format(what=w), aspect="4:3",
                           background="transparent") for k, w in LIBRARY.items()}
    rows = []
    for k, fut in futs.items():
        r = fut.result()
        row = {"key": k, "what": LIBRARY[k]}
        if r["ok"]:
            res = r["res"]
            (OUT / f"library_{k}.png").write_bytes(res.images[0])
            im = open_png(res.images[0])
            alpha = np.asarray(im.convert("RGBA"))[:, :, 3]
            row |= {"cost_usd": res.cost_usd, "latency_s": res.latency_s, "size": list(im.size),
                    "transparent_share": round(float((alpha < 10).mean()), 3)}
        else:
            row |= {"error": r["error"]}
        rows.append(row)
    return rows


def part_explain(pool: ThreadPoolExecutor) -> list:
    futs = {k: pool.submit(run, "nb_explain", images.generate, p, aspect=a, size="2K") for k, (a, p) in EXPLAIN.items()}
    ahu = (OUT / "explain_ahu.png")
    if ahu.exists():
        futs["ahu_svg"] = pool.submit(run, "nb_explain", images.interaction,
                                      "Turn this diagram into a layered SVG: keep the drawing, make every label editable "
                                      "text, name the layers by part.", [ahu.read_bytes()], task="svg_layering",
                                      mime="image/svg+xml")
    rows = []
    for k, fut in futs.items():
        r = fut.result()
        row = {"key": k}
        if r["ok"]:
            res = r["res"]
            ext = "svg" if res.mime == "image/svg+xml" else "png"
            (OUT / f"explain_{k}.{ext}").write_bytes(res.images[0])
            row |= {"cost_usd": res.cost_usd, "latency_s": res.latency_s, "file": f"explain_{k}.{ext}"}
            if ext == "svg":
                svg = res.images[0].decode("utf-8", "replace")
                row |= {"svg_bytes": len(svg), "text_elements": svg.count("<text"), "groups": svg.count("<g"),
                        "embedded_rasters": svg.count("data:image")}
        else:
            row |= {"error": r["error"]}
        rows.append(row)
    return rows


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="scans,masks,library,explain")
    ap.add_argument("--db", default=str(ROOT / "data/kg.sqlite"))
    ap.add_argument("--rescore", action="store_true", help="score the saved pictures again, no model calls")
    a = ap.parse_args()
    if a.rescore:
        rescore()
        return
    parts = set(a.only.split(","))
    OUT.mkdir(parents=True, exist_ok=True)
    results_path = OUT / "results.json"
    results = json.loads(results_path.read_text()) if results_path.exists() else {}
    t0 = time.perf_counter()
    with ThreadPoolExecutor(max_workers=16) as pool:
        lib = pool.submit(part_library, pool) if "library" in parts else None
        exp = pool.submit(part_explain, pool) if "explain" in parts else None
        if "scans" in parts:
            results["plans"] = part_scans_and_masks(pool, "masks" in parts)
        if lib:
            results["library"] = lib.result()
        if exp:
            results["explain"] = exp.result()
    store = Store(a.db)
    calls = list(CALLS.rows)
    CALLS.flush(store)
    results["run"] = {"date": time.strftime("%Y-%m-%d %H:%M"), "model": images.MODEL_ID, "location": images.LOCATION,
                      "calls": len(calls), "failed": sum(1 for r in calls if not r[1].get("ok", True)),
                      "cost_usd": round(sum(r[0][6] for r in calls), 4), "wall_s": round(time.perf_counter() - t0, 1)}
    results_path.write_text(json.dumps(results, indent=1, default=str))
    print(json.dumps(results["run"], indent=1))


if __name__ == "__main__":
    main()
