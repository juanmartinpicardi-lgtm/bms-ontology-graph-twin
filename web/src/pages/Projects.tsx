// All projects: one card per building with its key numbers, and the buildings still in the guided setup.
import { Link, useNavigate } from "react-router";
import { useQuery } from "@tanstack/react-query";
import { ArrowRight, Building2, MapPin, Plus } from "lucide-react";
import { get } from "../api/client";
import type { Project } from "../api/types";
import { useProjects } from "../shell/Shell";
import { usePublishScreen } from "../state";
import { Empty, ErrorNote, fmtWhen } from "../ui";

function ProjectCard({ p }: { p: Project }) {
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
      <div className="row small" style={{ borderTop: "1px solid var(--line)", padding: "10px 18px", color: "var(--accent)" }}>
        Open <ArrowRight size={14} />
      </div>
    </Link>
  );
}

export function Projects() {
  usePublishScreen({ page: "projects", title: "All projects" });
  const { data, error, isLoading } = useProjects();
  const { data: setup } = useQuery({ queryKey: ["setup"], queryFn: () => get<{ buildings: { slug: string; name: string; updated: number }[] }>("/api/setup") });
  const nav = useNavigate();
  const projectSites = new Set((data?.all ?? []).map((p) => p.split("/")[0]));
  const inProgress = (setup?.buildings ?? []).filter((b) => !projectSites.has(b.slug));
  return (
    <div className="page">
      <div className="page-head">
        <div className="grow">
          <h1>All projects</h1>
          <p>Every building, with how much of its graph is confirmed and what waits for review.</p>
        </div>
        <button className="btn primary" onClick={() => nav("/setup")}><Plus size={15} /> Add a building</button>
      </div>
      {error && <ErrorNote error={error} />}
      {isLoading && (
        <div className="grid-cards">{[0, 1, 2].map((i) => <div key={i} className="skeleton" style={{ height: 228 }} />)}</div>
      )}
      {data && !data.projects.length && (
        <Empty icon={<Building2 size={28} />} title="No projects yet">Add a building from its documents to start.</Empty>
      )}
      {data && data.projects.length > 0 && <div className="grid-cards">{data.projects.map((p) => <ProjectCard key={p.id} p={p} />)}</div>}

      {inProgress.length > 0 && (
        <>
          <h2 style={{ margin: "32px 0 12px" }}>In the guided setup</h2>
          <div className="card">
            {inProgress.map((b, i) => (
              <Link key={b.slug} to={`/setup/${b.slug}`} className="row" style={{ padding: "12px 16px", color: "inherit", borderTop: i ? "1px solid var(--line)" : 0 }}>
                <Building2 size={16} className="mute" />
                <span className="grow">{b.name}</span>
                <span className="mute small">{fmtWhen(b.updated)}</span>
                <span className="small" style={{ color: "var(--accent)" }}>Continue <ArrowRight size={13} /></span>
              </Link>
            ))}
          </div>
        </>
      )}
    </div>
  );
}
