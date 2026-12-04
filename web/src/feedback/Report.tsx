// The report: what a feedback mode session or an interview came to, before it is sent. Everything in it can be
// changed: the title, the summary, each point (its words, its kind, its reason), the quotes and the files. Nothing
// reaches the product team until Send. Closing it keeps it as a draft in My feedback.
import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router";
import { Check, Plus, Trash2, X } from "lucide-react";
import { send, upload } from "../api/client";
import { useApp } from "../state";
import { FileRow, KindBadge, PickFiles, ScreenCard } from "./parts";
import { HOW_WORDS, useFeedback, whatWords, type FbDoc, type FbNote, type Kind } from "./state";

let made = 0;
const blank = (): FbNote => ({ id: `new-${++made}`, kind: "Note", text: "", why: "", follow_up: "", place: "", area: "", screen: null, pin: null, via: "added", status: "New", at: "" });

function Grow({ value, onChange, label, placeholder, className = "" }: { value: string; onChange: (v: string) => void; label: string; placeholder?: string; className?: string }) {
  const el = useRef<HTMLTextAreaElement>(null);
  useEffect(() => { const t = el.current; if (t) { t.style.height = "auto"; t.style.height = t.scrollHeight + 2 + "px"; } }, [value]);
  return <textarea ref={el} rows={1} className={`fb-edit ${className}`} value={value} aria-label={label} placeholder={placeholder} onChange={(e) => onChange(e.target.value)} />;
}

export function Report() {
  const fb = useFeedback();
  const { toast } = useApp();
  const nav = useNavigate();
  const first = fb.report!;
  const [d, setD] = useState<FbDoc>(first);
  const [busy, setBusy] = useState<"" | "send" | "save" | "drop">("");
  const [sent, setSent] = useState(false);
  const [err, setErr] = useState("");
  const dirty = useRef(false);
  const set = (p: Partial<FbDoc>) => { dirty.current = true; setD((x) => ({ ...x, ...p })); };
  const setItem = (id: string, p: Partial<FbNote>) => set({ items: d.items.map((i) => (i.id === id ? { ...i, ...p } : i)) });

  const save = async () => {
    if (!dirty.current) return d;
    const out = await send<FbDoc>("PATCH", `/api/feedback/${d.id}`, { title: d.title, summary: d.summary, quotes: d.quotes, items: d.items.filter((i) => i.text.trim()) });
    dirty.current = false;
    setD(out);
    return out;
  };
  const run = async (what: "send" | "save" | "drop", f: () => Promise<void>) => {
    setBusy(what);
    setErr("");
    try { await f(); } catch (e) { setErr((e as Error).message); } finally { setBusy(""); }
  };
  const keep = () => run("save", async () => { await save(); fb.closeReport(); toast("Kept as a draft in My feedback. Nothing was sent."); });
  const go = () => run("send", async () => { await save(); setD(await send<FbDoc>("POST", `/api/feedback/${d.id}/send`)); setSent(true); });
  const drop = () => {
    if (!window.confirm("Discard this feedback? Its points and files are removed.")) return;
    void run("drop", async () => { await send("DELETE", `/api/feedback/${d.id}`); fb.closeReport(); toast("The feedback was discarded."); });
  };
  const addFiles = (files: File[]) => run("save", async () => { await save(); setD(await upload<FbDoc>(`/api/feedback/${d.id}/files`, files)); });
  const dropFile = (id: string) => run("save", async () => { await save(); setD(await send<FbDoc>("DELETE", `/api/feedback/${d.id}/files/${id}`)); });

  useEffect(() => {
    const esc = (e: KeyboardEvent) => { if (e.key === "Escape" && !busy) void (sent ? fb.closeReport() : keep()); };
    window.addEventListener("keydown", esc);
    return () => window.removeEventListener("keydown", esc);
  });

  if (sent) {
    return (
      <div className="fb-layer" role="dialog" aria-modal="true" aria-label="Feedback sent">
        <div className="fb-start">
          <span className="fb-done"><Check size={26} /></span>
          <h2>Sent to the product team</h2>
          <p className="mute">{whatWords({ points: d.items.length, files: d.files.length }) || "Your summary"}. You can follow where each point stands, and add a comment, under My feedback.</p>
          <div className="row" style={{ gap: 8 }}>
            <button className="btn primary" onClick={fb.closeReport}>Done</button>
            <button className="btn" onClick={() => { fb.closeReport(); nav(`/feedback?tab=mine&sel=${d.id}`); }}>Open it in My feedback</button>
          </div>
        </div>
      </div>
    );
  }
  const empty = !d.items.some((i) => i.text.trim()) && !d.files.length && !d.summary.trim();
  return (
    <div className="fb-layer" role="dialog" aria-modal="true" aria-label="Your feedback report">
      <header className="fb-layer-head">
        <b>Your report</b>
        <span className="mute small">{HOW_WORDS[d.how]} · nothing is sent until you press Send</span>
        <span className="grow" />
        <button className="btn ghost sm" onClick={drop} disabled={!!busy}><Trash2 size={14} /> Discard</button>
        <button className="btn sm" onClick={() => void keep()} disabled={!!busy}>Keep as a draft</button>
        <button className="btn primary sm" onClick={() => void go()} disabled={!!busy || empty}>{busy === "send" ? "Sending…" : "Send to the product team"}</button>
        <button className="btn ghost icon sm" onClick={() => void keep()} disabled={!!busy} title="Close and keep as a draft (Esc)" aria-label="Close and keep as a draft"><X size={16} /></button>
      </header>
      <div className="fb-report">
        {err && <div className="note bad" role="alert">{err}</div>}
        <Grow className="fb-title" value={d.title} label="Title" placeholder="A title for this feedback" onChange={(v) => set({ title: v })} />
        <div className="col" style={{ gap: 6 }}>
          <span className="panel-title">Summary</span>
          <Grow value={d.summary} label="Summary" placeholder="In two or three sentences: what should the team take from this? (optional)" onChange={(v) => set({ summary: v })} />
        </div>

        <div className="col" style={{ gap: 8 }}>
          <span className="panel-title">Points <span className="count">{d.items.length}</span></span>
          {d.items.map((it, k) => (
            <div key={it.id} className="fb-note edit">
              <ScreenCard screen={it.screen} pin={it.pin} n={k + 1} onGo={() => void keep()} />
              <div className="col" style={{ gap: 4, minWidth: 0 }}>
                <div className="row" style={{ gap: 6 }}>
                  <KindBadge kind={it.kind} onChange={(kind: Kind) => setItem(it.id, { kind })} />
                  <span className="xs mute ellipsis grow">{it.place || (it.via === "interview" ? "From the interview" : "Added by you")}{it.pin ? ` · ${it.pin.label}` : ""}</span>
                  <button className="btn ghost icon sm" onClick={() => set({ items: d.items.filter((x) => x.id !== it.id) })} title="Remove this point" aria-label={`Remove point ${k + 1}`}><X size={13} /></button>
                </div>
                <Grow value={it.text} label={`Point ${k + 1}`} placeholder="The point, in one or two sentences" onChange={(v) => setItem(it.id, { text: v })} />
                <Grow className="why" value={it.why} label={`Why point ${k + 1} matters`} placeholder="Why it matters (optional)" onChange={(v) => setItem(it.id, { why: v })} />
              </div>
            </div>
          ))}
          <button className="btn ghost sm" style={{ alignSelf: "flex-start" }} onClick={() => set({ items: [...d.items, blank()] })}><Plus size={14} /> Add a point</button>
        </div>

        {!!d.quotes.length && (
          <div className="col" style={{ gap: 6 }}>
            <span className="panel-title">In your words</span>
            {d.quotes.map((q, i) => (
              <div key={i} className="fb-quote">
                <Grow value={q} label={`Quote ${i + 1}`} onChange={(v) => set({ quotes: d.quotes.map((x, j) => (j === i ? v : x)) })} />
                <button className="btn ghost icon sm" onClick={() => set({ quotes: d.quotes.filter((_, j) => j !== i) })} title="Remove this quote" aria-label={`Remove quote ${i + 1}`}><X size={13} /></button>
              </div>
            ))}
          </div>
        )}

        <div className="col" style={{ gap: 6 }}>
          <div className="row" style={{ gap: 8 }}>
            <span className="panel-title grow">Files <span className="count">{d.files.length}</span></span>
            <PickFiles label="Attach a file" onFiles={(f) => void addFiles(f)}><Plus size={14} /> Attach a file</PickFiles>
          </div>
          {d.files.map((f) => <FileRow key={f.id} f={f} href={`/api/feedback/${d.id}/files/${f.id}`} onRemove={() => void dropFile(f.id)} />)}
          {!d.files.length && <span className="small mute">Any file helps: a marked-up PDF, a screenshot, a spreadsheet, a station export. Up to 25 MB each.</span>}
        </div>
      </div>
    </div>
  );
}
