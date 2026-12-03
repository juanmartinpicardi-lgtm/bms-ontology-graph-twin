// Edits the agent proposed (D4b), waiting for a person: shown at the top of Review, the same cards as in the dock.
// A card decided here stays (as decided) until the page is left, so its "Save this as a rule?" line (D5) can be answered.
import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router";
import { Bot, PenTool } from "lucide-react";
import { get, pp } from "../api/client";
import type { ProposalCard } from "../api/types";
import { ProposalView } from "./Cards";

export function ProposalsPanel({ project }: { project: string }) {
  const qc = useQueryClient();
  const [decided, setDecided] = useState<ProposalCard[]>([]);
  const { data } = useQuery({
    queryKey: ["proposals", project],
    queryFn: () => get<{ proposals: ProposalCard[] }>(`${pp(project)}/proposals`),
    refetchInterval: 15_000,
  });
  const waiting = (data?.proposals ?? []).filter((p) => !decided.some((d) => d.id === p.id));
  // D10: a sketch's units and links are many small proposals: one line per sketch, decided in Review (the Sketches page was removed).
  const isSketch = (p: ProposalCard) => p.kind === "sketch_unit" || p.kind === "sketch_link";
  const sketches = new Map<string, { name: string; n: number }>();
  waiting.filter(isSketch).forEach((p) => {
    const k = p.sketch ?? "";
    sketches.set(k, { name: p.sketch_name ?? "a sketch", n: (sketches.get(k)?.n ?? 0) + 1 });
  });
  const shown = [...waiting, ...decided].filter((p) => !isSketch(p));
  if (!shown.length && !sketches.size) return null;
  return (
    <div className="card" style={{ padding: "10px 12px", marginBottom: 12 }} aria-label="Changes the agent proposed">
      <div className="row small" style={{ gap: 6 }}>
        <Bot size={15} /> <b>{waiting.length} change{waiting.length === 1 ? "" : "s"} the agent proposed</b>
        <span className="mute">· nothing changes until you confirm</span>
      </div>
      {[...sketches].map(([id, x]) => (
        <div key={id} className="row small" style={{ gap: 6, margin: "6px 0" }}>
          <PenTool size={14} /> {x.n} {x.n === 1 ? "item" : "items"} (units and links) read from {x.name}
          <Link className="link" to={`/p/${project}/review`}>Decide them in Review</Link>
        </div>
      ))}
      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(320px, 1fr))", gap: 8 }}>
        {shown.map((p) => (
          <ProposalView key={p.id} p={p} onDecided={(x) => {
            setDecided((d) => [...d.filter((y) => y.id !== x.id), x]);
            qc.invalidateQueries({ queryKey: ["proposals", project] });
            qc.invalidateQueries({ queryKey: ["review", project] });
          }} />
        ))}
      </div>
    </div>
  );
}
