// The voice layer's eyes and hands on any page (docs/voice-and-actions.md, "Every click by voice").
//
//   scan()                every control a person could click or type into now: buttons, links, tabs, chips, toggles,
//                         fields, choice lists, menu items, rows, in the page, an open dialog or popover, the shell, the
//                         dock and the same-origin viewer frames; each with the words a person would call it by
//   find(want)            the one control the words mean, or a short question with the choices when several fit
//   press / fill          click it, or type into it, as a person would, through the write gate below
//   gridDo(...)           the data grids (AG Grid): filter, sort, select rows, read rows, open a row
//   snapshot()            a compact picture of the screen for the voice model: page, step, dialog, selection,
//                         controls with their state, fields with their values, grids, the 3D view
//
// A control is found by, in order: its `data-voice` hook, aria-label, its label, its visible text, title or
// placeholder. Pages add `data-voice="…"` where the words on screen are not what a person would say, and
// `data-voice-via="tool: why"` on the few things a DOM press cannot do (a canvas, a drawing) to name the tool that
// does it. tests/test_voice_controls.py checks every control in the source has such a name.
//
// The write gate: a press (or typing) by voice may start a write to the server. Unless the person already said yes,
// that write waits (the page shows its spinner, as when a confirm dialog is open) and the press answers
// `needs_confirm`; the agent asks, and a spoken or clicked yes releases it, a no cancels it. A page's own
// confirm() dialog is answered the same way. Reads never wait. So voice never changes data without a yes, and a
// control that asks before it acts when clicked asks before it acts when spoken.
import { setWriteGate } from "../api/client";
import type { GridApi } from "ag-grid-community";
import { activeViewer } from "../viewer3d/channel";
import * as bus from "./viewerBus";

export type Role = "button" | "link" | "tab" | "toggle" | "checkbox" | "radio" | "field" | "choice" | "option" | "row" | "upload";
export type Control = {
  ref: string;            // stable while the element lives ("c42")
  role: Role;
  name: string;           // what a person would call it
  where: string;          // dialog | page | steps | tabs | menu | top | dock | source | viewer
  near?: string;          // the card, row or section it sits in ("Alpha office", "AHU-2")
  state?: "on" | "off";
  value?: string;
  options?: string[];
  disabled?: boolean;
  why_disabled?: string;
  visible: boolean;       // in the window now (else further down the page)
  el: HTMLElement;
};

// --------------------------------------------------------------------------------------------------------------
// words

const STOP = new Set(["the", "a", "an", "button", "tab", "link", "please", "to", "of", "this", "that", "for", "in", "at",
  "my", "your", "field", "box", "menu", "option", "chip", "toggle", "checkbox", "page", "item", "click", "press", "hit", "tap"]);
export const norm = (s: string) => s.toLowerCase().replace(/[’']/g, "").replace(/&/g, " and ").replace(/[^a-z0-9.%#+/-]+/g, " ").replace(/\s+/g, " ").trim();
export const toks = (s: string) => norm(s).split(" ").filter((w) => w && !STOP.has(w));
const clip = (s: string, n = 60) => (s.length > n ? s.slice(0, n - 1).trimEnd() + "…" : s);

/** The text a person reads on an element: icons, keyboard hints and hidden parts left out. */
function textOf(el: Element): string {
  let out = "";
  const walk = (n: Node) => {
    if (n.nodeType === 3) { out += n.textContent; return; }
    if (n.nodeType !== 1) return;
    const e = n as HTMLElement;
    if (e.tagName === "svg" || e.tagName === "SELECT" || e.tagName === "INPUT" || e.tagName === "TEXTAREA" ||
        e.classList.contains("kbd") || e.getAttribute("aria-hidden") === "true" || e.hidden) return;
    out += " ";
    e.childNodes.forEach(walk);
    out += " ";
  };
  walk(el);
  return out.replace(/\s+/g, " ").trim();
}

// --------------------------------------------------------------------------------------------------------------
// the controls on screen

const SEL = "button, a[href], input, select, textarea, [role=button], [role=tab], [role=option], [role=treeitem], " +
  "[role=switch], [role=checkbox], [role=menuitem], [role=link], summary, [data-voice], .drawing [data-ref], tr[data-voice-row]";
const refs = new WeakMap<Element, string>();
const byRef = new Map<string, WeakRef<HTMLElement>>();
let nextRef = 0;
function refOf(el: HTMLElement): string {
  let r = refs.get(el);
  if (!r) {
    r = `c${++nextRef}`;
    refs.set(el, r);
    byRef.set(r, new WeakRef(el));
  }
  return r;
}

/** The documents to look in: the app, and each viewer frame on screen from our own origin. */
function roots(): { doc: Document; frame?: HTMLIFrameElement; title?: string }[] {
  const out: { doc: Document; frame?: HTMLIFrameElement; title?: string }[] = [{ doc: document }];
  for (const f of document.querySelectorAll<HTMLIFrameElement>("iframe")) {
    if (f.dataset.parked || f.closest("#pm-viewer-parking") || !f.getClientRects().length) continue;
    try {
      const d = f.contentDocument;
      if (d?.body) out.push({ doc: d, frame: f, title: f.title || "viewer" });
    } catch { /* another origin: its own command API drives it (viewerBus) */ }
  }
  return out;
}

const DIALOG = "[role=dialog], .pop, .scrim, .doc-overlay, .fin-scrim, .consent, [cmdk-root]";
function whereOf(el: HTMLElement, frame?: HTMLIFrameElement): string {
  if (frame) return "viewer";
  if (el.closest(".dock")) return el.closest(DIALOG) ? "dialog" : "dock";
  if (el.closest(DIALOG)) return "dialog";
  if (el.closest("nav.menu")) return "menu";
  if (el.closest(".topbar")) return "top";
  if (el.closest(".pl-subtabs, .setup-steps")) return "steps";
  if (el.closest(".pl-tabs, nav.tabs")) return "tabs";
  if (el.closest(".src-panel, .source-panel, .pdfv")) return "source";
  return "page";
}

function roleOf(el: HTMLElement): Role {
  const r = el.getAttribute("role");
  const tag = el.tagName;
  if (tag === "INPUT") {
    const t = (el as HTMLInputElement).type;
    return t === "file" ? "upload" : t === "checkbox" ? "checkbox" : t === "radio" ? "radio" :
      ["button", "submit", "reset"].includes(t) ? "button" : "field";
  }
  if (tag === "TEXTAREA" || el.isContentEditable) return "field";
  if (tag === "SELECT") return "choice";
  if (r === "tab" || el.closest(".seg, .pl-tabs, nav.tabs, .pl-subtabs, .setup-steps, [role=tablist]") || el.classList.contains("tab")) return "tab";
  if (r === "switch" || r === "checkbox") return "toggle";
  if (r === "option" || r === "treeitem" || r === "menuitem" || el.classList.contains("pop-item")) return "option";
  if (el.classList.contains("chip") || el.hasAttribute("aria-pressed") || el.classList.contains("v3d-tog")) return "toggle";
  if (tag === "A" || r === "link") return "link";
  if (tag === "TR") return "row";
  return "button";
}

function labelOf(el: HTMLElement): string {
  const f = el as HTMLInputElement;
  const own = f.labels?.[0];
  if (own) {
    const t = textOf(own);
    if (t) return t;
  }
  const wrap = el.closest("label");
  if (wrap) {
    const t = textOf(wrap);
    if (t) return t;
  }
  const by = el.getAttribute("aria-labelledby");
  if (by) {
    const t = by.split(/\s+/).map((id) => el.ownerDocument.getElementById(id)?.textContent ?? "").join(" ").trim();
    if (t) return t;
  }
  return "";
}

function nameOf(el: HTMLElement, role: Role): string {
  const d = el.dataset.voice;
  if (d) return d;
  const aria = el.getAttribute("aria-label");
  if (aria) return aria;
  if (role === "field" || role === "choice" || role === "checkbox" || role === "radio") {
    const l = labelOf(el);
    if (l) return l;
    const ph = (el as HTMLInputElement).placeholder;
    if (ph) return ph;
    return el.title || (el as HTMLInputElement).name || "";
  }
  if (el.tagName === "TR") {  // a clickable table row: its first cell with words names it ("Krueger LMHS")
    const first = [...el.children].map((c) => textOf(c as HTMLElement)).find((x) => x && x.length > 1);
    if (first) return first;
  }
  const t = textOf(el);
  if (t && t.length > 1) return t;
  return el.title || t || (el as HTMLInputElement).value || "";
}

const NEAR = ".card, tr, li, section, form, .ask-line, .kpi, .setup-box, .eq-row, .q-card, [role=group], [role=dialog], .pop, details, .doc-tile, .row-card";
function nearOf(el: HTMLElement, name: string): string {
  const own = norm(name);
  let a: HTMLElement | null = el.parentElement;
  for (let k = 0; a && k < 10; k++, a = a.parentElement) {
    if (!a.matches(NEAR)) continue;
    if (a.tagName === "TR") {
      const first = [...a.children].map((c) => textOf(c)).find((t) => t && norm(t) !== own);
      if (first) return clip(first, 50);
      continue;
    }
    const aria = a.getAttribute("aria-label");
    if (aria && norm(aria) !== own) return clip(aria, 50);
    const h = [...a.querySelectorAll<HTMLElement>("h1, h2, h3, h4, b, strong, .title, th")].map((x) => textOf(x)).find((t) => t.length > 1 && norm(t) !== own && !own.includes(norm(t)));
    if (h) return clip(h, 50);
  }
  return "";
}

function stateOf(el: HTMLElement, role: Role): "on" | "off" | undefined {
  for (const k of ["aria-pressed", "aria-selected", "aria-checked"]) {
    const v = el.getAttribute(k);
    if (v === "true") return "on";
    if (v === "false") return "off";
  }
  if (role === "checkbox" || role === "radio") return (el as HTMLInputElement).checked ? "on" : "off";
  if (role === "tab" || role === "toggle" || role === "option")
    return el.classList.contains("on") || el.classList.contains("active") || el.getAttribute("aria-current") === "page" ? "on" : "off";
  return undefined;
}

function shown(el: HTMLElement): boolean {
  if (!el.getClientRects().length) return false;
  if (el.hasAttribute("data-voice-via") || el.closest("[aria-hidden=true], #pm-viewer-parking")) return false;
  const st = el.ownerDocument.defaultView?.getComputedStyle(el);
  return !st || (st.visibility !== "hidden" && st.display !== "none");
}

function inView(el: HTMLElement): boolean {
  const r = el.getBoundingClientRect();
  const w = el.ownerDocument.defaultView ?? window;
  return r.bottom > 0 && r.right > 0 && r.top < w.innerHeight && r.left < w.innerWidth;
}

/** Every control a person could use now. `hidden: true` also lists the hidden file inputs (uploads). */
export function scan(opts: { hidden?: boolean } = {}): Control[] {
  const out: Control[] = [];
  const seen = new Set<Element>();
  for (const { doc, frame } of roots()) {
    for (const el of doc.querySelectorAll<HTMLElement>(SEL)) {
      if (seen.has(el)) continue;
      seen.add(el);
      const isFile = el.tagName === "INPUT" && (el as HTMLInputElement).type === "file";
      if (el.tagName === "INPUT" && (el as HTMLInputElement).type === "hidden") continue;
      if (!isFile && !shown(el)) continue;
      if (isFile && !opts.hidden) continue;
      if (el.hasAttribute("data-voice-via") || el.closest(".dock-resize")) continue;
      // a control inside another control (an icon button in a row button) is its own; a label's text is its field's
      const role = roleOf(el);
      const name = nameOf(el, role).replace(/\s+/g, " ").trim();
      const c: Control = { ref: refOf(el), role, name: clip(name, 80), where: whereOf(el, frame), visible: !isFile && inView(el), el };
      const near = nearOf(el, name);
      if (near) c.near = near;
      const st = stateOf(el, role);
      if (st) c.state = st;
      if ((el as HTMLButtonElement).disabled || el.getAttribute("aria-disabled") === "true") {
        c.disabled = true;
        if (el.title && el.title !== name) c.why_disabled = clip(el.title, 80);
      }
      if (role === "field") c.value = clip(el.isContentEditable ? el.textContent ?? "" : (el as HTMLInputElement).value ?? "", 60);
      if (role === "choice") {
        const s = el as HTMLSelectElement;
        c.value = s.selectedOptions[0]?.text ?? s.value;
        c.options = [...s.options].map((o) => o.text.trim()).filter(Boolean).slice(0, 16);
      }
      out.push(c);
    }
  }
  return out;
}

export function byRefId(ref: string): HTMLElement | null {
  const el = byRef.get(ref)?.deref() ?? null;
  return el && el.isConnected ? el : null;
}

// --------------------------------------------------------------------------------------------------------------
// finding the one a person means

export type Want = { control?: string; ref?: string; role?: string; near?: string; nth?: number; where?: string };
export type Found = { hit: Control } | { ask: string; choices: string[] } | { error: string; have?: string[] };

const ROLE_WORDS: Record<string, Role[]> = {
  button: ["button"], link: ["link", "tab"], tab: ["tab"], toggle: ["toggle", "checkbox", "tab"], checkbox: ["checkbox", "toggle"],
  field: ["field"], input: ["field"], choice: ["choice"], select: ["choice"], dropdown: ["choice"], option: ["option", "tab", "toggle"],
  menu: ["option"], row: ["row", "option"], filter: ["toggle", "tab", "field"], chip: ["toggle"], step: ["tab"], upload: ["upload"],
};

function score(c: Control, want: string[]): number {
  if (!want.length) return 0;
  const have = toks(c.name);
  if (!have.length) return 0;
  const hj = have.join(" "), wj = want.join(" ");
  if (hj === wj) return 3;
  if (hj.startsWith(wj + " ") || hj.startsWith(wj)) return 2.4 + Math.min(0.3, wj.length / Math.max(1, hj.length) * 0.3);
  const hit = want.filter((w) => have.some((h) => h === w || (w.length > 2 && (h.startsWith(w) || w.startsWith(h)))));
  const cover = hit.length / want.length;
  if (cover < 0.5) return 0;
  return 1 + cover - Math.min(0.5, (have.length - hit.length) * 0.06);
}

/** The control the words mean. Several equally good: a question with the choices, never a silent guess. */
export function find(w: Want, list: Control[] = scan({ hidden: true })): Found {
  if (w.ref) {
    const c = list.find((x) => x.ref === w.ref);
    return c ? { hit: c } : { error: `no control ${w.ref} on screen now` };
  }
  const want = toks(w.control ?? "");
  if (!want.length) return { error: "which control? say its words" };
  const roles = w.role ? ROLE_WORDS[w.role.toLowerCase()] ?? [w.role as Role] : null;
  const nearW = w.near ? toks(w.near) : [];
  let cands = list
    .map((c) => {
      let s = score(c, want);
      if (s && roles && !roles.includes(c.role)) s -= 0.4;
      if (s && w.where && !c.where.startsWith(w.where)) s -= 0.6;
      if (s && nearW.length) {
        const nh = toks(`${c.near ?? ""} ${c.value ?? ""}`);
        const ok = nearW.filter((x) => nh.some((h) => h === x || (x.length > 2 && (h.startsWith(x) || x.startsWith(h))))).length / nearW.length;
        s = ok >= 0.5 ? s + ok : 0;
      }
      if (s && c.where === "dialog") s += 0.15;     // an open popover or dialog is what the person is looking at
      if (s && c.visible) s += 0.05;
      if (s && (c.where === "menu" || c.where === "top")) s -= 0.1;
      return { c, s };
    })
    .filter((x) => x.s >= 1.4)
    .sort((a, b) => b.s - a.s);
  if (!cands.length) {
    const have = [...new Set(list.filter((c) => c.visible && c.name && c.where !== "menu" && c.where !== "top" && c.where !== "dock").map((c) => c.name))].slice(0, 30);
    return { error: `no control like “${w.control}” on this screen`, have };
  }
  const best = cands[0].s;
  let ties = cands.filter((x) => x.s >= best - 0.05).map((x) => x.c);
  // the same place twice (a link in the menu and in the page): one
  const key = (c: Control) => (c.el as HTMLAnchorElement).href || `${c.name}|${c.near ?? ""}|${c.where}`;
  ties = ties.filter((c, i) => ties.findIndex((x) => key(x) === key(c)) === i);
  if (ties.length > 1 && ties.some((c) => !c.disabled)) ties = ties.filter((c) => !c.disabled);
  if (w.nth !== undefined) {
    const same = cands.filter((x) => x.s >= best - 0.05).map((x) => x.c);
    const k = w.nth < 0 ? same.length + w.nth : w.nth - 1;
    if (same[k]) return { hit: same[k] };
    return { error: `there are ${same.length}, not ${w.nth}` };
  }
  if (ties.length === 1) return { hit: ties[0] };
  const choices = ties.slice(0, 6).map((c) => c.near ? `${c.name} · ${c.near}` : c.value ? `${c.name} · ${c.value}` : `${c.name} (${c.where})`);
  const distinct = [...new Set(choices)];
  if (distinct.length === 1) return { hit: ties[0] };
  return { ask: `There are ${ties.length} “${ties[0].name}”. Which one?`, choices: distinct };
}

// --------------------------------------------------------------------------------------------------------------
// the write gate

export type Held = { method: string; path: string; body: unknown };
export type Pending = {
  id: string; label: string; near?: string; held: Held[]; asked: string[]; ref?: string; at: number;
  release?: () => void; cancel?: (why: string) => void; repress?: () => Promise<unknown>;
};
type Waiter = Held & { go: () => void; stop: (e: Error) => void };

let windowUntil = 0;           // a voice press is running until then (ms, performance.now)
let windowConfirmed = false;   // the person already said yes to it
let waiters: Waiter[] = [];
let sent: Held[] = [];
let pending: Pending | null = null;
const pendingListeners = new Set<(p: Pending | null) => void>();
export const onPending = (f: (p: Pending | null) => void) => { pendingListeners.add(f); return () => void pendingListeners.delete(f); };
const setPending = (p: Pending | null) => { pending = p; pendingListeners.forEach((f) => f(p)); };
export const pendingNow = () => pending;
/** A tool that knows better words for what waits ("Accept 3 items: VAV 1-2-1, …") puts them on the card. */
export const relabelPending = (label: string) => { if (pending) setPending({ ...pending, label }); };

if (typeof window !== "undefined") {
  setWriteGate((method, path, body) => {
    if (performance.now() > windowUntil) return Promise.resolve();
    if (windowConfirmed) { sent.push({ method, path, body }); return Promise.resolve(); }
    return new Promise<void>((go, stop) => waiters.push({ method, path, body, go, stop }));
  });
  // the person's own click or key ends a voice press's window: what they do by hand is never held
  const end = (e: Event) => { if (e.isTrusted) windowUntil = 0; };
  window.addEventListener("pointerdown", end, true);
  window.addEventListener("keydown", end, true);
}

/** A write in plain words, for the question and the receipt ("POST review/decide · accept 12"). */
export function describeWrite(h: Held): string {
  const path = h.path.replace(/^\/api\/projects\/[^/]+\/[^/]+\//, "").replace(/^\/api\//, "").split("?")[0];
  const b = h.body as Record<string, unknown> | undefined;
  const bits: string[] = [];
  if (b && typeof b === "object") {
    for (const [k, v] of Object.entries(b)) {
      if (Array.isArray(v)) bits.push(`${k}: ${v.length}`);
      else if (v !== null && typeof v !== "object" && String(v).length < 40) bits.push(`${k}: ${v}`);
    }
  }
  return `${h.method === "DELETE" ? "delete" : h.method === "PATCH" ? "change" : "write"} ${path}${bits.length ? ` (${bits.slice(0, 4).join(", ")})` : ""}`;
}

type Gated = { held: Held[]; asked: string[]; sent: Held[]; navigated: boolean };

/** Run a voice interaction (a click, typing) under the gate: writes wait unless `confirmed`; the page's confirm()
 * dialogs are answered with `confirmed`. Resolves once the page has had time to start its writes. */
export async function gated(fn: () => void, confirmed: boolean, waitMs = 700): Promise<Gated> {
  const before = location.href;
  const asked: string[] = [];
  const wins = [window, ...roots().filter((r) => r.frame).map((r) => r.doc.defaultView!).filter(Boolean)];
  const natives = wins.map((w) => [w, w.confirm] as const);
  for (const w of wins) w.confirm = (msg?: string) => { asked.push(String(msg ?? "")); return confirmed; };
  windowUntil = performance.now() + 4000;
  windowConfirmed = confirmed;
  sent = [];
  const mine = waiters.length;
  try {
    fn();
  } finally {
    for (const [w, c] of natives) w.confirm = c;
  }
  const t0 = performance.now();
  while (performance.now() - t0 < waitMs) {
    await new Promise((r) => setTimeout(r, 40));
    if (waiters.length > mine || location.href !== before) break;
  }
  if (waiters.length > mine) await new Promise((r) => setTimeout(r, 120)); // a second write right after the first
  return { held: waiters.slice(mine).map(({ method, path, body }) => ({ method, path, body })), asked, sent: [...sent], navigated: location.href !== before };
}

/** Writes now waiting become the pending confirmation the dock shows (Confirm / Cancel) and the agent asks about. */
function hold(label: string, near: string | undefined, g: Gated, ref?: string, repress?: () => Promise<unknown>): Pending {
  const mine = waiters.filter((w) => g.held.some((h) => h.path === w.path && h.method === w.method));
  pending?.cancel?.("another action came first");
  const p: Pending = {
    id: `hold-${Date.now()}`, label, near, held: g.held, asked: g.asked, ref, at: Date.now(), repress,
    release: () => { mine.forEach((w) => w.go()); waiters = waiters.filter((w) => !mine.includes(w)); },
    cancel: (why) => { mine.forEach((w) => w.stop(new Error(`Cancelled: ${why}`))); waiters = waiters.filter((w) => !mine.includes(w)); },
  };
  setPending(p);
  setTimeout(() => { if (pending?.id === p.id) { p.cancel?.("no answer within 2 minutes"); setPending(null); } }, 120_000);
  return p;
}

/** A key press (or another interaction) that started a write: it waits for a yes like a press does. */
export function holdFor(label: string, g: Gated): { what: string; writes: string[]; asked: string[] } {
  const p = hold(label, undefined, g);
  return { what: g.asked[0] || label, writes: p.held.map(describeWrite), asked: g.asked };
}

/** The person said (or clicked) yes or no to what waits. */
export async function decidePending(yes: boolean): Promise<{ ok: boolean; text: string; sent?: string[]; error?: string }> {
  const p = pending;
  if (!p) return { ok: false, text: "", error: "nothing waits for a yes" };
  setPending(null);
  if (!yes) {
    p.cancel?.("you said no");
    return { ok: true, text: `Cancelled ${p.label}` };
  }
  if (p.held.length) {
    windowConfirmed = true;
    p.release?.();
    return { ok: true, text: `Done: ${p.label}`, sent: p.held.map(describeWrite) };
  }
  if (p.repress) { // the page asked with confirm() and was told no: press again, answering yes
    const r = await p.repress();
    return { ok: true, text: `Done: ${p.label}`, sent: ((r as Gated | undefined)?.sent ?? []).map(describeWrite) };
  }
  return { ok: true, text: p.label };
}

// --------------------------------------------------------------------------------------------------------------
// pressing and typing

export type Done = { ok: boolean; text: string; error?: string; needs_confirm?: { what: string; writes: string[]; asked: string[] };
  ask?: string; choices?: string[]; sent?: string[]; have?: string[]; navigated?: boolean };

const describe = (c: Control) => `${c.name}${c.near ? ` (${c.near})` : ""}`;

/** Press a control as a person would. `on`: for a toggle, the state wanted (nothing happens when it is already so). */
export async function press(c: Control, opts: { on?: boolean; confirmed?: boolean } = {}): Promise<Done> {
  const el = c.el;
  if (c.disabled && pending && pending.held.length) // the page greys its buttons while the held write is in flight
    return { ok: true, text: `Already waiting for your yes: ${pending.label}`,
      needs_confirm: { what: pending.label, writes: pending.held.map(describeWrite), asked: pending.asked } };
  if (c.role === "upload" || (el.tagName === "INPUT" && (el as HTMLInputElement).type === "file"))
    return { ok: false, text: "", error: "choosing a file from your computer needs your hands: click it and pick the file. I can use documents that are already uploaded (say which)." };
  if (c.disabled) return { ok: false, text: "", error: `“${c.name}” is greyed out now${c.why_disabled ? `: ${c.why_disabled}` : " (something it needs is missing or it is busy)"}` };
  if (opts.on !== undefined && c.state && (c.state === "on") === opts.on)
    return { ok: true, text: `${c.name} is already ${opts.on ? "on" : "off"}` };
  if (c.role === "field" || c.role === "choice") {
    (el as HTMLInputElement).focus();
    return { ok: true, text: `Put the cursor in ${c.name}` };
  }
  el.scrollIntoView?.({ block: "nearest", inline: "nearest" });
  const run = () => gated(() => {
    if (typeof el.click !== "function" || el.tagName === "TR" || el.classList.contains("ag-row")) el.dispatchEvent(new MouseEvent("click", { bubbles: true }));
    else el.click();
  }, !!opts.confirmed);
  const g = await run();
  const label = describe(c);
  if (!opts.confirmed && (g.held.length || g.asked.length)) {
    const p = hold(label, c.near, g, c.ref, g.held.length ? undefined : () => {
      const again = byRefId(c.ref);
      return again ? gated(() => (typeof again.click === "function" ? again.click() : again.dispatchEvent(new MouseEvent("click", { bubbles: true }))), true) : Promise.resolve();
    });
    return { ok: true, text: `Waiting for your yes: ${label}`,
      needs_confirm: { what: g.asked[0] || label, writes: p.held.map(describeWrite), asked: g.asked } };
  }
  const now = c.role === "toggle" || c.role === "checkbox" ? (stateOf(el, c.role) === "on" ? " · on" : stateOf(el, c.role) === "off" ? " · off" : "") : "";
  return { ok: true, text: `Pressed ${label}${now}`, sent: g.sent.map(describeWrite), navigated: g.navigated };
}

type Field = HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement;

/** A value typed or picked the way React sees a person's typing. Returns what the field shows now. */
export function typeInto(el: Field | HTMLElement, value: string): string {
  if (el instanceof HTMLSelectElement) {
    const v = norm(value);
    const opts = [...el.options];
    const opt = opts.find((o) => norm(o.text) === v || norm(o.value) === v)
      ?? opts.find((o) => norm(o.text).startsWith(v))
      ?? opts.find((o) => o.text.trim() && (norm(o.text).includes(v) || v.includes(norm(o.text))));
    if (!opt) throw new Error(`“${value}” is not one of the choices: ${opts.map((o) => o.text).filter(Boolean).slice(0, 12).join(", ")}`);
    Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, "value")!.set!.call(el, opt.value);
    el.dispatchEvent(new Event("change", { bubbles: true }));
    return opt.text;
  }
  if (el instanceof HTMLInputElement && (el.type === "checkbox" || el.type === "radio")) {
    const want = !/^(no|off|false|0|uncheck(ed)?|clear(ed)?|unticked?)$/i.test(value.trim());
    if (el.checked !== want) el.click();
    return el.checked ? "on" : "off";
  }
  if (!(el instanceof HTMLInputElement) && !(el instanceof HTMLTextAreaElement)) {
    if (el.isContentEditable) { el.textContent = value; el.dispatchEvent(new InputEvent("input", { bubbles: true })); return value; }
    throw new Error("that is not a field");
  }
  const proto = el instanceof HTMLTextAreaElement ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
  Object.getOwnPropertyDescriptor(proto, "value")!.set!.call(el, value);
  el.dispatchEvent(new Event("input", { bubbles: true }));
  el.dispatchEvent(new Event("change", { bubbles: true }));
  return value;
}

/** The fields of the screen (the open dialog's first), with the words a person would call them by. */
export function fields(): Control[] {
  const all = scan().filter((c) => c.role === "field" || c.role === "choice" || c.role === "checkbox" || c.role === "radio");
  const dialog = all.filter((c) => c.where === "dialog");
  const rest = all.filter((c) => c.where !== "dialog" && c.where !== "dock" && c.where !== "top");
  return [...dialog, ...rest];
}

/** A box that filters as you type ("Find a note", a search field): typing in it is the whole action. */
export function isSearch(el: HTMLElement): boolean {
  const f = el as HTMLInputElement;
  const words = `${f.getAttribute("aria-label") ?? ""} ${f.placeholder ?? ""} ${f.title ?? ""}`.trim();
  return f.type === "search" || f.getAttribute("role") === "searchbox" || /^(find|search|filter)\b/i.test(words);
}

/** Several fields in one go, under the gate (a field that saves as you type waits for a yes). */
/** The button that saves what a field holds: its form's submit button, else the first primary button in the card or
 * panel around it ("Add the note"). Typing saves nothing; this is the press that would. */
export function saveButtonOf(el: HTMLElement): string | null {
  let a: HTMLElement | null = el.parentElement;
  for (let k = 0; a && k < 6; k++, a = a.parentElement) {
    const b = a.querySelector<HTMLButtonElement>("button[type=submit], button.primary") ??
      (a.tagName === "FORM" ? a.querySelector<HTMLButtonElement>("button:not([type=button])") : null);
    if (b && shown(b)) return nameOf(b, "button").replace(/\s+/g, " ").trim() || null;
    if (a.matches("form, .card, [role=dialog], .pop, section")) break;
  }
  return null;
}

export async function fill(want: { field: string; value: string }[], confirmed: boolean): Promise<Done & { filled: string[]; missed: string[]; fields_here: string[]; save_with?: string; search?: boolean }> {
  let list = fields();
  for (let k = 0; k < 40 && (!list.length || !list.some((c) => score(c, toks(want[0].field)) >= 1.4)); k++) {
    await new Promise((r) => setTimeout(r, 100)); // a page just opened may still be loading its form
    list = fields();
  }
  const filled: string[] = [], missed: string[] = [];
  let first: HTMLElement | null = null;
  const g = await gated(() => {
    for (const { field, value } of want) {
      const f = find({ control: field }, list);
      if (!("hit" in f)) { missed.push(field); continue; }
      first ??= f.hit.el;
      if (f.hit.disabled) { missed.push(`${field} (greyed out)`); continue; }
      try {
        filled.push(`${f.hit.name.replace(/\s*\(.*\)\s*$/, "")}: ${typeInto(f.hit.el as Field, String(value ?? ""))}`);
      } catch (e) {
        missed.push(`${field}: ${(e as Error).message}`);
      }
    }
  }, confirmed, 400);
  const here = list.map((c) => c.name.replace(/\s*\(.*\)\s*$/, "")).filter(Boolean);
  if (!filled.length) return { ok: false, text: "", error: `no field like ${missed.map((m) => `“${m}”`).join(", ")}; the page has: ${here.join("; ") || "no fields"}`, filled, missed, fields_here: here };
  const out: Done & { filled: string[]; missed: string[]; fields_here: string[]; save_with?: string; search?: boolean } = { ok: true, text: `Typed ${filled.join(" · ")}`, filled, missed, fields_here: here, sent: g.sent.map(describeWrite) };
  // a search or filter box applies as you type: nothing to save
  if (first && !isSearch(first)) out.save_with = saveButtonOf(first) ?? undefined;
  if (first && isSearch(first)) out.search = true;
  if (!confirmed && (g.held.length || g.asked.length)) {
    const p = hold(`save ${filled.join(", ")}`, undefined, g);
    out.needs_confirm = { what: `save ${filled.join(", ")}`, writes: p.held.map(describeWrite), asked: g.asked };
    out.text = `${out.text} · waiting for your yes to save it`;
  }
  return out;
}

// --------------------------------------------------------------------------------------------------------------
// data grids

type Grid = { name: string; api: GridApi<any> };
const grids = new Map<string, Grid>();
/** A page's AG Grid, so voice can filter, sort, select and read it: `onGridReady={(e) => registerGrid("review", e.api)}`. */
export function registerGrid(name: string, api: GridApi<any> | null) {
  if (api) grids.set(name, { name, api });
  else grids.delete(name);
}
function liveGrids(): Grid[] {
  for (const [k, g] of grids) if (g.api.isDestroyed?.()) grids.delete(k);
  return [...grids.values()];
}

function columns(api: GridApi<any>) {
  return (api.getColumns() ?? []).filter((c) => c.isVisible() && (c.getColDef().headerName || c.getColDef().field))
    .map((c) => ({ id: c.getColId(), name: c.getColDef().headerName ?? c.getColDef().field ?? c.getColId(), col: c }));
}
function cell(api: GridApi<any>, node: any, colId: string): string {
  const v = api.getCellValue({ rowNode: node, colKey: colId, useFormatter: true });
  return v == null ? "" : typeof v === "number" ? String(Math.round(v * 1000) / 1000) : String(v);
}
function rowText(api: GridApi<any>, node: any, cols = columns(api)): string {
  return cols.map((c) => cell(api, node, c.id)).filter((x) => x && x !== "0" && x !== "–").join(" · ");
}

export type GridOp = {
  grid?: string; filter?: string; sort?: string; order?: "asc" | "desc" | "none";
  select?: string; where?: { column: string; op?: string; value: string | number }[]; open?: string; read?: boolean; limit?: number;
  selected?: boolean;  // with read: the selected rows rather than the first shown
};

function rowMatches(api: GridApi<any>, node: any, words: string[], cols: ReturnType<typeof columns>): boolean {
  const t = toks(rowText(api, node, cols)).join(" ");
  return words.every((w) => t.includes(w));
}

function whereOk(api: GridApi<any>, node: any, cols: ReturnType<typeof columns>, where: NonNullable<GridOp["where"]>): boolean {
  return where.every((w) => {
    const c = cols.find((x) => norm(x.name) === norm(w.column)) ?? cols.find((x) => norm(x.name).includes(norm(w.column)) || norm(w.column).includes(norm(x.name)));
    if (!c) throw new Error(`no column “${w.column}”; columns: ${cols.map((x) => x.name).join(", ")}`);
    const raw = api.getCellValue({ rowNode: node, colKey: c.id });
    const op = (w.op ?? "=").toLowerCase();
    let v: number | string = w.value;
    if (typeof raw === "number") {
      let n = typeof v === "number" ? v : parseFloat(String(v).replace("%", ""));
      if (/%/.test(String(v)) || (raw <= 1 && n > 1)) n = n / 100;
      v = n;
      return op === ">" || op === "above" || op === "over" ? raw > n : op === ">=" ? raw >= n : op === "<" || op === "below" || op === "under" ? raw < n : op === "<=" ? raw <= n : Math.abs(raw - n) < 1e-9;
    }
    const s = norm(String(raw ?? "")), q = norm(String(v));
    return op === "!=" || op === "not" ? !s.includes(q) : op === "contains" ? s.includes(q) : s === q || s.includes(q);
  });
}

/** One thing on a grid. Filtering types into the page's own filter box when it has one, so the page shows it. */
export function gridDo(op: GridOp): Done & { rows?: string[]; count?: number; selected?: number; columns?: string[] } {
  const all = liveGrids();
  if (!all.length) {
    // an empty page says why in its own words ("No point schedule yet: build it from…"): pass that on, so the agent
    // tells the person instead of trying again
    const empty = document.querySelector(".page .empty, main .empty, .page [class*=empty]")?.textContent?.replace(/\s+/g, " ").trim();
    return { ok: false, text: "", error: empty ? `no table on this page yet. The page says: “${clip(empty, 200)}”`
      : "there is no table here; the grids are on Review, Point schedule and Data tables" };
  }
  const g = op.grid ? all.find((x) => norm(x.name).includes(norm(op.grid!))) ?? all[0] : all[0];
  const api = g.api;
  const cols = columns(api);
  const did: string[] = [];
  if (op.filter !== undefined) {
    const box = [...document.querySelectorAll<HTMLInputElement>(".page input.input, .page input[type=search]")].find((i) => /filter|find|search/i.test(`${i.placeholder} ${i.getAttribute("aria-label") ?? ""}`) && i.getClientRects().length);
    if (box) typeInto(box, op.filter);
    else api.setGridOption("quickFilterText", op.filter);
    did.push(op.filter ? `filtered “${op.filter}”` : "filter cleared");
  }
  if (op.sort) {
    const c = cols.find((x) => norm(x.name) === norm(op.sort!)) ?? cols.find((x) => norm(x.name).includes(norm(op.sort!)) || norm(op.sort!).includes(norm(x.name)));
    if (!c) return { ok: false, text: "", error: `no column “${op.sort}”; columns: ${cols.map((x) => x.name).join(", ")}` };
    const order = op.order === "none" ? null : op.order ?? "asc";
    api.applyColumnState({ state: [{ colId: c.id, sort: order }], defaultState: { sort: null } });
    did.push(order ? `sorted by ${c.name} ${order === "asc" ? "up" : "down"}` : "sort cleared");
  }
  const shownNodes = () => { const out: any[] = []; api.forEachNodeAfterFilterAndSort((n) => n.data && out.push(n)); return out; };
  if (op.select !== undefined || op.where) {
    const s = norm(op.select ?? "");
    if (s === "none" || s === "nothing" || s === "clear") { api.deselectAll(); did.push("selection cleared"); }
    else {
      let nodes = shownNodes();
      if (op.where?.length) nodes = nodes.filter((n) => whereOk(api, n, cols, op.where!));
      const first = s.match(/^(first|top|last)\s+(\d+)$/);
      if (first) nodes = first[1] === "last" ? nodes.slice(-Number(first[2])) : nodes.slice(0, Number(first[2]));
      else if (s && !["all", "everything", "these", "them", "all of them", "every row", "shown", "all shown"].includes(s)) {
        const w = toks(s);
        nodes = nodes.filter((n) => rowMatches(api, n, w, cols));
      }
      if (!nodes.length) return { ok: false, text: "", error: `no row matches${op.select ? ` “${op.select}”` : ""}${op.where ? " those conditions" : ""}` };
      api.deselectAll();
      api.setNodesSelected({ nodes, newValue: true });
      api.ensureNodeVisible(nodes[0], "top");
      did.push(`selected ${nodes.length} row${nodes.length === 1 ? "" : "s"}`);
    }
  }
  if (op.open) {
    const node = shownNodes().find((n) => rowMatches(api, n, toks(op.open!), cols));
    if (!node) return { ok: false, text: "", error: `no row like “${op.open}”` };
    api.ensureNodeVisible(node, "middle");
    const rowEl = document.querySelector(`.ag-row[row-id="${CSS.escape(String(node.id))}"] .ag-cell`);
    rowEl?.dispatchEvent(new MouseEvent("dblclick", { bubbles: true }));
    did.push(`opened ${clip(rowText(api, node, cols), 50)}`);
  }
  const nodes = shownNodes();
  const sel = api.getSelectedNodes();
  const lim = op.limit ?? 8;
  return {
    ok: true, text: did.length ? `${g.name}: ${did.join(", ")}` : `${g.name}: ${nodes.length} rows`,
    count: nodes.length, selected: sel.length, columns: cols.map((c) => c.name),
    rows: (sel.length && (op.select || op.where || op.selected) ? sel : nodes).slice(0, lim).map((n) => clip(rowText(api, n, cols), 140)),
  };
}

function gridSummary() {
  return liveGrids().map((g) => {
    const api = g.api;
    const cols = columns(api);
    let n = 0;
    const first: any[] = [];
    api.forEachNodeAfterFilterAndSort((x) => { if (x.data) { n++; if (first.length < 5) first.push(x); } });
    const sort = (api.getColumnState() ?? []).filter((c) => c.sort).map((c) => `${cols.find((x) => x.id === c.colId)?.name ?? c.colId} ${c.sort}`);
    const filter = api.getGridOption("quickFilterText");
    return { grid: g.name, rows: n, selected: api.getSelectedNodes().length, columns: cols.map((c) => c.name).join(", "),
      ...(filter ? { filter } : {}), ...(sort.length ? { sort: sort.join(", ") } : {}), first: first.map((x) => clip(rowText(api, x, cols), 110)) };
  });
}

// --------------------------------------------------------------------------------------------------------------
// the picture of the screen

function viewerNow(): Record<string, unknown> | undefined {
  const a = activeViewer();
  const s = a?.state();
  if (a && s) {
    const out: Record<string, unknown> = { viewer: a.title || a.viewer };
    if (s.unit) out.unit = s.unit;
    if (s.view) out.view = s.view;
    if (s.explode) out.explode = Math.round(s.explode * 10) / 10;
    for (const k of ["xray", "cutaway", "flow", "labels", "tags", "playing"] as const) if (s[k]) out[k] = true;
    if (s.section?.on) out.section = `${s.section.axis} ${Math.round(s.section.at * 100)}%`;
    if (s.selected) out.selected = s.selected;
    if (s.playback) out.test = `${s.playback.title}, step ${s.playback.step + 1} of ${s.playback.steps}`;
    return out;
  }
  const v = bus.current();
  return v ? { viewer: v.viewer.replace(/_/g, " ") } : undefined;
}

/** The page's own words as the person reads them, top to bottom: its title, intro, headings, labels and text, the
 * dock, menu and top bar left out. Sent with every typed question so the agent can always say what a page is, even
 * one nobody described for it (agent/foundations.py SCREENS). Cut to `max` characters. */
export function pageReads(max = 2400): string {
  const main = document.getElementById("main");
  if (!main) return "";
  const lines = (main.innerText || "").split("\n").map((l) => l.replace(/\s+/g, " ").trim()).filter(Boolean);
  const out: string[] = [];
  let n = 0;
  for (const l of lines) {
    if (out[out.length - 1] === l) continue;
    if (n + l.length > max) { out.push("…"); break; }
    out.push(l);
    n += l.length + 1;
  }
  return out.join("\n");
}

export type Snapshot = Record<string, unknown>;

/** What the person sees, small enough to send before every voice turn (about 1-3 KB). */
export function snapshot(screen: { title?: string; project?: string | null; focus?: { label: string } | null; floor?: { label: string } | null;
  selection?: { label: string }[]; setup_step?: { label: string } | null; document?: { label: string } | null }, max = 45): Snapshot {
  const list = scan();
  const out: Snapshot = { route: location.pathname + location.search };
  if (screen.title) out.page = screen.title;
  if (screen.project) out.project = screen.project;
  if (screen.setup_step) out.step = screen.setup_step.label;
  if (screen.focus) out.focus = screen.focus.label;
  if (screen.floor) out.floor = screen.floor.label;
  if (screen.document) out.document = screen.document.label;
  if (screen.selection?.length) out.selection = screen.selection.slice(0, 6).map((s) => s.label).join(", ") + (screen.selection.length > 6 ? ` +${screen.selection.length - 6}` : "");
  const dlg = list.find((c) => c.where === "dialog");
  if (dlg) {
    const box = dlg.el.closest(DIALOG) as HTMLElement | null;
    out.dialog = clip(box?.getAttribute("aria-label") || textOf(box?.querySelector("h1, h2, h3, b") ?? box ?? dlg.el) || "open", 60);
  }
  const on = list.filter((c) => (c.role === "tab" || c.role === "toggle") && c.state === "on" && c.where !== "menu").map((c) => c.name);
  if (on.length) out.on = [...new Set(on)].slice(0, 12).join(" | ");
  const fieldList = list.filter((c) => (c.role === "field" || c.role === "choice" || c.role === "checkbox") && c.where !== "dock" && c.where !== "top" && c.name);
  if (fieldList.length)
    out.fields = fieldList.slice(0, 14).map((c) => `${clip(c.name, 40)}=${c.role === "checkbox" ? c.state : JSON.stringify(c.value ?? "")}${c.disabled ? " (greyed)" : ""}${c.options ? ` of [${c.options.slice(0, 8).join("|")}]` : ""}`);
  const rank = (c: Control) => (c.where === "dialog" ? 0 : c.where === "steps" ? 1 : c.where === "page" && c.visible ? 2 : c.where === "source" || c.where === "viewer" ? 3 : c.where === "page" ? 4 : c.where === "tabs" ? 5 : 9);
  const acts = list.filter((c) => c.name && !["field", "choice", "checkbox"].includes(c.role) && !["menu", "top", "dock"].includes(c.where))
    .sort((a, b) => rank(a) - rank(b));
  const seen = new Set<string>();
  const ctl: string[] = [];
  for (const c of acts) {
    const s = `${clip(c.name, 44)}${c.near ? ` @${clip(c.near, 30)}` : ""}${c.state === "on" ? " [on]" : ""}${c.disabled ? " [greyed]" : ""}${c.role === "tab" || c.role === "link" || c.role === "toggle" || c.role === "option" ? ` (${c.role})` : ""}${c.where === "dialog" ? " {dialog}" : !c.visible ? " {below}" : ""}`;
    if (seen.has(s)) continue;
    seen.add(s);
    ctl.push(s);
    if (ctl.length >= max) break;
  }
  out.controls = ctl;
  const more = acts.length - ctl.length;
  if (more > 0) out.more_controls = more;
  const gs = gridSummary();
  if (gs.length) out.grids = gs;
  const v = viewerNow();
  if (v) out.view = v;
  if (pending) out.waiting_for_yes = pending.label;
  const reads = pageReads(800);
  if (reads) out.reads = reads;  // the page's own words, so "what is this page" needs no read_screen
  return out;
}

if (typeof window !== "undefined") (window as any).pmScreen = { scan, find, snapshot, gridDo };
