// Complete graph: what a complete, reliable building graph is, fact by fact, measured live on Alpha (the standard's
// own page, graph_standard.html, in a frame), then the SHACL check of each exported project from
// reports/shacl/<project>.json, which scripts/export_brick.py writes.
import { useEffect, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { ShieldCheck } from "lucide-react";
import { get } from "../../api/client";
import { useApp, usePublishScreen } from "../../state";
import { Empty, ErrorNote, Loading, Spinner } from "../../ui";
import { Chips, Kpis, Table } from "../shared/Table";
import { useGo } from "./Overview";

type Rule = { label: string; from: string; severity: string; checked: number; pass: number; fail: number; comment: string;
  failing: { id: string; label: string; class: string; why: string }[] };
type Scope = { scope: string; label: string; generated: string; engine: string; roundtrip_ok: boolean; nodes: number; edges: number;
  edges_left_out: Record<string, number>; building_rules: number; building_rules_failing: number; brick_violations: number;
  brick_warnings: number; rules: Rule[] };
type CompleteData = { project: string; project_label: string; mapped: boolean; refresh: string;
  reports: { name: string; label: string; project: string; scopes: Scope[] }[] };

/** A same-origin page in a frame as tall as its content, so the app's page scrolls (not the frame). */
function AutoFrame({ src, title, onEvent }: { src: string; title: string; onEvent?: (v: any) => void }) {
  const ref = useRef<HTMLIFrameElement>(null);
  const [h, setH] = useState(900);
  const [loaded, setLoaded] = useState(false);
  useEffect(() => {
    setLoaded(false);
  }, [src]);
  useEffect(() => {
    const on = (e: MessageEvent) => {
      if (e.source === ref.current?.contentWindow && e.data?.pm === "event") onEvent?.(e.data.value);
    };
    window.addEventListener("message", on);
    return () => window.removeEventListener("message", on);
  }, [onEvent]);
  const fit = () => {
    const doc = ref.current?.contentDocument;
    if (!doc) return;
    setH(Math.max(400, doc.documentElement.scrollHeight));
    const ro = new ResizeObserver(() => setH(Math.max(400, doc.documentElement.scrollHeight)));
    ro.observe(doc.body);
    setLoaded(true);
  };
  return (
    <div className="card" style={{ position: "relative", overflow: "hidden" }}>
      <iframe ref={ref} src={src} title={title} onLoad={fit} style={{ display: "block", width: "100%", height: h, border: 0 }} />
      {!loaded && <div className="row" style={{ position: "absolute", inset: 0, justifyContent: "center", background: "var(--surface)" }}><Spinner /> Measuring the graph…</div>}
    </div>
  );
}

export function Complete() {
  const { theme } = useApp();
  const go = useGo();
  usePublishScreen({ page: "complete", title: "Complete graph" });
  const { data, error, isLoading } = useQuery({ queryKey: ["overview-complete"], queryFn: () => get<CompleteData>("/api/overview/complete") });
  const [name, setName] = useState<string | null>(null);
  const [scope, setScope] = useState<string | null>(null);
  const [open, setOpen] = useState<string | null>(null);

  const rep = data?.reports.find((r) => r.name === (name ?? data.reports[0]?.name));
  const sc = rep?.scopes.find((s) => s.scope === (scope ?? rep.scopes[0]?.scope)) ?? rep?.scopes[0];

  return (
    <div className="page fade-in">
      <div className="page-head">
        <div className="grow">
          <h1>What a complete graph is</h1>
          <p>
            For agents to monitor, diagnose and act on a building, the graph must hold everything the building has
            (<b>complete</b>) and every fact in it must be trustworthy (<b>reliable</b>). This page defines both, fact by
            fact, and names the source of each one.
          </p>
        </div>
      </div>
      <AutoFrame key={theme} src={`/api/overview/complete/page?theme=${theme}`} title="Complete graph" onEvent={go} />
      <p className="small mute" style={{ margin: "8px 0 24px" }}>
        Today's status is measured live on {data?.project_label ?? "Alpha"}. Project documents are read by the guided
        setup (Projects › Add a building); sources marked “next” arrive with the Niagara and CPO Studio adapters; “later”
        with live data and the site team.
      </p>

      <div className="card pad">
        <div className="row" style={{ gap: 8, marginBottom: 6 }}>
          <ShieldCheck size={18} strokeWidth={1.6} />
          <h2 style={{ fontSize: "var(--fs-lg)", fontWeight: 400 }}>SHACL check of the export</h2>
        </div>
        <p className="mute small" style={{ marginBottom: 14, maxWidth: 820 }}>
          Each project is exported as Brick Turtle and checked against Brick 1.4.4's own shapes and our building rules
          (<code>knowledge_model/shapes/</code>). A failure is a gap in the graph to fix in the data or the readers, never by
          loosening a rule.
        </p>
        {error ? <ErrorNote error={error} /> : isLoading || !data ? <Loading what="Reading the SHACL reports" /> : !rep || !sc ? (
          <Empty icon={<ShieldCheck size={22} />} title="No SHACL report yet">
            Run <code>.venv/bin/python scripts/export_brick.py alpha</code> (and <code>troop_d</code>).
          </Empty>
        ) : (
          <>
            <div className="row wrap" style={{ gap: 18, marginBottom: 14 }}>
              <Chips value={rep.name} onChange={(k) => { setName(k); setScope(null); setOpen(null); }}
                options={data.reports.map((r) => [r.name, r.label] as [string, string])} />
              <Chips value={sc.scope} onChange={(k) => { setScope(k); setOpen(null); }}
                options={rep.scopes.map((s) => [s.scope, s.label] as [string, string])} />
            </div>
            <Kpis items={[
              [sc.nodes.toLocaleString(), "Nodes exported"],
              [sc.edges.toLocaleString(), "Edges exported"],
              [`${sc.building_rules - sc.building_rules_failing} / ${sc.building_rules}`, "Building rules passing"],
              [sc.brick_violations.toLocaleString(), "Brick violations", `${sc.brick_warnings} warnings besides`],
            ]} />
            <p className="xs mute" style={{ margin: "10px 0 12px" }}>
              {rep.project} · {sc.scope} · {sc.engine} · {sc.generated} ·{" "}
              {sc.roundtrip_ok ? "round trip ok" : <span style={{ color: "var(--bad)" }}>round trip MISMATCH</span>}
              {Object.keys(sc.edges_left_out).length > 0 && (
                <> · left out because an end is not exported: {Object.entries(sc.edges_left_out).map(([r, n]) => `${n} ${r}`).join(", ")}</>
              )}
            </p>
            <Table rows={sc.rules} rowKey={(r) => r.label} onPick={(r) => setOpen(open === r.label ? null : r.label)} picked={open}
              cols={[
                { key: "label", label: "Rule" }, { key: "from", label: "From" }, { key: "severity", label: "Severity" },
                { key: "checked", label: "Checked", num: true }, { key: "pass", label: "Pass", num: true },
                { key: "fail", label: "Fail", num: true, render: (r) => <span style={{ color: r.fail ? "var(--bad)" : undefined }}>{r.fail}</span> },
              ]} />
            {sc.rules.filter((r) => r.fail > 0 && (open === null || open === r.label)).map((r) => (
              <details key={r.label} open={open === r.label} style={{ marginTop: 12 }}>
                <summary className="small" style={{ cursor: "pointer" }}><b>{r.label}</b> · {r.fail} of {r.checked} fail</summary>
                {r.comment && <p className="xs mute" style={{ margin: "6px 0" }}>{r.comment}</p>}
                <Table rows={r.failing} rowKey={(f) => f.id} cols={[
                  { key: "id", label: "Node" }, { key: "label", label: "Label" }, { key: "class", label: "Class" }, { key: "why", label: "Why" },
                ]} />
                {r.fail > r.failing.length && <p className="xs mute">The first {r.failing.length} of {r.fail}, as the report keeps them.</p>}
              </details>
            ))}
            <p className="xs mute" style={{ marginTop: 12 }}>Refresh with <code>{data.refresh}</code>.</p>
          </>
        )}
      </div>
    </div>
  );
}
