// Point schedule and I/O plan (D3): one table per unit, its rows grouped by controller, each with how sure it is and
// where it comes from. Edit any cell inline, accept a confidence band at once, add or delete rows, switch the
// controller profile and see the count change. Every edit is stored method=human with the signed-in person; an edit
// made twice brings the quiet line "Save this as a rule?".
import { Fragment, useMemo, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AgGridReact } from "ag-grid-react";
import { AllCommunityModule, ModuleRegistry, themeQuartz, type CellValueChangedEvent, type ColDef, type GridApi } from "ag-grid-community";
import { Check, CheckCheck, Download, Plus, RefreshCw, Search, Sparkles, Trash2 } from "lucide-react";
import { get, pp, send } from "../../api/client";
import type { IOAsk, IOListView, PointRow } from "../../api/types";
import { useApp, usePublishScreen } from "../../state";
import { Confidence, Empty, ErrorNote, Loading, Method, Popover, Spinner } from "../../ui";
import { useProjectId } from "./ProjectLayout";

ModuleRegistry.registerModules([AllCommunityModule]);

// The same grid look as Review (F1): the app's tokens, so it follows the light and dark themes.
const theme = themeQuartz.withParams({
  backgroundColor: "var(--surface)", foregroundColor: "var(--text)", headerBackgroundColor: "var(--surface-2)",
  headerTextColor: "var(--text-2)", borderColor: "var(--line)", rowHoverColor: "var(--surface-2)",
  selectedRowBackgroundColor: "var(--accent-soft)", accentColor: "var(--accent)", fontFamily: "inherit", fontSize: 13,
  headerFontSize: 12, headerFontWeight: 600, rowHeight: 32, headerHeight: 34, wrapperBorderRadius: 10, spacing: 6,
});

const SOURCE_WORDS: Record<string, string> = {
  template: "Template", sequence: "Sequence", diagram: "Controls diagram", library: "Equipment library", model: "Model",
  human: "A person", submittal: "Submittal", bms: "BMS export",
};
const ALL = "__all__";

export function PointSchedule() {
  const project = useProjectId();
  const qc = useQueryClient();
  const { toast } = useApp();
  const base = `${pp(project)}/iolist`;
  const [unit, setUnit] = useState<string>(ALL);
  const [q, setQ] = useState("");
  const [showSugg, setShowSugg] = useState(false);
  const [picked, setPicked] = useState<PointRow[]>([]);
  const [asks, setAsks] = useState<IOAsk[]>([]);
  const grid = useRef<GridApi<PointRow> | null>(null);
  const { data, error, isLoading } = useQuery({ queryKey: ["iolist", project], queryFn: () => get<IOListView>(base) });
  const doc = data?.doc ?? null;

  const take = (r: IOListView, said?: string) => {
    qc.setQueryData(["iolist", project], r);
    if (r.asks?.length) setAsks(r.asks);
    if (said) toast(said);
  };
  const build = useMutation({
    mutationFn: (b: { mode: string; use_ai: boolean }) => send<IOListView>("POST", `${base}/build`, b),
    onSuccess: (r) => take(r, `Point schedule built: ${r.analytics?.rows.toLocaleString()} points.`),
    onError: (e) => toast(`Could not build: ${(e as Error).message}`),
  });
  const call = useMutation({
    mutationFn: ({ path, body }: { path: string; body: unknown; said?: (r: IOListView) => string }) => send<IOListView>("POST", `${base}/${path}`, body),
    onSuccess: (r, v) => { take(r, v.said?.(r)); grid.current?.deselectAll(); setPicked([]); },
    onError: (e) => { toast(`Not saved: ${(e as Error).message}`); qc.invalidateQueries({ queryKey: ["iolist", project] }); },
  });
  const answer = useMutation({
    mutationFn: ({ pid, choice }: { pid: string; choice: string }) => send("POST", `${base}/asks/${pid}`, { choice }),
    onSuccess: (_, v) => { setAsks((a) => a.filter((x) => x.id !== v.pid)); toast(v.choice === "no" ? "Not saved as a rule." : "Saved as a rule: the next build applies it."); qc.invalidateQueries({ queryKey: ["iolist", project] }); },
    onError: (e, v) => { setAsks((a) => a.filter((x) => x.id !== v.pid)); toast(`Not saved: ${(e as Error).message}`); },
  });

  const units = doc?.units ?? [];
  const rows = useMemo(() => {
    const all = (doc?.rows ?? []).filter((r) => r.status !== "rejected" && (showSugg || r.status !== "suggested"));
    const these = unit === ALL ? all : all.filter((r) => r.unit === unit);
    const order = new Map((doc?.units ?? []).map((u, i) => [u.tag, i]));
    return [...these].sort((a, b) => (order.get(a.unit) ?? 1e6) - (order.get(b.unit) ?? 1e6)
      || (a.controller || "~").localeCompare(b.controller || "~")
      || (a.terminal || "~").localeCompare(b.terminal || "~", undefined, { numeric: true }));
  }, [doc, unit, showSugg]);
  usePublishScreen({ page: "points", title: "Point schedule", project, selection: picked.slice(0, 20).map((p) => ({ kind: "point", id: p.id, label: `${p.unit} ${p.label}` })) });

  const editable = new Set(data?.editable ?? []);
  const cols = useMemo<ColDef<PointRow>[]>(() => [
    ...(unit === ALL ? [{ headerName: "Unit", field: "unit", width: 100, pinned: "left" } as ColDef<PointRow>] : []),
    {
      headerName: "Controller", field: "controller", width: 150, editable: true,
      // grouped by controller: the name is shown on the first row of its group only
      cellRenderer: (p: { value: string; node: { rowIndex: number | null }; api: GridApi<PointRow> }) => {
        const prev = p.node.rowIndex ? p.api.getDisplayedRowAtIndex(p.node.rowIndex - 1)?.data : undefined;
        return prev && prev.controller === p.value ? <span className="faint">〃</span> : <b className="ellipsis">{p.value || "–"}</b>;
      },
    },
    { headerName: "Terminal", field: "terminal", width: 92, editable: true, cellClass: "mono" },
    { headerName: "Point", field: "name", width: 120, editable: true, cellClass: "mono" },
    { headerName: "Description", field: "label", flex: 2, minWidth: 200, editable: true },
    { headerName: "Class", field: "brick_class", flex: 1, minWidth: 180, editable: true, cellRenderer: (p: { value: string }) => <span className="ellipsis">{p.value.replace(/_/g, " ")}</span> },
    { headerName: "I/O", field: "io", width: 76, editable: true, cellEditor: "agSelectCellEditor", cellEditorParams: { values: data?.io_types ?? [] } },
    { headerName: "Units", field: "units", width: 80, editable: true },
    { headerName: "Sure", field: "confidence", width: 110, cellRenderer: (p: { value: number }) => <Confidence value={p.value} /> },
    {
      headerName: "Source", field: "source", width: 160, tooltipValueGetter: (p) => p.data?.evidence.map((e) => `${e.source}: ${e.ref}${e.text ? " — " + e.text : ""}`).join("\n"),
      cellRenderer: (p: { data: PointRow }) => (
        <span className="row" style={{ gap: 6, minWidth: 0 }}>
          <span className={`badge${p.data.source === "model" ? " warn" : p.data.source === "human" ? " good" : ""}`}>{SOURCE_WORDS[p.data.source] ?? p.data.source}</span>
          <span className="ellipsis mute xs">{p.data.evidence[0]?.ref}</span>
        </span>
      ),
    },
    {
      headerName: "Status", field: "status", width: 120,
      cellRenderer: (p: { data: PointRow }) => p.data.status === "suggested"
        ? <span className="badge warn" title={p.data.vote}>suggestion</span>
        : p.data.status === "confirmed" ? <span className="badge good" title={p.data.confirmed_by ? `by ${p.data.confirmed_by}` : ""}>confirmed</span>
        : <span className="badge">proposed</span>,
    },
    { headerName: "How", field: "method", width: 90, cellRenderer: (p: { value: string }) => <Method m={p.value} /> },
  ], [unit, data?.io_types]);

  const onEdit = (e: CellValueChangedEvent<PointRow>) => {
    const field = e.colDef.field as string;
    if (!e.data || e.newValue === e.oldValue || !editable.has(field)) return;
    call.mutate({ path: "edit", body: { id: e.data.id, field, value: e.newValue }, said: () => `Saved: ${e.data!.unit} ${field} → ${e.newValue}` });
  };

  if (error) return <div className="page"><ErrorNote error={error} /></div>;
  if (isLoading || !data) return <Loading what="Opening the point schedule" />;
  if (!doc) {
    return (
      <div className="page">
        <Empty icon={<Sparkles size={28} />} title="No point schedule yet">
          <div className="col" style={{ gap: 10, alignItems: "center" }}>
            <span>Build it from the plans, schedules and sequences (an estimate, before any submittal), or from the submittal's point list and the BMS export (as built).</span>
            <div className="row" style={{ gap: 8 }}>
              <button className="btn primary" disabled={build.isPending} onClick={() => build.mutate({ mode: "estimate", use_ai: true })}>{build.isPending ? <Spinner size={14} /> : <Sparkles size={14} />} Estimate</button>
              <button className="btn" disabled={build.isPending} onClick={() => build.mutate({ mode: "as_built", use_ai: false })}>As built</button>
            </div>
            {build.isPending && <span className="small mute">Reading the documents and asking the models what the rules leave; this can take a minute.</span>}
          </div>
        </Empty>
      </div>
    );
  }

  const s = doc.plan.summary;
  const a = data.analytics!;
  const ids = picked.map((p) => p.id);
  const suggPicked = picked.filter((p) => p.status === "suggested").length;
  return (
    <div className="page full" style={{ display: "grid", gridTemplateColumns: "minmax(0, 1fr) 320px", gap: 14 }}>
      <div className="col" style={{ minWidth: 0, minHeight: 0 }}>
        <div className="kpis" style={{ marginBottom: 10 }}>
          <div className="kpi"><small>Points</small><b className="num">{s.points.toLocaleString()}</b></div>
          <div className="kpi"><small>Wired (AI AO BI BO)</small><b className="num">{s.wired_points.toLocaleString()}</b></div>
          <div className="kpi"><small>Network devices</small><b className="num">{s.network_devices}</b></div>
          <div className="kpi"><small>Expansion modules</small><b className="num">{s.modules}</b></div>
          <div className="kpi"><small>Not yet confirmed</small><b className="num" style={{ color: a.unconfirmed ? "var(--warn)" : undefined }}>{a.unconfirmed.toLocaleString()}</b></div>
        </div>

        {asks.map((k) => (
          <div key={k.id} className="note" style={{ marginBottom: 8, alignItems: "center", gap: 8 }}>
            <span className="grow small"><b>Save this as a rule?</b> <span className="mute">{k.payload.title}</span></span>
            {k.choices.map((c) => (
              <button key={c.key} className={`btn sm${c.key === "no" ? " ghost" : ""}`} disabled={answer.isPending} onClick={() => answer.mutate({ pid: k.id, choice: c.key })}>{c.label}</button>
            ))}
          </div>
        ))}

        <div className="row wrap" style={{ marginBottom: 8, gap: 8 }}>
          <select className="input" style={{ width: 200 }} value={unit} onChange={(e) => setUnit(e.target.value)} aria-label="Unit">
            <option value={ALL}>Every unit ({units.length})</option>
            {units.filter((u) => u.points).map((u) => <option key={u.tag} value={u.tag}>{u.tag} · {u.family} · {u.points}</option>)}
          </select>
          <div className="input-icon" style={{ width: 200 }}>
            <Search size={14} />
            <input className="input" placeholder="Filter" value={q} onChange={(e) => { setQ(e.target.value); grid.current?.setGridOption("quickFilterText", e.target.value); }} />
          </div>
          <label className="row small" style={{ gap: 4 }}><input type="checkbox" checked={showSugg} onChange={(e) => setShowSugg(e.target.checked)} /> Suggestions ({a.suggested})</label>
          <span className="grow" />
          {picked.length > 0 && <span className="small mute">{picked.length} selected</span>}
          <button className="btn good sm" disabled={!ids.length || call.isPending} onClick={() => call.mutate({ path: "accept", body: { ids }, said: (r) => `Accepted ${r.changed ?? ids.length}${suggPicked ? ` (${suggPicked} suggestions added to the schedule)` : ""}.` })}><Check size={14} /> Accept</button>
          <button className="btn danger sm" disabled={!ids.length || call.isPending} onClick={() => call.mutate({ path: "delete", body: { ids }, said: () => `Deleted ${ids.length}.` })}><Trash2 size={14} /> Delete</button>
          <Popover align="right" width={320} trigger={(_, toggle) => <button className="btn sm" onClick={toggle} disabled={unit === ALL} title={unit === ALL ? "Pick a unit first" : "Add a point to this unit"}><Plus size={14} /> Add</button>}>
            {(close) => <AddRow types={data.io_types} onAdd={(body) => { close(); call.mutate({ path: "add", body: { unit, ...body }, said: () => `Added ${body.brick_class} to ${unit}.` }); }} />}
          </Popover>
        </div>
        {doc.notes[unit] && <div className="note small" style={{ marginBottom: 8 }}>{doc.notes[unit]}</div>}
        <div style={{ flex: 1, minHeight: 360 }}>
          <AgGridReact<PointRow>
            theme={theme}
            rowData={rows}
            columnDefs={cols}
            getRowId={(p) => p.data.id}
            rowSelection={{ mode: "multiRow", headerCheckbox: true, enableClickSelection: false }}
            onGridReady={(e) => { grid.current = e.api; if (q) e.api.setGridOption("quickFilterText", q); }}
            onSelectionChanged={(e) => setPicked(e.api.getSelectedRows())}
            onCellValueChanged={onEdit}
            getRowStyle={(p) => (p.data?.status === "suggested" ? { opacity: 0.65, fontStyle: "italic" } : undefined)}
            defaultColDef={{ sortable: true, resizable: true }}
            tooltipShowDelay={300}
            singleClickEdit={false}
            stopEditingWhenCellsLoseFocus
            animateRows={false}
          />
        </div>
        <div className="xs mute" style={{ marginTop: 6 }}>Double-click a cell to change it. Hover a source to see the document words. Suggestions are points only one model asked for: they are not in the schedule until you accept them.</div>
      </div>

      <Side data={data} busy={call.isPending || build.isPending}
        onBand={(band) => call.mutate({ path: "accept", body: { band }, said: (r) => `Accepted ${r.changed ?? 0} rows in ${band}.` })}
        onProfile={(profile) => call.mutate({ path: "profile", body: { profile }, said: (r) => `Controller profile switched: ${r.before?.network_devices} → ${r.after?.network_devices} network devices, ${r.before?.modules} → ${r.after?.modules} modules.` })}
        onContractor={(contractor) => call.mutate({ path: "contractor", body: { contractor }, said: () => `Contractor: ${contractor}` })}
        onRebuild={() => build.mutate({ mode: doc.mode, use_ai: doc.mode === "estimate" })}
        base={base} />
    </div>
  );
}

function AddRow({ types, onAdd }: { types: string[]; onAdd: (b: { brick_class: string; io: string; label: string; why: string }) => void }) {
  const [cls, setCls] = useState("");
  const [io, setIo] = useState("AI");
  const [label, setLabel] = useState("");
  const [why, setWhy] = useState("");
  return (
    <form className="col" style={{ gap: 6 }} onSubmit={(e) => { e.preventDefault(); if (cls.trim()) onAdd({ brick_class: cls.trim().replace(/\s+/g, "_"), io, label: label.trim(), why: why.trim() }); }}>
      <input autoFocus className="input" placeholder="Class, e.g. Mixed_Air_Temperature_Sensor" value={cls} onChange={(e) => setCls(e.target.value)} />
      <div className="row" style={{ gap: 6 }}>
        <select className="input" style={{ width: 90 }} value={io} onChange={(e) => setIo(e.target.value)}>{types.map((t) => <option key={t}>{t}</option>)}</select>
        <input className="input grow" placeholder="Description" value={label} onChange={(e) => setLabel(e.target.value)} />
      </div>
      <input className="input" placeholder="Why (the document, a note)" value={why} onChange={(e) => setWhy(e.target.value)} />
      <button className="btn primary sm" type="submit" disabled={!cls.trim()}><Plus size={14} /> Add the point</button>
    </form>
  );
}

function Side({ data, busy, onBand, onProfile, onContractor, onRebuild, base }: {
  data: IOListView; busy: boolean; base: string; onBand: (b: string) => void; onProfile: (p: string) => void;
  onContractor: (c: string) => void; onRebuild: () => void;
}) {
  const doc = data.doc!;
  const a = data.analytics!;
  const s = doc.plan.summary;
  const [contractor, setContractor] = useState(doc.contractor);
  const max = Math.max(1, ...Object.values(a.by_source));
  return (
    <aside className="col" style={{ gap: 12, minHeight: 0, overflowY: "auto" }}>
      <div className="card">
        <div className="panel-title">Controllers</div>
        <select className="input" value={doc.profile} disabled={busy} onChange={(e) => onProfile(e.target.value)} aria-label="Controller profile">
          {data.profiles.map((p) => <option key={p.id} value={p.id}>{p.label}</option>)}
        </select>
        <dl className="kv small" style={{ marginTop: 8 }}>
          {Object.entries(s.controllers).map(([k, v]) => <Fragment key={k}><dt>{k.replace("_", " ")}</dt><dd>{v}</dd></Fragment>)}
          <dt>gateways</dt><dd>{s.gateways}</dd>
          <dt>makers' own</dt><dd>{s.third_party_devices} on the trunk</dd>
          <dt>trunks</dt><dd>{s.trunk.trunks} × {s.trunk.label}</dd>
          <dt>spare</dt><dd>{Object.entries(s.spare_by_type).map(([k, v]) => `${v} ${k}`).join(", ") || "none"} ({s.spare_pct}%)</dd>
          <dt>supervisory</dt><dd>{s.supervisory.existing ? "existing" : "new"}: {s.supervisory.model}</dd>
        </dl>
        {a.score?.controllers && <div className="xs mute" style={{ marginTop: 6 }}>Riser: {a.score.controllers.riser} devices, ours {a.score.controllers.ours} ({a.score.controllers.diff_pct > 0 ? "+" : ""}{a.score.controllers.diff_pct}%).</div>}
        <details style={{ marginTop: 8 }}>
          <summary className="small">Order list ({doc.plan.order.reduce((n, o) => n + o.qty, 0)} items)</summary>
          {doc.plan.order.map((o) => <div key={o.item + o.role} className="row small" style={{ gap: 6 }}><b className="num" style={{ width: 28 }}>{o.qty}</b><span className="ellipsis grow" title={o.for.join(", ")}>{o.item}</span><span className="xs mute">{o.role.replace("_", " ")}</span></div>)}
        </details>
        <form className="row" style={{ gap: 6, marginTop: 8 }} onSubmit={(e) => { e.preventDefault(); if (contractor.trim() && contractor !== doc.contractor) onContractor(contractor.trim()); }}>
          <input className="input grow" placeholder="Controls contractor" value={contractor} onChange={(e) => setContractor(e.target.value)} />
          <button className="btn sm" disabled={busy || !contractor.trim() || contractor === doc.contractor}>Set</button>
        </form>
      </div>

      <div className="card">
        <div className="panel-title">How sure, by band</div>
        <table className="small" style={{ width: "100%" }}>
          <thead><tr className="mute xs"><th align="left">Band</th><th align="right">Rows</th><th align="right">You</th><th align="right" title={`Measured on ${a.measured_on ?? "the dev set"}`}>Right</th><th /></tr></thead>
          <tbody>
            {a.bands.map((b) => (
              <tr key={b.band}>
                <td>{b.band.replace(" (auto-accepted)", "")}</td>
                <td align="right" className="num">{b.rows}</td>
                <td align="right" className="num">{b.confirmed_by_person}</td>
                <td align="right" className="num" title={b.here_pct != null ? `This project, against its answer key: ${b.here_pct}%` : "measured on the dev set"}>{(b.measured_pct ?? b.here_pct) != null ? `${b.measured_pct ?? b.here_pct}%` : "–"}</td>
                <td align="right">{b.proposed > 0 && <button className="btn sm ghost" disabled={busy} title={`Accept the ${b.proposed} proposed rows of this band`} onClick={() => onBand(b.band)}><CheckCheck size={13} /> {b.proposed}</button>}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <div className="xs mute" style={{ marginTop: 4 }}>{a.confirmed_by_person} rows confirmed by a person. “Right” is each band's accuracy measured on {a.measured_on ?? (a.score ? a.score.set : "the dev set")}.</div>
      </div>

      <div className="card">
        <div className="panel-title">Where the rows come from</div>
        {Object.entries(a.by_source).map(([k, v]) => (
          <div key={k} className="small" style={{ marginBottom: 4 }}>
            <div className="row"><span className="grow">{SOURCE_WORDS[k] ?? k}</span><span className="num">{v}</span></div>
            <div className="meter"><i style={{ width: `${(100 * v) / max}%` }} /></div>
          </div>
        ))}
        {a.score && <div className="xs mute" style={{ marginTop: 6 }}>Against {a.score.set}'s submittal: recall {a.score.points.recall_pct}%, precision {a.score.points.precision_pct}%.</div>}
        {doc.rules_applied.length > 0 && <div className="xs mute" style={{ marginTop: 6 }}>Saved rules applied: {doc.rules_applied.map((r) => r.says).join("; ")}</div>}
        {doc.model && <div className="xs mute" style={{ marginTop: 6 }}>Models: {doc.model.questions} questions{doc.model.vote ? ", two models vote" : ""}{doc.model.calls ? `, ${doc.model.calls} calls, $${doc.model.cost_usd.toFixed(2)}` : ", answers saved"}{doc.model.off ? ` (${doc.model.off})` : ""}.</div>}
      </div>

      <div className="card">
        <div className="panel-title">Outputs</div>
        {(data.outputs ?? []).map((o) => (
          <a key={o.output} className="row small link" style={{ gap: 6 }} href={`${base}/download/${o.output}`}>
            <Download size={13} /><span className="grow ellipsis">{o.file}</span>{o.unconfirmed > 0 && <span className="badge warn" title="facts not yet confirmed">{o.unconfirmed}</span>}
          </a>
        ))}
        <button className="btn sm" style={{ marginTop: 8 }} disabled={busy} onClick={onRebuild}><RefreshCw size={13} /> Rebuild ({doc.mode.replace("_", " ")})</button>
        <div className="xs mute" style={{ marginTop: 4 }}>Revision {doc.revision}. A rebuild keeps every edit made here.{doc.lost_edits.length ? ` ${doc.lost_edits.length} edits no longer match a row.` : ""}</div>
      </div>
    </aside>
  );
}
