// While documents are read (and while the building is published), each stage as it runs: what it does, what reads
// it (rules, or the AI model the job tries first), and then the model calls it made, each with its model, cost and
// time, as the API streams them (`stage` and `call` events, api/setup.py). Nothing here is estimated: the calls are
// the ones logged in llm_calls.
import { useCallback, useEffect, useState } from "react";
import { Check, CircleAlert, Cpu, Sparkles } from "lucide-react";
import { Spinner, about } from "../../ui";

// done / of / left: how far a long stage is and the seconds it thinks are left, while it runs (ux-review D4)
export type StageEv = { id: string; title: string; by: string; job?: string | null; detail?: string; state: "running" | "done" | "failed"; seconds?: number; done?: number; of?: number; left?: number };
export type CallEv = { job: string; model: string; cost_usd: number; latency_s: number; ok: boolean; error?: string | null };
export type Stage = StageEv & { calls: CallEv[]; started: number; leftAt?: number };

/** Collects the events of one run; `on` is given to stream(). */
export function useStages() {
  const [stages, setStages] = useState<Stage[]>([]);
  const [plan, setPlan] = useState<string[]>([]); // every stage the run will go through, when the server says (Finish)
  const reset = useCallback(() => { setStages([]); setPlan([]); }, []);
  const on = useCallback((ev: string, d: any) => {
    if (ev === "plan") {
      setPlan(Array.isArray(d?.stages) ? d.stages : []);
    } else if (ev === "stage") {
      setStages((all) => {
        const i = all.findIndex((s) => s.id === d.id);
        if (i < 0) return [...all, { ...d, calls: [], started: Date.now() }];
        const next = all.slice();
        // a stage's end carries no done / of / left: the bar goes with it
        next[i] = d.state === "running" ? { ...next[i], ...d, leftAt: d.left != null ? Date.now() : next[i].leftAt } : { ...next[i], ...d, done: undefined, of: undefined, left: undefined };
        return next;
      });
    } else if (ev === "call") {
      setStages((all) => {
        if (!all.length) return all;
        // a call belongs to the stage that runs now (the last one still running), else to the last one
        let i = all.length - 1;
        for (let k = all.length - 1; k >= 0; k--) if (all[k].state === "running") { i = k; break; }
        const next = all.slice();
        next[i] = { ...next[i], calls: [...next[i].calls, d] };
        return next;
      });
    }
  }, []);
  return { stages, plan, on, reset };
}

const money = (usd: number) => (usd >= 1 ? `$${usd.toFixed(2)}` : usd >= 0.01 ? `$${usd.toFixed(3)}` : usd > 0 ? `$${usd.toFixed(4)}` : "$0");
const secs = (s: number) => (s >= 60 ? `${Math.floor(s / 60)} min ${Math.round(s % 60)} s` : `${s < 10 ? s.toFixed(1) : Math.round(s)} s`);

/** The stages as a list. `live`: the run is still going (a running stage shows a spinner and its time so far). */
export function StageList({ stages, live, title = "Reading" }: { stages: Stage[]; live: boolean; title?: string }) {
  if (!stages.length) return live ? <div className="row small mute" style={{ gap: 6 }}><Spinner size={14} /> Starting…</div> : null;
  const calls = stages.flatMap((s) => s.calls);
  const cost = calls.reduce((a, c) => a + (c.cost_usd || 0), 0);
  const models = [...new Set(calls.map((c) => c.model))];
  return (
    <div className={`stages${stages.some((s) => s.by !== "rules") ? ` ai-edge${live ? " live" : ""}` : ""}`}>
      <div className="row xs mute" style={{ gap: 8, marginBottom: 6 }}>
        <span className="panel-title" style={{ margin: 0 }}>{title}</span>
        <span className="grow" />
        <span>{stages.filter((s) => s.state === "done").length} of {stages.length} stages</span>
        <span>· {calls.length} model call{calls.length !== 1 ? "s" : ""}{models.length ? ` (${models.join(", ")})` : ""}</span>
        <span>· {money(cost)}</span>
      </div>
      <ol className="stage-list">
        {stages.map((s) => {
          const ai = s.by !== "rules";
          const c = s.calls.reduce((a, x) => a + (x.cost_usd || 0), 0);
          const t = s.calls.reduce((a, x) => a + (x.latency_s || 0), 0);
          const used = [...new Set(s.calls.map((x) => x.model))];
          const failed = s.calls.filter((x) => !x.ok).length;
          return (
            <li key={s.id} className={`stage ${s.state}`}>
              <span className="stage-icon">
                {s.state === "running" ? <Spinner size={13} /> : s.state === "failed" ? <CircleAlert size={14} /> : <Check size={14} />}
              </span>
              <div className="grow" style={{ minWidth: 0 }}>
                <div className="row" style={{ gap: 6, flexWrap: "wrap" }}>
                  <span>{s.title}</span>
                  <span className={`stage-by${ai ? " ai" : ""}`} title={ai ? `The ${s.job} job; it tries this model first and escalates if it fails` : "Deterministic rules from the knowledge model: no model call"}>
                    {ai ? <Sparkles size={11} /> : <Cpu size={11} />} {used.length ? used.join(", ") : s.by}
                  </span>
                </div>
                {s.detail && <div className="xs mute">{s.detail}{s.state === "running" && s.left != null && s.left > 0 ? <> · <Left left={s.left} at={s.leftAt ?? s.started} /></> : null}</div>}
                {s.state === "running" && s.of ? <div className="meter" role="progressbar" aria-valuemin={0} aria-valuemax={s.of} aria-valuenow={s.done ?? 0} style={{ marginTop: 4 }}><i style={{ width: `${Math.round(100 * (s.done ?? 0) / s.of)}%` }} /></div> : null}
                {s.calls.length > 0 && (
                  <div className="xs mute">
                    {s.calls.length} call{s.calls.length !== 1 ? "s" : ""} · {money(c)} · {secs(t)} of model time{failed ? ` · ${failed} failed (logged and counted)` : ""}
                  </div>
                )}
              </div>
              <span className="xs mute num" style={{ whiteSpace: "nowrap" }}>
                {s.state === "running" ? <Elapsed since={s.started} /> : s.seconds != null ? secs(s.seconds) : ""}
              </span>
            </li>
          );
        })}
      </ol>
    </div>
  );
}

/** The time left as the stage said it, counted down between its updates. */
function Left({ left, at }: { left: number; at: number }) {
  const [, tick] = useState(0);
  useEffect(() => {
    const t = setInterval(() => tick((n) => n + 1), 1000);
    return () => clearInterval(t);
  }, []);
  const s = left - (Date.now() - at) / 1000;
  // a page the model is slow on outlives the estimate: say so rather than "nearly done" for a minute
  return <>{s > 5 ? `${about(s)} left` : s > -10 ? "nearly done" : "taking longer than usual"}</>;
}

function Elapsed({ since }: { since: number }) {
  const [, tick] = useState(0);
  useEffect(() => {
    const t = setInterval(() => tick((n) => n + 1), 500);
    return () => clearInterval(t);
  }, []);
  return <>{secs((Date.now() - since) / 1000)}</>;
}
