// Warm 3D unit viewers (D4 speed). Opening a unit's 3D view from cold takes 1-3 s (the page, three.js, the GPU
// context, the model), so "explode the AHU" said on the digital twin missed the 2 s target. This keeps unit viewers
// alive between pages:
//
//   preload(url)          the twin calls it in idle time: the likely unit's viewer loads in a hidden frame
//   attach(url, host)     Viewer3D takes the warm frame for `url` if there is one (else a new frame) and moves it
//                         into its host with Element.moveBefore, which keeps the frame's document alive
//   detach                when the page closes, the frame goes back here, paused, for the next time
//
// Hidden frames are paused (no rendering, no simulated clock) through the viewer's own "tab hidden" path, so a parked
// viewer costs memory but no frames, and the plant view keeps its frame rate. At most MAX frames wait here; the
// oldest is dropped. Browsers without moveBefore (it keeps an iframe alive across a move) get a new frame each time,
// as before. Nothing here changes what the viewer shows: it is the same page, with the same data, just loaded sooner.
import { pp } from "../api/client";
import * as bus from "../dock/viewerBus";
import { prefs } from "../state";

export type ReadyInfo = { viewer: "equipment3d" | "plant3d"; commands: string[] };
type Entry = {
  url: string;
  frame: HTMLIFrameElement;
  ready: ReadyInfo | null;
  loaded: boolean;
  inUse: boolean;
  parkedAt: number;
  pauseTimer: number;
};

const MAX = 2; // parked viewers kept; each holds a GPU context and its model
const PAUSE_AFTER_READY_MS = 800; // let a preloaded viewer draw a few frames first (shaders compiled) before pausing

/** One simulated clock for the whole visit, so a warm viewer's address matches the page's (Equipment.tsx). */
export const SIM_STARTED = Math.round(Date.now() / 1000);

export const canKeep = typeof Element !== "undefined" && "moveBefore" in Element.prototype;
const entries: Entry[] = [];
let lastSize = { w: 0, h: 0 };

/** The viewer page's address in the shell (Viewer3D adds ?shell=1). */
export const withShell = (src: string) => src + (src.includes("?") ? "&" : "?") + "shell=1";

/** The unit last opened on Equipments in `project` (this browser only): the twin warms it first. */
export const lastUnit = (project: string) => prefs.get(`pm.lastUnit.${project}`, "") || null;
export const setLastUnit = (project: string, id: string) => prefs.set(`pm.lastUnit.${project}`, id);

/** A unit's 3D view (app/equipment3d.html), as the Equipments page opens it and the twin preloads it. */
export const unitViewerSrc = (project: string, theme: string, equip: string, scenario = "normal") =>
  `${pp(project)}/views/equipment?theme=${theme}&equip=${encodeURIComponent(equip)}&scenario=${scenario}&started=${SIM_STARTED}`;

function parking(): HTMLDivElement {
  let p = document.getElementById("pm-viewer-parking") as HTMLDivElement | null;
  if (!p) {
    p = document.createElement("div");
    p.id = "pm-viewer-parking";
    p.setAttribute("aria-hidden", "true");
    p.inert = true;
    // off screen but laid out at the size of the last 3D slot, so a warm viewer needs no resize when it is shown
    Object.assign(p.style, { position: "fixed", left: "-20000px", top: "0", pointerEvents: "none", contain: "strict" });
    document.body.appendChild(p);
  }
  const w = lastSize.w || Math.max(600, Math.round(innerWidth * 0.7));
  const h = lastSize.h || Math.max(460, Math.round(innerHeight * 0.7));
  p.style.width = `${w}px`;
  p.style.height = `${h}px`;
  return p;
}

/** Pause or resume a viewer's rendering through its own "the tab is hidden" handler (same origin only). */
function setHidden(e: Entry, hidden: boolean) {
  try {
    const d = e.frame.contentDocument as any;
    if (!d) return;
    if (hidden) {
      Object.defineProperty(d, "hidden", { configurable: true, get: () => true });
      Object.defineProperty(d, "visibilityState", { configurable: true, get: () => "hidden" });
    } else {
      delete d.hidden;
      delete d.visibilityState;
    }
    d.dispatchEvent(new Event("visibilitychange"));
  } catch {
    /* another origin: it keeps drawing while parked, as a hidden tab's frame would not */
  }
}

function newEntry(url: string, title: string): Entry {
  const frame = document.createElement("iframe");
  frame.src = url;
  frame.title = title;
  frame.allow = "fullscreen";
  const e: Entry = { url, frame, ready: null, loaded: false, inUse: false, parkedAt: 0, pauseTimer: 0 };
  frame.addEventListener("load", () => { e.loaded = true; });
  return e;
}

function drop(e: Entry) {
  clearTimeout(e.pauseTimer);
  entries.splice(entries.indexOf(e), 1);
  e.frame.remove();
}

function park(e: Entry) {
  e.inUse = false;
  e.parkedAt = performance.now();
  e.frame.dataset.parked = "1";
  e.frame.style.cssText = "width:100%;height:100%;border:0";
  const p = parking();
  if (e.frame.parentElement !== p) {
    if (e.frame.isConnected) (p as any).moveBefore(e.frame, null);
    else p.appendChild(e.frame);
  }
  clearTimeout(e.pauseTimer);
  if (e.ready) setHidden(e, true);
  const parked = entries.filter((x) => !x.inUse).sort((a, b) => a.parkedAt - b.parkedAt);
  while (parked.length > MAX) drop(parked.shift()!);
}

if (typeof window !== "undefined") {
  window.addEventListener("message", (ev: MessageEvent) => {
    const d = ev.data;
    if (!d || typeof d !== "object" || d.pm !== "viewer_ready") return;
    const e = entries.find((x) => x.frame.contentWindow === ev.source);
    if (!e) return;
    e.ready = { viewer: d.viewer, commands: d.commands ?? [] };
    if (!e.inUse) e.pauseTimer = window.setTimeout(() => { if (!e.inUse) setHidden(e, true); }, PAUSE_AFTER_READY_MS);
  });
}

/**
 * Start loading the viewer at `url` (with ?shell=1) in a hidden frame, unless one is there or in use already.
 * Resolves when it is ready (or after 15 s), so a caller can warm a second one without loading two at once.
 */
export function preload(url: string, title = "3D view"): Promise<void> {
  if (!canKeep) return Promise.resolve();
  const had = entries.find((x) => x.url === url);
  if (had) {
    if (!had.inUse) had.parkedAt = performance.now(); // wanted again: the last to be dropped
    return Promise.resolve();
  }
  const e = newEntry(url, title);
  entries.push(e);
  park(e);
  return new Promise((done) => {
    const t0 = performance.now();
    const check = () => (e.ready || !entries.includes(e) || performance.now() - t0 > 15000 ? done() : setTimeout(check, 100));
    check();
  });
}

/** What is warm, for tests and the console. */
export const parked = () => entries.filter((x) => !x.inUse).map((x) => ({ url: x.url, ready: !!x.ready }));

export type Attached = { frame: HTMLIFrameElement; ready: () => ReadyInfo | null; loaded: () => boolean; detach: () => void };

/** Put the viewer for `url` into `host`: a warm one when there is one, else a new frame. `keep`: park it on detach. */
export function attach(url: string, host: HTMLElement, title: string, keep: boolean): Attached {
  if (host.clientWidth && host.clientHeight) lastSize = { w: host.clientWidth, h: host.clientHeight };
  const found = keep && canKeep ? entries.find((x) => x.url === url && !x.inUse) : undefined;
  const e = found ?? newEntry(url, title);
  if (!found && keep && canKeep) entries.push(e);
  e.inUse = true;
  clearTimeout(e.pauseTimer);
  e.frame.style.cssText = "";
  e.frame.title = title;
  if (found) {
    (host as any).moveBefore(e.frame, null);
    delete e.frame.dataset.parked;
    setHidden(e, false);
    if (e.ready) bus.adopted(e.frame.contentWindow);
  } else host.appendChild(e.frame);
  return {
    frame: e.frame,
    ready: () => e.ready,
    loaded: () => e.loaded,
    detach: () => {
      if (host.clientWidth && host.clientHeight) lastSize = { w: host.clientWidth, h: host.clientHeight };
      if (keep && canKeep && entries.includes(e) && e.frame.isConnected) park(e);
      else {
        if (entries.includes(e)) entries.splice(entries.indexOf(e), 1);
        e.frame.remove();
      }
    },
  };
}

(window as any).pmViewerPool = { parked, preload, canKeep: () => canKeep };
