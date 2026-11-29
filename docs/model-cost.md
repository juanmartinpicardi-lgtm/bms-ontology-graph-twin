# Model cost per building (D1)

What the models cost is read from the `llm_calls` log, never estimated. Every model call is one row there
(`ai/calls.py`); `src/projectmodel/costs.py` adds the rows up. Cost is shown, never capped.

## For the API layer

Plain functions, no Streamlit. Pass the app's `Store`.

| Call | Gives |
|---|---|
| `building_cost(store, building, points=None)` | One building: calls, failed calls, cost, time, tokens, cost per 1,000 points, and the split per step, per job and per model. `.as_dict()` is JSON-ready. |
| `all_costs(store)` | `{building: BuildingCost}` in one pass over the log (the All projects cards). |
| `calls_cost(store, call_ids)` | The calls of one agent answer (`TurnResult.calls`). |

`building` may be a building id (`troop-d-crime-lab`) or any project id of it (`troop-d-crime-lab/documents`).

## How a call finds its building and step

The log's `project` column has three spellings of one building:

- `troop-d-crime-lab/documents`: the built project, its file reader and its agent answers
- `intake:troop-d-crime-lab`: the guided setup's model calls
- `intake:troop-d-crime-lab:submittal`: the same, with the step. Only the point-class job needs it, because it runs in
  two steps (submittal and BMS). `intake/steps.py` writes it.

The step of a call is that last part when it is there, else it follows from the job (`plan_meaning` is the plans step,
`sequence_read` the sequences step, `point_bind` the BMS step). A point class logged before the step was recorded is
listed under "Setup (step not recorded)". The totals never depend on the split: each split adds up to the total.

## Time

"Time" is the calls' own latencies added up. Calls that run side by side each count, so it can be longer than the clock
time of a step.

## Where it shows

- Project header: the building's model cost, with the split in a popover.
- All projects: "Model cost" and "Per 1,000 points" on each card.
- Each setup step: "Read 5 files · 41 calls, $0.31, 2 min".
- The agent dock: each answer shows its cost, number of calls and time.
