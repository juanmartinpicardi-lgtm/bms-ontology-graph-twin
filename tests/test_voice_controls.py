"""Every control a person can click is reachable by voice (docs/voice-and-actions.md, coverage table).

Two checks of the same rule:
- from the source (always): every clickable element in web/src has a name a person could say, or says with
  data-voice-via how voice reaches it instead; the coverage table in the doc lists every control; the browser runs
  every screen tool the voice model is given.
- on the live pages (PM_HEADLESS=1, the built app and data/kg.sqlite): each route is opened in headless Chrome, and
  every element React gave a click handler must be a control the voice layer finds by name (window.pmScreen.scan),
  or sit inside one, or say why not (data-voice-via). A new control without a name fails here.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest

from projectmodel.agent import actions
from projectmodel.agent import controls as ctl

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "data/kg.sqlite"


def test_every_clickable_in_the_source_has_a_spoken_name():
    found = ctl.scan()
    assert len(found) > 300  # the reader still finds the app's controls
    assert ctl.problems() == []


def test_the_coverage_table_lists_every_control():
    r = subprocess.run([sys.executable, str(ROOT / "scripts/voice_coverage.py"), "--check"], capture_output=True,
                       text=True)
    assert r.returncode == 0, r.stdout + "\nrun: uv run python scripts/voice_coverage.py"


def test_the_browser_runs_every_screen_tool():
    """The tools the model may call that run in the browser are the same list in Python, the dock and actions.ts."""
    dock = (ROOT / "web/src/dock/Dock.tsx").read_text()
    names = set(re.findall(r'"(\w+)"', dock.split("const SCREEN_TOOLS = new Set([", 1)[1].split("]);", 1)[0]))
    assert names == actions.SCREEN_NAMES
    run = (ROOT / "web/src/dock/actions.ts").read_text()
    for n in actions.SCREEN_NAMES:
        assert f'case "{n}"' in run, f"actions.ts runs no {n}"


def test_the_generic_layer_and_domain_tools_are_declared_for_voice():
    names = {t["name"] for t in actions.tool_defs(voice=True)}
    assert {"ask_expert", "run_command"} <= names  # the slash commands by voice, as typed
    assert "run_command" not in {t["name"] for t in actions.tool_defs()}  # typed text has the / itself
    assert {"press", "grid", "scroll", "read_screen", "confirm_action", "review", "set_class", "export_output",
            "example_project", "setup_step", "use_document"} <= names
    # every one is a valid Live declaration (no empty enums, only JSON schema types Live takes)
    for d in actions.live_declarations(actions.SCREEN_TOOLS):
        json.dumps(d)
        assert d["name"] and d["description"]


def test_writes_wait_for_a_clear_yes():
    # a press is a write the dock holds until a yes; confirm_action needs the person's own clear yes
    assert {"press", "review", "set_class", "fill_form", "export_output"} <= actions.WRITES_AFTER_YES
    out = actions.screen_action("confirm_action", {"decision": "yes"}, heard="what about the other one")
    assert "not confirmed" in out["error"]
    out = actions.screen_action("confirm_action", {"decision": "yes"}, heard="yes go ahead")
    assert out["action"]["heard"] == "yes go ahead"
    out = actions.screen_action("press", {"control": "Accept"}, heard="accept them")
    assert "Confirm card" in out["note"]
    assert "which control" in actions.screen_action("press", {})["error"]
    assert "which class" in actions.screen_action("set_class", {"item": "SAT"})["error"]
    # a read keeps the person's words out of the event (only writes need them)
    assert "heard" not in actions.screen_action("navigate", {"page": "twin"}, heard="go to the twin")["action"]


# --- live pages -------------------------------------------------------------------------------------------------

ROUTES = [
    "/projects", "/setup", "/memory", "/accuracy", "/km", "/tribal", "/equipment-library", "/tour", "/idea",
    "/docs/commands",
    *[f"/p/alpha/names_paths/{p}" for p in (
        "twin", "tree", "graph", "equipment", "plant", "review", "points", "documents", "cost", "outputs", "sketches",
        "niagara", "location", "graphics", "sequences", "data", "notes", "changes", "memory", "project-tribal")],
]

# Elements React gave a click handler (read from its props on the DOM node) that the voice layer cannot find by name.
UNREACHABLE_JS = r"""
(() => {
  const H = ["onClick", "onPointerDown", "onMouseDown", "onDoubleClick"];
  const scanned = window.pmScreen.scan({ hidden: true });
  const els = new Set(scanned.map((c) => c.el));
  // a hidden file input is opened by its button, which is the control a person names (the input is the exception)
  const unnamed = scanned.filter((c) => !c.name && c.role !== "upload").map((c) => `${c.role} at ${c.where}: ${c.el.outerHTML.slice(0, 140)}`);
  const props = (el) => { const k = Object.keys(el).find((x) => x.startsWith("__reactProps$")); return k ? el[k] : null; };
  const shown = (el) => { const r = el.getBoundingClientRect(); const s = getComputedStyle(el);
    return r.width > 0 && r.height > 0 && s.visibility !== "hidden" && s.display !== "none"; };
  const out = [];
  for (const el of document.querySelectorAll("body *")) {
    const p = props(el);
    if (!p || !H.some((h) => typeof p[h] === "function")) continue;
    if (!shown(el) || el.closest("[data-voice-via]") || el.closest(".dock-resize")) continue;
    if (els.has(el)) continue;
    // inside a control the scan lists (an icon in a button), or a wrapper around exactly one listed control
    let up = el.parentElement, inside = false;
    while (up) { if (els.has(up)) { inside = true; break; } up = up.parentElement; }
    if (inside) continue;
    const kids = [...els].filter((c) => el.contains(c));
    if (kids.length === 1 && (el.textContent ?? "").trim() === (kids[0].textContent ?? "").trim()) continue;
    out.push(el.outerHTML.slice(0, 160));
  }
  return JSON.stringify({ controls: scanned.length, unnamed, unreachable: out.slice(0, 20) });
})()
"""


@pytest.mark.skipif(os.environ.get("PM_HEADLESS") != "1", reason="set PM_HEADLESS=1 to run in headless Chrome")
@pytest.mark.skipif(not DB.exists() or not (ROOT / "web/dist/index.html").exists(),
                    reason="needs data/kg.sqlite and the built app (cd web && npm run build)")
def test_every_control_on_every_page_is_reachable_by_voice(tmp_path, monkeypatch):
    sys.path.insert(0, str(ROOT / "scripts"))
    from voice_harness import free_port, intake_defaults, start_api

    from projectmodel.headless import Browser
    from projectmodel.intake import state
    # the guided setup's buildings go in the copy; monkeypatch puts the defaults back after the test
    monkeypatch.setattr(state, "INTAKE_DIR", state.INTAKE_DIR)
    for f in (state.Intake.__init__, state.Intake.create.__func__):
        monkeypatch.setattr(f, "__defaults__", f.__defaults__)
    intake_defaults(tmp_path / "intake")
    db = tmp_path / "kg.sqlite"
    shutil.copy(DB, db)
    port = free_port()
    server = start_api(db, port)
    # a building in the guided setup, from the worked example, for its steps
    import urllib.request
    req = urllib.request.Request(f"http://127.0.0.1:{port}/api/setup", method="POST", headers={"content-type": "application/json"},
                                 data=json.dumps({"name": "Voice test", "example": "troop_d"}).encode())
    slug = json.loads(urllib.request.urlopen(req, timeout=20).read())["slug"]
    routes = ROUTES + [f"/setup/{slug}/{step}" for step in ("locate", "plans", "schedules", "sequences", "submittal",
                                                             "bms", "knowledge", "review")]
    bad, seen = {}, {}
    try:
        with Browser(gpu=False) as b:
            page = b.open(f"http://127.0.0.1:{port}/projects")
            for route in routes:
                page.eval(f"window.history.pushState(null, '', {json.dumps(route)}); "
                          "window.dispatchEvent(new PopStateEvent('popstate'))")
                end = time.time() + 20
                while time.time() < end:  # the page is in when it shows its controls and has stopped loading
                    try:
                        ok = page.eval("!!window.pmScreen && !document.querySelector('.loading, .spinner-page')")
                    except Exception:  # noqa: BLE001 - still loading
                        ok = False
                    if ok:
                        break
                    time.sleep(0.25)
                time.sleep(1.2)
                r = json.loads(page.eval(UNREACHABLE_JS))
                seen[route] = r["controls"]
                if route.startswith("/p/") and route.endswith(("/review", "/data")):  # voice reads and selects the rows a grid shows
                    g = page.eval("window.pmVoice.act('grid', {select: 'first 2'}, '').then(r => JSON.parse(JSON.stringify(r)))")
                    if not g.get("ok") or "selected 2" not in g.get("text", ""):
                        bad[route + " grid"] = g
                    page.eval("window.pmVoice.act('grid', {select: 'none'}, '')")
                if r["unnamed"] or r["unreachable"]:
                    bad[route] = r
    finally:
        server.should_exit = True
    assert all(n > 3 for n in seen.values()), seen  # every page rendered its controls
    assert not bad, json.dumps(bad, indent=1)
