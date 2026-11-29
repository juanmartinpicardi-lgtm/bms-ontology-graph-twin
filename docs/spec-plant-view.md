# Plant view

One page that shows a building's water plant and the air side it serves, built from the knowledge graph. Same
renderer, pins and commands as the equipment page (`docs/spec-equipment-3d.md`, `docs/viewer-commands.md`).

## What it shows

- **Units**: the plant system node's drawn children (chillers, pumps, boilers, towers, heat exchangers), plus drawn
  units linked to them by `feeds` edges that sit in no other plant. Each unit is drawn by its own builder, so every
  point keeps the anchor it has on the equipment page.
- **Order**: the `feeds` edges inside the plant give each unit a stage (longest path: pumps → chillers). Stages are
  rows, the first in front.
- **Piping**: unit ports (the outer end of each builder's named pipe) are joined to a distribution header between
  rows, a supply header behind the last row and a return header in front of the first. Supply and return mains run
  to the consumers. Flow meter, temperature wells, plant controller, and a dp sensor or bypass valve only where the
  plant has a point for them.
- **Consumers**: drawn units outside the plant that plant units feed (Troop D: AHU01). The AHU draws a riser instead
  of its branch manifold.
- **Air side**: each consumer AHU and the terminal units it feeds, by floor: riser, one trunk per floor, a box per
  terminal (fan-powered boxes get a fan), status strip, floor tag with the count.
- **Points**: every point of every unit, and the plant's own points (lead/lag, supply and return temperature, flow),
  placed on the shared parts by the `_plant_system` pin rules in `knowledge_model/templates/anchors.yaml`.
- **Values** are simulated (badge on the page), one simulator per unit on the same day and scenario.

Nothing is drawn that the graph does not say. A plant without `feeds` edges still draws, all units in one row.

## Pin rules

Points with no anchor slot get a part from `pin_rules` (in order, first match wins), else `pin_fallback`:

```yaml
pin_fallback: control_panel
pin_rules:
  - {all: [evaporator, flow], part: chw_entering_pipe, at: 0.75}
  - {any: [condenser, condensing, discharge], part: condenser}
```

Words come from the point's label and description, through the name-parsing rules (`chws` → chilled water supply).
`pinned_by` in the payload says how each point was placed: `anchor`, `pin rule` or `fallback`.

## Interaction

Views: Plant (hero), Plan, Front, Air side, Water side. Modes: explode, X-ray, section, flow, unit tags, point pins,
play/pause and speed, scenario. Click a unit tag or card to fly to it (its part labels show); click a pin for the
point's details. Part labels and terminal tags show only when the camera is near.

## Files

- `src/projectmodel/plant_view.py`: payload (`plant_payload`), pin coverage, page render.
- `src/projectmodel/app/plant3d.html`, `src/projectmodel/app/plant3d/plant3d.js`: page and layout.
- Export: `scripts/export_plant3d.py troop-d/documents` (or any project with a plant).

## Done-when (D7) on Troop D

Chilled water plant opens with 2 chillers, 2 pumps, AHU01 and its 56 terminals; 93 of 93 points pinned; 60 fps
(WebGPU, MacBook, headless Chrome); page ready in about 1.3 s.
