"""Fetch and read the library's linked documents: every "link only" document of a make-and-model entry or of a
controller is downloaded (politely, fetch.py's rules), counted and checksummed, and so becomes "read". Where an entry
has no point list yet and a read document has point tables, the reader (job `library_seek`) reads those pages and
the points are filed with their document and page.

    .venv/bin/python scripts/library_read.py                     # say what would be fetched
    .venv/bin/python scripts/library_read.py --write             # fetch, file the reads
    .venv/bin/python scripts/library_read.py --write --points    # ... and read point lists (model calls, logged)
    .venv/bin/python scripts/library_read.py --write --only taco-1915,lochinvar-knight
    .venv/bin/python scripts/library_read.py --write --points --again --only carel-ug150h1105   # read a list again
    .venv/bin/python scripts/library_read.py --upload            # copy data/library/oem/ to the app's bucket

Rules (library/README.md, "Fetching rules"): only hosts in library/manufacturers.yaml, robots.txt obeyed, a wait
between requests to one host, a generic user agent that names no person. Files go to data/library/oem/<item>/ (not
in git); each document records its fetch date, page count, sha256 and the bucket path. A web page (not a PDF) stays
a link, and the PDF links on it are listed in data/library/harvest.yaml for a person or a search to file.
"""
from __future__ import annotations

import shutil
import sys
import time
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from projectmodel.equipment_library import workspace  # noqa: E402
from projectmodel.equipment_library.catalog import LIBRARY_DIR, ROOT, _km, load_library, write_entry  # noqa: E402
from projectmodel.equipment_library.fetch import CACHE, GCS_PREFIX, Fetcher, FetchRefused, links  # noqa: E402
from projectmodel.equipment_library.sections import sections  # noqa: E402
from projectmodel.equipment_library.seek import (_version, pdf_pages, point_pages, point_rows, read_pages,  # noqa: E402
                                                 title_type)

TODAY = time.strftime("%Y-%m-%d")
HARVEST = ROOT / "data" / "library" / "harvest.yaml"
LICENCE = "Manufacturer's public document; stored for reading only (plan §2.4)"


def read_note(d: dict) -> str:
    """The read line, then the note the link was filed with (what a person must confirm), which is never dropped."""
    how = {"llm": "found by a web search; a person confirms it", "human": "attached by a person"}.get(d.get("method", ""))
    line = f"Fetched and read by the library on {TODAY}" + (f" ({how})." if how else ".")
    old = (d.get("note") or "").strip()
    if old.startswith("Fetched and read by the library on "):  # read before: keep what followed the read line
        old = old.split(").", 1)[1].strip() if ")." in old else old.split(".", 1)[1].strip()
    if old and old not in workspace.METHOD_NOTES.values():
        return f"{line} {old}"
    return line


class Reader:
    def __init__(self, write: bool):
        lib = load_library(LIBRARY_DIR, km=_km())
        self.lib = lib
        self.fetcher = Fetcher({h for m in lib.manufacturers for h in m.sites})
        self.write = write
        self.again = False
        self.by_url: dict[str, Path] = {}
        self.problems: list[str] = []
        self.harvest: dict[str, list[dict]] = {}

    def fetch(self, item: str, d: dict) -> list[str] | None:
        """Download one document into data/library/oem/<item>/ and fill its read fields in place. The pages' text,
        or None when it is not a PDF we could read."""
        url = d["url"]
        try:
            self.fetcher.check(url)
        except FetchRefused as e:
            self.problems.append(f"{item}: refused: {e}")
            return None
        if not self.write:
            print(f"would fetch {item}: {d.get('title')}")
            return None
        try:
            if url in self.by_url and not (CACHE / item / self.by_url[url].name).exists():
                (CACHE / item).mkdir(parents=True, exist_ok=True)
                shutil.copy2(self.by_url[url], CACHE / item / self.by_url[url].name)
            got = self.fetcher.download(url, item)
        except Exception as e:  # noqa: BLE001  (offline, HTTP error, too large)
            self.problems.append(f"{item}: {url}: {e}")
            return None
        self.by_url[url] = got.path
        if got.path.read_bytes()[:5] != b"%PDF-":
            html = got.path.read_text("utf-8", "replace")
            pdfs = [{"url": u, "title": t, "type": title_type(t or u.rsplit("/", 1)[-1])}
                    for u, t in links(html, url) if u.lower().split("?")[0].endswith(".pdf")]
            if pdfs:
                self.harvest.setdefault(item, []).extend(pdfs)
            self.problems.append(f"{item}: {d.get('title')}: a web page, not a document (kept as a link; "
                                 f"{len(pdfs)} PDF links listed)")
            return None
        try:
            pages = pdf_pages(got.path)
        except Exception as e:  # noqa: BLE001
            self.problems.append(f"{item}: {url}: not a readable PDF ({e})")
            return None
        d.update({"fetched": TODAY, "pages": len(pages), "sha256": got.sha256,
                  "local_path": str(got.path.relative_to(ROOT)), "gcs_path": got.gcs_path,
                  "licence": d.get("licence") or LICENCE, "note": read_note(d)})
        d["sections"] = sections(pages)
        v = _version(pages[0] if pages else "")
        if v and not d.get("version"):
            d["version"] = v
        print(f"read     {item}: {d.get('title')} ({len(pages)} pages)")
        return pages

    # ------------------------------------------------------------------ entries

    def entries(self, only: set[str], points: bool) -> None:
        for e in sorted(self.lib.entries.values(), key=lambda e: e.id):
            if e.kind != "model" or (only and e.id not in only):
                continue
            texts: dict[str, list[str]] = {}
            changed = False
            for doc in e.documents:
                d = vars(doc)
                if not d.get("url"):
                    continue
                if d.get("sha256") and d.get("local_path") and (ROOT / d["local_path"]).exists():
                    try:
                        texts[doc.id] = pdf_pages(ROOT / d["local_path"])
                    except Exception:  # noqa: BLE001
                        continue
                    found = sections(texts[doc.id])
                    if found != d.get("sections", []) and self.write:
                        d["sections"] = found
                        changed = True
                    continue
                pages = self.fetch(e.id, d)
                if pages is not None:
                    texts[doc.id] = pages
                    changed = True
            again = self.again and (e.proposed_by.get("points") or {}).get("method") == "llm"  # never a person's list
            if points and (again or not e.has_point_list) and texts and self.write:
                changed |= self.read_points(e, texts)
            if changed and self.write:
                write_entry(e, LIBRARY_DIR)

    def read_points(self, e, texts: dict[str, list[str]]) -> bool:
        docs = [d for d in e.documents if d.id in texts]
        if not any(point_pages(texts[d.id]) for d in docs):
            return False
        model = e.model_codes[0] if e.model_codes else e.model_family
        try:
            out, res, sent = read_pages(e.manufacturer, model, e.family, docs, texts, _km())
        except Exception as ex:  # noqa: BLE001  (every model failed its check: nothing is filed)
            self.problems.append(f"{e.id}: point list not read: {ex}")
            return False
        rows = point_rows(out)
        if not rows:
            self.problems.append(f"{e.id}: the reader found no point rows on {len(sent)} pages")
            return False
        e.points = [p for p in e.points if p.protocol == "template"] + rows
        if not e.protocols:
            e.protocols = [{"protocol": p["protocol"], "how": p["how"], "document": p["document"], "page": p["page"],
                            "quote": p["quote"][:200]} for p in out["protocols"]]
        e.proposed_by = {**e.proposed_by, "points": {
            "method": "llm", "job": "library_seek", "model": res.model, "date": TODAY,
            "calls": [a["call"] for a in res.attempts if a["call"]], "cost_usd": round(res.cost_usd, 4),
            "pages": list(sent)}}
        if out.get("notes") and out["notes"] not in (e.notes or ""):
            e.notes = f"{e.notes}\n{out['notes']}".strip()
        print(f"points   {e.id}: {len(rows)} rows from {len(sent)} pages ({res.model}, ${res.cost_usd:.3f})")
        return True

    # ------------------------------------------------------------------ controllers

    def controllers(self, only: set[str]) -> None:
        path = LIBRARY_DIR / workspace.ATTACHED
        data = yaml.safe_load(path.read_text()) or {}
        changed = False
        for cid, docs in (data.get("controllers") or {}).items():
            if only and cid not in only:
                continue
            for d in docs:
                if d.get("sha256") and d.get("local_path") and (ROOT / d["local_path"]).exists():
                    found = sections(pdf_pages(ROOT / d["local_path"]))
                    if found != d.get("sections", []) and self.write:
                        d["sections"] = found
                        changed = True
                    continue
                if self.fetch(cid, d) is not None:
                    changed = True
        if changed and self.write:
            path.write_text(
                "# Documents people attached to controller profiles (knowledge_model/controllers/), by controller id.\n"
                + yaml.safe_dump(data, sort_keys=False, allow_unicode=True, width=120))

    def report(self) -> None:
        if self.harvest and self.write:
            HARVEST.parent.mkdir(parents=True, exist_ok=True)
            HARVEST.write_text(yaml.safe_dump(self.harvest, sort_keys=False, width=160))
            print(f"PDF links from web pages: {HARVEST.relative_to(ROOT)}")
        for p in self.problems:
            print("note    ", p)


def upload() -> int:
    """data/library/oem/ -> the app's bucket (library/oem/...), with the person's own gcloud credentials."""
    from google.cloud import storage
    bucket = storage.Client().bucket(GCS_PREFIX.removeprefix("gs://").split("/", 1)[0])
    n = 0
    for p in sorted(CACHE.rglob("*")):
        if p.is_file():
            key = "library/oem/" + str(p.relative_to(CACHE))
            b = bucket.blob(key)
            if b.exists() and b.size == p.stat().st_size:
                continue
            b.upload_from_filename(str(p))
            n += 1
    print(f"{n} files uploaded to {GCS_PREFIX}")
    return 0


def main(argv: list[str]) -> int:
    if "--upload" in argv:
        return upload()
    only = set()
    if "--only" in argv:
        only = set(argv[argv.index("--only") + 1].split(","))
    r = Reader("--write" in argv)
    r.again = "--again" in argv
    r.entries(only, "--points" in argv)
    r.controllers(only)
    r.report()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
