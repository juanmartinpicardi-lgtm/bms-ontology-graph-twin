// Small helpers over the docs' Markdown text: the headings of a section (for "On this page" and the anchors), its
// plain text (for the search), and the search itself. No Markdown library here: the files are plain, and a heading's
// anchor is keyed by its line, so the renderer (DocsPage.tsx) and this list always agree.

export type Heading = { level: 2 | 3; text: string; id: string; line: number };

/** "Run `/check` on AHU-2" -> "run-check-on-ahu-2". */
export function slugify(text: string): string {
  return text
    .toLowerCase()
    .replace(/[`*_~]/g, "")
    .replace(/[^\p{L}\p{N}\s-]/gu, " ")
    .trim()
    .replace(/\s+/g, "-")
    .replace(/-+/g, "-");
}

/** The words a reader sees in a line of Markdown: no backticks, emphasis or link targets. */
export function inlineText(md: string): string {
  return md
    .replace(/!\[([^\]]*)\]\([^)]*\)/g, "$1")
    .replace(/\[([^\]]*)\]\([^)]*\)/g, "$1")
    .replace(/`kbd:([^`]+)`/g, "$1")
    .replace(/[`*_]/g, "")
    .trim();
}

/** The section's level-2 and level-3 headings, outside code blocks, each with a unique anchor. */
export function headings(md: string): Heading[] {
  const out: Heading[] = [];
  const seen = new Map<string, number>();
  let fence = false;
  md.split("\n").forEach((raw, i) => {
    if (/^\s*```/.test(raw)) fence = !fence;
    if (fence) return;
    const m = /^(##|###)\s+(.+?)\s*#*\s*$/.exec(raw);
    if (!m) return;
    const text = inlineText(m[2]);
    const base = slugify(text) || "section";
    const n = seen.get(base) ?? 0;
    seen.set(base, n + 1);
    out.push({ level: m[1].length as 2 | 3, text, id: n ? `${base}-${n + 1}` : base, line: i + 1 });
  });
  return out;
}

/** The section's text with the Markdown marks taken out, for the search. */
export function plainText(md: string): string {
  return md
    .split("\n")
    .filter((l) => !/^\s*```/.test(l) && !/^\s*\|?\s*:?-{3,}/.test(l))
    .map((l) => inlineText(l.replace(/^\s*(#{1,6}|>|[-*]|\d+\.)\s+/, "").replace(/\|/g, " ")))
    .join(" ")
    .replace(/\s+/g, " ");
}

export type Hit = { slug: string; section: string; group: string; anchor?: string; title: string; snippet?: string };

/** Every word of the query must appear. Headings that match come first in each section, then the section's own
 * title, then a line of its text around the first word found. */
export function search(
  q: string,
  docs: { slug: string; title: string; group: string; heads: Heading[]; text: string }[],
  limit = 30,
): Hit[] {
  const words = q.toLowerCase().split(/\s+/).filter(Boolean);
  if (!words.length) return [];
  const has = (s: string) => {
    const l = s.toLowerCase();
    return words.every((w) => l.includes(w));
  };
  const hits: Hit[] = [];
  for (const d of docs) {
    const heads = d.heads.filter((h) => has(h.text));
    const titled = has(`${d.title} ${d.group}`);
    if (titled) hits.push({ slug: d.slug, section: d.title, group: d.group, title: d.title });
    heads.forEach((h) => hits.push({ slug: d.slug, section: d.title, group: d.group, anchor: h.id, title: h.text }));
    if (!titled && !heads.length && has(d.text)) {
      const l = d.text.toLowerCase();
      const at = l.indexOf(words[0]);
      const from = Math.max(0, at - 50);
      const snippet = `${from > 0 ? "…" : ""}${d.text.slice(from, at + 90).trim()}…`;
      hits.push({ slug: d.slug, section: d.title, group: d.group, title: d.title, snippet });
    }
  }
  return hits.slice(0, limit);
}
