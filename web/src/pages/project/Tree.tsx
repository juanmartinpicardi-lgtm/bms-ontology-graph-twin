// The equipment tree: equipment nested by hasPart, points under their equipment, and the provenance of whatever is
// selected (source, method, confidence, status, the edge that places it, what other sources say).
// Keys: ↑/↓ move, → open, ← close or go up, / search. ?node=<id> opens the tree on that node (agent citations).
import { useEffect, useMemo, useRef, useState } from "react";
import { useSearchParams } from "react-router";
import { useQuery } from "@tanstack/react-query";
import { Box, ChevronRight, CircleAlert, Cpu, FileText, ListTree, Search, Thermometer } from "lucide-react";
import { get, pp } from "../../api/client";
import type { EdgeRow, NodeDetail, TreeItem } from "../../api/types";
import { useApp, useKeys, usePublishScreen } from "../../state";
import { Confidence, Empty, ErrorNote, Loading, Method, StatusBadge, humanClass } from "../../ui";
import { UsedRules } from "../../memory/UsedRules";
import { ModelCardView } from "../../library/ModelCard";
import { useProjectId } from "./ProjectLayout";
import { SourceLink, hasDoc, useSource } from "../../viewers/Source";
import { Page } from "../../shell/PageLayout";
import { shortPath, sourceText } from "./Prov";

type Row = { item: TreeItem; depth: number; parent: string | null; hasKids: boolean };

function index(roots: TreeItem[]) {
  const parent = new Map<string, string | null>();
  const byId = new Map<string, TreeItem>();
  const walk = (n: TreeItem, p: string | null) => {
    byId.set(n.id, n);
    parent.set(n.id, p);
    n.children?.forEach((c) => walk(c, n.id));
    n.points?.forEach((c) => walk(c, n.id));
  };
  roots.forEach((r) => walk(r, null));
  return { parent, byId };
}

function matches(n: TreeItem, q: string): boolean {
  return n.label.toLowerCase().includes(q) || (n.class ?? "").toLowerCase().includes(q);
}

export function Tree() {
  const project = useProjectId();
  const [params, setParams] = useSearchParams();
  const { data, error, isLoading } = useQuery({
    queryKey: ["tree", project],
    queryFn: () => get<{ roots: TreeItem[]; controllers: TreeItem[]; counts: Record<string, number> }>(`${pp(project)}/tree`),
  });
  const [open, setOpen] = useState<Set<string>>(new Set());
  const [q, setQ] = useState("");
  const selected = params.get("node");
  const select = (id: string) => setParams((p) => { p.set("node", id); return p; }, { replace: true });
  const idx = useMemo(() => index(data?.roots ?? []), [data]);
  const search = useRef<HTMLInputElement>(null);

  // a deep link opens the path down to the node
  useEffect(() => {
    if (!selected || !data) return;
    const up = new Set(open);
    let p = idx.parent.get(selected) ?? null;
    let changed = false;
    while (p) {
      if (!up.has(p)) { up.add(p); changed = true; }
      p = idx.parent.get(p) ?? null;
    }
    if (changed) setOpen(up);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selected, data]);

  const rows = useMemo(() => {
    const out: Row[] = [];
    const ql = q.trim().toLowerCase();
    const keep = (n: TreeItem): boolean => !ql || matches(n, ql) || !!n.children?.some(keep) || !!n.points?.some((p) => matches(p, ql));
    const walk = (n: TreeItem, depth: number, parent: string | null) => {
      if (!keep(n)) return;
      const kids = [...(n.children ?? []), ...(n.points ?? [])];
      out.push({ item: n, depth, parent, hasKids: kids.length > 0 });
      if (open.has(n.id) || (ql && kids.length)) {
        n.children?.forEach((c) => walk(c, depth + 1, n.id));
        n.points?.forEach((p) => (!ql || matches(p, ql) || matches(n, ql)) && out.push({ item: p, depth: depth + 1, parent: n.id, hasKids: false }));
      }
    };
    data?.roots.forEach((r) => walk(r, 0, null));
    return out;
  }, [data, open, q]);

  const cur = rows.findIndex((r) => r.item.id === selected);
  const toggle = (id: string, on?: boolean) => setOpen((s) => { const n = new Set(s); (on ?? !n.has(id)) ? n.add(id) : n.delete(id); return n; });
  useKeys({
    arrowdown: () => rows[cur + 1] && select(rows[cur + 1].item.id),
    arrowup: () => cur > 0 && select(rows[cur - 1].item.id),
    arrowright: () => { const r = rows[cur]; if (r?.hasKids) toggle(r.item.id, true); },
    arrowleft: () => { const r = rows[cur]; if (!r) return; if (open.has(r.item.id)) toggle(r.item.id, false); else if (r.parent) select(r.parent); },
    "/": () => search.current?.focus(),
  }, [rows, cur, open]);

  useEffect(() => {
    document.querySelector(".tree-row.on")?.scrollIntoView({ block: "nearest" });
  }, [selected, rows.length]);

  const sel = selected ? idx.byId.get(selected) : undefined;
  usePublishScreen({ page: "tree", title: "Tree", project, focus: sel ? { kind: sel.kind, id: sel.id, label: sel.label } : null });

  if (error) return <Page><ErrorNote error={error} /></Page>;
  if (isLoading || !data) return <Loading what="Building the tree" shape="tree" />;
  return (
    <Page full style={{ flexDirection: "row", gap: 14 }}>
      <div className="card" style={{ width: "min(46%, 560px)", flex: "none", display: "flex", flexDirection: "column", minHeight: 0 }}>
        <div className="row" style={{ padding: 12, borderBottom: "1px solid var(--line)" }}>
          <div className="input-icon grow">
            <Search size={14} />
            <input ref={search} className="input" placeholder="Find equipment, points or classes  ( / )" value={q} onChange={(e) => setQ(e.target.value)}
              onKeyDown={(e) => { if (e.key === "Escape") { setQ(""); (e.target as HTMLInputElement).blur(); } }} />
          </div>
          <button className="btn ghost sm" onClick={() => setOpen(new Set())} title="Close every branch">Collapse</button>
        </div>
        <div className="xs mute" style={{ padding: "6px 14px" }}>
          {data.counts.equipment.toLocaleString()} equipment · {data.counts.points.toLocaleString()} points{data.counts.controllers ? ` · ${data.counts.controllers} controllers` : ""}
        </div>
        <div style={{ overflowY: "auto", flex: 1, padding: "0 6px 8px" }} role="tree" aria-label="Equipment tree">
          {rows.map((r) => (
            <div
              key={r.item.id + r.depth}
              role="treeitem"
              aria-selected={r.item.id === selected}
              aria-expanded={r.hasKids ? open.has(r.item.id) : undefined}
              className={`tree-row${r.item.id === selected ? " on" : ""}${r.item.status === "rejected" ? " rejected" : ""}`}
              style={{ paddingLeft: 6 + r.depth * 16 }}
              onClick={() => select(r.item.id)}
              onDoubleClick={() => r.hasKids && toggle(r.item.id)}
            >
              <span className="twisty" role={r.hasKids ? "button" : undefined} aria-label={r.hasKids ? `${open.has(r.item.id) ? "Collapse" : "Expand"} ${r.item.label}` : undefined} data-voice-via={r.hasKids ? undefined : "not a control: a leaf has nothing to open"} onClick={(e) => { e.stopPropagation(); r.hasKids && toggle(r.item.id); }}>
                {r.hasKids && <ChevronRight size={13} style={{ transform: open.has(r.item.id) || q ? "rotate(90deg)" : "none" }} />}
              </span>
              {r.item.kind === "point" ? <Thermometer size={13} className="mute" /> : <Box size={13} className="mute" />}
              <span className="ellipsis grow">{r.item.label}</span>
              {r.item.conflict && <CircleAlert size={13} color="var(--warn)" />}
              <span className={`dot ${r.item.status === "confirmed" ? "good" : r.item.status === "proposed" ? "warn" : r.item.status === "rejected" ? "bad" : ""}`} title={r.item.status ?? ""} />
              {r.item.kind === "equipment" && r.item.total_points ? <span className="xs mute num" style={{ width: 34, textAlign: "right" }}>{r.item.total_points}</span> : <span className="xs mute ellipsis" style={{ maxWidth: 150 }}>{humanClass(r.item.class)}</span>}
            </div>
          ))}
          {!rows.length && <div className="mute small" style={{ padding: 12 }}>Nothing matches “{q}”.</div>}
        </div>
      </div>
      <div className="card" style={{ flex: 1, minWidth: 0, overflowY: "auto" }}>
        {selected ? <NodePanel project={project} id={selected} onGo={select} /> : (
          <Empty icon={<ListTree size={28} />} title="Pick something in the tree">Its class, where it came from, how sure the graph is, and how it links to the rest.</Empty>
        )}
        {!selected && data.controllers.length > 0 && (
          <div style={{ padding: "0 18px 18px" }}>
            <div className="panel-title" style={{ marginBottom: 6 }}>Controllers</div>
            {data.controllers.map((c) => <button key={c.id} className="tree-row" style={{ width: "100%" }} onClick={() => select(c.id)}><Cpu size={13} className="mute" /> {c.label}</button>)}
          </div>
        )}
      </div>
    </Page>
  );
}

const REL_WORDS: Record<string, [string, string]> = {
  hasPoint: ["has point", "is a point of"], hasPart: ["has part", "is part of"], feeds: ["feeds", "is fed by"],
  hasLocation: ["is in", "contains"], serves: ["serves", "is served by"], isHostedBy: ["lives in", "hosts"],
  controls: ["controls", "is controlled by"], isOnNetwork: ["is on network", "has device"],
};

function EdgeList({ title, edges, dir, onGo, self }: { title: string; edges: EdgeRow[]; dir: 0 | 1; onGo: (id: string) => void; self: string }) {
  const src = useSource();
  if (!edges.length) return null;
  const groups = new Map<string, EdgeRow[]>();
  edges.forEach((e) => groups.set(e.rel, [...(groups.get(e.rel) ?? []), e]));
  return (
    <section>
      <div className="panel-title">{title}</div>
      {[...groups].map(([rel, es]) => (
        <div key={rel} style={{ marginTop: 8 }}>
          <div className="small text2" style={{ marginBottom: 3 }}>{REL_WORDS[rel]?.[dir] ?? rel} <span className="mute">· {es.length}</span></div>
          {es.slice(0, 60).map((e) => (
            <button key={e.other} className={`edge-row${e.prov.status === "rejected" ? " rejected" : ""}`} onClick={() => onGo(e.other)} title={`${e.prov.method} · ${Math.round(e.prov.confidence * 100)}% · ${sourceText(e.prov.source_file, e.prov.source_ref)}`}>
              <span className="ellipsis grow">{e.other_label}</span>
              {hasDoc(e.prov.source_file) && (
                <span role="button" tabIndex={0} className="btn ghost icon sm" aria-label="Where this link was read" title={`Where this link was read: ${sourceText(e.prov.source_file, e.prov.source_ref)}`}
                  onClick={(ev) => { ev.stopPropagation(); src.open(`rel:${dir ? e.other : self}|${e.rel}|${dir ? self : e.other}`); }}><FileText size={13} /></span>
              )}
              <Method m={e.prov.method} />
              <span className={`dot ${e.prov.status === "confirmed" ? "good" : e.prov.status === "proposed" ? "warn" : "bad"}`} />
            </button>
          ))}
          {es.length > 60 && <div className="xs mute">and {es.length - 60} more</div>}
        </div>
      ))}
    </section>
  );
}

function NodePanel({ project, id, onGo }: { project: string; id: string; onGo: (id: string) => void }) {
  const { ask } = useApp();
  const { data, error, isLoading } = useQuery({ queryKey: ["node", project, id], queryFn: () => get<NodeDetail>(`${pp(project)}/nodes/${encodeURIComponent(id)}`) });
  if (error) return <div style={{ padding: 18 }}><ErrorNote error={error} /></div>;
  if (isLoading || !data) return <Loading />;
  const n = data.node, p = data.prov;
  const attrs = Object.entries(data.attrs).filter(([, v]) => v !== null && v !== "" && typeof v !== "object");
  return (
    <div className="fade-in" style={{ padding: "16px 18px 22px", display: "flex", flexDirection: "column", gap: 18 }}>
      <div>
        <div className="row xs mute" style={{ textTransform: "uppercase", letterSpacing: "var(--track-caps)", fontWeight: 500 }}>{n.kind}</div>
        <h2 style={{ marginTop: 2, overflowWrap: "anywhere" }}>{n.label}</h2>
        <div className="row wrap" style={{ marginTop: 8, gap: 6 }}>
          {n.class && <span className="badge accent" title={n.class}>{humanClass(n.class)}</span>}
          <StatusBadge status={p.status} by={p.confirmed_by} />
          <Method m={p.method} />
          <Confidence value={p.confidence} />
        </div>
      </div>
      {data.conflict.length > 0 && (
        <div className="note warn">
          <CircleAlert size={15} />
          <div>Sources disagree: {data.conflict.map((c, i) => <span key={i}>{c.source} says <b>{c.class ? humanClass(c.class) : c.dst ?? c.src}</b> ({Math.round(c.confidence * 100)}%){i < data.conflict.length - 1 ? "; " : ""}</span>)}. It waits in Review.</div>
        </div>
      )}
      <section>
        <div className="row" style={{ marginBottom: 8 }}>
          <div className="panel-title grow" style={{ margin: 0 }}>Where it came from</div>
          {hasDoc(p.source_file) && <SourceLink refId={n.id} label={p.source_ref ? `Open ${p.source_ref}` : "Open the source"} />}
        </div>
        <dl className="kv">
          <dt>Source</dt><dd>{p.source || "–"}</dd>
          <dt>File</dt><dd title={p.source_file ? shortPath(p.source_file) : undefined}>{sourceText(p.source_file, p.source_ref) || "–"}</dd>
          <dt>Method</dt><dd>{p.method}</dd>
          <dt>Revision</dt><dd>{p.revision}</dd>
          {p.sources && p.sources.length > 1 && (<><dt>Stated by</dt><dd>{p.sources.join(", ")}</dd></>)}
          {data.attrs.convention && (<><dt>Rules</dt><dd><UsedRules refs={data.attrs.convention} /></dd></>)}
          {data.review && (<><dt>Decided</dt><dd>{data.review.action} by {data.review.by}{data.review.previous?.class ? ` (was ${humanClass(data.review.previous.class).toLowerCase()})` : ""}</dd></>)}
          {data.aliases.length > 0 && (<><dt>Also named</dt><dd>{data.aliases.map((a) => `${a.value} (${a.scheme.replace("_", " ")})`).join(", ")}</dd></>)}
        </dl>
      </section>
      {n.kind === "equipment" && <ModelCardView project={project} node={n.id} />}
      {attrs.length > 0 && (
        <section>
          <div className="panel-title" style={{ marginBottom: 8 }}>Details</div>
          <dl className="kv">{attrs.slice(0, 16).map(([k, v]) => <><dt key={k + "k"}>{k.replace(/_/g, " ")}</dt><dd key={k + "v"}>{String(v)}</dd></>)}</dl>
        </section>
      )}
      <EdgeList title="Links from it" edges={data.out} dir={0} onGo={onGo} self={n.id} />
      <EdgeList title="Links to it" edges={data.in} dir={1} onGo={onGo} self={n.id} />
      <div className="row wrap" style={{ gap: 6 }}>
        <button className="btn sm" onClick={() => ask(`What is ${n.label}, and how sure is the graph about it?`)}>Ask the agent about it</button>
        {n.kind === "equipment" && <a className="btn sm" href={`/p/${project}/equipment?equip=${encodeURIComponent(n.id)}`}>Open in 3D</a>}
      </div>
    </div>
  );
}
