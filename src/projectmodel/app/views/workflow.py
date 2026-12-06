"""The workflow: Documents → Ontology → Knowledge graph → Agentic use cases, four boxes played one after the other
(projectmodel/overview/workflow.py). The same page the React app shows under Overview › The workflow."""

import streamlit as st

from projectmodel.app.shell import box
from projectmodel.overview.workflow import render

# The page scrolls inside its own frame; the card holds it edge to edge.
st.html("""<style>
.st-key-box_fit_workflow { padding: 0 !important; overflow: hidden !important; }
.st-key-box_fit_workflow iframe { display: block; border-radius: 4px; }
</style>""")
with box("workflow", fit=True):
    st.iframe(render(st.context.theme.type), height=860)
