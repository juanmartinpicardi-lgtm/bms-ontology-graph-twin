# Backlog — captured requirements

Small requirements captured from the user. Items 1–15 and 17 are built; the status line under each item says
where. **Open: 16.** The full remaining backlog, including known gaps and open decisions, is in
[`handbook.md`](handbook.md) §4.

## Captured 2026-11-26

1. **Light mode everywhere.** Switching to light mode must turn the whole app light. Today the top bar and the right panel stay dark.
    - **Done.** Top bar, rail and agent panel follow the theme (`app/shell.py`, `NAV_THEME`).
2. **"Needs you" moves to the right panel.** When uploading PDFs and reviewing, the "Needs you" section should be a tab in the right panel, not in the left panel. The right panel already has a **Review** tab: if both serve the same purpose, keep only one.
    - **Done.** Questions from the document being read now sit in the right panel's **Review** tab, above the whole building's; the left box links to them (`add_building.py`).
3. **Import other files in step 7 (Knowledge).** The Knowledge step should let the user import more file types, not just the current ones.
    - **Done.** Knowledge › **From a file** takes any common file; a model proposes tag rules, terms and notes, each with a quote, and you tick the ones to add (`file_ai.propose_knowledge`, job `knowledge_extract`).
4. **Import any common file type, app-wide.** Accept at least the most common file types everywhere files are uploaded, and build the intelligence to process and interpret each type.
    - **Done.** `fileread.py` opens PDF, Word, Excel, PowerPoint, OpenDocument, images, email, CSV and text; images become PDF pages and Excel becomes CSV where a step needs it.
5. **Equipment view: 3D / 2D toggle.** Show either the 3D or the 2D view, switched with a toggle, instead of both on the same screen.
    - **Done.** Segmented toggle 3D model / 2D graphic, also as `?view=2d` (`views/equipment_3d.py`).
    - **Superseded (Nov 26).** The 2D equipment graphic was dropped; Equipments shows the 3D model only, and an old `?view=2d` link opens it.
6. **Rename the "Equipment 3D" tab to "Equipments".**
    - **Done.** Renamed everywhere it is shown; the URL stays `Equipment_3D` so old links work.
7. **System graphics: better visuals and a short explanation.** The user likes the system graphics (Graphics page, "System graphics" box: the air-side and water-side drawings built from the graph's `feeds` edges, `src/projectmodel/graphics/system.py`). Improve how they look, and add a short note on the page that says what a system graphic is and why it is needed.
    - **Done.** Water side: plant systems side by side, the plant chain, then each source's terminal units in a grid off one header; air side: one band per air handler; natural sort, legend, zone status dots. Short what/why text on the tab (`graphics/system.py`, `views/graphics.py`).
8. **Sequences > Simulate: improve the diagram.** The visual diagram in Simulate mode (`src/projectmodel/app/sequences.html`, where the sequence runs through the graph node by node and link by link) needs better visuals.
    - **Done.** Equipment as cards holding their points as chips (role or intended value on each), links edge to edge with a pulse when a step reaches a point; fits the panel (`app/sequences.html`).
9. **New per-project "Documentation" section.** Each project gets a Documentation section listing all of its uploaded documents:
   - A clean, presentable layout, with documents grouped by category.
   - Upload more documents from here.
   - Switch between a list view and a large-icon view that shows a preview of each document.
   - Per-document actions: download, delete, replace, and similar file actions.
    - **Done.** New **Documentation** tab: categories, search, grid with previews or list, open, download, replace, recategorise, delete (setup files re-read their step), and "What is this document?" (`library.py`, `views/documentation.py`, job `document_digest`).
10. **End-to-end review of the Overview pages.** Go through every Overview page (The idea, Why it matters, How it works, Ontology, Roadmap, Complete graph, Answer keys, Agent tour; listed in `src/projectmodel/app/main.py`) and bring each one up to date with the latest requirements, current build status and any architecture changes.
    - **Done.** How it works (documents as a source, every view incl. Graphics and Documentation, agent built), Ontology (controllers and networks as nodes, Site/Building done, SHACL export done), Complete graph (document sources read now), Roadmap (any-file reading under W6). The Answer keys page had already been removed.
11. **New Overview tab: "Architecture".** A page that explains how the app works as a clean, simple architecture diagram. Give the right amount of technical detail (main components, data flow, where the knowledge model, graph, AI and review fit) without overloading the page. Note: "How it works" already exists; the new tab should stay distinct (technical architecture) or the two should be merged, decided during item 10.
    - **Done.** New **Overview › Architecture**: six steps in a line, three helpers underneath, principles, where data lives, stack. Kept distinct from How it works (that one is the story, this one the parts). Same words the agent reads (`agent/foundations.py`).
12. **Add a building: remove the "How it works" box.** Drop the right-hand "How it works" box from the Add a building page (`src/projectmodel/app/views/add_building.py:157`).
    - **Done.** Removed; the start screen is now the new-building form, buildings in progress, and the example projects.
13. **AI agent: knows all projects and the app's foundations.** Today the agent works on one building at a time and is absent from the Overview pages (`src/projectmodel/app/main.py:125`, `dock.py`). Extend it so it:
    - Sees general information about all of the user's projects (names, status, sizes, progress), not only the open one.
    - Understands the foundations of the app: everything on the Overview pages (the idea, why it matters, how it works, ontology, roadmap, architecture, etc.).
    - Can coach the user and answer questions about the app and their portfolio, including from the Overview area.
    - **Done.** The agent is on every page. Its instructions now carry the app's foundations (words, architecture, pages, setup steps, examples, roadmap status) and every project and building in progress, rebuilt from the store (`agent/foundations.py`, `Agent(app_context=…)`). On the Overview it offers app and portfolio questions.
14. **Add a building: three example projects to pick from.** Today each guided-setup step offers one example file, always from Troop D (`test_packages/troop_d/`, `add_building.py:1214`). Change it to:
    - A collapsible section, e.g. **"Example project documents"**, on the new-project screen that offers three open-source projects to start from.
    - Once one is chosen (say Project 1), every later step shows only that project's documents, never another project's. One new project must never mix documents from two example projects.
    - Make the choice easy to read: which project is selected, what building it is, and which of its documents each step uses.
    - Use the open-source sets already researched (`docs/real-document-sets.md`, files in `data/raw/`). Suggested three: **Troop D** (current worked example), **`msu_mbb`** (Montana State lab and office renovation) and **`itd_d1_lab`** (Idaho DOT testing laboratory).
    - **Do not use `liberty_boe`.** It is the held-out test set (`CLAUDE.md` §5): offering it in the app would expose its documents and results, and it would no longer count as held out. If a third non-Troop D set is wanted, the Vermillion County Jail set (first choice for a fourth set in `docs/real-document-sets.md`) is the candidate.
    - Each example project's steps need a document for each step where one exists. None of the real sets has a controls submittal or BMS export (only design points lists on the drawings), so the UI must say clearly when a step has no example document for that project.
    - **Done.** **Example project documents** (collapsible) on the start screen: Troop D, MSU Molecular Bioscience Building, ITD District 1 lab. A building remembers its example and each step offers only that project's document, or says why there is none (`intake/examples.py`). `liberty_boe` stays held out.

## Captured 2026-11-30

Raw thoughts, not yet specified. Each has an architect's note: what it touches, overlaps, and the open questions for the spec. Nothing here is decided.

15. **Assess Willow's ontology and decide whether to move to it.** Deep research on Willow: what the company does, its open-source ontology model, and all of its GitHub repos. Answer: should we move to their ontology framework?
    - *Touches:* `knowledge_model/` (Brick subset + BA extension, templates, name rules), the mapper's class candidates, the scoring script (ground truth is Brick, from `brickschema`), the SHACL export, the Ontology page.
    - *What to check (from memory, to verify in the research):* Willow's public ontology is, as far as I know, written in **DTDL** (Azure Digital Twins' JSON-LD language) and grew out of **RealEstateCore**, with Brick concepts mapped in. Ours is **RDF/Brick + SHACL**. So the question is less "their classes vs ours" and more "which modelling language and toolchain do we stand on". Confirm all of this from their repos, licence and commit activity before relying on it.
    - *Options to weigh in the assessment:* (a) move fully to Willow's model; (b) stay on Brick and keep a **mapping/export** to Willow's model (DTDL out, like we do SHACL out); (c) borrow selected parts (space/asset classes, relationship names) into the BA extension. Moving is costly: Phase 0 scoring, ground truth and every template are Brick.
    - *Questions for the spec:* What would we gain that Brick does not give us (spaces, assets, real estate, tenant concepts)? Is the repo maintained and under what licence? Does Haystack → Willow conversion exist, or would we lose our Haystack ground-truth path? Is the goal interoperability with Willow customers, or a better model for us?
    - *Process note:* research only; deliverable is a written assessment with a recommendation (fits `docs/`, published as a page if it is going to others).
    - *Done 2026-12-01:* `docs/assessment-willow.md`. Verdict: don't migrate. Stay on Brick + REC, add a Willow DTDL export when a buyer asks, and borrow four ideas (assets and documents as first-class, `substance` on feeds, function × kind on the Ontology page, scenario samples). It also corrects item 16: Willow's "Skills" are analytics that run on a finished graph, not entity identification.

16. **Document and reflect on the three moat pieces: Skills, Connectors, Knowledge-graph engine.** Willow's moat (as the user reads it) is: **Skills** that give entities their identity (make sense of messy data), **Connectors** that integrate their platform with many other systems, and the **knowledge-graph building engine**. Start documenting and reflecting on our own version of each. This must appear on the **Overview** pages.
    - *Our equivalents today:* Skills ≈ the knowledge model + name rules + templates + mapper classification (what turns a messy point name into a typed thing). Connectors ≈ source adapters (`adapters/`, `intake/`, `fileread.py`), today read-only by default (`CLAUDE.md` §8). Engine ≈ the mapper pipeline (rules → templates → LLM → confidence → review).
    - *Word clash to settle first:* we already use **"skills"** for something else: engineers' procedures and know-how in `docs/spec-memory-skills.md`. Willow's "skills" means entity identification. Pick distinct words before writing anything (and add them to the `CLAUDE.md` §2 vocabulary table), or the Overview pages and the agent will mix them up.
    - *Overview placement:* the Architecture page already shows the parts and How it works tells the story. Options: a new Overview page ("What we own" / moat), or a section added to Architecture. Decide when we spec it; the agent reads the same words (`agent/foundations.py`), so it updates in one place.
    - *Depends on 15:* the comparison with Willow feeds this page. Our own write-up can start without it.
    - *Questions for the spec:* Is this meant for internal strategy or for people outside (customers, investors)? That changes the tone and how much we say about Willow by name.

17. **Slash commands in the agent chat.** Type `/troubleshoot` in the chat and the agent troubleshoots the equipment you have selected; the same for other common analyses. Typing `/` (or `/help`) lists the available commands with a one-line explanation each, like Claude Code. Start small: 3–5 commands. Commands are editable on one shared page and run on the skills we already have.
    - *Proposed starter set (to confirm in the spec):*
        - `/help`: lists the commands and what each does. Built in; not editable.
        - `/troubleshoot`: walks the chain that serves the selection (zone → terminal unit → air handler → plant → machines) and says which link to check first. Runs on the existing skill `troubleshoot-warm-zone`, broadened from "warm zone" to any symptom.
        - `/explain`: what this thing is, in plain words. Its class, points, what feeds it and what it feeds, where each fact came from (source + method), and what is still unconfirmed.
        - `/check`: does the selection match what it should be? Compares it with its equipment template, the sequence of operations and the validation rules, then lists missing points, unlinked points, low-confidence items and conflicts between documents. This is the "checks at commissioning" idea from the Willow assessment (`docs/assessment-willow.md` §4), so it is our first answer to Willow's analytics skills, without needing live data.
        - `/review`: what on this selection is waiting for a person, sorted by confidence, with a link to the review screen filtered to it.
    - *How it fits:* a **command** is the user-facing trigger; a **skill** is the procedure behind it. A command is a small file: name, one-line description, which skills it loads, what context it needs (selected equipment, zone, point, or the whole building), and the instruction text. Store it next to the skills (e.g. `knowledge/commands/<name>.md`, same frontmatter style as `SKILL.md`), so it is versioned in git and the agent loads it the same way (`agent/chat.py`).
    - *Editable page:* add a **Commands** tab to the existing Memory and skills page under Shared knowledge (`views/tribal.py`). A new page would only scatter things. Each command shows its description, linked skills, usage count and history, and has Edit and Revert. Edits go through the same propose → approve path as skills.
    - *Rules it must keep:* commands read and explain. Anything they would change (a class, a link) becomes a **proposal in the review queue** (`method=llm` or `rule`, never silently `confirmed`). No write-back to a source (`CLAUDE.md` §8). Every LLM call is logged as today.
    - *Overlaps:* the agent's existing actions (`agent/actions.py`); the viewer commands (`docs/viewer-commands.md`, e.g. `/troubleshoot` could `focus` the 3D view on the link to check first); voice (saying "troubleshoot this" should run the same command); the agent tour, which is a scripted troubleshoot. Item 16's vocabulary decision needs to cover the word **command** too.
    - *Questions for the spec:*
        - What is "the selection" on each page (3D equipment, tree, plant view, review row, graph)? What happens when nothing is selected: ask, or run on the whole building?
        - Can Streamlit's chat input show a `/` autocomplete list, or do we show the list as chips above the input? That is a UI limit to check first.
        - Who may edit commands: everyone, or approvers only (we now have IAP login)? Shared commands only, or personal ones too?
        - Do commands take arguments (`/troubleshoot too cold`, `/check AHU-2`), or only the selection?
        - Fifth candidate if one of the above is cut: `/compare` (what the design documents say vs what the submittal or BMS says for this item).
    - *Done 2026-12-01:* [`docs/slash-commands.md`](slash-commands.md). The five commands are files in `knowledge/commands/`; one entry point `agent/commands.py` `run_command` (API `POST /api/agent/command`, used by text and voice); the `/` list in the React dock (`web/src/dock/SlashMenu.tsx`); a **Commands** tab on Shared knowledge › Memory with Edit → approve → Revert; tests in `tests/test_commands.py`. The skill `troubleshoot-warm-zone` became `troubleshoot-symptom`; `/check` runs the new skill `commissioning-checks`. Decisions on the questions above, each the recommended option:
        - *The selection:* the item in focus, then the ticked items; a room runs on the units that serve it; a floor alone is not an item; the table per page is in the doc and in `/help`.
        - *Nothing selected:* the command asks which item, with buttons for the whole building and the three main units. No model is called for that question.
        - *Streamlit:* not needed; Streamlit was retired in F1 and React shows a real autocomplete list.
        - *Who edits:* any signed-in person may propose and approve, both recorded by email; shared commands only. There are no roles yet, and propose → approve with a named approver is the same safeguard skills use.
        - *Arguments:* yes. An item (`/check AHU-2`, `/check the chillers`, `room 335`), a symptom for `/troubleshoot` (`too cold`), or `building`.
        - *Who answers:* `/help` and `/review` by rules; the other three gather facts by rules and the model explains. During a command the agent cannot confirm proposals or save memory; a change becomes a proposal in Review.
        - *Storage:* files in git are the defaults; approved edits live in the database (Cloud Run's disk resets on deploy). Revert is immediate and recorded.
        - *`/compare`:* not built; it stays the next candidate.

## Captured 2026-12-05

Items 18–23 are one workflow: from the design on paper, through the field, to closeout. They are captured only; none is specced or started. They all rest on item 18 and on the twin-state layer (`CLAUDE.md` §7).

18. **The project twin is the source of truth, not the PDF.** Once a project is in the platform, its graph and twin are what people trust and keep current. PDFs and tool exports become two things: inputs that were read once, and outputs the app prints on demand. A tech or engineer can update the project from the field at any time, and every later document comes from that updated state.
    - *What it needs:* field edits saved like any other fact (`method=human`, who, when, a note or photo as the source), revisions with a diff, and a "designed" value kept beside the "as found" value so nothing is overwritten silently.
    - *Rules it must keep:* every fact stays traceable (`CLAUDE.md` §8). An edit to the twin is not a write-back to a source tool; pushing it into a station still needs the user's yes.
    - *Questions for the spec:* Who may edit in the field, and does an edit need a second person to confirm? How does it work on a phone, and offline in a mechanical room? When a new drawing revision arrives after field edits, which side wins on a conflict?

19. **Network accuracy: the riser drawn against the network as installed.** The problem, from a controls contractor's LinkedIn post (4 Dec 2026): the network riser is clean on paper (two floors, an MS/TP trunk for the fan coils, an IP T1L trunk daisy-chaining a leak controller in every suite, each device with an instance, an address and a suite). Then a controller moves to save a cable run, two devices end up on the same address, a suite is added and the chain order changes. Nobody updates the drawing, and closeout becomes a day of hunting devices.
    - *What we would build:* the network as part of the graph (trunks, devices, device instance, MAC or IP address, position in the chain, the room each device sits in); an import of a network scan (BACnet discovery, a station's device list); a comparison of the scan with the design that lists duplicate addresses and instances, devices missing or extra, devices on the wrong trunk and a changed chain order; and a riser redrawn from the graph, so the drawing is always the current one.
    - *Overlaps:* the W7 auto-bind (design points to BMS objects), the Niagara adapter and "merge on device ID" (`CLAUDE.md` §7), `/check` and its skill `commissioning-checks`.
    - *Questions for the spec:* Which scan formats first (Niagara device export, a BACnet discovery tool's CSV)? A scan gives addresses but not the physical chain order: does the tech confirm the order by hand? Do the design sets we have even contain a riser to read (check `msu_mbb` and `itd_d1_lab`)?

20. **Generate test plans.** From the graph, the templates and the sequences of operations, print the checkout the tech runs: point-to-point checks per controller, then functional tests per sequence (the steps, the expected result, a pass or fail box).
    - *How it fits:* results are entered back into the twin, so checkout status lives on each point and unit (the "seeded checkout status" of the twin-state layer). A failed step becomes an item in Review or an issue on the unit.
    - *Overlaps:* Sequences › Simulate already walks a sequence through the graph; `/check` already lists what is missing.

21. **Generate install and commissioning guides.** A step-by-step guide for the tech or engineer on this project: what to mount and where, how to wire and address each controller, the order of the trunk, then start-up and commissioning steps per unit. Built from the graph plus the manufacturer documents in the equipment library, each step citing its source page.
    - *Overlaps:* the equipment library's document slots and its planned Logic and Fixes tabs (handbook §4, item 4); grounded Q&A with page citations.

22. **Paper against reality, for everything else.** Item 19 is the network case. The same loop applies to any difference found on site: a sensor that was not installed, a valve of a different type, a unit serving a different room, a point renamed in the station. The person on site records it, the twin changes, and the difference stays visible as "designed X, found Y" until someone accepts it.
    - *How it fits:* this is the field side of item 18 and the input to item 23. `/compare` (item 17, not built) is the reading side of it.

23. **Generate the as-built documents.** At closeout, print the as-built set from the twin instead of redrawing by hand: points list, network riser, equipment schedules, sequences as commissioned, the list of changes from the design with who made each and why, and the test results from item 20.
    - *Rules it must keep:* files the app generates are outputs, not write-back (`CLAUDE.md` §8). Each sheet says which revision of the twin it was printed from.
    - *Questions for the spec:* Which formats does a closeout package need (PDF, CSV, DWG)? Does the app mark up the original drawings, or print its own sheets? This also answers handbook §4 item 6: projects closed in the platform become their own as-built answer keys.

## Captured 2026-12-06

24. **"Needs your attention": organise it and make the long review easier.** The list of items waiting for a person is long and flat, so a review cycle is slow. Group it by floor, by category and by other useful cuts, and let the user filter it.
    - *Captured only; not specced or started.*
    - *Questions for the spec:* Which groupings matter most after floor and category (system, equipment, document, confidence, kind of question)? Should filters be remembered between visits? What else shortens the cycle: bulk accept for a whole group, keyboard shortcuts, a progress count per group, "next item" that stays in the current group?
    - *Overlaps:* item 2 (Needs you as a tab in the right panel); `/review` (item 17), which lists what is waiting on a selection.

25. **PDF window: click and drag to move the page.** In the PDF window the user cannot click and move the page up, down, left or right today. Add panning by click and drag (a zoomed page should move in all four directions).
    - *Captured only.* Check at the same time: zoom with the wheel or pinch, and arrow keys.

26. **Guided setup: show the building's own header, not the Projects one.** While a building is being built (Projects › Add a building, steps 0 Locate to 7 Review), the sub-bar still reads "Projects · All projects · Add a building · Troop D Crime Lab" with the Projects tagline. The user is already inside a building with its own name, so the bar should look like an opened project's: the building's name on the left (with the same switcher), then the setup steps where an opened project shows Building, Review, Engineering, Deliver, Knowledge.
    - **Done (6 Dec 2026).** A building in the setup draws its own header row (`SetupBuilding.tsx` `SetupBar`): its name with the same switcher an opened project has (`shell/BuildingSwitcher.tsx`: All projects, Add a building, the buildings still in the setup, then the projects), the steps where a project has its groups, then "% built", "Missing" and the building's settings where a project has "Graph trusted" and "Build". Answers to the spec questions: the progress and Missing move up into the row; the way back to All projects is the name's switcher (the rail still works too); Add a building's start screen, before a building has a name, keeps the Projects header. The agent's panel is measured against the new row (`Shell.tsx` watches the main column for a header row that loads later).
    - *Overlaps:* the agent's context for a building in setup (in progress, 6 Dec 2026): both treat a building in setup as the current project.

27. **Bring the other building systems into the graph.** Today the journey covers HVAC and its controls. Add fire and security first, and potentially later power, energy, water and others, so the graph is a complete representation of the building's systems. A major item; captured only, to tackle later.
    - *What it likely touches:* the knowledge model (classes, relations, equipment templates, name-parsing and validation rules per system); the document reading in the guided setup (fire alarm and security drawings, riser diagrams, device schedules, cause-and-effect matrices); the views (tree, graphics, 3D); the scoring, which needs an answer key per system.
    - *Why it matters beyond coverage:* the links between systems are where the value is, for example a fire alarm that shuts down an air handler and closes smoke dampers, a door that reports to both security and HVAC occupancy, a meter that feeds an energy view of the plant.
    - *Questions for the spec:* Which system first, fire or security? Does Brick cover enough of each, or do we extend our own classes (the BA extension) or borrow from another ontology? Which source tools and file types do these trades export? Do we have a real document set with fire and security sheets to develop on (check the dev sets; never tune on `liberty_boe`)?

## Captured 2026-12-11

28. **3D: use GLB models.** Feedback received: the 3D graphics should be GLB. Captured only; not specced or started.
    - *Where we are today:* the 3D views run on three.js (pinned at 0.180, the WebGPU build with a WebGL 2 fallback; `THREE_VERSION` in `src/projectmodel/equipment_view.py`). Every unit is drawn in code, one file per equipment type in `src/projectmodel/app/equipment3d/` (`ahu.js`, `chiller.js`, `vav.js`…). No model files are loaded.
    - *What GLB is:* a file format for 3D models (binary glTF), not a renderer. three.js reads and writes it with its own loader and exporter, so this is a change to where the models come from, not a change of engine.
    - *What it could mean (to settle in the spec):* (a) load GLB models of the real equipment, from the manufacturer or made by us, in place of the code-drawn ones; (b) export our scenes as GLB so other tools, AR and digital-twin platforms can open them; (c) both.
    - *What must survive:* the part-by-part navigation in the equipment library, point anchors on a unit, the simulation and the viewer commands all rely on named parts. A GLB model needs the same part names, or a mapping to them.
    - *Questions for the spec:* Who gave the feedback and which of (a), (b), (c) did they mean? Where do good GLB models of HVAC equipment come from, and under what licence? Do we keep the code-drawn unit as the fallback when a model has no GLB?

29. **Import from BIM, DWG CAD files and IFC.** A building should also be able to start from a BIM model, a DWG drawing or an IFC file, not only from PDFs and tool exports. Captured only.
    - *Where we are today:* these files are refused as unreadable (`UNREADABLE` in `src/projectmodel/fileread.py`: DWG, DXF, RVT, IFC) and the user is told to attach a PDF print. IFC exists only as an output: the plans step writes the floors, rooms and walls it read as an IFC4 file (`src/projectmodel/intake/ifc.py`).
    - *Why it matters:* a model gives floors, rooms, walls and often the equipment with its type and location as data, instead of reading them off a drawing. That removes most of the plans step's known gaps (room outlines, scanned sheets; handbook §4) when a model exists.
    - *Rules it must keep:* each format is a thin adapter into the common raw record; the mapper and the review stay the same (`CLAUDE.md` §3, §8). Facts read from a model carry the file and the element id as their source.
    - *Questions for the spec:* Which first? IFC is open and can be read with open-source tools; DXF too; DWG and Revit (RVT) are closed formats that need a converter or a paid service. When a project has both a model and PDFs, which wins on a conflict? Our own sample is the clinic set, printed from buildingSMART's IFC models (`intake/examples.py`), so its IFC is a ready answer key.
