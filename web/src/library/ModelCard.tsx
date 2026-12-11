// A unit's model card (D2): the make and model its documents name and its equipment library entry, or
// "representative" when the documents name none. The entry's status (approved, or pending until a person approves
// it) and every page it cites: where the make and model were read, the entry's documents, protocols and point list.
// Read from library_choices by the API (/api/projects/.../models/{id}, equipment_library/units.py).
import { Thumb } from "./Picture";
import { useQuery } from "@tanstack/react-query";
import { BookOpen, FileText } from "lucide-react";
import { get, pp } from "../api/client";
import type { LibraryEntryCard, ModelCard as Card } from "../api/types";
import { Confidence, Method } from "../ui";
import { hidePaths } from "../pages/project/Prov";

const TONE: Record<string, string> = { approved: "good", pending: "warn", rejected: "bad", "no entry": "" };

function pages(ps: number[]) {
  if (!ps.length) return "";
  const lo = Math.min(...ps), hi = Math.max(...ps);
  return lo === hi ? `page ${lo}` : `pages ${lo}–${hi}`;
}

export function useModelCard(project: string, node: string | undefined) {
  return useQuery({
    queryKey: ["model", project, node],
    enabled: !!node,
    queryFn: () => get<{ card: Card | null; why: string | null }>(`${pp(project)}/models/${encodeURIComponent(node!)}`),
  });
}

function EntryDetails({ e }: { e: LibraryEntryCard }) {
  return (
    <dl className="kv">
      <dt>Library entry</dt>
      <dd>{e.model_family}{e.model_codes.length ? <span className="mute"> · {e.model_codes.join(", ")}</span> : null}</dd>
      <dt>Status</dt>
      <dd>{e.status_label === "approved" ? `Approved by ${e.approved_by}` : e.status_label === "pending"
        ? `Pending: no person has approved it yet${e.proposed_by ? ` (proposed by ${e.proposed_by === "llm" ? "the model" : e.proposed_by})` : ""}`
        : "Rejected"}</dd>
      {e.protocols.length > 0 && (<><dt>Protocols</dt><dd>{e.protocols.map((p, i) => (
        <div key={i}>{p.label} ({p.how}){p.document ? <span className="mute"> · {p.document_title ?? p.document}{p.page ? `, page ${p.page}` : ""}</span> : null}</div>
      ))}</dd></>)}
      <dt>Point list</dt>
      <dd>{e.point_list
        ? <>{e.points} {e.point_protocols.join(" and ").replace("bacnet", "BACnet").replace("modbus", "Modbus")} points{e.point_pages.map((d) => <div key={d.document} className="mute">{d.title}, {pages(d.pages)}</div>)}</>
        : e.kind === "representative" ? `${e.points} points from the ${e.template ?? "family"} template (no field wiring)` : "None yet: library_seek can read one from the maker's documents"}</dd>
      {e.documents.length > 0 && (<><dt>Documents</dt><dd>{e.documents.map((d) => (
        <div key={d.id} className="row" style={{ gap: 4 }}><FileText size={12} className="mute" />
          {d.url ? <a href={d.url} target="_blank" rel="noreferrer">{d.type_label}</a> : d.type_label}
          <span className="mute ellipsis">{d.title}{d.pages ? ` · ${d.pages} pages` : ""}</span></div>
      ))}</dd></>)}
    </dl>
  );
}

/** The card. `compact`: one line with the details folded away (the Equipments page). */
export function ModelCardView({ project, node, compact }: { project: string; node: string; compact?: boolean }) {
  const { data } = useModelCard(project, node);
  // compact (above a 3D view): hold the line's place while the card comes, so the view doesn't jump down (ux-review S12)
  if (!data) return compact ? <div style={{ height: 34 }} aria-hidden /> : null;
  const c = data.card;
  if (!c) return compact ? null : <div className="xs mute">{data.why}</div>;
  const head = (
    <span className="row wrap" style={{ gap: 6 }}>
      {c.entry?.picture ? <span title="An illustration of this model, not a photo of this unit"><Thumb row={{ id: c.entry.id, kind: c.entry.kind, picture: true }} size={compact ? 22 : 40} /></span>
        : <BookOpen size={14} className="mute" />}
      <b>{c.title}</b>
      {c.representative && <span className="badge accent" title="The documents name no model: a stand-in for diagrams and estimates, not field wiring">Representative</span>}
      <span className={`badge ${TONE[c.status_label] ?? ""}`} title="The library entry's status: pending until a person approves it">{c.status_label === "no entry" ? "No library entry" : c.status_label === "approved" ? "Approved" : c.status_label === "pending" ? "Pending" : "Rejected"}</span>
      {compact && <span className="xs mute">{hidePaths(c.choice.evidence_label)}{c.choice.cite ? ` · ${hidePaths(c.choice.cite)}` : ""}</span>}
    </span>
  );
  const body = (
    <div className="col" style={{ gap: 10, marginTop: 8 }}>
      <dl className="kv">
        <dt>Make and model</dt>
        <dd>{c.manufacturer || c.model ? `${c.manufacturer ?? "?"} ${c.model ?? "(model not in the documents)"}` : "Not in the documents"}</dd>
        <dt>Read from</dt>
        <dd>{hidePaths(c.choice.evidence_label)}{c.choice.cite ? <span> · {hidePaths(c.choice.cite)}</span> : null}</dd>
        <dt>How</dt>
        <dd className="row" style={{ gap: 6 }}><Method m={c.choice.method} /><Confidence value={c.choice.confidence} />
          <span className="mute">{c.choice.status}{c.choice.decided_by ? ` by ${c.choice.decided_by}` : ""}</span></dd>
        <dt>Why</dt><dd>{c.choice.why}</dd>
        {c.representative && c.choice.candidates.length > 0 && (<><dt>Candidates</dt><dd>{c.choice.candidates.slice(0, 8).join(", ")}</dd></>)}
      </dl>
      {c.entry && <EntryDetails e={c.entry} />}
      {c.pending_entry && (
        <div className="note warn">The make is known: {c.pending_entry.model_family} waits for its model and a person's approval. Until then the representative serves.</div>
      )}
      {c.entry?.notes && <div className="xs mute">{c.entry.notes}</div>}
    </div>
  );
  if (compact) {
    return (
      <details className="card" style={{ padding: "6px 10px" }}>
        <summary style={{ display: "flex", alignItems: "center" }} title="The unit's model card: open for its entry, documents and pages">{head}</summary>
        {body}
      </details>
    );
  }
  return (
    <section>
      <div className="panel-title" style={{ marginBottom: 8 }}>Model card</div>
      {head}
      {body}
    </section>
  );
}
