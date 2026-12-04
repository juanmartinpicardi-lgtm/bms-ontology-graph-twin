// Admin › Requests: the people asking for access (web/src/auth/Join.tsx is their side). Approve does what Invite
// does: the account, and a set-password link to copy and send by hand. No email goes out.
// Keys: J and K move, A approves, D declines.
import { useEffect, useState } from "react";
import { useSearchParams } from "react-router";
import { Check } from "lucide-react";
import { useApp, useKeys } from "../../state";
import { ErrorNote, Loading, fmtWhen, plural } from "../../ui";
import { LinkNote } from "./LinkNote";
import { initials, sentLinks, useRequestActions, useRequests, waitWords, type AccessRequest } from "./accessRequests";
import "./admin.css";

export { useRequests } from "./accessRequests";

function Detail({ r, act, busy }: { r: AccessRequest; act: (what: "approve" | "decline" | "reopen" | "ask", text?: string) => void; busy: boolean }) {
  const [asking, setAsking] = useState(false);
  const [q, setQ] = useState("");
  useEffect(() => { setAsking(false); setQ(""); }, [r.id]);
  const sent = sentLinks.get(r.id);
  return (
    <section className="card fade-in">
      <div className="card-head req-head">
        <span className="req-avatar lg" aria-hidden="true">{initials(r.name)}</span>
        <div className="grow" style={{ minWidth: 0 }}>
          <div className="req-name">{r.name}</div>
          <div className="small mute ellipsis">{r.email}</div>
        </div>
        <span className="badge good"><Check size={12} /> Honeywell address</span>
        <span className="xs mute">{r.ref} · asked {fmtWhen(r.createdAt)}</span>
      </div>
      <div className="col" style={{ padding: 16, gap: 16 }}>
        <div className="col" style={{ gap: 6 }}>
          <span className="panel-title">What they’d test</span>
          {r.note ? <blockquote className="req-quote">{r.note}</blockquote> : <span className="mute">Didn’t say. You can ask.</span>}
        </div>
        <div className="req-kv">
          <span>Already in</span><span>{plural(r.sameDomain, "person", "people")} from {r.domain}</span>
          {r.account && r.status === "waiting" && <><span>This address</span><span>already has an account ({r.account === "active" ? "active" : r.account === "invited" ? "invited, no password yet" : "disabled"}). Approving makes a new password link for it.</span></>}
        </div>
        {r.question && (
          <div className="note" style={{ display: "grid", gap: 4 }}>
            <span>You asked: {r.question}</span>
            <span className={r.answer ? "" : "mute"}>{r.answer ? `They said: ${r.answer}` : "No answer yet. They see your question on their request page."}</span>
          </div>
        )}
        {r.status === "approved" && (sent
          ? <LinkNote email={r.email} name={r.name} sent={sent} />
          : <div className="note">Approved{r.decidedBy ? ` by ${r.decidedBy}` : ""} {fmtWhen(r.decidedAt)}. If they need a link again, use New password link on the People tab.</div>)}
        {r.status === "declined" && <div className="note">Declined {fmtWhen(r.decidedAt)}. They see “Not this time” on their request page.</div>}
        {r.status === "waiting" && asking && (
          <div className="row" style={{ gap: 8 }}>
            <input className="input grow" autoFocus value={q} onChange={(e) => setQ(e.target.value)} maxLength={500} placeholder="A question they see on their request page" aria-label="Your question"
              onKeyDown={(e) => { if (e.key === "Enter" && q.trim()) { act("ask", q); setAsking(false); } if (e.key === "Escape") setAsking(false); }} />
            <button className="btn sm" disabled={!q.trim() || busy} onClick={() => { act("ask", q); setAsking(false); }}>Send the question</button>
          </div>
        )}
        <div className="row wrap req-actions">
          {r.status === "waiting" ? (
            <>
              <button className="btn primary" disabled={busy} onClick={() => act("approve")}><Check size={15} /> Approve <span className="kbd">A</span></button>
              <button className="btn" disabled={busy} onClick={() => setAsking(true)}>Ask a question</button>
              <span className="grow" />
              <button className="btn ghost" disabled={busy} onClick={() => act("decline")}>Decline <span className="kbd">D</span></button>
            </>
          ) : (
            <>
              <span className="grow" />
              <button className="btn ghost sm" disabled={busy} onClick={() => act("reopen")}
                title={r.status === "approved" ? "Takes the approval back while they have not set a password" : "The request waits again"}>
                {r.status === "approved" ? "Take the approval back" : "Reopen"}
              </button>
            </>
          )}
        </div>
      </div>
    </section>
  );
}

export function Requests() {
  const { toast } = useApp();
  const box = useRequests(true);
  const actions = useRequestActions();
  const [params, setParams] = useSearchParams();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const list = box.data?.requests ?? [];
  const sel = list.find((r) => r.id === params.get("sel")) ?? list[0] ?? null;
  const pick = (id: string) => setParams({ tab: "requests", sel: id }, { replace: true });

  const act = async (what: "approve" | "decline" | "reopen" | "ask", text?: string, r: AccessRequest | null = sel) => {
    if (!r || busy) return;
    setBusy(true);
    setError(null);
    try {
      if (what === "approve") {
        await actions.approve(r);
        toast(`${r.name} is invited. Their link is ready to send.`, { label: "Undo", run: () => void act("reopen", undefined, r) });
      } else if (what === "decline") {
        await actions.decline(r);
        toast(`${r.name}’s request is declined.`, { label: "Undo", run: () => void act("reopen", undefined, r) });
      } else if (what === "reopen") {
        await actions.reopen(r);
        toast(`${r.name}’s request waits again.`);
      } else if (text?.trim()) {
        await actions.ask(r, text.trim());
        toast("They’ll see it on their request page.");
      }
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  };
  const waiting = list.filter((r) => r.status === "waiting");
  const approveAll = async () => {
    if (!confirm(`Invite all ${waiting.length} people who are waiting? You then send each of them their link.`)) return;
    setBusy(true);
    setError(null);
    try {
      for (const r of waiting) await actions.approve(r);
      toast("Everyone waiting is invited. Open each one to copy their link.");
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  };
  const move = (d: number) => {
    const i = list.findIndex((r) => r.id === sel?.id);
    const to = list[Math.max(0, Math.min(list.length - 1, i + d))];
    if (to) pick(to.id);
  };
  useKeys({
    j: () => move(1), k: () => move(-1),
    a: () => { if (sel?.status === "waiting") void act("approve"); },
    d: () => { if (sel?.status === "waiting") void act("decline"); },
  }, [sel?.id, sel?.status, list.length, busy]);

  if (box.error) return <ErrorNote error={box.error} />;
  if (box.isLoading) return <Loading what="Reading who asked for access" shape="table" />;
  return (
    <div style={{ display: "grid", gap: 16, alignContent: "start" }}>
      <div className="req-stats">
        <div className="card req-stat"><span className="panel-title">Waiting</span><b>{box.data!.waiting}</b></div>
        <div className="card req-stat"><span className="panel-title">Approved this week</span><b>{box.data!.approvedThisWeek}</b></div>
        <div className="card req-stat"><span className="panel-title">Usual wait</span><b>{waitWords(box.data!.usualWaitS)}</b></div>
      </div>
      {!!error && <ErrorNote error={error} />}
      <div className="req-inbox">
        <section className="card">
          <div className="card-head"><h3 className="grow">Requests</h3>
            <button className="btn ghost sm" disabled={waiting.length < 2 || busy} onClick={approveAll}>Approve all {waiting.length > 1 ? waiting.length : ""}</button>
          </div>
          <div role="listbox" aria-label="People asking for access">
            {list.map((r) => (
              <button key={r.id} role="option" aria-selected={r.id === sel?.id} aria-label={`${r.name}, ${r.status}`} className={`req-row${r.id === sel?.id ? " on" : ""}${r.status === "waiting" ? "" : " gone"}`} onClick={() => pick(r.id)}>
                <span className="req-avatar" aria-hidden="true">{initials(r.name)}</span>
                <span className="grow" style={{ minWidth: 0 }}>
                  <span className="ellipsis" style={{ display: "block" }}>{r.name}</span>
                  <span className="xs mute ellipsis" style={{ display: "block" }}>{r.note || r.email}</span>
                </span>
                {r.status === "waiting"
                  ? <span className="xs mute" style={{ whiteSpace: "nowrap" }}>{r.answer ? "answered · " : ""}{fmtWhen(r.createdAt)}</span>
                  : <span className={`badge${r.status === "approved" ? " warn" : ""}`}>{r.status === "approved" ? "Invited" : "Declined"}</span>}
              </button>
            ))}
            {!list.length && <div className="req-row mute" style={{ cursor: "default" }}>No one has asked yet.</div>}
          </div>
          <div className="row xs mute" style={{ padding: "8px 12px", gap: 6 }}>
            <span className="kbd">J</span><span className="kbd">K</span> move <span className="kbd">A</span> approve <span className="kbd">D</span> decline
          </div>
        </section>
        {sel ? <Detail key={sel.id} r={sel} act={act} busy={busy} />
          : <div className="card mute" style={{ padding: 16 }}>No one is waiting. New requests show up here and on the bell, from the page at /join.</div>}
      </div>
    </div>
  );
}
