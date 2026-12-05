"""The plan_rooms job (check and revisit for room outlines) on the dev sets' floors, against the draft key.

    .venv/bin/python scripts/eval_plan_rooms.py                  # every model in the bake-off
    .venv/bin/python scripts/eval_plan_rooms.py --models argon   # one model
    .venv/bin/python scripts/eval_plan_rooms.py --draw out/      # only draw what the model is shown, to make a key

The key (data/ground_truth/floor_rooms_draft.csv) says, for each room number the rules could not close: the
unnumbered room it names (by a point inside it), or open_area, or not_a_room. It was drawn up by eye from the
drawings by the coding assistant and is a draft until a person checks it. Dev sets only; liberty_boe is refused.
"""
from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from projectmodel.intake import floor_model, floorplans, pdfdoc, plan_rooms  # noqa: E402

KEY = ROOT / "data/ground_truth/floor_rooms_draft.csv"
FLOORS = [  # (set, file, 0-based page)
    ("troop_d", "test_packages/troop_d/1_floor_plans.pdf", 0),
    ("troop_d", "test_packages/troop_d/1_floor_plans.pdf", 1),
    ("troop_d", "test_packages/troop_d/1_floor_plans.pdf", 2),
    ("msu_mbb", "data/raw/msu_mbb/22-0045 Plans.pdf", 21),
    ("msu_mbb", "data/raw/msu_mbb/22-0045 Plans.pdf", 22),
    ("itd_d1_lab", "data/raw/itd_d1_lab/ITD D1 Laboratory Building - Mechanical Bid Set 05-14-24.pdf", 2),
]


def floor(path: Path, page: int) -> dict:
    ws = pdfdoc.words(path, page)
    rooms = floorplans._rooms(ws, "L1")
    w, h = pdfdoc.page_size(path, page)
    c = floorplans._extent([r["anchor"] for r in rooms], ws) or [0, 0, w, h]
    crop = [max(0, c[0] - 150), max(0, c[1] - 150), min(w, c[2] + 150), min(h, c[3] + 150)]
    labels = [(r["number"], r["anchor"][0], r["anchor"][1] + 6) for r in rooms]
    return floor_model.build(path, page, crop, labels, pdfdoc.text(path, page))


def truth() -> dict[tuple[str, int, str], dict]:
    if not KEY.exists():
        return {}
    with KEY.open() as fh:
        return {(r["set"], int(r["page"]), r["number"]): r for r in csv.DictReader(fh)}


def right(a: dict | None, want: dict, model: dict) -> bool:
    if a is None:
        return False
    if want["kind"] != "room":
        return a["kind"] == want["kind"] or (a["kind"] != "room" and want["kind"] == "either_not_room")
    sp = next((s for s in model["spaces"] if s["id"] == a.get("space")), None)
    return bool(a["kind"] == "room" and sp
                and floor_model.inside(sp["polygon"], float(want["x"]), float(want["y"])))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--models", default="argon,hydrogen,opus")
    ap.add_argument("--draw", default="")
    a = ap.parse_args()
    if "liberty" in " ".join(f[1] for f in FLOORS):
        raise SystemExit("the held-out set is not evaluated here")
    key = truth()
    built = []
    for site, file, page in FLOORS:
        path = ROOT / file
        if not path.exists():
            print("missing", file)
            continue
        m = floor(path, page)
        ids, items = plan_rooms.questions(m)
        built.append((site, path, page, m, ids, items))
        print(f"{site} page {page + 1}: {len(items)} numbers to settle, {len(m['spaces'])} unnumbered rooms, "
              f"{m['leaders']} given by the leader rule")
        if a.draw:
            out = Path(a.draw)
            out.mkdir(parents=True, exist_ok=True)
            if items:
                plan_rooms.image(path, m, items).image.save(out / f"{site}_p{page + 1}.png")
            for nid, it in items.items():
                near = " ".join(f"{u}@{d:g}ft" for u, d in it["near"])
                print(f"   {nid} = {it['number']:<6} seed {it['seed']}  rule {it['rule'] or '-':<4} near: {near}")
            for s in m["spaces"]:
                print(f"   {s['id']:<4} centre {s['centre']} {s['area_sqft']} sqft")
    if a.draw:
        return
    from projectmodel.ai.calls import default_router
    from projectmodel.db.store import Store

    router, store = default_router(), Store(ROOT / "data/kg.sqlite")
    # the rule alone, as a baseline
    n = ok = 0
    for site, path, page, m, ids, items in built:
        for nid, it in items.items():
            want = key.get((site, page, it["number"]))
            if want:
                n += 1
                ok += right({"kind": "room", "space": it["rule"]} if it["rule"] else None, want, m)
    print(f"\nkey: {n} numbers. Leader rule alone: {ok} of {n} right ({ok / max(1, n):.1%})")
    status = {}
    for _, _, _, m, _, _ in built:
        for r in m["rooms"]:
            status[r["status"]] = status.get(r["status"], 0) + 1
    on = [r["on_lines"] for _, _, _, m, _, _ in built for r in m["rooms"] if r["status"] == "closed"]
    report = {"job": "plan_rooms", "date": __import__("datetime").date.today().isoformat(),
              "sets": sorted({b[0] for b in built}), "n": n, "rules_exact_pct": round(100 * ok / max(1, n), 1),
              "key": str(KEY.relative_to(ROOT)), "rows": [], "skipped": [],
              "geometry": {"floors": len(built), "room_numbers": sum(status.values()), "by_rules": status,
                           "closed_outline_on_drawn_lines_pct": round(100 * sum(on) / max(1, len(on)), 1)}}
    for mk in [k for k in a.models.split(",") if k]:
        n = ok = sure = sure_ok = 0
        cost = secs = 0.0
        wrong = []
        for site, path, page, m, ids, items in built:
            if not items:
                continue
            res = plan_rooms.ask(path, m, f"page {page + 1}", "plan", router=router, store=store,
                                 project="eval:plan_rooms", key=mk)
            if res.get("error"):
                print(f"  {mk} {site} p{page + 1}: {res['error']}")
                continue
            cost += res["cost_usd"]
            secs += res["latency_s"]
            for nid, it in items.items():
                want = key.get((site, page, it["number"]))
                if not want:
                    continue
                ans = res["answers"].get(it["number"])
                good = right(ans, want, m)
                n += 1
                ok += good
                if ans and ans["conf"] >= 0.6:
                    sure += 1
                    sure_ok += good
                if not good:
                    wrong.append(f"{site} p{page + 1} {it['number']}: want {want['kind']} "
                                 f"got {ans and (ans['kind'], ans['space'], ans['conf'])}")
        print(f"{mk}: {ok} of {n} right ({ok / max(1, n):.1%}); where it is 60% sure or more: {sure_ok} of {sure} "
              f"({sure_ok / max(1, sure):.1%}); ${cost:.3f}, {secs:.0f} s")
        # a floor the model's answer failed the checks on counts as wrong for every number on it
        report["rows"].append({"model": mk, "label": f"all dev sets \u00b7 {mk}", "n": report["n"], "answered": n,
                               "exact_pct": round(100 * ok / max(1, report["n"]), 1), "sure_n": sure,
                               "sure_pct": round(100 * sure_ok / sure, 1) if sure else None,
                               "cost_usd": round(cost, 4), "seconds": round(secs, 1), "wrong": wrong})
        for w in wrong:
            print("    ", w)
    import json
    out = ROOT / "reports/eval/plan_rooms.json"
    out.write_text(json.dumps(report, indent=1))
    print("  ->", out.relative_to(ROOT))


if __name__ == "__main__":
    main()
