// One project: its name and numbers on top, its pages as tabs, the page below.
import { NavLink, Outlet, useNavigate, useParams } from "react-router";
import { useQuery } from "@tanstack/react-query";
import { ChevronDown, Hammer } from "lucide-react";
import { get, pp } from "../../api/client";
import type { Project } from "../../api/types";
import { AREAS, PROJECT_PAGES } from "../../nav";
import { AreaTabs, useProjects } from "../../shell/Shell";
import { Page, PageFrame, SubTabs } from "../../shell/PageLayout";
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
  const projects = AREAS.find((a) => a.key === "projects")!;
  // the open building is the Projects area's active tab; its arrow switches building
  const projectTab = (
    <Popover width={300} trigger={(_, toggle) => (
      <button className="tab active" onClick={toggle} title="Switch building">
        {p?.name ?? id.split("/")[0]}
        <ChevronDown size={14} className="mute" style={{ display: "inline" }} />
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
  );
  const aside = (
    <>
      {p && (
        <span className="meta row" style={{ gap: 8, whiteSpace: "nowrap" }}>
          <span>{p.kind}</span>
          {p.location && <span>· {p.location}</span>}
          <span>· {p.numbers.equipment.toLocaleString()} equipment</span>
          <span>· {p.numbers.points.toLocaleString()} points</span>
        </span>
      )}
      {p?.setup && (
        <NavLink to={`/setup/${encodeURIComponent(p.setup.slug)}/review`} className="btn sm" title={`Open ${p.setup.name} in the guided setup with everything it read and every answer: read more documents, change answers, then publish it again as a new revision of this project${p.setup.revision ? ` (now revision ${p.setup.revision})` : ""}`}>
          <Hammer size={14} /> Back to the build
        </NavLink>
      )}
      <CostButton c={cost} tab={`/p/${id}/cost`} />
      {p && p.inputs && p.inputs.length > 1 && (
        <div className="seg" title="The input this building was mapped from">
          {p.inputs.map((i) => (
            <button key={i} className={i === id ? "on" : ""} onClick={() => nav(`/p/${i}/twin`)}>{i.split("/")[1].replace("_", " ")}</button>
          ))}
        </div>
      )}
    </>
  );
  return (
    <div style={{ display: "flex", flexDirection: "column", height: "100%" }}>
      <PageFrame title={projects.title} sub={projects.sub} aside={aside} label="Projects pages"
        tabs={<AreaTabs area={projects} project={id} projectTab={projectTab} />} />
      <div className="proj-main">
      <div className="proj-sub">
        <SubTabs label={`${p?.name ?? "Project"} pages`}>
          {moved.map((t) => (
            <NavLink key={t.key} to={t.key} className={({ isActive }) => `setup-step${isActive ? " on" : ""}`} title={t.hint}>
              {t.title}
              {t.key === "review" && p && p.numbers.review_queue > 0 && <span className="count">{p.numbers.review_queue.toLocaleString()}</span>}
            </NavLink>
          ))}
        </SubTabs>
      </div>
      {error ? <Page><ErrorNote error={error} /></Page> : (
        // the page on the left, where an item was read on the right (?src=): the page shrinks, never covered
        <div className={`proj-body${src.ref ? " with-source" : ""}`}>
          <div className="proj-page"><Outlet /></div>
          {src.ref && <SourcePanel project={id} />}
        </div>
      )}
      </div>
    </div>
  );
}
