# Accuracy page (Q1)

One command builds it: `.venv/bin/python scripts/eval.py all --fit` runs every job's bake-off and refits its
calibration. `.venv/bin/python scripts/eval.py accuracy` only reads the reports. The page is
`reports/eval/accuracy.json`. `scripts/eval.py jobs` runs the twelve jobs below ("Every other model job"). Point
binding and the agent run on their own:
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

## Every other model job (Q1)

Each model job in `ai/jobs.py` now has a machine number. The twelve jobs below had none before 2026-11-30; each has a
small answer key from the dev sets (Alpha, Troop D, msu_mbb, itd_d1_lab; never liberty_boe) in
`tests/fixtures/model_jobs/<job>.json`, with the source of every answer. A key we wrote by hand says so; a key built
from a set's own answer key is rebuilt with `--build-key`.

    uv run python scripts/eval.py jobs --fit           # all twelve, saved answers (asks only what is missing)
    uv run python scripts/eval.py library_seek --fresh # one job, ask the three models again

The harness is `scoring/model_jobs.py`, the cases and scorers `scoring/job_cases.py`. Model answers are saved in
`data/eval/model_jobs/` (git-ignored); every call is in `llm_calls`. Reports: `reports/eval/<job>.json`.

**These keys are optimistic.** We wrote them, or built them with our own code, from the same documents the prompts
were written against. Several stand in for real documents: Troop D's controls submittal is synthetic (written by our
code from its answer key) and stands in for a manufacturer's point table; Troop D's BMS names were generated from its
tags; the scenario requests repeat the library's own step sentences. A new building will score lower. Each report
and page entry carries its caveat.

| Job | What is scored | Machine (best) | Opus / Argon / Hydrogen | Rules alone | Auto-accept, or who confirms | $ per case |
|---|---|---|---|---|---|---|
| bms_headers | 72 fields over 8 renamed Troop D exports | **100%** Hydrogen | 100 / 100 / 100 | 33.3 | 72 at 100% right | 0.006 |
| same_unit | 83 schedule tags to their BMS device | **100%** Opus | 100 / 100 / 100 | 98.8 | 83 at 100% right | 0.003 |
| name_resolve | 30 typed or spoken phrases to a unit, or "ask" | **100%** Hydrogen | 100 / 100 / 100 | 30.0 | the agent names the unit; writes wait for the person | 0.005 |
| schedule_layout | 397 values of M-401 once the layout is applied | **100%** Hydrogen | 98.7 / 90.4 / 100 | 100 (upper bound) | a person approves the layout | 0.009 |
| submittal_read | 138 riser items from the page images | **100%** Hydrogen | 100 / 100 / 100 | 100 (text layer) | 138 at 100% right | 0.058 |
| library_seek | 68 point-table objects with their class | **100%** Opus | 100 / 86.8 / 86.8 | – | a person approves every entry | 0.059 |
| knowledge_extract | 98 tags and point terms from 5 submittal pages | **91.5%** Argon | 83.3 / 91.5 / 89.0 | – | a person ticks each rule and note | 0.034 |
| equipment_variant | 445 options over 151 units | **99.6%** Argon | 99.3 / 99.6 / 99.3 | – | 444 at 99.5% right | 0.003 |
| document_digest | 19 dev files to a category | **100%** Hydrogen | 100 / 94.7 / 100 | – | a person moves the document | 0.028 |
| snapshot_question | 21 questions on page crops | **100%** Hydrogen | 100 / 100 / 100 | – | shown to the person who asked | 0.005 |
| systest_scenario | 70 checks and verdicts over 25 scenarios | **98.6%** Argon | 74.3 / 98.6 / 90.0 | – | a person confirms each scenario | 0.024 |
| memory_curator | 66 choices and titles over 33 candidates | **98.5%** Hydrogen | 97.0 / 98.5 / 98.5 | 93.9 | a person approves every rule | 0.021 |

Every job is at the 85% floor or above. Each job's default model in `ai/jobs.py` is now its winner (ties go to the
cheapest per case); the others stay as contender and escalation.

How the harder ones are scored:

- **systest_scenario:** leave one out over the scenario library (ahu, chw_plant, vav; Troop D has no hot water
  plant). The model writes the scenario with the original removed from its library. Scored by simulation on Troop D,
  not by text: the scenario passes the library's checks, passes on the building as built, and fails when each
  behaviour the original catches is switched off. Opus misses a required field or writes an invalid window in 7 of
  25 answers (our GCP project forbids Claude's structured outputs, so Opus reads the schema from the prompt).
- **memory_curator:** Alpha's learning loop on both blind exports, two simulated fixes per error pattern, up to the
  curator's rules. Each option is scored on Alpha's ground truth (points it makes right minus points it makes
  wrong). Only 5 of 33 candidates have more than one option, so each candidate also checks that the title names the
  new class exactly.
- **library_seek, knowledge_extract:** no manufacturer PDF is kept in the repo (we do not download them), so the
  point tables of Troop D's submittal stand in. A class counts when it is the key's, or its Brick 1.4 equivalent
  (each Discharge_Air class is `owl:equivalentClass` its Supply_Air class). knowledge_extract also counts every
  proposal the key does not hold as wrong, unless the legend or the equipment list accepts it.

What changed to get here, all on dev data:

- `name_resolve` prompt v2: "box" is any terminal unit, so "box 14" with VAV14, VAVE14 and FVAV14 is ambiguous; "2-14"
  can be floor and unit. One key answer was corrected on review: "VAV 2-14" is VAVE14 (the only box 14 on level 2).
- `systest_scenario` prompt v2: the model sees every scenario of the system (not one example) and the values'
  library defaults, and is told to drive inputs clearly past each threshold. Argon went from 90.0% to 98.6%.
- `file_ai._quoted`: a quote counts when its words are in the file, in order, close together. A drawing's text layer
  splits titles across columns ("BAS SEQUENCE OF" … "OPERATIONS"), which failed good answers.
- `curator.find`: a broader option's examples lead with the points it adds, and the prompt says how many it adds,
  so the model can see the difference.
- `submittal_read`: 16k output tokens (Hydrogen's riser was cut off at 8k).

What would make these numbers trustworthy: keys checked by a person on real documents from other firms (other
front ends' BMS exports, other engineers' schedules, OEM protocol guides, commissioning agents' own requests).
