# Viewer commands

The 3D viewers (equipment page `equipment3d.html`, plant page `plant3d.html`, and the digital twin
`digital_twin.html`, added for D4) take commands from the page that
embeds them. Voice (D4), the agent and the React shell (F1) drive the view this way. Commands only change the view:
camera, modes, selection and the simulated playback. They never write to the graph or to a source.

## Sending a command

```js
frame.contentWindow.postMessage({ pm: "cmd", id: "42", cmd: "explode", args: { amount: 0.6 } }, "*");
```

The viewer answers its parent with a receipt:

```js
{ pm: "receipt", id: "42", cmd: "explode", ok: true, result: { amount: 0.6 }, state: { ... } }
{ pm: "receipt", id: "43", cmd: "focus", ok: false, error: "no point Foo on AHU-2", state: { ... } }
```

- `id` is yours; it comes back as is.
- `state` is the view after the command (see below), so the caller never has to guess.
- A failed command changes nothing and says why in `error` (unknown point, bad value, unknown view).
- Only the parent window, the opener or the page itself may send commands.

When it has drawn, the viewer posts `{ pm: "viewer_ready", viewer: "equipment3d" | "plant3d" | "digital_twin", version: 1, commands: [...] }`
to its parent. In the same window (tests, `scripts/render_check.py`) use `await window.viewerApi.run(cmd, args)`,
which returns the same receipt.

## Commands

| Command | Arguments | What it does |
|---|---|---|
| `set_view` | `view`: hero, front, top, side, back, iso, fit (plant also: air, water); `labels`, `flow`, `tags` (plant): true/false; `quality`: ultra, high, medium, low, auto; `rotate`: true/false; `animate` (default true) | Camera preset and display toggles |
| `explode` | `amount` 0–1 | Pulls the parts apart (plant: the units and their parts) |
| `xray` | `on`: true, false or omitted to toggle | See-through shells; parts with points stay solid |
| `section` | `on`; `axis`: x, y, z (or across, height, depth); `at` 0–1; `flip` | Cuts the model with a plane |
| `focus` | `point` (id or label) or `part`/`parts` (equipment page) or `unit` (plant page, with `isolate`) ; nothing clears | Flies to it; a point's card opens |
| `select` | `point` (id or label), or `unit` on the plant page | Opens the details panel without moving more than needed |
| `highlight` | `point`/`points`, `part`/`parts` (equipment), `unit`/`units` (plant); `clear: true` | Glows the parts and flags the pins |
| `camera` | `position` [x,y,z], `target` [x,y,z], `fov`, `animate` | Free camera |
| `play` | `scenario` (normal, hot, …), `hour` 0–24 (equipment page), `speed` 0.1–64 | Runs the simulated values |
| `pause` | — | Stops the simulated clock |
| `stats` | — | Renderer (`webgpu` or `webgl`), quality, fps, draw calls, triangles; plant adds points, pinned, units, terminals |
| `state` | — | The view state, nothing changes |
| `list` | — | The commands this viewer knows |
| `undo` | — | Puts the view back as it was before the last command (50 steps) |

Point labels match without case; on the plant page add `unit` to pick the unit when two units share a point label
(`{ point: "Leaving Temp", unit: "CH01b" }`).

## Digital twin (D4)

The twin uses the same channel, receipts and `undo` (50 steps), with its own commands:

| Command | Arguments | What it does |
|---|---|---|
| `show_floor` | `floor`: an id (L2), a name (Level 2), a number (2), an ordinal (second), roof, basement, ground; all or nothing for the whole building | Opens that floor, as a click on the floor list |
| `select` / `focus` | `target`: a unit or room by id, tag or name (VAV-1-2-14); `focus` with nothing clears | Selects it and flies to it, opening its floor |
| `highlight` | `targets` (the first is used as the filter), or `clear: true` | Filters the view to what matches, as the search box |
| `set_view` | `mode` 3d / 2d (floor plan), `style` analysis / realistic, `explode` (number > 0 or true: exploded), `labels`, `systems`, `surroundings`, `overlay`, `section` with `section_at` 0–1, `color_by` status / system / mapping, `hour` 5–21.5, `quality`, `preset` (any: reset view) | The toolbar |

Its state: `{ floor, selected, mode, style, explode, labels, systems, surroundings, overlay, color, q, section: { on, at }, hour, quality }`.

## State

```js
{ camera: { position: [x,y,z], target: [x,y,z] }, view: "hero", xray: false, explode: 0,
  section: { on: false, axis: "x", at: 0.5, flip: false }, flow: true, labels: true, playing: true, speed: 1,
  scenario: "normal", sim_hour: 9.5, selected: null }       // plant adds tags
```

## Page options (query string)

- `?theme=light|dark`, `?renderer=webgl` (skip WebGPU), `?embed=1` (no tool bars), `?seed=…&scenario=…&hour=…`
  (simulated values the same on every load).
