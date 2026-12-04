// The admin page (PM_AUTH=firebase, the admin only): who can sign in, and the access log. The server decides who is
// admin and refuses everyone else (src/projectmodel/api/admin.py); this page only shows what it allows.
import { useMemo, useState, type FormEvent } from "react";
import { useSearchParams } from "react-router";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Search, UserPlus } from "lucide-react";
import { get, send } from "../../api/client";
import { useApp, usePublishScreen } from "../../state";
import { ErrorNote, Loading, Spinner, fmtWhen, plural } from "../../ui";
import { Page } from "../../shell/PageLayout";
import { useMe } from "../../auth/ShellParts";
import { LinkNote, type Sent } from "./LinkNote";
import { Requests, useRequests } from "./Requests";
import { Offers, useOffers } from "./Offers";

type Person = {
  uid: string; email: string; name: string; role: "admin" | "user"; status: "active" | "invited" | "disabled";
  invitedBy: string | null; createdAt: string | null; lastSignIn: string | null;
};
type LogRow = {
  id: string; uid: string; email: string; username: string; action: string; pagePath: string | null;
  targetEmail: string | null; userAgent: string; timestamp: string;
};

const ACTION_WORDS: Record<string, string> = {
  login: "Signed in", page_view: "Opened a page", user_invited: "Invited", user_disabled: "Disabled",
  user_enabled: "Enabled", user_removed: "Removed", password_link_created: "Made a password link",
  password_set: "Set their password", access_requested: "Asked for access", access_question: "Asked them a question",
  access_declined: "Declined a request", access_reopened: "Reopened a request",
};
const STATUS_BADGE: Record<Person["status"], string> = { active: "good", invited: "warn", disabled: "bad" };

function browser(ua: string) {
  const m = ua.match(/(Edg|Chrome|Firefox|Safari)\/[\d.]+/);
  const os = /Mac OS X/.test(ua) ? "Mac" : /Windows/.test(ua) ? "Windows" : /iPhone|iPad/.test(ua) ? "iOS" : /Android/.test(ua) ? "Android" : /Linux/.test(ua) ? "Linux" : "";
  const name = m ? ({ Edg: "Edge" } as Record<string, string>)[m[1]] ?? m[1] : ua ? "Other" : "";
  return [name, os].filter(Boolean).join(" on ");
}

function when(iso: string | null) {
  if (!iso) return "";
  const d = new Date(iso);
  return `${d.toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" })} ${d.toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit" })}`;
}

function Invite({ onSent }: { onSent: (email: string, s: Sent) => void }) {
  const qc = useQueryClient();
  const [email, setEmail] = useState("");
  const [name, setName] = useState("");
  const go = useMutation({
    mutationFn: () => send<Sent & { user: Person }>("POST", "/api/admin/users", { email, name }),
    onSuccess: (r) => {
      onSent(r.user.email, r);
      setEmail("");
      setName("");
      qc.invalidateQueries({ queryKey: ["admin"] });
    },
  });
  const submit = (e: FormEvent) => { e.preventDefault(); go.mutate(); };
  return (
    <form className="card pad" onSubmit={submit} style={{ display: "grid", gap: 10 }}>
      <div className="card-head" style={{ padding: 0, border: 0 }}><h3 className="grow">Invite someone</h3></div>
      <div className="row" style={{ gap: 10, flexWrap: "wrap", alignItems: "flex-end" }}>
        <label className="field grow" style={{ minWidth: 240 }}>
          Work email
          <input className="input" type="email" required value={email} onChange={(e) => setEmail(e.target.value)} placeholder="name@honeywell.com" />
        </label>
        <label className="field grow" style={{ minWidth: 200 }}>
          Name as shown
          <input className="input" value={name} onChange={(e) => setName(e.target.value)} placeholder="Last, First (optional)" />
        </label>
        <button className="btn primary" type="submit" disabled={go.isPending || !email}>
          {go.isPending ? <Spinner size={14} /> : <UserPlus size={15} />} Invite
        </button>
      </div>
      <div className="xs mute">Only @honeywell.com and @buildings.honeywell.com addresses. You get a link to send them; with it they set their own password.</div>
      {go.error && <ErrorNote error={go.error} />}
    </form>
  );
}

function PersonRow({ p, me, onSent }: { p: Person; me: string; onSent: (email: string, s: Sent) => void }) {
  const qc = useQueryClient();
  const { toast } = useApp();
  const [removing, setRemoving] = useState(false);
  const [typed, setTyped] = useState("");
  const done = (msg: string) => { toast(msg); qc.invalidateQueries({ queryKey: ["admin"] }); };
  const act = useMutation({
    mutationFn: (what: "disable" | "enable" | "link" | "remove") => what === "remove"
      ? send("DELETE", `/api/admin/users/${encodeURIComponent(p.uid)}?confirm=${encodeURIComponent(typed)}`)
      : send<Sent>("POST", `/api/admin/users/${encodeURIComponent(p.uid)}/${what}`),
    onSuccess: (r, what) => {
      if (what === "link") onSent(p.email, r as Sent);
      done({ disable: `${p.email} is disabled and signed out`, enable: `${p.email} can sign in again`, link: `A new password link for ${p.email}, above the table`, remove: `${p.email} is removed` }[what]);
      if (what === "remove") setRemoving(false);
    },
  });
  const self = p.email === me;
  return (
    <>
      <tr>
        <td>{p.name}{self && <span className="xs mute"> (you)</span>}</td>
        <td>{p.email}</td>
        <td><span className={`badge${p.role === "admin" ? " accent" : ""}`}>{p.role === "admin" ? "Admin" : "User"}</span></td>
        <td><span className={`badge ${STATUS_BADGE[p.status]}`}>{p.status === "invited" ? "Invited, no password yet" : p.status === "active" ? "Active" : "Disabled"}</span></td>
        <td className="small mute">{p.invitedBy ?? ""}</td>
        <td className="small mute" title={when(p.lastSignIn)}>{p.lastSignIn ? fmtWhen(p.lastSignIn) : "never"}</td>
        <td style={{ textAlign: "right", whiteSpace: "nowrap" }}>
          <div className="row" style={{ gap: 6, justifyContent: "flex-end" }}>
            <button className="btn ghost sm" disabled={act.isPending} onClick={() => act.mutate("link")}>New password link</button>
            {self ? <span className="xs mute">your account</span> : (
              <>
                {p.status === "disabled"
                  ? <button className="btn good sm" disabled={act.isPending} onClick={() => act.mutate("enable")}>Enable</button>
                  : <button className="btn sm" disabled={act.isPending} onClick={() => act.mutate("disable")}>Disable</button>}
                <button className="btn danger sm" disabled={act.isPending} onClick={() => { setRemoving((r) => !r); setTyped(""); }}>Remove</button>
              </>
            )}
          </div>
        </td>
      </tr>
      {removing && (
        <tr>
          <td colSpan={7}>
            <div className="note bad" style={{ alignItems: "center", flexWrap: "wrap" }}>
              <span className="grow">Remove {p.email}? Their account goes; the access log keeps what they did. Type their email to confirm.</span>
              <input className="input" style={{ width: 280 }} value={typed} onChange={(e) => setTyped(e.target.value)} aria-label={`Type ${p.email} to confirm`} placeholder={p.email} />
              <button className="btn danger sm" disabled={typed.trim().toLowerCase() !== p.email || act.isPending} onClick={() => act.mutate("remove")}>Remove for good</button>
              <button className="btn ghost sm" onClick={() => setRemoving(false)}>Keep</button>
            </div>
          </td>
        </tr>
      )}
      {act.error && <tr><td colSpan={7}><ErrorNote error={act.error} /></td></tr>}
    </>
  );
}

function People({ people, me }: { people: Person[]; me: string }) {
  const [sent, setSent] = useState<{ email: string; s: Sent } | null>(null);
  const onSent = (email: string, s: Sent) => setSent({ email, s });
  return (
    <div style={{ display: "grid", gap: 16, alignContent: "start" }}>
      <Invite onSent={onSent} />
      {sent && <LinkNote email={sent.email} sent={sent.s} />}
      <section className="card">
        <div className="card-head"><h3 className="grow">People who can sign in</h3><span className="count">{people.length}</span></div>
        <div style={{ overflowX: "auto" }}>
          <table className="plain">
            <thead><tr><th>Name</th><th>Email</th><th>Role</th><th>Status</th><th>Invited by</th><th>Last sign-in</th><th /></tr></thead>
            <tbody>{people.map((p) => <PersonRow key={p.uid} p={p} me={me} onSent={onSent} />)}</tbody>
          </table>
        </div>
      </section>
    </div>
  );
}

function AccessLog({ people }: { people: Person[] }) {
  const [email, setEmail] = useState("");
  const [action, setAction] = useState("");
  const [since, setSince] = useState("");
  const [until, setUntil] = useState("");
  const [q, setQ] = useState("");
  const params = useMemo(() => new URLSearchParams(Object.entries({ email, action, since, until }).filter(([, v]) => v)).toString(), [email, action, since, until]);
  const logs = useQuery({
    queryKey: ["admin", "logs", params],
    queryFn: () => get<{ logs: LogRow[]; total: number; scanned: number; actions: string[] }>(`/api/admin/logs?${params}`),
    refetchInterval: 30_000,
  });
  const needle = q.trim().toLowerCase();
  const rows = (logs.data?.logs ?? []).filter((r) => !needle || [r.email, r.username, ACTION_WORDS[r.action] ?? r.action, r.pagePath, r.targetEmail, r.userAgent]
    .join(" ").toLowerCase().includes(needle));
  const emails = [...new Set([...people.map((p) => p.email), ...(logs.data?.logs ?? []).map((r) => r.email)])].filter(Boolean).sort();
  const reset = () => { setEmail(""); setAction(""); setSince(""); setUntil(""); setQ(""); };

  return (
    <section className="card">
      <div className="card-head" style={{ flexWrap: "wrap", gap: 8 }}>
        <h3 className="grow">Access log</h3>
        <span className="xs mute">{logs.data ? plural(rows.length, "entry", "entries") : ""}</span>
      </div>
      <div className="row" style={{ gap: 10, flexWrap: "wrap", padding: "12px 16px", alignItems: "flex-end" }}>
        <label className="field">
          Person
          <select className="input" value={email} onChange={(e) => setEmail(e.target.value)}>
            <option value="">Everyone</option>
            {emails.map((e) => <option key={e} value={e}>{e}</option>)}
          </select>
        </label>
        <label className="field">
          Action
          <select className="input" value={action} onChange={(e) => setAction(e.target.value)}>
            <option value="">Every action</option>
            {Object.entries(ACTION_WORDS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>
        </label>
        <label className="field">From<input className="input" type="date" value={since} onChange={(e) => setSince(e.target.value)} /></label>
        <label className="field">To<input className="input" type="date" value={until} onChange={(e) => setUntil(e.target.value)} /></label>
        <label className="field grow" style={{ minWidth: 200 }}>
          Search
          <span className="input-icon">
            <Search size={14} />
            <input className="input" value={q} onChange={(e) => setQ(e.target.value)} placeholder="A page, a person, a browser…" />
          </span>
        </label>
        <button className="btn ghost sm" onClick={reset} disabled={!email && !action && !since && !until && !q}>Clear filters</button>
      </div>
      {logs.error ? <div style={{ padding: 16 }}><ErrorNote error={logs.error} /></div> : logs.isLoading ? <Loading what="Reading the access log" shape="table" /> : (
        <div style={{ overflowX: "auto" }}>
          <table className="plain">
            <thead><tr><th>When</th><th>Person</th><th>Action</th><th>Page or person</th><th>Browser</th></tr></thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.id}>
                  <td className="small" style={{ whiteSpace: "nowrap" }}>{when(r.timestamp)}</td>
                  <td>{r.username}<div className="xs mute">{r.email}</div></td>
                  <td>{ACTION_WORDS[r.action] ?? r.action}</td>
                  <td className="small">{r.targetEmail ?? r.pagePath ?? ""}</td>
                  <td className="small mute" title={r.userAgent}>{browser(r.userAgent)}</td>
                </tr>
              ))}
              {!rows.length && <tr><td colSpan={5} className="mute">Nothing matches these filters.</td></tr>}
            </tbody>
          </table>
        </div>
      )}
      {logs.data && logs.data.scanned >= 5000 && (
        <div className="xs mute" style={{ padding: "8px 16px" }}>Only the newest 5,000 entries in these dates are searched. Narrow the dates to see older ones.</div>
      )}
    </section>
  );
}

type Tab = "people" | "requests" | "offers" | "log";

export function Admin() {
  const [params, setParams] = useSearchParams();
  const asked_tab = params.get("tab");
  const tab: Tab = asked_tab === "requests" || asked_tab === "offers" || asked_tab === "log" ? asked_tab : "people";
  const setTab = (t: Tab) => setParams(t === "people" ? {} : { tab: t }, { replace: true });
  const me = useMe();
  const asked = useRequests(!!me.data?.admin);
  const offered = useOffers(!!me.data?.admin);
  const people = useQuery({ queryKey: ["admin", "users"], queryFn: () => get<{ users: Person[] }>("/api/admin/users"), enabled: !!me.data?.admin });
  usePublishScreen({ page: "admin", title: "Admin", view: { tab, people: people.data?.users.length ?? 0, waiting: asked.data?.waiting ?? 0 } });

  if (me.data && !me.data.admin) {
    return <Page><div className="note">This page is for the admin only.</div></Page>;
  }
  const list = people.data?.users ?? [];
  return (
    <Page
      intro="Who can sign in to Graph Builder, who is asking to, who offered to help, and what they opened."
      subtabs={
        <div className="pl-subrow">
          <div className="seg" role="tablist" aria-label="Admin sections">
            <button role="tab" aria-selected={tab === "people"} className={tab === "people" ? "on" : ""} onClick={() => setTab("people")}>
              People {people.data && <span className="count">{list.length}</span>}
            </button>
            <button role="tab" aria-selected={tab === "requests"} className={tab === "requests" ? "on" : ""} onClick={() => setTab("requests")}>
              Requests {!!asked.data?.waiting && <span className="count">{asked.data.waiting}</span>}
            </button>
            <button role="tab" aria-selected={tab === "offers"} className={tab === "offers" ? "on" : ""} onClick={() => setTab("offers")} title="People with access who offered to help (Come build with us)">
              Build with us {!!offered.data?.counts.New && <span className="count">{offered.data.counts.New}</span>}
            </button>
            <button role="tab" aria-selected={tab === "log"} className={tab === "log" ? "on" : ""} onClick={() => setTab("log")}>Access log</button>
          </div>
        </div>
      }
      style={{ display: "grid", gap: 16, alignContent: "start" }}
    >
      {people.error ? <ErrorNote error={people.error} />
        : people.isLoading || !me.data ? <Loading what="Reading who can sign in" shape="table" />
        : tab === "people" ? <People people={list} me={me.data.email} />
        : tab === "requests" ? <Requests /> : tab === "offers" ? <Offers /> : <AccessLog people={list} />}
    </Page>
  );
}
