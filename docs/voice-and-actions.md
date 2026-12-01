# Agent actions and voice commands (D4)

What `docs/plan-delivery.md` §6.3 asked for, as built. The agent (typed or spoken) drives the screen with receipts
and Undo, proposes edits that wait for a person, and takes voice in two ways: push-to-talk and a hands-free call.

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
- **Every control has a voice command.** `COVERAGE` in `agent/actions.py` maps each control the React pages and the
  viewers show to the tool call that drives it; `tests/test_agent_actions.py` checks it against the viewers' command
  lists and the twin's buttons, so a new control without a voice command fails the tests.
- **The digital twin** now takes viewer commands too (`show_floor`, `select`, `focus`, `highlight`, `set_view`): a
  separate small commit, documented in `docs/viewer-commands.md`.

- **`simulate`** runs a sequence of operation on the graph, step by step: it opens Sequences in Simulate on the
  sequence for the unit or sequence named (`of`: "VAV 1-2-81" gives VAV zone control; empty: the one on screen) and
  plays it. `stop` pauses, `step` goes to a step. The sequences viewer's `play`, `pause` and `seek` commands drive it
  (docs/viewer-commands.md), and the result lists what each step says, so the agent can tell the person what they
  are watching. On a unit's 3D view, `set_view play` still runs that view's simulated values.
- **`fill_form`** types dictated values into the fields of the page on screen ("let's add a new building, the name
  is Lakeside Clinic, the address is 12 Main Street": navigate to Add a building, then both fields in one call). A
  field is found by its label or hint; a choice list takes one of its options. It only types; it presses a button
  (`press`) only when the person asks. When a field is not found, the result lists the page's fields.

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
- Gemini Live closes a session that receives `clientContent` mid-call, so the screen state reaches the voice model in
  each screen tool's result (`screen_now`) instead of as context updates.
