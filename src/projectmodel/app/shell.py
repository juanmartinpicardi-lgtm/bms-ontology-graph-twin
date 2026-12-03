"""Shared app state. The active project is chosen once (header dropdown, Projects page or a ?project= link) and
read by every project page, so switching building switches every view at once."""

from __future__ import annotations

import html
import os
from pathlib import Path
from urllib.parse import quote

import streamlit as st

from projectmodel.app.backdrop import graph_backdrop
from projectmodel.db.store import Store
from projectmodel.knowledge_model import load_knowledge_model
from projectmodel.locate import google_map_html, osm_embed_url
from projectmodel.projects import DEFAULT, list_projects, main_projects, site_of, summaries

ROOT = Path(__file__).resolve().parents[3]
DB = ROOT / "data/kg.sqlite"


@st.cache_resource
def knowledge_model():
    return load_knowledge_model()


def viewer_options(key: str, default: int, note: str = "") -> int:
    """A small "View" popover above a 3D viewer (its height, plus a note); returns the height. The viewers have their
    own controls inside; this only holds what the app decides."""
    with st.popover("View", icon=":material/tune:"):
        height = st.slider("Viewer height", 500, 1400, default, 20, key=f"{key}_height")
        if note:
            st.caption(note)
    return height


def secret(name: str) -> str:
    """From .streamlit/secrets.toml, else the environment (NAME in upper case). Empty when not set."""
    try:
        value = st.secrets.get(name, "")
    except Exception:  # no secrets file at all
        value = ""
    return value or os.environ.get(name.upper(), "")


def site_map(lat: float, lng: float, label: str, height: int) -> None:
    """The spot on a map: Google's satellite map and photorealistic 3D view, side by side, when a key is set; else
    OpenStreetMap's."""
    key = secret("google_maps_browser_key") or secret("google_maps_api_key")
    st.iframe(google_map_html(lat, lng, label, key, theme()) if key else osm_embed_url(lat, lng), height=height)


def get_store() -> Store:
    return Store(DB)


@st.cache_resource(show_spinner="First start: mapping Alpha into the knowledge graph (about a minute)…")
def ensure_database() -> None:
    """A fresh checkout (e.g. Streamlit Cloud) has no database, since data/*.sqlite is not in git: build it once from
    the blind exports and the sequences, into a temporary file moved into place when complete."""
    if DB.exists():
        return
    from projectmodel.build import build_all
    tmp = DB.with_suffix(".building.sqlite")
    tmp.unlink(missing_ok=True)
    build_all(tmp)
    tmp.replace(DB)


def active_project(projects: list[str]) -> str:
    """A ?project= deep link wins once (each new link); after that the picker decides."""
    linked = st.query_params.get("project")
    if linked in projects and linked != st.session_state.get("_linked_project"):
        st.session_state["project"] = st.session_state["_linked_project"] = linked
    p = st.session_state.get("project")
    if p not in projects:
        p = DEFAULT if DEFAULT in projects else projects[0]
        st.session_state["project"] = p
    return p


def set_project(project: str) -> None:
    st.session_state["project"] = project


# No sidebar anywhere: a black top bar names the app, a fixed icon rail under it picks the area (Overview, Projects,
# Shared knowledge), folder tabs pick the page inside it, and the project header switches building. Page controls
# live on the page.
# Design language (docs/reference: the "List of sites" portal screen): the top bar and the rail are black in dark
# mode and white in light mode; the rail's selected item is a grey tile with a blue bar on its left, its icons thin outlines. A page opens
# with its title in a regular 28px face, then its pages as folder tabs: grey tabs, the open one in the colour of the
# band below it, a band that fades from dark into the page. Sub-tabs are plain labels underlined in the accent, with
# their count in a pill. Sections are flat panels with a thin grey outline; tables have uppercase, letter-spaced
# headers and thin row lines. Written down in docs/design-language.md; the React app (web/src/styles/tokens.css) uses
# the same values, so change both together.
THEME = {
    "dark": {"accent": "#7CC1FA", "accent_hover": "#A6D5FC", "text": "#F0F0F0", "text2": "#D0D0D0",
             "mute": "#B0B0B0", "line": "#454545", "panel_line": "#585858", "card": "#252525", "card2": "#202020",
             "input": "#202020", "input_line": "#8A8A8A", "input_hover": "#C8C8C8", "on_accent": "#202020",
             "tag_line": "#A0A0A0", "shadow": "none", "bg": "#202020", "graph": "#9FD6FF", "good": "#89B445",
             "warn": "#DA8A39", "bad": "#FF644C", "tab": "#303030", "tab_hover": "#3A3A3A", "band": "#101010",
             "foot": "#303030", "search_btn": "#707070"},
    "light": {"accent": "#1792E5", "accent_hover": "#005EAC", "text": "#303030", "text2": "#505050",
              "mute": "#707070", "line": "#D8D8D8", "panel_line": "#C0C0C0", "card": "#FFFFFF", "card2": "#F7F7F7",
              "input": "#FFFFFF", "input_line": "#909090", "input_hover": "#505050", "on_accent": "#FFFFFF",
              "tag_line": "#909090", "shadow": "none", "bg": "#F0F0F0", "graph": "#005EAC", "good": "#007000",
              "warn": "#C98A12", "bad": "#EE3124", "tab": "#E0E0E0", "tab_hover": "#D4D4D4", "band": "#FFFFFF",
              "foot": "#F0F0F0", "search_btn": "#B0B0B0"},
}
# The top bar and the rail follow the theme: black in dark mode, white in light mode (the whole app turns light).
NAV_THEME = {
    "dark": {"bg": "#000000", "fg": "#FFFFFF", "hover": "#1C1C1C", "on": "#404040", "bar": "#60A5E5",
             "mark": "#FFFFFF", "edge": "rgba(0,0,0,.35)"},
    "light": {"bg": "#FFFFFF", "fg": "#303030", "hover": "#EDEDED", "on": "#E0E0E0", "bar": "#1792E5",
              "mark": "#F0F0F0", "edge": "rgba(0,0,0,.10)"},
}
ACCENT = THEME["dark"]["accent"]
TOP_H, RAIL_W = 50, 56  # the top bar's height and the rail's width, in px


def _svg(body: str, stroke: float = 1.25) -> str:
    """A thin line icon (24px grid) as a CSS url(), drawn in currentColor through a mask."""
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="black" '
           f'stroke-width="{stroke}" stroke-linecap="round" stroke-linejoin="round">{body}</svg>')
    return f'url("data:image/svg+xml;utf8,{quote(svg)}")'


ICONS = {
    "overview": _svg('<path d="M3.5 10.5 12 3.5l8.5 7"/><path d="M5.5 9v11.5h13V9"/><path d="M10 20.5v-6h4v6"/>'),
    "projects": _svg('<path d="M4.5 20.5V3.5h9.5v17"/><path d="M14 8.5h5.5v12"/><path d="M2.5 20.5h19"/>'
                     '<path d="M7.5 7h1M10.5 7h1M7.5 10h1M10.5 10h1M7.5 13h1M10.5 13h1M7.5 16h1M10.5 16h1'
                     'M16.5 12h1M16.5 15h1"/>'),
    "shared": _svg('<circle cx="12" cy="4.8" r="2"/><circle cx="4.8" cy="18.5" r="2"/><circle cx="19.2" cy="18.5" r="2"/>'
                   '<circle cx="12" cy="13" r="1.7"/><path d="M12 6.8v4.5M10.6 14.1l-4.2 3.1M13.4 14.1l4.2 3.1'
                   'M6.8 18.5h10.4"/>'),
    "back": _svg('<path d="M21 12H3.5M10 5 3 12l7 7"/>', 1.4),
    "burger": _svg('<path d="M2.5 6h19M2.5 12h19M2.5 18h19"/>', 1.4),
    "search": _svg('<circle cx="14" cy="10" r="6"/><path d="M9.8 14.2 3.5 20.5"/>', 1.4),
}


def theme() -> str:
    return "light" if st.context.theme.type == "light" else "dark"


def chrome_css() -> str:
    """The app's chrome for the current light/dark theme: the rail, the tabs, the page header and the cards every
    section sits in (a container keyed box_<name> is a card). Content uses the full width of the screen."""
    t = theme()
    c = THEME[t]
    NAV = NAV_THEME[t]
    return f"""<style>
[data-testid="stSidebar"], [data-testid="stSidebarCollapsedControl"], [data-testid="stExpandSidebarButton"] {{
  display: none !important; }}
[data-testid="stApp"] {{ background: {c["bg"]}; }}
/* A faint knowledge graph far behind the page, strongest top right and fading out towards the content */
[data-testid="stApp"]::before {{ content: ""; position: fixed; inset: 0; pointer-events: none; z-index: 0;
  background: {graph_backdrop(c["graph"])} center / cover no-repeat;
  -webkit-mask-image: radial-gradient(ellipse 75% 85% at 85% 10%, #000 0%, rgba(0,0,0,.35) 55%, transparent 100%);
  mask-image: radial-gradient(ellipse 75% 85% at 85% 10%, #000 0%, rgba(0,0,0,.35) 55%, transparent 100%); }}
[data-testid="stAppViewContainer"] {{ position: relative; z-index: 1; background: transparent; }}
[data-testid="stMain"], [data-testid="stBottomBlockContainer"] {{ background: transparent; }}
.block-container {{ padding-top: {TOP_H + 14}px; padding-left: {RAIL_W + 24}px; padding-right: 24px; max-width: none; }}
[data-testid="stHeader"] {{ z-index: 999998; }}
[data-testid="stHeader"], [data-testid="stHeader"] * {{ background: transparent; pointer-events: none; }}
[data-testid="stHeader"] button, [data-testid="stHeader"] button * {{ pointer-events: auto; }}
[data-testid="stAppDeployButton"] {{ display: none; }}

/* The top bar: the menu button, the app's mark and name. Black in dark mode, white in light mode. */
#pm-topbar {{ position: fixed; left: 0; right: 0; top: 0; height: {TOP_H}px; z-index: 2; background: {NAV["bg"]};
  display: flex; align-items: center; box-shadow: 0 2px 10px {NAV["edge"]};
  border-bottom: 1px solid {c["line"] if t == "light" else NAV["bg"]}; }}
#pm-nav {{ width: {RAIL_W}px; height: {TOP_H}px; flex: 0 0 auto; }}
#pm-nav summary {{ list-style: none; width: {RAIL_W}px; height: {TOP_H}px; display: flex; align-items: center;
  justify-content: center; cursor: pointer; color: {NAV["fg"]}; }}
#pm-nav summary::-webkit-details-marker {{ display: none; }}
#pm-nav summary::after {{ content: ""; width: 26px; height: 26px; background: currentColor;
  -webkit-mask: {ICONS["burger"]} center / contain no-repeat; mask: {ICONS["burger"]} center / contain no-repeat; }}
#pm-nav summary:hover {{ background: {NAV["hover"]}; }}
#pm-nav summary:focus-visible {{ outline: 2px solid {NAV["bar"]}; outline-offset: -2px; }}
.pm-brand {{ display: flex; align-items: center; gap: 14px; margin-left: 6px; color: {NAV["fg"]}; white-space: nowrap; }}
.pm-mark {{ width: 24px; height: 24px; display: flex; align-items: center; justify-content: center; }}
.pm-name {{ font-size: 13px; line-height: 1; font-weight: 500; letter-spacing: .32em; text-transform: uppercase; }}
.pm-name i {{ font-style: normal; opacity: .55; }}

/* Local navigation: a rail under the top bar (the top bar's colour), thin outline icons; the menu button opens it with names */
.st-key-rail {{ position: fixed; left: 0; top: {TOP_H}px; bottom: 0; width: {RAIL_W}px; z-index: 999995;
  background: {NAV["bg"]}; padding: 6px 0 14px; align-items: stretch; gap: 0;
  box-shadow: 2px 0 8px {NAV["edge"]}; overflow: visible;
  border-right: 1px solid {c["line"] if t == "light" else NAV["bg"]}; }}
.st-key-rail > div {{ width: 100% !important; }}
.st-key-rail [data-testid="stPageLink"] {{ width: 100%; }}
.st-key-rail [data-testid="stPageLink-NavLink"] {{ position: relative; width: 100%; height: 56px; margin: 0;
  justify-content: flex-start; padding: 0 0 0 {(RAIL_W - 26) // 2}px; border-radius: 0; color: {NAV["fg"]};
  background: transparent; gap: 16px; }}
.st-key-rail [data-testid="stPageLink-NavLink"]::after {{ content: ""; order: -1; flex: 0 0 26px; height: 26px;
  background: currentColor; -webkit-mask: var(--ico) center / contain no-repeat; mask: var(--ico) center / contain no-repeat; }}
.st-key-rail [data-testid="stPageLink-NavLink"] [data-testid="stMarkdownContainer"] {{ display: none; }}
.st-key-rail [data-testid="stPageLink-NavLink"] > span:has([data-testid="stIconMaterial"]) {{ display: none; }}
.st-key-rail [data-testid="stPageLink-NavLink"] p {{ color: {NAV["fg"]}; font-size: 15px; font-weight: 400;
  white-space: nowrap; }}
.st-key-rail [data-testid="stPageLink-NavLink"]:hover {{ background: {NAV["hover"]}; }}
[class*="st-key-rail_on_"] [data-testid="stPageLink-NavLink"], [class*="st-key-rail_on_"] [data-testid="stPageLink-NavLink"]:hover {{
  background: {NAV["on"]}; }}
[class*="st-key-rail_on_"] [data-testid="stPageLink-NavLink"]::before {{ content: ""; position: absolute; left: 0;
  top: 0; bottom: 0; width: 4px; background: {NAV["bar"]}; }}
.st-key-rail_overview, .st-key-rail_on_overview {{ --ico: {ICONS["overview"]}; }}
.st-key-rail_projects, .st-key-rail_on_projects {{ --ico: {ICONS["projects"]}; }}
.st-key-rail_shared, .st-key-rail_on_shared {{ --ico: {ICONS["shared"]}; }}
body:has(#pm-nav[open]) .st-key-rail {{ width: 232px; }}
body:has(#pm-nav[open]) .st-key-rail [data-testid="stPageLink-NavLink"] [data-testid="stMarkdownContainer"] {{
  display: block; }}

/* Page header: a back arrow on a project page, the title in a regular 28px face, its description in grey */
.st-key-areabar, .st-key-projbar {{ padding-bottom: 0; margin-bottom: 0; }}
.page-title {{ font-size: 28px; line-height: 36px; font-weight: 400; color: {c["text"]}; margin: 0;
  letter-spacing: .2px; }}
.st-key-titlebar {{ min-height: 44px; margin-bottom: 6px; }}
.st-key-titlebar [data-testid="stCaptionContainer"] {{ margin-top: 8px; }}
.st-key-titlebar [data-testid="stCaptionContainer"] p {{ font-size: 15px; color: {c["mute"]}; }}
.st-key-backlink [data-testid="stPageLink-NavLink"] {{ width: 36px; height: 36px; padding: 0; margin: 0 4px 0 -6px;
  justify-content: center; color: {c["text"]}; background: transparent; }}
.st-key-backlink [data-testid="stPageLink-NavLink"] > * {{ display: none; }}
.st-key-backlink [data-testid="stPageLink-NavLink"]::after {{ content: ""; width: 28px; height: 28px;
  background: currentColor; -webkit-mask: {ICONS["back"]} center / contain no-repeat;
  mask: {ICONS["back"]} center / contain no-repeat; }}
.st-key-backlink [data-testid="stPageLink-NavLink"]:hover {{ color: {c["accent"]}; background: transparent; }}

/* Streamlit's toolbar (the theme switch and the menu) sits in the top bar (THEME_WATCH_JS moves it level with it),
   drawn like the top bar's own tools: plain icons in the top bar's colours. */
[data-testid="stHeader"] [data-testid="stBaseButton-header"], #pm-theme {{ height: 36px; min-height: 36px;
  min-width: 36px; padding: 0 10px; border-radius: 4px; background: transparent; border: 0;
  color: {NAV["fg"]}; display: inline-flex; align-items: center; justify-content: center; gap: 6px; }}
[data-testid="stHeader"] [data-testid="stBaseButton-header"]:hover, #pm-theme:hover {{
  background: {NAV["hover"]} !important; color: {NAV["fg"]}; }}
[data-testid="stHeader"] [data-testid="stBaseButton-header"] * {{ color: inherit; fill: currentColor; }}
[data-testid="stHeader"] [data-testid="stToolbarActionButtonLabel"] {{ font-size: 14px; font-weight: 400;
  color: {NAV["fg"]}; }}
[data-testid="stHeader"] [data-testid="stMainMenu"] svg {{ fill: {NAV["fg"]}; color: {NAV["fg"]}; }}
[data-testid="stToolbarActions"] {{ gap: 4px; align-items: center; }}
[data-testid="stToolbarActionButton"] {{ margin: 0; }}
/* "Running… Stop": out of the crowded corner, a small pill at the bottom left, by the rail */
[data-testid="stStatusWidget"] {{ position: fixed !important; left: {RAIL_W + 12}px; bottom: 14px; top: auto !important;
  right: auto !important; z-index: 999996; display: flex; align-items: center; gap: 6px; padding: 4px 6px 4px 10px;
  border-radius: 4px; background: {c["card"]} !important; border: 1px solid {c["panel_line"]};
  pointer-events: auto; }}
[data-testid="stStatusWidget"] * {{ pointer-events: auto; }}
/* The top bar's right end: the agent panel, settings and you, left of Streamlit's toolbar (--pm-tb wide) */
.st-key-projpick [data-baseweb="select"] > div {{ min-height: 36px; border-radius: 4px; min-width: 200px; }}
.st-key-toptools {{ position: fixed; top: {(TOP_H - 36) // 2}px; right: calc(var(--pm-tb, 84px) + 6px); left: auto;
  width: max-content !important; z-index: 999997; gap: 4px !important; }}
.st-key-toptools [data-testid^="stBaseButton-"], .st-key-top_settings [data-testid="stPopoverButton"] {{
  width: 36px; min-height: 36px; height: 36px; padding: 0; justify-content: center; border-radius: 4px;
  background: transparent; border: 0; }}
.st-key-toptools [data-testid^="stBaseButton-"]:hover, .st-key-top_settings [data-testid="stPopoverButton"]:hover {{
  background: {NAV["hover"]}; text-decoration: none; }}
.st-key-toptools [data-testid="stIconMaterial"] {{ font-size: 21px; color: {NAV["fg"]} !important; }}
.st-key-top_settings [data-testid="stPopoverButton"] svg, .st-key-top_me [data-testid="stPopoverButton"] svg,
.st-key-top_settings [data-testid="stPopoverButton"] > div > div[aria-hidden="true"],
.st-key-top_me [data-testid="stPopoverButton"] > div > div[aria-hidden="true"] {{ display: none; }}
.st-key-top_me {{ margin-left: 6px; }}
.st-key-top_me [data-testid="stPopoverButton"] {{ width: 34px; min-height: 34px; height: 34px; padding: 0;
  border-radius: 50%; justify-content: center; background: #D0D0D0; border: 0; }}
.st-key-top_me [data-testid="stPopoverButton"]:hover {{ background: {"#FFFFFF" if t == "dark" else "#B8B8B8"}; }}
.st-key-top_me [data-testid="stPopoverButton"] p {{ color: #202020 !important; font-size: 13px; font-weight: 500;
  letter-spacing: .3px; }}

/* The theme switch, next to the menu: one click between light and dark */
#pm-theme {{ width: 36px; padding: 0; margin: 0; cursor: pointer; transition: background .12s ease; }}
#pm-theme:focus-visible {{ outline: 2px solid {NAV["bar"]}; outline-offset: 1px; }}
#pm-theme span {{ font-family: 'Material Symbols Rounded'; font-size: 20px; line-height: 1; }}
/* While the switch drives Streamlit's menu, the menu is not shown */
body.pm-theming [data-testid="stMainMenuPopover"] {{ opacity: 0 !important; pointer-events: none !important; }}

/* The area's pages: folder tabs. Grey tabs; the open one takes the colour of the band below it, which fades from
   dark into the page (drawn under the tabs row, full width, behind the content). */
.st-key-tabsrow {{ position: relative; align-items: flex-end !important; }}
.st-key-tabsrow::after {{ content: ""; position: absolute; top: 100%; left: -24px; right: -24px; height: 240px;
  background: linear-gradient(to bottom, {c["band"]}, color-mix(in srgb, {c["band"]} 0%, transparent));
  z-index: -1; pointer-events: none; }}
.st-key-tabs {{ gap: 2px !important; align-items: flex-end; }}
[class*="st-key-chip"] [data-testid="stPageLink-NavLink"] {{ height: 44px; padding: 0 18px; margin: 0; border: 0;
  border-radius: 4px 4px 0 0; background: {c["tab"]}; transition: background .12s ease; }}
[class*="st-key-chip"] [data-testid="stPageLink-NavLink"] > span:first-child:has([data-testid="stIconMaterial"]) {{
  display: none; }}
[class*="st-key-chip"] [data-testid="stPageLink-NavLink"] p {{ font-size: 16px; font-weight: 500; color: {c["text"]};
  letter-spacing: .2px; white-space: nowrap; }}
[class*="st-key-chip"] [data-testid="stPageLink-NavLink"]:hover {{ background: {c["tab_hover"]}; }}
.st-key-chip_on [data-testid="stPageLink-NavLink"], .st-key-chip_on [data-testid="stPageLink-NavLink"]:hover {{
  background: {c["band"]}; }}
.st-key-chip_on [data-testid="stPageLink-NavLink"] p {{ color: {c["text"]}; }}
.st-key-pagetools {{ margin-left: auto; align-self: center; }}
.st-key-pagetools:empty, .st-key-pagetools:not(:has(*)) {{ display: none; }}

/* Sub-tabs (st.tabs and segmented controls): plain labels, the open one brighter and underlined in the accent; a
   count sits in an accent pill (a :blue-badge[...] in the label) */
[data-testid="stTabs"] [role="tablist"] {{ gap: 36px; border-bottom: 0; box-shadow: none; }}
[data-testid="stTabs"] [role="tablist"]::after, [data-testid="stTabs"] [role="tablist"]::before {{ display: none; }}
[data-testid="stTab"] {{ padding: 6px 0 9px; height: auto; min-height: 0; background: transparent; }}
[data-testid="stTab"] p {{ font-size: 16px; font-weight: 400; color: {c["text2"]}; letter-spacing: .2px; }}
[data-testid="stTab"]:hover p {{ color: {c["text"]}; }}
[data-testid="stTab"][aria-selected="true"] p {{ color: {c["text"]}; font-weight: 500; }}
[data-testid="stTab"] .react-aria-SelectionIndicator {{ height: 3px; background: {c["accent"]}; border-radius: 0; }}
[data-testid="stTab"] [data-testid="stMarkdownContainer"] p, button[data-variant="segmented_control"] p {{
  display: inline-flex; align-items: center; gap: 8px; }}
[data-testid="stTab"] .stMarkdownBadge, button[data-variant="segmented_control"] .stMarkdownBadge {{
  background: {c["accent"]} !important; color: {c["on_accent"]} !important; border-radius: 999px !important;
  padding: 0 9px !important; min-width: 26px; display: inline-flex; align-items: center; justify-content: center;
  font-size: 15px !important; line-height: 23px; height: 23px; font-weight: 400; letter-spacing: .3px; margin: 0; }}
[role="radiogroup"]:has(> button[data-variant="segmented_control"]) {{ gap: 32px; flex-wrap: wrap; }}
button[data-variant="segmented_control"] {{ background: transparent !important; border: 0 !important;
  border-radius: 0 !important; border-bottom: 3px solid transparent !important; padding: 6px 0 6px !important;
  min-height: 36px; box-shadow: none !important; margin: 0 !important; }}
button[data-variant="segmented_control"] p {{ font-size: 16px !important; font-weight: 400 !important;
  color: {c["text2"]} !important; letter-spacing: .2px !important; }}
button[data-variant="segmented_control"]:hover p {{ color: {c["text"]} !important; }}
button[data-variant="segmented_control"] [data-testid="stIconMaterial"] {{ display: none; }}
button[data-variant="segmented_control"][data-selected="true"] {{ border-bottom-color: {c["accent"]} !important; }}
button[data-variant="segmented_control"][data-selected="true"] p {{ color: {c["text"]} !important; font-weight: 500 !important; }}

/* Sections: flat panels with a thin grey outline, square corners, no shadow */
[class*="st-key-box_"] {{ border: 1px solid {c["panel_line"]} !important; border-radius: 2px !important;
  background: {c["card"]}; box-shadow: none; padding: 16px 20px !important; }}
[class*="st-key-box_"] [class*="st-key-box_"] {{ background: {c["card2"]}; border-color: {c["line"]} !important;
  box-shadow: none; padding: 14px 16px !important; }}

/* Tables: the grid sits flush in its panel; headers are uppercase (table()), rows have thin lines. A table panel
   (a container keyed tablepanel_...) adds a search bar on top and a footer with the row count, as one outlined block. */
[data-testid="stDataFrame"] [data-testid="stDataFrameResizable"] {{ border-radius: 0 !important; }}
[class*="st-key-tablepanel_"] {{ gap: 0 !important; border: 1px solid {c["panel_line"]}; background: {c["card2"]}; }}
[class*="st-key-tablepanel_"] [data-testid="stDataFrameResizable"] {{ border-left: 0 !important;
  border-right: 0 !important; }}
[class*="st-key-tabletools_"] {{ padding: 6px 12px 6px 4px; min-height: 46px; }}
[class*="st-key-tablefoot_"] {{ background: {c["foot"]}; padding: 4px 12px 4px 16px; min-height: 44px;
  border-top: 1px solid {c["panel_line"]}; }}
[class*="st-key-tablefoot_"] [data-testid="stCaptionContainer"] p {{ font-size: 14px; color: {c["text2"]}; }}
/* A search field (key search_...) has a grey search button at its right end, as one control */
[class*="st-key-search_"] [data-testid="stTextInputRootElement"] {{ border-radius: 0 !important;
  padding-right: 44px; position: relative; background: {c["card2"]} !important; }}
[class*="st-key-search_"] [data-testid="stTextInputRootElement"]::after {{ content: ""; position: absolute; right: 0;
  top: 0; bottom: 0; width: 44px; background: {c["search_btn"]}; }}
[class*="st-key-search_"] [data-testid="stTextInputRootElement"]::before {{ content: ""; position: absolute;
  right: 11px; top: 50%; width: 22px; height: 22px; margin-top: -11px; z-index: 1; background: #FFFFFF;
  -webkit-mask: {ICONS["search"]} center / contain no-repeat; mask: {ICONS["search"]} center / contain no-repeat; }}

/* Buttons: 40px tall, 4px corners, letter-spaced labels. Primary is filled in the accent with dark text; secondary
   (and popovers) are outlined in the accent on a transparent ground; tertiary is an accent text link. */
[data-testid^="stBaseButton-"], [data-testid="stPopoverButton"] {{ min-height: 40px; border-radius: 4px;
  padding: 0 20px; font-size: 15px; font-weight: 500; letter-spacing: .4px; box-shadow: none;
  transition: background .12s ease, border-color .12s ease, color .12s ease; }}
[data-testid^="stBaseButton-"] p, [data-testid="stPopoverButton"] p {{ font-size: 15px; font-weight: 500;
  letter-spacing: .4px; }}
[data-testid="stBaseButton-primary"] {{ background: {c["accent"]}; border: 1px solid {c["accent"]};
  color: {c["on_accent"]}; }}
[data-testid="stBaseButton-primary"] * {{ color: {c["on_accent"]} !important; }}
[data-testid="stBaseButton-primary"]:hover {{ background: {c["accent_hover"]}; border-color: {c["accent_hover"]}; }}
[data-testid="stBaseButton-secondary"], [data-testid="stPopoverButton"] {{ background: color-mix(in srgb, {c["accent"]} 8%, transparent);
  border: 1px solid {c["accent"]}; color: {c["accent"]}; }}
[data-testid="stBaseButton-secondary"] *, [data-testid="stPopoverButton"] * {{ color: {c["accent"]}; }}
[data-testid="stBaseButton-secondary"]:hover, [data-testid="stPopoverButton"]:hover {{
  background: color-mix(in srgb, {c["accent"]} 12%, transparent); border-color: {c["accent_hover"]}; }}
[data-testid="stBaseButton-tertiary"] {{ padding: 0 6px; min-height: 32px; color: {c["accent"]}; }}
[data-testid="stBaseButton-tertiary"] * {{ color: {c["accent"]}; }}
[data-testid="stBaseButton-tertiary"]:hover {{ text-decoration: underline; text-underline-offset: 3px; }}
[data-testid^="stBaseButton-"]:disabled {{ opacity: .45; }}
[data-testid^="stBaseButton-"]:focus-visible, [data-testid="stPopoverButton"]:focus-visible {{
  outline: 2px solid {c["accent"]}; outline-offset: 2px; }}
/* A destructive action (a button keyed del_...) is outlined in red */
[class*="st-key-del_"] [data-testid^="stBaseButton-"] {{ border-color: {c["bad"]}; color: {c["bad"]};
  background: transparent; }}
[class*="st-key-del_"] [data-testid^="stBaseButton-"] * {{ color: {c["bad"]} !important; }}
[class*="st-key-del_"] [data-testid^="stBaseButton-"]:hover {{
  background: color-mix(in srgb, {c["bad"]} 12%, transparent); }}

/* Fields: 40px, dark fill inside the grey card, 1px grey outline, 4px corners; the accent on focus */
[data-testid="stWidgetLabel"] p {{ font-size: 14px; font-weight: 400; color: {c["text2"]}; }}
[data-testid="stSelectbox"] [data-baseweb="select"] > div, [data-testid="stMultiSelect"] [data-baseweb="select"] > div,
[data-testid="stTextInputRootElement"], [data-testid="stNumberInputContainer"], [data-testid="stDateInput"] > div > div,
[data-testid="stTextArea"] [data-baseweb="textarea"] {{
  background: {c["input"]} !important; border: 1px solid {c["input_line"]} !important; border-radius: 2px !important;
  min-height: 40px; transition: border-color .12s ease; }}
[data-testid="stSelectbox"] [data-baseweb="select"] > div:hover, [data-testid="stMultiSelect"] [data-baseweb="select"] > div:hover,
[data-testid="stTextInputRootElement"]:hover, [data-testid="stNumberInputContainer"]:hover,
[data-testid="stTextArea"] [data-baseweb="textarea"]:hover {{ border-color: {c["input_hover"]} !important; }}
[data-testid="stSelectbox"] [data-baseweb="select"] > div:focus-within,
[data-testid="stMultiSelect"] [data-baseweb="select"] > div:focus-within,
[data-testid="stTextInputRootElement"]:focus-within, [data-testid="stNumberInputContainer"]:focus-within,
[data-testid="stTextArea"] [data-baseweb="textarea"]:focus-within {{ border-color: {c["accent"]} !important;
  box-shadow: 0 0 0 1px {c["accent"]}; }}
[data-testid="stTextInputRootElement"] input, [data-testid="stNumberInputContainer"] input,
[data-testid="stTextArea"] textarea, [data-testid="stSelectbox"] [data-baseweb="select"] div,
[data-testid="stMultiSelect"] [data-baseweb="select"] div {{ background: transparent; font-size: 15px; }}
[data-testid="stTextInputRootElement"] input::placeholder, [data-testid="stTextArea"] textarea::placeholder {{
  font-style: italic; color: {c["mute"]}; }}
/* Drop zones are dashed, like a place to put something */
[data-testid="stFileUploaderDropzone"] {{ background: transparent; border: 1px dashed {c["input_line"]};
  border-radius: 2px; }}
[data-testid="stFileUploaderDropzone"]:hover {{ border-color: {c["accent"]}; }}
/* Tags (badges) are small outlined labels */
[data-testid="stBadge"] > span, .stBadge span {{ border-radius: 4px; font-weight: 500; letter-spacing: .2px; }}
/* Expanders and popovers share the card language */
[data-testid="stExpander"] details {{ border-radius: 2px; border-color: {c["line"]}; }}
[data-testid="stPopoverBody"] {{ border-radius: 4px; border: 1px solid {c["panel_line"]};
  box-shadow: 0 4px 14px rgba(0,0,0,.35); }}
[data-testid="stProgress"] [role="progressbar"] > div > div {{ border-radius: 4px; }}

/* Section titles inside cards: small caps, letter-spaced, like a form heading */
.box-title {{ display: flex; align-items: center; gap: 8px; margin: 0 0 2px; font-size: 14px; font-weight: 500;
  letter-spacing: 1.2px; text-transform: uppercase; color: {c["text"]}; }}
.box-title .ms {{ font-family: 'Material Symbols Rounded'; font-size: 18px; letter-spacing: 0; text-transform: none;
  color: {c["accent"]}; font-weight: 400; }}

/* The project picker sits top right of a project page */
.st-key-projpick [data-testid="stSelectbox"] [data-baseweb="select"] > div {{ min-width: 220px; min-height: 36px;
  height: 36px; }}  /* the height of the buttons beside it */
</style>"""


def box(name: str, title: str = "", icon: str = "", fit: bool = False, **kw):
    """A section of a page: a soft rounded panel with an optional small title. Use as a context manager.
    `fit`: the box runs from where it starts to the bottom of the screen, and its main viewer (its tallest frame)
    grows or shrinks to fill it, wherever the header above ends (FIT_JS). Boxes side by side get the same height."""
    c = st.container(key=f"box_fit_{name}" if fit else f"box_{name}", **kw)
    if title:
        ms = f'<span class="ms" aria-hidden="true">{icon}</span>' if icon else ""
        c.html(f'<div class="box-title">{ms}<span>{html.escape(title)}</span></div>')
    return c


# Sizes every fit box to the screen: measured in the page, so it holds when the header wraps or the window resizes.
# A fit box's height is the screen's bottom minus its top (at least MIN); its tallest frame then takes whatever
# height is left once everything else in the box is laid out. Runs once per browser tab, on resize and changes.
FIT_JS = """
export default function () {
  if (window.__pmFit) return;
  window.__pmFit = true;
  const MIN = 460, MIN_FRAME = 300, GAP = 14;
  const frames = el => {
    const out = [...el.querySelectorAll("iframe")];
    el.querySelectorAll("*").forEach(n => { if (n.shadowRoot) out.push(...n.shadowRoot.querySelectorAll("iframe")); });
    return out;
  };
  function fit() {
    const main = document.querySelector('[data-testid="stMain"]');
    const scrolled = main ? main.scrollTop : 0;
    // The agent dock's top: level with the first box under the page header, wherever the header ends.
    const hd = document.querySelector('.st-key-projbar, .st-key-areabar');
    if (hd) {
      const top = Math.round(hd.getBoundingClientRect().bottom + scrolled
                             + (parseFloat(getComputedStyle(hd).marginBottom) || 0) + GAP) + "px";
      if (document.documentElement.style.getPropertyValue("--pm-dock-top") !== top)
        document.documentElement.style.setProperty("--pm-dock-top", top);
    }
    for (const box of document.querySelectorAll('[class*="st-key-box_fit_"]')) {
      const r = box.getBoundingClientRect();
      if (!r.width) continue;
      const h = Math.max(MIN, Math.round(innerHeight - (r.top + scrolled) - GAP));
      for (const el of [box, box.parentElement]) {
        if (Math.abs(el.getBoundingClientRect().height - h) > 1 || el.style.height !== h + "px") {
          el.style.height = h + "px"; el.style.maxHeight = h + "px"; el.style.flex = "0 0 auto";
        }
      }
      box.style.overflowY = "auto";
      box.style.setProperty("--fit", h + "px");
      const fr = frames(box).filter(f => !f.closest('[data-nofit]')).sort((a, b) => b.offsetHeight - a.offsetHeight)[0];
      const kids = [...box.children].filter(k => k.offsetHeight);
      if (!fr || !kids.length) continue;
      // The frame's tight wrappers: every element between the frame and the box that holds nothing else (Streamlit's
      // element container, a component's host and its shadow root's div). The outermost one is the space the frame
      // takes in the box, whatever height the frame itself has at the moment.
      const holds = (k, n) => { for (; n; n = n.parentNode || n.host) if (n === k) return true; return false; };
      const tight = [];
      for (let el = fr.parentNode; el && el !== box; el = el.parentNode || el.host) {
        if (el.nodeType !== 1) continue;  // a shadow root: go on to its host
        const inner = [...(el.shadowRoot ? el.shadowRoot.children : el.children)]
          .filter(k => !/^(STYLE|SCRIPT|LINK)$/.test(k.tagName) && (k.offsetHeight || holds(k, fr)));
        if (inner.length !== 1) break;
        tight.push(el);
      }
      // Some wrappers have no box of their own (display: contents): the space is the outermost one that has.
      const outer = [...tight].reverse().find(el => el.offsetHeight) || fr;
      const pad = parseFloat(getComputedStyle(box).paddingBottom) || 0;
      const used = kids[kids.length - 1].getBoundingClientRect().bottom - box.getBoundingClientRect().top
                   + box.scrollTop;
      const want = Math.max(MIN_FRAME, Math.round(outer.offsetHeight + (h - pad - used)));
      if (Math.abs(want - fr.offsetHeight) <= 2 && tight.every(el => Math.abs(el.offsetHeight - want) <= 2)) continue;
      // Grow or shrink the frame and its wrappers together, so what sits below the frame moves with it and nothing
      // overlaps or leaves a gap.
      for (const el of tight) { el.style.height = want + "px"; el.style.flex = "0 0 auto"; }
      fr.style.height = want + "px";
    }
  }
  let queued = false;
  const later = () => { if (!queued) { queued = true; requestAnimationFrame(() => { queued = false; fit(); }); } };
  addEventListener("resize", later);
  new MutationObserver(later).observe(document.body, { childList: true, subtree: true });
  setInterval(fit, 800);
  fit();
}
"""
_fit = st.components.v2.component("projectmodel.fit", js=FIT_JS)


# Everything themed on the server (the chrome CSS above, every embedded viewer) reads st.context.theme.type, which
# Streamlit does not update when the user switches light/dark in its settings menu: that switch repaints Streamlit's
# own widgets but does not rerun the script, so our colours stay on the old theme. This watches the theme Streamlit
# is actually showing (the page background it sets on <body>) and reruns once when it differs from the rendered one.
THEME_WATCH_JS = """
let sent = "";
export default function (component) {
  const { data, setTriggerValue } = component;
  const live = () => {
    const m = getComputedStyle(document.body).backgroundColor.match(/\\d+(\\.\\d+)?/g);
    if (!m) return null;
    const [r, g, b] = m.map(Number);
    return (0.299 * r + 0.587 * g + 0.114 * b) > 128 ? "light" : "dark";
  };
  const check = () => {
    const now = live();
    if (!now || now === data.theme) return;
    const pair = data.theme + ">" + now;   // one rerun per mismatch, never a loop
    if (pair === sent) return;
    sent = pair;
    setTriggerValue("changed", { theme: now, at: Date.now() });
  };
  // The theme switch next to the menu: a moon in light mode, a sun in dark mode. It picks Light or Dark in
  // Streamlit's own menu (hidden while it does), so Streamlit keeps the choice as if the user had made it there.
  const mount = () => {
    const bar = document.querySelector('[data-testid="stToolbarActions"]');
    if (!bar) return;
    let b = document.getElementById("pm-theme");
    if (!b || b.parentNode !== bar) {
      b?.remove();
      b = document.createElement("button");
      b.id = "pm-theme"; b.type = "button";
      b.innerHTML = '<span aria-hidden="true" translate="no"></span>';
      b.addEventListener("click", flip);
      bar.appendChild(b);
    }
    const dark = live() === "dark", icon = dark ? "light_mode" : "dark_mode";
    const label = dark ? "Switch to light theme" : "Switch to dark theme";
    if (b.firstChild.textContent !== icon) b.firstChild.textContent = icon;
    if (b.title !== label) { b.title = label; b.setAttribute("aria-label", label); }
  };
  const wait = ms => new Promise(r => setTimeout(r, ms));
  async function flip() {
    const want = live() === "dark" ? "Light" : "Dark", sel = `[data-testid="stMainMenuItem-theme-${want}"]`;
    document.body.classList.add("pm-theming");
    try {
      let item = document.querySelector(sel);
      if (!item) {
        document.querySelector('[data-testid="stMainMenuButton"]')?.click();
        for (let i = 0; i < 40 && !(item = document.querySelector(sel)); i++) await wait(25);
      }
      if (!item) return;
      item.click();
      item.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", code: "Escape", keyCode: 27, bubbles: true }));
      // Streamlit keeps the theme per page path: keep every page on the same one
      try {
        for (const k of Object.keys(localStorage)) if (k.startsWith("stActiveTheme-")) localStorage.setItem(k, JSON.stringify(want));
      } catch (e) {}
    } finally {
      await wait(150);
      document.body.classList.remove("pm-theming");
      mount();
    }
  }
  // Streamlit's toolbar (the theme switch and the menu; on Streamlit Cloud also Share and two icons): its width is
  // reserved at the right end of the top bar (--pm-tb, where the app's own top tools end), and the header is moved so
  // the toolbar sits on the top bar's centre line. Measured, not guessed: the toolbar is wider on Cloud.
  const fitHeader = () => {
    const head = document.querySelector('[data-testid="stHeader"]');
    if (!head) return;
    const parts = [...head.querySelectorAll('[data-testid="stToolbarActions"], [data-testid="stMainMenu"]')]
      .map(e => e.getBoundingClientRect()).filter(r => r.width);
    if (!parts.length) return;
    const root = document.documentElement;
    const w = Math.ceil(innerWidth - Math.min(...parts.map(r => r.left)));
    if (root.style.getPropertyValue("--pm-tb") !== w + "px") root.style.setProperty("--pm-tb", w + "px");
    const row = document.getElementById("pm-topbar");  // fixed: its centre does not move when the page scrolls
    if (!row) return;
    const r = row.getBoundingClientRect();
    const rowMid = r.top + r.height / 2;
    const now = parseFloat(head.style.top) || 0;
    const barMid = Math.max(...parts.map(p => p.top + p.height / 2)) - now;  // where the toolbar is unmoved
    const top = Math.round(rowMid - barMid);
    if (Math.abs(top - now) >= 1) head.style.top = top + "px";
  };
  clearInterval(globalThis.__pmThemeWatch);
  globalThis.__pmThemeWatch = setInterval(() => { check(); mount(); fitHeader(); }, 300);
  check();
  mount();
  fitHeader();
}
"""
_theme_watch = st.components.v2.component("projectmodel.theme_watch", js=THEME_WATCH_JS)


APP_NAME = "Graph Builder"  # the app's name, the same in React (docs/design-language.md)
# The menu button is a <details>: it opens and closes with no rerun, and the rail widens to show the areas' names
# while it is open (CSS :has). The mark is the app's icon, as in the browser tab: the letter G as one path that ends on
# a node (web/src/auth/Login.tsx Mark).
TOP_BAR = f"""<div id="pm-topbar"><details id="pm-nav"><summary title="Show the names of the areas"
aria-label="Menu"></summary></details><div class="pm-brand"><span class="pm-mark" aria-hidden="true"><svg
width="24" height="24" viewBox="0 0 32 32"><path d="M26.5 9.5 21 4H10.5L4 10.5v11L10.5 28H21l6-6v-6H17" fill="none"
stroke="currentColor" stroke-width="3" stroke-miterlimit="6"/><rect x="13" y="12.5" width="7" height="7"
fill="currentColor"/></svg></span><span class="pm-name" aria-label="{APP_NAME}">{" <i>".join(APP_NAME.split(" ", 1))}</i></span></div></div>"""
RAIL_SLUG = {"Overview": "overview", "Projects": "projects", "Shared knowledge": "shared"}


def rail(areas: list[tuple[str, str, list]], current) -> None:
    """The top bar, and the fixed icon rail under it on the left: one thin outline icon per area (ICONS, by the
    area's slug), linking to the area's first page. The menu button in the top bar shows their names."""
    st.html(chrome_css())
    with st.container(key="rail"):
        st.html(TOP_BAR)
        _fit(key="fit")
        _theme_watch(data={"theme": theme()}, key="theme_watch", on_changed_change=lambda: None)
        for name, _icon, pages in areas:
            on = any(p.url_path == current.url_path for p in pages)
            slug = RAIL_SLUG.get(name, name.lower())
            with st.container(key=f"rail_on_{slug}" if on else f"rail_{slug}", width="stretch"):
                st.page_link(pages[0], label=name, help=name)


def chips(pages: list, current, labels: dict[str, str] | None = None) -> None:
    """The pages of one area as folder tabs; the open one merges into the band below."""
    with st.container(horizontal=True, gap=None, width="content", key="tabs"):
        for i, p in enumerate(pages):
            with st.container(key="chip_on" if p.url_path == current.url_path else f"chip_{i}", width="content"):
                st.page_link(p, label=(labels or {}).get(p.title, p.title), icon=p.icon)


AREA_SUBTITLES = {
    "Overview": "Why a knowledge graph of the building matters, how it is built, and what a complete one looks like.",
    "Projects": "Every building mapped into the knowledge graph, and a guided setup to add one.",
    "Shared knowledge": "What every project reuses: the knowledge model and the team's tribal knowledge.",
}


def page_title(title: str) -> None:
    """A page header's title: 28px, regular weight."""
    st.html(f'<p class="page-title">{html.escape(title)}</p>', width="content")


def _tabs_row(pages: list, current) -> None:
    """The second header row, the same on every page: the area's pages as tabs, the page's own tools at the right
    end (page_tools)."""
    with st.container(horizontal=True, vertical_alignment="bottom", gap="small", key="tabsrow"):
        chips(pages, current)
        # Pushed right by an auto margin, not a stretch spacer: the spacer's own width made the tools wrap onto a
        # line of their own (at the left) whenever the tabs left less than ~500px.
        st.session_state["_page_tools"] = st.container(horizontal=True, width="content", gap="small",
                                                       vertical_alignment="center", key="pagetools")


def area_header(title: str, pages: list, current, agent: bool = True) -> None:
    """Areas without a project (Overview, Projects, Shared knowledge). Same rows as a project page's header, so the
    title and tabs sit at the same place on every page: the title with a one-line description, then the tabs."""
    with st.container(key="areabar", gap="small"):
        with st.container(key="titlebar", horizontal=True, vertical_alignment="center", gap="small"):
            page_title(title)
            if sub := AREA_SUBTITLES.get(title, ""):
                st.caption(sub, width="content")
            st.space("stretch")
            every = list_projects(get_store())
            projects = main_projects(every)
            if projects:
                # Show the active building (its main project) without changing which project is active.
                cur = active_project(every)
                st.session_state["_project_go"] = cur if cur in projects else next(
                    (p for p in projects if p.split("/")[0] == cur.split("/")[0]), projects[0])
                with st.container(key="projpick", width="content"):
                    st.selectbox("Project", projects, key="_project_go", format_func=lambda p: site_of(p).name,
                                 label_visibility="collapsed", on_change=_go_project,
                                 help="Open a building: its digital twin, then every project page")
            top_tools(agent)
        _tabs_row(pages, current)
    if st.session_state.pop("_project_open", False):
        st.switch_page("views/digital_twin.py")  # a project opens on its twin


def _go_project() -> None:
    set_project(st.session_state["_project_go"])
    st.session_state["_project_open"] = True


def _initials(name: str) -> str:
    parts = [w for w in name.replace(".", " ").split() if w[:1].isalnum()]
    return ("".join(w[0] for w in parts[:2]) or "?").upper()


def _set_author() -> None:
    st.session_state["author"] = st.session_state["_author_input"].strip()


MEMORY_WHY = ("Memory learns from your work so the same fix is never made twice, and each building costs less "
              "than the last. It asks before saving a rule, and you can see and change everything it knows.")


def _recording_toggle(author: str) -> None:
    """Recording on or off for this person (journal.py): their answers, reviews and questions to the agent."""
    from projectmodel import journal
    on = journal.recording(get_store(), author)
    st.session_state["_recording"] = on
    st.toggle("Record my work for memory", key="_recording",
              on_change=lambda: journal.set_consent(get_store(), author, st.session_state["_recording"]),
              help=MEMORY_WHY + " Your journal is yours: see it, delete entries, or switch this off at any time.")


@st.dialog("May we record your work?")
def _consent_dialog(author: str) -> None:
    """Asked once per person (journal.ask_consent): yes records every action and decision in their journal."""
    from projectmodel import journal
    st.markdown(f"{MEMORY_WHY}\n\nWith your yes, {author}, each review decision, setup answer and question to "
                "the agent goes into your own journal. Only you see it in full; you can delete entries or switch "
                "recording off from your name at the top right.")
    with st.container(horizontal=True):
        if st.button("Yes, record my work", type="primary"):
            journal.set_consent(get_store(), author, True)
            st.rerun()
        if st.button("No"):
            journal.set_consent(get_store(), author, False)
            st.rerun()


def _ai_today() -> tuple[int, float]:
    row = get_store().conn.execute("SELECT count(*), coalesce(sum(cost_usd), 0) FROM llm_calls "
                                   "WHERE created_at >= date('now')").fetchone()
    return row[0], row[1]


def top_tools(agent: bool = True) -> None:
    """The right end of every page's title row: the agent panel (not on Overview, which has no agent), settings, and
    who you are."""
    open_ = st.session_state.get("dock_open", False)
    with st.container(key="toptools", horizontal=True, vertical_alignment="center", gap="small", width="content"):
        if agent:
            st.button("", icon=":material/right_panel_close:" if open_ else ":material/right_panel_open:",
                      key="top_agent", on_click=lambda: st.session_state.update(dock_open=not open_),
                      help="Hide the agent" if open_ else "Show the agent")
        with st.container(key="top_settings", width="content"), st.popover("", icon=":material/settings:",
                                                                            help="Settings"):
            from projectmodel.ai.calls import default_router
            if agent:
                st.markdown("**Agent**")
                # The toggles mirror the panel's own buttons, so they are set from its state on every run.
                st.session_state.update(_top_open=open_, _top_wide=bool(st.session_state.get("dock_wide")))
                st.toggle("Show the agent panel", key="_top_open",
                          on_change=lambda: st.session_state.update(dock_open=st.session_state["_top_open"]))
                st.toggle("Wide panel", key="_top_wide",
                          on_change=lambda: st.session_state.update(dock_wide=st.session_state["_top_wide"]))
                st.divider()
            st.markdown("**Model calls**")
            r = default_router()
            if r.ready:
                n, usd = _ai_today()
                st.caption(f"Vertex AI · project {r.config.project} · region {r.config.region}  \n"
                           f"Today: {n} calls · ${usd:.2f}. Every call is logged with its input, output and cost.")
            else:
                st.caption(f"Off: {r.why_not_ready()}")
        author = st.session_state.get("author", "")
        if st.session_state.get("_author_input") != author:
            st.session_state["_author_input"] = author
        with st.container(key="top_me", width="content"), st.popover(_initials(author), help=author or "Who are you?"):
            st.text_input("Your name", key="_author_input", on_change=_set_author, placeholder="First and last name",
                          help="Recorded with your notes, answers and confirmations, and used by the agent to "
                               "remember what you told it.")
            st.caption("There are no accounts yet: the name stays with this browser tab.")
            if author:
                _recording_toggle(author)
    if author and not st.session_state.get("_consent_shown"):
        from projectmodel import journal
        if journal.ask_consent(get_store(), author):
            st.session_state["_consent_shown"] = True
            _consent_dialog(author)


def _pick_project() -> None:
    """The project picker changed: open that building (its richest input) on every project page."""
    set_project(st.session_state["_project_pick"])


def project_header(store: Store, sections: list, current, all_projects) -> None:
    """The top of every project page, in the same rows as every other page: the building's name, role and size,
    with a link back to all projects and the project picker at the right; then the project's pages as tabs. The picker is re-derived from the active project on every
    run, so deep links, the Projects page and this control always agree. Each building shows its richest input
    (names + folders): the names-only input is kept for scoring, not for browsing."""
    projects = list_projects(store)
    if not projects:
        st.warning("No mapped projects yet. Run: .venv/bin/python scripts/run_mapper.py alpha names_paths")
        return
    shown = main_projects(projects)
    project = active_project(projects)
    if project not in shown:  # an old link to the names-only input: show the building's main project
        project = next(p for p in shown if p.split("/")[0] == project.split("/")[0])
        set_project(project)
    st.session_state["_project_pick"] = project
    site = site_of(project)
    from projectmodel.app import screen
    screen.project(project, site.name)
    with st.container(key="projbar", gap="small"):
        with st.container(key="titlebar", horizontal=True, vertical_alignment="center", gap="small"):
            with st.container(key="backlink", width="content"):
                st.page_link(all_projects, label="All projects", help="Back to all projects")
            page_title(site.name)
            if site.role == "test":
                st.badge("Test set · measure only, never tune", color="orange", icon=":material/science:")
            elif site.source.startswith("Guided setup"):
                st.badge("Added from its documents", color="violet", icon=":material/add_business:")
            else:
                st.badge("Dev set", color="blue")
            n = summaries(store).get(project, {}).get("nodes", {})
            st.caption(f"{site.kind} · {n.get('point', 0):,} points · {n.get('equipment', 0)} equipment",
                       width="content")
            from projectmodel.app.costs_ui import header_cost
            header_cost(store, project)
            st.space("stretch")
            with st.container(key="projpick", width="content"):
                st.selectbox("Project", shown, key="_project_pick", format_func=lambda p: site_of(p).name,
                             label_visibility="collapsed", on_change=_pick_project,
                             help="Every project page shows this building. Switch it here at any time.")
            top_tools()
        _tabs_row(sections, current)


def page_tools():
    """The page's own tools, at the right end of the header row; in place when the page runs on its own (tests)."""
    return st.session_state.pop("_page_tools", None) or st.container(horizontal=True, horizontal_alignment="right")


def table(data, *, column_config: dict | None = None, row_height: int = 34, **kw):
    """st.dataframe in the app's table style: column headers in upper case (as labels, so the data keeps its column
    names) and 34px rows. Takes everything st.dataframe takes and returns what it returns (selections)."""
    if isinstance(data, list) and data and isinstance(data[0], dict):
        import pandas as pd
        data = pd.DataFrame(data)
    cfg = dict(column_config or {})
    frame = getattr(data, "data", data)  # a pandas Styler holds its frame in .data
    for col in getattr(frame, "columns", []):
        name = str(col)
        v = cfg.get(name, ...)
        if v is ...:
            cfg[name] = st.column_config.Column(name.upper())
        elif isinstance(v, str):
            cfg[name] = v.upper()
        elif isinstance(v, dict):
            cfg[name] = {**v, "label": (v.get("label") or name).upper()}
    return st.dataframe(data, column_config=cfg, row_height=row_height, **kw)


def count(label: str, n: int) -> str:
    """A sub-tab label with its count in a pill."""
    return f"{label} :blue-badge[{n:,}]"
