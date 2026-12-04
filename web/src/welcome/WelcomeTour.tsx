// The welcome tour ("What's new"): a floating panel over the blurred app, with the assistant's waves rising behind one
// stage. On top, one chip per new feature; under the stage, that feature's workflow, which plays by itself and can be
// stepped, paused or skipped at any moment. The stage is always a real view of the app (scenes.tsx).
//
// A step's timer starts only when its view has done what the step says (the scene calls `done`), so a slow viewer is
// never skipped over. The next feature's stage loads behind the one on screen, so it opens at once. Esc or Skip closes; arrows step; space pauses. With reduced motion nothing advances by itself.
import { useCallback, useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { useNavigate } from "react-router";
import { useQueryClient } from "@tanstack/react-query";
import { ArrowRight, Pause, Play, Volume2, VolumeX } from "lucide-react";
import { useApp } from "../state";
import { FEATURES, SPEED, loadPlans } from "./scenes";
import { setSoundOn, soundOn, stopWelcomeSound, welcomeSound } from "./sound";
import "./welcome.css";

/** The stages that carry a moving edge: the assistant's colours, or feedback's greens. */
const EDGE: Record<string, string> = { voice: " ai-edge", build: " ai-edge", feedback: " fb-edge live" };
const still = typeof matchMedia !== "undefined" && matchMedia("(prefers-reduced-motion: reduce)").matches;

export function WelcomeTour({ onClose, from }: { onClose: () => void; from?: string }) {
  const { theme } = useApp();
  const nav = useNavigate();
  const [at, setAt] = useState(() => ({ f: Math.max(0, FEATURES.findIndex((x) => x.id === from)), s: 0, run: 0 }));
  const [ready, setReady] = useState(false);     // the stage has done this step: its timer may run
  const [playing, setPlaying] = useState(!still);
  const [seen, setSeen] = useState<number[]>([]);
  const [sound, setSound] = useState(soundOn);
  const [leaving, setLeaving] = useState(false);
  const box = useRef<HTMLElement>(null);
  const f = FEATURES[at.f], step = f.steps[at.s], lastFeature = at.f === FEATURES.length - 1;

  const go = useCallback((nf: number, ns = 0) => {
    setReady(false);
    setAt((a) => { if (nf !== a.f) setSeen((x) => (x.includes(a.f) ? x : [...x, a.f])); return { f: nf, s: ns, run: a.run + 1 }; });
  }, []);
  const next = useCallback(() => {
    if (at.s + 1 < f.steps.length) go(at.f, at.s + 1);
    else if (!lastFeature) go(at.f + 1);
    else { setPlaying(false); setSeen((x) => (x.includes(at.f) ? x : [...x, at.f])); }
  }, [at, f, lastFeature, go]);
  const prev = useCallback(() => {
    if (at.s > 0) go(at.f, at.s - 1);
    else if (at.f > 0) go(at.f - 1, FEATURES[at.f - 1].steps.length - 1);
  }, [at, go]);
  const close = useCallback((to?: string) => {
    stopWelcomeSound();
    setLeaving(true);
    setTimeout(() => { onClose(); if (to) nav(to); }, still ? 0 : 380);
  }, [onClose, nav]);
  const done = useCallback(() => setReady(true), []);
  const idle = useCallback(() => undefined, []);

  useEffect(() => { welcomeSound(); box.current?.focus(); return () => stopWelcomeSound(); }, []);
  // the floor plan scene reads a real sheet, and a fresh server takes seconds over it: start now, not at its chip
  const qc = useQueryClient();
  useEffect(() => { void qc.prefetchQuery({ queryKey: ["welcome-plans"], queryFn: loadPlans, staleTime: 60_000 }); }, [qc]);
  useEffect(() => {
    const on = (e: KeyboardEvent) => {
      if (e.key === "Escape") { e.stopPropagation(); close(); }
      else if (e.key === "ArrowRight") next();
      else if (e.key === "ArrowLeft") prev();
      else if (e.key === " " && !(e.target as HTMLElement)?.closest?.("button, input, textarea, select, a")) { e.preventDefault(); setPlaying((x) => !x); }
    };
    window.addEventListener("keydown", on, true);
    return () => window.removeEventListener("keydown", on, true);
  }, [close, next, prev]);

  const toggleSound = () => { const on = !sound; setSound(on); setSoundOn(on); if (on) welcomeSound(); else stopWelcomeSound(true); };
  // The stage on screen, and the next one loading behind it: its views (the twin, a unit in 3D) take seconds to
  // open, so they open while the stage before them plays and are there the moment their chip comes up.
  const mounted = lastFeature ? [at.f] : [at.f, at.f + 1];
  return createPortal(
    <div className={`wn${leaving ? " out" : ""}`}>
      <section className="wn-box" role="dialog" aria-modal="true" aria-labelledby="wn-title" tabIndex={-1} ref={box}>
        <div className="wn-waves" aria-hidden="true"><i /><i /><i /><i /></div>
        <header className="wn-top">
          <span className="wn-caps">What’s new · December 2026</span>
          <span className="grow" />
          <button className="btn ghost icon sm" onClick={toggleSound} aria-pressed={sound} aria-label={sound ? "Turn the welcome sound off" : "Turn the welcome sound on"} title={sound ? "Sound on" : "Sound off"}>
            {sound ? <Volume2 size={15} /> : <VolumeX size={15} />}
          </button>
          <button className="btn ghost sm" onClick={() => close()} aria-label="Skip the tour">Skip <kbd>esc</kbd></button>
        </header>
        <div className="wn-head" key={f.id}>
          <h1 id="wn-title">{f.title}</h1>
          <p>{f.lead}</p>
        </div>
        <div className="wn-chips" role="tablist" aria-label="New features">
          {FEATURES.map((x, i) => (
            <button key={x.id} role="tab" aria-selected={i === at.f} className={`chip wn-chip${i === at.f ? " on" : ""}${seen.includes(i) && i !== at.f ? " seen" : ""}`} onClick={() => go(i)}>
              {x.icon}<span>{x.chip}</span>
              {i === at.f && <i style={{ width: `${((at.s + (ready ? 1 : 0)) / f.steps.length) * 100}%` }} />}
            </button>
          ))}
        </div>
        <div className={`wn-stage${EDGE[f.id] ?? ""}`}>
          {mounted.map((i) => {
            const x = FEATURES[i], Scene = x.Scene, on = i === at.f;
            return (
              <div key={`${x.id}-${theme}`} className={`wn-scene${on ? "" : " idle"}`} aria-hidden={on ? undefined : true} inert={on ? undefined : true}>
                <Scene step={on ? at.s : 0} run={on ? at.run : 0} theme={theme} done={on ? done : idle} idle={!on} />
              </div>
            );
          })}
        </div>
        <div className="wn-under">
          <div className="wn-steps" role="group" aria-label={`${f.chip}: the workflow`}>
            {f.steps.map((x, i) => (
              <button key={i} className={`wn-step${i === at.s ? " on" : i < at.s ? " done" : ""}`} aria-current={i === at.s ? "step" : undefined} onClick={() => go(at.f, i)}>
                <small>{i + 1}</small><span>{x.label}</span>
                {i === at.s && !still && <i key={at.run} style={{ animationDuration: `${step.ms / SPEED}ms`, animationPlayState: playing && ready && !leaving ? "running" : "paused" }} onAnimationEnd={next} />}
              </button>
            ))}
          </div>
          <p className="wn-say" aria-live="polite" key={`${at.f}-${at.s}`}>{step.say}</p>
        </div>
        <footer className="wn-foot">
          {!still && (
            <button className="btn ghost icon sm" onClick={() => setPlaying((x) => !x)} aria-label={playing ? "Pause the tour" : "Play the tour"} title={playing ? "Pause (space)" : "Play (space)"}>
              {playing ? <Pause size={15} /> : <Play size={15} />}
            </button>
          )}
          <span className="wn-count">{at.f + 1} of {FEATURES.length}</span>
          <span className="grow" />
          <button className="btn" onClick={() => close(f.to())}>{f.cta} <ArrowRight size={14} /></button>
          {at.f > 0 && <button className="btn ghost" onClick={() => go(at.f - 1)}>Back</button>}
          {lastFeature
            ? <button className="btn primary" onClick={() => close()}>Get started</button>
            : <button className="btn primary" onClick={() => go(at.f + 1)} aria-label={`Next: ${FEATURES[at.f + 1].chip}`}>Next</button>}
        </footer>
      </section>
    </div>,
    document.body,
  );
}
