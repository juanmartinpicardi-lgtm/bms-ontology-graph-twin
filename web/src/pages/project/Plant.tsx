// Plant view: the project's water plant built from the graph's feeds edges, then the air side it serves, every point
// pinned (app/plant3d.html in Viewer3D). A click on a unit, a terminal or a point says what is selected; units and
// terminals open on the Equipments page.
import { useState } from "react";
import { useNavigate, useSearchParams } from "react-router";
import { useQuery } from "@tanstack/react-query";
import { ArrowRight, Factory } from "lucide-react";
import { get, pp } from "../../api/client";
import { useApp, usePublishScreen, type Ref } from "../../state";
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
  const plants = data?.plants ?? [];
  const current = plants.find((p) => p.id === params.get("system")) ?? plants[0];
  usePublishScreen({ page: "Plant_view", title: "Plant view", project, focus: picked ?? (current ? { kind: "equipment", id: current.id, label: current.label } : null) });

  if (error) return <Page><ErrorNote error={error} /></Page>;
  if (isLoading) return <Loading what="Finding the plants in the graph" shape="viewer" />;
  if (!current) return (
    <Empty icon={<Factory size={28} />} title="No plant in this project yet">
      A plant view needs a system node (a chilled or hot water plant) with chillers, boilers or pumps under it.
    </Empty>
  );
  const openEquipment = (id: string) => nav(`/p/${project}/equipment?equip=${encodeURIComponent(id)}`);
  return (
    <Page full>
      <div className="row" style={{ marginBottom: 10, minHeight: 30, gap: 10 }}>
        {plants.length > 1 ? (
          <div className="seg">
            {plants.map((p) => (
              <button key={p.id} className={p.id === current.id ? "on" : ""} onClick={() => setParams({ system: p.id }, { replace: true })}>{p.label}</button>
            ))}
          </div>
        ) : <b>{current.label}</b>}
        <span className="badge">{MEDIUM[current.medium] ?? current.medium}</span>
        <span className="mute small grow">Units placed from the graph's feeds edges, pipes routed between their ports, the air side to every terminal. Values are simulated.</span>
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
    </Page>
  );
}
