// The left menu: the same pages as the Streamlit app (src/projectmodel/app/main.py), in the same groups. Pages that
// have moved open here; the others say so and open in the current app until they move (`later`).
import {
  Bot, BookOpen, Box, Brain, FileOutput, Building2, Factory, CheckCheck, GitCompare, CircleCheckBig, Cpu, FileText, FolderOpen, Gauge, Layers, ListTree, MapPin,
  Network, Orbit, Package, PenTool, Plus, Route, Server, Shapes, Sparkles, StickyNote, Table2, Target, Users, Workflow, Zap, type LucideIcon,
} from "lucide-react";

export const STREAMLIT = (import.meta.env.VITE_STREAMLIT_URL as string | undefined) ?? "https://bms-ontology-graph-twin.streamlit.app";

export type Item = { key: string; title: string; icon: LucideIcon; later?: string; hint?: string };

export const OVERVIEW: Item[] = [
  { key: "idea", title: "The idea", icon: Sparkles, hint: "First the graph, then the agents" },
  { key: "why", title: "Why it matters", icon: Zap },
  { key: "how", title: "How it works", icon: Workflow },
  { key: "architecture", title: "Architecture", icon: Network },
  { key: "ontology", title: "Ontology", icon: Shapes },
  { key: "roadmap", title: "Roadmap", icon: Route },
  { key: "complete", title: "Complete graph", icon: CircleCheckBig },
  { key: "accuracy", title: "Accuracy", icon: Target, hint: "Per AI job: right on its own against the 85% floor, the auto-accept band, model and cost" },
  { key: "tour", title: "Agent tour", icon: Bot },
];

export const PROJECTS: Item[] = [
  { key: "projects", title: "All projects", icon: Building2 },
  { key: "setup", title: "Add a building", icon: Plus },
];

// One project's pages, in the Streamlit order; Review is new here (it was inside the setup and the tree).
export const PROJECT_PAGES: Item[] = [
  { key: "twin", title: "Digital twin", icon: Layers, hint: "The building in 3D" },
  { key: "location", title: "Location", icon: MapPin, hint: "Where the building is, on a map, and who confirmed it" },
  { key: "tree", title: "Tree", icon: ListTree, hint: "Equipment, points and provenance" },
  { key: "graph", title: "Graph 3D", icon: Orbit, hint: "The knowledge graph in 3D" },
  { key: "equipment", title: "Equipments", icon: Box, hint: "One unit at a time, its points pinned" },
  { key: "plant", title: "Plant view", icon: Factory, hint: "The water plant and the air side it serves, every point pinned" },
  { key: "sketches", title: "Sketches", icon: PenTool, hint: "A hand sketch, single line or riser, read as units and links" },
  { key: "review", title: "Review", icon: CheckCheck, hint: "Accept, fix or reject what the machine proposed" },
  { key: "points", title: "Point schedule", icon: Cpu, hint: "Points, controllers and what to order (I/O plan)" },
  { key: "graphics", title: "Graphics", icon: Gauge, hint: "Graphics made from the graph: coverage, floors, water and air side" },
  { key: "sequences", title: "Sequences", icon: Workflow, hint: "Sequences of operation linked to the graph, read or simulated" },
  { key: "data", title: "Data tables", icon: Table2, hint: "Points, equipment and links, flat, with their provenance" },
  { key: "documents", title: "Documentation", icon: FolderOpen, hint: "Every document of the project" },
  { key: "changes", title: "Changes", icon: GitCompare, hint: "A revised document: what it changes and what it touches" },
  { key: "outputs", title: "Outputs", icon: FileOutput, hint: "Every file to ship, in the contractor's format, with what is still unconfirmed" },
  { key: "niagara", title: "Niagara", icon: Server, hint: "A new station from the I/O plan; tags written into a copy of an existing one, only when you confirm" },
  { key: "notes", title: "Notes", icon: StickyNote, hint: "Tribal knowledge on the building, its units and points" },
  { key: "project-tribal", title: "Tribal knowledge", icon: Users, hint: "Notes, rules and an interview for this building" },
  { key: "memory", title: "Memory", icon: Brain, hint: "What applies here and what this project taught" },
];

export const SHARED: Item[] = [
  { key: "memory", title: "Memory", icon: Brain, hint: "What the app learned from your work, for every project" },
  { key: "km", title: "Knowledge model", icon: BookOpen, hint: "The shared model, measured on a project" },
  { key: "tribal", title: "Tribal knowledge", icon: Users, hint: "Conventions proposed from review fixes, to approve or reject" },
  { key: "equipment-library", title: "Equipment library", icon: Package, hint: "OEM equipment and their point lists, shared by every project" },
];

export const ALL_LATER = [...OVERVIEW, ...PROJECT_PAGES, ...SHARED].filter((i) => i.later !== undefined);

export const projectPath = (project: string, page = "twin") => `/p/${project}/${page}`;
export const DOC_ICON = FileText;
