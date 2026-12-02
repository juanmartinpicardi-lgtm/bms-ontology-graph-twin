"""Warm 3D unit viewers (D4 speed, web/src/viewer3d/pool.ts): the twin loads the likely unit in a hidden, paused
viewer, and "explode the AHU" from the twin then changes the screen without loading a viewer from cold.

Runs the React app (web/dist) on a copy of data/kg.sqlite in headless Chrome, so only with PM_HEADLESS=1 (Chrome, a
GPU and the network for three.js) and when the app is built and the Alpha graph exists."""
import json
import os
import shutil
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "data/kg.sqlite"
pytestmark = [
    pytest.mark.skipif(os.environ.get("PM_HEADLESS") != "1", reason="set PM_HEADLESS=1 to run in headless Chrome"),
    pytest.mark.skipif(not DB.exists() or not (ROOT / "web/dist/index.html").exists(),
                       reason="needs data/kg.sqlite and the built app (cd web && npm run build)"),
]


def wait(page, expr: str, timeout: float = 40) -> object:
    end = time.time() + timeout
    while time.time() < end:
        try:
            v = page.eval(expr)
            if v:
                return v
        except Exception:  # noqa: BLE001 - the page is still loading
            pass
        time.sleep(0.2)
    raise AssertionError(f"timed out waiting for {expr}")


def test_twin_warms_the_ahu_and_explode_is_fast(tmp_path):
    sys.path.insert(0, str(ROOT / "scripts"))
    from voice_harness import free_port, start_api
    from projectmodel.headless import Browser
    db = tmp_path / "kg.sqlite"
    shutil.copy(DB, db)
    port = free_port()
    server = start_api(db, port)
    try:
        with Browser() as b:
            page = b.open(f"http://127.0.0.1:{port}/p/alpha/names_paths/twin")
            wait(page, "window.pmVoice && window.pmVoice.act && window.pmViewerPool")
            if not page.eval("window.pmViewerPool.canKeep()"):
                pytest.skip("this Chrome has no Element.moveBefore")
            # in idle time the twin loads the first two air handlers (no unit picked, none opened before)
            parked = json.loads(wait(page, "(() => { const p = window.pmViewerPool.parked(); "
                                     "return p.length === 2 && p.every(x => x.ready) && JSON.stringify(p); })()", 60))
            assert all("views/equipment" in x["url"] for x in parked)
            # parked viewers are paused: their simulated clock does not move
            clocks = "[...document.querySelectorAll('#pm-viewer-parking iframe')].map(f => f.contentWindow.__sim.seconds())"
            time.sleep(1.0)  # past the pause after ready
            before = page.eval(clocks)
            time.sleep(1.0)
            assert page.eval(clocks) == before
            # no parked viewer counts as "on screen" for the agent's view commands
            assert page.eval("window.pmViewer.active()") is None
            # "explode the AHU" with several: the dock asks which (voice-and-actions.md); a parked one by its name
            r = page.eval("window.pmVoice.act('set_view', {explode: true, target: 'AHU'})", timeout=40)
            assert r.get("ask") and len(r["choices"]) > 1, r
            first = parked[0]["url"].split("equip=")[1].split("&")[0]
            r = page.eval(f"window.pmVoice.act('set_view', {{explode: true, target: decodeURIComponent({json.dumps(first)})}})",
                          timeout=40)
            assert r["ok"], r
            assert r["ms"] < 1000, r  # a warm viewer: no page, three.js or model to load
            assert "/equipment" in page.eval("location.pathname")
            st = page.eval("window.pmViewer.run('state')")
            assert st["ok"] and st["state"]["explode"] > 0
            assert len(page.eval("window.pmViewerPool.parked()")) == 1  # one parked, one on screen
            # back to the twin: the unit's viewer is kept, paused, for the next time
            page.eval("window.pmVoice.act('navigate', {page: 'twin'})")
            wait(page, "window.pmViewerPool.parked().length === 2")
            assert page.errors() == []
    finally:
        server.should_exit = True
