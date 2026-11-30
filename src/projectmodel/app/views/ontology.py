"""Ontology: what the graph borrows from Brick, what our extension adds, what our own layer adds on top, and where
each input of the app (floor plans, equipment schedules, sequences, controls submittal and riser, BMS points, tribal
knowledge) lands in that framework. Ends with what a complete graph still needs.

A scroll-synced story (app/story.py), like How it works. Counts are read from the knowledge model, the tag rules
and the code's own relation lists, so the page follows the model when it changes."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "src"))

from projectmodel.app.shell import get_store, knowledge_model  # noqa: E402
from projectmodel.app.story import show  # noqa: E402
from projectmodel.overview import ontology  # noqa: E402

show(ontology.build(get_store(), knowledge_model()), key="ontology_story")
