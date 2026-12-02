// One agent answer as Markdown, with [[id]] *trust* citations as chips (loaded on demand by Dock.tsx).
import { memo, useMemo } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";

const CITE = /\[\[([^\]]+)\]\](?:\s*\*(verified|agreed|stated|accepted|likely|unsure)\*)?/g;
const TRUST: Record<string, string> = { verified: "good", agreed: "good", stated: "violet", accepted: "accent", likely: "accent", unsure: "warn" };

function citeLabel(id: string) {
  const bare = id.replace(/^(eq|pt|loc|ctl|net|src|seq|issue|check|rel|m|skill):/, "");
  const last = bare.split("/").pop() ?? bare;
  return last.length > 42 ? last.slice(0, 40) + "…" : last;
}

/** [[id]] *trust* → a link the Markdown renderer turns into a citation chip. */
function withCites(text: string) {
  return text.replace(CITE, (_, id: string, trust?: string) => `[${citeLabel(id)}](#cite:${encodeURIComponent(id)}${trust ? `:${trust}` : ""})`);
}

const Answer = memo(function Answer({ text, bad, onCite, onLink }: { text: string; bad?: string[]; onCite: (id: string) => void; onLink?: (to: string) => void }) {
  const md = useMemo(() => withCites(text), [text]);
  return (
    <div className="md">
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        urlTransform={(u) => u}
        components={{
          a: ({ href, children }) => {
            if (href?.startsWith("#cite:")) {
              const [, enc, trust] = href.match(/^#cite:([^:]+)(?::(\w+))?$/) ?? [];
              const id = decodeURIComponent(enc ?? "");
              const struck = bad?.includes(id);
              return (
                <button
                  className={`cite ${TRUST[trust ?? ""] ?? ""}${struck ? " struck" : ""}`}
                  title={`${id}${trust ? ` · ${trust}` : ""}${struck ? " · not in any tool result" : ""} · ${/^(src|seq|issue|rel):/.test(id) ? "open where it was read" : "show it"}`}
                  onClick={() => onCite(id)}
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
        }}
      >
        {md}
      </ReactMarkdown>
    </div>
  );
});


export default Answer;
