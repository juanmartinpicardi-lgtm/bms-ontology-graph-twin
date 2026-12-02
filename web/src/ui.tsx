// Small shared pieces: confidence, status, empty states, the viewer frame, a popover.
import { useEffect, useRef, useState, type ReactNode } from "react";
import { Loader2 } from "lucide-react";

export function Confidence({ value }: { value: number | null | undefined }) {
  if (value == null) return <span className="mute">–</span>;
  const pct = Math.round(value * 100);
  const color = value >= 0.9 ? "var(--good)" : value >= 0.6 ? "var(--warn)" : "var(--bad)";
  return (
    <span className="conf" title={`Confidence ${pct}%`}>
      <span className="conf-bar">
        <i style={{ width: `${pct}%`, background: color }} />
      </span>
      {pct}%
    </span>
  );
}

const STATUS: Record<string, [string, string]> = {
  confirmed: ["good", "Confirmed"],
  proposed: ["warn", "Proposed"],
  rejected: ["bad", "Rejected"],
};
export function StatusBadge({ status, by }: { status?: string | null; by?: string | null }) {
  if (!status) return null;
  const [tone, label] = STATUS[status] ?? ["", status];
  return (
    <span className={`badge ${tone}`}>
      {label}
      {by ? ` · ${by}` : ""}
    </span>
  );
}

const METHOD_TONE: Record<string, string> = { human: "accent", llm: "violet", document: "good", rule: "", template: "", parsed: "" };
export function Method({ m }: { m?: string | null }) {
  if (!m) return null;
  const label = m === "llm" ? "model" : m;
  return <span className={`badge ${METHOD_TONE[m] ?? ""}`}>{label}</span>;
}

export function Empty({ icon, title, children }: { icon?: ReactNode; title: string; children?: ReactNode }) {
  return (
    <div className="empty fade-in">
      {icon}
      <b>{title}</b>
      {children && <div className="small">{children}</div>}
    </div>
  );
}

export function Spinner({ size = 16 }: { size?: number }) {
  return <Loader2 size={size} className="spin" />;
}

export function Loading({ what = "Loading" }: { what?: string }) {
  return (
    <div className="empty">
      <Spinner size={20} />
      <span>{what}…</span>
    </div>
  );
}

export function ErrorNote({ error }: { error: unknown }) {
  return <div className="note bad">{error instanceof Error ? error.message : String(error)}</div>;
}

/**
 * A viewer page (app/*.html, served by the API) in an iframe, unchanged. It talks over postMessage as app/bridge.py
 * describes: the page says {pm: "ready"}, we post {pm: "data", data: msg}; it sends {pm: "event", value} back.
 * The 3D equipment page also posts {type: "open-equipment", id} when a related unit is clicked.
 */
/** A time still to go, rounded the way people say it: "about 40 s", "about 2 min" (ux-review D4). */
export const about = (s: number) => (s < 60 ? `about ${Math.max(5, Math.round(s / 5) * 5)} s` : `about ${Math.round(s / 60)} min`);

export function ViewerFrame({ src, title, msg, onEvent, onOpenEquipment }: {
  src: string;
  title: string;
  msg?: unknown;
  onEvent?: (v: any) => void;
  onOpenEquipment?: (id: string) => void;
}) {
  const ref = useRef<HTMLIFrameElement>(null);
  const [loaded, setLoaded] = useState(false);
  const ready = useRef(false);
  const handlers = useRef({ onEvent, onOpenEquipment, msg });
  handlers.current = { onEvent, onOpenEquipment, msg };

  useEffect(() => {
    setLoaded(false);
    ready.current = false;
  }, [src]);
  useEffect(() => {
    const on = (e: MessageEvent) => {
      if (!ref.current || e.source !== ref.current.contentWindow || !e.data) return;
      const d = e.data;
      if (d.pm === "ready") {
        ready.current = true;
        if (handlers.current.msg !== undefined) ref.current.contentWindow?.postMessage({ pm: "data", data: handlers.current.msg }, "*");
      } else if (d.pm === "event") handlers.current.onEvent?.(d.value);
      else if (d.type === "open-equipment") handlers.current.onOpenEquipment?.(d.id);
    };
    window.addEventListener("message", on);
    return () => window.removeEventListener("message", on);
  }, []);
  useEffect(() => {
    if (ready.current && msg !== undefined) ref.current?.contentWindow?.postMessage({ pm: "data", data: msg }, "*");
  }, [msg]);

  return (
    <div className="viewer">
      <iframe ref={ref} src={src} title={title} allow="fullscreen" onLoad={() => setLoaded(true)} className={loaded ? "on" : ""} />
      <div className="loading" style={{ opacity: loaded ? 0 : 1, pointerEvents: loaded ? "none" : "auto" }}>
        <div className="row">
          <Spinner /> Opening the {title.replace(/^the /i, "").toLowerCase()}…
        </div>
      </div>
    </div>
  );
}

/** A button with a small menu under it; closes on a click outside or Escape. */
export function Popover({ trigger, children, align = "left", width }: {
  trigger: (open: boolean, toggle: () => void) => ReactNode;
  children: (close: () => void) => ReactNode;
  align?: "left" | "right";
  width?: number;
}) {
  const [open, setOpen] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const click = (e: MouseEvent) => !box.current?.contains(e.target as Node) && setOpen(false);
    const key = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    document.addEventListener("mousedown", click);
    document.addEventListener("keydown", key);
    return () => {
      document.removeEventListener("mousedown", click);
      document.removeEventListener("keydown", key);
    };
  }, [open]);
  return (
    <div className="pop-wrap" ref={box}>
      {trigger(open, () => setOpen((o) => !o))}
      {open && (
        <div className="pop" style={{ [align]: 0, top: "calc(100% + 6px)", width }}>
          {children(() => setOpen(false))}
        </div>
      )}
    </div>
  );
}

export function fmtBytes(n: number) {
  return n > 1e6 ? `${(n / 1e6).toFixed(1)} MB` : n > 1e3 ? `${Math.round(n / 1e3)} KB` : `${n} B`;
}

export function fmtWhen(t: number | string | null | undefined) {
  if (!t) return "";
  const d = typeof t === "number" ? new Date(t * 1000) : new Date(String(t).replace(" ", "T") + (String(t).includes("Z") || String(t).includes("+") ? "" : "Z"));
  const s = (Date.now() - d.getTime()) / 1000;
  if (s < 60) return "just now";
  if (s < 3600) return `${Math.round(s / 60)} min ago`;
  if (s < 86400) return `${Math.round(s / 3600)} h ago`;
  return d.toLocaleDateString(undefined, { day: "numeric", month: "short" });
}

/** "1 room", "3 rooms"; `many` for an irregular plural (ux-review C7). */
export const plural = (n: number, word: string, many?: string) => `${n.toLocaleString()} ${n === 1 ? word : many ?? `${word}s`}`;

/** A phrase joined into a sentence: its first word in lower case, unless it is an acronym ("BMS export" stays,
 * "One sheet per floor" becomes "one sheet per floor"). */
export const inSentence = (s: string) => s.replace(/^(\S+)/, (w) => (w.length > 1 && w === w.toUpperCase() ? w : w.toLowerCase()));

const ACRONYMS = new Set(["ahu", "vav", "fcu", "bms", "io", "hvac", "rtu", "ai", "pdf", "csv", "bacnet", "doas", "erv", "vfd"]);
/** A code name in words: "classify-vav-points" → "Classify VAV points" (ux-review C6). */
export function codeWords(slug: string): string {
  const words = slug.split(/[-_\s]+/).filter(Boolean).map((w) => (ACRONYMS.has(w.toLowerCase()) ? (w.toLowerCase() === "bacnet" ? "BACnet" : w.toUpperCase()) : w.toLowerCase()));
  const out = words.join(" ");
  return out.replace(/^[a-z]/, (c) => c.toUpperCase());
}
