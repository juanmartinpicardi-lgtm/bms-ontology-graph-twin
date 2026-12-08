// All projects: every building, built or still in the guided setup, as cards or as a list (remembered per browser).
// A card draws the building's twin (BuildingPicture) beside four lines: Setup, Graph (how far it is trusted), Twin (how
// much of it stands on facts from the documents) and Live. The list groups the buildings by stage, one Setup → Graph →
// Twin → Live strip per row. Both menus remove the building (RemoveBuilding).
import { useState, type ReactNode } from "react";
import { Link, useNavigate } from "react-router";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Building2, LayoutGrid, List, MoreHorizontal, Plus, Trash2 } from "lucide-react";
import { enc, get, send } from "../api/client";
import type { BuildingCost, Project, TwinSummary } from "../api/types";
import { CostButton, useAllCosts } from "../costs/Cost";
import { useProjects } from "../shell/Shell";
import { prefs, useApp, usePublishScreen } from "../state";
import { Empty, ErrorNote, Popover, fmtWhen } from "../ui";
import { Page } from "../shell/PageLayout";
import type { InProgress } from "./setup/progress";
import { BuildingPicture } from "./projects/BuildingPicture";
import { RemoveBuilding, type Removal } from "./projects/RemoveBuilding";

const pct = (x: number) => `${Math.round(x * 100)}%`;
const tone = (x: number) => (x >= 0.9 ? "good" : x >= 0.6 ? "warn" : "bad");

type Line = { label: string; val: string; sub: string; bar?: { ok: number; rev?: number; tone: string } };
type Stage = { label: "In setup" | "In review" | "Twin ready"; tone: "good" | "warn" | "none" };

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

/** One building, whichever way it is drawn: a card or a list row. */
type Entry = {
  key: string; name: string; sub: string; stage: Stage; twin: TwinSummary | null; note: string; ghostLevels?: number;
  lines: Line[];
  /** the one way in: its twin, or its setup */
  open: { to: string; label: string };
  review?: string;
  when: { text: string; title: string } | null;
  cost: BuildingCost;
  menu: (close: () => void) => ReactNode;
};

function More({ e }: { e: Entry }) {
  return (
    <Popover align="right" width={220} trigger={(open, toggle) => (
      <button className="btn icon sm" aria-label={`More for ${e.name}`} aria-expanded={open} title="More" onClick={toggle}>
        <MoreHorizontal size={16} />
      </button>
    )}>{e.menu}</Popover>
  );
}

function Meta({ e }: { e: Entry }) {
  return <>
    {e.when && <span className="lcard-when" title={e.when.title}>{e.when.text}</span>}
    <CostButton c={e.cost} plain />
  </>;
}

function Card({ e }: { e: Entry }) {
  return (
    <article className="card lcard fade-in">
      <div className="lcard-pic">
        <BuildingPicture name={e.name} twin={e.twin} note={e.note} ghostLevels={e.ghostLevels} height={276} />
      </div>
      <div className="lcard-body">
        <div className="row" style={{ alignItems: "flex-start" }}>
          <div className="grow" style={{ minWidth: 0 }}>
            <h3 className="ellipsis">{e.name}</h3>
            <div className="mute small ellipsis">{e.sub}</div>
          </div>
          <span className={`stage-tag ${e.stage.tone}`}><i />{e.stage.label}</span>
        </div>
        <div className="lcard-lines">
          {e.lines.map((l) => (
            <div key={l.label} className="lcard-line">
              <div className="lcard-head">
                <span className="lcard-label">{l.label}</span>
                {l.val && <b>{l.val}</b>}
                <span className="lcard-sub ellipsis" title={l.sub}>{l.sub}</span>
              </div>
              {l.bar && <Bar bar={l.bar} className="lcard-bar" />}
            </div>
          ))}
        </div>
        <div className="lcard-foot">
          <div className="lcard-actions">
            <Link className="btn sm" to={e.open.to}>{e.open.label}</Link>
            {e.review && <Link className="btn ghost sm" to={e.review}>Review</Link>}
          </div>
          <div className="lcard-meta"><Meta e={e} /></div>
          <More e={e} />
        </div>
      </div>
    </article>
  );
}

function Bar({ bar, className }: { bar: NonNullable<Line["bar"]>; className: string }) {
  return (
    <div className={className}>
      <i style={{ width: pct(bar.ok), background: `var(--${bar.tone})` }} />
      {!!bar.rev && <i style={{ width: pct(bar.rev), background: "var(--warn)" }} />}
    </div>
  );
}

/** A list row: the name, one strip of four steps (Setup → Graph → Twin → Live), the date, the cost, the way in, ⋯. */
function Row({ e }: { e: Entry }) {
  return (
    <div className="plist-row" role="listitem">
      <div className="plist-name">
        <Link to={e.open.to} className="ellipsis">{e.name}</Link>
        <div className="xs faint ellipsis">{e.sub}</div>
      </div>
      <div className="plist-strip">
        {e.lines.map((l) => (
          <div key={l.label} className="plist-step" title={`${l.label}: ${l.val} · ${l.sub}`}>
            <div className="plist-label">{l.label}</div>
            {l.bar && <Bar bar={l.bar} className="plist-bar" />}
            <b className="plist-val ellipsis">{l.val}</b>
          </div>
        ))}
      </div>
      <div className="plist-end">
        <Meta e={e} />
        <Link className="btn sm" to={e.open.to}>{e.open.label}</Link>
        <More e={e} />
      </div>
    </div>
  );
}

const GROUPS: { label: Stage["label"]; tone: Stage["tone"] }[] = [
  { label: "In review", tone: "warn" }, { label: "In setup", tone: "none" }, { label: "Twin ready", tone: "good" },
];

/** The list: the buildings grouped by stage, what needs work first. */
function ListView({ entries }: { entries: Entry[] }) {
  return (
    <div className="plist">
      {GROUPS.map((g) => {
        const rows = entries.filter((e) => e.stage.label === g.label);
        if (!rows.length) return null;
        return (
          <section key={g.label} className="plist-group" aria-label={g.label}>
            <h2 className={`plist-title ${g.tone}`}><i />{g.label}<span>{rows.length} building{rows.length === 1 ? "" : "s"}</span></h2>
            <div className="card plist-rows" role="list">{rows.map((e) => <Row key={e.key} e={e} />)}</div>
          </section>
        );
      })}
    </div>
  );
}

function projectEntry(p: Project, twin: TwinSummary | undefined, setup: InProgress | undefined, cost: BuildingCost | undefined,
  onRemove: (r: Removal) => void): Entry {
  const n = p.numbers;
  const t = twin ?? null;
  const floors = t ? t.levels.length : 0;
  const note = !t ? "" : t.source === "graph" ? `${floors} level${floors === 1 ? "" : "s"} from the plans` : `${floors} levels inferred`;
  const base = `/p/${p.id}`;
  return {
    key: p.id, name: p.name, sub: [p.kind, p.location].filter(Boolean).join(" · "), twin: t, note,
    stage: stageOf(p, t), lines: metrics(p, t, setup),
    open: { to: `${base}/twin`, label: "Open twin" }, review: n.proposed > 0 ? `${base}/review` : undefined,
    when: p.mapped_at ? { text: fmtWhen(p.mapped_at), title: `Mapped ${fmtWhen(p.mapped_at)}` } : null,
    cost: cost ?? ZERO(p.site),
    menu: (close) => <>
      <Link className="pop-item" to={`${base}/graph`} onClick={close}>Open the graph</Link>
      <Link className="pop-item" to={`${base}/review`} onClick={close}>Open the review</Link>
      <div className="pop-sep" />
      <button className="pop-item danger" onClick={() => { close(); onRemove({ kind: "project", site: p.site, name: p.name, items: n.points + n.equipment - n.rejected }); }}>
        <Trash2 size={14} /> Remove building…
      </button>
    </>,
  };
}

function setupEntry(b: InProgress, cost: BuildingCost | undefined, onRemove: (r: Removal) => void): Entry {
  const all = b.steps_read >= b.steps_total;
  return {
    key: `setup:${b.slug}`, name: b.name, sub: `Guided setup · started ${fmtWhen(b.created)}`, twin: null, ghostLevels: all ? 2 : 1,
    note: "The twin appears when the setup is published", stage: stageOf(null, null), lines: metrics(null, null, b),
    open: { to: `/setup/${b.slug}`, label: "Continue setup" },
    when: { text: fmtWhen(b.updated), title: `Last changed ${fmtWhen(b.updated)}` },
    cost: cost ?? ZERO(b.slug),
    menu: (close) => <>
      <Link className="pop-item" to={`/setup/${b.slug}`} onClick={close}>Open the setup</Link>
      <div className="pop-sep" />
      <button className="pop-item danger" onClick={() => { close(); onRemove({ kind: "setup", slug: b.slug, name: b.name }); }}>
        <Trash2 size={14} /> Remove building…
      </button>
    </>,
  };
}

type View = "cards" | "list";
const VIEW_KEY = "pm.projects.view";

// A building with no row in the call log: no model was called for it.
const ZERO = (b: string): BuildingCost => ({ building: b, calls: 0, failed: 0, cost_usd: 0, seconds: 0, points: null, per_1000_points: null,
  per_1000: null, summary: "no model calls", cost: "$0.00", time: "0 s", by_step: [], by_job: [], by_model: [],
  note: "No model call is logged for this building." });

export function Projects() {
  const { toast } = useApp();
  const qc = useQueryClient();
  const nav = useNavigate();
  const { data, error, isLoading } = useProjects();
  const { data: setup } = useQuery({ queryKey: ["setup"], queryFn: () => get<{ buildings: InProgress[] }>("/api/setup") });
  const { data: twins } = useQuery({ queryKey: ["twins"], queryFn: () => get<{ twins: Record<string, TwinSummary> }>("/api/projects/twins") });
  const { data: costs } = useAllCosts(); // D1: model cost per building, from the call log
  const [removing, setRemoving] = useState<Removal | null>(null);
  const [view, setViewState] = useState<View>(() => (prefs.get(VIEW_KEY, "cards") === "list" ? "list" : "cards"));
  const setView = (v: View) => { setViewState(v); prefs.set(VIEW_KEY, v); };
  usePublishScreen({ page: "projects", title: "All projects", view: { layout: view } });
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
  const entries = [
    ...projects.map((p) => projectEntry(p, twins?.twins[p.id], setupOf.get(p.site), costs?.buildings[p.site], setRemoving)),
    ...inProgress.map((b) => setupEntry(b, costs?.buildings[b.slug], setRemoving)),
  ];
  const total = entries.length;
  const close = () => { setRemoving(null); remove.reset(); };
  return (
    <Page intro={<>Every building: its setup, how far its graph is trusted, how much of its twin stands on facts, and its live data.</>}
      actions={<>
        <div className="seg" role="radiogroup" aria-label="Show the buildings as">
          {([["cards", "Cards", LayoutGrid], ["list", "List", List]] as const).map(([k, label, Icon]) => (
            <button key={k} role="radio" aria-checked={view === k} className={view === k ? "on" : ""} onClick={() => setView(k)}>
              <Icon size={15} /> {label}
            </button>
          ))}
        </div>
        <button className="btn primary" onClick={() => nav("/setup")}><Plus size={15} /> Add a building</button>
      </>}>
      {error && <ErrorNote error={error} />}
      {isLoading && (
        <div className="lcards">{[0, 1, 2, 3].map((i) => <div key={i} className="skeleton" style={{ height: 254 }} />)}</div>
      )}
      {data && !total && (
        <Empty icon={<Building2 size={28} />} title="No projects yet">Add a building from its documents to start.</Empty>
      )}
      {data && total > 0 && view === "list" && (
        <>
          <ListView entries={entries} />
          <p className="xs faint lcards-key">
            Each strip reads Setup, Graph, Twin, Live. In the Graph step, <span className="key rev" /> amber is what waits for
            review. Rest the pointer on a step for its full line.
          </p>
        </>
      )}
      {data && total > 0 && view === "cards" && (
        <>
          <div className="lcards">{entries.map((e) => <Card key={e.key} e={e} />)}</div>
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
