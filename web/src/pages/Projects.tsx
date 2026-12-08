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

function Card({ name, sub, stage, twin, note, ghostLevels, lines, actions, menu }: {
  name: string; sub: string; stage: Stage; twin: TwinSummary | null; note: string; ghostLevels?: number;
  lines: Line[]; actions: ReactNode; menu: (close: () => void) => ReactNode;
}) {
  return (
    <article className="card lcard fade-in">
      <div className="lcard-pic">
        <BuildingPicture name={name} twin={twin} note={note} ghostLevels={ghostLevels} />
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
          {actions}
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

function ProjectCard({ p, twin, cost, onRemove }: { p: Project; twin?: TwinSummary; cost?: BuildingCost; onRemove: (r: Removal) => void }) {
  const n = p.numbers;
  const live = n.points + n.equipment - n.rejected;
  const trusted = live ? n.confirmed / live : 0;
  const review = n.proposed;
  const t = twin ?? null;
  const measured = !!t?.measured;
  const ready = trusted >= 0.9 && measured && (t?.share ?? 0) >= 0.9;
  const floors = t ? t.levels.length : 0;
  const note = !t ? "" : t.source === "graph" ? `${floors} level${floors === 1 ? "" : "s"} from the plans` : `${floors} levels inferred`;
  const base = `/p/${p.id}`;
  return (
    <Card name={p.name} sub={[p.kind, p.location].filter(Boolean).join(" · ")} twin={t} note={note}
      stage={ready ? { label: "Twin ready", tone: "good" } : { label: "In review", tone: "warn" }}
      lines={[
        { label: "Graph", val: pct(trusted), sub: `${n.confirmed.toLocaleString()} confirmed · ${review.toLocaleString()} to review`,
          bar: { ok: trusted, rev: live ? review / live : 0, tone: "good" } },
        measured && t
          ? { label: "Twin", val: pct(t.share), sub: `${t.placed.toLocaleString()} of ${t.equipment.toLocaleString()} placed from the documents`,
              bar: { ok: t.share, tone: tone(t.share) } }
          : { label: "Twin", val: "—", sub: t ? "laid out from names: the input has no floors or rooms" : "reading the twin…", bar: { ok: 0, tone: "good" } },
        { label: "Live", val: "Off", sub: "no live data connected yet", bar: { ok: 0, tone: "good" } },
      ]}
      actions={<>
        <Link className="btn sm" to={`${base}/twin`}>Open twin</Link>
        {review > 0 && <Link className="btn ghost sm" to={`${base}/review`}>Review</Link>}
        <span className="grow" />
        {p.mapped_at && <span className="xs faint">updated {fmtWhen(p.mapped_at)}</span>}
        <CostButton c={cost ?? ZERO(p.site)} />
      </>}
      menu={(close) => <>
        <Link className="pop-item" to={`${base}/graph`} onClick={close}>Open the graph</Link>
        <Link className="pop-item" to={`${base}/review`} onClick={close}>Open the review</Link>
        <div className="pop-sep" />
        <button className="pop-item danger" onClick={() => { close(); onRemove({ kind: "project", site: p.site, name: p.name, items: live }); }}>
          <Trash2 size={14} /> Remove building…
        </button>
      </>} />
  );
}

function SetupCard({ b, cost, onRemove }: { b: InProgress; cost?: BuildingCost; onRemove: (r: Removal) => void }) {
  const nav = useNavigate();
  const all = b.steps_read >= b.steps_total;
  const next = !b.located ? "put the building on the map" : all ? "check the facts and publish the graph" : "read the next document";
  return (
    <Card name={b.name} sub={`Guided setup · started ${fmtWhen(b.created)}`} twin={null} ghostLevels={all ? 2 : 1}
      note="The twin appears when the setup is published" stage={{ label: "In setup", tone: "none" }}
      lines={[
        { label: "Setup", val: `${b.steps_read} of ${b.steps_total}`, sub: "documents read", bar: { ok: b.steps_total ? b.steps_read / b.steps_total : 0, tone: "accent" } },
        { label: "Next", val: "", sub: next },
        { label: "Twin", val: "—", sub: "built when the setup is published" },
      ]}
      actions={<>
        <button className="btn sm" onClick={() => nav(`/setup/${b.slug}`)}>Continue setup</button>
        <span className="grow" />
        <span className="xs faint">{fmtWhen(b.updated)}</span>
        <CostButton c={cost ?? ZERO(b.slug)} />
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
  const projects = data?.projects ?? [];
  const total = projects.length + inProgress.length;
  const close = () => { setRemoving(null); remove.reset(); };
  return (
    <Page intro={<>Each building's twin, how far its graph is trusted, and what comes next.</>}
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
            {projects.map((p) => <ProjectCard key={p.id} p={p} twin={twins?.twins[p.id]} cost={costs?.buildings[p.site]} onRemove={setRemoving} />)}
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
