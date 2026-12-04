// “Come build with us”, for someone who already has access (at /join, where a signed-out person asks for access:
// auth/Join.tsx). The same screen: the story on the left with the graph turning behind it. On the right, in place of
// the email, a couple of lines on how they would like to help, and the ways they tick (src/projectmodel/api/collab.py).
// One offer per person; they can change it or take it back. The admin also gets "Who offered" (admin/Offers.tsx).
import { useEffect, useState, type FormEvent } from "react";
import { useSearchParams } from "react-router";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowRight, Check, Pencil } from "lucide-react";
import { get, send } from "../api/client";
import { useApp, usePublishScreen } from "../state";
import { ErrorNote, Spinner, fmtWhen } from "../ui";
import { Page } from "../shell/PageLayout";
import { JoinStory } from "../auth/Join";
import { OFFER_BADGE, Offers, type Offer } from "./admin/Offers";
import "../auth/auth.css";

type Mine = { mine: Offer | null; ways: Record<string, string>; admin: boolean; new: number };
const STAND: Record<string, string> = { New: "Sent", Seen: "Seen by the team", "In touch": "We’re in touch", "Not now": "Not right now" };

function Form({ data }: { data: Mine }) {
  const qc = useQueryClient();
  const { toast } = useApp();
  const mine = data.mine;
  const [editing, setEditing] = useState(false);
  const [note, setNote] = useState("");
  const [ways, setWays] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const run = async (f: () => Promise<unknown>, said: string) => {
    setBusy(true);
    setError(null);
    try {
      await f();
      await qc.invalidateQueries({ queryKey: ["collab"] });
      setEditing(false);
      toast(said);
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  };
  const submit = (e: FormEvent) => { e.preventDefault(); void run(() => send("POST", "/api/collab", { note, ways }), "Thank you. Your note is with the product team."); };
  const takeBack = () => { if (confirm("Take your note back? The product team no longer sees it.")) void run(() => send("DELETE", "/api/collab"), "Your note is taken back."); };

  if (mine && !editing) {
    return (
      <div className="col fade-in" style={{ gap: 16 }} aria-live="polite">
        <div className="row">
          <span className="join-caps grow" style={{ margin: 0 }}>Your note · {fmtWhen(mine.updated_at)}</span>
          <span className={`badge ${OFFER_BADGE[mine.status] ?? ""}`}>{mine.status === "New" && <Check size={12} />}{STAND[mine.status] ?? mine.status}</span>
        </div>
        <h2>Thank you. We have your note.</h2>
        <div className="join-kv">
          <span>You said</span><span style={{ whiteSpace: "pre-wrap" }}>{mine.note}</span>
          {!!mine.ways.length && <><span>You’d help by</span><span>{mine.ways.map((w) => data.ways[w] ?? w).join(" · ")}</span></>}
        </div>
        {mine.reply
          ? <div className="note accent" style={{ display: "grid", gap: 4 }}><b>The product team answered</b><span style={{ whiteSpace: "pre-wrap" }}>{mine.reply}</span></div>
          : <span className="mute">The product team reads every note. Their answer shows here; the app sends no email.</span>}
        {!!error && <ErrorNote error={error} />}
        <div className="row wrap" style={{ gap: 10 }}>
          <button className="btn sm" type="button" disabled={busy} onClick={() => { setNote(mine.note); setWays(mine.ways); setEditing(true); }}><Pencil size={14} /> Change my note</button>
          <button className="btn ghost sm" type="button" disabled={busy} onClick={takeBack}>Take it back</button>
        </div>
      </div>
    );
  }
  return (
    <>
      <div className="col" style={{ gap: 6 }}>
        <h2>{editing ? "Change your note" : "Tell us how you’d like to help"}</h2>
        <span className="mute">A couple of lines is enough. They go to the product team, with your name.</span>
      </div>
      <form className="col" style={{ gap: 16 }} onSubmit={submit}>
        <div className="field" role="group" aria-label="How you would help">
          How would you help?
          <small className="mute">Optional. Tick any that fit.</small>
          <div className="join-ways">
            {Object.entries(data.ways).map(([k, label]) => {
              const on = ways.includes(k);
              return (
                <button key={k} type="button" className={`chip${on ? " on" : ""}`} aria-pressed={on} onClick={() => setWays((w) => (on ? w.filter((x) => x !== k) : [...w, k]))}>
                  {on && <Check size={13} />}{label}
                </button>
              );
            })}
          </div>
        </div>
        <label className="field">
          In your words
          <textarea className="input" rows={5} required autoFocus value={note} onChange={(e) => setNote(e.target.value)} maxLength={1000}
            placeholder="I run controls on two hospital jobs. I’d try it on one, and share our point naming standard…" />
        </label>
        {!!error && <ErrorNote error={error} />}
        <div className="row" style={{ gap: 8 }}>
          <button className="btn primary join-go grow" type="submit" disabled={busy || !note.trim()}>
            {busy ? <Spinner size={14} /> : null}{editing ? "Save my note" : "Send it"}{!editing && !busy && <ArrowRight size={16} />}
          </button>
          {editing && <button className="btn ghost" type="button" onClick={() => { setEditing(false); setError(null); }}>Keep it as it was</button>}
        </div>
      </form>
      <div className="xs mute join-foot">The app sends no email. The team’s answer shows on this page.</div>
    </>
  );
}

export function Collaborate() {
  const [params, setParams] = useSearchParams();
  const q = useQuery({ queryKey: ["collab", "mine"], queryFn: () => get<Mine>("/api/collab") });
  const admin = !!q.data?.admin;
  const tab = admin && params.get("tab") === "offers" ? "offers" : "mine";
  usePublishScreen({ page: "join", title: "Come build with us", view: { tab, sent: !!q.data?.mine } });
  useEffect(() => { if (!admin && q.data && params.get("tab")) setParams({}, { replace: true }); }, [admin, q.data, params, setParams]);
  return (
    <Page
      subtabs={admin ? (
        <div className="pl-subrow">
          <div className="seg" role="tablist" aria-label="Come build with us">
            <button role="tab" aria-selected={tab === "mine"} className={tab === "mine" ? "on" : ""} onClick={() => setParams({}, { replace: true })}>The page</button>
            <button role="tab" aria-selected={tab === "offers"} className={tab === "offers" ? "on" : ""} onClick={() => setParams({ tab: "offers" }, { replace: true })}>
              Who offered {!!q.data?.new && <span className="count">{q.data.new}</span>}
            </button>
          </div>
        </div>
      ) : undefined}
    >
      {tab === "offers" ? <Offers /> : (
        <div className="join in-app">
          <JoinStory caps="You’re in · now help shape it" />
          <section className="join-form">
            <div className="card join-card">
              {q.error ? <ErrorNote error={q.error} /> : !q.data ? <div className="auth-wait"><Spinner size={18} /><span>Looking for your note…</span></div> : <Form data={q.data} />}
            </div>
          </section>
        </div>
      )}
    </Page>
  );
}
