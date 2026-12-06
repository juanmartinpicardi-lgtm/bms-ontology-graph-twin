"""Build the floor model of a plan PDF and draw it, to look at what the readers found.

    python scripts/floor_model.py "data/raw/msu_mbb/22-0045 Plans.pdf" --pages 21 --out data/outputs/floor_model

One PNG per floor: walls black, doors blue, each room's outline filled (green: closed by its walls, amber: closed
across an opening, blue: shares its area with another number); red numbers are rooms that did not close.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from projectmodel.intake import floor_model, floorplans, pdfdoc  # noqa: E402


def draw(model: dict, out: Path, scale: float = 1.5) -> None:
    x0, y0, x1, y1 = model["crop"]
    im = Image.new("RGB", (int((x1 - x0) * scale), int((y1 - y0) * scale)), "white")
    dr = ImageDraw.Draw(im, "RGBA")
    P = lambda x, y: ((x - x0) * scale, (y - y0) * scale)  # noqa: E731
    tint = {"closed": (120, 200, 140, 110), "bridged": (240, 200, 90, 120), "shared": (150, 170, 240, 110)}
    tint["leader"] = (200, 150, 230, 120)
    for s in model.get("spaces", []):
        if not s["taken"]:
            dr.polygon([P(*p) for p in s["polygon"]], fill=(225, 225, 225, 140), outline=(120, 120, 120, 255))
            dr.text(P(*s["centre"]), s["id"], fill=(90, 90, 90, 255))
    for r in model["rooms"]:
        if len(r["polygon"]) >= 3:
            dr.polygon([P(*p) for p in r["polygon"]], fill=tint.get(r["status"], (200, 200, 200, 90)),
                       outline=(20, 120, 60, 255))
    for a, b, c, d in model["walls"]:
        dr.line([P(a, b), P(c, d)], fill=(0, 0, 0, 255), width=1)
    for a, b, c, d in model["doors"]:
        dr.line([P(a, b), P(c, d)], fill=(40, 90, 220, 255), width=1)
    for a, b, c, d, _ in model["openings"]:
        dr.line([P(a, b), P(c, d)], fill=(230, 120, 20, 255), width=2)
    for r in model["rooms"]:
        x, y = P(*r["seed"])
        txt = r["number"] + (f" {r['area_sqft']:.0f}sf" if r["area_sqft"] else " ?")
        dr.text((x - 12, y - 5), txt, fill=(200, 0, 0, 255) if r["status"] == "open" else (0, 0, 0, 255))
    im.save(out)


def floors_of(path: Path, want: set[int] | None = None, log=print):
    """(floor fact, page, crop, labels) for each floor the plan rules find in the file. With `want`, those pages are
    read as plans whatever their title says (a whole drawing set takes minutes to sort by rules alone)."""
    if want:
        for page in sorted(want):
            ws = pdfdoc.words(path, page)
            rooms = floorplans._rooms(ws, "L1")
            w, h = pdfdoc.page_size(path, page)
            c = floorplans._extent([r["anchor"] for r in rooms], ws) or [0, 0, w, h]
            crop = [max(0, c[0] - 150), max(0, c[1] - 150), min(w, c[2] + 150), min(h, c[3] + 150)]
            yield ({"label": pdfdoc.sheet_id(ws) or f"page {page + 1}"}, page, crop,
                   [(r["number"], r["anchor"][0], r["anchor"][1] + 6) for r in rooms])
        return
    facts = floorplans.read(path, path.name, lambda *_: None)
    for f in [f for f in facts if f["kind"] == "floor"]:
        page = f["src"]["page"]
        if want and page not in want:
            continue
        labels = [(r["data"]["number"], r["data"]["anchor"][0], r["data"]["anchor"][1] + 6) for r in facts
                  if r["kind"] == "room" and r["data"]["floor"] == f["data"]["floor"] and r["src"]["page"] == page]
        w, h = pdfdoc.page_size(path, page)
        c = f["data"]["crop"] or [0, 0, w, h]
        crop = [max(0, c[0] - 150), max(0, c[1] - 150), min(w, c[2] + 150), min(h, c[3] + 150)]
        yield f, page, crop, labels


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("pdf")
    ap.add_argument("--pages", default="", help="0-based pages, comma separated (default: every floor the rules find)")
    ap.add_argument("--out", default="data/outputs/floor_model")
    a = ap.parse_args()
    path, out = Path(a.pdf), Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    want = {int(p) for p in a.pages.split(",") if p}
    for f, page, crop, labels in floors_of(path, want):
        print(f"{f['label']} (page {page + 1}): {len(labels)} room numbers")
        model = floor_model.build(path, page, crop, labels, pdfdoc.text(path, page), log=print)
        for g in model["groups"][:12]:
            print(f"   {g['id']:>4} {g['role']:<8} {g['method']:<6} n={g['n']:<6} len={g['length']:<9} "
                  f"curves={g['curves']:<4} {g['style']}")
        for r in model["rooms"]:
            print(f"   room {r['number']:<6} {r['status']:<8} {r['area_sqft'] or '-':>7} sqft  "
                  f"on lines {r['on_lines']:.0%}  {r['why']}")
        name = f"{path.stem[:24].replace(' ', '_')}_p{page + 1}"
        draw(model, out / f"{name}.png")
        (out / f"{name}.json").write_text(json.dumps({k: v for k, v in model.items() if k not in ("walls", "doors", "openings")},
                                                     indent=1))
        print("   drawn:", out / f"{name}.png")


if __name__ == "__main__":
    main()
