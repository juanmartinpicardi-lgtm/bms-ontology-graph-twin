// Accuracy (Q1, docs/accuracy.md): per AI job, two numbers. What the machine gets right on its own against the
// dev sets' answer keys (floor 85%), and the auto-accept band: the facts confirmed with no person, how many, their
// share and how many are right (target 98%). With the model of the best setup and its cost. Read as is from
// reports/eval/accuracy.json (api/accuracy.py); a job below the floor says so, why, and what would close the gap.
import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { AlertTriangle, Target } from "lucide-react";
import { get } from "../api/client";
import { usePublishScreen } from "../state";
import { Empty, ErrorNote, Loading } from "../ui";
import { Chips, Kpis, Table } from "./shared/Table";
import { Page } from "../shell/PageLayout";

type Job = {
  job: string; title: string; metric: string; sets: string[]; best: string; machine_pct: number | null;
  rules_alone_pct: number | null; floor_pct: number; meets_floor: boolean; auto_target_pct: number; auto_meets_target: boolean;
  status: string; why: string[]; closes: string[]; caveat?: string | null;
  exact_pct?: number | null; verified_pct?: number | null;  // a key converted from Haystack tags: machine is verified
  auto: { threshold?: number | null; n?: number | null; share_pct?: number | null; right_pct?: number | null; wrong?: number | null;
    review?: number | null; note?: string | null; top_band?: { n: number; right_pct: number } | null;
    exact_right_pct?: number | null };
  model: string | null; model_label: string; model_today: string | null; model_today_label: string | null;
  cost_usd: number | null; cost_today_usd: number | null; cost_unit: string; costs: Record<string, number>;
  opus_says: string | null; below_floor: boolean; note: string | null;
};
type AccuracyData = { date: string; baseline?: string; floor_pct: number; auto_target_pct: number;
  summary: { jobs?: number; meet_floor?: number; auto_meets_target?: number; below?: string[] }; blockers: string[]; jobs: Job[];
  cost: { setup_per_building: Record<string, number>; note?: string }; file: string; command: string };

/** A job's type: the job without its data set ("point_class:troop_d" is a point_class job). */
const typeOf = (j: Job) => j.job.split(":")[0];
/** A short name for a type: the part of the title before its set ("Point classes, Troop D…"), no package tag. */
const typeLabel = (jobs: Job[]) => (jobs.length > 1 ? jobs[0].title.split(",")[0] : jobs[0].title.replace(/\s*\((D\d+|[^)]*plans)\)\s*$/, "").trim());

const pct = (v: number | null | undefined) => (v === null || v === undefined ? "—" : `${v.toFixed(1)}%`);
const usd = (v: number | null | undefined) => (v === null || v === undefined ? "—" : `$${v < 0.1 ? v.toFixed(4) : v.toFixed(2)}`);

function Machine({ j }: { j: Job }) {
  const v = j.machine_pct ?? 0;
  const tone = j.below_floor ? "var(--warn)" : "var(--good)";
  return (
    <div>
      <div className="row" style={{ gap: 8, alignItems: "baseline" }}>
        <b className="num" style={{ fontSize: "var(--fs-xl)", fontWeight: 400, color: tone }}>{pct(j.machine_pct)}</b>
        <span className="small mute">machine, on its own</span>
      </div>
      <div style={{ position: "relative", marginTop: 8 }} title={`Floor ${j.floor_pct}%`}>
        <div className="meter"><i style={{ width: `${Math.min(100, v)}%`, background: tone }} /></div>
        <span style={{ position: "absolute", left: `${j.floor_pct}%`, top: -4, height: 12, width: 2, background: "var(--text-2)" }} />
      </div>
      <div className="xs mute" style={{ marginTop: 4 }}>
        floor {j.floor_pct}% · {j.metric}
        {j.rules_alone_pct !== null && <> · rules alone {pct(j.rules_alone_pct)}</>}
        {j.verified_pct != null && j.exact_pct != null && <> · exact {pct(j.exact_pct)}</>}
      </div>
    </div>
  );
}

function AutoBand({ j }: { j: Job }) {
  const a = j.auto;
  if (!a.n) {
    return (
      <div>
        <div className="small"><b>No auto-accept</b></div>
        <div className="xs mute" style={{ marginTop: 2 }}>{a.note ?? "Every answer waits for a person."}</div>
        {a.top_band && <div className="xs mute">Top band, for reference: {a.top_band.n.toLocaleString()} at {pct(a.top_band.right_pct)} right.</div>}
      </div>
    );
  }
  return (
    <div>
      <div className="row" style={{ gap: 8, alignItems: "baseline" }}>
        <b className="num" style={{ fontSize: "var(--fs-xl)", fontWeight: 400, color: j.auto_meets_target ? "var(--good)" : "var(--warn)" }}>{pct(a.right_pct)}</b>
        <span className="small mute">right, auto-accepted</span>
      </div>
      <div className="xs mute" style={{ marginTop: 4 }}>
        {a.n.toLocaleString()} facts{a.share_pct !== null && a.share_pct !== undefined && <> · {pct(a.share_pct)} of all</>}
        {a.threshold !== null && a.threshold !== undefined && <> · confidence ≥ {a.threshold}</>} · target {j.auto_target_pct}%
        {a.review !== null && a.review !== undefined && <> · {a.review.toLocaleString()} to review</>}
      </div>
    </div>
  );
}

function JobCard({ j }: { j: Job }) {
  return (
    <div className="card" style={{ borderColor: j.below_floor ? "var(--warn)" : undefined }}>
      <div className="card-head">
        <h3 className="grow" style={{ textTransform: "none", letterSpacing: 0 }}>{j.title}</h3>
        <span className={`badge ${j.below_floor ? "warn" : "good"}`}>{j.below_floor ? "Below the floor" : "Meets the floor"}</span>
      </div>
      <div style={{ padding: "14px 16px", display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))", gap: 18 }}>
        <Machine j={j} />
        <AutoBand j={j} />
        <div>
          <div className="small"><b>{j.model_label}</b></div>
          <div className="xs mute" style={{ marginTop: 2 }}>
            best: {j.best}
            {j.model_today && j.model_today !== j.model && <> · the app runs {j.model_today_label} today</>}
          </div>
          <div className="small" style={{ marginTop: 6 }}>
            <span className="num">{usd(j.cost_usd)}</span> <span className="mute">{j.cost_unit}</span>
            {j.model_today && j.model_today !== j.model && j.cost_today_usd !== null && (
              <span className="xs mute"> · today's {usd(j.cost_today_usd)}</span>
            )}
          </div>
        </div>
      </div>
      {(j.note || j.why.length > 0 || j.closes.length > 0 || j.caveat || j.opus_says) && (
        <div style={{ padding: "0 16px 14px", display: "grid", gap: 8 }}>
          {j.note && <div className="note warn"><AlertTriangle size={15} /><span>{j.note}</span></div>}
          {j.why.length > 0 && (
            <div className="small">
              <div className="panel-title" style={{ marginBottom: 4 }}>Why</div>
              <ul style={{ margin: 0, paddingLeft: 18, display: "grid", gap: 3 }}>{j.why.map((w, i) => <li key={i} className="text2">{w}</li>)}</ul>
            </div>
          )}
          {j.closes.length > 0 && (
            <div className="small">
              <div className="panel-title" style={{ marginBottom: 4 }}>What would close the gap</div>
              <ul style={{ margin: 0, paddingLeft: 18, display: "grid", gap: 3 }}>{j.closes.map((w, i) => <li key={i} className="text2">{w}</li>)}</ul>
            </div>
          )}
          {j.opus_says && <p className="xs mute">Model choice: {j.opus_says}</p>}
          {j.caveat && <p className="xs mute">Caveat: {j.caveat}</p>}
        </div>
      )}
    </div>
  );
}

export function Accuracy() {
  usePublishScreen({ page: "accuracy", title: "Accuracy" });
  const { data, error, isLoading } = useQuery({ queryKey: ["accuracy"], queryFn: () => get<AccuracyData>("/api/accuracy") });
  const [show, setShow] = useState<"all" | "below">("all");
  const [types, setTypes] = useState<Set<string>>(new Set()); // the job types picked; none: every type
  if (error) return <Page><ErrorNote error={error} /></Page>;
  if (isLoading || !data) return <Loading what="Reading the accuracy report" />;
  const below = data.jobs.filter((j) => j.below_floor);
  const byType = new Map<string, Job[]>();
  data.jobs.forEach((j) => byType.set(typeOf(j), [...(byType.get(typeOf(j)) ?? []), j]));
  const toggle = (t: string) => setTypes((was) => { const n = new Set(was); if (n.has(t)) n.delete(t); else n.add(t); return n; });
  const jobs = (show === "below" ? below : data.jobs).filter((j) => !types.size || types.has(typeOf(j)));
  return (
    <Page className="fade-in" intro={<>Per AI job: what the machine gets right on its own against the checked answers of the practice buildings (floor {data.floor_pct}%, aim
            100%), and the auto-accept band, the facts confirmed with no person (target {data.auto_target_pct}% right).
            Everything else goes to a person, so nothing unconfirmed ships unmarked.</>}>
      <div className="card pad" style={{ marginBottom: 16 }}>
        <Kpis items={[
          [data.jobs.length, "Jobs measured"],
          [`${data.jobs.length - below.length} / ${data.jobs.length}`, "At or above the floor"],
          [`${data.summary.auto_meets_target ?? "—"} / ${data.jobs.length}`, "Auto-accept band on target"],
          [data.date, "Report date"],
        ]} />
        {data.blockers.length > 0 && <div className="note bad" style={{ marginTop: 12 }}>{data.blockers.join(" · ")}</div>}
      </div>
      <div className="card pad acc-filters" style={{ marginBottom: 12 }}>
        <div className="row wrap" style={{ gap: 10 }}>
          <span className="panel-title" style={{ margin: 0, minWidth: 74 }}>Status</span>
          <Chips value={show} onChange={setShow} options={[["all", "All jobs", data.jobs.length], ["below", "Below the floor", below.length]]} />
        </div>
        <div className="row wrap" style={{ gap: 10, marginTop: 10, alignItems: "flex-start" }}>
          <span className="panel-title" style={{ margin: "5px 0 0", minWidth: 74 }}>Job type</span>
          <div className="row wrap grow" style={{ gap: 6 }} role="group" aria-label="Filter by job type">
            <button className={`chip${types.size ? "" : " on"}`} onClick={() => setTypes(new Set())} aria-pressed={!types.size}>
              Every type<span className="n">{byType.size}</span>
            </button>
            {[...byType].map(([t, js]) => (
              <button key={t} className={`chip${types.has(t) ? " on" : ""}`} onClick={() => toggle(t)} aria-pressed={types.has(t)}
                title={js.map((j) => j.title).join(" · ")}>
                {js.some((j) => j.below_floor) && <AlertTriangle size={12} style={{ color: "var(--warn)" }} />}
                {typeLabel(js)}{js.length > 1 && <span className="n">{js.length}</span>}
              </button>
            ))}
          </div>
        </div>
        <div className="xs mute" style={{ marginTop: 8 }}>
          {jobs.length} of {data.jobs.length} jobs shown{types.size > 0 && <> · <button className="link xs" onClick={() => setTypes(new Set())}>show every type</button></>}
        </div>
      </div>
      {jobs.length === 0 ? (
        <Empty icon={<Target size={22} />} title={show === "below" ? "No job of these types is below the floor" : "No job of these types"} />
      ) : (
        <div style={{ display: "grid", gap: 12 }}>{jobs.map((j) => <JobCard key={j.job} j={j} />)}</div>
      )}
      <div className="card pad" style={{ marginTop: 16 }}>
        <div className="panel-title" style={{ marginBottom: 8 }}>A building's setup, per model</div>
        <Table rows={Object.entries(data.cost.setup_per_building).map(([model, v]) => ({ model, cost: usd(v) }))}
          cols={[{ key: "model", label: "Model or vote" }, { key: "cost", label: "Cost per building", num: true }]} />
        {data.cost.note && <p className="xs mute" style={{ marginTop: 8 }}>{data.cost.note}</p>}
      </div>
      <p className="xs mute" style={{ marginTop: 12 }}>
        From <code>{data.file}</code>, read as is{data.baseline && <> (baseline {data.baseline})</>}. It is written by <code>{data.command}</code>.
      </p>
    </Page>
  );
}
