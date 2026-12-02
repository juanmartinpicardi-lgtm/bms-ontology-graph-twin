// Notes (moved from Streamlit, app/views/notes.py): every note on this project, filtered by topic, status and author.
// Orphaned notes (whose equipment, point or link is no longer in the graph) come first, so nothing written down gets
// lost silently. Notes are tribal knowledge, never graph facts. Each shows who wrote it, where it came from and its
// status, and for a node or link the target's own provenance. Add a note about the project or any node; edit it,
// resolve it, mark it superseded or reopen it. There is no delete. Every change goes through the memory hook.
import { useMemo, useState } from "react";
import { useNavigate } from "react-router";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CircleAlert, Plus, Search, StickyNote, X } from "lucide-react";
import { enc, get, pp, send } from "../../api/client";
import { useApp, usePublishScreen } from "../../state";
import { Empty, ErrorNote, Loading, Spinner, fmtWhen } from "../../ui";
import { type Ask, useSaveAsRule } from "../../memory/api";
import { SaveAsRule } from "../../memory/SaveAsRule";
import { useProjectId } from "./ProjectLayout";
import { ProvBadges, ProvLine, type ProvLike } from "./Prov";
import { Page } from "../../shell/PageLayout";

type Note = {
  id: number; target_kind: "node" | "edge" | "project"; target_id: string; target_label: string; topic: string; body: string; author: string;
  source: string; source_ref: string; status: string; created_at: string; updated_at: string; orphaned: boolean;
  target: { label: string; kind: string; class: string | null; prov: ProvLike } | null;
};
type Notes = { notes: Note[]; topics: string[]; statuses: string[]; authors: string[]; orphaned: number };
type NodeHit = { id: string; label: string; kind: string; class: string | null };
type Saved = { note: Note; asks: Ask[] };

const STATUS_TONE: Record<string, string> = { active: "accent", resolved: "good", superseded: "" };

export function Notes() {
  const project = useProjectId();
  const qc = useQueryClient();
  const nav = useNavigate();
  const { toast } = useApp();
  const rule = useSaveAsRule();
  const key = ["notes", project];
  const { data, error, isLoading } = useQuery({ queryKey: key, queryFn: () => get<Notes>(`${pp(project)}/notes`) });
  const [topics, setTopics] = useState<string[]>([]);
  const [statuses, setStatuses] = useState<string[]>(["active"]);
  const [author, setAuthor] = useState("");
  const [q, setQ] = useState("");
  const [adding, setAdding] = useState(false);
  const [editing, setEditing] = useState<{ id: number; body: string } | null>(null);
  usePublishScreen({ page: "notes", title: "Notes", project });

  const done = (r: Saved, what: string) => {
    qc.invalidateQueries({ queryKey: key });
    rule.take(r.asks);
    toast(what);
  };
  const change = useMutation({
    mutationFn: ({ id, body }: { id: number; body: Record<string, string> }) => send<Saved>("PATCH", `${pp(project)}/notes/${id}`, body),
    onSuccess: (r, v) => { setEditing(null); done(r, v.body.status ? `Note ${v.body.status === "active" ? "reopened" : v.body.status}.` : "Note saved."); },
    onError: (e) => toast(`Could not save: ${(e as Error).message}`),
  });

  const shown = useMemo(() => {
    const s = q.trim().toLowerCase();
    return (data?.notes ?? []).filter((n) => (!topics.length || topics.includes(n.topic)) && (!statuses.length || statuses.includes(n.status))
      && (!author || n.author === author) && (!s || `${n.body} ${n.target_label} ${n.author}`.toLowerCase().includes(s)));
  }, [data, topics, statuses, author, q]);

  if (error) return <Page><ErrorNote error={error} /></Page>;
  if (isLoading || !data) return <Loading what="Reading the notes" />;
  const flip = (list: string[], set: (v: string[]) => void, v: string) => set(list.includes(v) ? list.filter((x) => x !== v) : [...list, v]);
  return (
    <Page>
      <div className="small mute" style={{ marginBottom: 12 }}>Tribal knowledge: context about the building, never graph facts. A note does not change a class or a score.</div>
      <div className="row wrap" style={{ gap: 8, marginBottom: 10 }}>
        <div className="input-icon" style={{ width: 260 }}>
          <Search size={14} />
          <input className="input" placeholder="Find a note" value={q} onChange={(e) => setQ(e.target.value)} />
        </div>
        {data.topics.map((t) => <button key={t} className={`chip${topics.includes(t) ? " on" : ""}`} onClick={() => flip(topics, setTopics, t)}>{t}</button>)}
        <span className="divider" style={{ width: 1, height: 20 }} />
        {data.statuses.map((t) => <button key={t} className={`chip${statuses.includes(t) ? " on" : ""}`} onClick={() => flip(statuses, setStatuses, t)}>{t}</button>)}
        {data.authors.length > 1 && (
          <select className="input" style={{ width: 160, height: 28 }} value={author} onChange={(e) => setAuthor(e.target.value)} title="Author">
            <option value="">Every author</option>
            {data.authors.map((a) => <option key={a}>{a}</option>)}
          </select>
        )}
        <span className="grow" />
        <button className="btn primary sm" onClick={() => setAdding(!adding)}>{adding ? <X size={14} /> : <Plus size={14} />} {adding ? "Close" : "Add a note"}</button>
      </div>
      {adding && <AddNote project={project} topics={data.topics} onAdded={(r) => { setAdding(false); done(r, "Note added."); }} />}
      {rule.asks.length > 0 && <div style={{ marginBottom: 10 }}><SaveAsRule asks={rule.asks} onDone={rule.done} /></div>}
      <div className="small mute" style={{ marginBottom: 8 }}>{shown.length} of {data.notes.length} notes shown · {data.orphaned} orphaned in total</div>
      {!data.notes.length ? (
        <Empty icon={<StickyNote size={28} />} title="No notes for this building yet">Add what you know about the building, a unit or a point: its history, how it is run, what its names mean.</Empty>
      ) : !shown.length ? (
        <Empty title="No notes match these filters">Clear a filter above to see more.</Empty>
      ) : (
        <section className="card">
          <table className="plain">
            <thead><tr><th style={{ width: 20 }} /><th>About</th><th>Topic</th><th>Note</th><th>Written</th><th>Status</th><th /></tr></thead>
            <tbody>
              {shown.map((n) => (
                <tr key={n.id}>
                  <td>{n.orphaned && <span title="Its target is no longer in the graph"><CircleAlert size={14} color="var(--warn)" /></span>}</td>
                  <td style={{ minWidth: 200, maxWidth: 300 }}>
                    {n.target_kind === "project" ? <span className="mute">(the project)</span> : (
                      <button className="link" onClick={() => n.target_kind === "node" && !n.orphaned && nav(`/p/${project}/tree?node=${enc(n.target_id)}`)}>{n.target_label || n.target_id}</button>
                    )}
                    <div className="xs mute">{n.target_kind === "project" ? "" : n.target ? `${n.target.kind}${n.target.class ? ` · ${n.target.class}` : ""}` : `${n.target_kind} · no longer in the graph`}</div>
                    {n.target && <div style={{ marginTop: 4 }}><ProvBadges prov={n.target.prov} /><ProvLine prov={n.target.prov} /></div>}
                  </td>
                  <td><span className="badge">{n.topic}</span></td>
                  <td style={{ minWidth: 260 }}>
                    {editing?.id === n.id ? (
                      <div className="col" style={{ gap: 6 }}>
                        <textarea className="input" aria-label="Note" rows={3} value={editing.body} onChange={(e) => setEditing({ id: n.id, body: e.target.value })} style={{ height: "auto", padding: 8 }} />
                        <div className="row" style={{ gap: 6 }}>
                          <button className="btn primary sm" disabled={!editing.body.trim() || change.isPending} onClick={() => change.mutate({ id: n.id, body: { body: editing.body } })}>Save</button>
                          <button className="btn ghost sm" onClick={() => setEditing(null)}>Cancel</button>
                        </div>
                      </div>
                    ) : <span style={{ whiteSpace: "pre-wrap" }}>{n.body}</span>}
                  </td>
                  <td className="small">
                    {n.author}
                    <div className="xs mute">{n.source}{n.source_ref ? ` (${n.source_ref})` : ""} · {fmtWhen(n.updated_at)}</div>
                  </td>
                  <td><span className={`badge ${STATUS_TONE[n.status] ?? ""}`}>{n.status}</span></td>
                  <td style={{ textAlign: "right", whiteSpace: "nowrap" }}>
                    {editing?.id !== n.id && <button className="btn ghost sm" onClick={() => setEditing({ id: n.id, body: n.body })}>Edit</button>}
                    {n.status === "active" ? (
                      <>
                        <button className="btn ghost sm" disabled={change.isPending} onClick={() => change.mutate({ id: n.id, body: { status: "resolved" } })}>Resolve</button>
                        <button className="btn ghost sm" disabled={change.isPending} onClick={() => change.mutate({ id: n.id, body: { status: "superseded" } })}>Superseded</button>
                      </>
                    ) : <button className="btn ghost sm" disabled={change.isPending} onClick={() => change.mutate({ id: n.id, body: { status: "active" } })}>Reopen</button>}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      )}
    </Page>
  );
}

function AddNote({ project, topics, onAdded }: { project: string; topics: string[]; onAdded: (r: Saved) => void }) {
  const { toast } = useApp();
  const [about, setAbout] = useState<NodeHit | null>(null);
  const [find, setFind] = useState("");
  const [topic, setTopic] = useState("other");
  const [body, setBody] = useState("");
  const { data: hits } = useQuery({
    queryKey: ["note-target", project, find],
    queryFn: () => get<{ nodes: NodeHit[] }>(`${pp(project)}/nodes?q=${enc(find)}&limit=8`),
    enabled: find.trim().length >= 2 && !about,
  });
  const add = useMutation({
    mutationFn: () => send<Saved>("POST", `${pp(project)}/notes`, about ? { target_kind: "node", target_id: about.id, topic, body } : { target_kind: "project", topic, body }),
    onSuccess: onAdded,
    onError: (e) => toast(`Could not add: ${(e as Error).message}`),
  });
  return (
    <section className="card pad" style={{ marginBottom: 14 }}>
      <div className="panel-title" style={{ marginBottom: 8 }}>A new note</div>
      <div className="row wrap" style={{ gap: 8, alignItems: "flex-start" }}>
        <div style={{ width: 320, position: "relative" }}>
          {about ? (
            <div className="row" style={{ gap: 6, height: 32 }}>
              <span className="badge accent">{about.label}</span><span className="xs mute">{about.kind}{about.class ? ` · ${about.class}` : ""}</span>
              <button className="btn icon ghost sm" title="About the whole project instead" aria-label="About the whole project instead" onClick={() => setAbout(null)}><X size={14} /></button>
            </div>
          ) : (
            <>
              <input className="input" placeholder="About: the whole project, or find a unit or point" value={find} onChange={(e) => setFind(e.target.value)} />
              {hits && hits.nodes.length > 0 && find.trim().length >= 2 && (
                <div className="pop" style={{ left: 0, top: "calc(100% + 4px)", width: 320 }}>
                  {hits.nodes.map((h) => (
                    <button key={h.id} className="pop-item" onClick={() => { setAbout(h); setFind(""); }}>
                      <div>{h.label}<small>{h.kind}{h.class ? ` · ${h.class}` : ""}</small></div>
                    </button>
                  ))}
                </div>
              )}
            </>
          )}
        </div>
        <select className="input" style={{ width: 150 }} value={topic} onChange={(e) => setTopic(e.target.value)} title="Topic">
          {topics.map((t) => <option key={t}>{t}</option>)}
        </select>
      </div>
      <textarea className="input" rows={3} aria-label="The note" placeholder="What you know: its history, how it is run, what a name means" value={body} onChange={(e) => setBody(e.target.value)} style={{ marginTop: 8, width: "100%", height: "auto", padding: 8 }} />
      <div className="row" style={{ gap: 8, marginTop: 8 }}>
        <button className="btn primary sm" disabled={!body.trim() || add.isPending} onClick={() => add.mutate()}>{add.isPending ? <Spinner size={14} /> : <Plus size={14} />} Add the note</button>
        <span className="xs mute">Saved with your name, as {about ? `a note on ${about.label}` : "a note on the project"}.</span>
      </div>
    </section>
  );
}
