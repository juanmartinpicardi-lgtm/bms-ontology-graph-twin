// The agent's screen actions (D4a, spec-agent §6 "Drive the screen"): navigate, show_floor, select, highlight,
// focus, set_view, open_document, open_source, undo. Both brains call them: the text agent's tool calls arrive as `ui` events,
// the voice model's as Live function calls. Each runs here, in the browser, with React routing (no reload) and the
// viewers' command API (viewerBus.ts), and returns a receipt the dock shows with Undo. Nothing here writes data.
import { get, pp } from "../api/client";
import { AREAS, OVERVIEW, PROJECTS, PROJECT_PAGES, SHARED, projectPath, type Item } from "../nav";
import type { Screen, ThemePref } from "../state";
import * as bus from "./viewerBus";

export type ActionReceipt = {
  id: string;
  tool: string;
  args: Record<string, any>;
  ok: boolean;
  text: string;          // "Opened Digital twin · Level 2"
  error?: string;
  ms: number;            // from the call to the screen changed
  at: number;            // Date.now() when the screen changed
  undone?: boolean;
  latency_ms?: number;   // voice: from the end of speech to the screen changed
  detail?: unknown;      // what the agent is told besides the receipt (a simulation's steps, a form's fields)
};

type Undo = { path?: string; viewer?: { win: Window; viewer: string; n: number }; theme?: ThemePref; dock?: boolean };

export type Ctx = {
  navigate: (to: string) => void;
  path: () => string;               // location.pathname + search now
  project: string | null;
  screen: () => Screen;
  theme: ThemePref;
  setTheme: (t: ThemePref) => void;
  dockOpen: boolean;
  setDock: (o: boolean) => void;
  showDocument: (d: { url: string; name: string; page?: number } | null) => void;
};

const undos: { id: string; undo: Undo }[] = [];
let n = 0;
const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));

// pages ------------------------------------------------------------------------------------------------------------

// A key both menus have (memory): the project's page when a project is open, else the app's. "all-memory" is the
// app's Memory page from inside a project.
function pageItem(key: string, project?: string | null): { item: Item; scope: "project" | "app" } | null {
  const appKey = key === "all-memory" ? "memory" : key;
  const p = key === "all-memory" ? undefined : PROJECT_PAGES.find((i) => i.key === key);
  const a = [...OVERVIEW, ...PROJECTS, ...SHARED].find((i) => i.key === appKey);
  if (p && (project || !a)) return { item: p, scope: "project" };
  return a ? { item: a, scope: "app" } : p ? { item: p, scope: "project" } : null;
}

function pagePath(key: string, project: string | null): string {
  const area = AREAS.find((a) => a.key === key && key !== "projects"); // the menu's areas: their first page
  if (area) return area.home;
  const found = pageItem(key, project);
  if (!found) throw new Error(`no page “${key}” in this app yet`);
  const { item, scope } = found;
  if (scope === "project") {
    if (!project) throw new Error(`open a project first: ${item.title} is a project page`);
    return item.later !== undefined ? `/p/${project}/later/${item.key}` : projectPath(project, item.key);
  }
  if (item.key === "projects" || item.key === "setup") return `/${item.key}`;
  return item.later !== undefined ? `/later/${item.key}` : `/${item.key}`;
}

const titleOf = (key: string) => pageItem(key)?.item.title ?? AREAS.find((a) => a.key === key)?.title ?? key;

// citations -------------------------------------------------------------------------------------------------------

const CITE_KINDS = /^(src|seq|issue|rel):/;
const NODE_IDS = /^(eq|pt|loc|ctl|ctrl|net|unit|floor|room|building|site|sys):/;
const citeName = (id: string) => {
  const bare = id.replace(/^[a-z]+:/, "");
  return (bare.split("/").pop() ?? bare).replace(/#p(\d+)$/, " page $1").replace(/#r(\d+)$/, " row $1");
};

/** A citation in an answer, clicked (item 12): a unit, point or place is shown on the page that is open when that
 * page can show it (the twin, the graph, the unit's 3D page, the plant), else opened in the tree; a page, a sequence,
 * an issue or a link opens where it was read, beside the page (item 3). Same actions, receipts and Undo as the agent's
 * own (D4). */
export async function openCite(id: string, ctx: Ctx): Promise<ActionReceipt> {
  if (CITE_KINDS.test(id)) return runAction("open_source", { ref: id }, ctx);
  if (!NODE_IDS.test(id)) return runAction("open_source", { ref: id }, ctx); // a name: resolved to a node first
  const path = ctx.path();
  const point = id.startsWith("pt:");
  if (/\/(twin|graph|plant)(\?|$)/.test(path) || (/\/equipment(\?|$)/.test(path) && point)) {
    const r = await runAction("select", { target: id }, ctx);
    if (r.ok) return r;
  }
  if (!point && !/^(loc|floor|room|building|site):/.test(id) && !/\/tree(\?|$)/.test(path))
    return runAction("navigate", { page: "equipment", equipment: id }, ctx, { equipment: { id, name: citeName(id) } });
  return runAction("navigate", { page: "tree", node: id }, ctx, { node: { id, name: citeName(id) } });
}

// names -> nodes ---------------------------------------------------------------------------------------------------

type Node = { id: string; name: string; class?: string; kind?: string };

async function resolve(ctx: Ctx, q: string, kind = "equipment"): Promise<{ node: Node; of: number }> {
  if (!ctx.project) throw new Error("open a project first");
  const focus = ctx.screen().focus;
  const r = await get<{ nodes: Node[]; exact: boolean; why?: string }>(`${pp(ctx.project)}/resolve?q=${encodeURIComponent(q)}&kind=${kind}`);
  if (!r.nodes.length) throw new Error(r.why ?? `nothing called “${q}”`);
  // "the AHU" while one AHU is on screen: that one
  const onScreen = focus && r.nodes.find((x) => x.id === focus.id);
  return { node: onScreen ?? r.nodes[0], of: r.nodes.length };
}

async function equipPage(ctx: Ctx, target: string, resolved?: Node): Promise<{ node: Node; note: string; nav: boolean }> {
  const { node, of } = resolved ? { node: resolved, of: 1 } : await resolve(ctx, target);
  const focus = ctx.screen().focus;
  const note = of > 1 ? ` (one of ${of} matches)` : "";
  if (focus?.id === node.id && /\/equipment/.test(ctx.path())) return { node, note, nav: false };
  ctx.navigate(`${projectPath(ctx.project!, "equipment")}?equip=${encodeURIComponent(node.id)}`);
  return { node, note, nav: true };
}

// the DOM controls of a React page (search box, filter chips): typed and clicked as a person would ------------------

function setInput(el: HTMLInputElement, value: string) {
  const setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value")!.set!;
  setter.call(el, value);
  el.dispatchEvent(new Event("input", { bubbles: true }));
}

function pageSearch(value: string): boolean {
  const el = document.querySelector<HTMLInputElement>(".page .input-icon input, .page input[type=search], .page input.input");
  if (!el) return false;
  setInput(el, value);
  return true;
}

function pageChip(label: string): string | null {
  const want = label.toLowerCase().replace(/s$/, "");
  // chips, sub-tabs and the guided setup's steps ("6 Knowledge": the number is left out when matching)
  const chips = [...document.querySelectorAll<HTMLButtonElement>(".page button.chip, .page .seg button, .page .setup-steps button")];
  const text = (b: HTMLButtonElement) => (b.textContent ?? "").trim().toLowerCase().replace(/^\d+\s+/, "");
  const hit = chips.find((b) => (b.firstChild?.textContent ?? b.textContent ?? "").trim().toLowerCase().replace(/s$/, "") === want)
    ?? chips.find((b) => text(b).startsWith(want));
  hit?.click();
  return hit ? ((hit.firstChild?.textContent ?? "").trim() || (hit.textContent ?? "").trim()) : null;
}

// forms: a dictated value typed into the field a person would (fill_form) ----------------------------------------------

type Field = HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement;
const words = (s: string) => s.toLowerCase().replace(/[^a-z0-9 ]+/g, " ").split(/\s+/).filter((w) => w.length > 1);

/** The fields of the page on screen with the words a person would call them by: label, hint, aria-label, name. */
function formFields(): { el: Field; name: string }[] {
  const root = document.querySelector(".page") ?? document.querySelector("main") ?? document.body;
  const out: { el: Field; name: string }[] = [];
  for (const el of root.querySelectorAll<Field>("input, textarea, select")) {
    if (el instanceof HTMLInputElement && ["hidden", "file", "checkbox", "radio", "button", "submit"].includes(el.type)) continue;
    if (el.disabled || el.closest(".dock")) continue;
    const label = el.closest("label")?.childNodes[0]?.textContent ?? (el.id ? document.querySelector(`label[for="${el.id}"]`)?.textContent : "") ?? "";
    const name = [label, el.getAttribute("aria-label"), "placeholder" in el ? el.placeholder : "", el.name].filter(Boolean).join(" · ").trim();
    if (name) out.push({ el, name });
  }
  return out;
}

/** A field's name as a person says it: its label or hint, without the hint's aside ("Address (you can find…)"). */
const fieldName = (name: string) => name.split(" · ")[0].replace(/\s*\(.*\)\s*$/, "").trim();

function bestField(fields: { el: Field; name: string }[], want: string) {
  const w = words(want);
  const score = (n: string) => {
    const have = words(n);
    return w.filter((x) => have.some((h) => h.startsWith(x) || x.startsWith(h))).length / Math.max(1, w.length);
  };
  const ranked = fields.map((f) => ({ f, s: score(f.name) })).sort((a, b) => b.s - a.s);
  return ranked[0] && ranked[0].s >= 0.5 ? ranked[0].f : null;
}

function typeInto(el: Field, value: string): string {
  if (el instanceof HTMLSelectElement) {
    const v = value.toLowerCase();
    const opt = [...el.options].find((o) => o.text.toLowerCase() === v || o.value.toLowerCase() === v)
      ?? [...el.options].find((o) => o.text.toLowerCase().includes(v) || v.includes(o.text.toLowerCase()) && o.text.trim());
    if (!opt) throw new Error(`“${value}” is not one of the choices: ${[...el.options].map((o) => o.text).filter(Boolean).slice(0, 12).join(", ")}`);
    Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, "value")!.set!.call(el, opt.value);
    el.dispatchEvent(new Event("change", { bubbles: true }));
    return opt.text;
  }
  const proto = el instanceof HTMLTextAreaElement ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
  Object.getOwnPropertyDescriptor(proto, "value")!.set!.call(el, value);
  el.dispatchEvent(new Event("input", { bubbles: true }));
  el.dispatchEvent(new Event("change", { bubbles: true }));
  return value;
}

function pressButton(label: string): string {
  const root = document.querySelector(".page") ?? document.querySelector("main") ?? document.body;
  const w = words(label).join(" ");
  const buttons = [...root.querySelectorAll<HTMLButtonElement>("button")].filter((b) => !b.closest(".dock"));
  const text = (b: HTMLButtonElement) => words(b.textContent ?? b.title ?? "").join(" ");
  const hit = buttons.find((b) => text(b) === w) ?? buttons.find((b) => text(b).startsWith(w)) ?? buttons.find((b) => w && text(b).includes(w));
  if (!hit) throw new Error(`no button “${label}” on this page`);
  if (hit.disabled) throw new Error(`“${(hit.textContent ?? label).trim()}” cannot be pressed yet: a field it needs is empty`);
  hit.click();
  return (hit.textContent ?? label).trim();
}

// sequences: the simulation (simulate) ----------------------------------------------------------------------------------

type SeqList = { kind: string; why?: string; sequences?: { id: string; title: string; scope: string; nodes: { id: string; label: string }[] }[] };

/** The sequence the person means: by its title or a unit it covers (in their words), else the unit on screen. */
async function pickSequence(ctx: Ctx, of: string): Promise<{ id: string; title: string }> {
  const d = await get<SeqList>(`${pp(ctx.project!)}/sequences`);
  if (d.kind !== "document" || !d.sequences?.length)
    throw new Error(d.why ?? "this building's sequences were read from its documents: they have no simulation yet");
  const seqs = d.sequences;
  const norm = (s: string) => s.toLowerCase().replace(/[^a-z0-9]+/g, "");
  const q = norm(of);
  if (q) {
    const byTitle = seqs.find((s) => norm(s.title).includes(q) || q.includes(norm(s.title)));
    if (byTitle) return byTitle;
    // a unit: the sequence written for its kind (VAV 1-2-81 -> VAV zone control, not the AHU's that mentions it),
    // else one that names it
    const kind = of.toLowerCase().match(/\b(vav|ahu|air handl\w*|chill\w*|boil\w*|hot water|chilled water|pump|tower)/)?.[1];
    const about = kind ? (kind === "ahu" || kind.startsWith("air handl") ? "air handler" : kind.startsWith("chill") ? "chill" : kind.startsWith("boil") ? "hot water" : kind) : "";
    const named = seqs.filter((s) => s.nodes.some((n) => norm(n.label) === q || norm(n.label).endsWith(q)));
    const byKind = about && (named.find((s) => s.title.toLowerCase().includes(about)) ?? seqs.find((s) => `${s.title} ${s.scope}`.toLowerCase().includes(about)));
    if (byKind) return byKind;
    if (named.length) return named[0];
    throw new Error(`no sequence for “${of}”; there are: ${seqs.map((s) => s.title).join("; ")}`);
  }
  const qs = new URLSearchParams(ctx.path().split("?")[1] ?? "");
  const open = qs.get("seq") && seqs.find((s) => s.id === qs.get("seq"));
  if (open) return open;
  const focus = ctx.screen().focus;
  const mine = focus && seqs.find((s) => s.nodes.some((n) => n.id === focus.id));
  return mine || seqs[0];
}

// viewers ----------------------------------------------------------------------------------------------------------

/** The system test (D6) whose title best matches the words, for the unit or plant on screen, with its playback. */
async function systemTest(ctx: Ctx, words: string) {
  if (!ctx.project) throw new Error("open a project first");
  const path = ctx.path();
  const qs = new URLSearchParams(path.split("?")[1] ?? "");
  let query: string;
  if (/\/plant(\?|$)/.test(path)) {
    const sys = qs.get("system") ?? (await get<{ plants: { id: string }[] }>(`${pp(ctx.project)}/plant3d`)).plants[0]?.id;
    if (!sys) throw new Error("no plant on this page");
    query = `system=${encodeURIComponent(sys)}`;
  } else {
    const eq = qs.get("equip") ?? ctx.screen().focus?.id;
    if (!eq) throw new Error("open a unit or the plant view first: system tests play on one of them");
    query = `equip=${encodeURIComponent(eq)}`;
  }
  type List = { available: boolean; why?: string; scenarios: { id: string; title: string; unit: string; applies: boolean }[] };
  const list = await get<List>(`${pp(ctx.project)}/systest/scenarios?${query}`);
  if (!list.available) throw new Error(list.why ?? "no system tests here");
  const ws = words.toLowerCase().split(/[^a-z0-9]+/).filter((w) => w.length > 2 && !["test", "the", "run", "play"].includes(w));
  const score = (t: string) => ws.filter((w) => t.toLowerCase().includes(w)).length;
  const cands = list.scenarios.filter((x) => x.applies).sort((a, b) => score(b.title) - score(a.title));
  const best = cands[0];
  if (!best || (ws.length && !score(best.title)))
    throw new Error(`no system test like “${words}” here; there are: ${cands.slice(0, 6).map((x) => x.title).join("; ")}`);
  const playback = await get<unknown>(`${pp(ctx.project)}/systest/playback?scenario=${encodeURIComponent(best.id)}&unit=${encodeURIComponent(best.unit)}`);
  return { title: best.title, unit: best.unit, playback };
}

async function viewerAfter(nav: boolean, since: number, kind?: string) {
  const v = nav ? await bus.waitFor(kind, 15000, since) : bus.current(kind) ?? (await bus.waitFor(kind, 4000));
  if (!v) throw new Error("no 3D view is on this page");
  return v;
}

async function run(v: NonNullable<ReturnType<typeof bus.current>>, steps: [string, Record<string, unknown>][], undo: Undo) {
  const results: bus.Receipt[] = [];
  for (const [cmd, a] of steps) {
    const r = await bus.command(v, cmd, a);
    results.push(r);
    if (!r.ok) throw new Error(r.error ?? `${cmd} failed`);
    if (!undo.path) undo.viewer = { win: v.win, viewer: v.viewer, n: (undo.viewer?.n ?? 0) + 1 };
  }
  return results;
}

/** set_view's arguments as the viewer on screen understands them (docs/viewer-commands.md). */
function viewSteps(viewer: string, a: Record<string, any>): [string, Record<string, unknown>][] {
  if (viewer === "digital_twin") {
    if (a.xray !== undefined || a.flow !== undefined || a.play !== undefined || a.speed !== undefined ||
        a.cutaway !== undefined || a.test !== undefined || a.seek_step !== undefined || a.seek_t !== undefined)
      throw new Error("the twin has no X-ray, flow, cutaway, playback or system tests; open the unit (Equipments) or the plant view for those");
    const t = { ...a };
    delete t.theme; delete t.dock; delete t.target;
    return Object.keys(t).length ? [["set_view", t]] : [];
  }
  if (viewer === "sequences") { // "play" on the Sequences page: the sequence's simulation, as `simulate` runs it
    if (a.play === false) return [["pause", {}]];
    if (a.seek_step !== undefined) return [["seek", { step: a.seek_step }]];
    if (a.play || a.speed !== undefined) return [["set_mode", { mode: "sim" }], ["play", {}]];
    throw new Error("the sequences view only plays, pauses and moves to a step (simulate)");
  }
  const out: [string, Record<string, unknown>][] = [];
  const sv: Record<string, unknown> = {};
  if (a.preset) sv.view = a.preset === "reset" ? "hero" : a.preset;
  for (const k of ["labels", "flow", "tags", "quality", "rotate"]) if (a[k] !== undefined) sv[k] = a[k];
  if (Object.keys(sv).length) out.push(["set_view", sv]);
  if (a.explode !== undefined) out.push(["explode", { amount: typeof a.explode === "number" ? a.explode : a.explode ? 0.6 : 0 }]);
  if (a.xray !== undefined) out.push(["xray", { on: a.xray }]);
  if (a.cutaway !== undefined) out.push(["cutaway", { on: a.cutaway }]);
  if (a.section !== undefined || a.section_at !== undefined || a.section_axis !== undefined)
    out.push(["section", { on: a.section ?? true, ...(a.section_axis ? { axis: a.section_axis } : {}), ...(a.section_at !== undefined ? { at: a.section_at } : {}) }]);
  if (a.seek_step !== undefined) out.push(["seek", { step: a.seek_step }]);
  else if (a.seek_t !== undefined) out.push(["seek", { t: a.seek_t }]);
  if (a.play === false) out.push(["pause", {}]);
  else if (a.play || a.speed !== undefined || a.scenario || a.hour !== undefined)
    out.push(["play", { ...(a.scenario ? { scenario: a.scenario } : {}), ...(a.hour !== undefined ? { hour: a.hour } : {}), ...(a.speed !== undefined ? { speed: a.speed } : {}) }]);
  if (a.mode === "2d") throw new Error("this view has no 2D plan; the digital twin has one");
  if (a.style || a.color_by || a.systems !== undefined || a.surroundings !== undefined)
    throw new Error("style, colours, systems and surroundings are the digital twin's options");
  return out;
}

// the actions ------------------------------------------------------------------------------------------------------

export async function runAction(tool: string, args: Record<string, any>, ctx: Ctx, resolved?: Record<string, any>): Promise<ActionReceipt> {
  const t0 = performance.now();
  const id = `act-${++n}`;
  const undo: Undo = {};
  const before = ctx.path();
  const go = (to: string) => {
    if (to !== before) {
      undo.path = before;
      ctx.navigate(to);
      return true;
    }
    return false;
  };
  let text = "";
  let detail: unknown;
  try {
    switch (tool) {
      case "navigate": {
        const page = args.page as string;
        if (args.project && args.project !== ctx.project) ctx = { ...ctx, project: args.project };
        if (args.equipment) {
          const e = resolved?.equipment as Node | undefined;
          const { node, note, nav: moved } = await equipPage(ctx, args.equipment, e);
          if (moved) undo.path = before;
          if (page && page !== "equipment" && page !== "twin") {
            go(pagePath(page, ctx.project));
          } else if (page === "twin") {
            const since = performance.now();
            const nav = go(pagePath("twin", ctx.project));
            const v = await viewerAfter(nav, since, "digital_twin");
            await run(v, [["select", { target: node.id }]], undo);
          }
          text = `Opened ${node.name}${note}`;
          break;
        }
        if (args.node) {
          const { node } = resolved?.node ? { node: resolved.node as Node } : await resolve(ctx, args.node, "equipment").catch(() => resolve(ctx, args.node, "point"));
          go(`${projectPath(ctx.project!, "tree")}?node=${encodeURIComponent(node.id)}`);
          text = `Opened ${node.name} in the tree`;
          break;
        }
        const to = pagePath(page, ctx.project);
        if (!ctx.path().startsWith(to.split("?")[0]) || ctx.path() === "/") go(to);
        text = `Opened ${titleOf(page)}`;
        if (args.search !== undefined || args.filter || args.step) await sleep(60);
        if (args.search !== undefined) {
          if (!pageSearch(String(args.search))) throw new Error("this page has no search box");
          text += ` · search “${args.search}”`;
        }
        if (args.filter) {
          const hit = pageChip(args.filter === "all" ? "All" : String(args.filter));
          if (!hit) throw new Error(`no filter “${args.filter}” on this page`);
          text += ` · ${hit}`;
        }
        if (args.step) {
          window.dispatchEvent(new KeyboardEvent("keydown", { key: args.step === "previous" ? "k" : "j", bubbles: true }));
          text += args.step === "previous" ? " · previous" : " · next";
        }
        break;
      }
      case "show_floor": {
        const since = performance.now();
        const nav = /\/twin(\?|$)/.test(ctx.path()) ? false : go(pagePath("twin", ctx.project));
        const v = await viewerAfter(nav, since, "digital_twin");
        const [r] = await run(v, [["show_floor", { floor: String(args.floor ?? "all") }]], undo);
        text = `Showed ${r.result?.label ?? r.result?.floor ?? "the floor"}`;
        break;
      }
      case "select":
      case "focus":
      case "highlight": {
        const target: string | undefined = tool === "highlight" ? (args.targets?.[0] ?? args.target) : args.target;
        const path = ctx.path();
        const v = bus.current();
        if (tool === "highlight" && args.clear) {
          if (!v) throw new Error("nothing is highlighted");
          await run(v, [["highlight", { clear: true }]], undo);
          text = "Cleared the highlight";
          break;
        }
        if (tool === "focus" && !target) {
          if (!v) throw new Error("no 3D view is on this page");
          await run(v, [["focus", {}]], undo);
          text = "Cleared the focus";
          break;
        }
        if (!target) throw new Error("say what to " + tool);
        if (/\/tree(\?|$)/.test(path)) {
          const { node } = await resolve(ctx, target, "equipment").catch(() => resolve(ctx, target, "point"));
          go(`${projectPath(ctx.project!, "tree")}?node=${encodeURIComponent(node.id)}`);
          text = `Selected ${node.name} in the tree`;
          break;
        }
        if (/\/graph(\?|$)/.test(path)) {
          const { node } = await resolve(ctx, target, "equipment").catch(() => resolve(ctx, target, "point"));
          bus.postData({ select: node.id });
          text = `Selected ${node.name} in the graph`;
          break;
        }
        if (v) {
          const names = tool === "highlight" ? (args.targets ?? [target]) : [target];
          const tries: Record<string, unknown>[] = v.viewer === "digital_twin" ? [{ target }]
            : v.viewer === "plant3d" ? [{ unit: target, ...(args.isolate ? { isolate: true } : {}) }, { point: target }]
              : tool === "highlight" ? [{ points: names }, { parts: names }] : [{ point: target }, { part: target }];
          let last = "";
          for (const a of tries) {
            const r = await bus.command(v, tool, a);
            if (r.ok) {
              undo.viewer = { win: v.win, viewer: v.viewer, n: 1 };
              text = `${tool === "select" ? "Selected" : tool === "focus" ? "Focused on" : "Highlighted"} ${r.result?.label ?? names.join(", ")}`;
              last = "";
              break;
            }
            last = r.error ?? "";
          }
          if (!last) break;
          if (v.viewer !== "equipment3d") throw new Error(last);
        }
        // not on this view: open the unit on Equipments
        const { node, note, nav: moved } = await equipPage(ctx, target, resolved?.target as Node | undefined);
        if (moved) undo.path = before;
        text = `Opened ${node.name}${note}`;
        break;
      }
      case "set_view": {
        if (args.theme) {
          undo.theme = ctx.theme;
          ctx.setTheme(args.theme);
          text = `Theme ${args.theme}`;
        }
        if (args.dock) {
          undo.dock = ctx.dockOpen;
          ctx.setDock(args.dock === "open");
          text = [text, `Agent ${args.dock === "open" ? "opened" : "hidden"}`].filter(Boolean).join(" · ");
        }
        const rest = { ...args };
        delete rest.theme; delete rest.dock; delete rest.target_from;
        if (!Object.keys(rest).length) break;
        // X-ray, flow and playback live on a unit's view: on the twin, the unit picked there is the one meant
        if (!rest.target && /\/twin(\?|$)/.test(ctx.path()) &&
            ["xray", "flow", "play", "speed", "cutaway", "test"].some((k) => rest[k] !== undefined)) {
          const sc = ctx.screen();
          const unit = [sc.focus, ...(sc.selection ?? [])].find((x) => x && x.kind === "equipment");
          if (unit) rest.target = unit.id;
        }
        let nav = false;
        const since = performance.now();
        if (rest.target) {
          const r = await equipPage(ctx, rest.target, resolved?.target as Node | undefined);
          nav = r.nav;
          if (nav) undo.path = before;
          text = `${r.node.name}${r.note}`;
        } else if (rest.mode === "2d" || rest.style || rest.color_by) {
          if (!/\/twin(\?|$)/.test(ctx.path())) nav = go(pagePath("twin", ctx.project));
        }
        delete rest.target;
        if (!nav && rest.play && /\/sequences(\?|$)/.test(ctx.path())) { // the page's Read/Simulate switch follows
          const [p, q] = ctx.path().split("?");
          const qs = new URLSearchParams(q ?? "");
          if (qs.get("mode") !== "sim") { qs.set("mode", "sim"); go(`${p}?${qs}`); }
        }
        const v = await viewerAfter(nav, since);
        if (rest.test !== undefined) { // a system test (D6) played on the view, found by its spoken name
          const test = String(rest.test);
          delete rest.test;
          if (/^(stop|clear|off|none|false)$/i.test(test)) await run(v, [["scenario", { clear: true }]], undo);
          else {
            const t = await systemTest(ctx, test);
            await run(v, [["scenario", { playback: t.playback, step: 0 }]], undo);
            text = [text, `System test: ${t.title} (${t.unit})`].filter(Boolean).join(" · ");
          }
        }
        const steps = viewSteps(v.viewer, rest);
        await run(v, steps, undo);
        text = [text, describeView(rest)].filter(Boolean).join(" · ");
        break;
      }
      case "simulate": {
        if (!ctx.project) throw new Error("open a project first");
        const onPage = /\/sequences(\?|$)/.test(ctx.path());
        if (args.stop || args.step !== undefined) { // pause or go to a step of the simulation on screen
          if (!onPage) throw new Error("no simulation is on screen: ask to run one first");
          const v = await viewerAfter(false, 0, "sequences");
          if (args.stop) {
            const [r] = await run(v, [["pause", {}]], undo);
            text = `Paused at step ${r.result?.step} of ${r.result?.of}`;
          } else {
            const [r] = await run(v, [["seek", { step: Number(args.step) }]], undo);
            text = `Step ${r.result?.step} of ${r.result?.of}`;
            detail = { says: r.result?.says };
          }
          break;
        }
        const s = await pickSequence(ctx, String(args.of ?? ""));
        const since = performance.now();
        const qs = new URLSearchParams(onPage ? ctx.path().split("?")[1] ?? "" : "");
        qs.set("seq", s.id);
        qs.set("mode", "sim");
        const nav = go(`${projectPath(ctx.project, "sequences")}?${qs}`);
        const v = await viewerAfter(nav && !onPage, since, "sequences");
        // the page's chips drive the view; on a fresh page it opened on them already: these make sure, then play
        const [, , r] = await run(v, [["set_sequence", { id: s.id }], ["set_mode", { mode: "sim" }], ["play", {}]], undo);
        const steps: string[] = r.result?.steps ?? [];
        text = `Simulating ${s.title} · ${steps.length} steps`;
        detail = { sequence: s.title, steps, note: "It plays on screen now, one step every few seconds." };
        break;
      }
      case "fill_form": {
        const want = (args.fields ?? []) as { field: string; value: string }[];
        if (!want.length) throw new Error("which field, and what goes in it?");
        // a page just opened by navigate may still be loading its form: wait for it (up to 4 s)
        let fields = formFields();
        for (let k = 0; k < 40 && !fields.some((f) => bestField([f], String(want[0].field))); k++) {
          await sleep(100);
          fields = formFields();
        }
        if (!fields.length) throw new Error("this page has no field to type into");
        const filled: string[] = [], missed: string[] = [];
        for (const { field, value } of want) {
          const f = bestField(fields, String(field));
          if (!f) { missed.push(String(field)); continue; }
          const put = typeInto(f.el, String(value ?? ""));
          filled.push(`${fieldName(f.name)}: ${put}`);
        }
        if (!filled.length) throw new Error(`no field like ${missed.map((m) => `“${m}”`).join(", ")}; the page has: ${fields.map((f) => fieldName(f.name)).join("; ")}`);
        text = `Typed ${filled.join(" · ")}`;
        if (args.press) {
          await sleep(60); // React enables the button once the fields are in
          text += ` · pressed ${pressButton(String(args.press))}`;
        }
        detail = { filled, ...(missed.length ? { not_found: missed, fields_here: fields.map((f) => fieldName(f.name)) } : {}) };
        break;
      }
      case "open_document": {
        if (!ctx.project) throw new Error("open a project first");
        const docs = await get<{ documents: { id: string; name: string; category: string; ext: string }[] }>(`${pp(ctx.project)}/documents`);
        const words = String(args.file).toLowerCase().split(/[\s_.-]+/).filter(Boolean);
        const score = (d: { name: string; category: string }) => words.filter((w) => `${d.name} ${d.category}`.toLowerCase().includes(w)).length;
        const best = [...docs.documents].sort((a, b) => score(b) - score(a))[0];
        if (!best || !score(best)) throw new Error(`no document like “${args.file}”`);
        const url = `${pp(ctx.project)}/documents/file?id=${encodeURIComponent(best.id)}${args.page ? `#page=${args.page}` : ""}`;
        ctx.showDocument({ url, name: best.name, page: args.page });
        text = `Opened ${best.name}${args.page ? ` at page ${args.page}` : ""}`;
        break;
      }
      case "open_source": {
        if (!ctx.project) throw new Error("open a project first");
        const here = ctx.path();
        const [path, query] = here.split("?");
        const qs = new URLSearchParams(query ?? "");
        if (args.close) {
          if (!qs.has("src")) throw new Error("no source is open");
          qs.delete("src");
          go(`${path}${qs.size ? `?${qs}` : ""}`);
          text = "Closed the source";
          break;
        }
        let ref = String(args.ref ?? "");
        if (!CITE_KINDS.test(ref) && !NODE_IDS.test(ref)) ref = (resolved?.ref as Node | undefined)?.id ?? (await resolve(ctx, ref)).node.id;
        // beside the page that is open when it is one of this project's; else beside the tree
        const onProject = path.startsWith(`/p/${ctx.project}/`);
        const base = onProject ? path : projectPath(ctx.project, "tree");
        const q = onProject ? qs : new URLSearchParams();
        q.set("src", ref);
        go(`${base}?${q}`);
        text = `Opened where ${citeName(ref)} was read`;
        break;
      }
      case "undo": {
        const k = Math.max(1, Number(args.steps ?? 1));
        let done = 0;
        for (let i = 0; i < k; i++) if (await undoLast(ctx)) done++;
        if (!done) throw new Error("nothing to undo");
        text = `Undid ${done} step${done === 1 ? "" : "s"}`;
        break;
      }
      default:
        throw new Error(`unknown screen action ${tool}`);
    }
    if (tool !== "undo") undos.push({ id, undo });
    return { id, tool, args, ok: true, text, ms: Math.round(performance.now() - t0), at: Date.now(), ...(detail !== undefined ? { detail } : {}) };
  } catch (e) {
    if (undo.path) ctx.navigate(undo.path); // a half-done action goes back to where it started
    return { id, tool, args, ok: false, text: "", error: (e as Error).message, ms: Math.round(performance.now() - t0), at: Date.now() };
  }
}

function describeView(a: Record<string, any>): string {
  const parts: string[] = [];
  if (a.mode) parts.push(a.mode === "2d" ? "floor plan" : "3D");
  if (a.style) parts.push(a.style);
  if (a.preset) parts.push(`${a.preset} view`);
  if (a.explode !== undefined) parts.push(a.explode ? "exploded" : "assembled");
  if (a.xray !== undefined) parts.push(`X-ray ${a.xray ? "on" : "off"}`);
  if (a.section !== undefined) parts.push(`section ${a.section ? "on" : "off"}`);
  if (a.cutaway !== undefined) parts.push(`covers ${a.cutaway ? "off" : "on"}`);
  if (a.seek_step !== undefined) parts.push(`step ${a.seek_step}`);
  else if (a.seek_t !== undefined) parts.push(`${a.seek_t} s into the run`);
  for (const k of ["labels", "flow", "tags", "systems", "surroundings", "rotate"]) if (a[k] !== undefined) parts.push(`${k} ${a[k] ? "on" : "off"}`);
  if (a.color_by) parts.push(`coloured by ${a.color_by}`);
  if (a.quality) parts.push(`${a.quality} quality`);
  if (a.play === false) parts.push("paused");
  else if (a.play) parts.push("playing");
  if (a.speed !== undefined) parts.push(`speed ${a.speed}×`);
  if (a.scenario) parts.push(`scenario ${a.scenario} (simulated)`);
  if (a.hour !== undefined) parts.push(`${a.hour}:00`);
  return parts.join(", ");
}

/** Undo the last action still standing; false when there is none. */
export async function undoLast(ctx: Ctx, id?: string): Promise<boolean> {
  const i = id ? undos.findIndex((u) => u.id === id) : undos.length - 1;
  if (i < 0) return false;
  const [{ undo }] = undos.splice(i, 1);
  if (undo.theme) ctx.setTheme(undo.theme);
  if (undo.dock !== undefined) ctx.setDock(undo.dock);
  if (undo.path) ctx.navigate(undo.path);
  else if (undo.viewer) {
    const v = bus.current(undo.viewer.viewer);
    if (v && v.win === undo.viewer.win) for (let k = 0; k < undo.viewer.n; k++) await bus.command(v, "undo");
  }
  return true;
}

export const canUndo = (id: string) => undos.some((u) => u.id === id);
