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
  completeness?: { key: string; title: string; icon: string; share: number; sub: string; tone: string }[];
  inputs?: string[];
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
  src: { file?: string; page?: number; sheet?: string; bbox?: number[] } | null;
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
  files: { name: string; size: number; sha256: string; added: number }[];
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
}

export interface Turn {
  role: "user" | "assistant";
  text: string;
  context?: string[];
  steps?: { name: string; text?: string; summary?: string; error?: boolean }[];
  model?: string;
  model_label?: string;
  cost?: number;
  seconds?: number;
  error?: string | null;
  note?: string | null;
  cited?: string[];
  bad_cites?: string[];
  streaming?: boolean;
  // D4: screen actions with their receipts, edit proposals, and voice
  receipts?: import("../dock/actions").ActionReceipt[];
  proposals?: ProposalCard[];
  via?: "text" | "voice";
  latency_ms?: number;
}

export interface ProposalCard {
  id: string;
  kind: "add" | "remove" | "swap_model" | "move_point" | "rename" | "add_point";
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
