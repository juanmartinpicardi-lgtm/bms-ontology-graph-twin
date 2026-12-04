// Asking for early access (PM_AUTH=firebase), at <app>/join: who you are and what you would test, then a ticket that
// says where the request stands. The admin answers on the Admin page (Requests) and sends the set-password link by
// hand: no email goes out, from the app or from Firebase (src/projectmodel/api/access.py).
// This browser keeps the request's token, so the page shows the ticket again on the next visit.
import { useCallback, useEffect, useState, type FormEvent, type ReactNode } from "react";
import { ArrowRight, Check, Pencil } from "lucide-react";
import { Spinner } from "../ui";
import { Wordmark } from "./Login";
import { JoinGraph } from "./JoinGraph";

type Ticket = {
  ref: string; email: string; name: string; note: string; status: "waiting" | "approved" | "declined";
  createdAt: string | null; question: string | null; answer: string | null;
};
const KEY = "pm.access";
const DOMAINS = /^[^\s@]+@(buildings\.)?honeywell\.com$/i;
const token = {
  get: () => { try { return localStorage.getItem(KEY) ?? ""; } catch { return ""; } },
  set: (t: string) => { try { if (t) localStorage.setItem(KEY, t); else localStorage.removeItem(KEY); } catch { /* private mode */ } },
};

async function call<T>(method: "GET" | "POST", path: string, body?: unknown): Promise<T> {
  const r = await fetch(path, { method, headers: { "Content-Type": "application/json", Accept: "application/json" }, body: body ? JSON.stringify(body) : undefined });
  const j = await r.json().catch(() => ({}));
  if (!r.ok) throw Object.assign(new Error(typeof j.detail === "string" ? j.detail : "The server didn't answer. Try again in a moment."), { status: r.status });
  return j as T;
}

/** The left half of the screen, shared with the page a signed-in person sees (pages/Collaborate.tsx): the pitch on
 * the band, with the knowledge graph turning behind it. `top` is the row above it (the mark and "Sign in" here). */
export function JoinStory({ top, caps }: { top?: ReactNode; caps: string }) {
  return (
    <section className="join-story">
      <JoinGraph />
      {top}
      <div className="join-caps">{caps}</div>
      <h1>We’re still early.<br /><em>Come build with us.</em></h1>
      <p className="join-lead">
        Graph Builder reads a project’s drawings, schedules, sequences and point lists into one reviewed knowledge graph,
        then writes the point schedule, the tests and the Niagara station from it. It still gets things wrong. We want
        the people who know buildings to find where.
      </p>
      <div className="join-pts">
        <div><small>01</small><div>Bring a real job<span>Your drawings, your naming, your controllers. See what it reads, and what it misses.</span></div></div>
        <div><small>02</small><div>Break it, then tell us<span>Talk to the agent or point at the screen. Every note lands with the people who build it.</span></div></div>
        <div><small>03</small><div>Leave your mark on the model<span>Your naming rules and equipment templates become part of what every project starts from.</span></div></div>
      </div>
      <div className="join-triple" aria-hidden="true"><b>AHU-2</b> <i>feeds</i> <b>VAV 1-2-81</b> <i>hasPoint</i> <b>Zone Air Temperature Sensor</b> · rule · 0.97</div>
    </section>
  );
}

function Steps({ t }: { t: Ticket }) {
  const at = t.status === "waiting" ? 1 : 2;
  const rows: [string, string][] = [
    ["Request sent", t.createdAt ? new Date(t.createdAt).toLocaleString(undefined, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" }) : ""],
    [t.status === "declined" ? "The admin looked at it" : "The admin looks at it", t.status === "waiting" ? "Usually within a working day" : ""],
    t.status === "declined" ? ["Not this time", "Early testing is small for now. You can ask again later."]
      : ["You get a link to set your password", t.status === "approved" ? "The admin sends it to you directly. It works once, for about an hour; ask for a new one if it runs out." : "The admin sends it to you directly. The app sends no email."],
  ];
  return (
    <ol className="join-steps">
      {rows.map(([title, sub], i) => (
        <li key={title} className={i < at || (i === at && t.status !== "waiting") ? "done" : i === at ? "now" : ""}>
          <i>{(i < at || (i === 2 && t.status === "approved")) && <Check size={11} />}</i>
          <div>{title}{sub && <span>{sub}</span>}</div>
        </li>
      ))}
    </ol>
  );
}

export function Join({ onSignIn }: { onSignIn: () => void }) {
  const [ticket, setTicket] = useState<Ticket | null>(null);
  const [loading, setLoading] = useState(() => !!token.get());
  const [editing, setEditing] = useState(false);
  const [email, setEmail] = useState("");
  const [name, setName] = useState("");
  const [note, setNote] = useState("");
  const [answer, setAnswer] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [badEmail, setBadEmail] = useState(false);

  const refresh = useCallback(async () => {
    const tk = token.get();
    if (!tk) return;
    try {
      setTicket(await call<Ticket>("GET", `/api/auth/access-request/${encodeURIComponent(tk)}`));
    } catch (e) {
      if ((e as { status?: number }).status === 404) { token.set(""); setTicket(null); }
    }
  }, []);
  useEffect(() => { void refresh().finally(() => setLoading(false)); }, [refresh]);
  // while it waits, the page asks again now and then, and when the tab comes back
  useEffect(() => {
    if (ticket?.status !== "waiting") return;
    const t = window.setInterval(refresh, 30_000);
    const onShow = () => { if (document.visibilityState === "visible") void refresh(); };
    document.addEventListener("visibilitychange", onShow);
    return () => { window.clearInterval(t); document.removeEventListener("visibilitychange", onShow); };
  }, [ticket?.status, refresh]);
  useEffect(() => { document.title = "Ask for early access · Graph Builder"; }, []);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    if (!editing && !DOMAINS.test(email.trim())) { setBadEmail(true); return; }
    setBusy(true);
    try {
      if (editing) {
        setTicket(await call<Ticket>("POST", `/api/auth/access-request/${encodeURIComponent(token.get())}`, { name, note }));
        setEditing(false);
      } else {
        const r = await call<Ticket & { token: string }>("POST", "/api/auth/access-request", { email, name, note });
        token.set(r.token);
        setTicket(r);
      }
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  };
  const reply = async () => {
    if (!answer.trim()) return;
    setBusy(true);
    try {
      setTicket(await call<Ticket>("POST", `/api/auth/access-request/${encodeURIComponent(token.get())}`, { answer }));
      setAnswer("");
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  };
  const again = () => { token.set(""); setTicket(null); setEditing(false); setEmail(""); setName(""); setNote(""); };

  const ok = ticket?.status === "approved", closed = ticket?.status === "declined";
  return (
    <main className="join">
      <JoinStory caps="Early access · for BMS engineers and developers" top={(
        <div className="row">
          <div className="auth-brand grow" aria-label="Graph Builder"><Wordmark /></div>
          <span className="xs mute">Have an account? <button className="link" type="button" onClick={onSignIn}>Sign in</button></span>
        </div>
      )} />

      <section className="join-form">
        <div className="card join-card">
          {loading ? <div className="auth-wait"><Spinner size={18} /><span>Looking for your request…</span></div>
            : ticket && !editing ? (
              <div className="col fade-in" style={{ gap: 16 }} aria-live="polite">
                <div className="row">
                  <span className="join-caps grow" style={{ margin: 0 }}>Request {ticket.ref}</span>
                  <span className={`badge ${ok ? "good" : closed ? "" : "accent"}`}>{ok ? "Approved" : closed ? "Closed" : "Waiting for the admin"}</span>
                </div>
                <h2>{ok ? "You’re in. Look out for your link." : closed ? "Not this time" : "You’re on the list"}</h2>
                <div className="join-kv">
                  <span>Who</span><span>{ticket.name} · {ticket.email}</span>
                  <span>You’d test</span><span>{ticket.note || <span className="mute">Didn’t say</span>}</span>
                </div>
                {ticket.question && (
                  <div className="note accent" style={{ display: "grid", gap: 8 }}>
                    <span><b>The admin asks:</b> {ticket.question}</span>
                    {ticket.answer ? <span className="mute">You said: {ticket.answer}</span> : ticket.status === "waiting" && (
                      <div className="row" style={{ gap: 8 }}>
                        <input className="input grow" value={answer} onChange={(e) => setAnswer(e.target.value)} placeholder="Your answer" aria-label="Your answer to the admin"
                          onKeyDown={(e) => { if (e.key === "Enter") void reply(); }} />
                        <button className="btn sm" type="button" disabled={busy || !answer.trim()} onClick={reply}>Reply</button>
                      </div>
                    )}
                  </div>
                )}
                <Steps t={ticket} />
                {error && <div className="note bad" role="alert">{error}</div>}
                <div className="row wrap" style={{ gap: 10 }}>
                  {ticket.status === "waiting" && (
                    <button className="btn sm" type="button" onClick={() => { setName(ticket.name); setNote(ticket.note); setEditing(true); }}><Pencil size={14} /> Change my request</button>
                  )}
                  {ok && <button className="btn primary sm" type="button" onClick={onSignIn}>Go to sign in</button>}
                  {closed && <button className="btn sm" type="button" onClick={again}>Ask again</button>}
                  <span className="xs mute">This page remembers your request on this browser.</span>
                </div>
              </div>
            ) : (
              <>
                <div className="col" style={{ gap: 6 }}>
                  <h2>{editing ? "Change your request" : "Ask for early access"}</h2>
                  <span className="mute">{editing ? `For ${ticket?.email}. The admin sees the new version.` : "Three fields. The admin answers, usually within a working day."}</span>
                </div>
                <form className="col" style={{ gap: 16 }} onSubmit={submit} noValidate>
                  {!editing && (
                    <label className="field">
                      Work email
                      <input className="input" type="email" autoComplete="email" autoFocus required value={email} aria-invalid={badEmail || undefined}
                        onChange={(e) => { setEmail(e.target.value); setBadEmail(false); }} placeholder="name@honeywell.com" />
                      {badEmail && <small className="join-err" role="alert">Use your @honeywell.com or @buildings.honeywell.com address.</small>}
                    </label>
                  )}
                  <label className="field">
                    Your name
                    <input className="input" autoComplete="name" value={name} onChange={(e) => setName(e.target.value)} placeholder="Last, First" maxLength={120} />
                  </label>
                  <label className="field">
                    What would you test?
                    <small className="mute">Optional. A job you have in mind, a part of the workflow, a tool you’d connect.</small>
                    <textarea className="input" rows={3} value={note} onChange={(e) => setNote(e.target.value)} maxLength={1000} placeholder="We have two hospital jobs starting in January…" />
                  </label>
                  {error && <div className="note bad" role="alert">{error}</div>}
                  <div className="row" style={{ gap: 8 }}>
                    <button className="btn primary join-go grow" type="submit" disabled={busy || (!editing && !email.trim())}>
                      {busy ? <Spinner size={14} /> : null}{editing ? "Save my request" : "Ask to join"}{!editing && !busy && <ArrowRight size={16} />}
                    </button>
                    {editing && <button className="btn ghost" type="button" onClick={() => { setEditing(false); setError(null); }}>Keep it as it was</button>}
                  </div>
                </form>
                <div className="xs mute join-foot">The app sends no email. The admin sends your link directly; with it you set your password.</div>
              </>
            )}
        </div>
      </section>
    </main>
  );
}
