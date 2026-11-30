// Tribal knowledge, shared: what engineers know about a building or a contractor that is written down nowhere. The
// conventions the curator proposes from repeated review fixes wait here for a person (approve or reject, as the
// signed-in person; api/tribal.py records each decision in their journal), with the ones people approved, what is
// captured per project, and the conventions in use. One project's own page is This project › Tribal knowledge.
import { useState } from "react";
import { Link } from "react-router";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, Inbox, RefreshCw, ScanSearch, X } from "lucide-react";
import { get, send } from "../../api/client";
import { useActiveProject } from "../../shell/Shell";
import { useApp, usePublishScreen } from "../../state";
import { Empty, ErrorNote, Loading, Spinner } from "../../ui";
import { Chips, Table } from "./Table";

export type Proposal = { id: string; project: string; project_label: string; scope: string; title: string; why: string; phrased_by: string;
  rule: { says: string; class: string; template?: string | null; instead_of?: string | null };
  evidence: { point: string; was: string | null; fixed_to: string; by: string; equipment: string }[];
  would_change: number; examples: string[]; dropped: number };
type Shared = { where: Record<string, string>[]; proposals: Proposal[]; min_fixes: number; learned: Record<string, any>[];
  captured: { project: string; label: string; human_decisions: number; fixes: number; active_notes: number; conventions: string }[];
  conventions: Record<string, any>[]; convention_problems: string[]; mapped: string[] };
type Tab = "proposed" | "learned" | "captured" | "conventions";

export function Tribal() {
  usePublishScreen({ page: "tribal", title: "Tribal knowledge" });
  const qc = useQueryClient();
  const { toast } = useApp();
  const project = useActiveProject();
  const { data, error, isLoading } = useQuery({ queryKey: ["tribal"], queryFn: () => get<Shared>("/api/tribal") });
  const [tab, setTab] = useState<Tab>("proposed");
  const scan = useMutation({
    mutationFn: () => send<{ waiting: number }>("POST", "/api/tribal/scan"),
    onSuccess: (r) => { qc.invalidateQueries({ queryKey: ["tribal"] }); toast(`${r.waiting} proposal${r.waiting === 1 ? "" : "s"} waiting`); },
    onError: (e) => toast(`Could not look for patterns: ${(e as Error).message}`),
  });
  const remap = useMutation({
    mutationFn: () => send<{ mapped: string[] }>("POST", "/api/tribal/remap"),
    onSuccess: (r) => { qc.invalidateQueries(); toast(`Mapped ${r.mapped.length} project${r.mapped.length === 1 ? "" : "s"} again with the approved conventions`); },
    onError: (e) => toast(`Not mapped: ${(e as Error).message}`),
  });
  if (error) return <div className="page"><ErrorNote error={error} /></div>;
  if (isLoading || !data) return <Loading what="Reading the tribal knowledge" />;

  return (
    <div className="page fade-in">
      <div className="page-head">
        <div className="grow">
          <h1>Tribal knowledge</h1>
          <p>What engineers know about a building or a contractor that is written down nowhere. Captured, it makes the next mapping
            better and gives agents the context people have.</p>
        </div>
      </div>

      <div className="card" style={{ marginBottom: 16 }}>
        <div className="card-head"><h3 className="grow">Where it lives</h3>
          {project && <Link className="link small" to={`/p/${project}/project-tribal`}>This project's notes and rules</Link>}</div>
        <div style={{ padding: "4px 16px 12px" }}>
          <Table rows={data.where} cols={[{ key: "kind", label: "Kind" }, { key: "example", label: "Example" }, { key: "scope", label: "Scope" },
            { key: "changes_mapping", label: "Changes the mapping?" }]} />
        </div>
      </div>

      <div className="row wrap" style={{ gap: 12, marginBottom: 12 }}>
        <Chips value={tab} onChange={setTab} options={[
          ["proposed", "Proposed", data.proposals.length], ["learned", "Learned", data.learned.length],
          ["captured", "Captured", data.captured.length], ["conventions", "Conventions", data.conventions.length],
        ]} />
        <span className="grow" />
        {tab === "proposed" && (
          <button className="btn sm" disabled={scan.isPending} onClick={() => scan.mutate()}
            title="Scan every project's review fixes now (rules; a model phrases them when AI is on)">
            {scan.isPending ? <Spinner size={14} /> : <ScanSearch size={14} />} Look for patterns
          </button>
        )}
        {tab === "learned" && data.learned.length > 0 && data.mapped.length > 0 && (
          <button className="btn sm" disabled={remap.isPending} onClick={() => remap.mutate()} title={`Apply the approved conventions to ${data.mapped.join(", ")}`}>
            {remap.isPending ? <Spinner size={14} /> : <RefreshCw size={14} />} Re-run the mapper now
          </button>
        )}
      </div>

      {tab === "proposed" && (
        <>
          <p className="small mute" style={{ marginBottom: 10, maxWidth: 900 }}>
            When people make the same fix twice in review (same class change, names sharing a word, same kind of equipment), the curator
            proposes a convention. Nothing changes until a person approves it; then it is saved under <code>knowledge/skills/</code> and the
            next run applies it, never over a person's decision.
          </p>
          {data.proposals.length === 0 ? (
            <Empty icon={<Inbox size={22} />} title="Nothing waiting">Fix points in review; a pattern needs at least {data.min_fixes} fixes of the same kind.</Empty>
          ) : (
            <div style={{ display: "grid", gap: 12 }}>{data.proposals.map((p) => <ProposalCard key={p.id} p={p} />)}</div>
          )}
        </>
      )}
      {tab === "learned" && (
        <div className="card pad">
          {data.learned.length > 0 && <p className="small mute" style={{ marginBottom: 8 }}>Approved by people, saved under
            knowledge/skills/&lt;scope&gt;/learned-conventions-*/. Points they decide carry the id in their provenance (method rule).</p>}
          <Table rows={data.learned} empty="None approved yet." />
        </div>
      )}
      {tab === "captured" && (
        <div className="card pad">
          <p className="small mute" style={{ marginBottom: 8 }}>Every review decision is tribal knowledge for that one point; repeated ones become proposals.</p>
          <Table rows={data.captured} rowKey={(r) => r.project} cols={[
            { key: "label", label: "Project", render: (r) => <Link className="link" to={`/p/${r.project}/project-tribal`}>{r.label}</Link> },
            { key: "human_decisions", label: "Human decisions", num: true }, { key: "fixes", label: "Fixes", num: true },
            { key: "active_notes", label: "Active notes", num: true }, { key: "conventions", label: "Conventions" },
          ]} />
        </div>
      )}
      {tab === "conventions" && (
        <div className="card pad">
          <p className="small mute" style={{ marginBottom: 8 }}>Files under conventions/ and skills' rules under knowledge/skills/, layered knowledge model ←
            contractor ← customer ← site (conventions/projects.yaml says which apply where).</p>
          {data.convention_problems.length > 0 && <div className="note bad" style={{ marginBottom: 8 }}>{data.convention_problems.join("; ")}</div>}
          <Table rows={data.conventions} empty="None yet." />
        </div>
      )}
    </div>
  );
}

function ProposalCard({ p }: { p: Proposal }) {
  const qc = useQueryClient();
  const { toast } = useApp();
  const [why, setWhy] = useState("");
  const done = () => { qc.invalidateQueries({ queryKey: ["tribal"] }); qc.invalidateQueries({ queryKey: ["project-tribal"] }); };
  const approve = useMutation({
    mutationFn: () => send<{ message: string }>("POST", `/api/tribal/proposals/${encodeURIComponent(p.id)}/approve`),
    onSuccess: (r) => { done(); toast(r.message); },
    onError: (e) => toast(`Not approved: ${(e as Error).message}`),
  });
  const reject = useMutation({
    mutationFn: () => send("POST", `/api/tribal/proposals/${encodeURIComponent(p.id)}/reject`, { why }),
    onSuccess: () => { done(); toast("Rejected. The curator keeps the reason and will not propose it again."); },
    onError: (e) => toast(`Not rejected: ${(e as Error).message}`),
  });
  const busy = approve.isPending || reject.isPending;
  return (
    <div className="card">
      <div className="card-head">
        <div className="grow">
          <div style={{ fontWeight: 500 }}>{p.title}</div>
          <div className="xs mute">{p.id} · {p.project_label} → {p.scope} · phrased by {p.phrased_by}</div>
        </div>
        <span className="badge violet">proposed</span>
      </div>
      <div style={{ padding: "12px 16px", display: "grid", gap: 10 }}>
        <p className="small text2">{p.why}</p>
        <code className="small" style={{ display: "block", padding: "6px 10px", background: "var(--surface-3)", borderRadius: "var(--r)" }}>
          {p.rule.says} → {p.rule.class}{p.rule.template && `   (on ${p.rule.template})`}{p.rule.instead_of && `   instead of ${p.rule.instead_of}`}
        </code>
        <div style={{ display: "grid", gridTemplateColumns: "minmax(0, 1.4fr) minmax(0, 1fr)", gap: 16 }}>
          <div>
            <div className="panel-title" style={{ marginBottom: 4 }}>Evidence: {p.evidence.length} fixes</div>
            <Table rows={p.evidence} cols={[{ key: "point", label: "Point" }, { key: "was", label: "Was" }, { key: "fixed_to", label: "Fixed to" },
              { key: "by", label: "By" }, { key: "equipment", label: "Equipment" }]} />
          </div>
          <div className="small">
            <div className="panel-title" style={{ marginBottom: 4 }}>Would change {p.would_change} other points now</div>
            {p.examples.length > 0 && <p className="xs mute">{p.examples.map((x) => `“${x}”`).join(", ")}</p>}
            {p.dropped > 0 && <p className="xs mute">{p.dropped} broader pattern(s) left out: they contradict a person's decision.</p>}
          </div>
        </div>
        <div className="row wrap" style={{ gap: 8 }}>
          <button className="btn primary sm" disabled={busy} onClick={() => approve.mutate()}><Check size={14} /> Approve</button>
          <button className="btn danger sm" disabled={busy} onClick={() => reject.mutate()}><X size={14} /> Reject</button>
          <input className="input grow" style={{ minWidth: 220 }} value={why} onChange={(e) => setWhy(e.target.value)} placeholder="Why not? (kept with the rejection)" />
          {busy && <Spinner size={14} />}
        </div>
      </div>
    </div>
  );
}
