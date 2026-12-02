// Where an item was read, at its exact page and place: the source panel beside every project page (item 3).
// Any link sets `?src=<ref>` on the page's address (a node id, rel:, seq:, issue: or src: citation, as the agent cites
// them); the panel opens on the right, the page shrinks beside it, and the box the reader saw the item in is outlined
// and zoomed to. From the panel, "back" opens the item in the tree, the twin or its equipment page, and every other
// document that states it opens in the same panel. The API resolves `ref` with the agent's own source_page, so a chat
// citation, a tree node and a twin unit open the same page and box.
import { useQuery } from "@tanstack/react-query";
import { FileText, GitBranch, Box, Workflow, X } from "lucide-react";
import { useNavigate, useSearchParams } from "react-router";
import { enc, get, pp } from "../api/client";
import { ErrorNote, Loading } from "../ui";
import { Suspense, lazy } from "react";
import type { DocPage } from "./PdfViewer";
// The page viewer loads when a source is first opened, not with the app (ux-review S3)
const PdfViewer = lazy(() => import("./PdfViewer").then((m) => ({ default: m.PdfViewer })));
const CsvView = lazy(() => import("./PdfViewer").then((m) => ({ default: m.CsvView })));
import { hidePaths } from "../pages/project/Prov";

type SourceInfo = {
  of?: string; cite: string | null; label: string; kind: string; file?: string; page?: number | null; row?: number | null;
  sheet?: string | null; bbox?: number[] | null; boxes: number[][]; text?: string | null; found: boolean; ext?: string | null;
  pages?: DocPage[]; note?: string; section_cite?: string;
  also_stated_in?: { source: string; cite: string; sheet?: string | null; says?: unknown }[];
};

// a fact read from a document (a page or a row) has a source to open; one typed in the setup or by hand does not
const NO_DOC = new Set(["", "guided setup", "sequences", "manual", "project record"]);
export const hasDoc = (file?: string | null) => !!file && !NO_DOC.has(file);

/** Open and close the source panel from anywhere in a project page. */
export function useSource() {
  const [params, setParams] = useSearchParams();
  const ref = params.get("src");
  const open = (r: string) => setParams((p) => { const n = new URLSearchParams(p); n.set("src", r); return n; });
  const close = () => setParams((p) => { const n = new URLSearchParams(p); n.delete("src"); return n; });
  return { ref, open, close };
}

/** A small "where it was read" link: opens the source panel at the item's page and box. */
export function SourceLink({ refId, label, title }: { refId: string; label?: string; title?: string }) {
  const { open, ref } = useSource();
  return (
    <button className={`chip src-link${ref === refId ? " on" : ""}`} onClick={(e) => { e.stopPropagation(); open(refId); }}
      title={title ?? "Open the document at the page and place this was read"}>
      <FileText size={12} /> {label ?? "Source"}
    </button>
  );
}

const sheetOf = (s: SourceInfo) => [s.sheet, s.page ? `page ${s.page}` : s.row ? `row ${s.row}` : ""].filter(Boolean).join(" · ");

export function SourcePanel({ project }: { project: string }) {
  const { ref, open, close } = useSource();
  const nav = useNavigate();
  const base = `${pp(project)}/source`;
  const { data: s, error, isLoading } = useQuery({
    queryKey: ["source", project, ref], enabled: !!ref, staleTime: 60_000,
    queryFn: () => get<SourceInfo>(`${base}?ref=${enc(ref!)}`),
  });
  const csv = !!s?.found && (s.ext === "csv" || s.ext === "txt");
  const { data: rows } = useQuery({
    queryKey: ["source-rows", project, s?.file], enabled: csv, staleTime: Infinity,
    queryFn: () => get<{ rows: string[][]; total_rows: number }>(`${base}/rows?file=${enc(s!.file!)}`),
  });
  if (!ref) return null;
  const node = /^(eq|pt|loc|ctl|ctrl|net|unit|floor|room|building|point):/.test(ref) || (s && ["equipment", "point", "location"].includes(s.kind));
  const page0 = s?.page ? s.page - 1 : 0;
  const boxes = s && s.page ? { [page0]: s.boxes.map((b, i) => ({ id: `${ref}#${i}`, bbox: b, status: "proposed", label: i ? `${s.label}: also here` : s.label })) } : {};
  return (
    <aside className="source-panel" aria-label="Where it was read">
      <div className="source-head">
        <FileText size={15} className="mute" />
        <div className="grow" style={{ minWidth: 0 }}>
          <b className="ellipsis" style={{ display: "block" }}>{s?.label ?? ref}</b>
          <div className="xs mute ellipsis">{s ? [s.file, sheetOf(s)].filter(Boolean).join(" · ") || "no document behind it" : "Finding where it was read…"}</div>
        </div>
        <button className="btn ghost icon sm" onClick={close} title="Close the source (Esc)" aria-label="Close the source (Esc)"><X size={15} /></button>
      </div>
      {s && (
        <div className="source-links">
          {node && <button className="chip" onClick={() => nav(`/p/${project}/tree?node=${enc(ref)}`)} title="Open it in the tree, with its provenance"><GitBranch size={12} /> Tree</button>}
          {node && s.kind === "equipment" && <button className="chip" onClick={() => nav(`/p/${project}/equipment?equip=${enc(ref)}`)} title="Open the unit's 3D page"><Box size={12} /> Equipment</button>}
          {node && <button className="chip" onClick={() => nav(`/p/${project}/twin?sel=${enc(ref)}`)} title="Show it in the building"><Box size={12} /> Twin</button>}
          {(s.section_cite || ref.startsWith("seq:")) && <button className="chip" onClick={() => nav(`/p/${project}/sequences?seq=${enc((s.section_cite ?? ref).slice(4).split("/")[0])}`)} title="Open the sequence"><Workflow size={12} /> Sequence</button>}
          {(s.also_stated_in ?? []).map((a) => (
            <button key={a.cite} className="chip" onClick={() => open(a.cite)} title={`Also stated by ${a.source}${a.says != null ? `: ${String(a.says)}` : ""}`}>
              <FileText size={12} /> also: {hidePaths(a.cite.replace(/^src:/, "").replace(/#p(\d+)$/, " · page $1").replace(/#r(\d+)$/, " · row $1"))}
            </button>
          ))}
        </div>
      )}
      {s?.text && <div className="source-text small">{s.text}</div>}
      <div className="source-body">
        <Suspense fallback={<Loading what="Opening the page" />}>
        {error ? <ErrorNote error={error} /> : isLoading || !s ? <Loading what="Opening the page" /> :
          !s.found ? <div className="note">{s.note ?? (s.file ? `${s.file} is not on this server.` : "No document behind it: it was entered by hand or comes from an export without pages.")}</div> :
          csv ? (rows ? <CsvView rows={rows.rows} total={rows.total_rows} mark={s.row ?? null} height="100%" /> : <Loading what="Reading the rows" />) :
          s.ext === "pdf" && s.pages ? (
            <PdfViewer key={`${s.file}`} title={s.file} pages={s.pages} boxes={boxes} showLegend={false}
              focus={s.page ? { page: page0, bbox: s.bbox ?? s.boxes[0] ?? null, id: `${ref}#0`, label: s.label } : null}
              pageUrl={(p, w) => `${base}/page.jpg?file=${enc(s.file!)}&page=${p}&width=${w}`}
              fileUrl={`${base}/file?file=${enc(s.file!)}${s.page ? `#page=${s.page}` : ""}`} height="100%" />
          ) : <a className="btn sm" href={`${base}/file?file=${enc(s.file!)}`} target="_blank" rel="noreferrer">Open {s.file}</a>}
        </Suspense>
      </div>
    </aside>
  );
}
