"""Why it matters: the case for a building knowledge graph as the foundation for agentic, autonomous buildings.
The page is a scroll-synced story (app/story.py): one card per argument, each with one visual."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "src"))

from projectmodel.app.shell import get_store, knowledge_model  # noqa: E402
from projectmodel.app.story import show  # noqa: E402
from projectmodel.overview import why  # noqa: E402

show(why.build(get_store(), knowledge_model()), key="why_story")
