# Video walkthrough: brief, script and production notes (one video)

**For:** GitHub Copilot (or whoever produces the video), with access to this repo and the running app.
**Audience:** technical leaders: heads of engineering, digital and operations in building automation. They know BMS
work, Brick and Haystack, and they have seen many AI demos.
**What it must do:** make the case that the building's knowledge graph comes first, and agents come after it. Then
show that we can build that graph from day one, from documents every project already has.

> **Core line, said twice (end of act 1, last line):** *First the graph. Then the agents.*

---

## 0. One video, three acts

**Target length: 3:00.** A longer cut of up to about 4:30 is allowed: the beats marked **[+]** in §5 add time and
are left out of the 3:00 cut. Make the 3:00 cut first.

| Act | Time (3:00 cut) | Job | Runs on |
|---|---|---|---|
| 1 · **Why** | 0:00–1:25 | A hot call. How it is troubleshot today, then the agent walking the graph to the root cause. Why the graph is the asset: interpretable, and something a document search can't give you. | Overview → **Agent tour** (Root cause), Alpha |
| 2 · **How** | 1:25–2:15 | The graph from day one: a floor plan PDF becomes a first twin and graph; schedules, sequences, submittal and BMS export enrich it; review. | Projects → **Add a building**, Troop D test package |
| 3 · **Outcome** | 2:15–3:00 | A complete graph: twin (analysis vs realistic), assets linked to equipment and floors, equipment 3D, sequences simulated, the full graph. | Alpha (names + folders) project pages |

**Story arc:** pain → agent → *why it worked: the graph* → *we build it from documents, not by hand* → *what a
complete graph gives you, and what every future agent stands on.*

Act 2 builds Troop D and act 3 shows Alpha. That is deliberate: Alpha has no floor plan PDFs (it is a Haystack export
of its BMS points), and Troop D has real public bid drawings. The voice-over bridges them honestly: the pipeline
doesn't care which source the facts come from.

---

## 1. Read this first: what is real and what is not

Technical leaders will ask "is that real?". Every claim in the voice-over must be true. The app already labels
what is simulated; the video must keep those labels visible and never contradict them.

**Real** (read from the knowledge graph or the source files)
- Alpha is a public Project Haystack example site (central plant + VAV). The app built its graph from the BMS export,
  points named as the integrator named them, plus the equipment folder path, **with no tags**.
- The path the agent walks, every point it reads, each point's class (Brick), method, confidence and source row.
- Every `feeds` / `hasPart` link, its method and its source.
- Troop D floor plans (M-101..M-104), schedules (M-401, M-301..M-303) and sequences (M-304) are **real public bid
  drawings** (State of Missouri bid set R2517-01).

**Simulated, generated or synthetic** (say so, or keep the on-screen label visible)
- All live values on Alpha (temperatures, valve positions, alarms). The tour uses the scenario *Chilled water running
  warm*. The agent's script in the tour is fixed. The *path* is real; the *values* are simulated.
- Alpha's floors are inferred (the export has no floor tags) and the building geometry is generated. The twin shows
  the badges **Floors inferred · geometry generated** and **Values simulated**: keep them in frame.
- Alpha's sequences of operation were written for this prototype (Guideline 36 structure), against Alpha's real
  equipment and points. Alpha's real sequences are not public.
- Troop D's controls submittal (step 4) and BMS export (step 5) are synthetic, generated from the answer key.

**Never say:** "live building", "in production", "deployed at a customer", "the AI found the fault on its own", "no
human needed", "works on any building today", any ROI or hours-saved figure we have not measured. Do not show the
held-out document set `liberty_boe`.

**Do say, when it fits:** "the path is real, the values are simulated for this demo", "built with rules first, AI only
for what rules leave", "every fact traced to its source".

---

## 2. Fact sheet (the only numbers the voice-over may use)

Read from `data/kg.sqlite`, `reports/score_v2.txt`, `test_packages/troop_d/README.md` and the Agent tour as run on
2026-11-25. Live values move a little during the loop: **at capture time, read the numbers off the screen and match
the voice-over to them**. Round in speech ("about fifty-two degrees").

**Alpha knowledge graph (names + folders input)**
| Fact | Value |
|---|---|
| Points | 1,842 |
| Equipment | 184 (4 AHUs, 138 VAV boxes, 3 chillers, 3 boilers, 8 pumps, plus plants, towers, systems) |
| `feeds` links / `hasPart` links | 247 / 165 |
| Points grouped on the right equipment (H1) | 100% |
| Point class exactly right (H2, all points) | 83.5% (87.2% right or a parent/child class) |
| `feeds` precision / recall | 100% / 91.5% |
| LLM calls to build it / cost | 0 / $0 |
| Time | about 0.6 s per 1,000 points |
| Decided by a person in review | 66 items |

**Root-cause agent tour (Zone 1-2-81 is too warm)**
| Fact | Value at capture |
|---|---|
| Zone 1-2-81 | 78.3 °F vs 74.0 °F cooling setpoint, occupied hours |
| VAV 1-2-81 | damper 100%, airflow 399 of 500 cfm |
| AHU-2 | supply air 61.0 °F vs 55.0 °F setpoint, cooling valve 100%, fan running |
| Siblings | 4 of 4 AHUs starved of cooling; 138 of 138 zones above setpoint |
| CH-1 (lead chiller) | chilled water leaving 52.6 °F vs 44.0 °F setpoint; all chillers running, water flowing |
| Walk | **3 hops · 13 points read · 4 equipment visited · 142 neighbours checked · 0 drawings opened** |
| Outcome | **1 work order instead of 138 hot calls** (chiller technician, priority high) |
| Hot water plant | pruned by the agent ("hot water can't make a room too warm in cooling season") |

**Troop D guided setup (expected result)**
| Fact | Value |
|---|---|
| Floors / rooms | 4 / 80 |
| Scheduled units | 72 |
| Points | 847 |
| Real design issues it flags | no exhaust fan schedule · FVAV-15's heating airflow is below its minimum · section letters skipped in the sequences |

---

## 3. Production spec

### Look and capture
- **Run the app locally**, not the hosted one (the hosted app loses buildings added in a session when it restarts):
  `uv sync` then `.venv/bin/streamlit run src/projectmodel/app/main.py`. The launch config `app-dev` in
  `.claude/launch.json` serves it on port 8521.
- **Dark theme** throughout (the app follows the browser's theme; set the browser to dark). Same theme throughout.
- Browser window **1920×1080 at device scale factor 2** (or capture at 2560×1440). We zoom in post up to 2×, so
  capture at twice the output resolution to stay sharp.
- Output **1920×1080, 30 fps** (60 fps for the 3D segments if the tool allows; export everything at the same rate).
- Hide bookmarks bar, extensions, notifications, OS dock. Use a clean browser profile. Close the agent chat dock if
  it covers what you're showing.
- Cursor: enlarged, with a soft highlight ring on click. Move it slowly and deliberately. No scrolling jitter: scroll
  with eased, scripted scrolls.
- Recommended capture: **Playwright** scripts (one per scene) so takes are repeatable, recording the page at 2× scale.
  Assemble in a timeline tool (Remotion, DaVinci Resolve, Premiere, or ffmpeg). Screen Studio is fine for manual takes.

### Zoom and camera grammar ("optimized zoom in / zoom out")
The goal is that a viewer on a laptop can read every number we talk about, without motion sickness.

1. **Establish → focus → release.** Every scene opens at 1.0× (full UI, so people know where they are), zooms to the
   detail the voice-over is naming, then zooms back out *before* the next navigation.
2. **Zoom only when the screen is still.** Never zoom during a page load, a Streamlit rerun or the app's own camera
   moves. Wait for the page to settle, then zoom.
3. **Moves:** 1.0× → 1.4–1.8× over **0.7–0.9 s**, ease-in-out (cubic). Max **2.0×** for small text such as a
   provenance row. Zoom out over **0.6 s**.
4. **Hold:** at least **2.5 s** on any zoomed detail, longer than the voice-over takes to say it.
5. **Lead the eye:** the zoom target is where the voice-over is *about to* point, starting 0.3 s before the word.
6. **3D views** (digital twin, equipment 3D, graph 3D, agent tour graph) already move their own camera. Use the app's
   camera (orbit, click to fly to a floor or node), and at most a gentle 1.1–1.2× push-in in post. No post zoom while
   the 3D camera is flying.
7. **Spotlight instead of zoom** for a single line in a dense panel: dim the rest of the frame to 40% for 1.5 s.
8. **Pans** between two panels at the same zoom level: 0.8 s, ease-in-out. Never pan and zoom in the same move for
   more than 1 s.
9. **Cuts beat long moves.** If getting from A to B on screen takes more than 3 s of clicking, cut.

### Voice
- **Male, calm, credible.** Mid-low pitch, unhurried, warm but not salesy. Think a senior engineer briefing a
  board, not an advert. Pace about **140 words per minute**, with real pauses (0.5–1 s) after key lines.
- Any high-quality neural TTS with a calm adult male voice is fine, or a human voice actor. Keep one voice and one
  take style for the whole video.
- Pronunciation: *VAV* = "V-A-V"; *AHU-2* = "A-H-U two" (or "air handler two"); *CH-1* = "chiller one"; *Brick* as
  the word; *SHACL* = "shackle"; *Haystack* as the word; *cfm* = "C-F-M"; *°F* = "degrees".
- Loudness: voice at **−16 LUFS** integrated, peaks below −1 dBTP.

### Music
- **Inspirational, restrained:** ambient piano and soft strings or pads, slow build, 70–90 BPM, no vocals. Licensed
  royalty-free track (keep the licence file with the project).
- Under voice: duck music to about **−24 to −28 LUFS** (roughly 18–20 dB below the voice). Let it rise only on the title
  card, the root-cause reveal, the act changes and the closing card.
- One track for the whole video, or one theme with a gentle lift at act 2 and a fuller swell for act 3's
  graph shot and the close.

### Text on screen
- Font: the app's font (Roobert, `Roobert.zip` at the repo root) or a neutral sans. White on dark, accent cyan
  `#64C3FF` (the app's dark-theme accent).
- **Lower thirds** for chapter names ("Today", "With the graph", "Step 1 · Floor plans"…), max 5 words.
- **Honesty footnote**, small, bottom-left, whenever values are simulated or inputs synthetic, for example:
  *"Path and data from the graph of Project Haystack site Alpha. Values simulated."*
- **Burned-in captions** off; deliver a separate `.srt` (exact voice-over text).
- Title card at the start, a short act card at each act change ("Why", "How", "Outcome"), closing card at
  the end (see §6).

### Deliverables
```
video/graph_first_3min.mp4        video/graph_first_3min.srt
video/graph_first_long.mp4        video/graph_first_long.srt   (only if the [+] beats are used)
video/raw/             (screen captures, one file per scene)
video/audio/           (voice-over takes, music + licence)
video/thumbnails/      (one 1280×720 thumbnail)
```
Do not commit the video files to this repo (they are large); deliver them where the owner says.

---

## 4. Before recording (pre-flight)

1. `uv sync`; start the app; open `http://localhost:8521`.
2. Check Alpha is mapped: the **Agent tour** page must not show "The tours run on alpha/names_paths". If it does, run
   `.venv/bin/python scripts/run_mapper.py alpha names_paths`.
3. **Warm the pages** once before recording (first loads build caches): Agent tour, Digital twin, Equipment 3D,
   Sequences, Graph 3D, Tree for Alpha.
4. For act 2, **rehearse the guided setup once end to end** with the Troop D example files, time each step's
   reading, then start a fresh building for the real take. If a step reads for longer than about 5 s, record the
   read and speed it up in post (show a small "×4" marker), or cut.
5. Deep links (Alpha):
   - Twin: `/digital-twin?project=alpha/names_paths`
   - Equipment 3D: `/Equipment_3D?project=alpha/names_paths&equip=eq:Airside AHU-2&scenario=chw_warm`
     and `…&equip=eq:Waterside Chilled Water Plant/CH-1&scenario=chw_warm`
   - Sequences: `/sequences?project=alpha/names_paths`
   - Graph 3D: `/Graph_3D?project=alpha/names_paths`
   - Tree: `/tree?project=alpha/names_paths`
   - Agent tour: `/agent-tour` · Pitch: `/` · Why it matters: `/why-it-matters` · Complete graph: `/complete-graph`
6. Agent tour controls: **Watch the agent** (guided: stops after each step with a recap card; Space continues),
   or **play it straight through**; ← → move between steps; **1×** button changes speed; R restarts. Use **guided**
   mode for recording: the recap cards are natural pauses for the voice-over.

---

## 5. The script

About 415 words of voice-over: about 3:00 at a calm 140 words per minute (about 4:15 with every [+] beat, plus pauses). Timings are for the 3:00 cut. Each **[+]** row is an
optional beat for the longer cut (up to about 4:30): it slots in where it sits in the table and pushes later timings
back. Leave every [+] row out of the 3:00 cut.

### Act 1 · Why (0:00–1:35)

**Message:** an agent is only as good as its map of the building. With the graph, a hot call becomes one work order
on the real cause, in three hops, every step cited. Without it, agent and technician are both guessing through names,
drawings and screens.

| Time | Screen and action | Camera | Voice-over | On screen |
|---|---|---|---|---|
| 0:00–0:06 | Cold open on the Agent tour start card: *"Zone 1-2-81 is too warm. What's wrong?"* | Slow push 1.0→1.15× on the question | *(music, then)* "Two-thirty on a summer afternoon. A call comes in: Zone 1-2-81 is too warm." | — |
| 0:06–0:26 | **Today.** Overview → **Why it matters**, card *"The problem"*: the point-name pills (`AHU1_SAT-sp`, `Clg_Valve_Cmd`…). Optional overlay: a simple animated path, room → thermostat → BMS graphic → drawings → AHU → plant, one icon per stop. | 1.6× on the pills, hold, release | "Today, a technician checks the thermostat, searches the BMS for point names like these, then pulls the drawings to find which air handler serves the room, and which plant serves that. Often the box gets blamed, and the real fault keeps calling." | Lower third: **Today** |
| 0:26–0:32 | Back to the tour start card; click **Watch the agent**. | 1.0× | "Same call. This time, an agent walks the building's knowledge graph." | Lower third: **With the graph** · footnote: *Path and data from the graph of Project Haystack site Alpha. Values simulated.* |
| 0:32–0:44 | Steps 1–3 cut together: **Find the zone** (camera flies to VAV 1-2-81), **Read the room**, **Check the box**. | App camera; then 1.5× on zone temp vs setpoint, then on damper 100% | "It finds the room's VAV box. Four degrees over setpoint. Damper wide open, still short of air. The box is a victim, not the cause." | — |
| 0:44–0:54 | Step 4 **Look sideways**: the sweep across the boxes on AHU-2. | 1.0× for the sweep; 1.4× on "x of y zones above setpoint" | "Every box on the same air handler is warm too. One shared cause. Go upstream." | — |
| 0:54–1:06 | Steps 5–6 **Go upstream**, **Find the common cause**: travel along `feeds` to AHU-2; hot water branch pruned; the other AHUs light up. | App camera; 1.5× on "valve 100 %"; 1.4× on "4 of 4 AHUs" | "Air handler two: cooling valve fully open, supply air six degrees too warm. Hot water is ruled out. All four air handlers on the chilled water plant show the same thing." | — |
| 1:06–1:13 | Step 7 **Inside the plant**: `hasPart` → chillers; CH-1 leaving water vs setpoint. | 1.6× on leaving temp vs setpoint | "Inside the plant, the chillers run, but the water leaves at about fifty-two degrees against forty-four." | — |
| 1:13–1:23 | **Diagnosis** card: causal chain, then the footer **3 hops · 13 points read · 0 drawings opened**, and the impact tile "1 work order instead of 138 hot calls". | 1.0× → 1.5× on the chain → pan to the footer | "Root cause in three hops. Thirteen points read. Zero drawings opened. One work order to a chiller technician, instead of a hundred and thirty-eight hot calls." | Music lifts |
| 1:23–1:35 | **Explore the walk**; hover a node: tooltip with class, source, method. | 2.0× on the tooltip, hold 3 s | "Every step can be checked: each node and link carries its source and its confidence. A document search can't do this: no single page says which plant feeds which room. The graph does. First the graph. Then the agents." | Lower third: **Interpretable by design** |
| **[+]** +40 s | Instead of the cut-together steps, play steps 1–7 in guided mode and let two recap cards show (after step 3 and step 6). On the diagnosis card, pan over **Troubleshooting, in order** and the draft work order. | 1.4× on each recap card; 1.5× on the list | (over the list) "It doesn't stop at a diagnosis. It says what to leave alone, what to check first at the chiller panel, and how to shed load until it's fixed, with the evidence attached." | — |
| **[+]** +8 s | Flash the other tour chips: **Functional test**, **Impact before maintenance**, **Tribal knowledge** (2 s each). | 1.0× | "The same graph runs functional tests, checks what a shutdown takes out, and keeps what technicians know." | — |

### Act 2 · How (1:35–2:24)

**Message:** the graph doesn't need to be hand-built at the end of a job. We read the documents every project
already produces, each adding to the same graph: rules first, AI only for what rules leave, a person only for what's
uncertain. **Building:** Troop D Crime Lab (public bid set). Steps 1–3 are real drawings; steps 4–5 are synthetic.

| Time | Screen and action | Camera | Voice-over | On screen |
|---|---|---|---|---|
| 1:35–1:40 | Act card **How**. Projects → **Add a building**: the "How it works" panel; type *Troop D Crime Lab*, **Start**. | 1.4× on the eight-step line | "So where does the graph come from? From documents every project already has." | Act card: **How** |
| **[+]** +10 s | Step 0 **Locate**: search, pick the building, the 3D site map; **Use this location**. | 1.2× once the map settles | "We place the building first." | Lower third: **Locate** |
| 1:40–1:58 | Step 1 **Floor plans**: **Use this example**. The sheet is read page by page, facts outlined; click a unit tag; the right panel (**Built so far**) shows **Building**, then **Knowledge graph**. | 1.0× during the read (×4 in post if slow, with a small "×4" marker); 1.6× on an outlined tag; 1.3× on the right panel | "Upload the floor plans. Each sheet is read in front of you: floors, rooms, every unit placed where it serves. The first twin, and the first graph, appear." | Lower third: **Step 1 · Floor plans** |
| 1:58–2:04 | A **Needs you** question; answer it in one click. | 1.8× on the question | "When the reader isn't sure, it asks. Your answer is kept, with your name." | — |
| 2:04–2:16 | Montage, about 3 s each: step 2 **Schedules** (unit rows with Brick class; the flag "no exhaust fan schedule"), step 3 **Sequences**, step 4 **Controls submittal**, step 5 **BMS export**. Show the **Knowledge graph** tab growing between cuts. | Quick cuts; 1.6× on the exhaust-fan flag | "Schedules add every unit and what feeds what, and catch a missing exhaust fan schedule. Sequences add control logic. The submittal and BMS export add every point." | Lower third: **Steps 2–5** · footnote during 4–5: *Steps 4–5 use synthetic files generated from the answer key.* |
| **[+]** +12 s | Step 3 in full: the **Sequences** tab, linked text, a flagged gap (skipped section letters) or conflict with the schedule. | 1.5× on the flag | "Where the sequence and the schedule disagree, it's flagged before anyone writes controls code." | — |
| 2:16–2:24 | Step 6 **Review**: **Confirm these N**; pick answer key `troop_d`; the score table. | 1.6× on the counts | "Rules first, AI for what's left, people for what's uncertain. Eighty rooms, seventy-two units, eight hundred and forty-seven points, each traced to its page." | Lower third: **Step 6 · Review** |
| **[+]** +12 s | Step 7 **Knowledge**: "Questions to ask"; add one note; **Finish: create the project**; lands on the new project's digital twin. | 1.3× on a question | "Last, what no document says: what the operators know, with who said it. Finish, and the project opens on its twin." | — |

### Act 3 · Outcome (2:24–3:05)

**Message:** once the graph exists, everything else is a view on it. Alpha is a site taken all the way, built from
its BMS export: the pipeline doesn't care where the facts come from.

| Time | Screen and action | Camera | Voice-over | On screen |
|---|---|---|---|---|
| 2:24–2:30 | Act card **Outcome**. Alpha → **Digital twin**, **Analysis**, **Stacked**; badges *Floors inferred · geometry generated* and *Values simulated* in frame. | 1.0×, app camera orbit | "Here is a site taken all the way: Alpha, eighteen hundred points, built from its BMS export. The source doesn't matter. The graph does." | Act card: **Outcome** · footnote: *Floors inferred, geometry generated, values simulated.* |
| 2:30–2:40 | **Exploded**; click a floor, then a zone (detail panel: its VAV, points, provenance); switch to **Realistic** and drag the time-of-day slider. | 1.5× on the detail panel; no post zoom while the slider moves | "The twin is a view of the graph. Click a zone: its box, its points, their sources. Switch to realistic, any time of day." | Lower third: **Digital twin** |
| 2:40–2:47 | Click an AHU → **Equipment 3D** (AHU-2, *Chilled water running warm*); click a pinned point; follow **fed by** to CH-1. | 1.6× on the point panel; cut on the jump | "Every asset opens in 3D, its points pinned, provenance one click away." | Lower third: **Equipment 3D** |
| 2:47–2:54 | **Sequences**: *Air handler AHU-2*, **Simulate**, ▶ through two or three steps. | 1.0× | "Sequences of operation run on the graph, step by step." | footnote: *Alpha's sequences written for this prototype.* |
| 2:54–3:05 | **Graph 3D**: whole graph, **Rotate** and **Animate feeds** on; **Colour by → Method**. | Gentle 1.1× push; no post zoom while it turns | "And this is the asset every agent will stand on. Built from day one, from documents you already have. Owned by you. First the graph. Then the agents." | Closing card (§6) |
| **[+]** +18 s | In the twin, before Realistic: **Data overlay**, **Section** slider, **Floor plan**; in Realistic, **Systems** on. | 1.2× on the overlay | "Overlay the data and problems show up as colour. Slice it, or switch to the plan. Turn on systems, and the ducts and pipes follow the feeds links in the graph." | — |
| **[+]** +20 s | In Graph 3D, before the close: **Colour by → Confidence**; select AHU-2 with **Show around selection → 2 steps**; toggle **Knowledge model layer** and **Behaviour (sequences)**; click a link for *Provenance of this link*. | 1.8× on the provenance panel | "Colour it by confidence. Pick an air handler and see two steps around it. Turn on the Brick classes every project shares, and the control logic from the sequences. Every link can say where it came from." | Lower third: **The knowledge graph** |
| **[+]** +10 s | **Complete graph** page: the layers and the SHACL pass/fail counts. | 1.4× on the counts | "And it's measured: what complete means, layer by layer, and a standards check on every export." | — |

With every [+] beat the video runs about 4:15–4:30.

---

## 6. Title, act and closing cards

- **Title card** (3 s, after the 6-second cold open): *A building agents can understand* · "Troubleshooting, building
  and running on one knowledge graph". Dark background, cyan accent line.
- **Act cards** (1.5 s, small, over the first shot of the act, not a full-screen break): *Why*, *How*, *Outcome*.
- **Closing card** (5 s): **First the graph. Then the agents.** Under it: *Built from documents every project has ·
  Every fact traced to its source · One graph, many agents.* Then the product name or logo and a contact line (from
  the owner).

---

## 7. Acceptance checklist (before handing over)

- [ ] 3:00 cut between 2:55 and 3:15; long cut (if made) under 5:00.
- [ ] Every number spoken matches the screen at that moment, or the fact sheet (§2).
- [ ] "Values simulated" / "Floors inferred" / synthetic-input footnotes are visible whenever they apply.
- [ ] No claim from the "never say" list (§1). No `liberty_boe` on screen.
- [ ] Every zoomed text is readable at 1080p on a laptop; no zoom during a load or a 3D camera move.
- [ ] Voice −16 LUFS, music ducked, music licence included.
- [ ] `.srt` matches the final voice-over.
- [ ] No personal data on screen (names typed in the setup: use a role, such as "Commissioning engineer").
- [ ] The owner has reviewed a rough cut of act 1 before acts 2 and 3 are finished.

---

## 8. Open questions for the owner

1. **Product name, logo and brand** for the title and closing cards (the app calls itself *Graph and Ontology
   Builder*). Any company brand guidelines?
2. **Call to action** on the closing card: a contact, a pilot offer, or none?
3. **Troop D's address**, only needed for the Locate beat of the long cut.
4. Voice: TTS or a human voice actor? Any preferred voice?
5. Where to deliver the files (not this repo).
