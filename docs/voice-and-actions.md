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

Last run (30 Nov 2026, after merging D5 and D7 wave 5; Alpha names + folders, `gemini-3.8-live` in `us`,
46 commands, $0.066 for 4 sessions):

- **46 of 46 did what they should**: the six done-when commands, spoken and typed; the heat exchanger and the
  Carrier 30XV swap each waited in Review as a proposal until the spoken "yes" confirmed it (via voice, words kept).
- **Latency, end of speech to screen change** (38 screen commands):

  | | n | p50 | p95 | within 2 s |
  |---|---|---|---|---|
  | all | 38 | 0.99 s | 2.62 s | 33 |
  | spoken | 19 | 1.14 s | 2.70 s | 16 |
  | typed | 19 | 0.52 s | 2.23 s | 17 |
  | no 3D view loading | 31 | 0.81 s | 1.34 s | 31 |
  | the voice model's part | 38 | 0.73 s | 1.19 s | 38 |

- **What goes over 2 s**: only "explode the AHU" from the twin (5 runs, 2.1 to 4.3 s), because the 3D unit view
  loads (1.3 to 2.9 s of screen work after a 0.4 to 1.4 s model turn). The first spoken "explode" of a session can
  load the viewer from cold (over 8 s in headless Chrome): the call does not wait for it (the model is told the view
  is still loading) and the receipt shows when the screen changes. Earlier runs also saw one slow model turn (8.5 s).
- So: every command that does not load a 3D view is within the 2 s target, and so is the median overall; p95 overall
  is 2.6 s. The next step to bring it down is loading the unit view ahead of the command.

## Known limits

- The first "explode the AHU" from another page loads the 3D unit view from cold; that load, not the voice model,
  is what goes over 2 s. Once the viewer is open, the same command is within the target.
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
