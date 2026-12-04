// The welcome sound: one soft chord that opens and fades, made here with Web Audio (no file to load, nothing copied
// from anyone's start-up sound). An open major chord with a ninth on top, each note a pure tone with a quieter twin
// a few cents off so it shimmers, through a filter that opens as it swells, with a faint echo. About three seconds,
// quiet on purpose (peak near a fifth of full scale).
//
// Browsers only let a page make sound after the person has touched it. When the tour opens right after a click
// (signing in, "What's new" in the menu) it plays at once; on a fresh page load it waits for the first click or key
// inside the page and plays then, once.
import { prefs } from "../state";

const KEY = "pm.welcome.sound";
export const soundOn = () => prefs.get(KEY, "1") === "1";
export const setSoundOn = (on: boolean) => prefs.set(KEY, on ? "1" : "0");

const NOTES = [110, 164.81, 220, 277.18, 329.63, 493.88]; // A2 E3 A3 C#4 E4 B4
let ctx: AudioContext | null = null;
let pending: (() => void) | null = null;

function play(ac: AudioContext) {
  const t0 = ac.currentTime + 0.03, len = 3.4;
  const master = ac.createGain(), filter = ac.createBiquadFilter(), echo = ac.createDelay(1), back = ac.createGain();
  master.gain.setValueAtTime(0.0001, t0);
  master.gain.exponentialRampToValueAtTime(0.2, t0 + 0.7);
  master.gain.exponentialRampToValueAtTime(0.0001, t0 + len);
  filter.type = "lowpass";
  filter.Q.value = 0.4;
  filter.frequency.setValueAtTime(500, t0);
  filter.frequency.exponentialRampToValueAtTime(3200, t0 + 1.1);
  filter.frequency.exponentialRampToValueAtTime(900, t0 + len);
  echo.delayTime.value = 0.27;
  back.gain.value = 0.22;
  filter.connect(master);
  master.connect(ac.destination);
  master.connect(echo); echo.connect(back); back.connect(echo); back.connect(ac.destination);
  NOTES.forEach((hz, i) => {
    const start = t0 + i * 0.045, level = (i < 3 ? 0.2 : 0.13) / (1 + i * 0.12);
    for (const [cents, vol] of [[0, 1], [7, 0.45]] as const) {
      const o = ac.createOscillator(), g = ac.createGain();
      o.type = "sine";
      o.frequency.value = hz;
      o.detune.value = cents;
      g.gain.setValueAtTime(0.0001, start);
      g.gain.exponentialRampToValueAtTime(level * vol, start + 0.5);
      g.gain.exponentialRampToValueAtTime(0.0001, start + len - 0.2);
      o.connect(g); g.connect(filter);
      o.start(start); o.stop(start + len);
    }
  });
}

function unwait() {
  if (!pending) return;
  window.removeEventListener("pointerdown", pending, true);
  window.removeEventListener("keydown", pending, true);
  pending = null;
}

/** Play the welcome sound once: now if the browser allows it, else on the person's first click or key. */
export function welcomeSound() {
  if (!soundOn()) return;
  const AC: typeof AudioContext | undefined = window.AudioContext ?? (window as any).webkitAudioContext;
  if (!AC) return;
  try {
    ctx ??= new AC();
    const ac = ctx;
    if (ac.state === "running") return play(ac);
    unwait();
    pending = () => { unwait(); if (soundOn()) ac.resume().then(() => play(ac)).catch(() => undefined); };
    window.addEventListener("pointerdown", pending, true);
    window.addEventListener("keydown", pending, true);
    ac.resume().then(() => { if (pending) { unwait(); play(ac); } }).catch(() => undefined);
  } catch {
    /* no sound is never an error */
  }
}

/** The tour closed, or the person muted it: stop waiting for a first click, and cut a chord that is playing. */
export function stopWelcomeSound(cut = false) {
  unwait();
  if (cut && ctx) { ctx.close().catch(() => undefined); ctx = null; }
}
