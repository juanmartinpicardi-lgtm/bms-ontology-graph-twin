---
name: troubleshoot-symptom
description: Find why a zone or unit misbehaves (too warm, too cold, humid, stuffy, noisy, not reaching setpoint, an alarm) by walking the chain that serves it - zone, terminal unit, air handler, water plant, machines - and say which link to check first on site.
version: 3
metadata:
  projectmodel:
    scope: global
    applies_to: {agent: true, command: troubleshoot, levels: [room, equipment, point]}
    status: active
    locked: false
    method: human
    approved_by: project-model-team
    evidence: ["src/projectmodel/agent_tour.py", "docs/backlog.md item 17"]
---
# Troubleshoot a symptom

Version 2 broadens the first version ("troubleshoot a warm zone") to any symptom. Version 3 reads the operating
values when the building has them (`read_values`, or `operating` in the command's facts). It is what `/troubleshoot`
runs.

## When to use

A person says a space, zone, terminal unit or system misbehaves: too warm or too cold, humid or dry, stuffy or
drafty, noisy, cannot reach its setpoint, keeps alarming, or a simulated scenario pushes it out of range. Also when
they ask "what would I check first?" about a unit.

## Procedure

1. **Name the symptom and the medium.** Too warm, humid: cooling (chilled water, the air handler's cooling coil).
   Too cold: heating (hot water, reheat, electric heat) or too much cold air. Stuffy, drafty, noisy, low airflow:
   air (damper, fan, duct static pressure). An alarm: the alarm's own point first. When no symptom was said, walk
   the whole chain and say what each link could cause.
2. **Zone.** The zone's temperature (or humidity, CO2) sensor and its setpoints: occupied and unoccupied, cooling
   and heating. An override, a schedule or a mode can explain the symptom with nothing broken.
3. **Terminal unit.** `describe` the VAV or FCU: damper command and position, airflow and its setpoints, reheat
   valve or electric heat, fan on a fan-powered box. Missing required points are themselves a finding: the BMS
   cannot see or act on what is not there.
4. **Air handler.** `upstream` with medium `air`: the AHU that feeds the terminal unit. Discharge air temperature
   and setpoint, cooling and heating valves, supply fan status and speed, duct static pressure, outside air damper.
5. **Plant.** `upstream` with medium `chilled_water` for a cooling symptom, `hot_water` for a heating symptom: the
   plant, then its chillers or boilers and pumps. Supply water temperature against its setpoint, the plant enable,
   pump status.
6. **Sequences.** `behaviour` (or `read_sequence`) on each link: the control loops, resets and requests the
   sequences of operation state. A zone request that resets the AHU's discharge air setpoint, or a trim-and-respond
   on the plant, explains many "every zone is warm" cases.
7. **Checks.** A link whose checks fail (a point not on the BMS, a class that does not fit, sources that disagree,
   a missing template point) is a likely weak link: say so.
8. **Answer.** Lead with the link to check first and why, then the chain as a short list (one line per link, each
   cited with its trust word), then what to check on site, cheapest first: setpoint and override, the sensor, the
   damper or valve, the fan or pump, the plant.

## With operating values

Some buildings have values (today only simulated demo states, like Alpha's; later a BMS). Then the command's facts
carry `operating`: for each start, the walk up the chain with what the values say at each link (`findings`, each
with a `cite`) and the `likely_cause`, found by rules: the deepest link whose own finding is the cause.

- Lead with the likely cause and the evidence for it: the two or three readings that prove it, each with its
  number and unit and its citation. Then how the fault reaches the symptom, link by link, one line each, from the
  symptom up ("78 °F with the damper 100 % open → AHU-2 can't reach 55 °F, its valve wide open → CH-2 makes 47.8 °F
  water → its condenser valve isn't proven open").
- For a zone, say what the other zones on its air handler show (`same_air_handler`): several warm points upstream,
  one alone points at its box.
- Then the checks on site, cheapest first, each naming the point that will show it worked. End with what to do
  meanwhile when a stand-by machine could carry the load (another chiller, a lag pump).
- Say once that the values are simulated (a demo state, not a BMS reading).

## Pitfalls

- Without operating values the graph says how things are connected and what the sequences intend, not what runs.
  Never say a damper *is* closed; say what to check and where. With simulated values, say they are simulated.
- A `feeds` link the mapper inferred (trust *likely* or *unsure*) may be wrong: say so when the answer rests on it.
- One zone with the symptom points at the zone or its box; every zone on an air handler points at the AHU or the
  plant.
- Too cold in summer is often too much cold air (minimum airflow, a stuck damper), not a heating fault.
- Design documents state intent (*stated*); the submittal and BMS state what is installed.

## Verification

Every link of the chain is cited to a node id from a tool result or the command's facts, and the missing links (no
AHU found, no plant found, no sequence) are named rather than guessed.
