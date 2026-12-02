// Memory, for every project (plan-delivery §6.4, D5): Rules, Remembered, Skills, Commands, Pending, Activity, and the
// person's own journal. Tribal knowledge stays on its own pages; memory learns from it (Project › Memory › Read the notes).
import { useEffect, useMemo, useState } from "react";
import { Link, useParams, useSearchParams } from "react-router";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Search } from "lucide-react";
import { get, send } from "../api/client";
import { useApp, usePublishScreen } from "../state";
import { Empty, ErrorNote, Loading, codeWords, fmtWhen } from "../ui";
import { memoryKeys, useConsent, type Ask, type Episode, type MemItem } from "./api";
import { useSetRecording } from "./Consent";
import { ScopeGroups, WhyBox, scopeLabel } from "./Entry";
import { AskLine } from "./SaveAsRule";
import { Commands, PendingCommandEdits } from "./Commands";
import "./memory.css";
import { Page } from "../shell/PageLayout";

const TABS = [
  ["rules", "Rules"],
  ["remembered", "Remembered"],
  ["skills", "Skills"],
  ["commands", "Commands"],
  ["pending", "Pending"],
  ["activity", "Activity"],
  ["journal", "Your journal"],
] as const;
type Tab = (typeof TABS)[number][0];

type Items = { items: MemItem[]; why: string; how: string };

export function useItems(project?: string) {
  return useQuery({
    queryKey: ["memory-items", project ?? ""],
    queryFn: () => get<Items>(`/api/memory/items${project ? `?project=${encodeURIComponent(project)}` : ""}`),
  });
}

export function usePending(project?: string) {
  return useQuery({
    queryKey: ["memory-pending", project ?? ""],
    queryFn: () => get<{ pending: Ask[] }>(`/api/memory/pending${project ? `?project=${encodeURIComponent(project)}` : ""}`),
  });
}

export function MemoryPage() {
  const [sp, setSp] = useSearchParams();
  const { eid } = useParams();
  const item = sp.get("item");
  const { data, error, isLoading } = useItems();
  const pending = usePending();
  const cmdPending = useQuery({ queryKey: ["commands-pending"], queryFn: () => get<{ pending: unknown[] }>("/api/commands/pending") });
  const fromItem = item && data ? (data.items.find((i) => i.id === item)?.lane === "rule" ? "rules" : "remembered") : null;
  const tab = (eid ? "journal" : (sp.get("tab") as Tab) || fromItem || "rules") as Tab;
  usePublishScreen({ page: "memory", title: "Memory" });
  useEffect(() => {
    if (item) setTimeout(() => document.getElementById(`mem-${item}`)?.scrollIntoView({ block: "center" }), 200);
  }, [item, data]);
  const count = (lane: string) => data?.items.filter((i) => i.lane === lane).length ?? 0;
  const counts: Partial<Record<Tab, number>> = { rules: count("rule"), remembered: count("remembered"), pending: (pending.data?.pending.length ?? 0) + (cmdPending.data?.pending.length ?? 0) };

  return (
    <Page intro={<>What the app learned from people's work and from tribal knowledge, for every project.</>}>
      <WhyBox why={data?.why} how={data?.how} />
      <nav className="tabs" style={{ padding: 0, marginBottom: 16 }}>
        {TABS.map(([k, label]) => (
          <button key={k} className={`tab${tab === k ? " active" : ""}`} onClick={() => setSp({ tab: k })} style={{ background: "none", border: 0, cursor: "pointer" }}>
            {label}
            {counts[k] ? <span className="count">{counts[k]}</span> : null}
          </button>
        ))}
      </nav>
      {error && <ErrorNote error={error} />}
      {isLoading && <Loading what="Reading memory" />}
      {data && tab === "rules" && (
        <>
          <p className="small mute" style={{ marginTop: 0 }}>Rules change how documents are read and deliverables are built. Each was saved by a person's click, for the scope they chose; a rule for everywhere was checked on the dev sets first.</p>
          <ScopeGroups items={data.items.filter((i) => i.lane === "rule")} open={item} empty="No rule saved yet. Fix the same thing twice in Review or the setup and you will be asked." />
        </>
      )}
      {data && tab === "remembered" && (
        <>
          <p className="small mute" style={{ marginTop: 0 }}>Facts, preferences, principles and warnings. They do not change deliverables; the agent reads them.</p>
          <Teach />
          <ScopeGroups items={data.items.filter((i) => i.lane === "remembered")} open={item} />
        </>
      )}
      {tab === "skills" && <Skills />}
      {tab === "commands" && <Commands />}
      {tab === "pending" && <Pending />}
      {tab === "activity" && <Activity />}
      {tab === "journal" && <Journal highlight={eid} />}
    </Page>
  );
}

function Teach({ project, scopes }: { project?: string; scopes?: string[] }) {
  const qc = useQueryClient();
  const { toast } = useApp();
  const options = scopes ?? ["global"];
  const [scope, setScope] = useState(options[options.length - 1]);
  const [kind, setKind] = useState("fact");
  const [text, setText] = useState("");
  const teach = useMutation({
    mutationFn: () => send("POST", "/api/memory/remember", { scope, text, kind, project: project ?? "" }),
    onSuccess: () => {
      setText("");
      toast("Remembered.");
      memoryKeys.forEach((k) => qc.invalidateQueries({ queryKey: [k] }));
    },
    onError: (e) => toast(`Not saved: ${(e as Error).message}`),
  });
  return (
    <form className="row wrap card pad" style={{ gap: 8, marginBottom: 16 }} onSubmit={(e) => { e.preventDefault(); text.trim() && teach.mutate(); }}>
      <b className="small">Teach</b>
      <input className="input grow" style={{ minWidth: 260 }} placeholder="Remember that…" value={text} onChange={(e) => setText(e.target.value)} />
      <select className="input" aria-label="Kind" style={{ width: "auto" }} value={kind} onChange={(e) => setKind(e.target.value)}>
        {["fact", "preference", "principle", "warning"].map((k) => <option key={k}>{k}</option>)}
      </select>
      <select className="input" aria-label="Where it applies" style={{ width: "auto" }} value={scope} onChange={(e) => setScope(e.target.value)}>
        {options.map((s) => <option key={s} value={s}>{scopeLabel(s)}</option>)}
      </select>
      <button className="btn primary sm" disabled={!text.trim() || teach.isPending}>Remember</button>
    </form>
  );
}
export { Teach };

type Skill = { name: string; description: string; scope: string; version: number; status: string; method: string; approved_by: string; rules: string[]; references: string[] };

function Skills() {
  const { data, error } = useQuery({ queryKey: ["memory", "skills"], queryFn: () => get<{ skills: Skill[] }>("/api/memory/skills") });
  const [open, setOpen] = useState<string | null>(null);
  const body = useQuery({ queryKey: ["memory", "skill", open], queryFn: () => get<{ body: string; rules: Record<string, string> }>(`/api/memory/skills/${open}`), enabled: !!open });
  if (error) return <ErrorNote error={error} />;
  if (!data) return <Loading />;
  return (
    <>
      <p className="small mute" style={{ marginTop: 0 }}>Procedures written as skills: when to use them, the steps, the pitfalls. The rules people save land in the learned-conventions skill of their scope.</p>
      {data.skills.map((s) => (
        <div key={s.name} className={`mem-entry${open === s.name ? " open" : ""}`}>
          <button className="mem-entry-row" onClick={() => setOpen(open === s.name ? null : s.name)}>
            <div className="grow">
              <b title={s.name}>{codeWords(s.name)}</b> <span className="mute small">v{s.version}</span>
              <div className="small text2">{s.description}</div>
              <div className="mem-meta"><span>{scopeLabel(s.scope)}</span><span>{s.method}{s.approved_by ? ` · approved by ${s.approved_by}` : ""}</span>{s.rules.length > 0 && <span>{s.rules.join(", ")}</span>}</div>
            </div>
            {s.status !== "active" && <span className="badge">{s.status}</span>}
          </button>
          {open === s.name && (
            <div className="mem-entry-body">
              {body.data ? <pre className="small" style={{ whiteSpace: "pre-wrap", margin: 0 }}>{body.data.body}</pre> : <Loading />}
            </div>
          )}
        </div>
      ))}
    </>
  );
}

export function Pending({ project }: { project?: string }) {
  const { data, error } = usePending(project);
  if (error) return <ErrorNote error={error} />;
  if (!data) return <Loading />;
  // On the Memory page, edits to slash commands wait here too (above the rules); a project's page shows rules only.
  const rules = data.pending.length ? (
    <div className="col" style={{ gap: 8 }}>
      {data.pending.map((a) => (
        <div key={a.id}>
          <AskLine ask={a} detail />
          <div className="xs mute" style={{ margin: "3px 0 0 26px" }}>
            From {a.project} · {a.evidence.length} {a.evidence.length === 1 ? "example" : "examples"}
            {a.checks?.would_change != null && <> · would change {a.checks.would_change} other {a.checks.would_change === 1 ? "point" : "points"} now</>}
          </div>
        </div>
      ))}
    </div>
  ) : <Empty title="Nothing waits">When the same fix or edit is made twice, it waits here until someone says where to save it, or no.</Empty>;
  return project ? rules : <><PendingCommandEdits />{rules}</>;
}

type Act = { at: string; what: string; id: string; scope: string; project: string; by: string; text: string };

export function Activity({ project }: { project?: string }) {
  const { data, error } = useQuery({
    queryKey: ["memory-activity", project ?? ""],
    queryFn: () => get<{ activity: Act[] }>(`/api/memory/activity${project ? `?project=${encodeURIComponent(project)}` : ""}`),
  });
  if (error) return <ErrorNote error={error} />;
  if (!data) return <Loading />;
  if (!data.activity.length) return <Empty title="Nothing learned yet">Rules saved or refused, entries remembered, edited, paused and forgotten show here.</Empty>;
  const tone: Record<string, string> = { saved: "good", refused: "bad", forgot: "bad", paused: "warn", remember: "accent", edited: "", resumed: "good" };
  return (
    <div>
      {data.activity.map((a, i) => (
        <div key={i} className="jrow">
          <span className="xs mute">{fmtWhen(a.at)}</span>
          <div className="small">
            <span className={`badge ${tone[a.what] ?? ""}`} style={{ marginRight: 6 }}>{a.what}</span>
            {a.text}
            <div className="xs mute">{a.by}{a.scope ? ` · ${scopeLabel(a.scope)}` : ""}{a.project ? ` · ${a.project}` : ""}</div>
          </div>
          {a.id && <Link className="link xs mono" to={`/memory?item=${encodeURIComponent(a.id)}`}>{a.id}</Link>}
        </div>
      ))}
    </div>
  );
}

function Journal({ highlight }: { highlight?: string }) {
  const qc = useQueryClient();
  const { toast } = useApp();
  const consent = useConsent();
  const setRec = useSetRecording();
  const [q, setQ] = useState("");
  const [kind, setKind] = useState("");
  const list = useQuery({
    queryKey: ["memory-journal", q, kind],
    queryFn: () => get<{ episodes: Episode[]; recording: boolean }>(`/api/memory/journal?q=${encodeURIComponent(q)}&kind=${kind}`),
  });
  const one = useQuery({
    queryKey: ["memory-journal", "one", highlight],
    queryFn: () => get<Episode>(`/api/memory/journal/${encodeURIComponent(highlight!)}`),
    enabled: !!highlight,
    retry: false,
  });
  const forget = useMutation({
    mutationFn: (body: { ids?: string[]; all?: boolean }) => send<{ deleted: number }>("POST", "/api/memory/journal/forget", body),
    onSuccess: (r) => { toast(`Deleted ${r.deleted} ${r.deleted === 1 ? "entry" : "entries"}.`); qc.invalidateQueries({ queryKey: ["memory-journal"] }); qc.invalidateQueries({ queryKey: ["consent"] }); },
  });
  const kinds = useMemo(() => Object.keys(consent.data?.journal.by_kind ?? {}), [consent.data]);
  const c = consent.data;
  return (
    <>
      <div className="card pad row wrap" style={{ gap: 12, marginBottom: 14 }}>
        <div className="grow small">
          <b>{c?.recording ? "Recording is on" : c?.asked ? "Recording is off" : "You have not been asked yet"}</b>
          <div className="text2">Your journal: every review decision, setup answer, question to the agent and rule you saved, once you agreed. Only you see it in full; a rule's evidence shows what was done, not your whole journal.</div>
        </div>
        <label className="row small" style={{ gap: 6 }}>
          <input type="checkbox" checked={!!c?.recording} disabled={setRec.isPending} onChange={(e) => setRec.mutate(e.target.checked)} />
          Record my work
        </label>
        <button className="btn danger sm" disabled={!c?.journal.total || forget.isPending}
          onClick={() => window.confirm(`Delete all ${c?.journal.total} entries of your journal? This cannot be undone.`) && forget.mutate({ all: true })}>
          Delete all ({c?.journal.total ?? 0})
        </button>
      </div>
      {highlight && one.data && (
        <div className="note accent small" style={{ marginBottom: 12, display: "block" }}>
          <b>{one.data.summary}</b>
          <div className="xs mute">{one.data.kind} · {one.data.action} · {one.data.project} · {one.data.person} · {fmtWhen(one.data.created_at)}</div>
          {one.data.own && one.data.detail && <pre className="xs" style={{ whiteSpace: "pre-wrap", margin: "6px 0 0" }}>{JSON.stringify(one.data.detail, null, 2).slice(0, 3000)}</pre>}
        </div>
      )}
      {highlight && one.error && <div className="note small" style={{ marginBottom: 12 }}>That episode is not in your journal (it may have been deleted by its author).</div>}
      <div className="row wrap" style={{ gap: 8, marginBottom: 8 }}>
        <div className="input-icon" style={{ width: 280 }}>
          <Search size={14} />
          <input className="input" placeholder="Search your journal" value={q} onChange={(e) => setQ(e.target.value)} />
        </div>
        <div className="seg">
          <button className={kind === "" ? "on" : ""} onClick={() => setKind("")}>All</button>
          {kinds.map((k) => <button key={k} className={kind === k ? "on" : ""} onClick={() => setKind(k)}>{k.replace("_", " ")}</button>)}
        </div>
      </div>
      {list.error && <ErrorNote error={list.error} />}
      {list.data && !list.data.episodes.length && <Empty title="Nothing in your journal">{c?.recording ? "Your next review decision or setup answer will show here." : "Switch recording on to keep a journal."}</Empty>}
      {list.data?.episodes.map((e) => (
        <div key={e.id} className={`jrow${e.id === highlight ? " hl" : ""}`}>
          <span className="xs mute">{fmtWhen(e.created_at)}</span>
          <div className="small">
            {e.summary}
            <div className="xs mute">{e.kind.replace("_", " ")}{e.action ? ` · ${e.action}` : ""}{e.project ? ` · ${e.project}` : ""}</div>
          </div>
          <button className="btn ghost icon sm" title="Delete this entry" aria-label="Delete this entry" onClick={() => forget.mutate({ ids: [e.id] })}>×</button>
        </div>
      ))}
    </>
  );
}
