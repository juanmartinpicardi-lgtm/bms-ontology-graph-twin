// The short set-password link's page: <app>/i/XXXX-XXXX (PM_AUTH=firebase). The admin sends this link by hand after an
// invite or "New password link"; nothing is ever emailed. The server knows the code for 55 minutes and one use
// (auth_firebase.make_short_link). The password goes from this page straight to Firebase, never to our server; then
// the person is signed in and lands on the Overview (The idea), so the first thing they see says what the app is.
import { useEffect, useState, type FormEvent } from "react";
import { Spinner } from "../ui";
import type { AuthConfig } from "./firebase";
import { Wordmark } from "./Login";
import "./auth.css";

type Info = { email: string; name: string; oobCode: string; expiresAt: string };
type St =
  | { st: "loading" }
  | { st: "bad"; msg: string }
  | { st: "ready"; cfg: AuthConfig; info: Info };

const MIN = 12;

async function detail(r: Response, fallback: string) {
  const j = await r.json().catch(() => ({}));
  return typeof j.detail === "string" ? j.detail : fallback;
}

export function SetPassword({ code }: { code: string }) {
  const [s, setS] = useState<St>({ st: "loading" });
  const [pw, setPw] = useState("");
  const [pw2, setPw2] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    (async () => {
      try {
        const cr = await fetch("/api/auth/config");
        const cfg = await cr.json();
        if (cfg.mode !== "firebase") {
          setS({ st: "bad", msg: "This app doesn't use password links. Open it from the main address." });
          return;
        }
        const lr = await fetch(`/api/auth/link/${encodeURIComponent(code)}`);
        if (!lr.ok) {
          setS({ st: "bad", msg: await detail(lr, "This link doesn't work. Ask the admin for a new one.") });
          return;
        }
        setS({ st: "ready", cfg, info: await lr.json() });
      } catch {
        setS({ st: "bad", msg: "The server didn't answer. Reload the page in a moment." });
      }
    })();
  }, [code]);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (s.st !== "ready") return;
    setError(null);
    if (pw.length < MIN) return setError(`Use at least ${MIN} characters.`);
    if (pw !== pw2) return setError("The two passwords don't match.");
    setBusy(true);
    try {
      const fb = await import("./firebase");
      const auth = fb.start(s.cfg);
      try {
        await fb.setPassword(auth, s.info.oobCode, pw);
      } catch (err) {
        setError(fb.plainSetError(err));
        return;
      }
      await fetch(`/api/auth/link/${encodeURIComponent(code)}/done`, { method: "POST" }).catch(() => {});
      try {
        await fb.signIn(auth, s.info.email, pw);  // the app's gate trades this sign-in for its cookie
      } catch {
        /* the password is set; the login screen takes it from here */
      }
      window.location.replace("/flow");  // a new person starts on the Overview, at The workflow
    } finally {
      setBusy(false);
    }
  };

  return (
    <main className="auth-screen">
      <form className="card auth-card" onSubmit={submit} aria-labelledby="set-title">
        <div className="auth-brand" aria-label="Graph Builder"><Wordmark /></div>
        <h1 id="set-title">Set your password</h1>
        {s.st === "loading" && <div className="auth-wait" role="status"><Spinner size={16} /><span>Checking your link…</span></div>}
        {s.st === "bad" && (
          <>
            <div className="note bad" role="alert">{s.msg}</div>
            <a className="btn" href="/">Go to sign in</a>
          </>
        )}
        {s.st === "ready" && (
          <>
            <p className="small">
              For <b>{s.info.name}</b> ({s.info.email}). This password is only for Graph Builder, not your Honeywell or
              Google account.
            </p>
            <input type="email" autoComplete="username" aria-label="Email" value={s.info.email} readOnly hidden />
            <label className="field">
              New password
              <input className="input" type="password" autoComplete="new-password" required autoFocus minLength={MIN}
                     value={pw} onChange={(e) => setPw(e.target.value)} />
            </label>
            <label className="field">
              Same password again
              <input className="input" type="password" autoComplete="new-password" required minLength={MIN}
                     value={pw2} onChange={(e) => setPw2(e.target.value)} />
            </label>
            <span className="xs mute">At least {MIN} characters.</span>
            {error && <div className="note bad" role="alert">{error}</div>}
            <button className="btn primary auth-submit" type="submit" disabled={busy}>
              {busy && <Spinner size={14} />}
              Set password and sign in
            </button>
          </>
        )}
      </form>
    </main>
  );
}
