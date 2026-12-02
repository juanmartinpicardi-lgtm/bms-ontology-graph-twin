// ⌘K: go anywhere. Pages, projects, the open project's equipment, and a few actions; type to filter.
import { Command } from "cmdk";
import { useNavigate } from "react-router";
import { useQuery } from "@tanstack/react-query";
import { BookOpen, Bot, Box, Building2, FileOutput, FileText, Moon, Play, Plus, Settings, Stethoscope, Sun } from "lucide-react";
import { get, pp } from "../api/client";
import { OVERVIEW, PROJECT_PAGES, SHARED, WORDS } from "../nav";
import { useApp, useKeys } from "../state";
import { useProjects } from "./Shell";
import { DOC_SECTIONS } from "../docs/sections";

export function Palette({ project }: { project: string | null }) {
  const { paletteOpen: open, setPaletteOpen: setOpen, setThemePref, theme, setDockOpen, ask } = useApp();
  const nav = useNavigate();
  const { data: projects } = useProjects();
  const { data: eq } = useQuery({
    queryKey: ["equipment3d", project],
    queryFn: () => get<{ equipment: { id: string; label: string; type_label: string }[] }>(`${pp(project!)}/equipment3d`),
    enabled: open && !!project,
    staleTime: 60_000,
  });
  useKeys({ escape: () => setOpen(false) }, [], true);
  if (!open) return null;
  const go = (to: string) => {
    setOpen(false);
    nav(to);
  };
  return (
    <div className="scrim" data-voice-via="press key Escape: closes the search" onMouseDown={(e) => e.target === e.currentTarget && setOpen(false)}>
      <Command className="palette" label="Go to" loop>
        <Command.Input autoFocus placeholder="Where to? Or ask the agent…" />
        <Command.List>
          <Command.Empty>Nothing matches. Press Enter on “Ask the agent” to ask it instead.</Command.Empty>
          {project && (
            <Command.Group heading="This project">
              {PROJECT_PAGES.map((p) => (
                <Command.Item key={p.key} value={`project ${p.title}`} keywords={WORDS[p.key]?.split(" ")} onSelect={() => go(`/p/${project}/${p.later !== undefined ? `later/${p.key}` : p.key}`)}>
                  <p.icon size={16} /> {p.title}
                  {p.later !== undefined && <span className="hint">current app</span>}
                </Command.Item>
              ))}
            </Command.Group>
          )}
          <Command.Group heading="Projects">
            <Command.Item value="all projects" keywords={WORDS.projects.split(" ")} onSelect={() => go("/projects")}><Building2 size={16} /> All projects</Command.Item>
            <Command.Item value="add a building setup" keywords={WORDS.setup.split(" ")} onSelect={() => go("/setup")}><Plus size={16} /> Add a building</Command.Item>
            {projects?.projects.map((p) => (
              <Command.Item key={p.id} value={`open ${p.name} ${p.id}`} onSelect={() => go(`/p/${p.id}/twin`)}>
                <Building2 size={16} /> {p.name} <span className="hint">{p.input_label}</span>
              </Command.Item>
            ))}
          </Command.Group>
          {eq?.equipment && eq.equipment.length > 0 && (
            <Command.Group heading="Equipment">
              {eq.equipment.slice(0, 400).map((e) => (
                <Command.Item key={e.id} value={`equipment ${e.label} ${e.type_label}`} onSelect={() => go(`/p/${project}/equipment?equip=${encodeURIComponent(e.id)}`)}>
                  <Box size={16} /> {e.label} <span className="hint">{e.type_label}</span>
                </Command.Item>
              ))}
            </Command.Group>
          )}
          <Command.Group heading="Shared knowledge and overview">
            {[...SHARED, ...OVERVIEW].map((p) => (
              <Command.Item key={p.key} value={`page ${p.title}`} keywords={WORDS[p.key]?.split(" ")} onSelect={() => go(p.later !== undefined ? `/later/${p.key}` : `/${p.key}`)}>
                <p.icon size={16} /> {p.title} {p.later !== undefined && <span className="hint">current app</span>}
              </Command.Item>
            ))}
          </Command.Group>
          <Command.Group heading="Documentation">
            <Command.Item value="documentation docs help user guide how to" onSelect={() => go("/docs")}>
              <BookOpen size={16} /> Documentation <span className="hint">how to use Graph Builder</span>
            </Command.Item>
            {DOC_SECTIONS.map((s) => (
              <Command.Item key={s.slug} value={`docs ${s.title} ${s.keywords ?? ""}`} onSelect={() => go(`/docs/${s.slug}`)}>
                <FileText size={16} /> {s.title} <span className="hint">Documentation</span>
              </Command.Item>
            ))}
          </Command.Group>
          <Command.Group heading="Actions">
            {project && (
              <>
                <Command.Item value="export deliverables build files" keywords={["download", "ship", "contractor"]} onSelect={() => go(`/p/${project}/outputs`)}>
                  <FileOutput size={16} /> Export the deliverables <span className="hint">Deliverables, Build all</span>
                </Command.Item>
                <Command.Item value="simulate a sequence" keywords={["simulation", "test", "scenario", "run"]} onSelect={() => go(`/p/${project}/sequences?mode=sim`)}>
                  <Play size={16} /> Simulate a sequence <span className="hint">Sequences</span>
                </Command.Item>
                <Command.Item value="troubleshoot a problem" keywords={["fix", "diagnose", "complaint", "hot", "cold", "fault"]}
                  onSelect={() => { setOpen(false); setDockOpen(true); ask("/troubleshoot "); }}>
                  <Stethoscope size={16} /> Troubleshoot a problem <span className="hint">asks the agent</span>
                </Command.Item>
              </>
            )}
            <Command.Item value="new building add" keywords={["create", "import", "upload", "start", "setup"]} onSelect={() => go("/setup")}>
              <Plus size={16} /> Add a new building <span className="hint">guided setup</span>
            </Command.Item>
            <Command.Item value="settings preferences" keywords={["theme", "recording", "journal", "account", "contractor format"]} onSelect={() => go("/settings")}>
              <Settings size={16} /> Settings
            </Command.Item>
            <Command.Item value="toggle theme dark light" onSelect={() => { setThemePref(theme === "dark" ? "light" : "dark"); setOpen(false); }}>
              {theme === "dark" ? <Sun size={16} /> : <Moon size={16} />} Switch to {theme === "dark" ? "light" : "dark"} theme
            </Command.Item>
            <Command.Item value="agent open dock" onSelect={() => { setDockOpen((o) => !o); setOpen(false); }}>
              <Bot size={16} /> Show or hide the agent <span className="hint">⌘J</span>
            </Command.Item>
            <AskItem onAsk={(q) => { setOpen(false); ask(q); }} />
          </Command.Group>
        </Command.List>
        <div className="palette-foot"><span>↑↓ move</span><span>↵ open</span><span>esc close</span><span>g then p, s, t, h, g, e, r, d: go to a page</span></div>
      </Command>
    </div>
  );
}

function AskItem({ onAsk }: { onAsk: (q: string) => void }) {
  // cmdk keeps the typed text in its own state: read it from the input when chosen.
  return (
    <Command.Item value="ask the agent" forceMount onSelect={() => {
      const q = (document.querySelector(".palette [cmdk-input]") as HTMLInputElement | null)?.value.trim();
      onAsk(q || "What can you help me with here?");
    }}>
      <Bot size={16} /> Ask the agent <span className="hint">types your words into the dock</span>
    </Command.Item>
  );
}
