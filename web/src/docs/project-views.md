# Project views

A project is one building's knowledge graph. Open it from **Projects › All projects**, or press `kbd:⌘K` and type its name.

Each card on All projects shows how much of the graph is confirmed, how many items wait for review, and the model cost per 1,000 points.

## How the pages are arranged

A project's pages sit in five groups, along the top of the project: **Building**, **Review**, **Engineering**, **Deliver** and **Knowledge**.

1. Click a group. It opens on the page you last used in it.
2. The pages of that group show beside the groups. Click one to open it.
3. The **Review** group shows how many items wait for a person.

A page that can't work on this building (no sequences read yet, for example) is dimmed. Hover it to read why; the page itself says where to go instead.

## Building

| Page | What it shows | Use it to |
|---|---|---|
| **Digital twin** | The building in 3D, floor by floor, with its units and rooms. | Get your bearings; click a unit or a room to select it for the agent. The **Display** menu shows or hides the toolbar, legend, time bar, weather and tips (`kbd:H` hides or shows them all). |
| **Location** | Where the building is on a map, its address and who confirmed it. | Check or correct the site. |
| **Tree** | Every piece of equipment with its parts and points, and the provenance of each node. | Find a unit or point and see where each fact came from. `kbd:/` searches. |
| **Graph 3D** | The knowledge graph itself, in 3D. | See how things connect; click a node to select it. |
| **Equipment** | One unit at a time in 3D, its points pinned to where they sit. The strip along the bottom opens one part at a time (fan, coil, damper…) with the points on it. | Look at a unit closely. `kbd:↑` `kbd:↓` (or `kbd:J` `kbd:K`) step through the units. |
| **Plant view** | The water plant and the air side it serves, every point pinned. Pick a plant from the list on the left. | Follow chilled and hot water from the machines to the air handlers. |

## Review

| Page | What it shows | Use it to |
|---|---|---|
| **Review** | Everything still proposed, conflicts first. | Accept, fix or reject. See [Reviewing facts](/docs/review). |
| **Changes** | A revised document: what it changes in the graph and everything that touches. | Upload a new revision and accept or reject its changes. Nothing moves until you accept. |

## Engineering

| Page | What it shows | Use it to |
|---|---|---|
| **Point schedule** | Points, controllers and what to order: the I/O plan. | Check every point each unit needs, by controller and terminal. |
| **Sequences** | The sequences of operation linked to the graph, to read or simulate. | Read what a unit should do, or play the sequence step by step on the graph. |
| **Graphics** | Graphics made from the graph: coverage, floors, water and air side. | See which points have a place on a graphic, and which don't yet. |
| **Data tables** | Points, equipment and links as flat tables, with their provenance. | Sort, filter and export. |

## Deliver

| Page | What it shows | Use it to |
|---|---|---|
| **Deliverables** | Every file to ship, in the contractor's format, with what is still unconfirmed. | Build and download outputs. See [Outputs and deliverables](/docs/outputs). |
| **Niagara** | A new station from the I/O plan, and tags written into a copy of an existing one. | Prepare a Niagara station. Nothing is written until you look at the change and confirm it; every write is logged. |
| **Cost** | What the models cost for this building: per step, job and model, per 1,000 points, every call, and against the other buildings. | Know what a building cost to set up, and why. |

## Knowledge

| Page | What it shows | Use it to |
|---|---|---|
| **Documents** | Every document of the project, by category, as a grid or a list: what was given in the guided setup, what was added later, the whole example set when the building started from an example, and the files the app writes. | Preview, replace or delete a document you added, or ask what one is. Example, source and app-written files are read-only. |
| **Notes** | Tribal knowledge on the building, its units and points. | Write down what isn't in any document. |
| **Tribal knowledge** | What people know that no document says: drop a document, hold a live voice interview, or answer in writing. The app keeps one Markdown document of it all with the building's documents. | Tick the notes and naming rules a model proposes; notes go on the unit they name, rules wait for approval. |
| **Memory** | What applies here, and what this project taught. | See which shared rules shaped this building. See [Shared knowledge](/docs/shared-knowledge). |

## Moving around

- `kbd:G` then a letter jumps to a page of the open project: `kbd:T` twin, `kbd:H` tree, `kbd:G` graph, `kbd:E` equipment, `kbd:R` review, `kbd:D` its documents. See [Keyboard shortcuts](/docs/shortcuts).
- What you select on a page (a unit in the twin, rows in Review) is what the agent and the [commands](/docs/commands) work on.
- Hover a group or a page to read what it is for.
- `kbd:⌘K` finds a page by what you want to do: "export", "simulate", "check" or "upload" find the pages that do it.
