"""Seed the equipment library from the dev document sets and print the done-when numbers.

    uv run python scripts/seed_library.py            # write library/entries/ and library/seed-report.md
    uv run python scripts/seed_library.py --dry-run  # count only, write nothing

Reads Troop D, msu_mbb and itd_d1_lab only. liberty_boe is held out and refused.
"""
from __future__ import annotations

import argparse
import json

from projectmodel.equipment_library.catalog import LIBRARY_DIR
from projectmodel.equipment_library.seed import markdown, seed


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--dry-run", action="store_true", help="count only, write nothing")
    ap.add_argument("--json", action="store_true", help="print the full report as JSON")
    a = ap.parse_args()
    rep = seed(write=not a.dry_run)
    text = markdown(rep)
    if not a.dry_run:
        (LIBRARY_DIR / "seed-report.md").write_text(text)
    print(json.dumps(rep, indent=1, default=str) if a.json else text)


if __name__ == "__main__":
    main()
