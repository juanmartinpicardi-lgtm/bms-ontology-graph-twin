// The login screen (PM_AUTH=firebase): email and password, and "forgot password", which sends Firebase's reset email.
// No sign-up: people are invited by the admin. After a sign-in, AuthGate trades the token for the API's cookie.
import { useState, type FormEvent } from "react";
import type { Auth } from "firebase/auth";
import { Spinner } from "../ui";

type Fb = typeof import("./firebase");

function Mark() {
  return (
    <span className="brand-mark" aria-hidden="true">
      <svg width="18" height="18" viewBox="0 0 32 32">
        <circle cx="9" cy="10" r="3.4" fill="currentColor" />
        <circle cx="23" cy="10" r="3.4" fill="currentColor" />
        <circle cx="16" cy="23" r="3.8" fill="currentColor" />
        <path d="M9 10 L16 23 L23 10" stroke="currentColor" strokeWidth="2" fill="none" />
      </svg>
    </span>
  );
}

export function Login({ fb, auth, notice }: { fb: Fb; auth: Auth; notice?: string }) {
  const [mode, setMode] = useState<"in" | "reset">("in");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [sent, setSent] = useState<string | null>(null);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      if (mode === "in") {
        await fb.signIn(auth, email, password);  // AuthGate takes it from here
      } else {
        await fb.sendReset(auth, email).catch((err) => {
          // say the same whether or not the address has an account; only a real failure is shown
          if (!/user-not-found|invalid-email/.test(String((err as { code?: string })?.code))) throw err;
        });
        setSent(email.trim());
      }
    } catch (err) {
      setError(mode === "in" ? fb.plainError(err) : "The email couldn't be sent. Try again in a moment.");
    } finally {
      setBusy(false);
    }
  };

  const switchTo = (m: "in" | "reset") => {
    setMode(m);
    setError(null);
    setSent(null);
  };

  return (
    <main className="auth-screen">
      <form className="card auth-card" onSubmit={submit} aria-labelledby="auth-title">
        <div className="auth-brand"><Mark /><span className="brand-sep" aria-hidden="true" />Graph Builder</div>
        <h1 id="auth-title">{mode === "in" ? "Sign in" : "Reset your password"}</h1>
        {notice && mode === "in" && <div className="note warn" role="alert">{notice}</div>}
        {mode === "reset" && !sent && (
          <p className="small mute">We'll email you a link to choose a new password.</p>
        )}
        {sent ? (
          <div className="note accent" role="status">
            If {sent} has an account, a link to set a new password is on its way. Look in your spam folder too.
          </div>
        ) : (
          <>
            <label className="field">
              Email
              <input className="input" type="email" autoComplete="username" required autoFocus value={email}
                     onChange={(e) => setEmail(e.target.value)} placeholder="name@honeywell.com" />
            </label>
            {mode === "in" && (
              <label className="field">
                Password
                <input className="input" type="password" autoComplete="current-password" required value={password}
                       onChange={(e) => setPassword(e.target.value)} />
              </label>
            )}
            {error && <div className="note bad" role="alert">{error}</div>}
            <button className="btn primary auth-submit" type="submit" disabled={busy}>
              {busy && <Spinner size={14} />}
              {mode === "in" ? "Sign in" : "Send the link"}
            </button>
          </>
        )}
        <div className="auth-foot">
          {mode === "in"
            ? <button type="button" className="btn ghost sm" onClick={() => switchTo("reset")}>Forgot password?</button>
            : <button type="button" className="btn ghost sm" onClick={() => switchTo("in")}>Back to sign in</button>}
          <span className="xs mute">No account? Ask the admin to invite you.</span>
        </div>
      </form>
    </main>
  );
}
