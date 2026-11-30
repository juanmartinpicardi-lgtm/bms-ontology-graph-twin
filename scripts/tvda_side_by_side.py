"""Side-by-side images of our 3D views next to TVDA's public demo screenshots, for a person to judge (spec §6.6:
realism, legibility, interaction, live meaning, speed).

    .venv/bin/python scripts/tvda_side_by_side.py [--out DIR] [--copy DIR]

Ours come from scripts/render_check.py (reports/equipment3d/render_check/<name>_hero.png / _xray.png), theirs from
reports/equipment3d/tvda/. Each pair is scaled to one height and captioned. Writes <out>/<pair>.png (default
reports/equipment3d/side_by_side/) and copies them to --copy if given. Reads images only; no model calls.
"""
import argparse
import json
import shutil
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
RC, TVDA = ROOT / "reports/equipment3d/render_check", ROOT / "reports/equipment3d/tvda"

PAIRS = [  # (file, ours, our caption, theirs, their caption)
    ("plant_vs_tvda", "plant_hero.png", "Ours: Troop D CHW plant, normal view", "plant_overview.jpg", "TVDA: chiller plant demo"),
    ("plant_xray_vs_tvda", "plant_xray.png", "Ours: plant, exploded X-ray", "plant_xray.jpg", "TVDA: plant X-ray"),
    ("plant_tags_vs_tvda", "plant_hero.png", "Ours: plant, points pinned", "plant_tags.jpg", "TVDA: plant tags"),
    ("rtu_vs_tvda", "rtu_hero.png", "Ours: RTU, normal view", "rtu_overview.jpg", "TVDA: RTU demo"),
    ("rtu_xray_vs_tvda", "rtu_xray.png", "Ours: RTU, exploded X-ray", "rtu_xray.jpg", "TVDA: RTU X-ray"),
    ("rtu_exploded_vs_tvda", "rtu_xray.png", "Ours: RTU, exploded", "rtu_exploded.jpg", "TVDA: RTU exploded"),
    ("rtu_points_vs_tvda", "rtu_hero.png", "Ours: RTU points", "rtu_points.jpg", "TVDA: RTU points"),
]


def font(size):
    for f in ("/System/Library/Fonts/SFNS.ttf", "/System/Library/Fonts/Helvetica.ttc",
              "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"):
        try:
            return ImageFont.truetype(f, size)
        except OSError:
            continue
    return ImageFont.load_default()


def scores():
    f = RC / "render_check.json"
    try:
        return json.loads(f.read_text())
    except (OSError, ValueError, AttributeError):
        return {}


def pair(ours: Path, theirs: Path, cap_a: str, cap_b: str, h: int = 900, pad: int = 16, top: int = 56) -> Image.Image:
    a, b = Image.open(ours).convert("RGB"), Image.open(theirs).convert("RGB")
    a, b = (im.resize((round(im.width * h / im.height), h), Image.LANCZOS) for im in (a, b))
    out = Image.new("RGB", (a.width + b.width + 3 * pad, h + top + pad), (10, 12, 16))
    out.paste(a, (pad, top)); out.paste(b, (2 * pad + a.width, top))
    d, f = ImageDraw.Draw(out), font(30)
    d.text((pad, 12), cap_a, fill=(235, 238, 242), font=f)
    d.text((2 * pad + a.width, 12), cap_b, fill=(235, 238, 242), font=f)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT / "reports/equipment3d/side_by_side"))
    ap.add_argument("--copy", default=None, help="also copy the images here")
    a = ap.parse_args()
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    sc = scores()
    for name, ours, cap_a, theirs, cap_b in PAIRS:
        if not (RC / ours).exists() or not (TVDA / theirs).exists():
            print(f"skip {name}: missing {ours if not (RC / ours).exists() else theirs}")
            continue
        r = (sc.get(ours.split("_")[0]) or {}).get("review") or {}
        if r.get("realism"):
            cap_a += f"  (render check: realism {r['realism']}/5, legibility {r.get('legibility')}/5)"
        pair(RC / ours, TVDA / theirs, cap_a, cap_b).save(out / f"{name}.png", optimize=True)
        print(f"wrote {out / f'{name}.png'}")
    if a.copy:
        dst = Path(a.copy); dst.mkdir(parents=True, exist_ok=True)
        for f in out.glob("*.png"):
            shutil.copy2(f, dst / f.name)
        print(f"copied to {dst}")


if __name__ == "__main__":
    main()
