"""Engineering checks on the 3D viewers (D7): does the drawing say what an engineer would check, not does it look real.

The checklists in knowledge_model/engineering_checks/ were written from standard practice (ASHRAE Guideline 36, the
ASHRAE Handbook, HI, ASME IV, NEC, utility metering) before the renders were looked at. Per viewer:

  applicable   an item applies when its `when` facts hold for this unit. Facts come from the source: the viewer's
               variant flags (derived from the points) and `has:<role>` for every template slot with a source point
  data items   `how: data`, checked here from the payload and the page's `parts` command, not by a judge
  judged items every other item, marked pass or fail by each judge from the renders ("can't tell" is a fail)
  per source   items the source data contradicts (knowledge_model/engineering_checks/per_source.yaml), left out of the
               score and listed with the reason

Score = passed / scored, per viewer and per judge. Floor 85% on every viewer (scoring/accuracy.py FLOOR); aim 100%.
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[3]
CHECKS = ROOT / "knowledge_model/engineering_checks"
REPORT = ROOT / "reports/eval/engineering_3d.json"
FLOOR = 85.0
VERDICTS = ("pass", "fail")


def load_checklists(folder: Path = CHECKS) -> dict[str, dict]:
    """{viewer: {"title", "basis", "items"}}: the viewer's own items after the common ones."""
    common = yaml.safe_load((folder / "_common.yaml").read_text())["items"]
    out = {}
    for f in sorted(folder.glob("*.yaml")):
        if f.name.startswith("_") or f.name == "per_source.yaml":
            continue
        d = yaml.safe_load(f.read_text())
        out[d["viewer"]] = {"title": d["title"], "basis": d.get("basis", []), "items": [*common, *d["items"]]}
    return out


def load_per_source(folder: Path = CHECKS) -> dict[str, dict[str, dict]]:
    return yaml.safe_load((folder / "per_source.yaml").read_text()) or {}


def _when(item: dict) -> list[str]:
    w = item.get("when")
    return [w] if isinstance(w, str) else list(w or [])


def applies(item: dict, facts: set[str]) -> bool:
    """No `when`: always. Otherwise any of its facts holds."""
    w = _when(item)
    return not w or any(f in facts for f in w)


def unit_facts(payload: dict) -> set[str]:
    """What the source says about one unit: its true variant flags (string values as key=value) and has:<role> for
    every slot that holds a source point."""
    facts = set()
    for k, v in (payload.get("variant") or {}).items():
        if v is True:
            facts.add(k)
        elif isinstance(v, str):
            facts.add(f"{k}={v}")
    facts |= {f"has:{s['role']}" for s in payload.get("slots", []) if s.get("points")}
    return facts


def plant_facts(payload: dict) -> set[str]:
    """The plant's facts: unit:<template> for each drawn unit, chiller:<flag> for its chillers' true flags."""
    facts = set()
    for u in payload.get("units", []):
        facts.add(f"unit:{u['template']}")
        if u["template"] == "chiller":
            facts |= {f"chiller:{f}" for f in unit_facts(u["payload"]) if not f.startswith("has:")}
    return facts


def source_points(payload: dict, plant: bool) -> list[dict]:
    """The source points the drawing should carry: label, class, where it came from."""
    if not plant:
        return [{"label": p["label"], "cls": p["cls"], "prov": p.get("prov") or {}} for p in payload["points"].values()]
    out = [{"label": p["label"], "cls": p["cls"], "prov": p.get("prov") or {}, "unit": "plant"}
           for p in payload["points"].values()]
    for u in payload["units"]:
        out += [{"label": p["label"], "cls": p["cls"], "prov": p.get("prov") or {}, "unit": u["label"]}
                for p in u["payload"]["points"].values()]
    return out


# Parts that are the unit's body or its connections, not components a point could evidence.
CONTEXT_PARTS = {"casing", "building_ref", "supply_duct", "return_duct", "discharge_duct", "inlet_duct", "exhaust_duct",
                 "duct", "curb", "roof", "zone", "ceiling", "wall", "base", "skid", "pipes", "piping"}


def is_context(name: str) -> bool:
    head = name.split(".")[0]
    return head in CONTEXT_PARTS or head.endswith(("_duct", "_pipe", "_header", "_main")) or head.startswith("unit:")


def data_checks(points: list[dict], parts: list[dict] | None, assumed_shown: list[str] | None) -> dict[str, dict]:
    """The `how: data` items. `parts`: the page's `parts` command (name, points on it); `assumed_shown`: the part
    names the page marks as assumed (None when the page marks none)."""
    out = {}
    missing = [p["label"] for p in points
               if not (p["prov"].get("source_file") and p["prov"].get("source_ref") and p["prov"].get("method"))]
    out["trace.points"] = {"verdict": "pass" if not missing else "fail",
                           "why": f"{len(points)} points, each with source file, row or path and method" if not missing
                           else f"{len(missing)} of {len(points)} points lack a source or method: {', '.join(missing[:8])}"}
    if parts is None:
        out["trace.assumed"] = {"verdict": "fail", "why": "the page does not list its parts"}
        return out
    bare = sorted({(p.get("unit") or "") + ("/" if p.get("unit") else "") + p["name"] for p in parts
                   if not p["points"] and not is_context(p["name"])})
    shown = set(assumed_shown or [])
    unmarked = [n for n in bare if n.split("/")[-1] not in shown and n not in shown]
    out["trace.assumed"] = {"verdict": "pass" if not unmarked else "fail",
                            "why": (f"{len(bare)} components with no source point, all marked assumed" if not unmarked
                                    else f"{len(unmarked)} of {len(bare)} components with no source point are not marked "
                                         f"assumed: {', '.join(unmarked[:10])}"),
                            "assumed": bare}
    return out


# The judges -----------------------------------------------------------------------------------------------------------

PROMPT = """You are checking a 3D drawing of HVAC equipment for engineering correctness, as a senior HVAC controls
engineer would check a controls drawing. Looks do not matter here; what the drawing says does.

Equipment: {title}. Unit: {label} ({cls}).
What the source data says about it: {facts}.
Source points ({n}): {points}

Images: {images}

For each check below, answer "pass" only if the images show it is true. If it is false, or the images do not show
enough to tell, answer "fail" and say in one short sentence what is wrong or missing and where. Judge only what the
check says. A check that names points (a command, a status, a power reading) asks only about those the source
has: points it names that are not in the source points list are not required, and the drawing must not invent them.
Also give, for information only, realism and legibility from 1 to 5.

Checks:
{checks}

Answer as JSON."""

SCHEMA = {
    "type": "object",
    "properties": {
        "items": {"type": "array", "items": {"type": "object", "properties": {
            "id": {"type": "string"}, "verdict": {"type": "string", "enum": list(VERDICTS)},
            "why": {"type": "string"}}, "required": ["id", "verdict", "why"]}},
        "realism": {"type": "integer"}, "legibility": {"type": "integer"},
    },
    "required": ["items", "realism", "legibility"],
}

IMAGES = {"hero": "the unit in its normal view with its point cards", "front": "the same from the front",
          "xray": "X-ray with the parts pulled apart (functional parts solid, covers ghosted)",
          "water": "the plant's water side", "air": "the plant's air side (air handler, terminal units)"}


def judge_prompt(title: str, label: str, cls: str, facts: set[str], points: list[dict], items: list[dict],
                 shots: list[str]) -> str:
    pts = "; ".join(f"{p['label']}" + (f" [{p['cls']}]" if p.get("cls") else "") +
                    (f" on {p['unit']}" if p.get("unit") else "") for p in points[:160])
    if len(points) > 160:
        pts += f"; and {len(points) - 160} more"
    images = " ".join(f"Image {i + 1}: {IMAGES.get(s, s)}." for i, s in enumerate(shots))
    return PROMPT.format(title=title, label=label, cls=cls or "class not given",
                         facts=", ".join(sorted(facts)) or "nothing beyond the points", n=len(points), points=pts,
                         images=images, checks="\n".join(f"- {it['id']}: {it['check']}" for it in items))


def lenient_answer(text: str) -> dict:
    """The verdicts in a judge's text when its JSON is malformed (a stray key, a cut-off end): each item's id,
    verdict and why read field by field. Items it cannot read are left out (and so fail)."""
    import re
    items = [{"id": m[0], "verdict": m[1], "why": json.loads(f'"{m[2]}"')} for m in re.findall(
        r'"id"\s*:\s*"([^"]+)"[^{}]*?"verdict"\s*:\s*"(pass|fail)"[^{}]*?"why"\s*:\s*"((?:[^"\\]|\\.)*)"', text)]
    out = {"items": items}
    for k in ("realism", "legibility"):
        if m := re.search(rf'"{k}"\s*:\s*(\d)', text):
            out[k] = int(m[1])
    return out


def read_verdicts(answer: dict | None, items: list[dict]) -> dict[str, dict]:
    """The judge's verdict per item; an item it left out, or answered with anything but pass/fail, is a fail."""
    got = {a.get("id"): a for a in (answer or {}).get("items", []) if isinstance(a, dict)}
    out = {}
    for it in items:
        a = got.get(it["id"])
        v = (a or {}).get("verdict")
        out[it["id"]] = {"verdict": v if v in VERDICTS else "fail",
                         "why": (a or {}).get("why") or "the judge gave no answer for this check"}
    return out


# Scoring --------------------------------------------------------------------------------------------------------------

def viewer_result(viewer: str, checklist: dict, facts: set[str], per_source: dict[str, dict], data: dict[str, dict],
                  judged: dict[str, dict[str, dict]]) -> dict:
    """One viewer: every item with its status and each judge's verdict, and the score per judge.
    `judged`: {model: {item id: {"verdict", "why"}}}; data items count the same for every judge."""
    rows, scores = [], {}
    for it in checklist["items"]:
        row = {"id": it["id"], "check": it["check"], "basis": it.get("basis"), "how": it.get("how", "render")}
        if not applies(it, facts):
            row["status"] = "not applicable"
        elif it["id"] in per_source:
            row["status"] = "per source"
            row["per_source"] = per_source[it["id"]]
        else:
            row["status"] = "scored"
            if row["how"] == "data":
                row["data"] = data.get(it["id"], {"verdict": "fail", "why": "not checked"})
            else:
                row["verdicts"] = {m: v.get(it["id"], {"verdict": "fail", "why": "not judged"})
                                   for m, v in judged.items()}
        rows.append(row)
    scored = [r for r in rows if r["status"] == "scored"]
    for m in judged:
        ok = sum(1 for r in scored if (r.get("data") or r["verdicts"][m])["verdict"] == "pass")
        scores[m] = {"passed": ok, "scored": len(scored), "pct": round(100 * ok / len(scored), 1) if scored else None}
    return {"viewer": viewer, "title": checklist["title"], "facts": sorted(facts), "items": rows, "scores": scores,
            "per_source": sum(1 for r in rows if r["status"] == "per source"),
            "not_applicable": sum(1 for r in rows if r["status"] == "not applicable")}


def summary(viewers: dict[str, dict]) -> dict:
    models = sorted({m for v in viewers.values() for m in v.get("scores", {})})
    out = {}
    for m in models:
        pcts = {n: v["scores"][m]["pct"] for n, v in viewers.items() if v.get("scores", {}).get(m)}
        vals = [p for p in pcts.values() if p is not None]
        out[m] = {"lowest_pct": min(vals) if vals else None, "mean_pct": round(sum(vals) / len(vals), 1) if vals else None,
                  "at_floor": sum(1 for p in vals if p >= FLOOR), "viewers": len(vals),
                  "below": sorted(n for n, p in pcts.items() if p is not None and p < FLOOR)}
    return out


def write(results: dict, path: Path = REPORT) -> Path:
    page = {"date": date.today().isoformat(), "floor_pct": FLOOR, "judges": sorted(results.get("judges", [])),
            "viewers": results["viewers"], "summary": summary(results["viewers"])}
    if results.get("before"):
        page["before"] = results["before"]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(page, indent=2))
    return path


def markdown(page: dict) -> str:
    judges = page["judges"]
    lines = ["# Engineering checks on the 3D viewers", "",
             f"Share of checks passed per viewer and judge (floor {page['floor_pct']:g}%). Checklists: "
             "knowledge_model/engineering_checks/. Realism and legibility are for information only.", "",
             "| Viewer | " + " | ".join(judges) + " | Per source | Realism / legibility |",
             "|---|" + "---|" * len(judges) + "---|---|"]
    for n, v in page["viewers"].items():
        cells = []
        for m in judges:
            s = v.get("scores", {}).get(m)
            cells.append(f"{s['pct']}% ({s['passed']}/{s['scored']})" if s else "—")
        info = " · ".join(f"{m} {v.get('info', {}).get(m, {}).get('realism', '—')}/"
                          f"{v.get('info', {}).get(m, {}).get('legibility', '—')}" for m in judges)
        lines.append(f"| {n} | " + " | ".join(cells) + f" | {v.get('per_source', 0)} | {info} |")
    for n, v in page["viewers"].items():
        fails = []
        for r in v.get("items", []):
            if r["status"] == "per source":
                fails.append(f"- `{r['id']}` per source: {r['per_source'].get('reason')}")
                continue
            if r["status"] != "scored":
                continue
            if r.get("data") and r["data"]["verdict"] != "pass":
                fails.append(f"- `{r['id']}` (data): {r['data']['why']}")
            for m, vd in (r.get("verdicts") or {}).items():
                if vd["verdict"] != "pass":
                    fails.append(f"- `{r['id']}` ({m}): {vd['why']}")
        if fails:
            lines += ["", f"## {n}", "", *fails]
    return "\n".join(lines) + "\n"
