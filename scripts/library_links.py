"""File the document links a search found for library entries and controllers, after checking each one.

    .venv/bin/python scripts/library_links.py links.yaml            # check only: says what would be filed
    .venv/bin/python scripts/library_links.py links.yaml --write    # file the ones that pass

links.yaml:

    by: who or what found the links (kept with each document)
    entries:
      <entry id>: [{title: ..., url: ..., type: iom_manual}]        # type is optional: read from the title
    controllers:
      <controller id>: [...]

A link is filed only when its host is a site the library knows for a manufacturer (library/manufacturers.yaml: the
same rule as the reader), robots.txt allows it, and it opens (HTTP 200). Nothing is downloaded: the document is kept
as a link with method `llm` (found by a search), marked "not read by the library yet", for a person to confirm. The
reader (library_seek) fetches and reads it later.
"""
from __future__ import annotations

import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from projectmodel.equipment_library import workspace  # noqa: E402
from projectmodel.equipment_library.catalog import LIBRARY_DIR, _km, load_library  # noqa: E402
from projectmodel.equipment_library.fetch import Fetcher, FetchRefused  # noqa: E402
from projectmodel.equipment_library.seek import title_type  # noqa: E402


def main(path: str, write: bool) -> int:
    data = yaml.safe_load(Path(path).read_text()) or {}
    by = data.get("by") or "web search"
    km = _km()
    lib = load_library(LIBRARY_DIR, km=km)
    fetcher = Fetcher({h for m in lib.manufacturers for h in m.sites})
    filed = refused = 0
    for kind, attach in (("entries", workspace.attach), ("controllers", workspace.attach_to_controller)):
        for target, links in (data.get(kind) or {}).items():
            for link in links:
                url, title = link["url"].strip(), link["title"].strip()
                doc_type = link.get("type") or title_type(title)
                try:
                    status, ctype = fetcher.probe(url)
                except FetchRefused as e:
                    print(f"refused  {target}: {e}")
                    refused += 1
                    continue
                except OSError as e:
                    print(f"failed   {target}: {url}: {e}")
                    refused += 1
                    continue
                if status != 200 and status != 206:
                    print(f"HTTP {status} {target}: {url}")
                    refused += 1
                    continue
                if write:
                    try:
                        attach(target, doc_type, title, url, by, link.get("note", ""), LIBRARY_DIR, km, method="llm")
                    except (ValueError, KeyError) as e:
                        print(f"skipped  {target}: {e}")
                        continue
                print(f"{'filed' if write else 'ok':8s} {target}: {doc_type}: {title} ({ctype.split(';')[0] or 'no type'})")
                filed += 1
    print(f"{filed} {'filed' if write else 'would be filed'}, {refused} refused")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], "--write" in sys.argv[2:]))
