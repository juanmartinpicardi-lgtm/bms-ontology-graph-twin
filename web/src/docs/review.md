# Reviewing facts

Review is where a person decides what the machine proposed. Every decision is stored with your name and `method=human`, so it survives a re-read and the scores see it.

There are two places to review:

- **In the guided setup**, each step's questions under **Needs you**, while you read the documents. See [Guided setup](/docs/guided-setup).
- **In a project**, the [Review](/p/@project/review) page: everything still proposed in the project's graph.

This page is about the project's Review page.

## What you see

The top line counts:

| Count | Meaning |
|---|---|
| Waiting | Items still proposed. |
| Sources disagree | Items two documents state differently. They come first in the list, with a warning mark. |
| Two or more documents agree | Items more than one document states the same way. They can be accepted in one click. |
| Confirmed | The share of the graph's items that is confirmed. |
| Decided by a person | How many items a person has decided. |

Below it is the list, sorted with conflicts first and then the least sure. Each row shows:

- the item, and the **Equipment** it belongs to, so ten "Volume" points tell apart by their meter;
- its kind: a point, a piece of equipment, or a **link** between two things;
- what was proposed, in plain words: a class reads "Chilled water meter", a link reads "Waterside Chilled Water Plant feeds Airside AHU-2". When documents disagree, their other answers follow;
- how sure the reader is, the method, how many documents agree, and the source.

Click the source to open the document at that place.

Use the chips (**Everything**, **Points**, **Equipment**, **Links**) and the **Filter the list** box to narrow it.

### A building from the guided setup

Your answers in the setup are already in, so Review opens on what was never asked there: the **Needs a look** chip is on. It shows what the documents disagree on, and what the machine is less than 75% sure of with no second document backing it. A note at the top counts what needs a look and what is likely right.

Turn **Needs a look** off to see everything else; much of it can be accepted together with **Accept the … agreed**.

## Accept, fix, reject

1. Select rows: click a row, shift-click for a range, or tick the box in the header for all.
2. Decide:
   - **Accept** (`kbd:A`): the proposal is right.
   - **Fix class** (`kbd:F`): pick the right class from the list; type to search it, `kbd:↑` `kbd:↓` and `kbd:Enter` to choose. For points and equipment only.
   - **Reject** (`kbd:R`): it is wrong or not real.
3. The rows leave the list at once. A short message says how many items changed.
4. Changed your mind? Press **Undo** in that message: the items go back to waiting, as the machine proposed them.

If a decision can't be saved, the rows come back and the message says nothing changed.

Double-click a row to open it in the **Tree** with its full provenance.

## Bulk actions

- Select many rows and decide them in one press: the buttons and keys work on the whole selection. (The keys do nothing while the cursor is in the filter box.)
- **Accept the … agreed** accepts every item that two or more documents agree on, with no conflict. It says how many and asks first.
- In the setup, **Accept all … suggestions** confirms what the reader proposed for every open question of a step. It asks first, and spot checks are left out.
- Both can be taken back with **Undo** in the message that follows.

## Why some items confirm on their own

A fact confirms without a person only when its **calibrated confidence is 0.9 or more** and the reader asked nothing about it. Calibration means the confidence was checked against answer keys: among facts at 0.9 or more, the aim is that at least 98% are right. Everything else waits here.

Two documents agreeing does **not** confirm a fact on its own. The agreement is shown, with the combined confidence, and you can accept the whole group in one click. The expert decides.

> The Accuracy page shows, per AI job, how often the machine is right on its own and how many facts the auto-accept band holds. See [Accuracy and cost](/docs/accuracy-and-cost).

## Spot checks

Facts that confirm on their own are, by design, the ones nobody looks at. So a small, fixed share of them is asked again in the setup as a **spot check**: about 5% per kind of fact, at most 5 per kind.

- A spot check shows no confidence and no proposed answer. You answer from the document.
- Once you answer, the reader's answer is shown, and the app counts whether it was right.
- **Can't tell** leaves the fact as the reader had it and isn't counted.
- Each answer also confirms or fixes the fact, like any other answer, so no work is wasted.

The setup's last step shows, per kind, how many were checked and how often the reader was right. A few dozen checks give a rough figure: a warning light, not a score.

## The agent's proposals

The agent never changes the graph itself. When it suggests an edit (a class, a link, a point, a model swap), the edit waits as a proposal at the top of Review and as a card in the agent dock. **Confirm** applies it as a person's decision; the card names how it was confirmed. See [The agent and voice](/docs/agent#edit-proposals).

## Save this as a rule?

When you make the same fix twice (the same change on the same kind of thing), the app asks **Save this as a rule?**: for this project, for a contractor, for everywhere, or no. From then on the rule changes how documents are read and outputs are built; a fact it changed shows `method=rule` and the rule's name. Rules are listed on **Shared knowledge › Memory**. See [Shared knowledge](/docs/shared-knowledge).

## Filtered review

The `/review` command and some links open Review filtered to a few items, such as one unit with its parts, its points and the links that touch them. A line at the top says what it shows; press **Show everything** to clear the filter.
