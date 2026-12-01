"""Roadmap, high level and in plain words: what the app does, what you can do with it today, how it stays
trustworthy, and what comes next. Built by overview/roadmap.py, so Streamlit and the React app show the same page."""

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
