# The agent and voice

The agent is the panel on the right of every page. It reads the knowledge graph and the project's documents, cites every fact with how far to trust it, drives the screen when you ask, and never changes anything on its own.

Press `kbd:⌘J` (or the **Agent** button in the top bar) to show or hide it. Drag its left edge to make it wider.

## Ask a question

1. Type in the box at the bottom and press `kbd:Enter`. `kbd:Shift` + `kbd:Enter` starts a new line.
2. The answer streams in. Each step the agent takes (a graph lookup, a document read) shows as a line in plain words.
3. Every fact carries a **citation**: click it to open the document at that place, or to show the item in the app.

With an empty conversation, the dock suggests questions that fit what you are looking at. For example, with a unit selected:

```text
What feeds AHU-2, all the way to the plant?
Which points is AHU-2 missing, and how sure is the graph about the ones it has?
What do the sequences say about AHU-2?
```

Without a project open, it answers about the app and your projects:

```text
Which projects do I have, and how far along is each one?
```

## What it knows you are looking at

The chips above the box show what the agent is told about your screen: the project, the page, and what you selected (a unit in the twin, a node in the graph, rows in Review). You don't need to name it: "is this complete?" means the thing in the chips.

## Trust words

After each cited fact the agent says how far to trust it:

| Word | Meaning |
|---|---|
| *verified* | A person confirmed it. |
| *agreed* | Two sources state it. |
| *stated* | A design document says so: intent, not necessarily as built. |
| *accepted* | One source, confirmed by the auto-accept rule (calibrated confidence of 0.9 or more). |
| *likely* | Proposed, fairly sure. |
| *unsure* | Proposed, a guess to check. |

A citation the app could not match to anything the agent actually read is struck through.

The agent answers from the project's own documents. Asked how a unit is controlled, it reads that building's sequence, not how such units usually work.

## Models

The agent's answers come from **Claude Opus 5.5** on Vertex AI in our Google Cloud project. Under the box:

- the first picker sets how hard it thinks: **Auto-route**, **Quick** or **Thorough**;
- the second picks the model: **Auto**, or a Gemini model (**Argon**, **Hydrogen**) or **Opus** by name.

Every model call is logged with its cost. Past conversations are under the clock button at the top of the dock; the pencil starts a new one.

## Screen actions

Ask the agent to show you something and it drives the app:

| Action | Example |
|---|---|
| Open a page | "open the point schedule", "go to Review" |
| Show a floor | "show me level 2" |
| Select or highlight | "highlight the chillers" |
| Focus the 3D view | "zoom to AHU-1" |
| Change a view | "explode the AHU", "X-ray", "section", "labels on", "play" |
| Run a sequence | "run a simulation of VAV 1-2-81" opens Sequences and plays it step by step |
| Fill a form | "add a new building, the name is Lakeside Clinic, the address is 12 Main Street" |
| Open a document | "open the sequences at the AHU section" |

Each action leaves a **receipt** line in the dock with an **Undo** button, which goes back to the page, floor, selection and view from before.

The agent fills fields but presses a button only when you ask it to.

## Edit proposals

The agent can suggest a change to the graph: add or remove a unit, swap a model ("swap the chillers for Carrier 30XV"), move or rename a point, add a point. It never applies one itself.

1. The proposal shows as a card in the dock, and in a panel at the top of **Review**.
2. Read what it would change.
3. Press **Confirm**, or say or type a clear "yes". "Yes but…" or "maybe" doesn't count.

A confirmed proposal is stored as a person's decision (`method=human`), naming the proposal and how it was confirmed.

## Voice

Two buttons sit next to the send button:

- **Push to talk** (the microphone): hold it while you speak, release to send.
- **Call** (the bars): a hands-free conversation. Speak normally; a short pause ends your turn. Press it again, or **End**, to hang up.

A bar above the box shows the state: connecting, listening, working, speaking.

How it works today:

- Voice runs on **Gemini Live**, in one voice ("Charon", a calm male voice) in US English. Your browser talks to Gemini Live directly, so the audio never passes through our server.
- Quick screen commands ("show floor 2", "explode the AHU") are done by the voice model itself, usually in about a second.
- Anything that needs reasoning is handed to Claude Opus 5.5, and its answer shows in the dock and is read out.
- A spoken "yes" confirms the proposal on screen; the card says "Confirmed by voice" with the words heard.
- A slash command can be spoken too: saying "troubleshoot too cold" runs the same command as typing it. See [Commands](/docs/commands).
- Each session is logged like any model call. The transcript, never the audio, goes to your journal once you have agreed to be recorded.

> Try **Overview › Agent tour** for worked examples of voice commands, played on the real viewers.

## What it won't do

- Change the graph on its own. A change it suggests waits for a person.
- Write back to a source tool (a Niagara station) unless you ask, see the change and confirm it.
- Answer from live BMS values: the app has none yet, so "is it running as designed right now?" is always "unknown".
