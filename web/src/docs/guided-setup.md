# Guided setup

The guided setup builds a building's knowledge graph from its documents, one kind of document at a time. Each step reads what you give it, adds to the graph, and asks you only what it cannot tell.

Open it from **Projects › Add a building**.

## Start a building

**Projects › Add a building** opens step 0 of a new building, in the same frame as every later step: the steps left to right in the building's row at the top (**0 Building**, **1 Floor plans** … **7 Review**), the step on the left, and **Built so far** on the right.

Step 0 asks for **Start from**, the building's name (all it needs to start), its type and floor area, and **Where it is**: type the address or the building's name and press **Find**. The first place found fills in the address fields and shows on the map on the right, under **Is this the building?**. Press **This is the place** to confirm it, or pick another place in the list. You can also confirm it later, in step 0 of the building. Documents are not added here: each later step asks for its own.

**Start from** is where a template comes in:

- **Nothing: a new building** (the default).
- **An example project.** It fills in the name, type and address, looks the address up on the map, and puts its documents into the steps at once. Examples marked **(floor plans only)** (three more Missouri bid sets and a clinic printed from a sample BIM model) have a document for the floor plans step and nothing else: skip the other steps.
- **Documents from your buildings.** Another building's documents are copied into the new building's steps, untouched (a renovation, a sister building, the same owner's standards). The name stays yours to give.

A step with documents ready shows a document icon in the row at the top, and the **Building** and **Knowledge graph** tabs on the right show which parts those documents will build. **Continue** creates the building and opens its first step (a step in the row opens that step instead); **Save and close** keeps it and goes back to All projects.

Buildings you have started and not finished are on **All projects**, marked **In setup**, with **Continue setup**.

A step whose documents came with the template says so and offers **Read it**: nothing is read until you start.

## The steps

The header row is the building's own, as an opened project's, from step 0 on: its name on the left (click it to switch to another building, All projects or Add a building), then the steps where a project has its page groups, then how far the build got and **Missing**. The steps run along that row. A tick means the step is done; a dot means it is read and still has questions for you. You can move between steps at any time with the tabs or the **Next** button.

| Step | Give it | What it builds |
|---|---|---|
| 0 · Building | The name and the address | What it is called and where it is, confirmed on a map. |
| 1 · Floor plans | PDF, one sheet per level | Floors and rooms, and the room each unit sits in or serves. Where the plan draws them, the ducts too: the 3D building shows them at the ceiling with the boxes hung on them (the **Ducts** button), and one question per duct network asks which air handler feeds it. |
| 2 · Schedules | PDF schedule sheets, and piping or control diagrams if you have them | Every unit with its make, model, capacities and class, and the first connections. |
| 3 · Sequences | PDF: the sequence sheet or the sequence section of the specification | One sequence per equipment type, applied to every unit of that type, with gaps and conflicts against the schedules. |
| 4 · Submittal | PDF: the controls contractor's submittal | Controllers and their network, every point with a class, and a second opinion on which room each box serves. |
| 5 · BMS export | CSV, one row per object | Which BMS device is which unit, and whether the BMS has every point the submittal promised. |
| 6 · What people know | Optional: answers from the people who run the building | Rules and notes no document states. |
| 7 · Review and finish | Nothing new | The building as a knowledge graph, and the project. |

Later steps use what earlier ones found: the schedules need the plans' rooms, the BMS export needs the submittal's points.

## Step by step

### 0 · Building

For a new building, see **Start a building** above. For a building already started without a confirmed place: with the address filled in, the search runs as soon as the step opens, so the map on the right already shows the first result.

1. Check the place. If it is wrong, pick another result, or search by address or by the building's name.
2. Press **This is the place** to save it.

When nothing matches the exact address, the search widens (the building's name with its town, then the street, down to the town) and says so. Pick the closest result.

### 1 to 5 · A document step

1. Drop the files on the step, or **choose the files**. With an example, press **Preview** to look through its document first, then **Use this document**. If the package is already in the building (you added it to another step), the empty step offers it under **Already in this building**: press **Pick pages from it**. One package can feed every step; nothing is copied.
2. A PDF opens on **Pages**: every page of the file as a thumbnail, with the pages that look like this step's ticked. They are found once per file, from the sheet number (its trade: M, ME, C… an electrical or plumbing sheet is not ticked), the titles on the page, the PDF's bookmarks and the sheet index. Pages the app is unsure of carry **Check** and are listed first: press **Read it here** or **Leave out**. A badge on a page names another step that reads it too, or is offered it (with a question mark). Tick or untick any page, look at one full size with the corner button, then press **Read N pages**. Only the ticked pages are read, and every fact keeps the file's own page number. A file added to this step that is mostly this step's document is ticked in full. A CSV is read at once.
3. Reading starts. The **Log** tab shows each stage as it runs: whether rules or a model read it, how long it took, and each model call with its model and cost. A long stage shows a bar and the time left ("Page 2 of 4 read · about 40 s left"). The pages of a plan set are read together, not one after another.
4. When it ends, the step opens on the document with what was read marked on it, and the right side shows what it built. If there are questions, the message offers **See the questions**. The step has four views:
   - **Pages**: the pages this step reads, as above. Change the pick and read again; the step says it needs reading again until you do.
   - **Document**: the file, with what was read marked on its pages.
   - **Results**: every fact read, with where, how, how sure and its status. A row opens its place in the document and selects it in the building and the graph.
   - **Log**: the reading, stage by stage.
5. Answer what it asks under **Needs you** (in the **Review** view on the right). Each question shows its source, the method, the confidence and the proposed answer. An answered question leaves the list at once.
   - **Yes, keep it** confirms the proposed answer.
   - A choice button, or a typed name, fixes it.
   - **Reject** says it is not real (no such room, unit or point).
   - **Accept all … suggestions** confirms what the reader proposed for every open question in the step. It says how many and asks first; **Undo** in the message that follows takes them all back.
   - **Undo** under **Your answers** takes one answer back.
6. Press **Next** for the following step.

Use the folder button to add or remove a file, or to **Read again**. Reading again uses what the earlier steps know now, and keeps your answers.

> When an earlier step changes after a later one was read, the later step says so and offers **Read again**.

### 6 · What people know

Optional. It holds what no document says:

- **Questions to ask**: prompts for the facility manager, the controls contractor or an operator. Write their answer as a note on the building, a unit or a room.
- **Tag rules**: a tag prefix means a kind of unit on every drawing of this building ("RTU" means rooftop unit).
- **Point terms**: a phrase in a points list or the BMS export means a point class.
- **A file**: a YAML file of rules is added as it is; any other file (meeting notes, an O&M manual, an email) is read by a model that proposes what it teaches, each with the words it comes from. Tick what is right.

A rule changes how the documents are read. A note travels with the graph.

### 7 · Review and finish

1. Check the totals: steps read, facts confirmed, questions open and the model cost so far.
2. With an answer key (the Troop D example has one), the step scores the readers: the reader alone, and with your answers.
3. Press **Finish: make it a project**. The knowledge graph forms and the twin rises floor by floor while the real stages run below it.
4. Finish then builds the project's **point schedule** and **every deliverable**:
   - With a controls submittal or a BMS export read, the point schedule is built as built, by rules, in a few seconds.
   - Without them, it is an **estimate** from the plans, schedules and sequences: models are asked about what the rules leave, so this stage takes longer (about 40 seconds usually). The stage names the model it asks.
5. Press **Open the project**, or **See the deliverables**.

Questions you never answered stay in the project's Review, and you can read more documents later and press **Publish again**.

## Built so far

The right half of the page shows the building as it grows, in tabs: **Site**, **Building**, **Knowledge graph**, **Sequences** and **Review**. It follows the step you are on: the map while locating, the floors while plans are read, the sequences beside the sequences, and the graph for the rest. A tab you pick by hand stays until the next step.

Use the buttons at its top right to open it full screen or hide it. Selecting a unit there shows every place in the documents that mentions it.

## What is missing

The **Missing** button at the top right lists what is left: the location, documents not read yet, questions for you, and steps to read again. A click takes you to the step.

The gear button next to it holds **Start over** (keeps the name and location, removes every document, answer and fact) and **Remove this building** (a published project stays).

## Spot checks

A few questions are marked with a target. They are **spot checks**: facts the reader was sure of, asked again blind to measure it. Answer them from the document; the reader's answer shows after yours. See [Reviewing facts](/docs/review#spot-checks).
