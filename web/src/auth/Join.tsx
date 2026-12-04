// Asking for early access (PM_AUTH=firebase), at <app>/join: who you are and what you would test, then a ticket that
// says where the request stands. The admin answers on the Admin page (Requests) and sends the set-password link by
// hand: no email goes out, from the app or from Firebase (src/projectmodel/api/access.py).
// This browser keeps the request's token, so the page shows the ticket again on the next visit.
import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import { ArrowRight, Check, Pencil } from "lucide-react";
import { Spinner } from "../ui";
import { Wordmark } from "./Login";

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

/** The story's background: a knowledge graph. A building, its units, their zones, their points; facts travel out. */
function GraphCanvas() {
  const ref = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const cv = ref.current;
    const g = cv?.getContext("2d");
    if (!cv || !g) return;
    type N = { label: string; lvl: number; a: number; parent: N | null; ph: number; hot: number; p: [number, number] };
    const nodes: N[] = [], edges: [N, N][] = [], pulses: { path: N[]; k: number }[] = [];
    const add = (label: string, lvl: number, parent: N | null, a: number) => {
      const n: N = { label, lvl, a, parent, ph: Math.random() * 6.3, hot: 0, p: [0, 0] };
      nodes.push(n);
      if (parent) edges.push([parent, n]);
      return n;
    };
    const root = add("Alpha", 0, null, 0);
    const sub = [["VAV 1-1", "VAV 1-2", "VAV 1-3", "VAV 1-4"], ["VAV 2-1", "VAV 2-2", "VAV 2-3", "VAV 2-4"], ["VAV 3-1", "VAV 3-2", "VAV 3-3", "VAV 3-4"], ["P-1", "P-2", "CT-1", "HX-1"]];
    ["AHU-1", "AHU-2", "AHU-3", "CH-1"].forEach((t, i) => {
      const a0 = -2.72 + i * 0.77, e = add(t, 1, root, a0);
      sub[i].forEach((u, j) => {
        const a1 = a0 + (j - 1.5) * 0.18, n = add(u, 2, e, a1);
        [0, 1].forEach((k) => add("", 3, n, a1 + (k - 0.5) * 0.085));
      });
    });
    const leaves = nodes.filter((n) => n.lvl === 3);
    const RAD = [0, 0.3, 0.62, 0.86];
    const C: Record<string, string> = {};
    let W = 0, H = 0, t = 0, last = performance.now(), next = 0, raf = 0;
    const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
    const size = () => {
      const d = Math.min(2, devicePixelRatio || 1);
      W = cv.clientWidth; H = cv.clientHeight;
      cv.width = W * d; cv.height = H * d;
      g.setTransform(d, 0, 0, d, 0, 0);
      const s = getComputedStyle(document.documentElement);
      for (const k of ["--line-strong", "--line", "--accent", "--text-2", "--faint", "--surface"]) C[k] = s.getPropertyValue(k).trim();
    };
    const pos = (n: N): [number, number] => {
      const R = Math.min(W * 0.5, H * 1.02) * RAD[n.lvl];
      return [W * 0.5 + Math.cos(n.a) * R * 1.5 + Math.sin(t * 0.35 + n.ph) * 3 * n.lvl, H * 0.97 + Math.sin(n.a) * R + Math.cos(t * 0.3 + n.ph) * 3 * n.lvl];
    };
    const draw = (now: number) => {
      const dt = Math.min(50, now - last) / 1000;
      last = now; t += dt;
      g.clearRect(0, 0, W, H);
      for (const n of nodes) { n.p = pos(n); n.hot = Math.max(0, n.hot - dt * 0.7); }
      g.lineWidth = 1;
      for (const [a, b] of edges) { g.strokeStyle = b.lvl === 3 ? C["--line"] : C["--line-strong"]; g.beginPath(); g.moveTo(...a.p); g.lineTo(...b.p); g.stroke(); }
      if (t > next) {
        next = t + 0.5 + Math.random() * 0.6;
        const l = leaves[(Math.random() * leaves.length) | 0];
        pulses.push({ path: [root, l.parent!.parent!, l.parent!, l], k: 0 });
      }
      for (let i = pulses.length - 1; i >= 0; i--) {
        const p = pulses[i];
        p.k += dt * 1.1;
        const s = Math.floor(p.k);
        if (s >= 3) { p.path[3].hot = p.path[2].hot = 1; pulses.splice(i, 1); continue; }
        const a = p.path[s].p, b = p.path[s + 1].p, f = p.k - s, tail = Math.max(0, f - 0.25);
        const x = a[0] + (b[0] - a[0]) * f, y = a[1] + (b[1] - a[1]) * f;
        g.strokeStyle = C["--accent"]; g.globalAlpha = 0.55;
        g.beginPath(); g.moveTo(a[0] + (b[0] - a[0]) * tail, a[1] + (b[1] - a[1]) * tail); g.lineTo(x, y); g.stroke();
        g.globalAlpha = 1; g.fillStyle = C["--accent"];
        g.beginPath(); g.arc(x, y, 2.2, 0, 6.3); g.fill();
      }
      for (const n of nodes) {
        const [x, y] = n.p;
        if (n.lvl === 3) {
          g.fillStyle = n.hot ? C["--accent"] : C["--faint"]; g.globalAlpha = 0.5 + n.hot * 0.5;
          g.beginPath(); g.arc(x, y, 2.5 + n.hot * 1.5, 0, 6.3); g.fill(); g.globalAlpha = 1;
          continue;
        }
        const big = n.lvl < 2;
        g.font = `${big ? 500 : 400} ${big ? 12 : 10.5}px Roobert, system-ui, sans-serif`;
        const w = g.measureText(n.label).width + (big ? 18 : 12), h = big ? 24 : 18;
        g.fillStyle = C["--surface"]; g.strokeStyle = n.hot > 0.05 || n.lvl === 0 ? C["--accent"] : C["--line-strong"];
        g.beginPath(); g.roundRect(x - w / 2, y - h / 2, w, h, 4); g.fill(); g.stroke();
        g.fillStyle = C["--text-2"]; g.textAlign = "center"; g.textBaseline = "middle"; g.fillText(n.label, x, y + 0.5);
      }
      if (!still) raf = requestAnimationFrame(draw);
    };
    const resize = () => { size(); if (still) draw(performance.now()); };
    size();
    raf = requestAnimationFrame(draw);
    window.addEventListener("resize", resize);
    const theme = new MutationObserver(resize);  // the theme changed: read the colours again
    theme.observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
    return () => { cancelAnimationFrame(raf); window.removeEventListener("resize", resize); theme.disconnect(); };
  }, []);
  return <canvas ref={ref} aria-hidden="true" />;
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
      <section className="join-story">
        <GraphCanvas />
        <div className="row">
          <div className="auth-brand grow" aria-label="Graph Builder"><Wordmark /></div>
          <span className="xs mute">Have an account? <button className="link" type="button" onClick={onSignIn}>Sign in</button></span>
        </div>
        <div className="join-caps">Early access · for BMS engineers and developers</div>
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
