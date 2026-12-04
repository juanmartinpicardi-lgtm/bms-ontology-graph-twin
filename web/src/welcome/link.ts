// One viewer in an iframe, driven from the welcome tour. The tour sits over a page that may show the same kind of
// viewer (the twin over the twin page), so it never goes through dock/viewerBus (which talks to the first viewer of
// a kind in the document): it listens to its own frame only and sends the same commands (docs/viewer-commands.md).
import { useCallback, useEffect, useRef } from "react";

export type Receipt = { ok: boolean; cmd?: string; result?: any; state?: any; error?: string };

/**
 * `ref` goes on the iframe. `cmd` waits until the viewer said it is ready, sends one command and resolves with its
 * receipt. `data` is what a page of the older bridge is sent when it says {pm: "ready"} (the setup's building view).
 * `page` says the frame is such a page, which takes no commands: it is ready when it says {pm: "ready"}.
 * `src` names the page in the frame: a new one starts over.
 */
export function useViewerLink(src: string, data?: unknown, page = data !== undefined) {
  const ref = useRef<HTMLIFrameElement>(null);
  const st = useRef({ n: 0, ready: false, waiting: new Map<string, (r: Receipt) => void>(), onReady: [] as (() => void)[], data, page });
  st.current.data = data;
  st.current.page = page;

  useEffect(() => {
    const s = st.current;
    s.ready = false;
    const on = (e: MessageEvent) => {
      const f = ref.current;
      if (!f || e.source !== f.contentWindow || !e.data) return;
      const d = e.data;
      if (d.pm === "ready" && s.data !== undefined) f.contentWindow?.postMessage({ pm: "data", data: s.data }, "*");
      if (d.pm === "viewer_ready" || (d.pm === "ready" && s.page)) {
        s.ready = true;
        s.onReady.splice(0).forEach((go) => go());
      } else if (d.pm === "receipt" && s.waiting.has(d.id)) {
        s.waiting.get(d.id)!(d as Receipt);
        s.waiting.delete(d.id);
      }
    };
    window.addEventListener("message", on);
    return () => window.removeEventListener("message", on);
  }, [src]);

  // the data changed after the page was ready (the building view re-reads it)
  useEffect(() => {
    if (st.current.ready && data !== undefined) ref.current?.contentWindow?.postMessage({ pm: "data", data }, "*");
  }, [data]);

  const ready = useCallback((ms = 25000) => {
    const s = st.current;
    if (s.ready) return Promise.resolve(true);
    return new Promise<boolean>((resolve) => {
      const t = setTimeout(() => resolve(false), ms);
      s.onReady.push(() => { clearTimeout(t); resolve(true); });
    });
  }, []);

  const cmd = useCallback(async (name: string, args: Record<string, unknown> = {}, ms = 8000): Promise<Receipt> => {
    if (!(await ready())) return { ok: false, cmd: name, error: "the view did not open" };
    const s = st.current, id = `welcome-${++s.n}`;
    return new Promise((resolve) => {
      const t = setTimeout(() => { s.waiting.delete(id); resolve({ ok: false, cmd: name, error: `no answer to ${name}` }); }, ms);
      s.waiting.set(id, (r) => { clearTimeout(t); resolve(r); });
      ref.current?.contentWindow?.postMessage({ pm: "cmd", id, cmd: name, args }, "*");
    });
  }, [ready]);

  return { ref, ready, cmd };
}
