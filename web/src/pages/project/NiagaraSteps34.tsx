// Niagara steps 3 and 4 (D8): wiresheet logic per unit, made from the building's sequences, and a Px / HTML5 graphic
// per unit bound to the station's point ords. Both are generated files (Outputs), checked here without Workbench.
// Every block shows the sequence statement it came from; a block resting on a default says so.
import { useMemo, useState } from "react";
import { Link } from "react-router";
import { useQuery } from "@tanstack/react-query";
import { CheckCircle2, Download, ExternalLink, Search, Workflow, XCircle } from "lucide-react";
import { enc, get } from "../../api/client";
import type { NiagaraCheck, NiagaraFact, NiagaraSteps34, NiagaraUnitDetail } from "../../api/types";
import { useApp } from "../../state";
import { ErrorNote, Loading, Spinner, ViewerFrame } from "../../ui";

const DEFAULTS = new Set(["g36", "library"]);

export function Steps34Card({ project, base }: { project: string; base: string }) {
  const { data, error, isLoading } = useQuery({
    queryKey: ["niagara-steps34", project], queryFn: () => get<NiagaraSteps34>(`${base}/steps34`), staleTime: 60_000,
  });
  const [q, setQ] = useState("");
  const [picked, setPicked] = useState<string | null>(null);
  const units = useMemo(() => {
    if (!data?.ready) return [];
    const m = new Map<string, { tag: string; blocks: number; points: number }>();
    data.logic.units.forEach((u) => m.set(u.tag, { tag: u.tag, blocks: u.blocks, points: 0 }));
    data.graphics.units.forEach((g) => {
      const u = m.get(g.unit) ?? { tag: g.unit, blocks: 0, points: 0 };
      u.points += g.points;
      m.set(g.unit, u);
    });
    return [...m.values()];
  }, [data]);

  if (error) return <ErrorNote error={error} />;
  if (isLoading || !data) return <div className="card pad"><Loading what="Building the wiresheet logic and graphics" /></div>;
  if (!data.ready) return null;
  const lg = data.logic.summary;
  const gx = data.graphics.summary;
  const shown = units.filter((u) => !q || u.tag.toLowerCase().includes(q.toLowerCase()));
  const current = picked ?? units.find((u) => u.tag.toUpperCase().startsWith("AHU"))?.tag ?? units[0]?.tag ?? null;
  const ok = data.logic.checks.ok && data.graphics.checks.ok;

  return (
    <section style={{ marginTop: 18 }}>
      <div className="card pad col" style={{ gap: 12 }}>
        <div className="row wrap" style={{ gap: 8 }}>
          <Workflow size={18} className="mute" />
          <b className="grow">Wiresheet logic and graphics (steps 3 and 4)</b>
          <span className={`badge ${ok ? "good" : "bad"}`}>{ok ? "All checks pass" : "A check failed"}</span>
          <Link className="btn sm" to={`/p/${project}/outputs`}><Download size={14} /> Download in Deliverables</Link>
        </div>
        <div className="xs mute">
          Built on the station above ({data.built_from}). Each unit gets a <code>Logic</code> folder of kitControl blocks
          linked to its points, made from its sequence of operation; each block carries the statement it came from.
          Each unit also gets a Px graphic and an HTML5 page bound to its point ords.
        </div>
        <div className="kpis">
          <div className="kpi"><b>{lg.units}</b><span>units with logic</span></div>
          <div className="kpi"><b>{lg.blocks.toLocaleString()}</b><span>blocks</span></div>
          <div className="kpi"><b>{lg.links.toLocaleString()}</b><span>links ({lg.to_points.toLocaleString()} to points)</span></div>
          <div className="kpi"><b>{lg.setpoints}</b><span>setpoints</span></div>
          <div className="kpi"><b>{lg.on_defaults}</b><span>blocks on defaults only</span></div>
          <div className="kpi"><b style={{ color: lg.open_inputs ? "var(--warn)" : undefined }}>{lg.open_inputs}</b><span>inputs left open</span></div>
          <div className="kpi"><b style={{ color: lg.proposed ? "var(--warn)" : undefined }}>{lg.proposed}</b><span>blocks from a proposed sequence</span></div>
          <div className="kpi"><b>{gx.units}</b><span>graphics ({gx.points.toLocaleString()} bound points)</span></div>
        </div>
        <Checks prefix="Logic" checks={data.logic.checks.checks} />
        <Checks prefix="Graphics" checks={data.graphics.checks.checks} />
        {data.notes.map((n) => <div key={n} className="xs mute">{n}</div>)}
        <div className="xs mute">
          Checked here without Workbench: the files unzip and parse, every link joins slots that exist, the logic reads
          back the same, and every graphic ord is a point of the station. Opening them in Workbench is the test pack's point 6.
        </div>

        <div className="row wrap" style={{ gap: 8 }}>
          <span className="panel-title grow">Units</span>
          <div className="input-icon" style={{ width: 220 }}>
            <Search size={14} />
            <input className="input" placeholder="Find a unit" value={q} onChange={(e) => setQ(e.target.value)} />
          </div>
        </div>
        <div className="row wrap" style={{ gap: 6, maxHeight: 132, overflow: "auto" }}>
          {shown.map((u) => (
            <button key={u.tag} className={`chip${current === u.tag ? " on" : ""}`} onClick={() => setPicked(u.tag)}
              title={u.blocks ? `${u.blocks} blocks` : `${u.points} points on its graphic, no logic`}>
              {u.tag} <span className="n">{u.blocks || u.points}</span>
            </button>
          ))}
          {shown.length === 0 && <span className="xs mute">No unit matches “{q}”.</span>}
        </div>
        {current && <UnitPanel key={current} base={base} tag={current} />}
      </div>
    </section>
  );
}

function Checks({ prefix, checks }: { prefix: string; checks: NiagaraCheck[] }) {
  return (
    <table className="plain">
      <tbody>
        {checks.map((c) => (
          <tr key={c.id}>
            <td style={{ width: 22 }}>{c.ok ? <CheckCircle2 size={15} style={{ color: "var(--good)" }} /> : <XCircle size={15} style={{ color: "var(--bad)" }} />}</td>
            <td><span className="mute">{prefix}:</span> {c.title}</td>
            <td className="xs mute">{c.ok ? "" : `${c.count} problem${c.count === 1 ? "" : "s"}: ${c.problems.slice(0, 2).join("; ")}`}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function where(c: NiagaraFact["cites"][number]): string {
  return [c.file, c.sheet, c.page != null ? `p. ${c.page}` : null, c.section ? `§${c.section}` : null]
    .filter(Boolean).join(" · ");
}

function FactLine({ f }: { f: NiagaraFact | undefined }) {
  if (!f) return null;
  const c = f.cites[0];
  return (
    <div style={{ marginBottom: 4 }}>
      <div className="small">
        {f.text}{f.shown ? <>: <b>{f.shown}</b></> : null}{" "}
        {DEFAULTS.has(f.source) && <span className="badge" title="No statement in the sequence: the Guideline 36 or library default">default</span>}
      </div>
      {c?.text && (
        <div className="xs mute" title={where(c)}>
          “{c.text.length > 220 ? `${c.text.slice(0, 220)}…` : c.text}” {where(c) && <span>({where(c)})</span>}
        </div>
      )}
    </div>
  );
}

function UnitPanel({ base, tag }: { base: string; tag: string }) {
  const { theme } = useApp();
  const { data, error, isLoading } = useQuery({
    queryKey: ["niagara-unit", base, tag], queryFn: () => get<NiagaraUnitDetail>(`${base}/steps34/units/${enc(tag)}`),
  });
  const [graphic, setGraphic] = useState(0);
  if (error) return <ErrorNote error={error} />;
  if (isLoading || !data) return <div className="row small mute" style={{ gap: 6 }}><Spinner size={14} /> Reading {tag}…</div>;
  const lg = data.logic;
  const g = data.graphics[Math.min(graphic, data.graphics.length - 1)];

  return (
    <div className="col" style={{ gap: 12 }}>
      {lg ? (
        <>
          <div className="row wrap" style={{ gap: 8 }}>
            <b>{tag}</b>
            <span className="badge">{lg.system}</span>
            {lg.status === "proposed" && <span className="badge warn" title="The sequence these blocks come from is not confirmed yet">proposed</span>}
            <span className="xs mute grow">
              {lg.status === "default" || !lg.sequence ? "no sequence of operation: defaults only" : `from the sequence “${lg.sequence}”`} · <code>{lg.folder}</code>
            </span>
            <span className="xs mute">{lg.blocks.length} blocks · {lg.links.length} links</span>
          </div>
          <div style={{ maxHeight: 420, overflow: "auto", border: "1px solid var(--line-strong)", borderRadius: "var(--r)" }}>
            <table className="plain">
              <thead><tr><th>Block</th><th>Made from</th><th>Set</th></tr></thead>
              <tbody>
                {lg.blocks.map((b) => (
                  <tr key={b.path}>
                    <td style={{ verticalAlign: "top" }}>
                      <div><b>{b.name}</b> {b.status !== "confirmed" && <span className="badge warn">{b.status}</span>}</div>
                      <div className="xs mute">{b.type}</div>
                    </td>
                    <td style={{ verticalAlign: "top" }}>{b.facts.map((f) => <FactLine key={f} f={lg.facts[f]} />)}</td>
                    <td className="xs" style={{ verticalAlign: "top", whiteSpace: "nowrap" }}>
                      {Object.entries(b.props).map(([k, v]) => <div key={k}>{k} = {v}</div>)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {(lg.open_inputs.length > 0 || lg.not_generated.length > 0 || lg.outputs_not_linked.length > 0) && (
            <details>
              <summary className="small">
                Left out: {lg.open_inputs.length} open inputs, {lg.outputs_not_linked.length} outputs not linked,{" "}
                {lg.not_generated.length} facts with no block
              </summary>
              <ul className="xs" style={{ margin: "6px 0 0", paddingLeft: 18 }}>
                {lg.open_inputs.map((o) => <li key={`i-${o.block}-${o.input}`}><b>{o.block}.{o.input}</b>: {o.why}</li>)}
                {lg.outputs_not_linked.map((o) => <li key={`o-${o.block}-${o.to}`}><b>{o.block}</b> → {o.to}: {o.why}</li>)}
                {lg.not_generated.map((o) => <li key={`n-${o.fact}`}><b>{o.text || o.fact}</b>{o.shown ? ` (${o.shown})` : ""}: {o.why}</li>)}
              </ul>
            </details>
          )}
        </>
      ) : (
        <div className="xs mute">{tag}: no logic (no recipe for its kind of unit, or no sequence runs it). Its graphic is below.</div>
      )}

      {g && (
        <>
          <div className="row wrap" style={{ gap: 8 }}>
            <span className="panel-title grow">Graphic{g.template ? ` (template ${g.template})` : ""}: {g.points} bound points</span>
            {data.graphics.length > 1 && (
              <div className="row" style={{ gap: 6 }} title="This unit has more than one equipment folder, so more than one graphic">
                {data.graphics.map((x, i) => <button key={x.file} className={`chip${i === graphic ? " on" : ""}`} onClick={() => setGraphic(i)}>{x.file}</button>)}
              </div>
            )}
            <a className="btn sm" href={`${base}/graphics/${enc(g.file)}.html`} target="_blank" rel="noreferrer"><ExternalLink size={14} /> HTML5 page</a>
            <a className="btn sm" href={`${base}/graphics/${enc(g.file)}.px`} download={`${g.file}.px`}><Download size={14} /> Px</a>
          </div>
          <div className="col" style={{ height: 460 }}>
            <ViewerFrame src={`${base}/graphics/${enc(g.file)}.html?theme=${theme}`} title={`${tag} graphic`} />
          </div>
          <div className="xs mute">
            Shown here without a station, so values read “not connected”. Opened from the station, the page binds each
            value to its ord through BajaScript.
          </div>
        </>
      )}
    </div>
  );
}
