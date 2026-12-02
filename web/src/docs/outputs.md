# Outputs and deliverables

Every file a controls contractor ships, or a tool imports, is rebuilt from the knowledge graph on the project's [Deliverables](/p/@project/outputs) page. Anything not yet confirmed is marked inside each file.

## The deliverables

They are grouped as on the page. Formats are the ones each card offers today.

| Group | Deliverable | What it holds | Formats |
|---|---|---|---|
| Graph | **Data tables** | Points, equipment and links as tables, and a PDF point list. | CSV, Excel, PDF |
| Graph | **Brick model with SHACL report** | The knowledge graph in Brick with the provenance of every fact, a confirmed-only file, and the validation report. | Turtle, JSON |
| Equipment | **Equipment list with make and model** | Each unit with its manufacturer, model and equipment library entry, or "representative". | CSV, Excel, PDF |
| Estimate and I/O | **Point schedule** | Every point each unit needs, by controller and terminal, with its source and status. As built when a submittal or BMS export was read, else an estimate. | CSV, Excel, PDF |
| Estimate and I/O | **I/O plan** | Each controller, module and gateway with the I/O it uses, keeps free and keeps spare, and the estimate summary. | CSV, Excel, PDF, JSON |
| Estimate and I/O | **Controllers to order** | The controllers, modules, gateways and field devices the I/O plan needs, with quantities. | CSV, Excel |
| Commissioning | **System test report (simulated)** | Every scenario step by step: expected (from the cited sequence) against observed (from the simulation), pass or fail. | PDF, JSON, CSV |
| Graphics | **Graphics and 3D plant view** | The plant in 3D as one HTML page, the water and air side, and a plan per floor. | HTML, SVG |
| Tool imports | **Niagara package** | Haystack and Brick tags for every point and equipment folder, and a new station skeleton (`.bog`). | BOG, CSV, JSON |
| Tool imports | **Niagara wiresheet logic** | The station with control logic per unit, each block citing the sequence statement it came from. | BOG, CSV, JSON |
| Tool imports | **Niagara graphics** | A Px graphic and an HTML5 page per unit. | ZIP, CSV, JSON |
| Project | **Model cost for this building** | What the model calls cost and took, per setup step, job and model, and per 1,000 points. | CSV, Excel |
| Project | **Change list (latest revision)** | What the latest revised document changes in the graph, and what it touches. | CSV, Excel, PDF |

A card says **Not for this project** when the project lacks what it needs (for example, a system test needs a building published from the guided setup). The card says why.

To watch a system test play, open the project's **Sequences** page and press **Simulate on …** beside a sequence: it opens that unit on the **Equipment** page with its system test and its scenarios ready.

> The system test report is **simulated**: the app has no live BMS values. It checks that the sequence and the graph agree, not that the building runs.

## Build and download

A building finished in the guided setup has its deliverables built already: Finish builds them. Otherwise:

1. Open the project's **Deliverables** page.
2. Press **Build all** to build everything not built yet and rebuild what is stale, or **Build** on one card.
   - While it runs, a bar says which file it is on ("Building 3 of 5: Brick model with SHACL report") and the time left.
   - When it ends, the page scrolls to the first file built. The cards just built are outlined.
3. Each built card lists its files with their size. Press the download button on a file.

The top line counts what is up to date, stale, not built and coming, and shows the graph revision.

## Readiness: what is still proposed

Each card shows how many of the facts it uses are still proposed, with a meter and a **Review them →** link. Inside the files, those rows are marked as proposed, so nothing unconfirmed ships unmarked.

## Stale outputs

When something an output used changes (points, links, the contractor profile), its card turns **Stale** and says what changed. Press **Rebuild stale**, or tick **Rebuild automatically** to rebuild stale outputs as soon as the page sees them.

Each built card also says when it was built, from which graph revision, and by whom.

## The contractor's format

The files follow an **output profile**: which columns, in which order and under which names; how files are named; IP or SI units; the date format; the logo and title block of a PDF.

- A project uses its contractor's profile when one exists, else the **Neutral** profile (every column, source units, ISO dates).
- Pick another profile on the profile card at the top of the page. **Reset** goes back to the project's own.
- The card shows a preview of the first points as the CSV, Excel and PDF will write them.

Profiles are kept with the contractor's conventions, in the repository's `conventions/outputs/` folder.

## Niagara and write-back

Files the app generates for a tool to import (CSV, `.bog`, graphics) are outputs, not write-back.

Writing tags into an existing Niagara station happens only on the project's **Niagara** page, only into a **copy** of the station, and only when you ask: the app shows the change first, you confirm, and every write is logged with what was sent, where, when and by whom.
