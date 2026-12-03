# Shared knowledge

What one project teaches should help the next. The **Shared knowledge** area holds what every project reuses: the knowledge model, the team's tribal knowledge, the equipment library and the app's memory.

## Knowledge model

**Shared knowledge › Knowledge model** shows the definitions every project uses, measured on a project you pick:

| Tab | Shows |
|---|---|
| Classes | The classes, with their subclasses, templates and example names from the project. With an answer key, how often the mapper confused one class with another. |
| Templates | What a typical unit should have, and point classes that fit no slot. |
| Unknown words | Words in point names the name rules don't know yet. |
| Relations | Equipment-to-equipment links in the graph, grouped by class. |
| Missing from the model | Things the project has that the model doesn't. |
| Conventions | The layers on top of the model: a contractor's, a customer's, a site's. |

The knowledge model itself lives in the repository (`knowledge_model/`) and is changed there, by a developer, with the tests.

## Tribal knowledge

Tribal knowledge is what engineers, operators and contractors know that no document says.

- **Per building**: the project's **Notes** and **Tribal knowledge** pages. Notes travel with the graph as context; conventions and rules change how names are read. On the Tribal knowledge page you add it three ways: drop a document, hold a live voice interview (the interviewer mostly listens and asks one short question at a time; the audio is not kept), or answer the questions in writing. A model proposes notes and naming rules from what was given, each with the words it comes from, and nothing is filed until you tick it. The app keeps it all in one Markdown document, listed on the building's Documents page.
- **Shared**: **Shared knowledge › Tribal knowledge** holds conventions proposed from review fixes. When the same fix is made on many points, it becomes a proposal with its evidence and a dry run. Press **Approve** or **Reject**; a rejection is remembered, so it isn't proposed again. **Look for patterns** scans every project's review fixes now.

## Equipment library

**Shared knowledge › Equipment library** holds what we know about each make and model: its manufacturer's documents, the protocols it speaks, its point list, and the inputs and outputs of controllers and I/O modules (the I/O plan sizes panels with these).

When a person confirms a model swap the library doesn't know, a **proposed** entry appears here for a person to approve or reject. Each decision is saved with the person's name.

## Memory

**Shared knowledge › Memory** is what the app learned from people's work and from tribal knowledge, for every project. Its tabs:

| Tab | Holds |
|---|---|
| Rules | Rules that change how documents are read and outputs are built. Each was saved by a person's click, for the scope they chose. |
| Remembered | Facts, preferences, principles and warnings. They don't change outputs; the agent reads them. |
| Skills | Procedures written as skills: when to use them, the steps, the pitfalls. |
| Commands | The slash commands, to read, edit and approve. See [Commands](/docs/commands#edit-a-command). |
| Pending | What waits for a person: rules to save, command edits to approve. |
| Activity | Rules saved or refused, entries remembered, edited, paused and forgotten. |
| Your journal | Your own review decisions, setup answers, questions to the agent and saved rules. |

A project's **Memory** page shows the same from the project's side: what applies here (from everywhere down to this site) and what this project taught.

## How the app learns

1. You fix something in Review or answer a question in the setup.
2. When the same fix is made twice, the app asks **Save this as a rule?**, with a choice of scope: this project, a contractor, everywhere, or no.
3. A rule for everywhere is checked on the dev sets first, so it can't lower their score.
4. From then on the rule is used when documents are read and outputs are built, and each fact it changed names it.

Scopes run from the widest to the narrowest: **Everywhere**, then a **Designer**, a **Contractor** or a **Customer**, then **This site**. A project uses every scope that applies to it, from everywhere down to its own site.

## Recording your work

The journal records your work only if you agree. The first time, the app asks **May we record your work?** You can answer **Yes, record my work**, **No** or **Ask me in a week**, and change it at any time on the **Settings** page (from the account menu) or on the Memory page.

Only you see your journal in full. A rule's evidence shows what was done, not your whole journal. You can delete an entry.

## Skills

A **skill** is a written procedure: when to use it, the steps, the pitfalls, how to verify. The agent and the commands load the skills that fit; for example `/troubleshoot` follows `troubleshoot-symptom` and `/check` follows `commissioning-checks`. The rules people save land in the learned-conventions skill of their scope.
