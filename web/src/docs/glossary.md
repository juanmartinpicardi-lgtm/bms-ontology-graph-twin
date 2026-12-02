# Glossary

The words Graph Builder uses, A to Z. The first five are the app's core vocabulary; [Key concepts](/docs/concepts) explains them at more length.

## Core vocabulary

| Term | Meaning |
|---|---|
| **Graph** | The data structure: nodes (things) and edges (links between them). No meaning on its own. |
| **Knowledge model** | The definitions every project shares: what kinds of things exist, how they may relate, and the rules for recognising them. Classes, relations, equipment templates, name rules and validation rules. |
| **Ontology** | The class and relationship part of the knowledge model: a subset of Brick plus our own extension. |
| **Knowledge graph** | The graph of one project, built with the knowledge model: typed things, their links and the provenance of each. |
| **Digital twin** | The knowledge graph with state and views. Today, the 3D building on a project's Digital twin page; live state (checkout status, sync) comes later. |
| **Command** | What a person types in the agent after `/` (`/check AHU-2`). The trigger; a skill is the procedure behind it. Commands read and explain; a change they would make waits in Review. |

## A to Z

| Term | Meaning |
|---|---|
| **Answer key** | The known right answers for a building, used to score the readers. Alpha's comes from its Haystack tags; Troop D's was built by hand. |
| **Auto-accept** | Confirming a fact with no person, only when its calibrated confidence is 0.9 or more and nothing was asked. |
| **BMS** | Building management system: the controllers and software that run the building's equipment. |
| **BMS export** | A point list exported from the BMS, as a CSV with one row per object. Step 5 of the setup. |
| **Brick** | An open standard for describing buildings and their equipment and points. Our classes and relations come from it. |
| **Calibration** | Checking a reader's confidence against answer keys so that a fact at 0.9 is right about nine times in ten. |
| **Citation** | A link in the agent's answer to the fact's source: a document place, a graph node or a check. |
| **Class** | The kind of a thing, from the knowledge model: `Air_Handling_Unit`, `Supply_Air_Temperature_Sensor`. |
| **Confidence** | How sure the reader is, from 0 to 1. |
| **Confirmed** | A fact accepted by a person, or auto-accepted. |
| **Controls submittal** | The controls contractor's document: riser, controllers, point schedules, room schedule. Step 4 of the setup. |
| **Conventions** | A contractor's, customer's or site's naming and file conventions, layered on top of the knowledge model. |
| **Deliverable** | A file built from the graph for a contractor to ship or a tool to import. Also called an output. |
| **Dev set** | A building the rules and prompts may be tuned on: Alpha, Troop D, `msu_mbb`, `itd_d1_lab`. |
| **Dock** | The agent's panel on the right of every page. |
| **Edge** | A link between two nodes: feeds, has part, has point, serves. |
| **Edit proposal** | A change the agent suggests. It waits, as `proposed`, until a person confirms it. |
| **Equipment** | A unit: an air handler, a VAV box, a chiller, a pump. |
| **Equipment library** | What we know about each make and model, shared by every project. |
| **Fact** | One thing read from a source, with its provenance. Becomes a node or an edge. |
| **Feeds** | The relation "supplies air or water to": an AHU feeds a VAV box. Containment uses "has part", never "feeds". |
| **Guided setup** | The step-by-step reading of a building's documents: Projects › Add a building. |
| **Haystack** | Project Haystack, an open tagging standard for building data. The Alpha example site comes from it. |
| **Held-out set** | `liberty_boe`. Never used to tune rules or prompts; run only to report headline counts. |
| **I/O plan** | Each controller, module and gateway with the inputs and outputs it uses, keeps free and keeps spare. |
| **Journal** | Your own record of review decisions, setup answers, questions and saved rules, kept only if you agree. |
| **Memory** | What the app learned from people's work: rules, remembered entries, skills, commands. |
| **Method** | How a fact was produced: `parsed`, `rule`, `llm` or `human`. |
| **Niagara** | A BMS software platform (Tridium). The app builds Niagara stations and tag files to import. |
| **Node** | A thing in the graph: a floor, room, unit, controller or point. |
| **Output profile** | A contractor's format for deliverables: columns, names, units, dates, logo. |
| **Point** | One value the BMS reads or writes: a temperature, a command, a status. |
| **Point schedule** | Every point each unit needs, by controller and terminal. |
| **Proposed** | A fact read but not yet trusted. It waits in Review and is marked in every deliverable. |
| **Provenance** | Where a fact came from and how: source, method, confidence, status, revision. |
| **Reader** | The part of the app that reads one kind of document, rules first, then a model. |
| **Rejected** | A fact a person said is wrong or not real. |
| **Revision** | The number of a write of sources into a project. Deliverables record the revision they were built from. |
| **Review** | Where a person accepts, fixes or rejects what the machine proposed. |
| **Rule** | A machine-readable rule the readers apply with no model: a name pattern, a tag prefix, a saved fix. |
| **Sequence of operation** | The written description of how a unit is controlled. Step 3 of the setup. |
| **SHACL** | A language for validation rules on a graph. The Brick export includes its report. |
| **Skill** | A written procedure: when to use it, the steps, the pitfalls. Commands and the agent follow skills. |
| **Spot check** | A fact the reader was sure of, asked again blind to measure how often the reader is right. |
| **Stale** | A deliverable whose inputs changed since it was built. |
| **Status** | `proposed`, `confirmed` or `rejected`. |
| **Template** | What a typical unit of a kind should have: its parts, its points, its links. |
| **Tribal knowledge** | What people know about a building or a contractor that no document says. |
| **Write-back** | Writing to a source tool, such as tags into a Niagara station. Only when you ask, after you see the change and confirm it; every write is logged. |
