// Tribal knowledge of one project: what people know about this building that no document or export says, and the
// rules that teach the reader this job's names. Notes are context; conventions and setup rules change the mapping.
//
// Three ways to add it (api/tribal.py, tribal_capture.py):
//   drop a document     an email, an O&M note, a naming convention: kept with the project's documents and read by a
//                       model that proposes notes and rules, each with its quote
//   a voice interview   a live call with an interviewer that listens, asks one short question at a time and digs
//                       deeper (dock/live.ts with the interviewer's instructions); the transcript is kept and read
//   in writing          the scripted questions
// Nothing a model proposed is filed until a person ticks it. What is filed is written up as one Markdown document,
// kept with the project's documents and rebuilt when the notes change.
import { useEffect, useRef, useState } from "react";
import { Link } from "react-router";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Download, ExternalLink, FileText, FileUp, Mic, PhoneOff, Save, StickyNote, X } from "lucide-react";
import { enc, get, pp, send, upload } from "../../api/client";
import { LiveSession, type LiveState } from "../../dock/live";
import { useApp, usePublishScreen } from "../../state";
import { Empty, ErrorNote, Loading, Spinner, fmtBytes, fmtWhen, humanClass, plural } from "../../ui";
import { Kpis, Table } from "../shared/Table";
import { useProjectId } from "./ProjectLayout";
import { Page } from "../../shell/PageLayout";

type Note = { id: number; topic: string; body: string; author: string; source: string; updated_at: string; target_label: string | null };
type DocRef = { id: string; name: string; size: number; added: number };
type Data = { project: string; label: string; notes: Note[]; notes_closed: number; topics: [string, number][];
  conventions: Record<string, any>[]; scopes: string[]; taught: { kind: string; says: string; by: string | null }[];
  human_decisions: number; proposals: { id: string; says: string; fixes: number; would_change: number }[];
  questions: { id: string; topic: string; text: string }[];
  document: DocRef | null; captured: (DocRef & { ext: string; interview: boolean })[] };
type Filed = { interview?: string; notes: number; proposals: string[]; unread: { answer: string; why: string }[] };
/** What a model read in a dropped document or a transcript, waiting for the person's ticks. */
type Read = { file: string; document: string; source: "document" | "interview"; ref: string; person?: string;
  notes: { target_label: string; topic: string; body: string; quote?: string }[];
  terms: { phrase: string; class: string; quote?: string }[];
  tags: { prefix: string; class: string; family?: string; quote?: string }[];
  model: string | null; cost_usd: number; problem: string | null };
const SOURCE: Record<string, string> = { manual: "written here", review: "from review", interview: "interview", document: "document" };

export function ProjectTribal() {
  const project = useProjectId();
  usePublishScreen({ page: "project-tribal", title: "Tribal knowledge", project });
  const qc = useQueryClient();
  const { data, error, isLoading } = useQuery({ queryKey: ["project-tribal", project], queryFn: () => get<Data>(`${pp(project)}/tribal`) });
  const [reads, setReads] = useState<Read[]>([]);
  const [written, setWritten] = useState(false);
  if (error) return <Page><ErrorNote error={error} /></Page>;
  if (isLoading || !data) return <Loading what="Reading this building's tribal knowledge" />;
  const taught = data.taught.length;
  const refresh = () => {
    qc.invalidateQueries({ queryKey: ["project-tribal", project] });
    qc.invalidateQueries({ queryKey: ["tribal"] });
    qc.invalidateQueries({ queryKey: ["documents", project] });
    qc.invalidateQueries({ queryKey: ["tribal-doc", project] });
  };
  const got = (r: Read) => { setReads((x) => [r, ...x]); refresh(); };
  return (
    <Page className="fade-in" intro={<>What engineers, operators and contractors know about this building that no document says. Drop what they
            wrote, or interview them: it becomes notes on the building and its units, and one document kept with the others.</>}>
      <div className="card pad" style={{ marginBottom: 16 }}>
        <Kpis items={[
          [data.notes.length, `Notes${data.notes_closed ? ` (${data.notes_closed} resolved or superseded)` : ""}`],
          [data.captured.length, "Documents and interviews given"],
          [data.conventions.length + taught, "Naming rules in force"],
          [data.human_decisions.toLocaleString(), `Review decisions${data.proposals.length ? ` · ${plural(data.proposals.length, "proposed convention")}` : ""}`,
            "Every correction a person saved is knowledge about one point; the same fix made twice becomes a proposed convention (Shared knowledge › Tribal knowledge)."],
        ]} />
      </div>

      <div className="panel-title" style={{ marginBottom: 8 }}>Add what people know</div>
      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(320px, 1fr))", gap: 16, alignItems: "stretch" }}>
        <DropCard project={project} onRead={got} />
        <VoiceCard project={project} label={data.label} onRead={got} onWrite={() => setWritten(true)} />
      </div>
      <div style={{ marginTop: 8 }}>
        <button className="link small" onClick={() => setWritten(!written)} aria-expanded={written}>{written ? "Hide the written interview" : "Or answer the questions in writing"}</button>
      </div>
      {written && <InterviewCard project={project} questions={data.questions} />}

      {reads.map((r) => (
        <ReviewCard key={r.document + r.ref} project={project} read={r}
          onDone={() => { setReads((x) => x.filter((y) => y !== r)); refresh(); }} />
      ))}

      <DocumentCard project={project} doc={data.document} captured={data.captured} />

      <div style={{ display: "grid", gridTemplateColumns: "minmax(0, 1.4fr) minmax(0, 1fr)", gap: 16, alignItems: "start", marginTop: 16 }}>
        <div className="card">
          <div className="card-head"><h3 className="grow">Notes</h3>
            {data.topics.length > 0 && <span className="xs mute">{data.topics.map(([t, n]) => `${t} ${n}`).join(" · ")}</span>}</div>
          <div style={{ padding: 12, display: "grid", gap: 8 }}>
            {data.notes.length === 0 ? (
              <Empty icon={<StickyNote size={22} />} title="No notes yet">Drop a document or hold an interview above. Notes can also be written on
                the Tree page (select equipment or a point) and in the guided setup's last step.</Empty>
            ) : data.notes.map((n) => (
              <div key={n.id} className="card pad" style={{ padding: "10px 12px" }}>
                <div className="small"><b>{n.target_label || "The whole building"}</b> <span className="mute">· {n.topic}</span></div>
                <p className="small" style={{ whiteSpace: "pre-wrap", margin: "4px 0" }}>{n.body}</p>
                <div className="xs mute">{n.author} · {SOURCE[n.source] ?? n.source} · {fmtWhen(n.updated_at)}</div>
              </div>
            ))}
          </div>
        </div>
        <div className="card">
          <div className="card-head"><h3 className="grow">Rules for this building</h3></div>
          <div style={{ padding: "10px 16px 16px", display: "grid", gap: 12 }}>
            {data.proposals.length > 0 && (
              <div>
                <div className="panel-title" style={{ marginBottom: 4 }}>Proposed, waiting for approval <span className="count">{data.proposals.length}</span></div>
                <Table rows={data.proposals} rowKey={(r) => r.id} cols={[{ key: "says", label: "Says" }, { key: "fixes", label: "Fixes", num: true },
                  { key: "would_change", label: "Would change", num: true }]} />
                <Link className="link xs" to="/tribal">Approve or reject them</Link>
              </div>
            )}
            {data.conventions.length > 0 && (
              <div>
                <div className="panel-title" style={{ marginBottom: 4 }}>Conventions</div>
                <p className="xs mute" style={{ marginBottom: 4 }}>conventions/ and learned conventions in knowledge/skills/, layered knowledge model ← {data.scopes.join(" ← ")}</p>
                <Table rows={data.conventions} />
              </div>
            )}
            {taught > 0 && (
              <div>
                <div className="panel-title" style={{ marginBottom: 4 }}>Taught in the guided setup</div>
                <Table rows={data.taught} />
              </div>
            )}
            {data.conventions.length === 0 && taught === 0 && <p className="small mute">No rules of its own: this building is read with the shared knowledge model alone.</p>}
            <Link className="link small" to="/tribal">Shared tribal knowledge, above all projects</Link>
          </div>
        </div>
      </div>
    </Page>
  );
}

/** Drop what people wrote: each file is kept with the project's documents and read once by a model. */
function DropCard({ project, onRead }: { project: string; onRead: (r: Read) => void }) {
  const { toast } = useApp();
  const input = useRef<HTMLInputElement>(null);
  const [drag, setDrag] = useState(false);
  const [busy, setBusy] = useState<string | null>(null);
  const take = async (files: FileList | File[] | null) => {
    for (const f of [...(files ?? [])]) {
      setBusy(f.name);
      try {
        onRead(await upload<Read>(`${pp(project)}/tribal/file`, [f], {}, { field: "file" }));
      } catch (e) {
        toast(`${f.name} was not added: ${(e as Error).message}`);
      }
    }
    setBusy(null);
  };
  return (
    <div className="card" style={{ display: "flex", flexDirection: "column" }}>
      <div className="card-head"><FileUp size={16} strokeWidth={1.6} /><h3 className="grow">Drop documentation</h3></div>
      <div style={{ padding: "10px 16px 16px", display: "flex", flexDirection: "column", gap: 10, flex: 1 }}>
        <p className="small mute">An email, meeting notes, an O&amp;M write-up, a naming convention, a photo of a label. The file is kept with this
          building's documents; a model reads it and proposes the notes and naming rules it holds, each with the words it comes from.</p>
        <input ref={input} type="file" multiple hidden onChange={(e) => { take(e.target.files); e.target.value = ""; }} />
        <button className={`drop${drag ? " on" : ""}`} style={{ flex: 1, minHeight: 120, cursor: "pointer", flexDirection: "column", gap: 6 }} disabled={!!busy}
          onClick={() => input.current?.click()}
          onDragOver={(e) => { e.preventDefault(); setDrag(true); }} onDragLeave={() => setDrag(false)}
          onDrop={(e) => { e.preventDefault(); setDrag(false); take(e.dataTransfer.files); }}>
          {busy ? <><Spinner size={16} /><span className="small">Reading {busy}</span></>
            : <><FileUp size={20} className="mute" /><span className="small">Drop files here, or choose them</span>
              <span className="xs mute">PDF, Word, text, Markdown, spreadsheets, images</span></>}
        </button>
      </div>
    </div>
  );
}

const STATE: Record<LiveState, string> = { connecting: "Connecting", listening: "Listening", thinking: "Thinking of the next question",
  speaking: "Asking", closed: "Ended", error: "Stopped" };
type Line = { who: "them" | "agent"; text: string };

/** A live voice interview: the interviewer opens, listens, asks one short question at a time and digs deeper. The
 *  audio goes from the browser to Gemini Live and is never kept; the transcript is. */
function VoiceCard({ project, label, onRead, onWrite }: { project: string; label: string; onRead: (r: Read) => void; onWrite: () => void }) {
  const { toast } = useApp();
  const [person, setPerson] = useState("");
  const [state, setState] = useState<LiveState | null>(null);
  const [why, setWhy] = useState("");
  const [lines, setLines] = useState<Line[]>([]);
  const [now, setNow] = useState<{ heard: string; said: string }>({ heard: "", said: "" });
  const [secs, setSecs] = useState(0);
  const [filing, setFiling] = useState(false);
  const live = useRef<LiveSession | null>(null);
  const box = useRef<HTMLDivElement>(null);
  const on = state !== null && state !== "closed" && state !== "error";
  useEffect(() => () => { live.current?.stop(); }, []); // leaving the page ends the call
  useEffect(() => {
    if (!on) return;
    const t0 = Date.now() - secs * 1000;
    const t = window.setInterval(() => setSecs(Math.round((Date.now() - t0) / 1000)), 1000);
    return () => window.clearInterval(t);
  }, [on]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { box.current?.scrollTo({ top: box.current.scrollHeight }); }, [lines, now]);

  const start = async () => {
    setLines([]); setNow({ heard: "", said: "" }); setSecs(0); setWhy("");
    const s = new LiveSession("call", project, () => ({ interview: true, building: label, person: person.trim() }), {
      state: (st, w) => { if (live.current === s) { setState(st); if (w) setWhy(w); } },
      heard: (t) => setNow((n) => ({ ...n, heard: t })),
      said: (t) => setNow((n) => ({ ...n, said: t })),
      turn: (t) => {
        setLines((l) => [...l, ...(t.heard ? [{ who: "them", text: t.heard } as Line] : []), ...(t.said ? [{ who: "agent", text: t.said } as Line] : [])]);
        setNow({ heard: "", said: "" });
      },
      tool: async () => ({ result: { error: "the interviewer has no tools" } }),
    });
    s.configPath = `${pp(project)}/tribal/live`;
    live.current = s;
    setState("connecting");
    try {
      await s.start();
      s.cue(`[start] ${person.trim()} is here and ready. Begin the interview now.`);
    } catch (e) {
      live.current = null;
      setState("error");
      setWhy((e as Error).message);
    }
  };
  const end = async (keep: boolean) => {
    const s = live.current;
    live.current = null;
    await s?.stop();
    setState(null);
    const turns = (s?.turns ?? []).map((t) => ({ heard: t.heard, said: t.said }));
    if (!keep || !turns.some((t) => t.heard.trim())) {
      if (keep) toast("Nothing was heard, so nothing was kept.");
      return;
    }
    setFiling(true);
    try {
      onRead(await send<Read>("POST", `${pp(project)}/tribal/interview/voice`, { person: person.trim(), turns }));
      toast("The transcript is kept with the documents. Tick what to file below.");
    } catch (e) {
      toast(`The interview was not kept: ${(e as Error).message}`);
    } finally {
      setFiling(false);
    }
  };
  const mm = `${Math.floor(secs / 60)}:${String(secs % 60).padStart(2, "0")}`;
  return (
    <div className={`card ai-edge${on ? " live" : ""}`} style={{ display: "flex", flexDirection: "column" }}>
      <div className="card-head"><Mic size={16} strokeWidth={1.6} /><h3 className="grow">Voice interview</h3>
        {on && <span className="badge" aria-live="polite">{STATE[state!]} · {mm}</span>}</div>
      <div style={{ padding: "10px 16px 16px", display: "flex", flexDirection: "column", gap: 10, flex: 1 }}>
        {!on && !filing && (
          <>
            <p className="small mute">A live call with an interviewer that mostly listens: it asks one short question at a time and digs deeper when an
              answer is vague (which unit, since when, how do you know). The audio is not kept. The transcript is, and a model proposes the notes it holds.</p>
            <label className="field">Who is answering
              <input className="input" value={person} onChange={(e) => setPerson(e.target.value)} placeholder="Name and role, e.g. Sam, facilities lead" />
            </label>
            <div className="row wrap" style={{ gap: 8, marginTop: "auto" }}>
              <button className="btn primary sm" disabled={!person.trim()} onClick={start}><Mic size={14} /> Start the interview</button>
              {!person.trim() && <span className="xs mute">Say who is answering.</span>}
            </div>
            {state === "error" && (
              <div className="note warn small">Voice is not available now: {why || "the call could not start"}.{" "}
                <button className="link" onClick={onWrite}>Answer in writing instead</button></div>
            )}
          </>
        )}
        {filing && <div className="row small" style={{ gap: 8 }}><Spinner size={14} /> Writing up the transcript and reading it</div>}
        {on && (
          <>
            <div ref={box} className="col" style={{ gap: 6, flex: 1, minHeight: 150, maxHeight: 300, overflowY: "auto" }} aria-live="polite" aria-label="Interview transcript">
              {state === "connecting" && <div className="row small mute" style={{ gap: 8 }}><Spinner size={14} /> Calling the interviewer. Allow the microphone when asked.</div>}
              {lines.map((l, i) => <Said key={i} who={l.who === "them" ? person.trim() : "Interviewer"} text={l.text} mute={l.who === "agent"} />)}
              {now.heard && <Said who={person.trim()} text={now.heard} />}
              {now.said && <Said who="Interviewer" text={now.said} mute />}
            </div>
            <div className="row wrap" style={{ gap: 8 }}>
              <button className="btn primary sm" onClick={() => end(true)}><PhoneOff size={14} /> End and write it up</button>
              <button className="btn ghost sm" onClick={() => confirm("Discard this interview? Nothing of it is kept.") && end(false)}>Discard</button>
              <span className="xs mute">Say “that's all” when you are done, or end it here.</span>
            </div>
          </>
        )}
      </div>
    </div>
  );
}

function Said({ who, text, mute }: { who: string; text: string; mute?: boolean }) {
  return <div className="small"><span className="xs mute">{who}</span><div className={mute ? "mute" : undefined}>{text}</div></div>;
}

/** What a model read, to tick: notes go on the unit they name, a point term becomes a proposed convention. */
function ReviewCard({ project, read, onDone }: { project: string; read: Read; onDone: () => void }) {
  const { toast } = useApp();
  const items = [
    ...read.notes.map((n, i) => ({ id: `note:${i}`, kind: "note", row: n, text: n.body, about: `${n.target_label || "The building"} · ${n.topic}`, quote: n.quote })),
    ...read.terms.map((t, i) => ({ id: `term:${i}`, kind: "term", row: t, text: `“${t.phrase}” is a ${humanClass(t.class)}`, about: "Naming rule · proposed for approval", quote: t.quote })),
    ...read.tags.map((t, i) => ({ id: `tag:${i}`, kind: "tag", row: t, text: `${t.prefix} is a ${humanClass(t.class)}`, about: "Equipment tag · kept as a naming note", quote: t.quote })),
  ];
  const [picked, setPicked] = useState<Set<string>>(() => new Set(items.map((x) => x.id)));
  const [person, setPerson] = useState(read.person ?? "");
  const file = useMutation({
    mutationFn: () => send<Filed>("POST", `${pp(project)}/tribal/proposals`, { file: read.file, person, source: read.source, ref: read.ref,
      items: items.filter((x) => picked.has(x.id)).map(({ kind, row }) => ({ kind, row })) }),
    onSuccess: (r) => {
      toast(`${plural(r.notes, "note")} filed${r.proposals.length ? `, ${plural(r.proposals.length, "convention")} proposed` : ""}. The document was rebuilt.`);
      onDone();
    },
    onError: (e) => toast(`Not filed: ${(e as Error).message}`),
  });
  return (
    <div className="card" style={{ marginTop: 16 }}>
      <div className="card-head"><FileText size={16} strokeWidth={1.6} /><h3 className="grow ellipsis">From {read.file}</h3>
        <span className="xs mute">{items.length} proposed{read.model ? ` · ${read.model}` : ""}{read.cost_usd ? ` · $${read.cost_usd.toFixed(3)}` : ""}</span>
        <button className="btn icon ghost sm" title="Close: the file stays with the documents" aria-label="Close" onClick={onDone}><X size={14} /></button></div>
      <div style={{ padding: "10px 16px 16px", display: "grid", gap: 8 }}>
        {read.problem && <div className="note warn small">{read.problem}</div>}
        {!read.problem && !items.length && <div className="small mute">Nothing in it to file as a note or a rule. The file is kept with the documents.</div>}
        {items.length > 0 && <p className="small mute">Tick what is right. Notes are filed on the unit they name; nothing is filed until you say so.</p>}
        {items.map((x) => (
          <label key={x.id} className="row small" style={{ gap: 8, alignItems: "flex-start" }}>
            <input type="checkbox" checked={picked.has(x.id)} onChange={(e) => setPicked((s) => { const n = new Set(s); if (e.target.checked) n.add(x.id); else n.delete(x.id); return n; })} />
            <span><span className="xs mute" style={{ display: "block" }}>{x.about}</span>{x.text}
              {x.quote && <span className="xs mute" style={{ display: "block" }}>“{x.quote}”</span>}</span>
          </label>
        ))}
        {items.length > 0 && (
          <div className="row wrap" style={{ gap: 8, alignItems: "flex-end" }}>
            <label className="field" style={{ minWidth: 240 }}>Who it comes from
              <input className="input" value={person} onChange={(e) => setPerson(e.target.value)} placeholder="The author, or leave empty for you" />
            </label>
            <button className="btn primary sm" disabled={file.isPending || !picked.size} onClick={() => file.mutate()}>
              {file.isPending ? <Spinner size={14} /> : <Save size={14} />} File the {plural(picked.size, "ticked item")}
            </button>
          </div>
        )}
      </div>
    </div>
  );
}

/** The write-up: one Markdown document from the notes and rules, kept with the project's documents. */
function DocumentCard({ project, doc, captured }: { project: string; doc: DocRef | null; captured: Data["captured"] }) {
  const base = `${pp(project)}/documents`;
  const { data: text } = useQuery({
    queryKey: ["tribal-doc", project, doc?.added ?? 0], enabled: !!doc,
    queryFn: async () => { const r = await fetch(`${pp(project)}/tribal/document.md`); return r.ok ? r.text() : ""; },
  });
  return (
    <div className="card" style={{ marginTop: 16 }}>
      <div className="card-head"><FileText size={16} strokeWidth={1.6} /><h3 className="grow">The tribal knowledge document</h3>
        {doc && <span className="xs mute">{fmtBytes(doc.size)} · rebuilt {fmtWhen(doc.added)}</span>}</div>
      <div style={{ padding: "10px 16px 16px", display: "grid", gap: 10 }}>
        {!doc ? (
          <p className="small mute">Nothing to write up yet. Once there is a note or a rule, the app writes one Markdown document from all of it,
            keeps it with this building's documents and rebuilds it whenever the notes change.</p>
        ) : (
          <>
            <div className="row wrap" style={{ gap: 8 }}>
              <b className="small grow ellipsis">{doc.name}</b>
              <a className="btn sm" href={`${pp(project)}/tribal/document.md`} target="_blank" rel="noreferrer"><ExternalLink size={14} /> Open</a>
              <a className="btn sm" href={`${pp(project)}/tribal/document.md?download=true`}><Download size={14} /> Download</a>
              <Link className="btn ghost sm" to={`/p/${project}/documents`}>In Documents</Link>
            </div>
            <p className="xs mute">Written from the notes, rules, interviews and dropped documents below, and rebuilt when they change. The notes also
              sit on their units in the graph, where the agent reads them.</p>
            {text && <pre className="small" style={{ margin: 0, padding: 12, maxHeight: 280, overflow: "auto", whiteSpace: "pre-wrap",
              background: "var(--surface-3)", borderRadius: "var(--r)", fontFamily: "inherit" }}>{text}</pre>}
          </>
        )}
        {captured.length > 0 && (
          <div>
            <div className="panel-title" style={{ marginBottom: 4 }}>Given for this building <span className="count">{captured.length}</span></div>
            <table className="plain"><tbody>
              {captured.map((d) => (
                <tr key={d.id}>
                  <td><a className="row" style={{ gap: 8 }} href={`${base}/file?id=${enc(d.id)}`} target="_blank" rel="noreferrer">
                    {d.interview ? <Mic size={14} className="mute" /> : <FileText size={14} className="mute" />}<span className="ellipsis">{d.name}</span></a></td>
                  <td className="small mute">{d.interview ? "Voice interview" : "Dropped document"}</td>
                  <td className="small mute num">{fmtBytes(d.size)}</td>
                  <td className="small mute">{fmtWhen(d.added)}</td>
                </tr>
              ))}
            </tbody></table>
          </div>
        )}
      </div>
    </div>
  );
}

function InterviewCard({ project, questions }: { project: string; questions: Data["questions"] }) {
  const qc = useQueryClient();
  const { toast } = useApp();
  const [person, setPerson] = useState("");
  const [answers, setAnswers] = useState<Record<string, string>>({});
  const [last, setLast] = useState<Filed | null>(null);
  const file = useMutation({
    mutationFn: () => send<Filed>("POST", `${pp(project)}/tribal/interview`, { person, answers }),
    onSuccess: (r) => {
      setLast(r); setAnswers({}); setPerson("");
      qc.invalidateQueries({ queryKey: ["project-tribal", project] });
      qc.invalidateQueries({ queryKey: ["tribal"] });
      qc.invalidateQueries({ queryKey: ["documents", project] });
      toast(`${r.notes} note${r.notes === 1 ? "" : "s"} filed, ${r.proposals.length} convention${r.proposals.length === 1 ? "" : "s"} proposed.`);
    },
    onError: (e) => toast(`Not filed: ${(e as Error).message}`),
  });
  const any = Object.values(answers).some((a) => a.trim());
  return (
    <div className="card" style={{ marginTop: 16 }}>
      <div className="card-head"><Save size={16} strokeWidth={1.6} /><h3 className="grow">Written interview</h3></div>
      <div style={{ padding: "10px 16px 16px", display: "grid", gap: 10 }}>
        <p className="small mute">The interviewer's questions, answered in writing. Every answer becomes a note; answers that
          state a naming rule in the shape asked for become proposed conventions, which change nothing until a person approves them.</p>
        <label className="field">Who is answering
          <input className="input" value={person} onChange={(e) => setPerson(e.target.value)} placeholder="Name and role, e.g. Sam, facilities lead" />
        </label>
        {questions.map((q) => (
          <label key={q.id} className="field">{q.text}
            <textarea className="input" rows={2} value={answers[q.id] ?? ""} onChange={(e) => setAnswers({ ...answers, [q.id]: e.target.value })} style={{ height: "auto", padding: 8 }} />
          </label>
        ))}
        <div className="row" style={{ gap: 8 }}>
          <button className="btn primary sm" disabled={file.isPending || !person.trim() || !any} onClick={() => file.mutate()}>
            {file.isPending ? <Spinner size={14} /> : <Save size={14} />} File the answers
          </button>
          {!person.trim() && <span className="xs mute">Say who is answering.</span>}
        </div>
        {last && last.unread.length > 0 && (
          <div className="note">{last.unread.map((u, i) => <div key={i}>Kept as a note only: “{u.answer}” ({u.why})</div>)}</div>
        )}
      </div>
    </div>
  );
}
