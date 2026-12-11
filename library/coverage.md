# Equipment library: document coverage

Per document slot: how many make-and-model entries and controllers have a document, and whether the library has
**read** it (fetched from the manufacturer's own site, pages counted, checksummed, opens from the library's copy) or
holds only its **link**. "Pages inside another document" counts a slot filled by a section of a read manual (its
wiring pages, its troubleshooting chapter, its BACnet table), found by heading rules (`equipment_library/sections.py`).
Representative stand-ins are ours and are left out. Recompute with:

    PYTHONPATH=src .venv/bin/python -c "from projectmodel.equipment_library import coverage; print(coverage.markdown(coverage.table()))"

The "before" table is main on 10 Dec 2026 (`e743c1f`), counted by the same code. On main the page also showed the
controller data sheets fetched on 28 Nov as link only (their checksum and pages were not passed to the page); they are
counted as read here, as they now show.

### Before (main, 10 Dec 2026)

**Make-and-model entries** (49; 33 with at least one document, 0 with every document read)

| Slot | Filled | Read | of which pages inside another document | Link only | Missing |
|---|---:|---:|---:|---:|---:|
| Point list and protocols | 4 | 4 | 0 | 0 | 45 |
| Installation and operation manual | 25 | 0 | 0 | 25 | 24 |
| Wiring diagram | 0 | 0 | 0 | 0 | 49 |
| Service and troubleshooting | 5 | 0 | 0 | 5 | 44 |
| Data sheet and submittal | 22 | 0 | 0 | 22 | 27 |

**Controllers and I/O modules** (23; 23 with at least one document, 1 with every document read)

| Slot | Filled | Read | of which pages inside another document | Link only | Missing |
|---|---:|---:|---:|---:|---:|
| Point list and protocols | 0 | 0 | 0 | 0 | 23 |
| Installation and operation manual | 14 | 0 | 0 | 14 | 9 |
| Wiring diagram | 1 | 0 | 0 | 1 | 22 |
| Data sheet and submittal | 22 | 13 | 0 | 9 | 1 |

Point lists read from a document (BACnet or Modbus, page-cited): 4 (daikin-agz-f, daikin-dps, lochinvar-ftxl, lochinvar-knight).

### After (11 Dec 2026)

**Make-and-model entries** (49; 42 with at least one document, 40 with every document read)

| Slot | Filled | Read | of which pages inside another document | Link only | Missing |
|---|---:|---:|---:|---:|---:|
| Point list and protocols | 6 | 6 | 2 | 0 | 43 |
| Installation and operation manual | 38 | 36 | 0 | 2 | 11 |
| Wiring diagram | 22 | 22 | 22 | 0 | 27 |
| Service and troubleshooting | 15 | 15 | 10 | 0 | 34 |
| Data sheet and submittal | 36 | 36 | 0 | 0 | 13 |

**Controllers and I/O modules** (23; 23 with at least one document, 13 with every document read)

| Slot | Filled | Read | of which pages inside another document | Link only | Missing |
|---|---:|---:|---:|---:|---:|
| Point list and protocols | 4 | 0 | 0 | 4 | 19 |
| Installation and operation manual | 14 | 12 | 0 | 2 | 9 |
| Wiring diagram | 12 | 11 | 11 | 1 | 11 |
| Data sheet and submittal | 22 | 13 | 0 | 9 | 1 |

Point lists read from a document (BACnet or Modbus, page-cited): 6 (armstrong-4380, carel-ug150h1105, daikin-agz-f, daikin-dps, lochinvar-ftxl, lochinvar-knight).

## What changed

- On main 4 of the 84 filed documents were read (the four entries with a point list). Now 112 of 120 are: 108
  documents were fetched from manufacturers' sites into `data/library/oem/` (not in git), each with its fetch date,
  page count, sha256 and bucket path in `documents.yaml` or `controller_documents.yaml`. The 8 left as links are
  named below.
- 36 new documents were found by search and filed through `scripts/library_links.py` (sites in `manufacturers.yaml`
  only; Phoenix Controls' literature is on honeywell.com, its owner's site, added to its sites).
- Wiring diagrams went from 0 to 22 models and 11 controllers, all as pages inside a read manual.
- Point lists: Armstrong 4380 (53 BACnet objects, from the 101-80 manual) and Carel gaSteam (218 BACnet objects,
  pages 101-104) joined the four read before. Each row cites its document and page (job `library_seek`, Opus).
- Fixes (alarms and fault finding): 232 rows over 14 entries, each citing a read page (job `library_fixes`, Opus).
  22 more entries were read and have no fault-finding page; the tab says so and lists the documents.

## Still missing, and why

Most empty cells are slots the product does not have, not documents we failed to find:

- **No model named (5):** the "model to confirm" entries (American Wheatley, Car-Mon fume hood, Grundfos pump,
  Monoxivent, Temtrol AHU). Nothing was searched: any document would be a guess. Each entry's notes say so.
- **Point list (43 models):** only units with their own network controller have one. Tanks, air separators, coils,
  venturi valves, exhaust fans, unit heaters, circulators, VAV boxes (controls by others) and split systems without a
  gateway publish none. Searched and not found: York YLAA (no SC-EQ point list for this model online), the LG
  PQNFB17C0 gateway's list, Carrier 24SCA4 and 38MHRB (no native BACnet).
- **Wiring diagram (27 models):** tanks, separators, coils and the low-pressure Phoenix valves have no wiring; Taco
  circulators and the CA tanks have no wiring page in their documents; LG KSUXA421A's manual is not read (below).
- **Service and troubleshooting (34 models):** passive items (tanks, separators, coils, valves) have no fault list;
  the read manuals of B&G 1510, Carrier 24SCA4, Loren Cook 70R15DH/90R15DH, Qmark EFQ and MUH, York YLAA and Taco
  1915 and 4900 have no fault-finding page (their Fixes tab lists what was searched).
- **Documents not found anywhere on the manufacturer's site:** Car-Mon WXS-100, Markel 3420, B&G 1510-2BD (the
  series is discontinued and no 2BD document is published). Each entry's notes say what was searched.
- **Found, not read:** Price FHP (Price's site answers automated downloads with HTTP 503) and LG KSUXA421A (LG's R-32
  outdoor manual is over the reader's 60 MB limit). Both stay links a person opens. The schedule's KSUXA421A and
  D40V differ from the manufacturer's KUSXA421A and D-40: noted on the entries for a person to confirm.
- **Controllers:** Johnson Controls publishes its Metasys install guides and PICS as web pages
  (docs.johnsoncontrols.com), kept as links; its FAC and IOM catalog pages are online only on distributors' sites,
  which the reader does not fetch (not the manufacturer's own). Distech's documentation site refuses robots. Tridium
  publishes no IO-R or JACE 9000 install guide or PICS openly; Honeywell's Optimizer PICS and the 31-00584 wiring
  guide were not found. I/O modules have no point list of their own: their points belong to the controller.

## Not done here

- The PDFs are on this disk only. `scripts/library_read.py --upload` copies `data/library/oem/` to the app's bucket
  (`gs://…-projectmodel-files/library/oem/`); it needs a `gcloud auth login`. Until then the app opens a document
  from its source link.
