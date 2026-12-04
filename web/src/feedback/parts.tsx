// The small pieces the feedback screens share: the mode's icon, a kind badge, the screen a note was made on, files.
import { useRef } from "react";
import { useNavigate } from "react-router";
import { Download, FileText, Paperclip, X } from "lucide-react";
import { fmtBytes } from "../ui";
import { KINDS, type FbFile, type FbScreen, type Kind, type Pin } from "./state";

/** Feedback mode's mark: a viewfinder around a spark ("what is on screen, noted"). Not an arrow, not a speech bubble. */
export function FocusIcon({ size = 16 }: { size?: number }) {
  return (
    <svg className="fb-ic" width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M4 9V5h4M16 5h4v4M20 15v4h-4M8 19H4v-4" />
      <path d="M12 8.5l1 2.5 2.5 1-2.5 1-1 2.5-1-2.5-2.5-1 2.5-1z" fill="currentColor" stroke="none" />
    </svg>
  );
}

const KIND_BADGE: Record<Kind, string> = { Idea: "accent", Problem: "bad", Question: "warn", Praise: "good", Note: "" };

/** What kind of point it is. With `onChange` it is a small menu, so the person can correct the agent's guess. */
export function KindBadge({ kind, onChange }: { kind: Kind; onChange?: (k: Kind) => void }) {
  if (!onChange) return <span className={`badge ${KIND_BADGE[kind] ?? ""}`}>{kind}</span>;
  return (
    <select className={`fb-kind badge ${KIND_BADGE[kind] ?? ""}`} value={kind} aria-label="What kind of point this is" onChange={(e) => onChange(e.target.value as Kind)}>
      {KINDS.map((k) => <option key={k} value={k}>{k}</option>)}
    </select>
  );
}

/** The screen a note was made on, drawn as the app's frame in small: where the page was, where the person pointed,
 *  and a way back to it. The words under it are what the page told the agent it was showing. */
export function ScreenCard({ screen, pin, n, onGo }: { screen: FbScreen | null; pin?: Pin | null; n?: number; onGo?: () => void }) {
  const nav = useNavigate();
  if (!screen) return <div className="fb-shot none" aria-hidden="true">{n != null && <span className="fb-num">{n}</span>}</div>;
  const bits = [screen.setup_step?.label, screen.document?.label, screen.floor?.label, screen.focus?.label, ...screen.selection.slice(0, 2).map((s) => s.label)].filter(Boolean);
  return (
    <button className="fb-shot" type="button" title={`Open ${screen.project_name ? `${screen.project_name} › ` : ""}${screen.title}`}
      aria-label={`Open the screen this note was made on: ${screen.title}`} onClick={() => { onGo?.(); nav(screen.path); }}>
      <i className="fb-shot-top" /><i className="fb-shot-rail" />
      <span className="fb-shot-page">
        <b>{screen.title}</b>
        {bits.slice(0, 2).map((b, i) => <em key={i}>{b}</em>)}
      </span>
      {pin && <i className="fb-shot-pin" style={{ left: `${pin.x * 100}%`, top: `${pin.y * 100}%` }} />}
      {n != null && <span className="fb-num">{n}</span>}
    </button>
  );
}

export function FileRow({ f, href, onRemove, children }: { f: FbFile; href?: string; onRemove?: () => void; children?: React.ReactNode }) {
  return (
    <div className="fb-file">
      <FileText size={15} aria-hidden="true" />
      <span className="grow ellipsis" title={f.name}>{f.name}</span>
      <span className="xs mute">{fmtBytes(f.size)}</span>
      {children}
      {href && <a className="btn ghost icon sm" href={href} download={f.name} title={`Download ${f.name}`} aria-label={`Download ${f.name}`}><Download size={14} /></a>}
      {onRemove && <button className="btn ghost icon sm" type="button" onClick={onRemove} title={`Remove ${f.name}`} aria-label={`Remove ${f.name}`}><X size={14} /></button>}
    </div>
  );
}

/** A button that opens the computer's file picker: any file. */
export function PickFiles({ onFiles, children, className = "btn sm", label }: { onFiles: (f: File[]) => void; children?: React.ReactNode; className?: string; label: string }) {
  const input = useRef<HTMLInputElement>(null);
  return (
    <>
      <input ref={input} type="file" multiple hidden aria-label={label} onChange={(e) => { onFiles([...(e.target.files ?? [])]); e.target.value = ""; }} />
      <button className={className} type="button" onClick={() => input.current?.click()} title={label} aria-label={label}>{children ?? <Paperclip size={15} />}</button>
    </>
  );
}

export const mmss = (s: number) => `${String(Math.floor(s / 60)).padStart(2, "0")}:${String(Math.floor(s % 60)).padStart(2, "0")}`;
