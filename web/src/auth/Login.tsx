// The login screen (PM_AUTH=firebase): email and password. No sign-up (the admin invites people) and no email of any
// kind: a forgotten password means asking the admin for a new link. After a sign-in, AuthGate trades the token for
// the API's cookie.
import { useState, type FormEvent } from "react";
import type { Auth } from "firebase/auth";
import { Spinner } from "../ui";

type Fb = typeof import("./firebase");

export function Mark() {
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
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      await fb.signIn(auth, email, password);  // AuthGate takes it from here
    } catch (err) {
      setError(fb.plainError(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <main className="auth-screen">
      <form className="card auth-card" onSubmit={submit} aria-labelledby="auth-title">
        <div className="auth-brand"><Mark /><span className="brand-sep" aria-hidden="true" />Graph Builder</div>
        <h1 id="auth-title">Sign in</h1>
        {notice && <div className="note warn" role="alert">{notice}</div>}
        <label className="field">
          Email
          <input className="input" type="email" autoComplete="username" required autoFocus value={email}
                 onChange={(e) => setEmail(e.target.value)} placeholder="name@honeywell.com" />
        </label>
        <label className="field">
          Password
          <input className="input" type="password" autoComplete="current-password" required value={password}
                 onChange={(e) => setPassword(e.target.value)} />
        </label>
        {error && <div className="note bad" role="alert">{error}</div>}
        <button className="btn primary auth-submit" type="submit" disabled={busy}>
          {busy && <Spinner size={14} />}
          Sign in
        </button>
        <div className="auth-foot">
          <span className="xs mute">Forgot your password? Ask the admin for a new link.</span>
          <span className="xs mute">No account? Ask the admin to invite you.</span>
        </div>
      </form>
    </main>
  );
}
