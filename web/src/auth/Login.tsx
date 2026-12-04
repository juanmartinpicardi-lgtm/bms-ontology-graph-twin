// The login screen (PM_AUTH=firebase): email and password. No account is made here: a person asks for access
// (Join.tsx) and the admin approves, or the admin invites them. No email of any kind: a forgotten password means
// asking the admin for a new link. After a sign-in, AuthGate trades the token for
// the API's cookie.
import { useState, type FormEvent } from "react";
import type { Auth } from "firebase/auth";
import { Spinner } from "../ui";

type Fb = typeof import("./firebase");

/** The app's mark: the letter G drawn as one path through a graph, ending on a node (docs/design-language.md). */
export function Mark() {
  return (
    <span className="brand-mark" aria-hidden="true">
      <svg width="24" height="24" viewBox="0 0 32 32">
        <path d="M26.5 9.5 21 4H10.5L4 10.5v11L10.5 28H21l6-6v-6H17" fill="none" stroke="currentColor" strokeWidth="3" strokeMiterlimit="6" />
        <rect x="13" y="12.5" width="7" height="7" fill="currentColor" />
      </svg>
    </span>
  );
}

/** The mark and the name, as in the top bar: "GRAPH BUILDER", widely spaced, the second word quieter. */
export function Wordmark() {
  return <><Mark /><span className="brand-name">Graph <i>Builder</i></span></>;
}

export function Login({ fb, auth, notice, onJoin }: { fb: Fb; auth: Auth; notice?: string; onJoin?: () => void }) {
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
        <div className="auth-brand" aria-label="Graph Builder"><Wordmark /></div>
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
          <span className="xs mute">No account? {onJoin ? <button className="link" type="button" onClick={onJoin}>Ask for early access</button> : "Ask the admin to invite you."}</span>
        </div>
      </form>
    </main>
  );
}
