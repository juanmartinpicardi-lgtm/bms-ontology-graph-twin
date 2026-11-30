# Sketches, single lines and risers (D10)

A person uploads, photographs or draws a sketch: a hand sketch, a single-line diagram or a riser. The app reads it as
units (chillers, pumps, AHUs, controllers, networks), their types, and the links between them: feeds, part of, on a
network, controls. Each unit and link becomes a D4 proposal that waits in Review. It records the sketch it came from,
the method, a confidence and where on the image it was read.

## How it reads a sketch

1. **The model reads the image** (job `sketch_read`, prompt `ai/prompts/sketch_read.md`). It gets a short list of
   candidate classes from the knowledge model (`knowledge_model/name_rules/sketch.yaml`), never the whole Brick list.
   It answers with tags, classes, boxes and links. Every call is logged in `llm_calls`.
2. **The rules settle what they can** (`sketch/rules.py`, `sketch/read.py`):
   - one spelling per tag (`CHWP 1` → `CHWP-1`);
   - a class from the tag's prefix;
   - the medium of each line, from the words along it or from the legend entry for its line style. A tower, a boiler
     or a condenser pump at one end overrides both;
   - a pump's class from that medium;
   - a link's relation and direction from the classes at its ends.
3. **The checks ask whether it works** (`sketch/checks.py`). They look for:
   - a pump with no loop;
   - a VAV with no air source;
   - a chiller with no condenser side;
   - a boiler with no pump;
   - a controller on no network;
   - a network with no supervisor.

   Each problem carries the pieces that would fix it.

When a sketch can't work, the page and the agent ask the same question:

> Interpret it (I'll add the missing pieces as proposals, marked as assumed), or keep it as drawn?

The answer goes to the D5 journal with a rule (`area: sketch_gap`, `when: {problem}`, `then: {choice}`). If the person
gives the same answer twice, the curator offers to save it as a rule, and a saved rule answers the question next time.
Assumed pieces are proposals at confidence 0.5, marked `assumed`.

## Where it lives

| | |
|---|---|
| Page | `web/src/pages/project/Sketches.tsx`: upload, take a photo, draw (pen, eraser, text, undo) or pick from the test set. The sketch sits beside the graph it proposes. Click an item to see where it was read. Confirm or reject each item, or all of them. |
| API | `api/sketches.py` (`/api/projects/{site}/{input}/sketches…`) |
| Storage | the `sketches` table; images in the blob store (Cloud Storage when `PM_BUCKET` is set) |
| Agent | `propose_from_sketch` ("add this sketch as the chilled water plant"), and `navigate` to `sketches` |
| Review | each sketch's proposals show as one line in Review's proposals panel, linking to the page |

## The test set and the score

`tests/fixtures/sketches/` holds 14 sketches. Each has its key (`*.key.json`: units with classes and regions, links,
and whether it works). `scripts/build_sketches.py` draws them again.

| Style | Sketches | Covers |
|---|---|---|
| Hand-drawn | 6 | chilled water plant, AHU and VAVs, a hot water loop, a legend that tells condenser water by its dash-dot line, and 2 that can't work (a pump with no loop, VAVs with no air source) |
| Simulated photos of paper sketches | 3 | air-cooled chiller and FCUs, a BAS riser, an RTU with zones |
| Clean single lines and risers | 5 | chilled water plant with headers, hot water plant inside a system boundary, air side with fans inside AHUs, a BACnet riser, and 1 that can't work (a chiller with no condenser side) |

The photos are simulated: the hand drawings are put through perspective, uneven light, blur and JPEG. Nobody took
them with a phone.

`uv run python scripts/eval.py sketch_read` scores every model against the keys and writes
`reports/eval/sketch_read.json`. The scores also go on the accuracy page. Results of 30 Nov 2026:

| | Units found / right | Links found / right | Regions | Not working caught | False alarms | Fixed by "interpret" | $ per sketch | Seconds |
|---|---|---|---|---|---|---|---|---|
| **Opus + rules** (the default) | 100% / 100% | 100% / 100% | 100% | 3/3 | 0/11 | 3/3 | 0.032 | 8.3 |
| Gemini hydrogen + rules | 100% / 100% | 100% / 100% | 100% | 3/3 | 0/11 | 3/3 | 0.020 | 13.3 |
| Gemini argon + rules | 100% / 100% | 100% / 100% | 91% | 3/3 | 0/11 | 3/3 | 0.025 | 34.5 |

Opus stays the default. All three models read every unit and link right, so the tie goes to where on the image they
were read, then to speed.

On this set, the models get the units and links right without the rules: each model alone also scores 100%. The
rules matter in two places:

- **The "doesn't work" checks.** Without them, none of the 3 broken sketches is caught.
- **The legend sketch.** There, a model first called the condenser lines chilled water, and the rules fixed that.

This set was drawn for this test, so it's an easy one. Real sketches from projects should be added before the number
means much.
