"""How right are the room outlines copied from the plans? Two checks, rules only (PM_AI=off), never on liberty_boe.

    .venv/bin/python scripts/eval_room_outlines.py            # both checks, writes reports/eval/room_outlines.json
    .venv/bin/python scripts/eval_room_outlines.py --no-clinic

1. **Dev sets, checked by eye** (`data/ground_truth/floor_outlines_check.csv`): MSU M201 and M202 and ITD's Level 1,
   every room number on them. Each outline was looked at over the drawing and called right, wrong (too big, too small,
   two rooms as one), missed (no outline), detail (right, but read from an enlarged detail beside the plan) or unsure;
   a number that is not a room (an airflow, a note) is `not_a_room`. The verdicts were given on 6 Dec 2026 by the
   coding assistant, not by a person: a person's pass is still to come. A verdict is about the outline as it was then,
   so an outline whose area has moved more than 3% since is reported as "changed, look again", not scored.
2. **The Clinic, an exact key** (`data/ground_truth/clinic/rooms_geometry.json`): the sample model's own room solids,
   printed into the plans by scripts/print_clinic_plans.py. Each outline is compared with the model's room by area of
   overlap (IoU). Not a dev set for tuning: nothing was changed to suit it.
"""
from __future__ import annotations

import csv
import json
import os
import statistics
import sys
import tempfile
from collections import Counter
from pathlib import Path

os.environ.setdefault("PM_AI", "off")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

import numpy as np  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402

from projectmodel.intake import steps  # noqa: E402
from projectmodel.intake.state import Intake  # noqa: E402

KEY = ROOT / "data/ground_truth/floor_outlines_check.csv"
CLINIC_KEY = ROOT / "data/ground_truth/clinic/rooms_geometry.json"
CLINIC_PDF = ROOT / "test_packages/clinic/Clinic_floor_plans.pdf"
OUT = ROOT / "reports/eval/room_outlines.json"
DEV = ("msu_mbb", "itd_d1_lab")   # liberty_boe is held out: never here


def read_plans(name: str, pdf: Path) -> Intake:
    tmp = Path(tempfile.mkdtemp())
    it = Intake.create(f"outlines-{name}", root=tmp)
    it.add_file("plans", "1_floor_plans.pdf", pdf.read_bytes())
    steps.run(it, "plans", lambda m: None)
    return it


def dev_pdf(slug: str) -> Path:
    import run_real_sets as R
    s = R.SETS[slug]
    assert s["role"] == "dev", slug
    out = Path(tempfile.mkdtemp()) / "1_floor_plans.pdf"
    R.extract(R.RAW / slug / s["drawings"], s["pages"]["plans"], out)
    return out


def check_dev() -> dict:
    key = list(csv.DictReader(KEY.open()))
    res: dict = {"sets": {}, "who": "checked by eye by the coding assistant on 6 Dec 2026; no person has checked it yet"}
    for slug in DEV:
        it = read_plans(slug, dev_pdf(slug))
        rooms = {(r["data"]["floor"], r["data"]["number"]): r for r in it.facts(kind="room", live=True)}
        n, changed, rows = Counter(), [], []
        for k in (k for k in key if k["set"] == slug):
            r = rooms.get((k["floor"], k["number"]))
            o = (r or {}).get("data", {}).get("outline") or {}
            has = len(o.get("polygon") or []) >= 3 and o.get("status") != "open"
            area = o.get("area_sqft") if has else None
            was = float(k["area_sqft_at_check"]) if k["area_sqft_at_check"] else None
            v = k["verdict"]
            if (was is None) != (area is None) or (was and area and abs(area - was) > 0.03 * was):
                changed.append(f"{k['floor']} {k['number']}: {was} -> {area} sq ft")
                v = "changed"
            n[v] += 1
            rows.append({"floor": k["floor"], "number": k["number"], "verdict": v, "status": o.get("status"),
                         "area_sqft": area})
        real = n["right"] + n["wrong"] + n["missed"] + n["detail"] + n["unsure"]
        res["sets"][slug] = {"rooms": real, "right": n["right"], "detail": n["detail"], "wrong": n["wrong"],
                             "missed": n["missed"], "unsure": n["unsure"], "not_a_room": n["not_a_room"],
                             "changed_since_check": changed, "rows": rows}
    tot = Counter()
    for s in res["sets"].values():
        tot.update({k: s[k] for k in ("rooms", "right", "detail", "wrong", "missed", "unsure", "not_a_room")})
    scored = tot["rooms"] - tot["unsure"]
    res["total"] = dict(tot) | {
        "outlined": tot["right"] + tot["detail"] + tot["wrong"],
        "right_of_outlined": round((tot["right"] + tot["detail"]) / max(1, tot["right"] + tot["detail"] + tot["wrong"]), 3),
        "right_of_rooms": round((tot["right"] + tot["detail"]) / max(1, scored), 3)}
    return res


def _mask(poly, box, k=2.0) -> Image.Image:
    x0, y0, x1, y1 = box
    im = Image.new("1", (int((x1 - x0) * k) + 2, int((y1 - y0) * k) + 2), 0)
    ImageDraw.Draw(im).polygon([((x - x0) * k, (y - y0) * k) for x, y in poly], fill=1)
    return im


def iou(a, b) -> float:
    xs = [p[0] for p in a + b]
    ys = [p[1] for p in a + b]
    box = (min(xs), min(ys), max(xs), max(ys))
    ma, mb = np.asarray(_mask(a, box), bool), np.asarray(_mask(b, box), bool)
    union = (ma | mb).sum()
    return float((ma & mb).sum() / union) if union else 0.0


def check_clinic() -> dict:
    key = json.loads(CLINIC_KEY.read_text())["rooms"]
    it = read_plans("clinic", CLINIC_PDF)
    rooms = {r["data"]["number"]: r for r in it.facts(kind="room", live=True)}
    ious, n, by_status = [], Counter(), Counter()
    for k in key:
        if k["floor"] == "RF" or len(k.get("outline_pt") or []) < 3:
            continue
        n["key"] += 1
        r = rooms.get(k["number"])
        if not r:
            n["number_not_read"] += 1
            continue
        o = r["data"].get("outline") or {}
        if len(o.get("polygon") or []) < 3 or o.get("status") == "open":
            n["no_outline"] += 1
            continue
        v = iou(k["outline_pt"], o["polygon"])
        ious.append(v)
        by_status[o["status"]] += 1
        n["iou_0.8"] += v >= 0.8
        n["iou_0.5"] += v >= 0.5
    return {"key_rooms": n["key"], "numbers_read": n["key"] - n["number_not_read"], "outlined": len(ious),
            "no_outline": n["no_outline"], "iou_at_least_0.8": n["iou_0.8"], "iou_at_least_0.5": n["iou_0.5"],
            "median_iou": round(statistics.median(ious), 3) if ious else None, "outlines_by_status": dict(by_status)}


def main() -> None:
    res = {"dev_by_eye": check_dev()}
    if "--no-clinic" not in sys.argv:
        res["clinic_exact"] = check_clinic()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(res, indent=1))
    d = res["dev_by_eye"]
    for slug, s in d["sets"].items():
        print(f"{slug}: {s['rooms']} rooms: {s['right']} right, {s['detail']} right but from a detail view, "
              f"{s['wrong']} wrong, {s['missed']} without an outline, {s['unsure']} unsure; "
              f"{s['not_a_room']} numbers that are not rooms"
              + (f"; changed since the check: {s['changed_since_check']}" if s["changed_since_check"] else ""))
    t = d["total"]
    print(f"dev total: {t['right_of_outlined']:.0%} of the outlines drawn are right; "
          f"{t['right_of_rooms']:.0%} of the rooms have a right outline ({d['who']})")
    if c := res.get("clinic_exact"):
        print(f"clinic (exact key): {c['outlined']} of {c['key_rooms']} rooms outlined; "
              f"{c['iou_at_least_0.8']} with IoU >= 0.8, {c['iou_at_least_0.5']} >= 0.5, median {c['median_iou']}")
    print("written:", OUT.relative_to(ROOT))


if __name__ == "__main__":
    main()
