"""Draw a picture for every equipment library item that has none (equipment_library/pictures.py).

    .venv/bin/python scripts/library_pictures.py                 # every entry and controller without a picture
    .venv/bin/python scripts/library_pictures.py --redo taco-1915 c--jci-fac4911
    .venv/bin/python scripts/library_pictures.py --only representative-pump --dry   # print the prompt only

Each picture: Nano Banana 3 draws it (looking up a named make and model first), a vision model checks it, and it is
kept in library/pictures/ with its index row. Every model call is logged in llm_calls (data/kg.sqlite).
"""
from __future__ import annotations

import argparse
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from projectmodel.db.store import Store  # noqa: E402
from projectmodel.equipment_library import pictures  # noqa: E402
from projectmodel.equipment_library.catalog import load_library  # noqa: E402
from projectmodel.equipment_library.controllers import load_controllers  # noqa: E402


class Calls:
    """llm_calls rows from the worker threads, written by the main thread at the end (SQLite stays on one thread)."""

    def __init__(self):
        self.rows, self.lock = [], threading.Lock()

    def log_llm_call(self, *a, **kw) -> int:
        with self.lock:
            self.rows.append((a, kw))
            return -len(self.rows)


def items() -> list[dict]:
    lib = load_library()
    out = [pictures.item_of_entry(e) for e in lib.entries.values()]
    return out + [pictures.item_of_controller(p) for p in load_controllers().values()]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--redo", nargs="*", default=[], help="keys to draw again (entry id, or c--<controller id>)")
    ap.add_argument("--only", nargs="*", default=[], help="draw only these keys")
    ap.add_argument("--dry", action="store_true", help="print the prompts, call nothing")
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--db", default=str(ROOT / "data/kg.sqlite"))
    a = ap.parse_args()
    have = pictures.index()
    todo = [i for i in items() if (i["key"] in a.only if a.only else (i["key"] not in have or i["key"] in a.redo))]
    if a.dry:
        for i in todo:
            print(f"{i['key']}  search={pictures.searched(i)}\n   {pictures.prompt_for(i)}\n")
        return
    print(f"{len(todo)} to draw, {len(have)} already kept")
    calls, t0, done, failed = Calls(), time.time(), 0, []
    with ThreadPoolExecutor(max_workers=a.workers) as pool:
        futs = {pool.submit(pictures.make, i, store=calls): i for i in todo}
        for f in as_completed(futs):
            i = futs[f]
            try:
                row = f.result()
                done += 1
                print(f"  {i['key']:44} {'checked' if row['checked'] else 'NOT CHECKED'}  tries {row['tries']}  "
                      f"${row['cost_usd']:.3f}")
            except Exception as e:  # noqa: BLE001 - one item failing never stops the others
                failed.append(i["key"])
                print(f"  {i['key']:44} FAILED  {type(e).__name__}: {str(e)[:200]}")
    store = Store(a.db)
    for args, kw in calls.rows:
        store.log_llm_call(*args, **kw)
    cost = sum(args[6] for args, _ in calls.rows)
    print(f"{done} drawn, {len(failed)} failed {failed}; {len(calls.rows)} model calls, ${cost:.2f}, "
          f"{time.time() - t0:.0f} s")


if __name__ == "__main__":
    main()
