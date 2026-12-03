// Plant view: the project's water plant built from the graph's feeds edges, then the air side it serves, every point
// pinned (app/plant3d.html in Viewer3D). A click on a unit, a terminal or a point says what is selected; units and
// terminals open on the Equipments page.
// Left, as on Equipment: every plant, by what it carries and its name. ↑/↓ or J/K move through the list; the address
// is a deep link.
import { useEffect, useMemo, useRef, useState } from "react";
import { useNavigate, useSearchParams } from "react-router";
import { useQuery } from "@tanstack/react-query";
import { ArrowRight, ChevronLeft, ChevronRight, Factory, Search } from "lucide-react";
import { get, pp } from "../../api/client";
import { useApp, useKeys, usePublishScreen, type Ref } from "../../state";
import { Empty, ErrorNote, Loading } from "../../ui";
import { PLANT_VIEWS, Viewer3D } from "../../viewer3d/Viewer3D";
import { useProjectId } from "./ProjectLayout";
import { Page } from "../../shell/PageLayout";

type PlantSys = { id: string; label: string; medium: string; units: number };
const MEDIUM: Record<string, string> = { chilled_water: "Chilled water", hot_water: "Hot water", condenser_water: "Condenser water", water: "Water" };

export function Plant() {
  const project = useProjectId();
  const { theme } = useApp();
  const nav = useNavigate();
  const [params, setParams] = useSearchParams();
  const { data, error, isLoading } = useQuery({ queryKey: ["plant3d", project], queryFn: () => get<{ plants: PlantSys[] }>(`${pp(project)}/plant3d`) });
  const [picked, setPicked] = useState<Ref | null>(null);
  const [medium, setMedium] = useState("all");
  const [q, setQ] = useState("");
  const plants = data?.plants ?? [];
  const mediums = useMemo(() => {
    const n = new Map<string, number>();
    plants.forEach((p) => n.set(p.medium, (n.get(p.medium) ?? 0) + 1));
    return [...n];
  }, [plants]);
  const list = useMemo(() => {
    const s = q.trim().toLowerCase();
    if (s) return plants.filter((p) => p.label.toLowerCase().includes(s) || (MEDIUM[p.medium] ?? p.medium).toLowerCase().includes(s));
    return plants.filter((p) => medium === "all" || p.medium === medium);
  }, [plants, medium, q]);
  const current = plants.find((p) => p.id === params.get("system")) ?? list[0] ?? plants[0];
  const go = (id: string) => { setPicked(null); setParams({ system: id }, { replace: true }); };
  const step = (d: number) => {
    if (!current || !list.length) return;
    const i = list.findIndex((p) => p.id === current.id);
    go(list[(i + d + list.length) % list.length].id);
  };
  useKeys({ arrowdown: () => step(1), arrowup: () => step(-1), j: () => step(1), k: () => step(-1) }, [list, current?.id]);
  usePublishScreen({ page: "Plant_view", title: "Plant view", project, focus: picked ?? (current ? { kind: "equipment", id: current.id, label: current.label } : null) });
  const listRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    listRef.current?.querySelector(".eq-row.on")?.scrollIntoView({ block: "nearest" });
  }, [current?.id]);

  if (error) return <Page><ErrorNote error={error} /></Page>;
  if (isLoading) return <Loading what="Finding the plants in the graph" shape="viewer" />;
  if (!current) return (
    <Empty icon={<Factory size={28} />} title="No plant in this project yet">
      A plant view needs a system node (a chilled or hot water plant) with chillers, boilers or pumps under it.
    </Empty>
  );
  const openEquipment = (id: string) => nav(`/p/${project}/equipment?equip=${encodeURIComponent(id)}`);
  const idx = list.findIndex((p) => p.id === current.id);
  return (
    <Page full style={{ flexDirection: "row", gap: 14 }}>
      <div className="card" style={{ width: 290, flex: "none", display: "flex", flexDirection: "column", minHeight: 0 }}>
        <div style={{ padding: 12, borderBottom: "1px solid var(--line)" }} className="col">
          <div className="input-icon">
            <Search size={14} />
            <input className="input" placeholder="Find a plant by name, or what it carries…" value={q} onChange={(e) => setQ(e.target.value)} />
          </div>
          {mediums.length > 1 && (
            <div className="row wrap" style={{ gap: 4 }}>
              <button className={`chip${medium === "all" ? " on" : ""}`} onClick={() => setMedium("all")}>All <span className="n">{plants.length}</span></button>
              {mediums.map(([m, n]) => (
                <button key={m} className={`chip${medium === m ? " on" : ""}`} onClick={() => setMedium(m)}>{MEDIUM[m] ?? m} <span className="n">{n}</span></button>
              ))}
            </div>
          )}
        </div>
        <div ref={listRef} style={{ overflowY: "auto", flex: 1, padding: 6 }} role="listbox" aria-label="Plants">
          {list.map((p) => (
            <button key={p.id} role="option" aria-selected={p.id === current.id} className={`eq-row${p.id === current.id ? " on" : ""}`} onClick={() => go(p.id)}>
              <div className="ellipsis">{p.label}</div>
              <div className="xs mute ellipsis">{MEDIUM[p.medium] ?? p.medium} · {p.units} {p.units === 1 ? "unit" : "units"}</div>
            </button>
          ))}
          {!list.length && <div className="mute small" style={{ padding: 12 }}>No plant matches.</div>}
        </div>
        <div className="xs mute" style={{ padding: "8px 12px", borderTop: "1px solid var(--line)" }}>
          Units placed from the graph's feeds edges, pipes routed between their ports, the air side to every terminal. Values are simulated.
        </div>
      </div>

      <div style={{ flex: 1, minWidth: 0, display: "flex", flexDirection: "column", gap: 10 }}>
        <div className="row wrap" style={{ minHeight: 32, rowGap: 6 }}>
          <button className="btn icon sm" onClick={() => step(-1)} title="Previous (↑ or K)" aria-label="Previous (↑ or K)"><ChevronLeft size={15} /></button>
          <button className="btn icon sm" onClick={() => step(1)} title="Next (↓ or J)" aria-label="Next (↓ or J)"><ChevronRight size={15} /></button>
          <b>{current.label}</b>
          <span className="mute small nowrap">{idx >= 0 ? `${idx + 1} of ${list.length}` : "not in the filtered list"}</span>
          <span className="badge">{MEDIUM[current.medium] ?? current.medium}</span>
          <span className="grow" />
          {picked && picked.kind === "equipment" && (
            <button className="btn sm" onClick={() => openEquipment(picked.id)}>{picked.label} in Equipment <ArrowRight size={14} /></button>
          )}
        </div>
        <Viewer3D
          key={current.id}
          src={`${pp(project)}/plant3d/page?system=${encodeURIComponent(current.id)}&theme=${theme}`}
          title="Plant view"
          project={project}
          views={PLANT_VIEWS}
          variant="plant"
          scenarioQuery={`system=${encodeURIComponent(current.id)}`}
          onOpenEquipment={openEquipment}
          onSelect={(e) => {
            if (e.unit) setPicked({ kind: "equipment", id: e.unit.id, label: e.unit.label });
            else if (e.terminal) setPicked({ kind: "equipment", id: e.terminal.id, label: e.terminal.label });
            else if (e.point) setPicked({ kind: "point", id: e.point.id, label: e.point.label || e.point.id });
          }}
        />
      </div>
    </Page>
  );
}
