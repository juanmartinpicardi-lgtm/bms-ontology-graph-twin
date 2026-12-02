// The Firebase side of the login (PM_AUTH=firebase), loaded only in that mode (AuthGate imports it on demand), so the
// IAP and local builds never download it. Email + password in our own tenant; no sign-up, no Google sign-in, and no
// email of any kind: a new password link comes from the admin (admin.py).
// The browser keeps Firebase's own sign-in; the API trusts only its cookie, which POST /api/auth/session sets from a
// fresh ID token (src/projectmodel/api/auth_firebase.py).
import { initializeApp, type FirebaseApp } from "firebase/app";
import {
  browserLocalPersistence, confirmPasswordReset, connectAuthEmulator, getAuth, onIdTokenChanged, setPersistence,
  signInWithEmailAndPassword, signOut, type Auth, type User,
} from "firebase/auth";

export type AuthConfig = {
  mode: "firebase"; apiKey: string; authDomain: string; projectId: string; tenantId: string; emulator?: string | null;
};

let app: FirebaseApp | null = null;
let auth: Auth | null = null;

export function start(cfg: AuthConfig): Auth {
  if (auth) return auth;
  app = initializeApp({ apiKey: cfg.apiKey, authDomain: cfg.authDomain, projectId: cfg.projectId }, "graph-builder");
  auth = getAuth(app);
  auth.tenantId = cfg.tenantId;  // our tenant only: project-level accounts can't sign in here
  if (cfg.emulator) connectAuthEmulator(auth, `http://${cfg.emulator}`, { disableWarnings: true });
  void setPersistence(auth, browserLocalPersistence);
  return auth;
}

/** Every new ID token (sign-in, page load, Firebase's hourly refresh) renews the API's cookie. */
export function watch(a: Auth, on: (u: User | null) => void) {
  return onIdTokenChanged(a, on);
}

export async function session(u: User, force = false): Promise<Response> {
  const idToken = await u.getIdToken(force);
  return fetch("/api/auth/session", {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ idToken }),
  });
}

export const signIn = (a: Auth, email: string, password: string) => signInWithEmailAndPassword(a, email.trim(), password);

/** The short link's page (/i/<code>): Firebase's one-time code sets the password, straight from the browser to
 * Firebase, so the password never reaches our server. It also marks the address as verified. */
export const setPassword = (a: Auth, oobCode: string, password: string) => confirmPasswordReset(a, oobCode, password);

/** Firebase's refusals when setting a password, in plain words. */
export function plainSetError(e: unknown): string {
  const code = (e as { code?: string })?.code ?? "";
  if (/password-does-not-meet|weak-password/.test(code)) return "That password is too short or too simple. Use at least 12 characters.";
  if (/expired-action-code|invalid-action-code/.test(code)) return "This link has expired or was already used. Ask the admin for a new one.";
  if (code.includes("user-disabled")) return "This account is disabled. Ask the admin.";
  if (code.includes("too-many-requests")) return "Too many tries. Wait a few minutes.";
  if (code.includes("network")) return "No connection to the sign-in service. Check your network.";
  return "The password couldn't be set. Try again, or ask the admin for a new link.";
}

export async function leave(a: Auth) {
  await fetch("/api/auth/logout", { method: "POST" });
  await signOut(a);
}

/** Firebase's error codes in plain words. Wrong email and wrong password read the same, on purpose. */
export function plainError(e: unknown): string {
  const code = (e as { code?: string })?.code ?? "";
  if (/invalid-credential|wrong-password|user-not-found|invalid-email|invalid-login/.test(code)) return "That email and password don't match.";
  if (code.includes("user-disabled")) return "This account is disabled. Ask the admin.";
  if (code.includes("too-many-requests")) return "Too many tries. Wait a few minutes, or ask the admin for a new password link.";
  if (code.includes("network")) return "No connection to the sign-in service. Check your network.";
  return "The sign-in didn't work. Try again.";
}
