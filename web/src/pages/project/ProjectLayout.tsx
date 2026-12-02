// One project: its name and numbers on top, its pages as tabs, the page below.
import { Link, NavLink, Outlet, useLocation, useNavigate, useParams } from "react-router";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { prefetchPage } from "./prefetch";
import { ChevronDown, Hammer } from "lucide-react";
import { ApiError, get, pp } from "../../api/client";
import { NotFound } from "../NotFound";
import type { Project } from "../../api/types";
import { AREAS, PROJECT_GROUPS, PROJECT_PAGES, groupOf } from "../../nav";
import { AreaTabs, useProjects } from "../../shell/Shell";
import { Page, PageFrame, SubTabs } from "../../shell/PageLayout";
import { ErrorNote, Loading, Popover } from "../../ui";
import { CostButton, useBuildingCost } from "../../costs/Cost";
import { SourcePanel, useSource } from "../../viewers/Source";
import { Suspense, useEffect, useRef } from "react";

// What each input of a building is called on screen (projects.py INPUTS), never its folder name (ux-review C6).
const INPUT_NAME: Record<string, string> = { names_paths: "Names + folders", names_only: "Names only", documents: "From documents" };

export function useProjectId() {
  const { site, input } = useParams();
  return `${site}/${input}`;
}

export function useProject() {
  const id = useProjectId();
  // a project that doesn't exist is known at the first answer: no retry, so the page says so at once
  return useQuery({ queryKey: ["project", id], queryFn: () => get<Project>(pp(id)),
    retry: (n, e) => !(e instanceof ApiError && e.status === 404) && n < 1 });
}

export function ProjectLayout() {
  const id = useProjectId();
  const { data: p, error } = useProject();
  const { data: list } = useProjects();
  const { data: cost } = useBuildingCost(id.split("/")[0]); // D1: what the models cost for this building
  const nav = useNavigate();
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
  // One line that gives way: it shortens with "…" before it can reach the buttons (ux-review K1).
  const meta = p && [p.kind, p.location, `${p.numbers.equipment.toLocaleString()} equipment`,
    `${p.numbers.points.toLocaleString()} points`].filter(Boolean).join(" · ");
  const aside = (
    <>
      {meta && <span className="meta pl-meta" title={meta}>{meta}</span>}
      {p?.setup && (
        <NavLink to={`/setup/${encodeURIComponent(p.setup.slug)}/review`} className="btn sm" title={`Open ${p.setup.name} in the guided setup with everything it read and every answer: read more documents, change answers, then publish it again as a new revision of this project${p.setup.revision ? ` (now revision ${p.setup.revision})` : ""}`}>
          <Hammer size={14} /> Back to the build
        </NavLink>
      )}
      <CostButton c={cost} tab={`/p/${id}/cost`} />
      {p && p.inputs && p.inputs.length > 1 && (
        <div className="seg" title="The input this building was mapped from">
          {p.inputs.map((i) => (
            <button key={i} className={i === id ? "on" : ""} onClick={() => nav(`/p/${i}/twin`)}>{INPUT_NAME[i.split("/")[1]] ?? i.split("/")[1].replace(/_/g, " ")}</button>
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
        <ProjectTabs project={id} p={p} />
      </div>
      {error instanceof ApiError && error.status === 404 ? (
        <NotFound what={`There is no building called “${id.split("/")[0]}”`}
          why="It may have been removed, or the link is from another copy of the app." />
      ) : error ? <Page><ErrorNote error={error} /></Page> : (
        // the page on the left, where an item was read on the right (?src=): the page shrinks, never covered
        <div className={`proj-body${src.ref ? " with-source" : ""}`}>
          <div className="proj-page"><Suspense fallback={<Loading what="Opening the page" />}><Outlet /></Suspense></div>
          {src.ref && <SourcePanel project={id} />}
        </div>
      )}
      </div>
    </div>
  );
}

// Where each group was left, so a group opens on the page last used in it (this tab of the browser only).
const LAST = "pm.group.";
const lastIn = (group: string, fallback: string) => {
  try { return sessionStorage.getItem(LAST + group) ?? fallback; } catch { return fallback; }
};

/** The project's pages on one row: the five groups, then the open group's pages (ux-review K2). A page that can't work
 * on this building stays, dimmed, with why in its hint; the page itself says what to do instead (F3). */
function ProjectTabs({ project, p }: { project: string; p?: Project }) {
  const page = useLocation().pathname.split("/")[4] ?? "twin";
  const group = groupOf(page);
  useEffect(() => {
    try { if (group.pages.includes(page)) sessionStorage.setItem(LAST + group.id, page); } catch { /* private mode */ }
  }, [group, page]);
  const limits = p?.limits ?? {};
  const queue = p?.numbers.review_queue ?? 0;
  const count = queue > 0 ? <span className="count">{queue.toLocaleString()}</span> : null;
  const byKey = new Map(PROJECT_PAGES.map((i) => [i.key, i]));
  // a tab the pointer rests on (not one it sweeps across) gets its code and first list fetched (ux-review S5)
  const qc = useQueryClient();
  const timer = useRef(0);
  const warm = (k: string) => ({
    onMouseEnter: () => { clearTimeout(timer.current); timer.current = window.setTimeout(() => prefetchPage(qc, project, k), 90); },
    onMouseLeave: () => clearTimeout(timer.current),
    onFocus: () => prefetchPage(qc, project, k),
  });
  return (
    <SubTabs className="proj-tabs" label={`${p?.name ?? "Project"} sections`} after={(
      <nav className="seg proj-pages" aria-label={`${group.title} pages`}>
        {group.pages.map((k) => byKey.get(k)).filter((t) => t && t.later === undefined).map((t) => (
          <NavLink key={t!.key} to={t!.key} {...warm(t!.key)} title={limits[t!.key] ? `Not for this building. ${limits[t!.key]}` : t!.hint}
            aria-label={t!.title} aria-describedby={`tab-hint-${t!.key}`}
            className={({ isActive }) => `${isActive ? "on" : ""}${limits[t!.key] ? " off" : ""}`}>
            {t!.title}
            {t!.key === "review" && count}
            <span id={`tab-hint-${t!.key}`} hidden>{limits[t!.key] ? `Not for this building. ${limits[t!.key]}` : t!.hint}</span>
          </NavLink>
        ))}
      </nav>
    )}>
      {PROJECT_GROUPS.map((g) => (
        <Link key={g.id} to={`/p/${project}/${lastIn(g.id, g.pages[0])}`} title={g.hint} {...warm(lastIn(g.id, g.pages[0]))}
          className={`setup-step${g.id === group.id ? " on" : ""}`} aria-current={g.id === group.id ? "true" : undefined}
          aria-label={g.title} aria-describedby={`group-hint-${g.id}`}>
          {g.title}
          <span id={`group-hint-${g.id}`} hidden>{g.hint}</span>
          {g.id === "review" && g.id !== group.id && count}
        </Link>
      ))}
    </SubTabs>
  );
}
