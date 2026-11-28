// The agent dock: always there on the right, on every page. Text streams in as the agent works; each tool step shows
// in plain words; every fact it states carries a citation you can click. Voice joins in D4.
import { memo, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useNavigate } from "react-router";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { ArrowUp, Bot, Check, ChevronRight, History, SquarePen, Square, Trash2, X, CircleAlert } from "lucide-react";
import { get, send, stream } from "../api/client";
import type { Turn } from "../api/types";
import { prefs, useApp } from "../state";
import { Popover, Spinner, fmtWhen } from "../ui";
import "./dock.css";

type Status = { ready: boolean; line: string; why: string; models: { key: string; label: string; note: string }[]; routes?: { key: string; label: string }[] };

const CITE = /\[\[([^\]]+)\]\](?:\s*\*(verified|agreed|stated|accepted|likely|unsure)\*)?/g;
const TRUST: Record<string, string> = { verified: "good", agreed: "good", stated: "violet", accepted: "accent", likely: "accent", unsure: "warn" };

function citeLabel(id: string) {
  const bare = id.replace(/^(eq|pt|loc|ctl|net|src|seq|issue|check|rel|m|skill):/, "");
  const last = bare.split("/").pop() ?? bare;
  return last.length > 42 ? last.slice(0, 40) + "…" : last;
}

/** [[id]] *trust* → a link the Markdown renderer turns into a citation chip. */
function withCites(text: string) {
  return text.replace(CITE, (_, id: string, trust?: string) => `[${citeLabel(id)}](#cite:${encodeURIComponent(id)}${trust ? `:${trust}` : ""})`);
}

const Answer = memo(function Answer({ text, project, bad }: { text: string; project: string | null; bad?: string[] }) {
  const nav = useNavigate();
  const md = useMemo(() => withCites(text), [text]);
  return (
    <div className="md">
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        urlTransform={(u) => u}
        components={{
          a: ({ href, children }) => {
            if (href?.startsWith("#cite:")) {
              const [, enc, trust] = href.match(/^#cite:([^:]+)(?::(\w+))?$/) ?? [];
              const id = decodeURIComponent(enc ?? "");
              const isNode = /^(eq|pt|loc|ctl|net):/.test(id);
              const struck = bad?.includes(id);
              return (
                <button
                  className={`cite ${TRUST[trust ?? ""] ?? ""}${struck ? " struck" : ""}`}
                  title={`${id}${trust ? ` · ${trust}` : ""}${struck ? " · not in any tool result" : ""}`}
                  onClick={() => isNode && project && nav(`/p/${project}/tree?node=${encodeURIComponent(id)}`)}
                >
                  {children}
                  {trust && <i>{trust}</i>}
                </button>
              );
            }
            return <a href={href} target="_blank" rel="noreferrer">{children}</a>;
          },
        }}
      >
        {md}
      </ReactMarkdown>
    </div>
  );
});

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

function suggestions(focus: { kind: string; label: string } | null | undefined, project: string | null): [string, string][] {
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
  const { dockOpen, setDockOpen, screen, onAsk, toast } = useApp();
  const qc = useQueryClient();
  const { data: status } = useQuery({ queryKey: ["agent-status"], queryFn: () => get<Status>("/api/agent/status"), staleTime: 5 * 60_000, enabled: dockOpen });
  const [chatId, setChatId] = useState<string | null>(() => prefs.get("pm.chat", "") || null);
  const [log, setLog] = useState<Turn[]>([]);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [model, setModel] = useState(() => prefs.get("pm.model", "auto"));
  const [route, setRoute] = useState(() => prefs.get("pm.route", "auto"));
  const abort = useRef<AbortController | null>(null);
  const scroller = useRef<HTMLDivElement>(null);
  const input = useRef<HTMLTextAreaElement>(null);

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
  }, [dockOpen]);

  const chips = useMemo(() => {
    const out: { kind: string; label: string }[] = [];
    if (screen.project) out.push({ kind: "project", label: screen.project.split("/")[0] });
    if (screen.title) out.push({ kind: "page", label: screen.title });
    for (const r of [screen.setup_step, screen.document, screen.floor, screen.focus, ...(screen.selection ?? [])]) if (r) out.push({ kind: r.kind, label: r.label });
    return out;
  }, [screen]);

  const ask = useCallback(async (q: string) => {
    q = q.trim();
    if (!q || busy) return;
    setText("");
    setBusy(true);
    const live: Turn = { role: "assistant", text: "", steps: [], streaming: true };
    setLog((l) => [...l, { role: "user", text: q, context: chips.map((c) => c.label) }, live]);
    const patch = (f: (t: Turn) => Turn) => setLog((l) => [...l.slice(0, -1), f(l[l.length - 1])]);
    abort.current = new AbortController();
    try {
      const res = await stream<{ chat_id: string; turn: Turn }>("/api/agent/ask", {
        question: q, chat_id: chatId, model, route,
        screen: { ...screen, project: screen.project ?? project },
      }, (ev, d) => {
        if (ev === "chat") { setChatId(d.id); prefs.set("pm.chat", d.id); }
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
      if (res?.turn) patch(() => res.turn);
      qc.invalidateQueries({ queryKey: ["chats"] });
    } catch (e) {
      if ((e as Error).name === "AbortError") patch((t) => ({ ...t, streaming: false, note: "Stopped." }));
      else patch((t) => ({ ...t, streaming: false, error: (e as Error).message }));
    } finally {
      setBusy(false);
      abort.current = null;
    }
  }, [busy, chatId, chips, model, project, qc, route, screen]);

  useEffect(() => {
    onAsk.current = (q) => ask(q);
  }, [ask, onAsk]);

  const fresh = () => {
    abort.current?.abort();
    setLog([]);
    setChatId(null);
    prefs.set("pm.chat", "");
    input.current?.focus();
  };

  if (!dockOpen) {
    return (
      <button className="dock-fab" onClick={() => setDockOpen(true)} title="Agent (⌘J)" aria-label="Open the agent">
        <Bot size={20} />
      </button>
    );
  }
  const sugg = suggestions(screen.focus, screen.project ?? project);
  return (
    <aside className="dock" aria-label="Agent">
      <div className="dock-head">
        <div className={`dock-avatar${status?.ready ? " on" : ""}${busy ? " busy" : ""}`}><Bot size={16} /></div>
        <div className="grow">
          <div className="dock-title">Agent</div>
          <div className="dock-sub ellipsis" title={status?.why}>{status ? status.line : "…"}</div>
        </div>
        <button className="btn ghost icon sm" onClick={fresh} title="New conversation"><SquarePen size={15} /></button>
        <History_ current={chatId} onOpen={async (id) => {
          const c = await get<{ log: Turn[] }>(`/api/agent/chats/${id}`);
          setLog(c.log);
          setChatId(id);
          prefs.set("pm.chat", id);
        }} onDeleted={(id) => { if (id === chatId) fresh(); toast("Conversation deleted"); }} />
        <button className="btn ghost icon sm" onClick={() => setDockOpen(false)} title="Hide (⌘J)"><X size={15} /></button>
      </div>

      <div className="dock-body" ref={scroller}>
        {!log.length && (
          <div className="dock-welcome fade-in">
            <h3>{screen.project || project ? "Ask about this building" : "Ask about the app or your projects"}</h3>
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
        {log.map((t, i) => t.role === "user" ? (
          <div key={i} className="turn user">
            <div className="bubble">{t.text}</div>
            {t.context && t.context.length > 0 && <div className="about">About {t.context.join(" › ")}</div>}
          </div>
        ) : (
          <div key={i} className="turn agent">
            <Steps steps={t.steps ?? []} live={!!t.streaming && !t.text} />
            {t.text ? <Answer text={t.text + (t.streaming ? " ▍" : "")} project={screen.project ?? project} bad={t.bad_cites} /> : t.streaming && !(t.steps ?? []).length ? <div className="thinking"><Spinner size={14} /> Thinking…</div> : null}
            {t.note && <div className="meta">{t.note}</div>}
            {t.error && <div className="note bad small"><CircleAlert size={14} /> {t.error}</div>}
            {!t.streaming && (t.model_label || t.cost != null) && (
              <div className="meta">{[t.model_label, t.cost != null ? `$${t.cost.toFixed(4)}` : null, t.seconds ? `${t.seconds.toFixed(1)} s` : null].filter(Boolean).join(" · ")}</div>
            )}
          </div>
        ))}
      </div>

      <div className="dock-compose">
        {chips.length > 0 && (
          <div className="dock-chips" title="What the agent is told you are looking at">
            {chips.map((c, i) => <span key={i} className={`dchip k-${c.kind}`}>{c.label}</span>)}
          </div>
        )}
        <div className="composer">
          <textarea
            ref={input}
            rows={1}
            value={text}
            placeholder={screen.focus ? `Ask about ${screen.focus.label}…` : screen.project || project ? "Ask about this building…" : "Ask about the app or your projects…"}
            onChange={(e) => { setText(e.target.value); e.target.style.height = "auto"; e.target.style.height = Math.min(160, e.target.scrollHeight) + "px"; }}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); ask(text); }
              if (e.key === "Escape") (e.target as HTMLTextAreaElement).blur();
            }}
          />
          {busy ? (
            <button className="send stop" onClick={() => abort.current?.abort()} title="Stop"><Square size={12} fill="currentColor" /></button>
          ) : (
            <button className="send" onClick={() => ask(text)} disabled={!text.trim()} title="Send (Enter)"><ArrowUp size={16} /></button>
          )}
        </div>
        <div className="row xs mute" style={{ gap: 6 }}>
          <select className="pick" value={route} onChange={(e) => { setRoute(e.target.value); prefs.set("pm.route", e.target.value); }} title="How hard the agent thinks">
            {(status?.routes ?? [{ key: "auto", label: "Auto-route" }]).map((r) => <option key={r.key} value={r.key}>{r.label}</option>)}
          </select>
          <select className="pick" value={model} onChange={(e) => { setModel(e.target.value); prefs.set("pm.model", e.target.value); }} title="Which model answers">
            {(status?.models ?? [{ key: "auto", label: "Auto", note: "" }]).map((m) => <option key={m.key} value={m.key}>{m.label}{m.note ? ` · ${m.note}` : ""}</option>)}
          </select>
          <span className="grow" />
          <span>Enter to send · Shift+Enter new line</span>
        </div>
      </div>
    </aside>
  );
}

function History_({ current, onOpen, onDeleted }: { current: string | null; onOpen: (id: string) => void; onDeleted: (id: string) => void }) {
  const qc = useQueryClient();
  return (
    <Popover align="right" width={320} trigger={(_, toggle) => (
      <button className="btn ghost icon sm" onClick={toggle} title="Earlier conversations"><History size={15} /></button>
    )}>
      {(close) => <HistoryList current={current} onOpen={(id) => { onOpen(id); close(); }} onDelete={async (id) => {
        await send("DELETE", `/api/agent/chats/${id}`);
        qc.invalidateQueries({ queryKey: ["chats"] });
        onDeleted(id);
      }} />}
    </Popover>
  );
}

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
            <small>{c.project ? c.project.split("/")[0] : "no project"} · {fmtWhen(c.updated_at)} · {Math.floor(c.n / 2)} questions</small>
          </button>
          <button className="btn ghost icon sm" onClick={() => onDelete(c.id)} title="Delete"><Trash2 size={13} /></button>
        </div>
      ))}
    </>
  );
}
