"""Render check for the 3D viewers: draw every equipment builder (and the plant view) in headless Chrome, take
screenshots, and ask a vision model on Vertex AI what looks wrong next to the real unit. Then fix the builder and run
it again.

    .venv/bin/python scripts/render_check.py                      every builder + Troop D's plant, with the model
    .venv/bin/python scripts/render_check.py --only chiller pump  some builders
    .venv/bin/python scripts/render_check.py --no-model           screenshots, load time and fps only

Writes reports/equipment3d/render_check/: <name>.html (the page), <name>_hero.png and <name>_xray.png, and
render_check.json / render_check.md (load time, fps, console errors, the model's scores and findings). A partial run
updates the viewers it checked and keeps the rest.

Sources (dev sets only): Alpha names+paths (AHU, VAV, chiller, boiler, pump, tower, heat exchanger, exhaust fan,
meter), Troop D (reheat VAV, unit heater, split system, and the plant view), and two small demo exports in
tests/fixtures (FCU, RTU); the equipment library's families with no project unit there (coil, lab valve, fume
hood, humidifier, VFD, hydronic specialty, water treatment) from their representative library entry, and any library
entry named in --only (e.g. --only car-mon-wxs-100). Reference pictures: any image in docs/reference/equipment/ named after the template
(e.g. chiller.jpg), plus the TVDA screenshots in reports/equipment3d/tvda/ as the quality bar for the RTU and the
plant. Every model call is logged in llm_calls (job "render_check") of --db. Models: Gemini Hydrogen by default,
Argon or Claude Opus 5.5 with --model (the only models in ai/models.py).
"""

import argparse
import base64
import json
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from projectmodel.adapters.haystack import read_blind_export  # noqa: E402
from projectmodel.ai.calls import ModelRequest, default_router  # noqa: E402
from projectmodel.ai.models import MODELS  # noqa: E402
from projectmodel.db.store import Store  # noqa: E402
from projectmodel.graphics.coverage import DRAWN_3D  # noqa: E402
from projectmodel.equipment_view import equipment_payload, load_anchors, node_template, render_html  # noqa: E402
from projectmodel.headless import Browser, file_url  # noqa: E402
from projectmodel.knowledge_model import load_knowledge_model  # noqa: E402
from projectmodel.mapper.pipeline import Mapper  # noqa: E402
from projectmodel.tree import build_tree  # noqa: E402

OUT = ROOT / "reports/equipment3d/render_check"
REFS = ROOT / "docs/reference/equipment"
TVDA = ROOT / "reports/equipment3d/tvda"
TVDA_FOR = {"rtu": ["rtu_overview.jpg", "rtu_xray.jpg"], "plant": ["plant_overview.jpg", "plant_xray.jpg"]}

# What a real unit of each type shows from the outside: what the model checks the render against.
REAL = {
    "ahu": "a factory-built air handler: long rectangular sectioned casing on a base rail, access doors with hinges "
           "and handles, outside air and return dampers into a mixing box, filter rack, cooling and heating coils "
           "with copper headers, valves and piping, a plenum or housed supply fan with motor and VFD, supply duct",
    "vav": "a VAV terminal box: sheet metal box, round inlet collar with flow cross, damper actuator and controller "
           "on the side, rectangular outlet, duct to it from the main",
    "rvav": "a VAV box with a reheat coil on its outlet (hot water: coil, two pipes, control valve; electric: heater "
            "box with its control panel), possibly fan-powered (fan and plenum inlet): inlet collar, actuator, "
            "controller. Draw what the points say, not a guess",
    "fcu": "a fan coil unit: compact cabinet, blower, coil with piping and valves, drain pan, filter, return grille",
    "chiller": "a water-cooled or air-cooled chiller: evaporator and condenser shells (or condenser coils and fans "
               "on top), compressors, control panel, chilled water nozzles with flanges, insulation on the cold side",
    "boiler": "a packaged hot water boiler: cabinet or firetube shell, burner, flue stack, supply and return nozzles, "
              "control panel, gas train",
    "pump": "an end-suction or inline circulating pump: volute casing, motor, coupling guard, base, suction and "
            "discharge pipes with valves and gauges, VFD near it",
    "cooling_tower": "a cooling tower: box casing with louvers, fan stack and fan on top, basin, piping",
    "heat_exchanger": "a plate heat exchanger (frame, plates, tie bolts, four nozzles) or, for steam to hot water, a "
                      "shell-and-tube converter (shell on saddles, tube bundle, steam inlet, condensate outlet, two "
                      "water nozzles)",
    "exhaust_fan": "a roof exhaust fan: dome or upblast hood on a curb, motor, damper",
    "unit_heater": "a hydronic or electric unit heater: small box hung high, fan at the back, louvers in front",
    "split_system": "a split system: outdoor condensing unit with fan grille and indoor fan coil, refrigerant lines",
    "meter": "a utility meter: meter body on a pipe or electrical enclosure with a display",
    "rtu": "a packaged rooftop unit: long cabinet on a roof curb, condenser coils with fans on top, outside air "
           "hood with economizer dampers, compressors, supply and return openings down into the curb",
    # the equipment library's families (no project unit in the dev sets: drawn from the library's entries)
    "coil": "a duct water coil (booster or reheat coil): galvanised casing between two duct sections, aluminium "
            "fins and copper tubes across the air, headers with supply in at the bottom of the leaving-air side and "
            "return out at the top of the entering-air side, a two-way control valve on the return",
    "lab_valve": "a venturi air valve (Phoenix Controls): round spun aluminium body, a spring-loaded cone on a shaft "
                 "inside it, an electric actuator and lever outside, a valve controller on the body, round duct "
                 "either side; a dual valve is two bodies side by side",
    "fume_hood": "a laboratory exhaust hood: a benchtop fume hood (cabinet, vertical sash, airfoil sill, baffles, "
                 "monitor, exhaust collar), a canopy hood over a bench, or a snorkel exhaust arm with a capture bell; "
                 "the exhaust duct rises to an exhaust valve",
    "humidifier": "a steam humidifier: a gas-fired floor cabinet with a flue (or an electric wall-mounted cabinet), "
                  "a steam hose rising to a dispersion tube across the duct, make-up water and drain, a high-limit "
                  "humidistat downstream in the duct",
    "vfd": "a variable frequency drive: wall-mounted enclosure with keypad and heat sink, a disconnect switch beside "
           "it, line power and motor cable in separate conduits, the motor it drives",
    "hydronic_specialty": "a hydronic specialty: a tangential air separator (vertical vessel, tangential nozzles, "
                          "vent on top, blowdown), an inline air-and-dirt separator, or a bladder expansion tank on "
                          "a ring base with a charge valve on top",
    "water_treatment": "a glycol make-up package: a poly tank on a skid, a small feed pump, a pressure switch on "
                       "the discharge, a low-level switch in the tank and a controller",
    "plant": "a chilled water plant room: chillers side by side, pumps in a row on bases, headers with valves, "
             "insulated chilled water pipes, the air handler it serves and the ducts to the zones",
}

PROMPT = """You review a 3D render of HVAC equipment drawn by code for building engineers.
Real unit: {real}.
The first image is the render. {refs}
Judge it on: realism (does it read as this real unit, proportions, the parts a real one has), legibility (can an
engineer tell parts, flows and labels apart; overlapping or clipped labels), and finish (lighting, materials, scale,
camera framing). List concrete problems an engineer would notice, most important first, each with where it is and
what to change in the geometry or the view. Do not praise. Answer as JSON."""

SCHEMA = {
    "type": "object",
    "properties": {
        "realism": {"type": "integer", "description": "1 (unrecognisable) to 5 (looks like the real unit)"},
        "legibility": {"type": "integer", "description": "1 to 5"},
        "finish": {"type": "integer", "description": "1 to 5"},
        "findings": {"type": "array", "items": {"type": "object", "properties": {
            "severity": {"type": "string", "enum": ["high", "medium", "low"]},
            "what": {"type": "string"}, "where": {"type": "string"}, "fix": {"type": "string"}},
            "required": ["severity", "what", "fix"]}},
    },
    "required": ["realism", "legibility", "finish", "findings"],
}


def image_block(path: Path) -> dict:
    media = "image/png" if path.suffix == ".png" else "image/jpeg"
    return {"type": "image", "source": {"type": "base64", "media_type": media,
                                        "data": base64.b64encode(path.read_bytes()).decode()}}


def references(name: str) -> list[Path]:
    own = sorted(REFS.glob(f"{name}*.*")) if REFS.exists() else []
    return [p for p in own if p.suffix.lower() in (".png", ".jpg", ".jpeg")] + \
        [TVDA / f for f in TVDA_FOR.get(name, []) if (TVDA / f).exists()]


def pages(only: set[str] | None, troop_d: bool) -> tuple[dict[str, str], dict[str, str]]:
    """One page per builder: {name: html}, and each page's template. The first equipment of each template, in natural
    order."""
    from projectmodel.plant_view import render_html as plant_html
    ps = payloads(only, troop_d)
    return ({n: (plant_html(p) if n == "plant" else render_html(p)) for n, p in ps.items()},
            {n: p.get("equipment", {}).get("template") for n, p in ps.items() if n != "plant"})


def payloads(only: set[str] | None, troop_d: bool) -> dict[str, dict]:
    """One payload per builder: {name: payload} (the plant's under "plant")."""
    km, anchors, s = load_knowledge_model(), load_anchors(), Store(":memory:")
    Mapper(km).run(read_blind_export(ROOT / "data/blind/alpha/names_paths.csv"), s, "alpha/names_paths")
    for d in ("fcu_demo", "rtu_demo"):
        Mapper(km).run(read_blind_export(ROOT / f"tests/fixtures/{d}/names_paths.csv"), s, f"demo/{d}")
    sources = [(s, "alpha/names_paths"), (s, "demo/fcu_demo"), (s, "demo/rtu_demo")]
    td = None
    if troop_d and (only is None or only & {"rvav", "unit_heater", "split_system", "plant"}):
        from projectmodel.export.run import troop_d_store
        td = troop_d_store()
        sources.append(td)
    out = {}
    for store, project in sources:
        tree = build_tree(store, project)
        firsts = {}
        for n in sorted((n for n in tree.by_id.values() if n.kind == "equipment"),
                        key=lambda n: [int(t) if t.isdigit() else t for t in re.split(r"(\d+)", n.id)]):
            t = getattr(node_template(n, km), "id", None)
            if t in anchors and not t.startswith("_") and t not in out and t not in firsts:
                firsts[t] = n.id
        for t, eid in firsts.items():
            if only is None or t in only:
                out[t] = equipment_payload(store, project, eid, km, anchors, tree, pin_all=True)
    # templates with no project unit in these sets (the equipment library's families): the library's
    # representative entry, as the Equipment library page draws it; `--only <entry id>` draws one entry
    from projectmodel.equipment_library.catalog import load_library
    from projectmodel.equipment_library.workspace import graphic_payload
    lib = load_library(km=km)
    for t in sorted(DRAWN_3D):
        if t in out or (only is not None and t not in only):
            continue
        ids = sorted((e.id for e in lib.entries.values() if e.template == t), key=lambda i: not i.startswith("representative-"))
        if ids:
            out[t] = graphic_payload(lib.entries[ids[0]], km)
    for eid in sorted((only or set()) & set(lib.entries)):
        out[eid] = graphic_payload(lib.entries[eid], km)
    if td and (only is None or "plant" in only):
        from projectmodel.plant_view import plant_payload
        out["plant"] = plant_payload(td[0], td[1], km, anchors=anchors)
    return out


def critique(name: str, shots: list[Path], model: str, store: Store, template: str | None = None) -> dict:
    refs = references(name)
    ref_text = (f"The next {len(refs)} image(s) are references: real units or the best competitor viewer, the bar "
                "to reach." if refs else "No reference image: compare with the real unit described above.")
    if len(shots) > 1:
        ref_text = "The second image is the same render in X-ray with the parts pulled apart. " + ref_text
    real = REAL.get(name) or REAL.get(template or "", name)
    content = [{"type": "text", "text": PROMPT.format(real=real, refs=ref_text)}]
    content += [image_block(p) for p in shots + refs]
    req = ModelRequest(system="You are a senior HVAC engineer and 3D artist. Be specific and short.",
                       messages=[{"role": "user", "content": content}], max_tokens=8000, json_schema=SCHEMA)
    resp = default_router().call(model, req, job="render_check", prompt=f"render_check:{name}", store=store)
    return {**(resp.json or {}), "model": model, "cost_usd": resp.cost_usd, "latency_s": resp.latency_s,
            "references": [str(p.relative_to(ROOT)) for p in refs]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", nargs="*", help="templates to check (and 'plant')")
    ap.add_argument("--no-model", action="store_true", help="render and measure only")
    ap.add_argument("--no-troop-d", action="store_true", help="skip Troop D (its build takes ~15 s)")
    ap.add_argument("--model", default="hydrogen", choices=sorted(MODELS),
                    help="vision model: Gemini (hydrogen, argon) or Claude Opus 5.5 (opus), the models in ai/models.py")
    ap.add_argument("--db", default=str(ROOT / "data/kg.sqlite"), help="store whose llm_calls logs the calls")
    ap.add_argument("--theme", default="dark")
    args = ap.parse_args()
    only = set(args.only) if args.only else None
    OUT.mkdir(parents=True, exist_ok=True)
    built, templates = pages(only, not args.no_troop_d)
    store = None if args.no_model else Store(args.db)
    # a partial run (--only, --no-model) updates the report: other viewers, and a viewer's last review, are kept
    old = json.loads((OUT / "render_check.json").read_text()) if (OUT / "render_check.json").exists() else {}
    results = dict(old)
    with Browser() as b:
        for name, html in built.items():
            page_path = OUT / f"{name}.html"
            page_path.write_text(html)
            p = b.open(file_url(page_path, theme=args.theme))
            r = {"page": str(page_path.relative_to(ROOT))}
            try:
                r["load_s"] = round(p.wait_ready(settle=2.0), 2)
                r["backend"] = p.backend()
                r["fps"] = round(p.fps(2.0), 1)
                cam = p.eval("window.viewerApi.run('state').then(r => r.result.camera.position)")
                if not cam or any(c is None for c in cam):  # NaN in the geometry: the camera fit fails, the frame is blank
                    raise RuntimeError(f"camera position is not a number ({cam}); some geometry has NaN coordinates")
                hero = p.screenshot(OUT / f"{name}_hero.png")
                p.command("explode", {"amount": 0.55})
                p.command("xray", {"on": True})
                time.sleep(1.5)
                xray = p.screenshot(OUT / f"{name}_xray.png")
                r["shots"] = [str(hero.relative_to(ROOT)), str(xray.relative_to(ROOT))]
                r["errors"] = p.errors()[:10]
                if store is not None:
                    r["review"] = critique(name, [hero, xray], args.model, store, templates.get(name))
                elif "review" in old.get(name, {}):
                    r["review"] = {**old[name]["review"], "stale": True}  # made on an earlier render
            except Exception as e:  # one broken page does not stop the others
                r["error"] = f"{type(e).__name__}: {e}"[:500]
                r["errors"] = p.errors()[:10]
            p.close()
            results[name] = r
            rv = r.get("review", {})
            print(f"{name:15} load {r.get('load_s', '—')} s  {r.get('fps', '—')} fps  {r.get('backend', '')}"
                  + (f"  realism {rv.get('realism')}  legibility {rv.get('legibility')}  finish {rv.get('finish')}"
                     f"  {len(rv.get('findings', []))} findings" if rv else "")
                  + (f"  ERROR {r['error']}" if "error" in r else ""), flush=True)
    (OUT / "render_check.json").write_text(json.dumps(results, indent=2))
    (OUT / "render_check.md").write_text(report(results))
    print(f"wrote {OUT / 'render_check.md'}")


def report(results: dict) -> str:
    lines = ["# Render check", "", "| Viewer | Load s | fps | Backend | Realism | Legibility | Finish | Findings |",
             "|---|---|---|---|---|---|---|---|"]
    for n, r in results.items():
        rv = r.get("review", {})
        lines.append(f"| {n} | {r.get('load_s', '—')} | {r.get('fps', '—')} | {r.get('backend', '—')} | "
                     f"{rv.get('realism', '—')} | {rv.get('legibility', '—')} | {rv.get('finish', '—')} | "
                     f"{len(rv.get('findings', []))} |")
    for n, r in results.items():
        lines += ["", f"## {n}", ""]
        if "error" in r:
            lines.append(f"Error: {r['error']}")
        for e in r.get("errors", []):
            lines.append(f"- console: {e}")
        for f in r.get("review", {}).get("findings", []):
            lines.append(f"- **{f.get('severity')}** {f.get('what')}"
                         + (f" ({f['where']})" if f.get("where") else "") + f". Fix: {f.get('fix')}")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    main()
