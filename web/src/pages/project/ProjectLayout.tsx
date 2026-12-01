// One project: its name and numbers on top, its pages as tabs, the page below.
import { NavLink, Outlet, useNavigate, useParams } from "react-router";
import { useQuery } from "@tanstack/react-query";
import { ArrowLeft, ChevronDown } from "lucide-react";
import { get, pp } from "../../api/client";
import type { Project } from "../../api/types";
import { PROJECT_PAGES } from "../../nav";
import { useProjects } from "../../shell/Shell";
import { ErrorNote, Popover } from "../../ui";
import { CostButton, useBuildingCost } from "../../costs/Cost";
import { SourcePanel, useSource } from "../../viewers/Source";
import { useEffect } from "react";

export function useProjectId() {
  const { site, input } = useParams();
  return `${site}/${input}`;
}

export function useProject() {
  const id = useProjectId();
  return useQuery({ queryKey: ["project", id], queryFn: () => get<Project>(pp(id)) });
}

export function ProjectLayout() {
  const id = useProjectId();
  const { data: p, error } = useProject();
  const { data: list } = useProjects();
  const { data: cost } = useBuildingCost(id.split("/")[0]); // D1: what the models cost for this building
  const nav = useNavigate();
  const moved = PROJECT_PAGES.filter((i) => i.later === undefined);
  const src = useSource();
  useEffect(() => {
    if (!src.ref) return;
    const k = (e: KeyboardEvent) => { if (e.key === "Escape" && !(e.target as HTMLElement)?.closest?.("input,textarea,.pdfv.full")) src.close(); };
    window.addEventListener("keydown", k);
    return () => window.removeEventListener("keydown", k);
  }, [src.ref]); // eslint-disable-line react-hooks/exhaustive-deps
  return (
    <div style={{ display: "flex", flexDirection: "column", height: "100%" }}>
      <div className="phead">
        <NavLink to="/projects" className="btn ghost sm" title="Back to all projects" style={{ marginLeft: -8 }}><ArrowLeft size={15} /> All projects</NavLink>
        <Popover width={300} trigger={(_, toggle) => (
          <button className="btn ghost" onClick={toggle} style={{ height: "auto", padding: "4px 8px", marginLeft: -8 }} title="Switch building">
            <h1>{p?.name ?? id.split("/")[0]}</h1>
            <ChevronDown size={16} className="mute" />
          </button>
        )}>
          {(close) => (list?.projects ?? []).map((x) => (
            <button key={x.id} className={`pop-item${x.id === id ? " on" : ""}`} onClick={() => { close(); nav(`/p/${x.id}/twin`); }}>
              <div>
                {x.name}
                <small>{x.kind || x.input_label}</small>
              </div>
            </button>
          ))}
        </Popover>
        {p && (
          <div className="meta row wrap" style={{ gap: 12 }}>
            <span>{p.kind}</span>
            {p.location && <span>· {p.location}</span>}
            <span>· {p.numbers.equipment.toLocaleString()} equipment</span>
            <span>· {p.numbers.points.toLocaleString()} points</span>
          </div>
        )}
        <span className="grow" />
        <CostButton c={cost} tab={`/p/${id}/cost`} />
        {p && p.inputs && p.inputs.length > 1 && (
          <div className="seg" title="The input this building was mapped from">
            {p.inputs.map((i) => (
              <button key={i} className={i === id ? "on" : ""} onClick={() => nav(`/p/${i}/twin`)}>{i.split("/")[1].replace("_", " ")}</button>
            ))}
          </div>
        )}
      </div>
      <nav className="tabs" style={{ marginTop: 6 }}>
        {moved.map((t) => (
          <NavLink key={t.key} to={t.key} className={({ isActive }) => `tab${isActive ? " active" : ""}`} title={t.hint}>
            <t.icon size={15} strokeWidth={1.8} />
            {t.title}
            {t.key === "review" && p && p.numbers.review_queue > 0 && <span className="count">{p.numbers.review_queue.toLocaleString()}</span>}
          </NavLink>
        ))}
      </nav>
      {error ? <div className="page"><ErrorNote error={error} /></div> : (
        // the page on the left, where an item was read on the right (?src=): the page shrinks, never covered
        <div className={`proj-body${src.ref ? " with-source" : ""}`}>
          <div className="proj-page"><Outlet /></div>
          {src.ref && <SourcePanel project={id} />}
        </div>
      )}
    </div>
  );
}
