# Introduction

Graph Builder turns the documents of a building project into a reviewed knowledge graph, then builds the files a controls contractor ships from that graph.

## What it does

A building project arrives as a pile of documents: floor plans, equipment schedules, sequences of operation, a controls submittal and a point list exported from the building management system (BMS). Each one describes part of the same building in its own words.

Graph Builder reads them one kind at a time and builds one model of the building from them:

- the floors and rooms, and the room each unit serves;
- every piece of equipment, with its make, model and class;
- what feeds what: which air handler feeds which box, which pumps and chillers make the chilled water;
- the controllers and every point on them;
- the sequences that control each unit.

That model is the **knowledge graph**. From it the app builds the deliverables: the point schedule and I/O plan, the controllers to order, a system test report, a Niagara package, graphics and a Brick export.

## Who it is for

- **Controls and BMS engineers** who set up a new building and want the point schedule, the I/O plan and the station without retyping the drawings.
- **Product owners and project leads** who want to see how far a building is, what is still unsure and what it cost.
- **Commissioning agents and operators** who want to ask the building questions and get answers that cite the documents.

You don't need to know Brick, Haystack or RDF to use it. The app names things in plain words first and shows the formal class next to them.

## How it works, in four ideas

1. **Rules come before models.** Deterministic rules from the shared knowledge model read what they can. An AI model is asked only about what is left, and is given a short list of choices.
2. **Every fact shows where it came from.** Each fact keeps its source document and place, the method that produced it, a confidence and a status. See [Key concepts](/docs/concepts).
3. **People decide what a model only proposes.** A fact is confirmed by a person, or on its own only when its calibrated confidence is 0.9 or more. Everything else waits in [Review](/docs/review).
4. **What you teach it is kept.** Fixes you make twice can become rules, notes travel with the graph, and the shared knowledge improves with every project. See [Shared knowledge](/docs/shared-knowledge).

## Where to start

- New here? Follow the [Quickstart](/docs/quickstart): open the Alpha demo, then set up a building from an example document set.
- Setting up a real building? Read [Guided setup](/docs/guided-setup), then [Reviewing facts](/docs/review).
- Want to ask the building questions? Read [The agent and voice](/docs/agent) and [Commands](/docs/commands).

> The app runs in a browser behind your company sign-in. Nothing is written back to a source tool (a Niagara station, for example) unless you ask for it, look at the change and confirm it.
