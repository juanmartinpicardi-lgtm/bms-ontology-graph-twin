# Equipment library

What we know about each make and model of equipment, kept in git and reused by every project.

## What is here

| File or folder | What it holds |
|---|---|
| `manufacturers.yaml` | Names and the other ways documents write them, BACnet vendor ids, the public sites the reader may fetch, the families each one makes |
| `families.yaml` | Our equipment families: their class in the knowledge model, their template, the schedule words and spec sections that name them |
| `references.yaml` | Standards and open models (ASHRAE G36, Std 135, G13, G0, G1.1, Std 223P, Brick, Haystack, LBNL's G36 models). For paid documents we keep only the reference and our own notes |
| `entries/<id>/` | One entry per model (or per family, for a representative) |
| `seed-report.md` | The latest seed run's numbers on the dev sets |

Each entry has four files:

- `entry.yaml`: manufacturer, model family, model codes (with `*` as a wildcard), class, template, protocols, status, who proposed it and who approved it, the projects it was seen in.
- `documents.yaml`: each manufacturer document: type, web address, date fetched, version, licence note, local path and future bucket path.
- `points.yaml`: the point list: BACnet object (`AI:3`) or Modbus register (`HR:40001`), class, units, read or write, and the document and page each row comes from.
- `variant.yaml`: what the 3D builder needs (empty for now).

The PDFs themselves are not in git. They are kept in `data/library/oem/<entry>/`.

## How an entry is made

1. **Seed (rules).** `scripts/seed_library.py` reads the equipment schedules of the dev sets (Troop D, msu_mbb, itd_d1_lab) and the Troop D specification. It proposes an entry for each make and model named there. A make with no model gets a "model to confirm" proposal. liberty_boe is held out and never read.
2. **Read the documents (`library_seek` job).** For a make and model, it fetches the manufacturer's public documents, sorts them by type, and sends only the pages with point tables to a model, with a short list of our point classes. The check refuses any point that is not on the page it cites. The result is a proposed entry. Every model call is logged.
3. **Approve (a person).** On the *Equipment library* page (Shared knowledge), a person opens the entry, checks it against the PDF, and approves or rejects it. Approving is done once; every later project reuses the entry at no model cost.

Representative entries (`representative-<family>`) are ours. They are built by rule from the knowledge model's template, and they stand in for a unit whose documents name no make or model. They are good for controls diagrams and estimates, but not for field wiring. Like every entry, they stay `proposed` until a person approves them. While proposed they can still be used, but outputs and screens mark them as unconfirmed. A rule never approves an entry: the library check refuses an approval that names a rule.

## Which model a unit is

`equipment_library/resolve.py` takes the evidence in this order, strongest first: equipment schedule, specification, submittal, BMS export (BACnet vendor id and model name), nameplate photo. The first source that names a make or model decides; the others add agreement and candidates. With no make and no model, the unit gets the representative entry, and the specification's acceptable manufacturers become its candidates. Each choice is a fact with its source, method, confidence and status.

## Fetching rules

The reader fetches only public manufacturer pages and documents, from the sites listed in `manufacturers.yaml`. It obeys robots.txt, waits between requests, and uses a generic user agent that names no person. When a site refuses (Distech's documentation site, Price), we do not fetch from it: a person attaches the PDF instead.

## Controller profiles

Controller and I/O module profiles (I/O counts, ports, expansion limits, each with its datasheet page) are in `knowledge_model/controllers/`. The I/O plan (D3) uses them.
