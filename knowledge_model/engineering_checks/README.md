# Engineering checklists for the 3D viewers

One file per viewer type. Each file lists what an engineer checks on a drawing of that equipment. The checks are things like:

- the order of parts along the air or water flow;
- where each sensor sits relative to its component;
- flow directions;
- which lines carry the valves and dampers;
- whether every drawn point is traceable to its source.

They replace photo-realism as the D7 target.

The checklists were written from standard practice **before looking at our renders**, so they are not tuned to what we already draw. The git history shows this: they were committed before any change to a viewer that was made to pass them.

## Format

```yaml
viewer: ahu
title: Air handling unit (multiple-zone VAV)
basis: [G36, HB-SE]
items:
  - id: ahu.mat
    check: The mixed air temperature sensor is downstream of the outside and return air dampers and upstream of the filters and coils.
    basis: G36
    when: has:mixed_temp
```

- `check` is one statement that is either true or false on the drawing.
- `when` gives the facts from the source that make an item apply. Without `when`, the item always applies. With `when`, it applies only if at least one listed fact is true. A list means "any of these". Facts are:
  - the variant flags the viewer derives from the points, for example `mixing_box`, `air_cooled`, `kind=electric`;
  - `has:<role>`, true when the unit has a source point in that template slot;
  - for the plant, `unit:<template>` and `chiller:<flag>`.

  An item whose `when` is false is not applicable and is not scored.
- `how: data` means code checks the item, not a judge (see `_common.yaml`). Every other item is judged from the renders.

## Scoring

`scripts/engineering_check.py` renders each viewer and sends the images to both judges, Gemini and Claude Opus 5.5, with:

- the applicable items;
- the source's point names;
- what the source says about the unit.

Each judge marks every item `pass` or `fail`. "Can't tell from the images" counts as fail, because the drawing has to show it.

A viewer's score is the share of its scored items that pass. Items marked "per source" in `per_source.yaml` are left out of the score and listed with their reason. These are items the source data contradicts; for example, the data says a chiller is air-cooled. The floor is 85% on every viewer, the same as the rest of the project, and the aim is 100%.

## Sources of the checks (`basis`)

| Code | Source |
|---|---|
| G36 | ASHRAE Guideline 36-2021, *High-Performance Sequences of Operation for HVAC Systems*: sensor locations and equipment arrangements in its sequences and figures (VAV terminal units, multiple-zone VAV air handlers, chilled and hot water plants) |
| HB-SE | ASHRAE Handbook, *HVAC Systems and Equipment*: air-handling units, coils, fans, hydronic systems (expansion tanks, air separation), pumps, cooling towers, boilers, heat exchangers, unitary and split systems |
| HI | Hydraulic Institute pump installation practice: suction straight run, strainer, check valve on the discharge, isolation valves |
| ASME IV | ASME Boiler and Pressure Vessel Code, Section IV: a relief valve on every heating boiler |
| NEC | NFPA 70: a disconnect within sight of each motor and of each piece of HVAC equipment; electric duct heaters interlocked with airflow |
| UTIL | Utility service practice for metering: CT-rated metering with the feeder through the CTs and the meter on the CT secondaries, ANSI C12 meter forms |
| TYP | Typical sequences and drawings practice: controls drawings (points shown on the component they measure or command), flow arrows, pipe and duct service identification (ASME A13.1 colours and labels) |
