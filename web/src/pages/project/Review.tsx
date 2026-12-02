// Review: what waits for a person, in a data grid. Conflicts between sources come first, then the least sure.
// Select rows (click, shift-click, ⌘A), then Accept (A), Reject (R) or Fix the class (F). Every decision is stored
// with method=human and the signed-in person, so it survives re-reads and the score sees it.
import { useMemo, useRef, useState } from "react";
import { useNavigate, useSearchParams } from "react-router";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AgGridReact } from "ag-grid-react";
import { type ColDef, type GridApi } from "ag-grid-community";
import { gridTheme } from "../../styles/grid";
import { registerGrid } from "../../dock/screen";
import { Check, CheckCheck, CircleAlert, Search, Tag, X } from "lucide-react";
import { get, pp, send } from "../../api/client";
import type { QueueItem } from "../../api/types";
import { useApp, useKeys, usePublishScreen } from "../../state";
import { hasDoc, useSource } from "../../viewers/Source";
import { Confidence, Empty, ErrorNote, Loading, Method, Popover, humanClass, relWords } from "../../ui";
import { useProject, useProjectId } from "./ProjectLayout";
import { ProposalsPanel } from "../../dock/ProposalsPanel";
import { type Ask, useSaveAsRule } from "../../memory/api";
import { SaveAsRule } from "../../memory/SaveAsRule";
import "../../memory/memory.css";
import { Page } from "../../shell/PageLayout";
import { sourceText } from "./Prov";

/** A document place from a file and a reference ("M-102 page 2", "row 12"), as the agent cites it. */
const citeOf = (file: string, ref?: string | null) => {
  const name = file.split("/").pop() ?? file;
  const page = /page (\d+)/.exec(ref ?? "")?.[1], row = /row (\d+)/.exec(ref ?? "")?.[1];
  return page ? `src:${name}#p${page}` : row ? `src:${name}#r${row}` : null;
};


type Queue = { items: QueueItem[]; total: number; agreed: number; conflicts: number; nodes: Record<string, number>; decided: number; for?: { id: string; label: string }[] | null };
const KINDS = [["all", "Everything"], ["point", "Points"], ["equipment", "Equipment"], ["edge", "Links"]] as const;
// What needs a person's eye: documents disagree, or the machine is unsure and no second document backs it up. The rest
// is likely right, and two documents agreeing can be accepted together (ux-review F5).
const UNSURE = 0.75;
const needsLook = (i: QueueItem) => i.conflict.length > 0 || ((i.confidence ?? 0) < UNSURE && i.agree.length < 2);

export function Review() {
  const project = useProjectId();
  const qc = useQueryClient();
  const nav = useNavigate();
  const { toast } = useApp();
  const [kind, setKind] = useState<(typeof KINDS)[number][0]>("all");
  const { data: proj } = useProject();
  // a building from the guided setup opens on what needs a look: its questions were settled there (F5)
  const [onlyLook, setOnlyLook] = useState<boolean | null>(null);
  const looking = onlyLook ?? !!proj?.setup;
  const [q, setQ] = useState("");
  const [picked, setPicked] = useState<QueueItem[]>([]);
  const grid = useRef<GridApi<QueueItem> | null>(null);
  const rule = useSaveAsRule(); // "Save this as a rule?" after a fix made twice (D5)
  // ?for=<id>&for=<id>: only what waits on those items (the /review command's link, backlog item 17)
  const [sp, setSp] = useSearchParams();
  const scope = sp.getAll("for");
  const { data, error, isLoading } = useQuery({
    queryKey: ["review", project, scope.join("|")],
    queryFn: () => get<Queue>(`${pp(project)}/review${scope.length ? `?${scope.map((f) => `for=${encodeURIComponent(f)}`).join("&")}` : ""}`),
  });
  const fixKind = picked.length && picked.every((p) => p.kind === "equipment") ? "equipment" : "point";
  const { data: classes } = useQuery({
    queryKey: ["classes", project, fixKind],
    queryFn: () => get<{ classes: { id: string; group: string }[] }>(`${pp(project)}/review/classes?kind=${fixKind}`),
    enabled: picked.length > 0,
  });

  const rows = useMemo(() => (data?.items ?? []).filter((i) => (kind === "all" || (kind === "edge" ? i.target === "edge" : i.target === "node" && i.kind === kind))
    && (!looking || needsLook(i))), [data, kind, looking]);
  const lookCount = useMemo(() => (data?.items ?? []).filter(needsLook).length, [data]);
  usePublishScreen({ page: "review", title: "Review", project, selection: picked.slice(0, 20).map((p) => ({ kind: p.kind, id: p.id, label: p.label })) });

  // A decision shows at once: the rows leave the list before the server answers, and come back if it refuses. Only
  // the header's count is fetched again; other pages' lists are marked stale and refresh when next opened (S6).
  // Every toast offers Undo, which puts the rows back as the machine proposed them (F8).
  const key = ["review", project, scope.join("|")];
  const decide = useMutation({
    mutationFn: (body: { action: string; ids?: string[]; class?: string }) =>
      send<{ changed: number; asks?: Ask[]; ids?: string[] }>("POST", `${pp(project)}/review/decide`, body),
    onMutate: async (body) => {
      grid.current?.deselectAll();
      setPicked([]);
      if (body.action === "undo") return {};
      await qc.cancelQueries({ queryKey: ["review", project] });
      const before = qc.getQueryData<Queue>(key);
      if (before) {
        const agreedRow = (i: QueueItem) => i.agree.length > 1 && !i.conflict.length;
        const gone = new Set(body.action === "accept_agreed" ? before.items.filter(agreedRow).map((i) => i.id) : body.ids ?? []);
        const items = before.items.filter((i) => !gone.has(i.id));
        qc.setQueryData<Queue>(key, { ...before, items, total: items.length, agreed: items.filter(agreedRow).length,
          conflicts: items.filter((i) => i.conflict.length > 0).length, decided: before.decided + before.items.length - items.length });
      }
      return { before };
    },
    onError: (e, _body, ctx) => {
      if (ctx?.before) qc.setQueryData(key, ctx.before);
      toast(`Could not save, so nothing changed: ${(e as Error).message}`);
    },
    onSuccess: (r, body) => {
      const n = `${r.changed.toLocaleString()} ${r.changed === 1 ? "item" : "items"}`;
      if (body.action === "undo") {
        toast(`Took back ${n}: ${r.changed === 1 ? "it waits" : "they wait"} for review again.`);
        qc.invalidateQueries({ queryKey: ["review", project] });
      } else {
        const words: Record<string, string> = { accept: "Accepted", reject: "Rejected", fix: "Fixed", accept_agreed: "Accepted" };
        const back = r.ids ?? [];
        toast(`${words[body.action] ?? "Changed"} ${n}${body.class ? ` as ${humanClass(body.class).toLowerCase()}` : ""}.`,
          back.length ? { label: "Undo", run: () => decide.mutate({ action: "undo", ids: back }) } : undefined);
        qc.invalidateQueries({ queryKey: ["review", project], refetchType: "none" });
      }
      rule.take(r.asks);
      qc.invalidateQueries({ queryKey: ["project", project], exact: true });
      ["projects", "tree", "node"].forEach((k) => qc.invalidateQueries({ queryKey: [k], refetchType: "none" }));
    },
  });
  const ids = picked.map((p) => p.id);
  const act = (action: "accept" | "reject") => ids.length && !decide.isPending && decide.mutate({ action, ids });
  const fix = (cls: string) => decide.mutate({ action: "fix", ids: picked.filter((p) => p.target === "node").map((p) => p.id), class: cls });
  const fixToggle = useRef<() => void>(undefined);
  useKeys({ a: () => act("accept"), r: () => act("reject"), f: () => picked.some((p) => p.target === "node") && fixToggle.current?.() }, [ids.join()]);

  const src = useSource();
  const cols = useMemo<ColDef<QueueItem>[]>(() => [
    {
      headerName: "Item", field: "label", flex: 2, minWidth: 220,
      cellRenderer: (p: { data: QueueItem }) => (
        <span className="row" style={{ gap: 6, minWidth: 0 }}>
          {p.data.conflict.length > 0 && <CircleAlert size={13} color="var(--warn)" />}
          <span className="ellipsis">{p.data.target === "edge" ? <>{p.data.src_label ?? p.data.src} <span className="mute">{relWords(p.data.rel)}</span> {p.data.dst_label ?? p.data.dst}</> : p.data.label}</span>
        </span>
      ),
    },
    // the unit a point belongs to, so ten "Volume" rows can be told apart (ux-review C4)
    { headerName: "Equipment", field: "equipment", width: 150, valueGetter: (p) => p.data?.equipment ?? (p.data?.target === "edge" ? "" : null), cellRenderer: (p: { value: string | null }) => p.value ? <span className="ellipsis">{p.value}</span> : <span className="mute">–</span> },
    { headerName: "Kind", field: "kind", width: 100, valueFormatter: (p) => (p.value === "edge" ? "link" : p.value) },
    {
      headerName: "Proposed", flex: 1, minWidth: 150, valueGetter: (p) => p.data?.class ? humanClass(p.data.class) : relWords(p.data?.rel),
      cellRenderer: (p: { data: QueueItem; value: string }) => <span className="ellipsis">{p.value}{p.data.conflict.length > 0 && <span className="mute"> · or {p.data.conflict.map((c: any) => c.class ? humanClass(c.class) : c.dst_label ?? c.dst).filter(Boolean).join(", ")}</span>}</span>,
    },
    { headerName: "Sure", field: "confidence", width: 110, sort: undefined, cellRenderer: (p: { value: number }) => <Confidence value={p.value} /> },
    { headerName: "How", field: "method", width: 100, cellRenderer: (p: { value: string }) => <Method m={p.value} /> },
    { headerName: "Agree", width: 80, valueGetter: (p) => p.data?.agree.length ?? 0, cellRenderer: (p: { value: number }) => p.value > 1 ? <span className="badge good">{p.value} docs</span> : <span className="mute">–</span> },
    {
      headerName: "Source", flex: 1, minWidth: 180, valueGetter: (p) => sourceText(p.data?.source_file, p.data?.source_ref), cellClass: "mute",
      // the proposal's own place, and each disagreeing document's, open beside the queue at their page
      cellRenderer: (p: { data: QueueItem; value: string }) => {
        if (!p.data || !hasDoc(p.data.source_file)) return <>{p.value}</>;
        const own = p.data.target === "node" ? p.data.id : `rel:${p.data.src}|${p.data.rel}|${p.data.dst}`;
        return (
          <span className="row" style={{ gap: 6, minWidth: 0 }}>
            <button className="link ellipsis" title="Open the document at this place" onClick={(e) => { e.stopPropagation(); src.open(own); }}>{p.value}</button>
            {p.data.conflict.map((c: any, i: number) => {
              const cite = c.source_file ? citeOf(c.source_file, c.source_ref) : null;
              return cite ? <button key={i} className="link xs" title={`${c.source} says ${c.class ?? c.dst ?? ""}: open it`} onClick={(e) => { e.stopPropagation(); src.open(cite); }}>vs {c.source_ref}</button> : null;
            })}
          </span>
        );
      },
    },
  ], []); // eslint-disable-line react-hooks/exhaustive-deps

  if (error) return <Page><ErrorNote error={error} /></Page>;
  if (isLoading || !data) return <Loading what="Gathering what waits for review" shape="table" />;
  const n = data.nodes;
  const all = (n.confirmed ?? 0) + (n.proposed ?? 0) + (n.rejected ?? 0);

  return (
    <Page full>
      <ProposalsPanel project={project} />
      <div className="kpis" style={{ marginBottom: 12 }}>
        <div className="kpi"><small>Waiting</small><b className="num">{data.total.toLocaleString()}</b></div>
        <div className="kpi"><small>Sources disagree</small><b className="num" style={{ color: data.conflicts ? "var(--warn)" : undefined }}>{data.conflicts.toLocaleString()}</b></div>
        <div className="kpi"><small>Two or more documents agree</small><b className="num">{data.agreed.toLocaleString()}</b></div>
        <div className="kpi"><small>Confirmed</small><b className="num">{all ? Math.round(((n.confirmed ?? 0) / all) * 100) : 0}%</b></div>
        <div className="kpi"><small>Decided by a person</small><b className="num">{data.decided.toLocaleString()}</b></div>
      </div>

      {data.for && data.for.length > 0 && (
        <div className="row wrap small" style={{ gap: 8, marginBottom: 10 }}>
          <span>Showing what waits on <b>{data.for.length > 3 ? `${data.for.slice(0, 3).map((f) => f.label).join(", ")} and ${data.for.length - 3} more` : data.for.map((f) => f.label).join(", ")}</b>: the {data.for.length === 1 ? "item" : "items"}, {data.for.length === 1 ? "its" : "their"} parts and points, and the links that touch them.</span>
          <button className="btn sm" onClick={() => setSp({})}>Show everything</button>
        </div>
      )}
      {proj?.setup && data.total > 0 && (
        <div className="note small" style={{ marginBottom: 10 }}>
          <span>
            Your answers in the guided setup are already in. What is listed here was never asked there:{" "}
            <b>{lookCount.toLocaleString()}</b> {lookCount === 1 ? "needs" : "need"} a look (documents disagree, or the machine is unsure),
            and <b>{(data.total - lookCount).toLocaleString()}</b> {data.total - lookCount === 1 ? "is" : "are"} likely right
            {data.agreed > 0 ? <>, {data.agreed.toLocaleString()} of them backed by two or more documents</> : null}.
          </span>
        </div>
      )}
      {data.total === 0 ? (
        <Empty icon={<CheckCheck size={28} />} title="Nothing waits for review">Every item is confirmed or rejected. New sources bring new proposals here.</Empty>
      ) : (
        <>
          <div className="row wrap" style={{ marginBottom: 10, gap: 8 }}>
            <div className="seg">
              {KINDS.map(([k, label]) => <button key={k} className={kind === k ? "on" : ""} onClick={() => setKind(k)}>{label}</button>)}
            </div>
            <button className={`chip${looking ? " on" : ""}`} onClick={() => setOnlyLook(!looking)} aria-pressed={looking}
              title="Only what documents disagree on, or the machine is unsure of">
              Needs a look <span className="n">{lookCount.toLocaleString()}</span>
            </button>
            <div className="input-icon" style={{ width: 240 }}>
              <Search size={14} />
              <input className="input" placeholder="Filter the list" value={q} onChange={(e) => { setQ(e.target.value); grid.current?.setGridOption("quickFilterText", e.target.value); }} />
            </div>
            <span className="grow" />
            {picked.length > 0 ? <span className="small mute">{picked.length.toLocaleString()} selected</span> : <span className="small mute">Select rows, then decide</span>}
            <button className="btn good sm" disabled={!picked.length || decide.isPending} onClick={() => act("accept")} title="Accept (A)"><Check size={14} /> Accept <span className="kbd">A</span></button>
            <Popover align="right" width={300} trigger={(_, toggle) => {
              fixToggle.current = toggle;
              return <button className="btn sm" disabled={!picked.some((p) => p.target === "node") || decide.isPending} onClick={toggle} title="Fix the class (F)"><Tag size={14} /> Fix class <span className="kbd">F</span></button>;
            }}>
              {(close) => <ClassPicker classes={classes?.classes ?? []} onPick={(c) => { close(); fix(c); }} />}
            </Popover>
            <button className="btn danger sm" disabled={!picked.length || decide.isPending} onClick={() => act("reject")} title="Reject (R)"><X size={14} /> Reject <span className="kbd">R</span></button>
            {data.agreed > 0 && (
              <button className="btn primary sm" disabled={decide.isPending} title="Accept every item that two or more documents agree on, with no conflict"
                onClick={() => confirm(`Accept the ${data.agreed.toLocaleString()} items two or more documents agree on? You can undo it right after.`) && decide.mutate({ action: "accept_agreed" })}>
                <CheckCheck size={14} /> Accept the {data.agreed.toLocaleString()} agreed
              </button>
            )}
          </div>
          {rule.asks.length > 0 && <div style={{ marginBottom: 10 }}><SaveAsRule asks={rule.asks} onDone={rule.done} /></div>}
          <div style={{ flex: 1, minHeight: 320 }}>
            <AgGridReact<QueueItem>
              theme={gridTheme}
              rowData={rows}
              columnDefs={cols}
              getRowId={(p) => p.data.id}
              rowSelection={{ mode: "multiRow", headerCheckbox: true, enableClickSelection: true }}
              onGridReady={(e) => { grid.current = e.api; registerGrid("review", e.api); if (q) e.api.setGridOption("quickFilterText", q); }}
              onGridPreDestroyed={() => registerGrid("review", null)}
              onSelectionChanged={(e) => setPicked(e.api.getSelectedRows())}
              onRowDoubleClicked={(e) => e.data && e.data.target === "node" && nav(`/p/${project}/tree?node=${encodeURIComponent(e.data.id)}`)}
              defaultColDef={{ sortable: true, resizable: true }}
              overlayNoRowsTemplate={looking ? "Nothing here needs a look. Turn off “Needs a look” to see the rest." : "Nothing matches."}
              animateRows={false}
              suppressCellFocus={false}
            />
          </div>
          <div className="xs mute" style={{ marginTop: 6 }}>Double-click a row to see it in the tree with its provenance.</div>
        </>
      )}
    </Page>
  );
}

function ClassPicker({ classes, onPick }: { classes: { id: string; group: string }[]; onPick: (c: string) => void }) {
  const [q, setQ] = useState("");
  const [i, setI] = useState(0);
  const list = useMemo(() => {
    const s = q.trim().toLowerCase().replace(/\s+/g, "_");
    return (s ? classes.filter((c) => c.id.toLowerCase().includes(s)) : classes).slice(0, 80);
  }, [classes, q]);
  return (
    <div className="col" style={{ gap: 6 }}>
      <input autoFocus className="input" placeholder="Type a class, e.g. Supply_Air_Temperature_Sensor" value={q}
        onChange={(e) => { setQ(e.target.value); setI(0); }}
        onKeyDown={(e) => {
          if (e.key === "ArrowDown") { e.preventDefault(); setI((x) => Math.min(x + 1, list.length - 1)); }
          if (e.key === "ArrowUp") { e.preventDefault(); setI((x) => Math.max(x - 1, 0)); }
          if (e.key === "Enter" && list[i]) onPick(list[i].id);
        }} />
      <div style={{ maxHeight: 280, overflowY: "auto" }}>
        {list.map((c, k) => (
          <button key={c.id} className={`pop-item${k === i ? " on" : ""}`} onMouseEnter={() => setI(k)} onClick={() => onPick(c.id)}>
            <div>{humanClass(c.id)}<small>{c.group}</small></div>
          </button>
        ))}
        {!list.length && <div className="small mute" style={{ padding: 8 }}>No class matches.</div>}
      </div>
    </div>
  );
}
