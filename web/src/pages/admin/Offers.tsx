// The admin's side of “Come build with us” (pages/Collaborate.tsx is the person's side): who offered to help, how,
// and where each offer stands. Shown on Admin › Build with us and, for the admin, on the page itself.
// Opening a new offer marks it Seen. An answer shows on the person's page; no email goes out.
import { useEffect, useState } from "react";
import { useSearchParams } from "react-router";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { get, send } from "../../api/client";
import { useApp } from "../../state";
import { ErrorNote, Loading, fmtWhen } from "../../ui";
import { initials } from "./accessRequests";
import "./admin.css";

export type Offer = {
  id: string; person: string; name: string; note: string; ways: string[]; status: string; reply: string;
  created_at: string; updated_at: string;
};
export type OfferBox = { offers: Offer[]; statuses: string[]; ways: Record<string, string>; counts: Record<string, number>; by_way: Record<string, number> };
export const OFFER_BADGE: Record<string, string> = { New: "accent", Seen: "", "In touch": "good", "Not now": "" };

export const useOffers = (on: boolean) => useQuery({
  queryKey: ["collab", "inbox"], queryFn: () => get<OfferBox>("/api/collab/inbox"), enabled: on, refetchInterval: 30_000,
});

function Detail({ o, ways, statuses }: { o: Offer; ways: Record<string, string>; statuses: string[] }) {
  const qc = useQueryClient();
  const { toast } = useApp();
  const [reply, setReply] = useState(o.reply);
  const [busy, setBusy] = useState(false);
  const put = async (body: { status?: string; reply?: string }, said?: string) => {
    setBusy(true);
    try {
      await send("POST", `/api/collab/${encodeURIComponent(o.id)}`, body);
      await qc.invalidateQueries({ queryKey: ["collab"] });
      if (said) toast(said);
    } catch (e) {
      toast(`That did not go through: ${(e as Error).message}`);
    } finally {
      setBusy(false);
    }
  };
  // the admin opening it is the team seeing it
  useEffect(() => { if (o.status === "New") void put({ status: "Seen" }); /* eslint-disable-next-line react-hooks/exhaustive-deps */ }, [o.id]);
  return (
    <section className="card fade-in">
      <div className="card-head req-head">
        <span className="req-avatar lg" aria-hidden="true">{initials(o.name)}</span>
        <div className="grow" style={{ minWidth: 0 }}>
          <div className="req-name">{o.name}</div>
          <div className="small mute ellipsis">{o.person}</div>
        </div>
        <span className="xs mute">offered {fmtWhen(o.updated_at)}</span>
      </div>
      <div className="col" style={{ padding: 16, gap: 16 }}>
        <div className="col" style={{ gap: 6 }}>
          <span className="panel-title">How they’d like to help</span>
          <blockquote className="req-quote">{o.note}</blockquote>
          {!!o.ways.length && <div className="row wrap" style={{ gap: 6 }}>{o.ways.map((w) => <span key={w} className="badge">{ways[w] ?? w}</span>)}</div>}
        </div>
        <div className="col" style={{ gap: 6 }}>
          <span className="panel-title">Where it stands</span>
          <div className="seg" role="radiogroup" aria-label="Where this offer stands">
            {statuses.map((s) => (
              <button key={s} role="radio" aria-checked={o.status === s} className={o.status === s ? "on" : ""} disabled={busy} onClick={() => void put({ status: s })}>{s}</button>
            ))}
          </div>
        </div>
        <label className="field">
          Your answer
          <small className="mute">They see it on their “Come build with us” page. No email goes out.</small>
          <textarea className="input" rows={3} maxLength={1000} value={reply} onChange={(e) => setReply(e.target.value)} placeholder="Thanks. Could we look at your January job together next week?" />
        </label>
        <div className="row req-actions">
          <button className="btn primary" disabled={busy || reply.trim() === o.reply} onClick={() => void put({ reply, status: o.status === "Not now" ? o.status : "In touch" }, `${o.name} sees your answer on their page.`)}>
            {o.reply ? "Change the answer" : "Send the answer"}
          </button>
        </div>
      </div>
    </section>
  );
}

export function Offers() {
  const box = useOffers(true);
  const [params, setParams] = useSearchParams();
  if (box.error) return <ErrorNote error={box.error} />;
  if (box.isLoading || !box.data) return <Loading what="Reading who offered to help" shape="table" />;
  const { offers, counts, ways, by_way, statuses } = box.data;
  const sel = offers.find((o) => o.id === params.get("sel")) ?? offers[0] ?? null;
  const pick = (id: string) => setParams((p) => { p.set("sel", id); return p; }, { replace: true });
  return (
    <div style={{ display: "grid", gap: 16, alignContent: "start" }}>
      <div className="req-stats">
        <div className="card req-stat"><span className="panel-title">Offers</span><b>{offers.length}</b></div>
        <div className="card req-stat"><span className="panel-title">New</span><b>{counts.New ?? 0}</b></div>
        <div className="card req-stat"><span className="panel-title">In touch</span><b>{counts["In touch"] ?? 0}</b></div>
      </div>
      <section className="card offer-ways" aria-label="How people would help">
        {Object.entries(ways).map(([k, label]) => {
          const n = by_way[k] ?? 0;
          return (
            <div key={k}>
              <span className="ellipsis">{label}</span>
              <div className="meter"><i style={{ width: offers.length ? `${(n / offers.length) * 100}%` : 0 }} /></div>
              <b>{n}</b>
            </div>
          );
        })}
      </section>
      <div className="req-inbox">
        <section className="card">
          <div className="card-head"><h3 className="grow">Who offered</h3></div>
          <div role="listbox" aria-label="People who offered to help">
            {offers.map((o) => (
              <button key={o.id} role="option" aria-selected={o.id === sel?.id} aria-label={`${o.name}, ${o.status}`} className={`req-row${o.id === sel?.id ? " on" : ""}${o.status === "Not now" ? " gone" : ""}`} onClick={() => pick(o.id)}>
                <span className="req-avatar" aria-hidden="true">{initials(o.name)}</span>
                <span className="grow" style={{ minWidth: 0 }}>
                  <span className="ellipsis" style={{ display: "block" }}>{o.name}</span>
                  <span className="xs mute ellipsis" style={{ display: "block" }}>{o.note}</span>
                </span>
                <span className={`badge ${OFFER_BADGE[o.status] ?? ""}`}>{o.status}</span>
              </button>
            ))}
            {!offers.length && <div className="req-row mute" style={{ cursor: "default" }}>No one has offered yet.</div>}
          </div>
        </section>
        {sel ? <Detail key={sel.id} o={sel} ways={ways} statuses={statuses} />
          : <div className="card mute" style={{ padding: 16 }}>Offers show up here when someone fills in “Come build with us”, in their account menu.</div>}
      </div>
    </div>
  );
}
