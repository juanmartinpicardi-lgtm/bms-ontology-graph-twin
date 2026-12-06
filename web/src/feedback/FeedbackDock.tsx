// The agent dock while feedback mode is on: the same panel on the right, now taking notes. The person types or
// talks; each remark is kept as a note with the screen it was made on, and the agent asks one short follow-up for
// the reason. Nothing here answers questions about the building: leaving the mode brings the agent back.
// Voice is a Gemini Live call with the note-taker's instructions (api/feedback.py live, prompt feedback_mode): it
// keeps notes through two tools, keep_note and add_why, which run here.
import { useEffect, useRef, useState } from "react";
import { ArrowUp, Mic, Paperclip, X } from "lucide-react";
import { prefs, useApp } from "../state";
import { Spinner } from "../ui";
import { AiAvatar, VoiceBars } from "../shell/AiMark";
import { LiveSession, type LiveState } from "../dock/live";
import { snapshot } from "../dock/screen";
import { FileRow, KindBadge, PickFiles, ScreenCard } from "./parts";
import { useFeedback, type FbNote } from "./state";
import { CHIME_MS } from "./sound";

type Line = { t: "hello" } | { t: "agent" | "user"; text: string; voice?: boolean } | { t: "note"; id: string };
const HELLO = "Navigate the app and let’s just talk. I’ll capture the context automatically, ask a few clarifying questions and write a feedback report for you, so we make the most of your time.";
// What the agent is asked to say aloud as the call opens (the same words as the card, said to a person).
const WELCOME = "[start] The person has just turned feedback mode on. Welcome them aloud now, warmly, in these words or very close to them, with their first name after “Hey”: "
  + "“Hey, welcome to feedback mode. Navigate the app and let’s just talk. I’ll capture the context, ask a few clarifying questions and write the feedback report for you. Go ahead whenever you’re ready.” "
  + "Say only that, then wait for them to speak.";
const VOICE_WORDS: Record<LiveState, string> = { connecting: "connecting", listening: "listening", thinking: "noting", speaking: "speaking", closed: "ended", error: "stopped" };

function NoteCard({ note, n }: { note: FbNote; n: number }) {
  const fb = useFeedback();
  return (
    <div className="fb-note">
      <ScreenCard screen={note.screen} pin={note.pin} n={n} />
      <div className="col" style={{ gap: 4, minWidth: 0 }}>
        <div className="row" style={{ gap: 6 }}>
          <KindBadge kind={note.kind} onChange={(k) => void fb.setKind(note.id, k)} />
          <span className="xs mute ellipsis grow">{note.place}{note.pin ? ` · ${note.pin.label}` : ""}</span>
          <button className="btn ghost icon sm" onClick={() => void fb.dropNote(note.id)} title="Remove this note" aria-label={`Remove note ${n}`}><X size={13} /></button>
        </div>
        <div>{note.text}</div>
        {note.why && <div className="small mute">Why: {note.why}</div>}
      </div>
    </div>
  );
}

/** The dock's place in the shell while feedback mode is on (Shell.tsx swaps it for the agent's, which stops any
 *  agent voice call: the agent does not listen in while the person gives feedback). */
export function FeedbackDock() {
  const fb = useFeedback();
  const { screen, toast, dockOpen: open, setDockOpen } = useApp();
  const width = Number(prefs.get("pm.dock-w", "")) || null;
  const onHide = () => setDockOpen(false);
  const [lines, setLines] = useState<Line[]>(() => [{ t: "hello" }, ...(fb.doc?.items ?? []).map((i) => ({ t: "note", id: i.id }) as Line)]);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [awaiting, setAwaiting] = useState<string | null>(null);   // the note whose follow-up waits for an answer
  const [voice, setVoice] = useState<{ state: LiveState; why?: string } | null>(null);
  const [now, setNow] = useState({ heard: "", said: "" });
  const live = useRef<LiveSession | null>(null);
  const said = useRef(false);  // this voice turn's words are already in the list (a note was kept mid-turn)
  const greeting = useRef(false); // the agent is saying the welcome: its words are the hello card's, so no second line
  const scroller = useRef<HTMLDivElement>(null);
  const input = useRef<HTMLTextAreaElement>(null);
  const docRef = useRef(fb.doc);
  docRef.current = fb.doc;
  const screenRef = useRef(screen);
  screenRef.current = screen;
  const put = (...l: Line[]) => setLines((x) => [...x, ...l]);

  useEffect(() => { scroller.current?.scrollTo({ top: scroller.current.scrollHeight, behavior: "smooth" }); }, [lines, now, busy]);
  useEffect(() => { if (open) setTimeout(() => input.current?.focus(), 50); }, [open]);
  useEffect(() => { if (fb.pin) input.current?.focus(); }, [fb.pin]);
  useEffect(() => () => { void live.current?.stop(); fb.setLevel(0); }, []); // eslint-disable-line react-hooks/exhaustive-deps

  const submit = async () => {
    const t = text.trim();
    if (!t || busy) return;
    setText("");
    if (input.current) input.current.style.height = "auto";
    put({ t: "user", text: t });
    setBusy(true);
    try {
      if (awaiting) {
        const n = (docRef.current?.items.findIndex((i) => i.id === awaiting) ?? -1) + 1;
        await fb.setWhy(awaiting, t);
        setAwaiting(null);
        put({ t: "agent", text: n ? `Got it. That’s with note ${n}.` : "Got it." });
      } else {
        const r = await fb.addNote(t);
        put({ t: "note", id: r.note.id });
        if (r.note.follow_up) { put({ t: "agent", text: r.note.follow_up }); setAwaiting(r.note.id); }
        else put({ t: "agent", text: "Noted." });
      }
    } catch (e) {
      put({ t: "agent", text: `That wasn’t kept: ${(e as Error).message}` });
    } finally {
      setBusy(false);
    }
  };

  const stopVoice = async () => {
    const s = live.current;
    live.current = null;
    await s?.stop();
    setVoice(null);
    setNow({ heard: "", said: "" });
    fb.setLevel(0);
  };
  const startVoice = async (welcome = false) => {
    if (live.current) return;
    const t0 = performance.now();
    const s = new LiveSession("call", null, () => ({ feedback_mode: true, ...fb.capture() }), {
      state: (st, why) => {
        if (live.current !== s) return;
        setVoice({ state: st, why });
        fb.setLevel(st === "speaking" ? 0.45 : st === "listening" ? 0.25 : 0.12);
        if (st === "closed" || st === "error") { live.current = null; fb.setLevel(0); }
      },
      heard: (t) => { setNow((n) => ({ ...n, heard: t })); fb.setLevel(1); },
      said: (t) => { if (!greeting.current) setNow((n) => ({ ...n, said: t })); },
      turn: (t) => {
        const l: Line[] = [];
        const hi = greeting.current && !t.heard && !t.tools.length;
        greeting.current = false;
        if (t.heard && !said.current) l.push({ t: "user", text: t.heard, voice: true });
        if (t.said && !hi) l.push({ t: "agent", text: t.said });
        said.current = false;
        put(...l);
        setNow({ heard: "", said: "" });
      },
      tool: async (name, args, turn) => {
        try {
          if (name === "keep_note") {
            if (turn.heard && !said.current) { put({ t: "user", text: turn.heard, voice: true }); said.current = true; }
            const r = await fb.addNote(String(args.text ?? turn.heard), { via: "voice", kind: String(args.kind ?? "Note") });
            put({ t: "note", id: r.note.id });
            return { result: { ok: true, note: r.n, kept_with_screen: r.note.place } };
          }
          if (name === "add_why") {
            const items = docRef.current?.items ?? [];
            const it = items[Number(args.note) - 1] ?? items.at(-1);
            if (!it) return { result: { error: "no note to add it to" } };
            await fb.setWhy(it.id, String(args.why ?? turn.heard));
            return { result: { ok: true } };
          }
          return { result: { error: "in feedback mode the only tools are keep_note and add_why" } };
        } catch (e) {
          return { result: { error: (e as Error).message } };
        }
      },
    }, () => snapshot(screenRef.current));
    s.configPath = "/api/feedback/live?kind=mode";
    live.current = s;
    setVoice({ state: "connecting" });
    setAwaiting(null);
    try {
      await s.start();
      if (welcome) { // after the chime, never over it
        await new Promise((r) => setTimeout(r, Math.max(0, CHIME_MS - (performance.now() - t0))));
        if (live.current !== s) return;
        greeting.current = true;
        s.cue(WELCOME);
      }
    } catch (e) {
      live.current = null;
      setVoice(null);
      fb.setLevel(0);
      toast(`Voice isn’t available right now (${(e as Error).message}). Type your notes instead.`);
    }
  };
  // the mode was just turned on: the call starts by itself and the agent says the welcome
  useEffect(() => {
    if (!fb.hello) return;
    const t = setTimeout(() => { fb.helloDone(); void startVoice(true); }, 0); // once, also when React mounts twice in dev
    return () => clearTimeout(t);
  }, [fb.hello]); // eslint-disable-line react-hooks/exhaustive-deps

  const items = fb.doc?.items ?? [];
  const byId = new Map(items.map((i, k) => [i.id, { note: i, n: k + 1 }]));
  const on = voice && voice.state !== "closed" && voice.state !== "error";
  const chips = [screen.project && fb.capture().project_name, screen.title, screen.setup_step?.label, screen.document?.label, screen.floor?.label, screen.focus?.label].filter(Boolean) as string[];
  if (!open) {
    return (
      <button className={`dock-fab${on ? " live" : ""}`} onClick={() => setDockOpen(true)} title="Open your feedback notes (⌘J)" aria-label="Open your feedback notes">
        {on ? <VoiceBars size={22} live /> : <AiAvatar size={44} on busy={busy} dot={false} />}
      </button>
    );
  }
  return (
    <aside className="dock fb-dock" aria-label="Agent, taking feedback" style={width ? { width } : undefined}>
      <div className="dock-head">
        <AiAvatar size={34} on busy={busy} />
        <div className="grow">
          <div className="dock-title">Agent · taking feedback</div>
          <div className="dock-sub ellipsis">Each note is kept with its screen</div>
        </div>
        <button className="btn sm" onClick={fb.finish} title="Leave feedback mode and see your report">Finish</button>
        <button className="btn ghost icon sm" onClick={onHide} title="Hide (⌘J). Feedback mode stays on." aria-label="Hide (⌘J)"><X size={15} /></button>
      </div>

      <div className="dock-body" ref={scroller}>
        {lines.map((l, i) => l.t === "note" ? (byId.has(l.id) ? <NoteCard key={l.id} {...byId.get(l.id)!} /> : null)
          : l.t === "hello" ? <div key={i} className="fb-hello"><b>Hey, welcome to feedback mode.</b><span>{HELLO}</span></div>
          : l.t === "user" ? <div key={i} className="turn user"><div className="bubble">{l.voice && <Mic size={12} style={{ marginRight: 5, verticalAlign: -1 }} />}{l.text}</div></div>
          : <div key={i} className="turn agent"><div className="md">{l.text}</div></div>)}
        {now.heard && !said.current && <div className="turn user"><div className="bubble"><Mic size={12} style={{ marginRight: 5, verticalAlign: -1 }} />{now.heard}</div></div>}
        {now.said && <div className="turn agent"><div className="md">{now.said}</div></div>}
        {busy && <div className="thinking"><Spinner size={14} /> Noting…</div>}
        {!!fb.doc?.files.length && (
          <div className="col" style={{ gap: 6 }}>
            <span className="panel-title">Files with this feedback</span>
            {fb.doc.files.map((f) => <FileRow key={f.id} f={f} />)}
          </div>
        )}
      </div>

      <div className="dock-compose">
        {on && <div className={`voice-glow fb ${voice!.state}`} aria-hidden="true"><i /><i /><i /><i /></div>}
        <div className="dock-chips" title="The screen your next note is kept with">
          {chips.map((c, i) => <span key={i} className="dchip">{c}</span>)}
          {fb.pin && (
            <span className="dchip fb">Pinned to {fb.pin.label}
              <button className="fb-chip-x" onClick={() => fb.setPin(null)} title="Unpin" aria-label="Unpin"><X size={11} /></button>
            </span>
          )}
        </div>
        {awaiting && (
          <div className="row xs mute" style={{ gap: 8 }}>
            <span className="grow">Your answer goes with the note as its reason.</span>
            <button className="link" onClick={() => setAwaiting(null)}>Skip, this is a new note</button>
          </div>
        )}
        <div className={`composer fb-edge${busy || on ? " live" : ""}`}>
          <textarea ref={input} rows={1} value={text} aria-label={awaiting ? "Your answer" : "Your note"}
            placeholder={awaiting ? "Your answer, or skip it" : fb.pin ? `What about “${fb.pin.label}”?` : "Say what you see on this screen…"}
            onChange={(e) => { setText(e.target.value); e.target.style.height = "auto"; e.target.style.height = Math.min(160, e.target.scrollHeight) + "px"; }}
            onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); void submit(); } }} />
          <PickFiles className="voice-btn" label="Attach a file to this feedback" onFiles={(f) => void fb.addFiles(f)}><Paperclip size={15} /></PickFiles>
          <button className={`voice-btn${on ? ` on ${voice!.state}` : ""}`} onClick={() => (on ? void stopVoice() : void startVoice())}
            title={on ? "Stop talking" : "Talk instead of typing"} aria-label={on ? "Stop talking" : "Talk instead of typing"}><VoiceBars size={16} live={!!on} /></button>
          <button className="send" onClick={() => void submit()} disabled={!text.trim() || busy} title="Keep this note (Enter)" aria-label="Keep this note"><ArrowUp size={16} /></button>
        </div>
        {voice && (
          <div className={`voice-bar ${voice.state}`}>
            <i className="dot" />
            Talking · {VOICE_WORDS[voice.state]}{voice.state === "error" && voice.why ? `: ${voice.why}` : ""}
            <span className="grow" />
            <button className="btn ghost sm" onClick={() => void stopVoice()}>Stop talking</button>
          </div>
        )}
        <div className="row xs mute" style={{ gap: 6 }}>
          <span>{items.length} {items.length === 1 ? "note" : "notes"}{fb.doc?.files.length ? ` · ${fb.doc.files.length} ${fb.doc.files.length === 1 ? "file" : "files"}` : ""}</span>
          <span className="grow" />
          <span><span className="kbd">Alt</span> + click pins a note · drop a file anywhere</span>
        </div>
      </div>
    </aside>
  );
}
