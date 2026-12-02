// The frame around every page, as in the Streamlit app (app/shell.py): the top bar; the menu, which holds only the
// three areas (an icon rail; the menu button shows their names); the area's title and its pages as tabs (a project's
// pages are the tabs of its own header, ProjectLayout); the page; and the agent dock in its own column on the right.
import { useEffect, useState, type ReactNode } from "react";
import { NavLink, Outlet, useLocation, useNavigate } from "react-router";
import { Suspense, lazy } from "react";
// ⌘K search loads on first use (ux-review S3)
const Palette = lazy(() => import("./Palette").then((m) => ({ default: m.Palette })));
import { useQuery } from "@tanstack/react-query";
import { BookOpen, Bot, ExternalLink, LifeBuoy, Menu, Monitor, Moon, Search, Settings as SettingsIcon, Sun } from "lucide-react";
import { get } from "../api/client";
import type { Project } from "../api/types";
import { AREAS, areaOf, areaOwns, itemPath, type Area, type AreaKey } from "../nav";
import { prefs, useApp, useKeys, type ThemePref } from "../state";
import { Loading, Popover } from "../ui";
import { Dock } from "../dock/Dock";
import { Sparkle } from "./AiMark";
import { PageFrame } from "./PageLayout";
import { AdminLink, SignOutItem } from "../auth/ShellParts";

export function useProjects() {
  return useQuery({ queryKey: ["projects"], queryFn: () => get<{ projects: Project[]; all: string[] }>("/api/projects") });
}

/** The project in the address, else the last one opened, else the first. */
export function useActiveProject(): string | null {
  const loc = useLocation();
  const { data } = useProjects();
  const m = loc.pathname.match(/^\/p\/([^/]+)\/([^/]+)/);
  const fromUrl = m ? `${decodeURIComponent(m[1])}/${decodeURIComponent(m[2])}` : null;
  useEffect(() => {
    if (fromUrl) prefs.set("pm.project", fromUrl);
  }, [fromUrl]);
  if (fromUrl) return fromUrl;
  const last = prefs.get("pm.project", "");
  const all = data?.all ?? [];
  return all.includes(last) ? last : data?.projects[0]?.id ?? null;
}

// The rail's thin outline icons, the Streamlit app's own (app/shell.py ICONS): a house, a building, a shared graph.
const AREA_ICON: Record<AreaKey, string> = {
  overview: "M3.5 10.5 12 3.5l8.5 7 M5.5 9v11.5h13V9 M10 20.5v-6h4v6",
  projects: "M4.5 20.5V3.5h9.5v17 M14 8.5h5.5v12 M2.5 20.5h19 M7.5 7h1M10.5 7h1M7.5 10h1M10.5 10h1M7.5 13h1M10.5 13h1M7.5 16h1M10.5 16h1M16.5 12h1M16.5 15h1",
  shared: "M12 6.8v4.5M10.6 14.1l-4.2 3.1M13.4 14.1l4.2 3.1M6.8 18.5h10.4",
  docs: "M3.5 5.5c2.9-.9 5.7-.6 8.5 1.2 2.8-1.8 5.6-2.1 8.5-1.2v13c-2.9-.9-5.7-.6-8.5 1.2-2.8-1.8-5.6-2.1-8.5-1.2z M12 6.7v13.2",
};
function AreaIcon({ area }: { area: AreaKey }) {
  return (
    <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.25" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d={AREA_ICON[area]} />
      {area === "shared" && (
        <>
          <circle cx="12" cy="4.8" r="2" /><circle cx="4.8" cy="18.5" r="2" /><circle cx="19.2" cy="18.5" r="2" /><circle cx="12" cy="13" r="1.7" />
        </>
      )}
    </svg>
  );
}

function AreaLink({ area, on, to }: { area: Area; on: boolean; to: string }) {
  return (
    <NavLink to={to} className={`menu-item${on ? " active" : ""}`} title={area.title} aria-current={on ? "page" : undefined}>
      <AreaIcon area={area.key} />
      <span>{area.title}</span>
    </NavLink>
  );
}

/** The area's pages as folder tabs (Streamlit's area_header). In Projects the open building is a tab too, so it is
 * one click away; inside a project that tab is the open one and switches the building (ProjectLayout). */
export function AreaTabs({ area, project, projectName, projectTab }: {
  area: Area; project: string | null; projectName?: string; projectTab?: ReactNode;
}) {
  return (
    <>
      {area.items.map((it) => (
        <NavLink key={it.key} to={itemPath(area.key, it)} end={it.key === "projects"} className={({ isActive }) => `tab${isActive && !projectTab ? " active" : ""}`} title={it.hint} aria-label={it.title}>
          <it.icon size={15} strokeWidth={1.8} />
          {it.title}
          {it.later !== undefined && <ExternalLink size={12} className="mute" />}
        </NavLink>
      ))}
      {area.key === "projects" && (projectTab ?? (project && (
        <NavLink to={`/p/${project}/twin`} className="tab" title="Open this building: its digital twin, then every project page">
          {projectName ?? project.split("/")[0]}
        </NavLink>
      )))}
    </>
  );
}

/** Above every page outside a project: the area's title and line, then its pages as tabs (shell/PageLayout.tsx). */
function AreaHeader({ area, project, projectName }: { area: Area; project: string | null; projectName?: string }) {
  return <PageFrame title={area.title} sub={area.sub} label={`${area.title} pages`}
    tabs={<AreaTabs area={area} project={project} projectName={projectName} />} />;
}

const THEMES: [ThemePref, string, typeof Sun][] = [["system", "System", Monitor], ["light", "Light", Sun], ["dark", "Dark", Moon]];

function ThemeMenu() {
  const { themePref, setThemePref, theme } = useApp();
  const opts = THEMES;
  return (
    <Popover align="right" width={170} trigger={(_, toggle) => (
      <button className="btn ghost icon" onClick={toggle} title="Theme" aria-label="Theme">
        {theme === "dark" ? <Moon size={17} /> : <Sun size={17} />}
      </button>
    )}>
      {(close) => opts.map(([k, label, Icon]) => (
        <button key={k} className={`pop-item${themePref === k ? " on" : ""}`} onClick={() => { setThemePref(k); close(); }}>
          <Icon size={15} /> {label}
        </button>
      ))}
    </Popover>
  );
}

// The account menu (ux-review C10): settings, the theme and help. It used to offer only the old Streamlit app.
function Me() {
  const { themePref, setThemePref } = useApp();
  const { data } = useQuery({ queryKey: ["me"], queryFn: () => get<{ email: string; name: string; via: string }>("/api/me"), staleTime: Infinity });
  if (!data) return null;
  const initials = data.name.split(" ").map((w) => w[0]).join("").slice(0, 2).toUpperCase();
  return (
    <Popover align="right" width={250} trigger={(_, toggle) => (
      <button className="me" onClick={toggle} aria-label={`Account: ${data.name}`} title={`${data.email}${data.via === "dev" ? " (local run, no login)" : ""}`}>{initials}</button>
    )}>
      {(close) => (
        <>
          <div style={{ padding: "8px 10px" }}><b>{data.name}</b><div className="xs mute">{data.email}{data.via === "dev" ? " · local run, no login" : ""}</div></div>
          <NavLink className="pop-item" to="/settings" onClick={close}><SettingsIcon size={15} /> Settings</NavLink>
          <div className="pop-sep" />
          <div className="xs mute" style={{ padding: "4px 10px" }}>Theme</div>
          {THEMES.map(([k, label, Icon]) => (
            <button key={k} className={`pop-item${themePref === k ? " on" : ""}`} aria-pressed={themePref === k} onClick={() => setThemePref(k)}>
              <Icon size={15} /> {label}
            </button>
          ))}
          <div className="pop-sep" />
          <NavLink className="pop-item" to="/docs" onClick={close}><LifeBuoy size={15} /> User guide</NavLink>
          <NavLink className="pop-item" to="/how" onClick={close}><BookOpen size={15} /> How it works</NavLink>
          <NavLink className="pop-item" to="/tour" onClick={close}><Bot size={15} /> Agent tour</NavLink>
          <SignOutItem close={close} />
        </>
      )}
    </Popover>
  );
}

function Preparing() {
  const { data } = useQuery({
    queryKey: ["health"], queryFn: () => get<{ preparing: string | null; error: string | null }>("/api/health"),
    refetchInterval: (q) => (q.state.data?.preparing ? 3000 : false),
  });
  if (!data?.preparing && !data?.error) return null;
  return <div className={`note ${data.error ? "bad" : "accent"}`} style={{ margin: "12px 28px 0" }}>{data.preparing ?? data.error}</div>;
}

export function Shell() {
  const { dockOpen, setDockOpen, paletteOpen, setPaletteOpen } = useApp();
  // The rail shows only the areas' icons, as in Streamlit; the menu button shows their names.
  const [menuMin, setMenuMin] = useState(() => prefs.get("pm.menu", "min") === "min");
  const project = useActiveProject();
  const { data } = useProjects();
  const nav = useNavigate();
  const loc = useLocation();
  const card = data?.projects.find((p) => p.id === project) ?? data?.projects.find((p) => p.site === project?.split("/")[0]);
  const areaKey = areaOf(loc.pathname);
  const area = AREAS.find((a) => a.key === areaKey)!;
  const inProject = loc.pathname.startsWith("/p/");
  const toggleMenu = () => setMenuMin((m) => (prefs.set("pm.menu", m ? "full" : "min"), !m));

  useKeys({
    "mod+k": () => setPaletteOpen(true),
    "mod+j": () => setDockOpen((o) => !o),
    "mod+\\": toggleMenu,
  }, [], true);
  useKeys({
    "g": () => {
      const once = (e: KeyboardEvent) => {
        window.removeEventListener("keydown", once, true);
        const to: Record<string, string> = { p: "/projects", s: "/setup", t: "twin", r: "review", e: "equipment", d: "documents", g: "graph", h: "tree" };
        const t = to[e.key];
        if (!t) return;
        e.preventDefault();
        e.stopPropagation();
        nav(t.startsWith("/") ? t : project ? `/p/${project}/${t}` : "/projects");
      };
      window.addEventListener("keydown", once, true);
    },
  }, [project]);

  // Each area remembers its last page: the menu opens the area where the person left it.
  useEffect(() => {
    if (!inProject && areaOwns(areaKey, loc.pathname)) prefs.set(`pm.area.${areaKey}`, loc.pathname);
  }, [areaKey, inProject, loc.pathname]);
  const areaTo = (a: Area) => {
    if (a.key === areaKey) return a.home === "/projects" && project && inProject ? "/projects" : a.home;
    if (a.key === "projects" && project) return `/p/${project}/twin`;
    const last = prefs.get(`pm.area.${a.key}`, a.home);
    return areaOwns(a.key, last) ? last : a.home;  // a bad path remembered before the fix goes home
  };

  return (
    <div className={`shell${menuMin ? " menu-min" : ""}`}>
      <a className="skip-link" href="#main" onClick={(e) => { e.preventDefault(); document.getElementById("main")?.focus(); }}>Skip to the page</a>
      <header className="topbar">
        <button className="btn ghost icon" onClick={toggleMenu} title={menuMin ? "Show the names of the areas (⌘\\)" : "Hide the names (⌘\\)"} aria-label="Menu" aria-expanded={!menuMin}>
          <Menu size={24} strokeWidth={1.4} />
        </button>
        <NavLink to="/projects" className="brand">
          <span className="brand-mark">
            <svg width="18" height="18" viewBox="0 0 32 32" aria-hidden="true">
              <circle cx="9" cy="10" r="3.4" fill="currentColor" />
              <circle cx="23" cy="10" r="3.4" fill="currentColor" />
              <circle cx="16" cy="23" r="3.8" fill="currentColor" />
              <path d="M9 10 L16 23 L23 10" stroke="currentColor" strokeWidth="2" fill="none" />
            </svg>
          </span>
          <span className="brand-sep" aria-hidden="true" />
          Graph Builder
        </NavLink>
        <button className="search-trigger" onClick={() => setPaletteOpen(true)}>
          <Search size={15} />
          <span className="grow">Search pages, projects, equipment…</span>
          <span className="kbd">⌘K</span>
        </button>
        <ThemeMenu />
        <button className={`btn ${dockOpen ? "" : "ghost"} sm agent-btn`} onClick={() => setDockOpen((o) => !o)} title={dockOpen ? "Hide the agent (⌘J)" : "Show the agent (⌘J)"} aria-pressed={dockOpen}>
          <Sparkle size={16} gradient /> Agent <span className="kbd">⌘J</span>
        </button>
        <Me />
      </header>

      <nav className="menu" aria-label="Areas">
        {AREAS.map((a) => <AreaLink key={a.key} area={a} on={a.key === areaKey && loc.pathname !== "/settings" && loc.pathname !== "/admin"} to={areaTo(a)} />)}
        <AdminLink />
      </nav>

      <main className="main" id="main" tabIndex={-1}>
        <Preparing />
        {loc.pathname === "/settings"
          ? <PageFrame title="Settings" sub="Your theme, your journal, and where the rest lives" label="Settings" tabs={null} />
          : loc.pathname === "/admin" ? <PageFrame title="Admin" sub="People who can sign in, and the access log" label="Admin" tabs={null} />
          : !inProject && <AreaHeader area={area} project={project} projectName={card?.name} />}
        {/* a page's code loads when it is opened (main.tsx): the frame stays while it comes */}
        <Suspense fallback={<Loading what="Opening the page" />}><Outlet /></Suspense>
      </main>
      <Dock project={project} />
      {paletteOpen && <Suspense fallback={null}><Palette project={project} /></Suspense>}
    </div>
  );
}
