# FAQ

Short answers to the questions people ask most.

## Getting started

### Do I need to know Brick or Haystack?

No. The app names things in plain words first and shows the formal class next to them. The [Glossary](/docs/glossary) explains the terms you will meet.

### Which building should I try first?

Open **Alpha** under Projects to see a finished graph. Then set up **Troop D Crime Lab** from **Add a building**: it has a document for every step and an answer key. See the [Quickstart](/docs/quickstart).

### What documents does the setup need?

Floor plans, equipment schedules and sequences of operation as PDFs, the controls submittal as a PDF, and the BMS point export as a CSV. Each step is optional: read what you have. See [Guided setup](/docs/guided-setup).

## Trust

### Why is something still "proposed"?

Because nobody has confirmed it and the reader wasn't sure enough to confirm it alone. Only a calibrated confidence of 0.9 or more confirms a fact without a person. Everything else waits in [Review](/docs/review).

### Two documents agree. Why isn't it confirmed?

On purpose. Two documents agreeing is shown, with the combined confidence, and you can accept every agreed item in one click. The expert decides.

### Where did this fact come from?

Click its source in Review, the Tree or the agent's answer: the document opens at that place. Every fact keeps its source, method, confidence and status.

### Can the agent change my graph?

No. It can propose a change, which waits as a card in the dock and at the top of Review until a person confirms it.

### Does the app write to our BMS or Niagara station?

Only when you ask. On the Niagara page, tags go into a copy of the station, after you see the change and confirm it, and every write is logged. Files the app generates for import are outputs, not write-back.

## Working in the app

### I fixed the same thing twice. Do I have to keep doing it?

No. The app asks **Save this as a rule?** after the second time. Choose the scope (this project, a contractor or everywhere) and the next reading applies it. See [Shared knowledge](/docs/shared-knowledge).

### A deliverable says "Stale". What do I do?

Something it used changed since it was built; the card says what. Press **Rebuild stale**, or tick **Rebuild automatically**. See [Outputs and deliverables](/docs/outputs).

### A document was revised. Do I start over?

No. Upload the new revision on the project's **Changes** page: the app lists what it changes in the graph and everything that touches, and nothing moves until you accept. In the setup, replacing a file reads its step again and keeps your answers.

### Where are a building's own documents?

On the project's **Documents** page, in the **Knowledge** group. The **Documentation** area in the left rail is this user guide.

### How do I share a link to part of these docs?

Every section has its own address, such as `/docs/commands`. Hover a heading and click the link icon next to it: the address with that heading is copied.

## The agent

### Which model answers me?

Claude Opus 5.5, on Vertex AI in our Google Cloud project, unless you pick another model under the agent's box. Voice runs on Gemini Live and hands reasoning to Opus.

### Why does a command ask me which item?

Nothing was selected and you typed no item. Rather than run on the whole building (slow, costly and rarely what you meant), it asks, with buttons. Type `building` after the command to run it on everything. See [Commands](/docs/commands).

### Can I change what a command does?

Yes, on **Shared knowledge › Memory › Commands**. Press **Edit**, change it, say why, and propose it. It runs once a person approves it. See [Commands](/docs/commands#edit-a-command).

### Can I do everything by voice?

Nearly. Voice reaches every button, tab, field and table a click reaches, runs the commands, and answers questions. Two things need your hands: choosing a file from your computer, and dragging the agent panel's edge (say "make the agent panel wider" instead). See [Voice](/docs/agent#voice).

### Does voice record me?

Audio goes straight from your browser to Gemini Live and never through our server. The transcript, not the audio, goes to your journal, and only if you agreed to be recorded.

## Cost and accuracy

### What does a building cost in model calls?

The project's **Cost** page shows it, per step, job and model, and per 1,000 points. Every call is logged; nothing is estimated. Model use isn't capped while calls are billed to our Google Cloud project.

### How accurate is it?

**Overview › Accuracy** shows it per AI job, against an 85% floor, and how right the auto-accept band is. See [Accuracy and cost](/docs/accuracy-and-cost).

### What isn't built yet?

Live BMS values (so "running as designed right now" is always unknown), Niagara and CPO Studio adapters that import directly, and the live state layer of the digital twin. The app says when something isn't available for a project.

### How do I tell you what works and what doesn't?

Use **Feedback** in the top bar, on any page. **Feedback mode** is about what is on screen: a green frame appears, and the panel on the right keeps each thing you type or say as a note, with the screen it was made on. Hold Alt and click something to point at it; drop a file anywhere to attach it. **Interview mode** is about what you need from the app: you talk freely, by voice or typed, and the agent asks a few questions to understand each point and sums it up for you to confirm. Both end in a report you can change; nothing is sent until you press Send. **Feedback** in the left rail shows what you sent and where each point stands.

### A colleague wants to try it. How do they get in?

On the sign-in page they choose **Ask for early access** and give their work email, their name and what they would test. The admin answers in the app and sends them a link to set a password. The app itself sends no email.
