// The agent's screen actions (D4a, spec-agent §6 "Drive the screen"): navigate, show_floor, select, highlight,
// focus, set_view, open_document, open_source, undo; the generic layer that reaches every other control (press,
// fill_form, grid, scroll, read_screen, confirm_action: screen.ts); and the domain actions built on it (review,
// set_class, export_output, example_project, setup_step, use_document). Both brains call them: the text agent's tool
// calls arrive as `ui` events, the voice model's as Live function calls. Each runs here, in the browser, with React
// routing (no reload), the viewers' command API (viewerBus.ts) and the page's own controls, and returns a receipt the
// dock shows with Undo. A control that would write waits for a spoken or clicked yes (screen.ts, the write gate).
import { get, pp } from "../api/client";
import { AREAS, OVERVIEW, PROJECTS, PROJECT_PAGES, SHARED, projectPath, type Item } from "../nav";
import type { Screen, ThemePref } from "../state";
import type { OutputCard, OutputFile } from "../api/types";
import * as bus from "./viewerBus";
import * as ui from "./screen";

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
  ask?: string;          // not done: a question for the person (which one?), with the choices
  choices?: string[];
  needs_confirm?: { what: string; writes: string[]; asked: string[] };  // done up to the write: waits for a yes
  pending?: boolean;     // still running (a chain's step on screen)
};

/** Not an error: the words fit several things, so the person is asked. */
export class Ask extends Error {
  constructor(message: string, public choices: string[]) { super(message); }
}

type Undo = { path?: string; viewer?: { win: Window; viewer: string; n: number }; theme?: ThemePref; dock?: boolean; data?: string };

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
  heard?: string;                   // the person's words this turn (a confirmation must be a clear yes)
  setDockWidth?: (w: number) => void;
};

// a clear yes, and no "no" in the same words (proposals.is_yes, the same words)
const YES = /\b(yes|yeah|yep|yup|sure|confirm(ed)?|go ahead|do it|ok(ay)?|please do|correct|approve[d]?|that'?s right|affirmative|sounds good)\b/i;
const NO = /\b(no|nope|not|don'?t|do not|cancel|stop|wait|hold on|reject|but|maybe|change|instead)\b/i;
export const isYes = (w?: string) => !!w && YES.test(w) && !NO.test(w);
export const isNo = (w?: string) => !!w && /\b(no|nope|cancel|don'?t|do not|stop|never mind|leave it)\b/i.test(w) && !YES.test(w);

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

let lastNode: Node | null = null; // the unit the last action was about ("explode it", "the AHU" right after)
const ORDINAL: Record<string, number> = { first: 1, second: 2, third: 3, fourth: 4, fifth: 5, sixth: 6, last: -1, "1st": 1, "2nd": 2, "3rd": 3 };

async function resolve(ctx: Ctx, q: string, kind = "equipment"): Promise<{ node: Node; of: number }> {
  if (!ctx.project) throw new Error("open a project first");
  const sc = ctx.screen();
  // "the first one", "any of them", "the second AHU": the person chose, or said any is fine
  const ord = q.toLowerCase().match(/\b(first|second|third|fourth|fifth|sixth|last|1st|2nd|3rd)\b/)?.[1];
  const any = /\b(any|whichever|one of them)\b/i.test(q);
  const words = q.replace(/\b(the|first|second|third|fourth|fifth|sixth|last|1st|2nd|3rd|any|whichever|one|of|them)\b/gi, " ").trim() || q;
  const r = await get<{ nodes: Node[]; exact: boolean; ambiguous?: boolean; why?: string }>(`${pp(ctx.project)}/resolve?q=${encodeURIComponent(words)}&kind=${kind}`);
  if (!r.nodes.length) throw new Error(r.why ?? `nothing called “${q}”`);
  // "the AHU" while one AHU is on screen, selected, or the one just acted on: that one
  const near = [sc.focus, ...(sc.selection ?? []), lastNode].filter(Boolean) as { id: string }[];
  const onScreen = near.map((x) => r.nodes.find((n) => n.id === x.id)).find(Boolean);
  if (onScreen) return { node: onScreen, of: r.nodes.length };
  if (ord) {
    const k = ORDINAL[ord];
    const pick = k < 0 ? r.nodes[r.nodes.length - 1] : r.nodes[k - 1];
    if (pick) return { node: pick, of: r.nodes.length };
  }
  if (r.nodes.length > 1 && r.ambiguous && !any) {
    const names = r.nodes.map((x) => x.name);
    throw new Ask(`Which ${words}? There are ${r.nodes.length}: ${names.slice(0, 6).join(", ")}${names.length > 6 ? "…" : ""}.`, names.slice(0, 8));
  }
  return { node: r.nodes[0], of: r.nodes.length };
}

/** A unit, else a point. A question (which one?) is passed on, not taken as "not a unit". */
const resolveAny = (ctx: Ctx, q: string) => resolve(ctx, q, "equipment").catch((e) => { if (e instanceof Ask) throw e; return resolve(ctx, q, "point"); });

async function equipPage(ctx: Ctx, target: string, resolved?: Node): Promise<{ node: Node; note: string; nav: boolean }> {
  const { node, of } = resolved ? { node: resolved, of: 1 } : await resolve(ctx, target);
  lastNode = node;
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

// the generic layer (screen.ts): any control by its words -----------------------------------------------------------

/** Find a control and press it; a question when several fit, a "waits for your yes" when it writes. */
async function pressBy(want: ui.Want, opts: { on?: boolean; confirmed?: boolean } = {}): Promise<ui.Done> {
  let f = ui.find(want);
  for (let k = 0; k < 15 && "error" in f && !("have" in f && f.have?.length); k++) { // a page still loading
    await sleep(100);
    f = ui.find(want);
  }
  if ("ask" in f) throw new Ask(f.ask, f.choices);
  if ("error" in f) throw new Error(f.error + (f.have?.length ? `. On screen: ${f.have.join("; ")}` : ""));
  return ui.press(f.hit, opts);
}

/** Wait until a control is on screen (a page just opened, a popover opening). */
async function waitControl(want: ui.Want, ms = 4000): Promise<boolean> {
  for (let t = 0; t < ms; t += 100) {
    if ("hit" in ui.find(want)) return true;
    await sleep(100);
  }
  return false;
}

async function waitGrid(name: string, ms = 8000) {
  for (let t = 0; t < ms; t += 100) {
    const r = ui.gridDo({ grid: name, read: true, limit: 1 });
    if (r.ok && (r.count ?? 0) >= 0 && !/no table/.test(r.error ?? "")) return true;
    await sleep(100);
  }
  return false;
}

/** The receipt's words and the agent's result for a press that wrote, waits for a yes, or asked. */
function doneText(r: ui.Done, what: string): string {
  if (r.needs_confirm) return `Waiting for your yes: ${what}`;
  return r.text;
}

// deliverables: the names people use ("point list", "I/O list") -> the Deliverables card and file ------------------

/** Words people use for a deliverable, to the outputs that hold it, best first (api/outputs.py ids). A file word
 * picks the file inside the output ("point list" is the PDF point list of Data tables when there is no point
 * schedule). */
export const OUTPUT_NAMES: { words: RegExp; outputs: string[]; file?: RegExp }[] = [
  { words: /\b(points?|i\s*\/?\s*o|io)\s*(list|schedule|sheet)s?\b/i, outputs: ["point_schedule", "data_tables"], file: /point/i },
  { words: /\bi\s*\/?\s*o\s*plan\b/i, outputs: ["io_plan"] },
  { words: /\b(controllers?( to order)?|bill of materials|bom|what to order)\b/i, outputs: ["controllers_to_order"] },
  { words: /\b(brick|turtle|ttl|shacl|rdf)\b/i, outputs: ["brick"] },
  { words: /\b(equipment (list|schedule)|make and model|models?)\b/i, outputs: ["equipment_list"] },
  { words: /\b(data tables?|tables?|csv|excel|spreadsheet|workbook)\b/i, outputs: ["data_tables"] },
  { words: /\b(graphics?|3d|plant view|floor plans?)\b/i, outputs: ["graphics"] },
  { words: /\b(cost|model cost|spend)\b/i, outputs: ["model_cost"] },
  { words: /\b(niagara|station|bog)\b.*\b(logic|wiresheet)\b|\bwiresheet\b/i, outputs: ["niagara_logic"] },
  { words: /\b(px|niagara graphics?)\b/i, outputs: ["niagara_graphics"] },
  { words: /\b(niagara|station|bog|tags?)\b/i, outputs: ["niagara_package"] },
  { words: /\b(system )?test report|\bsystest\b|\btest results?\b/i, outputs: ["systest"] },
  { words: /\b(change list|changes|revision)\b/i, outputs: ["change_list"] },
];

export function pickOutput(outputs: OutputCard[], what: string):
  { output: OutputCard & { built: NonNullable<OutputCard["built"]> | null }; file?: OutputFile } | { error: string } {
  const usable = (o: OutputCard) => o.status !== "unavailable" && o.status !== "planned";
  const listing = () => outputs.filter(usable).map((o) => `${o.title} (${o.built ? "built" : "not built"})`).join("; ");
  const rule = OUTPUT_NAMES.find((r) => r.words.test(what));
  let cands = rule ? rule.outputs.map((id) => outputs.find((o) => o.id === id)).filter((o): o is OutputCard => !!o) : [];
  if (!cands.length) { // its own title ("Equipment list with make and model")
    const w = toksOf(what);
    cands = outputs.filter((o) => w.length && w.every((x) => toksOf(o.title).some((t) => t.startsWith(x) || x.startsWith(t))));
  }
  if (!cands.length) return { error: `no deliverable like “${what}” in this project. The deliverables: ${listing()}` };
  const o = cands.find(usable);
  if (!o) return { error: `${cands[0].title} is not available for this project: ${cands[0].unavailable ?? "no data for it yet"}. The deliverables: ${listing()}` };
  const file = rule?.file && o.built ? o.built.files.find((f) => rule.file!.test(`${f.label} ${f.download}`) && /pdf/i.test(f.media + f.download))
    ?? o.built.files.find((f) => rule.file!.test(`${f.label} ${f.download}`)) : undefined;
  return { output: o as any, file };
}
const toksOf = (s: string) => ui.toks(s).filter((w) => !["the", "a", "list", "file", "files", "with"].includes(w));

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
      throw new Error("the twin has no X-ray, flow, cutaway, playback or system tests; open the unit (Equipment) or the plant view for those");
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
  let needs: ActionReceipt["needs_confirm"];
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
          const { node } = resolved?.node ? { node: resolved.node as Node } : await resolveAny(ctx, args.node);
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
          const { node } = await resolveAny(ctx, target);
          go(`${projectPath(ctx.project!, "tree")}?node=${encodeURIComponent(node.id)}`);
          text = `Selected ${node.name} in the tree`;
          break;
        }
        if (/\/graph(\?|$)/.test(path)) {
          const { node } = await resolveAny(ctx, target);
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
          if (last && v.viewer === "digital_twin" && /no unit or room/.test(last)) {
            // a name the twin does not know as said ("air handler 2", "chiller two"): the graph's resolver finds it
            const node = (resolved?.target as Node | undefined) ?? (await resolve(ctx, target, "equipment")).node;
            const r = await bus.command(v, tool, { target: node.id });
            if (!r.ok) throw new Error(r.error ?? last);
            undo.viewer = { win: v.win, viewer: v.viewer, n: 1 };
            text = `${tool === "select" ? "Selected" : tool === "focus" ? "Focused on" : "Highlighted"} ${r.result?.label ?? node.name}`;
            break;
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
      case "trace": { // what a unit feeds, what feeds it, or the way from one unit to another, drawn on the twin
        const since = performance.now();
        const nav = /\/twin(\?|$)/.test(ctx.path()) ? false : go(pagePath("twin", ctx.project));
        const v = await viewerAfter(nav, since, "digital_twin");
        if (args.clear) { await run(v, [["trace", { clear: true }]], undo); text = "Cleared the trace"; break; }
        const a: Record<string, unknown> = { ...args };
        let r = await bus.command(v, "trace", a);
        if (!r.ok && /no unit or room/.test(r.error ?? "")) {
          for (const k of ["from", "to"]) {
            const name = a[k];
            if (typeof name !== "string" || !name || name.startsWith("eq:")) continue;
            a[k] = (resolved?.[k] as Node | undefined)?.id ?? (await resolve(ctx, name, "equipment")).node.id;
          }
          r = await bus.command(v, "trace", a);
        }
        if (!r.ok) throw new Error(r.error ?? "the trace failed");
        undo.viewer = { win: v.win, viewer: v.viewer, n: 1 };
        const res = r.result ?? {};
        text = res.direction === "path" ? `Traced ${(res.steps ?? []).join(" → ")}`
          : `${res.from} ${res.direction === "up" ? "is fed by" : "feeds"} ${res.count} units`;
        detail = res;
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
        if (args.dock_width && ctx.setDockWidth) {
          const w = Math.round(Math.max(320, Math.min(window.innerWidth * 0.6, Number(args.dock_width) <= 1 ? window.innerWidth * Number(args.dock_width) : Number(args.dock_width))));
          ctx.setDockWidth(w);
          text = [text, `Agent panel ${w} px wide`].filter(Boolean).join(" · ");
        }
        const rest = { ...args };
        delete rest.theme; delete rest.dock; delete rest.target_from; delete rest.dock_width;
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
        const want = ((args.fields ?? []) as { field: string; value: string }[]).filter((f) => f && f.field);
        if (!want.length) throw new Error("which field, and what goes in it?");
        const r = await ui.fill(want, !!args.confirm && isYes(ctx.heard));
        if (!r.ok) throw new Error(r.error);
        text = r.text;
        if (r.needs_confirm) needs = r.needs_confirm;
        let pressSent = false, opened: string[] | undefined;
        if (!r.needs_confirm && args.press) {
          await sleep(60); // React enables the button once the fields are in
          const p = await pressBy({ control: String(args.press), role: "button" }, { confirmed: !!args.confirm && isYes(ctx.heard) });
          pressSent = !!(p.needs_confirm || p.sent?.length);
          if (p.needs_confirm) needs = p.needs_confirm;
          if (pressSent) text += ` · ${p.needs_confirm ? `waiting for your yes to press ${args.press}` : `pressed ${args.press}`}`;
          else { // the press only opened or closed something (a form's "Add a note" toggle): it saved nothing
            await sleep(150);
            opened = ui.fields().map((c) => c.name.replace(/\s*\(.*\)\s*$/, "")).filter(Boolean);
            text += ` · ${p.text.replace(/^Pressed /, "pressed ")}, which sent nothing: nothing is saved`;
          }
        }
        // typing saves nothing (a search box excepted): say so, and which press would
        const unsaved = !needs && !pressSent && !r.sent?.length && (!r.search || !!opened); // a press asked for: a save
        detail = { filled: r.filled, ...(r.missed.length ? { not_found: r.missed, fields_here: r.fields_here } : {}),
          ...(r.search ? { search: true } : {}),
          ...(unsaved ? { saved: false, ...(r.save_with && !opened ? { save_with: r.save_with } : {}),
            ...(opened ? { fields_now: opened } : {}) } : {}) };
        if (unsaved && !opened) text += r.save_with ? ` · not saved yet: “${r.save_with}” saves it` : " · not saved yet";
        if (opened) text += `; the fields now: ${opened.join("; ")}`;
        break;
      }
      case "press": {
        if (args.confirm && ui.pendingNow() && isYes(ctx.heard)) { // "yes, press it": the press that waits
          const d = await ui.decidePending(true);
          text = d.text;
          detail = { sent: d.sent };
          break;
        }
        if (args.key && !args.control && !args.ref) { // a keyboard key or shortcut: Escape, Enter, A (accept), j / k (next / previous)
          const key = String(args.key);
          const mod = /^(cmd|ctrl|mod)\+/i.test(key);
          const k = key.replace(/^(cmd|ctrl|mod)\+/i, "");
          const name = { esc: "Escape", escape: "Escape", enter: "Enter", return: "Enter", tab: "Tab", up: "ArrowUp", down: "ArrowDown", left: "ArrowLeft", right: "ArrowRight", space: " " }[k.toLowerCase()] ?? (k.length === 1 ? k.toLowerCase() : k);
          const target = (document.activeElement && document.activeElement !== document.body ? document.activeElement : document) as EventTarget;
          const g = await ui.gated(() => {
            const ev = { key: name, bubbles: true, cancelable: true, metaKey: mod, ctrlKey: mod };
            target.dispatchEvent(new KeyboardEvent("keydown", ev));
            target.dispatchEvent(new KeyboardEvent("keyup", ev));
          }, !!args.confirm && isYes(ctx.heard));
          text = `Pressed the ${key} key`;
          if (g.held.length || g.asked.length) {
            const d = await ui.holdFor(`the ${key} key`, g);
            needs = d;
          }
          break;
        }
        const r = await pressBy({ control: args.control, ref: args.ref, role: args.role, near: args.near, nth: args.nth, where: args.where },
          { on: typeof args.on === "boolean" ? args.on : undefined, confirmed: !!args.confirm && isYes(ctx.heard) });
        if (!r.ok) throw new Error(r.error);
        text = doneText(r, args.control ?? "");
        if (r.needs_confirm) needs = r.needs_confirm;
        else if (r.sent?.length) { undo.data = r.sent.join("; "); detail = { sent: r.sent }; }
        break;
      }
      case "confirm_action": {
        const yes = args.decision !== "no" && args.decision !== "cancel";
        if (yes && !isYes(ctx.heard)) throw new Error(`not confirmed: the person must say yes clearly (heard “${ctx.heard ?? ""}”). Ask them.`);
        const d = await ui.decidePending(yes);
        if (!d.ok) throw new Error(d.error);
        text = d.text;
        if (d.sent?.length) { undo.data = d.sent.join("; "); detail = { sent: d.sent }; }
        break;
      }
      case "read_screen": {
        detail = ui.snapshot(ctx.screen(), Number(args.max ?? 80));
        if (args.find) {
          const f = ui.find({ control: String(args.find) });
          detail = { ...(detail as object), found: "hit" in f ? `${f.hit.name} (${f.hit.role}${f.hit.near ? `, ${f.hit.near}` : ""}${f.hit.disabled ? ", greyed" : ""})` : "ask" in f ? f.choices : f.error };
        }
        text = "Read the screen";
        break;
      }
      case "scroll": {
        const to = String(args.to ?? "");
        if (to && !/^(up|down|top|bottom)$/i.test(to)) {
          const f = ui.find({ control: to });
          let el: HTMLElement | null = "hit" in f ? f.hit.el : null;
          if (!el) { // a heading or text on the page
            const want = ui.norm(to);
            el = [...document.querySelectorAll<HTMLElement>(".page h1, .page h2, .page h3, .page h4, .page b, .page .card-head, .page th")].find((h) => ui.norm(h.textContent ?? "").includes(want)) ?? null;
          }
          if (!el) throw new Error(`nothing like “${to}” on this page`);
          el.scrollIntoView({ block: "center", behavior: "smooth" });
          text = `Scrolled to ${to}`;
          break;
        }
        const box = [...document.querySelectorAll<HTMLElement>(".page, main, .main")].find((e) => e.scrollHeight > e.clientHeight + 4) ?? document.scrollingElement as HTMLElement;
        const dir = to.toLowerCase() || String(args.direction ?? "down");
        const h = box.clientHeight * 0.8;
        box.scrollTo({ top: dir === "top" ? 0 : dir === "bottom" ? box.scrollHeight : box.scrollTop + (dir === "up" ? -h : h), behavior: "smooth" });
        text = `Scrolled ${dir}`;
        break;
      }
      case "grid": {
        if (args.page && !ctx.path().includes(`/${args.page}`)) { go(pagePath(String(args.page), ctx.project)); await waitGrid(String(args.page)); }
        const r = ui.gridDo({ grid: args.grid, filter: args.filter, sort: args.sort, order: args.order, select: args.select, where: args.where, open: args.open, limit: args.limit });
        if (!r.ok) throw new Error(r.error);
        text = r.text;
        detail = { rows: r.rows, count: r.count, selected: r.selected, columns: r.columns };
        break;
      }
      // domain actions, built on the same controls a person uses ---------------------------------------------------
      case "review": {
        if (!ctx.project) throw new Error("open a project first");
        const action = String(args.action ?? "accept");
        if (!/\/review(\?|$)/.test(ctx.path())) go(pagePath("review", ctx.project));
        if (!(await waitGrid("review")) && action !== "accept_agreed") {
          if (await waitControl({ control: "Nothing waits for review" }, 300)) throw new Error("nothing waits for review in this project");
          throw new Error("the review list did not open");
        }
        if (args.kind) await pressBy({ control: { points: "Points", point: "Points", equipment: "Equipment", links: "Links", link: "Links", all: "Everything", everything: "Everything" }[String(args.kind).toLowerCase()] ?? String(args.kind), role: "tab" });
        if (action === "accept_agreed") {
          const r = await pressBy({ control: "Accept the agreed" });
          text = doneText(r, "accept every item two or more documents agree on");
          if (r.needs_confirm) needs = r.needs_confirm;
          break;
        }
        const items = String(args.items ?? "").trim();
        if (items && !/^(selected|these|them|the selected( ones| rows)?|those)$/i.test(items) || args.where) {
          const g = ui.gridDo({ grid: "review", select: items || "all", where: args.where });
          if (!g.ok) throw new Error(g.error);
          detail = { selected: g.selected, sample: g.rows?.slice(0, 5) };
        }
        const sel = ui.gridDo({ grid: "review", read: true, limit: 5, selected: true });
        if (!sel.selected) throw new Error("no rows are selected: say which items (words of their names, or a condition such as confidence below 60%)");
        const n = sel.selected;
        // the page takes the grid's selection on its next render: wait until its own count says so
        const btn = action === "fix" ? "Fix class" : action === "reject" ? "Reject" : "Accept";
        const shown = (x: string) => document.querySelector(".page, main")?.textContent?.includes(x);
        for (let t = 0; t < 2000 && !shown(`${n.toLocaleString()} selected`); t += 50) await sleep(50);
        if (action === "fix") {
          if (!args.class) throw new Error("fix to which class?");
          await pressBy({ control: "Fix class" });
          await waitControl({ control: "Type a class", role: "field" });
          await ui.fill([{ field: "Type a class", value: String(args.class).replace(/\s+/g, "_") }], false);
          await sleep(80);
          const opt = ui.find({ control: String(args.class).replace(/_/g, " "), role: "option", where: "dialog" });
          if ("ask" in opt) throw new Ask(`Which class? ${opt.choices.join(", ")}`, opt.choices);
          if ("error" in opt) throw new Error(`no class like “${args.class}”`);
          const r = await ui.press(opt.hit);
          text = `Fix ${n} item${n === 1 ? "" : "s"} to ${opt.hit.name}`;
          if (r.needs_confirm) needs = { ...r.needs_confirm, what: `${text}: ${(detail as any)?.sample?.join("; ") ?? ""}` };
          break;
        }
        const r = await pressBy({ control: btn, role: "button", where: "page" });
        text = `${btn} ${n} item${n === 1 ? "" : "s"}`;
        if (!r.ok) throw new Error(r.error);
        if (!r.needs_confirm && !r.sent?.length) throw new Error(`the page did not take the ${btn.toLowerCase()}: nothing was sent. Say it again.`);
        if (r.needs_confirm) {
          needs = { ...r.needs_confirm, what: `${text}: ${sel.rows?.slice(0, 3).map((x) => x.split(" · ")[0]).join("; ")}${n > 3 ? "…" : ""}` };
          ui.relabelPending(needs.what);
        }
        break;
      }
      case "set_class": {
        if (!ctx.project) throw new Error("open a project first");
        if (!/\/review(\?|$)/.test(ctx.path())) go(pagePath("review", ctx.project));
        if (!(await waitGrid("review"))) throw new Error("nothing waits for review in this project, so no class can be changed here");
        const g = ui.gridDo({ grid: "review", select: String(args.target ?? "") });
        if (!g.ok) throw new Error(`${args.target} is not waiting in Review (it was decided already, or the name is different): ${g.error}`);
        if ((g.selected ?? 0) > 1 && !args.all) throw new Ask(`“${args.target}” matches ${g.selected} items. Which one, or all of them?`, (g.rows ?? []).slice(0, 6));
        return runAction("review", { action: "fix", class: args.class }, ctx);
      }
      case "export_output": {
        if (!ctx.project) throw new Error("open a project first");
        if (!/\/outputs(\?|$)/.test(ctx.path())) { go(pagePath("outputs", ctx.project)); await waitControl({ control: "Build all" }, 6000); }
        const what = String(args.output ?? "");
        const act = String(args.action ?? "download");
        const page = await get<{ outputs: OutputCard[] }>(`${pp(ctx.project)}/outputs`);
        const pick = pickOutput(page.outputs, what);
        if ("error" in pick) throw new Error(pick.error);
        const o = pick.output, f = pick.file;
        const said = f ? `${f.label} (${o.title})` : o.title;
        if (act === "build" || !o.built) {
          // the click path: Build first (a write, so it waits for a yes); the download comes after
          const r = await pressBy({ control: o.built ? "Rebuild" : "Build", near: o.title });
          if (!r.ok) throw new Error(r.error);
          text = act === "build" ? `${o.built ? "Rebuild" : "Build"} ${o.title}` : `${said} is not built yet: build ${o.title} first`;
          if (r.needs_confirm) {
            needs = { ...r.needs_confirm, what: act === "build" ? text : `Build ${o.title}, so ${said} can be downloaded` };
            ui.relabelPending(needs.what);
          }
          detail = { output: o.title, built: !!o.built, then: act === "build" ? undefined : "after the build, say download again" };
          break;
        }
        const r = f ? await pressBy({ control: `Download ${f.download}`, role: "link" })
          : o.built.files.length > 1 ? await pressBy({ control: "All as zip", near: o.title })
            : await pressBy({ control: `Download ${o.built.files[0]?.download ?? ""}`, role: "link" });
        if (!r.ok) throw new Error(r.error);
        text = `Downloading ${said}`;
        detail = { output: o.title, file: f?.download ?? (o.built.files.length > 1 ? "all as zip" : o.built.files[0]?.download) };
        break;
      }
      case "example_project": {
        const name = String(args.name ?? "");
        if (!/^\/setup(\?|$)/.test(ctx.path())) { go("/setup"); await waitControl({ control: "Start with this one" }, 6000); }
        const cont = ui.find({ control: "Continue", near: name });
        const r = "hit" in cont ? await ui.press(cont.hit) : await pressBy({ control: "Start with this one", near: name });
        if (!r.ok) throw new Error(r.error);
        text = r.needs_confirm ? `Waiting for your yes: start a building from the example ${name}` : `Opened ${name}`;
        if (r.needs_confirm) needs = r.needs_confirm;
        break;
      }
      case "setup_step": {
        if (!/^\/setup\/[^/]+/.test(ctx.path())) throw new Error("open a building in Add a building first (say which, or start one)");
        const step = String(args.step ?? "").toLowerCase();
        // a building just started is still loading its steps: wait for them (up to 6 s)
        for (let t = 0; t < 6000 && !ui.scan().some((c) => c.where === "steps" && c.role === "tab"); t += 100) await sleep(100);
        if (step === "next" || step === "back" || step === "previous") {
          await pressBy(step === "next" ? { control: "Next", role: "button" } : { control: "Back", role: "button" });
        } else if (step) {
          const n = Number(step.replace(/^step\s*/, ""));
          const f = ui.scan().filter((c) => c.where === "steps" && c.role === "tab");
          const hit = Number.isFinite(n) ? f.find((c) => new RegExp(`^${n}\\b`).test(c.name)) : null;
          if (hit) await ui.press(hit);
          else await pressBy({ control: step, where: "steps" });
        }
        text = `Step: ${ctx.screen().setup_step?.label ?? step}`;
        if (args.do) {
          await sleep(150);
          const r = await pressBy({ control: String(args.do) });
          text += ` · ${doneText(r, String(args.do))}`;
          if (r.needs_confirm) needs = r.needs_confirm;
        }
        break;
      }
      case "use_document": {
        const which = String(args.document ?? "");
        if (/^\/setup\/[^/]+/.test(ctx.path())) {
          await waitControl({ control: "Use this document" }, 6000);
          const r = await pressBy({ control: "Use this document", near: which || undefined });
          text = doneText(r, `use the example's ${which || "document"} for this step`);
          if (r.needs_confirm) needs = r.needs_confirm;
          break;
        }
        // in a project: the documents already uploaded, opened beside the page
        return runAction("open_document", { file: which || "schedule" }, ctx);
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
        const last = undos[undos.length - 1];
        if (last?.undo.data && !last.undo.path && !last.undo.viewer) {
          // a change the person confirmed: undone the way the page undoes it, with its own Undo, after a yes
          const f = ui.find({ control: "Undo" });
          if (!("hit" in f)) throw new Error(`that change (${last.undo.data}) has no Undo on this page: reverse it where it was made (Review keeps every decision)`);
          const r = await ui.press(f.hit, { confirmed: !!args.confirm && isYes(ctx.heard) });
          undos.pop();
          text = doneText(r, "undo the last change");
          if (r.needs_confirm) needs = r.needs_confirm;
          break;
        }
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
    if (tool !== "undo" && tool !== "read_screen" && tool !== "confirm_action") undos.push({ id, undo });
    return { id, tool, args, ok: true, text, ms: Math.round(performance.now() - t0), at: Date.now(), ...(detail !== undefined ? { detail } : {}), ...(needs ? { needs_confirm: needs } : {}) };
  } catch (e) {
    if (e instanceof Ask) // not a failure: the person is asked, and the screen stays where it got to
      return { id, tool, args, ok: false, text: "", ask: e.message, choices: e.choices, error: e.message, ms: Math.round(performance.now() - t0), at: Date.now() };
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
  if (i < 0 || dataOnly(undos[i].undo)) return false; // a confirmed write: undone with the page's own Undo (the undo tool)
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

const dataOnly = (u: Undo) => !!u.data && !u.path && !u.viewer && u.theme === undefined && u.dock === undefined;
export const canUndo = (id: string) => undos.some((u) => u.id === id && !dataOnly(u.undo));
