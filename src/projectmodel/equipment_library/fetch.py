"""Fetch public manufacturer pages and documents, politely.

- Only http(s) URLs on a host the library knows as a manufacturer's (or a host the caller allows by name).
- robots.txt is read once per host and obeyed: a disallowed URL is not fetched.
- One generic user agent that names no person; at most one request per host every `DELAY_S` seconds.
- Fetched files are kept under data/library/oem/<entry>/ (git-ignored), named by the URL's last part. Each record
  says where the file would live in Cloud Storage later (`gcs_path`), so moving to the bucket is a copy.

Nothing here writes to any manufacturer's site: it only reads.
"""
from __future__ import annotations

import hashlib
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import urllib.robotparser
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
CACHE = ROOT / "data/library/oem"
USER_AGENT = "ProjectModelLibrary/0.1 (equipment documentation reader; public documents only)"
DELAY_S = 1.5
TIMEOUT_S = 40
MAX_BYTES = 60_000_000
# The app's bucket mirrors data/ (db/blobs.py), so data/library/oem/<entry>/<file> is the bucket's
# library/oem/<entry>/<file>. PM_BUCKET names the bucket where it is set; else the deployed app's (docs/handbook.md §7).
BUCKET = os.environ.get("PM_BUCKET", "").strip().removeprefix("gs://").strip("/") or "juan-martin-468414-projectmodel-files"
GCS_PREFIX = f"gs://{BUCKET}/library/oem"


class FetchRefused(RuntimeError):
    """The URL is not one we may fetch: not public http(s), an unknown host, or robots.txt says no."""


@dataclass(frozen=True)
class Fetched:
    url: str
    path: Path            # local file
    sha256: str
    bytes: int
    content_type: str
    fetched: str          # ISO date
    gcs_path: str         # where the file goes in Cloud Storage later

    def as_dict(self) -> dict:
        return {"url": self.url, "local_path": str(self.path.relative_to(ROOT)) if self.path.is_relative_to(ROOT)
                else str(self.path), "sha256": self.sha256, "bytes": self.bytes, "content_type": self.content_type,
                "fetched": self.fetched, "gcs_path": self.gcs_path}


class Fetcher:
    """Holds robots.txt answers and the last request time per host. `opener` is replaced in tests."""

    def __init__(self, allowed_hosts: set[str] | None = None, cache: Path = CACHE, opener=None, delay_s: float = DELAY_S):
        self.allowed = {h.lower() for h in (allowed_hosts or set())}
        self.cache = cache
        self.delay_s = delay_s
        self._open = opener or self._urlopen
        self._robots: dict[str, urllib.robotparser.RobotFileParser | None] = {}
        self._last: dict[str, float] = {}

    # ------------------------------------------------------------------ rules

    def host_allowed(self, url: str) -> bool:
        host = (urllib.parse.urlsplit(url).hostname or "").lower()
        return any(host == h or host.endswith("." + h) for h in self.allowed)

    def check(self, url: str) -> None:
        parts = urllib.parse.urlsplit(url)
        if parts.scheme not in ("http", "https") or not parts.hostname:
            raise FetchRefused(f"not a public web address: {url}")
        if not self.host_allowed(url):
            raise FetchRefused(f"{parts.hostname} is not a manufacturer site the library knows")
        if not self.robots_allow(url):
            raise FetchRefused(f"robots.txt of {parts.hostname} does not allow {parts.path}")

    def robots_allow(self, url: str) -> bool:
        parts = urllib.parse.urlsplit(url)
        base = f"{parts.scheme}://{parts.netloc}"
        if base not in self._robots:
            rp = urllib.robotparser.RobotFileParser()
            try:
                status, _, body = self._open(base + "/robots.txt")
                if status >= 400:  # no robots.txt (404) or not readable: no rules, everything allowed
                    rp = None
                else:
                    rp.parse(body.decode("utf-8", "replace").splitlines())
            except OSError:
                rp = None
            self._robots[base] = rp
        rp = self._robots[base]
        return True if rp is None else rp.can_fetch(USER_AGENT, url)

    # ------------------------------------------------------------------ fetching

    def get(self, url: str) -> tuple[str, bytes]:
        """(content type, body) of a page or document we may fetch."""
        self.check(url)
        host = urllib.parse.urlsplit(url).hostname or ""
        wait = self._last.get(host, 0) + self.delay_s - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        self._last[host] = time.monotonic()
        status, ctype, body = self._open(url)
        if status >= 400:
            raise OSError(f"{url}: HTTP {status}")
        return ctype, body

    def probe(self, url: str) -> tuple[int, str]:
        """(HTTP status, content type) of a URL we may fetch, without keeping its body: a HEAD request, or a GET of
        its first byte where the site refuses HEAD. For checking that a link found by a search opens."""
        self.check(url)
        host = urllib.parse.urlsplit(url).hostname or ""
        wait = self._last.get(host, 0) + self.delay_s - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        self._last[host] = time.monotonic()
        return self._head(url)

    @staticmethod
    def _head(url: str) -> tuple[int, str]:
        url = urllib.parse.quote(url, safe=":/?&=%#+@,;~()!$*'")
        for method, extra in (("HEAD", {}), ("GET", {"Range": "bytes=0-0"})):
            req = urllib.request.Request(url, method=method,
                                         headers={"User-Agent": USER_AGENT, "Accept": "*/*", **extra})
            try:
                with urllib.request.urlopen(req, timeout=TIMEOUT_S) as r:  # noqa: S310 (http(s) only, checked above)
                    return r.status, r.headers.get("Content-Type", "")
            except urllib.error.HTTPError as e:
                if method == "GET" or e.code not in (403, 405, 501):
                    return e.code, ""
        return 0, ""

    def download(self, url: str, entry: str) -> Fetched:
        """Fetch a document into data/library/oem/<entry>/, or reuse the copy already there."""
        name = _file_name(url)
        path = self.cache / entry / name
        as_pdf = path.with_suffix(".pdf")  # an address with no .pdf that serves a PDF is kept as one
        if path.suffix != ".pdf" and path.exists() and path.read_bytes()[:5] == b"%PDF-":
            path.rename(as_pdf)
        if as_pdf.exists() and as_pdf.stat().st_size:
            path = as_pdf
        if path.exists() and path.stat().st_size:
            body, ctype = path.read_bytes(), _guess_type(path.name)
        else:
            ctype, body = self.get(url)
            if body[:5] == b"%PDF-":
                path, ctype = as_pdf, "application/pdf"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(body)
        return Fetched(url, path, hashlib.sha256(body).hexdigest(), len(body), ctype,
                       time.strftime("%Y-%m-%d", time.gmtime(path.stat().st_mtime)), f"{GCS_PREFIX}/{entry}/{path.name}")

    @staticmethod
    def _urlopen(url: str) -> tuple[int, str, bytes]:
        url = urllib.parse.quote(url, safe=":/?&=%#+@,;~()!$*'")  # spaces in document names (ED 19131-1.pdf)
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "*/*"})
        try:
            with urllib.request.urlopen(req, timeout=TIMEOUT_S) as r:  # noqa: S310 (http(s) only, checked above)
                body = r.read(MAX_BYTES + 1)
                if len(body) > MAX_BYTES:
                    raise OSError(f"{url}: larger than {MAX_BYTES} bytes")
                return r.status, r.headers.get("Content-Type", ""), body
        except urllib.error.HTTPError as e:
            return e.code, "", b""


def _file_name(url: str) -> str:
    last = urllib.parse.unquote(urllib.parse.urlsplit(url).path.rstrip("/").rsplit("/", 1)[-1]) or "index"
    safe = re.sub(r"[^A-Za-z0-9._-]+", "_", last).strip("_")[:120] or "document"
    if "." not in safe:
        safe += "_" + hashlib.sha1(url.encode()).hexdigest()[:8] + ".html"
    return safe


def _guess_type(name: str) -> str:
    return "application/pdf" if name.lower().endswith(".pdf") else "text/html"


def links(html: str, base: str) -> list[tuple[str, str]]:
    """(absolute url, link text) for every <a href> in a page."""
    out = []
    for m in re.finditer(r"<a\b[^>]*href\s*=\s*[\"']([^\"'#]+)[\"'][^>]*>(.*?)</a>", html, re.I | re.S):
        text = re.sub(r"<[^>]+>", " ", m.group(2))
        out.append((urllib.parse.urljoin(base, m.group(1).strip()), re.sub(r"\s+", " ", text).strip()))
    return out
