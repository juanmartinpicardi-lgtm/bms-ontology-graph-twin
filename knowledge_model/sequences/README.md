# Typical sequences (the Equipment library's Logic tab)

One file per equipment family with a template: the control logic a unit of that family typically runs, as a
wiresheet. The Equipment library draws it for an entry, bound to the entry's own point list
(`src/projectmodel/equipment_library/logic.py`, `web/src/library/LogicTab.tsx`).

These are typical sequences, not a project's sequence. A building's own sequence of operation (W8, `sequences.py`)
always wins over these. For the system test and the Niagara output the recipes are in `knowledge_model/tests/` and
`knowledge_model/niagara/logic.yaml`; the values here follow the same library defaults.

## Which families have one

Every family with a template, 18 files: the 12 templates the mapper uses, and six of the seven drawing-only
templates (`mapper: false`, made for the library's 3D drawings), written 11 Dec 2026:

| File | What it controls | Why it is ours (`library`), not Guideline 36 |
|---|---|---|
| `lab_valve` | A venturi valve's flow setpoint: a hood valve follows its hood, general exhaust makes up the ventilation minimum or cooling, supply tracks the total exhaust less an offset; the valve's own controller sets the cone | G36-2021 has no lab sequence |
| `humidifier` | Run permission (fan proven, cold weather), a space humidity loop (duct loop without a space sensor), a duct high limit, the unit's own steam control | G36-2021 does not cover humidification |
| `vfd` | Hand/off/auto, the safety interlock, speed limits and ramp, failure and fault alarms. The speed loop itself is in the fan's or pump's sequence | A drive is a part of a fan or pump sequence |
| `fume_hood` | A variable-volume hood's exhaust from its sash and face velocity, set back with nobody there; a constant-volume hood's fixed flow; low face velocity and sash alarms | G36-2021 has no lab sequence; the owner's lab safety standard sets the values |
| `coil` | A duct coil's leaving air loop on its valve, and freeze protection. A reheat coil's setpoint reset cites G36 §5.6 | G36 covers coils only inside its units |
| `water_treatment` | A glycol make-up package: its own pressure-switch fill, the low tank lockout, and the alarms the BMS raises (low tank, low pressure, losing water) | No standard sequence; a shot feeder is dosed by hand |

**The point list follows the sequence.** A value a sequence reads from the unit has a slot in the family's template
and a row on its stand-in's point list (`library/entries/representative-<family>/points.yaml`), so it binds on a real
unit that has it. Added with these sequences: the humidifier's `space_humidity_sp` (`Zone_Air_Humidity_Setpoint`,
new in the Brick subset) and `high_limit_sp` (`Discharge_Air_Humidity_Setpoint` named high, limit or maximum); the
lab valve's `offset_sp`, `min_flow_sp` and `max_flow_sp` (`Air_Flow_Setpoint` named offset, minimum or maximum). A
named model's point list is never filled from here: it comes from the maker's documents, page cited.

**No file: `hydronic_specialty`.** An air separator, an air-and-dirt separator or an expansion tank is a passive
vessel: nothing in it is controlled, and its one usual point (a loop pressure sensor) belongs to the loop. Its Logic
tab keeps saying no typical sequence is written. The loop's low-pressure alarm is in the glycol make-up sequence,
where something acts on it.

## What is cited

Every block, parameter and option names a `source`, a key of the file's `sources`:

| `ref` | What it means |
|---|---|
| `ashrae-g36` (with `section`) | Patterned on ASHRAE Guideline 36-2021, that section. G36 is paid: the text here is ours, short, and never quotes it (`library/references.yaml`) |
| `lbnl-g36-modelica` | LBNL's open, simulated G36 implementation |
| `library` | Our typical sequence where no standard covers the unit (pumps, fans, unit heaters, fan coils, split systems...). Reviewed text, ours |
| `template` | The family's template (`knowledge_model/templates/<id>.yaml`): the slots the logic reads and writes |

Every block in these files has method `rule`: it comes from this file by rule, not from a model. An entry may add or
change blocks in `library/entries/<id>/logic.yaml` (see below): `llm` when a model read the entry's own controls
manual (then it cites the document and page), `human` when a person edited it (then it says who and when).

## A file

```yaml
id: vav                         # = file name
templates: [vav, rvav]          # the templates whose slots it binds to
title: VAV terminal unit
about: one or two sentences, in our words
basis: g36_56                   # the main source
sources:                        # key -> {ref, section?, title}
  g36_56: {ref: ashrae-g36, section: "5.6", title: VAV terminal unit with reheat}
options:                        # parts a unit may or may not have; on when one of `roles` is in its point list
  reheat: {label: Hot water reheat, roles: [reheat_valve], source: g36_56,
           without: "Cooling only (Guideline 36-2021 §5.5)"}   # what the unit is without it
  # off_if: air_cooled   -> off when the entry's variant.yaml says so, whatever the point list holds
inputs:                         # left column: what the logic reads
  - {id: zone_t, label: Zone temperature, roles: [zone_temp]}
  - {id: mode, label: Zone group mode, from: system, what: where it comes from}
params:                         # adjustable values, with a typical value
  - {id: occ_clg_sp, label: Occupied cooling setpoint, value: 75, unit: °F, roles: [occ_cooling_sp], source: library}
blocks:                         # the middle: what the logic does
  - {id: clg_loop, type: pid, label: Cooling loop, in: [zone_t, active_sp], source: g36_56, does: one sentence}
outputs:                        # right column: what the logic writes
  - {id: damper, label: Damper, roles: [damper], in: [flow_loop]}
```

- **Binding.** An input or output with `roles` is the entry's point placed on that template slot (the same rule as
  the 3D drawing), or a point whose class is one of `classes`. `avoid: [words]` drops a point whose name has one of
  them (a supply fan's status is not the exhaust fan's); `prefer: [words]` keeps only the points whose name has one,
  when any has. `from: system` means it does not come from the unit's
  own point list (the building's schedule, the boxes an air handler serves, the plant): it is never "missing".
- **Missing.** A point the logic needs that the entry's point list lacks is shown as missing, never invented.
  `optional: true` marks one the logic can do without (it says what it does instead). An entry with no point list
  yet shows every point as "no point list yet".
- **Options.** A node with `option: x` is drawn only when option x is on (or unknown, for an entry with no point
  list: then it is drawn dashed, "if fitted"); `unless: x` only when it is off.
- **Block types:** `pid`, `reset`, `trim_respond`, `select`, `enable`, `interlock`, `compare`, `limit`, `stage`,
  `lead_lag`, `alarm`, `requests`, `built_in` (the unit's own controller does it; the BMS gives it a setpoint or an
  enable).
- **Values** are typical, adjustable values (`(adj)`), not this unit's: the page says so. Nothing is simulated.

The loader checks every file when it loads: no key it does not know (quote a value that has a comma: in a
`{...}` line an unquoted comma ends the value and makes the rest a key), ids are unique, every wire names a node of
the file, every role is a slot of the templates, every class is in the knowledge model, every source key exists and
names a reference, and there is no loop in the wires: a wiresheet reads left to right (`tests/test_library_logic.py`).

## An entry's own logic (`library/entries/<id>/logic.yaml`)

Optional. Written when a model reads the entry's controls manual or a person edits the logic:

```yaml
blocks:                         # added, or replacing the block with the same id
  - {id: clg_loop, type: pid, label: Cooling loop, in: [zone_t, active_sp], does: ...,
     method: llm, document: d2, page: 41, confidence: 0.8}
params:
  - {id: occ_clg_sp, value: 74, unit: °F, method: human, by: name@example.com, date: 2026-12-11, why: owner standard}
drop:                           # blocks the unit does not have
  - {id: econ_enable, method: human, by: name@example.com, date: 2026-12-11, why: no economizer on this model}
```

An `llm` block must cite a document of the entry and a page; a `human` change must say who.
