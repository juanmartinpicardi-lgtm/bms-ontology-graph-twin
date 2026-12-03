// One project: one row on top (the building, its page groups and pages, how complete the graph is, the build and the
// model cost), then the page. The row replaced the title row, the area's tabs and the twin's strip of scores, so the
// page (the 3D view most of all) gets the height.
import { Link, NavLink, Outlet, useLocation, useNavigate, useParams } from "react-router";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { prefetchPage } from "./prefetch";
import { ChevronDown, Hammer } from "lucide-react";
import { ApiError, get, pp } from "../../api/client";
import { NotFound } from "../NotFound";
import type { Project } from "../../api/types";
import { AREAS, PROJECT_GROUPS, PROJECT_PAGES, groupOf } from "../../nav";
import { itemPath } from "../../nav";
import { useProjects } from "../../shell/Shell";
import { Page, SubTabs } from "../../shell/PageLayout";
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
  // One line about the building (what it is, where, how big): the hint of its name and the head of its menu.
  const meta = p && [p.kind, p.location, `${p.numbers.equipment.toLocaleString()} equipment`,
    `${p.numbers.points.toLocaleString()} points`].filter(Boolean).join(" · ");
  // The building's name opens the Projects area: the other buildings, the list of all and the guided setup.
  const switcher = (
    <Popover width={320} trigger={(_, toggle) => (
      <button className="proj-switch" onClick={toggle} title={meta ? `${meta}. Switch building` : "Switch building"}>
        <span className="ellipsis">{p?.name ?? id.split("/")[0]}</span>
        <ChevronDown size={14} className="mute" />
      </button>
    )}>
      {(close) => (
        <>
          {meta && <div className="xs mute" style={{ padding: "6px 10px 8px" }}>{meta}</div>}
          {projects.items.map((it) => (
            <NavLink key={it.key} className="pop-item" to={itemPath("projects", it)} onClick={close}><it.icon size={15} /> {it.title}</NavLink>
          ))}
          <div className="pop-sep" />
          {(list?.projects ?? []).map((x) => (
            <button key={x.id} className={`pop-item${x.id === id ? " on" : ""}`} onClick={() => { close(); nav(`/p/${x.id}/twin`); }}>
              <div>
                {x.name}
                <small>{x.kind || x.input_label}</small>
              </div>
            </button>
          ))}
        </>
      )}
    </Popover>
  );
  const aside = (
    <>
      <Scores cards={p?.completeness} />
      {p?.setup && (
        <NavLink to={`/setup/${encodeURIComponent(p.setup.slug)}/review`} className="btn sm" title={`Back to the build: open ${p.setup.name} in the guided setup with everything it read and every answer: read more documents, change answers, then publish it again as a new revision of this project${p.setup.revision ? ` (now revision ${p.setup.revision})` : ""}`}>
          <Hammer size={14} /> Build
        </NavLink>
      )}
      <CostButton c={cost} label="" tab={`/p/${id}/cost`} />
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
    <div className="proj-shell" style={{ display: "flex", flexDirection: "column", height: "100%" }}>
      <div className="proj-bar">
        {switcher}
        <ProjectTabs project={id} p={p} />
        <span className="grow" />
        {aside}
      </div>
      <div className="proj-main">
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

const TONE: Record<string, string> = { good: "var(--good)", warn: "var(--warn)", bad: "var(--bad)" };

/** How complete the graph is, in one chip: the share that is trusted and, when another score is lower, the weakest
 * one, so a problem stays on screen. The chip opens all the scores (they were a strip of tiles above the twin). */
function Scores({ cards }: { cards: Project["completeness"] }) {
  const measured = (cards ?? []).filter((c) => c.measured !== false);
  if (!cards?.length || !measured.length) return null;
  const pct = (c: { share: number }) => `${Math.round(c.share * 100)}%`;
  const first = measured[0];
  const weak = measured.reduce((a, b) => (b.share < a.share ? b : a));
  return (
    <Popover width={340} align="right" trigger={(_, toggle) => (
      <button className="btn sm proj-score" onClick={toggle}
        title={`How complete the graph is. ${first.title}: ${pct(first)}${weak !== first ? `. Lowest: ${weak.title}, ${pct(weak)}` : ""}`}>
        <span className="mute">{first.title}</span> <span style={{ color: TONE[first.tone] }}>{pct(first)}</span>
        {weak !== first && <span className="proj-score-weak"><span className="mute"> · {weak.title}</span> <span style={{ color: TONE[weak.tone] }}>{pct(weak)}</span></span>}
        <ChevronDown size={14} className="mute" />
      </button>
    )}>
      {() => (
        <div role="list" aria-label="How complete the graph is" style={{ padding: "6px 10px 10px" }}>
          {cards.map((c) => (
            <div key={c.key} role="listitem" title={`${c.title}: ${c.sub}`} style={{ padding: "6px 0" }}>
              <div className="row" style={{ gap: 8, alignItems: "baseline" }}>
                <span className="ellipsis grow">{c.title}</span>
                {/* "—" in grey when there is nothing to count: a red 0% read as a failure on the demo (ux-review C9) */}
                <span style={{ color: c.measured === false ? "var(--faint)" : TONE[c.tone] }}>{c.measured === false ? "—" : pct(c)}</span>
              </div>
              <div className="xs mute ellipsis">{c.sub}</div>
              <div className="meter" style={{ marginTop: 4 }}><i style={{ width: c.measured === false ? 0 : `${c.share * 100}%`, background: TONE[c.tone] }} /></div>
            </div>
          ))}
        </div>
      )}
    </Popover>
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
