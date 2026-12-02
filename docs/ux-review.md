# Graph Builder — UX review (1 Dec 2026)

A full pass over the React app (`web/`, served by the FastAPI API), aimed at one bar: **it should feel frictionless and delightful**. This review measures and recommends. It changes no app code.

**What was tested**
- **Pages:** every page, in dark and light, at 1440×900 and 1280×800.
- **Projects:** Troop D, msu_mbb, itd_d1_lab and Alpha. `liberty_boe` was not opened; it is held out.
- **Real tasks:**
  - create a building from an example and go through every guided-setup step;
  - get through review;
  - run a simulation;
  - build and download an output;
  - ask the agent to troubleshoot, and to act on the screen.

Screenshots are in [`docs/ux-review/`](ux-review/). Section 7 has the measured numbers.

---

## 1. The five changes that would most improve the feel

1. **Make it fast on the wire.**
   - **Problem:** the server sends everything uncompressed and asks the browser to re-check every file on each visit.
   - **Fix:** turn on compression and long-term caching, and stop loading every page's code up front.
   - **Gain:** the main script drops from 988 KB to 291 KB, and the review data from 558 KB to 16 KB. Every first visit and every project switch gets faster, at a cost of about an hour of work (S1–S3).
2. **Fix the things that are plainly broken.**
   - **Overview rail link:** it sends you to Projects (F1).
   - **Review shortcuts:** A, R and F stop working once you tick a row (F2).
   - **Consent prompt:** it comes back on every load and covers the agent's message box (F14).
   - **Alpha, the demo project:** it shows tabs that end in raw errors or "Not for this project" (F3).

   These cause the most "is this broken?" moments for the least work.
3. **Rebuild the project page frame.**
   - **The header:** its meta line runs into its buttons (K1).
   - **The tabs:** twenty of them wrap to two or three rows, which pushes the 3D twin below the fold (K2).
   - **The floating agent button:** it sits on top of the viewers' zoom controls and the setup's Continue links (K3).

   Every project page sits inside this frame, so fixing it improves them all.
4. **Join guided setup and the project into one flow.** Today, finishing setup hands you a project where:
   - review starts again, with 27 questions in setup but 787 items in Review (F5);
   - the point schedule and deliverables still need building by hand (F6);
   - there is no Simulate tab (F7).

   Starting an example twice silently makes a second copy (F4). Plan reading takes 2.5 minutes because it reads pages one at a time (S10).
5. **Make every decision instant and undoable, and speak in plain words.**
   - **Decisions:** in review, "Accept every suggestion" and the setup answers, each click waits on the server and then refetches four lists. None of them offers Undo (S6, F8).
   - **Plain words:** the screens show local file paths, raw IDs (`unit:AHU1 hasPoint pt:…`), Brick class names with underscores and internal codes ("D3, D8", "W2", "answer key") (C1–C7).

---

## 2. All findings, ranked by impact

**Severity**
- **blocker:** stops the task.
- **major:** hurts every session or causes doubt.
- **minor:** noticeable friction.
- **polish:** finish.

**Effort**
- **S:** under half a day.
- **M:** one to three days.
- **L:** a week or more.

Details, evidence and files for each finding are in section 3.

| Rank | Id | Finding | Area | Severity | Effort | Status |
|---|---|---|---|---|---|---|
| 1 | S1 | No compression on scripts or data | Speed | major | S | fixed, batch 1 (#97) |
| 2 | F1 | Overview rail link goes to Projects | Flow | major | S | fixed, batch 1 (#97) |
| 3 | F2 | Review shortcuts die after ticking a row | Flow | major | S | fixed, batch 1 (#97) |
| 4 | K1 | Project header text collides with its buttons | Consistency | major | S | fixed, batch 1 (#97) |
| 5 | F14 | Consent prompt returns every load and covers the agent box | Flow | major | S | fixed, batch 1 (#97) |
| 6 | F3 | Alpha (the demo) shows dead-end tabs and raw errors | Flow | major | M | fixed, batch 2 (#99) |
| 7 | K2 | 20 tabs wrap to 2–3 rows; the twin sits below the fold | Consistency | major | M | fixed, batch 2 (#99) |
| 8 | S3 | Every page's code loads up front | Speed | major | M | fixed, batch 2 (#99) |
| 9 | S4 | Twin page freezes for about 1.1 s on every visit | Speed | major | M | fixed, batch 2 (#99) |
| 10 | F5 | Two review queues: 27 in setup, 787 in Review | Flow | major | L | fixed, batch 3 (#100) |
| 11 | F6 | After Finish, schedule and deliverables are still unbuilt | Flow | major | M | fixed, batch 3 (#100) |
| 12 | S6 | Review decisions wait on the server, then refetch 4 lists | Speed | major | M | fixed, batch 3 (#100) |
| 13 | F8 | Bulk accept has no confirm; nothing offers Undo | Flow | major | M | fixed, batch 3 (#100) |
| 14 | C1 | Local file paths shown in Tree and Review | Clarity | major | S | fixed, batch 1 (#97) |
| 15 | C2 | Raw IDs instead of names (Review, agent citations) | Clarity | major | M | fixed, batches 4 (#101) and 5 (#PRNUM) |
| 16 | K3 | Floating agent button covers zoom controls and Continue links | Consistency | major | S | fixed, batch 2 (#99) |
| 17 | K8 | Embedded views flash white before they draw | Consistency | major | S | fixed, batch 1 (#97) |
| 18 | F4 | Starting an example twice makes silent duplicates | Flow | major | M | fixed, batch 3 (#100) |
| 19 | S10 | Plan reading goes page by page (2.5 min for Troop D) | Speed | major | M | fixed, batch 3 (#100) |
| 20 | F7 | No Simulate for projects made by guided setup | Flow | major | M | fixed, batch 3 (#100) |
| 21 | S5 | First visit to some tabs waits 0.7–2.2 s on the server | Speed | major | M | fixed, batch 2 (#99) |
| 22 | K4 | 3D viewers drift from the design language | Consistency | major | M | fixed, batch 4 (#101) |
| 23 | S2 | No long-term caching; font not preloaded | Speed | minor | S | fixed, batch 1 (#97) |
| 24 | S8 | Agent answers go quiet for about 12 s mid-answer | Speed | minor | M | fixed, batch 5 (#PRNUM) |
| 25 | C7 | Typos and grammar slips | Clarity | minor | S | fixed, batch 1 (#97) |
| 26 | C6 | Internal words and codes on screen | Clarity | minor | S | fixed, batch 1 (#97) |
| 27 | C8 | Same thing, two names | Clarity | minor | S | fixed, batch 1 (#97) |
| 28 | F12 | Unknown project shows raw JSON; unknown URL silently redirects | Flow | minor | S | fixed, batch 1 (#97) |
| 29 | F9 | MSU example's own address finds "No place" | Flow | minor | S | fixed, batch 3 (#100) |
| 30 | S12 | Equipment page jumps as the 3D view loads (CLS 0.11–0.21) | Speed | minor | S | fixed, batch 2 (#99) |
| 31 | S7 | Heavy 3D frames (Alpha twin and Graph 3D at about 30 fps) | Speed | minor | M | fixed, batch 4 (#101) |
| 32 | S11 | "Build all" is one 18.5 s wait with no per-file progress | Speed | minor | M | fixed, batch 3 (#100) |
| 33 | C3 | Brick class names shown raw (`Chilled_Water_Meter`) | Clarity | minor | S | fixed, batch 4 (#101) |
| 34 | C4 | Ten identical "Volume" rows with no equipment column | Clarity | minor | S | fixed, batch 4 (#101) |
| 35 | C5 | "99% sure" in the text next to a 70% bar | Clarity | minor | S | fixed, batch 4 (#101) |
| 36 | C9 | Alpha's twin shows alarming red 0% tiles | Clarity | minor | S | fixed, batch 1 (#97) |
| 37 | F15 | Search finds nothing for "export", "simulate", "new building" | Flow | minor | S | fixed, batch 4 (#101) |
| 38 | F16 | The twin's 3D view swallows the mouse wheel | Flow | minor | S | fixed, batch 2 (#99) |
| 39 | F10 | Locating a building takes two clicks with the address filled in | Flow | minor | S | fixed, batch 3 (#100) |
| 40 | F13 | No settings page; settings are scattered | Flow | minor | M | fixed, batch 4 (#101) |
| 41 | S9 | Typing in the agent box re-renders every answer | Speed | minor | S | fixed, batch 5 (#PRNUM) |
| 42 | F17 | Agent: two model pickers, slug as context, chat not tied to project | Flow | minor | S | fixed, batch 5 (#PRNUM) |
| 43 | K5 | Street map stays light in dark mode | Consistency | minor | S | fixed, batch 1 (#97) |
| 44 | K7 | Accessibility gaps: tab names, icon links, no skip link | Consistency | minor | S | fixed, batch 4 (#101) |
| 45 | D1 | No route transitions; spinners instead of skeletons | Delight | minor | M | fixed, batch 4 (#101) |
| 46 | D4 | Long jobs have no time estimate and don't land you on the result | Delight | minor | M | fixed, batch 3 (#100) |
| 47 | F11 | "Built so far" doesn't follow the step you're on | Flow | polish | S | fixed, batch 3 (#100) |
| 48 | F18 | Undoing a theme change reloads the 3D view | Flow | polish | S | fixed, batch 4 (#101) |
| 49 | C10 | Account menu only offers "Open the Streamlit app" | Clarity | polish | S | fixed, batch 4 (#101) |
| 50 | K6 | Step counts mix "(16)" and "⑨" | Consistency | polish | S | fixed, batch 4 (#101) |
| 51 | D2 | Agent panel closes with no motion | Delight | polish | S | fixed, batch 5 (#PRNUM) |
| 52 | D3 | Answered setup cards vanish without a transition | Delight | polish | S | fixed, batch 4 (#101) |

**Dock and voice findings (S8, S9, F17, D2 and the citation half of C2)** were left to voice-parity / slash-commands at first, then fixed in batch 5. They are listed so nothing is lost, and they should be checked against those sessions' work rather than fixed twice.

---

## 3. Findings by group

### 3.1 Speed

| Id | Page / flow | What happens (evidence) | Why it matters | Fix (likely files) | Sev | Effort |
|---|---|---|---|---|---|---|
| S1 | Everything | **Nothing is compressed.** There is no `content-encoding` header on any response. Raw vs gzipped size: main script `index-*.js` 988 → 291 KB; grid chunk 1,177 → 326 KB; `/review` data 558 → 16 KB; `/tree` 330 → 14 KB. | Every first visit and every project switch downloads 3–35× more than needed. On a hotel or site network that is seconds. | Add `GZipMiddleware(minimum_size=1024)` (or Brotli) in `src/projectmodel/api/main.py`. Measured locally: confirm on the deployed site with `curl -I -H 'Accept-Encoding: gzip'`. | major | S |
| S2 | First load | **Re-checked on every visit.** Hashed files under `/assets` are served with an ETag only, so the browser asks again each visit. The Roobert font (121 KB) isn't preloaded and starts at 344 ms, which causes small text shifts (CLS 0.004). | Repeat visits should open instantly. Linear and Vercel feel instant on return largely because of this. | `Cache-Control: public, max-age=31536000, immutable` on `/assets/*` and `/fonts/*` in `api/main.py`. `<link rel="preload" as="font">` in `web/index.html`. | minor | S |
| S3 | First load | **Everything loads up front.** All pages are imported eagerly in `web/src/main.tsx`; only Review, Changes, PointSchedule and DataTables are lazy. The main bundle carries react-dom (620 KB), the router (376 KB), the project pages (196 KB) and the markdown stack for the agent (about 350 KB). AG Grid registers all its modules. Source maps are built for production. | The first screen waits for code it doesn't need. | Lazy-load each route in `main.tsx`. Register only the AG Grid modules in use (`web/src/pages/project/Review.tsx`, `DataTables.tsx`, `PointSchedule.tsx`). Load the dock's markdown on first open (`web/src/dock/Dock.tsx`). `sourcemap: false`, or `hidden`, in `web/vite.config.ts`. | major | M |
| S4 | Twin | **The page freezes.** A long task of 1,058–1,155 ms runs on every visit to the twin (Alpha), and nothing responds during it. | It feels like a hang, on the page that should impress most. | Profile `web/src/pages/project/Twin.tsx` and `src/projectmodel/app/digital_twin.html`. Likely large synchronous JSON or scene building on the main thread: build in chunks, or after first paint. | major | M |
| S5 | Equipment, Points, Sequences | **Slow first visits.** The first visit waits on the server: equipment3d 2.1 s (then 29 ms), iolist 2.2 s (and it returns empty on Alpha), sequences 0.7–1.3 s (then 4 ms). Systest scenarios on Troop D take 1.2 s cold. | The first click into a tab feels sluggish; the second is instant. | Cache per project revision on the server (`api/viewer3d.py`, `api/iolist.py`, `api/sequences.py`). Prefetch on tab hover with React Query in `web/src/pages/project/ProjectLayout.tsx`. | major | M |
| S6 | Review, setup answers | **Every decision waits for the server.** Accepting an item: the POST takes 62 ms, then it refetches `/proposals`, `/review`, `/names_paths` (twice) and `/projects`. A setup answer: the POST takes 118 ms, then 5 refetches. | Decisions should feel instant. Linear updates the row before the server answers. | Optimistic updates with rollback in `Review.tsx` and `web/src/pages/setup/SetupBuilding.tsx`, and only invalidate what changed. | major | M |
| S7 | Twin, Graph 3D, Plant | **Heavy 3D frames.** Cost per frame on an M1 at 2× pixel density: Alpha twin median 33.5 ms (p90 39), Graph 3D 38 ms (p90 51), plant 23.5 ms on a 2668×1176 canvas. Troop D twin 12.8 ms; equipment 5.8 ms. | About 30 fps on the showcase views; laptops without a strong GPU will stutter. | Cap pixel ratio at 1.5. Render only when something moves. Instance repeated meshes. Files: `src/projectmodel/app/digital_twin.html`, `graph3d.html`, `plant3d.html`. | minor | M |
| S8 | Agent | **The agent goes quiet.** "Which projects…" shows first text after 6.2 s and finishes at 9.4 s. The Troop D troubleshoot shows tool steps within 3 s, then **about 12 s with no visible change**, and finishes at 32.9 s ($0.40). *Being addressed by voice-parity / slash-commands.* | Silence reads as "stuck". | Show what it is doing during long tool calls, and stream partial text sooner (`web/src/dock/Dock.tsx`, `src/projectmodel/api/agent.py`). | minor | M |
| S9 | Agent | **Typing is slow with history.** Each keystroke re-renders every answer's citations: about 51 DOM changes per key, 9.5 ms median, 19 ms worst, with only 3 messages. It gets worse as the chat grows. *Being addressed by voice-parity / slash-commands.* | Typing lag in long chats. | `Answer` is memoised but receives a new `onCite` and a new `components` object on every render. Hoist them, or wrap them in `useCallback`/`useMemo`, in `web/src/dock/Dock.tsx:50-75,422`. | minor | S |
| S10 | Guided setup → Plans | **Plan reading is slow.** Troop D plans took 2 min 29 s, about 48 s per page read one after another ($0.21). MSU took about 1.5 min. The submittal step runs 68 calls in parallel and finishes in 39 s. | The longest wait in the main flow, with no estimate. | Read plan pages in parallel, as the submittal step already does (`src/projectmodel/intake/plan_ai.py`, `intake/steps.py`). | major | M |
| S11 | Outputs | **One long wait.** "Build all (12)" is a single blocking request of 18.5 s with no per-file progress. | Long, silent wait. | Stream per-file progress (`src/projectmodel/api/outputs.py`, `web/src/pages/project/Outputs.tsx`). | minor | M |
| S12 | Equipment | **The page jumps.** It shifts as the 3D frame arrives: CLS 0.11 on Alpha, 0.206 on Troop D. | Content moves under the cursor. | Reserve the viewer's height before it loads (`web/src/ui.tsx`, `web/src/pages/project/Equipment.tsx`). | minor | S |

Already fast:
- Route changes for pages without a 3D view: 28–600 ms.
- Grid pages paint their first rows in 48–60 ms.
- Grid scrolling costs 8–12 ms per frame.
- The review filter costs 6–17 ms per key.
- Warm first load: FCP 280 ms, LCP 292 ms.

### 3.2 Flow

| Id | Page / flow | What happens (evidence) | Why it matters | Fix (likely files) | Sev | Effort |
|---|---|---|---|---|---|---|
| F1 | Rail → Overview | **The Overview link goes to Projects.** Each area remembers its last page. Visiting `/` or any unknown URL redirects to `/projects`, but the remembered path for the Overview area becomes `/`, so the link redirects again. Reproduced twice. | A main navigation link goes to the wrong place. | Store the path only when it belongs to that area (`web/src/shell/Shell.tsx:173-181`). | major | S |
| F2 | Review | **A, R and F do nothing after you tick a row.** The shortcut handler treats any `<input>` as typing, including the grid's checkbox. | The fast path for bulk review fails exactly when you use it. | Count only text inputs as typing (`web/src/state.tsx:134-149`). | major | S |
| F3 | Alpha (demo) | **Dead ends on the demo project.** Several tabs lead nowhere: Point schedule → Estimate shows *"Could not build: alpha/names_paths: no guided setup and no test package to read documents from"*. Changes says "Not for this project". Niagara has no schedule. The Floors graphic is empty. ([07](ux-review/07-points-alpha-deadend.jpg)) | The demo is the first impression, and it shows errors. | Hide tabs that don't apply to the project's kind, or give each an empty state that explains why and offers a way forward (`web/src/nav.ts`, `ProjectLayout.tsx`, `PointSchedule.tsx`, `Changes.tsx`, `Niagara.tsx`, `Graphics.tsx`). | major | M |
| F4 | Add a building → example | **Silent duplicates.** "Start with this one" creates a new copy every time (`troop-d-crime-lab-2`, `msu-…-3`). The list then shows three identical "MSU Molecular Bioscience Building" rows with no step progress. ([23](ux-review/23-projects-after-troopd-duplicates.jpg)) | People lose their work in look-alike copies. | Offer "Continue where you left off" when one exists, and show step progress in the list (`web/src/pages/setup/SetupHome.tsx`, `src/projectmodel/api/setup.py`). | major | M |
| F5 | Setup → project Review | **Two review queues.** Setup's "Needs you" went from 62 to 27. The project's Review then shows 787 items, with raw IDs. ([24](ux-review/24-troopd-review-787-raw-ids.jpg)) | It feels like starting over. It's unclear what is required. | One queue, or have Review open filtered to what setup didn't settle, with a plain count of what matters (`Review.tsx`, `api/review.py`, `api/setup.py`). | major | L |
| F6 | Setup → Finish | **Finish doesn't finish.** After the 58 s Finish, the point schedule isn't built ("As built" takes about 2 s more) and Deliverables shows 0 built. "Build all (12)" takes another 18.5 s. ([15](ux-review/15-finish-making-project.jpg), [18](ux-review/18-deliverables-built.jpg)) | "Finish" should produce the project's outputs. | Build the schedule and deliverables as part of Finish, or end on a checklist with one button (`api/setup.py`, `Outputs.tsx`, `PointSchedule.tsx`). | major | M |
| F7 | Sequences | **No Simulate.** Projects made by guided setup get the setup sequences view, with no Read or Simulate tabs (`web/src/pages/project/Sequences.tsx:38`). Simulation exists only under Equipment → System test, where it works well: pass badge, timeline and requirement text. ([17](ux-review/17-systest-playback-overlap.jpg)) | The obvious place to "run a simulation" has none. | Add Simulate to the setup sequences view, or link straight to the system test (`Sequences.tsx`, `Equipment.tsx`). | major | M |
| F8 | Review, setup | **No confirm and no Undo.** "Accept every suggestion" accepted 34 items at once, with no confirmation and no Undo. Review toasts have no Undo. | Bulk actions without a way back create doubt. Figma and Linear make every action undoable. | An Undo on the toast for each decision and bulk action, and a count in the bulk button label (`Review.tsx`, `SetupBuilding.tsx`, `api/review.py`). | major | M |
| F9 | Setup → Location (MSU) | **The example's own address fails.** It finds "No place found. Try the street address." ITD's address works. Next still works. ([22](ux-review/22-msu-locate-no-place-found.jpg)) | The example fails at its first step. | Fall back to a broader search (city plus name), or store coordinates with the example (`src/projectmodel/api/location.py`, example metadata). | minor | S |
| F10 | Setup → Location | **Two clicks when one would do.** Even with the address filled in, it takes Find, then "This is the place". | An extra click on every building. | Search automatically when the address is filled in; keep a single confirm (`SetupBuilding.tsx`). | minor | S |
| F11 | Setup | **"Built so far" doesn't follow.** It stays on the map while plans are read. The Building view, once opened, flashes white for about 3 s, then shows a lovely stacked-floors 3D. ([11](ux-review/11-setup-plans-built-floors.jpg)) | The best moment is hidden. | Switch the side view to match the step (`SetupBuilding.tsx`). | polish | S |
| F12 | Bad links | **Raw errors.** `/projects/nope/x` shows raw JSON `{"detail":"No project nope/x"}` inside the view. An unknown route redirects to Projects silently. ([26](ux-review/26-unknown-project-raw-json.jpg)) | Error states should explain and offer a way back. | A "not found" state in `ProjectLayout.tsx` and a 404 route in `web/src/main.tsx`. | minor | S |
| F13 | Settings | **No settings page.** Settings are scattered: theme in the top bar, consent in a pop-up, model pickers in the dock, contractor format in Deliverables. | Hard to find or change things later. | One Settings page in the account menu (`web/src/shell/Shell.tsx`, new `pages/Settings.tsx`). | minor | M |
| F14 | Every page | **The consent prompt never goes away.** "Ask me later" only hides it until the next load, and at 1280 it covers the agent's message box. ([01](ux-review/01-projects-dark-consent.jpg), [12](ux-review/12-light-1280-consent-covers-dock.jpg)) | Nagging, and it blocks the agent. | Remember "later" for a week; move it out of the dock's way (`web/src/memory/Consent.tsx:25,43`). | major | S |
| F15 | Search (⌘K) | **Search misses common words.** It finds pages and equipment, but "export", "new building", "simulate" and "troubleshoot" find nothing. | People search with verbs. | Add synonyms and actions (`web/src/shell/Palette.tsx`, `web/src/nav.ts`). | minor | S |
| F16 | Twin | **The wheel zooms instead of scrolling.** The 3D view captures the mouse wheel, so the page can't scroll past it. | You get stuck inside the view. | Zoom only with a modifier or after a click into the view (`digital_twin.html`). | minor | S |
| F17 | Agent | **Confusing agent controls.** There are two model pickers ("Auto-route" and "Auto · Now Opus 5.5"). It says "Ask about this building" on pages that aren't about a building. The context shows the slug `troop-d-crime-lab-2`. The conversation isn't tied to a project. *Being addressed by voice-parity / slash-commands.* | Confusing controls in the most-used helper. | One picker; context in plain words (`web/src/dock/Dock.tsx`). | minor | S |
| F18 | Agent screen actions | **Undo reloads the 3D view.** Screen actions work: "open VAV12 and switch to light" took 3.8 s, with receipts and Undo ([20](ux-review/20-dock-screen-action-receipts-light.jpg)). But undoing the theme change reloads the 3D frame. | A small jolt. | Send the theme to the frame by message, not a reload (`web/src/ui.tsx`, viewer HTML). | polish | S |

### 3.3 Clarity

| Id | Page / flow | What happens (evidence) | Why it matters | Fix (likely files) | Sev | Effort |
|---|---|---|---|---|---|---|
| C1 | Tree, Review | **Local file paths.** Source columns show `/Users/baptman/Desktop/bms-ontology, graph, twin/data/blind/…`. | Meaningless to users, and it exposes a machine path. | Show the file name and row ("alpha names + paths, row 412") (`web/src/pages/project/Prov.tsx`, `Tree.tsx`, `Review.tsx`, or the API that builds provenance). | major | S |
| C2 | Review, agent | **Raw IDs instead of names.** Review edge rows read `unit:AHU1 hasPoint pt:…`. Agent citations read `unit:AHU1\|feeds\|unit:VAV12` and `pt:TROOPD-NAE01/…`. ([19](ux-review/19-dock-troubleshoot-raw-citations.jpg), [24](ux-review/24-troopd-review-787-raw-ids.jpg)) Citation part: *being addressed by voice-parity / slash-commands.* | Machine language where people expect "AHU-1 feeds VAV-12". | Render labels from the graph (`Review.tsx`, `web/src/dock/Dock.tsx`). | major | M |
| C3 | Review, Tree, Equipment | **Brick class names shown raw:** `Building_Air_Static_Pressure_S…`, `Chilled_Water_Meter`. | Hard to read and gets truncated. | A single `humanClass()` helper (spaces, sentence case) used everywhere. | minor | S |
| C4 | Review / points | **Ten identical "Volume" rows** with no equipment column. | You can't tell them apart. | Add an equipment column, or group rows by equipment. | minor | S |
| C5 | Review | **Two different confidences.** The text says "99% sure" while the bar shows 70%. | It undermines trust in both. | Use one number from one field. | minor | S |
| C6 | Many | **Internal words and codes:** "room_check · 98%", "answer key", "coming (D3, D8)" (`Outputs.tsx:106`), "W2", "names paths / names only", skill slugs like `classify-vav-points`. | These read as developer leftovers. | Replace them with plain labels. Drop plan codes from the UI. | minor | S |
| C7 | Many | **Typos and grammar.** "1 rooms", "1 devices", "systems (1)", "Dna Extraction Room", "Opening the the idea" (`web/src/ui.tsx:113`). "It looks for One sheet…; it builds Every unit" (`web/src/pages/setup/SetupBuilding.tsx:429`). "Drop the bms export here" (line 445). | Small slips make the product feel unfinished. | A `plural()` helper. Lower-case the joined phrases. Proper-case names only when they are all caps. Fix the doubled "the". | minor | S |
| C8 | Tabs | **One thing, two names.** The tab says "Equipments". "Deliverables" and "Outputs" name the same thing, and so do "Documentation" (tab) and "Documents" (page title). | One thing, one name. | Rename in `web/src/nav.ts` and the page titles. | minor | S |
| C9 | Alpha twin | **Red 0% tiles** look like failures, but they mean "not measured". ([02](ux-review/02-twin-dark-1440.jpg)) | False alarm on the demo. | Show "—" in a neutral colour when there is no data (`Twin.tsx`). | minor | S |
| C10 | Account menu | **The only item is "Open the Streamlit app".** | Points to the old app; nothing useful lives there. | Settings, theme and help there instead (`Shell.tsx`). | polish | S |

### 3.4 Consistency and layout

| Id | Page / flow | What happens (evidence) | Why it matters | Fix (likely files) | Sev | Effort |
|---|---|---|---|---|---|---|
| K1 | Project header | **The header's meta line runs into its buttons:** at 1440 on Troop D, at 1280 on Alpha, and worst with the dock open. ([13](ux-review/13-twin-light-1280-dock-header-collision.jpg), [16](ux-review/16-troopd-twin-dark-1440-header-collision.jpg)) | Overlapping text looks broken on every project page. | Let the meta line truncate, or wrap under the title; give buttons `flex-shrink: 0` (`ProjectLayout.tsx`, `web/src/styles/components.css`). | major | S |
| K2 | Project tabs | **Too many tabs.** Twenty tabs wrap to 2 rows, or 3 at 1280 with the dock open. At 1280 with the dock, the twin's 3D starts 485 px down. At 1440 the twin view is only 428 px tall under 8 number tiles. ([14](ux-review/14-twin-light-1280.jpg)) | The main view gets the least space, and the tab rows shift between projects. | Group the tabs into 5–6 sections with sub-tabs, or a left list. Hide tabs that don't apply (see F3). Let the twin fill the height, with the tiles in a strip or overlay (`web/src/nav.ts`, `ProjectLayout.tsx`, `Twin.tsx`). | major | M |
| K3 | Viewers, setup | **The floating agent button covers controls.** It sits on the zoom controls in the 3D views and on the "Continue" links in setup. ([03](ux-review/03-equipment-dark-1440.jpg), [21](ux-review/21-setup-msu-1280-dock-cramped.jpg)) Coordinate with voice-parity / slash-commands. | It blocks real controls. | Put it in the top bar, or reserve a corner on pages with viewers (`web/src/dock/Dock.tsx:371`, `components.css`). | major | S |
| K4 | 3D viewers | **The viewers don't follow the design language.** The React app is clean. The viewer pages use:<ul><li>6, 7 and 10 px corners instead of 4 px;</li><li>shadows;</li><li>a green glow (rgb 63, 209, 122);</li><li>weights 600 and 700;</li><li>visible debug text "WebGPU · 10 fps · quality" (`equipment3d.html:380`, `plant3d.html:498`);</li><li>point labels piled on top of each other in plant and equipment;</li><li>the System test card overlapping the toolbar.</li></ul>([04](ux-review/04-plant-dark-1440.jpg), [17](ux-review/17-systest-playback-overlap.jpg)) | They look like a different product inside the frame. | A pass using the tokens in `docs/design-language.md`. Hide the debug text behind `?debug`. Spread or cluster labels (`src/projectmodel/app/equipment3d.html`, `plant3d.html`, `digital_twin.html`, `graph3d.html`, `sequences.html`, `intake_twin.html`). | major | M |
| K5 | Setup → Location | **The street map stays light in dark mode** (`SetupBuilding.tsx:284`). | A bright block in a dark screen. | A dark tile style, or a dimming filter in dark theme. | minor | S |
| K6 | Setup stepper | **Mixed count styles.** Counts show as "(16)" in some places and "⑨" in others, instead of the `.count` pills. ([08](ux-review/08-setup-home-dark.jpg)) | Small inconsistency. | Use `.count` everywhere. | polish | S |
| K7 | Everywhere | **Accessibility gaps.** Tab links announce their hint, not their label. Download icon links rely on `title` only. There is no skip-to-content link. Focus rings are good: a consistent 2 px accent. | Screen readers and keyboard users. | Use `aria-label` = label and `aria-describedby` = hint (`ProjectLayout.tsx`), labels on icon links, and a skip link in `Shell.tsx`. | minor | S |
| K8 | Embedded views | **White flash.** Every 3D or embedded view shows white before it draws (`web/src/ui.tsx:110`). The Building view in setup stays white for about 3 s. | A white flash in a dark app is the most visible roughness. | Set the iframe background to the panel colour, and fade it in on load (`ui.tsx`, `web/src/viewer3d/Viewer3D.tsx`, the viewer HTML `body` background). | major | S |

### 3.5 Delight

**What already delights:**
- the stacked-floors build view in setup ([11](ux-review/11-setup-plans-built-floors.jpg));
- the "Making it a project" screen, with its animated graph and real steps ([15](ux-review/15-finish-making-project.jpg));
- reading logs that stream line by line ([09](ux-review/09-setup-plans-reading.jpg));
- system-test playback;
- the agent panel sliding in;
- screen actions with receipts and Undo.

These are the moments to protect.

| Id | Page / flow | What happens (evidence) | Why it matters | Fix (likely files) | Sev | Effort |
|---|---|---|---|---|---|---|
| D1 | Route changes | **No transitions or skeletons.** There are no route transitions. Skeletons exist only on Projects and Niagara; other pages show a spinner and "Loading…". | Linear and Vercel keep the layout and fade content in, so nothing jumps. | Skeletons for tables, the tree and viewers. A short (120–160 ms) fade on content (`components.css`, `ui.tsx`). | minor | M |
| D4 | Setup reading, Build all | **No estimate, no landing.** Long jobs give no time estimate, and when they finish they don't take you to the result. | Waiting is easier with a number and a payoff. | "About 2 min, page 3 of 6" with a progress bar; open the result when done (`SetupBuilding.tsx`, `Outputs.tsx`). | minor | M |
| D2 | Agent panel | **The panel closes with no motion.** It slides in but snaps shut. *Being addressed by voice-parity / slash-commands.* | Asymmetric. | Same slide on close (`Dock.tsx`). | polish | S |
| D3 | Setup questions | **Answered cards vanish without a transition.** | You lose track of where you were. | Collapse with a 150 ms height and fade. | polish | S |

### 3.6 Not testable here

- **Voice and push-to-talk:** there is no microphone in the test browser. *Being addressed by voice-parity.*
- **Slash commands:** *Being addressed by slash-commands.*
- **True frame rate:** the test browser was hidden, which throttles drawing to about 2 fps. The 3D numbers are therefore milliseconds of work per frame, which is unaffected, not frames per second.

---

## 4. Next to Linear, Figma, Vercel and Arc

- **Linear:** every action is instant and undoable, and the keyboard always works. Graph Builder's review grid is close. It needs the optimistic updates (S6), working shortcuts (F2) and Undo (F8).
- **Figma:** the canvas owns the screen and the chrome is thin. Here the 3D views fight a two- to three-row tab bar and a wrapping header (K1, K2), and they flash white (K8).
- **Vercel:** returning is instant (cached, compressed), and long jobs show steps with times. Here nothing is compressed or cached long-term (S1, S2), and long jobs show no estimate (S10, D4).
- **Arc:** small motions confirm where things went. Here the dock slides in but snaps shut, and answered cards vanish (D2, D3).

---

## 5. Fix plan

Four batches, each about one PR. Batches 1 and 2 touch different files and can run in parallel.

### Batch 1 — Quick wins (about 1–2 days)
S1, S2, F1, F2, F14, K1, K5, K8, C1, C6, C7, C8, C9, F12.
- `src/projectmodel/api/main.py`: compression; cache headers for `/assets` and `/fonts`.
- `web/index.html`: font preload.
- `web/src/shell/Shell.tsx`: Overview link memory.
- `web/src/state.tsx`: shortcuts.
- `web/src/memory/Consent.tsx`: remember "later"; placement.
- `web/src/pages/project/ProjectLayout.tsx` and `web/src/styles/components.css`: header layout; not-found state.
- `web/src/main.tsx`: 404 route.
- `web/src/ui.tsx`: iframe background and fade; "the the".
- `web/src/pages/setup/SetupBuilding.tsx`: copy fixes; dark map.
- `web/src/pages/project/Prov.tsx`, `Tree.tsx`, `Review.tsx`: file names instead of paths.
- `web/src/pages/project/Outputs.tsx`, `web/src/nav.ts`: labels, codes, names.
- `web/src/pages/project/Twin.tsx`: neutral empty tiles.

### Batch 2 — Project frame and loading speed (about 3–4 days)
K2, F3, K3, S3, S4, S5, S12, F16.
- `web/src/nav.ts`, `ProjectLayout.tsx`: grouped tabs; hide tabs that don't apply per project kind; prefetch on hover.
- `PointSchedule.tsx`, `Changes.tsx`, `Niagara.tsx`, `Graphics.tsx`: explained empty states.
- `Twin.tsx`, `src/projectmodel/app/digital_twin.html`: full-height view; remove the 1.1 s freeze; wheel behaviour.
- `web/src/dock/Dock.tsx` (button position only; coordinate with voice-parity / slash-commands).
- `web/src/main.tsx`, `web/vite.config.ts`, AG Grid module registration in `Review.tsx`, `DataTables.tsx`, `PointSchedule.tsx`: lazy routes, smaller bundle.
- `src/projectmodel/api/viewer3d.py`, `api/iolist.py`, `api/sequences.py`: per-revision caching.
- `Equipment.tsx`, `ui.tsx`: reserved viewer height.

### Batch 3 — One continuous flow from setup to project (about 1–2 weeks)
F4, F5, F6, F7, F8, S6, S10, S11, F9, F10, F11, D4.
- `web/src/pages/setup/SetupHome.tsx`, `src/projectmodel/api/setup.py`: continue instead of duplicate; progress in the list; Finish builds the schedule and deliverables.
- `src/projectmodel/intake/plan_ai.py`, `intake/steps.py`: parallel plan pages; progress and estimate events.
- `SetupBuilding.tsx`: one-click locate, side view follows the step, optimistic answers, estimates.
- `src/projectmodel/api/location.py`: fallback search.
- `Review.tsx`, `src/projectmodel/api/review.py`: one queue with setup, optimistic decisions, Undo.
- `Sequences.tsx`, `Equipment.tsx`: Simulate for setup projects.
- `Outputs.tsx`, `src/projectmodel/api/outputs.py`: per-file progress; open the result.

### Batch 4 — Polish and delight (about 1 week)
K4, S7, C2 (review part), C3, C4, C5, D1, D3, F13, F15, K6, K7, C10, F18.
- `src/projectmodel/app/equipment3d.html`, `plant3d.html`, `digital_twin.html`, `graph3d.html`, `sequences.html`, `intake_twin.html`: tokens, no debug text, label spacing, pixel-ratio cap, draw only on change, theme by message.
- `Review.tsx`, `Tree.tsx`, `Equipment.tsx`: names instead of IDs, `humanClass()`, equipment column, one confidence.
- `web/src/styles/components.css`, `ui.tsx`: skeletons, fades, card collapse.
- `web/src/shell/Shell.tsx`, new `web/src/pages/Settings.tsx`: settings page; account menu.
- `web/src/shell/Palette.tsx`: synonyms and actions.
- `SetupBuilding.tsx`: `.count` pills.
- `ProjectLayout.tsx`, `Shell.tsx`: accessible names, skip link.

Dock items (S8, S9, F17, D2, C2 citations) stay with **voice-parity / slash-commands**.

---

## 6. Real-task friction counts

| Task | Clicks | Waiting | Dead ends | Unclear words | Moments of doubt |
|---|---|---|---|---|---|---|
| **Create a building from the Troop D example**, all steps through Finish | about 17 | about 5 min:<ul><li>Plans 2 min 29 s</li><li>Submittal 39 s</li><li>Finish 58 s</li><li>Schedules under 27 s</li><li>Sequences about 20 s</li></ul>AI cost $1.37 | 0 | "answer key", "names paths", "(16)" vs "⑨" | <ul><li>Did starting create a copy? (F4)</li><li>Why are there still 787 items to review? (F5)</li></ul> |
| **Create a building from the MSU example** (up to Plans) | about 8 | about 1.5 min of plan reading ($0.11) | 1: "No place found" (F9) | "It looks for One sheet…" | Is the location wrong? |
| **Get through review** (Troop D) | 1 bulk action + per item | 60–160 ms per decision, plus refetches | Shortcuts stop after ticking a row (F2) | Raw IDs, paths, `Chilled_Water_Meter` | No Undo after "Accept every suggestion" (F8) |
| **Run a simulation** (Troop D) | 4: Equipment → unit → System test → run | about 1.2 s for scenarios on first visit | 1: Sequences has no Simulate (F7) | — | Where is Simulate? |
| **Export an output** (Troop D) | 2: Deliverables → Build all, then download | 18.5 s with no per-file progress | 0 (but Finish didn't build them, F6) | "Deliverables" vs "Outputs", "(D3, D8)", "W2" | Are the files built yet? |
| **Ask the agent to troubleshoot VAV12** | 2 | First tool step under 3 s, 12 s of silence, full answer 32.9 s ($0.40) | 0 | Raw citation IDs | Is it stuck? (S8) |
| **Alpha demo tour** | — | Twin freezes 1.1 s | 4 tabs (F3) | Red 0% tiles (C9) | Is the demo broken? |

---

## 7. Measured numbers

**Conditions**
- Local API (`uvicorn`, port 8093) on an M1 Mac at 2× pixel density.
- The test browser was hidden, so frame rate is shown as work per frame.
- Times are wall clock until network and page are quiet ("settle").

**First load**
- Cold: TTFB 106 ms, FCP 620 ms.
- Warm: FCP 280 ms, LCP 292 ms, CLS 0.004 (font swap).

**Transfer sizes, raw vs gzipped**

| Item | Raw | Gzipped |
|---|---|---|
| Main script | 988 KB | 291 KB |
| Grid chunk | 1,177 KB | 326 KB |
| `/review` | 558 KB | 16 KB |
| `/tree` | 330 KB | 14 KB |
| Roobert font | 121 KB (already compressed) | — |

**Route settle times, Alpha**

| Page | Settle | Notes |
|---|---|---|
| Location | 28 ms | |
| Plant | 594 ms | |
| Sequences | 796–1,416 ms | API 0.7–1.3 s cold, then 4 ms |
| Review | 1,197 ms | |
| Data | 1,351 ms | |
| Points | 2,179 ms | `iolist` 2.2 s cold, returns empty |
| Equipment, first visit | 2,556 ms | `equipment3d` 2.1 s cold, then 29 ms; CLS 0.11 |
| Twin | — | 1,058–1,155 ms long task on every visit |

**Route settle times, Troop D**

| Page | Settle | Notes |
|---|---|---|
| Plant | 628 ms | |
| Models | 730 ms | |
| Review | 961 ms | first grid row at 60 ms |
| Data | 1,078 ms | first grid row at 48 ms |
| Equipment | 1,235 ms | CLS 0.206 |
| System test scenarios | 1,190 ms cold | about 200 ms after |

**Interaction**
- Review filter typing: 6–17 ms per key.
- Grid scroll: 8–12 ms per frame.
- Review decision POST: 62 ms, plus 4 refetches.
- Setup answer POST: 118 ms, plus 5 refetches.
- Agent box: 9.5 ms median and 19 ms worst per key, with 3 messages.

**3D, work per frame (median / p90)**

| View | Median | p90 | Notes |
|---|---|---|---|
| Equipment | 5.8 ms | | |
| Troop D twin | 12.8 ms | 23 ms | |
| Plant | 23.5 ms | | 2668×1176 canvas |
| Alpha twin | 33.5 ms | 39 ms | |
| Graph 3D | 38 ms | 51 ms | frame load 503 ms; library from CDN in 184 ms |

**Agent**

| Request | First text | Full answer | Cost | Notes |
|---|---|---|---|---|
| Question on the Memory page | 6.2 s | 9.4 s | $0.096 | |
| Troop D troubleshoot | tool steps under 3 s | 32.9 s | $0.40 | about 12 s silent gap |
| Screen action | | 3.8 s | $0.24 | |

**Guided setup, Troop D**

| Step | Time | Calls | Cost | Facts | Questions |
|---|---|---|---|---|---|---|
| Plans | 2 min 29 s | sequential, about 48 s per page | $0.21 | 164 | 16 |
| Schedules | under 27 s | rules only | | 143 | 9 |
| Sequences | about 20 s | | | | 5 |
| Submittal | 39 s | 68 in parallel | $0.35 | 985 | 24 |
| BMS export | about 1 s | | | 916 | 8 |
| Finish | 58 s | | | | |

Total cost for Troop D: $1.37. After Finish:
- "As built" schedule: about 2 s.
- Build all deliverables: 18.5 s.

**MSU plans:** about 1.5 min, 3 calls, $0.11, 81 facts, 9 questions.

---

## 8. Fix status

The fixes follow §5, one pull request per batch. The Status column in §2 says which batch fixed each finding.

| Batch | Findings | Pull request |
|---|---|---|
| 1. Quick wins | S1, S2, F1, F2, F14, K1, K5, K8, C1, C6, C7, C8, C9, F12 | #97 |
| 2. Project frame and loading speed | K2, F3, K3, S3, S4, S5, S12, F16 | #99 |
| 3. One continuous flow from setup to project | F4, F5, F6, F7, F8, S6, S10, S11, F9, F10, F11, D4 | #100 |
| 4. Polish and delight | K4, S7, C2 (Review part), C3, C4, C5, D1, D3, F13, F15, K6, K7, C10, F18 | #101 |
| 5. The agent dock | S8, S9, F17, D2, C2 (citations) | #PRNUM |

**Batch 1, what changed**
- **Speed (S1, S2).** Answers over 1 KB are gzipped. Hashed scripts and styles are kept by the browser for a year; the font for a month, and it is preloaded. Main script on the wire: 1,035 KB → 305 KB. `/review`: 572 KB → 17 KB. `/tree`: 339 KB → 15 KB.
- **Broken things (F1, F2, F14, F12).** The Overview link remembers only Overview pages. A ticked row no longer stops A, R and F. "Ask me in a week" lasts a week, and the card sits inside the page area, clear of the agent. A bad link shows a "not found" page with a way back, and an unknown project says so in words.
- **Frame and look (K1, K5, K8).** The project's meta line shortens with "…" before it reaches the buttons. The street map is dimmed in dark mode. Every embedded view reads its theme from its address before it paints, and fades in on the panel colour.
- **Words (C1, C6, C7, C8, C9).** File names instead of machine paths. No plan codes ("D3, D8", "W2"), no "answer key", no raw kinds or skill slugs. Plurals, names in capitals put in normal case with their acronyms kept, no "the the". "Equipment" and "Documents" as tab names. Grey "—" instead of a red 0% when there is nothing to measure.

**Batch 2, what changed**
- **Tabs (K2).** A project's twenty pages sit in five groups (Building, Review, Engineering, Deliver, Knowledge): the groups, then the open group's pages, on one row at 1440 and two at 1280 with the agent open (it was two or three rows). A group opens on the page last used in it. The twin's eight number tiles are one strip. With the agent open, the twin's 3D view starts 312 px down at 1280 (was 485) and is 610 px tall at 1440 (was 428).
- **Dead ends (F3).** A page that can't work on a building stays in its group, greyed, with why in its hint. The page says why in plain words and where to go: "See it on" a building set up from its documents, or "Add a building from its documents". On Alpha: Point schedule and Changes.
- **The agent's button (K3).** It sits at the foot of the left rail, so it no longer covers the 3D views' zoom buttons or the setup's Continue links.
- **Loading (S3).** Each page's code loads when the page opens, as do the command palette, the PDF viewer and the agent's answer formatting. The grid registers only the parts it uses. Main script: 1,074 KB → 522 KB (321 KB → 167 KB on the wire); grid: 1,205 KB → 917 KB (337 KB → 258 KB).
- **The twin's freeze (S4).** The ground is painted from one noise tile instead of 260,000 separate dots, and the shaders compile before the first frame. The longest freeze on opening the twin: 1,121 ms → about 300 ms.
- **First visits (S5).** The knowledge model is loaded once per server, and while it starts, instead of on the first request that needs it. Pointing at a tab fetches its code and its first list. First visit after a restart: point schedule 4.15 s → 0.002 s, sequences 1.29 s → 0.51 s, equipment 0.107 s → 0.047 s.
- **The Equipment page's jumps (S12).** The project header keeps its height when its buttons arrive, and the model card's line is held while it loads. Layout shift on Alpha: 0.146 → 0.004.
- **The wheel (F16).** On the twin, the wheel scrolls the page until the view is clicked, or zooms while ⌘ or Ctrl is held. A short hint says so.

**Batch 3, what changed**
- **No look-alike copies (F4).** An example started before offers "Continue where you left off", and starting a new copy asks first. The setup list and Projects say how far each building got ("3 of 5 documents read · on the map"), and look-alike copies show the day they were started.
- **One review (F5).** A building made in the setup opens Review on "Needs a look": what the documents disagree on, or what is below 75% with nothing agreeing. A short note says the setup already settled the rest, which can be accepted later in one go.
- **Finish finishes (F6).** Finish now also builds the point schedule (as built when the submittal or BMS export was read, else an estimate) and every deliverable, and ends with a link to them. Crime Lab Demo: 0 → 12 deliverables built after Finish. An estimate asks the models, so Finish is longer for a building without a submittal or BMS export: its schedule took 2 min 20 s on a slow-model day (one call waited its full 120 s), about 40 s usually. The stage now says which model it asks.
- **Simulate (F7).** A setup building's Sequences page has "Simulate on AHU-1", which opens the unit's system test, its list of scenarios already open.
- **Undo and a count (F8).** Every decision's message has Undo, in Review and in the setup: accept, reject and fix are taken back as they were. "Accept all 34 suggestions" says the count and asks first.
- **Decisions at once (S6).** The row leaves the list as soon as it is decided, and comes back if the server says no. After a decision the page asks the server for one small thing (the project's counts) instead of five lists.
- **Plan pages together (S10).** The plan reader asks for every page at once instead of one after another. Troop D plans, measured the same day on a slow model: 4 min 34 s one after another → 2 min 29 s together (3 of the 4 pages back in 51 s; the slowest page sets the end). The review measured 2 min 29 s one after another on a faster day.
- **Build all, file by file (S11, D4).** It says which file it is on ("Building 3 of 5: Brick model with SHACL report"), with a bar and the time left, and when it ends the page scrolls to the first file built, outlined.
- **The place is found (F9, F10).** When the address finds nothing, the search widens: the building's name with its town, then the address without its first part, down to the town. MSU's own address now finds the campus. The search runs as soon as the step opens with an address, so the one click left is "This is the place".
- **The side follows the step (F11).** The map while locating, the stacked floors while plans are read, the sequences beside the sequences, the graph for the rest; a tab picked by hand stays until the next step.
- **Estimates and landing (D4).** A reading stage that takes a while shows a bar and "Page 2 of 4 read · about 40 s left", from the model's usual time per page in the call log. When the reading ends, the step shows the document with what was read, the side shows what it built, and the message offers "See the questions" when there are some.

**Batch 4, what changed**
- **The 3D views look like the app (K4).** Every viewer page uses 4 px corners, weights 400 and 500, no shadows or green glow, and the design's good and warning colours in dark and light. The "WebGPU · fps · quality" line shows only with `?debug`. Labels that would land on a unit's tag fade out, and unit tags that would land on each other stack: overlapping labels on Alpha's plant and equipment views 2 → 0. The plant's mode bar sits above its unit strip, and the System test card and the point drawer sit above the mode bar however tall it gets when it wraps.
- **Lighter frames (S7).** The views draw at most 1.5 pixels per screen pixel (it was 2 on a Retina screen): 44% fewer pixels per frame, for example the Graph 3D canvas 2668×1268 → 2001×951. The twin draws every third frame when nothing moves and nobody has touched it for 2 s: 60 → 20 frames a second when idle.
- **Names, not IDs (C2, C3, C4).** Review's links read "Waterside Chilled Water Plant feeds Airside AHU-2" instead of `unit:… hasPoint pt:…`, and their kind says "link". Classes read "Chilled water meter", not `Chilled_Water_Meter`, in Review, the point schedule, the tree, sketches, the agent's cards and the setup. Review has an Equipment column, so the ten "Volume" rows say which meter each belongs to. The agent's citations follow in batch 5.
- **One number (C5).** A setup question says the same confidence as its bar (it said the model's raw "99% sure" next to a 70% bar).
- **Settings (F13, C10).** A Settings page has the theme, whether your work is recorded, where each building's contractor format lives, and help. The account menu has Settings, the theme and help instead of "Open the Streamlit app".
- **Search with verbs (F15).** ⌘K finds pages by other words ("export" → point schedule, data tables, deliverables, Niagara) and has actions: Export the deliverables, Simulate a sequence, Troubleshoot a problem (fills in `/troubleshoot` for the agent), Add a new building, Settings.
- **Screen readers and keyboards (K7).** Tabs announce their name, with their hint as a description. Icon buttons and links say what they do and on which file. "Skip to the page" is the first thing the Tab key reaches.
- **Calm loading (D1, D3).** Tables, the tree and the 3D views show their shape in grey while they load, and a page fades in over 140 ms when it opens. An answered setup question folds away in 150 ms instead of vanishing.
- **Counts (K6).** Counts are the round blue pills everywhere, the setup steps included ("1 Floor plans 34"), not "(16)".
- **Theme without a reload (F18).** Changing the theme with a 3D view open (from the menu, the agent or its Undo) repaints the same view: no reload, the camera stays where it was.

**Batch 5, what changed**
- **Citations with names (C2).** The agent's chips read "Waterside Chilled Water Plant feeds Airside AHU-2", not `rel:unit:…|feeds|unit:…`. Points and units show their names and document pages their file and page, from the graph, with the finished answer, and kept with the conversation. While an answer streams, a chip shows its id made readable.
- **The agent never goes quiet (S8).** After 2.5 s with nothing new, a line under the answer says what it is doing and counts the seconds ("Thinking about what it found · 6 s", "Asking Claude Opus 5.5", "Checking the citations and rewriting"). In a real answer on Alpha the longest stretch with nothing changing was 2.6 s (it was about 12 s in the review).
- **Fast typing (S9).** Typing no longer redraws the answers above: 51 → 0 changes to them per key.
- **One picker, plain context (F17).** One picker for who answers and how long it thinks (it was two), also on Settings. The context chip shows the building's name, not its id. The dock says "Ask about Alpha" only on a building's pages. A conversation belongs to its building: opening another starts a new one, and the earlier one is in History.
- **The panel slides shut (D2)** in 160 ms, as it slides in.

## 9. Screenshots

All in [`docs/ux-review/`](ux-review/):

| File | Shows |
|---|---|
| `01-projects-dark-consent` | Projects with the consent prompt |
| `02-twin-dark-1440` | Alpha twin with red 0% tiles |
| `03-equipment-dark-1440` | Equipment 3D; agent button over controls |
| `04-plant-dark-1440` | Plant view with piled-up labels |
| `05-graph3d-dark-1440` | Graph 3D |
| `06-review-dark-1440` | Review grid |
| `07-points-alpha-deadend` | Point schedule raw error on Alpha |
| `08-setup-home-dark` | Add a building |
| `09-setup-plans-reading` | Plan reading log |
| `10-dock-answer-memory-page` | Agent answer |
| `11-setup-plans-built-floors` | Stacked-floors build view |
| `12-light-1280-consent-covers-dock` | Consent covering the agent box |
| `13-twin-light-1280-dock-header-collision` | Header collision with dock open |
| `14-twin-light-1280` | Twin below the tab rows |
| `15-finish-making-project` | "Making it a project" |
| `16-troopd-twin-dark-1440-header-collision` | Header collision at 1440 |
| `17-systest-playback-overlap` | System test playback; card over toolbar |
| `18-deliverables-built` | Deliverables after Build all |
| `19-dock-troubleshoot-raw-citations` | Raw citation IDs |
| `20-dock-screen-action-receipts-light` | Screen action receipts and Undo |
| `21-setup-msu-1280-dock-cramped` | Setup with dock open at 1280 |
| `22-msu-locate-no-place-found` | MSU locate dead end |
| `23-projects-after-troopd-duplicates` | Duplicate projects |
| `24-troopd-review-787-raw-ids` | 787 items with raw IDs |
| `25-troopd-floor-graphic` | Troop D floor graphic |
| `26-unknown-project-raw-json` | Raw JSON error |
