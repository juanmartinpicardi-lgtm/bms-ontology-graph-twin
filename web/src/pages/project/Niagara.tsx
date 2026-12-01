// Niagara (D8). Two ways into a Niagara station:
//  - New work: the station skeleton (.bog) and its tag file, built from the confirmed I/O plan and checked here
//    without Workbench; the files download from Outputs.
//  - Existing station: upload it, review its points, then write Haystack and Brick tags into a COPY of it. The app
//    never writes on its own: the person sees the diff, ticks that they checked it, and confirms; every write is
//    logged (what, where, when, who) and the latest one can be undone.
//  - Steps 3 and 4 on the new station: wiresheet logic and graphics per unit (NiagaraSteps34.tsx).
import { useMemo, useRef, useState } from "react";
import { Link } from "react-router";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle, CheckCircle2, Download, Eye, FileUp, History, PenLine, Server, ShieldCheck, Undo2, XCircle,
} from "lucide-react";
import { enc, get, pp, send, upload } from "../../api/client";
import type { NiagaraChange, NiagaraPage, NiagaraPreview, NiagaraStation, NiagaraWrite } from "../../api/types";
import { useApp, usePublishScreen } from "../../state";
import { Empty, ErrorNote, Loading, Spinner, fmtBytes, fmtWhen } from "../../ui";
import { useProjectId } from "./ProjectLayout";
import { Steps34Card } from "./NiagaraSteps34";

const PAGE = 150; // points shown at once in the diff

export function Niagara() {
  const project = useProjectId();
  const base = `${pp(project)}/niagara`;
  const qc = useQueryClient();
  const { toast } = useApp();
  const key = ["niagara", project];
  const { data, error, isLoading } = useQuery({ queryKey: key, queryFn: () => get<NiagaraPage>(base) });
  usePublishScreen({ page: "niagara", title: "Niagara", project });
  const [picked, setPicked] = useState<string | null>(null);
  const file = useRef<HTMLInputElement>(null);

  const added = (st: NiagaraStation) => {
    qc.invalidateQueries({ queryKey: key });
    setPicked(st.name);
    toast(`Kept ${st.file} as the original (${st.points.toLocaleString()} points mapped for review). Nothing was written to it.`);
  };
  const add = useMutation({
    mutationFn: (f: File) => upload<NiagaraStation>(`${base}/stations`, [f]),
    onSuccess: added,
    onError: (e) => toast(`Could not read the station: ${(e as Error).message}`),
  });
  const example = useMutation({
    mutationFn: (which: string) => send<NiagaraStation>("POST", `${base}/stations/example`, { which }),
    onSuccess: added,
    onError: (e) => toast(`Could not add the example: ${(e as Error).message}`),
  });

  if (error) return <div className="page"><ErrorNote error={error} /></div>;
  if (isLoading || !data) return <Loading what="Reading the Niagara package" />;
  const station = data.stations.find((s) => s.name === (picked ?? data.stations[0]?.name)) ?? null;

  return (
    <div className="page">
      <div className="page-head">
        <div className="grow">
          <h2 style={{ fontSize: 18 }}>Niagara</h2>
          <p>
            A new station built from the I/O plan, and tags written into a <b>copy</b> of an existing station. Nothing
            is written unless you look at the change and confirm it; every write is logged and can be undone.
          </p>
        </div>
      </div>

      <PackageCard project={project} data={data} />
      {data.package && <Steps34Card project={project} base={base} />}

      <section style={{ marginTop: 18 }}>
        <div className="panel-title row wrap" style={{ marginBottom: 8, gap: 8 }}>
          <span className="grow" style={{ minWidth: 260 }}>Existing station: tags written back into a copy</span>
          <select className="input" value="" disabled={example.isPending} onChange={(e) => e.target.value && example.mutate(e.target.value)}
            title="Add a station to try the write-back without your own file">
            <option value="">{example.isPending ? "Adding…" : "Try an example station…"}</option>
            {data.examples.map((x) => <option key={x.id} value={x.id}>{x.label}</option>)}
          </select>
          <input ref={file} type="file" accept=".bog,.ntpl,.xml" hidden onChange={(e) => { const f = e.target.files?.[0]; if (f) add.mutate(f); e.target.value = ""; }} />
          <button className="btn primary sm" disabled={add.isPending} onClick={() => file.current?.click()}>
            {add.isPending ? <Spinner size={14} /> : <FileUp size={14} />} Upload a station (.bog)
          </button>
        </div>
        {data.stations.length === 0 ? (
          <Empty icon={<Server size={22} />} title="No existing station yet">
            Upload a station's config.bog (or try an example). It is kept as the original and never written; its points
            are classified and go to Review. Tags are written only into a copy, after you confirm.
          </Empty>
        ) : (
          <>
            <div className="row wrap" style={{ gap: 6, marginBottom: 10 }}>
              {data.stations.map((s) => (
                <button key={s.name} className={`chip${station?.name === s.name ? " on" : ""}`} onClick={() => setPicked(s.name)}>
                  {s.file} <span className="n">{s.points.toLocaleString()}</span>
                </button>
              ))}
            </div>
            {station && <StationPanel key={station.name} base={base} station={station} history={data.history.filter((h) => h.station === station.name)} />}
          </>
        )}
      </section>

      <WriteLog base={base} history={data.history} />
    </div>
  );
}

function PackageCard({ project, data }: { project: string; data: NiagaraPage }) {
  const p = data.package;
  if (!p) {
    return (
      <div className="note small">
        <span>
          No point schedule for this project yet, so no new station to build. Build it on the <Link to={`/p/${project}/points`}>Point schedule</Link> page;
          the station skeleton and its tag file follow from the confirmed I/O plan.
        </span>
      </div>
    );
  }
  return (
    <div className="card pad col" style={{ gap: 12 }}>
      <div className="row" style={{ gap: 8 }}>
        <Server size={18} className="mute" />
        <b className="grow">New station from the I/O plan (steps 1 and 2)</b>
        <span className={`badge ${p.checks.ok ? "good" : "bad"}`}>{p.checks.ok ? "All checks pass" : "A check failed"}</span>
        <Link className="btn sm" to={`/p/${project}/outputs`}><Download size={14} /> Download in Outputs</Link>
      </div>
      <div className="kpis">
        <div className="kpi"><b>{p.points.toLocaleString()}</b><span>confirmed points</span></div>
        <div className="kpi"><b>{p.equipment}</b><span>equipment folders</span></div>
        <div className="kpi"><b>{p.devices}</b><span>controllers on {p.trunks.length} {p.trunks.length === 1 ? "trunk" : "trunks"}</span></div>
        <div className="kpi"><b>{p.checks.tags.toLocaleString()}</b><span>tags</span></div>
        <div className="kpi"><b>{p.histories}</b><span>histories</span></div>
        <div className="kpi"><b>{p.alarms}</b><span>alarms</span></div>
        <div className="kpi"><b style={{ color: p.left_out ? "var(--warn)" : undefined }}>{p.left_out}</b><span>left out (not confirmed)</span></div>
      </div>
      <table className="plain">
        <tbody>
          {p.checks.checks.map((c) => (
            <tr key={c.id}>
              <td style={{ width: 22 }}>{c.ok ? <CheckCircle2 size={15} style={{ color: "var(--good)" }} /> : <XCircle size={15} style={{ color: "var(--bad)" }} />}</td>
              <td>{c.title}</td>
              <td className="xs mute">{c.ok ? "" : `${c.count} problem${c.count === 1 ? "" : "s"}: ${c.problems.slice(0, 2).join("; ")}`}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {p.notes.map((n) => <div key={n} className="xs mute">{n}</div>)}
      <div className="xs mute">Checked here without Workbench ({fmtBytes(p.checks.bytes)}). A colleague with Workbench runs the test pack before it ships.</div>
    </div>
  );
}

type Group = { path: string; name: string; what: string; cls: string | null; tags: NiagaraChange[] };

function StationPanel({ base, station, history }: { base: string; station: NiagaraStation; history: NiagaraWrite[] }) {
  const qc = useQueryClient();
  const { toast } = useApp();
  const sbase = `${base}/stations/${enc(station.name)}`;
  const [shown, setShown] = useState(false);
  const [checked, setChecked] = useState(false);
  const [limit, setLimit] = useState(PAGE);
  const prev = useQuery({ queryKey: ["niagara-preview", sbase], queryFn: () => get<NiagaraPreview>(`${sbase}/preview`), enabled: shown });
  const groups = useMemo(() => {
    const m = new Map<string, Group>();
    (prev.data?.changes ?? []).forEach((c) => {
      const g = m.get(c.path) ?? { path: c.path, name: c.name, what: c.what, cls: c.class, tags: [] };
      g.tags.push(c);
      m.set(c.path, g);
    });
    return [...m.values()];
  }, [prev.data]);
  const apply = useMutation({
    mutationFn: () => send<NiagaraWrite & { summary: NiagaraPreview["summary"] }>("POST", `${sbase}/apply`, { hash: prev.data!.hash, confirm: true }),
    onSuccess: (w) => {
      toast(`Wrote ${w.changes.toLocaleString()} tags into the copy of ${station.file}. Logged as ${w.id}; it can be undone.`);
      setChecked(false);
      qc.invalidateQueries({ queryKey: ["niagara"] });
      qc.invalidateQueries({ queryKey: ["niagara-preview", sbase] });
    },
    onError: (e) => { toast(`Nothing written: ${(e as Error).message}`); qc.invalidateQueries({ queryKey: ["niagara-preview", sbase] }); },
  });
  const latest = history.find((h) => h.action === "write" && !h.undone_by);
  const reviewProject = station.project;

  return (
    <div className="card pad col" style={{ gap: 12 }}>
      <div className="row wrap" style={{ gap: 10 }}>
        <div className="grow">
          <b>{station.file}</b>
          <div className="xs mute">
            {station.points.toLocaleString()} points · kept {fmtWhen(station.registered_at)} by {station.registered_by} · {station.source || "upload"} ·
            original sha256 {station.original_sha.slice(0, 12)}… (never written)
          </div>
        </div>
        <Link className="btn sm" to={`/p/${reviewProject}/review`} title="The station's points, classified, waiting for review">
          <ShieldCheck size={14} /> Review its points
        </Link>
        <a className="btn sm" href={`${sbase}/download?which=original`}><Download size={14} /> Original</a>
        {latest && <a className="btn sm" href={`${sbase}/download?which=copy`}><Download size={14} /> Tagged copy</a>}
        <button className="btn sm primary" onClick={() => { setShown(true); prev.refetch(); }} disabled={prev.isFetching}>
          {prev.isFetching ? <Spinner size={14} /> : <Eye size={14} />} Preview the write-back
        </button>
      </div>

      {shown && prev.error && <ErrorNote error={prev.error} />}
      {shown && prev.data && (
        <>
          <div className="note small">
            <PenLine size={14} />
            <span>
              Would write <b>{prev.data.summary.tags.toLocaleString()}</b> tags on <b>{prev.data.summary.points.toLocaleString()}</b> points
              and <b>{prev.data.summary.equipment}</b> equipment folder{prev.data.summary.equipment === 1 ? "" : "s"} into {prev.data.target_label}. Only Haystack tags and
              brick:class are added or changed; nothing is removed, and the rest of the station is compared before saving.
            </span>
          </div>
          {prev.data.summary.skipped > 0 && (
            <div className="note warn small">
              <AlertTriangle size={14} />
              <span>
                Skipped {prev.data.summary.skipped.toLocaleString()} points:{" "}
                {Object.entries(prev.data.summary.skipped_by_reason).map(([why, n]) => `${n.toLocaleString()} ${why}`).join("; ")}.{" "}
                <Link to={`/p/${reviewProject}/review`}>Review them</Link>, then preview again.
              </span>
            </div>
          )}
          {groups.length === 0 ? (
            <div className="note good small"><CheckCircle2 size={14} /> <span>Nothing to write: every confirmed point already has its tags.</span></div>
          ) : (
            <>
              <div style={{ maxHeight: 420, overflow: "auto", border: "1px solid var(--line-strong)", borderRadius: "var(--r)" }}>
                <table className="plain">
                  <thead>
                    <tr><th>Slot</th><th>Class</th><th>Tags</th></tr>
                  </thead>
                  <tbody>
                    {groups.slice(0, limit).map((g) => (
                      <tr key={g.path}>
                        <td style={{ verticalAlign: "top" }}>
                          <div><b>{g.name}</b> {g.what === "equipment" && <span className="badge accent">equipment</span>}</div>
                          <div className="xs mute ellipsis" style={{ maxWidth: 260 }} title={g.path}>{g.path}</div>
                        </td>
                        <td className="xs" style={{ verticalAlign: "top" }}>{g.cls}</td>
                        <td style={{ verticalAlign: "top" }}>
                          <div className="row wrap" style={{ gap: 4 }}>
                            {g.tags.map((t) => (
                              <code key={t.tag} className="xs" style={{ color: t.op === "add" ? "var(--good)" : "var(--warn)", overflowWrap: "anywhere" }}
                                title={t.op === "add" ? "added" : `was ${t.old}`}>
                                {t.op === "add" ? "+" : "~"}{t.tag}{t.new !== "M" ? `=${t.new}` : ""}
                              </code>
                            ))}
                          </div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              {groups.length > limit && (
                <button className="btn sm ghost" onClick={() => setLimit(limit + PAGE * 4)}>Show more ({(groups.length - limit).toLocaleString()} slots left)</button>
              )}
              <div className="row wrap" style={{ gap: 12 }}>
                <label className="row small" style={{ gap: 6, cursor: "pointer" }}>
                  <input type="checkbox" checked={checked} onChange={(e) => setChecked(e.target.checked)} />
                  I have looked at this change. Write it into the copy (the original stays as it is).
                </label>
                <span className="grow" />
                <span className="xs mute">diff {prev.data.hash}</span>
                <button className="btn primary sm" disabled={!checked || apply.isPending} onClick={() => apply.mutate()}>
                  {apply.isPending ? <Spinner size={14} /> : <PenLine size={14} />} Confirm and write {prev.data.summary.tags.toLocaleString()} tags
                </button>
              </div>
            </>
          )}
        </>
      )}
    </div>
  );
}

function WriteLog({ base, history }: { base: string; history: NiagaraWrite[] }) {
  const qc = useQueryClient();
  const { toast } = useApp();
  const undo = useMutation({
    mutationFn: (w: NiagaraWrite) => send<NiagaraWrite>("POST", `${base}/stations/${enc(w.station)}/undo`, { write_id: w.id }),
    onSuccess: (u) => {
      toast(`The copy is back as it was before write ${u.undoes}. Logged as ${u.id}.`);
      qc.invalidateQueries({ queryKey: ["niagara"] });
      qc.invalidateQueries({ queryKey: ["niagara-preview"] });
    },
    onError: (e) => toast(`Could not undo: ${(e as Error).message}`),
  });
  const latest = new Map<string, string>();
  history.forEach((h) => { if (h.action === "write" && !h.undone_by && !latest.has(h.station)) latest.set(h.station, h.id); });
  return (
    <section style={{ marginTop: 18 }}>
      <div className="panel-title row" style={{ marginBottom: 8, gap: 6 }}><History size={14} /> Write-back log</div>
      {history.length === 0 ? (
        <div className="xs mute">No write yet. Every write and undo shows here: what was sent, where, when and by whom.</div>
      ) : (
        <div className="card">
          <table className="plain">
            <thead>
              <tr><th>When</th><th>Who</th><th>What</th><th>Where</th><th>Diff</th><th /></tr>
            </thead>
            <tbody>
              {history.map((h) => (
                <tr key={h.id} style={{ opacity: h.undone_by ? 0.6 : 1 }}>
                  <td className="xs" style={{ whiteSpace: "nowrap" }}>{fmtWhen(h.at)}</td>
                  <td className="xs">{h.person}</td>
                  <td className="small">
                    {h.action === "write" ? <>Wrote <b>{h.changes.toLocaleString()}</b> tags</> : <>Undid write {h.undoes}</>}
                    {h.undone_by && <span className="badge" style={{ marginLeft: 6 }}>undone</span>}
                  </td>
                  <td className="xs mute ellipsis" style={{ maxWidth: 280 }} title={h.target}>{h.station}: {h.target}</td>
                  <td className="xs mute">{h.diff_hash} · {h.after_sha.slice(0, 8)}</td>
                  <td style={{ textAlign: "right" }}>
                    {latest.get(h.station) === h.id && (
                      <button className="btn sm" disabled={undo.isPending} onClick={() => undo.mutate(h)} title="Put the copy back as it was before this write">
                        <Undo2 size={14} /> Undo
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
