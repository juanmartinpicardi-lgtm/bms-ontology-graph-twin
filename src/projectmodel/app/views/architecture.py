"""Architecture: the app's parts and how data moves between them, on one screen.

One diagram: the flow left to right (inputs, readers, mapper, knowledge graph, review, views and agent), and under it
what serves every step (knowledge model, tribal knowledge, AI layer). Then the principles, where data lives and the
stack. The words come from agent/foundations.py, which the agent also reads, so the page and the agent agree."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "src"))

from projectmodel.app.shell import THEME, theme  # noqa: E402
from projectmodel.app.story import show  # noqa: E402
from projectmodel.overview import architecture  # noqa: E402

show(architecture.build(THEME[theme()]), key="architecture")
