# Viewer commands

The 3D viewers (equipment page `equipment3d.html`, plant page `plant3d.html`, and the digital twin
`digital_twin.html`, added for D4) take commands from the page that
embeds them. Voice (D4), the agent and the React shell (F1) drive the view this way. Commands only change the view:
camera, modes, selection and the simulated playback. They never write to the graph or to a source.

## Data in, clicks out

A viewer page runs in its own frame and gets its data from the page that embeds it, without reloading
(`ViewerFrame` in `web/src/ui.tsx`):

```js
parent.postMessage({ pm: "ready" }, "*");                       // the viewer, once, when it can take data
frame.contentWindow.postMessage({ pm: "data", data: msg }, "*"); // the app: the data, again on every change
parent.postMessage({ pm: "event", value: { ... } }, "*");       // the viewer: a click or a selection
```

A new `msg` is posted to the page that is already there, so the viewer keeps its camera. A framed page that wants to
leave posts `{ name: "go", to }`, and the app opens that page.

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
| `cutaway` | `on`: true, false or omitted to toggle | Takes the casing fronts (covers) off to show the inside; the normal view keeps them closed |
| `section` | `on`; `axis`: x, y, z (or across, height, depth); `at` 0–1; `flip` | Cuts the model with a plane |
| `focus` | `point` (id or label) or `part`/`parts` (equipment page; `pad` 0–3 leaves room round the part, `isolate: false` keeps the rest solid) or `unit` (plant page, with `isolate`) ; nothing clears | Flies to it; a point's card opens. A part is shown on its own: the rest is ghosted and only the pins of its points stay |
| `select` | `point` (id or label), or `unit` on the plant page | Opens the details panel without moving more than needed |
| `highlight` | `point`/`points`, `part`/`parts` (equipment), `unit`/`units` (plant); `clear: true` | Glows the parts and flags the pins |
| `camera` | `position` [x,y,z], `target` [x,y,z], `fov`, `animate` | Free camera |
| `play` | `scenario` (normal, hot, …), `hour` 0–24 (equipment page), `speed` 0.1–64 | Runs the simulated values |
| `pause` | — | Stops the simulated clock |
| `scenario` | `playback`: a system test run from `GET /api/projects/{site}/{input}/systest/playback?scenario=&unit=`; `step` or `t` to start at; `play` (default true); or `clear: true` | Plays the run on the pins: each point the run reads shows its value, the current step's points are flagged, plant units run as the run says. Values are simulated |
| `seek` | `t` (seconds into the run) or `step` (index or step id) | Moves a loaded run |
| `stats` | — | Renderer (`webgpu` or `webgl`), quality, fps, draw calls, triangles; plant adds points, pinned, units, terminals |

Quality levels (equipment and plant, `core.js` QUALITY): **ultra** screen resolution with full-resolution ambient
occlusion, glow and shadows (FXAA); **high** (the default) screen resolution, 4x MSAA, glow and shadows; **medium** up
to 1.5x, 4x MSAA and shadows; **low** 1x and FXAA. **auto** starts at high, steps down while under 55 fps, and steps
back when a lower level does not raise the frame rate (the browser caps it, not the GPU). The shell sends
`{pm: "inset", top, bottom}` (px its bars cover) so camera presets frame the model between them.
| `parts` | — | The named parts and the source point ids on each (plant: per unit, plus the plant's own parts). Read only, used by the engineering check's traceability items |
| `points` | — | The unit's points with the part each sits on (`{id, label, cls, part, role}`). Read only, equipment page |
| `values` | `points` (ids or labels), or nothing for all | Each point's value now (`{text, state}`), simulated or from the loaded run. Read only, equipment page: the shell's part panel reads it |
| `state` | — | The view state, nothing changes |
| `list` | — | The commands this viewer knows |
| `undo` | — | Puts the view back as it was before the last command (50 steps) |

Point labels match without case; on the plant page add `unit` to pick the unit when two units share a point label
(`{ point: "Leaving Temp", unit: "CH01b" }`).

`play`, `pause` and `speed` drive a loaded run (60 simulated seconds per second at 1×; it loops). Scenarios for a
unit or a plant: `GET /api/projects/{site}/{input}/systest/scenarios?equip=<node id>` or `?system=<plant node id>`
(only projects published from a guided setup have them).

## Events

Besides receipts, the viewer posts events to its parent:

```js
{ pm: "viewer_event", viewer, event: "select", point: { id, label, cls, part, role, equipment: { id, label }, value } }
{ pm: "viewer_event", viewer: "plant3d", event: "select", unit: { id, label, template, role, status } }   // or terminal
{ pm: "viewer_event", viewer, event: "state", state: { ... } }   // the view changed inside the viewer (camera moves excluded)
```

In the React shell, `web/src/viewer3d/channel.ts` holds the channel: `activeViewer()?.run(cmd, args)` reaches the 3D
view on screen (also `window.pmViewer`), so the shell's controls, the agent and voice change the same state.

**Warm unit viewers** (`web/src/viewer3d/pool.ts`, D4 speed). A unit's viewer loads in 1 to 3 s from cold, so the shell
keeps some alive: while the digital twin is on screen and the browser is idle, it loads the two likeliest units in
hidden frames (the unit picked on the twin, the unit last opened on Equipments, then the air handlers), and when the
Equipments page closes its viewer is kept too, at most two waiting. A waiting viewer is paused through its own
"tab hidden" handler (no frames, the simulated clock stops) and is moved onto the page with `Element.moveBefore`,
which keeps its document alive, so it shows as it was left, with no reload. Browsers without `moveBefore` load a new
frame each time, as before. Waiting frames carry `data-parked` and never count as the view on screen for the agent.
`window.pmViewerPool.parked()` lists them.

**Voice parity** (Dec 2026, `voice-and-actions.md`). Every control a viewer shows is also reachable by name: the
dock's generic layer (`web/src/dock/screen.ts`) scans the shell's viewer toolbar and the same-origin viewer frames
(the twin's toolbar, its type filter, the drawing's units) for buttons, fields and choices, and `press` / `fill_form`
click or set them as a person would. The commands above stay the fast path the agent prefers (`set_view`, `focus`,
`select`, `highlight`); the generic layer covers what has no command. The view state the agent sees each turn
(`[screen]` note, `view`) is this channel's `state`. "Explode the AHU" when there are several now asks which one
before opening a viewer (the resolver's `ambiguous` flag); a named unit ("AHU 2") opens as before, warm when parked.

## Digital twin (D4)

The twin uses the same channel, receipts and `undo` (50 steps), with its own commands:

| Command | Arguments | What it does |
|---|---|---|
| `show_floor` | `floor`: an id (L2), a name (Level 2), a number (2), an ordinal (second), roof, basement, ground; all or nothing for the whole building | Opens that floor, as a click on the floor list |
| `select` / `focus` | `target`: a unit or room by id, tag or name (VAV-1-2-14); `focus` with nothing clears | Selects it and flies to it, opening its floor |
| `highlight` | `targets` (the first is used as the filter), or `clear: true` | Filters the view to what matches, as the search box |
| `trace` | `from` (a unit), and `to` (another unit) or `direction` down / up; `clear: true` | Draws what `from` feeds (down), what feeds it (up), or the shortest way through feeds and parts from `from` to `to` (a zone → its AHU → the plant → a chiller) as flow lines; the units on it keep their status colour and the rest greys out. Selects `to` (or `from` going up). Returns `{from, to, direction, count, steps or units, types, floors, flagged}`. A click on the view clears it |
| `set_view` | `mode` 3d / 2d (floor plan), `style` analysis / realistic, `explode` (number > 0 or true: exploded), `labels`, `systems`, `surroundings`, `overlay`, `section` with `section_at` 0–1, `color_by` status / system / mapping, `hour` 0–24 (the building's local time; stops following now), `date` YYYY-MM-DD, a month or a season (winter, spring, summer, autumn, in the building's hemisphere), `now` true (follow the building's clock), `season`, `weather` true/false, `quality`, `preset` (any: reset view) | The toolbar |

Its state: `{ floor, selected, mode, style, explode, labels, systems, surroundings, overlay, color, q, section: { on, at }, hour, quality, now, date, season, weather, place, weather_now, trace, values }`. `values` is the demo state's title when the building has one (the server's `twin_state.py`: the same numbers the agent reads), else `page` (the page's own simulated values). The style is realistic by default.

## Sequences (item 13)

The sequences viewer (`app/sequences.html`) takes the same channel. Embedded in the React page (`?embed=1`) it hides
its own sequence buttons and Read/Simulate switch: the page's chips (with their conflict and gap counts) and switch
drive it, so each control is shown once. It announces `viewer: "sequences"`.

| Command | Arguments | What it does |
|---|---|---|
| `set_sequence` | `id`: a sequence id | Opens that sequence, as a click on its chip |
| `set_mode` | `mode`: read or sim | Reads the text with its links, or simulates it on the graph |
| `play` | none | Simulates the sequence on screen from the start (or where it was paused); returns what each step says |
| `pause` | none | Pauses the simulation |
| `seek` | `step`: 1 to the number of steps | Jumps the simulation to that step and stops there |

Its state: `{ sequence, mode, step, steps, playing, selected }`. The agent's `simulate` tool drives these. It also takes `{ pm: "data", data: { seq, mode } }` (ViewerFrame).

## State

```js
{ camera: { position: [x,y,z], target: [x,y,z] }, view: "hero", xray: false, cutaway: false, explode: 0,
  section: { on: false, axis: "x", at: 0.5, flip: false }, flow: true, labels: true, playing: true, speed: 1,
  scenario: "normal", sim_hour: 9.5, selected: null,
  playback: null | { id, scenario, title, unit, t, duration, step, step_id, steps, status } }   // plant adds tags, unit
```

## Page options (query string)

- `?theme=light|dark`, `?renderer=webgl` (skip WebGPU), `?embed=1` (no tool bars; in a frame under 420px high the header shrinks to the name and the simulated line, and the point card and zoom bar are hidden, so the cards do not cover the unit), `?shell=1` (the React shell draws
  the header, tool bars, mode bar and details; the view sends `select` events instead of opening its own panel), `?seed=…&scenario=…&hour=…`
  (simulated values the same on every load).
