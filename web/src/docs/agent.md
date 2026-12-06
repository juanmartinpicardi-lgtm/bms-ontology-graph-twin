# The agent and voice

The agent is the panel on the right of every page. It reads the knowledge graph and the project's documents, cites every fact with how far to trust it, drives the screen when you ask, and never changes anything on its own.

Press `kbd:⌘J`, or the **Agent** button in the top bar, to show or hide it. While it is hidden, the round agent button at the foot of the left rail opens it. Drag its left edge to make it wider.

## Ask a question

1. Type in the box at the bottom and press `kbd:Enter`. `kbd:Shift` + `kbd:Enter` starts a new line.
2. The answer streams in. Each step the agent takes (a graph lookup, a document read) shows as a line in plain words. When nothing new comes for a few seconds, a line under the answer says what it is doing and counts the seconds ("Asking Claude Opus 5.5 · 6 s").
3. Every fact carries a **citation**, named in plain words: a unit or point by its name, a link as "Waterside Chilled Water Plant feeds Airside AHU-2", a document by its file and page. Click it to open the document at that place, or to show the item in the app.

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

The chips above the box show what the agent is told about your screen: the building (by its name), the page, and what you selected (a unit in the twin, a node in the graph, rows in Review). On a building's pages the box says **Ask about** and the building's name. You don't need to name it: "is this complete?" means the thing in the chips.

The agent also reads the page itself: what the page is for, and its words as you see them (title, intro, headings, labels). So "what is this?" with nothing selected is answered about the page on screen, on any page. On a page outside a building (Overview, Feedback, Come build with us) the agent still knows the last building you opened, but it doesn't take that building as what you are looking at.

The agent reads one building at a time: the one on your screen. It never answers about one building with another building's data. When it finds nothing, it says which building it searched.

## While you set up a building

In **Projects › Add a building**, the agent reads that building's setup, even before it is a project. It knows what the building is, which steps are read, what each step found, and what waits for you.

```text
Where does this setup stand?
What is this EF-6?
Which questions should I answer first?
```

- **The selected item is "this".** Click a unit in **Built so far**, or an outline in the document, and ask "what is this device". You can also type the tag any way: `ef6`, `EF-6` and `EF 6` are the same unit.
- **It says where each thing was read**: the file, the sheet and the page. Click a citation to select that item in the setup.
- **It says what is only proposed.** A unit seen on a floor plan is *likely* until a schedule or your answer confirms it.
- **It says what is not known yet.** With only the floor plans read, a unit has a tag, a type and a place. Its make, model, capacity and connections come with the schedules, so the agent tells you which step would add them and does not guess.

Edit proposals and the graph's commands need a project: they start once you finish the setup.

## Attach files

Attach files to a message to ask about them: a drawing sheet, a scan, a photo of a nameplate, a point list, a note.

1. Click the paperclip in the box, drop files on the agent panel, or paste them.
2. Each file shows as a chip while it uploads. Click the cross to take it off.
3. Type your question and send. The files show on your message.

```text
Which exhaust fans are on this roof plan?
Does this photo match the schedule on page 2?
Which rows in this list have no room?
```

| File | How it is read |
|---|---|
| PDF, scans included | The pages themselves: drawings, tables, notes and text. The first 40 pages of a long file; the agent reads the text of later pages when you ask about them. |
| Images (PNG, JPG, WebP, GIF, BMP, TIFF) | The image itself. Very large images are made smaller first. |
| Tables (CSV, TSV, XLSX) | Each sheet's size and header, and its first 200 rows. The agent reads further rows, or searches them, when the question needs it. |
| Text (TXT, Markdown, JSON, Word, PowerPoint, email) | The text. |

- **The answer cites the file and the page**, or the row of a table. Click the citation to open the file there.
- **Files stay with the conversation.** A later question in the same conversation still sees them. Deleting the conversation deletes its files.
- **Files are for the conversation only.** They are not added to the building's documents or its graph. To make a file part of the building, add it in the matching setup step or in **Project › Documents**; what is read from it there waits in Review.
- **Limits.** 20 MB a file and 8 files a message. CAD and BIM files (DWG, RVT, IFC) and Niagara stations can't be read: attach a PDF print instead. A file that is too big or of another type is refused with the reason.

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

The agent's answers come from **Claude Opus 5.5** on Vertex AI in our Google Cloud project. One picker under the box sets who answers and how long it thinks:

- **Auto** lets the app choose; **Auto, quick answers** and **Auto, thinks longer** lean one way;
- a model by name (Opus, or a Gemini model such as Argon or Hydrogen) answers the whole turn.

The same picker is on the **Settings** page. Every model call is logged with its cost.

A conversation belongs to its building: opening another building starts a new one, and the earlier one waits under **Earlier conversations** (the clock button at the top of the dock). The pencil starts a new conversation.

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
| Press a button | "open the notes page and add a note", "next step" |
| Work a table | "filter the table on VAV", "sort it by confidence", "select the first three rows" |
| Review items | "accept them", "reject the selected rows" |
| Get a deliverable | "download the point list" |

Each action leaves a **receipt** line in the dock with an **Undo** button where a click has one: the page, floor, selection and view go back to how they were.

The agent fills fields but presses a button only when you ask it to. Several steps in one sentence ("open Review, filter on VAV and accept the first five") run one after the other, each with its own receipt.

### When a name fits several things

"Open the chiller" when there are three: nothing changes on screen, and the agent asks **"Which one: CH-1, CH-2 or CH-3?"**. Answer with the name, "the second one" or "any". It never picks one for you. "The chillers", plural, means all of them.

### Changes wait for your yes

Anything the agent does that would save something (accept review items, add a note, build a deliverable, start an example building) is held first, whether you typed the request or said it:

1. A **Waits for your yes** card shows in the dock, saying what will change. Nothing has changed yet.
2. Press **Confirm**, or say or type a clear "yes". "No", **Cancel**, anything else, or two minutes without an answer drops it.
3. With the dock closed, the same question shows as a strip beside the agent button, with **Confirm** and **Cancel**.

Your own clicks are never held: only what the agent presses waits.

Typing into a field saves nothing. When the agent fills a form, it says nothing is saved yet. If you asked to add or save it, the agent then presses the form's save button ("Add the note"), and that press waits for your yes. A press that only opens a form ("Add a note") says nothing was sent and which fields opened. Typing in a search box is not a save.

### Deliverables by name

Ask for a file the way you would say it. "Point list", "points list", "I/O list" and "point schedule" all find the point schedule when it is built, or else the PDF point list in **Data tables**. The I/O plan, the controllers to order, the Brick model, the equipment list, the graphics, the model cost, the Niagara files, the test report and the change list are found the same way.

- A file that isn't built yet is built first, and that build waits for your yes. The download follows.
- A file this building can't make: the agent says so, and why, in one sentence, and offers what exists.

## Edit proposals

The agent can suggest a change to the graph: add or remove a unit, swap a model ("swap the chillers for Carrier 30XV"), move or rename a point, add a point. It never applies one itself.

1. The proposal shows as a card in the dock, and in a panel at the top of **Review**.
2. Read what it would change.
3. Press **Confirm**, or say or type a clear "yes". "Yes but…" or "maybe" doesn't count.

A confirmed proposal is stored as a person's decision (`method=human`), naming the proposal and how it was confirmed.

## Voice

Almost anything you can do with clicks and typing, you can do by speaking. Two buttons sit next to the send button:

- **Push to talk** (the microphone): hold it while you speak, release to send.
- **Call** (the bars): a hands-free conversation. Speak normally; a short pause ends your turn. Press it again, or **End**, to hang up.

A bar above the box shows the state: connecting, listening, working, speaking. With the dock closed, a **Step 2 ·** strip beside the agent button shows the step it is on.

What you can say:

- **Anything on the screen.** Name a button, a tab, a field or a row the way you would read it: "open the tree", "filter the table on VAV", "switch to the light theme", "make the agent panel wider". The agent sees the page you are on, so "this" and "them" work.
- **Commands.** "Check AHU-2", "troubleshoot this", "explain this" or "what waits for review here" run the same [command](/docs/commands) as typing it, with the same answer in the chat.
- **Questions.** Anything that needs reasoning is handed to Claude Opus 5.5; its answer shows in the dock and is read out.

Voice follows the same rules as the rest of the agent: it asks which one when a name fits several, and every change waits for a spoken, typed or clicked yes (see [Changes wait for your yes](#changes-wait-for-your-yes)). A spoken yes confirms the card on screen, and the card says "Confirmed by voice" with the words heard.

If you ask for something else instead of answering, the change that was waiting is cancelled, as if you had closed a confirm dialog. Nothing was saved.

Two things still need your hands: choosing a file from your computer (say "use the example's floor plans" for an example building instead), and dragging the dock's edge (say "make the agent panel wider").

How it works:

- Voice runs on **Gemini Live**, in one voice ("Charon", a calm male voice) in US English. Your browser talks to Gemini Live directly, so the audio never passes through our server.
- Quick screen commands are done by the voice model itself, usually in a second or two.
- A long call keeps going: if the connection drops or reaches Gemini Live's time limit, the call picks up the same conversation where it left off.
- Each session is logged like any model call. The transcript, never the audio, goes to your journal once you have agreed to be recorded.

> Try **Overview › Agent tour** for worked examples of voice commands, played on the real viewers.

## What it won't do

- Change the graph on its own. A change it suggests waits for a person.
- Answer about one building from another building's data, or add an attached file to a project.
- Write back to a source tool (a Niagara station) unless you ask, see the change and confirm it.
- Answer from live BMS values: the app has none yet, so "is it running as designed right now?" is always "unknown".
