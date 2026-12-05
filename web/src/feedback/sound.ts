// The hello of feedback mode: three soft notes going up (E5, A5, C#6), each a pure tone with a quieter twin a few
// cents off, with a faint echo. Under a second and a half, quiet on purpose. Made here with Web Audio, no file.
// It plays only when the person turns the mode on (a click, so the browser allows it), not when the mode comes back
// after a reload. The welcome tour's mute button silences it too.
import { soundOn } from "../welcome/sound";

const NOTES = [659.25, 880, 1108.73];
let ctx: AudioContext | null = null;
/** How long the chime is heard, in ms: the spoken welcome waits for it. */
export const CHIME_MS = 1300;

export function feedbackSound() {
  if (!soundOn()) return;
  const AC: typeof AudioContext | undefined = window.AudioContext ?? (window as any).webkitAudioContext;
  if (!AC) return;
  try {
    ctx ??= new AC();
    const ac = ctx;
    const play = () => {
      const t0 = ac.currentTime + 0.03;
      const master = ac.createGain(), echo = ac.createDelay(1), back = ac.createGain();
      master.gain.value = 0.16;
      echo.delayTime.value = 0.22;
      back.gain.value = 0.2;
      master.connect(ac.destination);
      master.connect(echo); echo.connect(back); back.connect(echo); back.connect(ac.destination);
      NOTES.forEach((hz, i) => {
        const start = t0 + i * 0.13, len = 0.9 + i * 0.15;
        for (const [cents, vol] of [[0, 1], [6, 0.4]] as const) {
          const o = ac.createOscillator(), g = ac.createGain();
          o.type = "sine";
          o.frequency.value = hz;
          o.detune.value = cents;
          g.gain.setValueAtTime(0.0001, start);
          g.gain.exponentialRampToValueAtTime(0.5 * vol, start + 0.03);
          g.gain.exponentialRampToValueAtTime(0.0001, start + len);
          o.connect(g); g.connect(master);
          o.start(start); o.stop(start + len + 0.05);
        }
      });
    };
    if (ac.state === "running") play();
    else ac.resume().then(play).catch(() => undefined);
  } catch {
    /* no sound is never an error */
  }
}
