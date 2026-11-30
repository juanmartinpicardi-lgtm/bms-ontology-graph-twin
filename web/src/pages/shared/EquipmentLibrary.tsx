// Equipment library: what we know about each make and model (documents, protocols, point list with page numbers),
// the representative stand-ins, and the controller profiles. A machine proposes an entry; a person approves or
// rejects it once (method human, the signed-in person; api/library.py checks the library again before keeping it and
// writes the decision to the person's journal), and every later project reuses it.
import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, Package, Search, X } from "lucide-react";
import { get, send } from "../../api/client";
import { useApp, usePublishScreen } from "../../state";
import { Empty, ErrorNote, Loading, Spinner } from "../../ui";
import { Chips, Kpis, Table } from "./Table";

type Row = { id: string; kind: string; manufacturer: string; family: string; model_family: string; model_codes: string[];
  status: string; approved_by: string | null; documents: number; points: number; point_list: boolean; protocols: string[];
  seen_in: number; proposed_by: string | null };
type Lib = { entries: Row[]; counts: { models: number; with_point_list: number; waiting: number; stand_ins_waiting: number } };
type Detail = { entry: Record<string, any>; documents: Record<string, any>[]; points: Record<string, any>[] };

const STATUS: Record<string, string> = { approved: "good", proposed: "warn", rejected: "bad" };

export function EquipmentLibrary() {
  usePublishScreen({ page: "equipment-library", title: "Equipment library" });
  const { data, error, isLoading } = useQuery({ queryKey: ["library"], queryFn: () => get<Lib>("/api/library") });
  const ctl = useQuery({ queryKey: ["library-controllers"], queryFn: () => get<{ controllers: Record<string, any>[] }>("/api/library/controllers") });
  const [show, setShow] = useState<"waiting" | "all">("waiting");
  const [kind, setKind] = useState<"any" | "model" | "representative">("any");
  const [q, setQ] = useState("");
  const [pick, setPick] = useState<string | null>(null);

  const view = useMemo(() => {
    const words = q.toLowerCase().split(/\s+/).filter(Boolean);
    return (data?.entries ?? []).filter((r) =>
      (show === "all" || r.status === "proposed") &&
      (kind === "any" || r.kind === kind) &&
      words.every((w) => `${r.id} ${r.manufacturer} ${r.family} ${r.model_family} ${r.model_codes.join(" ")}`.toLowerCase().includes(w)));
  }, [data, show, kind, q]);

  if (error) return <div className="page"><ErrorNote error={error} /></div>;
  if (isLoading || !data) return <Loading what="Reading the equipment library" />;
  const c = data.counts;
  const open = pick ?? view[0]?.id ?? null;

  return (
    <div className="page fade-in">
      <div className="page-head">
        <div className="grow">
          <h1>Equipment library</h1>
          <p>
            What we know about each make and model: its manufacturer's documents, the protocols it speaks and its point
            list, every row with the page it comes from. A machine proposes an entry; a person approves it once, and every
            later project reuses it.
          </p>
        </div>
      </div>
      <div className="card pad" style={{ marginBottom: 16 }}>
        <Kpis items={[
          [c.models, "Model entries"], [c.with_point_list, "With a point list"], [c.waiting, "Waiting for a person"],
          [c.stand_ins_waiting, "Stand-ins waiting", "Representative entries stand in for a unit whose documents name no make or model. They are built by rule from our templates and can be used now, but show as unconfirmed until a person approves them."],
        ]} />
      </div>

      <div className="row wrap" style={{ gap: 12, marginBottom: 12 }}>
        <Chips value={show} onChange={(k) => { setShow(k); setPick(null); }} options={[["waiting", "Waiting for a person", c.waiting], ["all", "All", data.entries.length]]} />
        <Chips value={kind} onChange={(k) => { setKind(k); setPick(null); }}
          options={[["any", "All kinds"], ["model", "Make and model"], ["representative", "Representative stand-ins"]]} />
        <span className="grow" />
        <div className="input-icon" style={{ width: 260 }}>
          <Search size={14} />
          <input className="input" value={q} onChange={(e) => { setQ(e.target.value); setPick(null); }} placeholder="Find a make, model or family" />
        </div>
      </div>

      <div style={{ display: "grid", gridTemplateColumns: "minmax(0, 1.2fr) minmax(0, 1fr)", gap: 16, alignItems: "start" }}>
        <div className="card">
          {view.length === 0 ? (
            <Empty icon={<Package size={22} />} title={show === "waiting" ? "Nothing waiting for a person" : "No entry matches"} />
          ) : (
            <Table rows={view} rowKey={(r) => r.id} onPick={(r) => setPick(r.id)} picked={open} cols={[
              { key: "model_family", label: "Model", render: (r) => <span title={r.id}>{r.model_family}</span> },
              { key: "manufacturer", label: "Make", render: (r) => r.manufacturer || <span className="faint">ours</span> },
              { key: "family", label: "Family" },
              { key: "status", label: "Status", render: (r) => <span className={`badge ${STATUS[r.status] ?? ""}`}>{r.status}</span> },
              { key: "points", label: "Points", num: true },
              { key: "seen_in", label: "Seen in", num: true },
              { key: "proposed_by", label: "Proposed by" },
            ]} />
          )}
        </div>
        {open && <EntryCard id={open} />}
      </div>

      <div className="card" style={{ marginTop: 16 }}>
        <div className="card-head"><h3>Controller profiles</h3></div>
        <div style={{ padding: "10px 16px 16px" }}>
          <p className="small mute" style={{ marginBottom: 8 }}>Inputs and outputs of controllers and I/O modules, from their datasheets. The I/O plan sizes panels with these.</p>
          {ctl.error ? <ErrorNote error={ctl.error} /> : <Table rows={ctl.data?.controllers ?? []} rowKey={(r, i) => String(r.id ?? i)} />}
        </div>
      </div>
    </div>
  );
}

function EntryCard({ id }: { id: string }) {
  const qc = useQueryClient();
  const { toast } = useApp();
  const { data, error, isLoading } = useQuery({ queryKey: ["library-entry", id], queryFn: () => get<Detail>(`/api/library/entries/${encodeURIComponent(id)}`) });
  const me = useQuery({ queryKey: ["me"], queryFn: () => get<{ email: string; name: string }>("/api/me"), staleTime: Infinity });
  const [why, setWhy] = useState("");
  const decide = useMutation({
    mutationFn: (decision: "approved" | "rejected") => send<Detail & { episode: string | null }>("POST", `/api/library/entries/${encodeURIComponent(id)}/review`, { decision, why }),
    onSuccess: (d, decision) => {
      qc.setQueryData(["library-entry", id], d);
      qc.invalidateQueries({ queryKey: ["library"] });
      setWhy("");
      toast(`${decision === "approved" ? "Approved" : "Rejected"} ${d.entry.model_family}. Saved with your name${d.episode ? " and in your journal" : ""}.`);
    },
    onError: (e) => toast(`Not saved: ${(e as Error).message}`),
  });
  if (error) return <ErrorNote error={error} />;
  if (isLoading || !data) return <div className="card pad"><Spinner /></div>;
  const e = data.entry;
  return (
    <div className="card">
      <div className="card-head">
        <div className="grow" style={{ minWidth: 0 }}>
          <div style={{ fontWeight: 500 }}>{e.model_family}</div>
          <div className="xs mute">{e.manufacturer || "ours"} · {e.family} · {e.id}</div>
        </div>
        <span className={`badge ${STATUS[e.status] ?? ""}`}>{e.status}</span>
      </div>
      <div style={{ padding: "12px 16px 16px", display: "grid", gap: 12 }}>
        {e.approved_by && <div className="small mute">Approved by {e.approved_by}</div>}
        {e.kind === "representative" && e.status === "proposed" && (
          <div className="note">A stand-in waiting for a person. Units with no make or model already use it, and outputs mark them as
            unconfirmed. Check its points against the template, then approve or reject it.</div>
        )}
        <dl className="kv">
          <dt>Class</dt><dd>{e.brick_class}{e.template && <span className="mute"> · template {e.template}</span>}</dd>
          <dt>Model codes</dt><dd>{(e.model_codes ?? []).join(", ") || <span className="faint">none (make only)</span>}</dd>
          <dt>Proposed by</dt><dd>{e.proposed_by?.method ?? "—"}{e.proposed_by?.job && <span className="mute"> · {e.proposed_by.job}</span>}{e.proposed_by?.date && <span className="mute"> · {e.proposed_by.date}</span>}</dd>
          <dt>Seen in</dt><dd>{(e.seen_in ?? []).map((s: any) => `${s.project}${s.unit ? ` · ${s.unit}` : ""}`).join("; ") || "—"}</dd>
        </dl>
        {e.notes && <p className="small text2" style={{ whiteSpace: "pre-wrap" }}>{e.notes}</p>}
        {data.documents.length > 0 && (
          <div><div className="panel-title" style={{ marginBottom: 4 }}>Documents</div>
            <Table rows={data.documents} rowKey={(d, i) => String(d.id ?? i)} cols={[
              { key: "type", label: "Type" },
              { key: "title", label: "Title", render: (d) => d.url ? <a className="link" href={d.url} target="_blank" rel="noreferrer">{d.title || d.url}</a> : d.title },
              { key: "pages", label: "Pages", num: true }, { key: "fetched", label: "Fetched" },
            ]} /></div>
        )}
        {(e.protocols ?? []).length > 0 && <div><div className="panel-title" style={{ marginBottom: 4 }}>Protocols</div><Table rows={e.protocols} /></div>}
        {data.points.length > 0 && <div><div className="panel-title" style={{ marginBottom: 4 }}>Point list</div><Table rows={data.points} max={200} /></div>}
        {e.status === "proposed" && (
          <div style={{ borderTop: "1px solid var(--line)", paddingTop: 12, display: "grid", gap: 8 }}>
            <input className="input" value={why} onChange={(ev) => setWhy(ev.target.value)} placeholder="Why (optional, kept with the decision)" />
            <div className="row" style={{ gap: 8 }}>
              <button className="btn primary sm" disabled={decide.isPending} onClick={() => decide.mutate("approved")}><Check size={14} /> Approve</button>
              <button className="btn danger sm" disabled={decide.isPending} onClick={() => decide.mutate("rejected")}><X size={14} /> Reject</button>
              {decide.isPending && <Spinner size={14} />}
              <span className="xs mute grow" style={{ textAlign: "right" }}>You decide as {me.data?.email ?? "…"}; the library is checked again before it is kept.</span>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
