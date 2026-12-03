// The Documentation area's sections, in reading order. Each one is a Markdown file next to this one
// (web/src/docs/<slug>.md) and has its own address, /docs/<slug>, so a link to it can be shared. The text lives only
// in the Markdown files; this list holds the titles, so the menu and the command palette can name the sections
// without loading the text (DocsPage.tsx loads it).

export type DocSection = {
  slug: string;
  title: string;
  group: DocGroup;
  /** Extra words the command palette matches on. */
  keywords?: string;
};

export const DOC_GROUPS = ["Get started", "Use the app", "The agent", "Knowledge and quality", "How it is built", "Reference"] as const;
export type DocGroup = (typeof DOC_GROUPS)[number];

export const DOC_SECTIONS: DocSection[] = [
  { slug: "introduction", title: "Introduction", group: "Get started", keywords: "about what is graph builder" },
  { slug: "quickstart", title: "Quickstart", group: "Get started", keywords: "alpha demo example first steps" },
  { slug: "concepts", title: "Key concepts", group: "Get started", keywords: "graph knowledge model provenance confidence status" },
  { slug: "guided-setup", title: "Guided setup", group: "Use the app", keywords: "add a building documents plans schedules submittal bms" },
  { slug: "review", title: "Reviewing facts", group: "Use the app", keywords: "accept fix reject spot check auto confirm" },
  { slug: "project-views", title: "Project views", group: "Use the app", keywords: "tabs twin tree graph equipment plant" },
  { slug: "outputs", title: "Outputs and deliverables", group: "Use the app", keywords: "deliverables files point schedule niagara brick" },
  { slug: "agent", title: "The agent and voice", group: "The agent", keywords: "dock ask questions screen actions voice push to talk call" },
  { slug: "commands", title: "Commands", group: "The agent", keywords: "slash help troubleshoot explain check review" },
  { slug: "shared-knowledge", title: "Shared knowledge", group: "Knowledge and quality", keywords: "memory skills rules tribal library" },
  { slug: "accuracy-and-cost", title: "Accuracy and cost", group: "Knowledge and quality", keywords: "floor calibration model cost" },
  { slug: "architecture", title: "Architecture and models", group: "How it is built", keywords: "pipeline stack claude opus gemini vertex cloud run database rules llm" },
  { slug: "shortcuts", title: "Keyboard shortcuts", group: "Reference", keywords: "keys hotkeys" },
  { slug: "glossary", title: "Glossary", group: "Reference", keywords: "words vocabulary terms" },
  { slug: "faq", title: "FAQ", group: "Reference", keywords: "questions help" },
];

export const docPath = (slug: string, anchor?: string) => `/docs/${slug}${anchor ? `#${anchor}` : ""}`;
