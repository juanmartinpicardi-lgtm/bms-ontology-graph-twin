# Agent actions and voice commands (D4)

What `docs/plan-delivery.md` §6.3 asked for, as built. The agent (typed or spoken) drives the screen with receipts
and Undo, proposes edits that wait for a person, and takes voice in two ways: push-to-talk and a hands-free call. Since Dec 2026 voice reaches every control a click
reaches (**Voice parity**, below): the coverage table at the end lists each control, how voice drove it before and
how it drives it now.

## Screen actions (D4a)

Tools: `navigate`, `show_floor`, `select`, `highlight`, `focus`, `set_view`, `open_document` (and `undo`). Defined
once in `src/projectmodel/agent/actions.py`; both the text agent (Claude Opus 5.5) and the voice model
(`gemini-3.8-live`) get them.

- **Where they run.** In the browser: `web/src/dock/actions.ts` runs each one with React routing (no page reload)
  and the viewers' postMessage command API (`docs/viewer-commands.md`). The text agent's calls reach the browser as
  `ui` events on its stream; the voice model's calls run in the browser directly, with no server hop.
- **Receipts and Undo.** Each action shows a receipt line in the dock ("Showed Level 2 · 0.5 s after you spoke") with
  an Undo button: back to the page, floor, selection and view state from before.
- **`set_view`** covers 3D/2D, explode, X-ray, section, covers off (cutaway), labels, flow, tags, quality, camera
  presets, play/pause, speed, scenario, time of day and system tests (play one by name, move to a step, stop) on the
  3D unit view and the plant view, and floors, styles, overlays and layers on
  the digital twin. With a `target` ("explode the AHU") it opens that unit first.
- **Every control has a voice command.** `COVERAGE` in `agent/actions.py` maps the viewers' commands and the pages'
  main controls to the domain tool that drives them (`tests/test_agent_actions.py` checks it against the viewers'
  command lists and the twin's buttons). Every other control is reached by the generic layer (Voice parity, below),
  and `tests/test_voice_controls.py` fails when a control has no name a person could say.
- **The digital twin** now takes viewer commands too (`show_floor`, `select`, `focus`, `highlight`, `set_view`): a
  separate small commit, documented in `docs/viewer-commands.md`.

- **`simulate`** runs a sequence of operation on the graph, step by step: it opens Sequences in Simulate on the
  sequence for the unit or sequence named (`of`: "VAV 1-2-81" gives VAV zone control; empty: the one on screen) and
  plays it. `stop` pauses, `step` goes to a step. The sequences viewer's `play`, `pause` and `seek` commands drive it
  (docs/viewer-commands.md), and the result lists what each step says, so the agent can tell the person what they
  are watching. On a unit's 3D view, `set_view play` still runs that view's simulated values.
- **`fill_form`** types dictated values into the fields of the page on screen ("let's add a new building, the name
  is Lakeside Clinic, the address is 12 Main Street": navigate to Add a building, then both fields in one call). A
  field is found by its label or hint; a choice list takes one of its options, a check box `on`/`off`. It only types;
  it presses a button (`press`) only when the person asks, and that press waits for a yes like any other write. When
  a field is not found, the result lists the page's fields.

## Project facts, not textbook answers

`read_sequence` reads the project's own sequences document (`data/documents/<site>/sequences.yaml`, what the
Sequences page shows) as well as the sequences a guided setup read from the documents. For a unit it returns the
sequence written for it, or the one written for its class ("applies to every VAV; written on VAV 1-2-81"), with the
text, intended values, loops, what the graph is missing for that unit and the simulation's steps. The voice model has
`read_sequence` too, and both prompts tell the agent to answer from it, never from how such units usually work.

## One voice

Every voice session asks Live for the same prebuilt voice, `Charon` (low, calm, male; `ai/models.py` `LIVE_VOICE`,
`PM_LIVE_VOICE` to change it), in `en-US`, in calls and in push-to-talk. Without it Live picked a voice itself and it
changed between sessions. The agent tour's read-aloud uses the browser's own speech, so it picks one male English
voice there and keeps it.

## Edit proposals (D4b)

Tools: `propose_add`, `propose_remove`, `propose_swap_model`, `propose_move_point`, `propose_rename`,
`propose_add_point`, and `decide_proposal`. Server side in `src/projectmodel/proposals.py`.

- A proposal is a row in `edit_proposals` (status `proposed`, method `llm`, a confidence, who and what proposed it,
  the operations it would apply). Nothing in the graph changes.
- It shows as a **Confirm card** in the dock and in a panel at the top of **Review**. Confirm (a click, or a clear
  spoken or typed "yes") applies the operations as `method=human`, `source=review`, with `attrs.review` naming the
  proposal and how it was confirmed. A "yes" must be a clear yes (`is_yes`): "yes", "confirm", "go ahead"…, never
  "yes but" or "maybe".
- Names are resolved from the person's words ("the chillers" → CH-1, CH-2, CH-3; "the chilled water loop" → the
  chilled water plant). "All" on its own never means every node: the agent is asked which ones. Ambiguous names come
  back with candidates and the agent asks.
- **Swaps check the D2 equipment library.** A known make and model links the entry (confidence 0.8); an unknown one
  (Carrier 30XV today) is proposed at 0.5 and, once confirmed, files a `proposed` library entry for a person to
  approve, where `library_seek` can read its documents. A swap keeps only the units of the library model's class.
- Every proposal and decision is a D5 journal episode (`kind=edit`, action propose / confirm / reject), once the
  person agreed to be recorded. A confirm is a signed edit by class (`proposals.rule_of`: "chillers here are Carrier
  30XV", "VAVs get a zone humidity sensor"), so the same edit confirmed twice in a project shows D5's "Save this as a
  rule?" line on the card, in the dock and in Review.
- A point a person adds this way has no export record: scoring, the learning loop and the KM explorer skip it.

## Voice

- **Push-to-talk** (the mic button: hold, speak, release) and **call mode** (the phone button: hands-free, Live's own
  voice activity detection, 300 ms of silence ends a turn). Both use the same `LiveSession` (`web/src/dock/live.ts`).
- **The browser talks to Gemini Live directly** over a WebSocket to Vertex AI, so audio never passes through our
  server. `GET /api/agent/live` mints the token: with `PM_LIVE_TOKEN_SA` set, an access token of a service account
  that can only call Vertex AI, for `PM_LIVE_TOKEN_TTL_S` (900 s); without it (local development) the server's own
  credentials' token, which lives at most an hour. Region `us` (multi-region), `us-central1` as the fallback.
- **Fast commands stay on the voice model**: it calls the screen tools itself. Anything that needs reasoning goes to
  Claude Opus 5.5 through `ask_expert`, whose answer shows in the dock and is read out.
- **A spoken yes** confirms the proposal on screen; the card says "Confirmed by voice" with the words heard, and the
  transcript shows both turns.
- **Logged like every model call**: each session goes to `llm_calls` (job `agent_voice_live`) with what was heard,
  what was said, the tools, tokens, cost and the latency of each turn; the transcript (never the audio) goes to the
  person's journal.

## Latency and the test harness

`scripts/voice_harness.py` speaks the done-when commands to the real Live API through the real dock in headless
Chrome: once as synthesized speech (macOS `say`, fed in real time, so Live's voice activity detection hears the end)
and once as typed words (the Live API's text input). It runs the API on a copy of the database and of the library,
checks each command's effect (the page, the receipt, the proposal waiting in Review, the spoken yes confirming it),
and writes `reports/voice/voice_harness.md` and `.json`.

Latency is the dock's own number: from the end of speech (the last loud audio chunk sent, or the moment the words
were typed) to the moment the screen action finished.

Last run (30 Nov 2026, D4 speed: warm 3D unit viewers, after merging D7 realism round 3; Alpha names + folders,
`gemini-3.8-live` in `us`, 46 commands, `--repeat 3`, $0.041 for 2 sessions):

- **Latency, end of speech to screen change** (38 screen commands), before and after warm viewers, same command:

  | | n | p50 before | p95 before | p50 after | p95 after | within 2 s after |
  |---|---|---|---|---|---|---|
  | all | 38 | 1.03 s | 2.15 s | 0.98 s | 1.36 s | 38 |
  | spoken | 19 | 1.10 s | 2.36 s | 1.14 s | 1.40 s | 19 |
  | typed | 19 | 0.57 s | 1.64 s | 0.59 s | 1.31 s | 19 |
  | the voice model's part | 38 | 0.73 s | 1.10 s | 0.82 s | 1.20 s | 38 |

  "Before" is the same harness on the code just before this change, the same afternoon (the run of record earlier
  that day had p50 0.99 s, p95 2.62 s).
- **"explode the AHU" from the twin**: 0.74 to 1.53 s after (8 runs; 0.24 to 0.65 s of screen work), against 1.38 to
  3.91 s before (0.79 to 2.95 s of screen work). The unit's viewer is no longer loaded when the command comes: the
  twin loads the likely units in hidden, paused viewers while the browser is idle, and the Equipments page keeps its
  viewer when it closes (`web/src/viewer3d/pool.ts`, docs/viewer-commands.md). Its server-side name index is built
  then too, so the first `resolve` does not cost up to 1 s.
- **45 of 46 did what they should**: once, the spoken "swap the chillers for Carrier 30XV" got a spoken offer but no
  `propose_swap_model` call, so nothing waited in Review (a model turn, not the screen; the typed one worked).
  Before this change the same afternoon: 46 of 46.
- Two other runs of the same build before the merge: p95 1.74 s (one "explode" took 7.7 s, cause not pinned down; it
  came right after the two confirmed edits, when the server rebuilds its indexes) and p95 1.55 s (32 screen commands:
  three times the model asked "which AHU?" instead of acting). A unit the twin did not guess still loads from cold,
  about 1 to 3 s.
- **Plant view frame rate** (headless Chrome, a loaded machine, 3 rounds of 15 s): 53.1 fps mean and 59.8 steady
  before; 51.5 and 57.3 with nothing warm; 51.4 and 59.1 with two warm viewers waiting. Within the noise: a waiting
  viewer draws nothing.
- `window.pmVoice.act(tool, args)` runs one screen action as the voice model would, without a call, to time the
  screen part alone (`tests/test_viewer_pool.py`, PM_HEADLESS=1, checks a warm "explode" under 1 s).

## Voice parity (Dec 2026)

The goal: anything a person does with clicks and typing, they can do by speaking. Built in
`web/src/dock/screen.ts` (the generic layer), `web/src/dock/actions.ts` (the tools), `web/src/dock/live.ts` (the
call) and `web/src/api/client.ts` (the write gate).

### What the voice model sees

Before each turn the call sends a short note, `[screen] {…}`, as text input (`realtimeInput.text`): the route and
page, the project, the guided-setup step, the open tab or dialog, the selection and focus, the floor, the document
open beside the page, the fields with their values, up to 45 controls by name (`[on]` switched on, `[greyed]` cannot
be pressed now with the reason, `{dialog}` in an open dialog, `@near` the row or card it sits in), the tables with
their row count, filter, sort and first rows, the 3D view's state, and the write waiting for a yes. It goes when the
person starts speaking (the first loud audio, or push-to-talk's start) and only when it changed since the last one,
so a quiet page costs nothing. It is not `clientContent`, which closes a Live session mid-call; Live reads text input
as context for the next turn. `read_screen` returns the same picture with every control, when the note is not enough.

### Acting on anything

- **Domain tools** where a page has a clear verb: `review` (select items on Review by kind, words, "first five" or
  "all shown", then Accept, Reject, Fix class, or accept everything the readers agree on), `set_class` (one point's
  class), `export_output` (download, zip or open a deliverable), `example_project` (Add a building from an example),
  `setup_step` (next, back, a step by name), `use_document` (the example's document for a setup step, instead of a
  file from the computer), `simulate`, `set_view` and the others above.
- **The generic layer** for every other control: `press` finds a control by the words on it, its aria-label, title,
  `data-voice` hook or the row or card it sits in (`near`, `nth` for the second of several), and clicks it;
  `fill_form` types into fields, picks options and ticks boxes; `grid` filters, sorts, selects and opens rows in the
  data grids (Review, Point schedule, Data tables), through AG Grid's own API; `scroll` moves the page or a panel;
  `press` with `key` sends a key ("Escape", "ctrl+k"). Each answers with a receipt, and with Undo where the click path
  has one (the view, the page, the selection; a data edit through the page's own Undo button).
- **Hooks.** A control is found by what a person would call it. Where the visible words are not enough the source
  says it: `data-voice="…"` names a control, `data-voice-via="…"` says how voice reaches an element that is not a
  control or is driven another way (the agent panel's resize edge: `set_view dock_width`; the sketch canvas: say the
  units instead), `data-voice-row` lists a clickable table row by its first cell.

### Asking when unclear

"Open the chiller" when there are three: the resolver answers `ambiguous` (the name fits several and the person
said one), the tool returns `ask` with the choices, nothing changes on screen, and the agent asks "Which one: CH-1,
CH-2 or CH-3?". The answer ("the second one", "CH-2", "any") goes back to the same tool. The same for two controls
with the same words on a page. The agent never picks one silently. "The chillers" (plural) means all of them.

### Confirmations: the same as a click

A voice press runs the click path, and the click path decides what needs a yes. Every write the press would send to
the server (any request that is not a read, outside the agent's own and the journal's) is held by the write gate in
`api/client.ts`, and a `window.confirm` the page would show is answered "wait". The receipt says "waits for your
yes", the dock shows a **Waits for your yes** card with Confirm and Cancel (and a chip beside the agent button when
the dock is closed), and the voice model is told to say what it will do and ask. Only a clear spoken yes (the same
`is_yes` as proposals, checked in the browser against the words heard) or a click on Confirm sends the held writes;
"no", anything else, or two minutes without an answer drops them. A real click or key by the person closes the
gate's window at once, so a person's own clicks are never held. Data edits through the agent keep propose → confirm
(D4b), and write-back to a source tool still happens only when the person asks for it (CLAUDE.md §8).

### Chains and progress

"Open review, filter on VAV and accept the first five" is three or four tool calls in one turn. Each shows a running
receipt ("Selecting the items…") that turns into its result, and a "Step 2 · …" chip shows beside the agent button
when the dock is closed. The prompt keeps replies short: one sentence after an action, two to four for an answer.

### Calls that last

A call keeps going past Live's session limits: the setup asks for context-window compression and session resumption,
and on `goAway` or a dropped socket in call mode the dock fetches a fresh token and resumes the same conversation
with the last handle. `screen_notes` and `reconnects` are logged with the session.

### The browser token (handbook §4 item 4)

Settled as an engineering fix, not a product question: the voice token reaching the browser must not be the app's
own credentials, which can read the database secret and the bucket. `infra/setup_gcp.sh` makes a third service
account, `projectmodel-live`, with only `roles/aiplatform.user`, lets the app's account mint tokens for it
(`roles/iam.serviceAccountTokenCreator` on that one account) and passes it to the deploy as `_LIVE_SA`;
`infra/cloudbuild.yaml` sets `PM_LIVE_TOKEN_SA` from it. With `_LIVE_SA` empty nothing changes (the app's own token,
cut to the session, as before). The token lives 15 minutes (`PM_LIVE_TOKEN_TTL_S`), and a long call resumes on a new
one. Creating the account is a change to the project's IAM, so it runs once by hand, with approval.

### Commands by voice

"Troubleshoot this", "check AHU-2", "explain this", "what waits for review here", "what can you do": the voice model
calls `run_command` with the command and the person's words for the item (and the symptom). The dock runs it as if
`/troubleshoot …` had been typed: the same entry point (`POST /api/agent/command`, `agent/commands.py`), the same
selection rules, the same answer in the chat, recorded the same way in `command_runs`. A command that asks which item
answers with its question, and the voice model asks the person.

### Tests

- `tests/test_voice_controls.py`: the voice model has `run_command` beside `ask_expert`; from the source, every clickable element has a name a person could say
  (`projectmodel.agent.controls`), the coverage table lists every control, and the browser runs every screen tool the
  model is given; on the live pages (PM_HEADLESS=1), each of 37 routes (every page and every guided-setup step) is
  opened in headless Chrome and every element React gave a click handler must be a control the voice layer finds by
  name, or say why not. A new control without a name fails it.
- `scripts/voice_harness.py --suite parity --mode both`: 44 utterances across the pages against the real Live API,
  spoken (`--mode audio`) and typed (`--mode text`), each pass on a fresh copy of the database and the guided-setup
  folder. They include questions back ("explode the AHU", "show me the exhaust fan"), writes held for a yes (accept
  items, add a note and cancel it, build and download the point list, start an example building, use the example's
  plans), and things the project does not have, where the agent must say so in one sentence and offer what exists.
  A download counts only when the file lands in the pass's download folder. Going to a page counts by the page it
  ends on, whether the model called `navigate` or pressed the page's tab. Pass rate and latency go to
  `reports/voice/voice_parity.md`.

### First run (1 Dec 2026)

Spoken (macOS `say`, fed in real time) to `gemini-3.8-live` in `us`, Alpha names + folders, one call of 38
utterances, $0.11 (`reports/voice/voice_parity.md`):

- **33 of 38 did what they should (87%).** The call got 31 `[screen]` notes and never dropped.
- **Latency, end of speech to screen change** (26 screen commands): p50 1.23 s, p95 2.73 s, 23 within 2 s. The
  model's part alone: p50 1.15 s, p95 2.13 s. Slower than the D4 screen commands (p50 0.98 s), because these turns
  carry the screen note and many more tools. The slowest, 8.2 s, was "filter on discharge air temperature" on a Point
  schedule that has no table yet in this copy: the agent tried 15 calls before it went to Data tables.
- **Held for a yes**: "accept them" (3 review items), "add a note" (cancelled with "no, cancel that": nothing saved)
  and "start the Troop D example" each waited and went through only on the spoken yes.
- **Asked when unclear**: "explode the AHU" asked "which AHU?" and "AHU 2" then exploded it.
- **The 5 misses, and what changed after the run:**
  - "show me the exhaust fan": the model looked the fans up itself and showed EF-4 instead of asking. The voice
    prompt now says to pass the person's words to screen tools (the app asks when several fit) and never pick.
  - "download the point list": this copy has no point schedule deliverable and nothing built; `export_output` now
    lists the deliverables and which are built, and says a build waits for a yes.
  - "go to the floor plans step", "use the example's floor plans" and the "yes please" after them: the steps of a
    building just started were still loading. `setup_step` and `use_document` now wait for them (up to 6 s); the same
    chain run through `window.pmVoice.act` holds and confirms as it should.
- **Found in the live check after the run**: in a one-turn chain ("select the first three and accept them") the
  Accept press came before the page took the selection and did nothing, while the receipt said done. `review` now
  waits for the page's own "3 selected" and fails out loud when no write was sent.

### Rerun and fixes (2 Dec 2026)

The rerun on main after PR 96 (`reports/voice/rerun-2026-12-02/`): spoken 35 of 38, typed 29 of 38. What it found,
and what changed:

- **Typed writes went through without a yes, or never happened.** "Add a note: …" typed the note and said it was
  added, but nothing pressed the save button, so nothing waited for a yes and nothing was saved. Now `fill_form` says
  `saved: false` and names the button that saves (`save_with`, e.g. "Add the note"), and the dock tells the model to
  press it in the same turn; that press is held for the yes like a click. A press that only opens a form ("Add a
  note") says it sent nothing and lists the fields that just opened. A search box ("Find a note") is not a save.
  The note field got a name a person says ("The note").
- **"Accept them" found the Accept button greyed.** An earlier turn ("filter the table on VAV") had run ahead and
  held an Accept, which greys the page's buttons while it waits. Now a held write is cancelled when the next turn
  asks for something else, a press on a button greyed by the held write returns that write instead of failing, and
  the prompt says to do only what was asked (filtering is not accepting).
- **The typed pass reused the spoken pass's state** (the example building already started, its plans already used).
  Each pass now has its own database copy, guided-setup folder and server.
- **"Download the point list"**: the deliverable is "Data tables" (its PDF point list). `export_output` maps the
  names people use to the outputs: point list, points list, I/O list, point schedule, point sheet → the point
  schedule when it is built, else the point list PDF in Data tables; also I/O plan, controllers / bill of materials,
  Brick / TTL, equipment list, tables / CSV / Excel, graphics / 3D, model cost, Niagara logic / wiresheet, Px
  graphics, Niagara station / tags, test report, change list. An output this project cannot make says so and why;
  one not built yet is built first, and that build waits for a yes.
- **Two cases failed on the data, not the voice.** Alpha has no point schedule and no equipment schedules document.
  They now test the honest answer: "there isn't one" in one sentence plus an offer, nothing written, then the same
  request where the thing exists ("open the data tables", filter there; "open the sequences document").
- **"Explode the AHU" on floor 2** exploded AHU-3 without asking. Level 2 is served by AHU-3 alone (the twin says
  "Level 2 · AHU-3 zones"), so that is right; the question is now tested from the whole building (four AHUs), and
  "explode the AHU on this floor" must pick AHU-3.
- **The harness itself**: the browser now saves downloads to a folder (headless Chrome had closed the page on one),
  and a confirmed write that takes long (starting the Troop D example, about 35 s) is waited for up to 90 s.

### Results after the fixes (2 Dec 2026, rebased on main at 8735035)

`reports/voice/voice_parity.md` (both passes, one run, $0.22) and `reports/voice/voice_parity_text.md` (the typed
pass again, $0.11):

| | Did what it should | p50 | p95 | Within 2 s |
|---|---|---|---|---|
| Spoken | **42 of 44** (35 of 38 before) | 1.26 s | 1.84 s | 26 of 28 |
| Typed | **44 of 44** (29 of 38 before) | 0.78 s | 1.87 s | 28 of 29 |

- **Every write waited for its yes**, spoken and typed: accept three review items, build the point list, add a note
  (then "no": nothing saved), start the Troop D example, use its floor plans. Each went through only on the spoken
  or typed yes, and the point list PDF landed in the download folder.
- **The two data cases** answered "there's no point schedule yet…" and "there is no equipment schedules document in
  this project", wrote nothing, and the same requests then worked on Data tables and the sequences document.
- **The 2 spoken misses**: "show me the exhaust fan" pressed the four-fan group instead of asking which one (the
  typed pass asked); and speech recognition heard "VAV 1-2-14" as "VAV 1-4-14", where the agent said there is no
  such unit, which is the honest answer to what it heard.
- **The typed pass in the run of both** got 35 of 44: the Live call went silent for 8 turns (from "run a simulation
  of AHU 2"), then answered them late; the simulation itself took 0.7 s once called. The typed pass alone, right
  after, got 44 of 44. A stall like this is Live's, not the app's, and a person would see the dock still listening.
- **Found by the rerun on main**: UX batch 2 trimmed the grid's modules and left out the client-side row model's API,
  so in a built app voice found no rows to select or accept on Review, Data tables or Point schedule (AG Grid error
  #200). It is back in `web/src/styles/grid.ts`, and the live test in `tests/test_voice_controls.py` now selects rows
  on Review and Data tables.

## Known limits

- A unit the twin did not warm (not picked there, not opened last, not one of the first two air handlers) still loads
  its 3D view from cold, 1 to 3 s. Warm viewers need `Element.moveBefore` (Chrome 133+); other browsers load the view
  each time, as before.
- The voice model sometimes leaves the unit out of `set_view` ("explode the Ahu" exploded the twin's floors). The tool
  description now insists on `target`, and when the person's words name a unit or a tag and the target is missing,
  the dock uses those words (logged as `target_from: words`).
- Seen once on the real API: the voice model passed "all" as the target for "swap the chillers". The server now
  refuses a bare "all" and the tool description says so; the next runs passed "the chillers".
- The 3D views live in the React shell (D7 wave 5): the dock sends their commands through the shell's channel
  (`activeViewer().run`), so the shell's own buttons show what a voice command changed. The twin and the graph view
  still answer the postMessage bus directly.
- System tests play only on projects published from a guided setup; elsewhere the receipt says why.
- Gemini Live closes a session that receives `clientContent` mid-call, so the screen picture goes as `[screen]` text
  notes at the start of each turn, and each screen tool's result carries `screen_now` as well.
- Exceptions to voice parity (each in the coverage table): choosing a file from the computer (a browser opens its file
  picker only from a real click; `use_document` covers the example documents), freehand drawing on the sketch canvas
  (say the units and links instead), and the agent panel's resize edge (`set_view dock_width`).

## Coverage: every control and its voice command

<!-- voice-coverage:start (scripts/voice_coverage.py writes this part) -->

750 controls in `web/src`, read from the source. By voice before this table (Dec 2026): 64, and 187 more only partly (a button only as the last step of typing a form). By voice now: 739; 9 exceptions, each with its reason; 2 are not controls (a wrapper that only stops a click). `tests/test_voice_controls.py` fails when a new control has no name a person could say, or when this table misses one: run `uv run python scripts/voice_coverage.py`.

| Page | Controls | By voice before | Partly before | Exceptions |
|---|---:|---:|---:|---:|
| 3D viewer | 26 | 20 | 0 | 0 |
| Accuracy | 3 | 0 | 1 | 0 |
| Add a building | 21 | 0 | 1 | 0 |
| Add a building: finish | 4 | 0 | 3 | 0 |
| Add a building: knowledge | 29 | 4 | 12 | 1 |
| Add a building: steps | 68 | 4 | 48 | 1 |
| Admin | 20 | 0 | 0 | 0 |
| Agent dock | 35 | 1 | 0 | 1 |
| App | 1 | 0 | 1 | 0 |
| Bell | 5 | 0 | 0 | 0 |
| Button | 7 | 0 | 0 | 0 |
| Changes | 13 | 0 | 6 | 1 |
| Collaborate | 8 | 0 | 0 | 0 |
| Cost Tab | 4 | 1 | 2 | 0 |
| Data Tables | 4 | 1 | 2 | 0 |
| Document and source viewers | 20 | 1 | 7 | 0 |
| Documentation (user guide) | 14 | 0 | 0 | 0 |
| Documents | 20 | 1 | 11 | 2 |
| Equipment | 8 | 1 | 3 | 0 |
| Equipment library | 57 | 0 | 0 | 0 |
| Feedback | 11 | 0 | 0 | 0 |
| Feedback Dock | 10 | 0 | 0 | 0 |
| Graph3D | 1 | 1 | 0 | 0 |
| Graphics | 9 | 0 | 7 | 0 |
| Interview | 9 | 0 | 0 | 0 |
| Join | 11 | 0 | 0 | 0 |
| Knowledge model | 7 | 2 | 0 | 0 |
| Later | 1 | 0 | 0 | 0 |
| Link Note | 3 | 0 | 0 | 0 |
| Location | 5 | 2 | 2 | 0 |
| Login | 4 | 0 | 0 | 0 |
| Memory and skills | 47 | 4 | 15 | 0 |
| Niagara | 15 | 0 | 6 | 1 |
| Niagara Steps34 | 7 | 1 | 2 | 0 |
| Not Found | 1 | 0 | 0 | 0 |
| Not Here | 2 | 0 | 0 | 0 |
| Notes | 19 | 4 | 12 | 0 |
| Offers | 4 | 0 | 0 | 0 |
| Outputs | 9 | 0 | 4 | 0 |
| Overview tour | 10 | 0 | 4 | 0 |
| Page Picker | 19 | 0 | 0 | 0 |
| Plant | 7 | 0 | 1 | 0 |
| Point Schedule | 20 | 5 | 9 | 0 |
| Project Layout | 5 | 0 | 2 | 0 |
| Project Tribal | 21 | 3 | 1 | 1 |
| Projects | 12 | 0 | 1 | 0 |
| Remove Building | 4 | 0 | 0 | 0 |
| Report | 10 | 0 | 0 | 0 |
| Requests | 8 | 0 | 0 | 0 |
| Review | 12 | 2 | 8 | 0 |
| Search palette | 1 | 0 | 0 | 0 |
| Sequences | 6 | 0 | 5 | 0 |
| Set Password | 5 | 0 | 0 | 0 |
| Settings | 7 | 0 | 0 | 0 |
| Shell Parts | 2 | 0 | 0 | 0 |
| Tables (every table page) | 2 | 0 | 1 | 0 |
| Top bar and rail | 22 | 3 | 2 | 0 |
| Top bar: cost | 3 | 0 | 1 | 0 |
| Tree | 9 | 1 | 3 | 0 |
| Tribal knowledge | 7 | 1 | 4 | 0 |
| Twin | 1 | 1 | 0 | 0 |
| Welcome Tour | 9 | 0 | 0 | 0 |
| parts | 6 | 0 | 0 | 1 |

| Page | Action (role “name”) | Click path (source) | Voice before | Voice after |
|---|---|---|---|---|
| 3D viewer | button “(computed label)” | `viewer3d/Viewer3D.tsx:145` | yes: set_view | set_view / simulate; or press “(computed label)” |
| 3D viewer | choice “Quality” | `viewer3d/Viewer3D.tsx:154` | yes: set_view | set_view / simulate; or fill_form “Quality” (pick) |
| 3D viewer | button “Previous part” | `viewer3d/Viewer3D.tsx:240` | new | set_view / simulate; or press “Previous part” |
| 3D viewer | button “Next part” | `viewer3d/Viewer3D.tsx:241` | new | set_view / simulate; or press “Next part” |
| 3D viewer | button “Back to the whole unit” | `viewer3d/Viewer3D.tsx:242` | new | set_view / simulate; or press “Back to the whole unit” |
| 3D viewer | button “All of it” | `viewer3d/Viewer3D.tsx:246` | new | set_view / simulate; or press “All of it” |
| 3D viewer | button “(computed label)” | `viewer3d/Viewer3D.tsx:248` | yes: set_view | set_view / simulate; or press “(computed label)” |
| 3D viewer | button “(computed label)” | `viewer3d/Viewer3D.tsx:258` | yes: set_view | set_view / simulate; or press “(computed label)” |
| 3D viewer | tab “00 Whole unit” | `viewer3d/Viewer3D.tsx:272` | new | set_view / simulate; or press “00 Whole unit” |
| 3D viewer | tab “(computed label)” | `viewer3d/Viewer3D.tsx:274` | new | set_view / simulate; or press “(computed label)” |
| 3D viewer | toggle “(computed label)” | `viewer3d/Viewer3D.tsx:285` | yes: set_view | set_view / simulate; or press “(computed label)” (toggle) |
| 3D viewer | field “Explode” | `viewer3d/Viewer3D.tsx:315` | yes: set_view | set_view / simulate; or fill_form “Explode” |
| 3D viewer | choice “Section axis” | `viewer3d/Viewer3D.tsx:332` | yes: set_view | set_view / simulate; or fill_form “Section axis” (pick) |
| 3D viewer | field “Section position” | `viewer3d/Viewer3D.tsx:335` | yes: set_view | set_view / simulate; or fill_form “Section position” |
| 3D viewer | button “Flip” | `viewer3d/Viewer3D.tsx:337` | yes: set_view | set_view / simulate; or press “Flip” |
| 3D viewer | choice “Playback speed” | `viewer3d/Viewer3D.tsx:344` | yes: set_view | set_view / simulate; or fill_form “Playback speed” (pick) |
| 3D viewer | button “Undo the last view change” | `viewer3d/Viewer3D.tsx:348` | yes: set_view | set_view / simulate; or press “Undo the last view change” |
| 3D viewer | button “System test” | `viewer3d/Viewer3D.tsx:386` | yes: set_view | set_view / simulate; or press “System test” |
| 3D viewer | button “(computed label)” | `viewer3d/Viewer3D.tsx:394` | yes: set_view | set_view / simulate; or press “(computed label)” |
| 3D viewer | button “Stop the system test” | `viewer3d/Viewer3D.tsx:412` | yes: set_view | set_view / simulate; or press “Stop the system test” |
| 3D viewer | button “(computed label)” | `viewer3d/Viewer3D.tsx:415` | yes: set_view | set_view / simulate; or press “(computed label)” |
| 3D viewer | field “Scenario time” | `viewer3d/Viewer3D.tsx:417` | yes: set_view | set_view / simulate; or fill_form “Scenario time” |
| 3D viewer | button “(computed label)” | `viewer3d/Viewer3D.tsx:423` | yes: set_view | set_view / simulate; or press “(computed label)” |
| 3D viewer | button “Close” | `viewer3d/Viewer3D.tsx:452` | yes: set_view | set_view / simulate; or press “Close” |
| 3D viewer | button “In the tree” | `viewer3d/Viewer3D.tsx:486` | yes: set_view | set_view / simulate; or press “In the tree” |
| 3D viewer | button “Ask” | `viewer3d/Viewer3D.tsx:488` | yes: set_view | set_view / simulate; or press “Ask” |
| Accuracy | toggle “Every type” | `pages/Accuracy.tsx:166` | no | press “Every type” (toggle) |
| Accuracy | toggle “(computed label)” | `pages/Accuracy.tsx:170` | no | press “(computed label)” (toggle) |
| Accuracy | button “show every type” | `pages/Accuracy.tsx:179` | partly: only after fill_form typed a field | press “show every type” |
| Add a building | button “(computed label)” | `pages/setup/SetupHome.tsx:158` | new | example_project; or press “(computed label)” |
| Add a building | button “Step 0: the building” | `pages/setup/SetupHome.tsx:171` | new | example_project; or press “Step 0: the building” |
| Add a building | choice “Start from” | `pages/setup/SetupHome.tsx:183` | new | example_project; or fill_form “Start from” (pick) |
| Add a building | field “e.g. Northgate Science Hall” | `pages/setup/SetupHome.tsx:203` | new | example_project; or fill_form “e.g. Northgate Science Hall” |
| Add a building | choice “Building type Select a type” | `pages/setup/SetupHome.tsx:206` | new | example_project; or fill_form “Building type Select a type” (pick) |
| Add a building | field “0” | `pages/setup/SetupHome.tsx:208` | new | example_project; or fill_form “0” |
| Add a building | field “Find the address” | `pages/setup/SetupHome.tsx:217` | new | example_project; or fill_form “Find the address” |
| Add a building | button “(computed label)” | `pages/setup/SetupHome.tsx:219` | new | example_project; or press “(computed label)” |
| Add a building | button “(computed label)” | `pages/setup/SetupHome.tsx:227` | new | example_project; or press “(computed label)” |
| Add a building | choice “Country” | `pages/setup/SetupHome.tsx:235` | new | example_project; or fill_form “Country” (pick) |
| Add a building | field “e.g. MO” | `pages/setup/SetupHome.tsx:236` | new | example_project; or fill_form “e.g. MO” |
| Add a building | field “Street and number” | `pages/setup/SetupHome.tsx:237` | new | example_project; or fill_form “Street and number” |
| Add a building | field “Building, wing” | `pages/setup/SetupHome.tsx:238` | new | example_project; or fill_form “Building, wing” |
| Add a building | field “City” | `pages/setup/SetupHome.tsx:239` | new | example_project; or fill_form “City” |
| Add a building | field “ZIP” | `pages/setup/SetupHome.tsx:240` | new | example_project; or fill_form “ZIP” |
| Add a building | button “Cancel” | `pages/setup/SetupHome.tsx:245` | new | example_project; or press “Cancel” |
| Add a building | button “Save and close” | `pages/setup/SetupHome.tsx:246` | new | example_project; or press “Save and close” |
| Add a building | button “Continue” | `pages/setup/SetupHome.tsx:247` | partly: only after fill_form typed a field | example_project; or press “Continue” |
| Add a building | button “(computed label)” | `pages/setup/SetupHome.tsx:256` | new | example_project; or press “(computed label)” |
| Add a building | button “Change” | `pages/setup/SetupHome.tsx:266` | new | example_project; or press “Change” |
| Add a building | button “This is the place” | `pages/setup/SetupHome.tsx:273` | new | example_project; or press “This is the place” |
| Add a building: finish | button “Close” | `pages/setup/FinishShow.tsx:114` | partly: only after fill_form typed a field | press “Close” |
| Add a building: finish | button “Open the project” | `pages/setup/FinishShow.tsx:150` | partly: only after fill_form typed a field | press “Open the project” |
| Add a building: finish | link “See the deliverables” | `pages/setup/FinishShow.tsx:151` | new | press “See the deliverables” |
| Add a building: finish | button “Close” | `pages/setup/FinishShow.tsx:153` | partly: only after fill_form typed a field | press “Close” |
| Add a building: knowledge | button “Questions to ask” | `pages/setup/SetupKnowledge.tsx:50` | partly: only after fill_form typed a field | press “Questions to ask” |
| Add a building: knowledge | button “Add to the graph” | `pages/setup/SetupKnowledge.tsx:51` | partly: only after fill_form typed a field | press “Add to the graph” |
| Add a building: knowledge | button “Added” | `pages/setup/SetupKnowledge.tsx:52` | new | press “Added” |
| Add a building: knowledge | button “Open” | `pages/setup/SetupKnowledge.tsx:58` | partly: only after fill_form typed a field | press “Open” |
| Add a building: knowledge | button “Answer” | `pages/setup/SetupKnowledge.tsx:76` | partly: only after fill_form typed a field | press “Answer” |
| Add a building: knowledge | button “Write something else” | `pages/setup/SetupKnowledge.tsx:79` | partly: only after fill_form typed a field | press “Write something else” |
| Add a building: knowledge | button “(computed label)” | `pages/setup/SetupKnowledge.tsx:96` | partly: only after fill_form typed a field | press “(computed label)” |
| Add a building: knowledge | choice “About” | `pages/setup/SetupKnowledge.tsx:116` | no | fill_form “About” (pick) |
| Add a building: knowledge | choice “Topic” | `pages/setup/SetupKnowledge.tsx:119` | no | fill_form “Topic” (pick) |
| Add a building: knowledge | field “Facility manager, J. Smith” | `pages/setup/SetupKnowledge.tsx:122` | yes: fill_form | fill_form “Facility manager, J. Smith” |
| Add a building: knowledge | field “Night setback is turned off in July and August.” | `pages/setup/SetupKnowledge.tsx:124` | yes: fill_form | fill_form “Night setback is turned off in July and August.” |
| Add a building: knowledge | button “Add the note” | `pages/setup/SetupKnowledge.tsx:125` | partly: only after fill_form typed a field | press “Add the note” |
| Add a building: knowledge | field “CRU” | `pages/setup/SetupKnowledge.tsx:139` | yes: fill_form | fill_form “CRU” |
| Add a building: knowledge | choice “Equipment class” | `pages/setup/SetupKnowledge.tsx:140` | no | fill_form “Equipment class” (pick) |
| Add a building: knowledge | choice “Family” | `pages/setup/SetupKnowledge.tsx:143` | no | fill_form “Family” (pick) |
| Add a building: knowledge | toggle “Serves a room (its room comes from its thermostat on the pla…” | `pages/setup/SetupKnowledge.tsx:147` | no | press “Serves a room (its room comes from its thermostat on the pla…” (toggle) |
| Add a building: knowledge | button “Add the rule” | `pages/setup/SetupKnowledge.tsx:148` | partly: only after fill_form typed a field | press “Add the rule” |
| Add a building: knowledge | field “Disch Air Temp” | `pages/setup/SetupKnowledge.tsx:160` | yes: fill_form | fill_form “Disch Air Temp” |
| Add a building: knowledge | choice “Point class” | `pages/setup/SetupKnowledge.tsx:161` | no | fill_form “Point class” (pick) |
| Add a building: knowledge | button “Add the rule” | `pages/setup/SetupKnowledge.tsx:165` | partly: only after fill_form typed a field | press “Add the rule” |
| Add a building: knowledge | upload “file picker” | `pages/setup/SetupKnowledge.tsx:204` | no | exception: choosing a file on the computer needs the person's own click (a browser opens its file picker only from a real click); say “use the example's …” (use_document) for a file the app already has |
| Add a building: knowledge | button “(computed label)” | `pages/setup/SetupKnowledge.tsx:205` | partly: only after fill_form typed a field | press “(computed label)” |
| Add a building: knowledge | toggle “(computed label)” | `pages/setup/SetupKnowledge.tsx:213` | no | press “(computed label)” (toggle) |
| Add a building: knowledge | button “Add ticked” | `pages/setup/SetupKnowledge.tsx:217` | partly: only after fill_form typed a field | press “Add ticked” |
| Add a building: knowledge | button “Remove” | `pages/setup/SetupKnowledge.tsx:235` | no | press “Remove” |
| Add a building: knowledge | link “Download as YAML” | `pages/setup/SetupKnowledge.tsx:245` | no | press “Download as YAML” |
| Add a building: knowledge | button “Accept all” | `pages/setup/SetupKnowledge.tsx:271` | partly: only after fill_form typed a field | press “Accept all” |
| Add a building: knowledge | button “% sure” | `pages/setup/SetupKnowledge.tsx:275` | new | press “% sure” |
| Add a building: knowledge | link “Download the knowledge graph (JSON, with provenance)” | `pages/setup/SetupKnowledge.tsx:312` | no | press “Download the knowledge graph (JSON, with provenance)” |
| Add a building: steps | button “(computed label)” | `pages/setup/SetupBuilding.tsx:140` | partly: only after fill_form typed a field | setup_step / use_document; or press “(computed label)” |
| Add a building: steps | button “Next” | `pages/setup/SetupBuilding.tsx:141` | partly: only after fill_form typed a field | setup_step / use_document; or press “Next” |
| Add a building: steps | button “Missing” | `pages/setup/SetupBuilding.tsx:158` | partly: only after fill_form typed a field | setup_step / use_document; or press “Missing” |
| Add a building: steps | button “Go to step” | `pages/setup/SetupBuilding.tsx:163` | partly: only after fill_form typed a field | setup_step / use_document; or press “Go to step” |
| Add a building: steps | button “(computed label)” | `pages/setup/SetupBuilding.tsx:171` | partly: only after fill_form typed a field | setup_step / use_document; or press “(computed label)” |
| Add a building: steps | button “Other buildings” | `pages/setup/SetupBuilding.tsx:176` | partly: only after fill_form typed a field | setup_step / use_document; or press “Other buildings” |
| Add a building: steps | button “Start over” | `pages/setup/SetupBuilding.tsx:178` | partly: only after fill_form typed a field | setup_step / use_document; or press “Start over” |
| Add a building: steps | button “Remove this building” | `pages/setup/SetupBuilding.tsx:179` | partly: only after fill_form typed a field | setup_step / use_document; or press “Remove this building” |
| Add a building: steps | button “(computed label)” | `pages/setup/SetupBuilding.tsx:184` | partly: only after fill_form typed a field | setup_step / use_document; or press “(computed label)” |
| Add a building: steps | button “Built so far” | `pages/setup/SetupBuilding.tsx:194` | partly: only after fill_form typed a field | setup_step / use_document; or press “Built so far” |
| Add a building: steps | button “(computed label)” | `pages/setup/SetupBuilding.tsx:251` | partly: only after fill_form typed a field | setup_step / use_document; or press “(computed label)” |
| Add a building: steps | link “Download as IFC” | `pages/setup/SetupBuilding.tsx:255` | new | setup_step / use_document; or press “Download as IFC” |
| Add a building: steps | button “Exit full screen” | `pages/setup/SetupBuilding.tsx:257` | partly: only after fill_form typed a field | setup_step / use_document; or press “Exit full screen” |
| Add a building: steps | button “Open full screen” | `pages/setup/SetupBuilding.tsx:259` | no | setup_step / use_document; or press “Open full screen” |
| Add a building: steps | button “Hide what is built” | `pages/setup/SetupBuilding.tsx:260` | no | setup_step / use_document; or press “Hide what is built” |
| Add a building: steps | button “(computed label)” | `pages/setup/SetupBuilding.tsx:310` | partly: only after fill_form typed a field | setup_step / use_document; or press “(computed label)” |
| Add a building: steps | button “Answer” | `pages/setup/SetupBuilding.tsx:314` | partly: only after fill_form typed a field | setup_step / use_document; or press “Answer” |
| Add a building: steps | button “Clear the selection” | `pages/setup/SetupBuilding.tsx:316` | no | setup_step / use_document; or press “Clear the selection” |
| Add a building: steps | field “Address or building name” | `pages/setup/SetupBuilding.tsx:391` | yes: fill_form | setup_step / use_document; or fill_form “Address or building name” |
| Add a building: steps | button “(computed label)” | `pages/setup/SetupBuilding.tsx:392` | partly: only after fill_form typed a field | setup_step / use_document; or press “(computed label)” |
| Add a building: steps | button “(computed label)” | `pages/setup/SetupBuilding.tsx:400` | partly: only after fill_form typed a field | setup_step / use_document; or press “(computed label)” |
| Add a building: steps | button “(computed label)” | `pages/setup/SetupBuilding.tsx:407` | partly: only after fill_form typed a field | setup_step / use_document; or press “(computed label)” |
| Add a building: steps | upload “file picker” | `pages/setup/SetupBuilding.tsx:500` | no | exception: choosing a file on the computer needs the person's own click (a browser opens its file picker only from a real click); say “use the example's …” (use_document) for a file the app already has |
| Add a building: steps | button “Pick pages from it” | `pages/setup/SetupBuilding.tsx:526` | new | setup_step / use_document; or press “Pick pages from it” |
| Add a building: steps | button “choose the files” | `pages/setup/SetupBuilding.tsx:538` | partly: only after fill_form typed a field | setup_step / use_document; or press “choose the files” |
| Add a building: steps | button “(computed label)” | `pages/setup/SetupBuilding.tsx:549` | partly: only after fill_form typed a field | setup_step / use_document; or press “(computed label)” |
| Add a building: steps | button “Use this document” | `pages/setup/SetupBuilding.tsx:552` | partly: only after fill_form typed a field | setup_step / use_document; or press “Use this document” |
| Add a building: steps | button “Pages” | `pages/setup/SetupBuilding.tsx:568` | new | setup_step / use_document; or press “Pages” |
| Add a building: steps | button “Document” | `pages/setup/SetupBuilding.tsx:569` | partly: only after fill_form typed a field | setup_step / use_document; or press “Document” |
| Add a building: steps | button “(computed label)” | `pages/setup/SetupBuilding.tsx:570` | partly: only after fill_form typed a field | setup_step / use_document; or press “(computed label)” |
| Add a building: steps | button “(computed label)” | `pages/setup/SetupBuilding.tsx:571` | partly: only after fill_form typed a field | setup_step / use_document; or press “(computed label)” |
| Add a building: steps | choice “File” | `pages/setup/SetupBuilding.tsx:575` | no | setup_step / use_document; or fill_form “File” (pick) |
| Add a building: steps | button “(computed label)” | `pages/setup/SetupBuilding.tsx:580` | partly: only after fill_form typed a field | setup_step / use_document; or press “(computed label)” |
| Add a building: steps | link “Open the file” | `pages/setup/SetupBuilding.tsx:587` | no | setup_step / use_document; or press “Open the file” |
| Add a building: steps | button “(computed label)” | `pages/setup/SetupBuilding.tsx:588` | partly: only after fill_form typed a field | setup_step / use_document; or press “(computed label)” |
| Add a building: steps | button “Add a file” | `pages/setup/SetupBuilding.tsx:592` | partly: only after fill_form typed a field | setup_step / use_document; or press “Add a file” |
| Add a building: steps | button “Read again” | `pages/setup/SetupBuilding.tsx:593` | partly: only after fill_form typed a field | setup_step / use_document; or press “Read again” |
| Add a building: steps | button “Pick the pages” | `pages/setup/SetupBuilding.tsx:603` | new | setup_step / use_document; or press “Pick the pages” |
| Add a building: steps | button “Read” | `pages/setup/SetupBuilding.tsx:605` | new | setup_step / use_document; or press “Read” |
| Add a building: steps | button “Read again” | `pages/setup/SetupBuilding.tsx:609` | partly: only after fill_form typed a field | setup_step / use_document; or press “Read again” |
| Add a building: steps | button “question from this document wait for you in Review” | `pages/setup/SetupBuilding.tsx:611` | partly: only after fill_form typed a field | setup_step / use_document; or press “question from this document wait for you in Review” |
| Add a building: steps | button “Accept” | `pages/setup/SetupBuilding.tsx:711` | new | setup_step / use_document; or press “Accept” |
| Add a building: steps | button “Dismiss” | `pages/setup/SetupBuilding.tsx:717` | no | setup_step / use_document; or press “Dismiss” |
| Add a building: steps | button “Previous” | `pages/setup/SetupBuilding.tsx:726` | partly: only after fill_form typed a field | setup_step / use_document; or press “Previous” |
| Add a building: steps | button “Next” | `pages/setup/SetupBuilding.tsx:728` | partly: only after fill_form typed a field | setup_step / use_document; or press “Next” |
| Add a building: steps | other “Your answers” | `pages/setup/SetupBuilding.tsx:733` | no | setup_step / use_document; or press “Your answers” |
| Add a building: steps | button “Undo” | `pages/setup/SetupBuilding.tsx:739` | partly: only after fill_form typed a field | setup_step / use_document; or press “Undo” |
| Add a building: steps | button “(computed label)” | `pages/setup/SetupBuilding.tsx:752` | partly: only after fill_form typed a field | setup_step / use_document; or press “(computed label)” |
| Add a building: steps | field “Name on the plan” | `pages/setup/SetupBuilding.tsx:769` | yes: fill_form | setup_step / use_document; or fill_form “Name on the plan” |
| Add a building: steps | button “Save” | `pages/setup/SetupBuilding.tsx:770` | partly: only after fill_form typed a field | setup_step / use_document; or press “Save” |
| Add a building: steps | choice “Answer” | `pages/setup/SetupBuilding.tsx:774` | no | setup_step / use_document; or fill_form “Answer” (pick) |
| Add a building: steps | button “Save” | `pages/setup/SetupBuilding.tsx:778` | partly: only after fill_form typed a field | setup_step / use_document; or press “Save” |
| Add a building: steps | button “(computed label)” | `pages/setup/SetupBuilding.tsx:780` | partly: only after fill_form typed a field | setup_step / use_document; or press “(computed label)” |
| Add a building: steps | button “Can't tell” | `pages/setup/SetupBuilding.tsx:781` | partly: only after fill_form typed a field | setup_step / use_document; or press “Can't tell” |
| Add a building: steps | button “Reject” | `pages/setup/SetupBuilding.tsx:782` | partly: only after fill_form typed a field | setup_step / use_document; or press “Reject” |
| Add a building: steps | field “Name from the plan” | `pages/setup/SetupBuilding.tsx:797` | yes: fill_form | setup_step / use_document; or fill_form “Name from the plan” |
| Add a building: steps | button “Save name” | `pages/setup/SetupBuilding.tsx:799` | partly: only after fill_form typed a field | setup_step / use_document; or press “Save name” |
| Add a building: steps | button “(computed label)” | `pages/setup/SetupBuilding.tsx:803` | partly: only after fill_form typed a field | setup_step / use_document; or press “(computed label)” |
| Add a building: steps | button “Noted” | `pages/setup/SetupBuilding.tsx:807` | partly: only after fill_form typed a field | setup_step / use_document; or press “Noted” |
| Add a building: steps | button “Not an issue” | `pages/setup/SetupBuilding.tsx:808` | partly: only after fill_form typed a field | setup_step / use_document; or press “Not an issue” |
| Add a building: steps | button “Yes, keep it” | `pages/setup/SetupBuilding.tsx:812` | partly: only after fill_form typed a field | setup_step / use_document; or press “Yes, keep it” |
| Add a building: steps | button “Reject” | `pages/setup/SetupBuilding.tsx:813` | partly: only after fill_form typed a field | setup_step / use_document; or press “Reject” |
| Add a building: steps | button “All” | `pages/setup/SetupBuilding.tsx:833` | partly: only after fill_form typed a field | setup_step / use_document; or press “All” |
| Add a building: steps | button “(computed label)” | `pages/setup/SetupBuilding.tsx:834` | partly: only after fill_form typed a field | setup_step / use_document; or press “(computed label)” |
| Add a building: steps | field “Find a fact” | `pages/setup/SetupBuilding.tsx:836` | yes: fill_form | setup_step / use_document; or fill_form “Find a fact” |
| Add a building: steps | row “(computed label)” | `pages/setup/SetupBuilding.tsx:844` | no | setup_step / use_document; or grid open / select rows |
| Add a building: steps | button “(computed label)” | `pages/setup/SetupBuilding.tsx:929` | partly: only after fill_form typed a field | setup_step / use_document; or press “(computed label)” |
| Add a building: steps | button “Open the project” | `pages/setup/SetupBuilding.tsx:932` | partly: only after fill_form typed a field | setup_step / use_document; or press “Open the project” |
| Admin | field “name@honeywell.com” | `pages/admin/Admin.tsx:66` | new | fill_form “name@honeywell.com” |
| Admin | field “Last, First (optional)” | `pages/admin/Admin.tsx:70` | new | fill_form “Last, First (optional)” |
| Admin | button “Invite” | `pages/admin/Admin.tsx:72` | new | press “Invite” |
| Admin | button “New password link” | `pages/admin/Admin.tsx:110` | new | press “New password link” |
| Admin | button “Enable” | `pages/admin/Admin.tsx:114` | new | press “Enable” |
| Admin | button “Disable” | `pages/admin/Admin.tsx:115` | new | press “Disable” |
| Admin | button “Remove” | `pages/admin/Admin.tsx:116` | new | press “Remove” |
| Admin | field “(computed label)” | `pages/admin/Admin.tsx:127` | new | fill_form “(computed label)” |
| Admin | button “Remove for good” | `pages/admin/Admin.tsx:128` | new | press “Remove for good” |
| Admin | button “Keep” | `pages/admin/Admin.tsx:129` | new | press “Keep” |
| Admin | choice “Person Everyone” | `pages/admin/Admin.tsx:186` | new | fill_form “Person Everyone” (pick) |
| Admin | choice “Action Every action” | `pages/admin/Admin.tsx:193` | new | fill_form “Action Every action” (pick) |
| Admin | field “From” | `pages/admin/Admin.tsx:198` | new | fill_form “From” |
| Admin | field “To” | `pages/admin/Admin.tsx:199` | new | fill_form “To” |
| Admin | field “A page, a person, a browser…” | `pages/admin/Admin.tsx:204` | new | fill_form “A page, a person, a browser…” |
| Admin | button “Clear filters” | `pages/admin/Admin.tsx:207` | new | press “Clear filters” |
| Admin | tab “People” | `pages/admin/Admin.tsx:258` | new | press “People” |
| Admin | tab “Requests” | `pages/admin/Admin.tsx:261` | new | press “Requests” |
| Admin | tab “Build with us” | `pages/admin/Admin.tsx:264` | new | press “Build with us” |
| Admin | tab “Access log” | `pages/admin/Admin.tsx:267` | new | press “Access log” |
| Agent dock | button “(computed label)” | `dock/Answer.tsx:49` | new | press “(computed label)” |
| Agent dock | link “(computed label)” | `dock/Answer.tsx:60` | new | press “(computed label)” |
| Agent dock | link “(computed label)” | `dock/Answer.tsx:61` | new | press “(computed label)” |
| Agent dock | button “Undo” | `dock/Cards.tsx:33` | yes | confirm_action / undo; or press “Undo” |
| Agent dock | button “Confirm” | `dock/Cards.tsx:73` | no | confirm_action / undo; or press “Confirm” |
| Agent dock | button “Reject” | `dock/Cards.tsx:74` | no | confirm_action / undo; or press “Reject” |
| Agent dock | link “Open in a new tab” | `dock/Cards.tsx:108` | no | confirm_action / undo; or press “Open in a new tab” |
| Agent dock | button “Close” | `dock/Cards.tsx:109` | no | confirm_action / undo; or press “Close” |
| Agent dock | button “Confirm” | `dock/Cards.tsx:131` | no | confirm_action / undo; or press “Confirm” |
| Agent dock | button “Cancel” | `dock/Cards.tsx:132` | no | confirm_action / undo; or press “Cancel” |
| Agent dock | button “live ? $ … : Thought in $ step$ steps.length === 1 ? "" : "s” | `dock/Dock.tsx:58` | no | press “live ? $ … : Thought in $ step$ steps.length === 1 ? "" : "s” |
| Agent dock | button “Confirm” | `dock/Dock.tsx:563` | no | press “Confirm” |
| Agent dock | button “Cancel” | `dock/Dock.tsx:563` | no | press “Cancel” |
| Agent dock | button “Open the agent” | `dock/Dock.tsx:567` | no | press “Open the agent” |
| Agent dock | button “New conversation” | `dock/Dock.tsx:590` | no | press “New conversation” |
| Agent dock | button “Hide (⌘J)” | `dock/Dock.tsx:597` | no | press “Hide (⌘J)” |
| Agent dock | button “(computed label)” | `dock/Dock.tsx:610` | no | press “(computed label)” |
| Agent dock | button “(computed label)” | `dock/Dock.tsx:623` | no | press “(computed label)” |
| Agent dock | button “(computed label)” | `dock/Dock.tsx:670` | no | press “(computed label)” |
| Agent dock | upload “file picker” | `dock/Dock.tsx:677` | new | exception: choosing a file on the computer needs the person's own click (a browser opens its file picker only from a real click); say “use the example's …” (use_document) for a file the app already has |
| Agent dock | field “screen.focus ? Ask about $ , or type / for commands… : build…” | `dock/Dock.tsx:679` | new | fill_form “screen.focus ? Ask about $ , or type / for commands… : build…” |
| Agent dock | button “Attach files” | `dock/Dock.tsx:694` | new | press “Attach files” |
| Agent dock | button “Push to talk” | `dock/Dock.tsx:697` | no | press “Push to talk” |
| Agent dock | button “(computed label)” | `dock/Dock.tsx:709` | no | press “(computed label)” |
| Agent dock | button “Stop” | `dock/Dock.tsx:716` | no | press “Stop” |
| Agent dock | button “Send (Enter)” | `dock/Dock.tsx:718` | no | press “Send (Enter)” |
| Agent dock | button “End” | `dock/Dock.tsx:728` | no | press “End” |
| Agent dock | choice “Who answers” | `dock/Dock.tsx:760` | new | fill_form “Who answers” (pick) |
| Agent dock | other “set_view dock_width: “make the agent panel wider”” | `dock/Dock.tsx:771` | no | set_view dock_width: “make the agent panel wider” |
| Agent dock | button “Earlier conversations” | `dock/Dock.tsx:788` | no | press “Earlier conversations” |
| Agent dock | button “questions” | `dock/Dock.tsx:810` | new | press “questions” |
| Agent dock | button “Delete” | `dock/Dock.tsx:814` | no | press “Delete” |
| Agent dock | button “(computed label)” | `dock/Dock.tsx:840` | no | press “(computed label)” |
| Agent dock | link “Decide them in Review” | `dock/ProposalsPanel.tsx:38` | new | decide_proposal; or press “Decide them in Review” |
| Agent dock | option “/” | `dock/SlashMenu.tsx:49` | new | fill_form (pick “/”) |
| App | button “(computed label)” | `main.tsx:78` | partly: only after fill_form typed a field | press “(computed label)” |
| Bell | button “(computed label)” | `pages/admin/Bell.tsx:47` | new | press “(computed label)” |
| Bell | button “Approve” | `pages/admin/Bell.tsx:63` | new | press “Approve” |
| Bell | button “Open” | `pages/admin/Bell.tsx:64` | new | press “Open” |
| Bell | button “All requests” | `pages/admin/Bell.tsx:69` | new | press “All requests” |
| Bell | button “(computed label)” | `pages/admin/Bell.tsx:71` | new | press “(computed label)” |
| Button | button “Feedback mode” | `feedback/Button.tsx:19` | new | press “Feedback mode” |
| Button | button “About what’s on screen. Use the app as usual; say or type wh…” | `feedback/Button.tsx:26` | new | press “About what’s on screen. Use the app as usual; say or type wh…” |
| Button | button “Interview mode About your work, not one screen. The agent as…” | `feedback/Button.tsx:30` | new | press “Interview mode About your work, not one screen. The agent as…” |
| Button | button “My feedback” | `feedback/Button.tsx:39` | new | press “My feedback” |
| Button | button “Feedback inbox” | `feedback/Button.tsx:44` | new | press “Feedback inbox” |
| Button | button “Finish” | `feedback/Button.tsx:71` | new | press “Finish” |
| Button | link “Feedback” | `feedback/Button.tsx:80` | new | press “Feedback” |
| Changes | button “Revision” | `pages/project/Changes.tsx:117` | partly: only after fill_form typed a field | press “Revision” |
| Changes | choice “Step” | `pages/project/Changes.tsx:158` | no | fill_form “Step” (pick) |
| Changes | upload “file picker” | `pages/project/Changes.tsx:164` | no | exception: choosing a file on the computer needs the person's own click (a browser opens its file picker only from a real click); say “use the example's …” (use_document) for a file the app already has |
| Changes | button “Choose the revised file” | `pages/project/Changes.tsx:166` | partly: only after fill_form typed a field | press “Choose the revised file” |
| Changes | button “(computed label)” | `pages/project/Changes.tsx:175` | partly: only after fill_form typed a field | press “(computed label)” |
| Changes | button “Accept all ( )” | `pages/project/Changes.tsx:208` | partly: only after fill_form typed a field | press “Accept all ( )” |
| Changes | button “Reject all” | `pages/project/Changes.tsx:211` | partly: only after fill_form typed a field | press “Reject all” |
| Changes | link “Export change list” | `pages/project/Changes.tsx:216` | no | press “Export change list” |
| Changes | link “(computed label)” | `pages/project/Changes.tsx:220` | no | press “(computed label)” |
| Changes | button “Accept this change” | `pages/project/Changes.tsx:283` | no | press “Accept this change” |
| Changes | button “Reject this change” | `pages/project/Changes.tsx:284` | no | press “Reject this change” |
| Changes | link “Open →” | `pages/project/Changes.tsx:321` | no | press “Open →” |
| Changes | button “Show all” | `pages/project/Changes.tsx:344` | partly: only after fill_form typed a field | press “Show all” |
| Collaborate | button “Change my note” | `pages/Collaborate.tsx:63` | new | press “Change my note” |
| Collaborate | button “Take it back” | `pages/Collaborate.tsx:64` | new | press “Take it back” |
| Collaborate | toggle “(computed label)” | `pages/Collaborate.tsx:83` | new | press “(computed label)” (toggle) |
| Collaborate | field “I run controls on two hospital jobs. I’d try it on one, and …” | `pages/Collaborate.tsx:92` | new | fill_form “I run controls on two hospital jobs. I’d try it on one, and …” |
| Collaborate | button “(computed label)” | `pages/Collaborate.tsx:97` | new | press “(computed label)” |
| Collaborate | button “Keep it as it was” | `pages/Collaborate.tsx:100` | new | press “Keep it as it was” |
| Collaborate | tab “The page” | `pages/Collaborate.tsx:120` | new | press “The page” |
| Collaborate | tab “Who offered” | `pages/Collaborate.tsx:121` | new | press “Who offered” |
| Cost Tab | button “All” | `pages/project/CostTab.tsx:109` | partly: only after fill_form typed a field | press “All” |
| Cost Tab | button “Failed” | `pages/project/CostTab.tsx:110` | partly: only after fill_form typed a field | press “Failed” |
| Cost Tab | field “Job, model, step, error” | `pages/project/CostTab.tsx:113` | yes: fill_form | fill_form “Job, model, step, error” |
| Cost Tab | row “/ tok(c.output_” | `pages/project/CostTab.tsx:123` | no | grid open / select rows |
| Data Tables | button “(computed label)” | `pages/project/DataTables.tsx:50` | partly: only after fill_form typed a field | grid; or press “(computed label)” |
| Data Tables | button “(computed label)” | `pages/project/DataTables.tsx:62` | partly: only after fill_form typed a field | grid; or press “(computed label)” |
| Data Tables | field “(computed label)” | `pages/project/DataTables.tsx:69` | yes: fill_form | grid; or fill_form “(computed label)” |
| Data Tables | link “Download CSV” | `pages/project/DataTables.tsx:72` | no | grid; or press “Download CSV” |
| Document and source viewers | button “Previous page (←)” | `viewers/PdfViewer.tsx:157` | no | open_document; or press “Previous page (←)” |
| Document and source viewers | field “Page” | `viewers/PdfViewer.tsx:159` | yes: fill_form | open_document; or fill_form “Page” |
| Document and source viewers | button “Next page (→)” | `viewers/PdfViewer.tsx:166` | no | open_document; or press “Next page (→)” |
| Document and source viewers | button “Zoom out (−)” | `viewers/PdfViewer.tsx:168` | no | open_document; or press “Zoom out (−)” |
| Document and source viewers | button “%” | `viewers/PdfViewer.tsx:169` | partly: only after fill_form typed a field | open_document; or press “%” |
| Document and source viewers | button “Zoom in (+). ⌘ or Ctrl + wheel, or a pinch, zooms at the poi…” | `viewers/PdfViewer.tsx:170` | no | open_document; or press “Zoom in (+). ⌘ or Ctrl + wheel, or a pinch, zooms at the poi…” |
| Document and source viewers | button “Fit the width” | `viewers/PdfViewer.tsx:171` | no | open_document; or press “Fit the width” |
| Document and source viewers | button “Fit the page” | `viewers/PdfViewer.tsx:172` | no | open_document; or press “Fit the page” |
| Document and source viewers | link “Open the original file in a new tab” | `viewers/PdfViewer.tsx:174` | no | open_document; or press “Open the original file in a new tab” |
| Document and source viewers | button “(computed label)” | `viewers/PdfViewer.tsx:175` | no | open_document; or press “(computed label)” |
| Document and source viewers | button “(computed label)” | `viewers/PdfViewer.tsx:195` | no | open_document; or press “(computed label)” |
| Document and source viewers | row “(computed label)” | `viewers/PdfViewer.tsx:230` | no | open_document; or grid open / select rows |
| Document and source viewers | button “(computed label)” | `viewers/Source.tsx:43` | partly: only after fill_form typed a field | open_source; or press “(computed label)” |
| Document and source viewers | button “Close the source (Esc)” | `viewers/Source.tsx:77` | no | open_source; or press “Close the source (Esc)” |
| Document and source viewers | button “Tree” | `viewers/Source.tsx:81` | partly: only after fill_form typed a field | open_source; or press “Tree” |
| Document and source viewers | button “Equipment” | `viewers/Source.tsx:82` | partly: only after fill_form typed a field | open_source; or press “Equipment” |
| Document and source viewers | button “Twin” | `viewers/Source.tsx:83` | partly: only after fill_form typed a field | open_source; or press “Twin” |
| Document and source viewers | button “Sequence” | `viewers/Source.tsx:84` | partly: only after fill_form typed a field | open_source; or press “Sequence” |
| Document and source viewers | button “also” | `viewers/Source.tsx:86` | partly: only after fill_form typed a field | open_source; or press “also” |
| Document and source viewers | link “Open” | `viewers/Source.tsx:103` | no | open_source; or press “Open” |
| Documentation (user guide) | link “Previous” | `docs/DocsPage.tsx:94` | new | press “Previous” |
| Documentation (user guide) | link “Next” | `docs/DocsPage.tsx:100` | new | press “Next” |
| Documentation (user guide) | field “Search the docs” | `docs/DocsPage.tsx:134` | new | fill_form “Search the docs” |
| Documentation (user guide) | button “Clear the search” | `docs/DocsPage.tsx:148` | new | press “Clear the search” |
| Documentation (user guide) | other “(computed label)” | `docs/DocsPage.tsx:156` | new | press “(computed label)” |
| Documentation (user guide) | choice “Section” | `docs/DocsPage.tsx:167` | new | fill_form “Section” (pick) |
| Documentation (user guide) | link “(computed label)” | `docs/DocsPage.tsx:180` | new | press “(computed label)” |
| Documentation (user guide) | link “(computed label)” | `docs/DocsPage.tsx:203` | new | press “(computed label)” |
| Documentation (user guide) | link “Link to this heading” | `docs/DocsPage.tsx:261` | new | press “Link to this heading” |
| Documentation (user guide) | link “(computed label)” | `docs/DocsPage.tsx:281` | new | press “(computed label)” |
| Documentation (user guide) | link “(computed label)” | `docs/DocsPage.tsx:282` | new | press “(computed label)” |
| Documentation (user guide) | link “(computed label)” | `docs/DocsPage.tsx:283` | new | press “(computed label)” |
| Documentation (user guide) | button “Copy to the clipboard” | `docs/DocsPage.tsx:324` | new | press “Copy to the clipboard” |
| Documentation (user guide) | link “Memory › Commands” | `docs/LiveCommands.tsx:44` | new | press “Memory › Commands” |
| Documents | choice “Category” | `pages/project/Documents.tsx:77` | no | open_document; or fill_form “Category” (pick) |
| Documents | button “What is this document? A model reads it once: what it is, th…” | `pages/project/Documents.tsx:81` | no | open_document; or press “What is this document? A model reads it once: what it is, th…” |
| Documents | button “Look through it beside the list: pages, zoom, scroll” | `pages/project/Documents.tsx:83` | no | open_document; or press “Look through it beside the list: pages, zoom, scroll” |
| Documents | link “(computed label)” | `pages/project/Documents.tsx:86` | no | open_document; or press “(computed label)” |
| Documents | link “(computed label)” | `pages/project/Documents.tsx:87` | no | open_document; or press “(computed label)” |
| Documents | button “(computed label)” | `pages/project/Documents.tsx:89` | partly: only after fill_form typed a field | open_document; or press “(computed label)” |
| Documents | button “(computed label)” | `pages/project/Documents.tsx:95` | partly: only after fill_form typed a field | open_document; or press “(computed label)” |
| Documents | field “Find a document” | `pages/project/Documents.tsx:114` | yes: fill_form | open_document; or fill_form “Find a document” |
| Documents | upload “file picker” | `pages/project/Documents.tsx:117` | no | exception: choosing a file on the computer needs the person's own click (a browser opens its file picker only from a real click); say “use the example's …” (use_document) for a file the app already has |
| Documents | button “Tiles” | `pages/project/Documents.tsx:119` | partly: only after fill_form typed a field | open_document; or press “Tiles” |
| Documents | button “List” | `pages/project/Documents.tsx:120` | partly: only after fill_form typed a field | open_document; or press “List” |
| Documents | button “Add files” | `pages/project/Documents.tsx:122` | partly: only after fill_form typed a field | open_document; or press “Add files” |
| Documents | upload “file picker” | `pages/project/Documents.tsx:125` | no | exception: choosing a file on the computer needs the person's own click (a browser opens its file picker only from a real click); say “use the example's …” (use_document) for a file the app already has |
| Documents | button “(computed label)” | `pages/project/Documents.tsx:129` | partly: only after fill_form typed a field | open_document; or press “(computed label)” |
| Documents | button “All” | `pages/project/Documents.tsx:131` | partly: only after fill_form typed a field | open_document; or press “All” |
| Documents | button “(computed label)” | `pages/project/Documents.tsx:144` | partly: only after fill_form typed a field | open_document; or press “(computed label)” |
| Documents | link “(computed label)” | `pages/project/Documents.tsx:161` | no | open_document; or press “(computed label)” |
| Documents | button “Close” | `pages/project/Documents.tsx:197` | partly: only after fill_form typed a field | open_document; or press “Close” |
| Documents | button “What is this document” | `pages/project/Documents.tsx:202` | partly: only after fill_form typed a field | open_document; or press “What is this document” |
| Documents | button “Move to” | `pages/project/Documents.tsx:211` | partly: only after fill_form typed a field | open_document; or press “Move to” |
| Equipment | field “Find by name, or what feeds it…” | `pages/project/Equipment.tsx:72` | yes: fill_form | fill_form “Find by name, or what feeds it…” |
| Equipment | button “All” | `pages/project/Equipment.tsx:75` | partly: only after fill_form typed a field | press “All” |
| Equipment | button “(computed label)” | `pages/project/Equipment.tsx:77` | partly: only after fill_form typed a field | press “(computed label)” |
| Equipment | option “point” | `pages/project/Equipment.tsx:83` | no | fill_form (pick “point”) |
| Equipment | button “Previous (↑ or K)” | `pages/project/Equipment.tsx:98` | no | press “Previous (↑ or K)” |
| Equipment | button “Next (↓ or J)” | `pages/project/Equipment.tsx:99` | no | press “Next (↓ or J)” |
| Equipment | button “(computed label)” | `pages/project/Equipment.tsx:104` | partly: only after fill_form typed a field | press “(computed label)” |
| Equipment | choice “Simulated values: the scenario keeps running as you move bet…” | `pages/project/Equipment.tsx:109` | no | fill_form “Simulated values: the scenario keeps running as you move bet…” (pick) |
| Equipment library | field “Find a fix” | `library/FixesTab.tsx:66` | new | fill_form “Find a fix” |
| Equipment library | button “(computed label)” | `library/FixesTab.tsx:68` | new | press “(computed label)” |
| Equipment library | button “All” | `library/FixesTab.tsx:72` | new | press “All” |
| Equipment library | button “(computed label)” | `library/FixesTab.tsx:74` | new | press “(computed label)” |
| Equipment library | button “(computed label)” | `library/FixesTab.tsx:85` | new | press “(computed label)” |
| Equipment library | link “, page” | `library/FixesTab.tsx:107` | new | press “, page” |
| Equipment library | button “Go to its documents” | `library/FixesTab.tsx:134` | new | press “Go to its documents” |
| Equipment library | field “Why” | `library/FixesTab.tsx:166` | new | fill_form “Why” |
| Equipment library | button “Confirm the fixes” | `library/FixesTab.tsx:167` | new | press “Confirm the fixes” |
| Equipment library | button “Reject” | `library/FixesTab.tsx:168` | new | press “Reject” |
| Equipment library | other “Clear the selection” | `library/LogicTab.tsx:106` | new | press “Clear the selection” |
| Equipment library | button “(computed label)” | `library/LogicTab.tsx:123` | new | press “(computed label)” |
| Equipment library | link “(computed label)” | `library/LogicTab.tsx:160` | new | press “(computed label)” |
| Equipment library | button “Close the details” | `library/LogicTab.tsx:208` | new | press “Close the details” |
| Equipment library | button “Open the point list” | `library/LogicTab.tsx:257` | new | press “Open the point list” |
| Equipment library | button “(computed label)” | `library/LogicTab.tsx:271` | new | press “(computed label)” |
| Equipment library | link “(computed label)” | `library/ModelCard.tsx:47` | no | press “(computed label)” |
| Equipment library | other “(computed label)” | `library/ModelCard.tsx:94` | no | press “(computed label)” |
| Equipment library | button “(computed label)” | `library/Picture.tsx:48` | new | press “(computed label)” |
| Equipment library | other “press key Escape: closes the picture” | `library/Picture.tsx:64` | new | press key Escape: closes the picture |
| Equipment library | other “the picture itself: only keeps a click inside from closing it” | `library/Picture.tsx:65` | new | the picture itself: only keeps a click inside from closing it |
| Equipment library | button “Close” | `library/Picture.tsx:72` | new | press “Close” |
| Equipment library | tab “(computed label)” | `library/Workspace.tsx:40` | new | press “(computed label)” |
| Equipment library | button “Close” | `library/Workspace.tsx:123` | new | press “Close” |
| Equipment library | link “(computed label)” | `library/Workspace.tsx:138` | new | press “(computed label)” |
| Equipment library | field “Find a point, object or class” | `library/Workspace.tsx:164` | new | fill_form “Find a point, object or class” |
| Equipment library | button “(computed label)” | `library/Workspace.tsx:169` | new | press “(computed label)” |
| Equipment library | link “p.” | `library/Workspace.tsx:185` | new | press “p.” |
| Equipment library | button “(computed label)” | `library/Workspace.tsx:188` | new | press “(computed label)” |
| Equipment library | link “p.” | `library/Workspace.tsx:235` | new | press “p.” |
| Equipment library | field “Why (optional, kept with the decision)” | `library/Workspace.tsx:242` | new | fill_form “Why (optional, kept with the decision)” |
| Equipment library | button “Approve” | `library/Workspace.tsx:244` | new | press “Approve” |
| Equipment library | button “Reject” | `library/Workspace.tsx:245` | new | press “Reject” |
| Equipment library | link “(computed label)” | `library/Workspace.tsx:311` | new | press “(computed label)” |
| Equipment library | button “Attach a link” | `library/Workspace.tsx:363` | new | press “Attach a link” |
| Equipment library | link “Search the web” | `library/Workspace.tsx:365` | new | press “Search the web” |
| Equipment library | button “Attach a link” | `library/Workspace.tsx:376` | new | press “Attach a link” |
| Equipment library | link “(computed label)” | `library/Workspace.tsx:390` | new | press “(computed label)” |
| Equipment library | link “(computed label)” | `library/Workspace.tsx:395` | new | press “(computed label)” |
| Equipment library | link “p.” | `library/Workspace.tsx:406` | new | press “p.” |
| Equipment library | choice “Kind of document” | `library/Workspace.tsx:435` | new | fill_form “Kind of document” (pick) |
| Equipment library | field “Title” | `library/Workspace.tsx:439` | new | fill_form “Title” |
| Equipment library | field “Web address” | `library/Workspace.tsx:440` | new | fill_form “Web address” |
| Equipment library | button “Attach” | `library/Workspace.tsx:442` | new | press “Attach” |
| Equipment library | button “Cancel” | `library/Workspace.tsx:443` | new | press “Cancel” |
| Equipment library | button “(computed label)” | `pages/shared/EquipmentLibrary.tsx:104` | new | press “(computed label)” |
| Equipment library | button “Previous” | `pages/shared/EquipmentLibrary.tsx:112` | new | press “Previous” |
| Equipment library | button “Next” | `pages/shared/EquipmentLibrary.tsx:113` | new | press “Next” |
| Equipment library | field “Find a make, model, type or code” | `pages/shared/EquipmentLibrary.tsx:126` | new | fill_form “Find a make, model, type or code” |
| Equipment library | button “Fold the list away” | `pages/shared/EquipmentLibrary.tsx:128` | new | press “Fold the list away” |
| Equipment library | button “(computed label)” | `pages/shared/EquipmentLibrary.tsx:132` | new | press “(computed label)” |
| Equipment library | button “Clear” | `pages/shared/EquipmentLibrary.tsx:144` | new | press “Clear” |
| Equipment library | row “(computed label)” | `pages/shared/EquipmentLibrary.tsx:159` | new | grid open / select rows |
| Equipment library | button “Show the list” | `pages/shared/EquipmentLibrary.tsx:181` | new | press “Show the list” |
| Equipment library | button “Previous” | `pages/shared/EquipmentLibrary.tsx:182` | new | press “Previous” |
| Equipment library | button “Next” | `pages/shared/EquipmentLibrary.tsx:183` | new | press “Next” |
| Equipment library | choice “(computed label)” | `pages/shared/EquipmentLibrary.tsx:203` | new | fill_form “(computed label)” (pick) |
| Feedback | button “(computed label)” | `pages/feedback/Feedback.tsx:28` | new | press “(computed label)” |
| Feedback | button “Start an interview” | `pages/feedback/Feedback.tsx:34` | new | press “Start an interview” |
| Feedback | button “fmtWhen(s.sent_” | `pages/feedback/Feedback.tsx:49` | new | press “fmtWhen(s.sent_” |
| Feedback | choice “(computed label)” | `pages/feedback/Feedback.tsx:61` | new | fill_form “(computed label)” (pick) |
| Feedback | button “Open, change and send” | `pages/feedback/Feedback.tsx:105` | new | press “Open, change and send” |
| Feedback | button “(computed label)” | `pages/feedback/Feedback.tsx:106` | new | press “(computed label)” |
| Feedback | field “(computed label)” | `pages/feedback/Feedback.tsx:160` | new | fill_form “(computed label)” |
| Feedback | button “(computed label)” | `pages/feedback/Feedback.tsx:163` | new | press “(computed label)” |
| Feedback | toggle “All” | `pages/feedback/Feedback.tsx:207` | new | press “All” (toggle) |
| Feedback | toggle “(computed label)” | `pages/feedback/Feedback.tsx:209` | new | press “(computed label)” (toggle) |
| Feedback | link “(computed label)” | `pages/feedback/Feedback.tsx:234` | new | press “(computed label)” |
| Feedback Dock | button “(computed label)” | `feedback/FeedbackDock.tsx:34` | new | press “(computed label)” |
| Feedback Dock | button “Open your feedback notes” | `feedback/FeedbackDock.tsx:181` | new | press “Open your feedback notes” |
| Feedback Dock | button “Finish” | `feedback/FeedbackDock.tsx:194` | new | press “Finish” |
| Feedback Dock | button “Hide (⌘J)” | `feedback/FeedbackDock.tsx:195` | new | press “Hide (⌘J)” |
| Feedback Dock | button “Unpin” | `feedback/FeedbackDock.tsx:220` | new | press “Unpin” |
| Feedback Dock | button “Skip, this is a new note” | `feedback/FeedbackDock.tsx:227` | new | press “Skip, this is a new note” |
| Feedback Dock | field “(computed label)” | `feedback/FeedbackDock.tsx:231` | new | fill_form “(computed label)” |
| Feedback Dock | button “(computed label)” | `feedback/FeedbackDock.tsx:236` | new | press “(computed label)” |
| Feedback Dock | button “Keep this note” | `feedback/FeedbackDock.tsx:238` | new | press “Keep this note” |
| Feedback Dock | button “Stop talking” | `feedback/FeedbackDock.tsx:245` | new | press “Stop talking” |
| Graph3D | button “in the tree” | `pages/project/Graph3D.tsx:23` | yes: set_view | set_view / focus; or press “in the tree” |
| Graphics | button “(computed label)” | `pages/project/Graphics.tsx:61` | partly: only after fill_form typed a field | press “(computed label)” |
| Graphics | row “ty.has_graphic ? yes : ty.needs_graphic ? no : not n” | `pages/project/Graphics.tsx:127` | no | grid open / select rows |
| Graphics | button “3D” | `pages/project/Graphics.tsx:152` | partly: only after fill_form typed a field | press “3D” |
| Graphics | button “Tree” | `pages/project/Graphics.tsx:153` | partly: only after fill_form typed a field | press “Tree” |
| Graphics | button “(computed label)” | `pages/project/Graphics.tsx:193` | partly: only after fill_form typed a field | press “(computed label)” |
| Graphics | button “(computed label)” | `pages/project/Graphics.tsx:205` | partly: only after fill_form typed a field | press “(computed label)” |
| Graphics | other “press: each unit in the drawing by its tag (the scan lists t…” | `pages/project/Graphics.tsx:209` | no | press: each unit in the drawing by its tag (the scan lists them) |
| Graphics | button “Open in the tree” | `pages/project/Graphics.tsx:219` | partly: only after fill_form typed a field | press “Open in the tree” |
| Graphics | button “Feeds links on this drawing , each with its provenance” | `pages/project/Graphics.tsx:237` | partly: only after fill_form typed a field | press “Feeds links on this drawing , each with its provenance” |
| Interview | button “End and write it up” | `feedback/Interview.tsx:198` | new | press “End and write it up” |
| Interview | button “Leave the interview” | `feedback/Interview.tsx:199` | new | press “Leave the interview” |
| Interview | button “Start talking” | `feedback/Interview.tsx:211` | new | press “Start talking” |
| Interview | button “I’d rather type” | `feedback/Interview.tsx:212` | new | press “I’d rather type” |
| Interview | button “Type instead” | `feedback/Interview.tsx:244` | new | press “Type instead” |
| Interview | button “Talk again” | `feedback/Interview.tsx:245` | new | press “Talk again” |
| Interview | field “Your answer” | `feedback/Interview.tsx:249` | new | fill_form “Your answer” |
| Interview | button “Talk instead of typing” | `feedback/Interview.tsx:252` | new | press “Talk instead of typing” |
| Interview | button “Send your answer” | `feedback/Interview.tsx:253` | new | press “Send your answer” |
| Join | button “Sign in” | `auth/Join.tsx:145` | new | press “Sign in” |
| Join | field “Your answer to the admin” | `auth/Join.tsx:168` | new | fill_form “Your answer to the admin” |
| Join | button “Reply” | `auth/Join.tsx:170` | new | press “Reply” |
| Join | button “Change my request” | `auth/Join.tsx:179` | new | press “Change my request” |
| Join | button “Go to sign in” | `auth/Join.tsx:181` | new | press “Go to sign in” |
| Join | button “Ask again” | `auth/Join.tsx:182` | new | press “Ask again” |
| Join | field “name@honeywell.com” | `auth/Join.tsx:196` | new | fill_form “name@honeywell.com” |
| Join | field “Last, First” | `auth/Join.tsx:203` | new | fill_form “Last, First” |
| Join | field “We have two hospital jobs starting in January…” | `auth/Join.tsx:208` | new | fill_form “We have two hospital jobs starting in January…” |
| Join | button “(computed label)” | `auth/Join.tsx:212` | new | press “(computed label)” |
| Join | button “Keep it as it was” | `auth/Join.tsx:215` | new | press “Keep it as it was” |
| Knowledge model | choice “The project the model is measured against” | `pages/shared/KnowledgeModel.tsx:47` | no | fill_form “The project the model is measured against” (pick) |
| Knowledge model | field “Low confidence &lt;” | `pages/shared/KnowledgeModel.tsx:53` | yes: fill_form | fill_form “Low confidence &lt;” |
| Knowledge model | field “Find a class” | `pages/shared/KnowledgeModel.tsx:140` | yes: fill_form | fill_form “Find a class” |
| Knowledge model | choice “Kind” | `pages/shared/KnowledgeModel.tsx:141` | no | fill_form “Kind” (pick) |
| Knowledge model | toggle “Only classes used here” | `pages/shared/KnowledgeModel.tsx:144` | no | press “Only classes used here” (toggle) |
| Knowledge model | toggle “Only weak classes (under 80%)” | `pages/shared/KnowledgeModel.tsx:146` | no | press “Only weak classes (under 80%)” (toggle) |
| Knowledge model | toggle “(computed label)” | `pages/shared/KnowledgeModel.tsx:252` | no | press “(computed label)” (toggle) |
| Later | link “Open in the current app” | `pages/Later.tsx:27` | no | press “Open in the current app” |
| Link Note | field “Set-password link” | `pages/admin/LinkNote.tsx:21` | new | fill_form “Set-password link” |
| Link Note | button “Copy link” | `pages/admin/LinkNote.tsx:22` | new | press “Copy link” |
| Link Note | button “Copy a message to send” | `pages/admin/LinkNote.tsx:25` | new | press “Copy a message to send” |
| Location | field “Building name or address” | `pages/project/Location.tsx:89` | yes: fill_form | fill_form “Building name or address” |
| Location | button “Search” | `pages/project/Location.tsx:91` | partly: only after fill_form typed a field | press “Search” |
| Location | field “Your name (recorded with the location; your sign-in name if …” | `pages/project/Location.tsx:93` | yes: fill_form | fill_form “Your name (recorded with the location; your sign-in name if …” |
| Location | toggle “place” | `pages/project/Location.tsx:102` | no | press “place” (toggle) |
| Location | button “Use this location” | `pages/project/Location.tsx:107` | partly: only after fill_form typed a field | press “Use this location” |
| Login | field “name@honeywell.com” | `auth/Login.tsx:55` | new | fill_form “name@honeywell.com” |
| Login | field “Password” | `auth/Login.tsx:60` | new | fill_form “Password” |
| Login | button “Sign in” | `auth/Login.tsx:64` | new | press “Sign in” |
| Login | button “Ask for early access” | `auth/Login.tsx:70` | new | press “Ask for early access” |
| Memory and skills | other “What “the selection” is on each page” | `memory/Commands.tsx:48` | new | press “What “the selection” is on each page” |
| Memory and skills | button “/ — c.builtin ? Built in · not editable : <> Runs on c.con” | `memory/Commands.tsx:62` | new | press “/ — c.builtin ? Built in · not editable : <> Runs on c.con” |
| Memory and skills | button “Edit” | `memory/Commands.tsx:107` | new | press “Edit” |
| Memory and skills | button “Revert to the previous version” | `memory/Commands.tsx:109` | new | press “Revert to the previous version” |
| Memory and skills | field “Description (one line, shown in the / list)” | `memory/Commands.tsx:172` | new | fill_form “Description (one line, shown in the / list)” |
| Memory and skills | field “[item]” | `memory/Commands.tsx:176` | new | fill_form “[item]” |
| Memory and skills | toggle “(computed label)” | `memory/Commands.tsx:183` | new | press “(computed label)” (toggle) |
| Memory and skills | toggle “(computed label)” | `memory/Commands.tsx:193` | new | press “(computed label)” (toggle) |
| Memory and skills | field “Instructions (keep the “## When to use” and “## Instructions…” | `memory/Commands.tsx:200` | new | fill_form “Instructions (keep the “## When to use” and “## Instructions…” |
| Memory and skills | field “e.g. lead with the link to check first” | `memory/Commands.tsx:204` | new | fill_form “e.g. lead with the link to check first” |
| Memory and skills | button “Propose the edit” | `memory/Commands.tsx:208` | new | press “Propose the edit” |
| Memory and skills | button “Cancel” | `memory/Commands.tsx:209` | new | press “Cancel” |
| Memory and skills | link “/” | `memory/Commands.tsx:230` | new | press “/” |
| Memory and skills | button “(computed label)” | `memory/Commands.tsx:235` | new | press “(computed label)” |
| Memory and skills | button “Approve” | `memory/Commands.tsx:240` | new | press “Approve” |
| Memory and skills | button “Reject” | `memory/Commands.tsx:241` | new | press “Reject” |
| Memory and skills | link “Memory page” | `memory/Consent.tsx:70` | no | press “Memory page” |
| Memory and skills | button “Yes, record my work” | `memory/Consent.tsx:73` | partly: only after fill_form typed a field | press “Yes, record my work” |
| Memory and skills | button “No” | `memory/Consent.tsx:74` | partly: only after fill_form typed a field | press “No” |
| Memory and skills | button “Ask me in a week” | `memory/Consent.tsx:75` | new | press “Ask me in a week” |
| Memory and skills | button “Taught by” | `memory/Entry.tsx:57` | partly: only after fill_form typed a field | press “Taught by” |
| Memory and skills | link “(computed label)” | `memory/Entry.tsx:158` | no | press “(computed label)” |
| Memory and skills | field “What to remember” | `memory/Entry.tsx:177` | yes: fill_form | fill_form “What to remember” |
| Memory and skills | field “(computed label)” | `memory/Entry.tsx:182` | yes: fill_form | fill_form “(computed label)” |
| Memory and skills | button “Save” | `memory/Entry.tsx:193` | partly: only after fill_form typed a field | press “Save” |
| Memory and skills | button “Cancel” | `memory/Entry.tsx:194` | partly: only after fill_form typed a field | press “Cancel” |
| Memory and skills | button “Edit” | `memory/Entry.tsx:197` | partly: only after fill_form typed a field | press “Edit” |
| Memory and skills | button “Resume” | `memory/Entry.tsx:200` | partly: only after fill_form typed a field | press “Resume” |
| Memory and skills | button “Pause” | `memory/Entry.tsx:202` | partly: only after fill_form typed a field | press “Pause” |
| Memory and skills | button “Forget” | `memory/Entry.tsx:204` | partly: only after fill_form typed a field | press “Forget” |
| Memory and skills | button “(computed label)” | `memory/MemoryPage.tsx:66` | partly: only after fill_form typed a field | press “(computed label)” |
| Memory and skills | field “Remember that…” | `memory/MemoryPage.tsx:115` | yes: fill_form | fill_form “Remember that…” |
| Memory and skills | choice “Kind” | `memory/MemoryPage.tsx:116` | no | fill_form “Kind” (pick) |
| Memory and skills | choice “Where it applies” | `memory/MemoryPage.tsx:119` | no | fill_form “Where it applies” (pick) |
| Memory and skills | button “Remember” | `memory/MemoryPage.tsx:122` | partly: only after fill_form typed a field | press “Remember” |
| Memory and skills | button “v s.approved_by ? · approved by $ s.ap” | `memory/MemoryPage.tsx:141` | new | press “v s.approved_by ? · approved by $ s.ap” |
| Memory and skills | link “(computed label)” | `memory/MemoryPage.tsx:202` | no | press “(computed label)” |
| Memory and skills | toggle “Record my work” | `memory/MemoryPage.tsx:240` | no | press “Record my work” (toggle) |
| Memory and skills | button “Delete all ( )” | `memory/MemoryPage.tsx:243` | partly: only after fill_form typed a field | press “Delete all ( )” |
| Memory and skills | field “Search your journal” | `memory/MemoryPage.tsx:259` | yes: fill_form | fill_form “Search your journal” |
| Memory and skills | button “All” | `memory/MemoryPage.tsx:262` | partly: only after fill_form typed a field | press “All” |
| Memory and skills | button “(computed label)” | `memory/MemoryPage.tsx:263` | partly: only after fill_form typed a field | press “(computed label)” |
| Memory and skills | button “Delete this entry” | `memory/MemoryPage.tsx:275` | new | press “Delete this entry” |
| Memory and skills | button “Read this project's tribal knowledge” | `memory/ProjectMemory.tsx:50` | partly: only after fill_form typed a field | press “Read this project's tribal knowledge” |
| Memory and skills | link “Every project” | `memory/ProjectMemory.tsx:68` | no | press “Every project” |
| Memory and skills | button “(computed label)” | `memory/SaveAsRule.tsx:51` | no | press “(computed label)” |
| Memory and skills | link “(computed label)” | `memory/UsedRules.tsx:26` | no | press “(computed label)” |
| Niagara | choice “Add a station to try the write-back without your own file” | `pages/project/Niagara.tsx:65` | no | fill_form “Add a station to try the write-back without your own file” (pick) |
| Niagara | upload “file picker” | `pages/project/Niagara.tsx:70` | no | exception: choosing a file on the computer needs the person's own click (a browser opens its file picker only from a real click); say “use the example's …” (use_document) for a file the app already has |
| Niagara | button “Upload a station (.bog)” | `pages/project/Niagara.tsx:71` | partly: only after fill_form typed a field | press “Upload a station (.bog)” |
| Niagara | button “(computed label)” | `pages/project/Niagara.tsx:84` | partly: only after fill_form typed a field | press “(computed label)” |
| Niagara | link “Point schedule” | `pages/project/Niagara.tsx:105` | no | press “Point schedule” |
| Niagara | link “Download in Deliverables” | `pages/project/Niagara.tsx:117` | no | press “Download in Deliverables” |
| Niagara | link “Review its points” | `pages/project/Niagara.tsx:187` | no | press “Review its points” |
| Niagara | link “Original” | `pages/project/Niagara.tsx:190` | no | press “Original” |
| Niagara | link “Tagged copy” | `pages/project/Niagara.tsx:191` | no | press “Tagged copy” |
| Niagara | button “Preview the write-back” | `pages/project/Niagara.tsx:192` | partly: only after fill_form typed a field | press “Preview the write-back” |
| Niagara | link “Review them” | `pages/project/Niagara.tsx:214` | no | press “Review them” |
| Niagara | button “Show more ( slots left)” | `pages/project/Niagara.tsx:251` | partly: only after fill_form typed a field | press “Show more ( slots left)” |
| Niagara | toggle “I have looked at this change. Write it into the copy (the or…” | `pages/project/Niagara.tsx:255` | no | press “I have looked at this change. Write it into the copy (the or…” (toggle) |
| Niagara | button “Confirm and write tags” | `pages/project/Niagara.tsx:260` | partly: only after fill_form typed a field | press “Confirm and write tags” |
| Niagara | button “Undo” | `pages/project/Niagara.tsx:310` | partly: only after fill_form typed a field | press “Undo” |
| Niagara Steps34 | link “Download in Deliverables” | `pages/project/NiagaraSteps34.tsx:49` | no | press “Download in Deliverables” |
| Niagara Steps34 | field “Find a unit” | `pages/project/NiagaraSteps34.tsx:78` | yes: fill_form | fill_form “Find a unit” |
| Niagara Steps34 | button “(computed label)” | `pages/project/NiagaraSteps34.tsx:83` | partly: only after fill_form typed a field | press “(computed label)” |
| Niagara Steps34 | other “Left out: open inputs, outputs not linked, lg.not_generated” | `pages/project/NiagaraSteps34.tsx:180` | no | press “Left out: open inputs, outputs not linked, lg.not_generated” |
| Niagara Steps34 | button “(computed label)” | `pages/project/NiagaraSteps34.tsx:202` | partly: only after fill_form typed a field | press “(computed label)” |
| Niagara Steps34 | link “HTML5 page” | `pages/project/NiagaraSteps34.tsx:205` | no | press “HTML5 page” |
| Niagara Steps34 | link “Px” | `pages/project/NiagaraSteps34.tsx:206` | no | press “Px” |
| Not Found | link “Go to all projects” | `pages/NotFound.tsx:18` | new | press “Go to all projects” |
| Not Here | link “See it on” | `pages/project/NotHere.tsx:18` | new | press “See it on” |
| Not Here | link “Add a building from its documents” | `pages/project/NotHere.tsx:19` | new | press “Add a building from its documents” |
| Notes | field “Find a note” | `pages/project/Notes.tsx:72` | yes: fill_form | fill_form “Find a note” |
| Notes | button “(computed label)” | `pages/project/Notes.tsx:74` | partly: only after fill_form typed a field | press “(computed label)” |
| Notes | button “(computed label)” | `pages/project/Notes.tsx:76` | partly: only after fill_form typed a field | press “(computed label)” |
| Notes | choice “Author” | `pages/project/Notes.tsx:78` | no | fill_form “Author” (pick) |
| Notes | button “(computed label)” | `pages/project/Notes.tsx:84` | partly: only after fill_form typed a field | press “(computed label)” |
| Notes | button “(computed label)” | `pages/project/Notes.tsx:103` | partly: only after fill_form typed a field | press “(computed label)” |
| Notes | field “Note” | `pages/project/Notes.tsx:112` | yes: fill_form | fill_form “Note” |
| Notes | button “Save” | `pages/project/Notes.tsx:114` | partly: only after fill_form typed a field | press “Save” |
| Notes | button “Cancel” | `pages/project/Notes.tsx:115` | partly: only after fill_form typed a field | press “Cancel” |
| Notes | button “Edit” | `pages/project/Notes.tsx:126` | partly: only after fill_form typed a field | press “Edit” |
| Notes | button “Resolve” | `pages/project/Notes.tsx:129` | partly: only after fill_form typed a field | press “Resolve” |
| Notes | button “Superseded” | `pages/project/Notes.tsx:130` | partly: only after fill_form typed a field | press “Superseded” |
| Notes | button “Reopen” | `pages/project/Notes.tsx:132` | partly: only after fill_form typed a field | press “Reopen” |
| Notes | button “About the whole project instead” | `pages/project/Notes.tsx:168` | no | press “About the whole project instead” |
| Notes | field “About: the whole project, or find a unit or point” | `pages/project/Notes.tsx:172` | yes: fill_form | fill_form “About: the whole project, or find a unit or point” |
| Notes | button “(computed label)” | `pages/project/Notes.tsx:176` | partly: only after fill_form typed a field | press “(computed label)” |
| Notes | choice “Topic” | `pages/project/Notes.tsx:185` | no | fill_form “Topic” (pick) |
| Notes | field “The note” | `pages/project/Notes.tsx:189` | yes: fill_form (was named by its placeholder) | fill_form “The note” |
| Notes | button “Add the note” | `pages/project/Notes.tsx:191` | partly: only after fill_form typed a field | press “Add the note” |
| Offers | other “(computed label)” | `pages/admin/Offers.tsx:63` | new | press “(computed label)” |
| Offers | field “Thanks. Could we look at your January job together next week” | `pages/admin/Offers.tsx:70` | new | fill_form “Thanks. Could we look at your January job together next week” |
| Offers | button “(computed label)” | `pages/admin/Offers.tsx:73` | new | press “(computed label)” |
| Offers | option “(computed label)” | `pages/admin/Offers.tsx:114` | new | fill_form (pick “(computed label)”) |
| Outputs | toggle “Rebuild automatically” | `pages/project/Outputs.tsx:97` | no | export_output; or press “Rebuild automatically” (toggle) |
| Outputs | button “Build all ( )” | `pages/project/Outputs.tsx:102` | partly: only after fill_form typed a field | export_output; or press “Build all ( )” |
| Outputs | button “Rebuild stale” | `pages/project/Outputs.tsx:106` | partly: only after fill_form typed a field | export_output; or press “Rebuild stale” |
| Outputs | link “Review them →” | `pages/project/Outputs.tsx:155` | no | export_output; or press “Review them →” |
| Outputs | link “(computed label)” | `pages/project/Outputs.tsx:204` | no | export_output; or press “(computed label)” |
| Outputs | button “(computed label)” | `pages/project/Outputs.tsx:215` | partly: only after fill_form typed a field | export_output; or press “(computed label)” |
| Outputs | link “All as zip” | `pages/project/Outputs.tsx:219` | no | export_output; or press “All as zip” |
| Outputs | choice “The output profile this project's files use” | `pages/project/Outputs.tsx:242` | no | export_output; or fill_form “The output profile this project's files use” (pick) |
| Outputs | button “Reset” | `pages/project/Outputs.tsx:246` | partly: only after fill_form typed a field | export_output; or press “Reset” |
| Overview tour | button “k === 0 STEPS[k - 1].scene !== s.scene ? s.scene ==” | `pages/overview/VoiceTour.tsx:232` | partly: only after fill_form typed a field | press “k === 0 STEPS[k - 1].scene !== s.scene ? s.scene ==” |
| Overview tour | button “Confirm” | `pages/overview/VoiceTour.tsx:249` | partly: only after fill_form typed a field | press “Confirm” |
| Overview tour | button “Dismiss” | `pages/overview/VoiceTour.tsx:250` | partly: only after fill_form typed a field | press “Dismiss” |
| Overview tour | link “Open it” | `pages/overview/VoiceTour.tsx:251` | no | press “Open it” |
| Overview tour | button “Restart” | `pages/overview/VoiceTour.tsx:276` | no | press “Restart” |
| Overview tour | button “Previous” | `pages/overview/VoiceTour.tsx:277` | no | press “Previous” |
| Overview tour | button “(computed label)” | `pages/overview/VoiceTour.tsx:278` | no | press “(computed label)” |
| Overview tour | button “Next” | `pages/overview/VoiceTour.tsx:281` | no | press “Next” |
| Overview tour | button “×” | `pages/overview/VoiceTour.tsx:285` | partly: only after fill_form typed a field | press “×” |
| Overview tour | toggle “(computed label)” | `pages/overview/VoiceTour.tsx:287` | no | press “(computed label)” (toggle) |
| Page Picker | choice “File” | `pages/setup/PagePicker.tsx:116` | new | fill_form “File” (pick) |
| Page Picker | button “Show” | `pages/setup/PagePicker.tsx:133` | new | press “Show” |
| Page Picker | button “p.” | `pages/setup/PagePicker.tsx:136` | new | press “p.” |
| Page Picker | button “Read it here” | `pages/setup/PagePicker.tsx:139` | new | press “Read it here” |
| Page Picker | button “Leave out” | `pages/setup/PagePicker.tsx:140` | new | press “Leave out” |
| Page Picker | button “more: show them all” | `pages/setup/PagePicker.tsx:144` | new | press “more: show them all” |
| Page Picker | button “Ticked” | `pages/setup/PagePicker.tsx:152` | new | press “Ticked” |
| Page Picker | button “Check” | `pages/setup/PagePicker.tsx:153` | new | press “Check” |
| Page Picker | button “All pages” | `pages/setup/PagePicker.tsx:154` | new | press “All pages” |
| Page Picker | button “Suggested” | `pages/setup/PagePicker.tsx:157` | new | press “Suggested” |
| Page Picker | button “None” | `pages/setup/PagePicker.tsx:158` | new | press “None” |
| Page Picker | toggle “(computed label)” | `pages/setup/PagePicker.tsx:165` | new | press “(computed label)” (toggle) |
| Page Picker | button “(computed label)” | `pages/setup/PagePicker.tsx:179` | new | press “(computed label)” |
| Page Picker | button “all pages” | `pages/setup/PagePicker.tsx:183` | new | press “all pages” |
| Page Picker | button “files.some((f) => f !== v.file) ? Save $ pages : same ? Read…” | `pages/setup/PagePicker.tsx:188` | new | press “files.some((f) => f !== v.file) ? Save $ pages : same ? Read…” |
| Page Picker | button “Previous page” | `pages/setup/PagePicker.tsx:216` | new | press “Previous page” |
| Page Picker | button “Next page” | `pages/setup/PagePicker.tsx:219` | new | press “Next page” |
| Page Picker | button “(computed label)” | `pages/setup/PagePicker.tsx:220` | new | press “(computed label)” |
| Page Picker | button “Close” | `pages/setup/PagePicker.tsx:221` | new | press “Close” |
| Plant | field “Find a plant by name, or what it carries…” | `pages/project/Plant.tsx:69` | new | fill_form “Find a plant by name, or what it carries…” |
| Plant | button “All” | `pages/project/Plant.tsx:73` | new | press “All” |
| Plant | button “(computed label)” | `pages/project/Plant.tsx:75` | partly: only after fill_form typed a field | press “(computed label)” |
| Plant | option “(computed label)” | `pages/project/Plant.tsx:82` | new | fill_form (pick “(computed label)”) |
| Plant | button “Previous (↑ or K)” | `pages/project/Plant.tsx:96` | new | press “Previous (↑ or K)” |
| Plant | button “Next (↓ or J)” | `pages/project/Plant.tsx:97` | new | press “Next (↓ or J)” |
| Plant | button “in Equipment” | `pages/project/Plant.tsx:103` | new | press “in Equipment” |
| Point Schedule | button “Estimate” | `pages/project/PointSchedule.tsx:125` | partly: only after fill_form typed a field | grid; or press “Estimate” |
| Point Schedule | button “As built” | `pages/project/PointSchedule.tsx:126` | partly: only after fill_form typed a field | grid; or press “As built” |
| Point Schedule | choice “Unit” | `pages/project/PointSchedule.tsx:153` | no | grid; or fill_form “Unit” (pick) |
| Point Schedule | field “Filter” | `pages/project/PointSchedule.tsx:159` | yes: fill_form | grid; or fill_form “Filter” |
| Point Schedule | toggle “Suggestions” | `pages/project/PointSchedule.tsx:161` | new | grid; or press “Suggestions” (toggle) |
| Point Schedule | button “Accept” | `pages/project/PointSchedule.tsx:164` | partly: only after fill_form typed a field | grid; or press “Accept” |
| Point Schedule | button “Delete” | `pages/project/PointSchedule.tsx:165` | partly: only after fill_form typed a field | grid; or press “Delete” |
| Point Schedule | button “Add” | `pages/project/PointSchedule.tsx:166` | partly: only after fill_form typed a field | grid; or press “Add” |
| Point Schedule | field “Class, e.g. Mixed_Air_Temperature_Sensor” | `pages/project/PointSchedule.tsx:217` | yes: fill_form | grid; or fill_form “Class, e.g. Mixed_Air_Temperature_Sensor” |
| Point Schedule | choice “Point type” | `pages/project/PointSchedule.tsx:219` | no | grid; or fill_form “Point type” (pick) |
| Point Schedule | field “Description” | `pages/project/PointSchedule.tsx:220` | yes: fill_form | grid; or fill_form “Description” |
| Point Schedule | field “Why (the document, a note)” | `pages/project/PointSchedule.tsx:222` | yes: fill_form | grid; or fill_form “Why (the document, a note)” |
| Point Schedule | button “Add the point” | `pages/project/PointSchedule.tsx:223` | partly: only after fill_form typed a field | grid; or press “Add the point” |
| Point Schedule | choice “Controller profile” | `pages/project/PointSchedule.tsx:241` | no | grid; or fill_form “Controller profile” (pick) |
| Point Schedule | other “Order list ( items)” | `pages/project/PointSchedule.tsx:254` | no | grid; or press “Order list ( items)” |
| Point Schedule | field “Controls contractor” | `pages/project/PointSchedule.tsx:258` | yes: fill_form | grid; or fill_form “Controls contractor” |
| Point Schedule | button “Set” | `pages/project/PointSchedule.tsx:259` | partly: only after fill_form typed a field | grid; or press “Set” |
| Point Schedule | button “(computed label)” | `pages/project/PointSchedule.tsx:274` | partly: only after fill_form typed a field | grid; or press “(computed label)” |
| Point Schedule | link “(computed label)” | `pages/project/PointSchedule.tsx:298` | no | grid; or press “(computed label)” |
| Point Schedule | button “Rebuild ( )” | `pages/project/PointSchedule.tsx:302` | partly: only after fill_form typed a field | grid; or press “Rebuild ( )” |
| Project Layout | link “Build” | `pages/project/ProjectLayout.tsx:55` | new | press “Build” |
| Project Layout | button “(computed label)” | `pages/project/ProjectLayout.tsx:63` | partly: only after fill_form typed a field | press “(computed label)” |
| Project Layout | button “(computed label)” | `pages/project/ProjectLayout.tsx:105` | partly: only after fill_form typed a field | press “(computed label)” |
| Project Layout | link “(computed label)” | `pages/project/ProjectLayout.tsx:161` | no | press “(computed label)” |
| Project Layout | link “(computed label)” | `pages/project/ProjectLayout.tsx:172` | no | press “(computed label)” |
| Project Tribal | button “(computed label)” | `pages/project/ProjectTribal.tsx:76` | new | press “(computed label)” |
| Project Tribal | link “Approve or reject them” | `pages/project/ProjectTribal.tsx:112` | no | press “Approve or reject them” |
| Project Tribal | link “Shared tribal knowledge, above all projects” | `pages/project/ProjectTribal.tsx:129` | no | press “Shared tribal knowledge, above all projects” |
| Project Tribal | upload “file picker” | `pages/project/ProjectTribal.tsx:160` | new | exception: choosing a file on the computer needs the person's own click (a browser opens its file picker only from a real click); say “use the example's …” (use_document) for a file the app already has |
| Project Tribal | button “(computed label)” | `pages/project/ProjectTribal.tsx:161` | new | press “(computed label)” |
| Project Tribal | field “Name and role, e.g. Sam, facilities lead” | `pages/project/ProjectTribal.tsx:256` | yes: fill_form | fill_form “Name and role, e.g. Sam, facilities lead” |
| Project Tribal | button “Start the interview” | `pages/project/ProjectTribal.tsx:259` | new | press “Start the interview” |
| Project Tribal | button “Answer in writing instead” | `pages/project/ProjectTribal.tsx:264` | new | press “Answer in writing instead” |
| Project Tribal | button “End and write it up” | `pages/project/ProjectTribal.tsx:278` | new | press “End and write it up” |
| Project Tribal | button “Discard” | `pages/project/ProjectTribal.tsx:279` | new | press “Discard” |
| Project Tribal | button “Close” | `pages/project/ProjectTribal.tsx:316` | new | press “Close” |
| Project Tribal | toggle “(computed label)” | `pages/project/ProjectTribal.tsx:323` | new | press “(computed label)” (toggle) |
| Project Tribal | field “The author, or leave empty for you” | `pages/project/ProjectTribal.tsx:331` | new | fill_form “The author, or leave empty for you” |
| Project Tribal | button “File the” | `pages/project/ProjectTribal.tsx:333` | new | press “File the” |
| Project Tribal | link “Open” | `pages/project/ProjectTribal.tsx:362` | new | press “Open” |
| Project Tribal | link “Download” | `pages/project/ProjectTribal.tsx:363` | new | press “Download” |
| Project Tribal | link “In Documents” | `pages/project/ProjectTribal.tsx:364` | new | press “In Documents” |
| Project Tribal | link “(computed label)” | `pages/project/ProjectTribal.tsx:378` | new | press “(computed label)” |
| Project Tribal | field “Name and role, e.g. Sam, facilities lead” | `pages/project/ProjectTribal.tsx:418` | yes: fill_form | fill_form “Name and role, e.g. Sam, facilities lead” |
| Project Tribal | field “(computed label)” | `pages/project/ProjectTribal.tsx:422` | yes: fill_form | fill_form “(computed label)” |
| Project Tribal | button “File the answers” | `pages/project/ProjectTribal.tsx:426` | partly: only after fill_form typed a field | press “File the answers” |
| Projects | button “(computed label)” | `pages/Projects.tsx:74` | new | press “(computed label)” |
| Projects | link “(computed label)” | `pages/Projects.tsx:116` | new | press “(computed label)” |
| Projects | link “Review” | `pages/Projects.tsx:117` | new | press “Review” |
| Projects | link “(computed label)” | `pages/Projects.tsx:141` | new | press “(computed label)” |
| Projects | link “(computed label)” | `pages/Projects.tsx:155` | new | press “(computed label)” |
| Projects | link “Open the graph” | `pages/Projects.tsx:198` | new | press “Open the graph” |
| Projects | link “Open the review” | `pages/Projects.tsx:199` | new | press “Open the review” |
| Projects | button “Remove building…” | `pages/Projects.tsx:201` | new | press “Remove building…” |
| Projects | link “Open the setup” | `pages/Projects.tsx:217` | new | press “Open the setup” |
| Projects | button “Remove building…” | `pages/Projects.tsx:219` | new | press “Remove building…” |
| Projects | other “(computed label)” | `pages/Projects.tsx:271` | new | press “(computed label)” |
| Projects | button “Add a building” | `pages/Projects.tsx:276` | partly: only after fill_form typed a field | press “Add a building” |
| Remove Building | other “press key Escape or Cancel: closes the dialog” | `pages/projects/RemoveBuilding.tsx:23` | new | press key Escape or Cancel: closes the dialog |
| Remove Building | field “Building name, to confirm” | `pages/projects/RemoveBuilding.tsx:39` | new | fill_form “Building name, to confirm” |
| Remove Building | button “Cancel” | `pages/projects/RemoveBuilding.tsx:45` | new | press “Cancel” |
| Remove Building | button “Remove building” | `pages/projects/RemoveBuilding.tsx:46` | new | press “Remove building” |
| Report | field “(computed label)” | `feedback/Report.tsx:18` | new | fill_form “(computed label)” |
| Report | button “Done” | `feedback/Report.tsx:69` | new | press “Done” |
| Report | button “Open it in My feedback” | `feedback/Report.tsx:70` | new | press “Open it in My feedback” |
| Report | button “Discard” | `feedback/Report.tsx:83` | new | press “Discard” |
| Report | button “Keep as a draft” | `feedback/Report.tsx:84` | new | press “Keep as a draft” |
| Report | button “(computed label)” | `feedback/Report.tsx:85` | new | press “(computed label)” |
| Report | button “Close and keep as a draft” | `feedback/Report.tsx:86` | new | press “Close and keep as a draft” |
| Report | button “(computed label)” | `feedback/Report.tsx:105` | new | press “(computed label)” |
| Report | button “Add a point” | `feedback/Report.tsx:112` | new | press “Add a point” |
| Report | button “(computed label)” | `feedback/Report.tsx:121` | new | press “(computed label)” |
| Requests | field “Your question” | `pages/admin/Requests.tsx:52` | new | fill_form “Your question” |
| Requests | button “Send the question” | `pages/admin/Requests.tsx:54` | new | press “Send the question” |
| Requests | button “Approve A” | `pages/admin/Requests.tsx:60` | new | press “Approve A” |
| Requests | button “Ask a question” | `pages/admin/Requests.tsx:61` | new | press “Ask a question” |
| Requests | button “Decline D” | `pages/admin/Requests.tsx:63` | new | press “Decline D” |
| Requests | button “(computed label)” | `pages/admin/Requests.tsx:68` | new | press “(computed label)” |
| Requests | button “Approve all” | `pages/admin/Requests.tsx:153` | new | press “Approve all” |
| Requests | option “(computed label)” | `pages/admin/Requests.tsx:157` | new | fill_form (pick “(computed label)”) |
| Review | button “(computed label)” | `pages/project/Review.tsx:151` | partly: only after fill_form typed a field | review (accept, reject, fix class) / set_class; or press “(computed label)” |
| Review | button “vs” | `pages/project/Review.tsx:154` | partly: only after fill_form typed a field | review (accept, reject, fix class) / set_class; or press “vs” |
| Review | button “Show everything” | `pages/project/Review.tsx:181` | new | review (accept, reject, fix class) / set_class; or press “Show everything” |
| Review | button “(computed label)” | `pages/project/Review.tsx:200` | partly: only after fill_form typed a field | review (accept, reject, fix class) / set_class; or press “(computed label)” |
| Review | toggle “Needs a look” | `pages/project/Review.tsx:202` | new | review (accept, reject, fix class) / set_class; or press “Needs a look” (toggle) |
| Review | field “Filter the list” | `pages/project/Review.tsx:208` | yes: fill_form | review (accept, reject, fix class) / set_class; or fill_form “Filter the list” |
| Review | button “Accept A” | `pages/project/Review.tsx:212` | partly: only after fill_form typed a field | review (accept, reject, fix class) / set_class; or press “Accept A” |
| Review | button “Fix class F” | `pages/project/Review.tsx:215` | partly: only after fill_form typed a field | review (accept, reject, fix class) / set_class; or press “Fix class F” |
| Review | button “Reject R” | `pages/project/Review.tsx:219` | partly: only after fill_form typed a field | review (accept, reject, fix class) / set_class; or press “Reject R” |
| Review | button “Accept the agreed” | `pages/project/Review.tsx:221` | partly: only after fill_form typed a field | review (accept, reject, fix class) / set_class; or press “Accept the agreed” |
| Review | field “Type a class, e.g. Supply_Air_Temperature_Sensor” | `pages/project/Review.tsx:261` | yes: fill_form | review (accept, reject, fix class) / set_class; or fill_form “Type a class, e.g. Supply_Air_Temperature_Sensor” |
| Review | button “(computed label)” | `pages/project/Review.tsx:270` | partly: only after fill_form typed a field | review (accept, reject, fix class) / set_class; or press “(computed label)” |
| Search palette | other “press key Escape: closes the search” | `shell/Palette.tsx:29` | no | press key Escape: closes the search |
| Sequences | button “Read” | `pages/project/Sequences.tsx:66` | partly: simulate | simulate; or press “Read” |
| Sequences | button “Simulate” | `pages/project/Sequences.tsx:67` | partly: simulate | simulate; or press “Simulate” |
| Sequences | button “(computed label)” | `pages/project/Sequences.tsx:75` | partly: simulate | simulate; or press “(computed label)” |
| Sequences | row “s.counts” | `pages/project/Sequences.tsx:107` | partly: simulate | simulate; or grid open / select rows |
| Sequences | button “applies to units · setpoints” | `pages/project/Sequences.tsx:180` | partly: simulate | simulate; or press “applies to units · setpoints” |
| Sequences | button “Simulate on” | `pages/project/Sequences.tsx:190` | new | simulate; or press “Simulate on” |
| Set Password | link “Go to sign in” | `auth/SetPassword.tsx:89` | new | press “Go to sign in” |
| Set Password | field “Email” | `auth/SetPassword.tsx:98` | new | fill_form “Email” |
| Set Password | field “New password” | `auth/SetPassword.tsx:101` | new | fill_form “New password” |
| Set Password | field “Same password again” | `auth/SetPassword.tsx:106` | new | fill_form “Same password again” |
| Set Password | button “Set password and sign in” | `auth/SetPassword.tsx:111` | new | press “Set password and sign in” |
| Settings | other “(computed label)” | `pages/Settings.tsx:39` | new | press “(computed label)” |
| Settings | button “(computed label)” | `pages/Settings.tsx:61` | new | press “(computed label)” |
| Settings | link “See your journal on the Memory page” | `pages/Settings.tsx:66` | new | press “See your journal on the Memory page” |
| Settings | link “Open a building” | `pages/Settings.tsx:75` | new | press “Open a building” |
| Settings | link “User guide” | `pages/Settings.tsx:81` | new | press “User guide” |
| Settings | link “Workflow” | `pages/Settings.tsx:82` | new | press “Workflow” |
| Settings | link “Use cases” | `pages/Settings.tsx:83` | new | press “Use cases” |
| Shell Parts | link “Admin” | `auth/ShellParts.tsx:19` | new | press “Admin” |
| Shell Parts | button “Sign out” | `auth/ShellParts.tsx:32` | new | press “Sign out” |
| Tables (every table page) | row “(computed label)” | `pages/shared/Table.tsx:38` | no | grid; or grid open / select rows |
| Tables (every table page) | button “(computed label)” | `pages/shared/Table.tsx:64` | partly: only after fill_form typed a field | grid; or press “(computed label)” |
| Top bar and rail | button “(computed label)” | `shell/BuildingSwitcher.tsx:19` | new | press “(computed label)” |
| Top bar and rail | link “(computed label)” | `shell/BuildingSwitcher.tsx:43` | new | press “(computed label)” |
| Top bar and rail | button “(computed label)” | `shell/BuildingSwitcher.tsx:50` | new | press “(computed label)” |
| Top bar and rail | button “(computed label)” | `shell/BuildingSwitcher.tsx:58` | new | press “(computed label)” |
| Top bar and rail | link “(computed label)” | `shell/Shell.tsx:71` | yes: navigate | navigate; or press “(computed label)” |
| Top bar and rail | link “(computed label)” | `shell/Shell.tsx:84` | yes: navigate | navigate; or press “(computed label)” |
| Top bar and rail | button “Theme” | `shell/Shell.tsx:105` | no | navigate; or press “Theme” |
| Top bar and rail | button “(computed label)” | `shell/Shell.tsx:110` | partly: only after fill_form typed a field | navigate; or press “(computed label)” |
| Top bar and rail | button “(computed label)” | `shell/Shell.tsx:126` | partly: only after fill_form typed a field | navigate; or press “(computed label)” |
| Top bar and rail | link “Settings” | `shell/Shell.tsx:131` | new | navigate; or press “Settings” |
| Top bar and rail | link “My feedback” | `shell/Shell.tsx:132` | new | navigate; or press “My feedback” |
| Top bar and rail | link “Come build with us” | `shell/Shell.tsx:133` | new | navigate; or press “Come build with us” |
| Top bar and rail | toggle “(computed label)” | `shell/Shell.tsx:137` | new | navigate; or press “(computed label)” (toggle) |
| Top bar and rail | link “User guide” | `shell/Shell.tsx:142` | new | navigate; or press “User guide” |
| Top bar and rail | link “Workflow” | `shell/Shell.tsx:143` | new | navigate; or press “Workflow” |
| Top bar and rail | link “Use cases” | `shell/Shell.tsx:144` | new | navigate; or press “Use cases” |
| Top bar and rail | button “What’s new” | `shell/Shell.tsx:145` | new | navigate; or press “What’s new” |
| Top bar and rail | link “Skip to the page” | `shell/Shell.tsx:252` | new | navigate; or press “Skip to the page” |
| Top bar and rail | button “Menu” | `shell/Shell.tsx:254` | no | navigate; or press “Menu” |
| Top bar and rail | link “Graph Builder” | `shell/Shell.tsx:258` | yes: navigate | navigate; or press “Graph Builder” |
| Top bar and rail | link “Build with us” | `shell/Shell.tsx:265` | new | navigate; or press “Build with us” |
| Top bar and rail | toggle “Agent ⌘J” | `shell/Shell.tsx:270` | no | navigate; or press “Agent ⌘J” (toggle) |
| Top bar: cost | button “(computed label)” | `costs/Cost.tsx:69` | partly: only after fill_form typed a field | press “(computed label)” |
| Top bar: cost | other “not a control: keeps a click inside the cost popover” | `costs/Cost.tsx:76` | no | not a control (keeps a click inside the cost popover) |
| Top bar: cost | link “Open the Cost tab: every call, against the other buildings” | `costs/Cost.tsx:77` | no | press “Open the Cost tab: every call, against the other buildings” |
| Tree | field “Find equipment, points or classes ( / )” | `pages/project/Tree.tsx:108` | yes: fill_form | fill_form “Find equipment, points or classes ( / )” |
| Tree | button “Collapse” | `pages/project/Tree.tsx:111` | partly: only after fill_form typed a field | press “Collapse” |
| Tree | option “>” | `pages/project/Tree.tsx:118` | no | fill_form (pick “>”) |
| Tree | other “(computed label)” | `pages/project/Tree.tsx:128` | no | not a control (a leaf has nothing to open) |
| Tree | button “(computed label)” | `pages/project/Tree.tsx:148` | no | press “(computed label)” |
| Tree | button “hasDoc(e.prov.source_file) && ( ev.stopPropagation(); src.op…” | `pages/project/Tree.tsx:174` | partly: only after fill_form typed a field | press “hasDoc(e.prov.source_file) && ( ev.stopPropagation(); src.op…” |
| Tree | button “Where this link was read” | `pages/project/Tree.tsx:177` | new | press “Where this link was read” |
| Tree | button “Ask the agent about it” | `pages/project/Tree.tsx:242` | partly: only after fill_form typed a field | press “Ask the agent about it” |
| Tree | link “Open in 3D” | `pages/project/Tree.tsx:243` | no | press “Open in 3D” |
| Tribal knowledge | link “This project's notes and rules” | `pages/shared/Tribal.tsx:51` | no | press “This project's notes and rules” |
| Tribal knowledge | button “Look for patterns” | `pages/shared/Tribal.tsx:65` | partly: only after fill_form typed a field | press “Look for patterns” |
| Tribal knowledge | button “Re-run the mapper now” | `pages/shared/Tribal.tsx:71` | partly: only after fill_form typed a field | press “Re-run the mapper now” |
| Tribal knowledge | link “(computed label)” | `pages/shared/Tribal.tsx:102` | no | press “(computed label)” |
| Tribal knowledge | button “Approve” | `pages/shared/Tribal.tsx:163` | partly: only after fill_form typed a field | press “Approve” |
| Tribal knowledge | button “Reject” | `pages/shared/Tribal.tsx:164` | partly: only after fill_form typed a field | press “Reject” |
| Tribal knowledge | field “Why not? (kept with the rejection)” | `pages/shared/Tribal.tsx:165` | yes: fill_form | fill_form “Why not? (kept with the rejection)” |
| Twin | button “Tree” | `pages/project/Twin.tsx:82` | yes: set_view | set_view / show_floor; or press “Tree” |
| Welcome Tour | toggle “(computed label)” | `welcome/WelcomeTour.tsx:80` | new | press “(computed label)” (toggle) |
| Welcome Tour | button “Skip the tour” | `welcome/WelcomeTour.tsx:83` | new | press “Skip the tour” |
| Welcome Tour | tab “(computed label)” | `welcome/WelcomeTour.tsx:91` | new | press “(computed label)” |
| Welcome Tour | button “(computed label)” | `welcome/WelcomeTour.tsx:110` | new | press “(computed label)” |
| Welcome Tour | button “(computed label)” | `welcome/WelcomeTour.tsx:120` | new | press “(computed label)” |
| Welcome Tour | button “(computed label)” | `welcome/WelcomeTour.tsx:126` | new | press “(computed label)” |
| Welcome Tour | button “Back” | `welcome/WelcomeTour.tsx:127` | new | press “Back” |
| Welcome Tour | button “Get started” | `welcome/WelcomeTour.tsx:129` | new | press “Get started” |
| Welcome Tour | button “(computed label)” | `welcome/WelcomeTour.tsx:130` | new | press “(computed label)” |
| parts | choice “What kind of point this is” | `feedback/parts.tsx:24` | new | fill_form “What kind of point this is” (pick) |
| parts | button “(computed label)” | `feedback/parts.tsx:37` | new | press “(computed label)” |
| parts | link “(computed label)” | `feedback/parts.tsx:57` | new | press “(computed label)” |
| parts | button “(computed label)” | `feedback/parts.tsx:58` | new | press “(computed label)” |
| parts | upload “file picker” | `feedback/parts.tsx:68` | new | exception: choosing a file on the computer needs the person's own click (a browser opens its file picker only from a real click); say “use the example's …” (use_document) for a file the app already has |
| parts | button “(computed label)” | `feedback/parts.tsx:69` | new | press “(computed label)” |

<!-- voice-coverage:end -->
