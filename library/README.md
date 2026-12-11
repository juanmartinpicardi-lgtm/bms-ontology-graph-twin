# Equipment library

What we know about each make and model of equipment, kept in git and reused by every project.

## What is here

| File or folder | What it holds |
|---|---|
| `manufacturers.yaml` | Names and the other ways documents write them, BACnet vendor ids, the public sites the reader may fetch, the families each one makes |
| `families.yaml` | Our equipment families: their class in the knowledge model, their template, the schedule words and spec sections that name them |
| `references.yaml` | Standards and open models (ASHRAE G36, Std 135, G13, G0, G1.1, Std 223P, Brick, Haystack, LBNL's G36 models). For paid documents we keep only the reference and our own notes |
| `entries/<id>/` | One entry per model (or per family, for a representative) |
| `pictures/` | One realistic picture per entry and controller (`<id>.webp`, `c--<id>.webp` for a controller) and `pictures.yaml` with how each was made. Illustrations, never evidence: see "Pictures" |
| `controller_documents.yaml` | Document links attached to controller profiles, by controller id (the profiles in `knowledge_model/controllers/` stay as written) |
| `seed-report.md` | The latest seed run's numbers on the dev sets |
| `coverage.md` | Which document slots are filled, read or link only, for every model and controller (before and after a run) |

Each entry has four files, a fifth only when its logic differs from its family's typical sequence
(`logic.yaml`, see "The library page"), and a sixth once its alarms are read (`fixes.yaml`):

- `entry.yaml`: manufacturer, model family, model codes (with `*` as a wildcard), class, template, protocols, status, who proposed it and who approved it, the projects it was seen in.
- `documents.yaml`: each manufacturer document: type, web address, date fetched, version, licence note, local path and future bucket path. A document kept as a link only has `method` (`human` or `llm`), `added_by` and a `note` instead of a fetch date.
- `points.yaml`: the point list: BACnet object (`AI:3`) or Modbus register (`HR:40001`), class, units, read or write, and the document and page each row comes from.
- `variant.yaml`: what the 3D builder needs that the point list does not say (for example `air_cooled: true` for an air-cooled chiller). Empty for most entries.
- `fixes.yaml`: the Fixes tab's rows (alarms, fault codes and symptoms with causes and checks), each citing a document and page, with the job, model and calls that read them, and its status. See "Fixes" below.

The PDFs themselves are not in git. They are kept in `data/library/oem/<entry>/` and in the app's bucket at
`gs://<bucket>/library/oem/<entry>/` (the bucket mirrors `data/`, `db/blobs.py`); each read document's `gcs_path`
says where. The app does not copy them down at start: it reads one from the bucket when a person opens it
(`GET /api/library/entries/<id>/documents/<doc>/file`, opened at a page with `#page=N`).

## How an entry is made

1. **Seed (rules).** `scripts/seed_library.py` reads the equipment schedules of the dev sets (Troop D, msu_mbb, itd_d1_lab) and the Troop D specification. It proposes an entry for each make and model named there. A make with no model gets a "model to confirm" proposal. liberty_boe is held out and never read.
2. **Read the documents (`library_seek` job).** For a make and model, it fetches the manufacturer's public documents, sorts them by type, and sends only the pages with point tables to a model, with a short list of our point classes. The check refuses any point that is not on the page it cites. The result is a proposed entry. Every model call is logged.
3. **Approve (a person).** On the *Equipment library* page (Shared knowledge), a person opens the entry, checks it against the PDF, and approves or rejects it. Approving is done once; every later project reuses the entry at no model cost.

Representative entries (`representative-<family>`) are ours. They are built by rule from the knowledge model's template, and they stand in for a unit whose documents name no make or model. They are good for controls diagrams and estimates, but not for field wiring. Like every entry, they stay `proposed` until a person approves them. While proposed they can still be used, but outputs and screens mark them as unconfirmed. A rule never approves an entry: the library check refuses an approval that names a rule.

## Which model a unit is

`equipment_library/resolve.py` takes the evidence in this order, strongest first: equipment schedule, specification, submittal, BMS export (BACnet vendor id and model name), nameplate photo. The first source that names a make or model decides; the others add agreement and candidates. With no make and no model, the unit gets the representative entry, and the specification's acceptable manufacturers become its candidates. Each choice is a fact with its source, method, confidence and status.

## The library page

*Shared knowledge › Equipment library* lists every entry and every controller profile in one table on the left (it folds away with `[`), with filters by brand, type, protocol, status and what is on hand. The right side is the workspace for the selected item:

- **Graphic**: the 3D drawing of the unit, built from its template and its own point list, with no project behind it. Values are simulated and say so. The strip along the bottom opens one part at a time (fan, coil, damper…) with the points on it. Every family has a 3D builder (11 Dec 2026): besides the project templates, a duct water coil, a venturi air valve, a fume hood (bench, canopy or snorkel), a steam humidifier, a VFD, a hydronic specialty (air separator, air-and-dirt separator or expansion tank) and a water treatment package. Their options come from the model code and the schedule tags the entry is seen under (`equipment_view.library_variant`); `variant.yaml` still overrides. An entry whose family has no template would say why it is not drawn.
- **Points**: the point list, each row with its document page, and whether the point is placed on the drawing.
- **Logic**: the typical control logic of the entry's family as a wiresheet (`knowledge_model/sequences/`, one cited
  file per family with a template): its sensors on the left, the logic blocks in the middle with their typical
  values, its commands on the right, each bound to the entry's own points by the same slot rules as the drawing. A
  point the logic needs and the list lacks is "missing", never invented; an entry with no point list yet shows its
  points as "no point list yet" and its options dashed, "if fitted". Each block cites Guideline 36 by section, or our
  typical sequence, with its method: `rule`; `llm` or `human` for the entry's own changes in
  `entries/<id>/logic.yaml` (a model read its manual: document and page; a person: who and when). Values are typical,
  not this unit's; nothing is simulated. Every family with a template has one (lab valves, humidifiers, drives,
  fume hoods, duct coils and glycol make-up included) except hydronic specialties, passive vessels with no control,
  whose tab says no sequence is written. A family with no template says it has no known sequence.
- **Documents**: the same slots for every item, so a gap is visible: point list and protocols, installation and operation manual, wiring diagram, service and troubleshooting (equipment only), data sheet and submittal. An empty slot says "missing" and offers *Attach a link* and *Search the web*.
- **Details**: codes, protocols, where it was seen, and approve or reject.

Controllers have *Inputs and outputs* and *Documents*.

## Documents: read, or link only

A document is in one of two states, and the page shows which:

- **Read**: the library fetched it, counted its pages and checksummed it, and it opens from the library's own copy.
  Point rows and fixes cite its pages. These have a fetch date, a page count, a checksum, a local path and a bucket
  path.
- **Link only**: someone filed the web address and the library has not read it. `method: human` means a person attached it on the page (journaled as `library_document_attached`). `method: llm` means a web search found it: it is a proposal for a person to confirm, and some carry a note saying what to check (for example a manual written for the product family, not the exact model code).

`scripts/library_read.py --write` fetches every link-only document (fetching rules below) and makes it read; with
`--points` it also runs the reader on the point-table pages of an entry that has no point list yet. A web page (not a
PDF) stays a link, and the PDF links on it are listed in `data/library/harvest.yaml`. `--upload` copies
`data/library/oem/` to the bucket with your own `gcloud` login.

**Sections.** A read manual often holds other slots' content: the wiring diagrams, a troubleshooting chapter, a BACnet
object table. A rule (`equipment_library/sections.py`) finds those pages by their headings and captions ("Figure 12 -
Wiring diagram", "5.3 Troubleshooting", never the table of contents) and files them on the document as `sections`
(method `rule`). The slot then shows the document with "Inside this document: pages 22, 23", each page a link. A link
only is never searched, so its sections do not count.

`scripts/library_links.py links.yaml` files a batch of search results. It keeps a link only when the host is a site in `manufacturers.yaml`, robots.txt allows it and it opens. It downloads nothing. On 3 Dec 2026 it filed 80 links; on 11 Dec 36 more, and the reader then fetched and read 108 documents: 112 of the 120 filed are read, and 42 of the 49 model entries and all 23 controllers have at least one. `coverage.md` has the table per slot, before and after, and why each empty slot is empty (mostly a slot the product does not have: a tank has no point list). A link's note (what a person must confirm, such as a schedule's model code that differs from the manufacturer's) is kept when the document is read.

**Point lists.** `--points` reads the point-table pages (BACnet objects as `AV:3` or `AnalogValue 3`, else Modbus registers). A table of more than 60 objects is read one page per call, since one answer leaves rows out; `--again` reads a list the reader filed again (never one a person made).

## Fixes

The Fixes tab of an entry lists its alarms, fault codes and symptoms: what each means, its possible causes, what to
check or do, how it resets, and the document page it comes from (a link that opens the library's copy at that page).
`scripts/library_fixes.py --write` reads them (`equipment_library/fixes.py`):

1. **Documents (rule).** The entry's read documents in the Service and troubleshooting slot, by type or by a section,
   then its other read manuals.
2. **Pages (rule).** Pages with a troubleshooting heading, or with the words of a fault table (cause, remedy,
   corrective action, lockout...) and codes at the start of lines; never a table of contents. At most 16, best first.
3. **Read (model, job `library_fixes`).** Only those pages, with a short list of fault categories and the codes the
   rule saw. The check refuses a row on a page it was not given, a category off the list, and an answer where more
   than 15% of rows have neither their code nor their words on the page they cite. Every call is logged.
4. **Confirm (a person).** The rows are `proposed` until a person confirms or rejects them on the tab (journaled as
   `library_fixes_approved` or `library_fixes_rejected`).

An entry with nothing to read says so, and says why: no model named yet, no document filed, links only, documents
read but none a service, installation or controls manual, or manuals read with no fault-finding page in them (it
lists them). On 11 Dec 2026: 232 rows over 14 entries; 22 entries read with no fault-finding page. Nothing is ever written from general knowledge.

## Fetching rules

The reader fetches only public manufacturer pages and documents, from the sites listed in `manufacturers.yaml`. It obeys robots.txt, waits between requests, and uses a generic user agent that names no person. When a site refuses (Distech's documentation site, Price), we do not fetch from it: a person attaches the PDF instead.

## Controller profiles

Controller and I/O module profiles (I/O counts, ports, expansion limits, each with its datasheet page) are in `knowledge_model/controllers/`. The I/O plan (D3) uses them.

## Pictures

Every entry and every controller profile has a picture, so a person recognises the unit at a glance
(`equipment_library/pictures.py`, made with `scripts/library_pictures.py`):

1. **Draw.** Nano Banana 3 (on Vertex AI, `global` endpoint) draws a studio product picture on a transparent
   background. For a named make and model it looks the product up first (web and image search), so the form and
   configuration are that model's. A representative entry, or a make whose model is not confirmed, is drawn as a
   typical unit of its family. The prompt asks for no logo, brand, model number or legible text.
2. **Check.** Gemini 4 Argon (job `library_picture_check`, falling back to Hydrogen then Opus) looks at the picture:
   any logo or readable text, the right kind of equipment, one product on an empty background. A refused picture is
   drawn again with the reason, up to three times. A picture with text is never kept; one that is clean but never
   passes is kept as "not checked".
3. **Keep.** 640 px WebP in `library/pictures/`, with `pictures.yaml`: the subject drawn, whether it was looked up,
   the models, the check's answer, the tries, the cost and the date. Method `llm`. Every call is in `llm_calls`.

The page marks every picture "Illustration, not evidence": it shows what this kind of unit looks like, not this unit,
and it is never used to decide a make or model. To draw one again:

    .venv/bin/python scripts/library_pictures.py --redo <entry id or c--<controller id>>

New entries get theirs with a plain run (it draws only what has no picture). About $0.05 a picture.

