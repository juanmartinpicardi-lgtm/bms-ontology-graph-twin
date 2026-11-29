// The digital twin: how complete the graph is, then the building in 3D (app/digital_twin.html, unchanged).
import { useState } from "react";
import { pp } from "../../api/client";
import { useApp, usePublishScreen, type Ref } from "../../state";
import { ViewerFrame } from "../../ui";
import { useProject, useProjectId } from "./ProjectLayout";

const TONE: Record<string, string> = { good: "var(--good)", warn: "var(--warn)", bad: "var(--bad)" };

export function Twin() {
  const project = useProjectId();
  const { data: p } = useProject();
  const { theme } = useApp();
  const [picked, setPicked] = useState<{ floor?: Ref | null; focus?: Ref | null }>({});
  usePublishScreen({ page: "digital-twin", title: "Digital twin", project, ...picked });
  return (
    <div className="page full">
      {p?.completeness && (
        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(170px, 1fr))", gap: 10, marginBottom: 14 }}>
          {p.completeness.map((c) => (
            <div key={c.key} className="card" style={{ padding: "10px 12px" }} title={c.sub}>
              <div className="small mute ellipsis">{c.title}</div>
              <div style={{ fontSize: 18, fontWeight: 600, color: TONE[c.tone] }} className="num">{Math.round(c.share * 100)}%</div>
              <div className="xs mute ellipsis">{c.sub}</div>
              <div className="meter" style={{ marginTop: 7 }}><i style={{ width: `${c.share * 100}%`, background: TONE[c.tone] }} /></div>
            </div>
          ))}
        </div>
      )}
      <ViewerFrame
        src={`${pp(project)}/views/twin?theme=${theme}`}
        title="Digital twin"
        onEvent={(v) => {
          if (v?.name !== "context") return;
          setPicked({
            floor: v.floor ? { kind: "floor", id: v.floor.id, label: v.floor.label } : null,
            focus: v.sel ? { kind: "equipment", id: v.sel.id, label: v.sel.label } : null,
          });
        }}
      />
    </div>
  );
}
