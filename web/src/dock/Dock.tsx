// The agent dock: always there on the right, on every page. Text streams in as the agent works; each tool step shows
// in plain words; every fact it states carries a citation you can click.
// D4: the agent drives the screen (a receipt with Undo per action, actions.ts), proposes edits (a Confirm card each,
// waiting in Review), and talks: push-to-talk or a hands-free call with Gemini Live (live.ts), reasoning handed to
// Claude Opus 5.5 (ask_expert). A spoken "yes" confirms a proposal and shows in the transcript.
import { Suspense, lazy, useCallback, useEffect, useMemo, useRef, useState, type ComponentProps } from "react";
import { useLocation, useNavigate } from "react-router";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowUp, Check, ChevronRight, FileSpreadsheet, FileText, History, Image as ImageIcon, Mic, Paperclip, SquarePen, Square, Trash2, X, CircleAlert } from "lucide-react";
import { get, send, stream, upload } from "../api/client";
import type { ChatFile, CommandChoice, CommandRun, Project, ProposalCard, Turn } from "../api/types";
import { prefs, useApp, type Screen } from "../state";
import { Popover, Spinner, fmtWhen } from "../ui";
import { isNo, isYes, openCite, runAction, undoLast, type ActionReceipt, type Ctx } from "./actions";
import { DocOverlay, HeldCard, ProposalView, ReceiptLine } from "./Cards";
import { decidePending, onPending, pageReads, pendingNow, scan as scanControls, snapshot, type Pending } from "./screen";
import { LiveSession, type LiveMode, type LiveState } from "./live";
import { AiAvatar, VoiceBars } from "../shell/AiMark";
import { parseSlash, useSlashCommands, type SlashCommand } from "./commands";
import { SlashHint, SlashMenu, slashKey, useSlashMenu } from "./SlashMenu";
import "./dock.css";

// the tools that run here in the browser (actions.ts): the screen, the generic controls layer and the domain actions
const SCREEN_TOOLS = new Set(["navigate", "show_floor", "select", "highlight", "trace", "focus", "set_view", "simulate", "fill_form", "open_document", "open_source", "undo",
  "press", "grid", "scroll", "read_screen", "confirm_action", "review", "set_class", "export_output", "example_project", "setup_step", "use_document"]);
/** What a tool step says while it runs, for a chain's visible progress ("Selecting rows…"). */
const RUNNING: Record<string, string> = { navigate: "Opening", show_floor: "Showing the floor", select: "Selecting", highlight: "Highlighting", trace: "Drawing the trace", focus: "Flying to it",
  set_view: "Changing the view", simulate: "Starting the simulation", fill_form: "Typing", press: "Pressing", grid: "Working the table", scroll: "Scrolling",
  review: "Selecting the items", set_class: "Finding the item", export_output: "Opening the deliverable", example_project: "Opening the example", setup_step: "Going to the step",
  use_document: "Using the document", open_document: "Opening the document", open_source: "Opening the source", undo: "Undoing", read_screen: "Reading the screen", confirm_action: "Confirming" };
const argWords = (a: Record<string, any>) => String(a.control ?? a.target ?? a.page ?? a.floor ?? a.of ?? a.output ?? a.name ?? a.step ?? a.select ?? a.filter ?? a.items ?? "").slice(0, 40);

/** A unit the person's words name: a tag (AHU-2, CH 1, VAV 1-2-14) or a kind (the AHU, a chiller), else "". */
export function unitNamed(heard: string): string {
  const tag = heard.match(/\b(AHU|VAV|FCU|RTU|CH|B|P|CT|HX|EF)[\s-]?\d+(?:-\d+)*\b/i);
  if (tag) return tag[0].toUpperCase().replace(/\s/, "-");
  const kind = heard.match(/\b(a\.?h\.?u|air handl\w*|vav|fan coil|fcu|rtu|rooftop unit|chiller|boiler|pump|cooling tower|heat exchanger|exhaust fan)s?\b/i);
  if (!kind) return "";
  const k = kind[1].toLowerCase().replace(/\./g, "");
  return k === "ahu" || k.startsWith("air handl") ? "AHU" : k;
}

export type Status = { ready: boolean; line: string; why: string; models: { key: string; label: string; note: string }[]; routes?: { key: string; label: string }[] };

// The answer's Markdown (react-markdown and remark, about 350 KB) loads with the first answer, not with the app
// (ux-review S3). Until it is in, the text shows as it is.
const Answer = lazy(() => import("./Answer"));
function AnswerOrText(props: ComponentProps<typeof Answer>) {
  return <Suspense fallback={<div className="md" style={{ whiteSpace: "pre-wrap" }}>{props.text}</div>}><Answer {...props} /></Suspense>;
}

function Steps({ steps, live }: { steps: NonNullable<Turn["steps"]>; live: boolean }) {
  const [open, setOpen] = useState(live);
  useEffect(() => setOpen(live), [live]);
  if (!steps.length) return null;
  return (
    <div className="steps">
      <button className="steps-head" onClick={() => setOpen((o) => !o)}>
        <ChevronRight size={13} style={{ transform: open ? "rotate(90deg)" : "none", transition: "transform 120ms" }} />
        {live ? `${steps[steps.length - 1].text ?? "Working"}…` : `Thought in ${steps.length} step${steps.length === 1 ? "" : "s"}`}
      </button>
      {open && (
        <ol>
          {steps.map((s, i) => (
            <li key={i} className={s.error ? "err" : ""}>
              {s.summary !== undefined ? (s.error ? <X size={12} /> : <Check size={12} />) : <Spinner size={12} />}
              <span>{s.text ?? s.name}</span>
              {s.summary && <em>{s.summary}</em>}
            </li>
          ))}
        </ol>
      )}
    </div>
  );
}

/** After 2.5 s with nothing new from the agent, what it is doing and for how long (ux-review S8: a troubleshoot went
 * 12 s with no visible change, and silence reads as stuck). */
function Quiet({ doing, since, eager }: { doing?: string; since: number; eager?: boolean }) {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const t = window.setInterval(() => setNow(Date.now()), 500);
    return () => window.clearInterval(t);
  }, []);
  const s = Math.floor((now - since) / 1000);
  if (!eager && now - since < 2500) return null;
  return (
    <div className="dock-quiet fade-in" role="status">
      <Spinner size={12} /> {doing ?? "Working"}{doing === "Writing" ? " the answer" : ""}{s >= 2 && <span className="mono">· {s} s</span>}
    </div>
  );
}

// Files attached to a message (api/agent.py, agent/attachments.py): the same limits as the server's.
const FILE_MAX_MB = 20;
const FILE_MAX_COUNT = 8;
const FILE_ACCEPT = ".pdf,.png,.jpg,.jpeg,.webp,.gif,.bmp,.tif,.tiff,.csv,.tsv,.xlsx,.txt,.md,.json,.yaml,.yml,.xml,.docx,.pptx,.odt,.eml,.html,.log";
/** A file in the composer: uploading, attached (`file`), or refused (`error`). */
type Pick = { key: string; name: string; size: number; file?: ChatFile; error?: string };
const fileSize = (n: number) => (n >= 1048576 ? `${(n / 1048576).toFixed(1)} MB` : `${Math.max(1, Math.round(n / 1024))} KB`);
const fileNote = (f: ChatFile) => (f.kind === "pdf" && f.pages ? `${f.pages} page${f.pages === 1 ? "" : "s"}` : f.kind === "table" && f.rows ? `${f.rows.toLocaleString()} rows` : fileSize(f.size));
function FileIcon({ kind }: { kind?: string }) {
  return kind === "image" ? <ImageIcon size={13} /> : kind === "table" ? <FileSpreadsheet size={13} /> : <FileText size={13} />;
}
const newChatId = () => Array.from(crypto.getRandomValues(new Uint8Array(6)), (b) => b.toString(16).padStart(2, "0")).join("");

function suggestions(focus: { kind: string; label: string } | null | undefined, project: string | null, picked?: { label: string } | null): [string, string][] {
  if (project?.startsWith("setup:"))
    return [...(picked ? [[`What is ${picked.label}?`, `What is ${picked.label}, where was it read, and what is not known about it yet?`] as [string, string]] : []),
      ["Where does this setup stand?", "Where does this building's setup stand: what has been read, what was found, and what is waiting for me?"],
      ["What is waiting for me?", "Which questions are waiting for me in Review, and which should I answer first?"],
      ["What comes next?", "What is the next step for this building, and what will it add?"]];
  if (focus?.kind === "equipment")
    return [[`What feeds ${focus.label}?`, `What feeds ${focus.label}, all the way to the plant?`],
      [`Is ${focus.label} complete?`, `Which points is ${focus.label} missing, and how sure is the graph about the ones it has?`],
      [`How is ${focus.label} controlled?`, `What do the sequences say about ${focus.label}?`]];
  if (focus?.kind === "point")
    return [[`What is ${focus.label}?`, `What is ${focus.label}, and how sure is the graph about it?`],
      ["Where does it sit?", `Which equipment does ${focus.label} belong to, and what feeds that equipment?`]];
  if (project)
    return [["What is least certain?", "Which equipment in this project is the graph least sure about, and why?"],
      ["How is the plant built?", "What are the main air handlers and plants, and what does each feed?"],
      ["Why would a zone run warm?", "Why would a zone run warm here? Walk the chain from the zone to the plant."]];
  return [["What can you do?", "What can you help me with, and where do your answers come from?"],
    ["Where are my projects?", "Which projects and buildings do I have, and how far along is each one?"],
    ["How does it work?", "Explain in plain words how a building's documents become a knowledge graph here."]];
}

export function Dock({ project }: { project: string | null }) {
  const { dockOpen, setDockOpen, screen, onAsk, toast, themePref, setThemePref } = useApp();
  const qc = useQueryClient();
  const nav = useNavigate();
  const [doc, setDoc] = useState<{ url: string; name: string; page?: number } | null>(null);
  const screenRef = useRef(screen);
  screenRef.current = screen;
  // The building the agent reads follows the screen: inside a building's guided setup it is that setup, and never
  // the project that was open before (the fallback used to answer about the last opened project from there).
  const scopeProject = () => (screenRef.current.building ? null : screenRef.current.project ?? project);
  // What a question is sent with. A page that did not publish itself (or not yet) leaves the last page's screen
  // behind: then only the address and the page's own words are sent, never another page's title. Outside a project
  // the last opened one still gives the agent its tools, marked as not on screen, so "what is this" is about the page.
  const screenNow = () => {
    const sc = screenRef.current;
    const here = !sc.path || sc.path === location.pathname;
    const base: Screen = here ? sc : { page: "", title: document.querySelector("#main h1")?.textContent?.trim() || location.pathname };
    return { ...base, project: scopeProject(), project_on_screen: here && !!sc.project, reads: pageReads() };
  };
  const ctx = useRef<() => Ctx>(() => ({}) as Ctx);
  ctx.current = () => ({
    navigate: (to) => nav(to), path: () => location.pathname + location.search,
    project: scopeProject(), screen: () => screenRef.current,
    theme: themePref, setTheme: setThemePref, dockOpen, setDock: setDockOpen, showDocument: setDoc,
    setDockWidth: (w) => setWidth(w),
  });
  // a write a voice or typed action started, held until a yes (screen.ts): its card, and its answer by click
  const [held, setHeld] = useState<Pending | null>(() => pendingNow());
  const heldTurn = useRef<unknown>(null); // the voice turn whose action is held, to cancel it when the next one moves on
  useEffect(() => onPending(setHeld), []);
  // a chain's progress, shown beside the agent button while the dock is hidden
  const [progress, setProgress] = useState<{ n: number; text: string } | null>(null);
  const { data: status } = useQuery({ queryKey: ["agent-status"], queryFn: () => get<Status>("/api/agent/status"), staleTime: 5 * 60_000, enabled: dockOpen });
  const [chatId, setChatId] = useState<string | null>(() => prefs.get("pm.chat", "") || null);
  const [log, setLog] = useState<Turn[]>([]);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const chatRef = useRef(chatId);
  chatRef.current = chatId;
  const logRef = useRef(log);
  logRef.current = log;
  // files picked for the next message: each uploads at once and shows as a chip (uploading, attached or refused)
  const [picks, setPicks] = useState<Pick[]>([]);
  const picksRef = useRef(picks);
  picksRef.current = picks;
  const [dropping, setDropping] = useState(false);
  const filePick = useRef<HTMLInputElement>(null);
  // the dock's width, dragged on its left edge (kept for the next visit); the page beside it shrinks or grows
  const [width, setWidthState] = useState<number | null>(() => Number(prefs.get("pm.dock-w", "")) || null);
  const setWidth = useCallback((w: number) => { setWidthState(w); prefs.set("pm.dock-w", String(w)); }, []);
  const [model, setModel] = useState(() => prefs.get("pm.model", "auto"));
  const [route, setRoute] = useState(() => prefs.get("pm.route", "auto"));
  // the building in view: from the address only, so an Overview page doesn't say "this building" (ux-review F17)
  const loc = useLocation();
  const { data: projects } = useQuery({ queryKey: ["projects"], queryFn: () => get<{ projects: Project[] }>("/api/projects"), staleTime: 60_000 });
  const nameOf = useCallback((id: string) => {
    if (id.startsWith("setup:")) { // a building in the guided setup: the page's title carries its name
      const sc = screenRef.current;
      return sc.building === id.slice(6) && sc.title.includes(" · ") ? sc.title.split(" · ").slice(1).join(" · ") : id.slice(6).replace(/-/g, " ");
    }
    return projects?.projects.find((p) => p.id === id)?.name ?? id.split("/")[0].replace(/-/g, " ");
  }, [projects]);
  const here = loc.pathname.match(/^\/p\/([^/]+)\/([^/]+)/);
  const inSetup = loc.pathname.match(/^\/setup\/([^/]+)/);
  const building = here ? `${decodeURIComponent(here[1])}/${decodeURIComponent(here[2])}` : inSetup ? `setup:${decodeURIComponent(inSetup[1])}` : null;
  // A conversation belongs to the building it started on: opening another building starts a new one, and the
  // earlier one stays in History (ux-review F17).
  const [chatOf, setChatOf] = useState<string | null>(() => prefs.get("pm.chat.project", "") || null);
  const [movedFrom, setMovedFrom] = useState<string | null>(null);
  const abort = useRef<AbortController | null>(null);
  const scroller = useRef<HTMLDivElement>(null);
  const input = useRef<HTMLTextAreaElement>(null);
  const slashList = useSlashCommands(dockOpen);
  const menu = useSlashMenu(text, slashList.data?.commands);

  // the open conversation comes back after a reload
  useEffect(() => {
    if (!chatId || log.length) return;
    get<{ log: Turn[] }>(`/api/agent/chats/${chatId}`).then((c) => setLog(c.log)).catch(() => { setChatId(null); prefs.set("pm.chat", ""); });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  useEffect(() => {
    scroller.current?.scrollTo({ top: scroller.current.scrollHeight, behavior: busy ? "auto" : "smooth" });
  }, [log, busy]);
  useEffect(() => {
    if (dockOpen) setTimeout(() => input.current?.focus(), 50);
    // the picker may have changed on the Settings page while the dock was closed
    if (dockOpen) { setModel(prefs.get("pm.model", "auto")); setRoute(prefs.get("pm.route", "auto")); }
  }, [dockOpen]);
  // The panel slides out as it slid in, then leaves (ux-review D2: it snapped shut)
  const [shown, setShown] = useState(dockOpen);
  useEffect(() => {
    if (dockOpen) { setShown(true); return; }
    const t = window.setTimeout(() => setShown(false), 160);
    return () => window.clearTimeout(t);
  }, [dockOpen]);

  const chips = useMemo(() => {
    const out: { kind: string; label: string }[] = [];
    // a page that did not publish itself: never show the last page's chips as what the agent is told
    if (screen.path && screen.path !== loc.pathname) return [{ kind: "page", label: "This page" }];
    if (screen.project) out.push({ kind: "project", label: nameOf(screen.project) });
    if (screen.title) out.push({ kind: "page", label: screen.title });
    for (const r of [screen.setup_step, screen.document, screen.floor, screen.focus, ...(screen.selection ?? [])]) if (r) out.push({ kind: r.kind, label: r.label });
    return out;
  }, [screen, nameOf, loc.pathname]);

  // a turn of the log, found by a marker we keep on it (the log grows while actions and voice run)
  const patchTurn = useCallback((mark: object, f: (t: Turn) => Turn) => setLog((l) => l.map((t) => (t as any)._m === mark ? f(t) : t)), []);
  const addReceipt = (mark: object, r: ActionReceipt) => patchTurn(mark, (t) => ({ ...t, receipts: [...(t.receipts ?? []), r] }));
  const setCard = useCallback((p: ProposalCard) => setLog((l) => l.map((t) => {
    const has = (t.proposals ?? []).some((x) => x.id === p.id);
    return has ? { ...t, proposals: t.proposals!.map((x) => (x.id === p.id ? p : x)) } : t;
  })), []);
  const addCard = (mark: object, p: ProposalCard) => patchTurn(mark, (t) => ({ ...t, proposals: [...(t.proposals ?? []).filter((x) => x.id !== p.id), p] }));
  // a citation clicked in an answer: shown on screen through the same actions as the agent's, with a receipt and Undo
  const cite = useCallback((mark: object, id: string) => {
    const turn = logRef.current.find((t) => (t as any)._m === mark || t === mark);
    const file = id.match(/^file:([0-9a-f]+)(?:#([pr])(\d+))?$/);
    if (file) { // an attached file: open it here, at the cited page
      const page = file[2] === "p" ? Number(file[3]) : undefined;
      const name = (turn?.cite_labels?.[id] ?? "Attached file").split(", ")[0];
      if (chatRef.current) setDoc({ url: `/api/agent/files/${chatRef.current}/${file[1]}${page ? `#page=${page}` : ""}`, name, page });
      return;
    }
    const slug = turn?.scope?.kind === "setup" ? turn.scope.building : screenRef.current.building;
    if (slug && (turn?.scope?.kind === "setup" || !turn?.scope)) { // an item of a building's setup: select it there
      const at = location.pathname.startsWith(`/setup/${slug}`) ? location.pathname : `/setup/${slug}`;
      nav(`${at}?sel=${encodeURIComponent(id)}`);
      return;
    }
    openCite(id, ctx.current()).then((r) => {
      if (!(mark as any)._m) setLog((l) => l.map((t) => (t === mark ? { ...t, _m: mark } as Turn : t)));
      patchTurn(mark, (t) => ({ ...t, receipts: [...(t.receipts ?? []), r] }));
      if (!r.ok) toast(r.error ?? "Could not show it");
    });
  }, [patchTurn, toast, nav]);
  const openLink = useCallback((to: string) => nav(to), [nav]);

  // attachments: each file uploads as it is picked, dropped or pasted, into this conversation (a new one gets its id
  // here, so the files and the question that follows share it)
  const attach = useCallback((list: FileList | File[]) => {
    const files = Array.from(list);
    if (!files.length) return;
    let chat = chatRef.current;
    if (!chat) {
      chat = newChatId();
      chatRef.current = chat;
      setChatId(chat);
      prefs.set("pm.chat", chat);
    }
    const room = FILE_MAX_COUNT - picksRef.current.filter((p) => !p.error).length;
    if (files.length > room) toast(`At most ${FILE_MAX_COUNT} files in one message.`);
    files.slice(0, Math.max(0, room)).forEach((f) => {
      const key = `${Date.now()}-${Math.random()}`;
      if (f.size > FILE_MAX_MB * 1048576) {
        setPicks((p) => [...p, { key, name: f.name, size: f.size, error: `${fileSize(f.size)}: the limit is ${FILE_MAX_MB} MB a file. Attach the pages you are asking about.` }]);
        return;
      }
      setPicks((p) => [...p, { key, name: f.name, size: f.size }]);
      upload<{ files: ChatFile[]; refused: { name: string; error: string }[] }>("/api/agent/files", [f], { chat_id: chat! })
        .then((r) => setPicks((p) => p.map((x) => (x.key === key ? { ...x, file: r.files[0], error: r.files[0] ? undefined : r.refused[0]?.error ?? "Could not attach it" } : x))))
        .catch((e) => setPicks((p) => p.map((x) => (x.key === key ? { ...x, error: (e as Error).message } : x))));
    });
  }, [toast]);
  const unpick = (p: Pick) => {
    setPicks((all) => all.filter((x) => x.key !== p.key));
    if (p.file && chatRef.current) send("DELETE", `/api/agent/files/${chatRef.current}/${p.file.id}`).catch(() => {});
  };
  const showFile = (f: ChatFile) => chatRef.current && setDoc({ url: `/api/agent/files/${chatRef.current}/${f.id}`, name: f.name });
  const undo = useCallback(async (r: ActionReceipt) => {
    if (await undoLast(ctx.current(), r.id))
      setLog((l) => l.map((t) => ({ ...t, receipts: t.receipts?.map((x) => (x.id === r.id ? { ...x, undone: true } : x)) })));
    else toast("That step can no longer be undone");
  }, [toast]);

  const ask = useCallback(async (q: string, opts: { model?: string; via?: "text" | "voice" } = {}): Promise<string> => {
    q = q.trim();
    const slash = parseSlash(q); // "/check AHU-2": a slash command (dock/commands.ts), run by POST /api/agent/command
    // the files attached to this message (a command takes none: they stay for the next question)
    const mine = opts.via === "voice" || slash ? [] : picksRef.current;
    if (mine.some((p) => !p.file && !p.error)) { toast("A file is still uploading."); return ""; }
    const files = mine.flatMap((p) => (p.file ? [p.file] : []));
    if (!q && files.length) q = files.length === 1 ? `Read ${files[0].name} and tell me what it shows.` : "Read the attached files and tell me what they show.";
    if (!q || (busy && opts.via !== "voice")) return "";
    if (opts.via !== "voice") setText("");
    if (mine.length) setPicks([]);
    setBusy(true);
    const mark = {};
    const live: Turn = { role: "assistant", text: "", steps: [], streaming: true, via: opts.via, _m: mark, doing: files.length ? "Reading the attached files" : "Thinking", heardAt: Date.now() } as Turn;
    setLog((l) => [...l, { role: "user", text: opts.via === "voice" && !slash ? `Asked the expert: ${q}` : q, context: chips.map((c) => c.label), via: opts.via, command: slash ? slash.name || "help" : undefined, files: files.length ? files : undefined }, live]);
    const patch = (f: (t: Turn) => Turn) => patchTurn(mark, f);
    abort.current = new AbortController();
    try {
      const common = { chat_id: chatRef.current, model: opts.model ?? model, route, via: opts.via ?? "text", screen: screenNow() };
      const res = await stream<{ chat_id: string; turn: Turn }>(slash ? "/api/agent/command" : "/api/agent/ask",
        slash ? { command: slash.name, args: slash.args, ...common } : { question: q, files: files.map((f) => f.id), ...common }, (ev, d) => {
        if (ev === "ui") {
          runAction(d.tool, d.args ?? {}, { ...ctx.current(), heard: d.heard ?? q }, d.resolved).then((r) => addReceipt(mark, r));
          return;
        }
        if (ev === "proposal") {
          if (d.status === "proposed") addCard(mark, d);
          else setCard(d);
          return;
        }
        // every event says the agent is alive; between events, the line under the answer says what it is doing
        const doing = ev === "step" ? `${d.text ?? "Working"}` : ev === "step_done" ? "Thinking about what it found"
          : ev === "reset" ? "Checking the citations and rewriting" : ev === "model" ? `Asking ${d.label}` : ev === "text" ? "Writing" : null;
        if (doing) patch((t) => ({ ...t, doing, heardAt: Date.now() }));
        if (ev === "command") { patch((t) => ({ ...t, command: { name: d.name, version: d.version, target: d.target?.label ?? "", via: d.target?.via ?? "" }, choices: d.choices ?? [] })); return; }
        if (ev === "chat") { setChatId(d.id); prefs.set("pm.chat", d.id); setChatOf(building); prefs.set("pm.chat.project", building ?? ""); }
        else if (ev === "text") patch((t) => ({ ...t, text: t.text + d.delta }));
        else if (ev === "reset") patch((t) => ({ ...t, text: "" }));
        else if (ev === "model") patch((t) => ({ ...t, model_label: d.label }));
        else if (ev === "step") patch((t) => ({ ...t, text: t.text ? t.text + "\n\n" : t.text, steps: [...(t.steps ?? []), { name: d.name, text: d.text }] }));
        else if (ev === "step_done") patch((t) => {
          const steps = [...(t.steps ?? [])];
          const i = steps.map((s) => s.name).lastIndexOf(d.name);
          if (i >= 0) steps[i] = { ...steps[i], summary: d.summary ?? "", error: String(d.summary ?? "").startsWith("error") };
          return { ...t, steps };
        });
      }, abort.current.signal);
      if (res?.turn) patch((t) => ({ ...res.turn, receipts: t.receipts, proposals: t.proposals, via: opts.via, _m: mark } as Turn));
      qc.invalidateQueries({ queryKey: ["chats"] });
      if (slash) qc.invalidateQueries({ queryKey: ["commands"] }); // usage counts on the Commands tab
      qc.invalidateQueries({ queryKey: ["proposals"] });
      return res?.turn?.text ?? "";
    } catch (e) {
      if ((e as Error).name === "AbortError") patch((t) => ({ ...t, streaming: false, note: "Stopped." }));
      else patch((t) => ({ ...t, streaming: false, error: (e as Error).message }));
      return `error: ${(e as Error).message}`;
    } finally {
      setBusy(false);
      abort.current = null;
    }
  }, [busy, chatId, chips, model, project, qc, route, patchTurn, setCard, building, toast]);

  // voice ----------------------------------------------------------------------------------------------------------
  const liveRef = useRef<LiveSession | null>(null);
  const [voice, setVoice] = useState<{ mode: LiveMode; state: LiveState; why?: string } | null>(null);
  const vTurn = useRef<{ user: object; agent: object } | null>(null);
  const askRef = useRef(ask);
  askRef.current = ask;
  const voiceTurn = () => {
    if (!vTurn.current) {
      const user = {}, agent = {};
      vTurn.current = { user, agent };
      setLog((l) => [...l, { role: "user", text: "", via: "voice", streaming: true, _m: user } as Turn,
        { role: "assistant", text: "", via: "voice", streaming: true, steps: [], _m: agent } as Turn]);
    }
    return vTurn.current;
  };
  const stopVoice = useCallback(async () => {
    const s = liveRef.current;
    liveRef.current = null;
    await s?.stop();
    setVoice(null);
  }, []);
  const startVoice = useCallback(async (mode: LiveMode, opts: { mic?: boolean } = {}) => {
    if (liveRef.current && liveRef.current.mode === mode) return liveRef.current;
    await liveRef.current?.stop();
    const proj = scopeProject();
    const s = new LiveSession(mode, proj, () => { const { reads: _, ...sc } = screenNow(); return { ...sc, project: proj, now: snapshot(sc, 30) }; }, {
      state: (st, why) => setVoice((v) => (liveRef.current === s ? { mode, state: st, why } : v)),
      heard: (t) => { const m = voiceTurn(); patchTurn(m.user, (x) => ({ ...x, text: t })); },
      said: (t) => { const m = voiceTurn(); patchTurn(m.agent, (x) => ({ ...x, text: t })); },
      turn: (t) => {
        setProgress(null);
        const m = voiceTurn();
        patchTurn(m.user, (x) => ({ ...x, text: t.heard || x.text || "(no words)", streaming: false }));
        patchTurn(m.agent, (x) => ({ ...x, text: t.said, streaming: false, latency_ms: t.latency_ms, model_label: "Gemini 3.8 Live" }));
        vTurn.current = null;
      },
      tool: async (name, args, turn) => {
        const m = voiceTurn();
        if (SCREEN_TOOLS.has(name)) {
          const end = s.speechEndedAt();
          // a spoken yes or no to what waits, when the model calls the press again or answers with words alone
          if (name === "confirm_action" && args.decision === "yes" && !isYes(turn.heard) && isNo(turn.heard)) args.decision = "no";
          // a write held in an earlier turn, and the person asked for something else instead of a yes: like leaving
          // a confirm dialog, it is cancelled (it would also keep the page's buttons greyed)
          let dropped = "";
          const held = pendingNow();
          if (held && heldTurn.current && heldTurn.current !== turn && name !== "confirm_action" && name !== "read_screen") {
            dropped = held.label;
            await decidePending(false);
          }
          const step = { id: `run-${Date.now()}-${Math.random()}`, tool: name, args, ok: true, text: `${RUNNING[name] ?? "Working"} ${argWords(args)}…`, ms: 0, at: Date.now(), pending: true } as ActionReceipt;
          if (name !== "read_screen") {
            addReceipt(m.agent, step);
            setProgress((p) => ({ n: (p?.n ?? 0) + 1, text: step.text }));
          }
          // "explode the AHU": when the person named a unit and the voice model left the target out, the change is
          // meant for that unit, not the whole view (the model does this with spoken words more than typed ones)
          if (name === "set_view" && !args.target) {
            const unit = unitNamed(turn.heard);
            if (unit && ["explode", "xray", "section", "flow", "play", "speed"].some((k) => args[k] !== undefined)) {
              args.target = unit; // in place: the turn's log shows it, marked as taken from the words
              args.target_from = "words";
            }
          }
          const run = runAction(name, args, { ...ctx.current(), heard: turn.heard }).then((r) => {
            const at = performance.now();
            const done = { ...r, latency_ms: end && name !== "read_screen" ? Math.round(at - end) : undefined };
            patchTurn(m.agent, (t) => ({ ...t, receipts: (t.receipts ?? []).filter((x) => x.id !== step.id).concat(name === "read_screen" ? [] : [done]) }));
            return { r, at };
          });
          // a 3D view loading from cold can take a while: the conversation does not wait for it (the receipt shows
          // when the screen changes)
          const done = await Promise.race([run, new Promise<null>((res) => setTimeout(() => res(null), 8000))]);
          if (!done) return { result: { ok: true, still_loading: "The view is still loading; the screen changes when it is ready." } };
          const { r, at } = done;
          if (r.needs_confirm) heldTurn.current = turn;
          await new Promise((res) => setTimeout(res, 50)); // the page publishes what it shows
          const sc = screenRef.current;
          const now = { page: sc.title, focus: sc.focus?.label, floor: sc.floor?.label, selection: sc.selection?.slice(0, 3).map((x) => x.label), step: sc.setup_step?.label };
          if (name === "read_screen") return { result: { ok: true, screen: r.detail } };
          if (r.ask) return { result: { ask: r.ask, choices: r.choices, note: "Nothing was done. Ask the person this, with the choices, and act on their answer.", screen_now: now } };
          const result = r.ok
            ? { ok: true, on_screen: r.text, ...(r.detail !== undefined ? { detail: r.detail } : {}),
                ...(r.needs_confirm ? { needs_confirm: r.needs_confirm, note: "Nothing changed yet. Say in one sentence what it would do and ask “Shall I?”; after a clear yes call confirm_action." } : {}),
                ...((r.detail as any)?.saved === false ? { note: `Typed only: nothing is saved.${(r.detail as any).save_with ? ` If the person asked to add, create, save or send it, press “${(r.detail as any).save_with}” now (that press waits for their yes).` : ""}${(r.detail as any).fields_now ? " A form opened: type into its field now (fields_now) and press its save button; that press waits for their yes." : ""}` } : {}),
                ...(dropped ? { cancelled_before: `the earlier write that waited for a yes (${dropped}) was cancelled, since the person asked for something else` } : {}),
                screen_now: now }
            : { error: r.error, screen_now: now };
          return { result, screenAt: r.ok && !r.needs_confirm && name !== "confirm_action" ? at : undefined };
        }
        if (name === "run_command") { // a slash command by voice: the same entry point as typing "/check AHU-2"
          const cmd = String(args.command ?? "").replace(/^\//, "").trim().toLowerCase();
          if (!cmd) return { result: { error: "which command? troubleshoot, check, explain, review or help" } };
          const answer = await askRef.current(`/${cmd}${args.args ? ` ${String(args.args)}` : ""}`, { model: "opus", via: "voice" });
          return { result: { answer: answer.slice(0, 2000), shown_on_screen: true } };
        }
        if (name === "ask_expert") {
          const answer = await askRef.current(String(args.question ?? turn.heard), { model: "opus", via: "voice" });
          return { result: { answer: answer.slice(0, 2000), shown_on_screen: true } };
        }
        patchTurn(m.agent, (x) => ({ ...x, steps: [...(x.steps ?? []), { name, text: name.replace(/_/g, " ") }] }));
        const r = await send<{ result: any }>("POST", "/api/agent/tool", { name, args, project: proj, heard: turn.heard, via: "voice", chat_id: chatId ?? "" });
        const out = r.result;
        patchTurn(m.agent, (x) => ({ ...x, steps: (x.steps ?? []).map((st, i, a) => (i === a.length - 1 ? { ...st, summary: out.error ? `error: ${out.error}` : "done", error: !!out.error } : st)) }));
        if (out.proposal) addCard(m.agent, out.proposal);
        if (out.decided) { setCard(out.decided); qc.invalidateQueries({ queryKey: ["proposals"] }); }
        return { result: out };
      },
    }, () => snapshot(screenRef.current));
    liveRef.current = s;
    setVoice({ mode, state: "connecting" });
    try {
      await s.start(opts);
    } catch (e) {
      liveRef.current = null;
      setVoice(null);
      toast(`Voice: ${(e as Error).message}`);
      throw e;
    }
    return s;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [project, chatId, patchTurn, setCard, toast]);
  useEffect(() => () => { liveRef.current?.stop(); }, []);
  // The test harness (scripts/voice_harness.py) drives the same session: recorded speech or typed words, no microphone.
  useEffect(() => {
    (window as any).pmVoice = {
      start: async (mode: LiveMode = "call") => { const s = await startVoice(mode, { mic: false }); s.testMode = true; return { region: s.region, model: s.cfg?.model }; },
      feed: async (b64pcm: string, silenceMs = 1500) => {
        const bin = atob(b64pcm), u = new Uint8Array(bin.length);
        for (let i = 0; i < bin.length; i++) u[i] = bin.charCodeAt(i);
        await liveRef.current?.feed(new Int16Array(u.buffer), silenceMs);
      },
      text: (t: string) => liveRef.current?.sendText(t),
      // one screen action as the voice model would call it, without a call: for timing the screen part alone
      act: (name: string, args: Record<string, unknown> = {}, heard = "") => runAction(name, args, { ...ctx.current(), heard }),
      // the generic layer, for tests: every control on screen, and the picture the voice model gets
      controls: () => scanControls({ hidden: true }).map(({ el: _el, ...c }) => c),
      snapshot: () => snapshot(screenRef.current),
      pending: () => { const p = pendingNow(); return p && { label: p.label, held: p.held.length, asked: p.asked }; },
      decide: (yes: boolean) => decidePending(yes),
      notes: () => liveRef.current?.notes ?? 0,
      stop: () => stopVoice(),
      turns: () => liveRef.current?.turns ?? [],
      state: () => voice?.state ?? "closed",
      why: () => voice?.why ?? "",
    };
  }, [startVoice, stopVoice, voice]);

  // A command with a trailing space ("/troubleshoot ", from ⌘K) is filled in for the person to finish, not sent.
  useEffect(() => {
    onAsk.current = (q) => {
      if (!(q.startsWith("/") && q.endsWith(" "))) { ask(q); return; }
      setText(q);
      requestAnimationFrame(() => { const el = input.current; if (el) { el.focus(); el.setSelectionRange(q.length, q.length); } });
    };
  }, [ask, onAsk]);

  /** A command picked in the / list: Enter runs it now; Tab or a click fills it in to add an item after it. */
  const pickCommand = (c: SlashCommand, run: boolean) => {
    if (run) { ask(`/${c.name}`); return; }
    const next = `/${c.name} `;
    setText(next);
    requestAnimationFrame(() => { const el = input.current; if (el) { el.focus(); el.setSelectionRange(next.length, next.length); } });
  };

  const fresh = () => {
    abort.current?.abort();
    setLog([]);
    setPicks([]);
    setChatId(null);
    chatRef.current = null;
    setMovedFrom(null);
    prefs.set("pm.chat", "");
    input.current?.focus();
  };
  useEffect(() => {
    if (!building || !chatId || !chatOf || chatOf === building || busy) return;
    setMovedFrom(chatOf);
    setLog([]);
    setPicks([]);
    setChatId(null);
    chatRef.current = null;
    setChatOf(building);
    prefs.set("pm.chat", "");
    prefs.set("pm.chat.project", building);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [building]);

  const decideHeld = (yes: boolean) => decidePending(yes).then((d) => { if (!d.ok) toast(d.error ?? ""); else if (!yes) qc.invalidateQueries(); });
  if (!dockOpen && !shown) {
    return (
      <>
        {doc && <DocOverlay doc={doc} onClose={() => setDoc(null)} />}
        {(held || progress) && (
          <div className="voice-progress" role="status">
            {held ? <><b>Waits for your yes:</b> <span className="ellipsis">{held.asked[0] || held.label}</span>
              <button className="btn primary sm" onClick={() => decideHeld(true)}>Confirm</button><button className="btn ghost sm" onClick={() => decideHeld(false)}>Cancel</button></>
              : progress && <><Spinner size={12} /> <b>Step {progress.n}</b> <span className="ellipsis">{progress.text}</span></>}
          </div>
        )}
        <button className={`dock-fab${voice ? " live" : ""}`} onClick={() => setDockOpen(true)} title="Ask the agent about this building (⌘J)" aria-label="Open the agent">
          {voice ? <VoiceBars size={22} live /> : <AiAvatar size={44} on={status?.ready ?? true} busy={busy} dot={false} />}
        </button>
      </>
    );
  }
  const sugg = suggestions(screen.focus, building, screen.selection?.[0]);
  const hasFiles = (e: React.DragEvent) => Array.from(e.dataTransfer?.types ?? []).includes("Files");
  const sendable = !!text.trim() || picks.some((p) => p.file);
  return (
    <aside className={`dock${dockOpen ? "" : " closing"}${dropping ? " dropping" : ""}`} aria-label="Agent" aria-hidden={!dockOpen || undefined} style={width ? { width } : undefined}
      onDragOver={(e) => { if (hasFiles(e)) { e.preventDefault(); e.dataTransfer.dropEffect = "copy"; setDropping(true); } }}
      onDragLeave={(e) => { if (!e.currentTarget.contains(e.relatedTarget as Node | null)) setDropping(false); }}
      onDrop={(e) => { if (hasFiles(e)) { e.preventDefault(); e.stopPropagation(); setDropping(false); attach(e.dataTransfer.files); } }}>
      {dropping && <div className="dock-drop" aria-hidden="true"><Paperclip size={18} /> Drop to attach to this conversation</div>}
      <DockResize onWidth={setWidth} />
      {doc && <DocOverlay doc={doc} onClose={() => setDoc(null)} />}
      <div className="dock-head">
        <AiAvatar size={34} on={status?.ready ?? false} busy={busy} />
        <div className="grow">
          <div className="dock-title">Agent</div>
          <div className="dock-sub ellipsis" title={status?.why}>{status ? status.line : "…"}</div>
        </div>
        <button className="btn ghost icon sm" onClick={fresh} title="New conversation" aria-label="New conversation"><SquarePen size={15} /></button>
        <History_ current={chatId} onOpen={async (id) => {
          const c = await get<{ log: Turn[] }>(`/api/agent/chats/${id}`);
          setLog(c.log);
          setChatId(id);
          prefs.set("pm.chat", id);
        }} onDeleted={(id) => { if (id === chatId) fresh(); toast("Conversation deleted"); }} />
        <button className="btn ghost icon sm" onClick={() => setDockOpen(false)} title="Hide (⌘J)" aria-label="Hide (⌘J)"><X size={15} /></button>
      </div>

      <div className="dock-body" ref={scroller}>
        {!log.length && (
          <div className="dock-welcome fade-in">
            <h3>{building ? `Ask about ${nameOf(building)}` : "Ask about the app or your projects"}</h3>
            {movedFrom && <p className="xs mute">A new conversation for this building. The one about {nameOf(movedFrom)} is in History.</p>}
            <p>
              {status && !status.ready ? status.why : "It reads the knowledge graph, cites every fact with how far to trust it, and never changes anything on its own."}
            </p>
            <div className="col" style={{ gap: 6, marginTop: 14 }}>
              {sugg.map(([t, q]) => (
                <button key={t} className="dock-sugg" onClick={() => ask(q)} disabled={status ? !status.ready : false} title={q}>
                  {t} <ChevronRight size={14} />
                </button>
              ))}
            </div>
          </div>
        )}
        {held && <HeldCard p={held} onDecide={decideHeld} />}
        {log.map((t, i) => t.role === "user" ? (
          <div key={i} className="turn user">
            {t.files && t.files.length > 0 && (
              <div className="dock-files sent">
                {t.files.map((f) => (
                  <button key={f.id} className="fchip" onClick={() => showFile(f)} title={`Open ${f.name}`}>
                    <FileIcon kind={f.kind} /><span className="ellipsis">{f.name}</span><small>{fileNote(f)}</small>
                  </button>
                ))}
              </div>
            )}
            <div className="bubble">{t.via === "voice" && <Mic size={12} style={{ marginRight: 5, verticalAlign: -1 }} />}{t.command ? <CommandText text={t.text} /> : t.text || (t.streaming ? "…" : "")}</div>
            {t.context && t.context.length > 0 && <div className="about">About {t.context.join(" › ")}</div>}
          </div>
        ) : (
          <div key={i} className="turn agent">
            {t.command && typeof t.command === "object" && <CommandHead c={t.command} />}
            <Steps steps={t.steps ?? []} live={!!t.streaming && !t.text} />
            {t.streaming && t.heardAt && <Quiet doing={t.doing && t.doing === t.steps?.at(-1)?.text && !t.text ? "Still on that step" : t.doing} since={t.heardAt} eager={!t.text && !(t.steps ?? []).length} />}
            {t.text ? <AnswerOrText text={t.text + (t.streaming ? " ▍" : "")} bad={t.bad_cites} labels={t.cite_labels} mark={(t as any)._m ?? t} onCite={cite} onLink={openLink} /> : t.streaming && !t.heardAt && !(t.steps ?? []).length ? <div className="thinking"><Spinner size={14} /> Thinking…</div> : null}
            {!t.streaming && (t.choices ?? []).length > 0 && typeof t.command === "object" && (
              <Choices cmd={t.command} choices={t.choices!} disabled={busy} onRun={(q) => ask(q)} />
            )}
            {(t.receipts ?? []).map((r) => <ReceiptLine key={r.id} r={r} onUndo={undo} />)}
            {(t.proposals ?? []).map((p) => <ProposalView key={p.id} p={p} onDecided={(x) => { setCard(x); qc.invalidateQueries({ queryKey: ["proposals"] }); }} />)}
            {t.note && <div className="meta">{t.note}</div>}
            {t.error && <div className="note bad small"><CircleAlert size={14} /> {t.error}</div>}
            {!t.streaming && (t.model_label || t.cost != null) && (
              <div className="meta">{[t.model_label, t.cost != null && (t.cost > 0 || !t.command) ? `$${t.cost.toFixed(4)}` : null, t.seconds ? `${t.seconds.toFixed(1)} s` : null,
                t.latency_ms != null ? `screen ${(t.latency_ms / 1000).toFixed(1)} s after you spoke` : null].filter(Boolean).join(" · ")}</div>
            )}
          </div>
        ))}
      </div>

      <div className="dock-compose">
        {/* voice is on: the assistant's colours rise and move behind the composer, as a voice agent that is live */}
        {voice && voice.state !== "closed" && voice.state !== "error" && (
          <div className={`voice-glow ${voice.state}`} aria-hidden="true"><i /><i /><i /><i /></div>
        )}
        {chips.length > 0 && (
          <div className="dock-chips" title="What the agent is told you are looking at">
            {chips.map((c, i) => <span key={i} className={`dchip k-${c.kind}`}>{c.label}</span>)}
          </div>
        )}
        {picks.length > 0 && (
          <div className="dock-files" aria-label="Attached files">
            {picks.map((p) => (
              <span key={p.key} className={`fchip${p.error ? " bad" : ""}`} title={p.error ?? p.file?.note ?? `${p.name} · for this conversation only, not added to the project`}>
                {p.error ? <CircleAlert size={13} /> : p.file ? <FileIcon kind={p.file.kind} /> : <Spinner size={12} />}
                <span className="ellipsis">{p.name}</span>
                <small>{p.error ? "not attached" : p.file ? fileNote(p.file) : "uploading"}</small>
                <button onClick={() => unpick(p)} title={`Remove ${p.name}`} aria-label={`Remove ${p.name}`}><X size={12} /></button>
              </span>
            ))}
          </div>
        )}
        {picks.filter((p) => p.error).map((p) => <div key={p.key} className="xs" style={{ color: "var(--bad)" }}>{p.error}</div>)}
        <SlashMenu m={menu} onPick={pickCommand} />
        <input ref={filePick} type="file" multiple hidden accept={FILE_ACCEPT} onChange={(e) => { if (e.target.files) attach(e.target.files); e.target.value = ""; }} />
        <div className={`composer ai-edge${busy || voice ? " live" : ""}`}>
          <textarea
            ref={input}
            rows={1}
            value={text}
            placeholder={screen.focus ? `Ask about ${screen.focus.label}, or type / for commands…` : building ? `Ask about ${nameOf(building)}, or type / for commands…` : "Ask about the app or your projects…"}
            onChange={(e) => { setText(e.target.value); e.target.style.height = "auto"; e.target.style.height = Math.min(160, e.target.scrollHeight) + "px"; }}
            onPaste={(e) => { if (e.clipboardData.files.length) { e.preventDefault(); attach(e.clipboardData.files); } }}
            aria-autocomplete="list"
            aria-expanded={menu.open}
            onKeyDown={(e) => {
              if (slashKey(e, menu, pickCommand)) return; // the / list is open: arrows, Enter, Tab and Esc are its own
              if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); ask(text); }
              if (e.key === "Escape") (e.target as HTMLTextAreaElement).blur();
            }}
          />
          <button className="voice-btn" onClick={() => filePick.current?.click()} aria-label="Attach files"
            title={`Attach files for this conversation: PDF, images, CSV or XLSX, text (up to ${FILE_MAX_MB} MB each). You can also drop or paste them. They are not added to the project.`}
          ><Paperclip size={15} /></button>
          <button
            className={`voice-btn${voice?.mode === "push" ? ` on ${voice.state}` : ""}`}
            title="Push to talk: hold while you speak"
            aria-label="Push to talk"
            onPointerDown={async (e) => {
              e.preventDefault();
              const s = await startVoice("push").catch(() => null);
              s?.pushStart();
            }}
            onPointerUp={() => liveRef.current?.pushEnd()}
            onPointerLeave={() => voice?.mode === "push" && liveRef.current?.pushEnd()}
          ><Mic size={15} /></button>
          <button
            className={`voice-btn${voice?.mode === "call" ? ` on ${voice.state}` : ""}`}
            title={voice?.mode === "call" ? "End the call" : "Start a hands-free call"}
            aria-label={voice?.mode === "call" ? "End the call" : "Start a call"}
            onClick={() => (voice?.mode === "call" ? stopVoice() : startVoice("call").catch(() => null))}
          ><VoiceBars size={16} live={voice?.mode === "call"} /></button>
          {busy ? (
            <button className="send stop" onClick={() => abort.current?.abort()} title="Stop"><Square size={12} fill="currentColor" /></button>
          ) : (
            <button className="send" onClick={() => ask(text)} disabled={!sendable} title="Send (Enter)"><ArrowUp size={16} /></button>
          )}
        </div>
        {!menu.open && <SlashHint text={text} commands={slashList.data?.commands} screen={screen} />}
        {voice && (
          <div className={`voice-bar ${voice.state}`}>
            <i className="dot" />
            {voice.mode === "call" ? "Call" : "Push to talk"} · {({ connecting: "connecting to Gemini Live", listening: voice.mode === "call" ? "listening" : "hold the mic to speak", thinking: "working", speaking: "speaking", closed: "ended", error: `stopped: ${voice.why ?? ""}` } as Record<string, string>)[voice.state]}
            {liveRef.current?.region && <span className="mute"> · {liveRef.current.region}</span>}
            <span className="grow" />
            <button className="btn ghost sm" onClick={stopVoice}>End</button>
          </div>
        )}
        <div className="row xs mute" style={{ gap: 6 }}>
          <AgentPick status={status} model={model} route={route} onPick={(m, r) => {
            setModel(m); setRoute(r); prefs.set("pm.model", m); prefs.set("pm.route", r);
          }} />
          <span className="grow" />
          <span>Enter to send · / for commands</span>
        </div>
      </div>
    </aside>
  );
}

/** One picker for who answers and how hard it thinks (ux-review F17: there were two, "Auto-route" and "Auto · Now
 * Opus 5.5"). Auto lets the app choose, quickly or thoroughly; a named model answers the whole turn. */
export function AgentPick({ status, model, route, onPick, className = "pick", style }: {
  status?: Status; model: string; route: string; onPick: (model: string, route: string) => void; className?: string;
  style?: React.CSSProperties;
}) {
  const models = status?.models ?? [{ key: "auto", label: "Auto", note: "" }];
  const auto = models.find((m) => m.key === "auto");
  const opts: [string, string][] = [
    ["auto|auto", `Auto${auto?.note ? ` (${auto.note.replace(/^Now /, "now ")})` : ""}`],
    ["auto|quick", "Auto, quick answers"],
    ["auto|thorough", "Auto, thinks longer"],
    ...models.filter((m) => m.key !== "auto").map((m) => [`${m.key}|auto`, `${m.label}${m.note ? ` · ${m.note}` : ""}`] as [string, string]),
  ];
  const value = `${model}|${route}`;
  if (!opts.some(([v]) => v === value)) opts.push([value, `${models.find((m) => m.key === model)?.label ?? model}, ${route}`]);
  return (
    <select className={className} style={style} value={value} aria-label="Who answers" title="Who answers, and how long it thinks"
      onChange={(e) => { const [m, r] = e.target.value.split("|"); onPick(m, r); }}>
      {opts.map(([v, label]) => <option key={v} value={v}>{label}</option>)}
    </select>
  );
}

/** The dock's left edge: drag to make it wider or narrower (320 px to 60% of the window). */
function DockResize({ onWidth }: { onWidth: (w: number) => void }) {
  const [on, setOn] = useState(false);
  return (
    <div className={`dock-resize${on ? " on" : ""}`} data-voice-via="set_view dock_width: “make the agent panel wider”" role="separator" aria-orientation="vertical" title="Drag to resize the agent panel"
      onPointerDown={(e) => {
        e.preventDefault();
        setOn(true);
        const move = (m: PointerEvent) => onWidth(Math.round(Math.max(320, Math.min(window.innerWidth * 0.6, window.innerWidth - m.clientX))));
        const up = () => { setOn(false); window.removeEventListener("pointermove", move); window.removeEventListener("pointerup", up); };
        window.addEventListener("pointermove", move);
        window.addEventListener("pointerup", up);
      }}
      onDoubleClick={() => onWidth(420)} />
  );
}

function History_({ current, onOpen, onDeleted }: { current: string | null; onOpen: (id: string) => void; onDeleted: (id: string) => void }) {
  const qc = useQueryClient();
  return (
    <Popover align="right" width={320} trigger={(_, toggle) => (
      <button className="btn ghost icon sm" onClick={toggle} title="Earlier conversations" aria-label="Earlier conversations"><History size={15} /></button>
    )}>
      {(close) => <HistoryList current={current} onOpen={(id) => { onOpen(id); close(); }} onDelete={async (id) => {
        await send("DELETE", `/api/agent/chats/${id}`);
        qc.invalidateQueries({ queryKey: ["chats"] });
        onDeleted(id);
      }} />}
    </Popover>
  );
}

/** Where a conversation took place, for the history list: a project, a building's setup, or neither. */
const chatWhere = (project: string) => (!project ? "no project" : project.startsWith("setup:") ? `setup of ${project.slice(6).replace(/-/g, " ")}` : project.split("/")[0]);

function HistoryList({ current, onOpen, onDelete }: { current: string | null; onOpen: (id: string) => void; onDelete: (id: string) => void }) {
  const { data } = useQuery({ queryKey: ["chats"], queryFn: () => get<{ chats: { id: string; title: string; project: string; updated_at: string; n: number }[] }>("/api/agent/chats") });
  if (!data) return <div className="pop-item"><Spinner /> Loading…</div>;
  if (!data.chats.length) return <div className="pop-item mute">No conversations yet.</div>;
  return (
    <>
      {data.chats.map((c) => (
        <div key={c.id} className={`pop-item${c.id === current ? " on" : ""}`} style={{ paddingRight: 4 }}>
          <button className="grow" style={{ all: "unset", cursor: "pointer", minWidth: 0 }} onClick={() => onOpen(c.id)}>
            <div className="ellipsis">{c.title}</div>
            <small>{chatWhere(c.project)} · {fmtWhen(c.updated_at)} · {Math.floor(c.n / 2)} questions</small>
          </button>
          <button className="btn ghost icon sm" onClick={() => onDelete(c.id)} title="Delete" aria-label="Delete"><Trash2 size={13} /></button>
        </div>
      ))}
    </>
  );
}

/** "/check AHU-2" in the person's bubble: the command in the accent, its words after it. */
function CommandText({ text }: { text: string }) {
  const p = parseSlash(text);
  if (!p) return <>{text}</>;
  return <><span className="slash-cmd">/{p.name || "help"}</span>{p.args ? ` ${p.args}` : ""}</>;
}

/** Above a command's answer: which command (and version) ran, and on what. */
function CommandHead({ c }: { c: CommandRun }) {
  const on = c.target ? ` · on ${c.target}${c.via === "focus" || c.via === "selection" ? " (selected)" : ""}` : "";
  return <div className="cmd-head"><span className="slash-cmd">/{c.name}</span>{c.version ? <span className="mute"> v{c.version}</span> : null}<span className="mute">{on}</span></div>;
}

/** The buttons under a command's question ("Which item?"): each runs the command again with its words. */
function Choices({ cmd, choices, disabled, onRun }: { cmd: CommandRun; choices: CommandChoice[]; disabled: boolean; onRun: (q: string) => void }) {
  return (
    <div className="cmd-choices">
      {choices.map((ch) => {
        const q = `/${ch.command ?? cmd.name}${ch.args ? ` ${ch.args}` : ""}`;
        return <button key={q} className="btn sm" disabled={disabled} onClick={() => onRun(q)} title={q}>{ch.label}</button>;
      })}
    </div>
  );
}
