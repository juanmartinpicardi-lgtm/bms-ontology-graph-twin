// App-wide state that is not server data: the theme, what the person is looking at (the agent dock's context), the
// dock itself, and toasts. Server data lives in TanStack Query (api hooks in each page).
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { useLocation } from "react-router";

export type ThemePref = "system" | "light" | "dark";
export type Ref = { kind: string; id: string; label: string };
export type Screen = {
  page: string;
  title: string;
  project?: string | null;
  /** A building in the guided setup (its slug). The agent then reads that building's setup, not the last opened project. */
  building?: string | null;
  focus?: Ref | null;
  selection?: Ref[];
  floor?: Ref | null;
  setup_step?: Ref | null;
  document?: Ref | null;
  view?: Record<string, unknown>;
  /** The address the page published from (set by usePublishScreen): the dock checks it is still the one on screen. */
  path?: string;
};

const store = {
  get: (k: string, d: string) => {
    try {
      return localStorage.getItem(k) ?? d;
    } catch {
      return d;
    }
  },
  set: (k: string, v: string) => {
    try {
      localStorage.setItem(k, v);
    } catch {
      /* private mode */
    }
  },
};
export const prefs = store;

type Toast = { id: number; text: string; action?: { label: string; run: () => void } };

type Ctx = {
  themePref: ThemePref;
  theme: "light" | "dark";
  setThemePref: (t: ThemePref) => void;
  screen: Screen;
  setScreen: (s: Screen) => void;
  patchScreen: (s: Partial<Screen>) => void;
  dockOpen: boolean;
  setDockOpen: (o: boolean | ((o: boolean) => boolean)) => void;
  ask: (q: string) => void; // put a question in the dock and send it
  onAsk: React.MutableRefObject<((q: string) => void) | null>;
  toast: (text: string, action?: Toast["action"]) => void;
  toasts: Toast[];
  paletteOpen: boolean;
  setPaletteOpen: (o: boolean) => void;
};

const C = createContext<Ctx | null>(null);

function systemDark() {
  return typeof matchMedia !== "undefined" && matchMedia("(prefers-color-scheme: dark)").matches;
}

export function AppState({ children }: { children: ReactNode }) {
  const [themePref, setPref] = useState<ThemePref>(() => store.get("pm.theme", "dark") as ThemePref);
  const [sysDark, setSysDark] = useState(systemDark);
  useEffect(() => {
    const m = matchMedia("(prefers-color-scheme: dark)");
    const on = () => setSysDark(m.matches);
    m.addEventListener("change", on);
    return () => m.removeEventListener("change", on);
  }, []);
  const theme = themePref === "system" ? (sysDark ? "dark" : "light") : themePref;
  useEffect(() => {
    document.documentElement.dataset.theme = theme;
  }, [theme]);
  const setThemePref = useCallback((t: ThemePref) => {
    store.set("pm.theme", t);
    setPref(t);
  }, []);

  const [screen, setScreenState] = useState<Screen>({ page: "", title: "" });
  const setScreen = useCallback((s: Screen) => setScreenState(s), []);
  const patchScreen = useCallback((s: Partial<Screen>) => setScreenState((old) => ({ ...old, ...s })), []);

  const [dockOpen, setDock] = useState(() => store.get("pm.dock", "1") === "1");
  const setDockOpen = useCallback((o: boolean | ((o: boolean) => boolean)) => {
    setDock((old) => {
      const v = typeof o === "function" ? o(old) : o;
      store.set("pm.dock", v ? "1" : "0");
      return v;
    });
  }, []);
  const onAsk = useRef<((q: string) => void) | null>(null);
  const ask = useCallback(
    (q: string) => {
      setDockOpen(true);
      setTimeout(() => onAsk.current?.(q), 0);
    },
    [setDockOpen],
  );

  const [toasts, setToasts] = useState<Toast[]>([]);
  const toast = useCallback((text: string, action?: Toast["action"]) => {
    const id = Date.now() + Math.random();
    setToasts((t) => [...t.slice(-2), { id, text, action }]);
    setTimeout(() => setToasts((t) => t.filter((x) => x.id !== id)), action ? 6000 : 3200);
  }, []);
  const [paletteOpen, setPaletteOpen] = useState(false);

  const value = useMemo(
    () => ({ themePref, theme, setThemePref, screen, setScreen, patchScreen, dockOpen, setDockOpen, ask, onAsk, toast, toasts, paletteOpen, setPaletteOpen }),
    [themePref, theme, setThemePref, screen, setScreen, patchScreen, dockOpen, setDockOpen, ask, toast, toasts, paletteOpen],
  );
  return <C.Provider value={value}>{children}</C.Provider>;
}

export function useApp() {
  const c = useContext(C);
  if (!c) throw new Error("useApp outside AppState");
  return c;
}

/** A page says what it shows, for the agent's context: on mount and whenever the values change. */
export function usePublishScreen(s: Screen) {
  const { setScreen } = useApp();
  const { pathname } = useLocation();
  const key = JSON.stringify(s) + pathname;
  useEffect(() => {
    setScreen({ ...s, path: pathname });
    document.title = s.title ? `${s.title} · Graph Builder` : "Graph Builder";
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key]);
}

/** Inputs that are not for typing: a ticked checkbox in the grid must not swallow A, R and F (ux-review F2). */
const NOT_TEXT = new Set(["checkbox", "radio", "button", "submit", "reset", "range", "color", "file", "image"]);

/** Is the person typing in a field? Only text fields count; a checkbox, radio or button does not. */
export function isTyping(t: HTMLElement | null): boolean {
  if (!t) return false;
  if (t.isContentEditable || t.tagName === "TEXTAREA" || t.tagName === "SELECT") return true;
  return t.tagName === "INPUT" && !NOT_TEXT.has(((t as HTMLInputElement).type || "text").toLowerCase());
}

/** Keyboard shortcuts, ignored while typing in a field (unless `inFields`). */
export function useKeys(map: Record<string, (e: KeyboardEvent) => void>, deps: unknown[] = [], inFields = false) {
  useEffect(() => {
    const on = (e: KeyboardEvent) => {
      const typing = isTyping(e.target as HTMLElement | null);
      const k = (e.metaKey || e.ctrlKey ? "mod+" : "") + (e.shiftKey && e.key.length > 1 ? "shift+" : "") + e.key.toLowerCase();
      const fn = map[k];
      if (!fn || (typing && !inFields && !k.startsWith("mod+"))) return;
      e.preventDefault();
      fn(e);
    };
    window.addEventListener("keydown", on);
    return () => window.removeEventListener("keydown", on);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps);
}
