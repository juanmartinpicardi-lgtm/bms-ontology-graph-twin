"""Engineering check on the 3D viewers (D7): render each viewer, check the data items in code, and ask both judges
(Gemini Hydrogen and Claude Opus 5.5) to mark every applicable checklist item pass or fail from the renders.

    .venv/bin/python scripts/engineering_check.py                       every viewer, both judges
    .venv/bin/python scripts/engineering_check.py --only ahu chiller    some viewers (the report keeps the others)
    .venv/bin/python scripts/engineering_check.py --models opus         one judge
    .venv/bin/python scripts/engineering_check.py --no-model            render and run the data checks only

Checklists: knowledge_model/engineering_checks/ (scoring/engineering.py says how they are scored). Writes
reports/eval/engineering_3d.json (read by the accuracy page) and reports/equipment3d/engineering/ (the renders and
engineering_3d.md). Dev sets only (Alpha, Troop D, the demo exports), the same units as scripts/render_check.py.
Every model call is logged in llm_calls (job "engineering_check") of --db.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

import render_check as rc  # noqa: E402
from projectmodel.ai.calls import ModelError, ModelRequest, default_router  # noqa: E402
from projectmodel.ai.models import MODELS  # noqa: E402
from projectmodel.db.store import Store  # noqa: E402
from projectmodel.equipment_view import render_html  # noqa: E402
from projectmodel.headless import Browser, file_url  # noqa: E402
from projectmodel.plant_view import render_html as plant_html  # noqa: E402
from projectmodel.scoring import engineering as eng  # noqa: E402

OUT = ROOT / "reports/equipment3d/engineering"
JUDGES = ["hydrogen", "opus"]


def shoot(b: Browser, name: str, html: str, plant: bool) -> dict:
    """Render the page; take the views the judges see; read the parts and the assumed marks."""
    page_path = OUT / f"{name}.html"
    page_path.write_text(html)
    p = b.open(file_url(page_path, theme="dark"))
    r = {"page": str(page_path.relative_to(ROOT)), "shots": []}
    try:
        p.wait_ready(settle=2.0)
        r["shots"].append(("hero", p.screenshot(OUT / f"{name}_hero.png")))
        if plant:
            p.command("set_view", {"view": "air"})
            time.sleep(1.5)
            r["shots"].append(("air", p.screenshot(OUT / f"{name}_air.png")))
            p.command("set_view", {"view": "water"})
        else:
            p.command("set_view", {"view": "front"})
            time.sleep(1.5)
            r["shots"].append(("front", p.screenshot(OUT / f"{name}_front.png")))
            p.command("set_view", {"view": "hero"})
        p.command("explode", {"amount": 0.55})
        p.command("xray", {"on": True})
        time.sleep(1.5)
        r["shots"].append(("xray", p.screenshot(OUT / f"{name}_xray.png")))
        try:
            r["parts"] = p.command("parts").get("result")
        except Exception as e:  # an older page without the command: the traceability check fails and says so
            r["parts"] = None
            r["parts_error"] = str(e)[:200]
        r["assumed_shown"] = p.eval("(() => { const el = document.querySelector('[data-assumed]');"
                                    " return el ? JSON.parse(el.dataset.assumed) : null; })()")
        r["errors"] = p.errors()[:10]
    except Exception as e:
        r["error"] = f"{type(e).__name__}: {e}"[:500]
    p.close()
    return r


def ask(model: str, prompt: str, shots: list[Path], store: Store, name: str) -> dict:
    content = [{"type": "text", "text": prompt}] + [rc.image_block(s) for s in shots]
    req = ModelRequest(system="You are a senior HVAC controls engineer. Be exact and short.",
                       messages=[{"role": "user", "content": content}], max_tokens=16000, json_schema=eng.SCHEMA)
    try:
        resp = default_router().call(model, req, job="engineering_check", prompt=f"engineering_check:{name}",
                                     store=store)
        return {"json": resp.json, "cost_usd": resp.cost_usd, "latency_s": resp.latency_s}
    except ModelError as e:  # a cut-off or malformed answer is the call failing, not the drawing: ask once more
        first = str(e)[:200]
    # second try: no structured output, the schema in the prompt, the verdicts read field by field from the text
    content[0] = {"type": "text", "text": prompt + "\n\nJSON schema of the answer: " + json.dumps(eng.SCHEMA)}
    req = ModelRequest(system=req.system, messages=[{"role": "user", "content": content}], max_tokens=16000)
    resp = default_router().call(model, req, job="engineering_check", prompt=f"engineering_check:{name}:retry",
                                 store=store)
    return {"json": eng.lenient_answer(resp.text), "cost_usd": resp.cost_usd, "latency_s": resp.latency_s,
            "retried": first}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--only", nargs="*", help="viewers to check (templates, and 'plant')")
    ap.add_argument("--models", nargs="+", default=JUDGES, choices=sorted(MODELS), help="the judges")
    ap.add_argument("--no-model", action="store_true", help="render and run the data checks only")
    ap.add_argument("--db", default=str(ROOT / "data/kg.sqlite"), help="store whose llm_calls logs the calls")
    args = ap.parse_args()
    only = set(args.only) if args.only else None
    OUT.mkdir(parents=True, exist_ok=True)
    lists, per_source = eng.load_checklists(), eng.load_per_source()
    payloads = rc.payloads(only, True)

    rendered = {}
    with Browser() as b:
        for name, payload in payloads.items():
            plant = name == "plant"
            html = plant_html(payload) if plant else render_html(payload)
            rendered[name] = shoot(b, name, html, plant)
            print(f"{name:15} rendered" + (f"  ERROR {rendered[name]['error']}" if "error" in rendered[name] else ""),
                  flush=True)

    # what each viewer's judges are asked
    jobs = {}
    for name, payload in payloads.items():
        plant = name == "plant"
        facts = eng.plant_facts(payload) if plant else eng.unit_facts(payload)
        pts = eng.source_points(payload, plant)
        cl = lists[name]
        judged = [it for it in cl["items"] if it.get("how") != "data" and eng.applies(it, facts)
                  and it["id"] not in per_source.get(name, {})]
        r = rendered[name]
        if plant:
            label, cls = payload["system"]["label"], payload["system"].get("cls") or ""
        else:
            label, cls = payload["equipment"]["label"], payload["equipment"].get("cls") or ""
        prompt = eng.judge_prompt(cl["title"], label, cls, facts, pts, judged, [s for s, _ in r["shots"]])
        jobs[name] = {"facts": facts, "points": pts, "judged": judged, "prompt": prompt,
                      "shots": [path for _, path in r["shots"]]}

    answers = {m: {} for m in args.models}
    if not args.no_model:
        def run(model):
            store = Store(args.db)  # one connection per thread
            for name, j in jobs.items():
                if "error" in rendered[name]:
                    continue
                try:
                    answers[model][name] = ask(model, j["prompt"], j["shots"], store, name)
                except Exception as e:  # one failed call does not stop the run: that viewer's items fail, saying why
                    answers[model][name] = {"json": None, "error": f"{type(e).__name__}: {e}"[:300]}
                a = answers[model][name]
                print(f"{name:15} {model:9} " + ("ERROR " + a["error"] if a.get("error")
                                                 else f"{a.get('latency_s', 0):.0f} s ${a.get('cost_usd') or 0:.3f}"),
                      flush=True)
        with ThreadPoolExecutor(len(args.models)) as ex:
            list(ex.map(run, args.models))

    old = json.loads(eng.REPORT.read_text()) if eng.REPORT.exists() else {}
    viewers = dict(old.get("viewers", {}))
    for name, j in jobs.items():
        r = rendered[name]
        data = eng.data_checks(j["points"], r.get("parts"), r.get("assumed_shown"))
        judged = {m: eng.read_verdicts(answers[m].get(name, {}).get("json"), j["judged"]) for m in args.models
                  if not args.no_model}
        prev = old.get("viewers", {}).get(name)
        if prev:  # judges not asked this time keep their last verdicts (all of them with --no-model, marked stale)
            for m in old.get("judges", []):
                if m not in judged:
                    judged[m] = {r2["id"]: r2["verdicts"][m] for r2 in prev["items"] if r2.get("verdicts", {}).get(m)}
        res = eng.viewer_result(name, lists[name], j["facts"], per_source.get(name, {}), data, judged)
        res["shots"] = [str(p.relative_to(ROOT)) for p in j["shots"]]
        res["info"] = {**(prev or {}).get("info", {}),
                       **{m: {k: (answers[m].get(name, {}).get("json") or {}).get(k) for k in ("realism", "legibility")}
                          for m in args.models if not args.no_model}}
        res["calls"] = {**(prev or {}).get("calls", {}),
                        **{m: {k: answers[m].get(name, {}).get(k) for k in ("cost_usd", "latency_s", "error", "retried")}
                           for m in args.models if not args.no_model}}
        if args.no_model:
            res["stale"] = True
        if "error" in r:
            res["error"] = r["error"]
        viewers[name] = res
    judges = sorted(set(old.get("judges", [])) | (set() if args.no_model else set(args.models)))
    path = eng.write({"viewers": viewers, "judges": judges, "before": old.get("before")})
    page = json.loads(path.read_text())
    (OUT / "engineering_3d.md").write_text(eng.markdown(page))
    for n, v in viewers.items():
        print(f"{n:15} " + "  ".join(f"{m} {s['pct']}% ({s['passed']}/{s['scored']})" for m, s in v["scores"].items())
              + (f"  per source {v['per_source']}" if v["per_source"] else ""))
    for m, s in page["summary"].items():
        print(f"{m}: lowest {s['lowest_pct']}%, mean {s['mean_pct']}%, {s['at_floor']}/{s['viewers']} at the floor"
              + (f"; below: {', '.join(s['below'])}" if s["below"] else ""))
    print(f"wrote {path.relative_to(ROOT)} and {(OUT / 'engineering_3d.md').relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
