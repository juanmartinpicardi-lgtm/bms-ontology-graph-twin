// All projects: one card per building with its key numbers, and the buildings still in the guided setup.
import { Link, useNavigate } from "react-router";
import { useQuery } from "@tanstack/react-query";
import { ArrowRight, Building2, MapPin, Plus } from "lucide-react";
import { get } from "../api/client";
import type { BuildingCost, Project } from "../api/types";
import { CostButton, useAllCosts } from "../costs/Cost";
import { useProjects } from "../shell/Shell";
import { usePublishScreen } from "../state";
import { Empty, ErrorNote, fmtWhen } from "../ui";
import { Page } from "../shell/PageLayout";
import { progress, type InProgress } from "./setup/progress";

function ProjectCard({ p, cost }: { p: Project; cost?: BuildingCost }) {
  const n = p.numbers;
  const total = n.points + n.equipment;
  const trusted = total ? n.confirmed / total : 0;
  return (
    <Link to={`/p/${p.id}/twin`} className="card pcard fade-in" style={{ color: "inherit", display: "flex", flexDirection: "column" }}>
      <div style={{ padding: "16px 18px 12px" }}>
        <div className="row" style={{ alignItems: "flex-start" }}>
          <div className="grow">
            <h3 className="ellipsis">{p.name}</h3>
            <div className="mute small ellipsis">{p.kind}</div>
          </div>
          <span className="badge">{p.input_label}</span>
        </div>
        {p.location && <div className="row mute xs" style={{ marginTop: 6, gap: 4 }}><MapPin size={12} />{p.location}</div>}
      </div>
      <div className="kpis" style={{ padding: "0 18px 14px", gridTemplateColumns: "repeat(3, 1fr)" }}>
        <div className="kpi"><b>{n.equipment.toLocaleString()}</b><span>equipment</span></div>
        <div className="kpi"><b>{n.points.toLocaleString()}</b><span>points</span></div>
        <div className="kpi"><b>{n.review_queue.toLocaleString()}</b><span>to review</span></div>
      </div>
      <div style={{ padding: "0 18px 16px", marginTop: "auto" }}>
        <div className="row xs mute" style={{ justifyContent: "space-between", marginBottom: 5 }}>
          <span>{Math.round(trusted * 100)}% confirmed</span>
          <span>{p.mapped_at ? `updated ${fmtWhen(p.mapped_at)}` : ""}</span>
        </div>
        <div className="meter"><i style={{ width: `${trusted * 100}%`, background: trusted >= 0.9 ? "var(--good)" : trusted >= 0.6 ? "var(--warn)" : "var(--accent)" }} /></div>
      </div>
      <div className="row small" style={{ borderTop: "1px solid var(--line)", padding: "6px 10px 6px 18px", color: "var(--accent)" }}>
        Open <ArrowRight size={14} />
        <span className="grow" />
        {cost?.per_1000 && <span className="xs mute" title="Model cost per 1,000 points">{cost.per_1000} / 1,000 pts</span>}
        <CostButton c={cost ?? ZERO(p.site)} />
      </div>
    </Link>
  );
}

// A building with no row in the call log: no model was called for it.
const ZERO = (b: string): BuildingCost => ({ building: b, calls: 0, failed: 0, cost_usd: 0, seconds: 0, points: null, per_1000_points: null,
  per_1000: null, summary: "no model calls", cost: "$0.00", time: "0 s", by_step: [], by_job: [], by_model: [],
  note: "No model call is logged for this building." });

export function Projects() {
  usePublishScreen({ page: "projects", title: "All projects" });
  const { data, error, isLoading } = useProjects();
  const { data: setup } = useQuery({ queryKey: ["setup"], queryFn: () => get<{ buildings: InProgress[] }>("/api/setup") });
  const { data: costs } = useAllCosts(); // D1: model cost per building, from the call log
  const nav = useNavigate();
  const projectSites = new Set((data?.all ?? []).map((p) => p.split("/")[0]));
  const inProgress = (setup?.buildings ?? []).filter((b) => !projectSites.has(b.slug));
  return (
    <Page intro={<>Every building, with how much of its graph is confirmed and what waits for review.</>} actions={<><button className="btn primary" onClick={() => nav("/setup")}><Plus size={15} /> Add a building</button></>}>
      {error && <ErrorNote error={error} />}
      {isLoading && (
        <div className="grid-cards">{[0, 1, 2].map((i) => <div key={i} className="skeleton" style={{ height: 228 }} />)}</div>
      )}
      {data && !data.projects.length && (
        <Empty icon={<Building2 size={28} />} title="No projects yet">Add a building from its documents to start.</Empty>
      )}
      {data && data.projects.length > 0 && <div className="grid-cards">{data.projects.map((p) => <ProjectCard key={p.id} p={p} cost={costs?.buildings[p.site]} />)}</div>}

      {inProgress.length > 0 && (
        <>
          <h2 style={{ margin: "32px 0 12px" }}>In the guided setup</h2>
          <div className="card">
            {inProgress.map((b, i) => (
              <Link key={b.slug} to={`/setup/${b.slug}`} className="row" style={{ padding: "12px 16px", color: "inherit", borderTop: i ? "1px solid var(--line)" : 0 }}>
                <Building2 size={16} className="mute" />
                <span className="grow">{b.name}
                  {inProgress.filter((x) => x.name === b.name).length > 1 && <span className="xs mute"> · started {fmtWhen(b.created)}</span>}
                </span>
                <span className="mute small">{progress(b)}</span>
                <CostButton c={costs?.buildings[b.slug] ?? ZERO(b.slug)} />
                <span className="mute small">{fmtWhen(b.updated)}</span>
                <span className="small" style={{ color: "var(--accent)" }}>Continue <ArrowRight size={13} /></span>
              </Link>
            ))}
          </div>
        </>
      )}
    </Page>
  );
}
