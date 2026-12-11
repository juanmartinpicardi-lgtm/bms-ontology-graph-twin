// The Equipment library's Logic tab: the typical control logic of one entry as a wiresheet
// (equipment_library/logic.py, GET /api/library/entries/{id}/logic). Inputs on the left are the entry's own sensors,
// blocks in the middle are the logic (PID loops, resets, enables, interlocks, alarms), outputs on the right are its
// commands. Every block cites its source (Guideline 36 section, the entry's own manual page, or our sequence) and its
// method (rule, model, human). A point the logic needs that the point list lacks shows as missing, never invented.
// Values are typical, adjustable values: nothing here is a reading and nothing is simulated.
import { useEffect, useMemo, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { ExternalLink, GitBranch, X } from "lucide-react";
import { get } from "../api/client";
import { Empty, ErrorNote, Method, Spinner, plural } from "../ui";
import "./logic.css";

type Cite = { key: string | null; ref: string; label: string; title: string; section?: string | null; url?: string | null;
  access?: string | null; file: string; document?: string; page?: number };
type LPoint = { i: number; name: string; object: string; class: string | null };
type LValue = {
  id: string; label: string; text: string; state: string; method: string; points: LPoint[]; source?: Cite | null;
  value?: string | number; unit?: string; note?: string; by?: string; date?: string; why?: string;
};
type LNode = {
  id: string; kind: "input" | "block" | "output"; label: string; text: string; in: string[]; col: number; row: number;
  state: string; if_fitted: boolean; method: string; points: LPoint[]; params: LValue[]; type?: string; type_label?: string;
  source?: Cite | null; roles?: string[]; confidence?: number; by?: string; date?: string; why?: string;
};
type Logic = {
  available: boolean; why?: string; entry: string; family: string; template: string | null; point_list: boolean; stand_in: boolean;
  sequence: { id: string; title: string; about: string; basis: Cite; variant: string | null; file: string; own_file: string | null };
  options: { id: string; label: string; state: "on" | "off" | "unknown"; without?: string | null; because: string[]; source: Cite | null }[];
  nodes: LNode[]; wires: { from: string; to: string }[]; columns: number; rows: number;
  dropped: { id: string; label: string; method: string; why: string; by?: string }[];
  counts: { bound: number; missing: number; optional: number; unknown: number; blocks: number; wires: number; system: number };
  values: string;
};

// the grid: one column per depth, one slot per node (a node sits near the middle of what feeds it, so a row may be a
// fraction); wires leave a node's right edge and land on the next one's left, at the slot's middle
const COL_W = 184, GAP_X = 52, ROW_H = 84, PAD = 14;
const H = (n: LNode) => (n.kind === "block" ? 76 : 60);
const KIND: Record<LNode["kind"], string> = { input: "Input", block: "Block", output: "Output" };
const val = (v: LValue) => `${String(v.value ?? "")}${v.unit ? ` ${v.unit}` : ""}`;
const STATE: Record<string, [label: string, tone: string, title: string]> = {
  bound: ["", "", "Bound to the entry's own point"],
  missing: ["missing", "bad", "The logic needs this point and the entry's point list does not have it"],
  optional: ["not in the list", "", "Not in the point list; the logic can do without it"],
  unknown: ["no point list yet", "", "The library has no point list for this model yet, so it cannot say"],
  system: ["from the system", "", "Comes from outside this unit: the schedule, the plant or the units it serves"],
  on_unit: ["on the unit", "accent", "Adjustable on the unit: the point list has this setpoint"],
  typical: ["typical", "", "A typical, adjustable value, not read from this unit"],
  set: ["set by a person", "accent", "A person changed this value for this entry"],
};

export function LogicTab({ id, onPoints }: { id: string; onPoints?: () => void }) {
  const { data, error, isLoading } = useQuery({ queryKey: ["library-logic", id], queryFn: () => get<Logic>(`/api/library/entries/${encodeURIComponent(id)}/logic`) });
  const [sel, setSel] = useState<string | null>(null);
  if (error) return <ErrorNote error={error} />;
  if (isLoading || !data) return <div className="card pad"><Spinner /></div>;
  if (!data.available) {
    return <div className="card lib-fill"><Empty icon={<GitBranch size={26} />} title="No known sequence for this one">{data.why} Its points and documents are on the other tabs.</Empty></div>;
  }
  return <Sheet d={data} sel={sel} onSel={setSel} onPoints={onPoints} />;
}

function Sheet({ d, sel, onSel, onPoints }: { d: Logic; sel: string | null; onSel: (id: string | null) => void; onPoints?: () => void }) {
  const byId = useMemo(() => Object.fromEntries(d.nodes.map((n) => [n.id, n])), [d]);
  const width = PAD * 2 + d.columns * COL_W + (d.columns - 1) * GAP_X;
  const height = PAD * 2 + d.rows * ROW_H;
  const at = (n: LNode) => ({ x: PAD + n.col * (COL_W + GAP_X), y: PAD + n.row * ROW_H + (ROW_H - H(n)) / 2, mid: PAD + n.row * ROW_H + ROW_H / 2 });
  const near = useMemo(() => {
    if (!sel) return null;
    const s = new Set([sel]);
    for (const w of d.wires) { if (w.from === sel) s.add(w.to); if (w.to === sel) s.add(w.from); }
    return s;
  }, [sel, d]);
  // fit the sheet to the panel's width, down to 60 %; past that it scrolls
  const box = useRef<HTMLDivElement>(null);
  const [avail, setAvail] = useState(0);
  useEffect(() => {
    const el = box.current;
    if (!el) return;
    const ro = new ResizeObserver(() => setAvail(el.clientWidth));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);
  const scale = avail ? Math.min(1, Math.max(0.6, (avail - 2) / width)) : 1;
  const c = d.counts;
  const picked = sel ? byId[sel] : null;
  const heads = Array.from({ length: d.columns }, (_, i) => (i === 0 ? "Inputs" : i === d.columns - 1 ? "Outputs" : i === 1 ? "Logic" : ""));
  return (
    <>
      <div className="small mute lib-caption">
        <span><b className="text2">{d.sequence.title}</b>, patterned on <CiteLink c={d.sequence.basis} />{d.sequence.variant && <> · {d.sequence.variant}</>}.</span>
        <span>
          {!d.point_list ? "No point list yet: the points it needs are shown, not bound."
            : `${plural(c.bound, "point")} bound${c.missing ? `, ${c.missing} missing` : ""}${c.optional ? `, ${c.optional} optional not in the list` : ""}.`}
        </span>
        <span>Values are typical and adjustable, not this unit's; nothing is simulated.</span>
      </div>
      <div className="lg-wrap">
        <div className="card lg-sheet" role="region" aria-label="Wiresheet" ref={box}>
          <div style={{ width: width * scale, height: (height + 28) * scale }}>
          <div style={{ width, transform: scale < 1 ? `scale(${scale})` : undefined, transformOrigin: "0 0" }}>
          <div className="lg-cols" style={{ width }}>
            {heads.map((h, i) => <span key={i} style={{ left: PAD + i * (COL_W + GAP_X), width: COL_W }}>{h}</span>)}
          </div>
          <div className="lg-canvas" style={{ width, height }} data-voice="Clear the selection" onClick={() => onSel(null)}>
            <svg width={width} height={height} className="lg-wires" aria-hidden>
              {d.wires.map((w) => {
                const a = byId[w.from], b = byId[w.to];
                const p = at(a), q = at(b);
                const x1 = p.x + COL_W, y1 = p.mid, x2 = q.x, y2 = q.mid, mx = (x1 + x2) / 2;
                const lit = near ? near.has(w.from) && near.has(w.to) && (w.from === sel || w.to === sel) : false;
                const off = ["missing", "unknown", "optional"].includes(a.state) || a.if_fitted || b.if_fitted;
                return <path key={`${w.from}>${w.to}`} d={`M${x1},${y1} C${mx},${y1} ${mx},${y2} ${x2},${y2}`}
                  className={`${lit ? "lit" : ""}${off ? " off" : ""}${near && !lit ? " dim" : ""}`} />;
              })}
            </svg>
            {d.nodes.map((n) => {
              const p = at(n);
              const [label, tone, title] = STATE[n.state] ?? ["", "", ""];
              const cls = ["lg-node", n.kind, n.state, n.if_fitted ? "fitted" : "", sel === n.id ? "on" : "", near && !near.has(n.id) ? "dim" : ""].join(" ");
              return (
                <button key={n.id} className={cls} style={{ left: p.x, top: p.y, width: COL_W, height: H(n) }}
                  onClick={(ev) => { ev.stopPropagation(); onSel(sel === n.id ? null : n.id); }}
                  aria-label={`${KIND[n.kind]} ${n.label}`} title={n.text || n.label}>
                  <span className="lg-k">
                    {n.kind === "block" ? n.type_label : KIND[n.kind]}
                    {n.kind === "block" && n.method !== "rule" && <Method m={n.method} />}
                  </span>
                  <span className="lg-l">{n.label}</span>
                  <span className="lg-s">
                    {n.points.length ? <span className="ellipsis">{n.points[0].name}{n.points.length > 1 ? ` +${n.points.length - 1}` : ""}</span>
                      : n.kind === "block" ? <span className="ellipsis">{n.source?.label}</span> : null}
                    {label && <span className={`lg-tag ${tone}`} title={title}>{label}</span>}
                    {n.if_fitted && <span className="lg-tag" title="Drawn if the unit has this option: its point list does not say yet">if fitted</span>}
                  </span>
                  {n.kind === "block" && (
                    <span className="lg-v mono" title={n.params.map((v) => `${v.label}: ${val(v)}`).join("\n")}>
                      {n.params.map(val).join(" · ")}
                    </span>
                  )}
                </button>
              );
            })}
          </div>
          </div>
          </div>
        </div>
        <aside className="card lg-side" aria-label="Details">
          {picked ? <Detail n={picked} d={d} byId={byId} onSel={onSel} onPoints={onPoints} /> : <Overview d={d} />}
        </aside>
      </div>
    </>
  );
}

function CiteLink({ c }: { c?: Cite | null }) {
  if (!c) return <span className="faint">no source</span>;
  const title = [c.title, c.access === "paid" ? "A paid standard: the words here are ours, not quoted" : "", c.file].filter(Boolean).join(" · ");
  return c.url ? <a className="link" href={c.url} target="_blank" rel="noreferrer" title={title}>{c.label}</a> : <span title={title}>{c.label}</span>;
}

function Overview({ d }: { d: Logic }) {
  return (
    <div className="lg-side-body">
      <div className="panel-title">About this sequence</div>
      <p className="small text2">{d.sequence.about}</p>
      {d.options.length > 0 && <>
        <div className="panel-title">Options</div>
        <div className="lg-opts">
          {d.options.map((o) => (
            <div key={o.id} className="lg-opt">
              <span className={`badge ${o.state === "on" ? "accent" : ""}`}>{o.state === "on" ? "has it" : o.state === "off" ? "no" : "not known"}</span>
              <span className="small">{o.label}
                <span className="xs mute"> · {o.state === "on" ? `from ${o.because.join(", ")}` : o.state === "off" ? o.without ?? "not in its point list" : "drawn dashed, if fitted"}</span>
              </span>
            </div>
          ))}
        </div>
      </>}
      {d.dropped.length > 0 && <>
        <div className="panel-title">Not used on this unit</div>
        <ul className="lg-list small">
          {d.dropped.map((x) => <li key={x.id}><b className="text2">{x.label}</b> <span className="mute">· {x.why}{x.by ? ` (${x.by})` : ""}</span></li>)}
        </ul>
      </>}
      <div className="panel-title">How to read it</div>
      <ul className="lg-list small mute">
        <li>Inputs on the left are the unit's sensors; outputs on the right are its commands. Click a box for its source.</li>
        <li><span className="lg-swatch missing" /> missing: the logic needs it and the point list lacks it. <span className="lg-swatch fitted" /> dashed: not known yet.</li>
        <li>Every block is <Method m="rule" /> from <span className="mono xs">{d.sequence.file}</span>{d.sequence.own_file ? <>, with this entry's own changes in <span className="mono xs">{d.sequence.own_file}</span></> : null}. A block a model read from the unit's manual says <Method m="llm" />; one a person changed says <Method m="human" />.</li>
      </ul>
    </div>
  );
}

function Detail({ n, d, byId, onSel, onPoints }: { n: LNode; d: Logic; byId: Record<string, LNode>; onSel: (id: string | null) => void; onPoints?: () => void }) {
  const from = n.in.map((i) => byId[i]).filter(Boolean);
  const to = d.wires.filter((w) => w.from === n.id).map((w) => byId[w.to]);
  const [label, tone] = STATE[n.state] ?? ["", ""];
  return (
    <div className="lg-side-body">
      <div className="row" style={{ alignItems: "flex-start" }}>
        <div className="grow" style={{ minWidth: 0 }}>
          <div className="xs mute">{n.kind === "block" ? n.type_label : KIND[n.kind]}</div>
          <h3 style={{ margin: "2px 0 4px", fontSize: "var(--fs-md)" }}>{n.label}</h3>
        </div>
        <button className="btn ghost icon sm" onClick={() => onSel(null)} aria-label="Close the details"><X size={15} /></button>
      </div>
      <div className="row wrap" style={{ gap: 6 }}>
        {n.kind === "block" && <Method m={n.method} />}
        {label && <span className={`badge ${tone}`}>{label}</span>}
        {n.if_fitted && <span className="badge">if fitted</span>}
      </div>
      {n.text && <p className="small text2">{n.text}</p>}
      <dl className="kv">
        {n.source && <><dt>Source</dt><dd><CiteLink c={n.source} />{n.source.title && n.source.ref !== "document" && <span className="mute"> · {n.source.title}</span>}
          {n.source.url && <ExternalLink size={12} style={{ marginLeft: 4, verticalAlign: -1 }} />}</dd></>}
        {n.method === "llm" && n.confidence != null && <><dt>Confidence</dt><dd>{Math.round(n.confidence * 100)}%</dd></>}
        {n.method === "human" && <><dt>Changed by</dt><dd>{n.by}{n.date ? ` · ${n.date}` : ""}{n.why ? <span className="mute"> · {n.why}</span> : null}</dd></>}
        {n.roles && n.roles.length > 0 && <><dt>Template slot</dt><dd className="mono xs">{n.roles.join(", ")}</dd></>}
      </dl>
      {n.params.length > 0 && (
        <div>
          <div className="panel-title">Values</div>
          <div className="lg-vals">
            {n.params.map((v) => {
              const [vl, vt, vtitle] = STATE[v.state] ?? ["", "", ""];
              return (
                <div key={v.id} className="lg-val">
                  <div className="row" style={{ gap: 6 }}>
                    <span className="small grow">{v.label}</span>
                    <b className="mono small">{val(v)}</b>
                  </div>
                  <div className="row wrap xs mute" style={{ gap: 6 }}>
                    {vl && <span className={`lg-tag ${vt}`} title={vtitle}>{vl}</span>}
                    {v.method !== "rule" && <Method m={v.method} />}
                    <CiteLink c={v.source} />
                    {v.points.length > 0 && <span>· on the unit as {v.points.map((p) => p.name).join(", ")}</span>}
                    {v.method === "human" && <span>· {v.by}{v.date ? `, ${v.date}` : ""}{v.why ? `: ${v.why}` : ""}</span>}
                  </div>
                  {v.note && <div className="xs mute">{v.note}</div>}
                </div>
              );
            })}
          </div>
        </div>
      )}
      {(n.kind === "input" || n.kind === "output") && (
        <div>
          <div className="panel-title">The unit's points</div>
          {n.points.length ? (
            <ul className="lg-list small">
              {n.points.map((p) => <li key={p.i}>{p.name} {p.object && <span className="mono xs mute">{p.object}</span>} {p.class && <span className="xs mute">· {p.class.replace(/_/g, " ")}</span>}</li>)}
            </ul>
          ) : <p className="small mute">{n.state === "system" ? "None: it comes from outside this unit." : n.state === "unknown" ? "The library has no point list for this model yet." : n.state === "missing" ? "None in its point list. The logic needs one: nothing is invented in its place." : "None in its point list."}</p>}
          {n.points.length > 0 && onPoints && <button className="btn ghost sm" onClick={onPoints}>Open the point list</button>}
        </div>
      )}
      {from.length > 0 && <Links title="Reads from" items={from} onSel={onSel} />}
      {to.length > 0 && <Links title="Feeds" items={to} onSel={onSel} />}
    </div>
  );
}

function Links({ title, items, onSel }: { title: string; items: LNode[]; onSel: (id: string) => void }) {
  return (
    <div>
      <div className="panel-title">{title}</div>
      <div className="row wrap" style={{ gap: 6 }}>
        {items.map((x) => <button key={x.id} className="chip" onClick={() => onSel(x.id)}>{x.label}</button>)}
      </div>
    </div>
  );
}
