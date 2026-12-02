# Commands

Commands are short instructions you type in the agent after a `/`: `/check AHU-2`, `/troubleshoot too cold`. Each one runs a fixed procedure on what you have selected, or on the item you name, and answers in the dock.

A **command** is the trigger you type. A **skill** is the written procedure behind it. Commands read and explain: a change they would make waits in Review as a proposal.

## The commands

These are the commands the app has right now, read live from it. An edit approved on **Shared knowledge › Memory › Commands** shows here straight away.

```live-commands
```

| Command | Answered by | In one line |
|---|---|---|
| `/help` | Rules | Lists the commands, and says what "the selection" is on the page you are on. |
| `/troubleshoot [symptom] [item]` | Rules gather, the model explains | Walks the chain that serves the selection and says which link to check first. |
| `/explain [item]` | Rules gather, the model explains | Says what the selection is in plain words, and how far to trust it. |
| `/check [item]` | Rules gather, the model explains | Compares the selection with its template, its sequence and the validation rules. |
| `/review [item]` | Rules | Lists what on the selection waits for a person, with a link to Review filtered to it. |

## How to run one

1. Open a project, and select what you want the command to work on (a unit in the twin, rows in Review), or skip this and name the item.
2. In the agent's box, type `/`. The list of commands opens.
3. Pick one:
   - `kbd:↑` `kbd:↓` move through the list;
   - `kbd:Enter` runs the highlighted command now, on the selection;
   - `kbd:Tab`, or a click, fills it in so you can add an item or words after it;
   - `kbd:Esc` closes the list.
4. While you type, the line under the box says what it will run on, for example "runs on FVAV02 (selected)", "runs on the 4 selected", or "nothing selected: it will ask which item".
5. Press `kbd:Enter`.

The answer starts with a header naming the command, its version and what it ran on. Commands other than `/help` need a project open.

## Syntax and arguments

```text
/command [item]
/troubleshoot [symptom] [item]
```

The **item** is optional. It can be:

- a tag or a name: `AHU-2`, `CH01a`, `VAV 1-2-81`;
- a kind of unit: `the chillers`;
- a room: `room 335` (a room runs on the units that serve it);
- `building`, for the whole building.

For `/troubleshoot`, the **symptom** is plain words: `too cold`, `too warm`, `humid`, `stuffy`, `noisy`, `alarm`. It can come with or without an item.

When the item matches more than one thing, the agent asks which one, with a button for each. When it matches nothing, it asks you to name it another way.

## What "the selection" is

With no item typed, a command runs on what the page has selected. It takes the item in focus first (the one item open), then the ticked items. A floor, a sequence or a sketch on its own is not an item.

| Page | The selection |
|---|---|
| Equipments (3D) | the unit on screen |
| Tree | the selected equipment or point |
| Plant view | the machine you clicked, else the plant on screen |
| Digital twin | the unit or room you clicked (a floor alone is not a target) |
| Graph 3D | the node you clicked |
| Review | the rows you ticked (the first 20); a link row counts as its two ends |
| Point schedule | the I/O plan rows you ticked (the first 20) |
| Sequences | the units the open sequence names |
| Anywhere else | what the page has in focus, if anything; else name an item, or pick one when asked |

More than 20 items: the command runs on the first 20 and says so. `/help` tells you the line for the page you are on.

## With nothing selected

If nothing is selected and you typed no item, the command does **not** run on the whole building. It asks which item, with buttons: the whole building and the three main units (plants and air handlers first). Click one to run it. Asking costs nothing: no model is called for the question.

## Each command

### `/help`

Lists every command with its one-line description, says what "the selection" is on this page, and links to the page where commands are edited. Built in, answered by rules, not editable.

```text
/help
```

### `/troubleshoot`

Walks the chain that serves the selection, from the zone to the terminal unit, the air handler, the plant and its machines. For each link it shows its class, how sure the graph is, the checks that fail and the points it lacks. Then the agent says which link to check first for your symptom, and what to check on site, cheapest first. When the chain is broken (no air handler or plant found), it says which link is missing in the graph.

```text
/troubleshoot too cold
/troubleshoot room 335 too warm
/troubleshoot AHU-2
```

It follows the skill `troubleshoot-symptom`. On a page with a 3D view, it may focus the view on the link to look at.

### `/explain`

Says what the selection is, for a product owner rather than a BMS engineer: what it is and does, what feeds it and what it feeds, its points grouped by what they do, the documents and methods its facts came from, and what is still unconfirmed, with a link to the review.

```text
/explain
/explain CH01a
/explain building
```

### `/check`

Compares the selection with its template, its sequence of operation and the validation rules: missing or unlinked points, low confidence, sources that disagree, rules that fail. It starts with a verdict (ready, nearly ready or not ready), then the findings grouped by kind, most serious first, then what to do next. It is a commissioning check on the graph, with no live data.

```text
/check AHU-2
/check the chillers
/check building
```

It follows the skill `commissioning-checks`.

### `/review`

Lists what on the selection waits for a person: the item, its parts and their points, and the links that touch them. Sources that disagree come first, then the least sure, then any of the agent's proposals still waiting. It ends with a link that opens [Review](/p/@project/review) filtered to the same items; **Show everything** there clears the filter. Answered by rules, with no model call.

```text
/review
/review AHU-2
/review building
```

## What a command reads, and what it may propose

| | `/help` | `/review` | `/explain` | `/check` | `/troubleshoot` |
|---|---|---|---|---|---|
| Reads | the command list | the review queue | the item's facts and provenance | checks, templates, sequences | the chain up to the plant |
| Model call | no | no | yes | yes | yes |
| May propose a change | no | no | yes | yes | yes |

- **Rules gather the facts first.** `/help` and `/review` stop there. The other three hand those facts, the command's instructions and its linked skill to the agent (Claude Opus 5.5), which explains them and cites every fact. When models are off, the gathered facts are shown as they are.
- **Commands never change anything.** While a command runs, the agent can't confirm a proposal or save memory. A fix it can name (a wrong class, a missing link, a point) is offered as an edit proposal that waits in Review for a person to confirm. Nothing is written back to a source.
- **Every run is recorded**: who ran it, on what, the outcome and the cost. Every model call is logged as usual.

## Typed or spoken

Any message that starts with `/` runs as a command. Voice runs the same commands: saying "troubleshoot too cold" or "check AHU-2" in a call does what typing `/troubleshoot too cold` or `/check AHU-2` does, with the same answer in the chat. When the command needs to know which item, the agent asks you out loud.

## Edit a command

Commands live in files in the repository (`knowledge/commands/<name>.md`), one per command. People edit them in the app, on [Shared knowledge › Memory › Commands](/memory?tab=commands).

The Commands tab lists each command with its description, linked skills, what it runs on, how often it ran and its last runs.

To change one:

1. Open the command and press **Edit**.
2. Change what you need:
   - the **description**: one line, shown in the `/` list;
   - the **argument hint**, such as `[item]`;
   - the **linked skills**: their text goes to the model with the command's;
   - what it **runs on**: equipment, point, room or building;
   - the **instructions**: keep the `## When to use` and `## Instructions` headings.
3. Say **why** you change it. The approver reads this.
4. Press **Propose the edit**.

The edit doesn't run yet. It waits under **Waiting for approval** on the command, and on the Memory page's **Pending** tab.

## How edits are approved

1. Any signed-in person opens the waiting edit, reads what changed and why (**Show the new text**), and presses **Approve** or **Reject** (with an optional reason).
2. Once approved, the next run uses the new version. Its number goes up, and the answer's header shows it.
3. **Revert to the previous version** goes back at once to the last approved text, or to the file in the repository. It is recorded, with no approval step, because it only restores text a person already approved.

Both the proposer and the approver are recorded by their sign-in email.

Some rules keep edits safe:

- `/help` is built in and can't be edited.
- An edit written against an older version can't be approved once the command has moved on; propose it again on the current text.
- Approved edits are kept in the app's database. When a developer raises a command file's version in the repository, the file takes over from older edits.

## Add a command

New commands are added as files, by a developer:

1. Copy an existing file in `knowledge/commands/`, for example `check.md`, to `<name>.md`.
2. Set its frontmatter: `name` (the word after `/`, the same as the file name), `description`, `usage`, `version`, and under `metadata.projectmodel`: `skills`, `context`, `gather` (`describe`, `chain`, `check` or `review`) and `answer` (`agent` or `rules`).
3. Write its `## When to use` and `## Instructions` sections.
4. Check it:

```bash
.venv/bin/python -m pytest tests/test_commands.py
```

A file with a mistake is refused when it loads, with every problem listed. Once merged and deployed, the command appears in the `/` list, on the Memory page and in the live table above.
