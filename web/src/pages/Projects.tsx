// All projects: one card per building, built or still in the guided setup. Each card draws the building's twin
// (BuildingPicture) beside three lines: how far its graph is trusted, how much of its twin stands on facts from the
// documents, and live data. Its menu removes the building (RemoveBuilding).
import { useState, type ReactNode } from "react";
import { Link, useNavigate } from "react-router";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Building2, MoreHorizontal, Plus, Trash2 } from "lucide-react";
import { enc, get, send } from "../api/client";
import type { BuildingCost, Project, TwinSummary } from "../api/types";
import { CostButton, useAllCosts } from "../costs/Cost";
import { useProjects } from "../shell/Shell";
import { useApp, usePublishScreen } from "../state";
import { Empty, ErrorNote, Popover, fmtWhen } from "../ui";
import { Page } from "../shell/PageLayout";
import type { InProgress } from "./setup/progress";
import { BuildingPicture } from "./projects/BuildingPicture";
import { RemoveBuilding, type Removal } from "./projects/RemoveBuilding";

const pct = (x: number) => `${Math.round(x * 100)}%`;
const tone = (x: number) => (x >= 0.9 ? "good" : x >= 0.6 ? "warn" : "bad");

type Line = { label: string; val: string; sub: string; bar?: { ok: number; rev?: number; tone: string } };
type Stage = { label: string; tone: "good" | "warn" | "none" };

function Card({ name, sub, stage, twin, note, ghostLevels, lines, actions, meta, menu }: {
  name: string; sub: string; stage: Stage; twin: TwinSummary | null; note: string; ghostLevels?: number;
  lines: Line[]; actions: ReactNode; meta: ReactNode; menu: (close: () => void) => ReactNode;
}) {
  return (
    <article className="card lcard fade-in">
      <div className="lcard-pic">
        <BuildingPicture name={name} twin={twin} note={note} ghostLevels={ghostLevels} height={276} />
      </div>
      <div className="lcard-body">
        <div className="row" style={{ alignItems: "flex-start" }}>
          <div className="grow" style={{ minWidth: 0 }}>
            <h3 className="ellipsis">{name}</h3>
            <div className="mute small ellipsis">{sub}</div>
          </div>
          <span className={`stage-tag ${stage.tone}`}><i />{stage.label}</span>
        </div>
        <div className="lcard-lines">
          {lines.map((l) => (
            <div key={l.label} className="lcard-line">
              <div className="lcard-head">
                <span className="lcard-label">{l.label}</span>
                {l.val && <b>{l.val}</b>}
                <span className="lcard-sub ellipsis" title={l.sub}>{l.sub}</span>
              </div>
              {l.bar && (
                <div className="lcard-bar">
                  <i style={{ width: pct(l.bar.ok), background: `var(--${l.bar.tone})` }} />
                  {!!l.bar.rev && <i style={{ width: pct(l.bar.rev), background: "var(--warn)" }} />}
                </div>
              )}
            </div>
          ))}
        </div>
        <div className="lcard-foot">
          <div className="lcard-actions">{actions}</div>
          <div className="lcard-meta">{meta}</div>
          <Popover align="right" width={220} trigger={(open, toggle) => (
            <button className="btn icon sm" aria-label={`More for ${name}`} aria-expanded={open} title="More" onClick={toggle}>
              <MoreHorizontal size={16} />
            </button>
          )}>{menu}</Popover>
        </div>
      </div>
    </article>
  );
}

/** The four things every building is measured on, built or still in the setup: Setup, Graph, Twin, Live. */
function metrics(p: Project | null, twin: TwinSummary | null | undefined, setup: InProgress | undefined): Line[] {
  const docs = setup ? `${setup.steps_read} of ${setup.steps_total} documents read` : "";
  const setupLine: Line = p
    ? { label: "Setup", val: "Done", sub: setup ? `published · ${docs}` : `from ${p.input_label.toLowerCase()}`, bar: { ok: 1, tone: "accent" } }
    : { label: "Setup", val: `${setup?.steps_read ?? 0} of ${setup?.steps_total ?? 0}`, sub: "documents read",
        bar: { ok: setup?.steps_total ? setup.steps_read / setup.steps_total : 0, tone: "accent" } };
  const live: Line = { label: "Live", val: "Off", sub: "no live data connected yet", bar: { ok: 0, tone: "good" } };
  if (!p) return [setupLine,
    { label: "Graph", val: "—", sub: "built when the setup is published", bar: { ok: 0, tone: "good" } },
    { label: "Twin", val: "—", sub: "built when the setup is published", bar: { ok: 0, tone: "good" } }, live];
  const n = p.numbers;
  const total = n.points + n.equipment - n.rejected;
  const trusted = total ? n.confirmed / total : 0;
  const t = twin ?? null;
  return [setupLine,
    { label: "Graph", val: pct(trusted), sub: `${n.confirmed.toLocaleString()} confirmed · ${n.proposed.toLocaleString()} to review`,
      bar: { ok: trusted, rev: total ? n.proposed / total : 0, tone: "good" } },
    t?.measured
      ? { label: "Twin", val: pct(t.share), sub: `${t.placed.toLocaleString()} of ${t.equipment.toLocaleString()} placed from the documents`,
          bar: { ok: t.share, tone: tone(t.share) } }
      : { label: "Twin", val: "—", sub: t ? "laid out from names: the input has no floors or rooms" : "reading the twin…", bar: { ok: 0, tone: "good" } },
    live];
}

function stageOf(p: Project | null, twin: TwinSummary | null | undefined): Stage {
  if (!p) return { label: "In setup", tone: "none" };
  const n = p.numbers;
  const total = n.points + n.equipment - n.rejected;
  const trusted = total ? n.confirmed / total : 0;
  return trusted >= 0.9 && twin?.measured && twin.share >= 0.9 ? { label: "Twin ready", tone: "good" } : { label: "In review", tone: "warn" };
}

function ProjectCard({ p, twin, setup, cost, onRemove }: {
  p: Project; twin?: TwinSummary; setup?: InProgress; cost?: BuildingCost; onRemove: (r: Removal) => void;
}) {
  const n = p.numbers;
  const t = twin ?? null;
  const floors = t ? t.levels.length : 0;
  const note = !t ? "" : t.source === "graph" ? `${floors} level${floors === 1 ? "" : "s"} from the plans` : `${floors} levels inferred`;
  const base = `/p/${p.id}`;
  return (
    <Card name={p.name} sub={[p.kind, p.location].filter(Boolean).join(" · ")} twin={t} note={note}
      stage={stageOf(p, t)} lines={metrics(p, t, setup)}
      actions={<>
        <Link className="btn sm" to={`${base}/twin`}>Open twin</Link>
        {n.proposed > 0 && <Link className="btn ghost sm" to={`${base}/review`}>Review</Link>}
      </>}
      meta={<>
        {p.mapped_at && <span className="lcard-when" title={`Mapped ${fmtWhen(p.mapped_at)}`}>{fmtWhen(p.mapped_at)}</span>}
        <CostButton c={cost ?? ZERO(p.site)} plain />
      </>}
      menu={(close) => <>
        <Link className="pop-item" to={`${base}/graph`} onClick={close}>Open the graph</Link>
        <Link className="pop-item" to={`${base}/review`} onClick={close}>Open the review</Link>
        <div className="pop-sep" />
        <button className="pop-item danger" onClick={() => { close(); onRemove({ kind: "project", site: p.site, name: p.name, items: n.points + n.equipment - n.rejected }); }}>
          <Trash2 size={14} /> Remove building…
        </button>
      </>} />
  );
}

function SetupCard({ b, cost, onRemove }: { b: InProgress; cost?: BuildingCost; onRemove: (r: Removal) => void }) {
  const nav = useNavigate();
  const all = b.steps_read >= b.steps_total;
  return (
    <Card name={b.name} sub={`Guided setup · started ${fmtWhen(b.created)}`} twin={null} ghostLevels={all ? 2 : 1}
      note="The twin appears when the setup is published" stage={stageOf(null, null)} lines={metrics(null, null, b)}
      actions={<button className="btn sm" onClick={() => nav(`/setup/${b.slug}`)}>Continue setup</button>}
      meta={<>
        <span className="lcard-when" title={`Last changed ${fmtWhen(b.updated)}`}>{fmtWhen(b.updated)}</span>
        <CostButton c={cost ?? ZERO(b.slug)} plain />
      </>}
      menu={(close) => <>
        <Link className="pop-item" to={`/setup/${b.slug}`} onClick={close}>Open the setup</Link>
        <div className="pop-sep" />
        <button className="pop-item danger" onClick={() => { close(); onRemove({ kind: "setup", slug: b.slug, name: b.name }); }}>
          <Trash2 size={14} /> Remove building…
        </button>
      </>} />
  );
}

// A building with no row in the call log: no model was called for it.
const ZERO = (b: string): BuildingCost => ({ building: b, calls: 0, failed: 0, cost_usd: 0, seconds: 0, points: null, per_1000_points: null,
  per_1000: null, summary: "no model calls", cost: "$0.00", time: "0 s", by_step: [], by_job: [], by_model: [],
  note: "No model call is logged for this building." });

export function Projects() {
  usePublishScreen({ page: "projects", title: "All projects" });
  const { toast } = useApp();
  const qc = useQueryClient();
  const nav = useNavigate();
  const { data, error, isLoading } = useProjects();
  const { data: setup } = useQuery({ queryKey: ["setup"], queryFn: () => get<{ buildings: InProgress[] }>("/api/setup") });
  const { data: twins } = useQuery({ queryKey: ["twins"], queryFn: () => get<{ twins: Record<string, TwinSummary> }>("/api/projects/twins") });
  const { data: costs } = useAllCosts(); // D1: model cost per building, from the call log
  const [removing, setRemoving] = useState<Removal | null>(null);
  const remove = useMutation({
    mutationFn: (r: Removal) => r.kind === "project"
      ? send("DELETE", `/api/projects/${enc(r.site)}`)
      : send("DELETE", `/api/setup/${enc(r.slug)}`),
    onSuccess: (_, r) => {
      for (const k of ["projects", "twins", "setup"]) qc.invalidateQueries({ queryKey: [k] });
      setRemoving(null);
      toast(r.kind === "project" ? `${r.name} was removed. Its source files are kept.` : `${r.name} was removed from the setup.`);
    },
  });
  const projectSites = new Set((data?.all ?? []).map((p) => p.split("/")[0]));
  const inProgress = (setup?.buildings ?? []).filter((b) => !projectSites.has(b.slug));
  const setupOf = new Map((setup?.buildings ?? []).map((b) => [b.slug, b]));
  const projects = data?.projects ?? [];
  const total = projects.length + inProgress.length;
  const close = () => { setRemoving(null); remove.reset(); };
  return (
    <Page intro={<>Every building: its setup, how far its graph is trusted, how much of its twin stands on facts, and its live data.</>}
      actions={<button className="btn primary" onClick={() => nav("/setup")}><Plus size={15} /> Add a building</button>}>
      {error && <ErrorNote error={error} />}
      {isLoading && (
        <div className="lcards">{[0, 1, 2, 3].map((i) => <div key={i} className="skeleton" style={{ height: 254 }} />)}</div>
      )}
      {data && !total && (
        <Empty icon={<Building2 size={28} />} title="No projects yet">Add a building from its documents to start.</Empty>
      )}
      {data && total > 0 && (
        <>
          <div className="lcards">
            {projects.map((p) => <ProjectCard key={p.id} p={p} twin={twins?.twins[p.id]} setup={setupOf.get(p.site)} cost={costs?.buildings[p.site]} onRemove={setRemoving} />)}
            {inProgress.map((b) => <SetupCard key={b.slug} b={b} cost={costs?.buildings[b.slug]} onRemove={setRemoving} />)}
          </div>
          <p className="xs faint lcards-key">
            Each dot is equipment: <span className="key ok" /> confirmed, <span className="key rev" /> to review,
            <span className="key guess" /> place guessed. A solid floor comes from the plans, a dashed one is inferred.
          </p>
        </>
      )}
      {removing && (
        <RemoveBuilding what={removing} busy={remove.isPending} onClose={close} onConfirm={() => remove.mutate(removing)}
          error={remove.error ? (remove.error as Error).message : null} />
      )}
    </Page>
  );
}
