"""The agent's hands (plan-delivery D4, spec-agent §6): drive the screen, and propose edits a person confirms.

One registry, given to both brains: the text agent (Claude Opus 5.5, agent/chat.py) and the voice model (Gemini Live,
in the browser, `live_setup`). Three groups:

    SCREEN_TOOLS   navigate, show_floor, select, highlight, focus, set_view, simulate, open_document, open_source,
                   undo; the generic layer that reaches every other control: press, fill_form, grid, scroll,
                   read_screen, confirm_action; and domain actions built on it: review, set_class, export_output,
                   example_project, setup_step, use_document
                   Run in the browser (web/src/dock/actions.ts and screen.ts): React routing, the viewers'
                   postMessage command API (docs/viewer-commands.md) and the page's own controls. Each returns a
                   receipt; undo goes back. A control that writes waits for a spoken or clicked yes (the write gate),
                   so nothing changes without one.
    PROPOSE_TOOLS  propose_add, propose_remove, propose_swap_model, propose_move_point, propose_rename,
                   propose_add_point, and decide_proposal
                   Run on the server (proposals.py). A proposal waits in Review and as a Confirm card in the dock;
                   nothing changes until a person confirms with a click or a clear spoken or typed "yes".
    VOICE_TOOLS    ask_expert: the voice model hands anything that needs reasoning to Claude Opus 5.5

When the text agent calls a screen tool, `screen_action` checks the arguments, resolves names to ids where it can, and
returns the action the dock runs (sent to the browser as a `ui` event); the agent is told what was sent. When the
voice model calls one, the browser runs it directly (the fast path, no server hop) and only asks the server to
resolve a name it cannot find on the screen.

COVERAGE maps every control the React pages and the viewers show to the tool and arguments that drive it, so every
screen option has a voice command (tests/test_agent_actions.py checks the viewers' command lists against it).
"""
from __future__ import annotations

import json

from .. import proposals as pr

# The pages a person can open (web/src/nav.ts), by the key navigate takes.
PAGES = {
    # one project's pages
    "twin": "Digital twin: the building in 3D, floor by floor",
    "location": "Location: where the building is on a map, its address and who confirmed it",
    "tree": "Tree: equipment, points and provenance", "graph": "Graph 3D: the knowledge graph in space",
    "equipment": "Equipment: one unit at a time as a 3D model with its points pinned",
    "plant": "Plant view: the water plant and the air side it serves, in 3D, every point pinned",
    "review": "Review: accept, fix or reject proposals",
    "graphics": "Graphics: coverage per equipment type, floor plans, and the water and air side drawn from the graph",
    "sequences": "Sequences of operation linked to the graph, read or simulated, with what they found missing",
    "data": "Data tables: points, equipment and links, flat, with their provenance",
    "documents": "Documentation: every document of the project",
    "notes": "Notes: tribal knowledge on the building, its units and points",
    "project-tribal": "This site's tribal knowledge",
    "points": "Point schedule: points, controllers and what to order (I/O plan)",
    "outputs": "Deliverables (the outputs page): every file to ship, in the contractor's format, with what is still unconfirmed",
    "sketches": "Sketches: upload, photograph or draw a sketch, single line or riser; it becomes proposed units and "
                "links",
    "niagara": "Niagara: a new station built from the I/O plan with its wiresheet logic and graphics per unit, and "
               "tags written into a copy of an existing station",
    "cost": "Cost: what the models cost for this building, per step, job and model, per 1,000 points, every call "
            "with what it was asked and answered, and against the other buildings",
    "changes": "Changes: a revised document's diff of the graph and what it touches, to accept or reject",
    # the app
    "projects": "All projects", "setup": "Add a building (guided setup)", "idea": "The idea", "why": "Why it matters",
    "how": "How it works", "architecture": "Architecture", "ontology": "Ontology", "roadmap": "Roadmap",
    "tour": "Agent tour: worked examples of voice commands, and the agent answering real questions on Alpha", "km": "Knowledge model", "tribal": "Shared tribal knowledge",
    "equipment-library": "Equipment library: OEM equipment and their point lists; approve or reject a proposed entry",
    "accuracy": "Accuracy: per AI job, what the machine gets right against the 85% floor, the auto-accept band, the "
                "model and its cost",
    "memory": "Memory: what applies here and what this project taught (the app-wide page when no project is open)",
    "all-memory": "Memory for every project: what the app learned from your work",
    # the menu's three areas (web/src/nav.ts AREAS): each opens its first page, its other pages are tabs
    "overview": "Overview: the idea, why, how, architecture, ontology, roadmap, accuracy, agent tour",
    "shared": "Shared knowledge: knowledge model, tribal knowledge, equipment library, memory",
    "docs": "Documentation: how to use Graph Builder (setup, review, project views, deliverables, the agent, "
            "slash commands, shortcuts, glossary)",
}  # the menu's pages (web/src/nav.ts); the coverage test keeps the two in step
PRESETS = ["hero", "front", "top", "side", "back", "iso", "fit", "air", "water", "reset"]

_T = {"type": "string"}
_B = {"type": "boolean"}

SCREEN_TOOLS = [
    {"name": "navigate",
     "description": "Open a page of the app, without reloading. With `equipment`, open that unit (on Equipment, or "
                    "the page given). Pages: " + "; ".join(f"{k} = {v}" for k, v in PAGES.items()) + ". "
                    "Use `step` next/previous to move through the equipment list, `search` and `filter` to filter it, "
                    "`node` to open a node in the tree.",
     "input_schema": {"type": "object", "properties": {
         "page": {"type": "string", "enum": list(PAGES)},
         "equipment": {"type": "string", "description": "Name, tag or id of a unit, e.g. AHU-2"},
         "node": {"type": "string", "description": "A node to open in the tree"},
         "step": {"type": "string", "enum": ["next", "previous"]},
         "search": _T, "filter": {"type": "string", "description": "A filter chip or sub-tab on the page, by its label: an equipment type (vav, ahu, all), or e.g. systems, air side (graphics), simulate (sequences), links (data tables), history (notes), a unit's tag (Niagara logic and graphics)"},
         "project": {"type": "string", "description": "Another project's id, only when the person names one"}},
         "required": ["page"]}},
    {"name": "show_floor",
     "description": "Show one floor of the building in the digital twin (opens the twin if needed). `floor`: a number, "
                    "a level name (L2, Level 2, roof, basement, ground) or 'all' for the whole building.",
     "input_schema": {"type": "object", "properties": {"floor": _T}, "required": ["floor"]}},
    {"name": "select",
     "description": "Select one thing on screen and open its details: a unit, a point, a part or a room, by name. "
                    "On Equipment a point or part of the unit; on the plant a unit; on the twin a unit or room.",
     "input_schema": {"type": "object", "properties": {"target": _T}, "required": ["target"]}},
    {"name": "highlight",
     "description": "Make things glow on screen (points, parts or units by name), or clear the highlight.",
     "input_schema": {"type": "object", "properties": {
         "targets": {"type": "array", "items": _T}, "clear": _B}}},
    {"name": "focus",
     "description": "Fly the camera to a thing (point, part, unit) and frame it. `isolate` hides the rest (plant). "
                    "No target: clear the focus.",
     "input_schema": {"type": "object", "properties": {"target": _T, "isolate": _B}}},
    {"name": "set_view",
     "description": "Change how the current view looks or runs. Give only what changes. When the person names a unit "
                    "or a kind of unit (explode the AHU, X-ray chiller 2), always pass it as `target`: without one, "
                    "the change applies to the whole view on screen (on the digital twin, explode spreads the floors, "
                    "and X-ray, flow and playback exist only on a unit's view). mode: 3d or 2d (floor plan); "
                    "style: analysis or realistic (twin); preset: camera " + ", ".join(PRESETS) + "; explode: 0 to 1 "
                    "(true = 0.6, false = 0); xray, section, labels, flow, tags, systems, surroundings, rotate: on/off; "
                    "section_axis x|y|z and section_at 0-1; color_by: status|system|mapping (twin); quality: "
                    "ultra|high|medium|low|auto; play: true to run the simulation, false to pause; speed 0.1-64; "
                    "scenario: normal|hot|stuck|chw_warm; hour 0-24 (twin: the building's local time); date "
                    "YYYY-MM-DD, a month or a season, now: true to follow the building's clock, season and weather: "
                    "on/off (twin's realistic view: the season's trees and snow, the weather now); theme: light|dark|system; dock: open|closed; dock_width: the agent panel's width in px (or 0-1 of the window); cutaway: "
                    "covers off to see inside; test: play a system test on the unit or plant on screen, by its name "
                    "(\"stop\" to end one); seek_step / seek_t: move a playing test to a step or a time in seconds.",
     "input_schema": {"type": "object", "properties": {
         "target": {"type": "string", "description": "A unit to open first, when the person names one (explode the "
                                                     "AHU, X-ray chiller 2)"},
         "mode": {"type": "string", "enum": ["3d", "2d"]}, "style": {"type": "string", "enum": ["analysis", "realistic"]},
         "preset": {"type": "string", "enum": PRESETS}, "explode": {"type": "number"}, "xray": _B, "section": _B,
         "section_axis": {"type": "string", "enum": ["x", "y", "z"]}, "section_at": {"type": "number"},
         "labels": _B, "flow": _B, "tags": _B, "systems": _B, "surroundings": _B, "rotate": _B, "cutaway": _B,
         "test": {"type": "string", "description": "A system test's name in the person's words (e.g. chiller "
                                                   "staging), or stop"},
         "seek_step": {"type": "integer"}, "seek_t": {"type": "number"},
         "color_by": {"type": "string", "enum": ["status", "system", "mapping"]},
         "quality": {"type": "string", "enum": ["ultra", "high", "medium", "low", "auto"]},
         "play": _B, "speed": {"type": "number"}, "scenario": {"type": "string", "enum": ["normal", "hot", "stuck", "chw_warm"]},
         "hour": {"type": "number"}, "date": {"type": "string", "description": "YYYY-MM-DD, a month or a season"},
         "now": _B, "season": _B, "weather": _B, "theme": {"type": "string", "enum": ["light", "dark", "system"]},
         "dock": {"type": "string", "enum": ["open", "closed"]}, "dock_width": {"type": "number"}}}},
    {"name": "simulate",
     "description": "Run a sequence of operation as a simulation on the graph, step by step (the Sequences page in "
                    "Simulate). Use it for \"run a simulation\", \"simulate the sequence\", \"show me how it works\", "
                    "\"play the sequence for this VAV\". `of`: the unit or the sequence in the person's words (VAV "
                    "1-2-81, AHU-2, chilled water plant); empty for the unit or sequence on screen. `step`: go to that "
                    "step (from 1) and stay there. `stop`: pause it. The result lists what each step says: tell the "
                    "person in a sentence or two what they are watching. On a unit's 3D view (Equipment, plant), "
                    "set_view play runs that view's own simulated values instead.",
     "input_schema": {"type": "object", "properties": {
         "of": {"type": "string", "description": "A unit or a sequence, in the person's words"},
         "step": {"type": "integer"}, "stop": _B}}},
    {"name": "fill_form",
     "description": "Type what the person dictates into the fields of the page on screen, as they would: \"let's add "
                    "a new building, the name is Lakeside Clinic, the address is 12 Main Street\" -> navigate "
                    "page=setup, then fill_form with both fields. Each field is named by its label or the grey hint in "
                    "it (Building name, Address, Who said it, Phrase...); a choice list takes one of its options. "
                    "Several fields in one call; a checkbox takes yes/no. It only types: nothing is saved (the result "
                    "says saved: false and save_with: the button that would save). `press`: that button's words (Add "
                    "the note, Start, Save) when the person asked to add, create, save or send it, or asked for the "
                    "press; a press that writes waits for their yes (needs_confirm). When a field is not found, the "
                    "result lists the fields the page has.",
     "input_schema": {"type": "object", "properties": {
         "fields": {"type": "array", "items": {"type": "object", "properties": {
             "field": {"type": "string", "description": "The field's label or hint, in the person's words"},
             "value": {"type": "string"}}, "required": ["field", "value"]}},
         "press": {"type": "string", "description": "A button to press after, only when the person asked"}},
         "required": ["fields"]}},
    {"name": "press",
     "description": "Press any control on screen by the words on it, as a person would click it: a button, link, tab, "
                    "chip, toggle, menu item, a row, a step, a choice in an open popover (Accept, Fix class, Tiles, "
                    "Points, Start with this one, Rebuild, Next, Preview, Close). The [screen] notes and read_screen "
                    "list what is on screen. `near`: words of the card or row it is in, when the same words appear "
                    "several times (Download near Point schedule; Start with this one near Troop D). `on`: for a "
                    "toggle, the state wanted. `nth`: the 1st, 2nd… of equal ones. `key`: a keyboard key instead "
                    "(Escape, Enter, a shortcut like A or j). When the result has `ask`, read the question and the "
                    "choices to the person and press again with their answer; never pick for them. When it has "
                    "`needs_confirm`, nothing was changed yet: say in one sentence what it would do and ask \"Shall "
                    "I?\"; after a clear yes call confirm_action.",
     "input_schema": {"type": "object", "properties": {
         "control": {"type": "string", "description": "The words on the control, in the person's words"},
         "near": {"type": "string", "description": "Words of the card, row or section it sits in"},
         "role": {"type": "string", "enum": ["button", "link", "tab", "toggle", "option", "row", "step", "field",
                                             "choice"]},
         "where": {"type": "string", "enum": ["page", "dialog", "steps", "tabs", "menu", "top", "dock", "source",
                                              "viewer"]},
         "nth": {"type": "integer"}, "on": _B, "key": _T, "ref": _T}}},
    {"name": "grid",
     "description": "Work a data grid (Review, Point schedule, Data tables): `filter` the rows by words, `sort` by a "
                    "column (`order` asc|desc|none), `select` rows (words of their names, all, none, first 10) and/or "
                    "`where` conditions on columns (confidence below 0.6, kind is point), `open` a row (its tree "
                    "page), or just read it. `page` opens the page first (review, points, data). The result lists the "
                    "rows shown or selected; say the count and a few names.",
     "input_schema": {"type": "object", "properties": {
         "page": {"type": "string", "enum": ["review", "points", "data"]}, "grid": _T, "filter": _T, "sort": _T,
         "order": {"type": "string", "enum": ["asc", "desc", "none"]}, "select": _T,
         "where": {"type": "array", "items": {"type": "object", "properties": {
             "column": _T, "op": {"type": "string", "enum": ["=", "!=", "contains", ">", "<", ">=", "<="]},
             "value": _T}, "required": ["column", "value"]}},
         "open": _T, "limit": {"type": "integer"}}}},
    {"name": "scroll",
     "description": "Scroll the page: `to` a heading, section or control by its words, or up, down, top, bottom.",
     "input_schema": {"type": "object", "properties": {"to": _T}}},
    {"name": "read_screen",
     "description": "Read what is on screen now in full: page, step, dialog, every control with its state, fields "
                    "with their values, grids, the 3D view. Use it when a control you need is not in the last "
                    "[screen] note. `find`: words of one control, to check it is there.",
     "input_schema": {"type": "object", "properties": {"find": _T, "max": {"type": "integer"}}}},
    {"name": "confirm_action",
     "description": "The person answered the question about what waits for a yes (a press, a form, a domain action "
                    "that would change data, delete, publish or write back): decision yes, ONLY right after they "
                    "clearly said yes; no after no. Edit proposals (propose_*) use decide_proposal instead.",
     "input_schema": {"type": "object", "properties": {"decision": {"type": "string", "enum": ["yes", "no"]}},
                      "required": ["decision"]}},
    {"name": "review",
     "description": "Decide items waiting in Review, as the Review page does: select them, then Accept, Reject or Fix "
                    "class. `items`: words of their names (\"the VAV 1-2-14 points\"), or empty / \"selected\" for "
                    "the rows already selected; `where`: conditions (Sure below 0.6, Kind is point); `kind`: points, "
                    "equipment, links or all; `class` for fix. `accept_agreed`: accept every item two documents "
                    "agree on. It selects the rows on screen and stops before the change: ask the person (the result "
                    "says how many and which), then confirm_action.",
     "input_schema": {"type": "object", "properties": {
         "action": {"type": "string", "enum": ["accept", "reject", "fix", "accept_agreed"]}, "items": _T,
         "kind": {"type": "string", "enum": ["all", "points", "equipment", "links"]}, "class": _T,
         "where": {"type": "array", "items": {"type": "object", "properties": {
             "column": _T, "op": _T, "value": _T}, "required": ["column", "value"]}}}, "required": ["action"]}},
    {"name": "set_class",
     "description": "Set the class of a point or unit waiting in Review (\"make this point a zone air temperature "
                    "sensor\"): finds its row, Fix class, picks the class, then waits for the person's yes.",
     "input_schema": {"type": "object", "properties": {"target": _T, "class": _T, "all": _B},
                      "required": ["target", "class"]}},
    {"name": "export_output",
     "description": "A deliverable on the Deliverables page: `action` download (a file, by words of its name), zip "
                    "(all its files) or build (build or rebuild it; waits for a yes). `output`: the person's words "
                    "(point list, points list, I/O list, point schedule, I/O plan, controllers to order, Brick, "
                    "equipment list, data tables, graphics, Niagara, system test report); the app maps them to the "
                    "deliverable (a point list is the point schedule, or Data tables' PDF point list when the project "
                    "has no point schedule). Downloading one that is not built builds it first, which waits for a yes; "
                    "after the build, download again.",
     "input_schema": {"type": "object", "properties": {
         "output": _T, "action": {"type": "string", "enum": ["download", "zip", "build"]}}, "required": ["output"]}},
    {"name": "example_project",
     "description": "Add a building from one of the example projects (Add a building): opens it when it is in "
                    "progress already, else starts it (waits for a yes). `name`: words of the example's name or place.",
     "input_schema": {"type": "object", "properties": {"name": _T}, "required": ["name"]}},
    {"name": "setup_step",
     "description": "In a building's guided setup: go to a step (`step`: next, back, a number or its name: locate, "
                    "floor plans, schedules, sequences, submittal, BMS export, knowledge, review), then optionally "
                    "press one of its controls (`do`: Preview, Use this document, Accept all, Read again…).",
     "input_schema": {"type": "object", "properties": {"step": _T, "do": _T}}},
    {"name": "use_document",
     "description": "Use a document the app already has instead of choosing a file: in a setup step, the example's "
                    "document for that step (it is read after the person's yes); in a project, opens one of its "
                    "documents. Choosing a file from the computer needs the person's hands (the file picker).",
     "input_schema": {"type": "object", "properties": {"document": _T}}},
    {"name": "open_document",
     "description": "Open a project document (by file name or words of its title), at a page when given.",
     "input_schema": {"type": "object", "properties": {"file": _T, "page": {"type": "integer"},
                                                        "box": {"type": "array", "items": {"type": "number"}}},
                      "required": ["file"]}},
    {"name": "open_source",
     "description": "Show where something was read: its document opened beside the page at the exact page, with the "
                    "place outlined and zoomed to. `ref` is a node id, or a citation you were given (src:file#p3, "
                    "seq:id or seq:id/B, issue:id, rel:src|rel|dst), or a name the graph can resolve. `close` hides it.",
     "input_schema": {"type": "object", "properties": {"ref": _T, "close": _B}}},
    {"name": "undo",
     "description": "Undo the last screen action(s) the agent took (go back). After a change the person confirmed, "
                    "it presses the page's own Undo when it has one (that waits for a yes too).",
     "input_schema": {"type": "object", "properties": {"steps": {"type": "integer"}}}},
]

_WHO = {"type": "string", "description": "The person's words for which ones: a name, tag or id, or a kind in the plural "
                                         "for several ('the chillers', 'all VAVs'). Never 'all' on its own"}
PROPOSE_TOOLS = [
    {"name": "propose_add",
     "description": "Propose a new piece of equipment (e.g. a heat exchanger) as part of a system, loop or unit. It is "
                    "NOT added: it waits for the person to confirm (a Confirm card, or a spoken yes).",
     "input_schema": {"type": "object", "properties": {
         "what": {"type": "string", "description": "The kind of equipment, e.g. heat exchanger, pump"},
         "on": {"type": "string", "description": "Where it goes: a system, loop or unit, e.g. chilled water loop"},
         "label": {"type": "string", "description": "Its tag, when the person says one"}}, "required": ["what"]}},
    {"name": "propose_remove",
     "description": "Propose removing equipment or a point (it becomes rejected; nothing is deleted). Waits for a confirm.",
     "input_schema": {"type": "object", "properties": {"target": _WHO}, "required": ["target"]}},
    {"name": "propose_swap_model",
     "description": "Propose a new make and model for equipment, checked against the equipment library "
                    "(e.g. the chillers for Carrier 30XV). Waits for a confirm.",
     "input_schema": {"type": "object", "properties": {"target": _WHO, "make": _T, "model": _T},
                      "required": ["target", "make", "model"]}},
    {"name": "propose_move_point",
     "description": "Propose moving a point (or points) to another equipment. Waits for a confirm.",
     "input_schema": {"type": "object", "properties": {"point": _WHO, "to": _T}, "required": ["point", "to"]}},
    {"name": "propose_rename",
     "description": "Propose a new name for equipment or a point. Waits for a confirm.",
     "input_schema": {"type": "object", "properties": {"target": _T, "new_name": _T}, "required": ["target", "new_name"]}},
    {"name": "propose_add_point",
     "description": "Propose a new point on an equipment, of a kind (e.g. supply air temperature sensor). Waits for a "
                    "confirm.",
     "input_schema": {"type": "object", "properties": {"equipment": _T, "what": _T, "label": _T},
                      "required": ["equipment", "what"]}},
    {"name": "propose_from_sketch",
     "description": "Turn a sketch, single line or riser the person gave (the one open on the Sketches page, else the "
                    "newest one read) into proposals: its units and links wait in Review. `as_system`: the system its "
                    "units belong to, in the person's words ('add this sketch as the chilled water plant'). When the "
                    "result has `ask`, the sketch does not look like a working system: read the question to the "
                    "person and call again with `gaps` = interpret or keep, as THEY answer. Never pick for them.",
     "input_schema": {"type": "object", "properties": {
         "sketch": {"type": "string", "description": "The sketch's id or words of its name; empty for this one"},
         "as_system": {"type": "string", "description": "e.g. chilled water plant"},
         "gaps": {"type": "string", "enum": ["interpret", "keep"],
                  "description": "Only the person's own answer to the question in `ask`"}}}},
    {"name": "decide_proposal",
     "description": "Confirm or reject a waiting proposal, ONLY right after the person clearly said yes (confirm) or "
                    "no (reject) to it. Never confirm on your own. Without `id`, the latest waiting proposal.",
     "input_schema": {"type": "object", "properties": {
         "id": _T, "decision": {"type": "string", "enum": ["confirm", "reject"]}}, "required": ["decision"]}},
]

VOICE_TOOLS = [
    {"name": "ask_expert",
     "description": "Hand a question that needs reasoning (why, what if, root cause, comparing, checking documents, "
                    "anything more than a lookup or a screen command) to the expert, Claude. Say a short filler first "
                    "(\"Let me check\"). Its answer is shown on screen; read the gist aloud in two sentences.",
     "input_schema": {"type": "object", "properties": {"question": _T}, "required": ["question"]}},
    {"name": "run_command",
     "description": "Run one of the app's commands, the same as typing it in the chat (/troubleshoot, /check, "
                    "/explain, /review, /help): \"troubleshoot this\", \"check AHU-2\", \"explain this\", \"why is room "
                    "335 too cold\" (troubleshoot), \"what waits for review on the chillers\" (review). `command`: its "
                    "name; `args`: the item and, for troubleshoot, the symptom, in the person's words (empty: what is "
                    "selected on screen). Its answer shows in the chat; read the gist aloud in two sentences. If it "
                    "asks which item, ask the person with its choices.",
     "input_schema": {"type": "object", "properties": {"command": _T, "args": _T}, "required": ["command"]}},
]

SCREEN_NAMES = {t["name"] for t in SCREEN_TOOLS}
# screen tools that may reach a write: the browser holds it until a spoken or clicked yes (web/src/dock/screen.ts)
WRITES_AFTER_YES = {"press", "fill_form", "review", "set_class", "export_output", "example_project", "setup_step",
                    "use_document", "undo"}
PROPOSE_NAMES = {t["name"] for t in PROPOSE_TOOLS}

# Every control on the React pages and in the viewers -> the tool call that drives it. Keys are "where: control".
COVERAGE = {
    "menu: every page": ("navigate", {"page": "<key>"}),
    "equipment: list search": ("navigate", {"page": "equipment", "search": "AHU"}),
    "equipment: type chips": ("navigate", {"page": "equipment", "filter": "vav"}),
    "equipment: previous / next": ("navigate", {"page": "equipment", "step": "next"}),
    "equipment: fed by (go upstream)": ("navigate", {"page": "equipment", "equipment": "AHU-2"}),
    "equipment: scenario select": ("set_view", {"scenario": "hot"}),
    "tree: open a node": ("navigate", {"page": "tree", "node": "CH-1"}),
    "documents: open a document": ("open_document", {"file": "mechanical schedule", "page": 2}),
    "documents: tiles / list": ("navigate", {"page": "documents", "filter": "tiles"}),
    "setup: a step of the guided setup (locate, plans … knowledge, review)": ("navigate", {"page": "setup", "filter": "knowledge"}),
    "setup knowledge: questions to ask / add to the graph / added": ("navigate", {"page": "setup", "filter": "add to the graph"}),
    "setup knowledge: a note / a tag rule / a point term / from a file": ("navigate", {"page": "setup", "filter": "a tag rule"}),
    "documents: category chips": ("navigate", {"page": "documents", "filter": "Floor plans"}),
    "documents: search": ("navigate", {"page": "documents", "search": "schedule"}),
    "documents: look through one beside the list": ("open_source", {"ref": "src:1_floor_plans.pdf#p1"}),
    # item 3: where an item was read, at its page and place, in the panel beside any project page (viewers/Source.tsx)
    "source: open where a unit, point, link or sequence was read": ("open_source", {"ref": "AHU-2"}),
    "source: open a cited page": ("open_source", {"ref": "src:2_equipment_schedules.pdf#p1"}),
    "source: also stated in (another document)": ("open_source", {"ref": "src:5_bms_export.csv#r100"}),
    "source: back to the item (tree, twin, equipment, sequence)": ("navigate", {"page": "tree", "node": "AHU-2"}),
    "source: close": ("open_source", {"close": True}),
    "tree: a node's or a link's source": ("open_source", {"ref": "rel:unit:AHU1|feeds|unit:VAV1"}),
    "chat: a citation (entity, point, page, sequence)": ("select", {"target": "AHU-2"}),
    "shell: theme": ("set_view", {"theme": "dark"}),
    "shell: agent dock": ("set_view", {"dock": "closed"}),
    # viewers (docs/viewer-commands.md; the twin's own commands in app/digital_twin/main.js)
    "viewer: set_view view": ("set_view", {"preset": "top"}),
    "viewer: set_view labels": ("set_view", {"labels": False}),
    "viewer: set_view flow": ("set_view", {"flow": True}),
    "viewer: set_view tags": ("set_view", {"tags": True}),
    "viewer: set_view quality": ("set_view", {"quality": "high"}),
    "viewer: set_view rotate": ("set_view", {"rotate": True}),
    "viewer: explode": ("set_view", {"explode": 0.6}),
    "viewer: explode a named unit": ("set_view", {"target": "AHU-2", "explode": 0.6}),
    "viewer: xray": ("set_view", {"xray": True}),
    "viewer: section": ("set_view", {"section": True, "section_axis": "x", "section_at": 0.5}),
    "viewer: focus": ("focus", {"target": "Supply Fan"}),
    "viewer: select": ("select", {"target": "Discharge Air Temp"}),
    "viewer: highlight": ("highlight", {"targets": ["Supply Fan"]}),
    "viewer: camera": ("set_view", {"preset": "iso"}),
    "viewer: play": ("set_view", {"play": True, "speed": 4, "scenario": "hot", "hour": 14}),
    "viewer: pause": ("set_view", {"play": False}),
    "viewer: cutaway (covers off)": ("set_view", {"cutaway": True}),
    "viewer: system test (play a scenario)": ("set_view", {"test": "chiller staging"}),
    "viewer: system test stop": ("set_view", {"test": "stop"}),
    "viewer: system test seek": ("set_view", {"seek_step": 3}),
    "plant: open the plant view": ("navigate", {"page": "plant"}),
    "niagara: existing station chips": ("navigate", {"page": "niagara", "filter": "nhaystack_simple"}),
    "niagara: steps 3 and 4 unit chips (logic and graphic of a unit)": ("navigate", {"page": "niagara",
                                                                                     "filter": "AHU01"}),
    "niagara: steps 3 and 4 find a unit": ("navigate", {"page": "niagara", "search": "VAV"}),
    "niagara: steps 3 and 4 graphic chips (a unit with two folders)": ("navigate", {"page": "niagara",
                                                                                    "filter": "CH01a_2"}),
    "sketches: open the page": ("navigate", {"page": "sketches"}),
    "sketches: add to the graph (as a system)": ("propose_from_sketch", {"as_system": "chilled water plant"}),
    "sketches: interpret or keep as drawn": ("propose_from_sketch", {"gaps": "interpret"}),
    "viewer: undo": ("undo", {}),
    "twin: floors": ("show_floor", {"floor": "2"}),
    "twin: whole building": ("show_floor", {"floor": "all"}),
    "twin: analysis / realistic": ("set_view", {"style": "realistic"}),
    "twin: stacked / exploded": ("set_view", {"explode": 1}),
    "twin: data overlay": ("set_view", {"color_by": "system"}),
    "twin: surroundings": ("set_view", {"surroundings": False}),
    "twin: systems": ("set_view", {"systems": False}),
    "twin: labels": ("set_view", {"labels": False}),
    "twin: section": ("set_view", {"section": True}),
    "twin: floor plan (2D)": ("set_view", {"mode": "2d"}),
    "twin: reset view": ("set_view", {"preset": "reset"}),
    "twin: time of day": ("set_view", {"hour": 9}),
    "twin: now (the building's local time)": ("set_view", {"now": True}),
    "twin: date / time of year": ("set_view", {"date": "winter"}),
    "twin: season": ("set_view", {"season": False}),
    "twin: weather": ("set_view", {"weather": False}),
    "twin: high quality": ("set_view", {"quality": "high"}),
    "twin: pick a unit": ("select", {"target": "VAV-1-2-14"}),
    # F1: the pages moved from Streamlit
    "graphics: open the page": ("navigate", {"page": "graphics"}),
    "graphics: coverage / floors / systems": ("navigate", {"page": "graphics", "filter": "systems"}),
    "graphics: water side / air side / a level": ("navigate", {"page": "graphics", "filter": "air side"}),
    "graphics: a unit's provenance (open it)": ("navigate", {"page": "tree", "node": "AHU-2"}),
    "sequences: open the page": ("navigate", {"page": "sequences"}),
    "sequences: read / simulate": ("navigate", {"page": "sequences", "filter": "simulate"}),
    "sequences: pick a sequence": ("navigate", {"page": "sequences", "filter": "air handler"}),
    "setup: your own building's name and address (typed by voice)":
        ("fill_form", {"fields": [{"field": "Building name", "value": "Lakeside Clinic"},
                                  {"field": "Address", "value": "12 Main Street"}]}),
    "any page: a form's fields (dictated)": ("fill_form", {"fields": [{"field": "Who said it", "value": "J. Smith"}]}),
    "sequences: simulate (play)": ("simulate", {"of": "VAV 1-2-81"}),
    "sequences: simulate pause": ("simulate", {"stop": True}),
    "sequences: simulate a step": ("simulate", {"step": 3}),
    "cost: open the page": ("navigate", {"page": "cost"}),
    "cost: all / failed calls": ("navigate", {"page": "cost", "filter": "failed"}),
    "cost: search the calls": ("navigate", {"page": "cost", "search": "sequence_read"}),
    "data: open the page": ("navigate", {"page": "data"}),
    "data: points / equipment / links": ("navigate", {"page": "data", "filter": "links"}),
    "data: search": ("navigate", {"page": "data", "search": "AHU-2"}),
    "data: open a row in the tree": ("navigate", {"page": "tree", "node": "AHU-2"}),
    "location: open the page": ("navigate", {"page": "location"}),
    "location: search box": ("navigate", {"page": "location", "search": "La Piece 16, Rolle"}),
    "notes: open the page": ("navigate", {"page": "notes"}),
    "notes: search": ("navigate", {"page": "notes", "search": "fan"}),
    "notes: topic and status filters": ("navigate", {"page": "notes", "filter": "history"}),
    "notes: open what a note is about": ("navigate", {"page": "tree", "node": "AHU-2"}),
    # F1 part 2: the Overview pages, shared knowledge and the accuracy page (each opens by name; their buttons that
    # change data, approve or reject, stay with the person: the agent never decides for them)
    "idea: open the page": ("navigate", {"page": "idea"}),
    "why: open the page": ("navigate", {"page": "why"}),
    "how: open the page": ("navigate", {"page": "how"}),
    "architecture: open the page": ("navigate", {"page": "architecture"}),
    "ontology: open the page": ("navigate", {"page": "ontology"}),
    "roadmap: open the page": ("navigate", {"page": "roadmap"}),
    "tour: open the page": ("navigate", {"page": "tour"}),
    "km: open the page": ("navigate", {"page": "km"}),
    "tribal: open the page": ("navigate", {"page": "tribal"}),
    "project-tribal: open the page": ("navigate", {"page": "project-tribal"}),
    "equipment-library: open the page": ("navigate", {"page": "equipment-library"}),
    "accuracy: open the page": ("navigate", {"page": "accuracy"}),
    "overview: a link inside a page": ("navigate", {"page": "<key>"}),
    "tour: use case chips": ("navigate", {"page": "tour", "filter": "Impact before maintenance"}),
    "tour: voice commands (worked examples)": ("navigate", {"page": "tour", "filter": "Voice commands"}),
    "km: tabs (classes, templates, unknown words, relations, missing, conventions)":
        ("navigate", {"page": "km", "filter": "Templates"}),
    "km: find a class": ("navigate", {"page": "km", "search": "VAV"}),
    "equipment-library: waiting / all, kind chips": ("navigate", {"page": "equipment-library", "filter": "All"}),
    "equipment-library: find an entry": ("navigate", {"page": "equipment-library", "search": "Carrier"}),
    "tribal: tabs (proposed, learned, captured, conventions)": ("navigate", {"page": "tribal", "filter": "Learned"}),
    "accuracy: below the floor only": ("navigate", {"page": "accuracy", "filter": "Below the floor"}),
    "accuracy: job type buttons (filter the jobs below)": ("navigate", {"page": "accuracy", "filter": "Point classes"}),
    # every other control, on every page, by its words (web/src/dock/screen.ts; the full list per page is the
    # coverage table in docs/voice-and-actions.md, made from the source by agent/controls.py and checked by
    # tests/test_voice_controls.py)
    "any page: a button, link, tab, chip, toggle, menu item or step by its words": ("press", {"control": "Tiles"}),
    "any page: the same words twice (pick by the card or row)": ("press", {"control": "Start with this one",
                                                                           "near": "Troop D"}),
    "any page: a toggle to a state": ("press", {"control": "Rebuild automatically", "on": False}),
    "any page: a keyboard shortcut or Escape": ("press", {"key": "Escape"}),
    "any page: a choice list, checkbox or text field": ("fill_form", {"fields": [{"field": "Category",
                                                                                 "value": "Floor plans"}]}),
    "any page: scroll to a section": ("scroll", {"to": "In progress"}),
    "any page: what is on screen, in full": ("read_screen", {}),
    "any page: yes / no to what waits (a write, a delete, a page's confirm)": ("confirm_action", {"decision": "yes"}),
    "grids: filter": ("grid", {"filter": "VAV"}),
    "grids: sort by a column": ("grid", {"sort": "Sure", "order": "asc"}),
    "grids: select rows (by words, all, none, by a condition)": ("grid", {"where": [{"column": "Sure", "op": "<",
                                                                                     "value": "0.6"}]}),
    "grids: open a row (double-click)": ("grid", {"open": "AHU-2"}),
    "review: accept / reject the selected or named items": ("review", {"action": "accept", "items": "VAV-1-2-14"}),
    "review: fix the class": ("review", {"action": "fix", "class": "Zone_Air_Temperature_Sensor"}),
    "review: accept every agreed item": ("review", {"action": "accept_agreed"}),
    "review: a point's class": ("set_class", {"target": "VAV-1-2-14 ZN-T", "class": "Zone_Air_Temperature_Sensor"}),
    "outputs: download a file / all as zip / build": ("export_output", {"output": "point schedule"}),
    "setup: start with an example project": ("example_project", {"name": "Troop D"}),
    "setup: a step, next, back": ("setup_step", {"step": "next"}),
    "setup: use the example's document for this step": ("use_document", {}),
    "shell: agent panel width (drag its edge)": ("set_view", {"dock_width": 560}),
}
# The viewers' own commands that a tool above sends (the rest, state/list/stats/camera/undo, are read-only or internal).
VIEWER_COMMANDS_COVERED = {"set_view", "explode", "xray", "section", "focus", "select", "highlight", "play", "pause",
                           "undo", "show_floor", "camera", "cutaway", "scenario", "seek",
                           "set_sequence", "set_mode"}  # the sequences page's chips and Read/Simulate (navigate filter)


def tool_defs(voice: bool = False) -> list[dict]:
    """The screen and propose tools (and ask_expert for the voice model), Anthropic shape."""
    return SCREEN_TOOLS + PROPOSE_TOOLS + (VOICE_TOOLS if voice else [])


def live_declarations(tools: list[dict]) -> list[dict]:
    """The same tools as Gemini Live function declarations (JSON schema in `parametersJsonSchema`)."""
    return [{"name": t["name"], "description": t.get("description", ""),
             "parametersJsonSchema": t.get("input_schema") or {"type": "object", "properties": {}}} for t in tools]


# the text agent's side ------------------------------------------------------------------------------------------

RESOLVED_BY_GRAPH = {"navigate", "show_floor", "select", "highlight", "focus", "set_view", "open_source"}


def screen_action(name: str, args: dict, tools=None, km=None, heard: str = "") -> dict:
    """A screen tool call from the text agent: the action for the dock to run, with names resolved to ids where the
    graph can (`resolved`). The dock runs it and shows the receipt with Undo. `heard`: the person's words, which a
    confirmation must be a clear yes in (the dock checks it, as for voice)."""
    args = {k: v for k, v in (args or {}).items() if v not in (None, "")}
    if name == "press" and not (args.get("control") or args.get("ref") or args.get("key")):
        return {"error": "which control? say the words on it"}
    if name == "confirm_action" and args.get("decision") == "yes" and not pr.is_yes(heard):
        return {"error": f"not confirmed: the person must say yes clearly (heard “{heard}”). Ask them."}
    if name == "review" and args.get("action") not in ("accept", "reject", "fix", "accept_agreed"):
        return {"error": "accept, reject, fix or accept_agreed?"}
    if name == "set_class" and not args.get("class"):
        return {"error": "which class?"}
    if name == "navigate" and args.get("page") not in PAGES:
        return {"error": f"no page {args.get('page')}; pages: {', '.join(PAGES)}"}
    if name == "show_floor" and not args.get("floor"):
        return {"error": "which floor?"}
    if name == "fill_form" and not [f for f in args.get("fields") or [] if isinstance(f, dict) and f.get("field")]:
        return {"error": "which field, and what goes in it?"}
    resolved = {}
    if name == "open_source" and not args.get("ref") and not args.get("close"):
        return {"error": "what should I show the source of?"}
    if name == "open_source" and args.get("ref") and tools is not None and km is not None \
            and not str(args["ref"]).startswith(("src:", "seq:", "issue:", "rel:")) and args["ref"] not in tools.rows:
        try:
            args["ref"] = pr.resolve(tools, km, args["ref"], "equipment")[0]["id"]
        except pr.ProposalError as e:
            return {"error": str(e), "candidates": e.candidates[:5]}
    for key in ("equipment", "node", "target"):
        if name in RESOLVED_BY_GRAPH and tools is not None and km is not None and isinstance(args.get(key), str):
            try:
                hits = pr.resolve(tools, km, args[key], "point" if key == "target" and args[key].startswith("pt:")
                                  else "equipment")
                resolved[key] = hits[0]
            except pr.ProposalError as e:
                if e.candidates:
                    resolved[key + "_candidates"] = e.candidates[:5]
    action = {"tool": name, "args": args, **({"resolved": resolved} if resolved else {}), **({"heard": heard} if heard and name in WRITES_AFTER_YES | {"confirm_action"} else {})}
    note = "The dock runs it now and shows a receipt with Undo; say what you opened in a few words."
    if name in WRITES_AFTER_YES:
        note = ("The dock runs it up to the change and shows a Confirm card: nothing changes until the person says or "
                "clicks yes. Say what it would do and ask them; after a clear yes call confirm_action.")
    return {"sent_to_screen": True, "action": action, "note": note}


def propose(store, km, tools, project: str, name: str, args: dict, person: str = "", source: str = "agent",
            source_ref: str = "", heard: str = "") -> dict:
    """A propose_* tool call (or decide_proposal), from either brain. Returns the proposal card, or an error with
    candidates for the agent to ask about."""
    if not project or tools is None:
        return {"error": "open a project first: edits are proposed on one project's graph"}
    kw = {"person": person, "source": source, "source_ref": source_ref}
    a = {k: v for k, v in (args or {}).items() if v not in (None, "")}
    try:
        if name == "propose_add":
            p = pr.propose_add(store, km, tools, project, a.get("what", ""), a.get("on", ""), a.get("label", ""), **kw)
        elif name == "propose_remove":
            p = pr.propose_remove(store, km, tools, project, a.get("target", ""), **kw)
        elif name == "propose_swap_model":
            p = pr.propose_swap_model(store, km, tools, project, a.get("target", ""), a.get("make", ""),
                                      a.get("model", ""), **kw)
        elif name == "propose_move_point":
            p = pr.propose_move_point(store, km, tools, project, a.get("point", ""), a.get("to", ""), **kw)
        elif name == "propose_rename":
            p = pr.propose_rename(store, km, tools, project, a.get("target", ""),
                                  a.get("new_name") or a.get("new_label", ""), **kw)
        elif name == "propose_add_point":
            p = pr.propose_add_point(store, km, tools, project, a.get("equipment", ""), a.get("what", ""),
                                     a.get("label", ""), **kw)
        elif name == "propose_from_sketch":
            return sketch_proposals(store, km, tools, project, a, person, source, heard)
        elif name == "decide_proposal":
            pid = a.get("id") or next((x["id"] for x in pr.listing(store, project)), None)
            if not pid:
                return {"error": "no proposal is waiting"}
            via = "voice" if source == "voice" else "text"
            if a.get("decision") == "confirm" and not pr.is_yes(heard):
                return {"error": f"not confirmed: the person must say yes clearly (heard “{heard}”). Ask them."}
            p = pr.decide(store, km, project, pid, a.get("decision", ""), person or "agent user", via=via, heard=heard)
            return {"decided": card(p), "applied": p.get("applied", [])}
        else:
            return {"error": f"unknown tool {name}"}
    except pr.ProposalError as e:
        return {"error": str(e), "candidates": e.candidates[:8]}
    return {"proposal": card(p), "note": "It is NOT applied. Tell the person what it would change and ask them to "
                                         "confirm (the Confirm card, or a spoken yes)."}


def sketch_proposals(store, km, tools, project: str, a: dict, person: str, source: str, heard: str) -> dict:
    """propose_from_sketch (D10): the sketch's units and links as proposals, or the question to ask first."""
    from ..sketch import checks
    from ..sketch import propose as sp
    from ..sketch import store as st
    s = st.find(store, project, a.get("sketch", "")) or st.latest(store, project) or st.latest(store, project,
                                                                                                waiting=False)
    if not s:
        return {"error": "no sketch in this project yet: upload, photograph or draw one on the Sketches page"}
    if s["status"] == "proposed":
        v = sp.view(store, s)
        return {"sketch": {"id": s["id"], "name": s["name"]}, "already": True, "counts": v["counts"],
                "note": f"{s['name']} is already in Review: {v['counts']['proposed']} waiting."}
    try:
        out = sp.to_proposals(store, km, tools, project, s["id"], person or "agent user",
                              as_system=a.get("as_system", ""), gaps=a.get("gaps"),
                              via="voice" if source == "voice" else "text", heard=heard)
    except sp.NeedsAnswer as e:
        return {"sketch": {"id": s["id"], "name": s["name"]}, "ask": str(e), "choices": ["interpret", "keep"],
                "problems": [p["message"] for p in (s["read"] or {}).get("problems") or []],
                "note": "Ask the person this question, word for word, and call again with their answer as `gaps`."}
    except pr.ProposalError as e:
        return {"error": str(e)}
    probs = (out["sketch"]["read"] or {}).get("problems") or []
    return {"sketch": {"id": s["id"], "name": s["name"]}, "summary": out["summary"],
            "proposals": len(out["proposals"]), "matched": out["matched"], "rule": out["rule"],
            "gaps": (out["sketch"]["gaps"] or {}).get("choice"), "still_open": checks.ask_text(probs) if probs and
            (out["sketch"]["gaps"] or {}).get("choice") == "keep" else "",
            "note": "Nothing is in the graph yet: each unit and link waits in Review (and on the Sketches page) "
                    "for the person to confirm."}


def card(p: dict) -> dict:
    """What the dock's Confirm card shows and the agent is told."""
    d = p.get("detail") or {}
    out = {"id": p["id"], "kind": p["kind"], "summary": p["summary"], "status": p["status"], "ops": p["ops"],
           "confidence": p["confidence"], "method": p["method"], "source": p["source"], "project": p["project"],
           "created_at": p["created_at"], "decided_by": p.get("decided_by"), "decided_via": p.get("decided_via"),
           "heard": p.get("heard"), "sketch": d.get("sketch"), "sketch_name": d.get("sketch_name")}
    notes = []
    if lib := d.get("library"):
        notes.append(f"Library: {lib['entry']} ({lib.get('status')}, {lib.get('points', 0)} points)"
                     if lib.get("entry") else f"Library: {lib.get('why')}")
    if d.get("class_mismatch"):
        notes.append("Class differs from the library entry for: " + ", ".join(d["class_mismatch"]))
    if d.get("points_left_without_equipment"):
        notes.append(f"{d['points_left_without_equipment']} points would be left without equipment")
    out["notes"] = notes
    out["asks"] = p.get("asks") or []  # D5 "Save this as a rule?" this decision touched (memory_hooks)
    return out


def as_text(out: dict) -> str:
    return json.dumps(out, ensure_ascii=False, default=str)
