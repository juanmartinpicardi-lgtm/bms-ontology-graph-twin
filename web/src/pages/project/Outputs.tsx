// Deliverables (D12, the Outputs hub; the user sees "Deliverables", the code and routes keep "outputs"): every file a contractor ships or a tool imports, rebuilt from the graph in the contractor's own
// format. Each card says how much of it is still proposed (with a way to Review), when it was built and from which
// graph revision, and whether a change since has made it stale. The contractor profile and a preview sit on top.
import { useEffect, useMemo, useRef, useState } from "react";
import { Link } from "react-router";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle, CheckCircle2, Clock, Download, FileOutput, Hammer, PackageOpen, RefreshCw, Ruler, Sparkles,
} from "lucide-react";
import { enc, get, pp, send, stream } from "../../api/client";
import type { OutputCard, OutputProfile, OutputsPage, ProfilePreview } from "../../api/types";
import { useApp, usePublishScreen } from "../../state";
import { Empty, ErrorNote, Loading, Spinner, about, fmtBytes, fmtWhen } from "../../ui";
import { useProjectId } from "./ProjectLayout";
import { Page } from "../../shell/PageLayout";

const STATUS: Record<string, [string, string]> = {
  fresh: ["good", "Up to date"],
  stale: ["warn", "Stale"],
  not_built: ["", "Not built"],
  failed: ["bad", "Failed"],
  unavailable: ["", "Not for this project"],
  planned: ["violet", "Not built yet"],
};
const UNITS: Record<string, string> = { source: "As the source wrote them", IP: "IP (°F, cfm, in. w.c.)", SI: "SI (°C, L/s, Pa)" };
const GROUPS = ["Graph", "Equipment", "Estimate and I/O", "Commissioning", "Graphics", "Tool imports", "Project"];

export function Outputs() {
  const project = useProjectId();
  const qc = useQueryClient();
  const { toast } = useApp();
  const key = ["outputs", project];
  const base = `${pp(project)}/outputs`;
  const { data, error, isLoading } = useQuery({ queryKey: key, queryFn: () => get<OutputsPage>(base) });
  usePublishScreen({ page: "outputs", title: "Deliverables", project });
  const set = (d: OutputsPage) => qc.setQueryData(key, d);

  const [building, setBuilding] = useState<string | null>(null);
  const build = useMutation({
    mutationFn: (id: string) => { setBuilding(id); return send<OutputCard>("POST", `${base}/${enc(id)}/build`); },
    onSuccess: (c) => {
      qc.setQueryData<OutputsPage>(key, (d) => d && { ...d, outputs: d.outputs.map((x) => (x.id === c.id ? c : x)) });
      qc.invalidateQueries({ queryKey: key });
      toast(`Built ${c.title}${c.built?.unconfirmed ? `: ${c.built.unconfirmed.toLocaleString()} facts still marked proposed` : ""}.`);
    },
    onError: (e) => { toast(`Could not build: ${(e as Error).message}`); qc.invalidateQueries({ queryKey: key }); },
    onSettled: () => setBuilding(null),
  });
  // Build all says how far it is, output by output (ux-review S11): it was one silent wait of about 20 seconds.
  const [prog, setProg] = useState<{ n: number; of: number; title: string; t0: number } | null>(null);
  const [fresh, setFresh] = useState<string[]>([]); // built by the last Build all: outlined, the first scrolled to (D4)
  const rebuild = useMutation({
    mutationFn: (stale_only: boolean) => stream<OutputsPage & { built: string[]; failed: Record<string, string> }>(`${base}/rebuild/stream`, { stale_only },
      (ev, d) => { if (ev === "file" && d.state === "building") setProg((p) => ({ n: d.n, of: d.of, title: d.title, t0: p?.t0 ?? Date.now() })); }),
    onSettled: () => setProg(null),
    onSuccess: (r) => {
      set(r);
      setFresh(r.built);
      // land on the result: the first output just built, once the page has drawn it
      if (r.built[0]) requestAnimationFrame(() => document.getElementById(`out-${r.built[0]}`)?.scrollIntoView({ behavior: "smooth", block: "center" }));
      const failed = Object.keys(r.failed);
      toast(r.built.length ? `Rebuilt ${r.built.length} ${r.built.length === 1 ? "output" : "outputs"}.${failed.length ? ` ${failed.length} failed.` : ""}` : failed.length ? `${failed.length} failed.` : "Nothing to rebuild.");
    },
    onError: (e) => toast(`Could not rebuild: ${(e as Error).message}`),
  });
  const settings = useMutation({
    mutationFn: (body: { profile?: string; auto_rebuild?: boolean }) => send<OutputsPage>("PATCH", `${base}/settings`, body),
    onSuccess: (d) => { set(d); qc.invalidateQueries({ queryKey: ["outputs-preview", project] }); },
    onError: (e) => toast(`Could not save: ${(e as Error).message}`),
  });

  // Auto-rebuild: when it is on and a change made outputs stale, rebuild them once for that state of the page.
  const lastAuto = useRef("");
  useEffect(() => {
    if (!data?.settings.auto_rebuild || !data.counts.stale || rebuild.isPending || build.isPending) return;
    const sig = data.outputs.filter((o) => o.status === "stale").map((o) => o.id + o.stale_because.join()).join("|");
    if (sig === lastAuto.current) return;
    lastAuto.current = sig;
    rebuild.mutate(true);
  }, [data, rebuild, build.isPending]);

  const groups = useMemo(() => {
    const m = new Map<string, OutputCard[]>();
    (data?.outputs ?? []).forEach((o) => m.set(o.group, [...(m.get(o.group) ?? []), o]));
    return [...m].sort((a, b) => GROUPS.indexOf(a[0]) - GROUPS.indexOf(b[0]));
  }, [data]);

  if (error) return <Page><ErrorNote error={error} /></Page>;
  if (isLoading || !data) return <Loading what="Checking the deliverables" />;
  const c = data.counts;
  const busy = rebuild.isPending || build.isPending;
  const unbuilt = c.not_built + c.failed;

  return (
    <Page intro={<>Every file a contractor ships or a tool imports, rebuilt from the graph in {data.profile.name === "Neutral" ? "a neutral format" : <b>{data.profile.name}</b>}'s format.
            Anything not yet confirmed is marked inside each file.</>} actions={<><label className="row small" style={{ gap: 6, cursor: "pointer" }} title="Rebuild stale outputs as soon as this page sees them">
          <input type="checkbox" checked={data.settings.auto_rebuild} disabled={settings.isPending}
            onChange={(e) => settings.mutate({ auto_rebuild: e.target.checked })} />
          Rebuild automatically
        </label>
        {unbuilt > 0 && (
          <button className="btn sm" disabled={busy} onClick={() => rebuild.mutate(false)} title="Build every output that has not been built yet, and rebuild the stale ones">
            <Hammer size={14} /> Build all ({unbuilt + c.stale})
          </button>
        )}
        <button className={`btn sm${c.stale ? " primary" : ""}`} disabled={busy || !c.stale} onClick={() => rebuild.mutate(true)}>
          {rebuild.isPending ? <Spinner size={14} /> : <RefreshCw size={14} />} Rebuild stale{c.stale ? <span className="count">{c.stale}</span> : null}
        </button></>}>

      {prog && (
        <div className="card pad col" style={{ gap: 8, marginBottom: 14 }} role="status">
          <div className="row small"><Spinner size={14} /> <span>Building {prog.n} of {prog.of}: <b>{prog.title}</b></span><span className="grow" />{prog.n > 1 && <span className="xs mute">{about((Date.now() - prog.t0) / 1000 / (prog.n - 1) * (prog.of - prog.n + 1))} left</span>}</div>
          <div className="meter"><i style={{ width: `${((prog.n - 1) / prog.of) * 100}%`, background: "var(--accent)" }} /></div>
        </div>
      )}
      <div className="kpis card pad" style={{ marginBottom: 14 }}>
        <div className="kpi"><b>{c.fresh}</b><span>up to date</span></div>
        <div className="kpi"><b style={{ color: c.stale ? "var(--warn)" : undefined }}>{c.stale}</b><span>stale after a change</span></div>
        <div className="kpi"><b>{unbuilt}</b><span>not built</span></div>
        <div className="kpi"><b>{c.planned}</b><span>still to come</span></div>
        <div className="kpi"><b>{data.revision}</b><span>graph revision</span></div>
      </div>

      <ProfileCard project={project} page={data} onPick={(profile) => settings.mutate({ profile })} saving={settings.isPending} />

      <div className="col" style={{ gap: 18, marginTop: 18 }}>
        {groups.map(([g, items]) => (
          <section key={g}>
            <div className="panel-title" style={{ marginBottom: 8 }}>{g}</div>
            <div className="grid-cards" style={{ gridTemplateColumns: "repeat(auto-fill, minmax(340px, 1fr))" }}>
              {items.map((o) => (
                <Card key={o.id} o={o} fresh={fresh.includes(o.id)} base={base} project={project} busy={building === o.id || (rebuild.isPending && o.status === "stale")}
                  disabled={busy} onBuild={() => build.mutate(o.id)} />
              ))}
            </div>
          </section>
        ))}
      </div>
    </Page>
  );
}

function Readiness({ o, project }: { o: OutputCard; project: string }) {
  const r = o.readiness;
  if (!r) return null;
  if (!r.total) return <div className="row xs mute" style={{ gap: 6 }}><CheckCircle2 size={13} /> Nothing to confirm: read from logs, not graph facts.</div>;
  if (!r.unconfirmed) return <div className="row xs" style={{ gap: 6, color: "var(--good)" }}><CheckCircle2 size={13} /> All {r.total.toLocaleString()} facts confirmed</div>;
  const pct = Math.round((100 * (r.total - r.unconfirmed)) / r.total);
  return (
    <div className="col" style={{ gap: 4 }}>
      <div className="row xs" style={{ gap: 6 }}>
        <AlertTriangle size={13} style={{ color: "var(--warn)" }} />
        <span><b>{r.unconfirmed.toLocaleString()}</b> of {r.total.toLocaleString()} facts still proposed</span>
        <span className="grow" />
        <Link to={`/p/${project}/review`} className="xs" style={{ color: "var(--accent)" }}>Review them →</Link>
      </div>
      <div className="meter" title={`${pct}% confirmed`}><i style={{ width: `${pct}%`, background: "var(--good)" }} /></div>
    </div>
  );
}

function Card({ o, base, project, busy, disabled, onBuild, fresh }: {
  o: OutputCard; base: string; project: string; busy: boolean; disabled: boolean; onBuild: () => void; fresh?: boolean;
}) {
  const [tone, label] = STATUS[o.status] ?? ["", o.status];
  const b = o.built;
  const off = o.status === "unavailable" || o.status === "planned";
  return (
    <div id={`out-${o.id}`} className="card pad col" style={{ gap: 10, opacity: off ? 0.72 : 1, borderStyle: o.status === "planned" ? "dashed" : undefined, borderColor: fresh ? "var(--accent)" : undefined }}>
      <div className="row" style={{ gap: 8, alignItems: "flex-start" }}>
        {o.status === "planned" ? <PackageOpen size={18} className="mute" /> : <FileOutput size={18} className="mute" />}
        <div className="grow">
          <b>{o.title}</b>
          <div className="xs mute">{o.formats.map((f) => f.toUpperCase()).join(", ")}</div>
        </div>
        <span className={`badge ${tone}`}>{busy ? "Building…" : label}</span>
      </div>
      <div className="small mute">{o.description}</div>
      {off ? (
        <div className="note small">{o.unavailable}</div>
      ) : (
        <>
          <Readiness o={o} project={project} />
          {o.status === "stale" && (
            <div className="note warn small"><RefreshCw size={14} /> Changed since the last build: {o.stale_because.join(", ")}.</div>
          )}
          {o.error && <div className="note bad small">Last build failed: {o.error}</div>}
          {b ? (
            <>
              <div className="row xs mute wrap" style={{ gap: 10 }}>
                <span className="row" style={{ gap: 4 }}><Clock size={12} /> Built {fmtWhen(b.built_at)}</span>
                <span>from revision {b.revision}</span>
                {b.built_by && <span>by {b.built_by}</span>}
                <span>{b.unconfirmed ? `${b.unconfirmed.toLocaleString()} marked proposed in the file` : b.total ? "every fact confirmed in the file" : ""}</span>
              </div>
              {b.notes.map((n) => <div key={n} className="xs mute">{n}</div>)}
              <table className="plain">
                <tbody>
                  {b.files.map((f) => (
                    <tr key={f.name}>
                      <td><div className="ellipsis" title={f.download}>{f.label}</div><div className="xs mute ellipsis">{f.download}</div></td>
                      <td className="xs mute num" style={{ whiteSpace: "nowrap" }}>{fmtBytes(f.size)}</td>
                      <td style={{ textAlign: "right" }}>
                        <a className="btn icon ghost sm" href={`${base}/${enc(o.id)}/download?file=${enc(f.name)}`} title={`Download ${f.download}`} aria-label={`Download ${f.download}`}><Download size={14} /></a>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </>
          ) : (
            <div className="xs mute">Not built yet for this project.</div>
          )}
          <div className="row" style={{ gap: 6 }}>
            <button className={`btn sm${o.status === "stale" || !b ? " primary" : ""}`} disabled={disabled} onClick={onBuild}>
              {busy ? <Spinner size={14} /> : b ? <RefreshCw size={14} /> : <Hammer size={14} />} {b ? "Rebuild" : "Build"}
            </button>
            {b && b.files.length > 1 && (
              <a className="btn sm ghost" href={`${base}/${enc(o.id)}/download`}><Download size={14} /> All as zip</a>
            )}
          </div>
        </>
      )}
    </div>
  );
}

function ProfileCard({ project, page, onPick, saving }: { project: string; page: OutputsPage; onPick: (scope: string) => void; saving: boolean }) {
  const p: OutputProfile = page.profile;
  const { data: list } = useQuery({ queryKey: ["output-profiles"], queryFn: () => get<{ profiles: OutputProfile[] }>("/api/outputs/profiles") });
  const { data: prev, isLoading } = useQuery({
    queryKey: ["outputs-preview", project, p.scope],
    queryFn: () => get<ProfilePreview>(`${pp(project)}/outputs/profile/preview?profile=${enc(p.scope)}&rows=6`),
  });
  const tb = Object.entries(p.title_block ?? {}).filter(([, v]) => v);
  return (
    <section className="card">
      <div className="card-head">
        <Ruler size={16} className="mute" />
        <h3 className="grow">Contractor format: {p.name}</h3>
        <span className="xs mute">{page.settings.profile ? "chosen here" : "the project's own"}</span>
        <select className="input" style={{ height: 28, width: 260 }} value={p.scope} disabled={saving} onChange={(e) => onPick(e.target.value)} title="The output profile this project's files use">
          {(list?.profiles ?? [p]).map((x) => <option key={x.scope} value={x.scope}>{x.name}</option>)}
        </select>
        {page.settings.profile && (
          <button className="btn ghost sm" disabled={saving} onClick={() => onPick("")} title="Go back to the profile conventions/projects.yaml gives this project">Reset</button>
        )}
      </div>
      <div style={{ padding: "12px 16px" }} className="col">
        {p.description && <div className="small mute" style={{ marginBottom: 10 }}>{p.description}</div>}
        <div className="row wrap" style={{ gap: 8, marginBottom: 12 }}>
          <span className="chip">Units: {UNITS[p.units]}</span>
          <span className="chip">Dates: {prev?.date ?? p.date_format}</span>
          <span className="chip">Currency: {p.currency}{p.currency !== "USD" ? ` (${p.usd_rate} per USD)` : ""}</span>
          <span className="chip">Unconfirmed say “{p.status_labels.proposed}”</span>
          {p.has_logo && <span className="chip"><Sparkles size={12} /> Logo on PDFs</span>}
          {tb.length > 0 && <span className="chip">Title block: {tb.map(([, v]) => v).join(" · ")}</span>}
        </div>
        <div className="xs mute" style={{ marginBottom: 6 }}>Preview: the first points of this project as the CSV, Excel and PDF write them</div>
        {isLoading || !prev ? <Spinner /> : prev.rows.length === 0 ? (
          <Empty title="No points yet" />
        ) : (
          <div style={{ overflowX: "auto", border: "1px solid var(--line)", borderRadius: "var(--r)" }}>
            <table className="plain">
              <thead><tr>{prev.columns.map((h) => <th key={h} style={{ whiteSpace: "nowrap" }}>{h}</th>)}</tr></thead>
              <tbody>
                {prev.rows.map((r, i) => (
                  <tr key={i} style={{ background: r.proposed ? "var(--warn-soft)" : undefined }}>
                    {r.cells.map((v, j) => <td key={j} className="xs" style={{ whiteSpace: "nowrap", maxWidth: 260, overflow: "hidden", textOverflow: "ellipsis" }}>{String(v)}</td>)}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        {prev && (
          <div className="xs mute" style={{ marginTop: 8 }}>
            File names: {prev.file_names.map((n) => <code key={n} style={{ marginRight: 8 }}>{n}</code>)}
          </div>
        )}
        <div className="xs mute" style={{ marginTop: 6 }}>Kept with the contractor's conventions in <code>{p.path}</code>.</div>
      </div>
    </section>
  );
}
