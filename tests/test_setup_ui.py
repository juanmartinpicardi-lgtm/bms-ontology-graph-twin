"""The React app in a real browser (system Chrome, headless), against the API with the built app (web/dist):

1. The guided setup from the first document to a project, clicked as a person would: each step's example document is
   looked through, used, its pages confirmed and read (the stages show as they run), then Finish makes the project and
   opens its twin.
2. A citation in the agent's answer does what it says (item 12): a point opens on screen, a page citation opens the
   document beside the page at that page.

Needs the `ui` dependency group (`uv sync --group ui`), Google Chrome, and a build of the app no older than its
sources (`cd web && npm run build`); skipped otherwise. The same flow through the API alone is test_setup_e2e.py.
"""
import json
import socket
import threading
import time
from pathlib import Path

import pytest

from projectmodel import library
from projectmodel.intake import examples, state

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "web/dist/index.html"
STEPS = ("plans", "schedules", "sequences", "submittal", "bms")

sync_api = pytest.importorskip("playwright.sync_api", reason="the ui dependency group is not installed")


def _fresh_build() -> bool:
    if not DIST.exists():
        return False
    newest = max(p.stat().st_mtime for p in (ROOT / "web/src").rglob("*") if p.is_file())
    return DIST.stat().st_mtime >= newest


pytestmark = [
    pytest.mark.skipif(not _fresh_build(), reason="build the app first: cd web && npm run build"),
    pytest.mark.skipif(not all(examples.available("troop_d", s) for s in STEPS),
                       reason="the Troop D package is not on this machine"),
]


def _port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(scope="module")
def server(tmp_path_factory):
    import uvicorn

    from projectmodel.api.main import create_app
    tmp = tmp_path_factory.mktemp("ui")
    mp = pytest.MonkeyPatch()
    mp.setattr(state, "INTAKE_DIR", tmp / "intake")
    mp.setattr(state.Intake.__init__, "__defaults__", (tmp / "intake",))
    mp.setattr(state.Intake.create.__func__, "__defaults__", ("", tmp / "intake", False, None))
    mp.setattr(library, "LIBRARY", tmp / "library")
    mp.delenv("PM_BUCKET", raising=False)
    mp.delenv("PM_DATABASE_URL", raising=False)
    app = create_app(tmp / "kg.sqlite", seed=False, serve_web=True)
    port = _port()
    srv = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    t = threading.Thread(target=srv.run, daemon=True)
    t.start()
    for _ in range(100):
        if srv.started:
            break
        time.sleep(0.1)
    yield {"url": f"http://127.0.0.1:{port}", "db": tmp / "kg.sqlite"}
    srv.should_exit = True
    t.join(10)
    mp.undo()


@pytest.fixture(scope="module")
def browser():
    with sync_api.sync_playwright() as pw:
        try:
            b = pw.chromium.launch(channel="chrome", headless=True)
        except Exception as e:  # noqa: BLE001 - no Chrome on this machine
            pytest.skip(f"no Chrome: {e}")
        yield b
        b.close()


@pytest.fixture(scope="module")
def project(server, browser):
    """Test 1 builds it; test 2 uses it."""
    return {}


def test_guided_setup_through_the_ui(server, browser, project):
    import httpx
    api = httpx.Client(base_url=server["url"], timeout=60)
    b = api.post("/api/setup", json={"name": "Troop D UI", "example": "troop_d"}).json()
    slug = b["slug"]
    loc = {"address": "425 East Phelps Street, Springfield, MO", "lat": 37.21, "lng": -93.29, "provider": "openstreetmap"}
    assert api.post(f"/api/setup/{slug}/location", json={"location": loc}).status_code == 200

    page = browser.new_page(viewport={"width": 1440, "height": 900})
    page.add_init_script("localStorage.setItem('pm.dock', '0')")
    errors: list[str] = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    for step in STEPS:
        page.goto(f"{server['url']}/setup/{slug}/{step}")
        # the example's document can be looked through before it is used (item 2)
        page.get_by_role("button", name="Preview").click()
        page.locator(".pdfv, .csvv").first.wait_for(timeout=60_000)
        page.get_by_role("button", name="Use this document").click()
        if step != "bms":  # a PDF opens its pages, the step's own ticked; reading starts when they are confirmed
            page.locator(".pp-grid .pp-card").first.wait_for(timeout=120_000)
            page.locator(".pp-foot .btn.primary").click()
        # each stage shows as it runs, with what reads it (item 6)
        page.locator(".stage").first.wait_for(timeout=60_000)
        page.locator(".setup-step.on.done, .setup-step.on.open").wait_for(timeout=180_000)
        # the step's working panel on the left, what is built so far on the right (item 1)
        assert page.locator(".setup-split .setup-box").count() == 2
    page.goto(f"{server['url']}/setup/{slug}/review")
    accept = page.get_by_role("button", name="Accept every suggestion")
    if accept.count():
        accept.first.click()
        page.wait_for_timeout(1000)
    page.get_by_role("button", name="Finish: make it a project").click()
    page.wait_for_url("**/p/**/twin", timeout=180_000)
    pid = page.url.split("/p/")[1].rsplit("/twin", 1)[0]
    card = api.get(f"/api/projects/{pid}").json()
    assert card["numbers"]["equipment"] > 20 and card["numbers"]["points"] > 100
    page.locator(".viewer iframe").first.wait_for(timeout=30_000)
    assert not errors, errors
    project["id"] = pid
    page.close()


def test_chat_citations_open_the_item_and_its_page(server, browser, project):
    if "id" not in project:
        pytest.skip("needs the project the setup test makes")
    import httpx
    from projectmodel.db.store import Store
    pid = project["id"]
    point = next(n["id"] for n in Store(server["db"]).nodes(pid)
                 if n["kind"] == "point" and "submittal" in (n["source_file"] or ""))
    src = httpx.get(f"{server['url']}/api/projects/{pid}/source", params={"ref": point}, timeout=60).json()
    assert src["found"] and src["page"] and src["cite"].startswith("src:")
    answer = f"The setpoint [[{point}]] *accepted* is listed in [[{src['cite']}]] *stated*."
    chat = {"id": "ui-test", "log": [{"role": "user", "text": "Where is it?"}, {"role": "assistant", "text": answer}]}

    page = browser.new_page(viewport={"width": 1440, "height": 900})
    page.add_init_script("localStorage.setItem('pm.dock', '1'); localStorage.setItem('pm.chat', 'ui-test')")
    page.route("**/api/agent/chats/ui-test", lambda r: r.fulfill(status=200, content_type="application/json",
                                                                 body=json.dumps(chat)))
    page.goto(f"{server['url']}/p/{pid}/documents")
    tag = point.split("/")[-1]
    page.locator("button.cite", has_text=tag).click()
    # a point: opened in the tree, selected (D4 navigate, with a receipt in the dock)
    page.wait_for_url(f"**/tree?node=*", timeout=20_000)
    assert "node=" in page.url
    page.locator(".receipt:not(.bad)").first.wait_for(timeout=10_000)
    # a page citation: the document beside the page, at that page, with the place outlined
    page.locator("button.cite", has_text=src["file"].split(".")[0][:20]).first.click()
    page.wait_for_url("**src=*", timeout=20_000)
    page.locator(".source-panel .pdfv").wait_for(timeout=30_000)
    page.wait_for_function(f"document.querySelector('.source-panel .pdfv-page')?.value === '{src['page']}'",
                           timeout=30_000)
    page.close()
