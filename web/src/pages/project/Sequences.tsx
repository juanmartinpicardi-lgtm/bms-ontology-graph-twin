// Sequences (moved from Streamlit, app/views/sequences.py): the project's sequences of operation, read as linked text
// or simulated on the graph step by step (app/sequences.html, served by the API, unchanged). Above it, what each
// sequence found in the graph: links that resolve (ok), that the graph classes differently (conflict) and that the
// graph lacks (gap), each resolved node with its provenance. A building added from its documents shows the sequences
// its setup reader found, each with the file and page it came from.
import { useMemo, useRef, useState } from "react";
import { useNavigate, useSearchParams } from "react-router";
import { useQuery } from "@tanstack/react-query";
import { ChevronDown, ChevronRight, FileText, Info, Play, Workflow } from "lucide-react";
import { get, pp } from "../../api/client";
import { useApp, usePublishScreen } from "../../state";
import { Empty, ErrorNote, Loading, Spinner, ViewerFrame } from "../../ui";
import { useProjectId } from "./ProjectLayout";
import { ProvBadges, ProvLine, shortPath, type ProvLike } from "./Prov";
import { SourceLink, hasDoc } from "../../viewers/Source";
import { Page } from "../../shell/PageLayout";

type Linked = { id: string; label: string; class: string | null; kind: string; prov: ProvLike | null };
type Finding = { ref: string; status: "conflict" | "gap"; label: string | null; expected: string | null; node: Linked | null };
type Seq = {
  id: string; title: string; scope: string; counts: Record<string, number>; loops: number; links: number; values: number; steps: number;
  findings: Finding[]; nodes: Linked[];
};
type Read = { id: string; title: string; applies_to: string[]; setpoints: unknown[]; sections: { letter: string; title: string; text: string }[]; prov: ProvLike };
type Payload =
  | { kind: "document"; document: string; status: string; revision: string | number | null; source_file: string; note: string | null; sequences: Seq[] }
  | { kind: "setup"; read: Read[] }
  | { kind: "none"; why: string }
  | { kind: "unbound"; why: string };

export function Sequences() {
  const project = useProjectId();
  const { data, error, isLoading } = useQuery({ queryKey: ["sequences", project], queryFn: () => get<Payload>(`${pp(project)}/sequences`) });
  // the selection on this page (slash commands, backlog item 17): the units the chosen sequence names, else its points
  const [params] = useSearchParams();
  const chosen = data?.kind === "document" ? data.sequences.find((s) => s.id === params.get("seq")) ?? data.sequences[0] : undefined;
  const units = (chosen?.nodes ?? []).filter((n) => n.kind === "equipment");
  let selection = (units.length ? units : chosen?.nodes ?? []).slice(0, 20).map((n) => ({ kind: n.kind, id: n.id, label: n.label }));
  if (data?.kind === "setup") {
    // a building from its documents: the open sequence names its units by tag ("EF-CONT"); the server finds them by name
    const open = data.read.find((s) => s.id === (params.get("seq") ?? data.read[0]?.id));
    selection = (open?.applies_to ?? []).slice(0, 20).map((n) => ({ kind: "equipment", id: `name:${n}`, label: n }));
  }
  usePublishScreen({ page: "sequences", title: "Sequences", project, selection });
  if (error) return <Page><ErrorNote error={error} /></Page>;
  if (isLoading || !data) return <Loading what="Linking the sequences to the graph" />;
  if (data.kind === "none" || data.kind === "unbound") return <Page><div className="note"><Info size={15} /><div>{data.why}</div></div></Page>;
  if (data.kind === "setup") return <SetupSequences project={project} read={data.read} />;
  return <DocumentSequences project={project} d={data} />;
}

function DocumentSequences({ project, d }: { project: string; d: Extract<Payload, { kind: "document" }> }) {
  const { theme } = useApp();
  const [params, setParams] = useSearchParams();
  const mode = params.get("mode") === "sim" ? "sim" : "read";
  const seq = params.get("seq") ?? "";
  const set = (k: string, v: string) => setParams((p) => { p.set(k, v); return p; }, { replace: true });
  const [open, setOpen] = useState<string | null>(null);
  const first = useRef({ mode, seq }); // the view opens on these; later changes are sent to it
  const msg = useMemo(() => ({ seq: seq || d.sequences[0]?.id, mode }), [seq, mode, d.sequences]);
  const total = (k: string) => d.sequences.reduce((n, s) => n + (s.counts[k] ?? 0), 0);
  return (
    <Page style={{ display: "flex", flexDirection: "column", gap: 14, maxWidth: "none" }}>
      <div className="row wrap" style={{ gap: 12 }}>
        <div className="seg">
          <button className={mode === "read" ? "on" : ""} onClick={() => set("mode", "read")}>Read</button>
          <button className={mode === "sim" ? "on" : ""} onClick={() => set("mode", "sim")}>Simulate</button>
        </div>
        <span className="row small mute" style={{ gap: 6 }}><FileText size={14} />{d.document || "Sequences of operation"}{d.revision != null ? ` · rev ${d.revision}` : ""}{d.status ? ` · ${d.status}` : ""} · {shortPath(d.source_file)} · method document</span>
        <span className="grow" />
        {d.note && <span className="badge">{d.note}</span>}
      </div>
      <div className="row wrap" style={{ gap: 6 }}>
        {d.sequences.map((s) => (
          <button key={s.id} className={`chip${(seq || d.sequences[0].id) === s.id ? " on" : ""}`} onClick={() => set("seq", s.id)}>
            {s.title}
            {(s.counts.conflict ?? 0) + (s.counts.gap ?? 0) > 0 && <span className="n">{(s.counts.conflict ?? 0) + (s.counts.gap ?? 0)}</span>}
          </button>
        ))}
        <span className="grow" />
        <span className="small mute">{total("ok")} links resolve · <span style={{ color: "var(--warn)" }}>{total("conflict")} conflicts</span> · <span style={{ color: "var(--bad)" }}>{total("gap")} gaps</span></span>
      </div>
      <div style={{ display: "flex", height: "78vh", minHeight: 620 }}>
        {/* one set of controls: the chips and Read/Simulate above drive the view (embed=1 hides its own), no reload */}
        <ViewerFrame key={theme} title="Sequences" msg={msg}
          src={`${pp(project)}/sequences/page?theme=${theme}&embed=1&mode=${first.current.mode}&seq=${encodeURIComponent(first.current.seq)}`} />
      </div>
      <div className="small mute">Read: click a highlighted word to see that point, equipment or system on the right, in 3D where there is a model. Simulate: watch the sequence run through the graph. Solid links come from the BMS export, dashed ones from the sequence; amber and red mark what the sequence found wrong or missing in the graph.</div>
      <section className="card">
        <div className="card-head"><h3>What the sequences found in the graph</h3><span className="mute small">open one for every node it links, with its provenance</span></div>
        <table className="plain">
          <thead><tr><th style={{ width: 24 }} /><th>Sequence</th><th className="num">Ok</th><th className="num">Conflicts</th><th className="num">Gaps</th><th>Behaviour it adds</th><th>Findings</th></tr></thead>
          <tbody>
            {d.sequences.map((s) => (
              <SeqRows key={s.id} s={s} open={open === s.id} toggle={() => setOpen(open === s.id ? null : s.id)} />
            ))}
          </tbody>
        </table>
      </section>
    </Page>
  );
}

function SeqRows({ s, open, toggle }: { s: Seq; open: boolean; toggle: () => void }) {
  return (
    <>
      <tr data-voice-row onClick={toggle} style={{ cursor: "pointer" }}>
        <td>{open ? <ChevronDown size={14} /> : <ChevronRight size={14} />}</td>
        <td><b style={{ fontWeight: 500 }}>{s.title}</b>{s.scope && <div className="xs mute">{s.scope}</div>}</td>
        <td className="num">{s.counts.ok ?? 0}</td>
        <td className="num">{s.counts.conflict ? <span className="badge warn">{s.counts.conflict}</span> : 0}</td>
        <td className="num">{s.counts.gap ? <span className="badge bad">{s.counts.gap}</span> : 0}</td>
        <td className="small mute">{s.loops} loops · {s.links} links · {s.values} values · {s.steps} steps</td>
        <td className="small">
          {s.findings.map((f) => (
            <div key={f.ref}>
              <span className={`badge ${f.status === "gap" ? "bad" : "warn"}`}>{f.status}</span>{" "}
              {f.status === "gap" ? f.label : <>{f.node?.label} is <b style={{ fontWeight: 500 }}>{f.node?.class}</b>, the sequence expects <b style={{ fontWeight: 500 }}>{f.expected}</b></>}
            </div>
          ))}
        </td>
      </tr>
      {open && (
        <tr>
          <td />
          <td colSpan={6} style={{ padding: 0 }}>
            <table className="plain">
              <thead><tr><th>Linked node</th><th>Class</th><th>Provenance</th><th>Source</th><th /></tr></thead>
              <tbody>
                {s.nodes.map((n) => (
                  <tr key={n.id}>
                    <td>{n.label} <span className="xs mute">{n.kind}</span></td>
                    <td className="small">{n.class ?? "–"}</td>
                    <td><ProvBadges prov={n.prov} /></td>
                    <td style={{ maxWidth: 360 }}><ProvLine prov={n.prov} /></td>
                    <td>{hasDoc(n.prov?.source_file) && <SourceLink refId={n.id} label="Open" />}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </td>
        </tr>
      )}
    </>
  );
}

function SetupSequences({ project, read }: { project: string; read: Read[] }) {
  const nav = useNavigate();
  const { toast } = useApp();
  const [finding, setFinding] = useState<string | null>(null);
  // Simulate: the system test on the first unit the sequence names, under Equipment, where it plays step by step with
  // pass or fail (ux-review F7). The sequence names units by tag; the server finds the node.
  const simulate = async (s: Read) => {
    const tag = s.applies_to[0];
    if (!tag) return;
    setFinding(s.id);
    try {
      const r = await get<{ nodes: { id: string }[] }>(`${pp(project)}/resolve?q=${encodeURIComponent(tag)}&kind=equipment`);
      const id = r.nodes[0]?.id;
      if (id) nav(`/p/${project}/equipment?equip=${encodeURIComponent(id)}&systest=1`);
      else toast(`${tag} is not in the graph yet, so there is nothing to simulate it on.`);
    } catch (e) {
      toast(`Could not find ${tag}: ${(e as Error).message}`);
    } finally {
      setFinding(null);
    }
  };
  // the open sequence is in the address (?seq=), so the page's selection (its units) follows it
  const [params, setParams] = useSearchParams();
  const open = params.get("seq") ?? read[0]?.id ?? null;
  const setOpen = (id: string | null) => setParams((p) => { p.set("seq", id ?? "none"); return p; }, { replace: true });
  if (!read.length) return <Empty icon={<Workflow size={28} />} title="No sequence of operation was read for this building" />;
  return (
    <Page>
      <div className="small mute" style={{ marginBottom: 12 }}>Sequences of operation, as the guided setup read them from the documents.</div>
      <div className="col" style={{ gap: 10 }}>
        {read.map((s) => (
          <section key={s.id} className="card">
            <button className="card-head btn ghost" style={{ width: "100%", justifyContent: "flex-start", height: "auto" }} onClick={() => setOpen(open === s.id ? null : s.id)}>
              {open === s.id ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
              <h3>{s.title}</h3>
              <span className="mute small">applies to {s.applies_to.length} units · {s.setpoints.length} setpoints</span>
              <span className="grow" />
              <ProvBadges prov={s.prov} />
            </button>
            <div className="row" style={{ padding: "0 16px 8px", gap: 6 }}>
              <SourceLink refId={s.id} label={`Where it was read${s.prov?.source_ref ? `: ${s.prov.source_ref}` : ""}`} />
              {s.applies_to.length > 0 && (
                <button className="btn sm" disabled={finding === s.id} onClick={() => simulate(s)}
                  title={`Play this sequence's system test on ${s.applies_to[0]}, step by step, with pass or fail`}>
                  {finding === s.id ? <Spinner size={13} /> : <Play size={13} />} Simulate on {s.applies_to[0]}
                </button>
              )}
            </div>
            {open === s.id && (
              <div style={{ padding: "4px 16px 16px" }}>
                <ProvLine prov={s.prov} />
                <div className="small mute" style={{ margin: "6px 0 10px" }}>{s.applies_to.join(", ")}</div>
                {s.sections.map((x) => (
                  <p key={x.letter} className="small" style={{ margin: "0 0 8px" }}>
                    <b style={{ fontWeight: 500 }}>{x.letter}. {x.title}</b>: {x.text}{" "}
                    <SourceLink refId={`${s.id}/${x.letter}`} label={`§${x.letter}`} title="Open this section at its place on the page" />
                  </p>
                ))}
              </div>
            )}
          </section>
        ))}
      </div>
    </Page>
  );
}
