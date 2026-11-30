// Knowledge model explorer: the reusable model (Brick subset, BA extension, templates, name rules) measured against
// one mapped project, to show where it is weak. Read-only: the model is edited in knowledge_model/ (YAML/TTL,
// reviewed in git) and conventions in conventions/, then the mapper runs again (api/km.py, km_explorer.py).
import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { AlertTriangle, CheckCircle2, Search } from "lucide-react";
import { get } from "../../api/client";
import { useActiveProject } from "../../shell/Shell";
import { usePublishScreen } from "../../state";
import { ErrorNote, Loading, Spinner } from "../../ui";
import { Chips, Kpis, Table, cell } from "./Table";

type Summary = { classes: number; equipment: number; points: number; ba: number; templates: number; abbreviations: number; words: number;
  brick_version: string; relations: string[]; ba_relations: string[]; project: string | null; project_label: string | null;
  ground_truth: boolean; projects: { id: string; label: string }[]; accept: number; edit_in: string };
type Cls = Record<string, any> & { class: string; depth: number; kind: string; instances: number; "true points": number;
  "precision %": number | null; "recall %": number | null };
type Tpl = Record<string, any> & { template: string; class: string; description: string; instances: number;
  slots: Record<string, any>[]; "extra classes": { class: string; points: number }[]; relations: Record<string, any>[] };
type Explore = { project: string | null; ground_truth: boolean; classes: Cls[]; templates: Tpl[]; unknown: Record<string, any>[];
  relations: Record<string, any>[]; missing: Record<string, any>[] | null };
type Tab = "classes" | "templates" | "unknown" | "relations" | "missing" | "conventions";

const q = (o: Record<string, string | number | undefined | null>) =>
  Object.entries(o).filter(([, v]) => v !== undefined && v !== null && v !== "").map(([k, v]) => `${k}=${encodeURIComponent(String(v))}`).join("&");

export function KnowledgeModel() {
  const active = useActiveProject();
  const [project, setProject] = useState<string | null>(null);
  const [accept, setAccept] = useState<number | null>(null);
  const [tab, setTab] = useState<Tab>("classes");
  const sum = useQuery({ queryKey: ["km", project ?? active], queryFn: () => get<Summary>(`/api/km?${q({ project: project ?? active })}`) });
  const p = sum.data?.project ?? null;
  const a = accept ?? sum.data?.accept ?? 0.8;
  const ex = useQuery({ queryKey: ["km-explore", p, a], enabled: !!p, queryFn: () => get<Explore>(`/api/km/explore?${q({ project: p, accept: a })}`) });
  usePublishScreen({ page: "km", title: "Knowledge model", project: p });

  if (sum.error) return <div className="page"><ErrorNote error={sum.error} /></div>;
  if (sum.isLoading || !sum.data) return <Loading what="Reading the knowledge model" />;
  const s = sum.data;
  const d = ex.data;
  return (
    <div className="page fade-in">
      <div className="page-head">
        <div className="grow">
          <h1>Knowledge model</h1>
          <p>
            Shared by every project. Edit it in <code>{s.edit_in}</code> and run the mapper again; this page is read-only.
            {p ? <> Measured against <b>{s.project_label}</b>{s.ground_truth ? " with ground truth" : " (no ground truth)"}.</> : " No mapped projects yet, so only the model itself is shown."}
          </p>
        </div>
        <div className="row" style={{ gap: 8 }}>
          {s.projects.length > 1 && (
            <select className="input" value={p ?? ""} onChange={(e) => setProject(e.target.value)} title="The project the model is measured against">
              {s.projects.map((x) => <option key={x.id} value={x.id}>{x.label}</option>)}
            </select>
          )}
          <label className="small mute row" style={{ gap: 6 }} title="Count as low confidence below this">
            Low confidence &lt;
            <input className="input" type="number" min={0} max={1} step={0.05} value={a} style={{ width: 70 }}
              onChange={(e) => setAccept(Math.min(1, Math.max(0, Number(e.target.value))))} />
          </label>
        </div>
      </div>

      <div className="card pad" style={{ marginBottom: 16 }}>
        <Kpis items={[
          [s.classes, "Classes", "Brick subset + BA extension"], [`${s.equipment} / ${s.points}`, "Equipment / point classes"],
          [s.ba, "From the BA extension"], [s.templates, "Templates"], [`${s.abbreviations} / ${s.words}`, "Abbreviations / words"],
        ]} />
        <p className="xs mute" style={{ marginTop: 10 }}>
          Brick {s.brick_version} subset · relations: {s.relations.join(", ")} · BA relations: {s.ba_relations.join(", ")}
        </p>
      </div>

      {p && (
        <>
          <div style={{ marginBottom: 12 }}>
            <Chips value={tab} onChange={setTab} options={[
              ["classes", "Classes", d?.classes.length], ["templates", "Templates", d?.templates.length],
              ["unknown", "Unknown words", d?.unknown.length], ["relations", "Relations", d?.relations.length],
              ["missing", "Missing from the model", d?.missing?.length ?? undefined], ["conventions", "Conventions"],
            ]} />
          </div>
          {ex.error ? <ErrorNote error={ex.error} /> : tab === "conventions" ? <Conventions project={p} /> : !d ? <Loading what="Measuring the model on the project" /> : (
            <>
              {tab === "classes" && <Classes d={d} project={p} />}
              {tab === "templates" && <Templates d={d} />}
              {tab === "unknown" && (
                <div className="card pad">
                  {d.unknown.length === 0 ? <div className="note good"><CheckCircle2 size={15} /> Every word in the point names is known to the name rules.</div> : (
                    <>
                      <p className="small mute" style={{ marginBottom: 8 }}>
                        {d.unknown.length} words the name rules don't know, touching {d.unknown.reduce((n, r) => n + (r.points ?? 0), 0).toLocaleString()} point
                        mentions. Each one added to <code>knowledge_model/name_rules/abbreviations.yaml</code> can lift every point that uses it.
                      </p>
                      <Table rows={d.unknown} rowKey={(r) => r.token} max={300} />
                    </>
                  )}
                </div>
              )}
              {tab === "relations" && (
                <div className="card pad">
                  {d.relations.some((r) => r.links === 0 && r["expected by a template"]) && (
                    <div className="note warn" style={{ marginBottom: 10 }}><AlertTriangle size={15} />
                      {d.relations.filter((r) => r.links === 0 && r["expected by a template"]).length} relation(s) the templates expect were never found in this project.</div>
                  )}
                  <p className="small mute" style={{ marginBottom: 8 }}>Equipment-to-equipment relations in the graph, grouped by class (has point is left out).</p>
                  <Table rows={d.relations} />
                </div>
              )}
              {tab === "missing" && (
                <div className="card pad">
                  {d.missing === null ? <div className="note">Needs ground truth for this project.</div>
                    : d.missing.length === 0 ? <div className="note good"><CheckCircle2 size={15} /> Every ground-truth class in this project is in the model.</div> : (
                      <>
                        <p className="small mute" style={{ marginBottom: 8 }}>
                          {d.missing.length} ground-truth classes ({d.missing.reduce((n, r) => n + (r.points ?? 0), 0)} points) are not in the model, so the mapper can never get them exactly right.
                        </p>
                        <Table rows={d.missing} />
                      </>
                    )}
                </div>
              )}
            </>
          )}
        </>
      )}
    </div>
  );
}

function Classes({ d, project }: { d: Explore; project: string }) {
  const [kind, setKind] = useState("all");
  const [used, setUsed] = useState(false);
  const [weak, setWeak] = useState(false);
  const [find, setFind] = useState("");
  const [pick, setPick] = useState<string | null>(null);
  const view = useMemo(() => d.classes.filter((c) =>
    (kind === "all" || c.kind === kind) && (!used || c.instances > 0 || c["true points"] > 0) &&
    (!weak || (c["precision %"] ?? 100) < 80 || (c["recall %"] ?? 100) < 80) &&
    (!find || c.class.toLowerCase().includes(find.toLowerCase()))), [d, kind, used, weak, find]);
  return (
    <div style={{ display: "grid", gridTemplateColumns: "minmax(0, 1.6fr) minmax(0, 1fr)", gap: 16, alignItems: "start" }}>
      <div className="card">
        <div className="row wrap" style={{ gap: 10, padding: "10px 12px", borderBottom: "1px solid var(--line)" }}>
          <div className="input-icon" style={{ width: 200 }}><Search size={14} />
            <input className="input" value={find} onChange={(e) => setFind(e.target.value)} placeholder="Find a class" /></div>
          <select className="input" value={kind} onChange={(e) => setKind(e.target.value)}>
            {["all", "point", "equipment", "other"].map((k) => <option key={k} value={k}>{k === "all" ? "Every kind" : k}</option>)}
          </select>
          <label className="small row" style={{ gap: 6 }}><input type="checkbox" checked={used} onChange={(e) => setUsed(e.target.checked)} /> Only classes used here</label>
          <label className="small row" style={{ gap: 6 }} title={d.ground_truth ? "" : "Needs ground truth"}>
            <input type="checkbox" checked={weak} disabled={!d.ground_truth} onChange={(e) => setWeak(e.target.checked)} /> Only weak classes (under 80%)
          </label>
        </div>
        <p className="xs mute" style={{ padding: "8px 12px 0" }}>
          {view.length} of {d.classes.length} classes, indented under their parent. Precision: of points we gave this class, % right.
          Recall: of points that truly are this class, % found. Select a row for details.
        </p>
        <div style={{ maxHeight: 620, overflowY: "auto" }}>
          <Table rows={view} rowKey={(r) => r.class} onPick={(r) => setPick(r.class)} picked={pick} max={400} cols={[
            { key: "class", label: "Class", render: (r) => <span style={{ paddingLeft: r.depth * 12 }}>{r.class}</span> },
            { key: "kind", label: "Kind" }, { key: "defined in", label: "From" },
            { key: "instances", label: "Here", num: true }, { key: "low confidence", label: "Low conf.", num: true },
            { key: "human decided", label: "By people", num: true }, { key: "true points", label: "True", num: true },
            { key: "precision %", label: "Precision %", num: true }, { key: "recall %", label: "Recall %", num: true },
          ]} />
        </div>
      </div>
      <ClassDetail cls={pick} project={project} row={d.classes.find((c) => c.class === pick)} gt={d.ground_truth} />
    </div>
  );
}

function ClassDetail({ cls, project, row, gt }: { cls: string | null; project: string; row?: Cls; gt: boolean }) {
  const { data, error, isLoading } = useQuery({ queryKey: ["km-class", cls, project], enabled: !!cls,
    queryFn: () => get<Record<string, any>>(`/api/km/classes/${encodeURIComponent(cls!)}?${q({ project })}`) });
  if (!cls) return <div className="card pad small mute">Select a class.</div>;
  if (error) return <ErrorNote error={error} />;
  if (isLoading || !data) return <div className="card pad"><Spinner /></div>;
  return (
    <div className="card pad" style={{ display: "grid", gap: 10 }}>
      <div>
        <h3 style={{ fontSize: "var(--fs-md)", fontWeight: 500 }}>{cls}</h3>
        <div className="xs mute">{[...(data.ancestors ?? [])].reverse().join(" › ") || "(top of the model)"}</div>
      </div>
      {data.definition && <p className="small">{data.definition}</p>}
      <div className="xs mute"><code>{data.uri}</code> · {row?.["defined in"]} · group <i>{row?.group}</i></div>
      {data.children?.length > 0 && <div className="small"><b>Subclasses in the model:</b> {data.children.join(", ")}</div>}
      {row?.["used by templates"] && <div className="small"><b>Templates:</b> {row["used by templates"]}</div>}
      {data.examples?.length > 0 && <div className="small"><b>Example names here:</b> {data.examples.map((e: string) => <code key={e} style={{ marginRight: 6 }}>{e}</code>)}</div>}
      {gt && data.truly_this?.length > 0 && <div><div className="panel-title" style={{ marginBottom: 4 }}>Truly this class, but the mapper said</div>
        <Table rows={data.truly_this} cols={[{ key: "mapper_said", label: "Mapper said" }, { key: "points", label: "Points", num: true }]} /></div>}
      {gt && data.mapper_said_this?.length > 0 && <div><div className="panel-title" style={{ marginBottom: 4 }}>The mapper said this class, but truly</div>
        <Table rows={data.mapper_said_this} cols={[{ key: "true_class", label: "True class" }, { key: "points", label: "Points", num: true }]} /></div>}
    </div>
  );
}

function Templates({ d }: { d: Explore }) {
  const [pick, setPick] = useState<string>(d.templates[0]?.template ?? "");
  const t = d.templates.find((x) => x.template === pick) ?? d.templates[0];
  return (
    <div style={{ display: "grid", gap: 16 }}>
      <div className="card">
        <Table rows={d.templates} rowKey={(r) => r.template} onPick={(r) => setPick(r.template)} picked={t?.template} cols={[
          { key: "template", label: "Template" }, { key: "class", label: "Class" }, { key: "instances", label: "Here", num: true },
          { key: "missing a required point", label: "Missing a required point", num: true },
          { key: "fewer points than expected", label: "Fewer points", num: true }, { key: "more points than expected", label: "More points", num: true },
          { key: "expected points", label: "Expected points" },
        ]} />
      </div>
      {t && (
        <div className="card pad">
          <div style={{ marginBottom: 10 }}><b>{t.template}</b> → <code>{t.class}</code> <span className="small mute">· {t.description}</span></div>
          <div style={{ display: "grid", gridTemplateColumns: "minmax(0, 1.5fr) minmax(0, 1fr)", gap: 16 }}>
            <div>
              <div className="panel-title" style={{ marginBottom: 4 }}>Point slots: how often each is filled on the {t.instances} equipment of this type</div>
              <Table rows={t.slots} rowKey={(r) => r.role} cols={[
                { key: "role", label: "Slot" }, { key: "required", label: "Required" },
                { key: "filled %", label: "Filled", render: (r) => (
                  <div className="row" style={{ gap: 6 }}><div className="meter" style={{ width: 70 }}><i style={{ width: `${r["filled %"] ?? 0}%` }} /></div>
                    <span className="num xs">{cell(r["filled %"])}%</span></div>) },
                { key: "classes", label: "Classes" },
              ]} />
            </div>
            <div style={{ display: "grid", gap: 12, alignContent: "start" }}>
              <div>
                <div className="panel-title" style={{ marginBottom: 4 }}>Point classes that fit no slot</div>
                <Table rows={t["extra classes"]} empty="None." cols={[{ key: "class", label: "Class" }, { key: "points", label: "Points", num: true }]} />
              </div>
              <div>
                <div className="panel-title" style={{ marginBottom: 4 }}>Relations the template expects</div>
                <Table rows={t.relations} empty="None." />
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

function Conventions({ project }: { project: string }) {
  const [scopes, setScopes] = useState<string[] | null>(null);
  const { data, error, isLoading } = useQuery({ queryKey: ["km-conv", project, scopes],
    queryFn: () => get<{ available: string[]; configured: string[]; scopes: string[]; rows: Record<string, any>[]; problems: string[] }>(
      `/api/km/conventions?${q({ project })}${scopes === null ? "" : scopes.length ? scopes.map((s) => `&scopes=${encodeURIComponent(s)}`).join("") : "&scopes="}`) });
  if (error) return <ErrorNote error={error} />;
  if (isLoading || !data) return <Loading what="Reading the conventions" />;
  const on = scopes ?? data.scopes;
  const toggle = (s: string) => setScopes(on.includes(s) ? on.filter((x) => x !== s) : [...on, s]);
  return (
    <div className="card pad" style={{ display: "grid", gap: 10 }}>
      <div className="row wrap" style={{ gap: 6 }}>
        <span className="small mute">Layers on top of the knowledge model:</span>
        {data.available.map((s) => (
          <label key={s} className={`badge ${on.includes(s) ? "accent" : ""}`} style={{ cursor: "pointer" }}>
            <input type="checkbox" checked={on.includes(s)} onChange={() => toggle(s)} style={{ margin: 0 }} /> {s}
          </label>
        ))}
      </div>
      <p className="xs mute">
        {project} uses: knowledge model ← {data.configured.join(" ← ") || "(no conventions: blind)"} · layers apply contractor ← customer ← site.
        Edit files in <code>conventions/</code>, then run the mapper again.
      </p>
      {data.problems.length > 0 ? <div className="note bad">{data.problems.join("\n")}</div>
        : on.length === 0 ? <div className="note">No layers selected: the knowledge model alone.</div>
          : <Table rows={data.rows} />}
    </div>
  );
}
