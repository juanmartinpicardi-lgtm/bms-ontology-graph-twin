// The navigation, as in the Streamlit app (src/projectmodel/app/main.py): the menu holds only the three areas
// (Overview, Projects, Shared knowledge); each area's pages are a row of tabs at the top of the area, and a project's
// pages are the tabs of the project header. Pages that have not moved say so (`later`).
import {
  Bot, BookOpen, Box, Brain, FileOutput, Building2, Factory, CheckCheck, GitCompare, Cpu, FileText, FolderOpen, Gauge, Layers, ListTree, MapPin,
  Network, Orbit, Package, PenTool, Plus, Route, Server, Shapes, Sparkles, StickyNote, Table2, Target, Users, Workflow, Zap, type LucideIcon,
  Receipt,
} from "lucide-react";

export const STREAMLIT = (import.meta.env.VITE_STREAMLIT_URL as string | undefined) ?? "https://bms-ontology-graph-twin.streamlit.app";

export type Item = { key: string; title: string; icon: LucideIcon; later?: string; hint?: string; words?: string };

/** Other words people search with, verbs first (ux-review F15): ⌘K matches them as well as the page's name. */
export const WORDS: Record<string, string> = {
  twin: "3d model building view floors",
  location: "map address site place",
  tree: "equipment list hierarchy provenance",
  graph: "knowledge graph network links",
  equipment: "unit 3d model ahu vav",
  plant: "chiller boiler water side air side",
  review: "approve accept check fix reject confirm",
  changes: "revision diff compare update new version",
  points: "export io list i/o order controllers bom",
  sequences: "simulate simulation test scenario sequence of operation",
  graphics: "screens drawings px",
  data: "export csv table download",
  outputs: "export download files build contractor ship",
  niagara: "export station bog tags write",
  cost: "money price spend calls",
  documents: "pdf upload files drawings submittal spec",
  sketches: "drawing riser single line hand",
  notes: "comment tribal knowledge",
  setup: "new building create add import upload start",
  projects: "buildings sites open",
  km: "classes brick ontology templates rules",
  accuracy: "score quality floor evaluation",
  tour: "help agent demo",
  how: "help guide explain",
};

export const OVERVIEW: Item[] = [
  { key: "idea", title: "The idea", icon: Sparkles, hint: "First the graph, then the agents" },
  { key: "why", title: "Why it matters", icon: Zap },
  { key: "how", title: "How it works", icon: Workflow },
  { key: "architecture", title: "Architecture", icon: Network },
  { key: "ontology", title: "Ontology", icon: Shapes },
  { key: "roadmap", title: "Roadmap", icon: Route },
  { key: "accuracy", title: "Accuracy", icon: Target, hint: "Per AI job: right on its own against the 85% floor, the auto-accept band, model and cost" },
  { key: "tour", title: "Agent tour", icon: Bot },
];

export const PROJECTS: Item[] = [
  { key: "projects", title: "All projects", icon: Building2 },
  { key: "setup", title: "Add a building", icon: Plus },
];

// One project's pages, in the order of their groups below. Review is new here (it was inside the setup and the tree).
export const PROJECT_PAGES: Item[] = [
  { key: "twin", title: "Digital twin", icon: Layers, hint: "The building in 3D" },
  { key: "location", title: "Location", icon: MapPin, hint: "Where the building is, on a map, and who confirmed it" },
  { key: "tree", title: "Tree", icon: ListTree, hint: "Equipment, points and provenance" },
  { key: "graph", title: "Graph 3D", icon: Orbit, hint: "The knowledge graph in 3D" },
  { key: "equipment", title: "Equipment", icon: Box, hint: "One unit at a time, its points pinned" },
  { key: "plant", title: "Plant view", icon: Factory, hint: "The water plant and the air side it serves, every point pinned" },
  { key: "review", title: "Review", icon: CheckCheck, hint: "Accept, fix or reject what the machine proposed" },
  { key: "changes", title: "Changes", icon: GitCompare, hint: "A revised document: what it changes and what it touches" },
  { key: "points", title: "Point schedule", icon: Cpu, hint: "Points, controllers and what to order (I/O plan)" },
  { key: "sequences", title: "Sequences", icon: Workflow, hint: "Sequences of operation linked to the graph, read or simulated" },
  { key: "graphics", title: "Graphics", icon: Gauge, hint: "Graphics made from the graph: coverage, floors, water and air side" },
  { key: "data", title: "Data tables", icon: Table2, hint: "Points, equipment and links, flat, with their provenance" },
  { key: "outputs", title: "Deliverables", icon: FileOutput, hint: "Every file to ship, in the contractor's format, with what is still unconfirmed" },
  { key: "niagara", title: "Niagara", icon: Server, hint: "A new station from the I/O plan; tags written into a copy of an existing one, only when you confirm" },
  { key: "cost", title: "Cost", icon: Receipt, hint: "What the models cost: per step, job and model, per 1,000 points, every call, against the other buildings" },
  { key: "documents", title: "Documents", icon: FolderOpen, hint: "Every document of the project" },
  { key: "sketches", title: "Sketches", icon: PenTool, hint: "A hand sketch, single line or riser, read as units and links" },
  { key: "notes", title: "Notes", icon: StickyNote, hint: "Tribal knowledge on the building, its units and points" },
  { key: "project-tribal", title: "Tribal knowledge", icon: Users, hint: "Notes, rules and an interview for this building" },
  { key: "memory", title: "Memory", icon: Brain, hint: "What applies here and what this project taught" },
];

// The project's pages in five groups, so the tabs fit on one row: the group, then its pages (ux-review K2). A group
// opens on the page last used in it.
export type PageGroup = { id: string; title: string; hint: string; pages: string[] };
export const PROJECT_GROUPS: PageGroup[] = [
  { id: "building", title: "Building", hint: "The building and its equipment: in 3D, on a map, as a tree and a graph",
    pages: ["twin", "location", "tree", "graph", "equipment", "plant"] },
  { id: "review", title: "Review", hint: "What the machine proposed, and what a revised document changes",
    pages: ["review", "changes"] },
  { id: "engineering", title: "Engineering", hint: "Points, sequences, graphics and the flat tables",
    pages: ["points", "sequences", "graphics", "data"] },
  { id: "deliver", title: "Deliver", hint: "The files to ship, the Niagara station and what the models cost",
    pages: ["outputs", "niagara", "cost"] },
  { id: "knowledge", title: "Knowledge", hint: "The documents, sketches, notes and what this project taught",
    pages: ["documents", "sketches", "notes", "project-tribal", "memory"] },
];

/** The group a project page belongs to. */
export const groupOf = (page: string) => PROJECT_GROUPS.find((g) => g.pages.includes(page)) ?? PROJECT_GROUPS[0];

// In the Streamlit order (knowledge model first); Memory is new here.
export const SHARED: Item[] = [
  { key: "km", title: "Knowledge model", icon: BookOpen, hint: "The shared model, measured on a project" },
  { key: "tribal", title: "Tribal knowledge", icon: Users, hint: "Conventions proposed from review fixes, to approve or reject" },
  { key: "equipment-library", title: "Equipment library", icon: Package, hint: "OEM equipment and their point lists, shared by every project" },
  { key: "memory", title: "Memory", icon: Brain, hint: "What the app learned from your work, for every project" },
];

// The Documentation area (web/src/docs): one tab, the user guide; its sections are listed inside the page.
export const DOCS: Item[] = [
  { key: "docs", title: "User guide", icon: BookOpen, hint: "How to use Graph Builder: setup, review, outputs, the agent and its commands" },
];

export type AreaKey = "overview" | "projects" | "shared" | "docs";
export type Area = { key: AreaKey; title: string; sub: string; items: Item[]; home: string };

// The menu's three entries; `sub` is the line beside the area's title (Streamlit's AREA_SUBTITLES).
export const AREAS: Area[] = [
  { key: "overview", title: "Overview", home: "/idea", items: OVERVIEW,
    sub: "Why a knowledge graph of the building matters, how it is built, and what a complete one looks like." },
  { key: "projects", title: "Projects", home: "/projects", items: PROJECTS,
    sub: "Every building mapped into the knowledge graph, and a guided setup to add one." },
  { key: "shared", title: "Shared knowledge", home: "/km", items: SHARED,
    sub: "What every project reuses: the knowledge model, the team's tribal knowledge and the equipment library." },
  { key: "docs", title: "Documentation", home: "/docs", items: DOCS,
    sub: "How to use Graph Builder, step by step, and what each part does." },
];

/** The path of an area's page. */
export const itemPath = (area: AreaKey, it: Item) =>
  it.later !== undefined ? `/later/${it.key}` : area === "projects" ? (it.key === "projects" ? "/projects" : "/setup") : `/${it.key}`;

/** The area a path belongs to. */
export function areaOf(pathname: string): AreaKey {
  if (/^\/(p|projects|setup)(\/|$)/.test(pathname)) return "projects";
  const first = pathname.split("/")[1] ?? "";
  if (first === "docs") return "docs";
  if (first === "memory" || SHARED.some((i) => i.key === first)) return "shared";
  if (first === "later") {
    const k = pathname.split("/")[2];
    if (SHARED.some((i) => i.key === k)) return "shared";
  }
  return "overview";
}

/** Is this path one of the area's own pages? Only those are remembered as "where the person left the area": `/` and
 * unknown paths redirect, and remembering them sent the Overview link to Projects (ux-review F1). */
export function areaOwns(area: AreaKey, pathname: string): boolean {
  const [, first = "", second = ""] = pathname.split("/");
  if (area === "projects") return /^\/(p|projects|setup)(\/|$)/.test(pathname);
  const items = area === "overview" ? OVERVIEW : SHARED;
  if (first === "later") return items.some((i) => i.key === second);
  if (area === "shared" && first === "memory") return true;
  return items.some((i) => i.key === first);
}

export const ALL_PAGES = [...OVERVIEW, ...PROJECTS, ...SHARED];
export const ALL_LATER = [...OVERVIEW, ...PROJECT_PAGES, ...SHARED].filter((i) => i.later !== undefined);

export const projectPath = (project: string, page = "twin") => `/p/${project}/${page}`;
export const DOC_ICON = FileText;
