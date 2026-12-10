"""How well the automatic page pick finds each step's pages in a full drawing set (page_pick.py).

The example projects' step documents were cut from their full bid sets by hand (intake/examples.py, `pages`): those
page numbers are the answer key. For each set and step this prints the pages ticked, the pages that should be, and
recall / precision. The held-out set (liberty_boe) is never opened (CLAUDE.md §5).

    PYTHONPATH=src .venv/bin/python scripts/score_page_pick.py
"""
from __future__ import annotations

import sys
from pathlib import Path

from projectmodel.intake import examples, page_pick

ROOT = Path(__file__).resolve().parents[1]


def score() -> list[dict]:
    out = []
    for ex in examples.EXAMPLES.values():
        if not ex.drawings or ex.slug == "liberty_boe":
            continue
        path = ROOT / "data/raw" / ex.slug / ex.drawings
        if not path.is_file():
            print(f"{ex.slug}: {path.name} not on this machine, skipped", file=sys.stderr)
            continue
        rows = page_pick.sort_file(path)
        for step, doc in ex.docs.items():
            if step not in page_pick.STEP_KINDS or not doc.pages:
                continue
            want = {p - 1 for p in doc.pages}
            got = {r["page"] for r in page_pick.suggest(rows, step) if r["suggested"]}
            sure = {r["page"] for r in page_pick.suggest(rows, step) if r["suggested"] and not r["check"]}
            hit = want & got
            out.append({"set": ex.slug, "step": step, "want": sorted(want), "got": sorted(got),
                        "recall": len(hit) / len(want), "precision": len(hit) / len(got) if got else 0.0,
                        "sure_precision": len(want & sure) / len(sure) if sure else 1.0,
                        "check": sorted(r["page"] for r in page_pick.suggest(rows, step) if r["check"])})
    return out


def main() -> None:
    rows = score()
    for r in rows:
        print(f"{r['set']:12} {r['step']:10} recall {r['recall']:4.0%}  precision {r['precision']:4.0%}  "
              f"want {page_pick.ranges(r['want']):18} got {page_pick.ranges(r['got']):24} check {page_pick.ranges(r['check'])}")
    if rows:
        n = len(rows)
        print(f"\nmean recall {sum(r['recall'] for r in rows) / n:.0%}, "
              f"mean precision {sum(r['precision'] for r in rows) / n:.0%} (pages not marked Check: "
              f"{sum(r['sure_precision'] for r in rows) / n:.0%}) over {n} set-steps")


if __name__ == "__main__":
    main()
