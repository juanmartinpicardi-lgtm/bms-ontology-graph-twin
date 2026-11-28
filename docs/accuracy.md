# Accuracy page (Q1)

One command builds it: `.venv/bin/python scripts/eval.py all --fit` runs every job's bake-off and refits its
calibration. `.venv/bin/python scripts/eval.py accuracy` only reads the reports. The page is
`reports/eval/accuracy.json`.

## Two numbers per job

- **Machine.** What the machine gets right on its own, scored against the dev sets' answer keys. The floor is 85%. We aim for 100%.
- **Auto-accept band.** The facts confirmed with no person (calibrated confidence of 0.9 or more), and how many of
  them are right. The target is 98% or more. Everything else goes to a person, so nothing unconfirmed ships unmarked.

When a job is below the floor or the target, its entry says why and what would close the gap.

## How the point classes are scored

The system row scores every point of a set the way the app delivers it:

1. Rules and templates first. The setup also uses each point's object type (an output commands, an input measures)
   and its equipment (a VAV's supply air is its discharge air).
2. The model answers only for the points the rules leave below auto-accept, picking from a short list of
   candidates. One model's answer always waits for a person.
3. **Vote.** Two models answer on their own. When they agree, the confidence rises and is calibrated on agreements
   only, so agreement is auto-accepted only when the dev sets show it is right that often. When they disagree, the
   fact goes to review. `PM_AI_VOTE=off` asks one model.

"Rules alone" competes as a setup too. On Alpha it wins: the models pick the more exact Brick class, while the answer
key holds the coarser class converted from Haystack tags.

## Models

Every bake-off tries Claude Opus 5.5 and Fable 5.2 first. A model that does not answer on our GCP project is
skipped after one failed call, and the page lists it under blockers. Then Gemini Argon and Hydrogen run, then their
vote. Every call is logged in `llm_calls` with its input, output, cost and time.

The held-out set (`liberty_boe`) is never read here.
