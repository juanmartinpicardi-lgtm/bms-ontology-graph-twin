// Voice for the dock (D4, spec-agent §5 and A5): the browser talks to Gemini Live (gemini-3.8-live on Vertex AI)
// directly over a WebSocket, with a short-lived token the API mints (GET /api/agent/live). Audio never passes
// through our server and is never stored; transcripts go to the conversation.
//
//   call mode   hands-free: the microphone stays open, Live hears the end of speech itself, you can interrupt it
//   push mode   push-to-talk: hold the button (or Space) while you speak; release ends the turn
//
// Fast UI commands are the voice model's function calls, run here (actions.ts); proposals and lookups go to the API
// (/api/agent/tool); anything that needs reasoning is ask_expert -> Claude Opus 5.5 through /api/agent/ask.
// `latency_ms` on each turn: from the end of speech to the first screen change (A5 asks for under 2 s).
//
// What the person sees reaches the model before each turn as a `[screen]` note: a realtimeInput text sent when they
// start to speak (call mode: the first loud frame after a pause; push mode: the press; typed: before the words). The
// model is told never to answer a note. A mid-call clientContent would close the session, so notes are realtime text.
//
// Long calls: Live ends a connection after some minutes (goAway) and its context grows with the audio. The session
// asks for context compression and for resumption handles; on goAway it reconnects with a fresh token and the
// latest handle, so the call goes on with the microphone open and the conversation kept.
import { get, send } from "../api/client";

export type LiveMode = "call" | "push";
export type LiveState = "connecting" | "listening" | "thinking" | "speaking" | "closed" | "error";
type Endpoint = { region: string; url: string; model: string };
type Config = { model: string; label: string; endpoints: Endpoint[]; token: string; expires_at: number; token_kind: string; system: string; prompt: string; tools: any[]; voice?: string; language?: string; price: { in_per_m: number; out_per_m: number } };
/** What was said, without anything from a code fence on (the model sometimes reads tool JSON out). */
const spoken = (t: string) => t.split("```")[0].trim();

export type LiveTurn = { heard: string; said: string; tools: { name: string; args: any; ok: boolean; ms: number; ask?: boolean; waits?: boolean; error?: string }[]; latency_ms?: number; ended_at?: number };

export type LiveHandlers = {
  state: (s: LiveState, why?: string) => void;
  heard: (text: string) => void;        // the person's words so far in this turn
  said: (text: string) => void;         // the agent's words so far in this turn
  turn: (t: LiveTurn) => void;          // a finished turn
  tool: (name: string, args: any, turn: LiveTurn) => Promise<{ result: any; screenAt?: number }>;
};

const SCREEN = new Set(["navigate", "show_floor", "select", "highlight", "focus", "set_view", "simulate", "fill_form", "open_document", "open_source",
  "press", "grid", "scroll", "review", "set_class", "export_output", "example_project", "setup_step", "use_document"]);
const ONSET_GAP_MS = 700; // a loud frame after this much quiet starts a new turn (call mode): the [screen] note goes then
const IN_RATE = 16000;
const OUT_RATE = 24000;
const CHUNK_MS = 40;
const VOICE_RMS = 0.012; // above this a mic frame counts as speech (for the end-of-speech time)

const WORKLET = `class PmCap extends AudioWorkletProcessor {
  process(inputs) { const ch = inputs[0] && inputs[0][0]; if (ch) this.port.postMessage(ch.slice(0)); return true; }
}
registerProcessor("pm-cap", PmCap);`;

function b64(bytes: Uint8Array): string {
  let s = "";
  for (let i = 0; i < bytes.length; i += 0x8000) s += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
  return btoa(s);
}

function unb64(s: string): Uint8Array {
  const bin = atob(s);
  const out = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i);
  return out;
}

/** Float samples at `from` Hz -> 16-bit PCM at 16 kHz. */
function toPcm16(f: Float32Array, from: number): Int16Array {
  const ratio = from / IN_RATE;
  const n = Math.floor(f.length / ratio);
  const out = new Int16Array(n);
  for (let i = 0; i < n; i++) {
    const x = Math.max(-1, Math.min(1, f[Math.floor(i * ratio)]));
    out[i] = x < 0 ? x * 0x8000 : x * 0x7fff;
  }
  return out;
}

function rms(f: Float32Array | Int16Array): number {
  let s = 0;
  const k = f instanceof Int16Array ? 1 / 0x8000 : 1;
  for (let i = 0; i < f.length; i++) s += (f[i] * k) ** 2;
  return Math.sqrt(s / Math.max(1, f.length));
}

export class LiveSession {
  mode: LiveMode;
  region = "";
  cfg: Config | null = null;
  private ws: WebSocket | null = null;
  private h: LiveHandlers;
  private project: string | null;
  private context: () => unknown;
  private screenNote: (() => unknown) | null = null;
  private lastNote = "";
  private resumeHandle = "";
  private ep: Endpoint | null = null;
  reconnects = 0;
  private mic: { ctx: AudioContext; stream: MediaStream; node: AudioWorkletNode } | null = null;
  private out: AudioContext | null = null;
  private playAt = 0;
  private sources: AudioBufferSourceNode[] = [];
  private buf: Int16Array[] = [];
  private bufLen = 0;
  private talking = false; // push mode: between activityStart and activityEnd
  private lastVoice = 0;   // performance.now() of the last frame with speech
  private turnNow: LiveTurn = { heard: "", said: "", tools: [] };
  turns: LiveTurn[] = [];
  private usage = { input: 0, output: 0 };
  private started = 0;
  private speechEnd = 0;   // the end of speech this turn's latency counts from
  private closed = false;
  testMode = false;        // the harness feeds audio or text instead of the microphone
  /** Where the session's token, instructions and tools come from. Default: the agent's (/api/agent/live). Another
   *  voice (the tribal knowledge interviewer, api/tribal.py) sets its own before start(). */
  configPath: string | null = null;
  private configUrl() {
    return this.configPath ?? `/api/agent/live${this.project ? `?project=${encodeURIComponent(this.project)}` : ""}`;
  }

  constructor(mode: LiveMode, project: string | null, context: () => unknown, h: LiveHandlers, screenNote?: () => unknown) {
    this.mode = mode;
    this.project = project;
    this.context = context;
    this.h = h;
    this.screenNote = screenNote ?? null;
  }

  /** Send what is on screen as a [screen] note, when it changed since the last one. Never answered by the model. */
  noteScreen(force = false) {
    if (!this.screenNote || this.closed || !this.ws) return;
    let snap: string;
    try {
      snap = JSON.stringify(this.screenNote());
    } catch {
      return;
    }
    if (!force && snap === this.lastNote) return;
    this.lastNote = snap;
    this.notes++;
    this.sendJson({ realtimeInput: { text: `[screen] ${snap}` } });
  }
  notes = 0;

  async start(opts: { mic?: boolean } = {}) {
    this.h.state("connecting");
    this.started = performance.now();
    this.cfg = await get<Config>(this.configUrl());
    let lastErr = "";
    for (const ep of this.cfg.endpoints) {
      try {
        await this.connect(ep);
        this.region = ep.region;
        this.ep = ep;
        break;
      } catch (e) {
        lastErr = `${ep.region}: ${(e as Error).message}`;
      }
    }
    if (!this.ws) throw new Error(`Gemini Live did not answer (${lastErr})`);
    if (opts.mic !== false) await this.startMic();
    this.h.state("listening");
  }

  private connect(ep: Endpoint): Promise<void> {
    return new Promise((resolve, reject) => {
      const ws = new WebSocket(`${ep.url}?access_token=${encodeURIComponent(this.cfg!.token)}`);
      const timer = setTimeout(() => { ws.close(); reject(new Error("no answer in 8 s")); }, 8000);
      ws.onopen = () => {
        const vad = this.mode === "push"
          ? { automaticActivityDetection: { disabled: true } }
          : { automaticActivityDetection: { silenceDurationMs: 300, endOfSpeechSensitivity: "END_SENSITIVITY_HIGH" } };
        ws.send(JSON.stringify({ setup: {
          model: ep.model,
          // one voice, always (ai/models.py LIVE_VOICE): without it Live picks one and it changed between sessions
          generationConfig: { responseModalities: ["AUDIO"], speechConfig: {
            voiceConfig: { prebuiltVoiceConfig: { voiceName: this.cfg!.voice ?? "Charon" } },
            ...(this.cfg!.language ? { languageCode: this.cfg!.language } : {}) } },
          systemInstruction: { parts: [{ text: `${this.cfg!.system}\n\n# Context now\n${JSON.stringify(this.context())}` }] },
          ...(this.cfg!.tools?.length ? { tools: [{ functionDeclarations: this.cfg!.tools }] } : {}),
          inputAudioTranscription: {},
          outputAudioTranscription: {},
          realtimeInputConfig: vad,
          // a long hands-free call: older turns are compressed instead of the session filling up, and the server sends
          // handles to resume the same conversation on a new connection
          contextWindowCompression: { slidingWindow: {} },
          sessionResumption: this.resumeHandle ? { handle: this.resumeHandle } : {},
        } }));
      };
      ws.onmessage = async (e) => {
        const text = typeof e.data === "string" ? e.data : await (e.data as Blob).text();
        const m = JSON.parse(text);
        if (m.setupComplete) {
          clearTimeout(timer);
          this.ws = ws;
          ws.onmessage = (ev) => this.onMessage(ev);
          ws.onclose = (ev) => this.onClose(ev);
          resolve();
        }
      };
      ws.onerror = () => { clearTimeout(timer); reject(new Error("connection failed")); };
      ws.onclose = (ev) => { clearTimeout(timer); reject(new Error(ev.reason || `closed (${ev.code})`)); };
    });
  }

  private async onMessage(ev: MessageEvent) {
    const text = typeof ev.data === "string" ? ev.data : await (ev.data as Blob).text();
    const m = JSON.parse(text);
    if (m.sessionResumptionUpdate?.newHandle && m.sessionResumptionUpdate.resumable !== false) this.resumeHandle = m.sessionResumptionUpdate.newHandle;
    if (m.goAway) { this.resume(); return; }
    if (m.usageMetadata) {
      this.usage.input = Math.max(this.usage.input, m.usageMetadata.promptTokenCount ?? 0);
      this.usage.output = Math.max(this.usage.output, m.usageMetadata.responseTokenCount ?? 0);
    }
    if (m.toolCall?.functionCalls) {
      this.h.state("thinking");
      clearTimeout(this.finishTimer);
      this.finishTimer = 0;
      if (!this.speechEnd) this.speechEnd = this.endOfSpeech();
      const turn = this.turnNow, end = this.speechEnd; // the turn may not close while its tools run (finish waits)
      this.inflight++;
      const replies = [];
      for (const fc of m.toolCall.functionCalls) {
        const t0 = performance.now();
        const key = fc.name + JSON.stringify(fc.args ?? {});
        const same = turn.tools.find((x) => x.ok && x.name + JSON.stringify(x.args) === key);
        if (same && SCREEN.has(fc.name)) { // the model repeats a screen call: done already, no second change
          replies.push({ id: fc.id, name: fc.name, response: { output: { ok: true, already_done: true } } });
          continue;
        }
        let result: any;
        let screenAt: number | undefined;
        try {
          ({ result, screenAt } = await this.h.tool(fc.name, fc.args ?? {}, turn));
        } catch (e) {
          result = { error: (e as Error).message };
        }
        const ok = !(result && typeof result === "object" && "error" in result);
        turn.tools.push({ name: fc.name, args: fc.args ?? {}, ok, ms: Math.round(performance.now() - t0),
          ...(result?.ask ? { ask: true } : {}), ...(result?.needs_confirm ? { waits: true } : {}),
          ...(result?.error ? { error: String(result.error).slice(0, 200) } : {}) });
        if (screenAt && turn.latency_ms === undefined && end) turn.latency_ms = Math.round(screenAt - end);
        replies.push({ id: fc.id, name: fc.name, response: { output: result } });
      }
      this.inflight--;
      if (!this.closed) this.sendJson({ toolResponse: { functionResponses: replies } });
      this.saidSinceTools = false;
      if (this.finishWanted && !this.inflight) { // the model finished its turn while the tools ran
        this.finishWanted = false;
        clearTimeout(this.finishTimer);
        this.finishTimer = window.setTimeout(() => this.finish(), 3000);
      }
    }
    const sc = m.serverContent;
    if (!sc) return;
    if (sc.inputTranscription?.text) {
      if (this.finishTimer && this.answered()) this.finish(); // the person speaks again: the last turn is over
      this.turnNow.heard += sc.inputTranscription.text;
      this.h.heard(this.turnNow.heard.trim());
    }
    if (sc.outputTranscription?.text) {
      clearTimeout(this.finishTimer);
      this.finishTimer = 0;
      this.saidSinceTools = true;
      this.turnNow.said += sc.outputTranscription.text;
      this.h.said(spoken(this.turnNow.said));
    }
    if (sc.interrupted) this.stopPlayback();
    for (const p of sc.modelTurn?.parts ?? []) {
      if (p.inlineData?.data) {
        this.h.state("speaking");
        this.play(unb64(p.inlineData.data));
      }
    }
    if (sc.turnComplete) {
      const t = this.turnNow;
      if (!t.heard && !t.said && !t.tools.length) return;
      // a turn that ends with tool replies sent and nothing said since is not the end: the answer comes next
      // (or not: after 3 s it is over)
      // and a turn that only heard words (Live closes the input turn before it answers) is not over either
      if ((t.tools.length && !this.saidSinceTools) || (!t.said && !t.tools.length)) {
        clearTimeout(this.finishTimer);
        this.finishTimer = window.setTimeout(() => this.finish(), t.tools.length ? 3000 : 8000);
        return;
      }
      this.finish();
    }
  }

  private saidSinceTools = true;
  private answered() { return !!(this.turnNow.said || this.turnNow.tools.length); }
  private finishTimer = 0;

  private inflight = 0;
  private finishWanted = false;

  private finish() {
    clearTimeout(this.finishTimer);
    this.finishTimer = 0;
    if (this.inflight) { // tools still running: this turn closes after them
      this.finishWanted = true;
      return;
    }
    {
      const t = this.turnNow;
      if (!t.heard && !t.said && !t.tools.length) return;
      t.ended_at = performance.now();
      t.heard = t.heard.trim();
      t.said = spoken(t.said);
      this.turns.push(t);
      this.h.turn(t);
      this.turnNow = { heard: "", said: "", tools: [] };
      this.speechEnd = 0;
      this.h.state(this.closed ? "closed" : "listening");
    }
  }

  /** When this turn's speech ended (performance.now()), 0 when not known yet. */
  speechEndedAt(): number {
    return this.speechEnd || this.lastVoice;
  }

  private endOfSpeech(): number {
    return this.mode === "push" && this.speechEnd ? this.speechEnd : this.lastVoice || performance.now();
  }

  /** Live is about to end this connection (goAway) or dropped it: the same call on a new one, with a fresh token. */
  private async resume() {
    if (this.closed || this.resuming || !this.resumeHandle) return;
    this.resuming = true;
    const old = this.ws;
    try {
      this.cfg = { ...this.cfg!, ...(await get<Config>(this.configUrl())) };
      this.ws = null;
      await this.connect(this.ep ?? this.cfg.endpoints[0]);
      this.reconnects++;
      if (old) { old.onclose = null; old.close(1000, "resumed"); }
      this.lastNote = "";
    } catch (e) {
      this.ws = old;
      this.h.state("error", `the call could not continue: ${(e as Error).message}`);
    } finally {
      this.resuming = false;
    }
  }
  private resuming = false;

  private onClose(ev: CloseEvent) {
    if (this.closed || this.resuming) return;
    if (ev.code !== 1000 && this.resumeHandle && this.mode === "call") { this.resume(); return; }
    this.closed = true;
    this.stopMic();
    this.h.state(ev.code === 1000 ? "closed" : "error", ev.reason || (ev.code !== 1000 ? `closed (${ev.code})` : undefined));
    this.log(ev.code === 1000 ? null : ev.reason || `closed ${ev.code}`);
  }

  private sendJson(o: unknown) {
    if (this.ws?.readyState === WebSocket.OPEN) this.ws.send(JSON.stringify(o));
  }

  private sendPcm(pcm: Int16Array) {
    this.sendJson({ realtimeInput: { audio: { data: b64(new Uint8Array(pcm.buffer, pcm.byteOffset, pcm.byteLength)), mimeType: `audio/pcm;rate=${IN_RATE}` } } });
  }

  // microphone ---------------------------------------------------------------------------------------------------

  private async startMic() {
    const stream = await navigator.mediaDevices.getUserMedia({ audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true, autoGainControl: true } });
    const ctx = new AudioContext({ sampleRate: IN_RATE });
    await ctx.audioWorklet.addModule(URL.createObjectURL(new Blob([WORKLET], { type: "text/javascript" })));
    const node = new AudioWorkletNode(ctx, "pm-cap");
    ctx.createMediaStreamSource(stream).connect(node);
    node.port.onmessage = (e) => this.onFrame(e.data as Float32Array, ctx.sampleRate);
    this.mic = { ctx, stream, node };
  }

  private onFrame(f: Float32Array, rate: number) {
    if (this.mode === "push" && !this.talking) return;
    const pcm = toPcm16(f, rate);
    if (rms(pcm) > VOICE_RMS) this.voiced();
    this.buf.push(pcm);
    this.bufLen += pcm.length;
    if (this.bufLen >= (IN_RATE * CHUNK_MS) / 1000) this.flush();
  }

  /** A loud frame: the start of a turn after a pause sends the screen as it is now, then the speech follows. */
  private voiced() {
    const now = performance.now();
    if (this.mode === "call" && now - this.lastVoice > ONSET_GAP_MS) this.noteScreen();
    this.lastVoice = now;
  }

  private flush() {
    if (!this.bufLen) return;
    const all = new Int16Array(this.bufLen);
    let o = 0;
    for (const b of this.buf) { all.set(b, o); o += b.length; }
    this.buf = [];
    this.bufLen = 0;
    this.sendPcm(all);
  }

  private stopMic() {
    this.mic?.stream.getTracks().forEach((t) => t.stop());
    this.mic?.ctx.close().catch(() => {});
    this.mic = null;
  }

  /** Push-to-talk: press. */
  pushStart() {
    if (this.mode !== "push" || this.talking) return;
    this.stopPlayback();
    this.talking = true;
    this.speechEnd = 0;
    this.sendJson({ realtimeInput: { activityStart: {} } });
    this.noteScreen();
    this.h.state("listening");
  }

  /** Push-to-talk: release. The end of speech is now. */
  pushEnd() {
    if (this.mode !== "push" || !this.talking) return;
    this.flush();
    this.talking = false;
    this.speechEnd = performance.now();
    this.sendJson({ realtimeInput: { activityEnd: {} } });
    this.h.state("thinking");
  }

  // playback -----------------------------------------------------------------------------------------------------

  private play(bytes: Uint8Array) {
    try {
      this.out ??= new AudioContext({ sampleRate: OUT_RATE });
      const pcm = new Int16Array(bytes.buffer, bytes.byteOffset, Math.floor(bytes.byteLength / 2));
      const b = this.out.createBuffer(1, pcm.length, OUT_RATE);
      const ch = b.getChannelData(0);
      for (let i = 0; i < pcm.length; i++) ch[i] = pcm[i] / 0x8000;
      const src = this.out.createBufferSource();
      src.buffer = b;
      src.connect(this.out.destination);
      this.playAt = Math.max(this.playAt, this.out.currentTime + 0.02);
      src.start(this.playAt);
      this.playAt += b.duration;
      this.sources.push(src);
      src.onended = () => { this.sources = this.sources.filter((s) => s !== src); };
    } catch {
      /* no audio output (a headless test): the transcript still shows */
    }
  }

  private stopPlayback() {
    this.sources.forEach((s) => { try { s.stop(); } catch { /* already done */ } });
    this.sources = [];
    this.playAt = 0;
  }

  // tests and typing -----------------------------------------------------------------------------------------------

  /** Feed recorded speech (16-bit PCM at 16 kHz) as if spoken, in real time, then silence so Live hears the end.
   *  Returns when the audio is sent; the end of speech is when the last loud chunk went out. */
  async feed(pcm: Int16Array, trailingSilenceMs = 1500) {
    if (this.closed || !this.ws) throw new Error("the voice session has ended");
    const step = (IN_RATE * CHUNK_MS) / 1000;
    if (this.mode === "push") this.pushStart();
    for (let i = 0; i < pcm.length; i += step) {
      const c = pcm.subarray(i, i + step);
      if (rms(c) > VOICE_RMS) this.voiced();
      this.sendPcm(c);
      await new Promise((r) => setTimeout(r, CHUNK_MS));
    }
    if (this.mode === "push") { this.pushEnd(); return; }
    const silence = new Int16Array(step);
    for (let t = 0; t < trailingSilenceMs && !this.closed; t += CHUNK_MS) {
      this.sendPcm(silence);
      await new Promise((r) => setTimeout(r, CHUNK_MS));
    }
  }

  /** Typed words into the same session (the Live API's text input). The end of speech is now. */
  sendText(text: string) {
    if (this.closed || !this.ws) throw new Error("the voice session has ended");
    if (this.finishTimer && this.answered()) this.finish();
    this.noteScreen();
    this.lastVoice = performance.now();
    this.speechEnd = this.lastVoice;
    this.turnNow.heard = text;
    this.h.heard(text);
    this.sendJson({ realtimeInput: { text } });
  }

  /** A cue to the model that is not the person speaking (the interviewer's "begin"): it answers, nothing is shown
   *  as heard. */
  cue(text: string) {
    if (this.closed || !this.ws) return;
    this.sendJson({ realtimeInput: { text } });
  }

  /** What the person sees now, for a tool result (a mid-call clientContent closes gemini-3.8-live sessions). */
  screenNow(): unknown {
    return this.context();
  }

  async stop() {
    if (this.closed) return;
    this.closed = true;
    this.stopMic();
    this.stopPlayback();
    this.ws?.close(1000, "done");
    this.h.state("closed");
    await this.log(null);
  }

  private logged = false;
  private async log(error: string | null) {
    if (this.logged) return;
    this.logged = true;
    try {
      await send("POST", "/api/agent/live/log", {
        project: this.project ?? "", region: this.region, mode: this.mode,
        seconds: (performance.now() - this.started) / 1000, input_tokens: this.usage.input, output_tokens: this.usage.output,
        turns: this.turns, error, prompt: this.cfg?.prompt ?? "", screen_notes: this.notes, reconnects: this.reconnects,
      });
    } catch {
      /* the log is best effort; the session already ended */
    }
  }
}
