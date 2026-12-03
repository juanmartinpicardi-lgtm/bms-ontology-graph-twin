# Spec – Installation, commissioning and the field app v0.2

Status: draft for discussion, 3 Dec 2026 (v0.2 adds the layers, the three validations, metadata capture, the punch
list, automations and commissioning by exception). Nothing here is built. Vocabulary as in `CLAUDE.md` §2; new words are in §3.
Builds on the point schedule and I/O plan (D3), the system test (D5), the agent's actions and voice (D4), the digital
twin, the equipment library, change impact (D9) and the Outputs hub (D12).

## 1. The idea in one paragraph

Until now the graph says what the documents say. Every fact is a claim: "AHU-2 has a supply air temperature sensor,
wired to terminal UI3, and it feeds 14 boxes on Level 2". Installation and commissioning are where each claim meets
the building. A technician stands in front of the unit and the building answers yes or no.

So the field app is not a checklist app. It is **the review screen, carried into the building**. The office reviews
what a model proposed. The field reviews what the office confirmed. Each answer comes back with proof (a photo, a
reading, a spoken result, a live value), and the graph moves from *confirmed on paper* to **verified in the
building**. That verified graph is the first true as-built record the project has ever had, and it is the digital
twin's state layer that `CLAUDE.md` §7 and D11 have been waiting for.

Three things make it better than the tools technicians use today (paper sheets, spreadsheets, form apps):

1. **The graph writes the work.** Nobody authors checklists. The steps, their order, the expected values and the
   walking route come from the graph, the sequences and the equipment library, each with its citation.
2. **The technician talks and points; the app does the writing.** Hands stay on the equipment. The agent sees through
   the camera, knows this exact unit, and records results after reading them back.
3. **Every answer teaches.** A field result is a real answer key. It scores our readers against the building, not
   against a synthetic key, and it improves the library and the knowledge model for the next project.

## 2. Where it sits in the workflow

```
Build the graph → Review → Engineering → COMMISSIONING → Deliver
(documents)       (office)  (points,      install · check out ·    (as-built files,
                            sequences,    test · fix · hand over    the commissioning file)
                            I/O plan)
```

Commissioning has five stages. Each one answers one plain question about a unit:

| Stage | The question | Who answers | What the graph gains |
|---|---|---|---|
| **1. Install** | Is it there, is it the right model, in the right place, wired to the right terminals, powered and on the network? | Installer, with photos | The real asset (model, serial), its real place, the as-built wiring |
| **2. Check out** | Does each point tell the truth? (the sensor reads right, the command moves the right thing) | Technician, point by point | Every point verified, with its offset and its proof |
| **3. Test** | Does the unit do what its sequence says? | Technician, then the system itself | Every sequence step observed for real, with the settings as left |
| **4. Fix** | What is wrong, whose job is it, is it fixed? | Anyone on site; the engineer assigns | Issues on the unit, their causes, what fixed them |
| **5. Hand over** | Can the owner take the building? | Engineer and a witness | The signed commissioning file and the as-built outputs |

A unit moves through the stages on its own clock. A project is never "in stage 2": one floor can be handed over
while another is still being installed.

## 3. New words

| Term | Meaning | In this repo |
|---|---|---|
| **Verified** | A confirmed fact that the building has agreed with, with proof. One level above confirmed | Twin state, derived from field events. Not a new `status` value (§8.2) |
| **Work item** | One thing to do on one unit, point or system: an install check, a point checkout, a test, a fix | `work_items` |
| **Step** | One action inside a work item: what to do, what to expect and where that comes from, how to prove it | Inside the work item |
| **Field event** | One thing that happened on site: a result, a photo, a note, a scan. Never edited, only added | `field_events` |
| **Proof** | What backs a result: a tick, a spoken value, a photo, a live value. They are not equally strong (§8.3) | `evidence` |
| **Issue** | Something wrong, on a unit, with an owner and a state | `issues` |
| **Field app** | The phone app. The same app is shown inside the Commissioning tab | `/field` |

## 4. The screen: the project on one side, the phone on the other

A new tab group **Commissioning** sits after Engineering and before Deliver. On every page of the group the screen
is split the same way: the project on the left, the phone on the right. The phone is not a picture of the app. It
is the field app itself, running in a phone-sized frame, so the two can never drift apart.

```
┌ Troop D ▾   Building  Review  Engineering  [Commissioning]  Deliver  Knowledge        Verified 41% ▾ ┐
│  Plan · Live · Checkout · Tests · Punch list · Quality · Handover                                    │
├───────────────────────────────────────────────────────────────────────┬──────────────────────────────┤
│                                                                       │  Phone: Ana R. ▾   ● live    │
│   THE PROJECT                                                         │  ┌────────────────────────┐  │
│   the twin, coloured by stage:                                        │  │ VAV 2-14 · Room 214    │  │
│     grey   not started        blue   installed                        │  │ Step 3 of 7            │  │
│     amber  being checked      green  verified                         │  │ Warm the room sensor   │  │
│     red    has an open issue                                          │  │ with your hand.        │  │
│                                                                       │  │ Expect: zone temp      │  │
│   the unit on the phone is lit here; Ana's dot is in Room 214;        │  │ rises.  ▸ sheet M-601  │  │
│   her results land on the twin as she works                           │  │                        │  │
│                                                                       │  │  [ Pass ]   [ Fail ]   │  │
│   (or, per page: the plan, the checkout grid, the tests, the issues)  │  │        ◉ Talk          │  │
│                                                                       │  └────────────────────────┘  │
└───────────────────────────────────────────────────────────────────────┴──────────────────────────────┘
```

The phone panel uses the slot the source panel already uses (`proj-body with-source`): the page shrinks, it is never
covered. It folds away from a tab on the edge, like the twin's side panels.

### 4.1 Three modes of the phone panel

| Mode | What the phone shows | Used for |
|---|---|---|
| **Preview** | The app as a technician will see it for the unit selected on the left. Results are not saved | The engineer checks a work package before sending it. Also the demo |
| **Follow** | A technician's phone, live: the same unit, the same step, their results as they arrive | Supervising, helping, the daily review |
| **Call** | Follow, plus the technician's camera and voice | The technician asked for help (§6.4) |

Follow mirrors *state*, not pixels: which unit, which step, which result. It is light, works on a weak signal and
needs no screen recording. Only a call sends video.

### 4.2 The two sides are one selection

- Select a unit on the left and the phone opens that unit. Tap a unit on the phone and the twin flies to it.
- A result on the phone colours the unit on the twin within about a second (server-sent events, as the agent's
  stream does today).
- The engineer fixes a fact on the left (a wrong terminal, a renamed point) and the step on the phone updates, with
  a short line: "Changed by Juan, 10:42: terminal UI3 → UI4".
- The agent dock stays where it is. It knows both sides: "what is Ana stuck on?" is a valid question.

### 4.3 Layers: the whole project beside the phone

The left side is not one view. It is every view the project already has, as **layers** of one workspace, each
showing the commissioning state and each tied to what the phone is doing. Nothing is rebuilt: the layers are the
existing pages, shown inside the Commissioning frame.

| Layer | What it adds during commissioning |
|---|---|
| **Twin** (3D building) | Units coloured by stage, people's dots, punch items as pins |
| **Floor plan** | The same on the drawn sheet, with the walking route and the rooms not yet covered |
| **Graph** | What feeds what, coloured by stage: why an item is blocked is visible as a chain |
| **Unit drawing** (3D, part by part) | The point of the current step lit where it physically sits |
| **Wiring** | The controller's terminals from the I/O plan, the wire of the current step lit, the photo beside it |
| **Sequence** | The sequence in Simulate, with the step under test marked: expected beside observed |
| **Documents** | The cited page of the current step: the schedule row, the manual page, the sequence sentence |
| **Points** | The point schedule with its field columns |
| **Timeline** | Every field event of the selection, newest first, with its proof |

How they behave:

- **Follow the step** (on by default in Follow and Call modes). The left side shows the layer that fits the step on
  the phone: a wiring step opens Wiring, a test step opens Sequence, "find the unit" opens the Floor plan. The
  engineer sees what the technician needs before being asked.
- **Two layers side by side** when the screen allows: the twin and the document, the wiring and the photo.
- **One selection across all layers.** Picking a unit in any layer picks it in every layer and on the phone.
- **Send to phone.** Any page, part or drawing on the left can be pushed to the technician's screen in one click.
- Every layer is reachable by voice and by the agent, as every page is today.

### 4.4 The seven pages (the left side)

| Page | What it shows | Main actions |
|---|---|---|
| **Plan** | The work packages: what is ready, what is blocked and why, who has what, labels to print | Build the package, assign, send to phones, print labels |
| **Live** | The twin coloured by stage, people's positions, results arriving, a feed of events | Follow a phone, take a call, jump to a unit |
| **Checkout** | The point schedule with field columns: installed, wired, checked, proof, by whom, when | Filter, open the proof, accept field changes in bulk |
| **Tests** | Each sequence step: what the simulation expected, what the building did | Compare, re-run, open the trend or the photo |
| **Punch list** | Everything wrong, on the plan and as a list, by trade, age and what it blocks (§6.8) | Assign, link a cause, close with proof |
| **Quality** | The three validations: physical, spatial, behavioural, each with a score and its failures (§8.6) | Open a failure, turn it into a punch item or a proposal |
| **Handover** | What is missing before each system can be signed, and the files | Sign, build the commissioning file and the as-built outputs |

## 5. From the project to the phone: the work package

### 5.1 Built by rules, from what the graph already holds

Nobody writes a checklist. One command builds the package, and each step keeps the source it came from.

| Steps for | Come from | Example step |
|---|---|---|
| Install checks | The unit's template, its library entry (installation manual, wiring diagram), the plan (room) | "Photograph the nameplate. Expect: Trane, model TUV-0810 ▸ schedule M-501" |
| Wiring checks | The I/O plan: controller, terminal, cable (`iolist/plan.py`) | "Supply air temp lands on UI3 of AHU01-C ▸ I/O plan row 41" |
| Point checkout | The point's class, by rule: one procedure per kind of point (`knowledge_model/checkout.yaml`, new) | "Command the damper to 100%. Expect: airflow rises above 800 cfm" |
| Functional tests | The system test's scenarios (`systest/`), which already cite the sequence sentence | "Raise the zone setpoint 4°F. Expect: reheat valve opens within 2 minutes ▸ sequence §3.2" |
| Safety steps | Rules per class (a fan, a boiler, anything electrical) | "Confirm the disconnect is locked out before opening the panel" |

The system test already holds *expected* (the cited sequence) against *observed* (the simulation). In the field the
same scenario runs with **observed = the building**. The simulation is the rehearsal; the building is the show.

A model writes a step only where no rule covers the unit (an odd one-off). That step is marked `llm`, carries a
confidence, and waits for the engineer in the Plan page before any phone gets it.

### 5.2 The graph orders the work

A box cannot be tested before its air handler runs. The graph already knows this (`feeds`, `hasPart`, the network
trunks of the I/O plan). So each work item has a **readiness**, computed, never typed:

```
installed → powered → on the network → points checked → the unit that feeds it is running → ready to test
```

- **Ready today** is the phone's home screen. Blocked items say why in one line and whose move it is: "VAV 2-14 is
  waiting for power. Electrician."
- When an upstream item passes, the items below it turn ready on every phone.
- Within what is ready, the app orders by **walking route**: by floor, then by rooms along the corridor, from the
  plan. One trip up the ladder per ceiling tile, not three.

### 5.3 Sending and offline

- A package is cut per person and per day or area. The phone downloads everything it needs: steps, expected values,
  the floor plans, the unit's drawing, the cited manual pages. Plant rooms and basements have no signal, so **every
  step works offline**.
- Results are stored on the phone first and sent when there is signal. Each carries its own id, so a result sent
  twice counts once. The server is the single order of events.
- Two people on one unit: both results are kept. If they disagree, that is an issue for the engineer, not a silent
  overwrite.
- If the graph changes while a phone is away (a new revision, a fix), the phone gets the change at the next sync and
  shows what changed. A result recorded against an old step is kept and marked "against revision 7".

### 5.4 Commissioning by exception

People should touch only what the system cannot prove by itself. Every work item is put in one of three lanes, by
rule (`knowledge_model/commissioning_policy.yaml`, set per project on the Plan page):

| Lane | What goes in it | What a person does |
|---|---|---|
| **Proven by the system** | Checks the data already settles: the device answered on the network with the planned model; a live value sits in range; a self-run test passed | Nothing. The proof is recorded with the system as its source, and can be opened |
| **Sampled** | Repeats of a typical that has already passed in full (138 identical boxes) | The first of each kind gets the full procedure. The others get a short one. A share is re-done in full, picked at random |
| **Exception** | Anything that failed, mismatched or could not be read; low-confidence facts; the first unit of each kind; every safety point | The full procedure, by a person, with strong proof |

- **The sample tightens by itself.** One failure in a batch puts the rest of that batch back to the full procedure.
- **Safety is never sampled** (freeze protection, smoke control, anything the policy names).
- **Today is the exception list.** The phone's home screen leads with what needs a person; the Live page shows
  "312 proven, 41 sampled, 9 exceptions" instead of 362 rows to read.
- **It works before the station is connected.** Without live values nothing is "proven by the system" except what
  photos and scans settle, but the typical-and-sample lane already removes most repeat work.
- **The file says what was done.** The commissioning file states, per unit, which lane it took. Some owners require
  every unit tested in full; the policy then says 100% and the lanes only order the work.

### 5.5 Automations

Rules that turn an event into the next piece of work. They create work, proposals and in-app notices. They never
change the graph, close a punch item or command equipment by themselves.

| When | Then |
|---|---|
| An upstream item passes | The items it was blocking turn ready on the phones that hold them |
| A step fails | A punch item is opened, filled in (unit, step, expected, observed, proof), and routed to a trade by rule |
| A punch item is marked fixed | The step that failed is put back on the finder's list as a re-test |
| The same failure appears on three units of one kind | One batch alert: "check all 138", with the sample tightened (§5.4) |
| A field change is accepted | The as-built revision is cut, change impact lists the outputs to rebuild, they are marked stale |
| A new document revision touches a verified fact | The fact loses its verified mark and a re-check item is created |
| A device answers on the network that is in no plan | A proposal to add it, with what it reported |
| A photo cannot be read | The technician is asked to retake it, on the spot, before leaving the unit |
| An item is blocked for more than two days | Its owner and the engineer are told, with what it holds up |
| Every step of a system is verified and its punch items closed | The system shows "ready to sign" and its file is drafted |
| Every night | The three validations run (§8.6), the day is summarised, and self-run tests run when a station is connected |

Automations are listed and switched on the Plan page. Each run is a field event, so "why did this item appear?"
always has an answer.

### 5.6 Labels

The package also prints **labels**: one QR code per unit and per controller, made from the graph (an output on the
Outputs hub). Stuck on at installation, they are how the phone knows what it is looking at, and where it is, for the
rest of the building's life.

## 6. The field app

### 6.1 Principles

1. **One thumb, one glance.** Big targets (56 px and up), one next step on screen, never a form.
2. **Hands busy, eyes busy.** Everything a tap does, voice does. This is the voice parity rule the app already
   follows (`docs/voice-and-actions.md`), carried to the phone.
3. **Proof, not ticks.** A photo or a value beats a tick. The app asks for the lightest proof that is strong enough.
4. **Never lose work.** Offline first. A captured result survives a dead battery.
5. **It knows where you are and what you are looking at.** No searching through lists of 138 identical boxes.
6. **Same design language.** Dark first, one accent, flat panels, 4 px corners. A high-contrast light mode for
   sunlight on a roof.

### 6.2 The five places in the app

| Place | What it is |
|---|---|
| **Today** | What is ready for me, in walking order. What is blocked and why. What changed since yesterday |
| **Map** | The floor plan and the 3D twin, my position, units coloured by stage. Tap a unit to open it |
| **Scan** (centre button) | Point the camera at a label or a nameplate. The unit opens |
| **Punch list** | Mine, and the items near me |
| **Talk** (always on screen) | Hold for a voice note or a command. Tap twice for a hands-free call with the agent |

### 6.3 A unit on the phone

The top says what it is in words a new hire understands: "VAV box 2-14. Serves Room 214. Fed by AHU-2. Controller
VAV-2-14-C on trunk MSTP-1." Then one big card: **the next step**. Below, five tabs:

- **Steps**: all of them, with results.
- **Points**: each point, its expected range, its value when the station is connected (§6.6).
- **Wiring**: the terminal table from the I/O plan, and the wiring diagram at the right page.
- **Drawing**: the unit in 3D, part by part, with the point pinned where it physically sits (the viewer that exists).
  "Where is the discharge air sensor?" is answered by a picture.
- **History**: everything that ever happened to this unit, by whom, with the proof.

Every step has the same four parts:

| Part | Example |
|---|---|
| What to do | "Warm the room sensor with your hand." |
| What to expect, and why | "Zone temperature rises by 2°F or more. ▸ sequence §3.1, sheet M-601" |
| How to prove it | Tick · say or type a value · photo · live value |
| Result | Pass · Fail (opens an issue, already filled in) · Can't do now (asks why) |

### 6.4 Capture: photo, voice, call

**Photo.** A model reads the photo and compares it with the graph. The technician sees the answer in seconds.

| Photo of | The app reads | Then |
|---|---|---|
| Nameplate | Make, model, serial, voltage, date | Match: the unit is verified as the scheduled model. Mismatch: "The schedule says TUV-0810, this is TUV-0610. Report it?" |
| Controller terminals | Which terminals have wires, the wire labels | Compared with the I/O plan. A wire on the wrong terminal is shown on the photo |
| A meter or a gauge | The value | Filled in as the reading |
| The installed unit | Is it the right kind of thing, is something obviously missing (a sensor, an actuator) | A hint, never a verdict |
| Anything else | Kept as proof on the step | |

Every reading from a photo is `method: llm` with a confidence. The technician confirms it with one tap or one word,
which makes it `human`. A model never verifies a fact alone.

**Voice note.** Hold Talk and speak: "The actuator on this box is mounted upside down, the linkage is binding."
The app turns it into the right thing: a result on the current step, an issue, or a note on the unit. It reads back
what it understood. It works offline as a recording and is written out at the next sync.

**Hands-free call with the agent.** The technician is on a ladder with a meter in one hand.

- The agent hears, speaks, and sees through the camera (Gemini Live, as in the dock's call mode, plus video).
- It already knows the unit, the step, the wiring, the sequence, the manual and what the last technician found. It
  answers from the project's own documents, never from how such units usually work, and says its source.
- It records by voice: "Supply air reads fifty-five point two." → "55.2°F on supply air, within range. Pass?" →
  "Yes." The write gate that exists today applies: nothing is written without a clear yes.
- It reasons with the expert model when needed (`ask_expert` to Claude Opus 5.5): "The box won't hit its airflow."
  → it runs `/troubleshoot` on this unit and walks through the likely causes in order, using the graph: is AHU-2
  running, is the duct static at setpoint, is the damper stroke reversed.
- It speaks the technician's language and writes the record in the project's language.

**Call a person.** One tap asks for a colleague. The engineer's Commissioning tab rings; the phone panel switches to
Call mode with the technician's camera, and the unit is already open on the left. The engineer can draw on the
picture ("this terminal") and can push a document page or a 3D part to the phone. The agent listens and writes the
summary and the results. Nobody types after the call.

### 6.5 Knowing where the technician is

GPS does not work indoors, and we say so. Three levels, built in this order:

| Level | How | Good for |
|---|---|---|
| 1. **Scan** | The last label or room tag scanned puts the dot in that room on the plan | Everything in this spec |
| 2. **Pick** | Tap the room on the plan, or say "I'm in 214" | No label yet (installation day) |
| 3. **Camera tracking** | The phone tracks its own movement from two scanned labels; later, arrows drawn over the camera picture to the unit above the ceiling | Finding hidden units. Needs a native app (§10) |

What position gives, from level 1 on:

- "Near me": the units within reach, the open issues in this room.
- The route to the next item.
- **The real position of each unit.** The plan says where a box was drawn. The scan says where it is. The twin moves
  the unit to its true room, and the difference is a field change like any other.
- Proof of presence: a result recorded far from the unit, or twenty points passed in a minute, is flagged for a
  second look. It is the field's version of the 5% blind spot check.

### 6.6 When the station is connected: the building answers by itself

The first releases work **witnessed**: the technician reads a value and reports it. Once a live connection to the
station exists (the Niagara connector, a later phase in `CLAUDE.md` §7), the same steps get much faster:

- **Live values on the step.** The value is read from the controller. Proof is the strongest kind.
- **The wiggle test.** "Warm the sensor." The app watches every point on the trunk and sees which one moves. That
  proves the sensor, its wire, its terminal and its point name in one gesture, and it catches two swapped sensors,
  the most common wiring fault, which a tick never does.
- **Commands.** "Open the damper" is sent from the phone. This is a write to the building, so `CLAUDE.md` §8
  applies in full: the app shows what it will send, the technician confirms, the override is released by itself
  after a set time, and every command is logged. Never on the app's own initiative.
- **Tests that run themselves.** With the technician's go-ahead, the functional tests of 138 boxes run through the
  station one after another. People walk only to the failures.

### 6.7 The project's assets on the phone, shaped for the job

The technician has the same twin, graph, documents and sequences as the office, but never as a tool to learn. Each
is turned into the answer to a question asked on site.

| The question on site | The office asset behind it | How the phone shows it |
|---|---|---|
| "Where is it?" | Twin and floor plans | The plan with my dot, the route, and the unit lit. 3D only when height matters (above which ceiling tile) |
| "Where on the unit is this sensor?" | The unit's 3D drawing | One part at a time, the point pinned, one sentence under it |
| "What is it connected to?" | The graph | No node diagram. A chain in words to walk by tapping: "Fed by AHU-2 ← chilled water from CH-1". Each link shows its state |
| "Why can't I test it?" | The graph and readiness | The one upstream item that blocks it, and whose it is |
| "Which terminal?" | The I/O plan | The controller's terminal strip drawn as it looks, this wire lit |
| "What should happen?" | The sequence and the system test | The steps in plain words; play the simulation of this unit |
| "What does the manual say?" | Documents and the equipment library | The one cited page, opened at the sentence. The whole document is one tap further |
| "Has this gone wrong before?" | Notes, tribal knowledge, the library's Fixes | "What the last person found", and the usual faults of this model |
| Anything else | All of it | Ask the agent, by voice |

The rule: the phone shows the one page, part or link the current step needs. The full view is always one tap away
and never the starting point.

### 6.8 The punch list

One list of everything wrong, shared by the office and the field. It replaces the spreadsheet a site keeps today.

- **Raised in one gesture.** A failed step opens an item already filled in. Anything else: hold Talk and say it, or
  take a photo. The agent writes the words, picks the unit from where the technician stands, and reads it back.
- **What an item holds.** The unit and the room (a pin on the plan), what was expected and what was found, the
  proof, a kind (missing, wrong model, wiring, mounting, programming, design, damage), the trade that owns it, how
  severe, and **what it blocks**.
- **A likely cause.** The agent suggests one from the graph and from the library's faults for that model, marked as
  a suggestion.
- **States.** Open → assigned → fixed → re-tested → closed. "Fixed" is the trade's claim. Only a passed re-test of
  the step that failed, with proof, closes an item (§5.5).
- **Sorted by what it holds up.** An item blocking 14 boxes comes before a missing label.
- **For every trade.** A person from another trade sees only their own items, on a phone, with the pin and the
  photo, and can mark them fixed with a photo. Their copy is also a PDF and a CSV for the general contractor.
- **Feeds handover.** A system cannot be signed with an open blocking item. Items accepted as they are need a named
  person and a reason, and are listed in the commissioning file.

## 7. One day, end to end

1. **Evening, office.** The engineer opens Plan. Level 2 is ready: 14 boxes, AHU-2. Three boxes are blocked: no
   power. She previews a box on the phone panel, sends the package to Ana, and the electrician gets the three power
   items.
2. **07:30, site.** Ana opens Today: "14 boxes on Level 2, start with AHU-2. About 5 hours."
3. **AHU-2.** She scans the label. The nameplate photo matches the schedule. The terminal photo shows the mixed air
   sensor on UI5; the plan says UI4. The app marks it on the photo. She says "report it". An issue goes to the
   engineer; the test waits for an answer.
4. **Office, two minutes later.** The engineer sees the issue on Live with the photo. UI5 is fine: she accepts the
   field change. The I/O plan becomes as-built, the Niagara package is marked to rebuild, and Ana's step turns green.
5. **Room 214.** Ana is on a ladder and starts a call. The agent takes her through the box's seven steps by voice.
   She never touches the phone. The box will not reach its airflow. The agent checks the graph: AHU-2 is running,
   static is fine, so it asks her to look at the damper. The actuator is mounted reversed. She says so; the issue
   is written, with the picture from the call that she asked it to keep.
6. **16:00.** The agent writes the day: 11 boxes verified, 2 issues open, 1 blocked. The twin shows a green floor
   with two red dots.
7. **Handover.** Each system shows what is missing before it can be signed. When nothing is, the engineer and the
   owner's witness sign on the phone, and the commissioning file is built: every step, its result, its proof, its
   source.

## 8. What comes back, and how it enriches the graph

### 8.1 Field act → what it writes

| In the field | Written | Feeds |
|---|---|---|
| Nameplate read and confirmed | The asset on the unit: model, serial, date, voltage. A mismatch becomes an edit proposal | Equipment library (nameplate is already in its evidence order), controllers to order, warranty |
| Label scanned in a room | The unit's real location | The twin, the route, the next person who must find it |
| Terminal checked | The I/O plan row verified, or changed | The as-built I/O plan and wiring list |
| Point checked out | The point verified; its offset or calibration; its proof | The point schedule, the binding to the station |
| Test step passed or failed | The observed value beside the expected one; settings as left | The commissioning file; the sequence as it really runs |
| Issue raised, fixed | The issue on the unit, its cause, its fix, how long it took | The punch list; the library's Fixes tab (handbook backlog 4) |
| Voice note | A note on the unit (`notes`, source `field`), after a person ticks it | Tribal knowledge, with the existing capture flow |
| Something not on any document (an extra sensor, a missing unit) | An edit proposal: add, remove, move | Review, then change impact (D9) |
| Sign-off | Who signed what, when, on which revision | Handover |

### 8.2 The rules of trust

- **Field events are added, never edited.** The state of a unit is computed by replaying its events. The log is the
  commissioning record, and it is the event log D11 needs: "any issues on Level 2 since yesterday?" becomes a
  question the agent can answer with citations.
- **Verified is twin state, not a graph status.** `status` stays `proposed | confirmed | rejected`, and `method`
  stays `parsed | rule | llm | human`. A fact is verified when a field event with strong enough proof agrees with
  it. If the fact later changes (a new revision), it is no longer verified, by construction. This keeps the graph's
  tables and every existing test as they are.
- **A field result that agrees writes at once.** It only adds proof.
- **A field result that disagrees is a proposal.** It goes through `proposals.py` exactly as an agent's edit does:
  it waits in Review (and on the Live page) for the engineer, with the photo beside it. When accepted it is applied
  as `method: human`, with the technician, the proof and the event kept in the fact's source. The project gets an
  **as-built revision**, and change impact says which outputs to rebuild.
- **Adding is lighter than changing.** A serial number, a photo, a location: applied at once. A different model, a
  different terminal, a missing unit: the engineer decides.
- **Models propose.** A photo reading or a transcript is `llm` until a person says yes. Every model call is logged
  with its cost, as now.

### 8.3 Proof has a strength

| Proof | Strength | Enough for |
|---|---|---|
| Tick | 1 | "The label is on" |
| Spoken or typed value, read back | 2 | Most point checkouts |
| Photo, read and confirmed | 3 | Nameplates, wiring, anything a dispute may turn on |
| Live value from the controller | 4 | Any point; required for safety points when the station is connected |

Each kind of step states the least proof it accepts (`checkout.yaml`). A freeze protection switch is not verified by
a tick.

### 8.4 What the knowledge model learns

This is the part that compounds across projects.

- **Real answer keys.** Every verified or corrected fact is a label from the building. Reader accuracy and the
  calibration of confidences can be scored against it. It is the fix for "synthetic keys flatter" (handbook §6), and
  it answers the open decision about past projects with answer keys (handbook §4.6): each new project becomes one.
- **Which checks find faults.** Steps that never fail can be sampled; steps that fail often move earlier.
- **The library, per model.** Typical faults, typical fixes, real install and checkout time for this model. The
  estimate for the next project stops being a guess.
- **Rules from repeated corrections.** "On this contractor's boxes the damper feedback is never wired": after the
  third time, the curator proposes a rule, as it already does for review fixes.
- **Better steps.** A step that technicians often answer with "can't do" or a question is flagged for rewording.

### 8.5 Metadata capture is part of the step, never a step of its own

Nobody fills in the graph. The graph is filled in **because the work was done**. Every kind of step declares, in
`checkout.yaml`, what it captures, and the app takes it from the proof.

| The technician does this anyway | Captured without asking |
|---|---|
| Scans the label | Which unit, which room, when, who, how the place was known |
| Photographs the nameplate | Make, model, serial, voltage, capacity, date of manufacture; the photo as the asset's picture |
| Photographs the controller | Controller model, address switches, firmware label, which terminals are used, wire labels |
| Powers the controller on (station connected) | Device id, network address, firmware, the objects it exposes, matched to the planned points |
| Checks a point | The reading, the reference reading, the offset applied, the range seen |
| Runs a test | Setpoints and timings as left, how long each response took |
| Says something out loud | A note on the unit; a punch item; a naming habit of this site |
| Closes a punch item | The cause and the fix, for this model |
| Signs | Who accepted what, on which revision; the start of the warranty |

Rules:

- **A step never asks for a value only to store it.** If the graph wants a fact, a step that needs doing anyway
  must be able to yield it. Otherwise the fact is not asked for.
- **Read first, ask last.** A value comes from the station, then from a photo, then from speech. A typed field is
  the last resort.
- **Each captured fact is a normal fact:** a source (the event and its proof), a method, a confidence, a status. A
  model's reading is `llm` until the technician's yes; the rules of §8.2 decide whether it writes at once or waits.
- **What is still missing is shown, not chased.** The Quality page lists the facts no step has yielded yet (a
  serial with no photo), and the next person at that unit gets the one extra photo added to a step they do anyway.

### 8.6 Three validations

Three questions are asked of the whole project, by rules, every night and on demand. Each has a score, a list of
failures, and each failure becomes a punch item or a proposal. Together they are the gate for handover. They sit in
the project header beside the completeness scores (`completeness.py`), and on the Quality page.

**Physical: does every planned device exist, and does it match?**

| Check | Passes when |
|---|---|
| Planned → found | Every unit, controller, sensor and actuator in the graph has been seen: a scan, a photo, or an answer on the network |
| It matches | Model, voltage and size on the nameplate equal the schedule; controller model equals the I/O plan; address and firmware as planned |
| Found → planned | Nothing answers on the network or carries a label that the graph does not know |
| Wired as planned | Every wired point is on the terminal the I/O plan says, or the plan was changed to match |
| Counted | Quantities per kind equal the order list (controllers to order) |

**Spatial: does every asset map to a real space?**

| Check | Passes when |
|---|---|
| Every asset has a place | Each unit has a floor and a room that exist on the plans |
| The place is the real one | Where it was scanned equals where it was drawn, or the difference was accepted |
| Every space is served | Each room that should be conditioned has a unit serving it and a sensor in it |
| Sensors are where they sense | A room sensor's room is the room its unit serves |
| Nothing is in two places or none | No unit scanned in two rooms; no label with no unit |

**Behavioural: do the sequences and the alarm paths resolve in the live graph?**

| Check | Passes when |
|---|---|
| The sequence resolves | Every input and output a sequence names is a point that exists on that unit, is verified, and is bound to the station |
| The chain resolves | Everything the sequence depends on upstream (`feeds`, interlocks: the plant that must run, the fan that must prove) exists and is verified |
| The settings are there | Each setpoint and timing the sequence states has an as-left value in range |
| The alarm path resolves | For each alarm a sequence names: a source point → its condition → a priority → a route → someone or some screen that receives it → a graphic that shows it. No link missing |
| It was seen to work | The test steps for that sequence and the alarm's end-to-end test passed: simulated first, on the building when connected |

Notes:

- These reuse what exists: the system test already walks each sequence against the graph, and `niagara/checks.py`
  already checks a station against the plan. The validations run the same rules against the **verified** graph.
- Alarm priorities, routes and recipients are not in the graph today. They become nodes and links (who receives
  what), read from the specification where it says so and confirmed on the Plan page.
- A validation never passes on a simulated result. The Quality page shows "simulated" and "on the building" as two
  separate scores.

## 9. Data and architecture

```
Graph + I/O plan + sequences + library
        │  rules (checkout.yaml, templates, systest scenarios)
        ▼
   work_items ──▶ package ──▶ phone (offline store) ──▶ field_events + evidence
        ▲                                                   │
        │                              agree: verified state│  disagree: edit_proposals → Review
        └──────── readiness, twin colours, reports ◀────────┘
```

New tables, beside the existing ones:

| Table | One row is | Key fields |
|---|---|---|
| `work_items` | One thing to do | project, kind (install, checkout, test, fix), target node or edge, steps, depends on, least proof, assignee, built at revision |
| `field_events` | One thing that happened | id made on the phone, project, work item, step, target, result, value, person, device time, received time, place (floor, room, how known), via (tap, voice, photo, live, call) |
| `evidence` | One proof | event, kind, file in Cloud Storage (`field/`), checksum, what a model read from it and the `llm_calls` id |
| `issues` | One problem | target, words, kind, owner (trade), state, cause, fix, the events that opened and closed it |
| `signoffs` | One signature | scope (unit, system, floor), person, role, revision, time |

New code, in the repo's shape:

- `src/projectmodel/field/`: `package.py` (rules → work items), `readiness.py`, `events.py` (append, replay, state),
  `photo.py` (the readers), `report.py`, `simulator.py` (§11).
- `api/field.py`: the package for a phone, event upload (idempotent), the live stream, the call set-up.
- `knowledge_model/checkout.yaml`: one procedure and one least proof per class of point and per template.
- `web/src/field/`: the field app. `web/src/pages/project/Commissioning*.tsx`: the seven pages, the layers and the phone panel.
- New AI jobs in `ai/jobs.py`, each with its measured accuracy and the 85% floor: `nameplate_read`, `wiring_read`,
  `gauge_read`, `field_note` (speech to a result, an issue or a note), `step_author`, `day_summary`.
- Reused as they are: `proposals.py`, `journal.py` (consent applies to technicians too), `notes.py` (new source
  `field`), the agent's tools and write gate, the viewers and their commands, `changes/impact.py`, the Outputs hub.

Adapters stay thin: the phone only captures. Everything it captures is judged on the server by the same rules and
the same knowledge model as every other source.

## 10. How the phone app is built

**Recommendation: a web app that installs on the phone, first.** The field app is part of the React app, served at
`/field` by the same Cloud Run service, with the same login and the same design tokens.

Why:

- The camera, the microphone, QR scanning, offline storage and installing to the home screen all work in a phone's
  browser today.
- The Commissioning tab can show the real app in the phone panel, with no second codebase.
- No app store, no review delay; every push to `main` reaches the phones.

Later, the same app is wrapped as a native app (Capacitor) for the three things a browser cannot do well: camera
tracking with arrows over the picture (§6.5 level 3), tapping NFC tags, and uploading in the background. That is one
package, not a rewrite.

What is kept: photos and the pictures a person asks to keep from a call. Audio and call video are not kept, only
their transcripts, as the app already does for voice.

## 11. Proving it without a building

We have no building to commission yet, and this repo measures everything. So the first packages run against a
**simulated building**, labelled as simulated on every screen, as the system test is.

- `field/simulator.py` plays a technician and a building: it answers each step from the system test's simulation.
- It **plants faults** that we know, as an answer key: two sensors swapped, an actuator reversed, a wrong model, a
  wire on the wrong terminal, a unit missing, a unit in the wrong room.
- The score, printed by one command like the other jobs:

| Measure | Target |
|---|---|
| Planted faults found by the package's steps | ≥ 85%, aiming for 100% |
| Issues raised that are not faults | < 5% |
| Steps with a citation | 100% |
| Events lost or doubled after an offline sync test | 0 |
| Taps per point checked (median) | ≤ 2 |
| Share of a unit's steps that can be done by voice alone | 100% |
| Photo readers (`nameplate_read`, `wiring_read`, `gauge_read`) on a labelled photo set | ≥ 85% each |
| Planted faults caught by the matching validation (physical, spatial, behavioural) | ≥ 85% each |
| Captured facts that needed no step of their own | 100% |
| By exception: planted faults that reach the exception lane | ≥ 95% |
| By exception: units a person must handle in full, on Alpha's 138 identical boxes | reported, lower is better |

The simulator also drives the demo: in Preview mode a simulated technician walks Alpha's Level 2 on the phone panel
while the twin turns green on the left.

## 12. Work packages

| # | Package | Needs | Done when | Size |
|---|---|---|---|---|
| C0 | **Event log and twin state**: the tables, append and replay, verified state | — | Replaying the events of a unit gives its state; an edited fact loses its verified mark | M |
| C1 | **Work package by rules**: `checkout.yaml` (procedure, least proof and what each step captures), steps from templates, I/O plan and system tests, readiness, route | C0 | Alpha and Troop D each give a package; every step cites its source; readiness follows `feeds` | L |
| C2 | **Simulated building and score** | C1 | One command prints the table in §11 | M |
| C3 | **Commissioning tab**: the seven pages, the layers (§4.3), the phone panel in Preview, the twin coloured by stage | C1 | A person can walk a unit's steps on the phone panel and watch the twin change, on Alpha, in dark and light | L |
| C4 | **Field app core**: Today, Map, Scan, a unit and its steps, photos as proof, offline and sync, labels as an output | C3 | A real phone installs it, works in flight mode, and syncs without loss | L |
| C5 | **Photo readers**: nameplate, terminals, gauge | C4 | Each at ≥ 85% on its photo set; a mismatch opens a filled-in issue | M |
| C6 | **Voice and calls**: notes, the hands-free call with camera, read-back and the write gate, calling a person, Follow and Call modes | C4 | A unit's seven steps are done by voice only; the engineer takes a call with the unit already open | L |
| C7 | **Punch list and field changes**: the punch list for every trade (§6.8), proposals in Review, the as-built revision, change impact | C4 | A wrong terminal found on site updates the I/O plan and lists the outputs to rebuild | M |
| C8 | **Handover**: sign-off, the commissioning file, as-built outputs on the Outputs hub | C7 | The file lists every step with result, proof and source, and says what was simulated | M |
| C9 | **Learning**: reader scores from field verdicts, library Fixes and times, curator rules | C7 | The Accuracy page shows a "verified in the field" column; a repeated correction proposes a rule | M |
| C10 | **Connected checkout**: live values, the wiggle test, commands with confirmation and automatic release, self-running tests | The live Niagara connector (later phase) | On a test station, a swapped pair of sensors is found by the wiggle test | L |
| C11 | **Native wrap**: camera tracking, NFC, background upload | C6 | Later | L |
| C12 | **Quality**: the three validations, their scores in the header, the Quality page, alarm routes as graph nodes | C1 | On the simulated building each planted fault is caught by the right validation; simulated and real scores are kept apart | M |
| C13 | **By exception and automations**: the policy file, the three lanes, sampling that tightens, the automation rules and their switchboard | C1, C7 | A planted fault in a sampled batch puts the batch back to full; each automation's run is an event with its reason | M |

Order: C0 → C1 → C2, C3 and C12 together → C4 → C5, C6, C7 in parallel sessions → C13 → C8, C9. C10 and C11 wait.

Rules for every brief, from the handbook: the design language, the held-out rule (`liberty_boe` gets no package
tuning), questions go to the coordinator, don't merge.

## 13. To agree before building

Each has a recommendation; none blocks C0 to C2.

1. **Web app first, native later** (§10). Recommended.
2. **Verified as twin state, with `status` and `method` unchanged** (§8.2). Recommended. It means `CLAUDE.md` §2
   gains the new words and §7 moves "digital twin state layer" from later to now.
3. **Who accepts field changes.** Recommended: additions apply at once; changes wait for the engineer.
4. **What is kept.** Recommended: photos yes; audio and video no, transcripts only.
5. **Commands to real equipment** are C10 only, and only with the confirmation and the log of `CLAUDE.md` §8.
6. **A photo set for the readers.** We need 50 to 100 labelled photos of nameplates and controller terminals. Until
   a site gives them, the readers are scored on pictures taken from the submittals and manuals in the library, and
   the score says so.
7. **Technicians as users.** They need logins. Today's login takes only Honeywell addresses; subcontractors would
   need a second rule (an invite to one project, field app only).

## 14. Not in this spec

- Air and water balancing as its own discipline (the readings can be recorded as steps; the method is not modelled).
- Scheduling people across several projects, time sheets, costs of labour.
- Trending and alarms after handover (operations; D11 builds on the event log made here).
- Buying or printing hardware for labels beyond a PDF sheet.
