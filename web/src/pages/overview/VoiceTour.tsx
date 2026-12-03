// The voice commands tour (round 2 item 8): what you can say to the agent today, played as worked examples on Alpha.
//
//   [ working panel ]  [ main window: the real viewer ]  [ voice chat ]
//
// Left, every example in order with what the agent sent for the current one and the viewer's receipt; in the middle,
// the real digital twin or equipment viewer; right, the conversation as it would go by voice. The words are scripted,
// the commands are not: each step sends the very command the voice agent sends (dock/viewerBus.ts,
// docs/viewer-commands.md) to the viewer on screen, and the reply is built from the viewer's receipt. It plays by
// itself; the controls pause it, step back and forth, restart it or speed it up. Nothing is changed in the project: the
// one edit in the script stops at its confirmation card, as edits always do.
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link } from "react-router";
import { Check, ChevronLeft, ChevronRight, Circle, CircleAlert, Pause, Play, RotateCcw, ShieldCheck, Volume2, VolumeX } from "lucide-react";
import { useApp } from "../../state";
import { Spinner, ViewerFrame } from "../../ui";
import { VoiceBars } from "../../shell/AiMark";
import { command, waitFor, type Receipt } from "../../dock/viewerBus";

const P = "alpha/names_paths";
const AHU = "eq:Airside AHU-2";
type Scene = "twin" | "equipment";
const KIND: Record<Scene, string> = { twin: "digital_twin", equipment: "equipment3d" };
type Act = { cmd: string; args: Record<string, unknown> };
type Step = {
  scene: Scene; say: string; acts: Act[]; reply: (r: Receipt[]) => string;
  /** shown in the working panel instead of a viewer command: a page the agent opens, an edit waiting for a yes */
  card?: { kind: "navigate" | "confirm"; title: string; detail: string; to?: string };
  what: string;  // the capability, in a few words, for the list
};

const MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];
const hhmm = (h: number) => `${String(Math.floor(h)).padStart(2, "0")}:${String(Math.round((h % 1) * 60)).padStart(2, "0")}`;
const day = (d?: string) => (d ? `${+d.slice(8, 10)} ${MONTHS[+d.slice(5, 7) - 1]}` : "");
const st = (r: Receipt[]) => r[r.length - 1]?.state ?? {};

const STEPS: Step[] = [
  { scene: "twin", what: "The building, live", say: "Show me the building as it is right now.",
    acts: [{ cmd: "set_view", args: { style: "realistic", now: true, season: true, weather: true } }],
    reply: (r) => { const s = st(r); return `Here is Alpha${s.place ? ` in ${s.place}` : ""}, at ${hhmm(s.hour ?? 12)} its time${s.weather_now ? `: ${s.weather_now.toLowerCase()}` : ""}. The sun, the season and the weather follow the building's own clock.`; } },
  { scene: "twin", what: "Another day and hour", say: "What does it look like on a winter evening?",
    acts: [{ cmd: "set_view", args: { date: "winter", hour: 18.5 } }],
    reply: (r) => `${day(st(r).date)}, 18:30. The sun has set, so the offices glow from inside${st(r).season ? ", and the trees are bare" : ""}.` },
  { scene: "twin", what: "The season", say: "And a summer morning?",
    acts: [{ cmd: "set_view", args: { date: "summer", hour: 8 } }],
    reply: (r) => `${day(st(r).date)}, 08:00: a low sun from the east, the trees in full leaf.` },
  { scene: "twin", what: "Go to a floor", say: "Go to the second floor.",
    acts: [{ cmd: "show_floor", args: { floor: "2" } }],
    reply: (r) => `${r[0]?.result?.label ?? "Level 2"}. The floors above lift away so you can see in.` },
  { scene: "twin", what: "Find and select a unit", say: "Which zone is running warm? Show me.",
    acts: [{ cmd: "select", args: { target: "VAV 1-2-81" } }],
    reply: (r) => `${r[0]?.result?.label ?? "VAV 1-2-81"} is warm, about 78 °F with its damper wide open (simulated values). It's selected, and what feeds it is drawn as flow lines.` },
  { scene: "twin", what: "Analysis view, colours", say: "Switch to analysis and colour it by system.",
    acts: [{ cmd: "set_view", args: { style: "analysis", color_by: "system" } }],
    reply: () => "Analysis view, coloured by system: airside, waterside and metering." },
  { scene: "twin", what: "Explode the floors", say: "Whole building, and pull the floors apart.",
    acts: [{ cmd: "show_floor", args: { floor: "all" } }, { cmd: "set_view", args: { explode: 1 } }],
    reply: () => "Every floor, spread out so each one shows." },
  { scene: "twin", what: "Floor plan", say: "Open the floor plan.",
    acts: [{ cmd: "set_view", args: { mode: "2d" } }],
    reply: () => "The floor plan opens beside the 3D view, with the same selection." },
  { scene: "twin", what: "Back to live", say: "Back to normal, live.",
    acts: [{ cmd: "focus", args: {} }, { cmd: "set_view", args: { mode: "3d", style: "realistic", explode: 0, color_by: "status", now: true } }],
    reply: (r) => `Realistic again, at ${hhmm(st(r).hour ?? 12)} the building's time.` },
  { scene: "equipment", what: "Open a unit", say: "Open air handler 2.",
    acts: [{ cmd: "set_view", args: { view: "hero" } }],
    card: { kind: "navigate", title: "Opens Equipment 3D › AHU-2", detail: "navigate { page: equipment, equip: AHU-2 }" },
    reply: () => "AHU-2, built from its template, with each of its points pinned where it sits." },
  { scene: "equipment", what: "Explode a unit", say: "Pull it apart.",
    acts: [{ cmd: "explode", args: { amount: 0.6 } }],
    reply: () => "The sections spread out: dampers, filters, coils, the supply fan." },
  { scene: "equipment", what: "X-ray", say: "X-ray it.",
    acts: [{ cmd: "xray", args: { on: true } }],
    reply: () => "See-through casing; the parts with points stay solid." },
  { scene: "equipment", what: "Run the simulation", say: "Run a hot afternoon, eight times faster.",
    acts: [{ cmd: "play", args: { scenario: "hot", hour: 15, speed: 8 } }],
    reply: () => "Running the hot afternoon at 8×: watch the fan speed and the cooling valve climb on the pins. The values are simulated." },
  { scene: "equipment", what: "Undo and reset", say: "Stop, and put it back together.",
    acts: [{ cmd: "pause", args: {} }, { cmd: "xray", args: { on: false } }, { cmd: "explode", args: { amount: 0 } }],
    reply: () => "Paused, solid, assembled." },
  { scene: "equipment", what: "Edits wait for you", say: "Rename AHU-2 to AHU North.",
    acts: [],
    card: { kind: "confirm", title: "Rename AHU-2 → AHU North", detail: "propose_rename: waits for your confirm, then goes in your journal" },
    reply: () => "That's a change to the project, so I don't make it on my own: confirm the card and it's done, with your name on it in the journal. Nothing changes in this tour." },
  { scene: "equipment", what: "Open any page", say: "Take me to the point schedule.",
    acts: [],
    card: { kind: "navigate", title: "Opens Deliverables › Point schedule", detail: "navigate { page: outputs }", to: `/p/${P}/outputs` },
    reply: () => "Any page in the menu opens by voice; here it would leave the tour, so the link is in the panel." },
];

/** What each scene's viewer is put back to before a step is replayed out of order. */
const RESET: Record<Scene, Act[]> = {
  twin: [{ cmd: "focus", args: {} }, { cmd: "show_floor", args: { floor: "all" } },
    { cmd: "set_view", args: { mode: "3d", style: "realistic", explode: 0, color_by: "status", now: true } }],
  equipment: [{ cmd: "pause", args: {} }, { cmd: "xray", args: { on: false } }, { cmd: "explode", args: { amount: 0 } }],
};

type Turn = { step: number; said: string; reply: string; receipts: Receipt[]; done: boolean };
const wait = (ms: number) => new Promise((r) => setTimeout(r, ms));

// Read aloud in one voice, every time: a calm male English voice when the browser has one (the agent's own voice,
// Gemini Live's Charon, cannot be used here), the same one for every reply rather than whatever the browser picks.
const MALE = ["Daniel", "Google UK English Male", "Microsoft Guy", "Microsoft Ryan", "Arthur", "Aaron", "Alex", "Fred", "Tom"];
let picked: SpeechSynthesisVoice | null | undefined;
function tourVoice(): SpeechSynthesisVoice | null {
  if (picked !== undefined) return picked;
  const all = speechSynthesis.getVoices();
  if (!all.length) return null; // not loaded yet: try again on the next reply
  const en = all.filter((v) => v.lang.startsWith("en"));
  picked = MALE.map((n) => en.find((v) => v.name.startsWith(n))).find(Boolean) ?? en.find((v) => /male/i.test(v.name) && !/female/i.test(v.name)) ?? en[0] ?? null;
  return picked;
}

export function VoiceTour() {
  const { theme } = useApp();
  const [scene, setScene] = useState<Scene>("twin");
  const [at, setAt] = useState(-1);                 // the step running or last run
  const [busy, setBusy] = useState(false);
  const [playing, setPlaying] = useState(true);
  const [speed, setSpeed] = useState(1);
  const [aloud, setAloud] = useState(false);
  const [turns, setTurns] = useState<Turn[]>([]);
  const [phase, setPhase] = useState<"listen" | "act" | "reply" | "idle">("idle");
  const run = useRef(0);                            // the current run; a jump or restart starts another
  const live = useRef({ playing, speed, aloud, scene });
  live.current = { playing, speed, aloud, scene };
  const chat = useRef<HTMLDivElement>(null);

  const src = useMemo(() => scene === "twin"
    ? `/api/projects/${P}/views/twin?theme=${theme}&compact=1`
    : `/api/projects/${P}/views/equipment?theme=${theme}&equip=${encodeURIComponent(AHU)}`, [scene, theme]);

  // the viewer of a scene, once it is on screen and ready (a scene change swaps the main window's iframe)
  const viewer = useCallback(async (s: Scene) => {
    if (live.current.scene !== s) { setScene(s); live.current.scene = s; await wait(50); }
    return waitFor(KIND[s], 20000);
  }, []);

  const send = useCallback(async (s: Scene, acts: Act[]) => {
    const out: Receipt[] = [];
    for (const a of acts) {
      const v = await viewer(s);
      out.push(v ? await command(v, a.cmd, a.args, 8000) : { pm: "receipt", id: "", cmd: a.cmd, ok: false, error: "the viewer did not open" });
    }
    return out;
  }, [viewer]);

  /** Play step `k` (and, when jumping, first replay what leads to it in its scene without the words). */
  const play = useCallback(async (k: number, jump: boolean) => {
    const me = ++run.current;
    const gone = () => run.current !== me;
    setBusy(true);
    const step = STEPS[k];
    if (jump) {
      let first = k;
      while (first > 0 && STEPS[first - 1].scene === step.scene) first--;
      if (live.current.scene === step.scene) await send(step.scene, RESET[step.scene]);
      const past: Turn[] = [];
      for (let j = first; j < k && !gone(); j++) {
        const r = await send(STEPS[j].scene, STEPS[j].acts);
        past.push({ step: j, said: STEPS[j].say, reply: STEPS[j].reply(r), receipts: r, done: true });
      }
      if (gone()) return;
      setTurns(past);
    }
    setAt(k);
    const pace = () => 1 / live.current.speed;
    // the person speaks
    setPhase("listen");
    setTurns((t) => [...t, { step: k, said: "", reply: "", receipts: [], done: false }]);
    const words = step.say.split(" ");
    for (let w = 1; w <= words.length && !gone(); w++) {
      setTurns((t) => t.map((x, i) => (i === t.length - 1 ? { ...x, said: words.slice(0, w).join(" ") } : x)));
      await wait(150 * pace());
    }
    if (gone()) return;
    // the agent acts on the screen
    setPhase("act");
    await wait(250 * pace());
    if (step.scene !== live.current.scene) await viewer(step.scene);
    const receipts = await send(step.scene, step.acts);
    if (gone()) return;
    // and answers from what the viewer said back
    setPhase("reply");
    const reply = step.reply(receipts);
    setTurns((t) => t.map((x, i) => (i === t.length - 1 ? { ...x, receipts } : x)));
    if (live.current.aloud && "speechSynthesis" in window) {
      speechSynthesis.cancel();
      const u = new SpeechSynthesisUtterance(reply); u.rate = Math.min(2, live.current.speed);
      const v = tourVoice();
      if (v) { u.voice = v; u.lang = v.lang; }
      speechSynthesis.speak(u);
    }
    const chunks = reply.split(" ");
    for (let w = 1; w <= chunks.length && !gone(); w++) {
      setTurns((t) => t.map((x, i) => (i === t.length - 1 ? { ...x, reply: chunks.slice(0, w).join(" ") } : x)));
      await wait(45 * pace());
    }
    if (gone()) return;
    setTurns((t) => t.map((x, i) => (i === t.length - 1 ? { ...x, done: true } : x)));
    setPhase("idle");
    setBusy(false);
    // then, if it plays, the next one after a moment to look
    await wait((2200 + reply.length * 18) * pace());
    if (gone() || !live.current.playing || k + 1 >= STEPS.length) return;
    play(k + 1, false);
  }, [send, viewer]);

  // start once, when the page opens
  useEffect(() => {
    const t = setTimeout(() => play(0, false), 300);
    return () => { clearTimeout(t); run.current++; if ("speechSynthesis" in window) speechSynthesis.cancel(); };
  }, [play]);
  useEffect(() => { chat.current?.scrollTo({ top: chat.current.scrollHeight, behavior: "smooth" }); }, [turns]);

  const go = (k: number) => { if (k >= 0 && k < STEPS.length) play(k, k !== at + 1); };
  const toggle = () => {
    const next = !playing; setPlaying(next); live.current.playing = next;
    if (next && !busy) go(at + 1 >= STEPS.length ? 0 : at + 1);
  };
  const restart = () => { setPlaying(true); live.current.playing = true; setTurns([]); play(0, true); };
  const cur = STEPS[at] ?? STEPS[0];
  const curTurn = turns.find((t) => t.step === at);
  const ended = at === STEPS.length - 1 && !busy;

  return (
    <div className="vt">
      <aside className="vt-work card ai-edge clip" aria-label="What the agent does">
        <div className="panel-title">Worked examples</div>
        <ol className="vt-steps">
          {STEPS.map((s, k) => (
            <li key={k} className={k === at ? "on" : k < at ? "done" : ""}>
              <button onClick={() => go(k)} title={`“${s.say}”`}>
                <span className="vt-n">{k < at || (k === at && !busy) ? <Check size={12} /> : k === at ? <Spinner size={12} /> : k + 1}</span>
                <span className="grow ellipsis">{s.what}</span>
                {k === 0 || STEPS[k - 1].scene !== s.scene ? <span className="xs mute">{s.scene === "twin" ? "Twin" : "Unit"}</span> : null}
              </button>
            </li>
          ))}
        </ol>
        <div className="panel-title" style={{ marginTop: 14 }}>What the agent sent</div>
        <div className="vt-calls">
          {cur.card && (
            <div className={`vt-card ${cur.card.kind}`}>
              {cur.card.kind === "confirm" ? <ShieldCheck size={14} /> : <ChevronRight size={14} />}
              <div className="grow" style={{ minWidth: 0 }}>
                <div>{cur.card.title}</div>
                <code className="xs">{cur.card.detail}</code>
                {cur.card.kind === "confirm" && <div className="row" style={{ gap: 6, marginTop: 6 }}>
                  <button className="btn sm" disabled title="Nothing is changed in the tour">Confirm</button>
                  <button className="btn sm ghost" disabled>Dismiss</button></div>}
                {cur.card.to && <Link className="btn sm" style={{ marginTop: 6 }} to={cur.card.to}>Open it</Link>}
              </div>
            </div>
          )}
          {cur.acts.map((a, j) => {
            const r = curTurn?.receipts[j];
            return (
              <div key={j} className={`vt-call${r ? (r.ok ? " ok" : " bad") : ""}`}>
                <span className="vt-icon">{!r ? (phase === "act" ? <Spinner size={12} /> : <Circle size={10} />) : r.ok ? <Check size={13} /> : <CircleAlert size={13} />}</span>
                <div className="grow" style={{ minWidth: 0 }}>
                  <code>{a.cmd}</code> <code className="mute">{JSON.stringify(a.args)}</code>
                  {r && <div className="xs mute ellipsis" title={r.error ?? JSON.stringify(r.result)}>
                    {r.ok ? `${KIND[cur.scene]} answered: ${JSON.stringify(r.result ?? {})}` : r.error}</div>}
                </div>
              </div>
            );
          })}
          {!cur.acts.length && !cur.card && <p className="xs mute">No command.</p>}
        </div>
        <p className="xs mute vt-foot">Scripted words, real commands: each step sends the command the voice agent sends to the viewer on screen and answers from its receipt. Values in the views are simulated.</p>
      </aside>

      <section className="vt-main">
        <ViewerFrame key={src} src={src} title={scene === "twin" ? "Digital twin" : "Equipment 3D"} />
        <div className="vt-controls card" role="toolbar" aria-label="Tour controls">
          <button className="btn ghost icon sm" onClick={restart} title="Restart" aria-label="Restart"><RotateCcw size={15} /></button>
          <button className="btn ghost icon sm" onClick={() => go(at - 1)} disabled={at <= 0} title="Previous" aria-label="Previous"><ChevronLeft size={16} /></button>
          <button className="btn primary icon sm" onClick={ended ? restart : toggle} title={playing && !ended ? "Pause" : "Play"} aria-label={playing && !ended ? "Pause" : "Play"}>
            {playing && !ended ? <Pause size={15} /> : <Play size={15} />}
          </button>
          <button className="btn ghost icon sm" onClick={() => go(at + 1)} disabled={at >= STEPS.length - 1} title="Next" aria-label="Next"><ChevronRight size={16} /></button>
          <span className="xs mute num">{Math.max(at + 1, 1)} of {STEPS.length}</span>
          <span className="grow ellipsis small" title={cur.say}>“{cur.say}”</span>
          <div className="seg" role="group" aria-label="Speed">
            {[1, 2, 4].map((x) => <button key={x} className={speed === x ? "on" : ""} onClick={() => setSpeed(x)}>{x}×</button>)}
          </div>
          <button className={`btn ghost icon sm${aloud ? " on" : ""}`} onClick={() => setAloud(!aloud)} title={aloud ? "Stop reading the replies aloud" : "Read the replies aloud (your browser's voice)"} aria-pressed={aloud}>
            {aloud ? <Volume2 size={15} /> : <VolumeX size={15} />}
          </button>
        </div>
      </section>

      <aside className="vt-chat card" aria-label="Voice conversation">
        <div className="vt-chat-head">
          <span className={`vt-voice${phase === "listen" || phase === "reply" ? " live" : ""}`}><VoiceBars size={18} live={phase === "listen" || phase === "reply"} /></span>
          <div className="grow">
            <div>Voice agent</div>
            <div className="xs mute">{phase === "listen" ? "Listening…" : phase === "act" ? "Changing the screen…" : phase === "reply" ? "Speaking" : ended ? "Tour finished" : playing ? "On a call" : "Paused"}</div>
          </div>
        </div>
        <div className="vt-chat-log" ref={chat}>
          {turns.map((t, i) => (
            <div key={i} className="vt-turn">
              <div className="turn user"><div className="bubble">{t.said || "…"}</div></div>
              {(t.reply || t.receipts.length > 0) && (
                <div className="turn agent">
                  {t.receipts.length > 0 && <div className="receipt">{t.receipts.every((r) => r.ok) ? <Check size={13} /> : <CircleAlert size={13} />}
                    <span className="ellipsis">{t.receipts.map((r) => r.cmd).join(" · ")}</span><em>{t.receipts.every((r) => r.ok) ? "done" : "failed"}</em></div>}
                  {t.reply && <div>{t.reply}{!t.done && " ▍"}</div>}
                </div>
              )}
            </div>
          ))}
        </div>
      </aside>
    </div>
  );
}
