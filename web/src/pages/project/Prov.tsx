// Provenance, small: a fact's status, method and confidence as badges, and where it came from (source, file, row or
// path, revision) as one muted line. Used by the pages moved from Streamlit in F1 (graphics, sequences, data tables,
// location, notes), so every fact they show says where it came from and how sure the graph is.
import { Confidence, Method, StatusBadge } from "../../ui";

export type ProvLike = {
  source_file?: string | null;
  source_ref?: string | null;
  method?: string | null;
  confidence?: number | null;
  status?: string | null;
  revision?: number | null;
  source?: string | null;
  confirmed_by?: string | null;
};

export function ProvBadges({ prov }: { prov?: ProvLike | null }) {
  if (!prov) return <span className="mute xs">no provenance</span>;
  return (
    <span className="row" style={{ gap: 6, display: "inline-flex", flexWrap: "wrap" }}>
      <StatusBadge status={prov.status} by={prov.confirmed_by} />
      <Method m={prov.method} />
      {prov.confidence != null && <Confidence value={prov.confidence} />}
    </span>
  );
}

/** "names_paths.csv · row 1042 · rev 14": the file's name, never the machine path it was read from (ux-review C1). */
export function provText(prov?: ProvLike | null): string {
  if (!prov) return "";
  return [sourceText(prov.source_file, prov.source_ref) || prov.source, prov.revision != null ? `rev ${prov.revision}` : ""].filter(Boolean).join(" · ");
}

export function ProvLine({ prov }: { prov?: ProvLike | null }) {
  const t = provText(prov);
  return t ? <div className="xs mute ellipsis" title={t}>{t}</div> : null;
}

/** A stored path as the person knows it: the file's name alone. The folder is a detail of the machine that read it
 * (`/Users/…/data/blind/alpha/names_paths.csv` → `names_paths.csv`), ux-review C1. */
export function shortPath(p?: string | null): string {
  if (!p) return "";
  return p.split(/[\\/]/).filter(Boolean).pop() ?? p;
}

/** Any machine path inside a sentence ("…/data/blind/alpha/names_paths.csv · section AHU-2") down to the file's name. */
export function hidePaths(text?: string | null): string {
  return (text ?? "").replace(/(?:[A-Za-z]:)?(?:[\\/][^\\/·\n]+)+[\\/]([^\\/·\n]+?\.[A-Za-z0-9]{1,5})\b/g, "$1");
}

/** Where a fact was read, in words: "names_paths.csv · row 412", or "plans.pdf · page 3" as the reference says it. */
export function sourceText(file?: string | null, ref?: string | null): string {
  const name = shortPath(file);
  const r = (ref ?? "").trim();
  const where = /^\d+$/.test(r) ? `row ${Number(r).toLocaleString()}` : r;
  return [name, where].filter(Boolean).join(" · ");
}
