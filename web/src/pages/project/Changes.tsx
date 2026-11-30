// Changes (D9): upload a revised document and see what it changes before anything changes. The app reads it again
// (and the old one the same way), then shows the diff of the graph side by side (added in green, removed in red,
// changed with before and after) and, next to it, everything the change touches: point schedule rows, controllers and
// modules, the order, system tests, graphics and outputs. Accept or reject item by item or all at once; export the
// change list (the evidence for a change order) in the contractor's format.
import { useRef, useState } from "react";
import { Link } from "react-router";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, Download, FileDiff, FlaskConical, GitCompare, History, Upload, X } from "lucide-react";
import { enc, get, pp, send, upload } from "../../api/client";
import type { ChangeItem, ChangeRevision, ChangesPage, ImpactArea, ImpactEntry } from "../../api/types";
import { useApp, usePublishScreen } from "../../state";
import { Empty, ErrorNote, Loading, Spinner, fmtWhen } from "../../ui";
import { useProjectId } from "./ProjectLayout";

const AREAS: [ImpactArea, string, string][] = [
  ["points", "Point schedule rows", "points"],
  ["io_plan", "Controllers and modules (I/O plan)", "points"],
  ["order", "Controllers and modules to order", "points"],
  ["tests", "System-test scenarios", "plant"],
  ["graphics", "Graphics and 3D", "graphics"],
  ["outputs", "Outputs", "outputs"],
];
const OP: Record<string, [string, string]> = {
  added: ["good", "Added"],
  removed: ["bad", "Removed"],
  changed: ["warn", "Changed"],
  renamed: ["accent", "Renamed"],
  stale: ["warn", "To rebuild"],
};
const REV_STATUS: Record<string, [string, string]> = {
  proposed: ["warn", "Waiting for a decision"],
  accepted: ["good", "Accepted"],
  partial: ["accent", "Partly accepted"],
  rejected: ["bad", "Rejected"],
  no_change: ["", "No change"],
};
const ITEM_STATUS: Record<string, [string, string]> = {
  proposed: ["warn", "Proposed"],
  accepted: ["good", "Accepted"],
  rejected: ["bad", "Rejected"],
};

export function Changes() {
  const project = useProjectId();
  const qc = useQueryClient();
  const { toast } = useApp();
  const base = `${pp(project)}/changes`;
  const page = useQuery({ queryKey: ["changes", project], queryFn: () => get<ChangesPage>(base) });
  usePublishScreen({ page: "changes", title: "Changes", project });
  const [picked, setPicked] = useState<number | null>(null);
  const shown = picked ?? page.data?.open ?? page.data?.revisions[0]?.revision ?? null;
  const rev = useQuery({
    queryKey: ["changes", project, shown],
    queryFn: () => get<ChangeRevision>(`${base}/${shown}`),
    enabled: shown != null,
  });

  const refresh = (r?: ChangeRevision) => {
    if (r) qc.setQueryData(["changes", project, r.revision], r);
    qc.invalidateQueries({ queryKey: ["changes", project] });
    ["review", "project", "projects", "tree", "node", "outputs", "iolist"].forEach((k) => qc.invalidateQueries({ queryKey: [k] }));
  };
  const said = (r: ChangeRevision) => {
    setPicked(r.revision);
    refresh(r);
    toast(r.status === "no_change" ? `${r.file}: nothing changes.` : `${r.file}: ${r.items.length} ${r.items.length === 1 ? "change" : "changes"} to review.`);
  };
  const up = useMutation({
    mutationFn: ({ step, file }: { step: string; file: File }) => upload<ChangeRevision>(`${base}/upload`, [file], { step }),
    onSuccess: said,
    onError: (e) => toast(`Could not read it: ${(e as Error).message}`),
  });
  const test = useMutation({
    mutationFn: (fixture: string) => send<ChangeRevision>("POST", `${base}/test`, { fixture }),
    onSuccess: said,
    onError: (e) => toast(`Could not read it: ${(e as Error).message}`),
  });
  const decide = useMutation({
    mutationFn: ({ action, items }: { action: "accept" | "reject"; items?: string[] }) =>
      send<ChangeRevision>("POST", `${base}/${shown}/${action}`, { items: items ?? null }),
    onSuccess: (r, v) => {
      refresh(r);
      const n = v.items?.length ?? 0;
      toast(`${v.action === "accept" ? "Accepted" : "Rejected"} ${n ? `${n} ${n === 1 ? "item" : "items"}` : "every remaining item"}.`);
    },
    onError: (e) => toast(`Could not save: ${(e as Error).message}`),
  });

  if (page.error) return <div className="page"><ErrorNote error={page.error} /></div>;
  if (page.isLoading || !page.data) return <Loading what="Checking the revisions" />;
  const d = page.data;
  const reading = up.isPending || test.isPending;

  return (
    <div className="page">
      <div className="page-head">
        <div className="grow">
          <h2 style={{ fontSize: 18 }}>Changes</h2>
          <p>
            Upload a revised document: the app reads it again and lists what it changes in the graph and everything that touches,
            before anything changes. Nothing moves until you accept.
          </p>
        </div>
      </div>

      {!d.available ? (
        <Empty icon={<GitCompare size={28} />} title="Not for this project">{d.why}</Empty>
      ) : (
        <>
          <UploadCard page={d} busy={reading} disabled={reading || d.open != null}
            onFile={(step, file) => up.mutate({ step, file })} onTest={(f) => test.mutate(f)} />
          {reading && (
            <div className="note accent small" style={{ marginTop: 12 }}>
              <Spinner size={14} /> Reading the revised document, and the current one the same way to compare them (about 15 seconds)…
            </div>
          )}
          {d.revisions.length > 0 && (
            <div className="row wrap" style={{ gap: 6, margin: "16px 0 10px" }}>
              <History size={14} className="mute" />
              {d.revisions.map((r) => (
                <button key={r.revision} className={`btn sm${r.revision === shown ? " primary" : " ghost"}`} onClick={() => setPicked(r.revision)}
                  title={`${r.file}, ${REV_STATUS[r.status]?.[1] ?? r.status}`}>
                  Revision {r.revision}
                </button>
              ))}
            </div>
          )}
          {shown == null ? (
            <Empty icon={<FileDiff size={28} />} title="No revised document yet">
              Upload one above, or try a test revision of the Troop D package.
            </Empty>
          ) : rev.error ? (
            <ErrorNote error={rev.error} />
          ) : !rev.data ? (
            <Loading what="Opening the revision" />
          ) : (
            <Revision r={rev.data} base={base} project={project} busy={decide.isPending}
              onDecide={(action, items) => decide.mutate({ action, items })} />
          )}
        </>
      )}
    </div>
  );
}

function UploadCard({ page, busy, disabled, onFile, onTest }: {
  page: ChangesPage; busy: boolean; disabled: boolean; onFile: (step: string, f: File) => void; onTest: (fixture: string) => void;
}) {
  const input = useRef<HTMLInputElement>(null);
  const [step, setStep] = useState(page.steps[0]?.id ?? "");
  const st = page.steps.find((s) => s.id === step);
  const tests = page.steps.flatMap((s) => s.tests.map((t) => ({ ...t, step: s.title })));
  return (
    <section className="card">
      <div className="card-head">
        <Upload size={16} className="mute" />
        <h3 className="grow">Upload a revised document</h3>
        {page.open != null && <span className="xs" style={{ color: "var(--warn)" }}>Decide revision {page.open} first</span>}
      </div>
      <div className="col" style={{ gap: 10, padding: "12px 16px" }}>
        <div className="row wrap" style={{ gap: 8 }}>
          <select className="input" style={{ height: 30, width: 220 }} value={step} onChange={(e) => setStep(e.target.value)} disabled={disabled}>
            {page.steps.map((s) => <option key={s.id} value={s.id}>{s.title}</option>)}
          </select>
          <span className="small mute grow">
            {st ? <>Replaces {st.files.length ? <b>{st.files.join(", ")}</b> : "nothing yet"} ({st.types.map((t) => `.${t}`).join(", ")})</> : null}
          </span>
          <input ref={input} type="file" hidden accept={st?.types.map((t) => `.${t}`).join(",")}
            onChange={(e) => { const f = e.target.files?.[0]; if (f && st) onFile(st.id, f); e.target.value = ""; }} />
          <button className="btn sm primary" disabled={disabled || !st} onClick={() => input.current?.click()}>
            {busy ? <Spinner size={14} /> : <Upload size={14} />} Choose the revised file
          </button>
        </div>
        {tests.length > 0 && (
          <div className="col" style={{ gap: 6 }}>
            <div className="xs mute row" style={{ gap: 6 }}><FlaskConical size={13} /> Try a test revision of the Troop D package</div>
            <div className="row wrap" style={{ gap: 6 }}>
              {tests.map((t) => (
                <button key={t.id} className="btn sm ghost" disabled={disabled} onClick={() => onTest(t.id)} title={`${t.step}: ${t.what}`}>
                  {t.title}
                </button>
              ))}
            </div>
          </div>
        )}
      </div>
    </section>
  );
}

function Revision({ r, base, project, busy, onDecide }: {
  r: ChangeRevision; base: string; project: string; busy: boolean; onDecide: (a: "accept" | "reject", items?: string[]) => void;
}) {
  const [tone, label] = REV_STATUS[r.status] ?? ["", r.status];
  const open = r.decided.proposed > 0;
  const impactTotal = AREAS.reduce((n, [a]) => n + (r.impact[a]?.length ?? 0), 0);
  return (
    <div className="col" style={{ gap: 14 }}>
      <section className="card pad col" style={{ gap: 8 }}>
        <div className="row wrap" style={{ gap: 10 }}>
          <FileDiff size={18} className="mute" />
          <div className="grow">
            <b>Revision {r.revision}: {r.file}</b>
            <div className="xs mute">
              {r.replaced ? <>replaces {r.replaced} · </> : null}uploaded {fmtWhen(r.uploaded_at)}{r.uploaded_by ? ` by ${r.uploaded_by}` : ""}
              {r.decided_at ? ` · decided ${fmtWhen(r.decided_at)}${r.decided_by ? ` by ${r.decided_by}` : ""}` : ""}
            </div>
          </div>
          <span className={`badge ${tone}`}>{label}</span>
          {open && (
            <>
              <button className="btn sm primary" disabled={busy} onClick={() => onDecide("accept")}>
                {busy ? <Spinner size={14} /> : <Check size={14} />} Accept all ({r.decided.proposed})
              </button>
              <button className="btn sm" disabled={busy} onClick={() => onDecide("reject")}><X size={14} /> Reject all</button>
            </>
          )}
          {r.items.length > 0 && (
            <span className="row" style={{ gap: 4 }}>
              <a className="btn sm ghost" href={`${base}/${r.revision}/export`} title="The change list in the contractor's format: CSV, Excel and PDF in one zip">
                <Download size={14} /> Export change list
              </a>
              {["changes.csv", "change_list.xlsx", "change_list.pdf"].map((f) => (
                <a key={f} className="btn sm ghost" href={`${base}/${r.revision}/export?file=${enc(f)}`} title={`Download ${f}`}>
                  {f.split(".")[1].toUpperCase()}
                </a>
              ))}
            </span>
          )}
        </div>
        <div className="kpis">
          <div className="kpi"><b>{r.items.length}</b><span>{r.items.length === 1 ? "change" : "changes"} in the graph</span></div>
          {AREAS.map(([a, t]) => (
            <div key={a} className="kpi"><b>{r.impact[a]?.length ?? 0}</b><span>{t.toLowerCase()}</span></div>
          ))}
        </div>
        {(r.impact.notes ?? []).map((n) => <div key={n} className="xs mute">{n}</div>)}
        {open && <div className="xs mute">Accepted changes enter the graph at revision {r.revision} under the usual review rules (confirmed when the reading is sure, otherwise proposed on the Review page); rejected ones stay out.</div>}
      </section>

      {r.status === "no_change" ? (
        <Empty icon={<Check size={28} />} title="Nothing changes">The revised document gives the same graph as the current one.</Empty>
      ) : (
        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(min(420px, 100%), 1fr))", gap: 14, alignItems: "start" }}>
          <section className="card">
            <div className="card-head"><GitCompare size={16} className="mute" /><h3 className="grow">What changes in the graph</h3></div>
            <div className="col" style={{ gap: 12, padding: "12px 16px" }}>
              {r.items.map((i) => <Item key={i.id} i={i} busy={busy} onDecide={onDecide} />)}
            </div>
          </section>
          <section className="card">
            <div className="card-head">
              <h3 className="grow">What it touches</h3>
              <span className="xs mute">{impactTotal} {impactTotal === 1 ? "entry" : "entries"}</span>
            </div>
            <div className="col" style={{ gap: 14, padding: "12px 16px" }}>
              {AREAS.map(([a, t, pageKey]) => <Area key={a} title={t} entries={r.impact[a] ?? []} to={`/p/${project}/${pageKey}`} />)}
            </div>
          </section>
        </div>
      )}
    </div>
  );
}

// Before in red (struck through when it was replaced), after in green; an empty side stays plain.
const side = (op: string, which: "before" | "after", v: string | null) => {
  if (v == null || v === "–" || (which === "before" && op === "added") || (which === "after" && op === "removed"))
    return { color: "var(--mute)" };
  return which === "before"
    ? { background: "var(--bad-soft)", textDecoration: op === "removed" ? undefined : "line-through" }
    : { background: "var(--good-soft)" };
};

function Item({ i, busy, onDecide }: { i: ChangeItem; busy: boolean; onDecide: (a: "accept" | "reject", items?: string[]) => void }) {
  const [tone, label] = OP[i.op] ?? ["", i.op];
  const [st, stLabel] = ITEM_STATUS[i.status] ?? ["", i.status];
  const edge = i.op === "added" ? "var(--good)" : i.op === "removed" ? "var(--bad)" : i.op === "renamed" ? "var(--accent)" : "var(--warn)";
  return (
    <div className="col" style={{ gap: 6, borderLeft: `3px solid ${edge}`, paddingLeft: 10, opacity: i.status === "rejected" ? 0.6 : 1 }}>
      <div className="row wrap" style={{ gap: 8 }}>
        <span className={`badge ${tone}`}>{label}</span>
        <b className="grow">{i.label}</b>
        <span className="xs mute">{i.element === "edge" ? `link · ${i.kind}` : i.kind}</span>
        {i.status === "proposed" ? (
          <>
            <button className="btn icon sm" disabled={busy} title="Accept this change" onClick={() => onDecide("accept", [i.id])}><Check size={14} /></button>
            <button className="btn icon sm ghost" disabled={busy} title="Reject this change" onClick={() => onDecide("reject", [i.id])}><X size={14} /></button>
          </>
        ) : (
          <span className={`badge ${st}`} title={i.decided_by ? `by ${i.decided_by} ${fmtWhen(i.decided_at)}` : undefined}>{stLabel}</span>
        )}
      </div>
      {i.fields.length > 0 && (
        <table className="plain small" style={{ tableLayout: "fixed", width: "100%" }}>
          <thead>
            <tr className="xs mute"><th style={{ width: "26%", textAlign: "left" }}>Field</th><th style={{ textAlign: "left" }}>Before</th><th style={{ textAlign: "left" }}>After</th></tr>
          </thead>
          <tbody>
            {i.fields.map((f) => (
              <tr key={f.field}>
                <td className="xs mute">{f.field}</td>
                <td style={{ ...side(i.op, "before", f.before), wordBreak: "break-word" }}>{f.before ?? "–"}</td>
                <td style={{ ...side(i.op, "after", f.after), wordBreak: "break-word" }}>{f.after ?? "–"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {(i.source_file || i.source_ref) && (
        <div className="xs mute">Source: {i.source_file}{i.source_ref ? `, ${i.source_ref}` : ""}</div>
      )}
    </div>
  );
}

function Area({ title, entries, to }: { title: string; entries: ImpactEntry[]; to: string }) {
  const [all, setAll] = useState(false);
  const list = all ? entries : entries.slice(0, 12);
  return (
    <div className="col" style={{ gap: 6 }}>
      <div className="row" style={{ gap: 8 }}>
        <div className="panel-title grow">{title}</div>
        <span className="badge">{entries.length}</span>
        {entries.length > 0 && <Link to={to} className="xs" style={{ color: "var(--accent)" }}>Open →</Link>}
      </div>
      {entries.length === 0 ? (
        <div className="xs mute">Not touched.</div>
      ) : (
        <>
          {list.map((e) => {
            const [tone, label] = OP[e.op] ?? ["", e.op];
            const detail = e.qty_before !== undefined && e.qty_after !== undefined && e.qty_before !== e.qty_after
              ? `quantity ${e.qty_before} → ${e.qty_after}`
              : (e.fields ?? []).map((f) => `${f.field}: ${f.before} → ${f.after}`).join("; ");
            return (
              <div key={e.key} className="row small" style={{ gap: 8, alignItems: "flex-start" }}>
                <span className={`badge ${tone}`} style={{ minWidth: 70, justifyContent: "center" }}>{label}</span>
                <div className="grow">
                  <div>{e.label}{e.edited ? <span className="xs" style={{ color: "var(--warn)" }}> · edited by hand</span> : null}</div>
                  {detail && <div className="xs mute">{detail}</div>}
                  {(e.why ?? []).length > 0 && <div className="xs mute">{e.why!.join("; ")}</div>}
                </div>
              </div>
            );
          })}
          {entries.length > list.length && (
            <button className="btn sm ghost" style={{ alignSelf: "flex-start" }} onClick={() => setAll(true)}>Show all {entries.length}</button>
          )}
        </>
      )}
    </div>
  );
}
