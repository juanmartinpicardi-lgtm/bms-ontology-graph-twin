// What the models cost for this building, as a full tab (item 7). Streamlit showed the same numbers in the header's
// popover (costs_ui.breakdown): the total, per step, per job and per model, per 1,000 points and the failed calls.
// Here they are a page, with what the popover had no room for: tokens, each line's share, every call of the log
// (what it was asked and what it answered, failed ones first when asked) and this building against the others.
// Every number is read from the llm_calls log (api/costs.py); none is estimated. Shown, never capped.
import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { CircleAlert, Receipt, Search } from "lucide-react";
import { enc, get } from "../../api/client";
import type { BuildingCost, CostLine } from "../../api/types";
import { useAllCosts, useBuildingCost } from "../../costs/Cost";
import { usePublishScreen } from "../../state";
import { Empty, ErrorNote, Loading } from "../../ui";
import { useProjectId } from "./ProjectLayout";
import { Page } from "../../shell/PageLayout";

type Call = {
  id: number; at: string; project: string; step: string; step_label: string; job: string; prompt: string | null;
  provider: string; model: string; cost_usd: number; seconds: number; input_tokens: number; output_tokens: number;
  cached_tokens: number; ok: boolean; error: string | null; input: string; output: string;
};
type Line = CostLine;

const usd = (v: number) => (v && v < 0.01 ? `$${v.toFixed(4)}` : `$${v.toFixed(2)}`);
const secs = (s: number) => (s < 1 ? `${s.toFixed(2)} s` : s < 60 ? `${s.toFixed(1)} s` : `${Math.floor(s / 60)} min ${Math.round(s % 60)} s`);
const tok = (n?: number) => (n == null ? "–" : n >= 1e6 ? `${(n / 1e6).toFixed(2)} M` : n >= 1e3 ? `${(n / 1e3).toFixed(1)} k` : String(n));

/** One split (per step, job or model): each line with its share of the cost as a bar. */
function Split({ title, lines, total }: { title: string; lines: Line[]; total: number }) {
  if (!lines.length) return null;
  return (
    <section className="card">
      <div className="card-head"><b>{title}</b><span className="mute small">{lines.length}</span></div>
      <table className="plain">
        <thead><tr><th>{title.replace(/^Per /, "")}</th><th className="num">Calls</th><th className="num">Failed</th><th className="num">Tokens in / out</th><th className="num">Time</th><th className="num">Cost</th><th style={{ width: "22%" }}>Share</th></tr></thead>
        <tbody>
          {lines.map((l) => {
            const share = total ? l.cost_usd / total : 0;
            return (
              <tr key={l.key}>
                <td className="ellipsis" style={{ maxWidth: 240 }} title={l.key}>{l.label}</td>
                <td className="num">{l.calls}</td>
                <td className={`num${l.failed ? "" : " mute"}`}>{l.failed || "–"}</td>
                <td className="num mute">{tok(l.input_tokens)} / {tok(l.output_tokens)}</td>
                <td className="num mute">{l.time}</td>
                <td className="num">{l.cost}</td>
                <td><div className="row" style={{ gap: 8 }}><div className="meter grow"><i style={{ width: `${Math.round(share * 100)}%` }} /></div><span className="xs mute num" style={{ width: 34 }}>{Math.round(share * 100)}%</span></div></td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </section>
  );
}

/** This building against every other one in the log: the cost per 1,000 points is the number to compare. */
function Compare({ here }: { here: string }) {
  const { data } = useAllCosts();
  const rows = Object.values(data?.buildings ?? {}).filter((b) => b.calls).sort((a, b) => b.cost_usd - a.cost_usd);
  if (rows.length < 2) return null;
  return (
    <section className="card">
      <div className="card-head"><b>Against the other buildings</b><span className="mute small">per 1,000 points is the fair comparison</span></div>
      <table className="plain">
        <thead><tr><th>Building</th><th className="num">Calls</th><th className="num">Failed</th><th className="num">Points</th><th className="num">Time</th><th className="num">Cost</th><th className="num">Per 1,000 points</th></tr></thead>
        <tbody>
          {rows.map((b: BuildingCost) => (
            <tr key={b.building} className={b.building === here ? "on" : undefined}>
              <td>{b.building}{b.building === here && <span className="badge" style={{ marginLeft: 8 }}>this one</span>}</td>
              <td className="num">{b.calls}</td>
              <td className={`num${b.failed ? "" : " mute"}`}>{b.failed || "–"}</td>
              <td className="num mute">{b.points?.toLocaleString() ?? "–"}</td>
              <td className="num mute">{b.time}</td>
              <td className="num">{b.cost}</td>
              <td className="num">{b.per_1000 ?? "–"}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}

/** Every call of the log for this building, newest first; a row opens what it was asked and what it answered. */
function Calls({ building }: { building: string }) {
  const { data, error, isLoading } = useQuery({
    queryKey: ["cost-calls", building],
    queryFn: () => get<{ calls: Call[]; shown: number }>(`/api/costs/${enc(building)}/calls`),
  });
  const [q, setQ] = useState("");
  const [only, setOnly] = useState<"all" | "failed">("all");
  const [open, setOpen] = useState<number | null>(null);
  const rows = useMemo(() => {
    const s = q.trim().toLowerCase();
    return (data?.calls ?? []).filter((c) => (only === "all" || !c.ok)
      && (!s || [c.job, c.model, c.step_label, c.prompt ?? "", c.error ?? ""].some((v) => v.toLowerCase().includes(s))));
  }, [data, q, only]);
  if (error) return <ErrorNote error={error} />;
  if (isLoading || !data) return <Loading what="Reading the call log" shape="table" />;
  const failed = data.calls.filter((c) => !c.ok).length;
  const pick = rows.find((c) => c.id === open);
  return (
    <section className="card">
      <div className="card-head">
        <b>Every call</b>
        <span className="mute small grow">{rows.length.toLocaleString()} of {data.shown.toLocaleString()}</span>
        <span className="row" style={{ gap: 6 }}>
          <button className={`chip${only === "all" ? " on" : ""}`} onClick={() => setOnly("all")}>All</button>
          <button className={`chip${only === "failed" ? " on" : ""}`} onClick={() => setOnly("failed")} disabled={!failed}>Failed{failed ? <span className="count">{failed}</span> : null}</button>
          <div className="input-icon" style={{ width: 220 }}>
            <Search size={14} />
            <input className="input" placeholder="Job, model, step, error" value={q} onChange={(e) => setQ(e.target.value)} />
          </div>
        </span>
      </div>
      <div className="cost-calls">
        <div className="cost-calls-list">
          <table className="plain">
            <thead><tr><th>When</th><th>Step</th><th>Job</th><th>Model</th><th className="num">Tokens in / out</th><th className="num">Time</th><th className="num">Cost</th></tr></thead>
            <tbody>
              {rows.slice(0, 500).map((c) => (
                <tr key={c.id} data-voice-row className={`click${open === c.id ? " on" : ""}`} onClick={() => setOpen(open === c.id ? null : c.id)} title={c.ok ? `Call ${c.id}: open what it was asked and answered` : `Failed: ${c.error ?? "invalid output"}`}>
                  <td className="small mute">{c.at.slice(5, 16).replace("T", " ")}</td>
                  <td className="small">{c.step_label}</td>
                  <td className="small">{!c.ok && <CircleAlert size={12} className="bad" style={{ marginRight: 4, verticalAlign: -2 }} />}{c.job}</td>
                  <td className="small mute ellipsis" style={{ maxWidth: 160 }}>{c.model}</td>
                  <td className="num small mute">{tok(c.input_tokens)} / {tok(c.output_tokens)}{c.cached_tokens ? ` (${tok(c.cached_tokens)} cached)` : ""}</td>
                  <td className="num small mute">{secs(c.seconds)}</td>
                  <td className="num small">{usd(c.cost_usd)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {rows.length > 500 && <div className="xs mute" style={{ padding: 8 }}>The first 500 of {rows.length.toLocaleString()} shown; search to narrow them.</div>}
        </div>
        {pick && (
          <aside className="cost-call">
            <div className="row" style={{ gap: 8 }}><b className="grow">Call {pick.id}</b><span className="xs mute">{pick.provider} · {pick.prompt ?? "no prompt id"}</span></div>
            {pick.error && <div className="note bad small">{pick.error}</div>}
            <div className="panel-title">Asked</div>
            <pre className="cost-pre">{pick.input || "(not logged)"}</pre>
            <div className="panel-title">Answered</div>
            <pre className="cost-pre">{pick.output || "(nothing)"}</pre>
            <div className="xs mute">Cut to a preview; the log keeps the whole text.</div>
          </aside>
        )}
      </div>
    </section>
  );
}

export function CostTab() {
  const project = useProjectId();
  const building = project.split("/")[0];
  const { data: c, error, isLoading } = useBuildingCost(project);
  usePublishScreen({ page: "cost", title: "Cost", project });
  if (error) return <Page><ErrorNote error={error} /></Page>;
  if (isLoading || !c) return <Loading what="Adding up the call log" />;
  const ex = c;
  return (
    <Page>
      {!c.calls ? (
        <Empty icon={<Receipt size={28} />} title="No model calls for this building">
          It was built by rules alone, or before the call log existed. Each model call a setup step or the agent makes is added here.
        </Empty>
      ) : (
        <div className="col" style={{ gap: 14 }}>
          <section className="card">
            <div className="kpis">
              <div className="kpi"><b>{c.cost}</b><span>model cost</span></div>
              <div className="kpi"><b>{c.calls.toLocaleString()}</b><span>calls</span></div>
              <div className="kpi"><b>{c.failed}</b><span>failed (logged, and counted)</span></div>
              <div className="kpi"><b>{c.time}</b><span>of model time</span></div>
              <div className="kpi"><b>{c.per_1000 ?? "–"}</b><span>per 1,000 points{c.points ? ` (${c.points.toLocaleString()})` : ""}</span></div>
              <div className="kpi"><b>{c.calls ? usd(c.cost_usd / c.calls) : "–"}</b><span>per call</span></div>
              <div className="kpi"><b>{tok(ex.input_tokens)} / {tok(ex.output_tokens)}</b><span>tokens in / out{ex.cached_tokens ? `, ${tok(ex.cached_tokens)} cached` : ""}</span></div>
            </div>
            <div className="xs mute" style={{ marginTop: 10 }}>{c.note} The time adds up each call's own time, so calls that ran side by side count each.</div>
          </section>
          <Split title="Per step" lines={c.by_step} total={c.cost_usd} />
          <Split title="Per job" lines={c.by_job} total={c.cost_usd} />
          <Split title="Per model" lines={c.by_model} total={c.cost_usd} />
          <Compare here={building} />
          <Calls building={building} />
        </div>
      )}
    </Page>
  );
}
