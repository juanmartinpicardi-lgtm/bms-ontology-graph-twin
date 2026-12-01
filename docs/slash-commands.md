# Slash commands in the agent chat

Backlog item 17, built 1 Dec 2026. Type `/` in the agent's chat (the dock on every page) and a list of commands opens,
the way Claude Code shows its own. Pick one and it runs on what you have selected, or on the item you type after it.

| Command | What it does | Who answers |
|---|---|---|
| `/help` | Lists the commands, and says what "the selection" is on this page. Built in, not editable. | Rules |
| `/troubleshoot [symptom] [item]` | Walks the chain that serves the selection (zone, terminal unit, air handler, plant, machines) and says which link to check first. | Rules gather, the model explains |
| `/explain [item]` | What the selection is in plain words: class, points, what feeds it and what it feeds, where each fact came from, what is still unconfirmed. | Rules gather, the model explains |
| `/check [item]` | Compares the selection with its template, its sequence of operations and the validation rules: missing or unlinked points, low confidence, conflicts. Our commissioning check, with no live data. | Rules gather, the model explains |
| `/review [item]` | What on the selection waits for a person, sorted by confidence, with a link to Review filtered to it. | Rules |

Examples: `/check AHU-2`, `/troubleshoot too cold`, `/troubleshoot room 335 too warm`, `/explain CH01a`,
`/review building`, `/check the chillers`.

## Using it

- **`/`** opens the list. **↑ ↓** move, **Enter** runs the highlighted command now, **Tab** (or a click) fills it in
  so you can add an item or words after it, **Esc** closes the list.
- While you type a command, the line under the box says what it will run on: "runs on FVAV02 (selected), for
  “too cold”", "runs on the 4 selected", "nothing selected: it will ask which item".
- The answer starts with a header naming the command, its version and what it ran on. A link to Review opens in the
  app, filtered to the item (`/p/<project>/review?for=<id>`), with **Show everything** to clear the filter.
- With nothing selected and no item typed, the command asks which item and offers buttons: the whole building and
  the three main units (plants and air handlers first). No model is called for that question.

## What "the selection" is on each page

The page publishes what is on screen (`usePublishScreen`); the command takes the **focus** first (the one item open),
then the **selection** (ticked items). A room runs on the units that serve it. A floor, a sequence or a sketch on its
own is not an item.

| Page | The selection |
|---|---|
| Equipment (3D) | the unit on screen |
| Tree | the selected equipment or point |
| Plant view | the machine you clicked, else the plant on screen |
| Digital twin | the unit or room you clicked (a floor alone is not a target) |
| Graph (3D) | the node you clicked |
| Review | the rows you ticked (the first 20); a link row counts as its two ends |
| Point schedule (I/O plan) | the I/O plan rows you ticked (the first 20) |
| Sequences | the units the open sequence names (by id, or by tag for a building read from documents) |
| Anywhere else | what the page has in focus, if anything; else name an item, or pick one when asked |

The same words are in `SELECTION` (`agent/commands.py`); `/help` shows the line for the page you are on.

More than 20 items: the command runs on the first 20 and says so.

## How it is built

- **A command is a file**, `knowledge/commands/<name>.md`, in the same frontmatter style as a skill's `SKILL.md`:
  name, one-line description, usage, version, the skills it loads, what it runs on (`context`), how facts are
  gathered (`gather`: describe, chain, check or review), who answers (`answer`: agent or rules) and the instruction
  text (`## When to use`, `## Instructions`). `knowledge/commands/README.md` lists the fields. Files are checked when
  they load: a bad file is refused with every problem listed.
- **One entry point** for text, voice and the API: `projectmodel.agent.commands.run_command(name, args, ctx)`.
  `POST /api/agent/command {command, args, chat_id?, screen, model?, route?, via}` streams the same events as
  `/api/agent/ask`, plus a `command` event first (what it runs on, or its question and choices). `GET
  /api/agent/commands` is the list for the menu. In the dock, any text that starts with `/` goes there, so a voice
  turn that says "/troubleshoot too cold" runs the same command.
- **Rules first.** Each command gathers its facts by rules (`gather`): the graph tools' `describe`, `upstream`,
  `run_check`, `read_sequence` and the review queue. `/help` and `/review` stop there. The other three hand the
  facts, the command's text and its linked skills (`troubleshoot-symptom`, `commissioning-checks`) to the agent
  (Opus 5.5 on Vertex), which explains and cites. When models are off, the facts are shown as they are. Every model
  call is logged as before, and every run is recorded in `command_runs` (who, what, on what, outcome, cost).
- **Read and explain only.** During a command the agent's `decide_proposal` and `propose_memory` tools are off. A
  change it would make (a class, a link, a point) is an edit proposal (`status=proposed`, `method=llm`) that a person
  confirms in Review. Nothing is written back to a source.
- **Editing.** Shared knowledge › Memory › **Commands** lists each command with its description, linked skills,
  usage count and last runs. **Edit** proposes a new version (description, usage, skills, what it runs on, text,
  and why); it waits under **Pending** until a person approves it, and the next run uses it. **Revert** goes back to
  the previous approved version, or to the file in git. Approved edits live in the database
  (`command_versions`), because Cloud Run's disk resets on each deploy; raising a file's `version` in git
  supersedes older edits.

## Decisions (item 17's open questions)

Each was settled with the recommended option; the reason is in plain words.

1. **The selection on each page** is the table above: the item in focus first, then the ticked items. *Why:* it is
   what the page already tells the agent, so the command and a typed question mean the same thing.
2. **Nothing selected and no item typed: ask, with buttons** (the whole building and three main units). *Why:*
   running on the whole building by default is slow and costly and usually not what was meant; a question costs
   nothing (no model call) and one click answers it.
3. **Commands take arguments.** An item (a tag, a name, "the chillers", "room 335"), and for `/troubleshoot` also a
   symptom ("too cold"); "building" means the whole building. An ambiguous name gets buttons; an unknown one gets a
   question. *Why:* typing `/check AHU-2` is faster than finding AHU-2 first, and voice needs it.
4. **The `/` list is in React only.** *Why:* Streamlit was retired in F1; React shows a real autocomplete list.
5. **Who may edit:** any signed-in person may propose an edit and any signed-in person may approve it; both are
   recorded by email (IAP). Shared commands only, no personal ones. *Why:* there are no roles in the app yet, and the
   propose → approve step with a named approver is the same safeguard skills use. Roles can narrow it later.
6. **Storage:** files in git are the defaults; approved edits are kept in the database. *Why:* Cloud Run's disk is
   wiped on each deploy, Cloud SQL is not.
7. **Revert is immediate** and recorded, with no approval step. *Why:* it only goes back to text a person already
   approved (or the file in git).
8. **`/help` and `/review` answer by rules; `/check`, `/explain` and `/troubleshoot` gather by rules, then the model
   explains.** *Why:* listing and sorting need no model; explaining a chain or a set of findings does. Prefer rules
   (`CLAUDE.md` §8).
9. **During a command, confirming proposals and saving memory are off.** *Why:* commands read and explain; a change
   must wait for a person in Review.
10. **`/compare` is not built.** *Why:* the five asked for are built; `/compare` stays the next candidate.
11. **The skill `troubleshoot-warm-zone` became `troubleshoot-symptom`** (any symptom), and a new skill
    `commissioning-checks` backs `/check`. *Why:* the commands run on skills, as item 17 asks.
12. **Keys:** Enter runs, Tab or a click fills in, Esc closes. *Why:* Enter is the fast path on the selection; filling
    in leaves room for an item, the way Slack and Claude Code behave.
13. **"Command" is in the vocabulary** (`CLAUDE.md` §2): the trigger a person types; a skill is the procedure behind
    it. *Why:* item 16 asked that the word be settled.

## Screenshots

`docs/slash-commands/`: the list in dark (1) and light (7); `/explain` on the selection (2); `/troubleshoot too
cold` (3); the filtered review from a command's link (4); an edit waiting for approval on the Commands tab (5); the
next run using the approved v2 (6); `/review` on the units of the open sequence (8).

## Tests

`tests/test_commands.py`: files load and bad files are refused; a typed line parses; the argument, the focus and the
selection rules (rooms, Review link rows, units named by tag, floors refused, the first 20); asking with choices and
no model; `/help` and `/review` by rules; the agent gets the command, its skill and the facts; a command never
confirms (tools off, a proposal made, the graph unchanged); edits propose, approve, stale, reject, revert and a new
file version; the API (menu list, the command stream kept in the chat, the review filter, edit → approve → next run
→ revert).
