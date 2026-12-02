# Key concepts

The words Graph Builder uses, in plain terms. They are the same in the app, in the agent's answers and in these docs.

## Graph

A graph is a set of **nodes** (things) joined by **edges** (links between two things). A node can be a floor, a room, an air handler, a controller or a point. An edge says how two nodes relate: this VAV box *is fed by* that air handler, this point *is part of* that box.

On its own a graph has no meaning; it is just the shape of the data.

## Knowledge model

The knowledge model is the set of definitions every project shares:

- the **classes**: what kinds of things exist (an air handler, a supply air temperature sensor, a chilled water pump);
- the **relations**: how they may link (feeds, has part, has point, serves a room);
- the **templates**: what a typical unit looks like (an AHU, a VAV, a fan coil, a chiller, a boiler, a pump) and which points it should have;
- the **rules**: how names are read ("SAT" means supply air temperature) and what a valid graph must satisfy.

The classes and relations come from **Brick**, an open standard for building data, plus a small extension of our own. Together they are the **ontology**: the class and relation part of the knowledge model.

The knowledge model is the reusable asset. It gets better with every project. You can browse it under **Shared knowledge › Knowledge model**.

## Knowledge graph

A knowledge graph is the graph of **one project**, built with the knowledge model. Every node has a class from the model and every edge a relation from it. Alpha's knowledge graph and Troop D's are different graphs; they share one knowledge model.

## Provenance

Provenance is where a fact came from. Every node and edge keeps:

- the **source**: the document and the place in it (a page and its region, a sheet, a row of a CSV);
- the **method** that produced it;
- a **confidence**;
- a **status**;
- the **revision** it belongs to.

Click any source link in the app to open the document at that place.

## Method

How a fact was produced. There are four:

| Method | Meaning |
|---|---|
| `parsed` | Read directly from the structure of a document or export: a folder, a column, a row. |
| `rule` | Found by a rule of the knowledge model: a name pattern, a template, a saved rule. |
| `llm` | Proposed by an AI model, from a short list of choices the rules gave it. |
| `human` | Decided by a person, in Review, in the setup or by confirming the agent's proposal. |

## Confidence

A number from 0 to 1: how sure the reader is. The app shows it as a small meter in the **Sure** column.

Confidence is **calibrated**: it is checked against answer keys, so that among facts at 0.9, about nine in ten are right. That is what lets a high confidence confirm a fact on its own.

## Status

Every fact is in one of three states:

| Status | Meaning |
|---|---|
| `proposed` | Read, but not yet trusted. It waits in Review and is marked as proposed in every deliverable. |
| `confirmed` | Accepted by a person, or confirmed on its own because its calibrated confidence is 0.9 or more and nothing was asked. |
| `rejected` | A person said it is wrong or not real. |

A person's decision is stored with their name and `method=human`, and it survives: reading the documents again keeps it.

## Review

Review is where a person decides what the machine proposed: accept it, fix it or reject it. Conflicts between documents come first, then the least sure. See [Reviewing facts](/docs/review).

## Revision

Each time a source is written into a project (the first mapping, a building published from the setup, a revised document accepted), the project gets a new revision number, and the facts it wrote carry it. Deliverables record the revision they were built from.

Separately, each deliverable remembers what it used (the points, the links, the contractor profile). When any of those changes, for example after review decisions, the deliverable shows as **stale** and says what changed, so you know to rebuild it.

## How the pieces fit

```text
Documents  →  Readers (rules first, then a model)  →  Facts with provenance
          →  Review (a person decides)  →  Knowledge graph  →  Views, the agent, deliverables
                         ↑
              Knowledge model (shared by every project)
```
