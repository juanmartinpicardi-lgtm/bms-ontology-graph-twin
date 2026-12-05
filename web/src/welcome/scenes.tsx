// The welcome tour's four stages. Nothing here is drawn for the tour: each stage is a real view of the app with its
// real data, driven by the same commands the agent sends (docs/viewer-commands.md), so it always shows the project
// as it is today.
//
//   Floor plans to twin   a building of the guided setup: its PDF, its own sheet, every fact read from it with the
//                         method that found it (rule, model, person), two of its open questions answered on screen
//                         (shown only, never saved), then the building and the graph they make
//   Sequences to graph    a setup building's sequences PDF and what was read from it, then Alpha's sequences
//                         simulated (sequences/page) and Alpha's graph with the behaviour layer on
//   Equipment and testing one of Alpha's air handlers in 3D (views/equipment): views, parts, cuts, a scenario on
//                         simulated values, a VAV it feeds, and one real question to the agent about that VAV
//   Voice commands        Alpha's digital twin (views/twin), the commands a spoken request becomes, their receipts
//   Memory                what the app remembers (api/memory): one real lesson, its scope, and what applies next
//
// Alpha was mapped from a BMS export and has no drawings, so the document stages use buildings of the guided setup.
// A stage whose data is missing says so in one line and the tour moves on. The tour writes nothing: a review
// answer shown here is not sent, and the chat the agent question opens is deleted when the answer is in.
import { Suspense, lazy, useEffect, useMemo, useRef, useState, type ComponentType, type ReactNode } from "react";
import { useQuery } from "@tanstack/react-query";
import { Activity, Brain, Check, CircleAlert, FileText, Handshake, Layers, Mic, MousePointer2, Share2, Upload, X } from "lucide-react";
import { enc, get, pp, send, stream } from "../api/client";
import { Spinner } from "../ui";
import { VoiceBars } from "../shell/AiMark";
import { unitViewerSrc, withShell } from "../viewer3d/pool";
import { useViewerLink, type Receipt } from "./link";
import { FocusIcon, KindBadge, ScreenCard } from "../feedback/parts";
import type { FbScreen, Kind } from "../feedback/state";
import { JoinGraph } from "../auth/JoinGraph";
import "../feedback/feedback.css";

// the dock's own answer renderer (Markdown, citations as chips), loaded with the first answer as the dock does
const AnswerMd = lazy(() => import("../dock/Answer"));
const NO_CITE = () => undefined, MARK = {};

const P = "alpha/names_paths";
/** `idle`: the stage is loaded ahead of its turn, behind the one on screen: its views open, nothing plays. */
export type SceneProps = { step: number; run: number; theme: string; done: () => void; idle?: boolean };
export type Feature = {
  id: string; chip: string; icon: ReactNode; title: string; lead: string; cta: string; to: () => string;
  steps: { label: string; say: string; ms: number }[]; Scene: ComponentType<SceneProps>;
};

/** How fast the tour plays: every pause and every step's time is divided by this. */
export const SPEED = 1.5;
const wait = (ms: number) => new Promise((r) => setTimeout(r, ms / SPEED));
const quick = typeof matchMedia !== "undefined" && matchMedia("(prefers-reduced-motion: reduce)").matches;

/** Run a step's action each time the step is entered; tell the tour when it has finished, so the timer starts then. */
function useStep(p: SceneProps, act: (step: number, live: () => boolean) => Promise<void>) {
  const now = useRef({ act, done: p.done });
  now.current = { act, done: p.done };
  useEffect(() => {
    if (p.idle) return;
    let on = true;
    now.current.act(p.step, () => on).then(() => on && now.current.done(), () => on && now.current.done());
    return () => { on = false; };
  }, [p.run, p.step, p.idle]);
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

/** A number that counts up while its step runs. */
function Num({ to, run }: { to: number; run: boolean }) {
  const [n, setN] = useState(to);
  useEffect(() => {
    if (!run || quick) { setN(to); return; }
    let raf = 0;
    const t0 = performance.now();
    const tick = (t: number) => { const f = Math.min(1, (t - t0) / 1500); setN(Math.round(to * f)); if (f < 1) raf = requestAnimationFrame(tick); };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [to, run]);
  return <>{n}</>;
}

/** One card of a ledger: waiting before its step, filling while it runs, full after. */
function Row({ at, k, tone, title, count, children }: { at: number; k: number; tone?: string; title: ReactNode; count?: ReactNode; children?: ReactNode }) {
  return (
    <div className={`wn-row${tone ? ` ${tone}` : ""}${k >= at ? " on" : ""}${k === at ? " run" : ""}`}>
      <b>{title}</b><em>{k >= at ? count : "waiting"}</em>
      <i className="wn-bar" aria-hidden="true" />
      {children}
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
type Page = { w: number; h: number; label?: string };
type Demo = { id: string; q: string; ai: boolean; options: string[]; proposed: number; pick: number; bbox: number[] };
type Plans = {
  slug: string; name: string; file: string; pages: Page[]; page: number; log: string[]; ask: string; looksFor: string;
  onPage: DocFact[]; rule: number; ruleOk: number; llm: number; asks: number; answered: number; kinds: Record<string, number>;
  facts: number; demo: Demo[];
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
  const q = await get<{ questions: any[]; answered: unknown[] }>(`/api/setup/${b.slug}/questions?step=plans`).catch(() => ({ questions: [], answered: [] }));
  const page = +Object.entries(doc.facts as Record<string, DocFact[]>).sort((a, c) => c[1].length - a[1].length)[0][0];
  const n = (f: (x: DocFact) => boolean) => facts.filter(f).length;
  const kinds: Record<string, number> = {};
  facts.forEach((f) => { kinds[f.kind] = (kinds[f.kind] ?? 0) + 1; });
  // two real questions on this sheet to answer on screen: the model's proposals first, then the rules'
  const choice = q.questions
    .filter((x) => x.src?.page === page && x.src?.bbox && x.ask?.q && (x.ask.options ?? []).filter((o: any) => o.value != null).length >= 2)
    .sort((x, y) => +(y.method === "llm") - +(x.method === "llm")).slice(0, 2);
  const demo: Demo[] = choice.map((x, i) => {
    const opts: { value: unknown; label: string }[] = x.ask.options.filter((o: any) => o.value != null).slice(0, 3);
    const at = opts.findIndex((o) => o.value === x.data?.[x.ask.field]);
    const proposed = at < 0 ? 0 : at;
    // the first answer agrees with the proposal, the second one corrects it: both happen every day
    return { id: x.id, q: x.ask.q, ai: x.method === "llm", options: opts.map((o) => o.label), proposed, pick: i === 0 ? proposed : (proposed + 1) % opts.length, bbox: x.src.bbox };
  });
  return {
    slug: b.slug, name: d.name, file, pages: doc.pages, page, log: (s.log ?? []).slice(0, 6), ask: s.ask ?? "Upload the floor plans", looksFor: s.looks_for ?? "",
    onPage: doc.facts[page].slice(0, 160), facts: facts.length,
    rule: n((f) => f.method === "rule" || f.method === "parsed"), ruleOk: n((f) => (f.method === "rule" || f.method === "parsed") && f.status === "confirmed"),
    llm: n((f) => f.method === "llm"), asks: n((f) => f.status === "ask"), answered: q.answered.length + n((f) => f.method === "human"),
    kinds, demo,
  };
}

const boxStyle = (b: number[], pg: Page) => ({ left: `${(b[0] / pg.w) * 100}%`, top: `${(b[1] / pg.h) * 100}%`, width: `${((b[2] - b[0]) / pg.w) * 100}%`, height: `${((b[3] - b[1]) / pg.h) * 100}%` });

function PlansScene(p: SceneProps) {
  const { data, isLoading } = useQuery({ queryKey: ["welcome-plans"], queryFn: loadPlans, staleTime: 60_000 });
  const base = data ? `/api/setup/${data.slug}` : "";
  const twinSrc = data ? `${base}/views/twin/page?theme=${p.theme}` : "";
  const graphSrc = data ? `${base}/views/graph/page?theme=${p.theme}` : "";
  const { data: twinData } = useQuery({ queryKey: ["setup-view", data?.slug, "twin", "welcome", p.theme], enabled: !!data, queryFn: () => get(`${base}/views/twin/data?theme=${p.theme}`) });
  const twin = useViewerLink(twinSrc, twinData), graph = useViewerLink(graphSrc, undefined, true);
  const floors = Array.isArray((twinData as any)?.floors) ? (twinData as any).floors.length : 0;
  const [lines, setLines] = useState(0);
  const [drop, setDrop] = useState(0);                       // 0 the file is held, 1 it lands, 2 its pages show
  const [rev, setRev] = useState<{ i: number; aim: boolean; picked: boolean } | null>(null);   // the question, the pointer on its way, the click
  const [decided, setDecided] = useState<Record<string, "kept" | "changed">>({});
  const img = useRef<HTMLImageElement>(null);
  if (data) planSlug = data.slug;
  const loaded = !isLoading;
  useStep({ ...p, run: p.run + (loaded ? 1e6 : 0) }, async (k, live) => {
    if (!loaded || !data) return loaded ? undefined : new Promise(() => undefined); // wait for the data: the effect re-runs when it is here
    setRev(null);
    if (k < 4) setDecided({});
    if (k === 0) {
      setDrop(0); await wait(quick ? 0 : 900); if (!live()) return;
      setDrop(1); await wait(quick ? 0 : 900); if (!live()) return;
      setDrop(2); await wait(quick ? 0 : 600);
    } else if (k === 1) {
      setLines(0);
      if (img.current && !img.current.complete) await new Promise((r) => { img.current!.onload = r; img.current!.onerror = r; setTimeout(r, 8000); });
      for (let i = 1; i <= data.log.length && live(); i++) { setLines(i); await wait(quick ? 0 : 380); }
    } else if (k === 4) {
      for (let i = 0; i < data.demo.length && live(); i++) {
        setRev({ i, aim: false, picked: false }); await wait(quick ? 0 : 2100); if (!live()) return;
        setRev({ i, aim: true, picked: false }); await wait(quick ? 0 : 1300); if (!live()) return;
        setRev({ i, aim: true, picked: true });
        const d = data.demo[i];
        setDecided((o) => ({ ...o, [d.id]: d.pick === d.proposed ? "kept" : "changed" }));
        await wait(quick ? 0 : 2300);
      }
    } else if (k === 5) await twin.ready(12000);
    else if (k === 6) await graph.ready(15000);
    else await wait(quick ? 0 : 900);
  });
  if (isLoading) return <div className="wn-empty"><Spinner /> Finding a building with floor plans…</div>;
  if (!data) return <Note>No building in the guided setup has its floor plans read yet. Add a building and upload its plans to see them become the twin.</Note>;
  const pg = data.pages[data.page];
  const k = p.step;
  const cx = data.onPage.reduce((s, f) => s + (f.bbox[0] + f.bbox[2]) / 2, 0) / data.onPage.length / pg.w;
  const cy = data.onPage.reduce((s, f) => s + (f.bbox[1] + f.bbox[3]) / 2, 0) / data.onPage.length / pg.h;
  const cur = rev ? data.demo[rev.i] : null;
  // the sheet moves in on what is being read; during the review it goes to the one tag in question
  const view = cur ? { transformOrigin: `${((cur.bbox[0] + cur.bbox[2]) / 2 / pg.w) * 100}% ${((cur.bbox[1] + cur.bbox[3]) / 2 / pg.h) * 100}%`, transform: "scale(3.2)" }
    : { transformOrigin: `${cx * 100}% ${cy * 100}%`, transform: k >= 2 && k <= 4 ? "scale(1.7)" : "none" };
  const group = (f: DocFact) => (decided[f.id] ? "human" : f.method === "llm" ? "llm" : f.method === "human" ? "human" : "rule");
  const shown = (f: DocFact) => (group(f) === "llm" ? k >= 3 : k >= 2);
  const sheets = data.pages.length;
  return (
    <div className="wn-split wn-plans">
      <div className="wn-sheet-box">
        {k === 0 && (
          <div className={`wn-drop d${drop}`}>
            <div className="wn-zone"><Upload size={20} /><b>{data.ask}</b><span>{data.looksFor}</span></div>
            <div className="wn-pdf"><FileText size={16} /><span>{data.file}</span><small>{sheets} sheet{sheets > 1 ? "s" : ""}</small></div>
            <div className="wn-thumbs">
              {data.pages.slice(0, 4).map((x, i) => <figure key={i} style={{ ["--i" as string]: i }}><img alt="" src={`${base}/doc/page.jpg?file=${enc(data.file)}&page=${i}&width=420`} /><figcaption>{x.label ?? `Page ${i + 1}`}</figcaption></figure>)}
            </div>
          </div>
        )}
        <div className="wn-sheet" style={{ aspectRatio: `${pg.w} / ${pg.h}`, ...view }} hidden={k === 0 || k >= 5}>
          <img ref={img} alt={`Sheet ${pg.label ?? data.page + 1} of ${data.file}`} src={`${base}/doc/page.jpg?file=${enc(data.file)}&page=${data.page}&width=2000`} />
          {k === 1 && <i className="wn-scan" aria-hidden="true" />}
          {data.onPage.map((f, i) => (
            <i key={f.id} title={`${f.label} · ${f.method} · ${Math.round(f.conf * 100)}%`}
              className={`wn-fact ${group(f)}${shown(f) ? " show" : ""}${decided[f.id] ? " ok" : f.status === "ask" ? (k === 4 ? " ask" : "") : f.status === "confirmed" ? " ok" : ""}${cur?.id === f.id ? " cur" : ""}`}
              style={{ ...boxStyle(f.bbox, pg), ["--i" as string]: i % 40 }} />
          ))}
        </div>
        {twinSrc && k >= 4 && <Frame link={twin} src={twinSrc} title="Building" hidden={k !== 5} />}
        {graphSrc && k >= 5 && <Frame link={graph} src={graphSrc} title="Knowledge graph" hidden={k !== 6} />}
        {k > 0 && k < 5 && <div className="wn-file"><FileText size={13} /> {data.file}{pg.label ? ` · sheet ${pg.label}` : ""} · {data.name}</div>}
        {k > 1 && k < 5 && !cur && (
          <div className="wn-key">
            <span className="rule"><i /> Rules read it</span>
            {k >= 3 && data.llm > 0 && <span className="llm"><i /> The model proposed it</span>}
            {k >= 4 && <span className="ask"><i /> Waiting for you</span>}
          </div>
        )}
        {cur && rev && (
          <div className="wn-review" key={cur.id}>
            <div className="wn-caps">{cur.ai ? "The model proposes, you decide" : "The rules are unsure, you decide"} · {rev.i + 1} of {data.demo.length}</div>
            <p>{cur.q}</p>
            <div className="wn-opts">
              {cur.options.map((o, i) => (
                <span key={i} className={`wn-opt${i === cur.proposed ? " prop" : ""}${rev.picked && i === cur.pick ? " picked" : ""}${rev.picked && i !== cur.pick ? " off" : ""}`}>
                  {rev.picked && i === cur.pick ? <Check size={13} /> : rev.picked && i === cur.proposed ? <X size={13} /> : null}{o}{i === cur.proposed && <small>proposed</small>}
                  {rev.aim && i === cur.pick && <i className={`wn-ptr${rev.picked ? " hit" : ""}`} aria-hidden="true"><MousePointer2 size={18} /></i>}
                </span>
              ))}
            </div>
            <small>{!rev.picked ? (rev.aim ? (cur.pick === cur.proposed ? "You agree with the proposal: one click." : "You know better than the proposal: pick the right one.") : "You read the question against the sheet. (Shown here only: the tour saves nothing.)")
              : cur.pick === cur.proposed ? "Confirmed. The fact is kept with your name as its method."
              : "Corrected. Your answer replaces the proposal, and the proposal is kept as rejected."}</small>
          </div>
        )}
      </div>
      <aside className="wn-side wn-ledger">
        <div className="panel-title">How these plans are read</div>
        <Row at={0} k={k} title="The PDF" count={<>{sheets} sheet{sheets > 1 ? "s" : ""}</>}><p>Dropped on the floor plans step. The file itself is kept untouched.</p></Row>
        <Row at={1} k={k} title="Parsing" count="text and positions">
          {k === 1 ? <ul className="wn-log">{data.log.slice(0, lines).map((l, i) => <li key={i}>{l}</li>)}</ul> : <p>Every word printed on each sheet, with where it is drawn.</p>}</Row>
        <Row at={2} k={k} title="Rules" count={<><Num to={data.rule} run={k === 2} /> found · <Num to={data.ruleOk} run={k === 2} /> sure</>}>
          <p>The title names the floor. A number under a name is a room. A unit’s tag belongs to the nearest room.</p></Row>
        <Row at={3} k={k} tone="llm" title="AI model" count={data.llm ? <><Num to={data.llm} run={k === 3} /> proposed</> : "not needed here"}>
          <p>Sees the sheet with every candidate numbered, and picks. Rules check each pick, and none is accepted on its own.</p></Row>
        <Row at={4} k={k} tone="ask" title="You" count={<>{Object.keys(decided).length} of <Num to={data.asks} run={k === 4 && !rev} /> answered</>}>
          <p>One question for each thing rules and model are unsure of or disagree on.</p></Row>
        <Row at={5} k={k} title="The building" count={<>{floors ? `${floors} floors · ` : ""}{data.kinds.room ?? 0} rooms · {data.kinds.placement ?? 0} units</>}>
          <p>Floors, rooms and units in 3D, each pointing back to its sheet and place.</p></Row>
        <Row at={6} k={k} title="The graph" count={<><Num to={data.facts} run={k === 6} /> facts</>}>
          <p>The same facts as a knowledge graph, each with its source, method and confidence.</p></Row>
      </aside>
    </div>
  );
}

// ── 3 · Sequences to graph ───────────────────────────────────────────────────────────────────────────────────────

type Seq = { id: string; title: string; scope: string; counts: Record<string, number>; loops: number; links: number; values: number; steps: number;
  findings: { ref: string; status: string; label: string | null; expected: string | null; node: { label: string; class: string | null } | null }[] };
type SeqDoc = { slug: string; name: string; file: string; pg: Page; pages: number; facts: DocFact[]; view: { sequences: { id: string; title: string; applies: string[]; sections: unknown[] }[] } };

/** A building of the guided setup whose sequences PDF was read: the PDF, and the sequences made from it. */
async function loadSeqDoc(): Promise<SeqDoc | null> {
  const list = await get<{ buildings: { slug: string }[] }>("/api/setup");
  for (const b of list.buildings.slice(0, 8)) {
    try {
      const d = await get<any>(`/api/setup/${b.slug}`);
      const s = d.steps.find((x: any) => x.id === "sequences");
      const file: string | undefined = s?.done ? s.files?.find((f: any) => /\.pdf$/i.test(f.name))?.name : undefined;
      if (!file) continue;
      const [doc, view] = await Promise.all([get<any>(`/api/setup/${b.slug}/doc?file=${enc(file)}`), get<any>(`/api/setup/${b.slug}/views/sequences/data`)]);
      if (doc.kind !== "pdf" || !doc.pages.length || !view.sequences?.length) continue;
      return { slug: b.slug, name: d.name, file, pg: doc.pages[0], pages: doc.pages.length, facts: (doc.facts[0] ?? doc.facts["0"] ?? []).filter((f: DocFact) => f.bbox), view };
    } catch { /* the next building */ }
  }
  return null;
}

function SeqScene(p: SceneProps) {
  const { data, isLoading: l1 } = useQuery({ queryKey: ["sequences", P], queryFn: () => get<{ kind: string; why?: string; document?: string; sequences?: Seq[] }>(`${pp(P)}/sequences`) });
  const { data: doc, isLoading: l2 } = useQuery({ queryKey: ["welcome-seqdoc"], queryFn: loadSeqDoc, staleTime: 60_000 });
  const isLoading = l1 || l2;
  const seqs = data?.kind === "document" ? data.sequences ?? [] : [];
  const seq = seqs[0];
  const src = `${pp(P)}/sequences/page?theme=${p.theme}&embed=1&mode=read&seq=${enc(seq?.id ?? "")}`;
  const graphSrc = `${pp(P)}/views/graph?theme=${p.theme}`;
  const madeSrc = doc ? `/api/setup/${doc.slug}/views/sequences/page?theme=${p.theme}` : "";
  const madeData = useMemo(() => (doc ? { ...doc.view, theme: p.theme } : undefined), [doc, p.theme]);
  const v = useViewerLink(src), g = useViewerLink(graphSrc, undefined, true), made = useViewerLink(madeSrc, madeData);
  const [said, setSaid] = useState<string[]>([]);
  const [layer, setLayer] = useState(false);
  const ok = !!seq;
  useStep({ ...p, run: p.run + (isLoading ? 0 : 1e6) }, async (k, live) => {
    if (isLoading) return new Promise(() => undefined);
    if (!ok) return;
    if (k === 0) { await v.cmd("pause"); if (!doc) { await v.cmd("set_sequence", { id: seq.id }); await v.cmd("set_mode", { mode: "read" }); } await wait(quick ? 0 : 1200); }
    else if (k === 1) { if (doc) await made.ready(12000); else await v.cmd("set_mode", { mode: "read" }); await wait(quick ? 0 : 800); }
    else if (k === 2) {
      await v.cmd("set_sequence", { id: seq.id }); await v.cmd("set_mode", { mode: "sim" });
      const r = await v.cmd("seek", { step: 1 });
      const play = await v.cmd("play");
      const steps = play.result?.steps ?? r.result?.steps ?? play.result;
      if (live() && Array.isArray(steps)) setSaid(steps.map((s: any) => (typeof s === "string" ? s : s.text ?? s.says ?? s.title ?? "")).filter(Boolean).slice(0, 6));
    } else {
      await v.cmd("pause");
      setLayer(false);
      await g.ready(15000);
      await wait(quick ? 0 : 1500); if (!live()) return;
      // the graph page's own switch, pressed as a person would (same origin): the behaviour layer from the sequences
      const sw = g.ref.current?.contentDocument?.getElementById("showBehaviour") as HTMLInputElement | null;
      if (sw && !sw.checked) sw.click();
      setLayer(!!sw?.checked);
    }
  });
  if (isLoading) return <div className="wn-empty"><Spinner /> Linking the sequences to the graph…</div>;
  if (!ok) return <Note>{data?.why ?? "This project has no sequences of operation yet."}</Note>;
  const total = (key: string) => seqs.reduce((n, s) => n + (s.counts[key] ?? 0), 0);
  const k = p.step;
  const units = doc ? new Set(doc.view.sequences.flatMap((s) => s.applies)).size : 0;
  return (
    <div className={`wn-split${k === 2 ? " wide" : ""}`}>
      <div className="wn-stack wn-sheet-box">
        {doc && (
          <div className="wn-sheet" style={{ aspectRatio: `${doc.pg.w} / ${doc.pg.h}` }} hidden={k !== 0}>
            <img alt={`${doc.file}, page 1`} src={`/api/setup/${doc.slug}/doc/page.jpg?file=${enc(doc.file)}&page=0&width=2000`} />
            <i className="wn-scan" aria-hidden="true" />
            {doc.facts.map((f, i) => <i key={f.id} title={f.label} className={`wn-fact rule show${f.status === "ask" ? " ask" : " ok"}`} style={{ ...boxStyle(f.bbox, doc.pg), ["--i" as string]: 6 + i * 6 }} />)}
          </div>
        )}
        {doc && k === 0 && <div className="wn-file"><FileText size={13} /> {doc.file} · {doc.name}</div>}
        {doc && k <= 2 && <Frame link={made} src={madeSrc} title="Sequences" hidden={k !== 1} />}
        <Frame link={v} src={src} title="Simulation" hidden={doc ? k !== 2 : k === 3} />
        {k >= 2 && <Frame link={g} src={graphSrc} title="Knowledge graph" hidden={k !== 3} />}
      </div>
      <aside className="wn-side wn-ledger">
        <div className="panel-title">From the document to the graph</div>
        <Row at={0} k={k} title="The PDF" count={doc ? <>{doc.pages} page{doc.pages > 1 ? "s" : ""}</> : "written text"}>
          <p>{doc ? `${doc.file}, from ${doc.name} in the guided setup. The sequences are found by their headings and lettering.` : (data?.document ?? "Sequences of operation")}</p></Row>
        <Row at={1} k={k} title="Sequences read" count={doc ? <><Num to={doc.view.sequences.length} run={k === 1} /> sequences · <Num to={units} run={k === 1} /> units</> : <>{seqs.length} sequences</>}>
          {k === 1 && doc ? <ul className="wn-log">{doc.view.sequences.slice(0, 5).map((s) => <li key={s.id}>{s.title} · {s.applies.length} unit{s.applies.length === 1 ? "" : "s"}</li>)}</ul>
            : <p>Each one is tied to the units it applies to, with its setpoints and what is missing.</p>}</Row>
        <Row at={2} k={k} title="Simulated" count={<>{seq.title} · {seq.steps} steps</>}>
          {k === 2 && said.length > 0 ? <ul className="wn-log">{said.map((s, i) => <li key={i}>{s}</li>)}</ul>
            : <p>On Alpha, a published project: the sequence runs through its graph step by step, on simulated values.</p>}</Row>
        <Row at={3} k={k} tone="llm" title="In the graph" count={layer ? "behaviour layer on" : <>{total("ok")} links resolve</>}>
          <p>{seq.loops} control loops, {seq.links} links and {seq.values} setpoints of this sequence join the equipment and points. {total("gap")} gaps and {total("conflict")} conflicts are shown, not guessed.</p></Row>
      </aside>
    </div>
  );
}

// ── 4 · Equipment in 3D, and a question about it ─────────────────────────────────────────────────────────────────

type Eq = { id: string; label: string; type: string; type_label: string; points: number; fed_by: { id: string; label: string }[] };
type Val = { id: string; label: string; text: string; state?: string };
type Answer = { text: string; doing: string; model: string; error: string; done: boolean; labels?: Record<string, string> };
let unitId = "";

function TestScene(p: SceneProps) {
  const { data, isLoading } = useQuery({ queryKey: ["equipment3d", P], staleTime: 60_000, queryFn: () => get<{ equipment: Eq[] }>(`${pp(P)}/equipment3d`) });
  const unit = useMemo(() => data?.equipment.find((e) => e.type === "ahu") ?? data?.equipment[0], [data]);
  const fed = useMemo(() => (unit ? data!.equipment.filter((e) => e.fed_by.some((f) => f.id === unit.id)) : []), [data, unit]);
  const vav = fed.find((e) => e.type === "vav") ?? fed[0];
  if (unit) unitId = unit.id;
  const src = unit ? withShell(unitViewerSrc(P, p.theme, unit.id)) : "";
  const vavSrc = vav ? withShell(unitViewerSrc(P, p.theme, vav.id)) : "";
  const v = useViewerLink(src), w = useViewerLink(vavSrc);
  const [vals, setVals] = useState<Val[]>([]);
  const [doing, setDoing] = useState("");
  const [ans, setAns] = useState<Answer | null>(null);
  const names = useRef(new Map<string, string>());
  const asked = useRef<Answer | null>(null);
  const k = p.step;
  const question = vav && unit ? `What feeds ${vav.label}, and which of its points should I watch first if its zone runs warm? Three short lines.` : "";
  useStep({ ...p, run: p.run + (unit ? 1e6 : 0) }, async (step, live) => {
    if (isLoading) return new Promise(() => undefined);
    if (!unit) return;
    const hold = (ms: number) => wait(quick ? 0 : ms);
    const go = async (say: string, cmd: string, args: Record<string, unknown> = {}, ms = 1300, on = v) => { if (!live()) return; setDoing(say); await on.cmd(cmd, args); await hold(ms); };
    if (!names.current.size) {
      const pts = await v.cmd("points");
      (Array.isArray(pts.result) ? pts.result : pts.result?.points ?? []).forEach((x: any) => names.current.set(x.id, x.label));
    }
    // cut-away is how the tour shows a unit: the covers are off, so what is inside is seen from the first moment
    const reset = async () => { await v.cmd("section", { on: false }); await v.cmd("cutaway", { on: true }); await v.cmd("xray", { on: false }); await v.cmd("focus", {}); await v.cmd("highlight", { clear: true }); };
    if (step === 0) {
      await v.cmd("pause"); await reset(); await v.cmd("explode", { amount: 0 });
      await go("Hero view", "set_view", { view: "hero", labels: false }, 1200);
      await go("Front", "set_view", { view: "front" });
      await go("Side", "set_view", { view: "side" });
      await go("Top", "set_view", { view: "top" });
      await go("Back to three quarters", "set_view", { view: "iso" }, 600);
    } else if (step === 1) {
      await reset();
      await go("Pulled apart", "explode", { amount: 0.65 }, 1300);
      await go("Points on", "set_view", { labels: true }, 1500);
      await go("Points off", "set_view", { labels: false }, 1100);
      await go("Points on", "set_view", { labels: true }, 700);
      const parts = await v.cmd("parts");
      const best = (Array.isArray(parts.result) ? parts.result : []).filter((x: any) => x.points?.length).sort((a: any, b: any) => b.points.length - a.points.length)[0];
      if (best) { await go(`One part: ${String(best.name).replace(/[._]/g, " ")}`, "focus", { part: best.name, pad: 1 }, 2200); await go("All of it again", "focus", {}, 500); }
    } else if (step === 2) {
      await v.cmd("focus", {}); await v.cmd("explode", { amount: 0 }); await v.cmd("set_view", { view: "hero", labels: false });
      await go("Covers on", "cutaway", { on: false }, 1500);
      await go("X-ray", "xray", { on: true }, 1900);
      await v.cmd("xray", { on: false });
      await go("Covers off", "cutaway", { on: true }, 1500);
      for (const at of [0.25, 0.4, 0.55, 0.7]) await go("Cut along its length", "section", { on: true, axis: "x", at }, 700);
      await go("Cut-away again", "section", { on: false }, 300);
    } else if (step === 3) {
      await reset(); await v.cmd("explode", { amount: 0 });
      await go("Hot afternoon, 8× speed", "set_view", { view: "hero", labels: true }, 0);
      await v.cmd("play", { scenario: "hot", hour: 15, speed: 8 });
    } else if (step === 4) {
      await v.cmd("pause");
      if (vav) {
        await w.ready(20000);
        const pts = await w.cmd("points");
        (Array.isArray(pts.result) ? pts.result : pts.result?.points ?? []).forEach((x: any) => names.current.set(x.id, x.label));
        await w.cmd("cutaway", { on: true }); await go(`${vav.label}, fed by ${unit.label}`, "set_view", { view: "hero", labels: true }, 900, w); await go("Pulled apart", "explode", { amount: 0.5 }, 1400, w); await go("Running", "explode", { amount: 0 }, 0, w); await w.cmd("play", { scenario: "hot", hour: 15, speed: 8 });
      }
    } else if (vav) {
      setDoing(`Asking about ${vav.label}`);
      if (asked.current?.done) { setAns(asked.current); return; }
      // one real question to the agent, with this unit as what is on screen; the answer is kept for this visit
      const a: Answer = { text: "", doing: "Thinking", model: "", error: "", done: false };
      const show = () => { if (live()) setAns({ ...a }); };
      show();
      let chat = "";
      try {
        const res = await Promise.race([
          stream<{ chat_id: string; turn: any }>("/api/agent/ask", { question, chat_id: null, route: "quick", via: "text",
            screen: { page: "Equipments", title: vav.label, project: P, focus: { kind: "equipment", id: vav.id, label: vav.label } } },
            (ev, d) => {
              if (ev === "chat") chat = d.id;
              else if (ev === "text") { a.text += d.delta ?? ""; a.doing = ""; show(); }
              else if (ev === "step") { a.doing = d.text ?? d.name; show(); }
              else if (ev === "model") { a.model = d.label ?? ""; show(); }
            }),
          wait(60000).then(() => null),
        ]);
        if (res?.turn) { a.text = res.turn.text || a.text; a.error = res.turn.error ?? ""; a.model = res.turn.model_label ?? a.model; a.labels = res.turn.cite_labels; chat = res.chat_id ?? chat; }
        else if (!a.text) a.error = "The agent took too long to answer. Ask it from the unit’s page.";
      } catch (e: any) { a.error = e?.message ?? "The agent could not be reached."; }
      a.done = true; a.doing = "";
      if (!a.error) asked.current = a;
      show();
      if (chat) send("DELETE", `/api/agent/chats/${chat}`).catch(() => undefined); // the tour leaves no conversation behind
    }
  });
  // the unit's values as the simulation runs, read off the viewer itself
  const reader = k === 4 && vav ? w : v;
  useEffect(() => {
    if (!unit || (k !== 3 && k !== 4)) return;
    let on = true;
    const read = async () => {
      const r = await reader.cmd("values", {}, 3000);
      if (!on || !r.ok || !r.result) return;
      const rows: Val[] = (Array.isArray(r.result) ? r.result : Object.entries(r.result).map(([id, x]: [string, any]) => ({ id, ...x })))
        .map((x: any) => ({ id: x.id, label: x.label ?? names.current.get(x.id) ?? String(x.id).split("/").pop(), text: String(x.text ?? x.value ?? ""), state: x.state })).filter((x: Val) => x.text);
      setVals(rows.slice(0, 9));
    };
    setVals([]);
    read();
    const t = setInterval(read, 1200);
    return () => { on = false; clearInterval(t); };
  }, [unit, k, reader.cmd]);
  if (isLoading) return <div className="wn-empty"><Spinner /> Finding a unit with a 3D model…</div>;
  if (!unit) return <Note>This project has no equipment with a 3D model yet.</Note>;
  const onVav = k >= 4 && !!vav;
  const table = vals.length > 0 && <table className="wn-vals"><tbody>{vals.map((x) => <tr key={x.id}><td>{x.label}</td><td className={x.state ?? ""}>{x.text}</td></tr>)}</tbody></table>;
  return (
    <div className="wn-split">
      <div className="wn-stack">
        <Frame link={v} src={src} title="Equipment 3D" hidden={onVav} />
        {vav && k >= 2 && <Frame link={w} src={vavSrc} title="Terminal unit 3D" hidden={!onVav} />}
        {doing && <div className="wn-doing" key={doing}>{doing}</div>}
      </div>
      {k === 5 && vav ? (
        <aside className="wn-side wn-chat">
          <div className="wn-turns">
            <div className="wn-turn">
              <div className="wn-ctx">{vav.label} · {vav.type_label}</div>
              <div className="wn-said">{question}</div>
              {ans?.doing && <div className="wn-rc"><Spinner /><code>{ans.doing}</code></div>}
              {ans?.text && <div className="wn-reply"><Suspense fallback={<div className="md">{ans.text}</div>}><AnswerMd text={ans.text} labels={ans.labels} mark={MARK} onCite={NO_CITE} /></Suspense></div>}
              {ans?.error && <div className="wn-rc bad"><CircleAlert size={12} /><code>{ans.error}</code></div>}
              {ans?.done && !ans.error && <div className="wn-ctx">{ans.model || "The agent"} · answered from this project’s graph</div>}
            </div>
          </div>
        </aside>
      ) : (
        <aside className="wn-side wn-ledger">
          <div className="panel-title">{unit.type_label} · simulated values</div>
          <Row at={0} k={k} title={unit.label} count={<>{unit.points} points</>}>
            <p>Drawn from its template{unit.fed_by[0] ? `, fed by ${unit.fed_by.map((f) => f.label).slice(0, 2).join(" and ")}` : ""}. Any side, any angle.</p></Row>
          <Row at={1} k={k} title="Parts and points" count={<><Num to={names.current.size || unit.points} run={k === 1} /> pinned</>}>
            <p>Every point of the graph sits on the part it measures or drives. Show them, hide them, or take one part alone.</p></Row>
          <Row at={2} k={k} title="Inside" count="covers · x-ray · cut">
            <p>Shown cut-away, with the covers off. Put them back, see through the casing, or cut the unit with a plane.</p></Row>
          <Row at={3} k={k} title="Hot afternoon, 8× speed" count={k === 3 ? "running" : "run"}>
            {k === 3 && table ? table : <p>A scenario before anyone is on site. Every pin shows its value, and the app says they are simulated.</p>}</Row>
          <Row at={4} k={k} title={vav ? vav.label : "What it feeds"} count={<>{fed.length} units fed</>}>
            {k === 4 && table ? table : <p>Follow the air to a box this unit feeds, and open it the same way.</p>}</Row>
          <Row at={5} k={k} tone="llm" title="Ask about it" count="the agent"><p>The agent knows which unit is on screen.</p></Row>
        </aside>
      )}
    </div>
  );
}

// ── 5 · Memory ───────────────────────────────────────────────────────────────────────────────────────────────────

type Item = { id: string; lane: string; scope: string; kind: string; text: string; status: string; author: string; method: string; created: string; used: number; source: Record<string, any> };
type Skill = { name: string; description: string; scope: string; status: string };
const title = (slug: string) => slug.replace(/[-_]/g, " ").replace(/\b[a-z]/g, (c) => c.toUpperCase());
const scopeName = (s: string) => { const [kind, name] = s.split("/"); return name ? `${title(name)} (${kind})` : kind === "global" ? "Every project" : title(kind); };
const SCOPE_SAYS: Record<string, string> = { global: "every project", designer: "every project by this designer", contractor: "every project by this contractor", customer: "every building of this customer", site: "this building only", person: "you only" };

function MemoryScene(p: SceneProps) {
  const { data, isLoading } = useQuery({ queryKey: ["welcome-memory"], staleTime: 60_000, queryFn: async () => {
    const [m, s] = await Promise.all([get<{ items: Item[]; why: string; how: string }>("/api/memory/items"), get<{ skills: Skill[] }>("/api/memory/skills").catch(() => ({ skills: [] as Skill[] }))]);
    return { ...m, skills: s.skills };
  } });
  const items = data?.items ?? [];
  // the lesson to follow: one learned from a real sheet for a designer or contractor, since that is what carries over
  const lesson = useMemo(() => items.find((i) => /^(designer|contractor)\//.test(i.scope) && i.source?.facts) ?? items.find((i) => i.scope !== "global") ?? items[0], [items]);
  const list = useRef<HTMLDivElement>(null);
  const k = p.step;
  useStep({ ...p, run: p.run + (isLoading ? 0 : 1e6) }, async (step) => {
    if (isLoading) return new Promise(() => undefined);
    await wait(quick ? 0 : 900);
    if (step >= 2) list.current?.querySelector(".cur")?.scrollIntoView({ block: "center", behavior: quick ? "auto" : "smooth" });
  });
  if (isLoading) return <div className="wn-empty"><Spinner /> Opening the memory…</div>;
  if (!lesson) return <Note>Nothing is remembered yet. The first correction you make will be the first thing kept.</Note>;
  const kind = lesson.scope.split("/")[0];
  const scopes = [...new Set(items.map((i) => i.scope))];
  const same = items.filter((i) => i.scope === lesson.scope);
  const from = (lesson.source?.facts?.[0] ?? lesson.source?.skill ?? lesson.source?.doc ?? "") as string;
  const used = items.reduce((n, i) => n + (i.used ?? 0), 0);
  return (
    <div className="wn-split">
      <div className="wn-mem">
        <div className="wn-flow">
          <div className="wn-card on">
            <div className="wn-caps">1 · On one project, someone knew better</div>
            <p>{lesson.text}</p>
            <small>{from ? `From ${from.replace(/[:_]/g, " ")}` : "From a correction"} · {lesson.author} · {lesson.created}</small>
          </div>
          <div className={`wn-card${k >= 1 ? " on" : ""}`}>
            <div className="wn-caps">2 · The app asks before it keeps a rule</div>
            <p>Keep this for later? It is saved only when you say yes, and you choose how far it reaches.</p>
            <div className="wn-opts">
              {["site", "designer", "contractor", "global"].map((s) => <span key={s} className={`wn-opt${k >= 1 && s === kind ? " picked" : ""}`}>{k >= 1 && s === kind && <Check size={13} />}{SCOPE_SAYS[s].replace(/^./, (c) => c.toUpperCase())}</span>)}
            </div>
          </div>
          <div className={`wn-card${k >= 3 ? " on" : ""}`}>
            <div className="wn-caps">3 · The next project starts ahead</div>
            <p>A new building by {scopeName(lesson.scope).replace(/ \(.*/, "")} opens with {same.length} thing{same.length === 1 ? "" : "s"} already known about how they draw and name, plus {items.filter((i) => i.scope === "global").length} that hold everywhere{data!.skills.length ? ` and ${data!.skills.length} skills` : ""}. Fewer questions, the same answers.</p>
            {used > 0 && <small>Used {used} time{used === 1 ? "" : "s"} so far.</small>}
          </div>
        </div>
        <div className={`wn-items${k >= 2 ? " on" : ""}`} ref={list}>
          {scopes.map((sc) => (
            <section key={sc}>
              <div className="wn-caps">{scopeName(sc)} · {items.filter((i) => i.scope === sc).length}</div>
              {items.filter((i) => i.scope === sc).map((i) => <p key={i.id} className={`${i.id === lesson.id ? "cur " : ""}${k >= 3 && i.scope === lesson.scope ? "hit" : ""}`}><em>{i.kind}</em>{i.text}</p>)}
            </section>
          ))}
        </div>
      </div>
      <aside className="wn-side wn-ledger">
        <div className="panel-title">Memory</div>
        <Row at={0} k={k} title="A lesson" count={lesson.kind}><p>{data!.why}</p></Row>
        <Row at={1} k={k} tone="ask" title="You decide" count={SCOPE_SAYS[kind] ?? lesson.scope}><p>{data!.how}</p></Row>
        <Row at={2} k={k} title="What it knows" count={<><Num to={items.length} run={k === 2} /> kept · {scopes.length} scopes</>}>
          <p>Everything kept is readable: its words, who said it, where it came from. Pause one, edit it, or delete it.</p></Row>
        <Row at={3} k={k} tone="llm" title="Next project" count={<><Num to={same.length} run={k === 3} /> apply at once</>}>
          <p>What matches the new project’s designer, contractor and site is handed to the readers and the agent before they start.</p></Row>
      </aside>
    </div>
  );
}

/* ---------- feedback mode: the real note-taking panel beside a real unit of Alpha ---------- */
// The stage is the app in feedback mode in small: one of Alpha's air handlers in its own 3D view with the green edge
// on, and the note-taker's panel as the person sees it (the dock's own markup and the same note cards). The unit, its
// name and the point the note is pinned to are Alpha's; the remarks are an example and nothing is saved.
const FB_SAID = [
  { text: "With the points on, the labels sit on top of each other. I can’t read them.", kind: "Problem" as Kind, ask: "Noted. What were you trying to read?",
    answer: "The supply air temperature, next to its setpoint.", why: "Wanted to read the supply air temperature next to its setpoint.", stands: "Planned" },
  { text: "I’d expect this one to open with its trend, not only its value.", kind: "Idea" as Kind, stands: "Seen" },
];
const FB_AT = [0, 0, 5, 7, 7]; // how much of the conversation is already there when a step starts

function FeedbackScene(p: SceneProps) {
  const { data, isLoading } = useQuery({ queryKey: ["equipment3d", P], staleTime: 60_000, queryFn: () => get<{ equipment: Eq[] }>(`${pp(P)}/equipment3d`) });
  const unit = useMemo(() => data?.equipment.find((e) => e.type === "ahu") ?? data?.equipment[0], [data]);
  const src = unit ? withShell(unitViewerSrc(P, p.theme, unit.id)) : "";
  const v = useViewerLink(src);
  const [n, setN] = useState(0);                 // lines of the conversation shown so far
  const [voice, setVoice] = useState<"speaking" | "listening" | "noting">("speaking");
  const [aim, setAim] = useState<"" | "go" | "hit">("");
  const [point, setPoint] = useState<{ id: string; label: string } | null>(null);
  const body = useRef<HTMLDivElement>(null);
  const k = p.step;
  useEffect(() => { body.current?.scrollTo({ top: k >= 3 ? 0 : body.current.scrollHeight, behavior: quick || k >= 3 ? "auto" : "smooth" }); }, [n, k]);
  useStep({ ...p, run: p.run + (unit ? 1e6 : 0) }, async (step, live) => {
    if (isLoading) return new Promise(() => undefined);
    if (!unit) return;
    const hold = (ms: number) => wait(quick ? 0 : ms);
    const show = async (to: number, ms: number, now: typeof voice = "listening") => { if (!live()) return; setVoice(now); setN(to); await hold(ms); };
    setN(FB_AT[step]); setAim(""); setVoice(step === 0 ? "speaking" : "listening");
    let pt = point;
    if (!pt) {
      const r = await v.cmd("points");
      const all: { id: string; label: string }[] = (Array.isArray(r.result) ? r.result : r.result?.points ?? []).filter((x: any) => x?.id && x?.label);
      pt = all.find((x) => /supply air temp/i.test(x.label)) ?? all.find((x) => /temp/i.test(x.label)) ?? all[0] ?? null;
      if (live() && pt) setPoint(pt);
    }
    if (step === 0) {
      await v.cmd("pause"); await v.cmd("highlight", { clear: true }); await v.cmd("focus", {}); await v.cmd("cutaway", { on: true });
      await v.cmd("set_view", { view: "hero", labels: false });
      await hold(2600);
      setVoice("listening");
    } else if (step === 1) {
      await v.cmd("highlight", { clear: true }); await v.cmd("focus", {});
      await v.cmd("set_view", { view: "hero", labels: true });
      await hold(900);
      await show(1, 1500, "noting");   // the person speaks
      await show(2, 1300, "speaking"); // the note, with its screen
      await show(3, 1700);             // the follow-up
      await show(4, 1300, "noting");   // the answer
      await show(5, 400);              // kept as the note's reason
    } else if (step === 2) {
      await v.cmd("set_view", { labels: true });
      setAim("go");
      await hold(800);
      if (pt) { await v.cmd("highlight", { point: pt.id }); await v.cmd("focus", { point: pt.id }); }
      if (!live()) return;
      setAim("hit");
      await hold(1100);
      await show(6, 1300, "noting");
      await show(7, 400, "speaking");
    } else {
      await v.cmd("highlight", { clear: true }); await v.cmd("focus", {}); await v.cmd("set_view", { view: "hero", labels: false });
      await hold(600);
    }
  });
  if (isLoading) return <div className="wn-empty"><Spinner /> Opening a unit to give feedback on…</div>;
  if (!unit) return <Note>This project has no equipment with a 3D model yet.</Note>;
  const pinLabel = point?.label ?? "a point";
  const screen = { path: `/p/${P}/equipment?equip=${enc(unit.id)}`, page: "equipment", title: "Equipment", project: P, project_name: "Alpha",
    focus: { kind: "equipment", id: unit.id, label: unit.label }, floor: null, document: null, setup_step: null, selection: [], seen: "", size: null, theme: p.theme } as FbScreen;
  const place = `Alpha › Equipment › ${unit.label}`;
  const card = (i: number, o: { why?: boolean; pin?: boolean; stands?: boolean } = {}) => (
    <div className="fb-note">
      <ScreenCard screen={screen} pin={o.pin ? { label: pinLabel, role: "", x: 0.58, y: 0.56 } : null} n={i + 1} />
      <div className="col" style={{ gap: 4, minWidth: 0 }}>
        <div className="row" style={{ gap: 6 }}>
          <KindBadge kind={FB_SAID[i].kind} />
          <span className="xs mute ellipsis grow">{place}{o.pin ? ` · ${pinLabel}` : ""}</span>
          {o.stands && <span className={`badge ${FB_SAID[i].stands === "Planned" ? "warn" : ""}`}>{FB_SAID[i].stands}</span>}
        </div>
        <div>{FB_SAID[i].text}</div>
        {o.why && FB_SAID[i].why && <div className="small mute">Why: {FB_SAID[i].why}</div>}
      </div>
    </div>
  );
  const you = (text: string) => <div className="turn user"><div className="bubble"><Mic size={12} style={{ marginRight: 5, verticalAlign: -1 }} />{text}</div></div>;
  const agent = (text: string) => <div className="turn agent"><div className="md">{text}</div></div>;
  const sent = k >= 3;
  return (
    <div className="wn-split wn-fb">
      <div className="wn-stack">
        <Frame link={v} src={src} title="Equipment 3D" />
        {!sent && <div className="wn-fbedge" aria-hidden="true" />}
        {!sent && <div className="wn-doing fb"><FocusIcon size={14} /> Feedback mode is on</div>}
        {k === 2 && aim && <i className={`wn-fbptr ${aim}`} aria-hidden="true"><MousePointer2 size={18} /><kbd className="kbd">Alt</kbd></i>}
      </div>
      {/* the panel is shown, not used: nothing in it takes a click or the keyboard */}
      <aside className="wn-side wn-fbdock fb-dock" inert aria-label="Feedback mode’s panel, an example">
        <div className="dock-head">
          <span className="wn-fbav"><FocusIcon size={16} /></span>
          <div className="grow">
            <div className="dock-title">{sent ? "Your feedback · sent" : "Agent · taking feedback"}</div>
            <div className="dock-sub ellipsis">{sent ? "My feedback shows where each point stands" : "Each note is kept with its screen"}</div>
          </div>
          {!sent && <span className="btn sm">Finish</span>}
        </div>
        {sent ? (
          <div className="dock-body" ref={body}>
            <div className="fb-hello"><b>A report you read first</b><span>Your notes became a report. You changed what you wanted, then sent it. The product team sets where each point stands and answers here.</span></div>
            {card(0, { why: true, stands: true })}
            {card(1, { pin: true, stands: true })}
            <span className="xs mute">An example. Nothing here was saved or sent.</span>
          </div>
        ) : (
          <>
            <div className="dock-body" ref={body}>
              <div className="fb-hello"><b>Hey, welcome to feedback mode.</b><span>Navigate the app and let’s just talk. I’ll capture the context, ask a few clarifying questions and write the feedback report for you.</span></div>
              {n >= 1 && you(FB_SAID[0].text)}
              {n >= 2 && card(0, { why: n >= 5 })}
              {n >= 3 && agent(FB_SAID[0].ask!)}
              {n >= 4 && you(FB_SAID[0].answer!)}
              {n >= 5 && agent("Got it.")}
              {n >= 6 && you(FB_SAID[1].text)}
              {n >= 7 && card(1, { pin: true })}
              {n >= 7 && agent("Noted.")}
            </div>
            <div className="dock-compose">
              <div className="dock-chips">
                <span className="dchip">Alpha</span><span className="dchip">Equipment</span><span className="dchip">{unit.label}</span>
                {k === 2 && aim === "hit" && n < 7 && <span className="dchip fb">Pinned to {pinLabel}</span>}
              </div>
              <div className={`voice-bar ${voice === "noting" ? "thinking" : voice}`}><i className="dot" />Talking · {voice}<span className="grow" /><VoiceBars size={16} live /></div>
              <div className="row xs mute"><span>{n >= 7 ? 2 : n >= 2 ? 1 : 0} {n >= 2 && n < 7 ? "note" : "notes"}</span><span className="grow" /><span>an example · nothing is saved</span></div>
            </div>
          </>
        )}
      </aside>
    </div>
  );
}

/* ---------- come build with us: the page, the ways to help, a couple of lines, the answer ---------- */
type Collab = { mine: { status: string; reply: string } | null; ways: Record<string, string> };
const WAYS: Record<string, string> = { job: "Test it on a real job", rules: "Share naming rules or templates", interview: "Give an interview", build: "Help build it" };
const LINES = "We do schools and labs on Niagara. Happy to run our next job through it and share our naming standard.";

function BuildScene(p: SceneProps) {
  const { data } = useQuery({ queryKey: ["welcome-collab"], staleTime: 60_000, queryFn: () => get<Collab>("/api/collab").catch(() => null) });
  const ways = Object.entries(data?.ways ?? WAYS);
  const [typed, setTyped] = useState(0);
  const k = p.step;
  useStep(p, async (step, live) => {
    setTyped(step > 2 ? LINES.length : 0);
    await wait(quick ? 0 : 700);
    if (step !== 2) return;
    if (quick) return setTyped(LINES.length);
    for (let i = 2; live() && i < LINES.length + 2; i += 2) { setTyped(i); await wait(34); }
  });
  return (
    <div className="wn-split">
      <div className="wn-mem">
        <div className="wn-flow">
          <div className="wn-card on">
            <div className="wn-caps">1 · We’re still early</div>
            <p><span className="wn-btn"><Handshake size={15} /> Build with us</span> The app still gets things wrong, and the people who know buildings find where. Say how you’d like to help.</p>
            <div className="wn-opts">
              {ways.map(([id, label], i) => <span key={id} className={`wn-opt${k >= 1 && i < 2 ? " picked" : ""}`}>{k >= 1 && i < 2 && <Check size={13} />}{label}</span>)}
            </div>
          </div>
          <div className={`wn-card${k >= 2 ? " on" : ""}`}>
            <div className="wn-caps">2 · A couple of lines is enough</div>
            <p className="wn-typed">{k >= 2 ? LINES.slice(0, typed) : "What you work on, and what you’d like to try."}{k === 2 && typed < LINES.length && <i />}</p>
            <small>An example. You can change your note or take it back at any time.</small>
          </div>
          <div className={`wn-card${k >= 3 ? " on" : ""}`}>
            <div className="wn-caps">3 · The product team answers, here</div>
            <p>Every note is read by the people who build the app. Their answer shows on the same page; the app sends no email.</p>
            {data?.mine && <small>You already sent one. It stands at: {data.mine.status === "New" ? "sent" : data.mine.status.toLowerCase()}{data.mine.reply ? ", with an answer waiting for you." : "."}</small>}
          </div>
        </div>
        <div className="wn-build">
          <JoinGraph />
          <div className="wn-caps">Early testing</div>
          <h2>We’re still early.<br /><em>Come build with us.</em></h2>
        </div>
      </div>
      <aside className="wn-side wn-ledger">
        <div className="panel-title">Build with us</div>
        <Row at={0} k={k} title="The page" count="top bar"><p>Open to everyone who has access. No form to fill in: one page, one box.</p></Row>
        <Row at={1} k={k} tone="ask" title="How you’d help" count={<><Num to={ways.length} run={k === 1} /> ways · pick any</>}><p>A real job, your naming rules, an interview, or building it with us.</p></Row>
        <Row at={2} k={k} title="Your words" count="a couple of lines"><p>What you work on and what you’d like to try. That is all we need to start.</p></Row>
        <Row at={3} k={k} tone="llm" title="An answer" count="in the app"><p>You see when it was read and what the team said, on the same page.</p></Row>
      </aside>
    </div>
  );
}

export const FEATURES: Feature[] = [
  { id: "plans", chip: "Floor plans to graph and twin", icon: <Layers size={15} />, title: "A PDF floor plan becomes the graph and the digital twin",
    lead: "Rules read what is certain, a model reads what rules can’t, rules check the model, and you answer only what is left. These are real plans from the guided setup, with everything that was read from them.",
    cta: "Open this building’s setup", to: () => (planSlug ? `/setup/${planSlug}/plans` : "/setup"), Scene: PlansScene,
    steps: [
      { label: "Drop the PDF", say: "It starts with the drawings as they are: drop the PDF on the floor plans step.", ms: 2600 },
      { label: "Parse", say: "First the text layer: every word on each sheet, with where it is drawn.", ms: 2600 },
      { label: "Rules", say: "Rules find the floor, the rooms and the unit tags. What they are sure of is confirmed at once.", ms: 4200 },
      { label: "The model", say: "A model looks at the sheet and proposes what rules could not read. Rules check every answer.", ms: 4200 },
      { label: "You review", say: "Two of this sheet’s real questions: you confirm one proposal and correct the other. Nothing uncertain is accepted silently.", ms: 2200 },
      { label: "The building", say: "What is confirmed becomes floors, rooms and units in 3D, each traceable to its sheet.", ms: 5500 },
      { label: "The graph", say: "And the same facts are the building’s knowledge graph, ready for the schedules and sequences to join.", ms: 6000 },
    ] },
  { id: "seq", chip: "Sequences to graph", icon: <Share2 size={15} />, title: "Sequences of operation, as a graph",
    lead: "From the engineer’s PDF to behaviour in the graph: each sequence is tied to the units, points and setpoints it names, and what the graph lacks shows up as a gap, not a guess.",
    cta: "Open sequences", to: () => `/p/${P}/sequences`, Scene: SeqScene,
    steps: [
      { label: "The PDF", say: "The sequences as the engineer wrote them, found on the sheet by their headings.", ms: 4200 },
      { label: "Sequences read", say: "Each sequence, section by section, tied to the units it applies to.", ms: 5200 },
      { label: "Simulate it", say: "On a published project the sequence runs through the graph, one step at a time.", ms: 7000 },
      { label: "In the graph", say: "Switch the behaviour layer on: loops, interlocks and resets join the equipment and points.", ms: 6500 },
    ] },
  { id: "test", chip: "Equipment and testing", icon: <Activity size={15} />, title: "Open a unit, look inside, test it, ask about it",
    lead: "Every unit has a 3D model built from its template and its own point list. Turn it, pull it apart, cut it open, run a scenario on simulated values, follow the air to a box it feeds, and ask the agent about what you see.",
    cta: "Open this unit", to: () => `/p/${P}/equipment${unitId ? `?equip=${enc(unitId)}` : ""}`, Scene: TestScene,
    steps: [
      { label: "Every side", say: "One of Alpha’s air handlers, from the front, the side and above.", ms: 1400 },
      { label: "Parts and points", say: "Pull it apart: each point sits on the part it measures or drives. Show them, hide them, take one part alone.", ms: 1400 },
      { label: "Look inside", say: "Covers on, x-ray, covers off again, then a cut along its length.", ms: 1200 },
      { label: "Run a scenario", say: "A hot afternoon at eight times speed, with the values moving on the pins.", ms: 6500 },
      { label: "Follow the air", say: "Go to a VAV box this air handler feeds and open it the same way.", ms: 5000 },
      { label: "Ask about it", say: "Ask the agent about the unit on screen. It answers from this project’s graph.", ms: 12000 },
    ] },
  { id: "voice", chip: "Voice commands", icon: <VoiceBars size={15} />, title: "Say it, and the screen does it",
    lead: "Talk to the agent and it drives the twin and the units: a floor, a time of day, the zone that runs warm. This is Alpha’s own twin, taking the same commands your voice sends.",
    cta: "Open the voice tour", to: () => "/tour", Scene: VoiceScene,
    steps: [
      { label: "Ask for a view", say: "Ask for the building as it is now. The twin follows the building’s own clock.", ms: 4200 },
      { label: "Go to a floor", say: "Name a floor. The ones above lift away so you can see in.", ms: 4200 },
      { label: "Find what’s wrong", say: "Ask which zone runs warm. The agent finds it, selects it and says why.", ms: 5000 },
      { label: "Change the view", say: "Colours, floors apart, analysis: every control on the screen answers to voice.", ms: 5000 },
    ] },
  { id: "memory", chip: "Memory", icon: <Brain size={15} />, title: "It learns from you, so the next project is faster",
    lead: "A correction made once is not made twice. The app asks before it keeps a rule, you choose how far it reaches, and the next project by the same designer or contractor starts with it. This is what it holds today.",
    cta: "Open memory", to: () => "/memory", Scene: MemoryScene,
    steps: [
      { label: "A lesson", say: "It starts with something a person knew that the sheet did not say.", ms: 4200 },
      { label: "It asks first", say: "Nothing is kept without a yes, and you choose who it applies to.", ms: 4600 },
      { label: "What it knows", say: "Everything it holds, by scope, in plain words you can edit or delete.", ms: 5200 },
      { label: "The next project", say: "A new building by the same designer starts with what the last one taught.", ms: 6000 },
    ] },
  { id: "feedback", chip: "Feedback mode", icon: <FocusIcon size={15} />, title: "Tell us what works and what doesn’t, without leaving your work",
    lead: "Turn feedback mode on and keep using the app. The agent greets you and listens. What you say or type is noted with the screen it was about, so nobody has to ask where you were. You read the report before it is sent, and you can follow every point after.",
    cta: "Open my feedback", to: () => "/feedback?tab=mine", Scene: FeedbackScene,
    steps: [
      { label: "Turn it on", say: "Press Feedback mode in the top bar. A chime, a green edge, and the agent welcomes you aloud: the call has started.", ms: 1200 },
      { label: "Say what you see", say: "Keep working and talk. Each remark becomes a note with its screen, and the agent asks one short why.", ms: 3000 },
      { label: "Point at it", say: "Hold Alt and click the thing you mean. The next note stays pinned to it.", ms: 3800 },
      { label: "Send, and follow it", say: "You read and change the report before it goes. Then each point shows where it stands.", ms: 5200 },
    ] },
  { id: "build", chip: "Build with us", icon: <Handshake size={15} />, title: "We’re still early. Come build with us",
    lead: "If you’d like to do more than use it, say so. Build with us, in the top bar, opens one page where you tell the product team in a couple of lines how you’d like to help. They answer in the app.",
    cta: "Open Build with us", to: () => "/join", Scene: BuildScene,
    steps: [
      { label: "The page", say: "Build with us is in the top bar, for everyone who has access.", ms: 4200 },
      { label: "How you’d help", say: "Pick any of the ways to help: a real job, your rules, an interview, or building it.", ms: 4200 },
      { label: "A couple of lines", say: "Write what you work on and what you’d like to try. Two lines is enough.", ms: 5200 },
      { label: "The team answers", say: "The product team reads every note and answers on the same page.", ms: 4600 },
    ] },
];
