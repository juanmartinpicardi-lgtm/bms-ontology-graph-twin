// The command channel to a 3D viewer in a frame (docs/viewer-commands.md). Every control in the shell, the agent and
// voice (D4) go through `run`, so they all change the same view state, and every command answers with a receipt.
//
//   const v = activeViewer();                 // the 3D view on screen, or null
//   await v?.run("xray", { on: true });       // -> { ok, result, state } or { ok: false, error }
//
// The open viewer is also on window.pmViewer (active(), run(cmd, args)) for the console and for tests.
import { useCallback, useEffect, useRef, useState, type RefObject } from "react";

export type Section = { on: boolean; axis: "x" | "y" | "z"; at: number; flip: boolean };
export type PlaybackState = {
  id: string; scenario: string; title: string; unit: string; t: number; duration: number;
  step: number; step_id: string | null; steps: number; status: string;
};
export type ViewState = {
  camera: { position: number[]; target: number[] };
  view: string | null; xray: boolean; cutaway?: boolean; explode: number; section: Section;
  flow: boolean; labels: boolean; tags?: boolean; playing: boolean; speed: number;
  scenario: string; sim_hour: number; selected: string | null; unit?: string | null;
  playback?: PlaybackState | null;
};
export type Receipt = { pm: "receipt"; id: string | null; cmd: string; ok: boolean; result?: any; error?: string; state?: ViewState };
export type PickedPoint = {
  id: string; label?: string; cls?: string | null; part?: string | null; role?: string | null; pinned_by?: string;
  equipment?: { id: string; label: string }; value?: { text: string; state?: string } | null;
};
export type ViewerEvent =
  | { event: "select"; point?: PickedPoint; unit?: { id: string; label: string; template: string; role: string; status: string };
      terminal?: { id: string; label: string; ahu: string } }
  | { event: "state"; state: ViewState };

export interface ViewerHandle {
  viewer: "equipment3d" | "plant3d";
  title: string;
  commands: string[];
  state: () => ViewState | null;
  run: (cmd: string, args?: Record<string, unknown>) => Promise<Receipt>;
}

// --- registry: which viewer is on screen ---------------------------------------------------------------------------
let active: ViewerHandle | null = null;
const listeners = new Set<(v: ViewerHandle | null) => void>();
export const activeViewer = () => active;
export function onActiveViewer(fn: (v: ViewerHandle | null) => void) {
  listeners.add(fn);
  return () => void listeners.delete(fn);
}
function setActive(v: ViewerHandle | null) {
  active = v;
  listeners.forEach((f) => f(v));
}
(window as any).pmViewer = {
  active: () => active,
  run: (cmd: string, args?: Record<string, unknown>) =>
    active ? active.run(cmd, args) : Promise.reject(new Error("no 3D view is open")),
};

/** Talk to the viewer in `frame`: ready flag, live state, `run`. Registers itself as the active viewer while ready. */
export function useViewerChannel(frame: RefObject<HTMLIFrameElement | null>, { title, src, onEvent, onOpenEquipment, readyNow }: {
  title: string;
  src: string;
  onEvent?: (e: ViewerEvent) => void;
  onOpenEquipment?: (id: string) => void;
  readyNow?: () => { viewer: ViewerHandle["viewer"]; commands: string[] } | null; // a warm frame said so before (pool.ts)
}) {
  const [ready, setReady] = useState<{ viewer: ViewerHandle["viewer"]; commands: string[] } | null>(null);
  const [state, setState] = useState<ViewState | null>(null);
  const stateRef = useRef<ViewState | null>(null);
  const pending = useRef(new Map<string, (r: Receipt) => void>());
  const seq = useRef(0);
  const cb = useRef({ onEvent, onOpenEquipment });
  cb.current = { onEvent, onOpenEquipment };
  const put = (s?: ViewState) => {
    if (!s) return;
    stateRef.current = s;
    setState(s);
  };

  const readyRef = useRef(readyNow);
  readyRef.current = readyNow;
  useEffect(() => {
    setReady(readyRef.current?.() ?? null);
    stateRef.current = null;
    setState(null);
  }, [src]);

  useEffect(() => {
    const on = (e: MessageEvent) => {
      const w = frame.current?.contentWindow;
      if (!w || e.source !== w || !e.data || typeof e.data !== "object") return;
      const d = e.data;
      if (d.pm === "viewer_ready") {
        setReady({ viewer: d.viewer, commands: d.commands || [] });
      } else if (d.pm === "receipt") {
        put(d.state);
        const f = d.id != null && pending.current.get(String(d.id));
        if (f) {
          pending.current.delete(String(d.id));
          f(d);
        }
      } else if (d.pm === "viewer_event") {
        if (d.event === "state") put(d.state);
        cb.current.onEvent?.(d);
      } else if (d.type === "open-equipment") {
        cb.current.onOpenEquipment?.(d.id);
      }
    };
    window.addEventListener("message", on);
    return () => window.removeEventListener("message", on);
  }, [frame]);

  const run = useCallback((cmd: string, args: Record<string, unknown> = {}) => {
    const w = frame.current?.contentWindow;
    if (!w) return Promise.resolve<Receipt>({ pm: "receipt", id: null, cmd, ok: false, error: "the 3D view is not open" });
    const id = `s${++seq.current}`;
    return new Promise<Receipt>((resolve) => {
      const timer = setTimeout(() => {
        pending.current.delete(id);
        resolve({ pm: "receipt", id, cmd, ok: false, error: "the 3D view did not answer (still loading?)" });
      }, 10_000);
      pending.current.set(id, (r) => {
        clearTimeout(timer);
        resolve(r);
      });
      w.postMessage({ pm: "cmd", id, cmd, args }, "*");
    });
  }, [frame]);

  useEffect(() => {
    if (!ready) return;
    const h: ViewerHandle = { viewer: ready.viewer, title, commands: ready.commands, state: () => stateRef.current, run };
    setActive(h);
    run("state");
    return () => {
      if (active === h) setActive(null);
    };
  }, [ready, title, run]);

  return { ready: !!ready, viewer: ready?.viewer ?? null, commands: ready?.commands ?? [], state, run };
}
