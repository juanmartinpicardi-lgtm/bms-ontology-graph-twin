// The admin's bell in the top bar: who is asking for access and what feedback is new, one click from an answer.
// Shown to the admin only. A request that arrives while the app is open also raises a toast with Approve on it.
import { useEffect, useRef } from "react";
import { useNavigate } from "react-router";
import { Bell as BellIcon, Check } from "lucide-react";
import { useApp } from "../../state";
import { Popover } from "../../ui";
import { useMe } from "../../auth/ShellParts";
import { useAuth } from "../../auth/AuthGate";
import { useMyFeedback } from "../../feedback/state";
import { initials, useRequestActions, useRequests, type AccessRequest } from "./accessRequests";
import "./admin.css";

export function Bell() {
  const me = useMe();
  const { firebase } = useAuth();
  const admin = !!me.data?.admin && firebase;
  const box = useRequests(admin);
  const fb = useMyFeedback();
  const act = useRequestActions();
  const { toast } = useApp();
  const nav = useNavigate();
  const waiting = (box.data?.requests ?? []).filter((r) => r.status === "waiting");
  const fresh = fb.data?.admin ? fb.data.new : 0;

  const approve = async (r: AccessRequest) => {
    try {
      await act.approve(r);
      toast(`${r.name} is invited. Copy their link from Admin › Requests.`, { label: "Open", run: () => nav(`/admin?tab=requests&sel=${encodeURIComponent(r.id)}`) });
    } catch (e) {
      toast(`Not approved: ${(e as Error).message}`);
    }
  };
  // someone asked while the app was open
  const known = useRef<Set<string> | null>(null);
  useEffect(() => {
    if (!box.data) return;
    const ids = new Set(waiting.map((r) => r.id));
    if (known.current) for (const r of waiting) if (!known.current.has(r.id)) toast(`${r.name} is asking for access.`, { label: "Approve", run: () => void approve(r) });
    known.current = ids;
  }, [box.data]); // eslint-disable-line react-hooks/exhaustive-deps

  if (!admin && !fb.data?.admin) return null;
  const n = waiting.length + fresh;
  return (
    <Popover align="right" width={340} trigger={(open, toggle) => (
      <button className="btn ghost icon bell" onClick={toggle} aria-expanded={open} title={n ? `${waiting.length} asking for access, ${fresh} new feedback` : "Nothing is waiting for you"}
        aria-label={n ? `Notifications: ${n} waiting` : "Notifications"}>
        <BellIcon size={17} />{!!n && <span className="bell-n">{n}</span>}
      </button>
    )}>
      {(close) => (
        <>
          <div className="row" style={{ padding: "6px 10px" }}><span className="panel-title grow">Asking for access</span><span className="count">{waiting.length}</span></div>
          {waiting.slice(0, 5).map((r) => (
            <div key={r.id} className="bell-card">
              <div className="row" style={{ gap: 10 }}>
                <span className="req-avatar">{initials(r.name)}</span>
                <div className="grow" style={{ minWidth: 0 }}><div className="ellipsis">{r.name}</div><div className="xs mute ellipsis">{r.email}</div></div>
              </div>
              {r.note && <div className="small">{r.note.length > 140 ? `${r.note.slice(0, 140)}…` : r.note}</div>}
              <div className="row" style={{ gap: 6 }}>
                <button className="btn primary sm" onClick={() => { close(); void approve(r); }}><Check size={14} /> Approve</button>
                <button className="btn ghost sm" onClick={() => { close(); nav(`/admin?tab=requests&sel=${encodeURIComponent(r.id)}`); }}>Open</button>
              </div>
            </div>
          ))}
          {!waiting.length && <div className="pop-item mute" aria-disabled="true">No one is waiting.</div>}
          {waiting.length > 5 && <button className="pop-item" onClick={() => { close(); nav("/admin?tab=requests"); }}>All {waiting.length} requests</button>}
          <div className="pop-sep" />
          <button className="pop-item" onClick={() => { close(); nav("/feedback?tab=inbox"); }}>
            <span className="grow">{fresh ? `${fresh} new feedback from testers` : "No new feedback"}</span>{!!fresh && <span className="count">{fresh}</span>}
          </button>
        </>
      )}
    </Popover>
  );
}
