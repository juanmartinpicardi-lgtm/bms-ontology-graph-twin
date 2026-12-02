// Graphics (moved from Streamlit, app/views/graphics.py): the graphics the graph and the equipment templates make, and
// how well they cover the project.
//   Coverage   per equipment type: units with a 3D model, points bound to template anchors, binding QA, and the classes
//              of points that land on no anchor. Open a type to see its units, each with its provenance.
//   Floors     each level's plan with its units in their rooms (only for projects built from drawings).
//   Systems    the water side and the air side, drawn from the graph's feeds links. Click a unit to see where it came
//              from; every feeds link drawn is listed with its provenance.
// Values on the drawings are simulated, and the page says so.
import { useMemo, useState, type MouseEvent } from "react";
import { useNavigate, useSearchParams } from "react-router";
import { useQuery } from "@tanstack/react-query";
import { ChevronDown, ChevronRight, CircleAlert, Gauge, Info, Maximize2, Minimize2 } from "lucide-react";
import { get, pp } from "../../api/client";
import { useApp, usePublishScreen } from "../../state";
import { Empty, ErrorNote, Loading } from "../../ui";
import { useProjectId } from "./ProjectLayout";
import { SourceLink, hasDoc } from "../../viewers/Source";
import { ProvBadges, ProvLine, type ProvLike } from "./Prov";
import { Page } from "../../shell/PageLayout";

type Unit = {
  id: string; label: string; class: string; template: string | null; points: number; bound: number; status: string;
  has_3d: boolean; system: boolean; qa: Qa | null; unplaced: { id: string; label: string; class: string }[]; prov: ProvLike | null;
};
type Qa = { status: string; checks: { rule: string; ok: boolean; level: string; detail: string }[] };
type TypeRow = {
  class: string; count: number; templates: string[]; has_graphic: boolean; needs_graphic: boolean; points: number; bound: number;
  qa: Record<string, number>; unplaced_classes: [string, number][]; units: Unit[];
};
type Coverage = {
  totals: { types_needing: number; types_with_graphic: number; points: number; bound: number; units_qa: number; units_pass: number };
  types: TypeRow[];
  orphans: { id: string; label: string; class: string; prov: ProvLike | null }[];
  levels: { id: string; name: string }[];
  floors_why: string | null;
};
type Placed = { id: string; label: string; prov: ProvLike | null };
type Drawing = {
  kind: string; title: string; svg: string; qa: Qa; placed: Placed[]; unplaced: Placed[];
  links: { src: string; dst: string; rel: string; src_label: string; dst_label: string; prov: ProvLike }[];
};

const TABS = [["coverage", "Coverage"], ["floors", "Floors"], ["systems", "Systems"]] as const;
const QA_TONE: Record<string, string> = { pass: "good", warn: "warn", fail: "bad" };

export function Graphics() {
  const project = useProjectId();
  const [params, setParams] = useSearchParams();
  const tab = (params.get("tab") as (typeof TABS)[number][0]) ?? "coverage";
  const set = (k: string, v: string) => setParams((p) => { p.set(k, v); return p; }, { replace: true });
  const { data, error, isLoading } = useQuery({ queryKey: ["graphics", project], queryFn: () => get<Coverage>(`${pp(project)}/graphics`) });
  usePublishScreen({ page: "graphics", title: "Graphics", project, view: { tab } });

  if (error) return <Page><ErrorNote error={error} /></Page>;
  if (isLoading || !data) return <Loading what="Rendering every equipment graphic" />;
  if (!data.types.length) return <Empty icon={<Gauge size={28} />} title="This project has no equipment yet" />;
  return (
    <Page>
      <div className="row" style={{ marginBottom: 14, gap: 12 }}>
        <div className="seg">
          {TABS.map(([k, t]) => <button key={k} className={tab === k ? "on" : ""} onClick={() => set("tab", k)}>{t}</button>)}
        </div>
        <span className="grow" />
        <span className="mute small">Values on the graphics are simulated, not read from the building.</span>
      </div>
      {tab === "coverage" && <CoverageTab data={data} />}
      {tab === "floors" && (data.levels.length
        ? <DrawingCard project={project} kind="floor" choices={data.levels.map((l) => [l.id, l.name])} param="level" params={params} set={set} />
        : <div className="note"><Info size={15} /><div>{data.floors_why}</div></div>)}
      {tab === "systems" && (
        <>
          <div className="card pad" style={{ marginBottom: 14 }}>
            <p className="small" style={{ margin: 0 }}>
              <b>What it is.</b> One drawing of a whole building system, made from the graph's <i>feeds</i> links: the <b>water side</b> (the plant and the coils it supplies) and the <b>air side</b> (each air handler and the VAV boxes it supplies).{" "}
              <b>Why it is needed.</b> Operators find problems by following the flow: a warm room, its VAV box, the air handler, the chilled-water plant. A unit in the <i>not connected</i> strip has a missing feeds link.
            </p>
          </div>
          <DrawingCard project={project} kind="system" choices={[["water", "Water side"], ["air", "Air side"]]} param="sys" params={params} set={set} />
        </>
      )}
    </Page>
  );
}

function CoverageTab({ data }: { data: Coverage }) {
  const [open, setOpen] = useState<string | null>(null);
  const t = data.totals;
  return (
    <div className="col" style={{ gap: 14 }}>
      <div className="card pad">
        <div className="kpis">
          <div className="kpi" title="A plant system counts when its points are on the water-side system graphic. Types with no template and no points need none.">
            <b>{t.types_with_graphic} of {t.types_needing}</b><span>Types with a 3D model</span>
          </div>
          <div className="kpi"><b>{t.bound.toLocaleString()} of {t.points.toLocaleString()}</b><span>Points on their anchor ({Math.round((100 * t.bound) / Math.max(1, t.points))}%)</span></div>
          <div className="kpi"><b>{t.units_pass} of {t.units_qa}</b><span>Units passing binding QA</span></div>
        </div>
      </div>
      <section className="card">
        <div className="card-head"><h3>Coverage per equipment type</h3><span className="mute small">{data.types.length} types · open one to see its units and where they came from</span></div>
        <table className="plain">
          <thead>
            <tr><th style={{ width: 24 }} /><th>Type</th><th className="num">Units</th><th>Template</th><th>3D model</th><th className="num">Points bound</th><th>QA</th><th>On no anchor</th></tr>
          </thead>
          <tbody>
            {data.types.map((ty) => (
              <TypeRows key={ty.class} ty={ty} open={open === ty.class} toggle={() => setOpen(open === ty.class ? null : ty.class)} />
            ))}
          </tbody>
        </table>
      </section>
      {data.orphans.length > 0 && (
        <div className="note warn">
          <CircleAlert size={15} />
          <div>{data.orphans.length} points are on no equipment in the graph (no hasPoint), so on no graphic: {data.orphans.slice(0, 30).map((o) => o.label).join(", ")}{data.orphans.length > 30 ? " …" : ""}</div>
        </div>
      )}
    </div>
  );
}

function TypeRows({ ty, open, toggle }: { ty: TypeRow; open: boolean; toggle: () => void }) {
  const nav = useNavigate();
  const project = useProjectId();
  return (
    <>
      <tr data-voice-row onClick={toggle} style={{ cursor: "pointer" }}>
        <td>{open ? <ChevronDown size={14} /> : <ChevronRight size={14} />}</td>
        <td><b style={{ fontWeight: 500 }}>{ty.class}</b></td>
        <td className="num">{ty.count}</td>
        <td className="mute">{ty.templates.join(", ") || "–"}</td>
        <td>{ty.has_graphic ? <span className="badge good">yes</span> : ty.needs_graphic ? <span className="badge bad">no</span> : <span className="badge">not needed</span>}</td>
        <td className="num">{ty.bound} / {ty.points}</td>
        <td><span className="row wrap" style={{ gap: 4 }}>{Object.entries(ty.qa).sort().map(([k, v]) => <span key={k} className={`badge ${QA_TONE[k] ?? ""}`}>{k} {v}</span>)}</span></td>
        <td className="small mute">{ty.unplaced_classes.map(([c, n]) => `${c} ×${n}`).join(", ")}</td>
      </tr>
      {open && (
        <tr>
          <td />
          <td colSpan={7} style={{ padding: 0 }}>
            <table className="plain">
              <thead><tr><th>Unit</th><th>Provenance</th><th className="num">Bound</th><th>QA</th><th>Points on no anchor</th><th /></tr></thead>
              <tbody>
                {ty.units.map((u) => (
                  <tr key={u.id}>
                    <td style={{ minWidth: 160 }}>{u.label}<ProvLine prov={u.prov} /></td>
                    <td><ProvBadges prov={u.prov} /></td>
                    <td className="num">{u.bound} / {u.points}</td>
                    <td title={u.qa?.checks.map((c) => `${c.rule}: ${c.detail}`).join("\n")}><span className={`badge ${QA_TONE[u.status] ?? ""}`}>{u.status}</span></td>
                    <td className="small mute">{u.unplaced.map((p) => `${p.label} (${p.class || "no class"})`).join(", ") || "–"}</td>
                    <td style={{ textAlign: "right", whiteSpace: "nowrap" }}>
                      {u.has_3d && <button className="btn ghost sm" onClick={() => nav(`/p/${project}/equipment?equip=${encodeURIComponent(u.id)}`)}>3D</button>}
                      <button className="btn ghost sm" onClick={() => nav(`/p/${project}/tree?node=${encodeURIComponent(u.id)}`)}>Tree</button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </td>
        </tr>
      )}
    </>
  );
}

function DrawingCard({ project, kind, choices, param, params, set }: {
  project: string; kind: "floor" | "system"; choices: [string, string][]; param: string;
  params: URLSearchParams; set: (k: string, v: string) => void;
}) {
  const { theme } = useApp();
  const nav = useNavigate();
  const pick = choices.some(([k]) => k === params.get(param)) ? params.get(param)! : choices[0][0];
  const url = kind === "floor" ? `${pp(project)}/graphics/drawing?kind=floor&level=${encodeURIComponent(pick)}&theme=${theme}` : `${pp(project)}/graphics/drawing?kind=${pick}&theme=${theme}`;
  const { data, error, isLoading } = useQuery({ queryKey: ["graphics-drawing", project, kind, pick, theme], queryFn: () => get<Drawing>(url) });
  const [sel, setSel] = useState<string | null>(null);
  const [showLinks, setShowLinks] = useState(false);
  // the drawing fits its box (width and the window's height) by default, at any window size and with the agent open;
  // "Actual size" shows it at its drawn size, scrolling, for the small print
  const [actual, setActual] = useState(false);
  const byId = useMemo(() => new Map([...(data?.placed ?? []), ...(data?.unplaced ?? [])].map((p) => [p.id, p])), [data]);
  const picked = sel ? byId.get(sel) : null;
  const click = (e: MouseEvent) => {
    let el = e.target as Element | null;
    while (el && el !== e.currentTarget) {
      const ref = el.getAttribute("data-ref");
      if (ref && byId.has(ref)) { setSel(ref); return; }
      el = el.parentElement;
    }
  };
  return (
    <div className="col" style={{ gap: 14 }}>
      <div className="row wrap" style={{ gap: 6 }}>
        {choices.map(([k, t]) => <button key={k} className={`chip${k === pick ? " on" : ""}`} onClick={() => { setSel(null); set(param, k); }}>{t}</button>)}
        {kind === "floor" && <><span className="grow" /><SourceLink refId={`floor:${pick}`} label="The plan sheet" title="Open the floor plan this level was read from" /></>}
      </div>
      {error && <ErrorNote error={error} />}
      {(isLoading || !data) && !error && <Loading what="Drawing it from the graph" />}
      {data && (
        <div className="drawing-row">
          <section className="card grow" style={{ minWidth: 0 }}>
            <div className="card-head">
              <h3>{data.title}</h3>
              <span className={`badge ${QA_TONE[data.qa.status] ?? ""}`} title={data.qa.checks.map((c) => `${c.rule}: ${c.detail}`).join("\n")}>QA {data.qa.status}</span>
              <span className="mute xs ellipsis grow">{data.qa.checks.map((c) => `${c.rule}: ${c.detail}`).join(" · ")}</span>
              <button className="btn ghost sm" onClick={() => setActual(!actual)} title={actual ? "Fit the whole drawing in its box" : "Show the drawing at its drawn size, scrolling"}>
                {actual ? <><Minimize2 size={14} /> Fit</> : <><Maximize2 size={14} /> Actual size</>}
              </button>
            </div>
            <div className={`drawing${actual ? " actual" : ""}`} data-voice-via="press: each unit in the drawing by its tag (the scan lists them)" onClick={click} dangerouslySetInnerHTML={{ __html: data.svg }} />
          </section>
          <aside className="card pad drawing-side">
            {picked ? (
              <div className="col" style={{ gap: 8 }}>
                <div className="panel-title">Selected unit</div>
                <b style={{ fontWeight: 500 }}>{picked.label}</b>
                <ProvBadges prov={picked.prov} />
                <ProvLine prov={picked.prov} />
                <div className="row" style={{ gap: 6 }}>
                  <button className="btn sm" onClick={() => nav(`/p/${project}/tree?node=${encodeURIComponent(picked.id)}`)}>Open in the tree</button>
                  {hasDoc(picked.prov?.source_file) && <SourceLink refId={picked.id} label="Where it was read" />}
                </div>
              </div>
            ) : (
              <div className="small mute">Click a unit on the drawing to see where it came from: source, method, confidence and review status.</div>
            )}
            <div className="divider" style={{ margin: "14px 0" }} />
            <dl className="kv">
              <dt>Units drawn</dt><dd>{data.placed.length}</dd>
              <dt>Not placed</dt><dd>{data.unplaced.length ? data.unplaced.map((u) => u.label).join(", ") : "none"}</dd>
              <dt>Links drawn</dt><dd>{data.links.length} feeds</dd>
            </dl>
          </aside>
        </div>
      )}
      {data && data.links.length > 0 && (
        <section className="card">
          <button className="card-head btn ghost" style={{ width: "100%", justifyContent: "flex-start" }} onClick={() => setShowLinks(!showLinks)}>
            {showLinks ? <ChevronDown size={14} /> : <ChevronRight size={14} />}<h3>Feeds links on this drawing</h3><span className="mute small">{data.links.length}, each with its provenance</span>
          </button>
          {showLinks && (
            <table className="plain">
              <thead><tr><th>From</th><th>To</th><th>Provenance</th><th>Source</th><th /></tr></thead>
              <tbody>
                {data.links.map((l) => (
                  <tr key={`${l.src}|${l.dst}`}>
                    <td>{l.src_label}</td><td>{l.dst_label}</td>
                    <td><ProvBadges prov={l.prov} /></td>
                    <td style={{ maxWidth: 360 }}><ProvLine prov={l.prov} /></td>
                    <td>{hasDoc(l.prov?.source_file) && <SourceLink refId={`rel:${l.src}|feeds|${l.dst}`} label="Open" />}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </section>
      )}
    </div>
  );
}
