// Removing a building from All projects. Typing its name confirms: a built building loses its graph and its twin
// (the source files stay, so it can be built again: projects.delete_site); a building in the guided setup loses
// the setup and every document uploaded to it, for good (api/setup.py delete).
import { useEffect, useRef, useState } from "react";
import { Trash2 } from "lucide-react";
import { Spinner } from "../../ui";

export type Removal = { kind: "project"; site: string; name: string; items: number } | { kind: "setup"; slug: string; name: string };

export function RemoveBuilding({ what, busy, error, onConfirm, onClose }: {
  what: Removal; busy: boolean; error?: string | null; onConfirm: () => void; onClose: () => void;
}) {
  const [typed, setTyped] = useState("");
  const field = useRef<HTMLInputElement>(null);
  useEffect(() => {
    field.current?.focus();
    const key = (e: KeyboardEvent) => e.key === "Escape" && !busy && onClose();
    document.addEventListener("keydown", key);
    return () => document.removeEventListener("keydown", key);
  }, [busy, onClose]);
  const ok = typed.trim() === what.name.trim();
  return (
    <div className="dlg-scrim" data-voice-via="press key Escape or Cancel: closes the dialog" onMouseDown={(e) => e.target === e.currentTarget && !busy && onClose()}>
      <form className="dlg fade-in" role="dialog" aria-modal="true" aria-labelledby="rb-title"
        onSubmit={(e) => { e.preventDefault(); if (ok && !busy) onConfirm(); }}>
        <div className="dlg-body">
          <Trash2 size={20} strokeWidth={1.6} className="dlg-icon" aria-hidden="true" />
          <div>
            <h2 id="rb-title">Remove {what.name}?</h2>
            {what.kind === "project" ? <>
              <p>This deletes its knowledge graph and digital twin: {what.items.toLocaleString()} points and equipment,
                their links, the review decisions and the notes.</p>
              <p className="mute small">The source files stay, so the building can be built again from them.</p>
            </> : <>
              <p>This deletes the guided setup and every document uploaded to it.</p>
              <p className="mute small">It can't be undone.</p>
            </>}
            <label className="dlg-label" htmlFor="rb-name">Type <b>{what.name}</b> to confirm</label>
            <input id="rb-name" ref={field} className="input" aria-label="Building name, to confirm" value={typed} autoComplete="off" spellCheck={false}
              onChange={(e) => setTyped(e.target.value)} />
            {error && <p className="dlg-error" role="alert">{error}</p>}
          </div>
        </div>
        <div className="dlg-actions">
          <button type="button" className="btn ghost" onClick={onClose} disabled={busy}>Cancel</button>
          <button type="submit" className="btn danger" disabled={!ok || busy}>{busy && <Spinner size={14} />} Remove building</button>
        </div>
      </form>
    </div>
  );
}
