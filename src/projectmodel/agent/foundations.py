"""What the agent knows about the app itself and about every project, so it can coach a person and answer "how does
this work", "where do I find…", "which of my projects…" on any page, the Overview included.

    foundations_text()     the app: idea, vocabulary, architecture, pages, guided setup, AI, roadmap status
    projects_text(store)   every project in the store and every building in the guided setup, with its counts

The Overview's Architecture and Roadmap pages were removed (2 Dec 2026); the agent still explains both. The roadmap status is read from roadmap.py, the project counts from the store: nothing here goes stale by hand.
"""
from __future__ import annotations

import time

# The architecture, left to right: what comes in, how it is read, mapped, stored, reviewed and used.
# (icon, name, what it does, where it lives in the code)
ARCHITECTURE = [
    ("input", "Inputs", "Exports and documents: Project Haystack exports now; plans, schedules, sequences, the "
                        "controls submittal and the BMS export of a building; any other file on the Documentation "
                        "tab. Niagara and CPO Studio later. Read only; a write-back only when you ask.",
     "data/raw · data/intake"),
    ("description", "Readers", "Thin adapters turn each source into one record shape (one per point); the guided "
                               "setup's readers turn each document into rooms, units, points and control logic; the "
                               "file reader opens PDF, Office, images, email and text.",
     "adapters/ · intake/ · fileread.py"),
    ("psychology", "Mapper", "Cheapest method first: structure, naming rules, equipment templates, then a model with "
                             "a short list of candidate classes. Every fact gets a confidence; calibrated thresholds "
                             "decide what goes to review.", "mapper/ · intake/point_ai.py"),
    ("hub", "Knowledge graph", "One graph per project: nodes and edges in SQLite, each with its source, method, "
                               "confidence, status and revision.", "db/store.py · data/kg.sqlite"),
    ("fact_check", "Review", "People accept, fix or reject proposals and answer the readers' questions. A correction "
                             "is saved with method human and becomes a rule for the next building.",
     "review.py · Add a building › Review"),
    ("dashboard", "Views and agent", "Every page reads the same graph: digital twin, tree, 3D graph, equipments, "
                                     "graphics, sequences, tables, documentation. The agent answers from it with "
                                     "read-only tools and cites every fact. Brick export with SHACL checks.",
     "app/ · agent/ · export/"),
]
# What runs beside the flow and feeds several steps.
SUPPORT = [
    ("account_tree", "Knowledge model", "Shared by every project: the Brick subset and our extension (classes, "
                                        "relations), equipment templates, name rules, units, validation shapes. "
                                        "Improves with every building.", "knowledge_model/"),
    ("groups", "Tribal knowledge", "Conventions, notes and the team's memory, shared or per site, proposed by a "
                                   "curator model and approved by a person.", "conventions.py · notes.py · memory.py"),
    ("smart_toy", "AI layer", "One router to Vertex AI (Claude and Gemini). Each job has a default model, a contender "
                              "and an escalation; prompts live in files; every call is logged with its input, output, "
                              "cost and time. PM_AI=off runs on rules only.", "ai/ · ai/prompts/"),
]
PRINCIPLES = [
    ("east", "One way by default", "Data flows from the sources into the app. The app writes back to a source tool "
                                   "only when you ask: it shows what will change, you confirm, and every write is "
                                   "logged. Files it makes for a tool to import are outputs, not write-back."),
    ("fingerprint", "Traceable", "Every node and link stores its source, method, confidence and status."),
    ("rule", "Rules first", "Rules and templates before a model; a model only gets a short list of candidates."),
    ("person_check", "People decide", "Low-confidence facts go to review; nothing a model says is final until a "
                                       "person or a rule confirms it."),
]
STACK = ["Python 3.11", "SQLite", "rdflib + brickschema (Brick, SHACL)", "Streamlit", "three.js (3D views)",
         "Vertex AI: Claude and Gemini", "pytest"]

# (area, page, what it is for)
PAGES = [
    ("Overview", "The workflow", "Documents, ontology, knowledge graph, agentic use cases as four boxes played in "
                                 "turn: why the graph comes first, and an agent running a functional test from it."),
    ("Overview", "The idea", "The pitch: exports in, a knowledge graph of the building out."),
    ("Overview", "Why it matters", "The problem it solves for controls contractors and owners."),
    ("Overview", "How it works", "The pipeline step by step, the two layers, what every fact carries, the words used."),
    ("Overview", "Ontology", "The Brick classes and relations used, and our extension."),
    ("Overview", "Accuracy", "Per AI job: what the machine gets right on its own, the auto-accept band, model and cost."),
    ("Overview", "Agent tour", "What voice commands can do, with worked examples; recorded agent walks on Alpha: root "
                               "cause, functional test, impact, tribal knowledge."),
    ("Projects", "All projects", "Every building with its counts; open one."),
    ("Projects", "Add a building", "The guided setup: start from your own documents or one of three example "
                                   "projects, then read plans, schedules, sequences, submittal, BMS export, review."),
    ("Project", "Digital twin", "The building floor by floor, units in their rooms, simulated values."),
    ("Project", "Location", "Where the building is, on a map."),
    ("Project", "Tree", "Equipment, parts and points, with the provenance of every node."),
    ("Project", "Graph 3D", "The whole graph in space."),
    ("Project", "Equipment", "One unit at a time as its 3D model, points pinned on it, simulated values."),
    ("Project", "Point schedule", "Every point each unit needs, the controllers and modules to order, edits and outputs."),
    ("Project", "Plant view", "The water plant built from the graph's feeds edges and the air side it serves, every "
                              "point pinned; system tests play on it."),
    ("Project", "Graphics", "Coverage per equipment type (3D model, points on anchors), floor graphics and system "
                            "graphics (water and air side)."),
    ("Project", "Sequences", "Sequences of operation linked to the graph: Read, or Simulate a step-by-step walk."),
    ("Project", "Data tables", "Points, equipment and links as tables."),
    ("Project", "Documents", "Every document of the project by category: preview, download, replace, delete, add "
                                 "more; a model can say what a document is."),
    ("Project", "Changes", "A revised document re-read: the diff of the graph side by side, what it touches (point "
                           "schedule rows, controllers, tests, graphics, outputs), accept or reject, the change list."),
    ("Project", "Deliverables", "Also called outputs. Every file a contractor ships or a tool imports, rebuilt from the graph in the "
                           "contractor's own format: readiness (what is still proposed), last build, stale after a "
                           "change, download."),
    ("Project", "Niagara", "A new station skeleton (.bog) and its tag file from the I/O plan, checked without "
                           "Workbench; tags written into a copy of an existing station only after you see the diff "
                           "and confirm, every write logged and undoable."),
    ("Project", "Notes", "Notes on the building and its equipment."),
    ("Project", "Tribal knowledge", "This site's conventions and habits."),
    ("Project", "Memory", "What applies to this project, from global down to its site, and what this project taught "
                          "(React app)."),
    ("Shared knowledge", "Knowledge model", "The classes, templates and rules shared by every project."),
    ("Shared knowledge", "Tribal knowledge", "Conventions shared across projects, and the curator's proposals."),
    ("Shared knowledge", "Equipment library", "Each make and model's documents, protocols and point list with pages, "
                                              "the representative models, and the controller profiles. A person "
                                              "approves an entry once."),
    ("Shared knowledge", "Memory", "What the app learned from people's work and tribal knowledge, for every project "
                                   "(React app): Rules, Remembered, Skills, Pending (\"save as a rule?\"), Activity, and "
                                   "your own journal. Each entry can be edited, paused or forgotten."),
    ("Project", "Review", "What waits for a person, in a table: conflicts between sources first, then the least sure. "
                          "Select rows, then Accept, Reject or Fix the class; every decision is saved as a human one."),
    ("Project", "Cost", "What the models cost for this building: per step, job and model, per 1,000 points, every "
                        "call with what it was asked and answered, and against the other buildings."),
    ("App", "Documentation", "How to use Graph Builder, as text: setup, review, the project views, deliverables, the "
                             "agent, slash commands, shortcuts, glossary. Each section has its own address."),
    ("App", "Come build with us", "For testers who already have access (top bar › Build with us): the product is "
                                  "still early, and this page asks how they would like to help: test it on a real "
                                  "job, share naming rules or templates, give an interview, help build it. A couple "
                                  "of lines go to the product team with their name; no email is sent, and the team's "
                                  "answer shows on this page. The admin also sees Who offered. The graph turning on "
                                  "the left is a decoration: the Alpha example, not the open project."),
    ("App", "Feedback", "Feedback to the product team: Give feedback (written, or by talking to the feedback "
                        "interviewer), My feedback (what you sent and where each point stands) and, for the admin, "
                        "the Inbox. Feedback mode in the top bar lets you point at anything on screen and say what is "
                        "wrong; the note lands here."),
    ("App", "Settings", "Your own settings: theme, whether your work is recorded in your journal, and the agent's "
                        "model picker. A building's contractor format is set on that building, not here."),
    ("App", "Admin", "The admin only: who can sign in, people asking for access, who offered to help, and the access "
                     "log."),
    ("App", "Not found", "The address leads nowhere: the page says so and offers the way back."),
]

# The `page` id each React page publishes for the agent (web/src: usePublishScreen) -> its (area, page) in PAGES.
# tests/test_foundations.py fails when a page publishes an id that is not here, so a new page is never undescribed.
SCREENS = {
    "idea": ("Overview", "The idea"), "why": ("Overview", "Why it matters"), "how": ("Overview", "How it works"),
    "ontology": ("Overview", "Ontology"), "accuracy": ("Overview", "Accuracy"), "tour": ("Overview", "Agent tour"),
    "projects": ("Projects", "All projects"), "Add_building": ("Projects", "Add a building"),
    "digital-twin": ("Project", "Digital twin"), "location": ("Project", "Location"), "tree": ("Project", "Tree"),
    "Graph_3D": ("Project", "Graph 3D"), "Equipment_3D": ("Project", "Equipment"),
    "points": ("Project", "Point schedule"), "Plant_view": ("Project", "Plant view"),
    "graphics": ("Project", "Graphics"), "sequences": ("Project", "Sequences"), "data": ("Project", "Data tables"),
    "documents": ("Project", "Documents"), "changes": ("Project", "Changes"), "outputs": ("Project", "Deliverables"),
    "niagara": ("Project", "Niagara"), "notes": ("Project", "Notes"), "project-tribal": ("Project", "Tribal knowledge"),
    "project-memory": ("Project", "Memory"), "review": ("Project", "Review"), "cost": ("Project", "Cost"),
    "km": ("Shared knowledge", "Knowledge model"), "tribal": ("Shared knowledge", "Tribal knowledge"),
    "equipment-library": ("Shared knowledge", "Equipment library"), "memory": ("Shared knowledge", "Memory"),
    "docs": ("App", "Documentation"), "join": ("App", "Come build with us"), "feedback": ("App", "Feedback"),
    "settings": ("App", "Settings"), "admin": ("App", "Admin"), "not-found": ("App", "Not found"),
}
_ABOUT = {(a, p): t for a, p, t in PAGES}


def page_about(page: str) -> str | None:
    """What the page on screen is for, by the id it publishes ("join" -> "App › Come build with us: …"); None for an
    id nobody described (the packet then carries only the page's own text)."""
    key = SCREENS.get(page or "")
    return f"{key[0]} › {key[1]}: {_ABOUT[key]}" if key else None

VOCABULARY = [
    ("Graph", "Nodes and edges. No meaning on its own."),
    ("Knowledge model", "The definitions: kinds of things, how they relate, rules to recognise them. Same for every "
                        "project."),
    ("Ontology", "The classes-and-relations part of the knowledge model (Brick subset + our extension)."),
    ("Knowledge graph", "One building's graph, built with the knowledge model, every fact with its provenance."),
    ("Tribal knowledge", "What engineers know that isn't written down: conventions and notes, shared or per site."),
    ("Digital twin", "Knowledge graph + state + views."),
]


def _roadmap() -> str:
    from ..roadmap import PACKAGES, STAGES
    pk = "\n".join(f"- {p['id']} {p['name']}: {p['status']}. {p.get('plain', '')}" for p in PACKAGES)
    st = "\n".join(f"- {s['n']}. {s['name']}: rules {s['rules']}; model {s['model']}; people {s['people']}."
                   for s in STAGES)
    return f"Work packages:\n{pk}\n\nWorkflow stages (who does what):\n{st}"


def foundations_text() -> str:
    from ..intake.examples import EXAMPLES
    from ..intake.steps import STEPS
    arch = "\n".join(f"{i + 1}. {n}: {t} ({w})" for i, (_, n, t, w) in enumerate(ARCHITECTURE))
    sup = "\n".join(f"- {n}: {t} ({w})" for _, n, t, w in SUPPORT)
    pages = "\n".join(f"- {a} › {p}: {t}" for a, p, t in PAGES)
    steps = ", ".join(f"{s.n}. {s.title}" for s in STEPS)
    ex = "\n".join(f"- {e.name} ({e.place}): {e.kind}. Documents for: "
                   + ", ".join(sorted(e.docs)) for e in EXAMPLES.values())
    words = "\n".join(f"- {w}: {d}" for w, d in VOCABULARY)
    return f"""The app ("Graph Builder") turns a building's engineering exports and documents into a
reviewed knowledge graph, using a shared knowledge model, and measures how good it is. It is a prototype hosted on
Google Cloud behind a login. Write-back to a tool happens only when the user asks, with a preview, a confirm and a
log (today: Niagara tags into a copy of a station). Values are simulated (no live BMS connection yet).

Words:
{words}

Architecture, in the order data flows:
{arch}
Beside the flow:
{sup}
Principles: {"; ".join(f"{n}: {t}" for _, n, t in PRINCIPLES)}
Stack: {", ".join(STACK)}.

Pages (area › page):
{pages}

Guided setup (Projects › Add a building) steps: {steps}. A building can start from one of three open example
projects (only that project's documents are offered at each step):
{ex}

Status:
{_roadmap()}"""


def _day(at) -> str:
    return time.strftime("%Y-%m-%d", time.localtime(at)) if isinstance(at, (int, float)) else str(at)[:10]


def projects_text(store) -> str:
    """Every project in the store and every building in the guided setup, one line each."""
    from ..intake.state import Intake, list_intakes
    from ..projects import label, list_projects, main_projects, site_of, summaries
    sm = summaries(store)
    lines = []
    for p in main_projects(list_projects(store)):
        s, site = sm.get(p, {}), site_of(p)
        n, links = s.get("nodes", {}), s.get("links", {})
        lines.append(f"- {label(p)} (id {p}): {site.kind or 'building'}"
                     + (f", {site.location}" if site.location else "")
                     + f"; {n.get('equipment', 0):,} equipment, {n.get('point', 0):,} points, "
                       f"{sum(links.values()):,} links; {s.get('human', 0)} human decisions"
                     + (f"; last mapped {_day(s['mapped_at'])}" if s.get("mapped_at") else ""))
    setup = []
    for row in list_intakes():
        it = Intake(row["slug"])
        if not it.s:
            continue
        done = [k for k in ("plans", "schedules", "sequences", "submittal", "bms") if it.done(k)]
        setup.append(f"- {it.name}: steps done {', '.join(done) or 'none'}"
                     + (f"; started from the example {it.example}" if it.example else ""))
    out = "Projects in the app:\n" + ("\n".join(lines) or "- none mapped yet")
    if setup:
        out += "\n\nBuildings in the guided setup:\n" + "\n".join(setup)
    return out
