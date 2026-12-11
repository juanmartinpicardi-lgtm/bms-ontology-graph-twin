// Shapes the API returns (see the docstrings in src/projectmodel/api/*.py).

export type Status = "proposed" | "confirmed" | "rejected";

export interface Numbers {
  points: number;
  equipment: number;
  confirmed: number;
  proposed: number;
  rejected: number;
  avg_confidence: number | null;
  review_queue: number;
}

export interface Project {
  id: string;
  site: string;
  input: string;
  label: string;
  name: string;
  kind: string;
  location: string;
  role: string;
  source: string;
  input_label: string;
  nodes: Record<string, number>;
  links: Record<string, number>;
  revision: number | null;
  mapped_at: string | null;
  human: number;
  numbers: Numbers;
  completeness?: { key: string; title: string; icon: string; share: number; sub: string; tone: string; measured?: boolean }[];
  inputs?: string[];
  /** The guided setup it was published from, while that setup is kept: open it to read more and publish again. */
  setup?: { slug: string; name: string; revision: number | null; published_at: number | null } | null;
  /** The pages that can't work on this building, each with why in plain words (ux-review F3). */
  limits?: Record<string, string>;
}

/** One building's twin in a few numbers (GET /api/projects/twins, twin_view.summary): the project cards. */
export interface TwinSummary {
  /** "graph": the floors come from the documents; "inferred": laid out from the airside */
  source: "graph" | "inferred";
  /** the plans' shape, depth / width; null when no plan says */
  aspect: number | null;
  /** bottom to top */
  levels: { id: string; name: string; kind: string; equipment: number; confirmed: number; placed: number }[];
  equipment: number;
  confirmed: number;
  /** equipment the twin places from a fact in the graph: a room or a stated floor */
  placed: number;
  share: number;
  measured: boolean;
}

export interface TreeItem {
  id: string;
  kind: string;
  label: string;
  class: string | null;
  status: Status | null;
  confidence: number | null;
  method: string | null;
  template?: string;
  conflict?: boolean;
  total_points?: number;
  children?: TreeItem[];
  points?: TreeItem[];
}

export interface Prov {
  source_file: string;
  source_ref: string;
  method: string;
  confidence: number;
  status: Status;
  revision: number;
  source: string;
  confirmed_by: string | null;
  sources?: string[];
  agree?: string[];
  conflict?: any[];
  review?: any;
}

export interface EdgeRow {
  src: string;
  rel: string;
  dst: string;
  prov: Prov;
  attrs: Record<string, any>;
  other: string;
  other_label: string;
}

export interface NodeDetail {
  node: { id: string; kind: string; label: string; class: string | null; status: Status; confidence: number; method: string; source: string; source_file: string; source_ref: string };
  prov: Prov;
  attrs: Record<string, any>;
  review: any;
  conflict: any[];
  class_info: { id: string; kind: string; group: string; source: string; parent: string | null } | null;
  out: EdgeRow[];
  in: EdgeRow[];
  claims: any[];
  aliases: { scheme: string; value: string; source: string }[];
}

export interface QueueItem {
  target: "node" | "edge";
  id: string;
  kind: string;
  label: string;
  class?: string | null;
  rel?: string;
  src?: string;
  dst?: string;
  src_label?: string; // the ends of a link by name (ux-review C2)
  dst_label?: string;
  equipment?: string | null; // the unit a point belongs to (ux-review C4)
  confidence: number;
  method: string;
  source: string;
  source_file: string;
  source_ref: string;
  conflict: any[];
  agree: string[];
  agree_confidence: number | null;
}

export interface Fact {
  id: string;
  kind: string;
  label: string;
  data: Record<string, any>;
  src: { file?: string; page?: number; sheet?: string; bbox?: number[]; row?: number } | null;
  method: string;
  conf: number;
  step: string;
  ask: { q: string; field?: string; options: { value: any; label: string }[]; spot?: boolean; said?: string } | null;
  status: Status;
  decided?: string | null;
  rules?: string[]; // saved rules that set it ("<scope>:<id>"), shown as "used rule X" (D5)
}

export interface SetupStep {
  id: string;
  n: number;
  title: string;
  ask: string;
  types: string[];
  builds: string;
  looks_for: string;
  needs: string[];
  /** `pages`: the PDF's page count once sorted; `picked`: how many a person confirmed for this step (null: not yet,
   * every page is read); `shared_from`: the step it was first added to (one package, many steps) */
  files: { name: string; size: number; sha256: string; added: number; pdf: boolean; pages: number | null; picked: number | null; shared_from: string | null }[];
  /** PDFs in the building's other steps this step could pick pages from; `match`: pages that look like this step's */
  offers: { file: string; step: string; pages: number | null; match: number | null }[];
  done: boolean;
  read_at: number | null;
  stale: string[];
  log: string[];
  facts: number;
  confirmed: number;
  proposed: number;
  rejected: number;
  questions: number;
  kinds: Record<string, number>;
  example: null | { name: string; what: string; stand_in: string; ready: boolean } | { missing: string };
}

export interface Example {
  slug: string;
  name: string;
  place: string;
  address: string;
  kind: string;
  owner: string;
  blurb: string;
  notes: string[];
  /** floor plans only, not a complete package: every other step has no document */
  plans_only?: boolean;
  docs: Record<string, { name: string; what: string; stand_in: string }>;
}

export interface Building {
  slug: string;
  name: string;
  address: string;
  location: any;
  example: Example | null;
  test: boolean;
  created: number;
  updated: number;
  steps: SetupStep[];
  review: { facts: number; confirmed: number; proposed: number; rejected: number; questions: number; open_questions: number; waiting: number; answer_key: string | null };
  published: { project: string; at: number; revision: number } | null;
  project: string;
  knowledge?: { tags: number; terms: number; notes: number };
}

/** A file attached to a conversation with the agent (POST /api/agent/files): kept with the chat, not with a project. */
export interface ChatFile {
  id: string;
  name: string;
  kind: "pdf" | "image" | "table" | "text";
  size: number;
  pages?: number;
  rows?: number;
  note?: string;
}

export interface Turn {
  role: "user" | "assistant";
  text: string;
  context?: string[];
  files?: ChatFile[]; // what the person attached to this message
  // which building the answer read: an opened project, or a building in the guided setup
  scope?: { kind: "setup"; building: string; name: string } | { kind: "project"; project: string } | null;
  steps?: { name: string; text?: string; summary?: string; error?: boolean }[];
  model?: string;
  model_label?: string;
  cost?: number;
  seconds?: number;
  error?: string | null;
  note?: string | null;
  cited?: string[];
  cite_labels?: Record<string, string>; // each cited id in plain words, for its chip (ux-review C2)
  bad_cites?: string[];
  streaming?: boolean;
  // while it streams (ux-review S8): what it is doing now, and when anything last came in (ms)
  doing?: string;
  heardAt?: number;
  // D4: screen actions with their receipts, edit proposals, and voice
  receipts?: import("../dock/actions").ActionReceipt[];
  proposals?: ProposalCard[];
  via?: "text" | "voice";
  latency_ms?: number;
  // slash commands (backlog item 17, dock/commands.ts): the command a turn ran, and the choices it offers
  command?: string | CommandRun;
  choices?: CommandChoice[];
}

/** One slash command's run, as the agent's turn carries it. */
export interface CommandRun {
  name: string;
  version: number;
  target: string;
  via: string;
  outcome?: "answered" | "rules" | "asked" | "unknown" | "error";
  link?: string | null;
}

/** A button under a command's question: runs the command again with these arguments (or another command). */
export interface CommandChoice {
  label: string;
  args: string;
  command?: string;
}

export interface ProposalCard {
  id: string;
  kind: "add" | "remove" | "swap_model" | "move_point" | "rename" | "add_point" | "sketch_unit" | "sketch_link";
  summary: string;
  status: "proposed" | "confirmed" | "rejected";
  ops: { op: string; [k: string]: any }[];
  notes: string[];
  confidence: number;
  method: string;
  source: string;
  project: string;
  created_at: string;
  decided_by?: string | null;
  decided_via?: string | null;
  heard?: string | null;
  asks?: import("../memory/api").Ask[];   // D5 "Save this as a rule?" the decision touched
  sketch?: string | null;                 // D10: the sketch a sketch_unit / sketch_link came from
  sketch_name?: string | null;
}

// D3: the point schedule and I/O plan (api/iolist.py)
export interface PointRow {
  id: string;
  unit: string;
  family: string;
  key: string;
  n: number;
  name: string;
  label: string;
  brick_class: string;
  io: string;
  units: string;
  source: string;
  method: string;
  confidence: number;
  status: "confirmed" | "proposed" | "suggested" | "rejected";
  confirmed_by?: string;
  reason: string;
  model: string;
  vote?: string;
  rules: string[];
  revision: number;
  controller: string;
  terminal: string;
  plan_note?: string;
  evidence: { source: string; ref: string; text: string }[];
  history?: { field: string; old: unknown; new: unknown; by: string; at: number }[];
}

export interface IOUnit { tag: string; family: string; class: string; floor: string; room: string; make: string; model: string; note: string; points: number }

export interface IOPlanSummary {
  profile: string; profile_label: string; contractor: string; points: number; points_by_type: Record<string, number>;
  wired_points: number; controllers: Record<string, number>; modules: number; gateways: number;
  spare_by_type: Record<string, number>; spare_pct: number; network_devices: number; third_party_devices: number;
  trunk: { kind: string; label: string; max_devices: number | null; devices: number; trunks: number };
  supervisory: { existing: boolean; model: string }; unplaced: number; open_profiles: string[];
}

export interface OrderLine { item: string; profile: string; manufacturer: string; role: string; qty: number; for: string[] }

export interface IOListView {
  doc: null | {
    project: string; mode: "estimate" | "as_built"; profile: string; contractor: string; revision: number;
    rows: PointRow[]; units: IOUnit[]; notes: Record<string, string>; key_site: string | null; built_at: number;
    plan: { summary: IOPlanSummary; order: OrderLine[] };
    rules_applied: { id: string; scope: string; says: string }[];
    model: null | { questions: number; cached: number; calls: number; cost_usd: number; seconds: number; off: string; errors: string[]; vote: boolean };
    lost_edits: unknown[];
  };
  analytics?: {
    rows: number; suggested: number; rejected: number; by_source: Record<string, number>; by_method: Record<string, number>;
    bands: { band: string; rows: number; proposed: number; confirmed_by_person: number; measured_pct: number | null; here_pct: number | null }[];
    confirmed_by_person: number; unconfirmed: number; measured_on: string | null;
    score: null | { set: string; points: { recall_pct: number; precision_pct: number }; per_unit_type: Record<string, { recall_pct: number | null; precision_pct: number | null; truth: number }>; controllers?: { riser: number; ours: number; diff_pct: number } };
  };
  outputs?: { output: string; file: string; unconfirmed: number }[];
  profiles: { id: string; label: string }[];
  bands: string[];
  io_types: string[];
  editable: string[];
  asks?: import("../memory/api").Ask[];
  before?: { network_devices: number; modules: number; profile: string };
  after?: { network_devices: number; modules: number; profile: string };
  changed?: number;
}

// The Outputs hub (api/outputs.py)
export type OutputStatus = "fresh" | "stale" | "not_built" | "failed" | "unavailable" | "planned";

export interface OutputFile {
  name: string;
  label: string;
  media: string;
  size: number;
  download: string;
}

export interface OutputCard {
  id: string;
  title: string;
  package: string;
  group: string;
  description: string;
  formats: string[];
  status: OutputStatus;
  unavailable: string | null;
  stale_because: string[];
  error: string | null;
  readiness: { unconfirmed: number; total: number } | null;
  built: {
    built_at: string;
    revision: number;
    unconfirmed: number;
    total: number;
    files: OutputFile[];
    notes: string[];
    seconds: number;
    built_by: string;
    profile: string;
    error: string | null;
  } | null;
  profile_aware: boolean;
}

export interface OutputProfile {
  scope: string;
  name: string;
  description: string;
  units: "source" | "IP" | "SI";
  date_format: string;
  file_name: string;
  currency: string;
  usd_rate: number;
  rate_note: string;
  title_block: Record<string, string>;
  logo: string;
  has_logo: boolean;
  tables: Record<string, { key: string; label?: string }[]>;
  status_labels: Record<string, string>;
  path: string;
}

export interface OutputsPage {
  project: string;
  revision: number;
  outputs: OutputCard[];
  profile: OutputProfile;
  settings: { profile: string | null; auto_rebuild: boolean };
  counts: Record<OutputStatus, number>;
}

export interface ProfilePreview {
  profile: OutputProfile;
  columns: string[];
  rows: { cells: (string | number)[]; proposed: boolean }[];
  file_names: string[];
  date: string;
}

// D10: sketches, single lines and risers (api/sketches.py)
export type Region = [number, number, number, number]; // x0, y0, x1, y1 as shares of the image
export interface SketchUnit {
  tag: string; written?: string; class: string | null; model_class?: string | null; kind: string; words: string;
  region: Region | null; confidence: number; method: string; why: string; attrs: Record<string, any>;
}
export interface SketchLink {
  src: string; rel: "feeds" | "hasPart" | "isOnNetwork" | "controls"; dst: string; medium: string | null;
  medium_from?: string; style?: string | null; label?: string; region: Region | null; confidence: number;
  method: string; why: string;
}
export interface SketchFix { units: (Partial<SketchUnit> & { tag: string; class: string; assumed: boolean })[]; links: (Partial<SketchLink> & { src: string; rel: string; dst: string; assumed: boolean })[] }
export interface SketchProblem { kind: string; units: string[]; message: string; fix: SketchFix }
export interface SketchProposalRow {
  id: string; kind: "sketch_unit" | "sketch_link"; summary: string; status: "proposed" | "confirmed" | "rejected";
  confidence: number; method: string; decided_by?: string | null;
  detail: { tag?: string; class?: string; kind?: string; src?: string; rel?: string; dst?: string; medium?: string;
            region: Region | null; assumed: boolean; why: string; node?: string; system_node?: boolean };
}
export interface Sketch {
  id: string; project: string; name: string; mime: string; width: number; height: number; origin: string;
  status: "uploaded" | "read" | "failed" | "proposed"; error?: string | null; as_system?: string | null;
  created_by: string; created_at: string; updated_at: string; proposals: string[];
  gaps: { choice?: "interpret" | "keep"; by?: string; at?: string; rule?: string; via?: string };
  topology: {
    kind?: string; title?: string; notes?: string[]; legend?: { style: string; label: string; medium: string | null }[];
    units: SketchUnit[]; links: SketchLink[]; problems: SketchProblem[]; rules_changed?: string[];
    system?: { id: string; label: string; class: string; new: boolean } | null;
    matched?: string[];   // tags already in the graph when it went to Review: no proposal for them
    read?: { model: string; cost_usd: number; latency_s: number; image: { width: number; height: number } };
  };
  ask: string;
  proposal_rows: SketchProposalRow[];
  counts: { proposed: number; confirmed: number; rejected: number };
}
export interface SketchExample { name: string; title: string; style: string; kind: string; works: boolean; units: number; links: number }
// Niagara (D8): the package, existing stations and tag write-back into a copy (api/niagara.py)
export interface NiagaraCheck { id: string; title: string; ok: boolean; problems: string[]; count: number }
export interface NiagaraPackage {
  points: number; equipment: number; devices: number; trunks: string[]; left_out: number; unconfirmed: number;
  total: number; histories: number; alarms: number; notes: string[];
  checks: { ok: boolean; checks: NiagaraCheck[]; tags: number; bytes: number };
}
export interface NiagaraStation {
  name: string; file: string; site: string; project: string; source: string; original_sha: string; bytes: number;
  points: number; registered_by: string; registered_at: string;
}
export interface NiagaraWrite {
  id: string; project: string; site: string; station: string; action: "write" | "undo"; target: string;
  backup: string | null; changes: number; diff_hash: string | null; person: string; at: string; original_sha: string;
  before_sha: string; after_sha: string; undone_by: string | null; undoes: string | null; sent?: unknown;
}
export interface NiagaraPage {
  package: NiagaraPackage | null;
  stations: NiagaraStation[];
  history: NiagaraWrite[];
  examples: { id: string; label: string }[];
}
// Steps 3 and 4: wiresheet logic and graphics on the project's station (api/niagara.py /niagara/steps34)
export interface NiagaraChecks { ok: boolean; checks: NiagaraCheck[] }
export interface NiagaraLogicUnit {
  tag: string; system: string; sequence: string; status: string; blocks: number; open_inputs: number;
  not_generated: number; proposed: number;
}
export interface NiagaraGraphicUnit {
  unit: string; file: string; class: string | null; template: string | null; points: number; parts: string[];
  qa: string; proposed: number;
}
export interface NiagaraSteps34 {
  ready: boolean; why?: string; notes: string[]; built_from: string;
  logic: {
    summary: { units: number; blocks: number; links: number; open_inputs: number; setpoints: number; on_defaults: number;
      proposed: number; not_generated: number; to_points: number; from_points: number; checks_ok: boolean };
    checks: NiagaraChecks; units: NiagaraLogicUnit[];
  };
  graphics: {
    summary: { units: number; points: number; with_template: number; proposed: number; checks_ok: boolean };
    checks: NiagaraChecks; units: NiagaraGraphicUnit[];
  };
}
export interface NiagaraCite {
  source: string; text?: string; file?: string | null; page?: number | null; sheet?: string | null; section?: string | null;
  section_title?: string | null; sequence?: string;
}
export interface NiagaraFact {
  name: string; kind: string; text: string; shown: string; status: string; source: string; cites: NiagaraCite[];
}
export interface NiagaraBlock {
  path: string; ord: string; name: string; type: string; facts: string[]; props: Record<string, string>; status: string;
}
export interface NiagaraLogicLink { from: string; from_slot: string; to: string; to_slot: string; unit: string }
export interface NiagaraUnitDetail {
  tag: string;
  logic: (Omit<NiagaraLogicUnit, "blocks" | "open_inputs" | "not_generated"> & {
    folder: string; facts: Record<string, NiagaraFact>; blocks: NiagaraBlock[]; links: NiagaraLogicLink[];
    open_inputs: { block: string; input: string; why: string }[];
    not_generated: { fact: string; text?: string; shown?: string; why: string; status?: string }[];
    outputs_not_linked: { block: string; to: string; why: string }[];
  }) | null;
  graphics: NiagaraGraphicUnit[];
  bindings: { unit: string; graphic: string; label: string; name: string; class: string | null; part: string; ord: string; status: string }[];
}
export interface NiagaraChange {
  path: string; what: "point" | "equipment"; name: string; tag: string; old: string | null; new: string;
  op: "add" | "change"; node: string; class: string | null;
}
export interface NiagaraSkip { path: string; name: string; why: string; class?: string | null; status?: string }
export interface NiagaraPreview {
  station: string; site: string; project: string; target: string; target_label: string; copy_exists: boolean;
  base_sha: string; changes: NiagaraChange[]; skipped: NiagaraSkip[]; hash: string;
  summary: { tags: number; points: number; equipment: number; skipped: number; skipped_by_reason: Record<string, number> };
}
// Changes (D9): a revised document's diff of the graph and what it touches (api/changes.py).
export type ChangeOp = "added" | "removed" | "changed" | "renamed";
export interface ChangeField { field: string; before: string | null; after: string | null }
export interface ChangeItem {
  id: string;
  n: number;
  area: "graph" | "sequence";
  element: "node" | "edge" | "sequence";
  kind: string;
  op: ChangeOp;
  label: string;
  fields: ChangeField[];
  source_file: string | null;
  source_ref: string | null;
  row_change: boolean;
  status: "proposed" | "accepted" | "rejected";
  decided_by: string | null;
  decided_at: string | null;
}
export interface ImpactEntry {
  key: string;
  op: ChangeOp | "stale";
  label: string;
  why?: string[];
  fields?: ChangeField[];
  unit?: string;
  edited?: boolean;
  qty_before?: number;
  qty_after?: number;
  system_label?: string;
  package?: string;
  file?: string | null;
  files?: string[];
}
export type ImpactArea = "points" | "io_plan" | "order" | "tests" | "graphics" | "outputs";
export interface ChangeRevisionSummary {
  project: string;
  revision: number;
  step: string;
  file: string;
  replaced: string | null;
  status: "proposed" | "accepted" | "partial" | "rejected" | "no_change";
  base_revision: number | null;
  uploaded_by: string | null;
  uploaded_at: string;
  decided_by: string | null;
  decided_at: string | null;
  counts: { items?: number; added?: number; removed?: number; changed?: number; renamed?: number; impact?: Partial<Record<ImpactArea, number>> };
}
export interface ChangeRevision extends ChangeRevisionSummary {
  items: ChangeItem[];
  impact: Record<ImpactArea, ImpactEntry[]> & { notes?: string[] };
  decided: { proposed: number; accepted: number; rejected: number };
  log: string[];
  seconds: number | null;
}
export interface ChangesPage {
  project: string;
  available: boolean;
  why: string | null;
  steps: { id: string; title: string; types: string[]; files: string[]; tests: { id: string; title: string; what: string }[] }[];
  revisions: ChangeRevisionSummary[];
  open: number | null;
}

// D1: model cost per building, from the llm_calls log (api/costs.py). Shown, never capped.
export interface CostLine {
  key: string;
  label: string;
  calls: number;
  failed: number;
  cost_usd: number;
  seconds: number;
  input_tokens?: number;
  output_tokens?: number;
  cached_tokens?: number;
  summary: string; // "41 calls, $0.31, 2 min"
  cost: string;
  time: string;
}

export interface BuildingCost {
  building: string;
  calls: number;
  failed: number;
  cost_usd: number;
  seconds: number;
  input_tokens?: number;
  output_tokens?: number;
  cached_tokens?: number;
  points: number | null;
  per_1000_points: number | null;
  per_1000: string | null;
  summary: string;
  cost: string;
  time: string;
  by_step: CostLine[];
  by_job: CostLine[];
  by_model: CostLine[];
  note: string;
}

// D2: a unit's model card (equipment_library/units.py): its library entry, or "representative", with citations.
export interface LibraryEntryCard {
  id: string;
  kind: "model" | "representative";
  manufacturer: string;
  family: string;
  model_family: string;
  model_codes: string[];
  brick_class: string;
  template: string | null;
  status: "proposed" | "approved" | "rejected";
  status_label: "approved" | "pending" | "rejected";
  approved_by: string | null;
  proposed_by: string | null;
  built_from: string | null;
  notes: string;
  documents: { id: string; type: string; type_label: string; title: string; url: string; pages: number | null; version: string; fetched: string }[];
  protocols: { protocol: string; label: string; how: string; document: string | null; document_title: string | null; page: number | null }[];
  points: number;
  point_list: boolean;
  point_protocols: string[];
  point_pages: { document: string; title: string; pages: number[] }[];
  seen_in: { project: string; unit: string; file?: string; page?: number }[];
  picture?: boolean; // an illustration is kept for it: /api/library/pictures/<id>
}

export interface ModelCard {
  unit: string;
  node: string | null;
  family: string | null;
  title: string;
  representative: boolean;
  manufacturer: string | null;
  model: string | null;
  make_known: boolean;
  choice: {
    evidence: string;
    evidence_label: string;
    source_file: string;
    source_ref: string;
    cite: string;
    method: string;
    confidence: number;
    status: Status;
    why: string;
    candidates: string[];
    needs_seek: boolean;
    decided_by: string | null;
    revision: number;
  };
  entry: LibraryEntryCard | null;
  pending_entry: LibraryEntryCard | null;
  status_label: "approved" | "pending" | "rejected" | "no entry";
  field_wiring: boolean;
}
