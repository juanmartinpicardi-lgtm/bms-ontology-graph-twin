// What the agent's actions look like in the dock (D4): a receipt per screen action with Undo, a Confirm card per
// edit proposal, and a document opened over the page.
import { useEffect, useState } from "react";
import { Check, CircleAlert, CircleHelp, ExternalLink, Hourglass, Mic, Undo2, X } from "lucide-react";
import { pp, send } from "../api/client";
import type { ProposalCard } from "../api/types";
import { Spinner, humanClass } from "../ui";
import { useSaveAsRule } from "../memory/api";
import { SaveAsRule } from "../memory/SaveAsRule";
import "../memory/memory.css";
import { canUndo, type ActionReceipt } from "./actions";
import { describeWrite, type Pending } from "./screen";

export function ReceiptLine({ r, onUndo }: { r: ActionReceipt; onUndo: (r: ActionReceipt) => void }) {
  // a chain's step still running; a question back to the person (which one?); done up to a write that waits for a yes
  if (r.pending)
    return <div className="receipt pending" data-tool={r.tool}><Spinner size={12} /><span className="grow">{r.text}</span><em>working</em></div>;
  if (r.ask)
    return (
      <div className="receipt ask" data-tool={r.tool}>
        <CircleHelp size={12} />
        <span className="grow">{r.ask}</span>
      </div>
    );
  return (
    <div className={`receipt${r.ok ? "" : " bad"}${r.undone ? " undone" : ""}${r.needs_confirm ? " waits" : ""}`} data-tool={r.tool}>
      {r.needs_confirm ? <Hourglass size={12} /> : r.ok ? <Check size={12} /> : <CircleAlert size={12} />}
      <span className="grow">{r.ok ? r.text : `Could not ${r.tool.replace("_", " ")}: ${r.error}`}</span>
      <em title={r.latency_ms !== undefined ? "From the end of speech to the screen change" : "Time to change the screen"}>
        {r.latency_ms !== undefined ? `${(r.latency_ms / 1000).toFixed(1)} s after you spoke` : `${r.ms} ms`}
      </em>
      {r.ok && !r.undone && r.tool !== "undo" && !r.needs_confirm && canUndo(r.id) && (
        <button className="btn ghost sm" onClick={() => onUndo(r)} title="Go back to before this"><Undo2 size={12} /> Undo</button>
      )}
      {r.undone && <em>undone</em>}
    </div>
  );
}

const KIND: Record<string, string> = { add: "Add", remove: "Remove", swap_model: "Swap model", move_point: "Move point", rename: "Rename", add_point: "Add point" };

export function ProposalView({ p, onDecided }: { p: ProposalCard; onDecided: (p: ProposalCard) => void }) {
  const [busy, setBusy] = useState<"" | "confirm" | "reject">("");
  const [err, setErr] = useState("");
  const rule = useSaveAsRule(); // D5: the same edit confirmed twice asks "Save this as a rule?"
  useEffect(() => rule.take(p.asks), [p.asks, rule.take]);
  const decide = async (decision: "confirm" | "reject") => {
    setBusy(decision);
    setErr("");
    try {
      const r = await send<{ proposal: ProposalCard }>("POST", `${pp(p.project)}/proposals/${p.id}/decide`, { decision, via: "click" });
      onDecided(r.proposal);
    } catch (e) {
      setErr((e as Error).message);
    } finally {
      setBusy("");
    }
  };
  return (
    <div className={`proposal ${p.status}`} data-proposal={p.id}>
      <div className="row" style={{ gap: 6 }}>
        <span className="badge">{KIND[p.kind] ?? p.kind}</span>
        <b className="grow">{p.summary}</b>
      </div>
      <ul>
        {p.ops.slice(0, 6).map((o, i) => <li key={i}>{opText(o)}</li>)}
        {p.ops.length > 6 && <li>and {p.ops.length - 6} more</li>}
      </ul>
      {p.notes.map((n, i) => <div key={i} className="xs mute">{n}</div>)}
      <div className="xs mute">Proposed by the agent ({p.source === "voice" ? "voice" : "text"}, {p.method}, {Math.round(p.confidence * 100)}%) · waits in Review until a person decides</div>
      {p.status === "proposed" ? (
        <div className="row" style={{ gap: 6, marginTop: 6 }}>
          <button className="btn primary sm" onClick={() => decide("confirm")} disabled={!!busy}>{busy === "confirm" ? <Spinner size={12} /> : <Check size={13} />} Confirm</button>
          <button className="btn sm" onClick={() => decide("reject")} disabled={!!busy}>{busy === "reject" ? <Spinner size={12} /> : <X size={13} />} Reject</button>
          <span className="xs mute">or say “yes”</span>
        </div>
      ) : (
        <div className={`xs ${p.status === "confirmed" ? "good" : "mute"}`} style={{ marginTop: 4 }}>
          {p.status === "confirmed" ? "Confirmed" : "Rejected"} by {p.decided_by}
          {p.decided_via === "voice" && <> by voice <Mic size={11} /> “{p.heard}”</>}
          {p.decided_via === "text" && <> in the chat: “{p.heard}”</>}
        </div>
      )}
      <SaveAsRule asks={rule.asks} onDone={rule.done} />
      {err && <div className="note bad small">{err}</div>}
    </div>
  );
}

function opText(o: { op: string; [k: string]: any }): string {
  const short = (id: string) => String(id ?? "").replace(/^(eq|pt):/, "").split("/").pop();
  switch (o.op) {
    case "add_node": return `New ${o.kind} ${o.label} (${humanClass(String(o.class)).toLowerCase()})`;
    case "add_edge": return `${short(o.src)} ${o.rel} ${short(o.dst)}`;
    case "reject_node": return `Remove ${short(o.id)}`;
    case "set_label": return `${o.before} → ${o.label}`;
    case "set_attrs": return `${short(o.id)}: ${[o.before?.make, o.before?.model].filter(Boolean).join(" ") || "no model"} → ${[o.attrs.make, o.attrs.model].filter(Boolean).join(" ")}`;
    case "move_point": return `${short(o.point)}: ${short(o.from) ?? "nowhere"} → ${short(o.to)}`;
    default: return o.op;
  }
}

export function DocOverlay({ doc, onClose }: { doc: { url: string; name: string; page?: number }; onClose: () => void }) {
  return (
    <div className="doc-overlay" role="dialog" aria-label={doc.name}>
      <div className="row" style={{ gap: 8, padding: "8px 12px", borderBottom: "1px solid var(--line)" }}>
        <b className="grow ellipsis">{doc.name}{doc.page ? ` · page ${doc.page}` : ""}</b>
        <a className="btn ghost icon sm" href={doc.url} target="_blank" rel="noreferrer" title="Open in a new tab" aria-label="Open in a new tab"><ExternalLink size={14} /></a>
        <button className="btn ghost icon sm" onClick={onClose} title="Close" aria-label="Close"><X size={15} /></button>
      </div>
      <iframe src={doc.url} title={doc.name} />
    </div>
  );
}

/** What a voice (or typed) action started and holds until a yes: the same question a click path's confirm asks. */
export function HeldCard({ p, onDecide }: { p: Pending; onDecide: (yes: boolean) => void }) {
  return (
    <div className="proposal held" data-held={p.id} role="group" aria-label="Waiting for your yes">
      <div className="row" style={{ gap: 6 }}>
        <span className="badge warn">Waits for your yes</span>
        <b className="grow">{p.asked[0] || p.label}</b>
      </div>
      {p.held.length > 0 && (
        <ul>
          {p.held.slice(0, 4).map((h, i) => { const d = describeWrite(h); return <li key={i}>{d[0].toUpperCase() + d.slice(1)}</li>; })}
        </ul>
      )}
      <div className="xs mute">Nothing has changed yet. Say “yes” or “no”, or click.</div>
      <div className="row" style={{ gap: 6, marginTop: 8 }}>
        <button className="btn primary sm" onClick={() => onDecide(true)}><Check size={14} /> Confirm</button>
        <button className="btn ghost sm" onClick={() => onDecide(false)}><X size={14} /> Cancel</button>
      </div>
    </div>
  );
}
