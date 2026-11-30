// Data tables (moved from Streamlit, app/views/data_tables.py): the project's points, equipment and links, flat and
// searchable, every row with its provenance (source, file, row or path, method, confidence, status, who confirmed it,
// revision). The search keeps the rows where any column contains the words; Download CSV takes the rows shown.
import { useMemo, useState } from "react";
import { useNavigate, useSearchParams } from "react-router";
import { useQuery } from "@tanstack/react-query";
import { AgGridReact } from "ag-grid-react";
import { AllCommunityModule, ModuleRegistry, type ColDef } from "ag-grid-community";
import { Download, Search } from "lucide-react";
import { enc, get, pp } from "../../api/client";
import { gridTheme } from "../../styles/grid";
import { usePublishScreen } from "../../state";
import { Confidence, ErrorNote, Loading, Method, StatusBadge } from "../../ui";
import { useProjectId } from "./ProjectLayout";
import { shortPath } from "./Prov";

ModuleRegistry.registerModules([AllCommunityModule]);

type Row = Record<string, string | number | null>;
type Table = { name: string; columns: string[]; rows: Row[] };
const NAMES = [["points", "Points"], ["equipment", "Equipment"], ["links", "Links"]] as const;
type Name = (typeof NAMES)[number][0];

const WIDTH: Record<string, number> = { id: 200, label: 200, class: 220, equipment: 200, src: 220, rel: 110, dst: 220, source_ref: 180, source: 170, revision: 90, confirmed_by: 120 };

export function DataTables() {
  const project = useProjectId();
  const nav = useNavigate();
  const [params, setParams] = useSearchParams();
  const name = (NAMES.some(([k]) => k === params.get("table")) ? params.get("table") : "points") as Name;
  const [q, setQ] = useState("");
  const [shown, setShown] = useState<number | null>(null);
  const { data: counts } = useQuery({ queryKey: ["tables", project], queryFn: () => get<{ tables: { name: string; rows: number }[] }>(`${pp(project)}/tables`) });
  const { data, error, isLoading } = useQuery({ queryKey: ["table", project, name], queryFn: () => get<Table>(`${pp(project)}/tables/${name}`) });
  usePublishScreen({ page: "data", title: "Data tables", project, view: { table: name, search: q } });

  const cols = useMemo<ColDef<Row>[]>(() => (data?.columns ?? []).map((c) => {
    const base: ColDef<Row> = { headerName: c.replace(/_/g, " "), field: c, width: WIDTH[c] ?? 150, sortable: true, resizable: true, tooltipField: c };
    if (c === "confidence") return { ...base, width: 120, cellRenderer: (p: { value: number }) => <Confidence value={p.value} /> };
    if (c === "status") return { ...base, width: 130, cellRenderer: (p: { value: string; data: Row }) => <StatusBadge status={p.value} by={p.data.confirmed_by as string | null} /> };
    if (c === "method") return { ...base, width: 110, cellRenderer: (p: { value: string }) => <Method m={p.value} /> };
    if (c === "source_file") return { ...base, width: 260, valueFormatter: (p) => shortPath(String(p.value ?? "")) };
    if (c === "id" || c === "label") return { ...base, pinned: "left" as const };
    return base;
  }), [data?.columns]);

  const count = (n: string) => counts?.tables.find((t) => t.name === n)?.rows;
  return (
    <div className="page full">
      <div className="row wrap" style={{ marginBottom: 12, gap: 12 }}>
        <div className="seg">
          {NAMES.map(([k, t]) => (
            <button key={k} className={name === k ? "on" : ""} onClick={() => { setShown(null); setParams((p) => { p.set("table", k); return p; }, { replace: true }); }}>
              {t}{count(k) != null && <span className="count">{count(k)!.toLocaleString()}</span>}
            </button>
          ))}
        </div>
        <div className="input-icon" style={{ width: 340 }}>
          <Search size={14} />
          <input className="input" placeholder={`Search ${name}, classes, equipment, sources`} value={q} onChange={(e) => setQ(e.target.value)} />
        </div>
        <span className="grow" />
        <a className="btn ghost sm" href={`${pp(project)}/tables/${name}/csv${q ? `?q=${enc(q)}` : ""}`} download><Download size={14} /> Download CSV</a>
      </div>
      {error && <ErrorNote error={error} />}
      {(isLoading || !data) && !error ? <Loading what={`Reading the ${name}`} /> : data && (
        <div style={{ flex: 1, minHeight: 420 }}>
          <AgGridReact<Row>
            theme={gridTheme}
            rowData={data.rows}
            columnDefs={cols}
            quickFilterText={q}
            animateRows={false}
            enableCellTextSelection
            onModelUpdated={(e) => setShown(e.api.getDisplayedRowCount())}
            onRowDoubleClicked={(e) => {
              const id = (e.data?.id ?? e.data?.src) as string | undefined;
              if (id) nav(`/p/${project}/tree?node=${encodeURIComponent(id)}`);
            }}
          />
        </div>
      )}
      {data && (
        <div className="row small mute" style={{ marginTop: 8, gap: 10 }}>
          <span>{q && shown != null ? `${shown.toLocaleString()} of ${data.rows.length.toLocaleString()} rows` : `${data.rows.length.toLocaleString()} rows`}</span>
          <span className="grow" />
          <span>Double-click a row to open it in the tree with its links.</span>
        </div>
      )}
    </div>
  );
}
