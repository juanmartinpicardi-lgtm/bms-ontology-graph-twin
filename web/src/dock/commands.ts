// Slash commands in the agent chat (backlog item 17). The list comes from GET /api/agent/commands (help first, then
// the active commands); a command runs with POST /api/agent/command (agent/commands.py on the server). What "the
// selection" is on each page comes from the screen the page publishes (usePublishScreen), so the hint under the
// composer says what a command will run on before it runs.
import { useQuery } from "@tanstack/react-query";
import { get } from "../api/client";
import type { Screen } from "../state";

export type SlashCommand = {
  name: string;
  description: string;
  usage: string;
  version: number;
  builtin: boolean;
  editable: boolean;
  context: string[];
  skills: string[];
  answer: "agent" | "rules";
  source: "file" | "edit";
};

export function useSlashCommands(enabled = true) {
  return useQuery({
    queryKey: ["slash-commands"],
    queryFn: () => get<{ commands: SlashCommand[]; selection: Record<string, string> }>("/api/agent/commands"),
    staleTime: 60_000,
    enabled,
  });
}

/** "/check AHU-2" -> {name: "check", args: "AHU-2"}; "/" -> {name: "", args: ""}; not a command -> null. */
export function parseSlash(text: string): { name: string; args: string } | null {
  const s = text.trim();
  if (!s.startsWith("/") || s.startsWith("//")) return null;
  const m = /^\/([A-Za-z][\w-]*)?\s*([\s\S]*)$/.exec(s);
  if (!m) return null;
  return { name: (m[1] ?? "").toLowerCase(), args: m[2].replace(/\s+/g, " ").trim() };
}

/** The `/` list is open while the person is still typing the command's name: "/", "/che", never "/check AHU". */
export function slashQuery(text: string): string | null {
  const m = /^\/([\w-]*)$/.exec(text);
  return m ? m[1].toLowerCase() : null;
}

/** Commands matching what was typed: names that start with it first, then names or descriptions that contain it. */
export function matchCommands(all: SlashCommand[], q: string): SlashCommand[] {
  if (!q) return all;
  const starts = all.filter((c) => c.name.startsWith(q));
  const has = all.filter((c) => !starts.includes(c) && (c.name.includes(q) || c.description.toLowerCase().includes(q)));
  return [...starts, ...has];
}

// Words that describe a symptom, not an item (agent/commands.py SYMPTOM, the same list): "/troubleshoot too cold"
// runs on the selection, for that symptom.
const SYMPTOM = new RegExp(
  "\\b(too|very|a bit|running|runs|is|are|feels?|it'?s|warm|hot|heat(?:ing)?|cold|cool(?:ing)?|chilly|freezing|humid|" +
    "humidity|damp|dry|stuffy|drafty|draughty|noisy|loud|quiet|smell\\w*|odou?r|airflow|no air|low air|high|low|pressure|" +
    "alarm\\w*|fault\\w*|trip\\w*|off|on|not|cannot|can'?t|won'?t|doesn'?t|reach\\w*|setpoint|comfort\\w*|uncomfortable|" +
    "complain\\w*|swing\\w*|hunting|cycling|short-cycling|why|what|the|a|an|in|at|for|of|with|and|or|but)\\b",
  "gi",
);

/** What a command typed now will run on, in plain words (the server decides; this is the same rule, for the hint). */
export function runsOn(cmd: SlashCommand | undefined, args: string, screen: Screen): string {
  if (!cmd) return "";
  if (cmd.builtin) return "lists every command";
  const symptomOnly = !!args && cmd.usage.includes("[symptom]") && !args.replace(SYMPTOM, " ").trim();
  if (args && !symptomOnly) return /^(the\s+)?(whole\s+)?(building|site|everything)\b/i.test(args) ? "runs on the whole building" : `runs on “${args}”`;
  const why = symptomOnly ? `, for “${args}”` : "";
  if (!screen.project) return "needs a project open";
  const graph = (r?: { kind: string } | null) => !!r && !["sequence", "sketch", "site", "floor", "setup_step", "document"].includes(r.kind);
  if (graph(screen.focus)) return `runs on ${screen.focus!.label} (selected)${why}`;
  const sel = (screen.selection ?? []).filter(graph);
  if (sel.length === 1) return `runs on ${sel[0].label} (selected)${why}`;
  if (sel.length > 1) return `runs on the ${sel.length} selected${why}`;
  return `nothing selected: it will ask which item${why}`;
}
