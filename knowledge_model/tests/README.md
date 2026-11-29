# System test scenarios

One file per system type: `ahu.yaml`, `vav.yaml`, `chw_plant.yaml`, `hw_plant.yaml`. Each file turns a sequence of
operation into a pre-commissioning test. The code that runs them is `src/projectmodel/systest/`. Run it with:

```bash
uv run python scripts/systest.py
```

Results are always simulated. A pass means the sequence, as the simulation runs it, does what the step expects. It
says nothing about the real building.

## How a test works

1. **Values come from the building's sequence.** Each `param` has `find` rules: words that must be in a sentence,
   and a number in the right unit. The first sentence that matches gives the value, and it is cited (sheet, section,
   page, the sentence itself). If no sentence matches, the schedule gives it (`attr`). If that fails too, the
   `default` gives it, cited to Guideline 36 or to this library.
2. **Behaviours come from the sequence too.** A behaviour is on when the sequence states it (its `topic` and its
   `effect` are in one sentence). It is off when the sequence talks about the topic but leaves out the effect. It is
   on, by default, when the sequence is silent.
3. **The simulation runs those values.** `model` names the simulation in `systest/models.py`. Each step checks a
   condition on the simulated signals.
4. **Each step shows expected against observed.** Expected is the step's text, filled in with the building's values
   and cited. Observed is what the simulation did, and when.

## A file

| Key | What it holds |
|---|---|
| `system`, `title`, `about` | The id (same as the file name), a title, and a sentence on what the system is |
| `families` | The equipment families of the sequences this file tests (`ahu`, `vav`, `fvav`, `chiller`, `boiler`) |
| `model` | The simulation: `ahu`, `vav`, `plant_chw`, `plant_hw` |
| `dt` | Simulation time step, in seconds |
| `requirements` | What a unit must have for a scenario to apply, such as `reheat: a reheat coil` |
| `inputs` | What a scenario may set: the outside world and faults (`oat`, `load`, `fan_fail`...) |
| `signals` | What a step may read. Each has a `text`, a `unit` or `states`, and `points`: matchers that tie it to the graph's points (words of the description, class, short name) |
| `params` | Setpoints and timers: `text`, `unit`, `find` rules, `attr` (a schedule column), `default` |
| `behaviours` | What the controls do: `text`, `find` rules, `default` |
| `scenarios` | The tests |

## A scenario

```yaml
- id: chw_plant.failover            # <system>.<name>
  title: Lead chiller trip
  kind: failover                    # startup, staging, rotation, failover, changeover, sensor_fault,
                                    # shutdown, economizer, freeze, alarm, control, safety, other
  requires: [two_units]             # optional
  setup: {call: 1, load: 0.4}       # inputs at the start
  events: [{name: lead_trips, at: 1800, set: {lead_trip: 1}}]   # `days: 7` jumps the clock (rotation)
  steps:
    - id: lag_runs
      after: lead_trips             # an event, or leave it out for the start
      within: failover_window       # window end: seconds, "10 min", a param, or "param + 60"
      expect: "lag.run == 1"        # a condition on signals and params
      uses: [failover]              # the params and behaviours this step rests on: its citation
      text: "Within {failover_window} of a lead chiller trip, the lag chiller runs"
```

Step options:

- `mode`:
  - `becomes` (the default): the condition turns true within the window.
  - `holds`: it stays true all through the window.
  - `never`: it is never true in the window.
- `start`: where the window starts, after the event.
- `hold`: once true, the condition must stay true this long.
- `requires`: the step applies only to units that have this.
- `{param}` in the text shows the building's value with its unit.

Conditions can use comparisons, `and`, `or`, `not`, `+ - * /`, `abs`, `min` and `max`. Nothing else is allowed.
States are numbers: `0` is the first state and `1` is the second, so `lead.run == 1` means RUN.

## Checks

The library is checked every time it loads. A scenario is rejected if:

- it does not fit the schema;
- it uses an unknown signal, param, input or requirement;
- an event changes nothing;
- a step has a bad timing;
- a step has no citation.

The checks also stop a name from being used twice. A signal and a param cannot share a name, and neither can a
param and a behaviour.

## A project's own scenarios

A scenario added for one building goes to that project's file, `data/systest/<project>.yaml`, never to this library.
One way to add one is from a sentence, with `systest.author.add_scenario`. A model proposes the steps using only the
ids above, and the same checks reject anything malformed. Such a scenario is marked `method: llm, status: proposed`
until a person confirms it.

## Testing a fault on purpose

- `scripts/systest.py --edit chw_plant "above 140 gpm" "above 190 gpm"` runs a sequence written differently. Both
  the expected values and the simulation change.
- `scripts/systest.py --override freeze_stops_supply_fan=false` runs a programmed-logic error. Only the simulation
  changes, so the step that checks it fails.
