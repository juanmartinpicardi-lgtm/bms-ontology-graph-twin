# Quickstart

Open the Alpha demo to see a finished graph, then set up a building from an example document set and take it all the way to a reviewed graph and its deliverables.

## Before you start

- You need a browser and your company sign-in. There is nothing to install.
- The left rail has four areas: **Overview**, **Projects**, **Shared knowledge** and **Documentation**. Rest the pointer on the rail, or on the menu button at the top left, to see their names.
- The agent sits on the right of every page. Press `kbd:⌘J` to show or hide it.
- `kbd:⌘K` opens the search: type any page, project or piece of equipment, or what you want to do ("export", "simulate"), and press `kbd:Enter`.
- Your initials at the top right open the account menu: **Settings**, the theme, and help.

> If the app was just started on an empty database, a note at the top says it is preparing Alpha. That takes about a minute; every page works again once the note goes.

## 1. Open the Alpha demo

Alpha is a public example site (an office with a central plant and VAV boxes, about 1,800 points). It is the demo building and needs no setup.

1. Open **Projects › All projects**.
2. Open the **Alpha** card. The project opens on its **Digital twin** page, in the **Building** group.
3. Look through the groups along the top of the project: under **Building**, **Tree** lists the equipment with their points and **Equipment** shows one unit at a time in 3D; the **Review** group holds what still needs a person.
4. Ask the agent something, for example:

```text
What feeds AHU-2, all the way to the plant?
```

Every fact in the answer is a citation you can click.

Alpha was mapped from two inputs, and a switch in the project's header moves between them: **Names + folders** (point names and the equipment folder each sits in, like a Niagara station tree), which opens first, and **Names only** (the hardest case).

## 2. Create a building from an example set

The example sets are real public bid documents, ready to read.

1. Open **Projects › Add a building**.
2. Under **Start from** on the left, pick an example project. It fills in the name and address and puts its documents into the steps; press **Continue to floor plans**. (A building you started before is on All projects, with **Continue setup**.) The examples:
   - **Troop D Crime Lab** is the worked example. It has a document for every step and an answer key, so the last step scores the reading.
   - **MSU Molecular Bioscience Building** and **ITD District 1 Testing Laboratory** are real bid sets with no controls submittal or BMS export; the submittal step uses the design points list instead.
   - **Professional Registration Building**, **Troop F Headquarters**, **Troop G Crime Lab** and **Medical-Dental Clinic (sample model)** are **floor plans only, not a complete package**: use them to try the floor plan reader on more buildings. The clinic has an answer key, so the last step scores the floor plans.
3. **Step 0 · Locate.** The address is filled in and already looked up. Check the map on the right and press **This is the place**.
4. **Step 1 · Floor plans.** The example's plans are already in the step: press **Read it**. The plan pages are read together; the log shows each stage as it runs, with any model calls, their cost and the time left.
5. When reading ends, press **See the questions** and answer what it asks under **Needs you**: a click per question, or **Accept all … suggestions** when they all look right. Each answer leaves the list at once, and **Undo** takes it back.
6. Press **Next** and do the same for **Schedules**, **Sequences**, **Submittal** and **BMS export**. Steps without a document for this example say so; skip them.
7. **What people know** is optional: rules and notes no document states.
8. **Review and finish.** Press **Finish: make it a project**. The knowledge graph forms, the twin rises floor by floor, then the point schedule and every deliverable are built. **Open the project** takes you to it.

The panel on the right, **Built so far**, grows with every step: the site, the building, the knowledge graph, the sequences and the review.

## 3. Review what is left

1. In the new project, open the **Review** page. It opens on **Needs a look**: only what the documents disagree on or the machine is unsure of, since your setup answers are already in.
2. Read the top line: how many items wait, how many have sources that disagree, how many two documents agree on.
3. Select rows, then press **Accept** (`kbd:A`), **Fix class** (`kbd:F`) or **Reject** (`kbd:R`). The rows leave at once, and **Undo** in the message takes them back.
4. Turn **Needs a look** off to see the rest, and press **Accept the … agreed** to accept every item two documents agree on.

More in [Reviewing facts](/docs/review).

## 4. Build the deliverables

Finish already built them.

1. Open the **Deliverables** page. Each card shows when it was built, from which graph revision, and how many of its facts are still proposed.
2. Your review decisions change facts the files used, so those cards now say **Stale**. Press **Rebuild stale** (or **Build all**); a bar shows which file it is on.
3. Download any file from its card.

More in [Outputs and deliverables](/docs/outputs).

## Next steps

- Learn the words the app uses in [Key concepts](/docs/concepts).
- Try the slash commands in the agent: type `/` in its box. See [Commands](/docs/commands).
