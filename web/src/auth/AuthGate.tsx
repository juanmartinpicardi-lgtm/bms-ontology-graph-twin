// The login gate (PM_AUTH=firebase). Nothing behind it renders until the check is done: first the server says which
// login it uses (/api/auth/config); with IAP or a local run the app opens at once, as before. With Firebase the gate
// waits for Firebase's own sign-in state, trades its ID token for the API's cookie, and only then shows the app.
// Signed out, it shows the login screen. It also sends one page-view line per route change (the access log).
import { createContext, useContext, useEffect, useRef, useState, type ReactNode } from "react";
import type { Auth } from "firebase/auth";
import { Spinner } from "../ui";
import { Login } from "./Login";
import { Join } from "./Join";
import type { AuthConfig } from "./firebase";
import "./auth.css";

type Fb = typeof import("./firebase");
type Phase =
  | { phase: "checking" }
  | { phase: "open" }                                  // IAP or a local run: no login here
  | { phase: "error"; msg: string }
  | { phase: "out"; fb: Fb; auth: Auth; msg?: string }
  | { phase: "in"; fb: Fb; auth: Auth };

/** What the shell needs from the gate: whether this app signs people out itself, and how. */
type Ctx = { firebase: boolean; signOut: () => Promise<void> };
const AuthCtx = createContext<Ctx>({ firebase: false, signOut: async () => {} });
export const useAuth = () => useContext(AuthCtx);

/** The router's own subscription, so page views need no hook inside every page. */
type RouterLike = { state: { location: { pathname: string } }; subscribe: (fn: (s: { location: { pathname: string } }) => void) => () => void };

const RECHECK_MS = 5 * 60_000;

export function AuthGate({ children, router }: { children: ReactNode; router: RouterLike }) {
  const [st, setSt] = useState<Phase>({ phase: "checking" });
  const note = useRef<string | undefined>(undefined);  // why the last session was refused, kept across the sign-out

  useEffect(() => {
    let off = () => {};
    let alive = true;
    (async () => {
      let cfg: { mode: string } & Partial<AuthConfig>;
      try {
        const r = await fetch("/api/auth/config", { headers: { Accept: "application/json" } });
        cfg = await r.json();
      } catch {
        if (alive) setSt({ phase: "error", msg: "The server didn't answer. Reload the page in a moment." });
        return;
      }
      if (cfg.mode !== "firebase") {
        if (alive) setSt({ phase: "open" });
        return;
      }
      const fb = await import("./firebase");
      const auth = fb.start(cfg as AuthConfig);
      off = fb.watch(auth, async (u) => {
        if (!alive) return;
        if (!u) {
          setSt({ phase: "out", fb, auth, msg: note.current });
          return;
        }
        const r = await fb.session(u).catch(() => null);
        if (!alive) return;
        if (r?.ok) {
          note.current = undefined;
          setSt({ phase: "in", fb, auth });
          return;
        }
        note.current = r ? ((await r.json().catch(() => ({}))).detail ?? "The sign-in was refused.") : "The server didn't answer.";
        await fb.leave(auth).catch(() => {});  // Firebase says yes but the app says no: don't loop
      });
    })();
    return () => {
      alive = false;
      off();
    };
  }, []);

  // While signed in: a tab that comes back after a long sleep renews its token (and so the cookie), and a session the
  // server stopped accepting (disabled, removed, signed out elsewhere) drops back to the login screen.
  useEffect(() => {
    if (st.phase !== "in") return;
    const { fb, auth } = st;
    const check = async () => {
      const u = auth.currentUser;
      if (!u) return;
      const me = await fetch("/api/me").catch(() => null);
      if (!me || me.status !== 401) return;
      const r = await fb.session(u, true).catch(() => null);
      if (r?.ok) return;
      note.current = r ? ((await r.json().catch(() => ({}))).detail ?? "Your sign-in has ended.") : "Your sign-in has ended.";
      await fb.leave(auth).catch(() => {});
    };
    const onShow = () => { if (document.visibilityState === "visible") void check(); };
    document.addEventListener("visibilitychange", onShow);
    const t = window.setInterval(check, RECHECK_MS);
    return () => {
      document.removeEventListener("visibilitychange", onShow);
      window.clearInterval(t);
    };
  }, [st]);

  // The access log's page views: one per route the person opens, recorded by the server under their own account.
  useEffect(() => {
    if (st.phase !== "in") return;
    let last = "";
    const send = (path: string) => {
      if (path === last) return;
      last = path;
      void fetch("/api/auth/page-view", {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ path }), keepalive: true,
      }).catch(() => {});
    };
    send(router.state.location.pathname);
    return router.subscribe((s) => send(s.location.pathname));
  }, [st.phase, router]);

  if (st.phase === "checking") {
    return (
      <div className="auth-screen" role="status" aria-live="polite">
        <div className="auth-wait"><Spinner size={20} /><span>Checking your sign-in…</span></div>
      </div>
    );
  }
  if (st.phase === "error") {
    return <div className="auth-screen"><div className="note bad">{st.msg}</div></div>;
  }
  if (st.phase === "out") return <SignedOut fb={st.fb} auth={st.auth} notice={st.msg} />;

  const ctx: Ctx = st.phase === "in"
    ? { firebase: true, signOut: async () => { await st.fb.leave(st.auth); window.location.assign("/"); } }
    : { firebase: false, signOut: async () => {} };
  return <AuthCtx.Provider value={ctx}>{children}</AuthCtx.Provider>;
}

/** Signed out: the login card, or at /join the page to ask for early access. Each links to the other. */
function SignedOut({ fb, auth, notice }: { fb: Fb; auth: Auth; notice?: string }) {
  const [join, setJoin] = useState(() => /^\/join\/?$/.test(window.location.pathname));
  const go = (j: boolean) => { window.history.replaceState(null, "", j ? "/join" : "/"); setJoin(j); };
  return join ? <Join onSignIn={() => go(false)} /> : <Login fb={fb} auth={auth} notice={notice} onJoin={() => go(true)} />;
}
