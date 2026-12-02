# Accuracy and cost

Graph Builder measures how often its readers are right and what every model call costs, and shows both. Nothing is estimated: accuracy comes from answer keys and spot checks, cost from the log of every call.

## The Accuracy page

**Overview › Accuracy** shows, for each AI job (reading plans, reading sequences, classifying points, binding BMS points, the agent, and the others), two numbers:

- **Machine**: what the machine gets right on its own, scored against the answer keys of the dev sets. The floor is **85%**; the aim is 100%.
- **Auto-accept band**: the facts confirmed with no person (calibrated confidence of 0.9 or more), how many there are, and how many of them are right. The target is **98%** or more.

Everything outside the auto-accept band goes to a person, so nothing unconfirmed ships unmarked.

A job below the floor or the target says why and what would close the gap. Use the chips to show only the jobs below the floor, or one kind of job.

The page also shows the model cost of one building's setup, per model.

## What the numbers are measured on

- **Dev sets**: Alpha, Troop D, and the real document sets `msu_mbb` and `itd_d1_lab`. Rules and prompts may be tuned on them.
- **Held-out set**: `liberty_boe`. Nothing is tuned on it; it is run only to report headline counts.

> Some keys are synthetic. Alpha repeats one VAV type 138 times, and the Troop D submittal and BMS export were written to match its drawings. Treat numbers from these as optimistic. Spot checks on real buildings are how a person checks the readers in practice.

## Calibration

A reader's raw score isn't a probability. Each job's confidence is **calibrated** on the answer keys, so that a fact at 0.9 is right about nine times in ten. That is what makes the 0.9 auto-confirm rule safe. The Accuracy page shows how the band holds up.

## Spot checks

On a real building there is no answer key. So the setup asks a few facts the reader was sure of again, blind, and counts how often it was right. See [Reviewing facts](/docs/review#spot-checks).

## Cost

Every model call is logged with its model, tokens, cost and time. Cost is shown everywhere it matters, and never capped:

- **While reading**: each setup step's log shows each model call with its model, cost and time, and the step's total.
- **Per building**: the project's **Cost** page shows the total, the split per step, per job and per model, the cost per 1,000 points, every call with what it was asked and what it answered, and this building against the others.
- **Per project card**: All projects shows the model cost per 1,000 points.
- **As a deliverable**: **Model cost for this building**, in CSV and Excel.

## Which models

- **Claude Opus 5.5**, on Vertex AI in our Google Cloud project, for the agent and the jobs that need the deepest reasoning.
- **Gemini** (Argon, Hydrogen) for reading jobs with many calls, escalating to Opus when needed, and as the second family when two models vote.
- **Gemini Live** for voice.

Rules run first in every job: the model is asked only about what the rules leave, with a short list of choices.
