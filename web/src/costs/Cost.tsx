// What the models cost (D1): the building's total and its split per step, job and model, read from the llm_calls log
// by the API (api/costs.py). Used on the project header, All projects and each setup step. Shown, never capped.
import type { MouseEvent } from "react";
import { useQuery } from "@tanstack/react-query";
import { Receipt } from "lucide-react";
import { Link } from "react-router";
import { enc, get } from "../api/client";
import type { BuildingCost, CostLine } from "../api/types";
import { Popover } from "../ui";

export function useBuildingCost(building: string | undefined) {
  return useQuery({
    queryKey: ["cost", building],
    enabled: !!building,
    queryFn: () => get<BuildingCost>(`/api/costs/${enc(building!)}`),
  });
}

export function useAllCosts() {
  return useQuery({ queryKey: ["cost"], queryFn: () => get<{ buildings: Record<string, BuildingCost> }>("/api/costs") });
}

function Lines({ title, lines }: { title: string; lines: CostLine[] }) {
  if (!lines.length) return null;
  return (
    <>
      <div className="panel-title" style={{ margin: "10px 0 4px" }}>{title}</div>
      <table className="plain">
        <tbody>
          {lines.map((l) => (
            <tr key={l.key} title={l.failed ? `${l.failed} failed (logged, and counted)` : undefined}>
              <td className="ellipsis" style={{ maxWidth: 160 }}>{l.label}</td>
              <td className="num mute">{l.calls}</td>
              <td className="num">{l.cost}</td>
              <td className="num mute">{l.time}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </>
  );
}

/** The total, then per step, per job and per model. */
export function CostBreakdown({ c }: { c: BuildingCost }) {
  return (
    <div style={{ padding: "8px 10px", color: "var(--text)", fontWeight: "normal", cursor: "default" }}>
      <div><b>{c.cost}</b> in {c.calls} model call{c.calls !== 1 ? "s" : ""}, {c.time} of model time</div>
      {c.per_1000 && <div className="xs mute">{c.per_1000} per 1,000 points ({c.points?.toLocaleString()} points)</div>}
      {c.failed > 0 && <div className="xs mute">{c.failed} call{c.failed !== 1 ? "s" : ""} failed (logged, and counted above)</div>}
      <Lines title="Per step" lines={c.by_step} />
      <Lines title="Per job" lines={c.by_job} />
      <Lines title="Per model" lines={c.by_model} />
      <div className="xs mute" style={{ marginTop: 8 }}>{c.note}</div>
    </div>
  );
}

/** "$0.58 model cost": a button that opens the breakdown. Inside a link (a project card) it does not navigate. */
export function CostButton({ c, label = "model cost", tab, plain }: {
  c: BuildingCost | undefined; label?: string; tab?: string;
  /** the amount alone ("$0.77"), where the receipt icon and the place say what it is (a project card) */
  plain?: boolean;
}) {
  if (!c) return null;
  const stop = (e: MouseEvent) => { e.preventDefault(); e.stopPropagation(); };
  return (
    <Popover width={360} align="right" trigger={(_, toggle) => (
      <button className="btn ghost sm" onClick={(e) => { stop(e); toggle(); }}
        title="What the models cost for this building: per step, per job, per model (from the call log)">
        <Receipt size={14} /> {plain ? c.cost : c.calls ? `${c.cost} ${label}` : "No model calls"}
      </button>
    )}>
      {(close) => (
        <div>
          <div onClick={stop} data-voice-via="not a control: keeps a click inside the cost popover"><CostBreakdown c={c} /></div>
          {tab && <div style={{ padding: "0 10px 10px" }}><Link className="btn sm" to={tab} onClick={() => close()}>Open the Cost tab: every call, against the other buildings</Link></div>}
        </div>
      )}
    </Popover>
  );
}

/** Under a setup step: "Read 5 files · 41 calls, $0.31, 2 min". */
export function StepCost({ building, step, files }: { building: string; step: string; files: number }) {
  const { data } = useBuildingCost(building);
  if (!data) return null;
  const line = data.by_step.find((l) => l.key === step);
  return (
    <div className="row xs mute" style={{ gap: 6 }} title="What reading this step cost in model calls (from the call log). Shown, never capped.">
      <Receipt size={13} /> Read {files} file{files !== 1 ? "s" : ""} · {line ? line.summary : "no model calls"}
    </div>
  );
}
