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

/** "mapper:names_paths.csv · data/blind/alpha/names_paths.csv · row 1042 · rev 14" */
export function provText(prov?: ProvLike | null): string {
  if (!prov) return "";
  const file = prov.source_file ? shortPath(prov.source_file) : "";
  return [prov.source, file, prov.source_ref, prov.revision != null ? `rev ${prov.revision}` : ""].filter(Boolean).join(" · ");
}

export function ProvLine({ prov }: { prov?: ProvLike | null }) {
  const t = provText(prov);
  return t ? <div className="xs mute ellipsis" title={t}>{t}</div> : null;
}

/** A stored path from another checkout keeps its tail from data/ on, so the line stays readable. */
export function shortPath(p: string): string {
  const i = p.indexOf("/data/");
  return i > 0 ? p.slice(i + 1) : p;
}
