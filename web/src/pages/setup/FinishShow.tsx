// "Finish, make it a project" (round 2 item 4): the page dims into the background and a centred panel shows the
// knowledge graph forming and the digital twin rising, floor by floor, while the real stages of the publication run
// below it with their live status. The animation is driven by those stages, never by a timer: the server first
// sends the whole plan (`plan`, api/setup.py FINISH_STAGES), then each stage as it starts and ends, with its time,
// what it found, and the model calls it made (Stages.tsx).
import { Link } from "react-router";
import { useEffect, useMemo } from "react";
import { createPortal } from "react-dom";
import { ArrowRight, Check, Circle, CircleAlert, Cpu, Sparkles, X } from "lucide-react";
import { Spinner } from "../../ui";
import type { Stage } from "./Stages";

// the knowledge graph on the left: nodes, then the links between them, in the order they appear
const NODES: [number, number, number][] = [
  [130, 100, 9], [78, 62, 6], [184, 58, 6], [70, 140, 6], [188, 146, 6], [126, 34, 5], [36, 98, 5], [222, 102, 5],
  [128, 170, 5], [42, 46, 4], [218, 36, 4], [34, 160, 4], [224, 170, 4], [100, 112, 4], [160, 120, 4],
];
const LINKS: [number, number][] = [
  [0, 1], [0, 2], [0, 3], [0, 4], [1, 5], [2, 5], [1, 6], [2, 7], [3, 8], [4, 8], [1, 9], [2, 10], [3, 11], [4, 12],
  [0, 13], [0, 14], [6, 3], [7, 4], [13, 3], [14, 4],
];
const FLOORS = 5;
const FH = 17; // floor height
const CX = 404, BASE = 150, A = 74, B = 30; // the building: centre, ground line, half width, half depth

function face(points: [number, number][]) {
  return points.map(([x, y]) => `${x},${y}`).join(" ");
}

/** The picture: how far it has come is `p` (0..1), from the stages done; `live` while a stage runs. */
function Picture({ p, live, done }: { p: number; live: boolean; done: boolean }) {
  const nodesOn = Math.ceil(NODES.length * Math.min(1, p * 2.2));
  const linksOn = Math.ceil(LINKS.length * Math.max(0, Math.min(1, (p - 0.12) * 2.2)));
  const floorsOn = Math.ceil(FLOORS * Math.max(0, Math.min(1, (p - 0.38) / 0.5)));
  const pointsOn = p >= 0.55;
  return (
    <svg className={`fin-pic${live ? " live" : ""}${done ? " done" : ""}`} viewBox="0 0 520 200" role="img"
      aria-label={`Knowledge graph ${Math.round(p * 100)}% built`}>
      <g className="fin-graph">
        {LINKS.map(([a, b], i) => (
          <line key={i} className={`fin-link${i < linksOn ? " on" : ""}`} x1={NODES[a][0]} y1={NODES[a][1]} x2={NODES[b][0]} y2={NODES[b][1]} pathLength={1} />
        ))}
        {NODES.map(([x, y, r], i) => (
          <circle key={i} className={`fin-node${i < nodesOn ? " on" : ""}${i === 0 ? " hub" : ""}`} cx={x} cy={y} r={r}
            style={{ transitionDelay: `${(i % 5) * 60}ms` }} />
        ))}
      </g>
      <path className="fin-flow" d="M 250 100 C 280 100, 290 100, 318 100" />
      <g className="fin-building">
        <polygon className="fin-ground" points={face([[CX, BASE - B + 8], [CX + A + 16, BASE + 8], [CX, BASE + B + 8], [CX - A - 16, BASE + 8]])} />
        {Array.from({ length: FLOORS }, (_, k) => {
          const y = BASE - (k + 1) * FH;
          const on = k < floorsOn;
          return (
            <g key={k} className={`fin-floor${on ? " on" : ""}`} style={{ transitionDelay: `${k * 90}ms` }}>
              <polygon className="l" points={face([[CX - A, y], [CX, y + B], [CX, y + B + FH], [CX - A, y + FH]])} />
              <polygon className="r" points={face([[CX, y + B], [CX + A, y], [CX + A, y + FH], [CX, y + B + FH]])} />
              <polygon className="t" points={face([[CX, y - B], [CX + A, y], [CX, y + B], [CX - A, y]])} />
              {[0.25, 0.5, 0.75].map((f, i) => (
                <circle key={i} className={`fin-pt${pointsOn && on ? " on" : ""}`} cx={CX + A * f} cy={y + B * (1 - f) + FH / 2} r={1.8}
                  style={{ transitionDelay: `${(k * 3 + i) * 50}ms` }} />
              ))}
            </g>
          );
        })}
      </g>
    </svg>
  );
}

const money = (usd: number) => (usd >= 1 ? `$${usd.toFixed(2)}` : usd >= 0.01 ? `$${usd.toFixed(3)}` : usd > 0 ? `$${usd.toFixed(4)}` : "$0");
const secs = (s: number) => (s >= 60 ? `${Math.floor(s / 60)} min ${Math.round(s % 60)} s` : `${s < 10 ? s.toFixed(1) : Math.round(s)} s`);

export function FinishShow({ name, plan, stages, live, failed, project, onOpen, onClose }: {
  name: string; plan: string[]; stages: Stage[]; live: boolean; failed: string | null; project: string | null;
  onOpen: () => void; onClose: () => void;
}) {
  // every planned stage, with what the server said about it so far (a stage it adds that was not planned, last)
  const rows = useMemo(() => {
    const byTitle = new Map(stages.map((s) => [s.title, s]));
    const out = plan.map((t) => ({ title: t, s: byTitle.get(t) ?? null }));
    stages.filter((s) => !plan.includes(s.title)).forEach((s) => out.push({ title: s.title, s }));
    return out;
  }, [plan, stages]);
  const total = Math.max(rows.length, 1);
  const done = rows.filter((r) => r.s?.state === "done").length;
  const running = rows.some((r) => r.s?.state === "running");
  const ok = !live && !failed && !!project;
  const p = ok ? 1 : (done + (running ? 0.5 : 0)) / total;
  const calls = stages.flatMap((s) => s.calls);
  const cost = calls.reduce((a, c) => a + (c.cost_usd || 0), 0);
  const now = rows.find((r) => r.s?.state === "running");

  // done: open the project on its own after a moment (the button does it at once)
  useEffect(() => {
    if (!ok) return;
    const t = setTimeout(onOpen, 1800);
    return () => clearTimeout(t);
  }, [ok]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    const k = (e: KeyboardEvent) => { if (e.key === "Escape" && !live) onClose(); };
    window.addEventListener("keydown", k);
    return () => window.removeEventListener("keydown", k);
  }, [live, onClose]);

  return createPortal(
    <div className="fin-scrim" role="dialog" aria-modal="true" aria-label={`Making ${name} a project`}>
      <div className={`fin-panel ai-edge${ok || failed ? "" : " live"}`}>
        <div className="fin-head">
          <div className="grow">
            <div className="panel-title" style={{ margin: 0 }}>{ok ? "Ready" : failed ? "Stopped" : "Making it a project"}</div>
            <h2>{name}</h2>
          </div>
          {!live && <button className="btn ghost icon sm" onClick={onClose} title="Close (Esc)" aria-label="Close"><X size={16} /></button>}
        </div>
        <Picture p={p} live={live} done={ok} />
        <div className="fin-bar" aria-hidden="true"><i style={{ width: `${Math.round(p * 100)}%` }} /></div>
        <div className="fin-now xs mute" aria-live="polite">
          {failed ? `Stopped: ${failed}` : ok ? "The knowledge graph and the digital twin are ready." : now ? `${now.title}…` : done ? "Working…" : "Starting…"}
          <span className="grow" />
          <span className="num">{done} of {total}</span>
          {calls.length > 0 && <span className="num"> · {calls.length} model call{calls.length > 1 ? "s" : ""} · {money(cost)}</span>}
        </div>
        <ol className="fin-steps">
          {rows.map(({ title, s }, i) => {
            const st = s?.state ?? "pending";
            const used = [...new Set((s?.calls ?? []).map((c) => c.model))];
            return (
              <li key={i} className={`fin-step ${st}`}>
                <span className="fin-icon">
                  {st === "running" ? <Spinner size={13} /> : st === "done" ? <Check size={14} /> : st === "failed" ? <CircleAlert size={14} /> : <Circle size={10} />}
                </span>
                <div className="grow" style={{ minWidth: 0 }}>
                  <div className="row" style={{ gap: 6 }}>
                    <span>{title}</span>
                    {s && (
                      <span className={`stage-by${s.by !== "rules" ? " ai" : ""}`}>
                        {s.by !== "rules" ? <Sparkles size={11} /> : <Cpu size={11} />} {used.length ? used.join(", ") : s.by}
                      </span>
                    )}
                  </div>
                  {s?.detail && st !== "pending" && <div className="xs mute ellipsis" title={s.detail}>{s.detail}</div>}
                </div>
                <span className="xs mute num">{s?.seconds != null ? secs(s.seconds) : ""}</span>
              </li>
            );
          })}
        </ol>
        <div className="fin-foot">
          {ok && <button className="btn primary" onClick={onOpen}>Open the project <ArrowRight size={14} /></button>}
          {ok && project && <Link className="btn" to={`/p/${project}/outputs`}>See the deliverables</Link>}
          {failed && <span className="small">Nothing was half written: the graph is written in one transaction.</span>}
          {!live && !ok && <button className="btn" onClick={onClose}>Close</button>}
          {live && <span className="xs mute">Each step is the real work, as it runs.</span>}
        </div>
      </div>
    </div>,
    document.body,
  );
}
