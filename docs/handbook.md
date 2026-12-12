# Handbook: where things stand and how we work

Written 1 Dec 2026, at a clean point. Every branch was merged, the worktrees and sessions were cleared, and main was
deployed. Read this first when you pick the work up again, whether you're a person or an agent. It doesn't repeat
the other docs. It says what they are for and keeps the things that until now lived only in conversations.

## 1. The intent, in one paragraph

**Graph Builder** turns the documents of a building project into a reviewed **knowledge graph**:
- engineering-tool exports;
- drawings, schedules and sequences;
- submittals and BMS point lists.

Each fact carries:
- its source;
- the method that produced it (`parsed | rule | llm | human`);
- a confidence;
- a status (`proposed | confirmed | rejected`).

From the graph it builds what a controls contractor ships:
- the point schedule and I/O plan;
- the controllers to order;
- a system test report;
- a Niagara package;
- graphics;
- a Brick export.

The knowledge model is the reusable asset and gets better with each project. The graph belongs to one project.
Rules come before models. People decide what a model only proposes.

| Question | Where |
|---|---|
| Goal, words, architecture, rules for agents | `CLAUDE.md` |
| The workflow stage by stage, and AI per stage | `docs/plan-workflow-ai.md` |
| The delivery wave D0–D12 and its decisions | `docs/plan-delivery.md` |
| How the app looks | `docs/design-language.md` (+ screenshots in `docs/design-language/`) |
| How to try each part | `docs/testing-guide.md` |
| Accuracy per job | `docs/accuracy.md`, the Accuracy page |
| Model cost | `docs/model-cost.md` |
| Deploy | `docs/deploy_gcp.md` |
| Specs per feature | `docs/spec-*.md` |
| Open requirements | `docs/backlog.md`, and §4 below |

## 2. What is built (as of 1 Dec 2026, main `339ce45`, live on Cloud Run)

- **Phase 0.** All Phase 0 work is built on Alpha:
  - the golden set and the blind exports;
  - the Haystack adapter, the knowledge model v0 and the mapper;
  - the scoring script, the review screen and the tree view.
- **Waves 1–3 (W0–W12)** built the guided setup on real document sets: plans, schedules, sequences, submittals, BMS binding, calibration, spot checks, graphics, the agent and its tools, and the learning loop. W12 (tool adapters) waits for Niagara and CPO Studio access.
- **Delivery wave (D0–D12, Q1, F1)** is built and merged. D11 (questions over an event log) waits for the twin-state layer. The wave covers:
  - write-back on request only;
  - cost per building;
  - the equipment library;
  - the point schedule and I/O plan;
  - agent actions and voice;
  - the memory layer;
  - the full system test;
  - the 3D and plant views;
  - the Niagara output;
  - change impact;
  - sketches as input (the Sketches page was removed on 2 Dec; `sketch/` and `api/sketches.py` stay, unused);
  - the Outputs hub;
  - the accuracy push to at least 85%;
  - React + FastAPI on GCP.
- **Since the wave:**
  - 3 Dec 2026: the Equipment library is a workspace (`library/README.md` "The library page"): one list of
    entries and controllers that folds to the left, with filters by brand, type, protocol and status; on the right
    the unit's 3D drawing from its own point list, its points, and its documents in the same slots for every item.
    The 3D viewer opens one part at a time from a strip along the bottom (viewer commands `points`, `values`,
    `focus` with `pad`), in the library and on a project's Equipment page. 80 manufacturer links were filed by search, link only (`scripts/library_links.py`);
  - 11 Dec 2026: the voice demo on Alpha (`docs/voice-demo.md`): three use cases in seven spoken lines, one
    story (CH-2's condenser valve stuck partly closed, so AHU-2's zones run warm). A simulated **operating state**
    on the server (`twin_state.py`, `twin_states/alpha.yaml`) that the twin shows and the agent reads
    (`read_values`, `/troubleshoot`'s facts, `diagnose`'s operation step); fault rules on slot roles find the
    cause from the values. The twin's `trace` command draws what a unit feeds or the way from a zone to a
    chiller; `/troubleshoot` draws its walk on the twin. Spoken names resolve ("chiller 2", "air handler 2",
    "zone one two seventy-two"). Alpha's AHU-n zones are on Level n (Level 1 is the lobby). Rehearsal:
    `tests/test_voice_demo.py` (rules) and `scripts/voice_demo.py` (the real agent, typed);
  - 11 Dec 2026: every library item has a realistic picture (68 entries, 23 controllers; `library/README.md`
    "Pictures"). Nano Banana 3 draws it, looking a named model up first; Gemini 4 Argon checks it has no logo or text
    and is the right kind of equipment. Shown in the list, the item's header and project model cards, always marked
    "Illustration, not evidence";
  - 11 Dec 2026: every Equipment library entry has a 3D drawing. Seven families that had none got a
    knowledge-model template (`mapper: false`: the mapper never uses them, Alpha maps the same), anchors and a
    builder in the existing style (parts strip, explode, X-ray, pins on parts, simulated values marked):
    duct water coil (`coil.js`, a booster coil drawn small), venturi air valve and fume hood (`lab.js`: single or
    dual valve from the Phoenix model code; bench hood, canopy hood or snorkel arm from the schedule tag),
    steam humidifier (`humidifier.js`, gas-fired or electric), VFD (`drive.js`), hydronic specialty and water
    treatment (`specialties.js`: tangential air separator, air-and-dirt separator, bladder expansion tank; glycol
    make-up package or pot feeder). The options come from `equipment_view.library_variant`. `render_check.py`
    draws these families from their library entry (`--only <entry id>` for one entry);
  - 11 Dec 2026: the Equipment library reads its documents (`library/coverage.md`). 108 manufacturer PDFs fetched
    by the polite fetcher into `data/library/oem/` (not in git; the bucket copy waits for `library_read.py --upload`),
    so 112 of 120 filed documents are read and open at the cited page; 36 more found by search. Heading rules file a
    manual's wiring pages, troubleshooting chapter and BACnet table into those slots (wiring: 0 to 22 models and 11
    controllers). Point lists for Armstrong 4380 and Carel gaSteam. A **Fixes** tab: 232 alarms and fault-finding
    rows over 14 entries, each citing its page (job `library_fixes`, Opus; bake-off 100% on 65 hand-keyed codes);
    an entry with nothing to read says why;
  - 3 Dec 2026: a new mark (the letter G as a path ending on a node) with a wide wordmark; the
    welcome page as a two-act story the person drives (`overview/pitch.py`); a project's header on one row with the
    scores in one chip, and the twin's filters floating on the 3D view. Prototypes of the logo and the welcome page
    are in `prototypes/` (untracked);
  - 3 Dec 2026, shell polish: every section outside a project starts with the project's one header row (name, pages,
    one line); the rail's names slide out on hover and never stay open; an invited person lands on Overview › The
    idea after setting a password; Why, How and Ontology use The idea's left column (title, lead, tabs); the agent's
    round button is bottom right; the AI edge and the voice wave (`design-language.md`); `>>` on the twin's fold
    tabs; Documentation › Architecture and models (`web/src/docs/architecture.md`, two drawings);
  - UX rounds that restored the original design in React (PRs #73, #89, #90);
  - voice and agent fixes (PR #91):
    - voice fills forms;
    - one male voice ("Charon");
    - the agent reads each project's own sequences;
    - "run a simulation" works;
  - tag rules and units, and the Willow assessment (PR #92);
  - slash commands in the agent chat (`backlog.md` item 17, `docs/slash-commands.md`): `/help`, `/troubleshoot`,
    `/explain`, `/check`, `/review`, editable on the Memory page's Commands tab.
  - UX review fixes (`docs/ux-review.md` §8), batch 1, quick wins: compression and caching, the Overview link, review
    shortcuts with a ticked row, the consent card, the project header, a "not found" page, no white flash in views,
    and plain words (file names, no codes, plurals).
  - UX review fixes, batch 2, project frame and speed: project tabs in five groups on one row, pages that can't work
    on a building say why and where to go, the agent's button in the rail, pages and the palette load on demand, no
    one-second freeze on the twin, the knowledge model loaded once, hover prefetch, no jumping Equipment page.
  - UX review fixes, batch 3, one flow from setup to project: continue an example instead of copying it, progress
  - UX review fixes, batch 4, polish (#101): the 3D views follow the design language and draw lighter (pixel ratio 1.5, the twin slows when idle), labels no longer pile up, Review shows names and an Equipment column, a Settings page and a fuller account menu, ⌘K finds verbs, skeletons and short fades, a theme change keeps the 3D view, accessibility fixes.
  - UX review fixes, batch 5, the agent dock (#102): citation chips show names, a line says what the agent is doing when it goes quiet, typing no longer redraws the answers, one model picker (also on Settings), the building's name as context and one conversation per building, and the panel slides shut.
  - Speed after a deploy (4 Dec 2026): nothing waits on a cold server any more. What is read from a PDF (page words, plan line work) is kept under the file's content, on disk and in the bucket (`intake/derived.py`), so it is read once per file, not once per deploy. At start the server loads, in the background, what the first agent question and the first document view need (`api/main.py` `_warm`). On Postgres a request reuses an open connection and the tables are checked once per process (`db/pg.py`, `db/store.py`). The server's log says `warm: …` for each part at start, and `agent: N s to get ready` when a question waits more than 2 s before the model is called.
    in the lists, Review opens on what needs a look, Finish builds the schedule and every deliverable, Simulate from
    a setup building's sequences, Undo on every decision, decisions shown at once, plan pages read together, Build
    all says how far it is, the place found from a broader search, and the side view follows the step.
  - the welcome tour (`web/src/welcome/`, 4 Dec 2026): a "what's new" layer shown once per release and from the account menu. Five features, each on the app's real views: voice commands on Alpha's twin (real commands and receipts); a setup building's plans from the dropped PDF through parsing, rules, the model and two of its real questions answered on screen (shown only, nothing saved), to its building in 3D and its graph; a setup building's sequences PDF and the sequences read from it, then Alpha's sequence simulated and Alpha's graph with the behaviour layer on; one of Alpha's air handlers turned, pulled apart, cut, run on a scenario, then a VAV it feeds and one real question to the agent about it (the chat is deleted after); and memory, following one real lesson to what the next project starts with. A soft opening chord, with mute. Not shown to headless browsers. In order: floor plans, sequences, equipment, voice, memory, feedback mode, build with us. The last two (added 4 Dec, `WELCOME_VERSION` `2026-12b`) explain the top bar's two buttons. Feedback mode's stage (5 Dec) is one of Alpha's air handlers in its real 3D view with the green edge on, beside the note-taker's panel in the dock's own markup: a spoken remark, its note card, the follow-up, a note pinned to a real point the view flies to, then the sent report (the remarks are an example, nothing is saved). Build with us uses an example, not live data; someone who saw the first tour opens at feedback mode (`ADDED` in `host.tsx`). It plays at 1.5× (`SPEED`), the next feature's stage loads behind the one on screen so the twin and the units open at once, units are shown cut-away, and the review step shows the pointer pressing the answer.
  - asking for early access (4 Dec 2026): `/join` before sign-in (`web/src/auth/Join.tsx`, `api/access.py`), three fields (work email, name, what you would test), a graph behind, "We're still early. Come build with us." The person gets a ticket (`GB-0000`) the page remembers and re-reads, with the admin's question if there is one. The admin sees it on the bell in the top bar and on Admin › Requests (`web/src/pages/admin/`): approve (which is today's Invite: an account and a set-password link to copy and send by hand), ask a question, decline, undo. No email is ever sent. Requests live in Firestore (`accessRequests`), only the token's hash is kept, and the form never says whether an account exists.
  - Feedback (4 Dec 2026, `web/src/feedback/`, `src/projectmodel/feedback.py`, `api/feedback.py`, table `feedback`): one Feedback button in the top bar with a green edge. **Feedback mode** puts a green wave frame around the screen (twice as deep since 4 Dec, with one swell as it comes on), plays a short rising chime, opens with a hello card ("Hey, welcome to feedback mode…"), starts the voice call by itself with the agent saying that welcome aloud after the chime (5 Dec; `hello` in `feedback/state.tsx`, the `[start]` cue in `FeedbackDock.tsx`, prompt `feedback_mode` v2; not after a reload, and with the microphone refused it falls back to typing) and turns the agent dock into a note-taker: the person uses the app and types or says what they see; each note keeps its screen (address, title, selection, what the page showed), Alt + click pins a note to a thing, a file dropped anywhere is attached. **Interview mode** is a full-screen conversation, by voice (Gemini Live) or typed. Since 8 Dec it is free form: the agent says it is here to gather their feedback and that a report comes at the end, the person says what they need, and each point goes Your feedback → Digging in (one or two open invitations to say more) → Check it back (a one- or two-sentence summary they confirm or correct) → Anything else. The header counts the points checked with them. Both end in a report the person edits before sending. `/feedback` holds the person's own feedback with where each point stands, and the admin's inbox (set New / Seen / Planned / Shipped / Won't do per point, reply in the app).
  - “Come build with us” for people who already have access (4 Dec 2026, `web/src/pages/Collaborate.tsx`, `api/collab.py`, table `collab`): `/join` once signed in, also in the account menu. The same screen as asking for access, with a note in place of the email: a couple of lines on how they would help and the ways they tick (a real job, naming rules or templates, an interview, helping build). One offer per person; they can change it or take it back, and they see the team's answer on the page. The admin sees every offer with where it stands (New / Seen / In touch / Not now) and answers in the app: Admin › Build with us, and the “Who offered” tab on the page itself (`web/src/pages/admin/Offers.tsx`). No email. Both screens share the story column and its background, a knowledge graph turning in 3D (`web/src/auth/JoinGraph.tsx`, a 2D canvas with its own projection, still with reduced motion).
  - shell (4 Dec 2026): the agent's panel is a box of its own, outlined with the panels' 4px corners, starting under the header row level with the page's boxes and ending with them (`--head-h`, measured in `Shell.tsx`; the header row's band goes on above it). The top bar's tools, left to right: the admin's bell, Build with us (a link to `/join` with the Agent button's edge, filled while that page is open), Feedback mode (the button's new name), Agent, the theme, the account. Under 1180px wide, Build with us keeps only its icon. A text box of several lines is as tall as its rows (`textarea.input`).
  - floors as drawn, in the graph and the digital twin (6 Dec 2026, `docs/research-floor-plans.md` §12):
    - **In the graph.** Publishing a setup building writes each floor's walls (`Floor.attrs.plan`: wall lines in
      metres from the plan frame's corner, the printed scale, how the floors were lined up, the wall styles and their
      source) and each room's outline (`Room.attrs.outline`: corners in metres, area, how it closed, method, confidence,
      why, sheet and page) and where its number is printed; each unit's room edge says where the plan draws it
      (`at_m`). Floors lined up on their sheets share one frame, so the storeys stack true. Code:
      `floor_geometry.in_metres`, `outline_in_metres`, `merge` (CAD's short wall pieces joined, nothing moved).
    - **On the twin page.** A floor with a plan is drawn from it: the walls stood up as drawn (10 ft, assumed), each
      room's floor its outline, a room that did not close a dashed square at its number, units where the plan draws
      them; no generated core, corridor, furniture or facade (`data.js` `drawnFloor`, `building.js` `drawnRooms`,
      the 2D plan shows the wall lines). A floor without a plan, and Haystack sites like Alpha, keep the generated
      layout. The badge says "Walls and rooms as drawn on the plans" and What is real says what is assumed.
    - **Asked.** A room number whose walls do not close is asked (which nearby unnumbered area it is, or keep it a
      point); so is one that shares its area with another named room (one open area, or a wall is missing). A number
      with no room name inside a named room's area (an airflow, a note) gives the area back to the room.
    - **Fixed.** A floor drawn on several sheets (ITD: demolition, new work, piping) kept the last sheet's rooms,
      which had no outlines: ITD's 27 rooms had none. The first sheet's reading is kept now.
    - **How right** (`scripts/eval_room_outlines.py`, `reports/eval/room_outlines.json`, rules only): on MSU M201,
      M202 and ITD Level 1, 41 of 56 outlines drawn are right (73%), 41 of 62 rooms (66%); wrong ones are mostly two
      rooms as one area, which are now asked. The verdicts (`data/ground_truth/floor_outlines_check.csv`) are by eye,
      by the coding assistant, not yet by a person. On the clinic's exact key: 202 of 257 rooms outlined, 168 overlap
      the model's room by 80% or more, median 0.99.
  - All projects, redrawn (8 Dec 2026, `web/src/pages/Projects.tsx`, `pages/projects/`): one wide card per building,
    two a row, and no separate "In the guided setup" list: a building in the setup is a card of its own, "In setup".
    Each card draws the building's twin (`BuildingPicture.tsx`): its levels stacked as plates, solid when the floor
    comes from the plans and dashed when inferred, with a dot per few pieces of equipment, green when confirmed,
    amber to review, hollow when the twin guessed its place. Beside it the same four lines on every card (the user's
    four metrics, 8 Dec): Setup (documents read; "Done" once published), Graph (share trusted, confirmed and to
    review), Twin (share placed from the documents; "—" when the input has no floors or rooms, as for Alpha) and Live
    (off until the twin-state layer). A faint green "Twin ready" or amber "In review" tag. The footer is one row: the
    actions, the date, the cost as an amount, and the ⋯ menu bottom right. The Projects header has only All projects
    and Add a building (the last opened building's tab is gone). The card's ⋯ menu removes the building (`RemoveBuilding.tsx`, typing its name confirms). The numbers come from
    `GET /api/projects/twins` (`twin_view.summary`, cached until the graph changes). Fixed on the way: the twin
    completeness card no longer misses equipment on a floor the plans state (`completeness.placed_from_facts`).
    A Cards | List switch beside Add a building (8 Dec, option L2 of the canvas) shows the same buildings as a list,
    grouped by stage with what needs work first (In review, In setup, Twin ready): one row each with the name, a
    strip of four steps (Setup → Graph → Twin → Live, amber in Graph for what waits for review), the date, the cost,
    Open twin or Continue setup, and the same ⋯ menu. The choice is remembered per browser (`pm.projects.view`).
    Prototypes: the design canvas linked in the PR. Streamlit's Projects page is unchanged.
  - Add a building is step 0 of the setup (9 Dec 2026, `web/src/pages/setup/SetupHome.tsx`, option H1 of the canvas):
    the same frame as every later step, the building's row with the steps left to right (0 Building … 7 Review), the
    step on the left and **Built so far** on the right. Step 0 holds **Start from** (nothing, an example project, or
    the documents of a building already in the setup), name, type, floor area and **Where it is**: the address is
    looked up (`GET /api/setup/locate`, no building needed) and shown on the map with **Is this the building?**; the
    place confirmed there is sent with `POST /api/setup` (`location`) and saved as the person's (method human). No
    document drop in step 0: each later step asks for its own. A template preloads the steps: `example` (its
    documents on hand go in at once) and `reuse` (another building's uploads are copied), plus `kind` and `area`; a
    step with documents ready shows a document icon in the row, and a step with documents not yet read offers
    **Read it**. The Building and Knowledge graph tabs show the twin's outline and `GraphPreview.tsx` until a step is
    read. Step 0 of a started building is still the place search (renamed Locate → Building).
  - One submittal, many steps (9 Dec 2026, `intake/page_pick.py`, `web/src/pages/setup/PagePicker.tsx`, option A
    of three drawn on the canvas): people upload one large package, not a file per step. A PDF added to a step opens
    on **Pages**, every page as a thumbnail with the step's pages ticked; unsure ones carry **Check** and are listed
    first ("Read it here" / "Leave out"); a badge names the other steps that read or are offered a page. The person
    confirms and only those pages are read (`pdfdoc.only`: the readers walk `pdfdoc.pages(path)`), with the file's
    own page numbers; the pick is saved per step and file with who and when (method human), and a changed pick makes
    the step stale. An empty step offers the building's files from other steps (**Already in this building** → Pick
    pages from it; `POST …/steps/{step}/share`, nothing copied). The file is sorted once, by content hash: the page
    rules (`pages.py`), then the page's own PDF bookmark (sheet number and title, so the trade: an E or P sheet is not
    ticked), the sheet index, the section's bookmark and the pages on both sides; new kinds `flow` (flow diagrams, to
    Schedules) and `controls` (to Submittal, and Check in Sequences); a page can be two kinds (a points list on a
    sequence sheet feeds both). A file added to a step that is mostly that step's document (at most a quarter of its
    pages for other steps or trades) is ticked in full, so a dedicated document reads as before. A step with no pick
    reads every page (the API, the evaluation). **How right** (`scripts/score_page_pick.py`, against the pages the
    example documents were cut from: MSU, ITD and three Missouri sets): recall 100%, precision 85%, and 100% for the
    pages not marked Check.
  - the Documentation area in the left rail (`/docs/<section>`, text in `web/src/docs/*.md`, commands listed live); the API reference moved to `/api/docs`.
  - the Equipment library's **Logic** tab (11 Dec 2026, `equipment_library/logic.py`, `web/src/library/LogicTab.tsx`,
    `GET /api/library/entries/{id}/logic`): every entry whose family has a template shows the typical control logic
    of its family as a wiresheet, bound to the entry's own point list. Inputs on the left are its sensors (or
    "from the system": the schedule, the plant, the boxes an air handler serves), blocks in the middle (PID loops,
    resets, trim and respond, enables, interlocks, staging, alarms, the unit's own control) with their typical values
    inside, outputs on the right are its commands. Each block cites its source and method: Guideline 36-2021 by
    section where G36 has the sequence (§5.6 VAV, §5.16 multiple-zone AHU, §5.18 single-zone rooftop, §5.20 chiller and
    tower, §5.21 boiler and pumps), else our typical sequence (pumps' speed loop, fans, fan coils, unit heaters, split
    systems, heat exchangers, and the drawing-only families below); `rule` from the sequence file, `llm` when a model read the entry's own manual (document
    and page, in `library/entries/<id>/logic.yaml`), `human` when a person changed it (who and when). Options (reheat,
    economizer, a VFD…) are on when the point list has them, off when it has a list without them (a VAV without reheat
    is G36 §5.5, cooling only), and drawn dashed "if fitted" when there is no point list yet; an entry's
    `variant.yaml` wins (the air-cooled Daikin AGZ-F has no condenser water). A point the logic needs that the list
    lacks is "missing", never invented; values are typical (adj), nothing is simulated. The sequences are data, one
    reviewed and cited file per family (`knowledge_model/sequences/`, 18 files), checked on load. Six of the seven
    drawing-only templates (`mapper: false`) got one on 11 Dec 2026: lab valve (flow tracking with an offset, from
    the fume hood's demand or the room's), humidifier (fan-proven enable, space or duct loop, duct high limit), VFD
    (hand/off/auto, safety interlock, speed limits, failure and fault), fume hood (sash times face velocity, setback,
    low face velocity alarm), duct coil (leaving air loop, freeze protection) and glycol make-up (its own fill, low
    tank lockout, losing-water alarm); all `library`, since Guideline 36-2021 covers none of them. A hydronic
    specialty is a passive vessel with no control, so its tab says no sequence is written (`sequences/README.md`).
    The setpoints these sequences read got template slots, 3D anchors and stand-in rows (humidifier space and
    high-limit setpoints; lab valve offset, minimum and maximum flow); Alpha maps the same.
  - the agent reads the building on screen, and takes files (6 Dec 2026):
    - **Scope follows the screen.** Inside a building's guided setup the agent reads that setup (`agent/setup_tools.py`: `setup_overview`, `setup_find`, `setup_item`, `setup_questions` over the intake's facts), not a project. The setup page publishes `building` (the slug), the selected fact and its document (`SetupBuilding.tsx`); `api/agent.py` `Turn` builds the context by rules: the building, its steps, what was found, the selected item and the items the question names by tag (`ef6` = `EF-6` = `EF 6`), each with file, sheet, page and status. The agent says what is only proposed and which step would add what is not known yet. The conversation is filed as `setup:<slug>`, its model calls as `intake:<slug>`. An opened project behaves as before.
    - **Attachments** (`agent/attachments.py`, `POST /api/agent/files`): a paperclip in the dock, drop and paste. PDFs and images go to the model as they are (document and image blocks), tables as their first 200 rows a sheet with the rest by the `read_attachment` tool, text as text. 20 MB a file, 8 files a message, 40 PDF pages sent as drawn. Files are kept under `data/agent_files/<chat>/` (the bucket when set), cited as `[[file:id#p3]]`, sent again on every follow-up turn, deleted with the conversation, and never added to a project.

## 3. How we work

- **One coordinating session, many work sessions.**
  - The coordinator splits the plan into packages. Each package runs in its own session and worktree, and ends in a PR.
  - Every question for the user goes to the coordinator, never inside a work session.
  - Work sessions message the coordinator when they are blocked. They don't merge on their own.
- **Merge rule.** Merge when the full test suite passes and every job stays at or above the 85% accuracy floor. Where there is a recommended option, take it and say so. Ask only for decisions that are truly the user's.
- **Deploy.**
  - Every push to `main` deploys. The Cloud Build trigger `projectmodel-main` runs tests, then the image, then the Cloud Run service `graph-builder` in `us-central1`, with the Firebase email + password login (IAP off since 2 Dec).
  - After a merge, watch the build. Submit a build by hand only if the trigger is broken.
- **Explain in plain words.**
  - The user is the product owner, not a BMS engineer, so keep jargon out of answers. Keep visuals simple.
  - When asked "where are we", give a short visual or table and a time estimate.
- **Models.**
  - Claude means Opus 5.5 only, on Vertex AI in our GCP project. Never a personal Anthropic key.
  - Gemini stays for Live voice (`gemini-3.8-live`) and as the second family in votes.
  - Floor plans, walls and room outlines (4 Dec 2026, `docs/research-floor-plans.md` §9–10): the plans step copies each floor's walls and each room's outline from the PDF's own lines (`intake/floor_model.py`, `floor_geometry.py`), reads the scale, lines the floors up, places a unit in the room its thermostat is inside, and has a model match room numbers drawn outside their room (job `plan_rooms`, Opus). The setup twin draws the walls standing. `GET /api/setup/{slug}/building.ifc` gives the building as IFC4. Dev-set numbers: 83 of 148 room numbers closed by their own walls with rules alone; Troop D all 80 rooms outlined with the model check; units in the right room from the plan alone 28 → 32 of 56. Not built: scanned plans, a model that names drawing styles, door and window objects. Since 6 Dec the outlines and walls are in the knowledge graph and in the published twin (see §2).
  - GPT-6 Astra is a third family for scanned floor plans only (4 Dec 2026), on Vertex's Model Garden. It is in the model list (`astra`) but in no job yet, and the project has no access to the preview yet.
  - No cost limit while calls are billed to GCP, but cost is always logged and shown.
- **Data rules.**
  - Never tune rules or prompts on `liberty_boe`, which is held out. Run it only for headline counts, and don't open its questions, issues or facts.
  - Keep Alpha as the demo set.
  - Data flows from sources into the app. Write back to a source only when the user asks: show the change first, then log it.
- **Separate work.** `docs/video/` is the user's own walkthrough script. Don't commit, edit or merge it into the app.

## 4. Remaining backlog

The items are in rough order of value. None is started.

0. **Sign-up and Feedback, follow-ups** (built 4 Dec, see §2). Still open: try both voice paths with a
   microphone on the deployed app (the typed paths were checked end to end); a note takes about ten seconds to come
   back because a model picks its kind and the follow-up question (make it answer at once and fill those in after);
   real pixel screenshots, if the schematic screen card is not enough (asked for as "exact screens": today a note
   keeps the page's address, its title, what was selected and what the page said it showed, not a picture).
1. **Moat write-up on the Overview** (item 16). It covers our versions of Willow's three moat pieces:
   - entity identification;
   - connectors;
   - the graph engine.

   Settle the word clash with our "skills" first. Feed it from `docs/assessment-willow.md`.
2. **Willow DTDL export**, only when a buyer asks. Also, from the assessment, borrow:
   - assets and documents as first-class nodes;
   - `substance` on feeds;
   - function × kind on the Ontology page;
   - scenario samples.
3. **Hands-free voice call mode.** Built with voice parity (1 Dec): call mode beside push-to-talk, fresh screen notes
   each turn, every control reachable by voice (`voice-and-actions.md`, coverage table). The browser token is settled
   as an engineering fix: a Vertex-only `projectmodel-live` account mints it (`infra/setup_gcp.sh`, `_LIVE_SA`).
   Left: run that IAM step once in the project, with approval; until then the app's own token, cut to the session.
4. **Equipment library, next steps.** Built on 3 Dec: the workspace, the document slots and the part-by-part 3D.
   Built on 11 Dec: a 3D drawing for every family (no entry says "no drawing"); the reader fetches and reads the
   linked manuals, sections fill wiring and service slots, and the Fixes tab (`library/coverage.md`); the Logic tab;
   a checked picture for every item. Left:
   - upload `data/library/oem/` to the bucket (`scripts/library_read.py --upload`, needs a `gcloud auth login`);
     until then the deployed app opens read documents from their source links;
   - a person confirms the filed documents, point lists and fixes (all `proposed`), and the two model codes that
     differ from the manufacturer's (B&G D40V, LG KSUXA421A);
   - the five "model to confirm" entries need their model from a nameplate or submittal before any search
     (American Wheatley's is drawn as a typical tangential air separator until then);
   - Johnson Controls' Metasys guides and PICS are web pages (kept as links) and Price refuses downloads: a person
     attaches the PDFs;
   - the seven new 3D families' Brick classes in `library/families.yaml` are still generic (a lab valve is a
     `Terminal_Unit`); `ba:Venturi_Air_Valve`, `Fume_Hood`, `ba:Hydronic_Specialty` and
     `ba:Water_Treatment_Equipment` now exist to move them to;
   - Logic tab: a reader job that reads the entry's own controls manual into `logic.yaml` blocks (`llm`, page
     cited) now that the manuals are read, and editing on the page (a person's change saved as `human`; today
     `logic.yaml` is written by hand). The drawing-only templates' typical sequences are written (11 Dec: six of
     seven; a hydronic specialty has no control); a person reviews their typical values (offsets, face velocity,
     humidity limits), which are `library` defaults, not an owner's lab or humidity standard;
   - a person looks over the 91 pictures (Argon passed them; none has been checked by a person).
5. **Known gaps** (`testing-guide.md` §4):
   - W6 plans: scanned sheets, zones, and schedules with an unknown layout. Room outlines: a person's pass over `data/ground_truth/floor_outlines_check.csv`; walls that grey existing work leaves open (MSU 152, 160, 163); outlines read from an enlarged detail view are not placed in the building.
   - W6 plans on the four floor-plan-only examples (`research-floor-plans.md` §11). Fixed 5 Dec: room numbers
     like `1C18` are read (clinic: 227 of 263 rooms, was 1), and titles with the floor after the dash are read
     (Troop F: basement, Level 1 and roof). Fixed 6 Dec (`intake/ducts.py`): a unit stands on its own
     drawn symbol, not its tag (clinic VAVs in the right room: 81 of 115, was 49); the duct lines are read and
     grouped into networks, with one question per network for the air handler that feeds it; in the 3D building
     terminal units hang at the ceiling and the ducts run there. Still open: 36 clinic rooms are missed; on the
     real dev sets (Troop D, MSU, ITD) no unit symbols or ducts are found, because their units are not drawn as
     closed shapes and their PDFs keep no duct layer; supply and return cannot be told apart by lines. Troop F's radio shop is a second building and is
     skipped. The clinic's model-made key (`data/ground_truth/clinic/`) scores all of this.
   - W8: the rules find no sequence headings on the real dev sets.
   - W7: 2 wrong auto-binds when the BMS drops objects.
   - W9: 153 Troop D points have no graphic anchor.
   - W10 runs on demand only.
   - W2's export doesn't run on every import.
6. **One package, many steps: follow-ups** (built 9 Dec, see §2). A new revision of a package is not yet matched
   to the old pick by sheet number (it is a new file to pick); pages no rule, bookmark or index can sort stay
   unsorted (no model call yet: `plan_meaning` could sort them); a scanned package has no text, so nothing is ticked.
7. **Open decisions** (`plan-delivery.md` §7):
   - Can we get 2–3 past projects with as-built exports as real answer keys?
   - Who rates the 3D against the five D7 criteria?
   - Niagara files need a Workbench check by a colleague.
8. **Later phases** (`CLAUDE.md` §7):
   - Niagara and CPO Studio adapters with merge on device ID;
   - the twin-state layer, then D11;
   - a live Niagara connector.
9. **Field to closeout** (`backlog.md` items 18–23, captured 5 Dec, not ranked or specced yet). The twin, not the
   PDF, is the source of truth, and the tech or engineer keeps it current from the field:
   - network accuracy: the riser drawn against a network scan (duplicate addresses, moved devices, chain order);
   - generated test plans;
   - generated install and commissioning guides;
   - any other difference between paper and site, kept as "designed X, found Y";
   - as-built documents printed from the twin.

   All of it needs the twin-state layer from item 8.
10. **Review made easier** (`backlog.md` items 24–25, captured 6 Dec, not ranked or specced yet):
   - "Needs your attention" grouped by floor and category, with filters, to shorten the long review cycle;
   - click and drag to move the page in the PDF window, which is not possible today.
11. **Other building systems in the graph** (`backlog.md` item 27, captured 6 Dec, major, not specced yet). Fire and
    security first; potentially power, energy, water and others later, so the graph represents the whole building.
12. **3D models and model imports** (`backlog.md` items 28–29, captured 11 Dec, not specced yet):
    - GLB for the 3D graphics. Today three.js draws every unit in code and loads no model files;
    - start a building from BIM, DWG and IFC files. Today they are refused, and IFC is only an output.

## 5. Decisions worth remembering

| Date | Decision |
|---|---|
| 1 Dec | Voice reaches what a click reaches through one generic layer (press, fill, grid, scroll by the control's own words) plus domain tools, not one tool per button. A voice press runs the click path; every write it sends waits for a spoken or clicked yes (the write gate), so confirmations match clicks without marking each button. |
| 8 Nov | Containment is `hasPart` only, never `feeds`. This caps Alpha feeds recall at 91.5% (23 of 270 ground-truth links are containment). |
| 25 Nov | Two documents agreeing don't confirm a fact on their own. The expert accepts the group in one click. Only a calibrated confidence of 0.9 or more confirms without a person. |
| 25 Nov | No AI cost limit while calls are billed to GCP. Cost is reported per job, per building and per question. |
| 26 Nov | Measuring the readers is part of the review: a blind spot check on 5% of facts that would confirm on their own (at most 5 per kind). There is no separate answer-key page. |
| 28 Nov | Accuracy floor of 85% per job, aiming for 100%. Move to React + FastAPI on GCP: Cloud Run, Cloud SQL, Cloud Storage, IAP, `us-central1`. Still no graph database. Write-back is allowed when the user asks. |
| 28 Nov | Equipment-library evidence comes in this order: schedule, spec basis of design, submittal, BACnet vendor and model, nameplate photo, then a representative model. |
| 29–30 Nov | D7 plant: keep the data. Troop D's air-cooled chillers stay, with no invented cooling tower. Judge the 3D on engineering, not looks. |
| 30 Nov | The app is called **Graph Builder** everywhere the user sees a name. "Project Model" is only the codebase name. |
| 1 Dec | Willow: don't migrate. Stay on Brick + REC. Add a DTDL export when a buyer asks. |
| 1 Dec | Voice: one male voice, "Charon", in `en-US`, set on the server and in the browser. |
| 2 Dec | Login: Firebase email + password replaces IAP, built, and switched on the same day (`PM_AUTH=firebase`, `docs/deploy_gcp.md` "Firebase login"). Only exact `@honeywell.com` / `@buildings.honeywell.com`; invites only, no sign-up, no Google sign-in. No email ever, from the app or Firebase: the admin copies a set-password link (about an hour, renewable with New password link) and sends it by hand. One admin (claim + address, decided on the server), no promote-to-admin. Own tenant `projectmodel` and own Firestore database `projectmodel`, so the project's other Firebase apps are untouched. Our own signed cookie, because the Python Admin SDK can't make session cookies for tenant users. |
| 4 Dec | Floor plans: geometry is copied from the PDF's own lines, models only say what things mean, rules check, a person takes the rest (`docs/research-floor-plans.md`). GPT-6 Astra is added as a third model family for scanned plans, on Vertex so it stays billed to GCP. |
| 2 Dec | Overview: the Architecture and Roadmap pages are removed from both apps (pages, API, agent's page list). `roadmap.py` stays as data for the project progress. The digital twin's floors (left) and detail (right) fold to their own side from tabs on the 3D view's edges, remembered per browser. |
| 2 Dec | Digital twin controls: the toolbar, legend, time bar, weather and tips are quiet glass that brightens on hover, and each can be hidden from one Display menu (or all at once with `H`), remembered per browser. Weather is a square widget (place, temperature, sky, day and time), corners still 4px as the design language says. Season, live weather and high quality moved into the Display menu. |
| 2 Dec | Plant view uses the Equipment layout: the plants are a searchable list on the left, the 3D view on the right, instead of tabs across the top. |
| 2 Dec | The Sketches page is removed (nav, route, the agent's page list and its `propose_from_sketch` tool). The backend (`sketch/`, `api/sketches.py`, the `sketch_read` accuracy job) stays, unused, so it can come back. |
| 2 Dec | Tribal knowledge is captured three ways on one page: drop a document, hold a live voice interview (Gemini Live with the `tribal_interview` prompt: it listens, asks one short question at a time, has no tools), or answer the written questions. A dropped file and an interview transcript are kept as documents (category Tribal knowledge) and read by `knowledge_extract`; nothing is filed until a person ticks it. A ticked note goes on the unit it names in the graph (else on the building); a naming rule becomes a proposal. The app writes one Markdown file per project, `Tribal knowledge - <building>.md`, from the notes and rules, and rewrites it when they change (`tribal_capture.py`). Audio is never kept. |
| 2 Dec | Documents lists everything given while the building was built. A building started from an example shows the whole example set: files the setup read are marked as the example's, the ones not read yet are listed read-only (origin `example`). Files the app writes (origin `generated`) are read-only too. |
| 3 Dec | Equipment library documents: every entry and every controller shows the same document slots, and an empty slot says "missing" instead of hiding. A document is either **read** (fetched, pages cited) or **link only**. A link a search found is filed as `method: llm` only when its host is a site in `manufacturers.yaml`, robots.txt allows it and it opens; nothing is downloaded, and a person confirms it. A person's own link is `method: human` and journaled. Controller links live in `library/controller_documents.yaml`, so the profiles stay as written. |
| 3 Dec | A library entry is drawn without a project: its template's builder, its own point list placed by the same slot rules as a project unit, simulated values marked as such. A point no rule places is listed as "not on the drawing", never pinned to a guessed part. |
| 11 Dec | Library pictures are illustrations, never evidence: they come after every kind of evidence (a nameplate photo included) and decide nothing. No logo, brand or readable text may appear on one (a second model checks; a picture with text is never kept), so it cannot pass for the manufacturer's photograph. A named model is looked up first (web and image search) so the form is right; a stand-in is drawn as a typical unit. They live in git (`library/pictures/`) with their provenance, method `llm`. |
| 3 Dec | The architecture is explained under Documentation (a section of the user guide), not as an Overview page (those were removed on 2 Dec). The rail has no fixed open state and no ⌘\ shortcut. The agent's round button moved from the foot of the rail to the bottom right, where the dock opens, at the user's request (it can sit over a page's corner). |
| 1 Dec | Slash commands: with nothing selected a command asks (buttons, no model call) rather than run on the whole building. `/help` and `/review` answer by rules; the others gather by rules and the model explains. Any signed-in person may propose and approve an edit; approved edits live in the database. |
| 4 Dec | Asking for access never reveals whether an address has an account, never sends email, and approving is the existing Invite. An approval can be undone only until the person sets a password. One request per address: asking again replaces it. |
| 4 Dec | Feedback's model calls (`feedback_note`, `feedback_interview`, `feedback_report`) are logged with their cost like every call but are not in `JOBS`: they write a draft a person edits, there is no answer key to score them against. Each has a rules fallback, so feedback works with the models off. |
| 4 Dec | A feedback note's "screen" is what the page reports about itself (address, title, selection, visible text), drawn as a small schematic card with a link back, not a pixel screenshot. Nothing leaves the browser until the person presses Send on the report. |
| 4 Dec | While feedback mode is on, the agent dock is replaced by the note-taker, so the agent does not answer or listen in; leaving the mode brings it back. The greens (`--fb-*`) mean "this is being noted as feedback" and appear nowhere else. |
| 6 Dec | The BA extension has a `ba:Sequence` class (under `brick:Entity`, so never a point or equipment candidate) and two relations, `ba:appliesTo` (sequence → equipment) and `ba:usesPoint` (sequence → point). Brick 1.4 has no class for control logic. Both loaders now write one `sequence` node per sequence (a new node kind) with `appliesTo` to its equipment and `usesPoint` to its points, next to the control relations between points: the Alpha loader as `document` rows, the guided setup as proposals at 0.85 so a person confirms them. Opening an older database widens the kind check (SQLite rebuild, Postgres constraint swap). |
| 6 Dec | The agent reads one building a turn, chosen by the screen: a building in the guided setup wins over any project (the server decides, whatever the dock sends). In a setup it gets read tools only: no graph tools, no edit proposals, since there is no graph yet. What the context packet carries about that building is built by rules from the same facts the tools return, so the answer may cite it without a tool call. |
| 6 Dec | The agent's context leads with the page on screen. Every question carries what the page is for (`page_about`, from `SCREENS` in `agent/foundations.py`, keyed by the id the page publishes) and the page's own words as the person reads them (`page_reads`, up to 2,400 characters, from `#main`; voice gets 800 in its `[screen]` note). Outside a project the last opened project still gives the agent its tools but comes as `last_opened_project`, marked not on screen, never as `project`. A page that did not publish itself sends only its address and words, never the previous page's title. |
| 6 Dec | A file attached to the chat is conversation material, not a project document: it is stored with the chat and nothing from it enters the graph. To make it part of a building the person adds it in the setup step or Project › Documents, where it is read and waits in Review. The stored conversation keeps a small placeholder per file; the content is put back for each model call, so the chat row stays small and the call log names the files without their bytes. |
| 6 Dec | A building in the guided setup has its own header row, the one an opened project has (backlog item 26): its name with the same switcher (`shell/BuildingSwitcher.tsx`, which now also lists the buildings still in the setup), the steps where a project has its groups, then "% built", "Missing" and its settings. Only Add a building's start screen keeps the Projects header. |
| 6 Dec | The Overview is Workflow (documents → ontology → knowledge graph → agentic use cases, where it opens), The idea, Ontology, Accuracy and Use cases (was Agent tour). Why it matters and How it works were removed as no longer relevant. Every Overview page uses the same title type (`story_html.LAY`). Ontology keeps its left column; Workflow has the title and lead on a top row and the four boxes across the full width below, each with its progress bar along its bottom (7 Dec). The app's own address (`/`) always opens on Workflow (7 Dec; it was All projects). |
| 8 Dec | A building is removed from its card on All projects, not only from inside it. Removing a built building deletes its graph and twin and keeps the source files (`DELETE /api/projects/{site}`); removing one in the setup deletes the setup and its documents (`DELETE /api/setup/{slug}`). Both ask for the building's name typed in, and the dialog says which of the two it is. A setup that was published stays when its project is removed, so it shows again as "In setup" and can publish again. |
| 8 Dec | Add a building is one screen, a wizard with the steps on the left, after the user's reference. Starting fresh is the default; a template (an example, or another building's documents) preloads the steps and is chosen beside them, not in a separate section. Reused documents are copied, not linked, so removing either building leaves the other whole. Files of an example that need a download are not preloaded; their step still offers them. |
| 9 Dec | Add a building is step 0 of the setup, not a page of its own: the steps run left to right in the building's row from the start, as on every later step (the user rejected a vertical timeline for being a second way to show the same steps). The address is confirmed on the map in step 0, before the building exists, and documents are added only in the steps that read them. Option H1 of three drawn on the canvas. |
| 8 Dec | All projects has a list view next to the cards. Of three drawn (a sortable table, a pipeline grouped by stage, slim cards with rings) the user chose the pipeline: the list is for seeing which buildings need work, so it groups by stage rather than sorting by column. Cards stay the default. |
| 8 Dec | A project card's twin share is the completeness card's "Twin from facts": equipment in a room or on a floor the documents state. A twin laid out from names (no floors or rooms in the input) shows "—", not a red 0%, as completeness does. "Twin ready" needs both 90% trusted and 90% placed from facts. |
| 9 Dec | A step reads only the pages a person confirmed, from any file in the building: the package is uploaded once and each step picks its pages (option A, the page grid, of three drawn on the canvas; the user chose it over a strip of ranges and a sort-once board). The app ticks the step's pages and marks the unsure ones; it never reads a pick on its own. The pick is a human fact like any answer (who, when), facts keep the file's own page numbers, and a step without a pick still reads every page so the API, the evaluation and the tests are unchanged. A shared file is one stored upload, not a copy; removing it from one step keeps it for the others. |
| 8 Dec | The feedback interview no longer asks about the person (role, work, when or how they used the app): testers found those questions took them out of giving feedback. It opens by saying it is here to gather feedback, lets them talk, invites more rather than closing with "Got it", and plays each point back for a yes before asking for the next (`feedback_interview` v2, `feedback_next` v2; rules fallback: two open digs, a playback in their words, then "What else?"). A plain "no" ends it only as the answer to "What else?". |
| 11 Dec | The library downloads manufacturers' public documents to read them (the user asked for a complete library): only from sites in `manufacturers.yaml`, robots.txt obeyed, a wait between requests, a generic user agent. The PDFs stay out of git, in `data/library/oem/` and the bucket (restored lazily, not at start-up). A brand's literature on its owner's site counts as its own site (Phoenix Controls on honeywell.com); a distributor's copy does not. Slots inside a read manual are found by heading rules, never by a model. Fixes: rules pick the pages, the model reads only those, every row cites its page, a person confirms. |
| 11 Dec | Operating values exist only as a **simulated demo state** per site (`twin_states/<site>.yaml`), on the server, so the twin and the agent show the same numbers; every screen and answer says "simulated". A project without a state file has no values: the agent still says the graph holds none. Faults are found by rules on template slot roles (zone warm with its box wide open, coil at full, chiller off setpoint, condenser warming over 14 °F, an isolation valve commanded open and not proven open); the state file gives values, never the cause. When every AHU name ends in its own number, AHU-n's zones are on Level n. |
| 12 Dec | The Streamlit app is removed from the code (pages, helpers, their page tests, the `streamlit` dependency): every page had moved to React and the live app on Cloud Run never ran it. The viewers and their HTML stay in `src/projectmodel/app/`, served by the API. The local secrets file keeps its name, `.streamlit/secrets.toml`, so existing setups still work. The old Streamlit Community Cloud site is turned off by hand on share.streamlit.io. |

## 6. Lessons learned

These are mistakes we made once and shouldn't repeat.

- **Design drift.** The React move (F1) shipped a light-first look with big radii, shadows and a new blue, because the brief didn't mention the design language. Every brief for UI work must point to `docs/design-language.md`. Check every UI change in dark and light, in the browser. When a colour token changes, change its copy too: `tokens.css` and `COLORS` in `story_html.py` (the Streamlit side went with the Streamlit app, 12 Dec).
- **Briefs carry the rules.** A work session knows only its brief. Every brief must say:
  - the held-out rule;
  - the design language;
  - "questions go to the coordinator";
  - where to stop: don't merge, message the coordinator.
- **Agents in parallel can collide.** One subagent once wrote into another agent's worktree. Give each session its own worktree and its own files. Two writers never touch the same file.
- **Don't archive a session with uncommitted work.** Archiving cleans its worktree, and with it any uncommitted files and local databases.
- **Claude thinking blocks.** Their signatures are bound to the system prompt and tools, so drop the thinking of earlier, answered turns before resending (`ai/providers.py` `_clean`). Otherwise Vertex returns "Invalid signature in thinking block".
- **zsh.** In zsh, `$P:u` uppercases `$P`, so write `${P}:us-central1`. Also, `grep --include` behaves differently in zsh, so use plain recursive grep.
- **Vite from the preview tool** can fail with `EPERM getcwd`. Build `web/dist` and serve it from the API instead.
- **Counts in reports.** Recount before writing a number into an assessment. Once we wrote "8 drop, 6 silent", and the real count was 9 and 7.
- **Synthetic keys flatter.** Alpha repeats one VAV typical 138 times, and W7's scenarios are renamings of Troop D. Treat numbers from these as optimistic. Real answer keys from past projects are the fix (§4.7).
- **Trimming bundles can break voice silently.** UX batch 2 dropped AG Grid's `ClientSideRowModelApiModule` to save bytes; clicks still worked, but voice could no longer select rows. `tests/test_voice_controls.py` now selects rows in the built app, so it fails if the module goes again.
- **Deploys can be late or flaky.** A merge's push trigger once fired minutes late, and two builds failed fetching `ghcr.io/astral-sh/uv` (a network error, not code). After a merge, check that a build exists for the merge commit; if not, run `gcloud builds triggers run projectmodel-main --branch=main`, and re-run a build that failed on a download.
- **A second Vite in the same folder is refused.** Another session's dev server holds Vite's lock. Give the preview its own port and `--bypass-lock` (`lib-web` in `.claude/launch.json`), with its own API port.
- **A new viewer command needs three places.** `equipment3d.html`, `docs/viewer-commands.md`, and either `VIEWER_COMMANDS_COVERED` or the read-only set in `tests/test_agent_actions.py`; the test fails otherwise.
- **A new button needs a spoken name and a row in the voice table.** After adding controls, run `scripts/voice_coverage.py` (it rewrites the table in `docs/voice-and-actions.md`); a clickable cell or row must be a real button or carry a role and a name. `tests/test_voice_controls.py` fails otherwise, and only the full suite runs it.
- **File names that differ only in case break the build.** `requests.ts` beside `Requests.tsx` compiles on macOS until one file imports each; TypeScript then refuses. Name them apart (`accessRequests.ts`).
- **Trying the login locally.** `auth-emulator` and `login-api` in `.claude/launch.json` run the Firebase Auth emulator and the API against it (`docs/deploy_gcp.md`, Local runs). The emulator makes a new tenant id each start: put it in `login-api`. The admin claim is set with `accounts:update`, not at sign-up.
- **Worktrees need their own setup.** A new worktree has no `data/kg.sqlite`, no untracked `data/raw/` sets and no `web/node_modules`. Copy the database, link only the dev sets (never `liberty_boe`), and run `npm ci` before building.
- **A fallback to "the last opened project" answers about the wrong building.** The dock sent the last opened project whenever a page published none, so in a new building's setup "what is this EF-6" was answered from Troop D, with its fans listed. A page that is about a building must say which one (`building` or `project` in `usePublishScreen`), and the server picks the scope from that, never from what was open before. When the agent finds nothing it names the building it searched.

- **A page the agent has no words for is a page it can't explain.** On `/join`, "what is this" got a summary of the last opened project and "Come build with us isn't one of the pages I have a description for" (6 Dec 2026). The page list the agent knew was checked only against the Streamlit pages, the typed chat sent only the page's title, the dock passed the last opened project as if it were on screen, and Feedback never published a screen at all. `tests/test_foundations.py` now fails when a route's page doesn't publish its screen or publishes an id with no description: a new page needs a line in `PAGES` and its id in `SCREENS`.

- **A deploy empties every in-memory cache.** `lru_cache` holds nothing on a fresh instance, and Cloud Run's CPU is 5 to 8 times slower than a laptop's. On 4 Dec 2026, a day with six deploys, the first look at a plan PDF took 41 s and the first agent question waited 40 to 50 s before the model was called (the model itself answered in 7 to 11 s). Locally the same work took 2 to 6 s, so nobody saw it. Anything that takes more than a second to work out from a file goes through `intake/derived.py`; anything a first request needs is loaded in `_warm`. To find where time goes on the live app, compare the request's latency in the Cloud Run log with the model's `latency_s` in `llm_calls`: the gap is ours.

- **Sorting a whole package with the readers' word reader is too slow.** pdfplumber takes 0.4 to 1.7 s a drawing page (MSU's 78 pages: 5 minutes cold, so half an hour on Cloud Run). The page sort reads words with PDFium instead (`pdfdoc.quick_words`, about 0.02 s a page, same picks on every example set); the readers keep pdfplumber for the pages they read.
- **A PDF's bookmarks are the best page signal.** Drawing sets carry one bookmark per sheet ("M5.0 - MECHANICAL SCHEDULES") even where the page's own text has no sheet number. Without them the pick ticked electrical plans and panel schedules (precision 57%); with them, 85%.
- **Read every row of a long table, page by page.** Asked for Carel's BACnet table in one call (4 pages, about 226
  objects), Opus returned 40 rows and no error. A point table of more than 60 objects is now read one page per call
  (`seek._batches`): 218 rows. Count the objects on the pages and compare with what came back.
- **Manufacturers spell objects many ways.** Armstrong writes `av:100`, Carel `AnalogValue 3`: the rules that find
  point-table pages missed both until they matched case and the long names. A heading rule tuned on equipment
  manuals missed controller guides ("Wiring", "FCBusTerminalBlockWiring" with the spaces lost). Check rules on a new
  maker's pages before trusting an empty result.
- **A re-run must keep what a person needs to check.** Reading a document replaced the note it was filed with ("the
  schedule writes D40V; B&G writes D-40") by a generic line; the notes were restored and `read_note` now keeps them.

## 7. Where things live

| What | Where |
|---|---|
| Code | GitHub `juanmartinpicardi-lgtm/bms-ontology-graph-twin`, branch `main` |
| Live app | Cloud Run `graph-builder`, `us-central1`, project `juan-martin-468414`, Firebase email + password login, IAP off (`docs/deploy_gcp.md`, "Firebase login") |
| Database and files | Cloud SQL `projectmodel-db`; bucket `juan-martin-468414-projectmodel-files` (`intake/`, `outputs/`) |
| Raw document sets not in git | `data/raw/{msu_mbb,itd_d1_lab,troop_d,liberty_boe}` on the laptop, backed up to `gs://juan-martin-468414-projectmodel-files/backups/data-raw/` (checksums verified 1 Dec 2026). Restore with `gcloud storage rsync --recursive gs://…/backups/data-raw/<set> data/raw/<set>` |
| Build and deploy | `infra/cloudbuild.yaml`; trigger `projectmodel-main`; GitHub connection `graph-builder-github` |
| Knowledge model | `knowledge_model/` (classes, templates, name rules, shapes, units, I/O plan, typical sequences) |
| Memory and skills | `knowledge/memory/`, `knowledge/skills/` |
| Slash commands | `knowledge/commands/` (defaults); approved edits in the database (`command_versions`); `docs/slash-commands.md` |
| Contractor conventions | `conventions/` |
