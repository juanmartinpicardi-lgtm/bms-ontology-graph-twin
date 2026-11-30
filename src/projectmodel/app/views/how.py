"""How it works: the pipeline step by step, the two layers (shared vs per project), and what every fact carries.
A scroll-synced story (app/story.py); every number on it is read from the knowledge model or the graph."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "src"))

from projectmodel.app.shell import get_store, knowledge_model  # noqa: E402
from projectmodel.app.story import show  # noqa: E402
from projectmodel.overview import how  # noqa: E402

show(how.build(get_store(), knowledge_model()), key="how_story")
