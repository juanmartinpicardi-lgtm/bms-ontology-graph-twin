// Edits the agent proposed (D4b), waiting for a person: shown at the top of Review, the same cards as in the dock.
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Bot } from "lucide-react";
import { get, pp } from "../api/client";
import type { ProposalCard } from "../api/types";
import { ProposalView } from "./Cards";

export function ProposalsPanel({ project }: { project: string }) {
  const qc = useQueryClient();
  const { data } = useQuery({
    queryKey: ["proposals", project],
    queryFn: () => get<{ proposals: ProposalCard[] }>(`${pp(project)}/proposals`),
    refetchInterval: 15_000,
  });
  if (!data?.proposals.length) return null;
  return (
    <div className="card" style={{ padding: "10px 12px", marginBottom: 12 }} aria-label="Changes the agent proposed">
      <div className="row small" style={{ gap: 6 }}>
        <Bot size={15} /> <b>{data.proposals.length} change{data.proposals.length === 1 ? "" : "s"} the agent proposed</b>
        <span className="mute">· nothing changes until you confirm</span>
      </div>
      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(320px, 1fr))", gap: 8 }}>
        {data.proposals.map((p) => (
          <ProposalView key={p.id} p={p} onDecided={() => { qc.invalidateQueries({ queryKey: ["proposals", project] }); qc.invalidateQueries({ queryKey: ["review", project] }); }} />
        ))}
      </div>
    </div>
  );
}
