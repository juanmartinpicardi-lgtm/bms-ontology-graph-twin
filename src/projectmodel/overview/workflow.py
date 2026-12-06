"""The workflow: Documents → Ontology → Knowledge graph → Agentic use cases, as four boxes played one after the other.

1. Documents: made by people, for people. A model reads them (the AI edge) and finds the terms on a page.
2. Ontology: the rulebook, the same for every project. Each term found is matched to a kind of thing.
3. Knowledge graph: this building in layers (building, floors and spaces, equipment, sequences, points), built from
   the matches. The single source of truth, kept current.
4. Agentic use cases: an agent writes and runs a functional test of AHU-2's economizer by walking the graph; the
   graph lights the nodes it uses. The agent's box carries the AI edge.

The building, documents and readings are examples; the page says so. It is one standalone document, made from the
files in overview/flow/ (the v2 "four boxes" prototype in prototypes/overview-idea/v2/): app/views/workflow.py shows
it in Streamlit, api/overview.py serves it to the React app. It uses the app's tokens in both themes
(docs/design-language.md)."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from ..fonts import with_fonts

HERE = Path(__file__).resolve().parent / "flow"


@lru_cache(maxsize=1)
def _template() -> str:
    page = (HERE / "page.html").read_text(encoding="utf-8")
    return (page.replace("/*__GRAPH__*/", (HERE / "graph3d.js").read_text(encoding="utf-8"))
                .replace("/*__STORY__*/", (HERE / "story.js").read_text(encoding="utf-8")))


def render(theme: str | None = "dark") -> str:
    """The page as one document, in the app's theme."""
    return with_fonts(_template()).replace("__THEME__", "light" if theme == "light" else "dark")
