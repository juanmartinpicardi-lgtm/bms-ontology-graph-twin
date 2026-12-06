// The building's name at the left of its header row, which opens the Projects area: All projects, Add a building, the
// buildings still in the guided setup and the projects. One switcher for an opened project (ProjectLayout) and for a
// building in the setup (SetupBuilding, backlog item 26), so both headers start the same way.
import { NavLink, useNavigate } from "react-router";
import { useQuery } from "@tanstack/react-query";
import { ChevronDown } from "lucide-react";
import { get } from "../api/client";
import { AREAS, itemPath } from "../nav";
import { Popover } from "../ui";
import { useProjects } from "./Shell";
import { progress, type InProgress } from "../pages/setup/progress";

/** What is open: a project (`site/input`) or a building in the setup (its slug). */
export type Here = { project: string } | { setup: string };

export function BuildingSwitcher({ name, meta, here }: { name: string; meta?: string | null; here: Here }) {
  return (
    <Popover width={320} trigger={(_, toggle) => (
      <button className="proj-switch" onClick={toggle} title={meta ? `${meta}. Switch building` : "Switch building"}>
        <span className="ellipsis">{name}</span>
        <ChevronDown size={14} className="mute" />
      </button>
    )}>
      {(close) => <Buildings meta={meta} here={here} close={close} />}
    </Popover>
  );
}

// The menu's body, fetched when it opens (the setup's list is not needed on every project page).
function Buildings({ meta, here, close }: { meta?: string | null; here: Here; close: () => void }) {
  const nav = useNavigate();
  const { data: list } = useProjects();
  const { data: setup } = useQuery({ queryKey: ["setup"], queryFn: () => get<{ buildings: InProgress[] }>("/api/setup") });
  const projects = AREAS.find((a) => a.key === "projects")!;
  const building = "setup" in here ? here.setup : null;
  const project = "project" in here ? here.project : null;
  // a published building is listed with the projects; the setup lists only the ones still being built
  const inSetup = (setup?.buildings ?? []).filter((b) => !b.published);
  return (
    <>
      {meta && <div className="xs mute" style={{ padding: "6px 10px 8px" }}>{meta}</div>}
      {projects.items.map((it) => (
        <NavLink key={it.key} className="pop-item" to={itemPath("projects", it)} end onClick={close}><it.icon size={15} /> {it.title}</NavLink>
      ))}
      {inSetup.length > 0 && (
        <>
          <div className="pop-sep" />
          <div className="xs mute" style={{ padding: "4px 10px" }}>In the guided setup</div>
          {inSetup.map((b) => (
            <button key={b.slug} className={`pop-item${b.slug === building ? " on" : ""}`} onClick={() => { close(); nav(`/setup/${encodeURIComponent(b.slug)}`); }}>
              <div>{b.name}<small>{progress(b)}</small></div>
            </button>
          ))}
        </>
      )}
      <div className="pop-sep" />
      {(list?.projects ?? []).map((x) => (
        <button key={x.id} className={`pop-item${x.id === project ? " on" : ""}`} onClick={() => { close(); nav(`/p/${x.id}/twin`); }}>
          <div>
            {x.name}
            <small>{x.kind || x.input_label}</small>
          </div>
        </button>
      ))}
    </>
  );
}
