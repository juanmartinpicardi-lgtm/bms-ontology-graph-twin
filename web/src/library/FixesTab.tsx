// The Fixes tab of a library entry: the unit's alarms, fault codes and symptoms, each with what it means, its causes,
// what to check, and the document page it is read from (opens the library's copy at that page). Rules pick the pages of
// the service and installation documents; the model reads only those (job library_fixes); a person confirms the list.
// An entry with no such document says what is missing and never shows invented content (equipment_library/fixes.py).
import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, ChevronDown, ChevronRight, FileText, Search, Wrench, X } from "lucide-react";
import { get, send } from "../api/client";
import { useApp } from "../state";
import { Empty, ErrorNote, Spinner, plural } from "../ui";
import "./fixes.css";

export type Fix = {
  code: string; name: string; kind: "alarm" | "symptom"; category: string; category_label: string; meaning: string;
  causes: string[]; actions: string[]; resets: "automatic" | "manual" | "not_stated"; document: string; page: number;
  confidence: number; on_page?: boolean; document_title: string; url?: string | null; file?: string | null;
};
export type Fixes = {
  entry: string; fixes: Fix[]; status?: string; approved_by?: string | null; notes?: string;
  missing: { why: string; text: string; documents?: string[] } | null;
  read?: { method: string; job?: string; model?: string; date?: string; cost_usd?: number;
    pages?: { document: string; page: number }[]; searched?: { document: string; pages: number }[] } | null;
  categories: Record<string, string>;
};

const RESETS: Record<string, string> = { automatic: "resets by itself", manual: "manual reset" };
// A fault code is short (E01, F4, ALC01); a longer one is the message the unit's display shows (Lochinvar).
const short = (code: string) => !!code && code.length <= 10;
const MISSING: Record<string, string> = {
  no_fault_pages: "No fault finding in its documents", no_manual: "No manual to read alarms from",
  no_model: "No model named yet", stand_in: "A stand-in has no manuals",
};

export function FixesTab({ id, onDocuments }: { id: string; onDocuments: () => void }) {
  const key = ["library-fixes", id];
  const { data, error, isLoading } = useQuery({ queryKey: key, queryFn: () => get<Fixes>(`/api/library/entries/${encodeURIComponent(id)}/fixes`) });
  const [q, setQ] = useState("");
  const [cat, setCat] = useState("");
  const [open, setOpen] = useState<Set<number>>(new Set());
  const rows = data?.fixes ?? [];
  const cats = useMemo(() => {
    const n = new Map<string, { label: string; count: number }>();
    for (const r of rows) n.set(r.category, { label: r.category_label, count: (n.get(r.category)?.count ?? 0) + 1 });
    return [...n.entries()].sort((a, b) => b[1].count - a[1].count);
  }, [rows]);
  const words = q.toLowerCase().split(/\s+/).filter(Boolean);
  const view = rows.map((r, i) => ({ r, i })).filter(({ r }) => (!cat || r.category === cat)
    && words.every((w) => `${r.code} ${r.name} ${r.meaning} ${r.causes.join(" ")} ${r.actions.join(" ")}`.toLowerCase().includes(w)));

  if (error) return <ErrorNote error={error} />;
  if (isLoading || !data) return <div className="card pad"><Spinner /></div>;
  if (data.missing) return <Missing m={data.missing} onDocuments={onDocuments} />;

  const docs = [...new Set(rows.map((r) => r.document_title))];
  const toggle = (i: number) => setOpen((s) => { const t = new Set(s); if (t.has(i)) t.delete(i); else t.add(i); return t; });
  const all = view.length > 0 && view.every(({ i }) => open.has(i));
  return (
    <>
      <div className="row wrap" style={{ gap: 10 }}>
        <span className="small text2">
          {plural(rows.filter((r) => r.kind === "alarm").length, "alarm")} and {plural(rows.filter((r) => r.kind === "symptom").length, "symptom")} read from {docs.length === 1 ? docs[0] : plural(docs.length, "document")}
        </span>
        <span className="grow" />
        <div className="input-icon" style={{ width: 240 }}>
          <Search size={14} />
          <input className="input" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Find a code, alarm or cause" aria-label="Find a fix" />
        </div>
        <button className="btn ghost sm" onClick={() => setOpen(all ? new Set() : new Set(view.map(({ i }) => i)))}>{all ? "Fold all" : "Open all"}</button>
      </div>
      {cats.length > 1 && (
        <div className="lib-filters">
          <button className={`chip${!cat ? " on" : ""}`} onClick={() => setCat("")}>All<span className="n">{rows.length}</span></button>
          {cats.map(([k, c]) => (
            <button key={k} className={`chip${cat === k ? " on" : ""}`} onClick={() => setCat(cat === k ? "" : k)}>{c.label}<span className="n">{c.count}</span></button>
          ))}
        </div>
      )}
      <div className="card fix-list" role="list" aria-label="Alarms and fault finding">
        {view.length === 0 && <div className="pad small mute">No fix matches.</div>}
        {view.map(({ r, i }) => {
          const on = open.has(i);
          const href = r.file ? `${r.file}#page=${r.page}` : r.url ? `${r.url}#page=${r.page}` : undefined;
          return (
            <div key={i} className={`fix${on ? " on" : ""}`} role="listitem">
              <button className="fix-head" onClick={() => toggle(i)} aria-expanded={on} aria-label={`${r.code || r.name}: ${on ? "fold" : "open"}`}>
                {on ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
                <span className={`fix-code${short(r.code) ? "" : " none"}`}>{short(r.code) ? r.code : r.code ? "message" : r.kind === "symptom" ? "symptom" : "—"}</span>
                <span className="fix-name ellipsis">{r.name}</span>
                <span className="badge">{r.category_label}</span>
                <span className="xs mute nowrap">p. {r.page}</span>
              </button>
              {on && (
                <div className="fix-body">
                  {r.code && !short(r.code) && r.code.toLowerCase() !== r.name.toLowerCase() && <p className="small">Shown on the display: <span className="mono">{r.code}</span></p>}
                  {r.meaning && <p className="small">{r.meaning}</p>}
                  <div className="fix-cols">
                    <div>
                      <div className="panel-title">Possible causes</div>
                      {r.causes.length ? <ol>{r.causes.map((c, k) => <li key={k}>{c}</li>)}</ol> : <p className="xs faint">The page gives none.</p>}
                    </div>
                    <div>
                      <div className="panel-title">What to check or do</div>
                      {r.actions.length ? <ol>{r.actions.map((c, k) => <li key={k}>{c}</li>)}</ol> : <p className="xs faint">The page gives none.</p>}
                    </div>
                  </div>
                  <div className="row wrap xs mute" style={{ gap: 10 }}>
                    {href ? <a className="link" href={href} target="_blank" rel="noreferrer"><FileText size={12} /> {r.document_title}, page {r.page}</a>
                      : <span>{r.document_title}, page {r.page}</span>}
                    <span>{r.category_label}</span>
                    {RESETS[r.resets] && <span>{RESETS[r.resets]}</span>}
                    <span title="How sure the reader is that the row is read right">read with {Math.round(r.confidence * 100)}% confidence</span>
                    {r.on_page === false && <span className="badge warn" title="The check could not find the code or its words on the cited page: compare with the page">check the page</span>}
                  </div>
                </div>
              )}
            </div>
          );
        })}
      </div>
      <Review id={id} d={data} />
    </>
  );
}

function Missing({ m, onDocuments }: { m: NonNullable<Fixes["missing"]>; onDocuments: () => void }) {
  return (
    <div className="card lib-fill">
      <Empty icon={<Wrench size={24} />} title={MISSING[m.why] ?? "Nothing to show yet"}>
        <div style={{ display: "grid", gap: 8, justifyItems: "center" }}>
          <span>{m.text}</span>
          {(m.documents ?? []).length > 0 && (
            <ul className="fix-searched">{m.documents!.map((d) => <li key={d}>{d}</li>)}</ul>
          )}
          {m.why !== "stand_in" && <button className="btn sm" onClick={onDocuments}><FileText size={14} /> Go to its documents</button>}
        </div>
      </Empty>
    </div>
  );
}

function Review({ id, d }: { id: string; d: Fixes }) {
  const qc = useQueryClient();
  const { toast } = useApp();
  const [why, setWhy] = useState("");
  const decide = useMutation({
    mutationFn: (decision: "approved" | "rejected") => send<Fixes>("POST", `/api/library/entries/${encodeURIComponent(id)}/fixes/review`, { decision, why }),
    onSuccess: (r, decision) => {
      qc.setQueryData(["library-fixes", id], r);
      setWhy("");
      toast(`${decision === "approved" ? "Confirmed" : "Rejected"} the fixes. Saved with your name and in your journal.`);
    },
    onError: (e) => toast(`Not saved: ${(e as Error).message}`),
  });
  const r = d.read;
  return (
    <div className="card">
      <div className="pad" style={{ display: "grid", gap: 8 }}>
        <div className="xs mute">
          Pages picked by rule ({plural(r?.pages?.length ?? 0, "page")}), read by {r?.model ?? "a model"}{r?.date && ` on ${r.date}`} (job {r?.job ?? "library_fixes"}).
          {" "}Every row cites its page; nothing here comes from outside the documents.
          {d.status && d.status !== "proposed" && <> · <span className={`badge ${d.status === "approved" ? "good" : "bad"}`}>{d.status}</span>{d.approved_by && ` by ${d.approved_by}`}</>}
        </div>
        {d.notes && <p className="small text2">{d.notes}</p>}
        {d.status === "proposed" && (
          <div className="row wrap" style={{ gap: 8 }}>
            <input className="input grow" style={{ minWidth: 200 }} value={why} onChange={(e) => setWhy(e.target.value)} placeholder="Why (optional, kept with the decision)" aria-label="Why" />
            <button className="btn primary sm" disabled={decide.isPending} onClick={() => decide.mutate("approved")}><Check size={14} /> Confirm the fixes</button>
            <button className="btn danger sm" disabled={decide.isPending} onClick={() => decide.mutate("rejected")}><X size={14} /> Reject</button>
            {decide.isPending && <Spinner size={14} />}
          </div>
        )}
      </div>
    </div>
  );
}
