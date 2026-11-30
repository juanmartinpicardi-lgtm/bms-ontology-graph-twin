"""The pitch: one line. First the graph, then the agents.
Behind it, in 3D, an agent troubleshoots a warm room by walking the graph, hop by hop, to the root cause: the
reason the graph comes first. The scenario is illustrative (a typical VAV → AHU → chilled water chain, like
Alpha's); the page says so."""

import streamlit as st

from projectmodel.app.shell import box
from projectmodel.overview.pitch import render


# The animation is a fixed stage: it fills its card edge to edge, and neither the card nor the page scrolls.
st.html("""<style>
.st-key-box_fit_pitch { padding: 0 !important; overflow: hidden !important; }
.st-key-box_fit_pitch iframe { display: block; border-radius: 10px; }
[data-testid="stMain"]:has(.st-key-box_fit_pitch) { overflow: hidden !important; }
.block-container:has(.st-key-box_fit_pitch) { padding-bottom: 0 !important; }
</style>""")
with box("pitch", fit=True):
    st.iframe(render(st.context.theme.type), height=640)
