# Assessment – Willow's ontology and platform vs ours. Should we move to their framework?

Status: 2026-12-01. Answers backlog item 15 and feeds item 16 (the three moat pieces).
Evidence: Willow's public GitHub org (cloned and counted, 2026-12-01), Willow's product pages, blog and developer
docs (sources at the end), and our own `knowledge_model/`, `docs/accuracy.md` and `reports/`.
Everything about Willow's connectors, skills and graph engine comes from their marketing and docs: none of it is open
source, and none of it comes with published accuracy numbers.

## 1. Verdict

**Don't migrate. Stay on Brick + RealEstateCore as our core, add a Willow export, and borrow four ideas.**

- **Willow's ontology isn't better than ours. It's broader and built for a different job.** It covers a whole
  operating estate: HVAC, electrical, plumbing, fire, ICT, lighting, airports, stadium seats, leases and documents.
  Ours covers a narrower job: going from messy project exports to a reviewed, scored HVAC + controls graph. Moving
  would cost us the things that make our graph measurable: the Haystack → Brick answer keys, SHACL rules, and the
  calibrated scoring. It would also tie us to a vendor-owned model that changes every week.
- **Their moat isn't the ontology. You read that right.** But it also isn't quite the three pieces in backlog item
  16. In Willow's own words, **"Skills" are operational analytics that run on a finished graph** (fault detection,
  alerts, work orders, KPIs). They aren't the step that works out what a messy point is. That step is the **graph
  build**, and in Willow it's mostly a **service**: their Deployment & Activation team, using internal ML and GenAI
  tools.
- **Product read: we're strongest exactly where Willow is weakest, and the reverse.** Willow is an operating
  platform for buildings already in service: live data, 200+ connectors, a skills library, agents that act on
  equipment. We build the graph at design, submittal and commissioning, from documents and exports, with a score
  and a person's review on every fact. That makes us a **feeder for platforms like Willow, not a copy of one**. The
  Willow export is a go-to-market asset, not a technical concession.

## 2. What Willow publishes

Willow (willowinc.com) sells an "operational AI" platform for large portfolios: airports (DFW, 171,000 assets),
universities, hospitals, retailers. It runs as single-tenant Azure deployments.

Public GitHub (`github.com/WillowInc`), 7 repos:

| Repo | Licence | Last push | What it is |
|---|---|---|---|
| `opendigitaltwins-building` | MIT | 2026-11-30 | **The ontology.** DTDL v3, extends RealEstateCore. Published as a NuGet package (v1.0.1.267) |
| `opendigitaltwins-rail`, `-mining` | MIT | 2026-11-13 | Same structure, other verticals (airports live inside the building repo now) |
| `opendigitaltwins-tools` | MIT | **2023-07** | Fork of Microsoft's tools: DTDL validator, OWL→DTDL converter, and an ontology mapper with a Mapped/Brick → Willow map. **Stale** |
| `KustoQueryBuilder` | MIT | 2026-11-13 | Helper for Azure Data Explorer queries (their time-series store) |
| 2 others | | 2024 | Not relevant (Zendesk theme, a GitHub Action) |

**Not public:** connectors, skills, the graph-build tools, agents, the API server. The open part is the vocabulary.
The machinery is closed.

## 3. Ontology vs ontology

| | **Willow** | **Ours** |
|---|---|---|
| Language | **DTDL v3**: JSON-LD, Microsoft's language for Azure Digital Twins | **RDF/OWL** (Brick 1.4.4 + RealEstateCore) + **SHACL** |
| Base | RealEstateCore (DTDL edition), extended under `dtmi:com:willowinc:` | Brick 1.4.4. It adopted RealEstateCore for spaces, so we already share Willow's root for sites, floors and rooms |
| Size | **~3,300 live models** (3,748 minus 436 decommissioned): 2,102 capabilities (points), 900 assets, 138 collections, 59 spaces | **151 classes** chosen from Brick's 1,460 (39 equipment, 103 point, 4 system, 5 location), plus **13 BA classes and 10 relations** of our own |
| Scope | Whole estate and operations: equipment, electrical, plumbing, fire, ICT, lighting, documents, leases, people/companies, events | HVAC and controls at project delivery: equipment, points, controllers, networks, sequences, schedules |
| How a point is typed | Capability by **function** (Sensor / Actuator / Parameter / Setpoint / State) × **kind** (Quantity / State), plus properties such as `phenomenon` (Haystack-style). Each twin has optional **`brickSchema` and `projectHaystack`** fields | One Brick class per point, with its Brick parents. Units mapped to QUDT |
| Relations | ~40 named relations: `isCapabilityOf`, `hostedBy`, `isFedBy`, `servedBy`, `locatedIn`, `includedIn`, `hasDocument`, `manufacturedBy`, `servicedBy`… Relations can **carry properties** (e.g. `substance: SupplyAir` on `isFedBy`) | Brick's 8 + ours: **control logic** (`drives`, `resets`, `requests`, `requires`, `feedback`, `switches`), `serves`, `isHostedBy`, `isOnNetwork`, `controls` |
| Rules | The DTDL validator checks that **models** are well formed. A twin needs only an id and a model; nothing says what a twin **must** have | **SHACL shapes say what must be true** (a point sits on exactly one equipment, a VAV has a zone temperature sensor…). They run on every export |
| Stability | Very active (~50 commits a month). Removes models in place: v1.0.1.267 removed 12, flagged as a breaking change; 436 already decommissioned | Pinned to Brick 1.4.4. We change our subset deliberately, and the loader fails on a deprecated class |
| Tooling outside the vendor | Thin: Microsoft's DTDL parser/validator, Azure Digital Twins | Broad: `brickschema`, rdflib, SPARQL, SHACL engines, Haystack → Brick conversion, a research community |

### Strong in Willow's
1. **Breadth.** Its scope matches what an owner operates. When we go past HVAC (electrical, metering, lighting, fire),
   it's a ready map of what exists.
2. **Asset vs point vs document are separate kinds of thing.** A physical asset (manufacturer, model, serial,
   warranty) is not its data points, and documents (O&M, warranty, test report) are nodes linked with `hasDocument`.
   That's exactly the shape of submittals and handover.
3. **Properties on relations.** `isFedBy` with `substance` says *what* flows (supply air, chilled water). We say it
   only through the class of the two ends.
4. **Teaching material.** 16 sample scenarios with diagrams (HVAC, plants, metering, IAQ, elevators, data centres) are
   a good pattern for our Ontology page.
5. **Openness on paper.** MIT licence. We can read it, copy from it, and export to it freely.

### Strong in ours
1. **A standard, not a vendor model.** Brick/REC is community-owned, and the RDF tooling is large and free.
2. **Must-rules.** SHACL tells us when the graph is *incomplete or wrong*, not just whether it is well formed. That
   check is what lets a model's answer be accepted without a person.
3. **Measurability.** Haystack → Brick via `brickschema` gives us automatic answer keys, so every change is scored
   (`docs/accuracy.md`). No such path exists for Willow's model.
4. **Control logic.** Our six control relations (a setpoint `drives` an output, a reset `resets` a setpoint) have no
   Willow equivalent. They're what sequences and commissioning need.
5. **Provenance on every fact** (source, method, confidence, status, revision). That's a property of our graph store,
   not of the language, but DTDL twins don't carry it by default.

### Gaps in Willow's (for our job)
- **No must-rules.** "Every VAV needs a zone temperature sensor" can't be stated, so quality checks live in code.
- **Moving target, vendor-owned.** Weekly changes with in-place removals. One company decides what gets in.
- **Mappings are thin and stale.** The only public Brick → Willow map (2023) is lossy and out of date. Tested against
  our 151 classes and today's Willow models: **86 match by name; 47 map, but 11 of those collapse to a generic parent**
  (`Fan_Status` → `State`, `Valve_Command` → `Actuator`); **13 map to models that no longer exist**; **5 have no match**
  (`RVAV`, `Valve_Position_Command`, `Heating_Enable_Command`, two tank types).
- **Azure-native language.** DTDL has little life outside Azure Digital Twins.

### Gaps in ours
- **Narrow.** HVAC only. No electrical, plumbing, lighting, fire, security or vertical transport classes in the subset
  (Brick has many of them, so this is a choice, not a limit).
- **Assets and documents aren't first-class.** We have equipment, but not manufacturer / model / serial / warranty as a
  standard shape, and no `hasDocument`-style link to the page that proves a fact.
- **No properties on edges** beyond provenance (no `substance` on `feeds`).
- **No live state.** No last value or telemetry on points. That's the later twin phase, by design.

## 4. The pieces that make the moat: connectors, skills, graph engine

| | **Willow** | **Ours** | Value read |
|---|---|---|---|
| **Connectors** | "200+" claimed: BACnet, Modbus, OPC UA, MQTT, KNX, DALI, CMMS, BIM, enterprise apps. Live telemetry via an on-site edge device or VM. **Built and deployed by Willow's team**; a new system means custom development. Two-way CMMS sync. Writes to equipment (control agents). Closed source | **File readers**, read-only by default: Haystack, BMS exports, drawings, schedules, sequences, submittals, floor plans; vendor profiles for Tridium, JCI, Honeywell, Distech. No live data. Write-back only when the user asks (`CLAUDE.md` §8) | Different moments in the building's life. Theirs connect to a **running** building; ours read the **project** before and at handover. Their breadth isn't a gap we must close now. A live Niagara connector is the one that matters for us later |
| **Skills** | Operational logic on the finished graph: rules, thresholds, calculated points, uploaded ML models. "Hundreds pre-built" (HVAC, plants, metering, refrigeration, IAQ). Low-code authoring (Activate Studio, an add-on), with graph dot-notation and simulation on a year of history | **No equivalent yet.** Nearest things: the sequence reader (control intent from documents), the agent's grounded Q&A, and our own "skills" in `spec-memory-skills.md` (engineers' know-how, a different meaning) | Their skills are fault detection and analytics. They need telemetry and an operating customer. For us the right counterpart is **checks at commissioning** (does the as-built graph match the sequence?), not FDD |
| **Graph-build engine** | Their D&A team runs onboarding with internal tools: bulk "twin lifecycle" upload, ML/computer vision to classify devices, GenAI "sub-graphs" from drawings, single-lines and TAB reports (Apr 2026), and identity merge across BMS/CMMS. **No accuracy numbers, no review step described, no onboarding time published** | **Our core product.** Rules → templates → model on a short candidate list → two-model vote → calibrated confidence → review queue. Every fact has provenance. **Scored:** Troop D points 97.2% right, 95.7% auto-accepted at 98.2% right; Alpha names + folders 83.5%, 66.5% auto-accepted at 98.5% right. Built for a self-serve setup | **Here we're ahead in kind:** measured, traceable, reviewable, and aimed at self-serve. They're ahead in **scale proven** (millions of points, 47 countries) and in people who know how to onboard. Their move into reading documents (sub-graphs from drawings) is where the two products meet |
| **Agents / MCP** | Workflow agents (alarms, root cause, work orders) and control agents (setpoints, functional tests) behind approval gates, rollback and an audit trail. MCP exposure for outside agents | Agent with cited answers, voice actions, user-approved writes with a log | Same principles (a person approves, everything is logged). Theirs act on live equipment; ours act on the model |

**A correction to backlog item 16.** It describes Willow's "Skills" as what gives entities their identity. Willow's
pages don't support that: skills run *after* identity is settled. Identity comes from the graph build. When we write
the moat page, our three pieces are better named **Connectors (readers)**, **Graph build (identification and review)**,
and **Skills (checks and know-how that run on the graph)**. Pick the words before writing, as item 16 already says.

## 5. What migrating would take

"Migrate" means option (a): Willow's DTDL models become our class vocabulary.

| Area | Work | Size |
|---|---|---|
| Classes | Re-key 151 classes + 13 BA classes to Willow model ids. About 65 by hand; the 5 with no match need our own DTDL extension (a fork from day one) | Medium |
| Relations | `hasPoint` → `isCapabilityOf` (reversed), `hasPart` → `isPartOf`, `hasLocation` → `locatedIn`, `feeds` → `isFedBy` (reversed + `substance`). The 6 control relations have no home and become custom relationships | Medium |
| Knowledge-model files | Templates (15), abbreviations, class matching, equipment tags, point schedule, I/O plan and controller profiles are all keyed by Brick names | Large |
| Answer keys and scoring | **The hardest part.** Haystack → Brick is our only automatic answer key. There's no Haystack → Willow converter, so keys would go through a Brick → Willow map, which is the thing being tested. That's circular unless hand-checked. Every calibration refits | Large, and a loss in rigour |
| Validation | SHACL doesn't apply to DTDL. Rewrite the must-rules in Python | Medium |
| Model prompts | Candidate lists drawn from 2,102 capability models instead of ~100 point classes: harder short-listing, re-run the bake-offs | Medium |
| UI / agent / export | Ontology page, tree, agent foundations, Brick export | Medium |
| Storage | None. DTDL doesn't need Azure Digital Twins; SQLite/Postgres stays | — |
| **Ongoing** | Track Willow's weekly releases and breaking removals | Permanent tax |

Rough order: **a full migration is a quarter of work plus a permanent tax, and leaves us less measurable.** A Willow
export (option b) is **one to two weeks.** These are estimates, not plans.

## 6. Recommendation

1. **(b) Add a Willow DTDL export, built when there's a buyer.** It sits next to the Brick/SHACL export
   (`src/projectmodel/export/`). Write the closest Willow model **and** fill each twin's `brickSchema` field with our
   exact class, so nothing is lost. Reverse the relations, put `substance` on `isFedBy`, and send control relations
   as Willow `isControlledBy` where they fit, dropping the rest with a note. Pin a Willow release, and check it in CI
   against their published model ids. Trigger: a customer or partner on Willow (or Azure Digital Twins) asks.
2. **(c) Borrow four ideas now, inside Brick/REC:**
   - **Assets and documents as first-class:** manufacturer / model / serial / warranty on equipment, and a link
     from a fact to the document page that proves it. This fits submittals and the grounded Q&A.
   - **`substance` on `feeds` edges** (supply air, chilled water…).
   - **Function × kind** as the way the Ontology page explains points (sensor / command / setpoint / status ×
     quantity / state). It's clearer than a flat class list.
   - **Scenario samples** with diagrams on the Ontology page.
3. **(a) Full move: no.** Revisit only if we pivot to being a Willow-ecosystem add-on, or if Brick stalls.
4. **When we grow past HVAC,** take classes from Brick first (it has electrical, lighting, metering) and use Willow's
   tree as a checklist of what owners expect to see.

## 7. Caveats

- **Willow's platform claims are marketing.** 200+ connectors, hundreds of skills, millions of points: none of it is
  verifiable from public material. Niagara isn't named on the pages we read. Ask in a demo if it matters.
- **"Open source" covers the vocabulary only.** The value (connectors, skills, build tools, agents) is closed. The
  open ontology mostly makes it easier for others to send data **into** Willow.
- **The vendor controls the model.** MIT lets us copy it, but releases are theirs, removals happen in place, and the
  namespace is `com:willowinc`. Building on it means following their release train.
- **Platform risk on the language.** DTDL lives inside Azure Digital Twins. We found no retirement notice for Azure
  Digital Twins, but Microsoft has retired neighbouring IoT services (Time Series Insights in 2024, new IoT Central
  apps in 2026). Their own mapping tools haven't been touched since 2023.
- **Detail loss is quiet.** A Brick → Willow export that collapses `Fan_Status` to `State` still validates. Only
  filling `brickSchema` per twin keeps the meaning.
- **They're moving toward our ground.** "GenAI sub-graphs from drawings and TAB reports" (Apr 2026) is document
  reading, the same territory as our guided setup. Whether Willow becomes a partner (we feed their twin at
  handover) or a competitor (they read the documents themselves) is the strategic question. The ontology choice
  doesn't settle it.
- **Supply vs discharge air.** Willow maps Brick `Supply_Air_Temperature_Sensor` to its `DischargeAirTemperatureSensor`.
  We make the same call on VAVs (`docs/accuracy.md`), so it's consistent, but check it per equipment type in any export.
- **Our numbers are from few buildings.** Our measurability advantage is real, but our scale is Alpha, Troop D and
  the dev document sets. Theirs is production portfolios.

## Sources

- Willow GitHub org: https://github.com/WillowInc. Ontology: https://github.com/WillowInc/opendigitaltwins-building
  (README, `Ontology/Willow/Capability/README.md`, PR #897). Mapper: https://github.com/WillowInc/opendigitaltwins-tools
  (`SmartPlaces.Facilities/lib/OntologyMapper.Mapped`)
- Developer docs, digital twin: https://developers.willowinc.com/docs/resource-guide-digital-twin
- Activate Packs: https://willowinc.com/activate/ · Capabilities: https://willowinc.com/capabilities/
- Deployment journey: https://willowinc.com/the-willow-deployment-journey/2717/
- Approach to AI: https://willowinc.com/willows-approach-to-ai/2697/ · Activate Studio: https://willowinc.com/activate-studio-the-what-and-why/2692/
- Documents to data: https://willowinc.com/turning-documents-into-actionable-data-with-willow/3375/
- Autonomous agents release (29 Sep 2026): https://finance.yahoo.com/technology/ai/articles/willow-puts-autonomous-agents-across-130000761.html
- Azure Digital Twins status (secondary source): https://www.xenonstack.com/blog/azure-digital-twins-platform
- Ours: `knowledge_model/README.md`, `knowledge_model/brick_subset.yaml`, `knowledge_model/ba_extension.ttl`, `docs/accuracy.md`
