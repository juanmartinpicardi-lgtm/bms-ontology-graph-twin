// Feedback, as a page: the two ways to give it, what this person sent and where each point stands, and (for the
// admin) the inbox of everything testers sent. Giving feedback itself starts from the top bar on any page, so it is
// about what the person is looking at; this page is where it is kept and answered.
import { useEffect, useState } from "react";
import { NavLink, useSearchParams } from "react-router";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Inbox as InboxIcon, Paperclip, Trash2 } from "lucide-react";
import { get, send } from "../../api/client";
import { useApp, usePublishScreen } from "../../state";
import { Empty, ErrorNote, Loading, fmtWhen } from "../../ui";
import { Page, SubTabs } from "../../shell/PageLayout";
import { VoiceBars } from "../../shell/AiMark";
import { FileRow, FocusIcon, KindBadge, PickFiles, ScreenCard, mmss } from "../../feedback/parts";
import { HOW_WORDS, STAND_BADGE, STATUSES, standWords, useFeedback, useMyFeedback, whatWords, type FbDoc, type FbSummary, type Stand } from "../../feedback/state";
import "../../feedback/feedback.css";

type Tab = "new" | "mine" | "inbox";
type InboxData = { feedback: FbSummary[]; counts: Record<string, number>; statuses: string[] };

function Give() {
  const fb = useFeedback();
  return (
    <div className="fb-ways">
      <section className="card pad fb-way">
        <span className="fb-way-ic"><FocusIcon size={26} /></span>
        <h3>Feedback mode</h3>
        <p className="mute">About what’s on screen. Use the app as usual and say or type what you see: the agent on the right keeps each note with the screen it was made on. Hold Alt and click anything to point at it.</p>
        <button className="btn primary" onClick={() => void fb.enter()}>{fb.on ? "Feedback mode is on" : "Enter feedback mode"}</button>
      </section>
      <section className="card pad fb-way">
        <span className="fb-way-ic"><VoiceBars size={26} live /></span>
        <h3>Interview mode</h3>
        <p className="mute">What you need from the app, in your own words, by voice or typed. The agent asks a few questions to understand each point and checks it back with you. You get a report to change before it is sent.</p>
        <button className="btn primary" onClick={fb.startInterview}>Start an interview</button>
      </section>
      <section className="card pad fb-way">
        <span className="fb-way-ic q"><Paperclip size={24} /></span>
        <h3>Send a file</h3>
        <p className="mute">Any file: a marked-up PDF, a screenshot, a spreadsheet, a station export. Up to 25 MB each. You add a line about it before it is sent.</p>
        <PickFiles className="btn" label="Choose files to send" onFiles={(f) => void fb.sendFiles(f)}>Choose files</PickFiles>
      </section>
    </div>
  );
}

function Row({ s, on, pick, who }: { s: FbSummary; on: boolean; pick: () => void; who?: boolean }) {
  const fresh = s.status === "sent" && !!s.states.New;
  return (
    <button className={`req-row fb-row${on ? " on" : ""}`} onClick={pick} aria-current={on ? "true" : undefined}>
      <span className="col grow" style={{ gap: 2, minWidth: 0 }}>
        <span className="ellipsis">{who && fresh && <i className="fb-dot" aria-hidden="true" />}{s.title}</span>
        <span className="xs mute ellipsis">{who ? `${s.name} · ` : ""}{HOW_WORDS[s.how]} · {whatWords(s) || "empty"} · {fmtWhen(s.sent_at ?? s.updated_at)}</span>
      </span>
      <span className={`badge ${s.status === "draft" ? "" : fresh ? "accent" : ""}`}>{s.status === "draft" ? "Draft" : standWords(s) || "Sent"}</span>
    </button>
  );
}

function StandPick({ value, onChange, label }: { value: Stand; onChange: (s: Stand) => void; label: string }) {
  return (
    <select className={`fb-kind badge ${STAND_BADGE[value] ?? ""}`} value={value} aria-label={label} onChange={(e) => onChange(e.target.value as Stand)}>
      {STATUSES.map((s) => <option key={s} value={s}>{s}</option>)}
    </select>
  );
}

function Detail({ id, admin, onGone }: { id: string; admin: boolean; onGone: () => void }) {
  const fb = useFeedback();
  const { toast } = useApp();
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["feedback", "one", id], queryFn: () => get<FbDoc>(`/api/feedback/${id}`) });
  const [text, setText] = useState("");
  const d = q.data;
  const put = (out: FbDoc) => { qc.setQueryData(["feedback", "one", id], out); void qc.invalidateQueries({ queryKey: ["feedback", "mine"] }); void qc.invalidateQueries({ queryKey: ["feedback", "inbox"] }); };
  const act = async (f: () => Promise<FbDoc>) => { try { put(await f()); } catch (e) { toast(`That did not go through: ${(e as Error).message}`); } };

  // the admin opening it is the team seeing it
  const unseen = admin && d?.status === "sent" && (d.items.some((i) => i.status === "New") || (!d.items.length && d.files_status === "New"));
  useEffect(() => {
    if (unseen) void act(() => send<FbDoc>("POST", `/api/feedback/${id}/seen`));
  }, [unseen, id]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { setText(admin ? d?.reply?.text ?? "" : ""); }, [id, admin, d?.reply?.text]);

  if (q.isLoading) return <section className="card pad"><Loading what="Opening the feedback" /></section>;
  if (q.error || !d) return <section className="card pad"><ErrorNote error={q.error ?? new Error("not found")} /></section>;
  const draft = d.status === "draft";
  const remove = async () => {
    if (!window.confirm(draft ? "Discard this draft? Its points and files are removed." : "Withdraw this feedback? The product team will no longer see it.")) return;
    try {
      await send("DELETE", `/api/feedback/${id}`);
      void qc.invalidateQueries({ queryKey: ["feedback"] });
      onGone();
      toast(draft ? "The draft was discarded." : "The feedback was withdrawn.");
    } catch (e) {
      toast(`That did not go through: ${(e as Error).message}`);
    }
  };
  return (
    <section className="card fb-detail">
      <div className="card-head req-head">
        <div className="col grow" style={{ gap: 2, minWidth: 0 }}>
          <h3 className="ellipsis">{d.title}</h3>
          <span className="xs mute">{admin ? `${d.name} · ${d.person} · ` : ""}{HOW_WORDS[d.how]}{d.seconds ? ` · ${mmss(d.seconds)}` : ""} · {draft ? `draft, last changed ${fmtWhen(d.updated_at)}` : `sent ${fmtWhen(d.sent_at)}`}</span>
        </div>
        {d.mine && draft && <button className="btn primary sm" onClick={() => void fb.openReport(d.id)}>Open, change and send</button>}
        {d.mine && <button className="btn ghost sm" onClick={() => void remove()}><Trash2 size={14} /> {draft ? "Discard" : "Withdraw"}</button>}
      </div>
      <div className="fb-detail-body">
        {d.summary && <p className="fb-sum">{d.summary}</p>}
        {!!d.items.length && (
          <div className="col" style={{ gap: 8 }}>
            <span className="panel-title">Points <span className="count">{d.items.length}</span></span>
            {d.items.map((it, k) => (
              <div key={it.id} className="fb-note">
                <ScreenCard screen={it.screen} pin={it.pin} n={k + 1} />
                <div className="col" style={{ gap: 4, minWidth: 0 }}>
                  <div className="row" style={{ gap: 6 }}>
                    <KindBadge kind={it.kind} />
                    <span className="xs mute ellipsis grow">{it.place || (it.via === "interview" ? "From the interview" : "")}{it.pin ? ` · ${it.pin.label}` : ""}</span>
                    {!draft && (admin
                      ? <StandPick value={it.status} label={`Where point ${k + 1} stands`} onChange={(s) => void act(() => send<FbDoc>("POST", `/api/feedback/${id}/status`, { status: s, item: it.id }))} />
                      : <span className={`badge ${STAND_BADGE[it.status] ?? ""}`}>{it.status}</span>)}
                  </div>
                  <div>{it.text}</div>
                  {it.why && <div className="small mute">Why: {it.why}</div>}
                </div>
              </div>
            ))}
          </div>
        )}
        {!!d.quotes.length && (
          <div className="col" style={{ gap: 6 }}>
            <span className="panel-title">In {admin && !d.mine ? "their" : "your"} words</span>
            {d.quotes.map((x, i) => <blockquote key={i} className="fb-quote">{x}</blockquote>)}
          </div>
        )}
        {!!d.files.length && (
          <div className="col" style={{ gap: 6 }}>
            <div className="row" style={{ gap: 8 }}>
              <span className="panel-title grow">Files <span className="count">{d.files.length}</span></span>
              {!draft && !d.items.length && (admin
                ? <StandPick value={d.files_status} label="Where these files stand" onChange={(s) => void act(() => send<FbDoc>("POST", `/api/feedback/${id}/status`, { status: s }))} />
                : <span className={`badge ${STAND_BADGE[d.files_status] ?? ""}`}>{d.files_status}</span>)}
            </div>
            {d.files.map((f) => <FileRow key={f.id} f={f} href={`/api/feedback/${id}/files/${f.id}`} />)}
          </div>
        )}
        {!draft && !!d.comments.length && (
          <div className="col" style={{ gap: 6 }}>
            <span className="panel-title">Added later by {admin && !d.mine ? d.name : "you"}</span>
            {d.comments.map((c, i) => <div key={i} className="fb-said"><span>{c.text}</span><span className="xs mute">{fmtWhen(c.at)}</span></div>)}
          </div>
        )}
        {!draft && d.reply && !admin && (
          <div className="note accent"><span><b>{d.reply.by}, product team:</b> {d.reply.text} <span className="xs mute">{fmtWhen(d.reply.at)}</span></span></div>
        )}
        {!draft && (admin || d.mine) && (
          <div className="col" style={{ gap: 6 }}>
            <span className="panel-title">{admin ? `Reply to ${d.name}` : "Add a comment"}</span>
            <textarea className="input" rows={2} value={text} onChange={(e) => setText(e.target.value)} aria-label={admin ? "Your reply" : "Your comment"}
              placeholder={admin ? "They see this with their feedback, in the app. No email is sent." : "Something to add for the product team"} />
            <div className="row" style={{ gap: 8 }}>
              <button className="btn sm" disabled={admin ? text.trim() === (d.reply?.text ?? "") : !text.trim()}
                onClick={() => void act(async () => { const out = await send<FbDoc>("POST", `/api/feedback/${id}/${admin ? "reply" : "comments"}`, { text }); if (!admin) setText(""); toast(admin ? (text.trim() ? "Your reply is with their feedback." : "The reply was removed.") : "Your comment was added."); return out; })}>
                {admin ? (d.reply ? "Change the reply" : "Reply") : "Add the comment"}
              </button>
              {admin && <span className="xs mute">Shown to them under My feedback.</span>}
            </div>
          </div>
        )}
      </div>
    </section>
  );
}

function List({ rows, sel, setSel, admin, empty }: { rows: FbSummary[]; sel: string | null; setSel: (id: string | null) => void; admin: boolean; empty: React.ReactNode }) {
  const at = rows.find((r) => r.id === sel) ?? rows[0];
  if (!rows.length) return <>{empty}</>;
  return (
    <div className="req-inbox">
      <section className="card" style={{ overflow: "hidden" }}>
        {rows.map((r) => <Row key={r.id} s={r} who={admin} on={r.id === at?.id} pick={() => setSel(r.id)} />)}
      </section>
      {at && <Detail key={at.id} id={at.id} admin={admin} onGone={() => setSel(null)} />}
    </div>
  );
}

function Mine({ sel, setSel }: { sel: string | null; setSel: (id: string | null) => void }) {
  const q = useMyFeedback();
  if (q.isLoading) return <Loading what="Loading your feedback" />;
  if (q.error) return <ErrorNote error={q.error} />;
  return <List rows={q.data?.mine ?? []} sel={sel} setSel={setSel} admin={false}
    empty={<Empty icon={<InboxIcon size={22} />} title="Nothing here yet">What you send to the product team is kept here, with where each point stands.</Empty>} />;
}

function TheInbox({ sel, setSel }: { sel: string | null; setSel: (id: string | null) => void }) {
  const q = useQuery({ queryKey: ["feedback", "inbox"], queryFn: () => get<InboxData>("/api/feedback/inbox"), refetchInterval: 60_000 });
  const [only, setOnly] = useState<string>("");
  if (q.isLoading) return <Loading what="Loading the inbox" />;
  if (q.error) return <ErrorNote error={q.error} />;
  const all = q.data?.feedback ?? [];
  const rows = only ? all.filter((r) => r.states[only]) : all;
  return (
    <>
      <div className="row" style={{ gap: 6, flexWrap: "wrap" }}>
        <button className={`chip${only === "" ? " on" : ""}`} aria-pressed={only === ""} onClick={() => setOnly("")}>All <span className="n">{all.length}</span></button>
        {STATUSES.map((s) => (
          <button key={s} className={`chip${only === s ? " on" : ""}`} aria-pressed={only === s} onClick={() => setOnly(only === s ? "" : s)}>{s} <span className="n">{q.data?.counts[s] ?? 0}</span></button>
        ))}
        <span className="grow" />
        <span className="xs mute">The counts are points. Opening a feedback marks its new points as seen.</span>
      </div>
      <List rows={rows} sel={sel} setSel={setSel} admin
        empty={<Empty icon={<InboxIcon size={22} />} title={only ? `No points are ${only.toLowerCase()}` : "No feedback yet"}>{only ? "Pick another filter." : "What testers send shows up here."}</Empty>} />
    </>
  );
}

export function FeedbackPage() {
  const [sp, setSp] = useSearchParams();
  const mine = useMyFeedback();
  const admin = !!mine.data?.admin;
  const want = sp.get("tab") as Tab | null;
  const tab: Tab = want === "mine" || want === "new" || (want === "inbox" && admin) ? want : "new";
  usePublishScreen({ page: "feedback", title: "Feedback", view: { tab } });
  const sel = sp.get("sel");
  const setSel = (id: string | null) => setSp((p) => { const n = new URLSearchParams(p); if (id) n.set("sel", id); else n.delete("sel"); return n; }, { replace: true });
  const tabs: [Tab, string, number | null][] = [["new", "Give feedback", null], ["mine", "My feedback", mine.data?.mine.length ?? null]];
  if (admin) tabs.push(["inbox", "Inbox", mine.data?.new ?? null]);
  return (
    <Page className="fb-page"
      subtabs={<SubTabs label="Feedback pages">{tabs.map(([k, label, n]) => (
        <NavLink key={k} to={`/feedback?tab=${k}`} className={`setup-step${tab === k ? " on" : ""}`} aria-current={tab === k ? "page" : undefined}>
          {label}{!!n && <span className="count">{n}</span>}
        </NavLink>
      ))}</SubTabs>}
      intro={tab === "new" ? "Tell the product team what works and what doesn’t. You see and change everything before it is sent."
        : tab === "mine" ? "What you sent, and where each point stands. Drafts are yours alone until you send them."
        : "Everything testers sent. Set where each point stands; they see it under My feedback."}>
      {tab === "new" && <Give />}
      {tab === "mine" && <Mine sel={sel} setSel={setSel} />}
      {tab === "inbox" && <TheInbox sel={sel} setSel={setSel} />}
    </Page>
  );
}
