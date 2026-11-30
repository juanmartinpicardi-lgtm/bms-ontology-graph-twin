// The frame around every page: top bar, left menu, the page, and the agent dock on the right.
import { useEffect, useState } from "react";
import { NavLink, Outlet, useLocation, useNavigate } from "react-router";
import { useQuery } from "@tanstack/react-query";
import { Bot, ExternalLink, Monitor, Moon, PanelLeft, Search, Sun } from "lucide-react";
import { get } from "../api/client";
import type { Project } from "../api/types";
import { OVERVIEW, PROJECTS, PROJECT_PAGES, SHARED, STREAMLIT, type Item } from "../nav";
import { prefs, useApp, useKeys, type ThemePref } from "../state";
import { Popover } from "../ui";
import { Dock } from "../dock/Dock";
import { Palette } from "./Palette";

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

function MenuLink({ to, item, end }: { to: string; item: Item; end?: boolean }) {
  const Icon = item.icon;
  return (
    <NavLink to={to} end={end} className={({ isActive }) => `menu-item${isActive ? " active" : ""}`} title={item.title}>
      <Icon size={17} strokeWidth={1.7} />
      <span>{item.title}</span>
      {item.later !== undefined && <ExternalLink size={12} className="later" />}
    </NavLink>
  );
}

function ThemeMenu() {
  const { themePref, setThemePref, theme } = useApp();
  const opts: [ThemePref, string, typeof Sun][] = [["system", "System", Monitor], ["light", "Light", Sun], ["dark", "Dark", Moon]];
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

function Me() {
  const { data } = useQuery({ queryKey: ["me"], queryFn: () => get<{ email: string; name: string; via: string }>("/api/me"), staleTime: Infinity });
  if (!data) return null;
  const initials = data.name.split(" ").map((w) => w[0]).join("").slice(0, 2).toUpperCase();
  return (
    <div title={`${data.email}${data.via === "dev" ? " (local run, no login)" : ""}`} style={{
      width: 28, height: 28, borderRadius: "50%", background: "var(--surface-3)", border: "1px solid var(--line)",
      display: "grid", placeItems: "center", fontSize: 11, fontWeight: 600, color: "var(--text-2)",
    }}>{initials}</div>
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
  const { dockOpen, setDockOpen, setPaletteOpen } = useApp();
  const [menuMin, setMenuMin] = useState(() => prefs.get("pm.menu", "full") === "min");
  const project = useActiveProject();
  const { data } = useProjects();
  const nav = useNavigate();
  const card = data?.projects.find((p) => p.id === project) ?? data?.projects.find((p) => p.site === project?.split("/")[0]);

  useKeys({
    "mod+k": () => setPaletteOpen(true),
    "mod+j": () => setDockOpen((o) => !o),
    "mod+\\": () => setMenuMin((m) => (prefs.set("pm.menu", m ? "full" : "min"), !m)),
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

  return (
    <div className={`shell${menuMin ? " menu-min" : ""}`}>
      <header className="topbar">
        <button className="btn ghost icon" onClick={() => setMenuMin((m) => (prefs.set("pm.menu", m ? "full" : "min"), !m))} title="Menu (⌘\)" aria-label="Collapse the menu">
          <PanelLeft size={17} />
        </button>
        <NavLink to="/projects" className="brand">
          <span className="brand-mark">
            <svg width="16" height="16" viewBox="0 0 32 32" aria-hidden="true">
              <circle cx="9" cy="10" r="3.4" fill="currentColor" />
              <circle cx="23" cy="10" r="3.4" fill="currentColor" />
              <circle cx="16" cy="23" r="3.8" fill="currentColor" />
              <path d="M9 10 L16 23 L23 10" stroke="currentColor" strokeWidth="2" fill="none" />
            </svg>
          </span>
          Project Model
        </NavLink>
        <button className="search-trigger" onClick={() => setPaletteOpen(true)}>
          <Search size={15} />
          <span className="grow">Search pages, projects, equipment…</span>
          <span className="kbd">⌘K</span>
        </button>
        <ThemeMenu />
        <button className={`btn ${dockOpen ? "" : "ghost"} sm`} onClick={() => setDockOpen((o) => !o)} title="Agent (⌘J)">
          <Bot size={15} /> Agent <span className="kbd">⌘J</span>
        </button>
        <Me />
      </header>

      <nav className="menu" aria-label="Pages">
        <div className="menu-group">Projects</div>
        <MenuLink to="/projects" item={PROJECTS[0]} />
        <MenuLink to="/setup" item={PROJECTS[1]} />
        {project && (
          <>
            <div className="menu-project">
              <span className="mute xs">This project</span>
              <b className="ellipsis">{card?.name ?? project}</b>
              <span className="mute xs">{card?.input_label}</span>
            </div>
            {PROJECT_PAGES.map((it) => (
              <MenuLink key={it.key} item={it} to={`/p/${project}/${it.later !== undefined ? `later/${it.key}` : it.key}`} />
            ))}
          </>
        )}
        <div className="menu-group">Shared knowledge</div>
        {SHARED.map((it) => <MenuLink key={it.key} item={it} to={it.later !== undefined ? `/later/${it.key}` : `/${it.key}`} />)}
        <div className="menu-group">Overview</div>
        {OVERVIEW.map((it) => <MenuLink key={it.key} item={it} to={`/later/${it.key}`} />)}
        <a className="menu-item" href={STREAMLIT} target="_blank" rel="noreferrer" style={{ marginTop: 12 }} title="The Streamlit app">
          <ExternalLink size={16} strokeWidth={1.7} /> <span>Open the current app</span>
        </a>
      </nav>

      <main className="main" id="main">
        <Preparing />
        <Outlet />
      </main>
      <Dock project={project} />
      <Palette project={project} />
    </div>
  );
}
