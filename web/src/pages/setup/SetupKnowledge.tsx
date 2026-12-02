// What people know that no document says, as Streamlit's "Add knowledge" step had it (views/add_building.py
// knowledge_step): the questions to ask the people who run the building, then rules (a tag prefix is a class, a phrase
// is a point class) and notes (on the building, a unit or a room), typed or taken from a file. A rule changes how the
// documents are read; a note travels with the graph. Every addition goes in the person's journal (D5) through the API.
// Also here: Review's "waiting" groups (accept in one click), the spot-check report and the graph's JSON download.
import { useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCheck, Download, FileUp, MessageCircleQuestion, Plus, RotateCcw, Trash2 } from "lucide-react";
import { enc, get, send, upload } from "../../api/client";
import { useApp } from "../../state";
import { ErrorNote, Loading, Spinner, humanClass } from "../../ui";
import { KIND_NAME } from "./kinds";

type Tag = { prefix: string; class: string; family: string; terminal?: boolean; by: string };
type Term = { phrase: string; class: string; by: string };
type Note = { id: number; target: string; label: string; topic: string; body: string; author: string };
type NoteProposal = { target_label: string; topic: string; body: string; quote?: string };
type Prompt = { target: string; topic: string; question: string };
type Knowledge = {
  tags: Tag[]; terms: Term[]; notes: Note[]; late: string[];
  prompts: Prompt[];
  targets: Record<string, string>; topics: string[]; families: { id: string; name: string }[];
  classes: { equipment: string[]; point: string[] }; units_with_notes: number;
};
type Proposals = { file: string; model?: string; cost_usd?: number; tags: Tag[]; terms: Term[]; notes: NoteProposal[] } & Record<string, unknown>;

const pretty = (c: string) => humanClass(c);

export function KnowledgeStep({ slug, goStep }: { slug: string; goStep: (id: string) => void }) {
  const base = `/api/setup/${enc(slug)}`;
  const qc = useQueryClient();
  const key = ["setup-knowledge", slug];
  const { data: k, error, isLoading } = useQuery({ queryKey: key, queryFn: () => get<Knowledge>(`${base}/knowledge`) });
  const [tab, setTab] = useState<"ask" | "add" | "list">("ask");
  const [draft, setDraft] = useState<Prompt | null>(null); // a question picked to answer: the note form opens on it
  if (error) return <ErrorNote error={error} />;
  if (isLoading || !k) return <Loading what="Reading what was added" />;
  const set = (x: Knowledge) => { qc.setQueryData(key, x); qc.invalidateQueries({ queryKey: ["setup", slug] }); };
  const count = k.tags.length + k.terms.length + k.notes.length;
  return (
    <div className="col" style={{ gap: 14 }}>
      <div>
        <h3 style={{ margin: 0 }}>What people know</h3>
        <p className="mute small" style={{ margin: "4px 0 0" }}>
          What no document says: how the building is really run, names the contractor used, units with a known fault.
          A <b>rule</b> changes how the documents are read; a <b>note</b> travels with the graph, on the building, a unit or a room.
        </p>
      </div>
      <div className="seg" role="tablist">
        <button className={tab === "ask" ? "on" : ""} onClick={() => setTab("ask")}>Questions to ask</button>
        <button className={tab === "add" ? "on" : ""} onClick={() => setTab("add")}>Add to the graph</button>
        <button className={tab === "list" ? "on" : ""} onClick={() => setTab("list")}>Added{count ? <span className="count">{count}</span> : null}</button>
      </div>
      {k.late.length > 0 && (
        <div className="note warn small">
          <RotateCcw size={14} />
          <span className="grow">A rule was added after {k.late.join(", ")} {k.late.length > 1 ? "were" : "was"} read. Read {k.late.length > 1 ? "them" : "it"} again to apply it.</span>
          {k.late.map((s) => <button key={s} className="btn sm" onClick={() => goStep(s)}>Open {s}</button>)}
        </div>
      )}
      {tab === "ask" && <Ask k={k} onUse={(p) => { setDraft(p); setTab("add"); }} />}
      {tab === "add" && <Add key={draft ? draft.question : "new"} k={k} base={base} set={set} draft={draft} />}
      {tab === "list" && <Added k={k} base={base} set={set} slug={slug} />}
    </div>
  );
}

function Ask({ k, onUse }: { k: Knowledge; onUse: (p: Prompt | null) => void }) {
  return (
    <div className="col" style={{ gap: 8 }}>
      <div className="small mute">Ask the facility manager, the controls contractor or an operator. Write what they say as a note, or as a rule when it is about names.</div>
      {k.prompts.map((p, i) => (
        <div key={i} className="card row" style={{ gap: 10, alignItems: "flex-start" }}>
          <MessageCircleQuestion size={16} className="mute" style={{ flex: "none", marginTop: 2 }} />
          <div className="grow"><div>{p.question}</div><div className="xs mute">{k.targets[p.target] ?? p.target} · {p.topic}</div></div>
          <button className="btn sm" onClick={() => onUse(p)} title="Write the answer as a note on it">Answer</button>
        </div>
      ))}
      <div><button className="btn sm" onClick={() => onUse(null)}><Plus size={14} /> Write something else</button></div>
    </div>
  );
}

function Add({ k, base, set, draft }: { k: Knowledge; base: string; set: (x: Knowledge) => void; draft: Prompt | null }) {
  const { toast } = useApp();
  const [what, setWhat] = useState<"note" | "tag" | "term" | "file">("note");
  const post = useMutation({
    mutationFn: ({ path, body }: { path: string; body: unknown }) => send<Knowledge>("POST", `${base}/knowledge/${path}`, body),
    onSuccess: (x, v) => { set(x); toast(v.path === "note" ? "Note added." : "Rule added: read the documents again to apply it."); },
    onError: (e) => toast((e as Error).message),
  });
  return (
    <div className="col" style={{ gap: 12 }}>
      <div className="row" style={{ gap: 6 }}>
        {([["note", "A note"], ["tag", "A tag rule"], ["term", "A point term"], ["file", "From a file"]] as const).map(([id, label]) => (
          <button key={id} className={`chip${what === id ? " on" : ""}`} onClick={() => setWhat(id)}>{label}</button>
        ))}
      </div>
      {what === "note" && <NoteForm k={k} draft={draft} busy={post.isPending} go={(body) => post.mutate({ path: "note", body })} />}
      {what === "tag" && <TagForm k={k} busy={post.isPending} go={(body) => post.mutate({ path: "tag", body })} />}
      {what === "term" && <TermForm k={k} busy={post.isPending} go={(body) => post.mutate({ path: "term", body })} />}
      {what === "file" && <FromFile k={k} base={base} set={set} />}
    </div>
  );
}

function NoteForm({ k, draft, busy, go }: { k: Knowledge; draft: Prompt | null; busy: boolean; go: (b: unknown) => void }) {
  const [target, setTarget] = useState(draft?.target ?? "building");
  const [topic, setTopic] = useState(draft?.topic ?? k.topics[0] ?? "other");
  const [author, setAuthor] = useState("");
  const [body, setBody] = useState("");
  return (
    <form className="col" style={{ gap: 10 }} onSubmit={(e) => { e.preventDefault(); go({ target, topic, author, body }); setBody(""); }}>
      {draft && <div className="note accent small"><MessageCircleQuestion size={14} /><span>{draft.question}</span></div>}
      <div className="row wrap" style={{ gap: 10 }}>
        <label className="field grow">About<select className="input" value={target} onChange={(e) => setTarget(e.target.value)}>
          {Object.entries(k.targets).map(([v, l]) => <option key={v} value={v}>{l}</option>)}
        </select></label>
        <label className="field">Topic<select className="input" value={topic} onChange={(e) => setTopic(e.target.value)}>
          {k.topics.map((t) => <option key={t} value={t}>{t}</option>)}
        </select></label>
        <label className="field grow">Who said it<input className="input" value={author} onChange={(e) => setAuthor(e.target.value)} placeholder="Facility manager, J. Smith" /></label>
      </div>
      <label className="field">What they said<textarea className="input" rows={3} value={body} onChange={(e) => setBody(e.target.value)} placeholder="Night setback is turned off in July and August." /></label>
      <div><button className="btn primary sm" disabled={busy || !body.trim() || !author.trim()}>{busy ? <Spinner size={13} /> : <Plus size={14} />} Add the note</button></div>
    </form>
  );
}

function TagForm({ k, busy, go }: { k: Knowledge; busy: boolean; go: (b: unknown) => void }) {
  const [prefix, setPrefix] = useState("");
  const [cls, setCls] = useState(k.classes.equipment[0] ?? "");
  const [family, setFamily] = useState(k.families[0]?.id ?? "other");
  const [terminal, setTerminal] = useState(false);
  return (
    <form className="col" style={{ gap: 10 }} onSubmit={(e) => { e.preventDefault(); go({ prefix, cls, family, terminal }); setPrefix(""); }}>
      <div className="small mute">A tag that starts with this is that kind of unit, on every drawing and schedule of this building.</div>
      <div className="row wrap" style={{ gap: 10 }}>
        <label className="field" style={{ width: 120 }}>Prefix<input className="input" value={prefix} onChange={(e) => setPrefix(e.target.value)} placeholder="CRU" /></label>
        <label className="field grow">Equipment class<select className="input" value={cls} onChange={(e) => setCls(e.target.value)}>
          {k.classes.equipment.map((c) => <option key={c} value={c}>{pretty(c)}</option>)}
        </select></label>
        <label className="field">Family<select className="input" value={family} onChange={(e) => setFamily(e.target.value)}>
          {k.families.map((f) => <option key={f.id} value={f.id}>{f.name}</option>)}
        </select></label>
      </div>
      <label className="row small" style={{ gap: 8 }}><input type="checkbox" checked={terminal} onChange={(e) => setTerminal(e.target.checked)} /> Serves a room (its room comes from its thermostat on the plan)</label>
      <div><button className="btn primary sm" disabled={busy || !prefix.trim()}>{busy ? <Spinner size={13} /> : <Plus size={14} />} Add the rule</button></div>
    </form>
  );
}

function TermForm({ k, busy, go }: { k: Knowledge; busy: boolean; go: (b: unknown) => void }) {
  const [phrase, setPhrase] = useState("");
  const [cls, setCls] = useState(k.classes.point[0] ?? "");
  return (
    <form className="col" style={{ gap: 10 }} onSubmit={(e) => { e.preventDefault(); go({ phrase, cls }); setPhrase(""); }}>
      <div className="small mute">A phrase in a submittal's points list or the BMS export that means this point class.</div>
      <div className="row wrap" style={{ gap: 10 }}>
        <label className="field grow">Phrase<input className="input" value={phrase} onChange={(e) => setPhrase(e.target.value)} placeholder="Disch Air Temp" /></label>
        <label className="field grow">Point class<select className="input" value={cls} onChange={(e) => setCls(e.target.value)}>
          {k.classes.point.map((c) => <option key={c} value={c}>{pretty(c)}</option>)}
        </select></label>
      </div>
      <div><button className="btn primary sm" disabled={busy || !phrase.trim()}>{busy ? <Spinner size={13} /> : <Plus size={14} />} Add the rule</button></div>
    </form>
  );
}

/** A YAML file in the download's shape is added as it is; any other file (meeting notes, an O&M manual, an email) is
 * read by a model that proposes what it teaches, each with the words it comes from, for the person to tick. */
function FromFile({ k, base, set }: { k: Knowledge; base: string; set: (x: Knowledge) => void }) {
  const { toast } = useApp();
  const input = useRef<HTMLInputElement>(null);
  const [busy, setBusy] = useState(false);
  const [props, setProps] = useState<Proposals | null>(null);
  const [picked, setPicked] = useState<Set<string>>(new Set());
  const [problems, setProblems] = useState<string[]>([]);
  const pick = async (f: File) => {
    setBusy(true); setProps(null); setProblems([]);
    try {
      const r = await upload<{ added: number; problems: string[]; proposals: Proposals | null }>(`${base}/knowledge/file`, [f], {}, { field: "file" });
      setProblems(r.problems);
      if (r.added) { toast(`Added ${r.added} from ${f.name}.`); set(await get<Knowledge>(`${base}/knowledge`)); }
      if (r.proposals) {
        setProps(r.proposals);
        setPicked(new Set([...r.proposals.tags.map((_, i) => `tag:${i}`), ...r.proposals.terms.map((_, i) => `term:${i}`), ...r.proposals.notes.map((_, i) => `note:${i}`)]));
      }
    } catch (e) { setProblems([(e as Error).message]); } finally { setBusy(false); }
  };
  const items = props ? [
    ...props.tags.map((t, i) => ({ id: `tag:${i}`, kind: "tag", row: t, text: `${t.prefix} is a ${pretty(t.class)}${t.terminal ? " · serves a room" : ""}`, quote: (t as { quote?: string }).quote })),
    ...props.terms.map((t, i) => ({ id: `term:${i}`, kind: "term", row: t, text: `"${t.phrase}" is a ${pretty(t.class)}`, quote: (t as { quote?: string }).quote })),
    ...props.notes.map((n, i) => ({ id: `note:${i}`, kind: "note", row: n, text: `Note on ${n.target_label} · ${n.topic}: ${n.body}`, quote: n.quote })),
  ] : [];
  const add = useMutation({
    mutationFn: () => send<Knowledge>("POST", `${base}/knowledge/proposals`, { file: props!.file, items: items.filter((x) => picked.has(x.id)).map(({ kind, row }) => ({ kind, row })) }),
    onSuccess: (x) => { set(x); toast(`Added ${picked.size} from ${props!.file}.`); setProps(null); },
    onError: (e) => toast((e as Error).message),
  });
  return (
    <div className="col" style={{ gap: 10 }}>
      <div className="small mute">A YAML file like the one you can download is added as it is. Any other file (meeting notes, an O&amp;M manual, an email) is read by a model that proposes what it teaches, each with the words it comes from; tick what is right. The file is kept with the project's documents.</div>
      <input ref={input} type="file" hidden onChange={(e) => { const f = e.target.files?.[0]; if (f) pick(f); e.target.value = ""; }} />
      <div><button className="btn sm" disabled={busy} onClick={() => input.current?.click()}>{busy ? <Spinner size={13} /> : <FileUp size={14} />} {busy ? "Reading the file" : "Choose a file"}</button></div>
      {problems.map((p, i) => <div key={i} className="note warn small">{p}</div>)}
      {props && (
        <div className="card col" style={{ gap: 8 }}>
          <div className="card-head"><b>From {props.file}</b><span className="xs mute">{items.length} proposed{props.model ? ` · ${props.model}` : ""}{props.cost_usd ? ` · $${props.cost_usd.toFixed(3)}` : ""}</span></div>
          {!items.length && <div className="small mute">Nothing in it that the graph can use.</div>}
          {items.map((x) => (
            <label key={x.id} className="row small" style={{ gap: 8, alignItems: "flex-start" }}>
              <input type="checkbox" checked={picked.has(x.id)} onChange={(e) => setPicked((s) => { const n = new Set(s); if (e.target.checked) n.add(x.id); else n.delete(x.id); return n; })} />
              <span>{x.text}{x.quote && <span className="xs mute" style={{ display: "block" }}>"{x.quote}"</span>}</span>
            </label>
          ))}
          {items.length > 0 && <div><button className="btn primary sm" disabled={!picked.size || add.isPending} onClick={() => add.mutate()}>{add.isPending ? <Spinner size={13} /> : <Plus size={14} />} Add {picked.size} ticked</button></div>}
        </div>
      )}
      <div className="xs mute">{k.classes.equipment.length} equipment and {k.classes.point.length} point classes of the knowledge model can be proposed.</div>
    </div>
  );
}

function Added({ k, base, set, slug }: { k: Knowledge; base: string; set: (x: Knowledge) => void; slug: string }) {
  const { toast } = useApp();
  const del = useMutation({
    mutationFn: ({ kind, i }: { kind: string; i: number }) => send<Knowledge>("DELETE", `${base}/knowledge/${kind}/${i}`),
    onSuccess: (x) => { set(x); toast("Removed."); },
    onError: (e) => toast((e as Error).message),
  });
  const row = (kind: string, i: number, text: React.ReactNode, by: string) => (
    <div key={`${kind}${i}`} className="row small" style={{ gap: 8, padding: "6px 0", borderBottom: "1px solid var(--line)" }}>
      <span className="grow">{text} <span className="xs mute">· {by}</span></span>
      <button className="btn ghost icon sm" disabled={del.isPending} onClick={() => del.mutate({ kind, i })} title="Remove" aria-label="Remove"><Trash2 size={14} /></button>
    </div>
  );
  const none = !k.tags.length && !k.terms.length && !k.notes.length;
  return (
    <div className="col" style={{ gap: 12 }}>
      {none && <div className="note small">Nothing added yet. It is optional: Finish works without it.</div>}
      {k.tags.length > 0 && <section><div className="panel-title">Tag rules</div>{k.tags.map((t, i) => row("tags", i, <><b>{t.prefix}</b> is a {pretty(t.class)}{t.terminal ? " · serves a room" : ""}</>, t.by))}</section>}
      {k.terms.length > 0 && <section><div className="panel-title">Point terms</div>{k.terms.map((t, i) => row("terms", i, <>"{t.phrase}" is a {pretty(t.class)}</>, t.by))}</section>}
      {k.notes.length > 0 && <section><div className="panel-title">Notes</div>{k.notes.map((n, i) => row("notes", i, <><b>{n.label}</b> · {n.topic}: {n.body}</>, n.author))}</section>}
      {!none && <div><a className="btn sm" href={`${base}/knowledge.yaml`} download={`${slug}_knowledge.yaml`}><Download size={14} /> Download as YAML</a></div>}
    </div>
  );
}

// Review's extras -------------------------------------------------------------------------------------------------

type WaitRow = { id: string; label: string; kind: string; step: string; conf: number; agree: boolean };

/** Facts no document contradicted that wait for the expert (Streamlit's "Waiting" groups): two documents agree, or one
 * document only. A group is accepted in one click; each row opens where it was read. */
export function Waiting({ slug, onPick, refresh }: { slug: string; onPick: (id: string) => void; refresh: () => void }) {
  const base = `/api/setup/${enc(slug)}`;
  const qc = useQueryClient();
  const { toast } = useApp();
  const { data } = useQuery({ queryKey: ["setup-waiting", slug], queryFn: () => get<{ agree: WaitRow[]; single: WaitRow[] }>(`${base}/waiting`) });
  const acc = useMutation({
    mutationFn: (ids: string[]) => send<{ confirmed: number }>("POST", `${base}/waiting/accept`, { ids }),
    onSuccess: (r) => { toast(`Accepted ${r.confirmed}.`); qc.invalidateQueries({ queryKey: ["setup-waiting", slug] }); refresh(); },
    onError: (e) => toast((e as Error).message),
  });
  if (!data || (!data.agree.length && !data.single.length)) return null;
  const group = (title: string, what: string, rows: WaitRow[]) => rows.length > 0 && (
    <section className="card">
      <div className="card-head">
        <b>{title}</b><span className="mute small grow">{rows.length} · {what}</span>
        <button className="btn sm" disabled={acc.isPending} onClick={() => acc.mutate(rows.map((r) => r.id))}><CheckCheck size={14} /> Accept all {rows.length}</button>
      </div>
      <div style={{ maxHeight: 220, overflow: "auto" }}>
        {rows.slice(0, 200).map((r) => (
          <button key={r.id} className="row small click" style={{ gap: 8, width: "100%", textAlign: "left", padding: "4px 0", background: "none", border: 0, color: "inherit" }} onClick={() => onPick(r.id)} title="Open where it was read">
            <span className="grow ellipsis">{r.label}</span><span className="xs mute">{KIND_NAME[r.kind] ?? r.kind.replace(/_/g, " ")} · {Math.round(r.conf * 100)}% sure</span>
          </button>
        ))}
      </div>
    </section>
  );
  return (
    <div className="col" style={{ gap: 10 }}>
      <div className="panel-title">Waiting for you</div>
      {group("Two documents agree", "no question, safe to accept together", data.agree)}
      {group("One document only", "nothing else states them yet; a later document may", data.single)}
    </div>
  );
}

type Spot = { kinds: { kind: string; what: string; asked: number; checked: number; right: number; wrong: number; waiting: number; skipped: number }[]; total: { asked: number; checked: number; right: number; wrong: number; waiting: number }; right_share: number | null; rate: number };

/** When the reader was sure, was it right: the spot checks a person answered (Streamlit's spot-check report). */
export function SpotReport({ slug }: { slug: string }) {
  const { data } = useQuery({ queryKey: ["setup-spot", slug], queryFn: () => get<Spot>(`/api/setup/${enc(slug)}/spotcheck`) });
  if (!data || !data.total.asked) return null;
  return (
    <section className="card">
      <div className="card-head"><b>Spot checks</b><span className="mute small">{data.right_share == null ? "none answered yet" : `the reader was right ${Math.round(data.right_share * 100)}% of the time it was sure`}</span></div>
      <table className="plain">
        <thead><tr><th>What</th><th className="num">Asked</th><th className="num">Checked</th><th className="num">Right</th><th className="num">Wrong</th><th className="num">Waiting</th></tr></thead>
        <tbody>
          {data.kinds.map((r) => <tr key={r.kind}><td>{r.what}</td><td className="num">{r.asked}</td><td className="num">{r.checked}</td><td className="num">{r.right}</td><td className={`num${r.wrong ? " bad" : " mute"}`}>{r.wrong}</td><td className="num mute">{r.waiting}</td></tr>)}
        </tbody>
      </table>
      <div className="xs mute" style={{ marginTop: 6 }}>A share of the facts the reader would have accepted alone ({Math.round(data.rate * 100)}%) is asked anyway, so this number is measured, not assumed.</div>
    </section>
  );
}

export function DownloadGraph({ slug }: { slug: string }) {
  return <a className="btn sm" href={`/api/setup/${enc(slug)}/export.json`} download><Download size={14} /> Download the knowledge graph (JSON, with provenance)</a>;
}
