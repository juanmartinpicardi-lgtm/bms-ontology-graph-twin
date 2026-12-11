"""Read the alarms and fault finding of every library entry whose service or installation documents are read
(equipment_library/fixes.py): rules pick the pages, the model (job `library_fixes`, every call logged) reads only
those, and the rows go to library/entries/<id>/fixes.yaml as a proposal for a person to confirm.

    .venv/bin/python scripts/library_fixes.py                 # which entries have pages to read, no model call
    .venv/bin/python scripts/library_fixes.py --write         # read them and file fixes.yaml
    .venv/bin/python scripts/library_fixes.py --write --only lochinvar-knight,armstrong-4380
    .venv/bin/python scripts/library_fixes.py --write --again # read again where a fixes.yaml exists

An entry whose read documents have no fault-finding page gets a fixes.yaml with no rows and the pages searched, so
the page can say so. Entries without read documents are left out; the page says what is missing.
"""
from __future__ import annotations

import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from projectmodel.equipment_library import fixes  # noqa: E402
from projectmodel.equipment_library.catalog import LIBRARY_DIR, _km, load_library  # noqa: E402


def one(e, write: bool) -> str:
    texts = fixes.local_texts(e)
    docs = [d for d in fixes.service_documents(e) if d.id in texts]
    picked = fixes.pick_pages(docs, texts)
    if not write:
        return f"{e.id}: {len(docs)} documents, {len(picked)} pages to read"
    if not picked:
        fixes.write({"entry": e.id, "status": "proposed", "approved_by": None,
                     "read": {"method": "rule", "searched": [{"document": d.id, "pages": len(texts[d.id])}
                                                             for d in docs]},
                     "notes": "", "fixes": []})
        return f"{e.id}: no fault-finding page in {len(docs)} documents"
    try:
        data = fixes.read(e, texts)
    except Exception as ex:  # noqa: BLE001  (every model failed its check: nothing is filed)
        return f"{e.id}: not read: {ex}"
    fixes.write(data)
    r = data["read"]
    return f"{e.id}: {len(data['fixes'])} rows from {len(r['pages'])} pages ({r['model']}, ${r['cost_usd']:.3f})"


def main(argv: list[str]) -> int:
    only = set(argv[argv.index("--only") + 1].split(",")) if "--only" in argv else set()
    write, again = "--write" in argv, "--again" in argv
    lib = load_library(LIBRARY_DIR, km=_km())
    todo = [e for e in sorted(lib.entries.values(), key=lambda e: e.id)
            if e.kind == "model" and (not only or e.id in only) and fixes.service_documents(e)
            and (again or not write or fixes.load(e.id) is None)]
    with ThreadPoolExecutor(4) as pool:
        for line in pool.map(lambda e: one(e, write), todo):
            print(line)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
