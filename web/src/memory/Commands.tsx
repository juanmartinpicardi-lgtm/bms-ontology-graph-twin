// The Commands tab of the Memory page (backlog item 17): the slash commands people type in the agent chat. Each shows
// its description, linked skills, what it runs on, how often it ran, its history, and Edit / Revert. An edit is a
// proposal: it runs only once a person approves it (here or in the Pending tab). /help is built in and not editable.
import { useState } from "react";
import { Link } from "react-router";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, ChevronDown, ChevronRight, Pencil, RotateCcw, Slash, X } from "lucide-react";
import { get, send } from "../api/client";
import { useApp } from "../state";
import { ErrorNote, Loading, codeWords, fmtWhen } from "../ui";

type Cmd = {
  name: string; description: string; usage: string; version: number; builtin: boolean; editable: boolean;
  context: string[]; skills: string[]; answer: "agent" | "rules"; source: "file" | "edit"; usage_count: number;
  last_run: string | null; pending: number; status: string; approved_by: string; method: string; gather?: string;
  outcomes?: Record<string, number>; cost_usd?: number; file_version?: number;
};
type Listing = { commands: Cmd[]; skills: { name: string; description: string; scope: string }[]; contexts: string[]; selection: Record<string, string> };
export type CommandEdit = {
  id: string; command: string; version: number; based_on: number; file_version: number; text: string; changed: string[]; why: string;
  status: "pending" | "approved" | "rejected" | "reverted" | "file"; proposed_by: string; created_at: string | null;
  decided_by?: string | null; decided_at?: string | null; reason?: string | null; in_use?: boolean; stale?: boolean; superseded?: boolean;
};
type Run = { id: number; version: number; project: string; person: string; args: string; target: string; via: string; outcome: string; cost_usd: number; seconds: number; at: string };
type Detail = Cmd & { body: string; text: string; history: CommandEdit[]; runs: Run[] };

const commandKeys = ["commands", "command", "commands-pending", "slash-commands"];
const ON: Record<string, string> = { equipment: "equipment", point: "points", room: "rooms", building: "the whole building" };
const PAGE: Record<string, string> = { Equipment_3D: "Equipments", tree: "Tree", Plant_view: "Plant view", "digital-twin": "Digital twin", Graph_3D: "Graph 3D", review: "Review", points: "Point schedule", sequences: "Sequences", "*": "Other pages" };

export function useCommandInvalidate() {
  const qc = useQueryClient();
  return () => commandKeys.forEach((k) => qc.invalidateQueries({ queryKey: [k] }));
}

export function Commands() {
  const { data, error } = useQuery({ queryKey: ["commands"], queryFn: () => get<Listing>("/api/commands") });
  const [open, setOpen] = useState<string | null>(null);
  if (error) return <ErrorNote error={error} />;
  if (!data) return <Loading what="Reading the commands" />;
  return (
    <>
      <p className="small mute" style={{ marginTop: 0 }}>
        What people type in the agent chat after <span className="slash-cmd">/</span>. A command runs on the item you name after it, or on what is selected on the page; it reads and explains, and anything it would change waits in Review as a proposal. An edit here runs only once a person approves it.
      </p>
      {data.commands.map((c) => <CommandRow key={c.name} c={c} listing={data} open={open === c.name} onToggle={() => setOpen(open === c.name ? null : c.name)} />)}
      <details className="card pad small" style={{ marginTop: 14 }}>
        <summary style={{ cursor: "pointer" }}><b>What “the selection” is on each page</b></summary>
        <table className="plain" style={{ marginTop: 8 }}>
          <tbody>
            {Object.entries(data.selection).map(([k, v]) => <tr key={k}><td style={{ width: 160 }}>{PAGE[k] ?? k}</td><td className="text2">{v}</td></tr>)}
          </tbody>
        </table>
      </details>
    </>
  );
}

function CommandRow({ c, listing, open, onToggle }: { c: Cmd; listing: Listing; open: boolean; onToggle: () => void }) {
  return (
    <div className={`mem-entry${open ? " open" : ""}`} id={`cmd-${c.name}`}>
      <button className="mem-entry-row" onClick={onToggle} aria-expanded={open}>
        {open ? <ChevronDown size={14} className="mute" style={{ marginTop: 3 }} /> : <ChevronRight size={14} className="mute" style={{ marginTop: 3 }} />}
        <Slash size={15} style={{ color: "var(--accent)", marginTop: 2, flex: "none" }} />
        <div className="grow" style={{ minWidth: 0 }}>
          <div><span className="slash-cmd">/{c.name}</span>{c.usage && <span className="mono small mute"> {c.usage}</span>} <span className="mute small">— {c.description}</span></div>
          <div className="mem-meta">
            {c.builtin ? <span>Built in · not editable</span> : <>
              <span>Runs on {c.context.map((x) => ON[x] ?? x).join(", ")}</span>
              <span>{c.answer === "rules" ? "Answered by rules (no model)" : "Rules gather, the model explains"}</span>
              <span>Skills: {c.skills.length ? c.skills.join(", ") : "none"}</span>
            </>}
            <span>Used {c.usage_count.toLocaleString()} {c.usage_count === 1 ? "time" : "times"}{c.last_run ? ` · last ${fmtWhen(c.last_run)}` : ""}</span>
          </div>
        </div>
        <div className="row" style={{ gap: 4, flex: "none" }}>
          {c.pending > 0 && <span className="badge warn">{c.pending} waiting</span>}
          {c.source === "edit" && <span className="badge accent">edited</span>}
          {!c.builtin && <span className="mono xs mute">v{c.version}</span>}
        </div>
      </button>
      {open && <CommandBody name={c.name} listing={listing} />}
    </div>
  );
}

function CommandBody({ name, listing }: { name: string; listing: Listing }) {
  const { toast } = useApp();
  const refresh = useCommandInvalidate();
  const { data, error } = useQuery({ queryKey: ["command", name], queryFn: () => get<Detail>(`/api/commands/${name}`) });
  const [editing, setEditing] = useState(false);
  const revert = useMutation({
    mutationFn: () => send<{ message: string }>("POST", `/api/commands/${name}/revert`, {}),
    onSuccess: (r) => { toast(r.message); refresh(); },
    onError: (e) => toast(`Not reverted: ${(e as Error).message}`),
  });
  if (error) return <div className="mem-entry-body"><ErrorNote error={error} /></div>;
  if (!data) return <div className="mem-entry-body"><Loading /></div>;
  const pending = data.history.filter((h) => h.status === "pending");
  return (
    <div className="mem-entry-body">
      {editing ? <EditForm d={data} listing={listing} onDone={() => setEditing(false)} /> : (
        <>
          <pre className="small cmd-text">{data.body}</pre>
          {!data.builtin && (
            <div className="row wrap" style={{ gap: 6 }}>
              {data.editable && <button className="btn sm" onClick={() => setEditing(true)}><Pencil size={13} /> Edit</button>}
              {data.source === "edit" && (
                <button className="btn sm" disabled={revert.isPending} title="Put the previous approved text back (or the file in git)"
                  onClick={() => window.confirm(`Revert /${name} from v${data.version} to the previous version?`) && revert.mutate()}>
                  <RotateCcw size={13} /> Revert to the previous version
                </button>
              )}
              <span className="xs mute">
                {data.source === "edit" ? `v${data.version}, an edit approved by ${data.approved_by || "a person"}` : `v${data.version}, the file knowledge/commands/${name}.md`}
              </span>
            </div>
          )}
        </>
      )}
      {pending.length > 0 && (
        <section>
          <div className="panel-title" style={{ marginBottom: 6 }}>Waiting for approval</div>
          {pending.map((e) => <PendingEdit key={e.id} e={e} />)}
        </section>
      )}
      {!data.builtin && <History rows={data.history.filter((h) => h.status !== "pending")} />}
      <section>
        <div className="panel-title" style={{ marginBottom: 6 }}>Last runs</div>
        {!data.runs.length ? <div className="small mute">Not run yet. Type <span className="slash-cmd">/{name}</span> in the agent chat.</div> : (
          <table className="plain small">
            <thead><tr><th>When</th><th>Who</th><th>Typed</th><th>On</th><th>Result</th><th>Cost</th></tr></thead>
            <tbody>
              {data.runs.map((r) => (
                <tr key={r.id}>
                  <td className="mute">{fmtWhen(r.at)}</td>
                  <td>{r.person || "–"}{r.via === "voice" ? " · voice" : ""}</td>
                  <td className="mono">/{name}{r.args ? ` ${r.args}` : ""}</td>
                  <td>{r.target || "–"}{r.project ? <span className="mute"> · {r.project.split("/")[0]}</span> : null}</td>
                  <td>{r.outcome}{r.version ? <span className="mute"> · v{r.version}</span> : null}</td>
                  <td className="num">{r.cost_usd ? `$${r.cost_usd.toFixed(4)}` : "–"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>
    </div>
  );
}

function EditForm({ d, listing, onDone }: { d: Detail; listing: Listing; onDone: () => void }) {
  const { toast } = useApp();
  const refresh = useCommandInvalidate();
  const [description, setDescription] = useState(d.description);
  const [usage, setUsage] = useState(d.usage);
  const [skills, setSkills] = useState<string[]>(d.skills);
  const [context, setContext] = useState<string[]>(d.context);
  const [body, setBody] = useState(d.body);
  const [why, setWhy] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const propose = useMutation({
    mutationFn: () => send<{ message: string }>("POST", `/api/commands/${d.name}/edits`, { why, description, usage, skills, context, body }),
    onSuccess: (r) => { toast(r.message); refresh(); onDone(); },
    onError: (e) => setErr((e as Error).message),
  });
  const toggle = (list: string[], set: (x: string[]) => void, v: string) => set(list.includes(v) ? list.filter((x) => x !== v) : [...list, v]);
  return (
    <form className="col" style={{ gap: 10 }} onSubmit={(e) => { e.preventDefault(); setErr(null); propose.mutate(); }}>
      <label className="col small" style={{ gap: 3 }}>
        <span className="text2">Description (one line, shown in the / list)</span>
        <input className="input" maxLength={200} value={description} onChange={(e) => setDescription(e.target.value)} />
      </label>
      <label className="col small" style={{ gap: 3, maxWidth: 320 }}>
        <span className="text2">Argument hint</span>
        <input className="input mono" maxLength={60} value={usage} onChange={(e) => setUsage(e.target.value)} placeholder="[item]" />
      </label>
      <div className="small">
        <div className="text2" style={{ marginBottom: 4 }}>Linked skills (their text goes to the model with the command's)</div>
        <div className="row wrap" style={{ gap: 12 }}>
          {listing.skills.map((s) => (
            <label key={s.name} className="row" style={{ gap: 5 }} title={s.description}>
              <input type="checkbox" checked={skills.includes(s.name)} onChange={() => toggle(skills, setSkills, s.name)} /> {codeWords(s.name)}
            </label>
          ))}
        </div>
      </div>
      <div className="small">
        <div className="text2" style={{ marginBottom: 4 }}>Runs on</div>
        <div className="row wrap" style={{ gap: 12 }}>
          {listing.contexts.map((c) => (
            <label key={c} className="row" style={{ gap: 5 }}>
              <input type="checkbox" checked={context.includes(c)} onChange={() => toggle(context, setContext, c)} /> {ON[c] ?? c}
            </label>
          ))}
        </div>
      </div>
      <label className="col small" style={{ gap: 3 }}>
        <span className="text2">Instructions (keep the “## When to use” and “## Instructions” headings)</span>
        <textarea className="input mono" rows={14} value={body} onChange={(e) => setBody(e.target.value)} style={{ height: "auto", padding: 8, fontSize: 12, lineHeight: 1.45 }} />
      </label>
      <label className="col small" style={{ gap: 3 }}>
        <span className="text2">Why change it? (the approver reads this)</span>
        <input className="input" value={why} onChange={(e) => setWhy(e.target.value)} placeholder="e.g. lead with the link to check first" />
      </label>
      {err && <div className="note bad small">{err}</div>}
      <div className="row" style={{ gap: 6 }}>
        <button className="btn primary sm" disabled={!why.trim() || propose.isPending}>Propose the edit</button>
        <button type="button" className="btn ghost sm" onClick={onDone}>Cancel</button>
        <span className="xs mute">It runs only once a person approves it.</span>
      </div>
    </form>
  );
}

/** One edit waiting for a person: what changed and why, with Approve and Reject. Shared with the Pending tab. */
export function PendingEdit({ e, showName }: { e: CommandEdit; showName?: boolean }) {
  const { toast } = useApp();
  const refresh = useCommandInvalidate();
  const [show, setShow] = useState(false);
  const decide = useMutation({
    mutationFn: (body: { decision: "approve" | "reject"; reason?: string }) => send<{ message: string }>("POST", `/api/commands/edits/${e.id}`, body),
    onSuccess: (r) => { toast(r.message); refresh(); },
    onError: (err) => toast(`Not saved: ${(err as Error).message}`),
  });
  return (
    <div className="ask-line" style={{ marginBottom: 6 }}>
      <div className="grow small" style={{ minWidth: 0 }}>
        <div>
          {showName && <><Link className="slash-cmd" to={`/memory?tab=commands#cmd-${e.command}`}>/{e.command}</Link> </>}
          <b>v{e.version}</b> <span className="mute">changes {e.changed.join(", ")}</span> · “{e.why}”
        </div>
        <div className="xs mute">Proposed by {e.proposed_by || "–"} · {fmtWhen(e.created_at)} · made on v{e.based_on}
          {e.stale && <span style={{ color: "var(--warn)" }}> · the command changed since: propose it again</span>}
          {" · "}<button className="link xs" onClick={() => setShow((x) => !x)}>{show ? "Hide the text" : "Show the new text"}</button>
        </div>
        {show && <pre className="xs cmd-text" style={{ marginTop: 6 }}>{e.text}</pre>}
      </div>
      <div className="row" style={{ gap: 6, flex: "none" }}>
        <button className="btn good sm" disabled={decide.isPending || e.stale} onClick={() => decide.mutate({ decision: "approve" })}><Check size={13} /> Approve</button>
        <button className="btn danger sm" disabled={decide.isPending}
          onClick={() => { const reason = window.prompt("Why not? (optional)") ; if (reason !== null) decide.mutate({ decision: "reject", reason }); }}><X size={13} /> Reject</button>
      </div>
    </div>
  );
}

function History({ rows }: { rows: CommandEdit[] }) {
  if (!rows.length) return null;
  const tone: Record<string, string> = { approved: "good", rejected: "bad", reverted: "warn", file: "" };
  return (
    <section>
      <div className="panel-title" style={{ marginBottom: 6 }}>History</div>
      {rows.map((h) => (
        <div key={h.id} className="jrow" style={{ gridTemplateColumns: "60px 1fr auto" }}>
          <span className="mono small">v{h.version}</span>
          <div className="small">
            <span className={`badge ${tone[h.status] ?? ""}`} style={{ marginRight: 6 }}>{h.status === "file" ? "file in git" : h.status}</span>
            {h.why}
            <div className="xs mute">
              {h.status === "file" ? "knowledge/commands" : <>proposed by {h.proposed_by}{h.created_at ? ` · ${fmtWhen(h.created_at)}` : ""}{h.decided_by ? ` · ${h.status} by ${h.decided_by}` : ""}</>}
              {h.reason ? ` · ${h.reason}` : ""}
              {h.superseded ? " · the file's version was raised since: no longer applies" : ""}
            </div>
          </div>
          {h.in_use ? <span className="badge accent">in use</span> : <span />}
        </div>
      ))}
    </section>
  );
}

/** The Pending tab's section: command edits waiting for a person, next to the rules waiting there. */
export function PendingCommandEdits() {
  const { data } = useQuery({ queryKey: ["commands-pending"], queryFn: () => get<{ pending: CommandEdit[] }>("/api/commands/pending") });
  if (!data?.pending.length) return null;
  return (
    <section style={{ marginBottom: 18 }}>
      <div className="panel-title" style={{ marginBottom: 6 }}>Command edits</div>
      {data.pending.map((e) => <PendingEdit key={e.id} e={e} showName />)}
    </section>
  );
}
