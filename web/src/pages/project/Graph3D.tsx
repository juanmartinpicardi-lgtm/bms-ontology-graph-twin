// The knowledge graph in 3D (app/graph3d.html, unchanged). A click on a node tells the agent what is selected.
import { useState } from "react";
import { useNavigate } from "react-router";
import { ListTree } from "lucide-react";
import { pp } from "../../api/client";
import { useApp, usePublishScreen, type Ref } from "../../state";
import { ViewerFrame } from "../../ui";
import { useProjectId } from "./ProjectLayout";
import { SourceLink } from "../../viewers/Source";
import { Page } from "../../shell/PageLayout";

export function Graph3D() {
  const project = useProjectId();
  const { theme } = useApp();
  const nav = useNavigate();
  const [focus, setFocus] = useState<Ref | null>(null);
  usePublishScreen({ page: "Graph_3D", title: "Graph 3D", project, focus });
  return (
    <Page full>
      <div className="row" style={{ marginBottom: 10, minHeight: 28 }}>
        <span className="mute small grow">Drag to turn, scroll to zoom, click a node for its provenance. Colour by kind, class, confidence or method in the viewer's panel.</span>
        {focus && (
          <button className="btn sm" onClick={() => nav(`/p/${project}/tree?node=${encodeURIComponent(focus.id)}`)}>
            <ListTree size={14} /> {focus.label} in the tree
          </button>
        )}
        {focus && <SourceLink refId={focus.id} label="Where it was read" />}
      </div>
      <ViewerFrame
        src={`${pp(project)}/views/graph?theme=${theme}`}
        title="Graph 3D"
        onEvent={(v) => {
          if (v?.name === "select" && ["equipment", "point", "location"].includes(v.kind)) setFocus({ kind: v.kind, id: v.id, label: v.label || v.id });
        }}
      />
    </Page>
  );
}
