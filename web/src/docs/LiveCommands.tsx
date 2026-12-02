// The commands as the app has them right now, read from GET /api/agent/commands (the same list the `/` menu in the
// agent dock shows). An edit approved on Shared knowledge › Memory › Commands shows here at once, with its version.
// A docs page puts it where its Markdown has a ```live-commands block.
import { Link } from "react-router";
import { useSlashCommands } from "../dock/commands";
import { Spinner } from "../ui";

const WHO: Record<string, string> = { rules: "Rules (no model)", agent: "Rules gather, the model explains" };

export function LiveCommands() {
  const { data, error, isLoading } = useSlashCommands();
  if (isLoading) return <div className="row small mute doc-live"><Spinner size={14} /> Reading the commands from the app…</div>;
  if (error || !data) {
    return (
      <div className="note warn doc-live">
        The live list could not be read ({(error as Error | null)?.message ?? "no answer"}). The commands described on this
        page are the defaults; Shared knowledge › Memory › Commands shows the current ones.
      </div>
    );
  }
  return (
    <div className="doc-live">
      <div className="card doc-table">
        <table className="plain">
          <thead>
            <tr><th>Command</th><th>What it does</th><th>Answered by</th><th>Version</th></tr>
          </thead>
          <tbody>
            {data.commands.map((c) => (
              <tr key={c.name}>
                <td className="nowrap"><code className="doc-code">/{c.name}{c.usage ? ` ${c.usage}` : ""}</code></td>
                <td>{c.description}</td>
                <td className="small mute">{WHO[c.answer] ?? c.answer}</td>
                <td className="small mute nowrap">
                  {c.builtin ? "Built in" : `v${c.version}`}
                  {c.source === "edit" && <span className="badge violet doc-badge">edited</span>}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="xs mute doc-caption">
        Read live from the app, so an edit approved on <Link to="/memory?tab=commands">Memory › Commands</Link> shows here
        straight away. “Edited” means the text in use is an approved edit, not the default file.
      </p>
    </div>
  );
}
