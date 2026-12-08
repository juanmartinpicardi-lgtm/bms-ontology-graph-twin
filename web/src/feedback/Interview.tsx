// Interview mode: a free-form conversation about what the person needs from the app, not about one screen. The
// interviewer says it is here to gather their feedback, lets them talk, invites more on each point, plays the point
// back in a short summary and gets their yes before asking for the next one. It never asks who they are or how they
// used the app. At the end the transcript is written up as a report the person changes before anything is sent. By voice it is a Gemini Live call with the interviewer's instructions
// (api/feedback.py live, prompt feedback_interview); typed, each next question comes from /interview/next (a model,
// else the scripted questions). The audio never reaches the server: only the words do, when the person ends it.
import { useEffect, useRef, useState } from "react";
import { ArrowUp, Check, Keyboard, X } from "lucide-react";
import { send } from "../api/client";
import { useApp } from "../state";
import { Spinner } from "../ui";
import { AiAvatar, VoiceBars } from "../shell/AiMark";
import { LiveSession, type LiveState } from "../dock/live";
import { mmss } from "./parts";
import { useFeedback, type FbDoc } from "./state";

type Line = { who: "agent" | "you"; text: string };
type Next = { say: string; topic: string; done: boolean; topics: string[] };
// the phases of each point; a new point starts again at the first
const TOPICS = ["Your feedback", "Digging in", "Check it back", "Anything else"];
const STATE_WORDS: Record<LiveState, string> = { connecting: "Connecting…", listening: "Listening", thinking: "Thinking", speaking: "Speaking", closed: "Ended", error: "Stopped" };

/** The transcript as the server reads it: each question with the answer that followed. */
function turnsOf(lines: Line[]) {
  const out: { said: string; heard: string }[] = [];
  for (const l of lines) {
    const last = out.at(-1);
    if (l.who === "agent") out.push({ said: l.text, heard: "" });
    else if (last && !last.heard) last.heard = l.text;
    else out.push({ said: "", heard: l.text });
  }
  return out;
}

export function Interview() {
  const fb = useFeedback();
  const { toast } = useApp();
  const [stage, setStage] = useState<"start" | "talk" | "writing">("start");
  const [how, setHow] = useState<"voice" | "text">("voice");
  const [lines, setLines] = useState<Line[]>([]);
  const [topic, setTopic] = useState(TOPICS[0]);
  const [points, setPoints] = useState(0);
  const lastTopic = useRef(TOPICS[0]);
  /** Move to a phase; leaving "Check it back" means the person confirmed (or corrected) a point. */
  const moveTo = (t: string) => {
    if (lastTopic.current === TOPICS[2] && t !== TOPICS[2]) setPoints((n) => n + 1);
    lastTopic.current = t;
    setTopic(t);
  };
  const [topics, setTopics] = useState(TOPICS);
  const [state, setState] = useState<LiveState | null>(null);
  const [now, setNow] = useState({ heard: "", said: "" });
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState(false);
  const [secs, setSecs] = useState(0);
  const [err, setErr] = useState("");
  const live = useRef<LiveSession | null>(null);
  const linesRef = useRef<Line[]>([]);
  linesRef.current = lines;
  const began = useRef(0);
  const scroller = useRef<HTMLDivElement>(null);
  const input = useRef<HTMLTextAreaElement>(null);
  const put = (...l: Line[]) => setLines((x) => [...x, ...l]);

  useEffect(() => {
    if (stage !== "talk") return;
    const t = window.setInterval(() => setSecs((Date.now() - began.current) / 1000), 1000);
    return () => window.clearInterval(t);
  }, [stage]);
  useEffect(() => { scroller.current?.scrollTo({ top: scroller.current.scrollHeight, behavior: "smooth" }); }, [lines, now, busy]);
  useEffect(() => () => { void live.current?.stop(); }, []);

  const hangUp = async () => {
    const s = live.current;
    live.current = null;
    await s?.stop();
    setState(null);
    setNow({ heard: "", said: "" });
  };

  const ask = async (all: Line[]) => {
    setBusy(true);
    try {
      const r = await send<Next>("POST", "/api/feedback/interview/next", { turns: turnsOf(all) });
      setTopics(r.topics);
      moveTo(r.topic);
      setDone(r.done);
      put({ who: "agent", text: r.say });
    } catch (e) {
      setErr((e as Error).message);
    } finally {
      setBusy(false);
      setTimeout(() => input.current?.focus(), 30);
    }
  };

  const startText = async () => {
    await hangUp();
    setHow("text");
    setErr("");
    if (stage !== "talk") { began.current = Date.now(); setStage("talk"); }
    const all = linesRef.current;
    if (!all.length || all.at(-1)!.who === "you") await ask(all);
  };

  const startVoice = async () => {
    setErr("");
    setHow("voice");
    if (stage !== "talk") { began.current = Date.now(); setStage("talk"); }
    const s = new LiveSession("call", null, () => ({ interview: true }), {
      state: (st, why) => {
        if (live.current !== s) return;
        setState(st);
        if (st === "error") { live.current = null; setErr(why || "the voice call stopped"); }
        if (st === "closed") live.current = null;
      },
      heard: (t) => setNow((n) => ({ ...n, heard: t })),
      said: (t) => setNow((n) => ({ ...n, said: t })),
      turn: (t) => {
        const l: Line[] = [];
        if (t.heard) l.push({ who: "you", text: t.heard });
        if (t.said) l.push({ who: "agent", text: t.said });
        put(...l);
        setNow({ heard: "", said: "" });
      },
      tool: async (name, args) => {
        if (name === "next_topic" && typeof args.topic === "string") { moveTo(args.topic); return { result: { ok: true } }; }
        return { result: { error: "no such tool in an interview" } };
      },
    });
    s.configPath = "/api/feedback/live?kind=interview";
    live.current = s;
    setState("connecting");
    try {
      await s.start();
      const so_far = linesRef.current;
      s.cue(so_far.length
        ? `[start] The person switched from typing to talking. So far:\n${so_far.map((l) => `${l.who === "agent" ? "You" : "They"}: ${l.text}`).join("\n")}\nCarry on from there, on the point you were on.`
        : "[start] The person is here and ready. Open as your instructions say, then wait for them to talk.");
    } catch (e) {
      live.current = null;
      setState(null);
      setErr(`Voice isn’t available right now (${(e as Error).message}). You can type instead.`);
      setHow("text");
      if (!linesRef.current.length) void ask([]);
    }
  };

  const answer = async () => {
    const t = text.trim();
    if (!t || busy) return;
    setText("");
    if (live.current) {
      try { live.current.sendText(t); } catch (e) { setErr((e as Error).message); }
      return;
    }
    const all = [...linesRef.current, { who: "you", text: t } as Line];
    setLines(all);
    if (!done) await ask(all);
  };

  const writeUp = async () => {
    await hangUp();
    const all = [...linesRef.current];
    if (now.heard) all.push({ who: "you", text: now.heard });
    if (!all.some((l) => l.who === "you")) { fb.endInterview(); return; }
    setStage("writing");
    try {
      const d = await send<FbDoc>("POST", "/api/feedback/interview/report", { turns: turnsOf(all), seconds: (Date.now() - began.current) / 1000 });
      fb.endInterview();
      void fb.openReport(d);
    } catch (e) {
      setStage("talk");
      setErr(`The report was not written: ${(e as Error).message}. Your answers are still here.`);
    }
  };

  const close = async () => {
    if (lines.some((l) => l.who === "you") && !window.confirm("Leave the interview? What you said so far is not kept.")) return;
    await hangUp();
    fb.endInterview();
    if (lines.length) toast("The interview was left. Nothing was kept.");
  };

  const at = topics.indexOf(topic);
  const talking = !!live.current && state !== null && state !== "closed" && state !== "error";
  const answered = lines.some((l) => l.who === "you");
  return (
    <div className="fb-layer" role="dialog" aria-modal="true" aria-label="Interview mode">
      <header className="fb-layer-head">
        <span className="fb-ic"><VoiceBars size={18} live={talking} /></span>
        <b>Interview mode</b>
        <span className="mute small">What you need from Graph Builder, in your own words</span>
        <span className="grow" />
        {stage === "talk" && points > 0 && <span className="small mute">{points} point{points === 1 ? "" : "s"} checked with you</span>}
        {stage === "talk" && <span className="mono small mute">{mmss(secs)}</span>}
        {stage === "talk" && <button className="btn primary sm" onClick={() => void writeUp()} disabled={!answered}>End and write it up</button>}
        <button className="btn ghost icon sm" onClick={() => void close()} title="Leave the interview" aria-label="Leave the interview"><X size={16} /></button>
      </header>

      {stage === "start" && (
        <div className="fb-start">
          <AiAvatar size={56} on />
          <h2>Tell us what you need</h2>
          <p className="mute">Talk freely about what you need, what works and what doesn’t. The agent asks a few questions to understand each point, then sums it up in a sentence or two so you can confirm or correct it. At the end it writes a report of the points you agreed on. You change anything you like before it is sent.</p>
          <ol className="fb-topics row-list" aria-label="How each point goes">
            {topics.map((t, i) => <li key={t}><span className="fb-num q">{i + 1}</span>{t}</li>)}
          </ol>
          <div className="row" style={{ gap: 8 }}>
            <button className="btn primary" onClick={() => void startVoice()}><VoiceBars size={16} /> Start talking</button>
            <button className="btn" onClick={() => void startText()}><Keyboard size={16} /> I’d rather type</button>
          </div>
          <p className="xs mute">Talking uses your microphone. The sound is not recorded: only the words are kept, and only when you end the interview.</p>
        </div>
      )}

      {stage === "talk" && (
        <div className="fb-talk">
          <ol className="fb-topics" aria-label="Where this point is">
            {topics.map((t, i) => (
              <li key={t} className={i === at ? "on" : i < at ? "done" : ""} aria-current={i === at ? "step" : undefined}>
                <span className="fb-num q">{i < at ? <Check size={12} /> : i + 1}</span>{t}
              </li>
            ))}
          </ol>
          <section className="fb-stage">
            <div className="fb-lines" ref={scroller}>
              {lines.map((l, i) => l.who === "agent"
                ? <p key={i} className={`fb-q${i === lines.length - 1 && !now.said ? " now" : ""}`}>{l.text}</p>
                : <p key={i} className="fb-a">{l.text}</p>)}
              {now.heard && <p className="fb-a live">{now.heard}</p>}
              {now.said && <p className="fb-q now">{now.said}</p>}
              {busy && <p className="thinking"><Spinner size={14} /> Thinking…</p>}
              {done && !busy && <p className="small mute">That’s everything. Press “End and write it up”, or add anything else first.</p>}
            </div>
            {err && <div className="note warn" role="alert">{err}</div>}
            <div className="fb-say">
              {how === "voice" && (
                <div className={`fb-voice ${state ?? "closed"}`} role="status">
                  <span className="fb-ic"><VoiceBars size={22} live={talking} /></span>
                  <span>{state ? STATE_WORDS[state] : "Not connected"}</span>
                  <span className="grow" />
                  {talking ? <button className="btn ghost sm" onClick={() => void startText()}><Keyboard size={14} /> Type instead</button>
                    : <button className="btn sm" onClick={() => void startVoice()}><VoiceBars size={14} /> Talk again</button>}
                </div>
              )}
              <div className={`composer fb-edge${busy || talking ? " live" : ""}`}>
                <textarea ref={input} rows={1} value={text} aria-label="Your answer" placeholder={how === "voice" ? "Or type an answer" : "Your answer"}
                  onChange={(e) => { setText(e.target.value); e.target.style.height = "auto"; e.target.style.height = Math.min(160, e.target.scrollHeight) + "px"; }}
                  onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); void answer(); } }} />
                {how === "text" && <button className="voice-btn" onClick={() => void startVoice()} title="Talk instead of typing" aria-label="Talk instead of typing"><VoiceBars size={16} /></button>}
                <button className="send" onClick={() => void answer()} disabled={!text.trim() || busy} title="Send your answer (Enter)" aria-label="Send your answer"><ArrowUp size={16} /></button>
              </div>
            </div>
          </section>
        </div>
      )}

      {stage === "writing" && (
        <div className="fb-start" role="status">
          <Spinner size={22} />
          <h2>Writing your report</h2>
          <p className="mute">Each separate point becomes its own line, in your words. You can change all of it before it is sent.</p>
        </div>
      )}
    </div>
  );
}
