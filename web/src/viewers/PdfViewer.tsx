// A document's pages to look through: scroll, page to page, zoom (buttons, keys, ⌘/Ctrl + wheel or a pinch), fit
// the width or the page, open the original. Pages are drawn by the API (pypdfium2) at the size they are shown, times
// the screen's pixel ratio, so they stay sharp at every zoom. What was read from a page is outlined in its status
// colour; a click on an outline picks that fact (the link back from the document to the item), and `focus` scrolls
// to one fact's page and place and marks it (the link from an item to the document).
import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { ChevronLeft, ChevronRight, ExternalLink, Maximize2, Minimize2, Minus, Plus, ScanLine, StretchHorizontal } from "lucide-react";

export type DocPage = { w: number; h: number; label?: string };
export type DocBox = { id: string; bbox: number[]; status: string; label: string; kind?: string };
export type Focus = { page: number; bbox?: number[] | null; id?: string | null; label?: string } | null;

const STATUS_WORD: Record<string, string> = { confirmed: "confirmed", proposed: "proposed", ask: "needs you", rejected: "rejected" };
const ZOOMS = [0.25, 0.33, 0.5, 0.67, 0.75, 0.9, 1, 1.25, 1.5, 2, 2.5, 3, 4, 6, 8];

export function PdfViewer({ pages, pageUrl, boxes, focus, onPick, fileUrl, title, height = "100%", toolbarExtra, showLegend = true }: {
  showLegend?: boolean; // the status colours (setup documents); the source panel outlines one item and needs none
  pages: DocPage[];
  pageUrl: (page: number, width: number) => string;
  boxes?: Record<string | number, DocBox[]>;
  focus?: Focus;
  onPick?: (b: DocBox, page: number) => void;
  fileUrl?: string;
  title?: string;
  height?: number | string;
  toolbarExtra?: React.ReactNode;
}) {
  const box = useRef<HTMLDivElement>(null);
  const shell = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(0); // 0 until measured: a focus waits for the real width, or it scrolls wrong
  const [height_, setHeight] = useState(600);
  const [zoom, setZoom] = useState(1); // 1: the page's width fills the viewer
  const [cur, setCur] = useState(0);
  const [typed, setTyped] = useState<string | null>(null);
  const [full, setFull] = useState(false);
  const anchor = useRef<{ x: number; y: number; px: number; py: number } | null>(null);

  useLayoutEffect(() => {
    const el = box.current;
    if (!el) return;
    const ro = new ResizeObserver(() => { setWidth(el.clientWidth - 24); setHeight(el.clientHeight - 24); });
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  const maxW = Math.max(...pages.map((p) => p.w), 1);
  const scale = (zoom * Math.max(200, width)) / maxW; // CSS px per PDF point
  const tops = useMemo(() => {
    let y = 12;
    return pages.map((p) => { const t = y; y += p.h * scale + 16; return t; });
  }, [pages, scale]);

  // zoom around a point of the viewer (the pointer, or the centre), so what is under it stays under it
  const zoomTo = useCallback((z: number, at?: { x: number; y: number }) => {
    const el = box.current;
    if (!el) return;
    const nz = Math.max(ZOOMS[0], Math.min(ZOOMS[ZOOMS.length - 1], z));
    const ax = at?.x ?? el.clientWidth / 2, ay = at?.y ?? el.clientHeight / 2;
    anchor.current = { x: ax, y: ay, px: (el.scrollLeft + ax) / zoom, py: (el.scrollTop + ay) / zoom };
    setZoom(nz);
  }, [zoom]);
  useLayoutEffect(() => {
    const el = box.current, a = anchor.current;
    if (!el || !a) return;
    el.scrollLeft = a.px * zoom - a.x;
    el.scrollTop = a.py * zoom - a.y;
    anchor.current = null;
  }, [zoom]);
  const step = (dir: 1 | -1) => {
    const next = dir > 0 ? ZOOMS.find((z) => z > zoom + 0.001) : [...ZOOMS].reverse().find((z) => z < zoom - 0.001);
    if (next) zoomTo(next);
  };
  const fitPage = () => {
    const p = pages[cur] ?? pages[0];
    if (!p) return;
    const z = Math.min(1, (height_ / (p.h * Math.max(200, width) / maxW)));
    setZoom(Math.max(ZOOMS[0], z));
    requestAnimationFrame(() => goTo(cur));
  };

  const goTo = useCallback((i: number, bbox?: number[] | null, behavior: ScrollBehavior = "smooth") => {
    const el = box.current;
    if (!el || i < 0 || i >= pages.length) return;
    const top = tops[i];
    if (bbox) {
      const cx = ((bbox[0] + bbox[2]) / 2) * scale + 12, cy = ((bbox[1] + bbox[3]) / 2) * scale;
      el.scrollTo({ top: top + cy - el.clientHeight / 2, left: cx - el.clientWidth / 2, behavior });
    } else {
      el.scrollTo({ top: top - 8, behavior });
    }
    setCur(i);
  }, [pages.length, scale, tops]);

  // the page in view, as the person scrolls
  const onScroll = () => {
    const el = box.current;
    if (!el) return;
    const mid = el.scrollTop + el.clientHeight / 3;
    let i = 0;
    while (i + 1 < tops.length && tops[i + 1] <= mid) i++;
    if (i !== cur) setCur(i);
  };

  // an item asked for its place: its page, zoomed so the box is clear, scrolled to it (once per item)
  const focusKey = focus ? `${focus.page}:${focus.bbox?.join(",") ?? ""}:${focus.id ?? ""}` : "";
  const handled = useRef("");
  useEffect(() => {
    if (!focus || handled.current === focusKey || width < 200) return;
    if (focus.bbox) {
      const bw = (focus.bbox[2] - focus.bbox[0]) || 40, bh = (focus.bbox[3] - focus.bbox[1]) || 12;
      const fit = Math.max(200, width) / maxW; // CSS px per point at 100%
      // small boxes are zoomed to: a tag to a fifth of the width, a thin table row to about 22 px tall
      const want = Math.min(3, Math.max(1, (maxW * 0.18) / bw, 22 / (bh * fit)));
      if (zoom < want - 0.01) { setZoom(want); return; } // runs again with the new scale, then scrolls
    }
    const first = !handled.current; // the first place opens at once; a later one glides there
    handled.current = focusKey;
    const t = setTimeout(() => goTo(focus.page, focus.bbox, first ? "auto" : "smooth"), 40);
    return () => clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [focusKey, scale, width]);

  // ⌘/Ctrl + wheel and trackpad pinch: zoom at the pointer
  useEffect(() => {
    const el = box.current;
    if (!el) return;
    const wheel = (e: WheelEvent) => {
      if (!e.ctrlKey && !e.metaKey) return;
      e.preventDefault();
      const r = el.getBoundingClientRect();
      zoomTo(zoom * Math.exp(-e.deltaY * 0.01), { x: e.clientX - r.left, y: e.clientY - r.top });
    };
    el.addEventListener("wheel", wheel, { passive: false });
    return () => el.removeEventListener("wheel", wheel);
  }, [zoom, zoomTo]);

  const keys = (e: React.KeyboardEvent) => {
    if ((e.target as HTMLElement).tagName === "INPUT") return;
    if (e.key === "+" || e.key === "=") { e.preventDefault(); step(1); }
    else if (e.key === "-") { e.preventDefault(); step(-1); }
    else if (e.key === "0") { e.preventDefault(); setZoom(1); }
    else if (e.key === "PageDown" || e.key === "ArrowRight") { e.preventDefault(); goTo(Math.min(pages.length - 1, cur + 1)); }
    else if (e.key === "PageUp" || e.key === "ArrowLeft") { e.preventDefault(); goTo(Math.max(0, cur - 1)); }
    else if (e.key === "Escape" && full) setFull(false);
  };

  // the image width asked of the server: the shown width times the pixel ratio, in steps, so zooming reuses images
  const dpr = typeof window !== "undefined" ? Math.min(3, window.devicePixelRatio || 1) : 1;
  const ask = (p: DocPage) => Math.min(4000, Math.ceil((p.w * scale * dpr) / 300) * 300);
  const legend = showLegend && boxes && Object.values(boxes).some((l) => l.length > 0);
  const label = pages[cur]?.label;

  return (
    <div ref={shell} className={`pdfv${full ? " full" : ""}`} style={{ height: full ? undefined : height }} onKeyDown={keys} tabIndex={-1}>
      <div className="pdfv-bar">
        {title && <span className="ellipsis pdfv-title" title={title}>{title}</span>}
        <button className="btn ghost icon sm" onClick={() => goTo(Math.max(0, cur - 1))} disabled={cur === 0} title="Previous page (←)" aria-label="Previous page (←)"><ChevronLeft size={15} /></button>
        <span className="small row pdfv-at" style={{ gap: 4 }}>
          <input className="input pdfv-page" value={typed ?? String(cur + 1)} aria-label="Page"
            onChange={(e) => setTyped(e.target.value)} onFocus={(e) => e.target.select()}
            onBlur={() => setTyped(null)}
            onKeyDown={(e) => { if (e.key === "Enter") { const n = parseInt(typed ?? "", 10); if (n >= 1 && n <= pages.length) goTo(n - 1); setTyped(null); (e.target as HTMLInputElement).blur(); } }} />
          <span className="mute">/ {pages.length}</span>
          {label && <span className="mute pdfv-label">· {label}</span>}
        </span>
        <button className="btn ghost icon sm" onClick={() => goTo(Math.min(pages.length - 1, cur + 1))} disabled={cur >= pages.length - 1} title="Next page (→)" aria-label="Next page (→)"><ChevronRight size={15} /></button>
        <span className="grow" />
        <button className="btn ghost icon sm" onClick={() => step(-1)} title="Zoom out (−)" aria-label="Zoom out (−)"><Minus size={15} /></button>
        <button className="btn ghost sm pdfv-zoom" onClick={() => setZoom(1)} title="Fit the width (0)">{Math.round(zoom * 100)}%</button>
        <button className="btn ghost icon sm" onClick={() => step(1)} title="Zoom in (+). ⌘ or Ctrl + wheel, or a pinch, zooms at the pointer" aria-label="Zoom in (+). ⌘ or Ctrl + wheel, or a pinch, zooms at the pointer"><Plus size={15} /></button>
        <button className="btn ghost icon sm pdfv-fit" onClick={() => setZoom(1)} title="Fit the width" aria-label="Fit the width"><StretchHorizontal size={15} /></button>
        <button className="btn ghost icon sm pdfv-fit" onClick={fitPage} title="Fit the page" aria-label="Fit the page"><ScanLine size={15} /></button>
        {toolbarExtra}
        {fileUrl && <a className="btn ghost icon sm" href={fileUrl} target="_blank" rel="noreferrer" title="Open the original file in a new tab" aria-label="Open the original file in a new tab"><ExternalLink size={15} /></a>}
        <button className="btn ghost icon sm" onClick={() => setFull((f) => !f)} title={full ? "Exit full screen (Esc)" : "Full screen"} aria-label={full ? "Exit full screen" : "Full screen"}>{full ? <Minimize2 size={15} /> : <Maximize2 size={15} />}</button>
      </div>
      {legend && (
        <div className="pdfv-legend xs">
          {["confirmed", "proposed", "ask", "rejected"].map((s) => <span key={s}><i className={`st-${s}`} />{STATUS_WORD[s]}</span>)}
          <span><i className="sel" />selected</span>
          {onPick && <span className="mute">Click an outline to open what was read there.</span>}
        </div>
      )}
      <div ref={box} className="pdfv-scroll" onScroll={onScroll}>
        <div style={{ position: "relative", height: (tops[tops.length - 1] ?? 0) + (pages[pages.length - 1]?.h ?? 0) * scale + 24, width: maxW * scale + 24 }}>
          {pages.map((p, i) => {
            const w = p.w * scale, h = p.h * scale;
            const near = Math.abs(i - cur) <= 2;
            return (
              <div key={i} className="pdfv-page-box" style={{ top: tops[i], left: 12, width: w, height: h }} data-page={i}>
                {near ? <img src={pageUrl(i, ask(p))} alt={`Page ${i + 1}${p.label ? ` (${p.label})` : ""}`} draggable={false} decoding="async" /> : <div className="pdfv-wait">Page {i + 1}</div>}
                {near && (boxes?.[i] ?? []).map((b) => {
                  const on = focus?.id === b.id && focus.page === i;
                  return (
                    <button key={b.id} className={`pdfv-box st-${b.status}${on ? " sel" : ""}`}
                      style={{ left: b.bbox[0] * scale - 3, top: b.bbox[1] * scale - 3, width: (b.bbox[2] - b.bbox[0]) * scale + 6, height: (b.bbox[3] - b.bbox[1]) * scale + 6 }}
                      title={`${b.label} · ${STATUS_WORD[b.status] ?? b.status}${onPick ? ": click to open it" : ""}`}
                      onClick={() => onPick?.(b, i)} />
                  );
                })}
                {near && focus && focus.page === i && focus.bbox && !(boxes?.[i] ?? []).some((b) => b.id === focus.id) && (
                  <div className="pdfv-box sel" style={{ left: focus.bbox[0] * scale - 6, top: focus.bbox[1] * scale - 6, width: (focus.bbox[2] - focus.bbox[0]) * scale + 12, height: (focus.bbox[3] - focus.bbox[1]) * scale + 12 }} title={focus.label} />
                )}
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
}

/** A CSV export as a table, the rows a fact came from marked, scrolled to the first one. */
export function CsvView({ rows, total, mark, onRow, height = "100%" }: { rows: string[][]; total?: number; mark?: number | null; onRow?: (row: number) => void; height?: number | string }) {
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (mark == null) return;
    box.current?.querySelector(`[data-row="${mark}"]`)?.scrollIntoView({ block: "center", behavior: "smooth" });
  }, [mark]);
  if (!rows.length) return <div className="note">The file is empty.</div>;
  const [head, ...body] = rows;
  return (
    <div ref={box} className="csvv" style={{ height }}>
      <table className="plain">
        <thead><tr><th className="num">Row</th>{head.map((h, i) => <th key={i}>{h}</th>)}</tr></thead>
        <tbody>
          {body.map((r, i) => {
            const n = i + 2; // the row as a spreadsheet numbers it: 1 is the header
            return (
              <tr key={i} data-row={n} data-voice-row={onRow ? true : undefined} className={mark === n ? "mark" : undefined} onClick={onRow ? () => onRow(n) : undefined} style={onRow ? { cursor: "pointer" } : undefined}>
                <td className="num mute">{n}</td>{r.map((c, j) => <td key={j} className="ellipsis" style={{ maxWidth: 260 }}>{c}</td>)}
              </tr>
            );
          })}
        </tbody>
      </table>
      {total != null && total > rows.length && <div className="xs mute" style={{ padding: 8 }}>Showing {rows.length.toLocaleString()} of {total.toLocaleString()} rows.</div>}
    </div>
  );
}
