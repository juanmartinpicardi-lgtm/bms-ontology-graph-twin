# Accuracy page (Q1)

One command builds it: `.venv/bin/python scripts/eval.py all --fit` runs every job's bake-off and refits its
calibration. `.venv/bin/python scripts/eval.py accuracy` only reads the reports. The page is
`reports/eval/accuracy.json`. `scripts/eval.py jobs` runs the twelve jobs below ("Every other model job"). Point
binding and the agent run on their own:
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
| library_fixes | 65 fault and alarm codes on 4 manual pages, each on its page | **100%** Opus | 100 / 100 / 100 | 50.8 | a person confirms each entry's fixes | 0.053 |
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
- **library_fixes (11 Dec 2026):** a hand key of four fault-code pages the library fetched (Carrier 38MHRB, Armstrong
  4380 alarms and warnings, Carel gaSteam), each code read off the page. A code the answer adds that is not printed on
  the page counts wrong. The key scores the codes, not the wording of causes and actions, so the default stays Opus
  (the accuracy page says keep it) though the three tie; the PDFs are not in git, so a case is skipped on a disk
  without them.
- **library_seek, knowledge_extract:** no manufacturer PDF is kept in git (the library fetches them to data/library/oem/, outside git), so the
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
