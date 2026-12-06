# Raw data sources

Files here are untouched downloads. Never edit them; derive everything else from them.

## Project Haystack example sites

Source page: https://project-haystack.org/example (license: AFL 3.0)
Downloaded: 2026-11-08 via `https://project-haystack.org/example/download/<site>.<fmt>`

| File | Site | Grid meta | sha256 |
|---|---|---|---|
| haystack/alpha.json | Alpha (central plant + VAV, Hugo CO, donated by BuildingFit) | 184 equips, 1842 points, 4 weather points | bbcf0d957c6e36e494fa8a5ebc6eaf12a3c1ab03d89d950467be5dbae010276d |
| haystack/alpha.zinc | Alpha | | 8a68a5ec65c61be94f747f2db074b5044aef42966f2dcdf4081d4238602a113c |
| haystack/alpha.ttl | Alpha | | 717f98cc6d5653b2582eda304e36640b33754dbb019009e18154361a02ec72e7 |

JSON (Haystack 4 JSON, `_kind` encoding) is the format the pipeline reads; refs are intact.
Zinc and Turtle are kept as reference copies.

## Troop D Crime Lab (State of Missouri bid set R2517-01)

Source: State of Missouri, Office of Administration, bid opportunities (public record).
Downloaded: 2026-11-16. The PDFs are not in git (see `.gitignore`); fetch them again from these URLs:

- https://oa.mo.gov/sites/default/files/bid-opportunities/_R2517-01%20Final%20Bid%20Plans.pdf
- https://oa.mo.gov/sites/default/files/bid-opportunities/_R2517-01%20Final%20Bid%20Specs.pdf

The state may archive the project and remove the URLs after award; the sha256 below identifies the right copy.

| File | Contents | sha256 |
|---|---|---|
| troop_d/R2517-01_Final_Bid_Plans.pdf | 27 sheets: floor plans M-101..M-104, piping M-301, AHU M-303, sequences M-304, schedules M-401 | 5beeabd88969dca660402c17acf8c3ae636157d7a8f622df0cdab0adc947ae8a |
| troop_d/R2517-01_Final_Bid_Specs.pdf | 268-page project manual (generic specs, incl. 23 09 00) | 714bef588c904504c20131d5f38f261fbe4933ceb55a6eaa8316fb7510a1ccab |

What is built from them: `data/documents/troop_d/README.md`.

## Real document sets for the guided setup (W0)

Three more public bid sets, collected so future readers are measured on buildings the rules have never seen. Profiles,
the held-out choice and the results of the current readers: `docs/real-document-sets.md`.
Downloaded 2026-11-23. The PDFs are not in git (see `.gitignore`); `scripts/run_real_sets.py --fetch` downloads them
again from the URLs below and checks each file against the sha256 here. Agencies remove bid files after award, so the
sha256 is what identifies the right copy.

Public-record basis: each set was published, free and without a login, by a public owner (a state agency, a state
university, a county school system) to invite public bids on a publicly funded project. No license is stated on any of
them; the title blocks keep the designers' copyright notices. Use them for internal testing only; do not republish them.

### msu_mbb: Montana State University, Molecular Bioscience Building renovations (PPA 22-0045)

Owner: Montana State University, Planning, Design & Construction (Bozeman, MT). Architect Bechtle Architects; mechanical
SE Engineers (Three Forks, MT). Bid date 10 Sep 2026; drawings dated 12/12/25.
Source page: https://www.montana.edu/pdc/bids.html (each file is at `https://www.montana.edu/pdc/projects/<file name>`,
spaces as `%20`).

| File | Contents | sha256 |
|---|---|---|
| msu_mbb/22-0045 Plans.pdf | 78 sheets, all disciplines; mechanical M001–M.601 on pages 17–32 | c08c91bcf6de63d2cc7ae960cb32a19d63eabd2b42cda09c82dc4a8fb3d055e3 |
| msu_mbb/22-0045 Molecular Bioscience Building Renovations and Maintenance Project Manual Final.pdf | 603-page project manual; Division 23 from page 244, no 23 09 xx section | 0fce2374dce80517586c43dc90a865a23da489ee1b46d0390085428b466de178 |
| msu_mbb/22-0045 Addendum 1.pdf | 131 pages | 7b18575b416d6953e3eafba5667e466ac74e4ccbeff16e514d9aa32e35193c8b |
| msu_mbb/22-0045 Addendum 2.pdf | 21 pages; answers on M002, M202, M301, M302, M501, M502 | d882e4d8af30e6b87f2660be34b802dd3f510c0c202726ec06a5c66456b362ac |
| msu_mbb/22-0045 Addendum 3 updated.pdf | 23 pages | 8834f8005c6921129858f70e86f092f58ae1586d15b935c641cd9b57bdee08f3 |

### itd_d1_lab: Idaho Transportation Department, District 1 Testing Laboratory (project D231130, phase 2)

Owner: Idaho Transportation Department (state agency), District 1, 600 W Prairie Ave, Coeur d'Alene, ID. Architect
Miller Stauffer Architects; mechanical Musgrove Engineering (Boise, ID). Bid set dated 5/13/2024.
Source: ITD facility bidding (https://itd.idaho.gov/facility-bidding/ lists the phase 2 bid tab; the drawing file is no
longer linked there but is still served at the URL below).

| File | Contents | sha256 |
|---|---|---|
| itd_d1_lab/ITD D1 Laboratory Building - Mechanical Bid Set 05-14-24.pdf | 29 sheets: M0.0–M6.5 mechanical, P1.0–P6.0 plumbing, FS1.0 | 9dafcead2eb5fe3679921f336ccd7ca4813da1524580c5fee75a87c99e1b2707 |

URL: https://apps.itd.idaho.gov/Apps/NonHwyConstructionProjects/PDFS/ITD%20D1%20Laboratory%20Building%20-%20%20Mechanical%20Bid%20Set%2005-14-24.pdf

### liberty_boe: Liberty County School System, Board of Education building HVAC replacement (RFP 2026-07) — HELD OUT

Owner: Liberty County School System (Hinesville, GA), 200 Bradwell St. Mechanical Method Engineering Group (Savannah,
GA). Construction documents dated 12/05/2025; proposals were due 6 Jan 2026.
This is the held-out test set: see `docs/real-document-sets.md` before using it.

| File | Contents | sha256 |
|---|---|---|
| liberty_boe/2026-07 Drawings.pdf | 18 sheets: G000, M000–M302, E000–E104 | a01b580c0b81796cbe62ed311ce02422168948320045b7cce387b94e6cbdff54 |

URL: https://www.libertyschools.org/ourpages/auto/2025/12/5/62988481/2026-07%20Drawings.pdf

## Niagara reference stations (D8)

**The Reflow demo station (`CLAUDE.md` §5) could not be downloaded.** Its vendor page
(https://niagaramodules.com/products/reflow, "Download" → https://niagaramodules.com/reflow/download) asks for a sign-in
before any file is served, and no public copy exists on GitHub or elsewhere (searched 30 Nov 2026). Creating that account
is the user's call. Until someone signs in and saves the file here as `niagara/reflow/` (untouched, with its sha256 in this
table), D8 uses the real stations below as its reference and its "existing station" round trip.

### nhaystack test stations (Project Haystack's Niagara 4 module)

Source: https://github.com/ci-richard-mcelhinney/nhaystack (licence AFL-3.0, the same as Project Haystack), commit
`01d3d0c6c795336e2d41dae4306fc3687c5dcd81`, files under `nhaystack-rt/srcTest/stations/` and `nhaystack-rt/test/stations/`.
Downloaded 2026-11-30 from `https://raw.githubusercontent.com/ci-richard-mcelhinney/nhaystack/<commit>/<path>`.
Real stations saved by Niagara Workbench (N4 4.4, AX 3.8 for the oldest), so they show the exact `.bog` format: a zip
holding `file.xml` (a `bajaObjectGraph`), slot escaping (`hs$3aequip`), direct tags as `baja:Marker` slots with the `m`
flag, history extensions, Niagara network proxy points, and the full Niagara 4 Haystack tag dictionary
(`importTestStation.xml`, `Services/TagDictionaryService/Haystack/tagDefinitions`).

| File | Source path | sha256 |
|---|---|---|
| niagara/nhaystack/importTestStation.xml | nhaystack-rt/srcTest/stations/importTestStation.xml (station XML, N4, with the Haystack dictionary) | 56f0e085c95171e068c4a947f0a1af5191759dc152f5ea1ae5e4b2a670d558e5 |
| niagara/nhaystack/nhaystack_simple__config.bog | nhaystack-rt/srcTest/stations/nhaystack_simple/config.bog | 440223b0b6aa1ba29cae6bd98195af27b1e1ddd237dd0be76364e227abb63942 |
| niagara/nhaystack/nhaystack_jace1__config.bog | nhaystack-rt/srcTest/stations/nhaystack_jace1/config.bog | 2fc1bc5cc0e8f5cf1281198beddbacb9381df29bca58061cc6b85e08543be56f |
| niagara/nhaystack/nhaystack_jace2__config.bog | nhaystack-rt/srcTest/stations/nhaystack_jace2/config.bog | 47a05b76c9669f118ad692fd6eec152961244097a95b37f29f7e5f05916bea19 |
| niagara/nhaystack/nhaystack_sup__config.bog | nhaystack-rt/srcTest/stations/nhaystack_sup/config.bog | cc601c16f6c4e2f77d001cdc25c97b300792a0c585871f64ad25e6e51a5dd383 |
| niagara/nhaystack/templates/nhaystack_simple.ntpl | nhaystack-rt/test/stations/nhaystack_simple.ntpl (station template: template.bog inside) | 0d2376d59375d68d02313a1e604213c6af4e6535e365d8c2983bbaf4837f0490 |
| niagara/nhaystack/templates/nhaystack_sup.ntpl | nhaystack-rt/test/stations/nhaystack_sup.ntpl | ec37ed1345c238e9d51c751a0e5baf24dd061de6cf9086e972c5f3fa5835ad85 |
| niagara/nhaystack/templates/nhaystack_j1.ntpl | nhaystack-rt/test/stations/nhaystack_j1.ntpl | da4902ad9f3f53c08f4be3d638d90f21934557f729f6864557b8dd0cdb549525 |

Component type and property names for BACnet proxy points, alarm and history extensions (not present in these stations)
come from Niagara's public documentation and open station tools; `knowledge_model/niagara/types.yaml` cites each one.

## Notes

Note for Task 2: the original BMS point name lives in `custom.description` (e.g. `Clg_Valve_Cmd`).
`dis` is a composed label that includes the equipment name, so it leaks the answer.

## Floor-plan-only examples (added 5 Dec 2026)

More buildings to test the floor plan reader on, offered under **Add a building → Try it with an example project** as
floor plans only: not a complete package (no schedules, sequences, submittal or BMS export are offered for them).
Research and choice: `docs/research-floor-plans.md` §7b. Not in git (see `.gitignore`); `intake/examples.py` downloads
a Missouri set from its URL the first time it is used and checks it against the sha256 here.

### Missouri Office of Administration bid sets (same portal and basis as Troop D)

Source page: https://oa.mo.gov/facilities/bid-opportunities/bid-listing-electronic-plans (public, no login). Each file
is at `https://oa.mo.gov/sites/default/files/bid-opportunities/<name>` with an underscore before the name and spaces
as `%20` (for example `_R2417-01%20-%20Final%20Plans.pdf`). Internal testing only; do not republish.

| File | Contents | sha256 |
|---|---|---|
| mo_o2449/O2449-01 - Final Plans.pdf | 19 sheets. HVAC and interior renovation, Professional Registration Building, Jefferson City (Timberlake Engineering). Plans M100–M103 on pages 11–14. **In the picker** | d37efd210893b929d5140ad006c95693271f3e4d96d3cb020baf18130107e164 |
| mo_r2507/R2507-01 Final Bid Plans.pdf | 18 sheets. Chiller and HVAC, Troop F Headquarters and garage, Jefferson City (Timberlake). Plans ME100–ME201 on pages 10–13. **In the picker** | 5bcf553a42bb184374d9b8f738a50569597b62cf5078f80fc80e25013fc46991 |
| mo_r2417/R2417-01 - Final Plans.pdf | 14 sheets. HVAC replacement, Troop G Crime Lab, Willow Springs (McClure Engineering). Plans M3.0–M3.1 on pages 5–6. **In the picker** | 61bd6a483519458ee5ac4d503e5b4721a92efd9dd543f96fb13ee558ac46de2e |
| mo_c2520/C2520-01 - Final Plans.pdf | 21 sheets. HVAC-BAS and air handlers, Western R&D Correctional Center (IMEG). Risers and mechanical-room enlargements only, no floor plans: not in the picker | 09b2c6eddded72935bdff7a26589cdd15650dcf21df0aa826c35e8eecddf24a9 |
| mo_m2430/M2430-01 Final Bid Plans.pdf | 29 sheets. Chiller system upgrade, Center for Behavioral Medicine, Kansas City. Only the chiller room is planned: not in the picker | 5adfa4c90ddeb4fa69774db42143d80e21815480b1c99d011a76ec2d753de858 |
| mo_r2511/R2511-01 Final Bid Plans.pdf | 41 sheets. HVAC, boilers, pumps and controls, Troop B HQ, Macon. Text is drawn as outlines (about 120 words a page): not in the picker | 3a5a01cdd8fab1036459492ff7b3efb725bf2c00ae3545bb763fb4c869b5e28e |
| mo_w2401/W2401-01 Final Bid Plans.pdf | 16 sheets. Geological Survey, Rolla. Scanned pages, no text or line work: kept for the scanned-plan path, not in the picker | e97d5ac10f397a9b780fef341280be548feb5660ed3ab656b6a74bc5447ef3b6 |

### clinic: buildingSMART Medical-Dental Clinic sample model (CC BY 4.0)

Source: https://github.com/buildingsmart-community/Community-Sample-Test-Files, folder
`IFC 2.3.0.1 (IFC 2x3)/Medical-Dental Clinic` (the IFC files are Git LFS: download from
`https://media.githubusercontent.com/media/buildingsmart-community/Community-Sample-Test-Files/main/<path>`).
A real two-storey clinic whose information was redacted, first published by NIBS for the COBie Challenge.
Licence: CC BY 4.0. Credit: "BSI (2020) Medical-Dental Test Files, buildingSMART International", with the URL above.

| File | Contents | sha256 |
|---|---|---|
| clinic/Clinic_Architectural.ifc | Architectural model (IFC2X3, Revit 2013): walls, doors, 269 spaces | 2ac970ce065ecac4e0c9e5f453a257169e90d0067f419b7e33533a64ef837880 |
| clinic/Clinic_HVAC.ifc | HVAC model: 2 AHUs, 1 chiller, 8 exhaust fans, 115 VAVs, ducts, 440 air terminals, each in its space | 39c88a79f48fbe56da86afb0fb3ebd188f8930df3df7dbfbd9ecaa535aaeab9b |
| clinic/2013-10-09-Clinic-Handover-v14.xlsx | COBie handover spreadsheet (rooms, equipment) | cc539fe27e3a8df5c80bc6710c17f96f329c3d5d1b023b4246536333bcd77b7a |
| clinic/README.md | The dataset's own description and licence | f261ece6505a4ad26b0bc1562f0195ee4c77cbf0c188b8bcf8bb6e9f244536f6 |

What is built from them: `scripts/print_clinic_plans.py` prints `test_packages/clinic/Clinic_floor_plans.pdf` (in git,
0.6 MB) and the answer key `data/ground_truth/clinic/`.
