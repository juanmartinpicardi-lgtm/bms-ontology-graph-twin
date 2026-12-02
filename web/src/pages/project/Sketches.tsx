// Sketches (D10): upload, photograph or draw a hand sketch, single line or riser; it is read as a topology (units,
// their types, the links between them) and each unit and link waits in Review as a proposal. The sketch sits beside
// the graph it proposes: click an item to see where on the image it was read from. When the drawing does not form a
// working system, the page asks the same question the agent asks: interpret it, or keep it as drawn.
import { useEffect, useMemo, useRef, useState } from "react";
import { Link } from "react-router";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle, Camera, Check, Eraser, Image as ImageIcon, PenTool, RotateCcw, Trash2, Type, Undo2, Upload, X,
} from "lucide-react";
import { ApiError, enc, get, pp, send } from "../../api/client";
import type { Region, Sketch, SketchExample, SketchProposalRow } from "../../api/types";
import type { Ask } from "../../memory/api";
import { SaveAsRule } from "../../memory/SaveAsRule";
import { useApp, usePublishScreen } from "../../state";
import { Confidence, Empty, ErrorNote, Loading, Spinner, fmtWhen, humanClass } from "../../ui";
import { useProjectId } from "./ProjectLayout";
import { Page } from "../../shell/PageLayout";

const STATUS: Record<Sketch["status"], [string, string]> = {
  uploaded: ["", "Not read"],
  read: ["accent", "Read"],
  failed: ["bad", "Could not read"],
  proposed: ["violet", "In Review"],
};
// In Review until every item of it is decided.
const statusOf = (s: Sketch): [string, string] =>
  s.status === "proposed" && s.proposal_rows.length && !s.counts.proposed ? ["good", "Decided"] : STATUS[s.status];
const REL: Record<string, string> = { feeds: "feeds", hasPart: "part of", isOnNetwork: "on network", controls: "controls" };
const ORIGIN: Record<string, string> = { upload: "uploaded", photo: "photo", drawn: "drawn here", example: "test set" };
// The drawing pad's own pixels: ink on paper, like a scan. Image content, not a page colour, so not a token.
const PAPER = "rgb(255,255,255)", INK = "rgb(17,17,17)";

// One item of the sketch, before or after it went to Review.
type Item = {
  key: string; kind: "unit" | "link"; label: string; sub: string; region: Region | null; confidence: number;
  method: string; why: string; assumed: boolean; status: "read" | "matched" | "proposed" | "confirmed" | "rejected"; id?: string;
  tag?: string; src?: string; dst?: string; rel?: string; medium?: string | null;
};
const unitKey = (tag: string) => `u:${tag}`;
const linkKey = (src: string, rel: string, dst: string) => `l:${src}|${rel}|${dst}`;

function items(s: Sketch): Item[] {
  const rows = new Map<string, SketchProposalRow>();
  s.proposal_rows.forEach((r) => {
    const d = r.detail;
    rows.set(r.kind === "sketch_unit" ? unitKey(d.tag!) : linkKey(d.src!, d.rel!, d.dst!), r);
  });
  const out: Item[] = [];
  const seen = new Set<string>();
  const push = (it: Item) => { if (!seen.has(it.key)) { seen.add(it.key); out.push(it); } };
  const t = s.topology;
  const interpret = s.gaps?.choice === "interpret";
  const matched = new Set(t.matched ?? []);
  const fixes = interpret ? (t.problems ?? []).map((p) => p.fix) : [];
  [...(t.units ?? []).map((u) => ({ ...u, assumed: false })), ...fixes.flatMap((f) => f.units)].forEach((u) => {
    const r = rows.get(unitKey(u.tag));
    push({ key: unitKey(u.tag), kind: "unit", label: u.tag, sub: u.class ? humanClass(u.class) : "?",
      region: u.region ?? null, confidence: r?.confidence ?? u.confidence ?? 0.5, method: r?.method ?? u.method ?? "llm",
      why: u.why ?? "", assumed: !!u.assumed, status: r?.status ?? (matched.has(u.tag) ? "matched" : "read"), id: r?.id, tag: u.tag });
  });
  [...(t.links ?? []).map((l) => ({ ...l, assumed: false })), ...fixes.flatMap((f) => f.links)].forEach((l) => {
    const k = linkKey(l.src, l.rel, l.dst);
    const r = rows.get(k);
    push({ key: k, kind: "link", label: `${l.src} ${REL[l.rel] ?? l.rel} ${l.dst}`, sub: l.medium ? l.medium.toUpperCase() : "",
      region: l.region ?? null, confidence: r?.confidence ?? l.confidence ?? 0.5, method: r?.method ?? l.method ?? "llm",
      why: l.why ?? "", assumed: !!l.assumed, status: r?.status ?? "read", id: r?.id, src: l.src, dst: l.dst, rel: l.rel,
      medium: l.medium });
  });
  return out;
}

export function Sketches() {
  const project = useProjectId();
  const qc = useQueryClient();
  const { toast } = useApp();
  const base = `${pp(project)}/sketches`;
  // Under "proposals" so the dock's decisions (and the agent's) refresh this page too.
  const key = ["proposals", project, "sketches"];
  const { data, error, isLoading } = useQuery({ queryKey: key, queryFn: () => get<{ sketches: Sketch[] }>(base) });
  const [sid, setSid] = useState<string | null>(null);
  const sketches = data?.sketches ?? [];
  const cur = sketches.find((s) => s.id === sid) ?? sketches[0] ?? null;
  usePublishScreen({ page: "sketches", title: "Sketches", project, focus: cur ? { kind: "sketch", id: cur.id, label: cur.name } : null });
  const put = (s: Sketch) => {
    qc.setQueryData<{ sketches: Sketch[] }>(key, (d) => {
      const rest = (d?.sketches ?? []).filter((x) => x.id !== s.id);
      return { sketches: [s, ...rest].sort((a, b) => b.created_at.localeCompare(a.created_at)) };
    });
    setSid(s.id);
  };
  const fail = (what: string) => (e: unknown) => toast(`${what}: ${(e as Error).message}`);

  const add = useMutation({
    mutationFn: async (a: { file?: Blob; name: string; origin: string; example?: string }) => {
      if (a.example) return send<Sketch>("POST", `${base}/example`, { name: a.example });
      const fd = new FormData();
      fd.append("file", a.file!, a.name.endsWith(".png") || a.name.includes(".") ? a.name : `${a.name}.png`);
      fd.append("name", a.name.replace(/\.[a-z0-9]+$/i, ""));
      fd.append("origin", a.origin);
      const res = await fetch(base, { method: "POST", body: fd });
      if (!res.ok) {
        let msg = res.statusText;
        try { const b = await res.json(); msg = typeof b.detail === "string" ? b.detail : JSON.stringify(b.detail); } catch { /* not JSON */ }
        throw new ApiError(res.status, msg);
      }
      return (await res.json()) as Sketch;
    },
    onSuccess: (s) => {
      put(s);
      toast(s.status === "failed" ? `Could not read ${s.name}.` : `Read ${s.name}: ${s.topology.units.length} units, ${s.topology.links.length} links.`);
    },
    onError: fail("Could not add the sketch"),
  });

  if (error) return <Page><ErrorNote error={error} /></Page>;
  if (isLoading || !data) return <Loading what="Opening the sketches" />;

  return (
    <Page intro={<>A hand sketch, single line or riser becomes units and links. Nothing goes into the graph until a person
            confirms it: each one waits here and in Review, with where on the image it was read.</>}>

      <AddSketch busy={add.isPending} onAdd={(a) => add.mutate(a)} />

      {sketches.length === 0 && !add.isPending ? (
        <Empty icon={<PenTool size={22} />} title="No sketch yet">
          Upload a drawing, take a photo of a paper sketch, draw one above, or try one from the test set.
        </Empty>
      ) : (
        <div className="row" style={{ gap: 14, alignItems: "flex-start", marginTop: 14 }}>
          <div className="col" style={{ gap: 6, width: 220, flexShrink: 0 }}>
            <div className="panel-title">This project's sketches</div>
            {add.isPending && <div className="eq-row on"><Spinner size={14} /> <span className="small">Reading the sketch…</span></div>}
            {sketches.map((s) => (
              <button key={s.id} className={`eq-row${cur?.id === s.id ? " on" : ""}`} onClick={() => setSid(s.id)}
                style={{ display: "flex", flexDirection: "column", alignItems: "flex-start", gap: 2, textAlign: "left" }}>
                <span className="ellipsis" style={{ maxWidth: "100%" }}>{s.name}</span>
                <span className="row xs mute" style={{ gap: 6 }}>
                  <span className={`badge ${statusOf(s)[0]}`}>{statusOf(s)[1]}</span>
                  {ORIGIN[s.origin] ?? s.origin}
                </span>
              </button>
            ))}
          </div>
          <div className="grow" style={{ minWidth: 0 }}>
            {cur && <SketchView key={cur.id} s={cur} base={base} project={project} onChange={put}
              onGone={() => { qc.invalidateQueries({ queryKey: key }); setSid(null); }} />}
          </div>
        </div>
      )}
    </Page>
  );
}

// Upload / photo / draw / test set.
function AddSketch({ busy, onAdd }: { busy: boolean; onAdd: (a: { file?: Blob; name: string; origin: string; example?: string }) => void }) {
  const [mode, setMode] = useState<"upload" | "draw" | "examples">("upload");
  const fileRef = useRef<HTMLInputElement>(null);
  const camRef = useRef<HTMLInputElement>(null);
  const [over, setOver] = useState(false);
  const ex = useQuery({ queryKey: ["sketch-examples"], queryFn: () => get<{ examples: SketchExample[] }>("/api/sketches/examples"), enabled: mode === "examples" });
  const pick = (origin: string) => (e: React.ChangeEvent<HTMLInputElement>) => {
    const f = e.target.files?.[0];
    if (f) onAdd({ file: f, name: f.name, origin });
    e.target.value = "";
  };
  return (
    <div className="card pad">
      <div className="row" style={{ gap: 10, marginBottom: 12 }}>
        <div className="seg">
          <button className={mode === "upload" ? "on" : ""} onClick={() => setMode("upload")}><Upload size={13} /> Upload or photo</button>
          <button className={mode === "draw" ? "on" : ""} onClick={() => setMode("draw")}><PenTool size={13} /> Draw</button>
          <button className={mode === "examples" ? "on" : ""} onClick={() => setMode("examples")}><ImageIcon size={13} /> Test set</button>
        </div>
        <span className="grow" />
        {busy && <span className="row small mute" style={{ gap: 6 }}><Spinner size={14} /> Reading: about 15 to 30 seconds</span>}
      </div>
      {mode === "upload" && (
        <div className={`drop${over ? " on" : ""}`}
          onDragOver={(e) => { e.preventDefault(); setOver(true); }} onDragLeave={() => setOver(false)}
          onDrop={(e) => { e.preventDefault(); setOver(false); const f = e.dataTransfer.files?.[0]; if (f) onAdd({ file: f, name: f.name, origin: "upload" }); }}>
          <div className="col" style={{ gap: 8, alignItems: "center" }}>
            <span className="small mute">Drop a PNG or JPEG of a sketch, single line or riser here</span>
            <div className="row" style={{ gap: 8 }}>
              <button className="btn sm" disabled={busy} onClick={() => fileRef.current?.click()}><Upload size={14} /> Choose a file</button>
              <button className="btn sm" disabled={busy} onClick={() => camRef.current?.click()}><Camera size={14} /> Take a photo</button>
            </div>
          </div>
          <input ref={fileRef} type="file" accept="image/png,image/jpeg,image/webp" hidden onChange={pick("upload")} />
          <input ref={camRef} type="file" accept="image/*" capture="environment" hidden onChange={pick("photo")} />
        </div>
      )}
      {mode === "draw" && <DrawPad busy={busy} onDone={(b, name) => onAdd({ file: b, name, origin: "drawn" })} />}
      {mode === "examples" && (
        ex.isLoading ? <Loading what="Listing the test set" /> : (
          <table className="plain">
            <thead><tr><th>Sketch</th><th>Style</th><th>Units</th><th>Links</th><th>Works as drawn</th><th /></tr></thead>
            <tbody>
              {(ex.data?.examples ?? []).map((e) => (
                <tr key={e.name}>
                  <td>{e.title}<div className="xs mute mono">{e.name}</div></td>
                  <td className="small">{e.style.replace(/_/g, " ")}</td>
                  <td className="num">{e.units}</td>
                  <td className="num">{e.links}</td>
                  <td>{e.works ? <span className="badge good">Yes</span> : <span className="badge warn">No</span>}</td>
                  <td><button className="btn sm" disabled={busy} onClick={() => { onAdd({ name: e.name, origin: "example", example: e.name }); setMode("upload"); }}>Add</button></td>
                </tr>
              ))}
            </tbody>
          </table>
        )
      )}
    </div>
  );
}

// A plain drawing pad: pen, eraser, text, undo, clear. Saved as a PNG on white, like a scan.
function DrawPad({ busy, onDone }: { busy: boolean; onDone: (b: Blob, name: string) => void }) {
  const W = 1200, H = 800;
  const ref = useRef<HTMLCanvasElement>(null);
  const [tool, setTool] = useState<"pen" | "eraser" | "text">("pen");
  const [text, setText] = useState("AHU-1");
  const [name, setName] = useState("Drawn sketch");
  const undo = useRef<ImageData[]>([]);
  const drawing = useRef(false);
  const [dirty, setDirty] = useState(false);
  const ctx = () => ref.current!.getContext("2d")!;
  const clear = () => { const c = ctx(); c.fillStyle = PAPER; c.fillRect(0, 0, W, H); setDirty(false); undo.current = []; };
  useEffect(clear, []); // eslint-disable-line react-hooks/exhaustive-deps
  const at = (e: React.PointerEvent) => {
    const r = ref.current!.getBoundingClientRect();
    return [((e.clientX - r.left) / r.width) * W, ((e.clientY - r.top) / r.height) * H];
  };
  const snap = () => { undo.current.push(ctx().getImageData(0, 0, W, H)); if (undo.current.length > 30) undo.current.shift(); };
  const down = (e: React.PointerEvent) => {
    const [x, y] = at(e);
    snap();
    setDirty(true);
    const c = ctx();
    if (tool === "text") {
      c.fillStyle = INK;
      c.font = "28px 'Bradley Hand', 'Noteworthy', 'Comic Sans MS', cursive";
      c.fillText(text, x, y);
      return;
    }
    drawing.current = true;
    (e.target as Element).setPointerCapture(e.pointerId);
    c.strokeStyle = tool === "eraser" ? PAPER : INK;
    c.lineWidth = tool === "eraser" ? 28 : 3;
    c.lineCap = "round"; c.lineJoin = "round";
    c.beginPath(); c.moveTo(x, y);
  };
  const move = (e: React.PointerEvent) => {
    if (!drawing.current) return;
    const [x, y] = at(e);
    const c = ctx();
    c.lineTo(x, y); c.stroke();
  };
  const up = () => { drawing.current = false; };
  return (
    <div className="col" style={{ gap: 8 }}>
      <div className="row" style={{ gap: 8, flexWrap: "wrap" }}>
        <div className="seg">
          <button className={tool === "pen" ? "on" : ""} onClick={() => setTool("pen")}><PenTool size={13} /> Pen</button>
          <button className={tool === "eraser" ? "on" : ""} onClick={() => setTool("eraser")}><Eraser size={13} /> Eraser</button>
          <button className={tool === "text" ? "on" : ""} onClick={() => setTool("text")}><Type size={13} /> Text</button>
        </div>
        {tool === "text" && <input className="input" style={{ width: 140 }} value={text} onChange={(e) => setText(e.target.value)} placeholder="Tag to place" />}
        <button className="btn sm ghost" disabled={!undo.current.length} onClick={() => { const d = undo.current.pop(); if (d) ctx().putImageData(d, 0, 0); setDirty(undo.current.length > 0); }}><Undo2 size={14} /> Undo</button>
        <button className="btn sm ghost" onClick={clear}><RotateCcw size={14} /> Clear</button>
        <span className="grow" />
        <input className="input" style={{ width: 200 }} value={name} onChange={(e) => setName(e.target.value)} aria-label="Sketch name" />
        <button className="btn sm primary" disabled={busy || !dirty}
          onClick={() => ref.current!.toBlob((b) => b && onDone(b, name.trim() || "Drawn sketch"), "image/png")}>
          <Check size={14} /> Read this sketch
        </button>
      </div>
      <div className="xs mute">Draw boxes or circles for units, write their tags (CH-1, CHWP-1, AHU-1, VAV-1), and lines between them. Arrows give the direction of flow.</div>
      <canvas data-voice-via="none: freehand drawing needs a pointer; say the units and links instead (propose_add), or upload a photo" ref={ref} width={W} height={H} onPointerDown={down} onPointerMove={move} onPointerUp={up} onPointerLeave={up}
        style={{ width: "100%", aspectRatio: `${W} / ${H}`, border: "1px solid var(--line-strong)", borderRadius: "var(--r)", touchAction: "none",
          cursor: tool === "text" ? "text" : "crosshair" }} />
    </div>
  );
}

function SketchView({ s, base, project, onChange, onGone }: {
  s: Sketch; base: string; project: string; onChange: (s: Sketch) => void; onGone: () => void;
}) {
  const qc = useQueryClient();
  const { toast } = useApp();
  const url = `${base}/${enc(s.id)}`;
  const all = useMemo(() => items(s), [s]);
  const [sel, setSel] = useState<string | null>(null);
  const [asSystem, setAsSystem] = useState(s.as_system ?? "");
  const [asks, setAsks] = useState<Ask[]>([]);
  const selected = all.find((i) => i.key === sel) ?? null;
  const refresh = () => qc.invalidateQueries({ queryKey: ["proposals", project] });
  const fail = (what: string) => (e: unknown) => {
    const m = (e as Error).message;
    toast(`${what}: ${m.includes("needs_answer") ? "answer the question above first" : m}`);
  };

  const reread = useMutation({ mutationFn: () => send<Sketch>("POST", `${url}/read`), onSuccess: onChange, onError: fail("Could not read it") });
  const gaps = useMutation({
    mutationFn: (choice: "interpret" | "keep") => send<{ sketch: Sketch; asks: Ask[]; added: string[] }>("POST", `${url}/gaps`, { choice }),
    onSuccess: (r) => { onChange(r.sketch); setAsks(r.asks ?? []); refresh(); },
    onError: fail("Could not save the answer"),
  });
  const propose = useMutation({
    mutationFn: () => send<{ sketch: Sketch; summary: string; rule: string | null }>("POST", `${url}/propose`, { as_system: asSystem }),
    onSuccess: (r) => { onChange(r.sketch); refresh(); toast(r.summary); },
    onError: fail("Could not send it to Review"),
  });
  const decide = useMutation({
    mutationFn: (a: { decision: "confirm" | "reject"; ids?: string[] }) =>
      send<{ sketch: Sketch; decided: { status: string }[]; failed: { id: string; error: string }[] }>("POST", `${url}/decide`, a),
    onSuccess: (r, a) => {
      onChange(r.sketch); refresh();
      const n = r.decided.length;
      toast(`${a.decision === "confirm" ? "Confirmed" : "Rejected"} ${n} ${n === 1 ? "item" : "items"}.${r.failed.length ? ` ${r.failed.length} could not be: ${r.failed[0].error}` : ""}`);
    },
    onError: fail("Could not decide"),
  });
  const del = useMutation({ mutationFn: () => send("DELETE", url), onSuccess: onGone, onError: fail("Could not delete") });

  const busy = reread.isPending || gaps.isPending || propose.isPending || decide.isPending;
  const t = s.topology;
  const units = all.filter((i) => i.kind === "unit");
  const links = all.filter((i) => i.kind === "link");
  const waiting = all.filter((i) => i.status === "proposed").length;
  const problems = t.problems ?? [];

  return (
    <div className="col" style={{ gap: 12 }}>
      <div className="row" style={{ gap: 10, alignItems: "baseline" }}>
        <h3>{s.name}</h3>
        <span className={`badge ${statusOf(s)[0]}`}>{statusOf(s)[1]}</span>
        <span className="xs mute">{t.title || t.kind?.replace(/_/g, " ")}{t.read ? ` · read by ${t.read.model} in ${t.read.latency_s.toFixed(0)} s, $${t.read.cost_usd.toFixed(3)}` : ""} · {fmtWhen(s.created_at)}</span>
        <span className="grow" />
        {s.status !== "proposed" && <button className="btn sm ghost" disabled={busy} onClick={() => reread.mutate()}>{reread.isPending ? <Spinner size={14} /> : <RotateCcw size={14} />} Read again</button>}
        {s.status !== "proposed" && <button className="btn sm ghost danger" disabled={busy} onClick={() => del.mutate()} title="Delete this sketch"><Trash2 size={14} /></button>}
      </div>

      {s.status === "failed" && <div className="note bad"><AlertTriangle size={14} /> {s.error || "The model could not read this image."}</div>}

      {problems.length > 0 && (
        <div className={`note ${s.gaps?.choice ? "" : "warn"}`} style={{ flexDirection: "column", alignItems: "stretch", gap: 8 }}>
          <div className="row" style={{ gap: 8, alignItems: "flex-start" }}>
            <AlertTriangle size={14} style={{ marginTop: 2 }} />
            <div className="grow">
              <div>It does not look like a working system.</div>
              <ul style={{ margin: "4px 0 0 16px", padding: 0 }}>{problems.map((p, i) => <li key={i} className="small">{p.message}</li>)}</ul>
            </div>
          </div>
          {s.gaps?.choice ? (
            <div className="small mute">
              {s.gaps.choice === "interpret" ? "Interpreted: the missing pieces are added as assumed proposals" : "Kept as drawn"}
              {s.gaps.rule ? ` (by your saved rule)` : s.gaps.by ? `, by ${s.gaps.by}` : ""}.
            </div>
          ) : (
            <div className="row" style={{ gap: 8 }}>
              <span className="small grow">Interpret it (I'll add the missing pieces as proposals, marked as assumed), or keep it as drawn?</span>
              <button className="btn sm primary" disabled={busy} onClick={() => gaps.mutate("interpret")}>Interpret it</button>
              <button className="btn sm" disabled={busy} onClick={() => gaps.mutate("keep")}>Keep as drawn</button>
            </div>
          )}
          {asks.length > 0 && <SaveAsRule asks={asks} onDone={(id) => setAsks((a) => a.filter((x) => x.id !== id))} />}
        </div>
      )}

      <div className="grid-cards" style={{ gridTemplateColumns: "repeat(auto-fit, minmax(380px, 1fr))" }}>
        <div className="card">
          <div className="card-head"><h3>The sketch</h3><span className="grow" /><span className="xs mute">{selected?.region ? "Where it was read" : "Click an item to see where it was read"}</span></div>
          <SketchImage src={`${url}/image`} w={s.width} h={s.height} items={all} sel={sel} onSel={setSel} />
        </div>
        <div className="card">
          <div className="card-head"><h3>The graph it proposes</h3><span className="grow" /><Legend /></div>
          <ProposedGraph items={all} w={s.width} h={s.height} sel={sel} onSel={setSel} />
        </div>
      </div>

      {s.status === "read" && (
        <div className="card pad row" style={{ gap: 10, flexWrap: "wrap" }}>
          <div className="grow small">
            {units.length} units and {links.length} links. Send them to Review: each one is a proposal a person confirms or rejects.
            {problems.length > 0 && !s.gaps?.choice && <span className="mute"> Answer the question above first.</span>}
          </div>
          <input className="input" style={{ width: 240 }} value={asSystem} onChange={(e) => setAsSystem(e.target.value)}
            placeholder="As a system, e.g. chilled water plant" aria-label="Add as a system" />
          <button className="btn sm primary" disabled={busy || (problems.length > 0 && !s.gaps?.choice)} onClick={() => propose.mutate()}>
            {propose.isPending ? <Spinner size={14} /> : <Check size={14} />} Add to Review
          </button>
        </div>
      )}
      {s.status === "proposed" && (
        <div className="card pad row" style={{ gap: 10, flexWrap: "wrap" }}>
          <div className="grow small">
            {s.counts.proposed} waiting, {s.counts.confirmed} confirmed, {s.counts.rejected} rejected
            {s.as_system ? <> · added as <b style={{ fontWeight: 500 }}>{s.as_system}</b></> : null}.{" "}
            <Link className="link" to={`/p/${project}/review`}>Open Review</Link>
          </div>
          <button className="btn sm ghost danger" disabled={busy || !waiting} onClick={() => decide.mutate({ decision: "reject" })}><X size={14} /> Reject all waiting</button>
          <button className="btn sm good" disabled={busy || !waiting} onClick={() => decide.mutate({ decision: "confirm" })}>
            {decide.isPending ? <Spinner size={14} /> : <Check size={14} />} Confirm all waiting ({waiting})
          </button>
        </div>
      )}

      <div className="card">
        <table className="plain">
          <thead><tr><th>Item</th><th>Type or medium</th><th>Confidence</th><th>How</th><th>Status</th><th /></tr></thead>
          <tbody>
            {all.map((i) => (
              <tr key={i.key} data-voice-row onClick={() => setSel(i.key === sel ? null : i.key)} style={{ cursor: "pointer", background: i.key === sel ? "var(--accent-soft)" : undefined }}>
                <td>
                  <span className="mono small">{i.label}</span>
                  {i.assumed && <span className="badge warn" style={{ marginLeft: 6 }}>assumed</span>}
                  {i.why && <div className="xs mute">{i.why}</div>}
                </td>
                <td className="small">{i.sub}</td>
                <td><Confidence value={i.confidence} /></td>
                <td className="xs mute">{i.method}</td>
                <td><ItemStatus st={i.status} /></td>
                <td onClick={(e) => e.stopPropagation()} data-voice-via="not a control: keeps a click on the buttons inside from opening the row">
                  {i.status === "proposed" && i.id && (
                    <div className="row" style={{ gap: 4 }}>
                      <button className="btn sm icon ghost" title="Confirm" aria-label="Confirm" disabled={busy} onClick={() => decide.mutate({ decision: "confirm", ids: [i.id!] })}><Check size={14} /></button>
                      <button className="btn sm icon ghost" title="Reject" aria-label="Reject" disabled={busy} onClick={() => decide.mutate({ decision: "reject", ids: [i.id!] })}><X size={14} /></button>
                    </div>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

function ItemStatus({ st }: { st: Item["status"] }) {
  if (st === "read") return <span className="badge">Not sent</span>;
  if (st === "matched") return <span className="badge good" title="A unit with this tag was already in the graph: nothing to add">Already in the graph</span>;
  if (st === "proposed") return <span className="badge violet">Proposed</span>;
  if (st === "confirmed") return <span className="badge good">Confirmed</span>;
  return <span className="badge bad">Rejected</span>;
}

const tone = (i: Item) => i.status === "confirmed" || i.status === "matched" ? "good" : i.status === "rejected" ? "faint" : i.status === "proposed" ? "violet" : "text-2";

function Legend() {
  return (
    <span className="row xs mute" style={{ gap: 10 }}>
      <span className="row" style={{ gap: 4 }}><span className="dot" style={{ background: "var(--violet)" }} />proposed</span>
      <span className="row" style={{ gap: 4 }}><span className="dot" style={{ background: "var(--good)" }} />confirmed</span>
      <span className="row" style={{ gap: 4 }}><span className="dot" style={{ background: "var(--warn)" }} />assumed</span>
    </span>
  );
}

// The image with the read regions drawn over it; the selected item's region stands out.
function SketchImage({ src, w, h, items, sel, onSel }: { src: string; w: number; h: number; items: Item[]; sel: string | null; onSel: (k: string | null) => void }) {
  const W = w || 1200, H = h || 800;
  const units = items.filter((i) => i.kind === "unit" && i.region);
  const cur = items.find((i) => i.key === sel);
  return (
    <div style={{ position: "relative", lineHeight: 0, borderTop: "1px solid var(--line)" }}>
      <img src={src} alt="The sketch" style={{ width: "100%", display: "block" }} />
      <svg viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="none" style={{ position: "absolute", inset: 0, width: "100%", height: "100%" }}>
        {units.map((i) => {
          const [x0, y0, x1, y1] = i.region!;
          const on = i.key === sel;
          return (
            <rect key={i.key} x={x0 * W} y={y0 * H} width={(x1 - x0) * W} height={(y1 - y0) * H} rx={4}
              fill={on ? "var(--accent-soft)" : "transparent"} stroke={on ? "var(--accent)" : "var(--violet)"}
              strokeOpacity={on ? 1 : 0.35} strokeWidth={on ? 3 : 1.5} vectorEffect="non-scaling-stroke"
              style={{ cursor: "pointer" }} onClick={() => onSel(on ? null : i.key)} role="button" data-voice={i.label} aria-pressed={on}>
              <title>{i.label} · {i.sub}</title>
            </rect>
          );
        })}
        {cur && cur.kind === "link" && cur.region && (() => {
          const [x0, y0, x1, y1] = cur.region;
          return <rect x={x0 * W} y={y0 * H} width={Math.max((x1 - x0) * W, 6)} height={Math.max((y1 - y0) * H, 6)} rx={4}
            fill="var(--accent-soft)" stroke="var(--accent)" strokeWidth={3} vectorEffect="non-scaling-stroke" />;
        })()}
      </svg>
    </div>
  );
}

// The proposed graph, each unit placed where it was drawn, so the two sides read alike.
function ProposedGraph({ items, w, h, sel, onSel }: { items: Item[]; w: number; h: number; sel: string | null; onSel: (k: string | null) => void }) {
  const W = 1000, H = Math.round(1000 * ((h || 800) / (w || 1200)));
  const pos = useMemo(() => {
    const m = new Map<string, [number, number]>();
    const units = items.filter((i) => i.kind === "unit");
    units.forEach((u) => {
      if (u.region) m.set(u.tag!, [((u.region[0] + u.region[2]) / 2) * W, ((u.region[1] + u.region[3]) / 2) * H]);
    });
    // Assumed units have no region: put them next to the unit they complete, else along the bottom.
    let free = 0;
    units.filter((u) => !m.has(u.tag!)).forEach((u) => {
      const link = items.find((l) => l.kind === "link" && (l.src === u.tag || l.dst === u.tag) && m.has(l.src === u.tag ? l.dst! : l.src!));
      const near = link ? m.get(link.src === u.tag ? link.dst! : link.src!) : undefined;
      if (near) {
        let p: [number, number] = [Math.min(near[0] + 130, W - 70), near[1] + 70];
        while ([...m.values()].some((q) => Math.abs(q[0] - p[0]) < 90 && Math.abs(q[1] - p[1]) < 40)) p = [p[0], p[1] + 50];
        m.set(u.tag!, p);
      } else m.set(u.tag!, [90 + 150 * free++, H - 40]);
    });
    return m;
  }, [items, W, H]);
  const units = items.filter((i) => i.kind === "unit");
  const links = items.filter((i) => i.kind === "link" && pos.has(i.src!) && pos.has(i.dst!));
  if (!units.length) return <div style={{ padding: 18 }} className="small mute">Nothing read yet.</div>;
  // Crop to the units, so a drawing that uses a strip of its page still reads at a legible size.
  const xs = [...pos.values()].map((p) => p[0]), ys = [...pos.values()].map((p) => p[1]);
  const cx = (Math.min(...xs) + Math.max(...xs)) / 2, cy = (Math.min(...ys) + Math.max(...ys)) / 2;
  const vw = Math.max(Math.max(...xs) - Math.min(...xs) + 200, 480);
  const vh = Math.max(Math.max(...ys) - Math.min(...ys) + 110, vw * 0.45);
  const k = Math.max(1, vw / 520); // glyphs grow with the crop, so they keep a legible size on screen
  return (
    <svg viewBox={`${cx - vw / 2} ${cy - vh / 2} ${vw} ${vh}`} style={{ width: "100%", display: "block", borderTop: "1px solid var(--line)", background: "var(--surface-2)" }}>
      <defs>
        {["violet", "good", "faint", "text-2", "accent", "warn"].map((c) => (
          <marker key={c} id={`sk-arrow-${c}`} viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
            <path d="M0,0 L10,5 L0,10 z" fill={`var(--${c})`} />
          </marker>
        ))}
      </defs>
      {links.map((l) => {
        const [x1, y1] = pos.get(l.src!)!, [x2, y2] = pos.get(l.dst!)!;
        const on = l.key === sel;
        const c = on ? "accent" : l.assumed ? "warn" : tone(l);
        const dx = x2 - x1, dy = y2 - y1, d = Math.hypot(dx, dy) || 1;
        // A link with a twin between the same two units (a return line, an assumed piece) bends, so both show.
        const twin = links.some((o) => o !== l && ((o.src === l.src && o.dst === l.dst) || (o.src === l.dst && o.dst === l.src)));
        const bend = l.assumed || twin ? 46 * k * (l.src! < l.dst! ? 1 : -1) : 0;
        const mx = (x1 + x2) / 2 - (dy / d) * bend, my = (y1 + y2) / 2 + (dx / d) * bend;
        // Stop the arrow at the box's edge, coming from the control point.
        const ex = x2 - mx, ey = y2 - my, ed = Math.hypot(ex, ey) || 1;
        const end: [number, number] = l.rel === "feeds" ? [x2 - (ex / ed) * 36 * k, y2 - (ey / ed) * 20 * k] : [x2, y2];
        const path = `M${x1},${y1} Q${mx},${my} ${end[0]},${end[1]}`;
        const net = l.rel === "isOnNetwork" || l.rel === "controls";
        return (
          <g key={l.key} style={{ cursor: "pointer" }} onClick={() => onSel(on ? null : l.key)} role="button" data-voice={l.label} aria-pressed={on}>
            <path d={path} fill="none" stroke="transparent" strokeWidth={14 * k} />
            <path d={path} fill="none" stroke={`var(--${c})`} strokeWidth={(on ? 3 : 1.6) * k}
              strokeDasharray={l.assumed ? `${6 * k} ${5 * k}` : net ? `${2 * k} ${4 * k}` : l.rel === "hasPart" ? `${1 * k} ${3 * k}` : undefined}
              markerEnd={l.rel === "feeds" ? `url(#sk-arrow-${c})` : undefined} opacity={l.status === "rejected" ? 0.5 : 1} />
            {on && <text x={mx} y={my - 8 * k} textAnchor="middle" fontSize={14 * k} fill="var(--accent)">{REL[l.rel!]}{l.medium ? ` · ${l.medium.toUpperCase()}` : ""}</text>}
            <title>{l.label}{l.medium ? ` (${l.medium})` : ""}</title>
          </g>
        );
      })}
      {units.map((u) => {
        const [x, y] = pos.get(u.tag!)!;
        const on = u.key === sel;
        const c = `var(--${on ? "accent" : u.assumed ? "warn" : tone(u)})`;
        const tw = Math.max(64, u.label.length * 9 + 18);
        return (
          <g key={u.key} transform={`translate(${x},${y}) scale(${k})`} style={{ cursor: "pointer" }} onClick={() => onSel(on ? null : u.key)} role="button" data-voice={u.label} aria-pressed={on} opacity={u.status === "rejected" ? 0.5 : 1}>
            <rect x={-tw / 2} y={-17} width={tw} height={34} rx={4} fill="var(--surface)" stroke={c} strokeWidth={on ? 3 : 1.5}
              strokeDasharray={u.assumed ? "5 4" : undefined} />
            <text y={-1} textAnchor="middle" fontSize={14} fill="var(--text)" style={{ fontFamily: "var(--mono)" }}>{u.label}</text>
            <text y={12} textAnchor="middle" fontSize={10} fill="var(--mute)">{u.sub.length > 22 ? u.sub.slice(0, 21) + "…" : u.sub}</text>
            <title>{u.label} · {u.sub}{u.assumed ? " (assumed)" : ""}</title>
          </g>
        );
      })}
    </svg>
  );
}
