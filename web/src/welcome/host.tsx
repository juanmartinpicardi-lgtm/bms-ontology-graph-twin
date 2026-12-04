// Where the welcome tour is opened from. It opens by itself once per release (WELCOME_VERSION), the first time a
// person lands in the app after it shipped, and again from the account menu's "What's new". It never opens for an
// automated browser (the headless page checks), and its code loads only when it opens.
import { Suspense, lazy, useEffect, useState } from "react";
import { prefs } from "../state";

/** Change it when the tour's features change: everyone sees the new tour once. */
export const WELCOME_VERSION = "2026-12";
const SEEN = "pm.welcome";
const Tour = lazy(() => import("./WelcomeTour").then((m) => ({ default: m.WelcomeTour })));

/** Open the tour from anywhere (the account menu). */
export const openWelcome = () => window.dispatchEvent(new Event("pm:welcome"));

export function WelcomeHost() {
  const [open, setOpen] = useState(() => !navigator.webdriver && prefs.get(SEEN, "") !== WELCOME_VERSION);
  useEffect(() => {
    const on = () => setOpen(true);
    window.addEventListener("pm:welcome", on);
    return () => window.removeEventListener("pm:welcome", on);
  }, []);
  if (!open) return null;
  return <Suspense fallback={null}><Tour onClose={() => { prefs.set(SEEN, WELCOME_VERSION); setOpen(false); }} /></Suspense>;
}
