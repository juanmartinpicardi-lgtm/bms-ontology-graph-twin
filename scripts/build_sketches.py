"""Draw the D10 sketch test set and its answer keys (src/projectmodel/sketch/fixtures.py).

    uv run python scripts/build_sketches.py              # every sketch -> tests/fixtures/sketches/
    uv run python scripts/build_sketches.py hand_hw_loop # just these

Uses the macOS handwriting fonts (Noteworthy, Bradley Hand, Marker Felt) when they are there; the images are
committed, so this only runs when a sketch changes.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from projectmodel.sketch.fixtures import build  # noqa: E402

if __name__ == "__main__":
    for p in build(only=sys.argv[1:] or None):
        print(p.relative_to(ROOT))
