"""A scroll-synced story: the layout of the Overview pages, in the Streamlit app.

The builders (Go, Section, Page, pills, tiles, steps...) and the CSS are in projectmodel/story_html.py, with no
Streamlit in them, so the React app draws the same pages (api/overview.py serves them as standalone documents). The
pages themselves are built in projectmodel/overview/. This module adds the Streamlit component that draws a story,
and `show`, which draws a whole Page.
"""

from __future__ import annotations

import streamlit as st

from projectmodel.story_html import (CSS, Go, Page, Section, _html, bars, chips, features, glossary, icon,  # noqa: F401
                                     p, pills, record, stats, steps, tiles)


JS = """
export default function (component) {
  const { data, parentElement, setTriggerValue } = component;
  let root = parentElement.querySelector(".story");
  if (!root) {
    root = document.createElement("div");
    root.className = "story";
    parentElement.appendChild(root);
  }
  if (root._html !== data.html) {   // a rerun with the same content keeps the DOM, and the reader's place
    root.innerHTML = data.html;
    root._html = data.html;
  }
  if (root._off) root._off();

  const cards = [...root.querySelectorAll(".card")];
  const tabs = [...root.querySelectorAll(".side button")];
  const glider = root.querySelector(".glider");
  const meter = root.querySelector(".meter i");
  const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
  let active = -1, held = -1, release = 0, frame = 0;

  const show = (i) => {
    if (i === active || i < 0) return;
    active = i;
    cards.forEach((c, k) => c.classList.toggle("on", k === i));
    cards[i].classList.add("seen");
    tabs.forEach((t, k) => {
      if (k === i) t.setAttribute("aria-current", "true"); else t.removeAttribute("aria-current");
    });
    if (tabs[i]) glider.style.transform = `translateY(${tabs[i].parentElement.offsetTop}px)`;
  };

  // The active section is the one whose middle is nearest the middle of the screen.
  const measure = () => {
    frame = 0;
    const mid = innerHeight / 2;
    let best = 0, gap = Infinity;
    cards.forEach((c, k) => {
      const r = c.getBoundingClientRect();
      if (r.top < innerHeight * 0.92 && r.bottom > 0) c.classList.add("seen");
      const d = Math.abs(r.top + r.height / 2 - mid);
      if (d < gap) { gap = d; best = k; }
    });
    if (held < 0) show(best); else if (best === held) held = -1;
    const first = cards[0].getBoundingClientRect(), last = cards[cards.length - 1].getBoundingClientRect();
    const span = (last.top + last.height / 2) - (first.top + first.height / 2);
    const done = span > 0 ? (mid - (first.top + first.height / 2)) / span : 1;
    if (meter) meter.style.transform = `scaleX(${Math.min(1, Math.max(0, done))})`;
  };
  const onScroll = () => { if (!frame) frame = requestAnimationFrame(measure); };

  // Clicking a name selects it at once and scrolls its section to the middle; the sections passed on the way
  // don't steal the highlight.
  const go = (i) => {
    held = i;
    clearTimeout(release);
    release = setTimeout(() => { held = -1; onScroll(); }, 1400);
    show(i);
    cards[i].scrollIntoView({ behavior: calm ? "auto" : "smooth", block: "center" });
  };

  const onClick = (e) => {
    const link = e.target.closest("[data-go]");
    if (link && root.contains(link)) {
      setTriggerValue("go", { page: link.dataset.go, query: JSON.parse(link.dataset.q || "{}"), at: Date.now() });
      return;
    }
    const tab = e.target.closest(".side button");
    if (tab) go(+tab.dataset.i);
  };
  const onKey = (e) => {
    const tab = e.target.closest && e.target.closest(".side button");
    if (!tab) return;
    const step = { ArrowDown: 1, ArrowUp: -1 }[e.key];
    const to = e.key === "Home" ? 0 : e.key === "End" ? tabs.length - 1 : step ? +tab.dataset.i + step : -1;
    if (to < 0 || to >= tabs.length) return;
    e.preventDefault();
    tabs[to].focus();
    go(to);
  };

  root.addEventListener("click", onClick);
  root.addEventListener("keydown", onKey);
  document.addEventListener("scroll", onScroll, true);   // capture: Streamlit scrolls an inner element
  addEventListener("resize", onScroll);
  measure();

  root._off = () => {
    root.removeEventListener("click", onClick);
    root.removeEventListener("keydown", onKey);
    document.removeEventListener("scroll", onScroll, true);
    removeEventListener("resize", onScroll);
    clearTimeout(release);
    cancelAnimationFrame(frame);
  };
  return root._off;
}
"""

_component = st.components.v2.component("projectmodel.story", css=CSS, js=JS)


def story(sections: list[Section], key: str) -> None:
    """Draw the sections with their navigation. A click on a link inside opens that page of the app."""
    result = _component(data={"html": _html(sections)}, key=key, on_go_change=lambda: None)
    if go := result.go:
        st.switch_page(go["page"], query_params=go.get("query") or None)


def hero(title: str, lead_html: str) -> None:
    """The top of an Overview page: its claim, and one paragraph."""
    st.html("<style>.lead{font-size:1.3rem;line-height:1.5;opacity:.85;max-width:52rem;margin:0}</style>")
    st.title(title)
    st.html(f'<p class="lead">{lead_html}</p>')


def show(page: Page, key: str) -> None:
    """Draw a whole Overview page (projectmodel/overview/): its hero, then its story or its block of HTML."""
    hero(page.title, page.lead_html)
    if page.sections:
        story(page.sections, key=key)
    else:
        st.html(page.body_html)
