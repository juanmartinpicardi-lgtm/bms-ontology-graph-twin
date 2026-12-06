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
- **To add:** `shapely` (BSD) for outlines and areas. Reading which layer each line is on needs a little parser
  work on top of `pdfminer`. PyMuPDF does it out of the box but is AGPL, so not for the product without a licence.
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

Nothing below is downloaded yet. Each needs a check that its plans are vector (not scanned) and whether CAD layers survive.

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
| 1 | Walls, doors and room outlines from the line work on the three dev sets, real scale, the key and the score | 2–3 days |
| 2 | Model meaning calls and the check-and-revisit loop; units placed by outline | 2 days |
| 3 | The twin in 2D and 3D drawn from true walls and rooms, floors stacked | 2 days |
| 4 | Scanned plans, IFC export | Later, on demand |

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
