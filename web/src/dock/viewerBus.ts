// The viewers on screen, for the agent's screen actions (D4). Each 3D viewer in an iframe announces itself with
// {pm: "viewer_ready", viewer, commands} and answers {pm: "cmd"} with {pm: "receipt"} (docs/viewer-commands.md).
// This listens for every viewer in the page, so no page has to hand its iframe to the dock. Commands to a 3D view the
// React shell hosts (web/src/viewer3d/channel.ts, D7) go through that channel instead.
import { activeViewer } from "../viewer3d/channel";

export type Receipt = { pm: "receipt"; id: string; cmd: string; ok: boolean; result?: any; error?: string; state?: any };
type Viewer = { viewer: string; win: Window; commands: string[]; at: number };

const viewers = new Map<Window, Viewer>();
const waiting = new Map<string, (r: Receipt) => void>();
const readyWaiters: ((v: Viewer) => void)[] = [];
let seq = 0;

if (typeof window !== "undefined") {
  window.addEventListener("message", (e: MessageEvent) => {
    const d = e.data;
    if (!d || typeof d !== "object" || !e.source) return;
    if (d.pm === "viewer_ready") {
      const v = { viewer: String(d.viewer), win: e.source as Window, commands: d.commands ?? [], at: performance.now() };
      viewers.set(v.win, v);
      readyWaiters.splice(0).forEach((f) => f(v));
    } else if (d.pm === "receipt" && d.id && waiting.has(d.id)) {
      waiting.get(d.id)!(d as Receipt);
      waiting.delete(d.id);
    }
  });
}

/** The viewer iframes on screen, the main content's first (warm viewers parked off screen are not: viewer3d/pool.ts). */
function frames(): HTMLIFrameElement[] {
  return [...document.querySelectorAll<HTMLIFrameElement>(".page iframe, main iframe, iframe")].filter((f) => !f.dataset.parked);
}

/** A warm viewer (viewer3d/pool.ts) was put on screen: it said it was ready before, so it counts as ready now. */
export function adopted(win: Window | null) {
  const v = win && viewers.get(win);
  if (!v) return;
  v.at = performance.now();
  readyWaiters.splice(0).forEach((f) => f(v));
}

/** The viewer on screen now (one that announced itself and whose iframe is still in the page), if any. */
export function current(kind?: string): Viewer | null {
  for (const f of frames()) {
    const v = f.contentWindow && viewers.get(f.contentWindow);
    if (v && (!kind || v.viewer === kind)) return v;
  }
  return null;
}

/** Wait until a viewer (of `kind`, when given) is on screen and ready; null after `ms`. */
export function waitFor(kind?: string, ms = 12000, since = 0): Promise<Viewer | null> {
  const now = current(kind);
  if (now && now.at >= since) return Promise.resolve(now);
  return new Promise((resolve) => {
    const t = setTimeout(() => resolve(current(kind)), ms);
    const check = () => {
      const v = current(kind);
      if (v && v.at >= since) {
        clearTimeout(t);
        resolve(v);
      } else readyWaiters.push(check);
    };
    readyWaiters.push(check);
  });
}

/** Send one command to a viewer; resolves with its receipt (or a failed one after `ms`). */
export function command(v: Viewer, cmd: string, args: Record<string, unknown> = {}, ms = 6000): Promise<Receipt> {
  // a 3D view in the React shell (D7): through its own channel, so the shell's buttons show what voice changed
  const a = activeViewer();
  if (a && a.viewer === v.viewer)
    return Promise.race([
      a.run(cmd, args).then((r) => ({ ...r, id: r.id ?? "", pm: "receipt" as const })),
      new Promise<Receipt>((res) => setTimeout(() => res({ pm: "receipt", id: "", cmd, ok: false, error: `${v.viewer} did not answer ${cmd}` }), ms)),
    ]);
  const id = `dock-${++seq}`;
  return new Promise((resolve) => {
    const t = setTimeout(() => {
      waiting.delete(id);
      resolve({ pm: "receipt", id, cmd, ok: false, error: `${v.viewer} did not answer ${cmd}` });
    }, ms);
    waiting.set(id, (r) => {
      clearTimeout(t);
      resolve(r);
    });
    v.win.postMessage({ pm: "cmd", id, cmd, args }, "*");
  });
}

/** The graph viewer (graph3d) speaks the older bridge: {pm: "data", data: {select}}. */
export function postData(data: unknown): boolean {
  const f = frames().find((x) => x.contentWindow && !viewers.has(x.contentWindow));
  f?.contentWindow?.postMessage({ pm: "data", data }, "*");
  return !!f;
}
