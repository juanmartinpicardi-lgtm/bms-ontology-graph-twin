# Accuracy page (Q1)

One command builds it: `.venv/bin/python scripts/eval.py all --fit` runs every job's bake-off and refits its
calibration. `.venv/bin/python scripts/eval.py accuracy` only reads the reports. The page is
`reports/eval/accuracy.json`. Point binding and the agent run on their own:
`scripts/eval.py point_bind --models opus argon hydrogen --fit` and `scripts/eval.py agent --models opus argon`.

## Two numbers per job

- **Machine.** What the machine gets right on its own, scored against the dev sets' answer keys. The floor is 85%. We aim for 100%.
  For Alpha's point classes it is the verified score (below); the exact score is shown next to it.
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

## Verified score (Alpha)

Alpha's answer key was converted from Haystack tags by brickschema. Tags often say less than a Brick class: Haystack
has no tag for "position", so a 0-100% damper command is keyed `Damper_Command` while the mapper says
`Damper_Position_Command`. The exact score counts that as wrong. So Alpha gets two numbers:

- **Exact.** The answer is the key's class. Kept and shown next to the machine number.
- **Verified** (the machine number for Alpha). The answer is the key's class, a class Brick declares the same
  (`owl:equivalentClass`: Brick 1.4 says `Discharge_Air_Temperature_Sensor` and `Supply_Air_Temperature_Sensor` are
  one class), or a **narrower** Brick class whose every tag is on the point. "On the point" means one of the point's
  own Haystack tags, translated with brickschema's tag table (the one the key was built with), or a word Haystack has
  no tag for. Today that list holds one word: `position`.

The check reads each point's hidden tags from `data/ground_truth/alpha/points.csv` (column `haystack_tags`). The mapper
never sees them: the blind exports carry names and folders only. The ground-truth files are not changed. Code:
`src/projectmodel/scoring/verified.py`; tests: `tests/test_verified.py`.

Examples. On a point tagged `air return sensor temp`, keyed `Air_Temperature_Sensor`: `Return_Air_Temperature_Sensor`
is verified; `Supply_Air_Temperature_Sensor` is a subclass of the key's class but is **wrong** (nothing on the point
says supply). On "SF VFD S/S" tagged `fan run cmd`, keyed `Fan_Command`: `Fan_Speed_Command` is wrong (Haystack can say
speed, and the point does not). A hot or cold deck (`hotDeck`, `coldDeck`) is the duct that supplies the air, so its
air counts as supply air. A broader class than the key's is never verified.

The auto-accept band of a verified set is judged the same way (its exact share is kept next to it). Troop D's key is
hand-built from the submittal, not converted from tags, so Troop D stays exact.

## Alpha point classes, 2026-11-30

| Set | Verified (machine) | Exact | Auto-accepted | Best |
|---|---|---|---|---|
| Names and folders | **86.5%** | 83.9% (was 83.5%) | 1136 (67.5%) at 98.9% verified, 98.0% exact | rules alone |
| Names only | **86.5%** | 83.9% (was 71.0%) | 1137 (67.6%) at 98.9% verified, 98.0% exact | rules alone |

With a model on the points the rules leave, verified is 84.1% to 86.4% (Opus best): every model is below the rules
alone, so the mapper still asks none by default. The page does not flag a switch to Opus where rules alone beat every
model, since the model choice changes no delivered class there. Troop D: 97.2% exact, as before.

Rule changes behind it (all in the knowledge model and the mapper, tuned on Alpha and checked on Troop D):

- **Brick's other names for a class.** A class the model lists also matches the name of the class Brick declares
  equivalent, when that one is not in the model: "Supply %RH SP" is `Discharge_Air_Humidity_Setpoint` (Brick:
  `Supply_Air_Humidity_Setpoint`), no longer a supply static pressure sensor.
- **Occupied mode.** `class_also_named` in `name_rules/class_matching.yaml`: `Occupancy_Command` is also "occupied mode
  command" (Brick's definition), so "Mode_Occ" is `Occupancy_Command`, not a generic `Mode_Command`.
- **A VFD's start/stop is not its speed.** An implied quantity (a VFD implies speed) is dropped when the name gives
  its own command (start, stop, enable): "SF VFD S/S" is `Start_Stop_Command`.
- **Names only: typicals.** A name on 10 or more points, none with a folder or an equipment id, is read as a point of
  a typical terminal unit, when those repeated names fill every required slot of a terminal-unit template (VAV: zone
  temperature, airflow, damper). Each is then read in that template's context, as a folder's points are: "Current
  Airflow" on 105 boxes is the box's `Discharge_Air_Flow_Sensor`. Only a change of class is taken; the point records
  why (`attrs.typical`: template, how many copies, the rule). This is what took names only from 74.0% to 86.5%.

Troop D's 847 points get the same class from the rules before and after (checked point by point), and its machine
number is unchanged at 97.2%. Its auto-accept band moved from 811 at 98.2% to 795 at 98.1%: the vote's calibration
curves are fitted on Troop D's and Alpha's model questions together, and Alpha's questions changed with the rules.

### What is still not verified (227 of 1682 points, both sets)

- **138 "Occupied status"** (8.2%). The name says status; the site tagged it `occupied cmd`. The rules follow the name
  (`Occupancy_Status`). This is a site convention, and it is the learning loop's own case: two review fixes teach it
  (learning job, 85.4% to 97.4% on the points nobody fixed).
- **41 points keyed a bare class** such as `Sensor` (fan and pump status tagged `run sensor`, 13 "Cost" points). The
  machine's class (`Fan_Status`, `Utility_Cost_Point`) is not a subclass of `Sensor` in Brick, so it cannot verify.
- **19 start/stop points keyed `Fan_Command`, `Pump_Command` or `Run_Enable_Command`** (tags `run cmd`). The rules say
  `Start_Stop_Command`, as Troop D's hand-built key does. Brick has no class that is both.
- **12 narrower classes the tags do not support**, e.g. "Building Static Sensor" tagged `zone air pressure`: nothing
  says building or static, so `Building_Air_Static_Pressure_Sensor` is not verified.
- **17 others**, e.g. "Boiler 1 Status" keyed `Run_Time_Sensor`, "HW Return Temp" keyed leaving water.

### Names only: what the name alone can tell

Without the typicals rule, names only scores 74.0% verified. A sample of 40 points (random, seed 7) checked by hand:
27 are right from the name alone; 6 are "Current Airflow", whose name cannot say whose airflow it is (a box's discharge
air, an AHU's outside air...); 5 are "Occupied status" (above); 2 are status and start/stop points the key calls a bare
`Sensor` or `Fan_Command`. So about one point in eight (the two airflow names: 210 points, 12.5%; 6 of the 40 in the
sample) needs more than its name. The typicals rule finds it in the export itself (the same name on 105 points), not in the name.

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
- **Sequences:** Hydrogen, escalating to Opus (keep). Best in all three fresh runs of 2026-11-30 (see below).
- **Point binding:** Argon (a three-way tie).
- **Agent:** Opus (a tie on facts; faster).

## Cost per building (model calls only, USD)

Troop D's setup: point classes, its five sequences, and one building's floor plans.

| Setup | Point classes | Sequences | Floor plans | Total |
|---|---|---|---|---|
| Hydrogen everywhere | 0.13 | 0.16 | 0.16 | 0.46 |
| Argon everywhere | 0.11 | 0.25 | 0.17 | 0.53 |
| Opus everywhere | 0.25 | 0.31 | 0.22 | 0.79 |
| Today (vote Opus + Argon, Hydrogen, Hydrogen) | 0.37 | 0.17 | 0.16 | 0.70 |

The agent costs $0.08 a question on Opus, $0.06 on Argon. The page lists every model and vote per job.

## Sequences: before and after (2026-11-30)

Scored against the hand-built Troop D key (five sequences, 67 required relations). One relation is about 1.5
points. `scripts/eval.py sequence_read --fresh` asks every model again; without `--fresh` the bake-off reuses the
answers already in `llm_calls`.

| Model + rules | Before (prompt v1, 2026-11-29) | After: run 1 | run 2 | run 3 |
|---|---|---|---|---|
| **Hydrogen** (default) | 84.9 (P 83.3, R 86.6) | **93.6** (P 93.3, R 94.0) | **98.5** (P 98.6, R 98.5) | **98.5** (P 98.6, R 98.5) |
| Opus | 79.4 | 92.4 | 92.1 | 93.6 |
| Argon | 78.6 | 91.2 | 92.1 | 95.3 |
| Vote Opus + Argon | 80.0 | 94.0 | 91.7 | 94.5 |
| Vote Argon + Hydrogen | 84.2 | 94.1 | 96.2 | 97.8 |
| Vote Opus + Hydrogen (new row) | — | 94.5 | 94.5 | 95.3 |

Hydrogen costs $0.16–0.18 per building for its five sequences; a vote costs $0.36–0.56. Hydrogen stays the default.

What changed:

1. **Whole sections.** The sequence reader cut every section at 900 characters (`intake/sequence_text.py`). Troop D's
   longest sections lost their last steps: the drain pan sensor and the humidity lockout of the air handler, the lag
   chiller of the plant. The model could not read what it never saw. Sections now keep up to 6,000 characters. This
   alone took Hydrogen from 86.8 to 91.7 (recall 85% → 94%).
2. **Prompt v2** (`ai/prompts/sequence_read.md`), aimed at the false positives. Most were in the VAV and FVAV
   sequences: "when in the occupied mode, as the zone temperature rises..." read as the occupancy schedule switching
   the damper, the reheat and the fan. The prompt now says a mode relation is only what the mode itself changes, and
   that a mode that changes a minimum or a setpoint targets that setpoint. It also says how to write airflow cascades,
   a fan that starts with another step, a shutdown list (each fan's command to its own VFD) and a setpoint whose
   value does not match the text (a 55 °F setpoint is not the 60 °F economizer limit).
3. **Calibration** refit on the new answers (`knowledge_model/calibration/sequence_read.json`, version 5).

Caveat: the prompt was tuned on this one key, the only keyed sequence set. The numbers are optimistic for a new
building until a second set is keyed. Every relation still goes to a person (capped at 0.85).

## Point schedule (D3)

`scripts/eval.py point_schedule` (also in `all`) scores the Troop D estimate against the submittal's point list:
recall and precision per unit type, each band's accuracy, and the controller count against the riser. It reads the
models' saved answers (`reports/iolist/troop_d_model_answers.json`); `--fresh` asks Opus and Argon again. Its
machine number is the lowest recall or precision over the unit types. On 2026-11-30: 85.7% (the chilled water
system's recall; every other type is 92% or more), 722 auto-accepted rows at 100% right, 65 network devices against
the riser's 65. The point rules were written with Troop D's key in view, so these numbers are optimistic for a new
building.

The held-out set (`liberty_boe`) is never read here.
