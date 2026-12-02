// One agent answer as Markdown, with [[id]] *trust* citations as chips (loaded on demand by Dock.tsx).
import { memo, useMemo, type ReactNode } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";

const CITE = /\[\[([^\]]+)\]\](?:\s*\*(verified|agreed|stated|accepted|likely|unsure)\*)?/g;
const TRUST: Record<string, string> = { verified: "good", agreed: "good", stated: "violet", accepted: "accent", likely: "accent", unsure: "warn" };

/** A citation's chip text: its name from the graph when the answer brought one (`labels`), else the id made
 * readable: "rel:unit:AHU1|feeds|unit:VAV12" → "AHU1 feeds VAV12", "pt:TROOPD-NAE01/AV-3" → "AV-3" (ux-review C2). */
function citeLabel(id: string, labels?: Record<string, string>) {
  const named = labels?.[id];
  const bare = (x: string) => {
    const b = x.replace(/^(eq|pt|loc|ctl|net|src|seq|issue|check|rel|m|skill|unit|zone|space|sys|equip):/, "");
    return b.split("/").pop() ?? b;
  };
  let out = named;
  if (!out && id.startsWith("rel:")) {
    const [a, rel, b] = id.slice(4).split("|");
    if (b) out = `${bare(a)} ${rel.replace(/([a-z])([A-Z])/g, "$1 $2").toLowerCase()} ${bare(b)}`;
  }
  out = out ?? bare(id);
  return out.length > 48 ? out.slice(0, 46) + "…" : out;
}

/** [[id]] *trust* → a link the Markdown renderer turns into a citation chip. */
function withCites(text: string, labels?: Record<string, string>) {
  return text.replace(CITE, (_, id: string, trust?: string) =>
    `[${citeLabel(id, labels).replace(/[[\]]/g, "")}](#cite:${encodeURIComponent(id)}${trust ? `:${trust}` : ""})`);
}

type Props = {
  text: string; bad?: string[]; labels?: Record<string, string>;
  /** the turn the answer belongs to, handed back with each click, so `onCite` can stay one stable function */
  mark: object; onCite: (mark: object, id: string) => void; onLink?: (to: string) => void;
};

// Memoised, with stable props from the dock: typing in the message box no longer re-renders every answer and its
// chips (ux-review S9: about 51 DOM changes per key with three answers).
const Answer = memo(function Answer({ text, bad, labels, mark, onCite, onLink }: Props) {
  const md = useMemo(() => withCites(text, labels), [text, labels]);
  const components = useMemo(() => ({
    a: ({ href, children }: { href?: string; children?: ReactNode }) => {
      if (href?.startsWith("#cite:")) {
        const [, enc, trust] = href.match(/^#cite:([^:]+)(?::(\w+))?$/) ?? [];
        const id = decodeURIComponent(enc ?? "");
        const struck = bad?.includes(id);
        return (
          <button
            className={`cite ${TRUST[trust ?? ""] ?? ""}${struck ? " struck" : ""}`}
            title={`${labels?.[id] ? `${labels[id]} · ` : ""}${trust ? `${trust} · ` : ""}${struck ? "not in any tool result · " : ""}${/^(src|seq|issue|rel):/.test(id) ? "open where it was read" : "show it"}`}
            onClick={() => onCite(mark, id)}
          >
            {children}
            {trust && <i>{trust}</i>}
          </button>
        );
      }
      // a link inside the app (a slash command's "Open the review for AHU-2"): open it here, no new tab
      if (href?.startsWith("/") && onLink) return <a href={href} onClick={(e) => { e.preventDefault(); onLink(href); }}>{children}</a>;
      return <a href={href} target="_blank" rel="noreferrer">{children}</a>;
    },
  }), [bad, labels, mark, onCite, onLink]);
  return (
    <div className="md">
      <ReactMarkdown remarkPlugins={[remarkGfm]} urlTransform={(u) => u} components={components}>
        {md}
      </ReactMarkdown>
    </div>
  );
});


export default Answer;
