"""One accuracy page for every job (plan-delivery §6.8): two numbers per job, from the reports `scripts/eval.py` wrote.

  machine   what the machine gets right on its own, against the dev sets' answer keys. Floor 85%, aim 100%.
  auto      the facts it confirms with no person (calibrated confidence at or above auto-accept), and how many of
            those are right. Target: at least 98%. Everything else goes to review, so nothing unconfirmed ships
            unmarked.

When a job is below a target, the entry says why and what would close the gap, from the numbers in its report.
Written to reports/eval/accuracy.json by `scripts/eval.py all` (and `scripts/eval.py accuracy`, which only reads).
Dev sets only: the held-out set (liberty_boe) is never read here.
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

from . import model_jobs

ROOT = Path(__file__).resolve().parents[3]
REPORTS = ROOT / "reports/eval"
FLOOR = 85.0
AUTO_TARGET = 98.0
CLAUDE = ("opus",)  # the only Claude model we use (ai/models.py)


def _load(job: str, reports: Path) -> dict | None:
    p = reports / f"{job}.json"
    return json.loads(p.read_text()) if p.exists() else None


def _pct(n: float, d: float) -> float | None:
    return round(100 * n / d, 1) if d else None


def _capped(table: list[dict]) -> dict:
    """A job whose model answers are capped below auto-accept (plan_ai, sequence_ai): nothing is auto-accepted; the
    calibrated top band is kept for reference."""
    return {"n": 0, "right_pct": None, "note": "capped below auto-accept: a person confirms every answer",
            "top_band": _band(table)}


def _band(table: list[dict], band: str = "0.9-1.0") -> dict:
    b = next((x for x in table or [] if x["band"] == band), None)
    return {"n": b["n"], "right_pct": b["accuracy_pct"]} if b and b["n"] else {"n": 0, "right_pct": None}


def _entry(job: str, title: str, metric: str, sets: list[str], machine: float | None, auto: dict, *, best: str,
           models: list[str], rules: float | None = None, why: list[str] | None = None,
           closes: list[str] | None = None, extra: dict | None = None) -> dict:
    meets = machine is not None and machine >= FLOOR
    auto_ok = auto.get("right_pct") is None or auto["right_pct"] >= AUTO_TARGET
    return {"job": job, "title": title, "metric": metric, "sets": sets, "best": best, "models": models,
            "machine_pct": machine, "rules_alone_pct": rules, "floor_pct": FLOOR, "meets_floor": meets,
            "auto": auto, "auto_target_pct": AUTO_TARGET, "auto_meets_target": auto_ok,
            "status": "ok" if meets and auto_ok else "below",
            "why": [] if meets and auto_ok else (why or []), "closes": [] if meets and auto_ok else (closes or []),
            **(extra or {})}


def _models(report: dict) -> list[str]:
    return sorted({r["model"] for r in report.get("rows", []) if r.get("model")})


def _skipped_claude(report: dict | None) -> list[str]:
    return sorted({s["model"] for s in (report or {}).get("skipped", []) if s["model"] in CLAUDE})


def point_classes(reports: Path) -> list[dict]:
    """Point classes per dev set: rules, then the model on what the rules leave (the point_class report's system
    rows); the rules alone when no model answered."""
    pc, mapper, intake = _load("point_class", reports), _load("mapper", reports), _load("intake", reports)
    out = []
    for s, rules_report, title in (("troop_d", intake, "Point classes, Troop D setup (readers + model)"),
                                   ("alpha/names_paths", mapper, "Point classes, Alpha names and folders (mapper + model)"),
                                   ("alpha/names_only", mapper, "Point classes, Alpha names only (mapper + model)")):
        rules_row = next((r for r in (rules_report or {}).get("rows", []) if r.get("set") == s), None)
        systems = [r for r in (pc or {}).get("rows", []) if r["kind"] == "system" and r["set"] == s]
        rules_pct = rules_row["exact_pct"] if rules_row else None
        # A key converted from Haystack tags (Alpha) is scored verified: the key's class, or a narrower class the
        # point's hidden tags agree with (scoring/verified.py). A hand-built key (Troop D) is scored exact.
        verified = bool(rules_row and rules_row.get("verified_pct") is not None)
        score = (lambda r: r.get("verified_pct") if r.get("verified_pct") is not None else r["exact_pct"])
        if systems and rules_row:
            # Rules alone is a setup too (the mapper's default asks no model): it competes with rules + each model.
            a = rules_row.get("auto_accept", {}).get("calibrated", {})
            systems = [*systems, {"label": rules_row["label"] + " alone", "model": "rules alone", "set": s,
                                  "exact_pct": rules_pct, "right_or_broader_pct": rules_row["right_or_broader_pct"],
                                  "verified_pct": rules_row.get("verified_pct"),
                                  "top_unverified": rules_row.get("top_unverified") or [],
                                  "auto_verified_pct": (_pct(a.get("n", 0) - a["unverified"], a.get("n", 0))
                                                        if "unverified" in a else None),
                                  "auto": {"threshold": rules_row["auto_accept"]["threshold"], "n": a.get("n", 0),
                                           "pct": a.get("pct"), "wrong": a.get("wrong", 0),
                                           "right_pct": _pct(a.get("n", 0) - a.get("wrong", 0), a.get("n", 0)),
                                           **({"unverified": a["unverified"]} if "unverified" in a else {})},
                                  "review": rules_row["n"] - a.get("n", 0), "wrong": None,
                                  "wrong_narrower_than_key": None, "exact_or_narrower_pct": None}]
        if systems:
            # The auto-accept band is judged by the same notion of right as the machine number: verified where the key
            # came from Haystack tags (the exact share is kept next to it).
            def auto_right(r):
                v = r.get("auto_verified_pct")
                return v if verified and v is not None else r["auto"]["right_pct"]

            # The best row whose auto-accept band meets the target; else the best row.
            good = [r for r in systems if (auto_right(r) or 100) >= AUTO_TARGET]
            best = max(good or systems, key=lambda r: (score(r) or 0, r["auto"]["n"]))
            b = best["auto"]
            auto = {"threshold": b["threshold"], "n": b["n"], "share_pct": b["pct"], "right_pct": auto_right(best),
                    "wrong": b["wrong"], "review": best["review"]}
            if verified and best.get("auto_verified_pct") is not None:
                auto.update({"right_pct": best["auto_verified_pct"], "wrong": b.get("unverified", b["wrong"]),
                             "exact_right_pct": b["right_pct"], "exact_wrong": b["wrong"]})
            machine, label = score(best), best["label"]
            # The key-coarseness count comes from the best row that has one (rules alone does not).
            keyed = max((r for r in systems if r.get("wrong_narrower_than_key") is not None),
                        key=lambda r: r["exact_or_narrower_pct"] or 0, default=None)
            narrower, wrong = ((keyed["wrong_narrower_than_key"], keyed["wrong"]) if keyed else (None, None))
            top_wrong = (keyed or {}).get("top_wrong") or []
            top_unverified = (best.get("top_unverified") or (keyed or {}).get("top_unverified") or [])
            extra = {"exact_pct": best["exact_pct"], "right_or_broader_pct": best["right_or_broader_pct"],
                     "exact_or_narrower_pct": (keyed or {}).get("exact_or_narrower_pct"),
                     "rows": {r["model"]: {"machine_pct": score(r), "exact_pct": r["exact_pct"],
                                           "auto_n": r["auto"]["n"], "auto_share_pct": r["auto"]["pct"],
                                           "auto_right_pct": auto_right(r)} for r in systems}}
            if verified:
                extra["verified_pct"] = best.get("verified_pct")
        elif rules_row:
            a = rules_row.get("auto_accept", {}).get("calibrated", {})
            right = _pct(a.get("n", 0) - a.get("wrong", 0), a.get("n", 0))
            auto = {"threshold": rules_row.get("auto_accept", {}).get("threshold"), "n": a.get("n", 0),
                    "share_pct": a.get("pct"), "right_pct": right, "wrong": a.get("wrong")}
            if verified and "unverified" in a:
                auto.update({"right_pct": _pct(a.get("n", 0) - a["unverified"], a.get("n", 0)),
                             "wrong": a["unverified"], "exact_right_pct": right, "exact_wrong": a.get("wrong")})
            machine, label, narrower, wrong = score(rules_row), rules_row["label"], None, None
            extra = {"exact_pct": rules_pct, **({"verified_pct": rules_row["verified_pct"]} if verified else {})}
            top_wrong, top_unverified = [], []
        else:
            continue
        why, closes = [], []
        if machine is not None and machine < FLOOR:
            if s.startswith("alpha") and verified:
                why.append(f"Verified {machine}%, exact {extra.get('exact_pct')}%. Verified counts a narrower Brick "
                           "class as right when the point's hidden Haystack tags agree with every tag of that class.")
                for name, got, key, n in top_unverified[:3]:
                    if n >= 10:
                        why.append(f"{n} points not verified are one name, '{name}': the machine says {got}, "
                                   f"the key says {key}.")
                if s.endswith("names_only"):
                    why.append("With names only, a point does not say which equipment it sits on: a name such as "
                               "'Current Airflow' cannot tell a box's discharge airflow from any other airflow.")
                closes += ["A reviewed answer key: real points checked by a person, not classes converted from "
                           "Haystack tags.",
                           "One person's fix per pattern: the learning loop turns two fixes into a site convention "
                           "(learning job)."]
            elif s.startswith("alpha"):
                if best.get("model") == "rules alone" and len(systems) > 1:
                    why.append("Every model tried scores lower than the rules alone on this key: the models "
                               "choose the more exact Brick class, the key holds the coarser one.")
                with_ = f"With rules + {keyed['model']}, " if keyed else ""
                if narrower:
                    why.append(f"{with_}{narrower} of the {wrong} wrong points are a more exact class than Alpha's "
                               "answer key: "
                               "the key was converted from Haystack tags, which cannot say 'position' or 'run' (a "
                               "0-100% damper command is keyed Damper_Command; the machine says "
                               "Damper_Position_Command). Exact or narrower: "
                               f"{extra.get('exact_or_narrower_pct')}%.")
                for name, got, key, n in top_wrong[:3]:
                    if n >= 10:
                        why.append(f"{with_}{n} wrong points are one name, '{name}': the machine says {got}, "
                                   f"the key says {key}.")
                if s.endswith("names_only"):
                    why.append("With names only, a point does not say which equipment it sits on, so the "
                               "templates cannot help.")
                closes += ["A reviewed answer key: real points checked by a person (as-built point lists from past "
                           "projects), not classes converted from Haystack tags.",
                           "One person's fix per pattern: the learning loop turns two fixes into a site convention "
                           "and takes Alpha from 85% to 97% on the points nobody fixed (learning job)."]
            else:
                closes.append("Real answer keys from past projects.")
        if "opus" in _skipped_claude(pc):
            closes.append("Claude Opus 5.5 enabled on the GCP project (a second model family for the vote).")
        metric = ("verified class (the key's class, or a narrower Brick class the point's hidden Haystack tags agree "
                  "with), all points of the set; exact shown too" if verified else "exact class, all points of the set")
        out.append(_entry("point_class:" + s, title, metric, [s], machine, auto,
                          best=label, models=_models(pc or {}), rules=score(rules_row) if rules_row else None,
                          why=why, closes=closes, extra=extra))
    return out


def plan_meaning(reports: Path) -> list[dict]:
    r = _load("plan_meaning", reports)
    if not r:
        return []
    totals = [x for x in r["rows"] if x["label"].startswith("all dev sets")]
    if not totals:
        return []
    best = max(totals, key=lambda x: x["exact_pct"] or 0)
    auto = _capped(best["calibrated"])
    why, closes = [], []
    if (best["exact_pct"] or 0) < FLOOR:
        why.append("Room labels and equipment tags are read from the page image; small or rotated text and tags "
                   "outside any room are the misses.")
        closes.append("Page text and image together, and a cross-check with the controls submittal's room schedule.")
    if "opus" in _skipped_claude(r):
        closes.append("Claude Opus 5.5 enabled for the second opinion on each sheet.")
    return [_entry("plan_meaning", "Tags placed in rooms (floor plans)", "rooms and tag placements right, of keyed "
                   "rooms + tags + false rooms", r["sets"], best["exact_pct"], auto, best=best["label"],
                   models=_models(r), rules=best.get("rules_exact_pct"), why=why, closes=closes,
                   extra={"rows": {x["model"]: x["exact_pct"] for x in totals}})]


def sequence_read(reports: Path) -> list[dict]:
    r = _load("sequence_read", reports)
    if not r:
        return []
    rows = [x for x in r["rows"] if x["kind"] == "model+rules"]
    if not rows:
        return []
    best = max(rows, key=lambda x: x["f1"] or 0)
    rules = next((x["f1"] for x in r["rows"] if x["kind"] == "rules"), None)
    machine = best["f1"]
    why, closes = [], []
    if machine < FLOOR or min(best["precision_pct"], best["recall_pct"]) < FLOOR:
        why.append(f"Found {best['recall_pct']}% of the key's relations, {best['precision_pct']}% of what it "
                   f"proposed is in the key ({best['label']}). The key is hand-built from five Troop D sequences "
                   f"({r.get('key', {}).get('required', '?')} required relations): one relation is 1.5 points, and "
                   "the same model's answers move F1 by 2 to 3 points between runs.")
        votes = [x for x in rows if x["model"].startswith("vote")]
        if votes:
            v = max(votes, key=lambda x: x["precision_pct"] or 0)
            why.append(f"The vote ({v['model']}) keeps only relations both models give: precision "
                       f"{v['precision_pct']}%, found {v['recall_pct']}%. Keeping either model's relations "
                       "finds more and is right less often.")
        closes.append("More keyed sequences from real projects (a bigger key makes the number trustworthy).")
        if not any("opus" in x["model"] for x in rows):
            closes.append("A second model family (Claude) for the vote: two Gemini models miss the same relations.")
    return [_entry("sequence_read", "Sequence relations", "F1 of relations vs the hand-built key (found and "
                   "precision both shown)", r["sets"], machine, _capped(best["calibrated"]), best=best["label"],
                   models=_models(r), rules=rules, why=why, closes=closes,
                   extra={"found_pct": best["recall_pct"], "precision_pct": best["precision_pct"],
                          "rows": {x["model"]: {"f1": x["f1"], "found_pct": x["recall_pct"],
                                                "precision_pct": x["precision_pct"]} for x in rows}})]


def point_bind(reports: Path) -> list[dict]:
    r = _load("point_bind", reports)
    if not r:
        return []
    rows = [x for x in r["rows"] if x.get("scenario") == "variations" or x["label"].startswith("variations")]
    if not rows:
        return []
    best = max(rows, key=lambda x: x["f1"] or 0)
    a = best.get("auto") or {}
    auto = {"threshold": a.get("threshold"), "n": a.get("n", 0), "share_pct": a.get("pct"),
            "right_pct": _pct(a.get("n", 0) - a.get("wrong", 0), a.get("n", 0)), "wrong": a.get("wrong")}
    if not a:
        auto = _band(best.get("calibrated", []))
    return [_entry("point_bind", "Point binding (renamed BMS export)", "F1 of submittal point to BMS object, all "
                   "variations", r["sets"], best["f1"], auto, best=best["label"], models=_models(r),
                   rules=next((x["f1"] for x in rows if x["kind"] == "rules"), None),
                   extra={"recall_pct": best["recall_pct"], "precision_pct": best["precision_pct"],
                          "rows": {x["model"]: x["f1"] for x in rows if x.get("model")}})]


def agent(reports: Path) -> list[dict]:
    r = _load("agent", reports)
    if not r:
        return []
    rows = [x for x in r["rows"] if x["kind"] == "model"]
    if not rows:
        return []
    best = max(rows, key=lambda x: x["correct_pct"] or 0)
    return [_entry("agent", "Agent answers and citations", "share of the key's facts stated and cited, per question",
                   r["sets"], best["correct_pct"], {"n": 0, "right_pct": None, "note": "the agent never confirms a "
                   "fact on its own: every write waits for a person"}, best=best["label"], models=_models(r),
                   extra={"citation_pct": best["citation_pct"], "questions": best["questions"],
                          "rows": {x["model"]: x["correct_pct"] for x in rows}})]


def learning(reports: Path) -> list[dict]:
    r = _load("learning", reports)
    if not r or not r.get("runs"):
        return []
    o = r["runs"][0]["overall"]
    a = o["above_threshold_after"]
    return [_entry("learning", "Learning loop, Alpha points nobody fixed", "exact class after two fixes per pattern",
                   r["sets"], o["after"]["pct"], {"n": a["n"], "right_pct": a["pct"]}, best=r["runs"][0]["project"],
                   models=[], rules=o["before"]["pct"], extra={"fixed_points": r["runs"][0]["fixed_points"]})]


def point_schedule(reports: Path) -> list[dict]:
    """D3: the point schedule estimate on Troop D. Its measure is the lowest recall or precision over the unit types
    (the done-when asks each to reach the floor); auto-accepted is the 0.9-and-above band (rule rows only)."""
    r = _load("point_schedule", reports)
    if not r:
        return []
    e = r["estimate"]
    top = e["bands"].get("0.9 and above (auto-accepted)") or {}
    below = [f"{t}: recall {v['recall_pct']}%, precision {v['precision_pct']}%"
             for t, v in e["per_unit_type"].items() if v["truth"] and not v["meets_floor"]]
    return [_entry("point_schedule", "Point schedule, estimate mode (D3)",
                   "lowest recall or precision over the unit types, against the submittal's point list",
                   [r["set"]], r["estimate_lowest_pct"], {"n": top.get("rows", 0), "right_pct": top.get("accuracy_pct")},
                   best="rules + " + " and ".join(r["models"]) + (" vote" if r.get("vote") else ""),
                   models=r["models"], rules=r["rules_only_lowest_pct"], why=below,
                   extra={"recall_pct": e["points"]["recall_pct"], "precision_pct": e["points"]["precision_pct"],
                          "controllers": e.get("controllers"), "suggestions": e["suggestions"],
                          "caveat": r.get("caveat")})]


def engineering_3d(reports: Path) -> list[dict]:
    """D7: the 3D viewers judged on engineering correctness (scoring/engineering.py, scripts/engineering_check.py).
    Its measure is the lowest share of checklist items passed over the viewers and both judges (each viewer must reach
    the floor). Nothing is auto-accepted: the drawings are for people to read."""
    r = _load("engineering_3d", reports)
    if not r or not r.get("summary"):
        return []
    s = r["summary"]
    lows = {m: v["lowest_pct"] for m, v in s.items() if v["lowest_pct"] is not None}
    if not lows:
        return []
    worst = min(lows, key=lows.get)
    below = [f"{m}: {n} {r['viewers'][n]['scores'][m]['pct']}%" for m, v in s.items() for n in v["below"]]
    before = (r.get("before") or {}).get("summary") or {}
    return [_entry("engineering_3d", "3D viewers, engineering checks (D7)",
                   "lowest share of checklist items passed, over the viewers and both judges",
                   ["alpha/names_paths", "troop_d", "demo"], lows[worst], {"n": 0, "right_pct": None},
                   best=f"lowest with {worst}", models=sorted(lows), why=below,
                   closes=["fix the failing items each judge names (reports/equipment3d/engineering/engineering_3d.md),"
                           " or mark an item per source when the source data contradicts it"],
                   extra={"judges": {m: {"machine_pct": lows[m], "mean_pct": s[m]["mean_pct"],
                                       "at_floor": f"{s[m]['at_floor']}/{s[m]['viewers']}"} for m in lows},
                          "before": {m: v.get("lowest_pct") for m, v in before.items()} or None,
                          "per_viewer": {n: {m: sc["pct"] for m, sc in v["scores"].items()}
                                         for n, v in r["viewers"].items()}})]


def sketch_read(reports: Path) -> list[dict]:
    """D10: units and links read from sketches, single lines and risers, against the drawn key. Its measure is the
    lowest of unit recall, unit precision, link recall and link precision (the done-when asks each to reach the
    floor). Nothing is auto-accepted: every unit and link waits in Review for a person."""
    r = _load("sketch_read", reports)
    if not r or not r.get("rows"):
        return []
    rows = [x for x in r["rows"] if x["mode"] == "rules"]
    best = next((x for x in rows if x["label"] == r.get("best")), rows[0] if rows else None)
    if not best:
        return []
    why, closes = [], []
    if (best["lowest_pct"] or 0) < FLOOR:
        why.append(f"Units {best['unit_recall_pct']}% found, {best['unit_precision_pct']}% right; links "
                   f"{best['link_recall_pct']}% found, {best['link_precision_pct']}% right ({best['label']}).")
        closes.append("More legend and line-style rules, and real sketches from projects in the test set.")
    if best["not_working_caught_pct"] is not None and best["not_working_caught_pct"] < 100:
        why.append(f"Caught {best['not_working_caught']} of the sketches that do not form a working system.")
    return [_entry("sketch_read", "Sketches, single lines and risers (D10)",
                   "lowest of unit and link recall and precision, against the drawn key", [r["set"]],
                   best["lowest_pct"], {"n": 0, "right_pct": None, "note": "every unit and link waits in Review for "
                                        "a person"}, best=best["label"], models=_models(r),
                   why=why, closes=closes,
                   extra={"units": {"recall_pct": best["unit_recall_pct"], "precision_pct": best["unit_precision_pct"]},
                          "links": {"recall_pct": best["link_recall_pct"], "precision_pct": best["link_precision_pct"]},
                          "region_pct": best["region_pct"], "not_working_caught": best["not_working_caught"],
                          "false_alarms": best["false_alarms"], "fixed_by_interpret": best["fixed_by_interpret"],
                          "cost_per_sketch_usd": best["cost_per_sketch_usd"], "sketches": r["sketches"],
                          "caveat": "Drawn for this test; the photos are simulated (perspective, light, blur, JPEG).",
                          # by model key (with rules), so the Opus-or-Gemini line can name what the app runs
                          "rows": {**{x["model"]: x["lowest_pct"] for x in rows},
                                   **{x["label"]: x["lowest_pct"] for x in r["rows"] if x["mode"] != "rules"}}})]


# Before and after Opus ---------------------------------------------------------------------------------------------

BASELINE = "accuracy_before_opus.json"  # the page of 2026-11-28, when only the two Gemini models answered
SWITCH_MARGIN = 1.0  # points: Opus must beat the best Gemini setup by this much to become the default
APP_JOB = {"point_class": "point_class", "plan_meaning": "plan_meaning", "sequence_read": "sequence_read",
           "point_bind": "point_bind", "agent": "agent_chat", "sketch_read": "sketch_read"}


def _metric(v) -> float | None:
    return v if v is None or isinstance(v, (int, float)) else v.get("machine_pct", v.get("f1"))


def _row_ok(v) -> bool:
    """A row whose auto-accept band (when it has one) is at least AUTO_TARGET right."""
    return not isinstance(v, dict) or v.get("auto_right_pct") is None or v["auto_right_pct"] >= AUTO_TARGET


def before_after(entry: dict, before: dict | None) -> dict | None:
    """The job's numbers on the baseline page next to today's."""
    if not before:
        return None
    a, b = entry["auto"], before["auto"]
    # The baseline page scored every point-class job exact: compare like with like.
    verified = entry.get("verified_pct") is not None
    now = entry["exact_pct"] if verified else entry["machine_pct"]
    return {"machine_pct": before["machine_pct"], "machine_now_pct": now,
            **({"metric": "exact (the baseline's); today's machine number is verified"} if verified else {}),
            "change_pts": (round(now - before["machine_pct"], 1)
                           if now is not None and before["machine_pct"] is not None else None),
            "best": before["best"], "best_now": entry["best"],
            "auto": {"n": b.get("n"), "share_pct": b.get("share_pct"), "right_pct": b.get("right_pct")},
            "auto_now": {"n": a.get("n"), "share_pct": a.get("share_pct"), "right_pct": a.get("right_pct")}}


def app_default(job: str, not_enabled: dict | None) -> str | None:
    """The model the app asks first for this job today: the first of its chain and contenders that answers. The
    Troop D setup votes (intake/point_ai.py): the strongest pair of the vote pool, one model per family."""
    from ..ai.jobs import VOTE_POOL, get_job
    from ..ai.models import MODELS
    off = not_enabled or {}
    if job == "point_class:troop_d":
        firsts: dict[str, str] = {}
        for k in (k for k in VOTE_POOL if k not in off):
            firsts.setdefault(MODELS[k].family, k)
        if len(firsts) >= 2:
            return "vote:" + "+".join(list(firsts.values())[:2])
    try:
        j = get_job(APP_JOB.get(job.split(":")[0], job.split(":")[0]))  # a model job's entry is its jobs.py id
    except (KeyError, ValueError):
        return None
    return next((m for m in [*j.chain, *j.contender] if m not in off), None)


def opus_vs_gemini(entry: dict, not_enabled: dict | None = None) -> dict | None:
    """Opus alone or as a voter against the best Gemini-only setup, and whether the job should switch to Opus:
    it must win by SWITCH_MARGIN points with an auto-accept band still at AUTO_TARGET."""
    rows = {k: v for k, v in (entry.get("rows") or {}).items() if not k.endswith(" either")}
    opus = {k: v for k, v in rows.items() if "opus" in k}
    gemini = {k: v for k, v in rows.items() if k != "rules alone" and not any(c in k for c in CLAUDE)}
    if not opus or not gemini:
        return None
    o = max(opus, key=lambda k: (_row_ok(opus[k]), _metric(opus[k]) or 0))
    g = max(gemini, key=lambda k: (_row_ok(gemini[k]), _metric(gemini[k]) or 0))
    om, gm = _metric(opus[o]) or 0, _metric(gemini[g]) or 0
    rules = _metric(rows.get("rules alone"))
    # No switch where rules alone beat every model: the model choice changes no delivered class there.
    switch = om - gm >= SWITCH_MARGIN and _row_ok(opus[o]) and not (rules is not None and rules >= max(om, gm))
    today = app_default(entry["job"], not_enabled)
    best = max(om, gm)
    # Without a clear win, keep what the app runs today when it is within the margin of the best; else the best.
    keep = today if today in rows and best - (_metric(rows[today]) or 0) < SWITCH_MARGIN and _row_ok(rows[today]) \
        else (o if om > gm else g)
    if switch:
        says = f"Switch to {o}: {om} vs {gm} for {g} (+{round(om - gm, 1)} points)."
    elif om - gm >= SWITCH_MARGIN:
        says = f"Keep {keep}: {o} leads {g} ({om} vs {gm}), but no model is delivered here."
    elif om > gm:
        says = (f"Keep {keep}: {o} is only {round(om - gm, 1)} points better than {g} ({om} vs {gm}), under the "
                f"{SWITCH_MARGIN:g}-point bar.")
    else:
        says = f"Keep {keep}: {o} scores {om}, {g} {gm}."
    if today and today not in (keep, o) and not switch and today in rows:
        says += f" The app runs {today} today ({_metric(rows[today])}): {keep} is better."
    oa, ga = opus[o], gemini[g]
    if not switch and isinstance(oa, dict) and isinstance(ga, dict) and _row_ok(oa) and abs(om - gm) < SWITCH_MARGIN \
            and (oa.get("auto_n") or 0) > (ga.get("auto_n") or 0):
        says += (f" {o} auto-accepts {oa['auto_n'] - ga['auto_n']} more points ({oa['auto_n']} at "
                 f"{oa['auto_right_pct']}% right vs {ga['auto_n']} at {ga['auto_right_pct']}%).")
    if rules is not None and rules >= max(om, gm):
        says += f" Rules alone ({rules}) beat every model here, so the model choice changes no delivered class."
    return {"opus_best": o, "opus_pct": om, "gemini_best": g, "gemini_pct": gm, "switch": switch,
            "default_today": today, "keep": o if switch else keep, "says": says,
            "rows": {k: _metric(v) for k, v in {**opus, **gemini}.items()}}


def costs(reports: Path) -> dict:
    """Model cost per building, per job and model, from the bake-off reports (cached answers keep the cost of the
    call that made them). A building is one dev set: Troop D for points and sequences (847 points, 5 sequences), the
    average of msu_mbb and itd_d1_lab for floor plans."""
    out: dict[str, dict] = {}
    pc = _load("point_class", reports) or {}
    for r in pc.get("rows", []):
        if r["kind"] == "model" and r.get("cost"):
            out.setdefault("point_class:" + r["set"], {})[r["model"]] = round(r["cost"]["usd"], 4)
    sq = _load("sequence_read", reports) or {}
    for r in sq.get("rows", []):
        if r["kind"] in ("model", "model+rules") and r.get("cost") and r.get("model") and r["set"] == "troop_d":
            out.setdefault("sequence_read", {}).setdefault(r["model"], round(r["cost"]["usd"], 4))
    pm = _load("plan_meaning", reports) or {}
    per: dict[str, list[float]] = {}
    for r in pm.get("rows", []):
        if r.get("model") and r.get("cost") and not r["label"].startswith("all dev sets"):
            per.setdefault(r["model"], []).append(r["cost"]["usd"])
    if per:
        out["plan_meaning"] = {m: round(sum(v) / len(v), 4) for m, v in per.items()}
    ag = _load("agent", reports) or {}
    for r in ag.get("rows", []):
        if r["kind"] == "model" and r.get("usd_per_question") is not None:
            out.setdefault("agent (10 questions)", {})[r["model"]] = round(10 * r["usd_per_question"], 4)
    sk = _load("sketch_read", reports) or {}
    for r in sk.get("rows", []):
        if r["mode"] == "rules" and r.get("cost_per_sketch_usd") is not None:
            out.setdefault("sketch_read (per sketch)", {})[r["model"]] = r["cost_per_sketch_usd"]
    setup = ("point_class:troop_d", "sequence_read", "plan_meaning")
    models = sorted({m for j in setup for m in out.get(j, {})})
    totals = {m: round(sum(out[j].get(m, _member_cost(out[j], m)) for j in setup if j in out), 4) for m in models}
    return {"per_job": out, "setup_per_building": totals,
            "note": "Troop D's setup: point classes, sequences, and one building's floor plans. A vote costs both "
                    "of its models; for the floor plans (no vote) it counts the dearer member."}


def plan_rooms(reports: Path) -> list[dict]:
    """The room outlines check (intake/plan_rooms.py), from scripts/eval_plan_rooms.py's report. The key is a draft
    drawn up by eye and small, and the entry says so."""
    r = _load("plan_rooms", reports)
    if not r or not r.get("rows"):
        return []
    best = max(r["rows"], key=lambda x: (x["exact_pct"] or 0, -x["cost_usd"]))
    auto = {"n": 0, "right_pct": None, "note": "capped below auto-accept: a person confirms every answer",
            "top_band": {"n": best["sure_n"], "right_pct": best["sure_pct"]}}
    return [_entry("plan_rooms", "Room outlines check (floor plans)",
                   f"room numbers drawn outside their room matched to the right room, or rightly left unmatched; "
                   f"{r['n']} numbers, a draft key drawn up by eye, not yet checked by a person",
                   r["sets"], best["exact_pct"], auto, best=f"all dev sets \u00b7 {best['model']}", models=_models(r),
                   rules=r.get("rules_exact_pct"),
                   why=["Too few keyed numbers to say more."], closes=["A key checked by a person, on more buildings."],
                   extra={"rows": {x["model"]: x["exact_pct"] for x in r["rows"]}, "geometry": r.get("geometry")})]


def _member_cost(job_costs: dict, model: str) -> float:
    if model.startswith("vote:"):
        return max((job_costs.get(m, 0.0) for m in model.split(":", 1)[1].split("+")), default=0.0)
    return 0.0


def build(reports: Path = REPORTS, not_enabled: dict[str, str] | None = None) -> dict:
    """The accuracy page from the job reports in `reports`. `not_enabled`: models this GCP project cannot call."""
    jobs = [*point_classes(reports), *plan_meaning(reports), *plan_rooms(reports), *sequence_read(reports), *point_bind(reports),
            *agent(reports), *learning(reports), *point_schedule(reports), *sketch_read(reports),
            *engineering_3d(reports),
            *model_jobs.accuracy_entries(reports, _entry)]  # Q1: every other model job (scoring/model_jobs.py)
    base = _load(BASELINE.removesuffix(".json"), reports)
    before = {j["job"]: j for j in (base or {}).get("jobs", [])}
    for j in jobs:
        if ba := before_after(j, before.get(j["job"])):
            j["before_opus"] = ba
        if ov := opus_vs_gemini(j, not_enabled):
            j["opus"] = ov
    blockers = []
    off = sorted(m for m in (not_enabled or {}) if m in CLAUDE)
    if off:
        blockers.append({"what": "Claude Opus 5.5 is not enabled on the GCP project", "models": off,
                         "detail": (not_enabled or {})["opus"][:200],
                         "fix": "In the Cloud console: Vertex AI → Model Garden → enable Claude Opus 5.5. Then run "
                                "`scripts/eval.py all --fit`."})
    return {"date": date.today().isoformat(), "floor_pct": FLOOR, "auto_target_pct": AUTO_TARGET,
            "summary": {"jobs": len(jobs), "meet_floor": sum(j["meets_floor"] for j in jobs),
                        "auto_meets_target": sum(j["auto_meets_target"] for j in jobs),
                        "below": [j["job"] for j in jobs if j["status"] != "ok"]},
            "blockers": blockers, "jobs": jobs, "cost_per_building": costs(reports),
            "switch_to_opus": [j["job"] for j in jobs if j.get("opus", {}).get("switch")],
            "baseline": (base or {}).get("date")}


def _auto_text(a: dict) -> str:
    if not a.get("n"):
        return "none"
    share = f" ({a['share_pct']}% of points)" if a.get("share_pct") is not None else ""
    return f"{a['n']}{share} at {a['right_pct']}% right"


def print_page(page: dict, out=print) -> None:
    s = page["summary"]
    out(f"\n=== accuracy · {s['jobs']} jobs · {s['meet_floor']} at or above {page['floor_pct']:g}% · "
        f"{s['auto_meets_target']} auto-accept bands at or above {page['auto_target_pct']:g}%")
    for b in page["blockers"]:
        out(f"  BLOCKER  {b['what']} ({', '.join(b['models'])}). {b['fix']}")
    out(f"  {'job':58} {'machine':>8} {'rules':>7}   {'auto-accepted':>22}")
    for j in page["jobs"]:
        a = j["auto"]
        auto = (f"{a['n']} at {a['right_pct']}% right" if a.get("right_pct") is not None else "none")
        flag = "" if j["status"] == "ok" else "  <- below"
        m = "-" if j["machine_pct"] is None else f"{j['machine_pct']}%"
        r = "-" if j["rules_alone_pct"] is None else f"{j['rules_alone_pct']}%"
        note = f"  (verified; exact {j['exact_pct']}%)" if j.get("verified_pct") is not None else ""
        out(f"  {j['title'][:58]:58} {m:>8} {r:>7}   {auto:>22}{flag}{note}")
    if page.get("baseline"):
        out(f"\n  before Opus ({page['baseline']}) -> now")
        for j in page["jobs"]:
            if b := j.get("before_opus"):
                out(f"  {j['title'][:58]:58} {b['machine_pct']}% -> {b['machine_now_pct']}%   auto "
                    f"{_auto_text(b['auto'])} -> {_auto_text(b['auto_now'])}")
    if any(j.get("opus") for j in page["jobs"]):
        out("\n  Opus vs Gemini")
        for j in page["jobs"]:
            if o := j.get("opus"):
                out(f"  {j['title'][:58]:58} {'SWITCH' if o['switch'] else 'keep  '}  (today {o['default_today']}) "
                    f"{o['says']}")
    if c := page.get("cost_per_building"):
        out("\n  model cost per building (USD)")
        for job, by in c["per_job"].items():
            out(f"  {job:40} " + "  ".join(f"{m} ${v}" for m, v in sorted(by.items(), key=lambda x: x[1])))
        out(f"  {'setup total (Troop D)':40} " + "  ".join(
            f"{m} ${v}" for m, v in sorted(c["setup_per_building"].items(), key=lambda x: x[1])))
    for j in page["jobs"]:
        if j["status"] == "ok":
            continue
        out(f"\n  {j['title']}: {j['machine_pct']}% ({j['best']})")
        for w in j["why"]:
            out(f"    why     {w}")
        for c in j["closes"]:
            out(f"    closes  {c}")


def write(page: dict, reports: Path = REPORTS) -> Path:
    reports.mkdir(parents=True, exist_ok=True)
    p = reports / "accuracy.json"
    p.write_text(json.dumps(page, indent=1) + "\n")
    return p
