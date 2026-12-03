// The two simple drawings of the Architecture section (architecture.md): the pipeline from sources to the graph and
// what is read from it, and where each part runs. Boxes and arrows in the app's own classes and tokens; a box a model
// works in carries the AI edge (components.css .ai-edge).
import type { ReactNode } from "react";
import { ArrowDown, ArrowRight, BookOpen, Bot, Boxes, Cloud, Database, FileText, FolderOpen, Globe, Layers, Mic, ScanSearch, Server, UserCheck } from "lucide-react";

function Box({ icon, title, lines, ai, wide }: { icon: ReactNode; title: string; lines: string[]; ai?: boolean; wide?: boolean }) {
  return (
    <div className={`arch-box${ai ? " ai-edge" : ""}${wide ? " wide" : ""}`}>
      <div className="arch-box-head">{icon}<b>{title}</b></div>
      {lines.map((l) => <span key={l}>{l}</span>)}
    </div>
  );
}

const Arrow = () => <span className="arch-arrow" aria-hidden="true"><ArrowRight size={18} strokeWidth={1.4} /></span>;
const icon = { size: 17, strokeWidth: 1.5 } as const;

function Pipeline() {
  return (
    <figure className="arch" aria-label="The pipeline: sources, readers, knowledge graph, review, then views, outputs and the agent; the knowledge model feeds the readers">
      <div className="arch-row">
        <Box icon={<FileText {...icon} />} title="Sources" lines={["Plans, schedules", "Sequences, submittal", "BMS point list"]} />
        <Arrow />
        <Box ai icon={<ScanSearch {...icon} />} title="Readers" lines={["Rules first", "A model for what is left"]} />
        <Arrow />
        <Box icon={<Boxes {...icon} />} title="Knowledge graph" lines={["Each fact: source,", "method, confidence, status"]} />
        <Arrow />
        <Box icon={<UserCheck {...icon} />} title="Review" lines={["Accept, fix, reject"]} />
        <Arrow />
        <div className="arch-stack">
          <Box icon={<Layers {...icon} />} title="Views" lines={["Twin, tree, graph"]} />
          <Box icon={<FolderOpen {...icon} />} title="Outputs" lines={["Point schedule, Niagara"]} />
          <Box ai icon={<Bot {...icon} />} title="Agent" lines={["Answers with sources"]} />
        </div>
      </div>
      <div className="arch-under">
        <span className="arch-up" aria-hidden="true"><ArrowDown size={18} strokeWidth={1.4} style={{ transform: "rotate(180deg)" }} /></span>
        <Box wide icon={<BookOpen {...icon} />} title="Knowledge model" lines={["Classes, relations, equipment templates and naming rules. The same for every project."]} />
      </div>
      <figcaption>The coloured edge marks where a model works. Everything else is rules, code or a person.</figcaption>
    </figure>
  );
}

function Stack() {
  return (
    <figure className="arch" aria-label="Where it runs: the browser, the server on Cloud Run, then the database, the file storage and the models on Vertex AI">
      <div className="arch-row">
        <Box icon={<Globe {...icon} />} title="Your browser" lines={["The app, the 3D views", "The agent's panel"]} />
        <Arrow />
        <Box icon={<Server {...icon} />} title="Server" lines={["Cloud Run", "Readers, knowledge model,", "the agent's tools"]} />
        <Arrow />
        <div className="arch-stack">
          <Box icon={<Database {...icon} />} title="Database" lines={["Cloud SQL: graph, decisions, call log"]} />
          <Box icon={<Cloud {...icon} />} title="Files" lines={["Cloud Storage: what you give, what it builds"]} />
          <Box ai icon={<Bot {...icon} />} title="Models" lines={["Vertex AI: Claude Opus 5.5, Gemini 4"]} />
        </div>
      </div>
      <div className="arch-under">
        <Box ai wide icon={<Mic {...icon} />} title="Voice" lines={["Your browser talks to Gemini Live directly, with a short-lived pass from the server."]} />
      </div>
    </figure>
  );
}

export function ArchDiagram({ kind }: { kind: "pipeline" | "stack" }) {
  return kind === "pipeline" ? <Pipeline /> : <Stack />;
}
