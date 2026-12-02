// One memory entry or rule: its words, scope, who or what taught it, the evidence (click through), times used, and
// Edit / Pause / Forget. Shared by the Memory page and the project's Memory section.
import { useState } from "react";
import { Link } from "react-router";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { BookMarked, Brain, ChevronDown, ChevronRight, Pause, Pencil, Play, Trash2 } from "lucide-react";
import { get, send } from "../api/client";
import { useApp } from "../state";
import { ErrorNote, Loading, fmtWhen } from "../ui";
import { memoryKeys, type ItemDetail, type MemItem } from "./api";

export function WhyBox({ why, how }: { why?: string; how?: string }) {
  return (
    <div className="why-box">
      <Brain size={20} style={{ color: "var(--violet)", marginTop: 2 }} />
      <div><b>Why</b>{why ?? "So the same fix is never made twice, and each building costs less than the last."}</div>
      <div><b>How</b>{how ?? "It learns from your edits, asks before saving a rule, and you can see and change everything it knows."}</div>
    </div>
  );
}

const LAYER_LABEL: Record<string, string> = { global: "Everywhere", designer: "Designer", contractor: "Contractor", customer: "Customer", site: "This site", person: "Person" };
export function scopeLabel(scope: string) {
  const [k, name] = scope.split("/");
  return name ? `${LAYER_LABEL[k] ?? k}: ${name}` : LAYER_LABEL[k] ?? k;
}

/** Items grouped by scope, in the order the API sends them (global down to the site). */
export function ScopeGroups({ items, project, open, empty }: { items: MemItem[]; project?: string; open?: string | null; empty?: string }) {
  if (!items.length) return <div className="small mute" style={{ padding: "8px 0" }}>{empty ?? "Nothing here yet."}</div>;
  const groups: [string, MemItem[]][] = [];
  for (const it of items) {
    const g = groups.find(([s]) => s === it.scope);
    if (g) g[1].push(it);
    else groups.push([it.scope, [it]]);
  }
  return (
    <>
      {groups.map(([scope, list]) => (
        <section key={scope} className="mem-scope">
          <div className="mem-scope-head">
            <div className="panel-title">{scopeLabel(scope)}</div>
            <span className="xs mute">{list.length} {list.length === 1 ? "entry" : "entries"}</span>
          </div>
          {list.map((it) => <Entry key={it.id} item={it} project={project} startOpen={open === it.id} />)}
        </section>
      ))}
    </>
  );
}

export function Entry({ item, project, startOpen }: { item: MemItem; project?: string; startOpen?: boolean }) {
  const [open, setOpen] = useState(!!startOpen);
  const Icon = item.lane === "rule" ? BookMarked : Brain;
  return (
    <div className={`mem-entry${item.status === "paused" ? " paused" : ""}${open ? " open" : ""}`} id={`mem-${item.id}`}>
      <button className="mem-entry-row" onClick={() => setOpen((o) => !o)} aria-expanded={open}>
        {open ? <ChevronDown size={14} className="mute" style={{ marginTop: 3 }} /> : <ChevronRight size={14} className="mute" style={{ marginTop: 3 }} />}
        <Icon size={15} style={{ color: item.lane === "rule" ? "var(--violet)" : "var(--accent)", marginTop: 2, flex: "none" }} />
        <div className="grow" style={{ minWidth: 0 }}>
          <div>{item.text}</div>
          <div className="mem-meta">
            <span>{item.lane === "rule" ? "Rule" : "Remembered"} · {item.kind}</span>
            <span>{scopeLabel(item.scope)}</span>
            <span>Taught by {item.taught_by || "–"}</span>
            {item.created && <span>{item.created}</span>}
            <span>Used {item.used.toLocaleString()} {item.used === 1 ? "time" : "times"}</span>
          </div>
        </div>
        <div className="row" style={{ gap: 4, flex: "none" }}>
          {item.taught_here && <span className="badge accent">taught here</span>}
          {item.status === "paused" && <span className="badge warn">paused</span>}
          {item.locked && <span className="badge">locked</span>}
          <span className="mono xs mute">{item.id}</span>
        </div>
      </button>
      {open && <EntryBody item={item} project={project} />}
    </div>
  );
}

function asText(v: unknown) {
  return typeof v === "string" ? v : v == null ? "" : JSON.stringify(v);
}

function EntryBody({ item, project }: { item: MemItem; project?: string }) {
  const qc = useQueryClient();
  const { toast } = useApp();
  const q = project ? `?project=${encodeURIComponent(project)}` : "";
  const { data, error, isLoading } = useQuery({
    queryKey: ["memory-item", item.id, project],
    queryFn: () => get<ItemDetail>(`/api/memory/items/${encodeURIComponent(item.id)}${q}`),
  });
  const [editing, setEditing] = useState(false);
  const [text, setText] = useState(item.text);
  const [fields, setFields] = useState<Record<string, string>>(() => Object.fromEntries(Object.entries(item.fields).map(([k, v]) => [k, asText(v)])));
  const [err, setErr] = useState<string | null>(null);
  const refresh = () => memoryKeys.forEach((k) => qc.invalidateQueries({ queryKey: [k] }));
  const act = useMutation({
    mutationFn: ({ how, body }: { how: "edit" | "pause" | "resume" | "forget"; body?: unknown }) => {
      const base = `/api/memory/items/${encodeURIComponent(item.id)}`;
      const pq = project ? `?project=${encodeURIComponent(project)}` : "";
      if (how === "edit") return send("PATCH", base, { ...(body as object), project: project ?? "" });
      if (how === "forget") return send("DELETE", base + pq);
      return send("POST", `${base}/${how}${pq}`);
    },
    onSuccess: (_, v) => {
      setErr(null);
      setEditing(false);
      toast({ edit: "Saved.", pause: "Paused: not used until you resume it.", resume: "In use again.", forget: "Forgotten." }[v.how]);
      refresh();
    },
    onError: (e) => setErr((e as Error).message),
  });

  const saveEdit = () => {
    if (item.lane === "remembered") return act.mutate({ how: "edit", body: { text } });
    const changes: Record<string, unknown> = {};
    for (const [k, v] of Object.entries(fields)) {
      const was = item.fields[k];
      if (asText(was) === v) continue;
      if (typeof was === "string" || was == null) changes[k] = v;
      else {
        try {
          changes[k] = JSON.parse(v);
        } catch {
          return setErr(`${k}: write it as JSON, like ${asText(was)}`);
        }
      }
    }
    if (!Object.keys(changes).length) return setEditing(false);
    act.mutate({ how: "edit", body: { changes } });
  };

  return (
    <div className="mem-entry-body">
      {error && <ErrorNote error={error} />}
      {isLoading && <Loading what="Reading where it came from" />}
      {data?.proposal && (
        <div className="small text2">
          <b>Why:</b> {data.proposal.why}
          {data.proposal.dev_score && (
            <span className={`badge ${data.proposal.dev_score.ok ? "good" : "bad"}`} style={{ marginLeft: 6 }} title={data.proposal.dev_score.why}>
              dev score {data.proposal.dev_score.ok ? "kept" : "dropped"}
            </span>
          )}
        </div>
      )}
      {data && (
        <section>
          <div className="panel-title" style={{ marginBottom: 6 }}>Evidence</div>
          {data.evidence.length === 0 ? (
            <div className="small mute">{item.method === "human" ? `Written by ${item.author} on this page.` : "No evidence kept."}</div>
          ) : (
            <ul className="small" style={{ margin: 0, paddingLeft: 18 }}>
              {data.evidence.map((e, i) => (
                <li key={i}>
                  {e.link ? <Link className="link" to={e.link}>{e.text}</Link> : e.text}
                  {e.person && <span className="mute"> · {e.person}</span>}
                </li>
              ))}
            </ul>
          )}
        </section>
      )}
      {data && data.history.length > 0 && (
        <section>
          <div className="panel-title" style={{ marginBottom: 6 }}>History</div>
          {data.history.slice(0, 6).map((h) => (
            <div key={h.id} className="xs text2">{fmtWhen(h.created_at)} · {h.person}: {h.summary}</div>
          ))}
        </section>
      )}
      {editing && (
        <div className="col" style={{ gap: 6 }}>
          {item.lane === "remembered" ? (
            <textarea className="input" aria-label="What to remember" rows={3} value={text} onChange={(e) => setText(e.target.value)} style={{ height: "auto", padding: 8 }} />
          ) : (
            item.editable.map((k) => (
              <label key={k} className="col small" style={{ gap: 2 }}>
                <span className="mute">{k.replace("_", " ")}</span>
                <input className="input mono" value={fields[k] ?? ""} onChange={(e) => setFields((f) => ({ ...f, [k]: e.target.value }))} />
              </label>
            ))
          )}
          <div className="xs mute">Checked before it is kept: a class must be in the knowledge model, a scope must stay under its size cap.</div>
        </div>
      )}
      {err && <div className="note bad small">{err}</div>}
      <div className="row wrap" style={{ gap: 6 }}>
        {editing ? (
          <>
            <button className="btn primary sm" disabled={act.isPending} onClick={saveEdit}>Save</button>
            <button className="btn ghost sm" onClick={() => { setEditing(false); setErr(null); }}>Cancel</button>
          </>
        ) : (
          <button className="btn sm" onClick={() => setEditing(true)}><Pencil size={13} /> Edit</button>
        )}
        {item.status === "paused" ? (
          <button className="btn sm" disabled={act.isPending} onClick={() => act.mutate({ how: "resume" })}><Play size={13} /> Resume</button>
        ) : (
          <button className="btn sm" disabled={act.isPending} onClick={() => act.mutate({ how: "pause" })} title="Keep it here but stop using it"><Pause size={13} /> Pause</button>
        )}
        <button className="btn danger sm" disabled={act.isPending}
          onClick={() => window.confirm(`Forget ${item.id}? It goes from the files; git keeps the history.`) && act.mutate({ how: "forget" })}>
          <Trash2 size={13} /> Forget
        </button>
        <span className="grow" />
        <span className="xs mute mono">{item.file}</span>
      </div>
    </div>
  );
}
