# Accuracy page (Q1)

One command builds it: `.venv/bin/python scripts/eval.py all --fit` runs every job's bake-off and refits its
calibration. `.venv/bin/python scripts/eval.py accuracy` only reads the reports. The page is
`reports/eval/accuracy.json`. Point binding and the agent run on their own:
`scripts/eval.py point_bind --models opus argon hydrogen --fit` and `scripts/eval.py agent --models opus argon`.

## Two numbers per job

- **Machine.** What the machine gets right on its own, scored against the dev sets' answer keys. The floor is 85%. We aim for 100%.
- **Auto-accept band.** The facts confirmed with no person (calibrated confidence of 0.9 or more), how many there
  are (their share of all points), and how many of them are right. The target is 98% or more. Everything else goes
  to a person, so nothing unconfirmed ships unmarked.

When a job is below the floor or the target, its entry says why and what would close the gap.

## Models

**Claude Opus 5.5 is the only Claude model we use.** Fable 5.2, Sonnet 5.5 and Haiku 5.5 are out of
`ai/models.py` (kept in `RETIRED` only to read old cost rows), so no job, escalation, vote, bake-off or picker calls
them. Where a job ran on Sonnet or Fable it now runs on Opus; where it ran on Haiku (cheap work with many calls) it
runs on its Gemini model and escalates to Opus. The Gemini models (Argon and Hydrogen) are unchanged.

Our GCP project's organization policy forbids Claude's structured outputs. Opus still answers: the provider puts the
JSON schema in the prompt and reads the JSON from the text (`ai/providers.py`).

Every call is logged in `llm_calls` with its input, output, cost and time.

## How the point classes are scored

The system row scores every point of a set the way the app delivers it:

1. Rules and templates first. The setup also uses each point's object type (an output commands, an input measures)
   and its equipment (a VAV's supply air is its discharge air).
2. The model answers only for the points the rules leave below auto-accept, picking from a short list of
   candidates. One model's answer always waits for a person.
3. **Vote.** Two models from different families answer on their own: today Opus and Argon. When they agree, the
   confidence rises and is calibrated on agreements only, so agreement is auto-accepted only when the dev sets show
   it is right that often. When they disagree, the fact goes to review. `PM_AI_VOTE=off` asks one model.

"Rules alone" competes as a setup too. On Alpha it wins: the models pick the more exact Brick class, while the answer
key holds the coarser class converted from Haystack tags.

## Before and after Opus (2026-11-28 → 2026-11-29)

| Job | Machine before → after | Auto-accepted before → after | Best now |
|---|---|---|---|
| Troop D point classes | 97.2% → 97.2% | 801 (94.6%) at 98.3% → **811 (95.7%) at 98.2%** | rules + vote Opus + Argon |
| Alpha, names and folders | 83.5% → 83.5% | 1118 (66.5%) at 98.5% → same | rules alone |
| Alpha, names only | 71.0% → 71.0% | 195 (11.6%) at 99.0% → same | rules alone |
| Plan reader | 89.1% → 89.1% | none (a person confirms) | Argon (Opus 87.7%) |
| Sequences (F1) | 84.9 → 84.9 | none (a person confirms) | Hydrogen (Opus 79.4, vote Opus + Argon 80.0) |
| Point binding (F1) | 99.9 → 99.9 | 93 → 89 at 100% | tie: Opus, Argon, Hydrogen |
| Agent (facts stated and cited) | 98.3% → 100% | none (a person confirms writes) | tie: Opus and Argon; Opus twice as fast |
| Learning loop | 97.3% → 97.3% | 1595 at 98.8% → same | (no model) |

Opus is a clear win nowhere (the bar is one point). It helps in two places: as the second voter on Troop D it lets
10 more points through at 98.2% right, and it runs the agent twice as fast (11.8 s a question against 23 s).

## Which model each job uses

- **Point classes, Troop D setup:** the vote, Opus + Argon (keep).
- **Point classes, mapper (Alpha):** rules alone win; the model choice changes no delivered class.
- **Plan reader:** Argon (89.1%), switched from Hydrogen (82.6%, below the floor) on 2026-11-29. Hydrogen is the
  contender, Opus the escalation.
- **Sequences:** Hydrogen, escalating to Opus. Moved off Opus: Opus scored 79.4 against Hydrogen's 84.9.
- **Point binding:** Argon (a three-way tie).
- **Agent:** Opus (a tie on facts; faster).

## Cost per building (model calls only, USD)

Troop D's setup: point classes, its five sequences, and one building's floor plans.

| Setup | Point classes | Sequences | Floor plans | Total |
|---|---|---|---|---|
| Hydrogen everywhere | 0.13 | 0.16 | 0.16 | 0.46 |
| Argon everywhere | 0.11 | 0.25 | 0.17 | 0.53 |
| Opus everywhere | 0.25 | 0.31 | 0.22 | 0.79 |
| Today (vote Opus + Argon, Hydrogen, Hydrogen) | 0.37 | 0.16 | 0.16 | 0.69 |

The agent costs $0.08 a question on Opus, $0.06 on Argon. The page lists every model and vote per job.

## Point schedule (D3)

`scripts/eval.py point_schedule` (also in `all`) scores the Troop D estimate against the submittal's point list:
recall and precision per unit type, each band's accuracy, and the controller count against the riser. It reads the
models' saved answers (`reports/iolist/troop_d_model_answers.json`); `--fresh` asks Opus and Argon again. Its
machine number is the lowest recall or precision over the unit types. On 2026-11-30: 85.7% (the chilled water
system's recall; every other type is 92% or more), 722 auto-accepted rows at 100% right, 65 network devices against
the riser's 65. The point rules were written with Troop D's key in view, so these numbers are optimistic for a new
building.

The held-out set (`liberty_boe`) is never read here.
