# Architecture and models

Graph Builder is one pipeline: documents go in, a reviewed knowledge graph comes out, and everything else (the views, the files to ship, the agent's answers) is read from that graph. This page shows the parts, where a model is used, and which model.

## The pipeline

```diagram-pipeline
```

1. **Sources.** The files a project already has: floor plans, equipment schedules, sequences of operation, the controls submittal and the BMS point list. An **adapter** per kind of source turns them into one common shape, so the rest of the pipeline doesn't care where a record came from.
2. **Readers.** They turn records into facts: this is a room, this is an air handler, this point belongs to that unit. Rules run first. A model is asked only about what the rules leave, and it picks from a short list the rules prepared.
3. **Knowledge graph.** Every fact is stored with its source (file and page or row), the method that produced it (`parsed`, `rule`, `llm` or `human`), a confidence and a status (`proposed`, `confirmed` or `rejected`).
4. **Review.** A person accepts, fixes or rejects what was proposed. Only a calibrated confidence of 0.9 or more confirms a fact without a person.
5. **Views, outputs and the agent.** The digital twin, the point schedule, the Niagara package and the agent's answers are all read from the graph, so each one can say where its facts came from.

The **knowledge model** sits under the readers: the kinds of things that exist, how they may relate, the equipment templates and the naming rules. It is the same for every project and gets better with each one. The graph belongs to one project. See [Key concepts](/docs/concepts).

## Rules first, then a model

For every piece of work the order is the same:

| Step | What does it | Method on the fact |
|---|---|---|
| Structure the file already has (a table, a folder tree) | Code | `parsed` |
| Names, units and patterns the knowledge model knows | Rules | `rule` |
| A group of points that looks like a known unit | Equipment templates | `rule` |
| What is left | A model, choosing from a short list | `llm` |
| A correction in Review | A person | `human` |

Rules cost nothing, give the same answer every time and can be read. A model is slower and costs money, so it gets only the hard remainder, and every call is logged with its input, output, cost and time.

## The models

All models run on Google Cloud's Vertex AI, in the project's own account. Three text models and one voice model are in use:

| Model | Used for |
|---|---|
| **Claude Opus 5.5** | The agent's answers and reasoning, matching the same unit across documents, reading equipment-library documents, the last part of the point schedule. It is also the model a job moves up to when the first answer fails its check. |
| **Gemini 4 Argon** | The meaning of floor plans, the class of a point, binding submittal points to BMS objects, picking a unit's 3D variant, reading knowledge out of any file. |
| **Gemini 4 Hydrogen** | Sequences, the controls submittal, schedule layouts, unknown BMS headers, what a document is, the memory curator. |
| **Gemini 3.8 Live** | Voice: push to talk, the hands-free call and the tribal-knowledge interview. It listens and speaks; the reasoning is handed to the agent. |

Each AI **job** (reading sequences, classifying points, and so on) has a first model. Its answer must pass a check: the right shape, and only ids the rules offered. If it fails, the job moves up to the next model and the attempt is logged. A model never names a class or an id it was not given.

You can see every job with its model, its accuracy and its cost on **Overview › Accuracy**, and what the models cost for one building on its **Cost** page. See [Accuracy and cost](/docs/accuracy-and-cost).

## Where it runs

```diagram-stack
```

- **In your browser:** the app itself (React), the 3D views and the agent's panel.
- **The server:** one service on Cloud Run (Python, FastAPI). It holds the adapters, the readers, the knowledge model and the agent's tools.
- **The data:** the graph, the review decisions and the log of model calls are in a Postgres database (Cloud SQL). The files you give and the files it builds are in Cloud Storage. There is no separate graph database: the graph is two tables, nodes and edges.
- **The models:** Vertex AI, called only by the server. Voice is the one exception: your browser talks to Gemini Live directly, with a short-lived pass the server hands out.
- **Sign-in:** an email and a password, by invitation only.

## What it never does

- It never writes back to a source tool on its own. A write happens only when you ask, after it shows what will change and you confirm, and each write is logged.
- A model never confirms its own fact. It proposes; rules, a calibrated confidence or a person decide.
- Nothing is kept without its source and method.
