"""The app's typeface: Roobert (variable, weights 300-900), from Roobert.zip at the repo root.

The standalone HTML views (3D viewers, graph, sequences, tour...) run in iframes and are also saved as files: each
template has a `<!--__FONTS__-->` slot that `with_fonts` fills, by default with the font inline as a data URI, so a
page opens anywhere. `inline=False` links the font file instead (STATIC_URL)."""

import base64
from functools import lru_cache
from pathlib import Path

FAMILY = "Roobert"
FONT_FILE = Path(__file__).resolve().parent / "app" / "static" / "fonts" / "RoobertVF.woff2"
# Relative: an iframe's srcdoc page resolves it against the app page's own address
STATIC_URL = "app/static/fonts/RoobertVF.woff2"
SLOT = "<!--__FONTS__-->"


def _face(src: str) -> str:
    return (f'@font-face {{ font-family: "{FAMILY}"; font-style: normal; font-weight: 300 900; font-display: swap; '
            f'src: url({src}) format("woff2"); }}')


@lru_cache(maxsize=1)
def font_face_css() -> str:
    """The inline @font-face (about 160 KB), for pages saved as files."""
    return _face("data:font/woff2;base64," + base64.b64encode(FONT_FILE.read_bytes()).decode("ascii"))


# The theme from the page's own address (?theme=light|dark), set before the first paint: the views used to start in
# their light default and switch when the app's message came, a white flash in a dark app (ux-review K8). A page
# opened without ?theme= keeps its own default.
THEME_JS = ('<script>try{var t=new URLSearchParams(location.search).get("theme");'
            'if(t==="light"||t==="dark")document.documentElement.dataset.theme=t;}catch(e){}</script>')


def with_fonts(html: str, inline: bool = True) -> str:
    """Fill the template's font slot: inline by default, else linked to the font file (STATIC_URL). The slot also gets
    the theme from the address (THEME_JS)."""
    css = font_face_css() if inline else _face(STATIC_URL)
    return html.replace(SLOT, f"{THEME_JS}<style>{css}</style>", 1)
