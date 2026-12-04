// The welcome tour's four stages. Nothing here is drawn for the tour: each stage is a real view of the app with its
// real data, driven by the same commands the agent sends (docs/viewer-commands.md), so it always shows the project
// as it is today.
//
//   Voice commands        Alpha's digital twin (views/twin), the commands a spoken request becomes, their receipts
//   Floor plans to twin   a building of the guided setup: its own sheet, every fact read from it with the method
//                         that found it (rule, model, person), its open questions, then the building they make
//   Sequences to graph    Alpha's sequences of operation (sequences/page), what they found in the graph, the graph
//   Simulated testing     one of Alpha's air handlers in 3D (views/equipment) on simulated values
//
// Alpha was mapped from a BMS export and has no drawings, so the floor-plan stage uses the setup building with the
// most read from its plans. A stage whose data is missing says so in one line and the tour moves on.
import { useEffect, useMemo, useRef, useState, type ComponentType, type ReactNode } from "react";
import { useQuery } from "@tanstack/react-query";
import { Activity, Check, CircleAlert, FileText, Layers, Share2 } from "lucide-react";
import { enc, get, pp } from "../api/client";
import { Spinner } from "../ui";
import { VoiceBars } from "../shell/AiMark";
import { unitViewerSrc, withShell } from "../viewer3d/pool";
import { useViewerLink, type Receipt } from "./link";

const P = "alpha/names_paths";
export type SceneProps = { step: number; run: number; theme: string; done: () => void };
export type Feature = {
  id: string; chip: string; icon: ReactNode; title: string; lead: string; cta: string; to: () => string;
  steps: { label: string; say: string; ms: number }[]; Scene: ComponentType<SceneProps>;
};

const wait = (ms: number) => new Promise((r) => setTimeout(r, ms));
const quick = typeof matchMedia !== "undefined" && matchMedia("(prefers-reduced-motion: reduce)").matches;

/** Run a step's action each time the step is entered; tell the tour when it has finished, so the timer starts then. */
function useStep(p: SceneProps, act: (step: number, live: () => boolean) => Promise<void>) {
  const now = useRef({ act, done: p.done });
  now.current = { act, done: p.done };
  useEffect(() => {
    let on = true;
    now.current.act(p.step, () => on).then(() => on && now.current.done(), () => on && now.current.done());
    return () => { on = false; };
  }, [p.run, p.step]);
}

function Frame({ link, src, title, hidden }: { link: { ref: React.RefObject<HTMLIFrameElement | null> }; src: string; title: string; hidden?: boolean }) {
  const [loaded, setLoaded] = useState(false);
  useEffect(() => setLoaded(false), [src]);
  return (
    <div className="viewer wn-view" hidden={hidden}>
      <iframe ref={link.ref} src={src} title={title} onLoad={() => setLoaded(true)} className={loaded ? "on" : ""} />
      <div className="loading" style={{ opacity: loaded ? 0 : 1, pointerEvents: "none" }} role="status">
        <div className="skeleton skel-fill" />
        <div className="row"><Spinner /> Opening the {title.toLowerCase()}…</div>
      </div>
    </div>
  );
}

const Note = ({ children }: { children: ReactNode }) => <div className="wn-empty"><div className="note"><CircleAlert size={15} /><div>{children}</div></div></div>;

// ── 1 · Voice commands ───────────────────────────────────────────────────────────────────────────────────────────

type Act = [string, Record<string, unknown>];
const hhmm = (h: number) => `${String(Math.floor(h)).padStart(2, "0")}:${String(Math.round((h % 1) * 60)).padStart(2, "0")}`;
const last = (r: Receipt[]) => r[r.length - 1]?.state ?? {};
const SPOKEN: { say: string; acts: Act[]; reply: (r: Receipt[]) => string }[] = [
  { say: "Show me the building as it is right now.",
    acts: [["focus", {}], ["show_floor", { floor: "all" }], ["set_view", { mode: "3d", style: "realistic", explode: 0, color_by: "status", now: true, season: true, weather: true }]],
    reply: (r) => { const s = last(r); return `Here is Alpha${s.place ? ` in ${s.place}` : ""}, at ${hhmm(s.hour ?? 12)} its time${s.weather_now ? `: ${String(s.weather_now).toLowerCase()}` : ""}. The sun, the season and the weather follow the building’s own clock.`; } },
  { say: "Go to the second floor.",
    acts: [["set_view", { mode: "3d", style: "realistic", explode: 0 }], ["show_floor", { floor: "2" }]],
    reply: (r) => `${r[1]?.result?.label ?? "Level 2"}. The floors above lift away so you can see in.` },
  { say: "Which zone is running warm? Show me.",
    acts: [["select", { target: "VAV 1-2-81" }]],
    reply: (r) => `${r[0]?.result?.label ?? "VAV 1-2-81"} is warm, with its damper wide open (simulated values). It’s selected, and what feeds it is drawn as flow lines.` },
  { say: "Whole building, coloured by system, floors apart.",
    acts: [["focus", {}], ["show_floor", { floor: "all" }], ["set_view", { style: "analysis", color_by: "system", explode: 1 }]],
    reply: () => "Analysis view, coloured by system, every floor spread out so each one shows." },
];
type Turn = { k: number; said: string; reply: string; rc: Receipt[]; done: boolean };

function VoiceScene(p: SceneProps) {
  const src = `${pp(P)}/views/twin?theme=${p.theme}&compact=1`;
  const v = useViewerLink(src);
  const [turns, setTurns] = useState<Turn[]>([]);
  const [phase, setPhase] = useState<"wait" | "listening" | "thinking" | "speaking">("wait");
  const log = useRef<HTMLDivElement>(null);
  const patch = (t: Partial<Turn>) => setTurns((old) => old.map((x, i) => (i === old.length - 1 ? { ...x, ...t } : x)));
  useStep(p, async (k, live) => {
    const t = SPOKEN[k];
    setTurns((old) => [...old.filter((x) => x.k < k && x.done), { k, said: "", reply: "", rc: [], done: false }]);
    setPhase("wait");
    await v.ready();
    if (!live()) return;
    setPhase("listening");
    const words = t.say.split(" ");
    for (let i = 1; i <= words.length; i++) { patch({ said: words.slice(0, i).join(" ") }); await wait(quick ? 0 : 110); if (!live()) return; }
    setPhase("thinking");
    const rc: Receipt[] = [];
    for (const [c, a] of t.acts) { rc.push({ ...(await v.cmd(c, a)), cmd: c }); if (!live()) return; patch({ rc: [...rc] }); }
    setPhase("speaking");
    const out = t.reply(rc).split(" ");
    for (let i = 1; i <= out.length; i++) { patch({ reply: out.slice(0, i).join(" ") }); await wait(quick ? 0 : 42); if (!live()) return; }
    patch({ done: true });
    setPhase("listening");
  });
  useEffect(() => { log.current?.scrollTo({ top: log.current.scrollHeight, behavior: "smooth" }); }, [turns]);
  return (
    <div className="wn-split">
      <Frame link={v} src={src} title="Digital twin" />
      <aside className="wn-side wn-chat">
        <div className="wn-turns" ref={log}>
          {turns.map((t) => (
            <div key={t.k} className={`wn-turn${t.done && t.k !== p.step ? " old" : ""}`}>
              <div className="wn-said">{t.said || "…"}</div>
              {t.rc.map((r, i) => (
                <div key={i} className={`wn-rc ${r.ok ? "ok" : "bad"}`} title={r.error}>
                  {r.ok ? <Check size={12} /> : <CircleAlert size={12} />}<code>{r.cmd} {JSON.stringify(SPOKEN[t.k].acts[i][1]).replace(/"/g, "")}</code>
                </div>
              ))}
              {t.reply && <div className="wn-reply">{t.reply}</div>}
            </div>
          ))}
        </div>
        <div className={`wn-voicebar ai-edge${phase === "speaking" ? " live" : ""}`}>
          <div className={`voice-glow ${phase}`} aria-hidden="true"><i /><i /><i /><i /></div>
          <VoiceBars size={16} live={phase !== "wait"} />
          <span>{phase === "wait" ? "Opening the twin" : phase === "thinking" ? "Working" : phase === "speaking" ? "Speaking" : "Listening"}</span>
        </div>
      </aside>
    </div>
  );
}

// ── 2 · Floor plans to twin ──────────────────────────────────────────────────────────────────────────────────────

type DocFact = { id: string; kind: string; label: string; status: string; method: string; conf: number; bbox: number[] };
type Plans = {
  slug: string; name: string; file: string; pages: { w: number; h: number; label?: string }[]; page: number; log: string[];
  onPage: DocFact[]; rule: number; ruleOk: number; llm: number; ask: number; answered: number; kinds: Record<string, number>;
  questions: { id: string; label: string; ask?: { q?: string } }[];
};
let planSlug = "";

export async function loadPlans(): Promise<Plans | null> {
  const list = await get<{ buildings: { slug: string }[] }>("/api/setup");
  // a sheet's first read on a fresh server takes seconds, so one building at a time, and the first one that shows
  // every method at work (rules and the model) is the one; else the one with the most read from it
  type Found = { b: { slug: string }; d: any; s: any; file: string; doc: any; facts: DocFact[]; score: number };
  let best: Found | null = null;
  for (const b of list.buildings.slice(0, 8)) {
    try {
      const d = await get<any>(`/api/setup/${b.slug}`);
      const s = d.steps.find((x: any) => x.id === "plans");
      if (!s?.done || !s.files?.length) continue;
      const file: string = s.files[0].name;
      const doc = await get<any>(`/api/setup/${b.slug}/doc?file=${enc(file)}`);
      if (doc.kind !== "pdf" || !doc.pages.length) continue;
      const facts = Object.values(doc.facts as Record<string, DocFact[]>).flat();
      if (!facts.length) continue;
      const methods = new Set(facts.map((f) => f.method)).size;
      const score = methods * 1e5 + facts.length;
      if (!best || score > best.score) best = { b, d, s, file, doc, facts, score };
      if (methods > 1) break;
    } catch { /* the next building */ }
  }
  if (!best) return null;
  const { b, d, s, file, doc, facts } = best;
  const q = await get<{ questions: Plans["questions"]; answered: unknown[] }>(`/api/setup/${b.slug}/questions?step=plans`).catch(() => ({ questions: [], answered: [] }));
  const page = +Object.entries(doc.facts as Record<string, DocFact[]>).sort((a, c) => c[1].length - a[1].length)[0][0];
  const n = (f: (x: DocFact) => boolean) => facts.filter(f).length;
  const kinds: Record<string, number> = {};
  facts.forEach((f) => { kinds[f.kind] = (kinds[f.kind] ?? 0) + 1; });
  return {
    slug: b.slug, name: d.name, file, pages: doc.pages, page, log: (s.log ?? []).slice(0, 7), onPage: doc.facts[page].slice(0, 160),
    rule: n((f) => f.method === "rule" || f.method === "parsed"), ruleOk: n((f) => (f.method === "rule" || f.method === "parsed") && f.status === "confirmed"),
    llm: n((f) => f.method === "llm"), ask: n((f) => f.status === "ask"), answered: q.answered.length + n((f) => f.method === "human"),
    kinds, questions: q.questions.filter((x) => x.ask?.q).slice(0, 3),
  };
}

function PlansScene(p: SceneProps) {
  const { data, isLoading } = useQuery({ queryKey: ["welcome-plans"], queryFn: loadPlans, staleTime: 60_000 });
  const base = data ? `/api/setup/${data.slug}` : "";
  const twinSrc = data ? `${base}/views/twin/page?theme=${p.theme}` : "";
  const { data: twinData } = useQuery({ queryKey: ["setup-view", data?.slug, "twin", "welcome", p.theme], enabled: !!data, queryFn: () => get(`${base}/views/twin/data?theme=${p.theme}`) });
  const twin = useViewerLink(twinSrc, twinData);
  const floors = Array.isArray((twinData as any)?.floors) ? (twinData as any).floors.length : 0;
  const [lines, setLines] = useState(0);
  const img = useRef<HTMLImageElement>(null);
  if (data) planSlug = data.slug;
  const loaded = !isLoading;
  useStep({ ...p, run: p.run + (loaded ? 1e6 : 0) }, async (k, live) => {
    if (!loaded || !data) return loaded ? undefined : new Promise(() => undefined); // wait for the data: the effect re-runs when it is here
    if (k === 0) {
      setLines(0);
      if (img.current && !img.current.complete) await new Promise((r) => { img.current!.onload = r; img.current!.onerror = r; setTimeout(r, 8000); });
      for (let i = 1; i <= data.log.length && live(); i++) { setLines(i); await wait(quick ? 0 : 420); }
    } else {
      setLines(data.log.length);
      if (k === 4) await twin.ready(12000);
      else await wait(quick ? 0 : 900);
    }
  });
  if (isLoading) return <div className="wn-empty"><Spinner /> Finding a building with floor plans…</div>;
  if (!data) return <Note>No building in the guided setup has its floor plans read yet. Add a building and upload its plans to see them become the twin.</Note>;
  const pg = data.pages[data.page];
  const cx = data.onPage.reduce((s, f) => s + (f.bbox[0] + f.bbox[2]) / 2, 0) / data.onPage.length / pg.w;
  const cy = data.onPage.reduce((s, f) => s + (f.bbox[1] + f.bbox[3]) / 2, 0) / data.onPage.length / pg.h;
  const k = p.step, ge = (n: number) => (k >= n ? " on" : "");
  const group = (f: DocFact) => (f.method === "llm" ? "llm" : f.method === "human" ? "human" : "rule");
  return (
    <div className={`wn-split wn-plans step-${k}`}>
      <div className="wn-sheet-box">
        <div className="wn-sheet" style={{ aspectRatio: `${pg.w} / ${pg.h}`, transformOrigin: `${cx * 100}% ${cy * 100}%` }} hidden={k === 4}>
          <img ref={img} alt={`Sheet ${pg.label ?? data.page + 1} of ${data.file}`} src={`${base}/doc/page.jpg?file=${enc(data.file)}&page=${data.page}&width=2000`} />
          {data.onPage.map((f, i) => (
            <i key={f.id} title={`${f.label} · ${f.method} · ${Math.round(f.conf * 100)}%`} className={`wn-fact ${group(f)}${f.status === "ask" ? " ask" : f.status === "confirmed" ? " ok" : ""}`}
              style={{ left: `${(f.bbox[0] / pg.w) * 100}%`, top: `${(f.bbox[1] / pg.h) * 100}%`, width: `${((f.bbox[2] - f.bbox[0]) / pg.w) * 100}%`, height: `${((f.bbox[3] - f.bbox[1]) / pg.h) * 100}%`, ["--i" as string]: i % 40 }} />
          ))}
        </div>
        {twinSrc && k >= 3 && <Frame link={twin} src={twinSrc} title="Building" hidden={k !== 4} />}
        {k < 4 && <div className="wn-file"><FileText size={13} /> {data.file}{pg.label ? ` · sheet ${pg.label}` : ""} · {data.name}</div>}
        {k > 0 && k < 4 && (
          <div className="wn-key">
            <span className="rule"><i /> Rules read it</span>
            {k >= 2 && data.llm > 0 && <span className="llm"><i /> The model proposed it</span>}
            {k >= 3 && <span className="ask"><i /> Waiting for you</span>}
          </div>
        )}
      </div>
      <aside className="wn-side wn-ledger">
        <div className="panel-title">How this sheet was read</div>
        <div className={`wn-row${ge(0)}`}><b>Parsing</b><em>{data.pages.length} sheets</em>
          <p>Every word printed on the sheet, with where it is drawn.</p>
          {k === 0 && <ul className="wn-log">{data.log.slice(0, lines).map((l, i) => <li key={i}>{l}</li>)}</ul>}</div>
        <div className={`wn-row${ge(1)}`}><b>Rules</b><em>{data.rule} found · {data.ruleOk} sure</em>
          <p>The title names the floor. A number under a name is a room. A unit’s tag belongs to the nearest room.</p></div>
        <div className={`wn-row llm${ge(2)}`}><b>AI model</b><em>{data.llm ? `${data.llm} proposed` : "not needed here"}</em>
          <p>Sees the sheet with every candidate numbered, and picks. Rules check each pick, and none is accepted on its own.</p></div>
        <div className={`wn-row ask${ge(3)}`}><b>You</b><em>{data.ask} to answer{data.answered ? ` · ${data.answered} answered` : ""}</em>
          <p>Where rules and model are unsure or disagree, one question each. Your answer is kept with your name.</p>
          {k === 3 && data.questions.length > 0 && <ul className="wn-log q">{data.questions.map((q) => <li key={q.id}>{q.ask?.q}</li>)}</ul>}</div>
        <div className={`wn-row${ge(4)}`}><b>The building</b><em>{floors ? `${floors} floors · ` : ""}{data.kinds.room ?? 0} rooms · {data.kinds.placement ?? 0} units placed</em>
          <p>Floors, rooms and units, each one pointing back to its sheet and place.</p></div>
      </aside>
    </div>
  );
}

// ── 3 · Sequences to graph ───────────────────────────────────────────────────────────────────────────────────────

type Seq = { id: string; title: string; scope: string; counts: Record<string, number>; loops: number; links: number; values: number; steps: number;
  findings: { ref: string; status: string; label: string | null; expected: string | null; node: { label: string; class: string | null } | null }[] };

function SeqScene(p: SceneProps) {
  const { data, isLoading } = useQuery({ queryKey: ["sequences", P], queryFn: () => get<{ kind: string; why?: string; document?: string; sequences?: Seq[] }>(`${pp(P)}/sequences`) });
  const seqs = data?.kind === "document" ? data.sequences ?? [] : [];
  const seq = seqs[0];
  const src = `${pp(P)}/sequences/page?theme=${p.theme}&embed=1&mode=read&seq=${enc(seq?.id ?? "")}`;
  const graphSrc = `${pp(P)}/views/graph?theme=${p.theme}`;
  const v = useViewerLink(src), g = useViewerLink(graphSrc);
  const [said, setSaid] = useState<string[]>([]);
  const ok = !!seq;
  useStep({ ...p, run: p.run + (isLoading ? 0 : 1e6) }, async (k, live) => {
    if (isLoading) return new Promise(() => undefined);
    if (!ok) return;
    if (k < 2) { await v.cmd("pause"); await v.cmd("set_sequence", { id: seq.id }); await v.cmd("set_mode", { mode: "read" }); if (k === 1) await wait(quick ? 0 : 600); }
    else if (k === 2) {
      await v.cmd("set_sequence", { id: seq.id }); await v.cmd("set_mode", { mode: "sim" });
      const r = await v.cmd("seek", { step: 1 });
      const play = await v.cmd("play");
      const steps = play.result?.steps ?? r.result?.steps ?? play.result;
      if (live() && Array.isArray(steps)) setSaid(steps.map((s: any) => (typeof s === "string" ? s : s.text ?? s.says ?? s.title ?? "")).filter(Boolean).slice(0, 6));
    } else { await v.cmd("pause"); await wait(quick ? 0 : 1200); }
  });
  if (isLoading) return <div className="wn-empty"><Spinner /> Linking the sequences to the graph…</div>;
  if (!ok) return <Note>{data?.why ?? "This project has no sequences of operation yet."}</Note>;
  const total = (key: string) => seqs.reduce((n, s) => n + (s.counts[key] ?? 0), 0);
  const k = p.step;
  return (
    <div className="wn-split">
      <div className="wn-stack">
        <Frame link={v} src={src} title="Sequences" hidden={k === 3} />
        {k >= 2 && <Frame link={g} src={graphSrc} title="Knowledge graph" hidden={k !== 3} />}
      </div>
      <aside className="wn-side wn-ledger">
        <div className="panel-title">{data?.document || "Sequences of operation"}</div>
        <div className="wn-row on"><b>{seq.title}</b><em>{seqs.length} sequences</em><p>{seq.scope}</p></div>
        <div className={`wn-row${k >= 1 ? " on" : ""}`}><b>Found in the graph</b><em>{total("ok")} links resolve</em>
          <p>{seq.loops} control loops, {seq.links} links and {seq.values} setpoints read from the text and matched to real points.</p></div>
        <div className={`wn-row ask${k >= 1 ? " on" : ""}`}><b>Missing or different</b><em>{total("gap")} gaps · {total("conflict")} conflicts</em>
          {k >= 1 && <ul className="wn-log q">{seq.findings.slice(0, 3).map((f) => <li key={f.ref}>{f.status === "gap" ? f.label : `${f.node?.label} is ${f.node?.class}, the sequence expects ${f.expected}`}</li>)}</ul>}</div>
        <div className={`wn-row${k >= 2 ? " on" : ""}`}><b>Simulated</b><em>{seq.steps} steps</em>
          <p>The sequence runs through the graph, step by step, on simulated values.</p>
          {k === 2 && said.length > 0 && <ul className="wn-log">{said.map((s, i) => <li key={i}>{s}</li>)}</ul>}</div>
      </aside>
    </div>
  );
}

// ── 4 · Simulated testing on a unit ──────────────────────────────────────────────────────────────────────────────

type Eq = { id: string; label: string; type: string; type_label: string; points: number; fed_by: { id: string; label: string }[] };
type Val = { id: string; label: string; text: string; state?: string };
let unitId = "";

function TestScene(p: SceneProps) {
  const { data, isLoading } = useQuery({ queryKey: ["equipment3d", P], staleTime: 60_000, queryFn: () => get<{ equipment: Eq[] }>(`${pp(P)}/equipment3d`) });
  const unit = useMemo(() => data?.equipment.find((e) => e.type === "ahu") ?? data?.equipment[0], [data]);
  if (unit) unitId = unit.id;
  const src = unit ? withShell(unitViewerSrc(P, p.theme, unit.id)) : "";
  const v = useViewerLink(src);
  const [vals, setVals] = useState<Val[]>([]);
  const names = useRef(new Map<string, string>());
  const k = p.step;
  useStep({ ...p, run: p.run + (unit ? 1e6 : 0) }, async (step) => {
    if (isLoading) return new Promise(() => undefined);
    if (!unit) return;
    if (!names.current.size) {
      const pts = await v.cmd("points");
      (Array.isArray(pts.result) ? pts.result : pts.result?.points ?? []).forEach((x: any) => names.current.set(x.id, x.label));
    }
    if (step === 0) { await v.cmd("pause"); await v.cmd("xray", { on: false }); await v.cmd("explode", { amount: 0 }); await v.cmd("set_view", { view: "hero", labels: false }); }
    else if (step === 1) { await v.cmd("xray", { on: false }); await v.cmd("set_view", { labels: true }); await v.cmd("explode", { amount: 0.6 }); }
    else if (step === 2) { await v.cmd("explode", { amount: 0 }); await v.cmd("set_view", { view: "hero", labels: true }); await v.cmd("play", { scenario: "hot", hour: 15, speed: 8 }); }
    else { await v.cmd("play", { scenario: "hot", speed: 8 }); await v.cmd("xray", { on: true }); }
  });
  // the unit's values as the simulation runs, read off the viewer itself
  useEffect(() => {
    if (!unit || k < 2) return;
    let on = true;
    const read = async () => {
      const r = await v.cmd("values", {}, 3000);
      if (!on || !r.ok || !r.result) return;
      const rows: Val[] = (Array.isArray(r.result) ? r.result : Object.entries(r.result).map(([id, x]: [string, any]) => ({ id, ...x })))
        .map((x: any) => ({ id: x.id, label: x.label ?? names.current.get(x.id) ?? x.id, text: String(x.text ?? x.value ?? ""), state: x.state })).filter((x: Val) => x.text);
      setVals(rows.slice(0, 9));
    };
    read();
    const t = setInterval(read, 1200);
    return () => { on = false; clearInterval(t); };
  }, [unit, k, v.cmd]);
  if (isLoading) return <div className="wn-empty"><Spinner /> Finding a unit with a 3D model…</div>;
  if (!unit) return <Note>This project has no equipment with a 3D model yet.</Note>;
  return (
    <div className="wn-split">
      <Frame link={v} src={src} title="Equipment 3D" />
      <aside className="wn-side wn-ledger">
        <div className="panel-title">{unit.type_label} · simulated values</div>
        <div className="wn-row on"><b>{unit.label}</b><em>{unit.points} points</em>
          <p>Drawn from its template{unit.fed_by[0] ? `, fed by ${unit.fed_by.map((f) => f.label).slice(0, 2).join(" and ")}` : ""}.</p></div>
        <div className={`wn-row${k >= 1 ? " on" : ""}`}><b>Parts and points</b><em>{names.current.size || unit.points} pinned</em>
          <p>Every point of the graph sits on the part it measures or drives.</p></div>
        <div className={`wn-row${k >= 2 ? " on" : ""}`}><b>Hot afternoon, 8× speed</b><em>{k >= 2 ? "running" : "ready"}</em>
          {k >= 2 && vals.length > 0
            ? <table className="wn-vals"><tbody>{vals.map((x) => <tr key={x.id}><td>{x.label}</td><td className={x.state ?? ""}>{x.text}</td></tr>)}</tbody></table>
            : <p>The unit runs a scenario before anyone is on site, and every pin shows its value.</p>}</div>
      </aside>
    </div>
  );
}

export const FEATURES: Feature[] = [
  { id: "voice", chip: "Voice commands", icon: <VoiceBars size={15} />, title: "Say it, and the screen does it",
    lead: "Talk to the agent and it drives the twin and the units: a floor, a time of day, the zone that runs warm. This is Alpha’s own twin, taking the same commands your voice sends.",
    cta: "Open the voice tour", to: () => "/tour", Scene: VoiceScene,
    steps: [
      { label: "Ask for a view", say: "Ask for the building as it is now. The twin follows the building’s own clock.", ms: 4200 },
      { label: "Go to a floor", say: "Name a floor. The ones above lift away so you can see in.", ms: 4200 },
      { label: "Find what’s wrong", say: "Ask which zone runs warm. The agent finds it, selects it and says why.", ms: 5000 },
      { label: "Change the view", say: "Colours, floors apart, analysis: every control on the screen answers to voice.", ms: 5000 },
    ] },
  { id: "plans", chip: "Floor plans to twin", icon: <Layers size={15} />, title: "A PDF floor plan becomes the digital twin",
    lead: "Rules read what is certain, a model reads what rules can’t, rules check the model, and you answer only what is left. This is a real sheet from the guided setup, with everything that was read from it.",
    cta: "Open this building’s setup", to: () => (planSlug ? `/setup/${planSlug}/plans` : "/setup"), Scene: PlansScene,
    steps: [
      { label: "Parse the sheet", say: "First the text layer: every word on the sheet, with where it is drawn.", ms: 3600 },
      { label: "Rules first", say: "Rules find the floor, the rooms and the unit tags. What they are sure of is confirmed at once.", ms: 4600 },
      { label: "Then the model", say: "A model looks at the sheet and proposes what rules could not read. Rules check every answer.", ms: 4600 },
      { label: "You decide the rest", say: "Where they are unsure or disagree, you get one question each. Nothing uncertain is accepted silently.", ms: 5200 },
      { label: "The building", say: "What is confirmed becomes floors, rooms and units in 3D, each traceable to its sheet.", ms: 6000 },
    ] },
  { id: "seq", chip: "Sequences to graph", icon: <Share2 size={15} />, title: "Sequences of operation, as a graph",
    lead: "Each sentence of the sequence is linked to the equipment, points and setpoints it names in the graph. What the graph lacks shows up as a gap, not a guess. These are Alpha’s own sequences.",
    cta: "Open sequences", to: () => `/p/${P}/sequences`, Scene: SeqScene,
    steps: [
      { label: "Read the sequence", say: "The sequence as written, with every unit, point and setpoint it names linked to the graph.", ms: 4600 },
      { label: "What it found", say: "Links that resolve, and what the sequence expects that the graph does not have yet.", ms: 5000 },
      { label: "Simulate it", say: "The sequence runs through the graph, one step at a time.", ms: 7000 },
      { label: "The whole graph", say: "All of it lands in one knowledge graph: locations, equipment, points and what feeds what.", ms: 6000 },
    ] },
  { id: "test", chip: "Simulated testing", icon: <Activity size={15} />, title: "Test a unit before anyone is on site",
    lead: "Open any unit in 3D, pull it apart to see each point on its part, and run a scenario on simulated values. This is one of Alpha’s air handlers, built from its template and its own point list.",
    cta: "Open this unit", to: () => `/p/${P}/equipment${unitId ? `?equip=${enc(unitId)}` : ""}`, Scene: TestScene,
    steps: [
      { label: "Open the unit", say: "Every unit with a template has a 3D model, drawn from its own points.", ms: 3800 },
      { label: "Parts and points", say: "Pull it apart: each point is pinned on the part it measures or drives.", ms: 5000 },
      { label: "Run a scenario", say: "Run a hot afternoon at eight times speed and watch the values move on the pins.", ms: 6500 },
      { label: "Look inside", say: "See through the casing while it runs. The values are simulated, and the app says so.", ms: 6000 },
    ] },
];
