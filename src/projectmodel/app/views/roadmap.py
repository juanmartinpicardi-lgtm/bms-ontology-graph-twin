"""Roadmap: docs/plan-workflow-ai.md in plain words for a new user. What the app does, the principles, where AI
plays (today and next), Brick versus what we add, the harsh reality (the stress test), the work packages, and how
complete each project is with what to do next.

A scroll-synced story (app/story.py) like How it works and Ontology. Live data: the stages and packages from
projectmodel/roadmap.py, the stress results from reports/stress_intake.json (scripts/stress_intake.py), and each
project's completeness from projectmodel/progress.py (the graph standard behind the Complete graph page)."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "src"))

from projectmodel.app.shell import get_store, knowledge_model  # noqa: E402
from projectmodel.app.story import show  # noqa: E402
from projectmodel.overview import roadmap  # noqa: E402

import streamlit as st  # noqa: E402

DB = ROOT / "data/kg.sqlite"


@st.cache_data(show_spinner="Measuring each project…")
def page(stamp: float):
    return roadmap.build(get_store(), knowledge_model())


show(page(DB.stat().st_mtime if DB.exists() else 0.0), key="roadmap_story")
