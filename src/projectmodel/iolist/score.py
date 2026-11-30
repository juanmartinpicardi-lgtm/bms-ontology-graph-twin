"""Score a point schedule against an answer key (D3 done-when): recall and precision per unit type, and the
controller count against the submittal's riser.

A predicted row is right when its unit is the key's unit (tags compared as `inputs.norm` compares them: VAVE07 =
VAVE-07) and its Brick class is the key point's class. Each unit's rows are matched to its key points class by class
(a multiset: nine fan statuses predicted for a wall of nine fans are nine hits), the most confident rows first. Names
are never compared: the contractor names points their own way. The I/O type of each matched row is checked too.

The key for Troop D is the answer key the synthetic submittal was written from (data/ground_truth/troop_d/), so it
is exactly the submittal's point list (847 points) and riser.

Only dev sets are scored here; liberty_boe is held out (CLAUDE.md §5) and refused.
"""
from __future__ import annotations

import csv
from collections import Counter, defaultdict
from pathlib import Path

from .inputs import norm

ROOT = Path(__file__).resolve().parents[3]
GT = ROOT / "data/ground_truth"
HELD_OUT = ("liberty_boe",)
BANDS = ((0.9, 1.01, "0.9 and above (auto-accepted)"), (0.75, 0.9, "0.75 to 0.9"), (0.5, 0.75, "0.5 to 0.75"),
         (0.0, 0.5, "below 0.5"))
THIRD_PARTY = ("chiller", "card", "factory")   # a maker's own controller on the trunk: integrated, not ordered


def band_of(conf: float) -> str:
    return next(label for lo, hi, label in BANDS if lo <= conf < hi)


def load_key(site: str = "troop_d") -> dict:
    if any(h in site for h in HELD_OUT):
        raise ValueError(f"{site} is held out: never scored here")
    d = GT / site
    equips = {r["equip_id"]: r for r in csv.DictReader((d / "equipment.csv").open(encoding="utf-8"))}
    points = list(csv.DictReader((d / "points.csv").open(encoding="utf-8")))
    return {"equipment": equips, "points": points}


def riser(key: dict) -> dict:
    """The submittal's network riser: devices on the trunks, the controls contractor's and the makers' own."""
    devices = {}
    for e in key["equipment"].values():
        if e.get("controller") and e.get("trunk"):
            devices.setdefault((e["trunk"], e["mstp_address"]), e)
    third = [d for d in devices.values() if any(w in d["controller"].lower() for w in THIRD_PARTY)]
    return {"devices": len(devices), "third_party": len(third), "contractor": len(devices) - len(third),
            "by_controller": dict(Counter(d["controller"] for d in devices.values()))}


def _unit_map(rows: list[dict], key: dict) -> dict[str, str]:
    """Predicted unit tag -> key equipment id."""
    by_tag = {}
    for eid, e in key["equipment"].items():
        for t in (e["tag"], e["bms_name"]):
            if t:
                by_tag.setdefault(norm(t), eid)
    systems = [eid for eid, e in key["equipment"].items() if e["kind"] == "system"]
    out = {}
    for r in rows:
        u = r["unit"]
        if u in out:
            continue
        eid = by_tag.get(norm(u))
        if eid is None and r.get("family") == "system" and len(systems) == 1:
            eid = systems[0]
        out[u] = eid
    return out


def score(rows: list[dict], key: dict, plan: dict | None = None, *, floor: float = 85.0) -> dict:
    """The schedule is every row not rejected and not a suggestion (a point one model alone asked for, which waits
    for a person). Suggestions are scored on their own: how many of them the key has."""
    suggestions = [r for r in rows if r.get("status") == "suggested"]
    rows = [r for r in rows if r.get("status") not in ("rejected", "suggested")]
    umap = _unit_map(rows, key)
    truth_by_equip: dict[str, Counter] = defaultdict(Counter)
    truth_io: dict[tuple, Counter] = defaultdict(Counter)
    for p in key["points"]:
        truth_by_equip[p["equip_id"]][p["brick_class"]] += 1
        truth_io[(p["equip_id"], p["brick_class"])]["NET" if p["io"] == "BN" else p["io"]] += 1
    kind_of = {eid: e["kind"] for eid, e in key["equipment"].items()}
    pred: dict[tuple, list[dict]] = defaultdict(list)
    for r in rows:
        pred[(r["unit"], r["brick_class"])].append(r)
    hit_ids: set[str] = set()
    io_ok = io_n = 0
    for (unit, cls), rs in pred.items():
        eid = umap.get(unit)
        n = truth_by_equip.get(eid, Counter()).get(cls, 0) if eid else 0
        rs = sorted(rs, key=lambda r: -r["confidence"])
        matched = rs[:n]
        hit_ids |= {r["id"] for r in matched}
        ios = Counter(truth_io.get((eid, cls), Counter()))
        for r in matched:
            io_n += 1
            if ios.get(r["io"], 0) > 0:
                ios[r["io"]] -= 1
                io_ok += 1
    types: dict[str, dict] = defaultdict(lambda: {"truth": 0, "predicted": 0, "right": 0, "units": set()})
    for eid, c in truth_by_equip.items():
        t = types[kind_of[eid]]
        t["truth"] += sum(c.values())
    for r in rows:
        eid = umap.get(r["unit"])
        t = types[kind_of[eid] if eid else r.get("family") or "?"]
        t["predicted"] += 1
        t["units"].add(r["unit"])
        t["right"] += r["id"] in hit_ids
    per_type = {}
    for k, t in sorted(types.items()):
        rec = 100 * t["right"] / t["truth"] if t["truth"] else None
        prec = 100 * t["right"] / t["predicted"] if t["predicted"] else None
        per_type[k] = {"truth": t["truth"], "predicted": t["predicted"], "right": t["right"], "units": len(t["units"]),
                       "recall_pct": None if rec is None else round(rec, 1),
                       "precision_pct": None if prec is None else round(prec, 1),
                       "in_key": t["truth"] > 0,
                       "meets_floor": bool(rec is not None and prec is not None and rec >= floor and prec >= floor)}
    tot_truth = sum(sum(c.values()) for c in truth_by_equip.values())
    right = len(hit_ids)
    bands = {}
    for lo, hi, label in BANDS:
        b = [r for r in rows if lo <= r["confidence"] < hi]
        bands[label] = {"rows": len(b), "right": sum(r["id"] in hit_ids for r in b),
                        "accuracy_pct": round(100 * sum(r["id"] in hit_ids for r in b) / len(b), 1) if b else None}
    by_source = {}
    for src in sorted({r["source"] for r in rows}):
        b = [r for r in rows if r["source"] == src]
        by_source[src] = {"rows": len(b), "right": sum(r["id"] in hit_ids for r in b),
                          "precision_pct": round(100 * sum(r["id"] in hit_ids for r in b) / len(b), 1)}
    misses = []
    for eid, c in truth_by_equip.items():
        got = Counter(r["brick_class"] for r in rows if umap.get(r["unit"]) == eid and r["id"] in hit_ids)
        for cls, n in c.items():
            if n > got.get(cls, 0):
                misses.append({"unit": key["equipment"][eid]["tag"], "kind": kind_of[eid], "class": cls,
                               "missing": n - got.get(cls, 0)})
    extras = [{"unit": r["unit"], "class": r["brick_class"], "source": r["source"], "confidence": r["confidence"]}
              for r in rows if r["id"] not in hit_ids]
    scored = {k: v for k, v in per_type.items() if v["in_key"]}
    out = {
        "points": {"truth": tot_truth, "predicted": len(rows), "right": right,
                   "recall_pct": round(100 * right / tot_truth, 1) if tot_truth else None,
                   "precision_pct": round(100 * right / len(rows), 1) if rows else None,
                   "io_type_agreement_pct": round(100 * io_ok / io_n, 1) if io_n else None},
        "per_unit_type": per_type,
        "all_types_meet_floor": all(v["meets_floor"] for v in scored.values()),
        "floor_pct": floor,
        "bands": bands,
        "by_source": by_source,
        "misses": _collapse(misses),
        "extras": _collapse_extras(extras),
        "suggestions": _suggestions(suggestions, rows, key, umap),
    }
    r = riser(key)
    out["riser"] = r
    if plan is not None:
        ours = plan["summary"]["network_devices"]
        diff = 100 * (ours - r["contractor"]) / r["contractor"] if r["contractor"] else None
        out["controllers"] = {"riser": r["contractor"], "ours": ours, "diff_pct": None if diff is None else round(diff, 1),
                              "within_10_pct": diff is not None and abs(diff) <= 10,
                              "riser_incl_third_party": r["devices"],
                              "ours_incl_third_party": ours + plan["summary"].get("third_party_devices", 0),
                              "profile": plan["profile"]}
    return out


def _collapse(misses: list[dict]) -> list[dict]:
    """The same miss on every unit of a kind, said once: {kind, class, units, missing}."""
    agg: dict[tuple, dict] = {}
    for m in misses:
        a = agg.setdefault((m["kind"], m["class"]), {"kind": m["kind"], "class": m["class"], "units": 0, "missing": 0,
                                                     "example": m["unit"]})
        a["units"] += 1
        a["missing"] += m["missing"]
    return sorted(agg.values(), key=lambda a: -a["missing"])


def _collapse_extras(extras: list[dict]) -> list[dict]:
    agg: dict[tuple, dict] = {}
    for x in extras:
        a = agg.setdefault((x["class"], x["source"]), {"class": x["class"], "source": x["source"], "rows": 0,
                                                       "example": x["unit"]})
        a["rows"] += 1
    return sorted(agg.values(), key=lambda a: -a["rows"])


def _suggestions(sugg: list[dict], rows: list[dict], key: dict, umap: dict) -> dict:
    """How many suggestions the key has beyond the schedule's own rows: what a person accepting all of them gains."""
    if not sugg:
        return {"rows": 0, "in_key": 0}
    umap = dict(umap) | _unit_map(sugg, key)
    have: dict[tuple, int] = defaultdict(int)
    for r in rows:
        have[(umap.get(r["unit"]), r["brick_class"])] += 1
    truth: dict[tuple, int] = defaultdict(int)
    for p in key["points"]:
        truth[(p["equip_id"], p["brick_class"])] += 1
    right = 0
    for r in sorted(sugg, key=lambda r: -r["confidence"]):
        k = (umap.get(r["unit"]), r["brick_class"])
        if have[k] < truth.get(k, 0):
            have[k] += 1
            right += 1
    return {"rows": len(sugg), "in_key": right,
            "examples": _collapse_extras([{"unit": r["unit"], "class": r["brick_class"], "source": r["source"],
                                           "confidence": r["confidence"]} for r in sugg])[:10]}
