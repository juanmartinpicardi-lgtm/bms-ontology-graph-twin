# Research: floor plans that match the drawing 1:1

Written 4 Dec 2026. The question: how do we get the twin's 2D and 3D floors to match the original plans exactly
(rooms, walls, positions), using the best models and open-source work available today?

## 1. The answer in short

**Don't ask a model to draw the building. Take the geometry from the PDF itself, and ask the model only what
things mean.**

- Our plans are CAD exports. Every wall line is already in the file as exact coordinates. Copying it is exact by
  construction; no model can do better than that.
- The best models of late 2026 still can't output exact coordinates from a picture. They are good at reading and
  at saying what something is.
- So the design is: **geometry from the file, meaning from the model, checks from rules, a person for what is
  left.** This is the same "candidates in, ids out" pattern the plan reader already uses, extended from labels to
  walls, doors and rooms.

What "100%" can honestly mean:

| Part | Reachable | Why |
|---|---|---|
| Position of every wall, door and room edge | Exact (same numbers as the PDF) | Copied, not estimated |
| Which lines are walls, which closed areas are rooms | High, but not 100% unattended | A judgement; checked by rules, unsure cases asked |
| The result after review | 100% of what the drawing shows | Every unsure item is flagged, never guessed silently |
| Scanned plans (no line work in the file) | Lower; can't promise 1:1 | Geometry must be estimated from pixels |

## 2. Where we are today

- A room is **one point** (where its number is printed), not an outline (`intake/floorplans.py`).
- "Which room is this unit in" is **the nearest room number**, which is why the reader often has to ask.
- The 3D view draws **every line of the page** as-is (`intake/vectors.py`): ducts, furniture and walls look the
  same, nothing is a wall, nothing has a height.
- There is **no real scale** (positions are fractions of the page crop) and floors are not lined up with each other.
- The model (`plan_meaning`) returns a coarse rectangle per room, read from the picture.

## 3. What the research says

Figures marked * come from a partial read of the paper (the rest was a machine summary); check before quoting.

| Source | What it measured | Result |
|---|---|---|
| "When Should a Network Emit Geometry…" (Aug 2026) | Gemini 3.1 Pro drawing walls from a picture, no training | Walls 81% right at a loose tolerance, **47% at a strict one***. "Topology roughly right, coordinates coarse" |
| AECV-Bench (Jan 2026) | Many models on plans | Reading text: up to 95%. **Counting doors and windows: 40–55%** |
| CivilCADBench (Nov 2026) | Models rebuilding a CAD file from a printed page, working as an agent that writes code | Best model 91% overall, geometry about 95%*; **layers (what each line is) only 60%** |
| BlueprintAgent (Sep 2026) | Structural drawings to a model, with rule checks that send the model back to re-read a zoomed area | Model alone 30%; fixed pipeline 82%; **with check-and-revisit loop 99%*** |
| FloorplanVLM (Feb 2026) | A model trained on 2M home plans | Outer walls 92.5%, rooms 89%*. Homes only; no code or weights found |
| Roboflow vision tests (2026) | Gemini 4 Argon against Opus 5.5 on finding and outlining objects | Argon 87.5% on average, Opus 82.0%; finding objects 82.5 against 74.5. Not on drawings |
| BenchCAD, as reported at launch | GPT-6 Astra rebuilding a 3D object from clean renders by writing CAD code | 95.9% shape overlap. Clean renders, not construction sheets |

The newest models (Gemini 4 Argon and Carbon, GPT-6 Astra, Opus 5.5) do not change the conclusion. "GPT-6 Astra" is
the best model in the CivilCADBench row above: the strongest published redraw is about 95% on geometry and 60% on
what each line is. No test of any of them on commercial construction floor plans was found.

What this tells us:

1. Picture-in, coordinates-out tops out around 80–95% and falls sharply when you ask for precision. It will not
   reach 1:1.
2. Models are strong at reading and at deciding what something is, when given something concrete to point at.
3. The big gain comes from **rule checks that trigger a targeted second look** (30% → 99% in one study).
4. All the trained floor-plan models are for homes (CubiCasa5K, ResPlan, RoomFormer). None is trained on commercial
   construction sets like ours, and CubiCasa5K's licence is non-commercial.

## 4. What our own files show

Tested on MSU Level 1 (`22-0045 Plans.pdf`, sheet M.201), a dev set. Liberty was not opened.

- The sheet has **43,000 line segments**, all exact.
- The architect's background is printed grey, the mechanical work black. Within the grey, line weight separates
  walls, doors and casework, old ducts, and grid lines. See
  `research-floor-plans/msu-level1-background-by-weight.png` (walls orange).
- Some sheets keep the **CAD layer names** (`A-WALL`, `I-WALL`, `A-DOOR`, `A-GLAZ`, `S-GRID`). Where they exist,
  "which lines are walls" needs no judgement at all. MSU has them on 3 sheets; ITD and Troop D have none.
- The scale is printed (`1/4" = 1'-0"`), so real sizes follow.
- A 40-line test (fill outward from each room number until a wall or door stops it) closed **8 of 11 rooms
  correctly with no model**. See `research-floor-plans/msu-level1-rooms-from-lines.png`. The three misses are a
  lab that opens onto the corridor without a door, and rooms cut by the sheet edge. Those are exactly the
  "what does this mean" cases a model is good at.

## 5. Recommended design

| Step | Who does it | What happens |
|---|---|---|
| 1. Pick the sheet | Rules | Per floor, use the architectural plan if the set has one, else the grey background of the mechanical plan |
| 2. Lines with their attributes | Parser | Every segment with layer, colour, weight, dash |
| 3. Which lines are walls | Layers if present; else model picks among line groups | One answer per group ("group 4 is walls"), not per line |
| 4. Doors, windows, open gaps | Rules find door swings and glazing; model proposes where an open gap should close | Model points at candidate gaps by id |
| 5. Rooms | Geometry | Closed areas between walls, matched to room numbers; a room with no outline or two numbers is asked |
| 6. Real scale | Rules | Scale note, checked against printed dimensions and grid spacing |
| 7. Stack the floors | Rules | Line floors up on the structural grid bubbles (A, B, 1, 2) and stairs |
| 8. Units in rooms | Geometry | "Inside the outline" replaces "nearest number". Should remove most of today's placement questions |
| 9. Check | Rules, then models | Draw the result over the page and measure the overlap per room; areas must add up to the floor; failed checks send the model back to that spot, zoomed in. Opus and Gemini vote, as today |
| 10. Review | Person | Only what failed a check or split the vote |
| 11. 3D | Viewer | Walls raised to the storey height, door openings cut; other line work stays flat on the floor |

Scanned plans take a separate, weaker path (model marks walls on the image, then lines are traced from that, and a
person corrects). Worth doing only when a real job needs it.

## 6. Models and open source

- **Models.** Opus 5.5 for the meaning calls and the check-and-revisit loop; Gemini as the second voter, as in the
  other jobs. Neither has been measured on this task on our sheets yet: the eval decides, not this document. No
  model training is needed to start.
- **GPT-6 Astra, for scanned plans (decided 4 Dec 2026).** A third model family, because it is the strongest
  published model at redrawing geometry and scans are the one case where geometry must be estimated. It is in the
  model list as `astra` (`ai/models.py`), called on Vertex AI's Model Garden so it is billed to GCP with no OpenAI
  key (`VertexOpenAI` in `ai/providers.py`). Google has it in private preview and our project has no access yet:
  until it does, a call answers "not enabled". It is in no job and no picker until the scanned-plan path is built.
  The Vertex model id and price are unconfirmed; `PM_MODEL_ASTRA` overrides the id.
- **Already in the repo:** `pdfplumber`, `pypdfium2` (lines, text, pictures).
- **Not added after all:** `shapely`. Outlines and areas are done with `numpy` and `Pillow`, already in the repo.
  Reading which layer each line is on is a small addition on top of `pdfminer` (`floor_model._LayerTags`). PyMuPDF does it out of the box but is AGPL, so not for the product without a licence.
- **Optional later:** `IfcOpenShell` (LGPL) to export the building as IFC; ArchCAD-400K / DPSS (NeurIPS 2025, code
  released) if we ever need a trained symbol and wall detector for sets with no layers and no clean line weights.

## 7. How we measure it

A hand-checked key for the dev sets (MSU, ITD, Troop D), scored like the other jobs:

- rooms found, and rooms wrongly invented;
- outline overlap per room (target 98% or more: the rest is wall thickness);
- room area against the drawing's own numbers where printed;
- units placed in the right room;
- share of items sent to a person.

Liberty stays held out: headline counts only.

## 7b. More test sets (found 5 Dec 2026)

The candidates as found. Which ones became examples, and why the others did not, is in §11 and `data/raw/SOURCES.md`.

**With an exact answer key: BIM models we can print plans from**

| Set | What it is | Why it helps | Licence |
|---|---|---|---|
| Medical-Dental Clinic ([buildingSMART community samples](https://github.com/buildingsmart-community/Community-Sample-Test-Files/tree/main/IFC%202.3.0.1%20(IFC%202x3)/Medical-Dental%20Clinic)) | Real 2-storey clinic (redacted). Architectural, HVAC (27 MB), plumbing, electrical, structural IFC, plus COBie spreadsheets of every room and piece of equipment | Print each floor to PDF with IfcOpenShell and the key comes for free: room outlines, areas, and which room each unit is in. The only commercial building with HVAC found under an open licence | CC BY 4.0, credit "BSI (2020) Medical-Dental Test Files, buildingSMART International" |
| Duplex Apartment (same repo) | 2-storey duplex, architectural + MEP + rooms-and-spaces IFC, COBie | Small and quick for a first end-to-end run. Residential, so not a main set | CC BY 4.0 |

The two printed sets would be cleaner than real bid sets (every sheet keeps its layers), so they test geometry and
scoring, not messy drawings.

**Real bid sets: same portal as Troop D** ([Missouri OA bid listing](https://oa.mo.gov/facilities/bid-opportunities/bid-listing-electronic-plans), public, no registration)

| Project | Why | PDF size |
|---|---|---|
| C2520-01 Replace HVAC-BAS & air handlers, Park Bldg, Western R&D Correctional Center | BAS and AHUs; small | 1.9 MB |
| O2449-01 HVAC and interior renovation, Professional Registration Bldg | Interior renovation, so architectural plans likely | 19 MB |
| R2511-01 Replace HVAC, boilers, pumps, controls, Troop B HQ & Crime Lab | Hydronic plant + controls; sister of Troop D (same owner, possibly same engineer) | 20 MB |
| R2507-01 Replace chiller & HVAC, Troop F HQ & garage | Two buildings in one set | 8.5 MB |
| M2430-01 Chiller system upgrade, Center for Behavioral Medicine | Central plant | 23 MB |
| W2401-01 HVAC replacement + lighting, Geological Survey Buehler & Annex | Two buildings, other engineer | 18 MB |
| R2417-01 Replace HVAC, Troop G HQ & Crime Lab | Small | 3.6 MB |

Troop D sister sets share a drafting style, so use only one or two of them for tuning and keep the others
from different engineers, to avoid tuning to one office's habits.

**Not usable:** FloorPlanCAD and CubiCasa5K (non-commercial licences); ResPlan (homes, licence unclear);
plan-room sites like Duncan Parnell (registration and terms).

## 8. Phases

| Phase | Outcome | Rough size |
|---|---|---|
| 1 | Walls, doors and room outlines from the line work on the three dev sets, real scale, the key and the score | 4–5 days. First pass built 4 Dec; the key is a draft |
| 2 | Model meaning calls and the check-and-revisit loop; units placed by outline | 2 days. Built 4 Dec for numbers drawn outside their room; shared areas are next |
| 3 | The twin in 2D and 3D drawn from true walls and rooms, floors stacked | 2 days. Built 4 Dec in the setup twin |
| 4 | Scanned plans, IFC export | IFC export built 4 Dec; scanned plans not built |

Section 10 has what was built and what it scores.

## 9. Design changes agreed on 4 Dec 2026

The design in section 5 stands, with five changes.

1. **One shared floor model in the middle.** Every reader writes into the same structure (`intake/floor_model.py`):
   drawing styles with a role, walls, door openings, rooms with an outline, unnumbered rooms, the scale. The twin,
   the unit placement and the IFC export read only that. A new kind of input needs a new reader, nothing else.
2. **Several readers that can be swapped, in a fixed order of trust.** For "which lines are walls": the CAD layer
   (parsed), a style named before (memory), a person's answer, a model's answer, then the "closes" rule (the styles
   that close the numbered rooms are the walls). Each answer keeps its method and confidence.
3. **No fixed line-weight rules.** Lines are grouped by style (layer, colour, weight, dash) per drawing set, each
   group is named once, and the names are remembered per building and, once approved, in the knowledge model
   (`knowledge_model/drawing_styles.yaml`, empty today).
4. **Models are picked per step by measurement.** Each model step is a job with a key and a bake-off, like the rest
   of the app. No model is named in the design.
5. **The key comes first, and the estimate was low.** Phase 1 is 4 to 5 days of work done properly, not 2 to 3.

## 10. What is built and what it scores (4 Dec 2026)

Built in one pass on 4 Dec, on the three dev sets only. Liberty was not opened.

| Part | State | Where |
|---|---|---|
| Lines grouped by style; CAD layers read | Built. Checked on the one layered sheet we have (MSU fire alarm plan: 18 styles named by layer, walls from `A-WALL` and `I-WALL`) | `intake/floor_model.py` |
| Walls by the "closes" rule | Built | same |
| Door openings closed on the wall line | Built (1.5 to 4.2 ft; up to 8 ft only when it gives a room of its own) | same |
| Room outlines put back on the drawn lines | Built | same |
| Rooms whose number is drawn outside them | Built: rule, then a model check | `intake/plan_rooms.py`, job `plan_rooms` |
| Real scale from the sheet | Built. Several scales on one sheet: the most frequent wins and the others are listed | `floor_model.scale_of` |
| Units placed by "inside the outline" | Built, conservative: only an outline closed by its own walls changes a placement | `intake/floor_geometry.py` |
| Floors lined up for the 3D stack | Built by sheet position (same sheet size, same scale, same place). Not by grid bubbles | `floor_geometry.register` |
| Twin: walls standing, rooms tinted, 2D and 3D | Built, checked in headless Chrome | `app/intake_twin.html` |
| IFC export | Built: storeys, rooms as spaces, wall lines as drawn. Valid IFC4 (0 schema problems in IfcOpenShell) | `intake/ifc.py`, `GET /api/setup/{slug}/building.ifc` |
| A model that names drawing styles | **Not built.** The hook is there (`model_roles`), but on our sheets the layers and the rule already find the walls, so there was nothing to measure a model against | |
| Scanned plans | **Not built.** A scan is detected and said so; nothing is guessed. GPT-6 Astra cannot be called from our project yet | |
| Door swings, windows, wall thickness, storey height | **Not built.** Storey height is assumed 10 ft and shown as assumed | |

**Scores.**

- *Geometry on a plan we drew ourselves* (`tests/test_floor_model.py`): four 20 ft rooms come back at 400 sq ft
  within 3%, every corner within one PDF point of the wall line.
- *Rooms that get an outline, rules alone, six dev floors, 148 room numbers:* 83 closed by their own walls, 17 closed
  across an opening, 7 by a number drawn outside, 26 sharing an area with another number, 15 not closed. Closed
  outlines lie 93% on drawn lines (the rest is door openings).
- *Troop D, all three levels, with the model check:* all 80 rooms have an outline: 53 closed, 6 across an opening,
  14 by a number drawn outside, 7 sharing an area. About 3 cents a building.
- *Room outlines check (`plan_rooms`), 21 numbers, two runs:* Opus 5.5 21 and 21, Gemini 4 Hydrogen 21 and 19,
  Gemini 4 Argon 11 and 18 (its other answers failed our checks). The rule alone: 6. Opus is the default.
- *Units in the right room from the plan alone (Troop D key, 56 terminal units):* 28 before, 32 now. Questions to a
  person on the plans step: 30 before, 23 now. Placements at 85% confidence or more: 25 before, 37 now.

**What these numbers do not say.** There is no hand-checked key of room outlines yet. The 21-number key was drawn
up by eye by the coding assistant (`data/ground_truth/floor_rooms_draft.csv`) and is small. "Closed by its own
walls and 93% on drawn lines" means the outline is copied from the drawing; it does not prove the outline is the
right room. By eye, on Troop D level 1, 22 of 23 closed outlines are the room as drawn (the stair is cut short).
MSU and ITD are weaker than Troop D: their plans grey out the existing building and draw new work over it, so
fewer rooms close (MSU M201: 7 of 13; ITD: 11 of 27).

**Next, in order of value.**

1. A person checks the draft key and adds room outlines for one floor per dev set. Without it "1:1" stays a claim.
2. Shared areas (26 of 148): ask a model whether two numbers are one open area or a wall is missing, by id.
3. A button for the IFC file in the setup, and the same walls in the published twin.
4. Grid bubbles for lining floors up when sheets differ; door swings and windows as objects.
5. Scanned plans, when Astra can be called or a real job needs it.

## 11. More buildings to test on (5 Dec 2026)

Four more buildings are in **Add a building › Try it with an example project**, each marked **Floor plans only · not a
complete package**: they offer the floor plans step and nothing else. Sources and checksums: `data/raw/SOURCES.md`.

| Example | What it is | Why it is useful |
|---|---|---|
| Medical-Dental Clinic (sample model) | buildingSMART's sample IFC models of a real two-storey clinic (CC BY 4.0), printed as three HVAC plans by `scripts/print_clinic_plans.py` | **An exact answer key** (`data/ground_truth/clinic/`): 263 rooms with their outline in metres and in page points, 126 units (2 AHUs, a chiller, 8 fans, 115 VAVs) with the room each is in, 117 feeds. Next step 1 of §10 asked for this |
| Professional Registration Building (Missouri O2449-01) | Office floor, about 150 rooms, Timberlake Engineering | Large, dense, grey architectural background |
| Troop F Headquarters (Missouri R2507-01) | Basement, main level and a garage, mechanical and electrical on the same sheets | Two buildings in one set; ME sheet numbers |
| Troop G Crime Lab (Missouri R2417-01) | One small floor and the roof, McClure Engineering | Another engineer's style, M3.0 sheet numbers |

The clinic is printed from a model, so its sheets are cleaner than a real bid set: it tests geometry and scoring,
not messy drawings. Its room numbers are the model's own (1C18, 2D05); nothing was changed to suit the reader.

**First read, rules only (5 Dec).**

| Example | Floors | Rooms | Units placed | What it shows |
|---|---|---|---|---|
| Clinic | 3 of 3 | 1 of 263 | 120 of 126, class right for all 120 | Room numbers like `1C18` are not taken as room numbers (`ROOM_NO`), so units can't be placed in rooms: 1 of 115 VAVs in the right room |
| Professional Registration | Level 1 and roof | 185 | 13 | Few tags drawn as text |
| Troop F HQ | Level 1 only | 64 | 1 | Basement and garage sheet titles are not recognised as floors |
| Troop G | Level 1 | 4 | 0 | Small sheet with few labels |

**After the fix (5 Dec).** `ROOM_NO` now also takes floor + department + number (`1C18`, `2D05`, `1AC1`), and
`floor_of` reads a floor named after the dash ("PLAN - FIRST FLOOR", "PLAN - BASEMENT - OVERALL", "PLAN -
HEADQUARTERS ROOF"). Rooms found on Troop D, MSU, ITD and the other Missouri sets did not change.

| Example | Floors | Rooms | VAVs in the right room | Still open |
|---|---|---|---|---|
| Clinic | 3 of 3 | 227 of 263, none wrong | 49 of 115 (109 found) | 36 rooms missed; the nearest room label is often the room next door |
| Troop F HQ | Basement, Level 1, roof | 54 | n/a | The radio shop sheet is a second building: skipped, where before its 10 rooms were counted in Level 1 |

**Unit symbols and ducts (6 Dec, `intake/ducts.py`).** Three rules, each copying the drawing:

1. A bold tag is printed beside its unit. The unit is the closed shape next to the tag, in the drawing style that
   puts about one shape beside each tag. The shape's centre, not the tag's, is tested against the room outlines.
2. The duct style is the CAD layer named for ducts, else the style whose lines run into the most unit symbols.
3. Duct lines that touch are one network. A network with exactly one air handler drawn on it is fed by it;
   otherwise one question is asked for the whole network, and the answer gives every box on it its feed.

| Clinic | Before | After |
|---|---|---|
| VAVs in the right room | 49 of 115 | 81 of 115 (108 with the key's own room outlines: the rest is rooms not closed) |
| Units on their symbol | 0 | 112 of 118 |
| Feeds | 0 of 117 | 0 until the two questions are answered, then 106 of 117, none wrong |

Limits: supply and return cross on a plan, so each floor reads as one network and two air handlers on one sheet
cannot be told apart by lines. On Troop D, MSU and ITD nothing is found (units are loose lines, no duct layer), so
nothing changes there.

Downloaded and kept out of the picker: C2520-01 (risers and mechanical rooms, no floor plans), M2430-01 (only the
chiller room is planned), R2511-01 (text drawn as outlines), W2401-01 (scanned: kept for the scanned-plan path).
Not usable: FloorPlanCAD and CubiCasa5K (non-commercial licences), ResPlan (homes, licence unclear), plan-room
sites that need registration.

## 12. Floors as drawn in the graph and the published twin (6 Dec 2026)

Next step 3 of §10 ("the same walls in the published twin") and the outline check of next step 1.

**What is copied, what is assumed.**

| | From the drawing | Assumed or generated |
|---|---|---|
| Wall lines | Place, length and angle of every wall line, at the printed scale; CAD's short pieces on one line joined | Height: 10 ft |
| Room outlines | Corners, area, how the outline closed, on the drawn lines | A room that did not close: a dashed square at its number |
| Floors stacked | Lined up by sheet position (§10) | Floor-to-floor height |
| Units | Where the plan draws the symbol (else its tag) | Equipment models; mounting by kind |
| Not drawn | | Core, corridors, furniture, facade (the generated building's) |

**In the graph.** `Floor.attrs.plan` (frame, walls and doors in metres, scale with its method, lined-up rule, wall
styles, source sheet), `Room.attrs.outline` (polygon in metres, area, status, method, confidence, why, source) and
`number_m`, and `at_m` on each unit's location edge. Metres run east and south from the corner of the floor's plan
frame; floors lined up on their sheets share it.

**Questions.** A number whose walls do not close is asked: one of the unnumbered areas within 42 ft, or keep it a
point. A number whose area holds another named number is asked: one open area, or a wall is missing. A number with no
name in a named room's area (an airflow, a note) gives the area to the named room, by rule.

**Fix.** A floor printed on several sheets kept the last sheet's room readings, while the walls were read on the first:
ITD Level 1 (demolition, new work, piping) had no outline at all. The first reading is kept.

**Scores, rules only** (`scripts/eval_room_outlines.py`).

| Check | Rooms | Right | Wrong | No outline | Notes |
|---|---|---|---|---|---|
| MSU M201 + M202 + M203, by eye | 36 | 23 + 2 from a detail view | 6 | 4 | 1 unsure; 5 numbers that are not rooms, 1 of them given an outline (BALANCE TO 180 CFM) |
| ITD Level 1, by eye | 27 | 16 | 9 | 2 | 7 of the 9 are two or three rooms as one area |
| Clinic, exact key (IoU with the model's rooms) | 257 | 168 at IoU ≥ 0.8, 184 ≥ 0.5 | | 55 | median IoU 0.99 |

The by-eye verdicts are the coding assistant's (6 Dec), over the outlines drawn on the page
(`data/ground_truth/floor_outlines_check.csv`); a person should go over them. The script reports an outline whose
area moved more than 3% since the check as "changed, look again" instead of scoring it. Liberty was not run.

**Next.** A person's pass over the verdicts; the model check of §10 for shared areas (a missing wall by id); outlines
from an enlarged detail view placed at the room's place in the plan; the four MSU rooms whose grey walls stay open.

## Sources

- [When Should a Network Emit Geometry, and When Should It Detect It?](https://arxiv.org/abs/2608.25608)
- [AECV-Bench](https://arxiv.org/abs/2601.04819)
- [CivilCADBench](https://arxiv.org/abs/2611.28853)
- [BlueprintAgent](https://arxiv.org/abs/2609.07362)
- [FloorplanVLM](https://arxiv.org/abs/2602.06507)
- [SIM 2.0](https://escholarship.org/content/qt13c513j2/qt13c513j2.pdf) (outline only; the body could not be read)
- [ArchCAD-400K](https://arxiv.org/abs/2503.22346), [FloorPlanCAD](https://arxiv.org/abs/2105.07147),
  [ResPlan](https://arxiv.org/abs/2508.14006)
- [Gemini 3 Pro vision](https://blog.google/technology/developers/gemini-3-pro-vision/)
- [Gemini 4 Argon leads Roboflow's vision benchmark](https://roboflow.com/blog/gemini-4-argon-vision),
  [Opus 5.5 vs Gemini 4 Argon](https://playground.roboflow.com/models/compare/claude-opus-5-5-vs-gemini-4-argon)
- [GPT-6 Astra announcement](https://openai.com/index/gpt-6-astra/),
  [GPT-6 Astra's impact on CAD](https://zerowithdot.com/blog/gpt-6-astra-impact-on-cad/),
  [OpenAI models in Google Cloud's Model Garden (preview)](https://www.digitalapplied.com/blog/openai-models-google-cloud-model-garden-preview)
- [buildingSMART community sample files](https://github.com/buildingsmart-community/Community-Sample-Test-Files),
  [Missouri OA bid listing](https://oa.mo.gov/facilities/bid-opportunities/bid-listing-electronic-plans)
