// A setup document in the step's box: a PDF's pages with what was read outlined (a click opens that fact), or a CSV
// with the selected fact's row marked. The selected fact's page and place open by themselves (item -> document), and
// an outline picks its fact (document -> item). ExampleDoc shows an example project's document before it is used.
import { useQuery } from "@tanstack/react-query";
import { enc, get } from "../../api/client";
import type { Fact } from "../../api/types";
import { ErrorNote, Loading } from "../../ui";
import { CsvView, PdfViewer, type DocBox, type DocPage } from "../../viewers/PdfViewer";

type DocInfo = {
  file: string; kind: string; pages: DocPage[]; facts: Record<string, DocBox[]>;
  rows?: string[][]; total_rows?: number; row_facts?: Record<string, { id: string }[]>; what?: string; stand_in?: string;
};

export function SetupDoc({ slug, file, sel, onPick, height = "100%", stamp }: {
  slug: string; file: string; sel: Fact | null; onPick: (id: string) => void; height?: number | string; stamp?: unknown;
}) {
  const base = `/api/setup/${enc(slug)}`;
  const { data, error } = useQuery({ queryKey: ["setup-doc", slug, file, stamp], queryFn: () => get<DocInfo>(`${base}/doc?file=${enc(file)}`) });
  if (error) return <ErrorNote error={error} />;
  if (!data) return <Loading what={`Opening ${file}`} />;
  const here = sel?.src?.file === file ? sel : null;
  if (data.kind !== "pdf") {
    const row = (here?.src as { row?: number } | undefined)?.row ?? null;
    return (
      <div className="col" style={{ gap: 6, height }}>
        <div className="xs mute">{file} · {(data.total_rows ?? 1) - 1} rows{row ? ` · row ${row}: ${here!.label}` : ""}{data.row_facts ? " · click a row to open what was read from it" : ""}</div>
        <CsvView rows={data.rows ?? []} total={data.total_rows} mark={row} height="100%"
          onRow={(r) => { const f = data.row_facts?.[String(r)]?.[0]; if (f) onPick(f.id); }} />
      </div>
    );
  }
  const focus = here && here.src?.page != null ? { page: here.src.page, bbox: here.src.bbox ?? null, id: here.id, label: here.label } : null;
  return (
    <PdfViewer
      title={file}
      pages={data.pages}
      boxes={data.facts}
      focus={focus}
      onPick={(b) => onPick(b.id)}
      pageUrl={(p, w) => `${base}/doc/page.jpg?file=${enc(file)}&page=${p}&width=${w}`}
      fileUrl={`${base}/file?file=${enc(file)}`}
      height={height}
    />
  );
}

/** An example project's document for a step, to look through before using it: its pages, or its rows. */
export function ExampleDoc({ example, step, height = 560 }: { example: string; step: string; height?: number | string }) {
  const base = `/api/setup/examples/${enc(example)}/${enc(step)}`;
  const { data, error } = useQuery({ queryKey: ["example-doc", example, step], queryFn: () => get<DocInfo>(`${base}/doc`), staleTime: Infinity });
  if (error) return <ErrorNote error={error} />;
  if (!data) return <Loading what="Opening the example's document" />;
  if (data.kind !== "pdf") return <CsvView rows={data.rows ?? []} total={data.total_rows} height={height} />;
  return (
    <PdfViewer title={`${data.file}${data.what ? ` · ${data.what}` : ""}`} pages={data.pages}
      pageUrl={(p, w) => `${base}/page.jpg?page=${p}&width=${w}`} fileUrl={`${base}/file`} height={height} />
  );
}
