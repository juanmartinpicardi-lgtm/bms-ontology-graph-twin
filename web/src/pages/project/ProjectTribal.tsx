// Tribal knowledge of one project: what people know about this building that no document or export says, and the
// rules that teach the reader this job's names. Notes are context; conventions and setup rules change the mapping.
// A short scripted interview files a site person's answers as notes (and naming rules as proposals, which change
// nothing until a person approves them under Shared knowledge › Tribal knowledge). api/tribal.py.
import { useState } from "react";
import { Link } from "react-router";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Mic, Save, StickyNote } from "lucide-react";
import { get, pp, send } from "../../api/client";
import { useApp, usePublishScreen } from "../../state";
import { Empty, ErrorNote, Loading, Spinner, fmtWhen } from "../../ui";
import { Kpis, Table } from "../shared/Table";
import { useProjectId } from "./ProjectLayout";

type Note = { id: number; topic: string; body: string; author: string; source: string; updated_at: string; target_label: string | null };
type Data = { project: string; label: string; notes: Note[]; notes_closed: number; topics: [string, number][];
  conventions: Record<string, any>[]; scopes: string[]; taught: { kind: string; says: string; by: string | null }[];
  human_decisions: number; proposals: { id: string; says: string; fixes: number; would_change: number }[];
  questions: { id: string; topic: string; text: string }[] };
type Filed = { interview: string; notes: number; proposals: string[]; unread: { answer: string; why: string }[] };

export function ProjectTribal() {
  const project = useProjectId();
  usePublishScreen({ page: "project-tribal", title: "Tribal knowledge", project });
  const { data, error, isLoading } = useQuery({ queryKey: ["project-tribal", project], queryFn: () => get<Data>(`${pp(project)}/tribal`) });
  if (error) return <div className="page"><ErrorNote error={error} /></div>;
  if (isLoading || !data) return <Loading what="Reading this building's tribal knowledge" />;
  const taught = data.taught.length;
  return (
    <div className="page fade-in">
      <div className="page-head">
        <div className="grow">
          <h2 style={{ fontSize: 18 }}>Tribal knowledge</h2>
          <p>What engineers, operators and contractors know about this building that no document says. Notes travel with the graph as
            context; conventions and rules change how the names are read.</p>
        </div>
      </div>
      <div className="card pad" style={{ marginBottom: 16 }}>
        <Kpis items={[
          [data.notes.length, `Notes${data.notes_closed ? ` (${data.notes_closed} resolved or superseded)` : ""}`],
          [data.conventions.length, "Conventions in force"], [taught, "Setup rules"],
          [data.human_decisions.toLocaleString(), `Review decisions${data.proposals.length ? ` · ${data.proposals.length} proposed convention${data.proposals.length === 1 ? "" : "s"}` : ""}`,
            "Every correction a person saved is knowledge about one point; the same fix made twice becomes a proposed convention (Shared knowledge › Tribal knowledge)."],
        ]} />
      </div>

      <div style={{ display: "grid", gridTemplateColumns: "minmax(0, 1.4fr) minmax(0, 1fr)", gap: 16, alignItems: "start" }}>
        <div className="card">
          <div className="card-head"><h3 className="grow">Notes</h3>
            {data.topics.length > 0 && <span className="xs mute">{data.topics.map(([t, n]) => `${t} ${n}`).join(" · ")}</span>}</div>
          <div style={{ padding: 12, display: "grid", gap: 8 }}>
            {data.notes.length === 0 ? (
              <Empty icon={<StickyNote size={22} />} title="No notes yet">Add them on the Tree page (select equipment or a point), in the guided
                setup's last step, or with the interview below.</Empty>
            ) : data.notes.map((n) => (
              <div key={n.id} className="card pad" style={{ padding: "10px 12px" }}>
                <div className="small"><b>{n.target_label || "The whole building"}</b> <span className="mute">· {n.topic}</span></div>
                <p className="small" style={{ whiteSpace: "pre-wrap", margin: "4px 0" }}>{n.body}</p>
                <div className="xs mute">{n.author} · {n.source} · {fmtWhen(n.updated_at)}</div>
              </div>
            ))}
          </div>
        </div>
        <div className="card">
          <div className="card-head"><h3 className="grow">Rules for this building</h3></div>
          <div style={{ padding: "10px 16px 16px", display: "grid", gap: 12 }}>
            {data.proposals.length > 0 && (
              <div>
                <div className="panel-title" style={{ marginBottom: 4 }}>Proposed from review fixes, waiting for approval ({data.proposals.length})</div>
                <Table rows={data.proposals} rowKey={(r) => r.id} cols={[{ key: "says", label: "Says" }, { key: "fixes", label: "Fixes", num: true },
                  { key: "would_change", label: "Would change", num: true }]} />
                <Link className="link xs" to="/tribal">Approve or reject them</Link>
              </div>
            )}
            {data.conventions.length > 0 && (
              <div>
                <div className="panel-title" style={{ marginBottom: 4 }}>Conventions</div>
                <p className="xs mute" style={{ marginBottom: 4 }}>conventions/ and learned conventions in knowledge/skills/, layered knowledge model ← {data.scopes.join(" ← ")}</p>
                <Table rows={data.conventions} />
              </div>
            )}
            {taught > 0 && (
              <div>
                <div className="panel-title" style={{ marginBottom: 4 }}>Taught in the guided setup</div>
                <Table rows={data.taught} />
              </div>
            )}
            {data.conventions.length === 0 && taught === 0 && <p className="small mute">No rules of its own: this building is read with the shared knowledge model alone.</p>}
            <Link className="link small" to="/tribal">Shared tribal knowledge, above all projects</Link>
          </div>
        </div>
      </div>

      <InterviewCard project={project} questions={data.questions} />
    </div>
  );
}

function InterviewCard({ project, questions }: { project: string; questions: Data["questions"] }) {
  const qc = useQueryClient();
  const { toast } = useApp();
  const [person, setPerson] = useState("");
  const [answers, setAnswers] = useState<Record<string, string>>({});
  const [last, setLast] = useState<Filed | null>(null);
  const file = useMutation({
    mutationFn: () => send<Filed>("POST", `${pp(project)}/tribal/interview`, { person, answers }),
    onSuccess: (r) => {
      setLast(r); setAnswers({}); setPerson("");
      qc.invalidateQueries({ queryKey: ["project-tribal", project] });
      qc.invalidateQueries({ queryKey: ["tribal"] });
      toast(`${r.notes} note${r.notes === 1 ? "" : "s"} filed, ${r.proposals.length} convention${r.proposals.length === 1 ? "" : "s"} proposed.`);
    },
    onError: (e) => toast(`Not filed: ${(e as Error).message}`),
  });
  const any = Object.values(answers).some((a) => a.trim());
  return (
    <div className="card" style={{ marginTop: 16 }}>
      <div className="card-head"><Mic size={16} strokeWidth={1.6} /><h3 className="grow">Interview a site person</h3></div>
      <div style={{ padding: "10px 16px 16px", display: "grid", gap: 10 }}>
        <p className="small mute">A short scripted interview (the voice agent asks the same questions). Every answer becomes a note; answers that
          state a naming rule in the shape asked for become proposed conventions, which change nothing until a person approves them.</p>
        <label className="field">Who is answering
          <input className="input" value={person} onChange={(e) => setPerson(e.target.value)} placeholder="Name and role, e.g. Sam, facilities lead" />
        </label>
        {questions.map((q) => (
          <label key={q.id} className="field">{q.text}
            <textarea className="input" rows={2} value={answers[q.id] ?? ""} onChange={(e) => setAnswers({ ...answers, [q.id]: e.target.value })} style={{ height: "auto", padding: 8 }} />
          </label>
        ))}
        <div className="row" style={{ gap: 8 }}>
          <button className="btn primary sm" disabled={file.isPending || !person.trim() || !any} onClick={() => file.mutate()}>
            {file.isPending ? <Spinner size={14} /> : <Save size={14} />} File the answers
          </button>
          {!person.trim() && <span className="xs mute">Say who is answering.</span>}
        </div>
        {last && last.unread.length > 0 && (
          <div className="note">{last.unread.map((u, i) => <div key={i}>Kept as a note only: “{u.answer}” ({u.why})</div>)}</div>
        )}
      </div>
    </div>
  );
}
