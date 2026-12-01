"""Roadmap, high level and in plain words (round 2, items 12 and 13): what the app does, what you can do with it
today, how it stays trustworthy, and what comes next. Features and capabilities only: the work packages, the stress
test and each project's completeness are no longer on this page (the detail stays in docs/plan-workflow-ai.md and
projectmodel/roadmap.py).

A scroll-synced story (app/story.py) like How it works and Ontology. Live data: how many of the work packages in
projectmodel/roadmap.py are done, and what is still next or later there.

Built here, with no Streamlit, so both apps show the same page: app/views/roadmap.py draws it in Streamlit,
api/overview.py serves it to the React app."""

from __future__ import annotations


from ..roadmap import PACKAGES
from ..story_html import Go, Page, Section, features, p, steps, tiles

SOURCES = ["projectmodel/roadmap.py (which capabilities are built, and what comes next)"]

# What a person can do with the app today, grouped as they meet it. Each names the work packages that built it, so
# a capability shows as ready only when they are done (projectmodel/roadmap.py).
CAPABILITIES = [
    ("add_business", "Add a building from its documents",
     "Floor plans, schedules, sequences, the controls submittal and the BMS export, read one step at a time.",
     ("W0", "W6", "W8"), Go("Add a building", "views/add_building.py", "add_business")),
    ("fact_check", "Review what the machine proposed",
     "Accept, fix or reject in bulk. Nothing unsure is accepted silently.", ("W3", "W5"), None),
    ("view_in_ar", "See the building in 3D",
     "A digital twin with real sun, season and weather, the plant room and each unit, every point pinned.",
     ("D7", "W9"), Go("Digital twin", "views/digital_twin.py", "domain")),
    ("insights", "Graphics and sequences from the graph",
     "Equipment, floor and system graphics, and sequences of operation you can read or simulate.", ("W8", "W9"),
     None),
    ("inventory_2", "Deliverables, in the contractor's format",
     "Point schedule, I/O plan, Brick export, a Niagara station, each marking what is still unconfirmed.",
     ("D3", "D12", "W2"), None),
    ("graphic_eq", "Talk to it",
     "Ask about the building, or say what to show: the screen changes, edits wait for your confirm.",
     ("W11", "D4"), Go("See the voice tour", "views/agent_tour.py", "play_circle")),
    ("psychology", "It learns from your work",
     "A fix made twice becomes a rule for the next building; what people know is kept as tribal knowledge.",
     ("W10", "D5"), None),
    ("price_check", "Cost and accuracy in the open",
     "What every building cost in model calls, and how often each AI job is right on its own.", ("D1", "Q1"), None),
]

NEXT_WORDS = {"doing": "In progress", "next": "Next", "later": "Later"}


def build(store, km) -> Page:
    """The page. `store` and `km` are not read any more: the page describes the product, not one project."""
    by_id = {pk["id"]: pk for pk in PACKAGES}
    done = sum(1 for pk in PACKAGES if pk["status"] == "done")

    def ready(ids) -> bool:
        return all(by_id.get(i, {}).get("status") == "done" for i in ids)

    can = [c for c in CAPABILITIES if ready(c[3])]
    soon = [c for c in CAPABILITIES if not ready(c[3])]
    pipeline = steps([
        ("upload_file", "Documents and BMS data", "What the building already has: drawings, schedules, the BMS export.",
         Go("Add a building", "views/add_building.py")),
        ("rule", "Read", "Rules read what they know; AI reads what rules can't; you answer what neither can.", None),
        ("hub", "Knowledge graph", "Every unit, point, room and link of the building, each with where it came from.",
         Go("See the ontology", "views/ontology.py", "category")),
        ("fact_check", "Review", "You confirm, fix or reject.", None),
        ("view_in_ar", "Use it", "3D twin, graphics, deliverables and an agent you can talk to, all from the graph.",
         Go("Digital twin", "views/digital_twin.py", "domain")),
    ])
    ahead = [pk for pk in PACKAGES if pk["status"] in NEXT_WORDS]
    next_rows = features([("schedule" if pk["status"] != "doing" else "progress_activity",
                           f'{NEXT_WORDS[pk["status"]]}: {pk["name"]}.', pk["plain"].split(". ")[0].rstrip(".") + ".")
                          for pk in ahead]
                         + [("arrow_forward", f"{c[1]}.", c[2]) for c in soon])
    meter = (f'<div class="rm-done"><b>{done} of {len(PACKAGES)}</b> planned pieces of work are done.'
             f'<div class="rm-bar"><i style="width:{100 * done / max(len(PACKAGES), 1):.0f}%"></i></div></div>')
    style = """<style>
    .rm-done { width: 100%; font-size: .9rem; color: var(--muted); }
    .rm-done b { color: var(--fg); font-weight: 500; }
    .rm-bar { height: 6px; border-radius: 3px; margin-top: 8px; background: color-mix(in srgb, var(--fg) 9%, transparent);
      overflow: hidden; }
    .rm-bar i { display: block; height: 100%; background: var(--acc); }
    </style>"""

    title, lead = ("Where we are, and where this goes.",
                   "The app turns a building's documents and BMS data into a knowledge graph you can trust, then "
                   "builds everything else from it. Rules do the exact work, AI reads what rules can't, and you "
                   "decide.")
    sections = [
        Section("What it does", "conversion_path", "From documents to a graph you can trust.",
                p("Upload what the building already has. The app reads it, asks you only what it can't tell, and "
                  "keeps where every fact came from."), pipeline),
        Section("Today", "check_circle", "What you can do with it now.",
                p(f"{len(can)} capabilities are ready to use. Each one opens from the menu, and the agent can open "
                  "it for you."),
                tiles([(c[0], c[1], c[2]) for c in can], [c[4] for c in can])),
        Section("Trust", "verified_user", "Why you can rely on what it shows.",
                p("A model proposes, rules check, and a person decides. Anything still unconfirmed is marked, on "
                  "screen and in every file you ship."),
                features([("rule", "Rules first.", "AI only where the rules run out, and only when it is measured "
                                                   "to do better."),
                          ("source", "Every fact has a source.", "The page, row or answer it came from, and how sure "
                                                                 "it is."),
                          ("person_check", "You decide.", "The app writes to another tool only when you ask, after "
                                                          "showing the change.")])),
        Section("Next", "route", "What comes next.",
                p("The next pieces connect the app to the tools buildings already run on, and to what the building "
                  "does live.") + style + meter,
                next_rows,
                [Go("Add a building", "views/add_building.py", "add_business")]),
    ]
    return Page("roadmap", title, lead, sections, sources=SOURCES)
