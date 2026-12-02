# Guided setup

The guided setup builds a building's knowledge graph from its documents, one kind of document at a time. Each step reads what you give it, adds to the graph, and asks you only what it cannot tell.

Open it from **Projects › Add a building**.

## Start a building

You have two ways in:

- **An example project.** Under **Try it with an example project**, press **Start with this one**. Each step then offers that project's own document.
- **Your own building.** Under **Or your own building**, type its name and address and press **Start**.

Buildings you have started and not finished are listed under **In progress**. Press **Continue** to pick one up where you left it.

## The steps

The steps run along the top of the page. A tick means the step is done; a dot means it is read and still has questions for you. You can move between steps at any time with the tabs or the **Next** button.

| Step | Give it | What it builds |
|---|---|---|
| 0 · Locate | The address | Where the building is, on a map. |
| 1 · Floor plans | PDF, one sheet per level | Floors and rooms, and the room each unit sits in or serves. |
| 2 · Schedules | PDF schedule sheets, and piping or control diagrams if you have them | Every unit with its make, model, capacities and class, and the first connections. |
| 3 · Sequences | PDF: the sequence sheet or the sequence section of the specification | One sequence per equipment type, applied to every unit of that type, with gaps and conflicts against the schedules. |
| 4 · Submittal | PDF: the controls contractor's submittal | Controllers and their network, every point with a class, and a second opinion on which room each box serves. |
| 5 · BMS export | CSV, one row per object | Which BMS device is which unit, and whether the BMS has every point the submittal promised. |
| 6 · What people know | Optional: answers from the people who run the building | Rules and notes no document states. |
| 7 · Review and finish | Nothing new | The building as a knowledge graph, and the project. |

Later steps use what earlier ones found: the schedules need the plans' rooms, the BMS export needs the submittal's points.

## Step by step

### 0 · Locate

1. Search by address or by the building's name.
2. Pick a result. The map on the right shows it as a preview.
3. Press **This is the place** to save it.

### 1 to 5 · A document step

1. Drop the files on the step, or **choose the files**. With an example, press **Preview** to look through its document first, then **Use this document**.
2. Reading starts at once. The **Log** tab shows each stage as it runs: whether rules or a model read it, how long it took, and each model call with its model and cost.
3. When it ends, the step shows three views:
   - **Document**: the file, with what was read marked on its pages.
   - **Results**: every fact read, with where, how, how sure and its status. A row opens its place in the document and selects it in the building and the graph.
   - **Log**: the reading, stage by stage.
4. Answer what it asks under **Needs you** (in the **Review** view on the right). Each question shows its source, the method, the confidence and the proposed answer.
   - **Yes, keep it** confirms the proposed answer.
   - A choice button, or a typed name, fixes it.
   - **Reject** says it is not real (no such room, unit or point).
   - **Accept every suggestion** confirms what the reader proposed for every open question in the step.
   - **Undo** under **Your answers** takes an answer back.
5. Press **Next** for the following step.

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
4. Press **Open the project**.

Open questions stay in the project's Review, and you can read more documents later and press **Publish again**.

## Built so far

The right half of the page shows the building as it grows, in tabs: **Site**, **Building**, **Knowledge graph**, **Sequences** and **Review**. Use the buttons at its top right to open it full screen or hide it. Selecting a unit there shows every place in the documents that mentions it.

## What is missing

The **Missing** button at the top right lists what is left: the location, documents not read yet, questions for you, and steps to read again. A click takes you to the step.

The gear button next to it holds **Start over** (keeps the name and location, removes every document, answer and fact) and **Remove this building** (a published project stays).

## Spot checks

A few questions are marked with a target. They are **spot checks**: facts the reader was sure of, asked again blind to measure it. Answer them from the document; the reader's answer shows after yours. See [Reviewing facts](/docs/review#spot-checks).
