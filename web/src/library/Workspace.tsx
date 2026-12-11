// One library item's workspace (the right side of the Equipment library page): its 3D drawing with the parts to walk
// through, its point list with the page each row comes from, its documents sorted into the slots every item has (so
// a missing manual shows as missing), and its details with a person's approve or reject. A controller has its inputs
// and outputs in place of the drawing. Nothing here reads a manufacturer's site: a person attaches a link.
import { useEffect, useMemo, useState, type ReactNode } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Box, Check, ExternalLink, FileText, Plus, Search, X } from "lucide-react";
import { get, send } from "../api/client";
import { useApp } from "../state";
import { Empty, ErrorNote, Spinner } from "../ui";
import { Table } from "../pages/shared/Table";
import { EQUIPMENT_VIEWS, Viewer3D, partLabel } from "../viewer3d/Viewer3D";
import { activeViewer, onActiveViewer, type PickedPoint, type ViewerHandle } from "../viewer3d/channel";
import { PictureButton, type PictureMeta } from "./Picture";
import { LogicTab } from "./LogicTab";
import { FixesTab } from "./FixesTab";
import { PROTOCOLS, STATUS, type ControllerDetail, type Doc, type DocType, type EntryDetail, type Row, type Slot } from "./types";

type Tab = [key: string, label: string, n?: number];
// a read document opens from the library's own copy (at the page), a link-only one at the manufacturer's address
const pageLink = (d: Doc | undefined, page?: number | null) => { const u = d?.file ?? d?.url; return u ? (page ? `${u}#page=${page}` : u) : undefined; };

function Head({ row, lead, tabs, tab, onTab, picture }: {
  row: Row; lead: ReactNode; tabs: Tab[]; tab: string; onTab: (t: string) => void; picture?: PictureMeta | null;
}) {
  return (
    <div className="lib-head">
      {lead}
      <PictureButton row={row} meta={picture} />
      <div className="grow" style={{ minWidth: 160 }}>
        <div className="row" style={{ gap: 8 }}>
          <b className="ellipsis" style={{ fontSize: "var(--fs-md)" }}>{row.model_family}</b>
          <span className={`badge ${STATUS[row.status] ?? ""}`}>{row.status}</span>
          {row.kind === "representative" && <span className="badge" title="Stands in for a unit whose documents name no make or model">stand-in</span>}
        </div>
        <div className="xs mute ellipsis">{row.manufacturer || "ours"} · {row.type_label} · {row.id}</div>
      </div>
      <div className="seg" role="tablist" aria-label="What to see of this item">
        {tabs.map(([k, label, n]) => (
          <button key={k} role="tab" aria-selected={tab === k} className={tab === k ? "on" : ""} onClick={() => onTab(k)}>
            {label}{n !== undefined && <span className="n">{n}</span>}
          </button>
        ))}
      </div>
    </div>
  );
}

// --- an equipment entry ------------------------------------------------------------------------------------------------

export function EntryWorkspace({ row, tab, onTab, docTypes, lead }: {
  row: Row; tab: string | null; onTab: (t: string) => void; docTypes: DocType[]; lead: ReactNode;
}) {
  const { data, error, isLoading } = useQuery({ queryKey: ["library-entry", row.id], queryFn: () => get<EntryDetail>(`/api/library/entries/${encodeURIComponent(row.id)}`) });
  const tabs: Tab[] = [["graphic", "Graphic"], ["points", "Points", row.points], ["logic", "Logic"], ["documents", "Documents", row.documents], ["fixes", "Fixes"], ["details", "Details"]];
  const cur = tabs.some((t) => t[0] === tab) ? tab! : row.graphic ? "graphic" : "documents";
  const [want, setWant] = useState<string | null>(null); // a point to show on the model once the drawing is open
  useEffect(() => setWant(null), [row.id]);
  return (
    <>
      <Head row={row} lead={lead} tabs={tabs} tab={cur} onTab={onTab} picture={data?.picture} />
      {error ? <ErrorNote error={error} /> : isLoading || !data ? <div className="card pad"><Spinner /></div> : (
        <div className={`lib-body${cur === "graphic" || cur === "logic" ? " view" : ""}`}>
          {cur === "graphic" && <GraphicTab id={row.id} d={data} want={want} onShown={() => setWant(null)} />}
          {cur === "logic" && <LogicTab id={row.id} onPoints={() => onTab("points")} />}
          {cur === "points" && <PointsTab d={data} onShow={(id) => { setWant(id); onTab("graphic"); }} />}
          {cur === "documents" && (
            <DocumentSlots slots={data.slots} docTypes={docTypes} name={`${row.manufacturer} ${row.model_family}`.trim()} standIn={row.kind === "representative"}
              postTo={`/api/library/entries/${encodeURIComponent(row.id)}/documents`} cacheKey={["library-entry", row.id]} />
          )}
          {cur === "fixes" && <FixesTab id={row.id} onDocuments={() => onTab("documents")} />}
          {cur === "details" && <DetailsTab id={row.id} d={data} />}
        </div>
      )}
    </>
  );
}

function GraphicTab({ id, d, want, onShown }: { id: string; d: EntryDetail; want: string | null; onShown: () => void }) {
  const { theme } = useApp();
  const g = d.graphic;
  // "Show on the model" from the point list: once the drawing is open, pick that point
  useEffect(() => {
    if (!want || !g.available) return;
    let done = false;
    const go = (v: ViewerHandle | null) => {
      if (!v || done) return;
      done = true;
      v.run("select", { point: want }).then(onShown);
    };
    go(activeViewer());
    return onActiveViewer(go);
  }, [want, g.available]); // eslint-disable-line react-hooks/exhaustive-deps
  if (!g.available) {
    return <div className="card lib-fill"><Empty icon={<Box size={26} />} title="No drawing for this one yet">{g.why} Its documents and details are on the other tabs.</Empty></div>;
  }
  const n = d.points.length;
  return (
    <>
      <div className="small mute lib-caption">
        <span>Drawn from the <b className="text2">{g.template}</b> template{g.options?.length ? <>, with {g.options.map((o) => o.replace(/_/g, " ")).join(", ")}</> : null}.</span>
        <span>{n ? `${g.points_on} of ${n} points sit on the model${g.points_off ? `; the other ${g.points_off} are in the point list` : ""}.` : "No point list yet, so the drawing carries no points."}</span>
        <span>Open a part along the bottom to see it alone. Values are simulated.</span>
      </div>
      <Viewer3D key={id} src={`/api/library/entries/${encodeURIComponent(id)}/view?theme=${theme}`} title="Equipment 3D" project="" views={EQUIPMENT_VIEWS}
        partNav pointDrawer={(p, close) => <PointCard point={p} d={d} close={close} />} />
    </>
  );
}

/** The point picked on the drawing: what the library holds on it, and the page it was read from. */
function PointCard({ point, d, close }: { point: PickedPoint; d: EntryDetail; close: () => void }) {
  const p = d.points[Number(point.id.slice(1)) - 1];
  const doc = d.documents.find((x) => x.id === p?.document);
  const href = pageLink(doc, p?.page);
  return (
    <aside className="v3d-drawer v3d-glass" aria-label="Point details">
      <div className="row" style={{ alignItems: "flex-start" }}>
        <div className="grow" style={{ minWidth: 0 }}>
          <div className="xs mute ellipsis">{d.entry.model_family}</div>
          <h3 style={{ margin: "2px 0 6px", fontSize: "var(--fs-md)", wordBreak: "break-word" }}>{point.label ?? p?.name}</h3>
        </div>
        <button className="btn ghost icon sm" onClick={close} aria-label="Close"><X size={15} /></button>
      </div>
      <div className="row wrap" style={{ gap: 6 }}>
        <span className="badge">{(p?.class ?? point.cls ?? "no class").replace(/_/g, " ")}</span>
        {point.value && <span className="badge accent mono">{point.value.text}</span>}
        <span className="badge" title="The library has no live readings: values are simulated">simulated</span>
      </div>
      {p?.description && p.protocol !== "template" && <p className="small text2" style={{ marginTop: 10 }}>{p.description}</p>}
      <div className="v3d-kv">
        <span>On the model</span><b>{point.part ? partLabel(point.part) : "—"}</b>
        <span>Placed by</span><b>{point.role ? `template slot ${point.role}` : point.part ? "name rule (anchors.yaml)" : "not placed"}</b>
        {p?.object && <><span>Object</span><b className="mono">{p.object}</b></>}
        {p?.access && <><span>Access</span><b>{p.access === "R" ? "read" : p.access === "W" ? "write" : "read and write"}</b></>}
        {p?.units && <><span>Units</span><b>{p.units}</b></>}
        <span>Read from</span>
        <b>{p?.protocol === "template" ? "our template" : href ? <a className="link" href={href} target="_blank" rel="noreferrer">{doc?.type_label ?? "document"}{p?.page ? `, p. ${p.page}` : ""}</a> : "—"}</b>
        {p?.confidence !== undefined && p.protocol !== "template" && <><span>Confidence</span><b>{Math.round(p.confidence * 100)}%</b></>}
      </div>
    </aside>
  );
}

function PointsTab({ d, onShow }: { d: EntryDetail; onShow: (id: string) => void }) {
  const [q, setQ] = useState("");
  const [only, setOnly] = useState<"all" | "on" | "off">("all");
  const placed = d.graphic.placed ?? {};
  const rows = useMemo(() => {
    const words = q.toLowerCase().split(/\s+/).filter(Boolean);
    return d.points.map((p, i) => ({ ...p, i, part: placed[String(i)] as string | undefined })).filter((p) =>
      (only === "all" || (only === "on") === !!p.part) &&
      words.every((w) => `${p.name} ${p.object} ${p.class ?? ""} ${p.description ?? ""}`.toLowerCase().includes(w)));
  }, [d, q, only]); // eslint-disable-line react-hooks/exhaustive-deps
  if (!d.points.length) {
    return <div className="card lib-fill"><Empty icon={<FileText size={24} />} title="No point list yet">The library has read no protocol guide for this model. Attach one on the Documents tab; the reader files its points here with the page each comes from.</Empty></div>;
  }
  const on = Object.keys(placed).length;
  return (
    <div className="card">
      <div className="row wrap" style={{ gap: 8, padding: "10px 12px", borderBottom: "1px solid var(--line)" }}>
        <div className="input-icon" style={{ width: 260 }}>
          <Search size={14} />
          <input className="input" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Find a point, object or class" />
        </div>
        {d.graphic.available && (
          <div className="row" style={{ gap: 6 }}>
            {([["all", "All", d.points.length], ["on", "On the model", on], ["off", "Not on the model", d.points.length - on]] as const).map(([k, label, n]) => (
              <button key={k} className={`chip${only === k ? " on" : ""}`} onClick={() => setOnly(k)}>{label}<span className="n">{n}</span></button>
            ))}
          </div>
        )}
        <span className="grow" />
        <span className="xs mute">{rows.length.toLocaleString()} shown</span>
      </div>
      <Table rows={rows} rowKey={(p) => String(p.i)} max={400} empty="No point matches." cols={[
        { key: "name", label: "Point", render: (p) => <span title={p.description}>{p.protocol === "template" ? p.name.replace(/_/g, " ") : p.name}</span> },
        { key: "object", label: "Object", render: (p) => p.object ? <span className="mono">{p.object}</span> : <span className="faint">—</span> },
        { key: "class", label: "Class", render: (p) => p.class ? p.class.replace(/_/g, " ") : <span className="faint">none fits</span> },
        { key: "units", label: "Units" },
        { key: "access", label: "Access" },
        { key: "page", label: "Read from", render: (p) => {
          const doc = d.documents.find((x) => x.id === p.document);
          const href = pageLink(doc, p.page);
          return p.protocol === "template" ? <span className="mute">template</span> : href ? <a className="link" href={href} target="_blank" rel="noreferrer">p. {p.page ?? "?"}</a> : <span className="faint">—</span>;
        } },
        { key: "part", label: "On the model", render: (p) => p.part
          ? <button className="chip" onClick={() => onShow(`p${p.i + 1}`)} title="Show this point on the drawing">{partLabel(p.part)}</button>
          : <span className="faint">—</span> },
      ]} />
    </div>
  );
}

function DetailsTab({ id, d }: { id: string; d: EntryDetail }) {
  const qc = useQueryClient();
  const { toast } = useApp();
  const me = useQuery({ queryKey: ["me"], queryFn: () => get<{ email: string; name: string }>("/api/me"), staleTime: Infinity });
  const [why, setWhy] = useState("");
  const decide = useMutation({
    mutationFn: (decision: "approved" | "rejected") => send<EntryDetail & { episode: string | null }>("POST", `/api/library/entries/${encodeURIComponent(id)}/review`, { decision, why }),
    onSuccess: (r, decision) => {
      qc.invalidateQueries({ queryKey: ["library-entry", id] });
      qc.invalidateQueries({ queryKey: ["library"] });
      setWhy("");
      toast(`${decision === "approved" ? "Approved" : "Rejected"} ${r.entry.model_family}. Saved with your name${r.episode ? " and in your journal" : ""}.`);
    },
    onError: (e) => toast(`Not saved: ${(e as Error).message}`),
  });
  const e = d.entry;
  return (
    <div className="card">
      <div style={{ padding: "14px 16px 16px", display: "grid", gap: 12 }}>
        {e.kind === "representative" && e.status === "proposed" && (
          <div className="note">A stand-in waiting for a person. Units with no make or model already use it, and outputs mark them as
            unconfirmed. Check its points against the template, then approve or reject it.</div>
        )}
        <dl className="kv">
          <dt>Make</dt><dd>{e.manufacturer || <span className="faint">ours</span>}</dd>
          <dt>Type</dt><dd>{e.type_label}</dd>
          <dt>Class</dt><dd>{e.brick_class}{e.template && <span className="mute"> · template {e.template}</span>}</dd>
          <dt>Model codes</dt><dd>{(e.model_codes ?? []).join(", ") || <span className="faint">none (make only)</span>}</dd>
          <dt>Proposed by</dt><dd>{e.proposed_by?.method ?? "—"}{e.proposed_by?.job && <span className="mute"> · {e.proposed_by.job}</span>}{e.proposed_by?.date && <span className="mute"> · {e.proposed_by.date}</span>}</dd>
          {e.approved_by && <><dt>Approved by</dt><dd>{e.approved_by}</dd></>}
          <dt>Seen in</dt><dd>{(e.seen_in ?? []).map((s: any) => `${s.project}${s.unit ? ` · ${s.unit}` : ""}`).join("; ") || "—"}</dd>
        </dl>
        {e.notes && <p className="small text2" style={{ whiteSpace: "pre-wrap" }}>{e.notes}</p>}
        {(e.protocols ?? []).length > 0 && (
          <div><div className="panel-title" style={{ marginBottom: 4 }}>Protocols</div>
            <Table rows={e.protocols as Record<string, any>[]} cols={[
              { key: "protocol", label: "Protocol", render: (p) => PROTOCOLS[p.protocol] ?? p.protocol },
              { key: "how", label: "How", render: (p) => String(p.how ?? "").replace(/_/g, " ") },
              { key: "page", label: "Read from", render: (p) => {
                const href = pageLink(d.documents.find((x) => x.id === p.document), p.page);
                return href ? <a className="link" href={href} target="_blank" rel="noreferrer">p. {p.page}</a> : <span className="faint">—</span>;
              } },
              { key: "quote", label: "What it says" },
            ]} /></div>
        )}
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

// --- a controller ------------------------------------------------------------------------------------------------------

const IO: Record<string, string> = {
  ui: "Universal input", uio: "Universal input or output", di: "Digital input", do: "Relay output", ao: "Analog output",
  triac: "Triac output", si: "Sensor input", co: "Configurable output",
};

export function ControllerWorkspace({ row, tab, onTab, docTypes, lead }: {
  row: Row; tab: string | null; onTab: (t: string) => void; docTypes: DocType[]; lead: ReactNode;
}) {
  const { data, error, isLoading } = useQuery({ queryKey: ["library-controller", row.id], queryFn: () => get<ControllerDetail>(`/api/library/controllers/${encodeURIComponent(row.id)}`) });
  const tabs: Tab[] = [["io", "Inputs and outputs", row.points || undefined], ["documents", "Documents", row.documents]];
  const cur = tabs.some((t) => t[0] === tab) ? tab! : "io";
  return (
    <>
      <Head row={row} lead={lead} tabs={tabs} tab={cur} onTab={onTab} picture={data?.picture} />
      {error ? <ErrorNote error={error} /> : isLoading || !data ? <div className="card pad"><Spinner /></div> : (
        <div className="lib-body">
          {cur === "io" && <ControllerIo d={data} />}
          {cur === "documents" && (
            <DocumentSlots slots={data.slots} docTypes={docTypes} name={`${row.manufacturer} ${row.model_family}`.trim()}
              postTo={`/api/library/controllers/${encodeURIComponent(row.id)}/documents`} cacheKey={["library-controller", row.id]} />
          )}
        </div>
      )}
    </>
  );
}

function ControllerIo({ d }: { d: ControllerDetail }) {
  const c = d.controller;
  const src = c.io_source;
  const doc = d.documents.find((x) => x.id === src?.document);
  return (
    <div className="card">
      <div style={{ padding: "14px 16px 16px", display: "grid", gap: 14 }}>
        {c.io_open && <div className="note warn">{c.io_open}</div>}
        <dl className="kv">
          <dt>Role</dt><dd>{c.type_label}<span className="mute"> · {c.brick_class}</span></dd>
          <dt>Model codes</dt><dd>{(c.model_codes ?? []).join(", ") || <span className="faint">—</span>}</dd>
          <dt>Protocols</dt><dd>{(c.protocols ?? []).map((p: string) => PROTOCOLS[p] ?? p).join(", ") || <span className="faint">—</span>}</dd>
          {c.power && <><dt>Power</dt><dd>{c.power}</dd></>}
          {c.bacnet_vendor_id != null && <><dt>BACnet vendor</dt><dd>{c.bacnet_vendor_id}</dd></>}
          {(c.parents ?? []).length > 0 && <><dt>Works under</dt><dd>{c.parents.join(", ")}</dd></>}
        </dl>
        {c.notes && <p className="small text2" style={{ whiteSpace: "pre-wrap" }}>{c.notes}</p>}
        <div>
          <div className="panel-title" style={{ marginBottom: 4 }}>Inputs and outputs · {c.points} in all</div>
          <Table rows={d.io} rowKey={(r) => r.kind} empty="A supervisory controller: its points come from the modules under it." cols={[
            { key: "kind", label: "Kind", render: (r) => IO[r.kind] ?? r.kind },
            { key: "count", label: "Count", num: true },
            { key: "what", label: "What they are" },
          ]} />
          {src && (
            <p className="xs mute" style={{ marginTop: 6 }}>
              Read from {pageLink(doc, src.page) ? <a className="link" href={pageLink(doc, src.page)} target="_blank" rel="noreferrer">{doc?.title ?? src.document}{src.page ? `, p. ${src.page}` : ""}</a> : src.document}
              {src.confidence != null && ` · confidence ${Math.round(src.confidence * 100)}%`}
            </p>
          )}
        </div>
        {(c.expansion ?? []).length > 0 && (
          <div><div className="panel-title" style={{ marginBottom: 4 }}>What it takes as expansion</div>
            <Table rows={c.expansion as Record<string, any>[]}
              cols={[...new Set((c.expansion as Record<string, any>[]).flatMap((x) => Object.keys(x)))].map((key) => ({ key, label: key.replace(/_/g, " ") }))} /></div>
        )}
      </div>
    </div>
  );
}

// --- documents, in the slots every item has ------------------------------------------------------------------------------

function DocumentSlots({ slots, docTypes, name, postTo, cacheKey, standIn }: {
  slots: Slot[]; docTypes: DocType[]; name: string; postTo: string; cacheKey: string[]; standIn?: boolean;
}) {
  const needed = slots.filter((s) => s.needed);
  const have = needed.filter((s) => s.documents.length).length;
  const [adding, setAdding] = useState<string | null>(null); // the slot whose form is open ("*": any kind)
  return (
    <>
      {standIn ? (
        <div className="note">A stand-in is ours: it follows the family's template, so it has no manufacturer documents. When a unit's
          make and model are known, that model's entry carries them. You can still attach a reference here.</div>
      ) : (
        <div className="row wrap" style={{ gap: 10 }}>
          <span className="small text2">{have} of {needed.length} kinds of document on hand</span>
          <div className="lib-cover">
            {needed.map((s) => <span key={s.key} className={`chip${s.documents.length ? " on" : ""}`}>{s.label}</span>)}
          </div>
        </div>
      )}
      <div className="lib-slots">
        {slots.map((s) => (
          <div key={s.key} className="card">
            <div className="card-head">
              <FileText size={15} />
              <h3 className="grow">{s.label}</h3>
              {s.documents.length ? <span className="badge good">{s.documents.length}</span> : s.needed ? <span className="badge warn">missing</span> : null}
            </div>
            <div className="lib-slot-body">
              <p className="xs mute">{s.what}.</p>
              {s.documents.map((x) => <DocRow key={x.id} d={x} />)}
              {!s.documents.length && <p className="small mute">Not in the library yet.</p>}
              {adding === s.key ? (
                <AttachForm types={docTypes.filter((t) => s.types.includes(t.value))} postTo={postTo} cacheKey={cacheKey} close={() => setAdding(null)} />
              ) : (
                <div className="row" style={{ gap: 6 }}>
                  <button className="btn sm" onClick={() => setAdding(s.key)}><Plus size={14} /> Attach a link</button>
                  {!s.documents.length && name && (
                    <a className="btn ghost sm" target="_blank" rel="noreferrer" title="Opens a web search in a new tab; attach the manufacturer's own document when you find it"
                      href={`https://www.google.com/search?q=${encodeURIComponent(`${name} ${s.label} pdf`)}`}><Search size={14} /> Search the web</a>
                  )}
                </div>
              )}
            </div>
          </div>
        ))}
        {standIn && !slots.length && (
          <div className="card"><div className="lib-slot-body">
            {adding === "*" ? <AttachForm types={docTypes} postTo={postTo} cacheKey={cacheKey} close={() => setAdding(null)} />
              : <button className="btn sm" style={{ justifySelf: "start" }} onClick={() => setAdding("*")}><Plus size={14} /> Attach a link</button>}
          </div></div>
        )}
      </div>
    </>
  );
}

function DocRow({ d }: { d: Doc }) {
  const meta = [d.type_label, d.pages ? `${d.pages} pages` : null, d.version || null].filter(Boolean).join(" · ");
  const sec = d.section;
  const open = pageLink(d, sec?.pages[0]);
  return (
    <div className="lib-doc">
      {open ? <a className="link" href={open} target="_blank" rel="noreferrer" title={d.file ? "Opens the library's copy" : "Opens the manufacturer's address"}><ExternalLink size={13} />{d.title || d.url}</a> : <span>{d.title}</span>}
      <div className="xs mute">{meta}</div>
      {sec && (
        <div className="xs text2" title={`Found by rule: a heading on the page${sec.why.length ? ` ("${sec.why.join('", "')}")` : ""}`}>
          Inside this document: {sec.pages.length === 1 ? "page" : "pages"} {sec.pages.map((p, i) => (
            <span key={p}>{i > 0 && ", "}<a className="link" href={pageLink(d, p)} target="_blank" rel="noreferrer">{p}</a></span>
          ))}{sec.more > 0 && ` and ${sec.more} more`}{sec.why[0] && <span className="mute"> · “{sec.why[0]}”</span>}
        </div>
      )}
      <div className="row wrap" style={{ gap: 6 }}>
        {d.read ? <span className="badge good" title="The library fetched this document and read its pages">read {d.fetched}</span>
          : <span className="badge" title="A link only: the library has not fetched or read it">link only</span>}
        {d.method === "human" && <span className="badge" title="Attached by a person">attached by {d.added_by}</span>}
        {d.method === "llm" && <span className="badge violet" title="Found by a web search, to be confirmed by a person">found by search</span>}
        {(d.cited_pages ?? []).length > 0 && (
          <span className="xs mute">cited: {d.cited_pages!.map((p, i) => (
            <span key={p}>{i > 0 && ", "}<a className="link" href={pageLink(d, p)} target="_blank" rel="noreferrer">p. {p}</a></span>
          ))}</span>
        )}
      </div>
      {d.note && <div className="xs mute">{d.note}</div>}
    </div>
  );
}

function AttachForm({ types, postTo, cacheKey, close }: { types: DocType[]; postTo: string; cacheKey: string[]; close: () => void }) {
  const qc = useQueryClient();
  const { toast } = useApp();
  const [type, setType] = useState(types[0]?.value ?? "other");
  const [title, setTitle] = useState("");
  const [url, setUrl] = useState("");
  const save = useMutation({
    mutationFn: () => send<EntryDetail | ControllerDetail>("POST", postTo, { type, title, url }),
    onSuccess: (r) => {
      qc.setQueryData(cacheKey, r);
      qc.invalidateQueries({ queryKey: ["library"] });
      toast("Attached. Saved with your name; the link is not read by the library yet.");
      close();
    },
    onError: (e) => toast(`Not attached: ${(e as Error).message}`),
  });
  const ok = title.trim().length > 0 && /^https?:\/\/\S+$/.test(url.trim());
  return (
    <form className="lib-attach" onSubmit={(e) => { e.preventDefault(); if (ok) save.mutate(); }}>
      {types.length > 1 && (
        <select className="input" value={type} onChange={(e) => setType(e.target.value)} aria-label="Kind of document">
          {types.map((t) => <option key={t.value} value={t.value}>{t.label}</option>)}
        </select>
      )}
      <input className="input" value={title} onChange={(e) => setTitle(e.target.value)} placeholder="Title, as the document names itself" aria-label="Title" autoFocus />
      <input className="input" value={url} onChange={(e) => setUrl(e.target.value)} placeholder="https://… the manufacturer's own page or PDF" aria-label="Web address" />
      <div className="row" style={{ gap: 6 }}>
        <button className="btn primary sm" type="submit" disabled={!ok || save.isPending}><Check size={14} /> Attach</button>
        <button className="btn ghost sm" type="button" onClick={close}>Cancel</button>
        {save.isPending && <Spinner size={14} />}
      </div>
    </form>
  );
}
