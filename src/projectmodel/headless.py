"""Headless Chrome for the 3D viewers: open a page, wait until it has drawn, run viewer commands, read console
errors and frame rate, take screenshots. Talks the Chrome DevTools Protocol over a WebSocket (no extra package):
`websockets` is already a dependency.

    with Browser() as b:
        page = b.open("file:///…/plant.html", width=1512, height=860)
        page.wait_ready()
        page.command("explode", {"amount": 0.6})
        page.screenshot(Path("shot.png"))

Chrome is found at CHROME (env PM_CHROME overrides). The viewers use WebGPU where Chrome offers it headless and fall
back to WebGL 2 otherwise; `backend()` says which ran.
"""
from __future__ import annotations

import base64
import itertools
import json
import os
import shutil
import socket
import subprocess
import tempfile
import time
import urllib.request
from pathlib import Path

from websockets.sync.client import connect

CHROME_CANDIDATES = [
    os.environ.get("PM_CHROME", ""),
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    shutil.which("google-chrome") or "", shutil.which("chromium") or "", shutil.which("chromium-browser") or "",
]


def find_chrome() -> str | None:
    return next((c for c in CHROME_CANDIDATES if c and Path(c).exists()), None)


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class PageError(RuntimeError):
    pass


class Page:
    def __init__(self, ws_url: str):
        self._conn = connect(ws_url, max_size=64 * 2**20, open_timeout=20)
        self.ws = self._conn.__enter__()
        self._ids = itertools.count(1)
        self.console: list[dict] = []
        self.send("Runtime.enable")
        self.send("Log.enable")
        self.send("Page.enable")

    def _collect(self, msg: dict) -> None:
        m, p = msg.get("method"), msg.get("params", {})
        if m == "Runtime.consoleAPICalled":
            text = " ".join(str(a.get("value", a.get("description", ""))) for a in p.get("args", []))
            self.console.append({"level": p.get("type"), "text": text})
        elif m == "Runtime.exceptionThrown":
            d = p.get("exceptionDetails", {})
            self.console.append({"level": "exception",
                                 "text": d.get("exception", {}).get("description") or d.get("text", "")})
        elif m == "Log.entryAdded":
            e = p.get("entry", {})
            self.console.append({"level": e.get("level"), "text": f"{e.get('text', '')} {e.get('url', '')}".strip()})

    def send(self, method: str, params: dict | None = None, timeout: float = 60) -> dict:
        i = next(self._ids)
        self.ws.send(json.dumps({"id": i, "method": method, "params": params or {}}))
        end = time.time() + timeout
        while True:
            left = end - time.time()
            if left <= 0:
                raise PageError(f"{method}: no answer in {timeout} s")
            msg = json.loads(self.ws.recv(timeout=left))
            if msg.get("id") == i:
                if "error" in msg:
                    raise PageError(f"{method}: {msg['error']}")
                return msg.get("result", {})
            self._collect(msg)

    def eval(self, expr: str, timeout: float = 60):
        r = self.send("Runtime.evaluate", {"expression": expr, "awaitPromise": True, "returnByValue": True},
                      timeout=timeout)
        if "exceptionDetails" in r:
            d = r["exceptionDetails"]
            raise PageError(d.get("exception", {}).get("description") or d.get("text"))
        return r.get("result", {}).get("value")

    def goto(self, url: str, width: int, height: int) -> None:
        self.send("Emulation.setDeviceMetricsOverride",
                  {"width": width, "height": height, "deviceScaleFactor": 1, "mobile": False})
        self.send("Page.navigate", {"url": url})

    def wait_ready(self, timeout: float = 40, settle: float = 1.5) -> float:
        """Seconds until the page set window.__ready (it has built the scene); then let it draw `settle` s more."""
        t0 = time.time()
        while time.time() - t0 < timeout:
            try:
                if self.eval("!!window.__ready", timeout=10):
                    load = time.time() - t0
                    time.sleep(settle)
                    return load
            except PageError:
                pass
            time.sleep(0.2)
        errors = [c["text"] for c in self.console if c["level"] in ("error", "exception")]
        raise PageError(f"page not ready after {timeout} s; errors: {errors[:5]}")

    def command(self, cmd: str, args: dict | None = None) -> dict:
        r = self.eval(f"window.viewerApi.run({json.dumps(cmd)}, {json.dumps(args or {})})")
        if not r or not r.get("ok"):
            raise PageError(f"{cmd}: {r and r.get('error')}")
        return r

    def fps(self, seconds: float = 3.0) -> float:
        """Frames the page drew per second over `seconds` (requestAnimationFrame count)."""
        return self.eval(f"""new Promise(r => {{ let n = 0; const t0 = performance.now();
            (function f() {{ n++; if (performance.now() - t0 < {seconds * 1000}) requestAnimationFrame(f);
                            else r(n / ((performance.now() - t0) / 1000)); }})(); }})""", timeout=seconds + 30)

    def backend(self) -> str | None:
        return self.eval("window.viewerApi ? window.viewerApi.run('stats').then(r => r.result.backend) : null")

    def screenshot(self, path: Path) -> Path:
        r = self.send("Page.captureScreenshot", {"format": "png"})
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(base64.b64decode(r["data"]))
        return path

    def errors(self) -> list[str]:
        return [c["text"] for c in self.console if c["level"] in ("error", "exception")]

    def close(self) -> None:
        try:
            self._conn.__exit__(None, None, None)
        except Exception:
            pass


class Browser:
    """One headless Chrome. `gpu=True` asks for the real GPU (Metal on a Mac) and WebGPU."""

    def __init__(self, chrome: str | None = None, gpu: bool = True, headless: bool = True):
        self.chrome = chrome or find_chrome()
        if not self.chrome:
            raise RuntimeError("Chrome not found: install Google Chrome or set PM_CHROME")
        self.gpu, self.headless = gpu, headless
        self.proc = None
        self.pages: list[Page] = []

    def __enter__(self) -> "Browser":
        self.port = _free_port()
        self.profile = tempfile.mkdtemp(prefix="pm-chrome-")
        args = [self.chrome, f"--remote-debugging-port={self.port}", f"--user-data-dir={self.profile}",
                "--no-first-run", "--no-default-browser-check", "--hide-scrollbars", "--mute-audio",
                "--disable-background-timer-throttling", "--disable-renderer-backgrounding",
                "--disable-backgrounding-occluded-windows", "--window-size=1600,1000"]
        if self.headless:
            args.append("--headless=new")
        if self.gpu:
            args += ["--enable-unsafe-webgpu", "--enable-gpu", "--ignore-gpu-blocklist", "--use-angle=metal",
                     "--enable-features=Vulkan,WebGPU"]
        self.proc = subprocess.Popen(args + ["about:blank"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(100):
            try:
                urllib.request.urlopen(f"http://127.0.0.1:{self.port}/json/version", timeout=1).read()
                break
            except Exception:
                time.sleep(0.1)
        else:
            raise RuntimeError("Chrome did not start")
        return self

    def open(self, url: str, width: int = 1512, height: int = 860) -> Page:
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}/json/new?about:blank", method="PUT")
        info = json.loads(urllib.request.urlopen(req, timeout=10).read())
        page = Page(info["webSocketDebuggerUrl"])
        page.goto(url, width, height)
        self.pages.append(page)
        return page

    def __exit__(self, *exc) -> None:
        for p in self.pages:
            p.close()
        if self.proc:
            self.proc.terminate()
            try:
                self.proc.wait(5)
            except subprocess.TimeoutExpired:
                self.proc.kill()
        shutil.rmtree(getattr(self, "profile", ""), ignore_errors=True)


def file_url(path: Path, **query) -> str:
    q = "&".join(f"{k}={v}" for k, v in query.items() if v is not None)
    return Path(path).resolve().as_uri() + (f"?{q}" if q else "")
