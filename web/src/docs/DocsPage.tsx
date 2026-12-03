// Documentation: how to use Graph Builder, as text, in the way developer docs read (OpenAI, Stripe, Anthropic).
// The sections on the left (with a search over every section and heading), the reading column in the middle, and
// "On this page" on the right when there is room. Each section is a Markdown file next to this one; its address is
// /docs/<slug> and each heading has an anchor (#id), so any part of the docs can be linked.
//
// Conventions the Markdown files may use, on top of plain Markdown and GitHub tables:
//   `kbd:⌘K`                   a key, drawn as the app's .kbd pill
//   [Review](/p/@project/review)  a page of the open project (else the last one opened; else All projects)
//   > text                     a note, drawn as the app's .note
//   ```live-commands           the commands as the app has them now (LiveCommands.tsx)
//   ```diagram-pipeline, ```diagram-stack   the Architecture section's two drawings (ArchDiagram.tsx)
import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { Link, Navigate, useLocation, useNavigate, useParams } from "react-router";
import ReactMarkdown, { type Components } from "react-markdown";
import remarkGfm from "remark-gfm";
import { ArrowLeft, ArrowRight, Check, Copy, Info, Link2, Search, X } from "lucide-react";
import { useApp, useKeys, usePublishScreen } from "../state";
import { useActiveProject } from "../shell/Shell";
import { Page } from "../shell/PageLayout";
import { DOC_GROUPS, DOC_SECTIONS, docPath } from "./sections";
import { headings, plainText, search, type Heading } from "./md";
import { LiveCommands } from "./LiveCommands";
import { ArchDiagram } from "./ArchDiagram";
import "./docs.css";

const FILES = import.meta.glob("./*.md", { query: "?raw", import: "default", eager: true }) as Record<string, string>;
const TEXT: Record<string, string> = Object.fromEntries(DOC_SECTIONS.map((s) => [s.slug, FILES[`./${s.slug}.md`] ?? ""]));
const HEADS: Record<string, Heading[]> = Object.fromEntries(DOC_SECTIONS.map((s) => [s.slug, headings(TEXT[s.slug])]));
const INDEX = DOC_SECTIONS.map((s) => ({ slug: s.slug, title: s.title, group: s.group, heads: HEADS[s.slug], text: plainText(TEXT[s.slug]) }));

/** Copy to the clipboard; where the Clipboard API is refused (an embedded browser, no permission), select the text in
 * a hidden field and copy that instead. */
async function copyText(text: string): Promise<boolean> {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    const ta = document.createElement("textarea");
    ta.value = text;
    ta.setAttribute("readonly", "");
    ta.style.position = "fixed";
    ta.style.opacity = "0";
    document.body.appendChild(ta);
    ta.select();
    let ok = false;
    try {
      ok = document.execCommand("copy");
    } catch {
      ok = false;
    }
    ta.remove();
    return ok;
  }
}

/** The scroll container of every page (the shell's main column). */
const scroller = () => document.getElementById("main");

export function DocsPage() {
  const { section = "" } = useParams();
  const loc = useLocation();
  const sec = DOC_SECTIONS.find((s) => s.slug === section);
  const heads = sec ? HEADS[sec.slug] : [];
  usePublishScreen({ page: "docs", title: sec ? `${sec.title} · Documentation` : "Documentation" });
  const active = useActiveHeading(heads, sec?.slug ?? "");

  // a new section opens at its top, or at the heading in the address
  useEffect(() => {
    const id = decodeURIComponent(loc.hash.slice(1));
    const go = () => {
      const el = id ? document.getElementById(id) : null;
      if (el) el.scrollIntoView({ block: "start" });
      else scroller()?.scrollTo({ top: 0 });
    };
    const raf = requestAnimationFrame(go);
    return () => cancelAnimationFrame(raf);
  }, [sec?.slug, loc.hash]);

  if (!sec) return <Navigate to={docPath(DOC_SECTIONS[0].slug)} replace />;
  const i = DOC_SECTIONS.indexOf(sec);
  const prev = DOC_SECTIONS[i - 1];
  const next = DOC_SECTIONS[i + 1];

  return (
    <Page className="docs-page">
      <div className="docs-wrap">
        <div className="docs">
          <DocsNav current={sec.slug} />
          <article className="docs-body" aria-labelledby="doc-title">
            <div className="doc-crumb xs">{sec.group}</div>
            <Doc md={TEXT[sec.slug]} heads={heads} />
            <nav className="doc-pager" aria-label="Previous and next section">
              {prev ? (
                <Link className="card doc-pager-link" to={docPath(prev.slug)}>
                  <span className="xs mute row" style={{ gap: 4 }}><ArrowLeft size={13} /> Previous</span>
                  <span>{prev.title}</span>
                </Link>
              ) : <span />}
              {next && (
                <Link className="card doc-pager-link next" to={docPath(next.slug)}>
                  <span className="xs mute row" style={{ gap: 4 }}>Next <ArrowRight size={13} /></span>
                  <span>{next.title}</span>
                </Link>
              )}
            </nav>
            <p className="xs mute doc-source">
              This page is <code className="doc-code">web/src/docs/{sec.slug}.md</code> in the repository. Edit it there; the
              change shows after the next deploy.
            </p>
          </article>
          <Toc heads={heads} active={active} />
        </div>
      </div>
    </Page>
  );
}

// the sections and the search (left) ---------------------------------------------------------------------------------

function DocsNav({ current }: { current: string }) {
  const nav = useNavigate();
  const [q, setQ] = useState("");
  const box = useRef<HTMLInputElement>(null);
  const hits = useMemo(() => search(q, INDEX), [q]);
  useKeys({ "/": () => box.current?.focus() }, []);
  const open = (to: string) => {
    setQ("");
    nav(to);
  };
  return (
    <aside className="docs-nav" aria-label="Documentation sections">
      <div className="input-icon docs-search">
        <Search size={14} />
        <input
          ref={box}
          className="input"
          type="search"
          placeholder="Search the docs"
          aria-label="Search the docs"
          value={q}
          onChange={(e) => setQ(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Escape") { setQ(""); e.currentTarget.blur(); }
            if (e.key === "Enter" && hits[0]) open(docPath(hits[0].slug, hits[0].anchor));
          }}
        />
        {q ? (
          <button className="btn ghost icon sm docs-search-clear" onClick={() => setQ("")} title="Clear the search" aria-label="Clear the search"><X size={13} /></button>
        ) : <span className="kbd docs-search-key" aria-hidden="true">/</span>}
      </div>

      {q.trim() ? (
        <div className="docs-hits" role="list" aria-label="Search results">
          {hits.length === 0 && <div className="small mute docs-none">Nothing matches “{q.trim()}”.</div>}
          {hits.map((h, k) => (
            <Link key={k} role="listitem" className="docs-hit" to={docPath(h.slug, h.anchor)} onClick={() => setQ("")}>
              <span className="docs-hit-title">{h.title}</span>
              <span className="xs mute">{h.anchor ? h.section : h.group}</span>
              {h.snippet && <span className="xs mute docs-hit-snip">{h.snippet}</span>}
            </Link>
          ))}
        </div>
      ) : (
        <>
          <label className="docs-select">
            <span className="sr-only">Section</span>
            <select className="input" value={current} onChange={(e) => open(docPath(e.target.value))}>
              {DOC_GROUPS.map((g) => (
                <optgroup key={g} label={g}>
                  {DOC_SECTIONS.filter((s) => s.group === g).map((s) => <option key={s.slug} value={s.slug}>{s.title}</option>)}
                </optgroup>
              ))}
            </select>
          </label>
          <nav className="docs-list">
            {DOC_GROUPS.map((g) => (
              <div key={g} className="docs-group">
                <div className="docs-group-title">{g}</div>
                {DOC_SECTIONS.filter((s) => s.group === g).map((s) => (
                  <Link key={s.slug} to={docPath(s.slug)} className={`docs-link${s.slug === current ? " on" : ""}`}
                    aria-current={s.slug === current ? "page" : undefined}>
                    {s.title}
                  </Link>
                ))}
              </div>
            ))}
          </nav>
        </>
      )}
    </aside>
  );
}

// on this page (right) -----------------------------------------------------------------------------------------------

function Toc({ heads, active }: { heads: Heading[]; active: string | null }) {
  const nav = useNavigate();
  if (heads.length < 2) return <div className="docs-toc" />;
  return (
    <nav className="docs-toc" aria-label="On this page">
      <div className="docs-group-title">On this page</div>
      {heads.map((h) => (
        <a key={h.id} href={`#${h.id}`} className={`docs-toc-link l${h.level}${active === h.id ? " on" : ""}`}
          onClick={(e) => { e.preventDefault(); nav({ hash: h.id }, { replace: true }); document.getElementById(h.id)?.scrollIntoView({ block: "start" }); }}>
          {h.text}
        </a>
      ))}
    </nav>
  );
}

/** The heading the reader is in: the last one above the top quarter of the scroll area. */
function useActiveHeading(heads: Heading[], key: string) {
  const [active, setActive] = useState<string | null>(null);
  useEffect(() => {
    const el = scroller();
    if (!el) return;
    let raf = 0;
    const on = () => {
      cancelAnimationFrame(raf);
      raf = requestAnimationFrame(() => {
        const top = el.getBoundingClientRect().top + el.clientHeight * 0.25;
        let cur: string | null = null;
        for (const h of heads) {
          const n = document.getElementById(h.id);
          if (n && n.getBoundingClientRect().top <= top) cur = h.id;
        }
        // at the very bottom, the last heading is the one being read
        if (el.scrollTop + el.clientHeight >= el.scrollHeight - 4 && heads.length) cur = heads[heads.length - 1].id;
        setActive(cur);
      });
    };
    on();
    el.addEventListener("scroll", on, { passive: true });
    window.addEventListener("resize", on);
    return () => { cancelAnimationFrame(raf); el.removeEventListener("scroll", on); window.removeEventListener("resize", on); };
  }, [key, heads]);
  return active;
}

// the Markdown -------------------------------------------------------------------------------------------------------

type HNode = { type: string; value?: string; tagName?: string; properties?: Record<string, unknown>; children?: HNode[]; position?: { start: { line: number } } };
const hastText = (n?: HNode): string => (!n ? "" : n.type === "text" ? n.value ?? "" : (n.children ?? []).map(hastText).join(""));

function Doc({ md, heads }: { md: string; heads: Heading[] }) {
  const project = useActiveProject();
  const nav = useNavigate();
  const { toast } = useApp();
  const byLine = useMemo(() => new Map(heads.map((h) => [h.line, h.id])), [heads]);

  const components = useMemo<Components>(() => {
    const heading = (level: 2 | 3) => ({ node, children }: { node?: unknown; children?: ReactNode }) => {
      const n = node as HNode | undefined;
      const id = byLine.get(n?.position?.start.line ?? -1) ?? "";
      const Tag = level === 2 ? "h2" : "h3";
      return (
        <Tag id={id || undefined} className={`doc-h doc-h${level}`}>
          {children}
          {id && (
            <a href={`#${id}`} className="doc-anchor" aria-label="Link to this heading" title="Copy the link to this heading"
              onClick={(e) => {
                e.preventDefault();
                nav({ hash: id }, { replace: true });
                document.getElementById(id)?.scrollIntoView({ block: "start" });
                const url = `${window.location.origin}${window.location.pathname}#${id}`;
                copyText(url).then((ok) => toast(ok ? "Link copied" : "The address bar has the link to this heading"));
              }}>
              <Link2 size={15} />
            </a>
          )}
        </Tag>
      );
    };
    return {
      h1: ({ children }) => <h1 id="doc-title" className="doc-title">{children}</h1>,
      h2: heading(2),
      h3: heading(3),
      a: ({ href = "", children }) => {
        const to = href.startsWith("/p/@project/") ? (project ? href.replace("/p/@project/", `/p/${project}/`) : "/projects") : href;
        if (to.startsWith("/")) return <Link to={to}>{children}</Link>;
        if (to.startsWith("#")) return <a href={to} onClick={(e) => { e.preventDefault(); nav({ hash: to.slice(1) }); }}>{children}</a>;
        return <a href={to} target="_blank" rel="noreferrer">{children}</a>;
      },
      code: ({ children }) => {
        const s = typeof children === "string" ? children : Array.isArray(children) && children.every((c) => typeof c === "string") ? children.join("") : null;
        if (s?.startsWith("kbd:")) return <span className="kbd doc-kbd">{s.slice(4)}</span>;
        return <code className="doc-code">{children}</code>;
      },
      pre: ({ node }) => {
        const code = (node as HNode | undefined)?.children?.find((c) => c.tagName === "code");
        const cls = (code?.properties?.className as string[] | undefined) ?? [];
        const lang = cls.find((c) => c.startsWith("language-"))?.slice(9) ?? "";
        if (lang === "live-commands") return <LiveCommands />;
        if (lang === "diagram-pipeline" || lang === "diagram-stack") return <ArchDiagram kind={lang === "diagram-pipeline" ? "pipeline" : "stack"} />;
        return <CodeBlock lang={lang} text={hastText(code).replace(/\n$/, "")} />;
      },
      table: ({ children }) => <div className="card doc-table"><table className="plain">{children}</table></div>,
      blockquote: ({ children }) => <div className="note doc-note"><Info size={15} /><div className="grow">{children}</div></div>,
    };
  }, [byLine, project, nav, toast]);

  return (
    <div className="doc">
      <ReactMarkdown remarkPlugins={[remarkGfm]} components={components}>{md}</ReactMarkdown>
    </div>
  );
}

const LANG: Record<string, string> = { bash: "Shell", sh: "Shell", text: "Type in the agent", json: "JSON", yaml: "YAML", md: "Markdown", markdown: "Markdown" };

function CodeBlock({ lang, text }: { lang: string; text: string }) {
  const { toast } = useApp();
  const [done, setDone] = useState(false);
  useEffect(() => {
    if (!done) return;
    const t = setTimeout(() => setDone(false), 1600);
    return () => clearTimeout(t);
  }, [done]);
  return (
    <div className="doc-pre">
      <div className="doc-pre-bar">
        <span className="doc-pre-lang">{LANG[lang] ?? (lang || "Text")}</span>
        <button className="btn ghost sm doc-copy" onClick={() => copyText(text).then((ok) => (ok ? setDone(true) : toast("Could not copy: select the text instead")))}
          aria-label="Copy to the clipboard">
          {done ? <><Check size={13} /> Copied</> : <><Copy size={13} /> Copy</>}
        </button>
      </div>
      <pre><code>{text}</code></pre>
    </div>
  );
}
