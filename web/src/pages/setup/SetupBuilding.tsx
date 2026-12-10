// One building in the guided setup: where it is, then one step per kind of document, then review and finish.
// Each document step: add the files (or the example's), read them (the reader's log streams), answer what it asks.
import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { useNavigate, useParams, useSearchParams } from "react-router";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, ArrowLeft, ArrowRight, Boxes, Building2, Check, CheckCheck, CircleCheck, CircleDot, Download, ExternalLink, Eye, FileText, FileUp, FolderOpen, ListChecks, Maximize2, Minimize2, PanelRightClose, PanelRightOpen, Play, RotateCcw, Search, Settings, Target, Trash2, Undo2, X } from "lucide-react";
import { ApiError, enc, get, send, stream, upload } from "../../api/client";
import type { Building, Fact, SetupStep } from "../../api/types";
import { prefs, useApp, usePublishScreen } from "../../state";
import { SubTabs } from "../../shell/PageLayout";
import { BuildingSwitcher } from "../../shell/BuildingSwitcher";
import { KIND_NAME } from "./kinds";
import { Confidence, ErrorNote, Loading, Method, Popover, Spinner, StatusBadge, ViewerFrame, fmtBytes, fmtWhen, inSentence } from "../../ui";
import { StageList, useStages } from "./Stages";
import { ExampleDoc, SetupDoc } from "./SetupDoc";
import { PagePicker } from "./PagePicker";
import { type Ask, useSaveAsRule } from "../../memory/api";
import { SaveAsRule } from "../../memory/SaveAsRule";
import { UsedRules } from "../../memory/UsedRules";
import "../../memory/memory.css";
import { CostButton, StepCost, useBuildingCost } from "../../costs/Cost";
import { DownloadGraph, KnowledgeStep, SpotReport, Waiting } from "./SetupKnowledge";
import { FinishShow } from "./FinishShow";
import { Page } from "../../shell/PageLayout";

export type Place = { address: string; lat: number; lng: number; provider: string; kind: string; components: Record<string, string> };

const where = (f: Fact) => {
  const s = f.src;
  if (!s) return "";
  return `${s.sheet || s.file || ""}${s.page != null ? ` p${s.page + 1}` : ""}`;
};

export type View = "site" | "twin" | "graph" | "seq" | "review";
type Mode = "side" | "full" | "hidden";
export const SHORT: Record<string, string> = { locate: "Building", plans: "Floor plans", schedules: "Schedules", sequences: "Sequences", submittal: "Submittal", bms: "BMS export", knowledge: "Knowledge", review: "Review" };

export function SetupBuilding() {
  const { slug = "", step } = useParams();
  const [params, setParams] = useSearchParams();
  const nav = useNavigate();
  const qc = useQueryClient();
  const { toast } = useApp();
  const key = ["setup", slug];
  const { data: b, error, isLoading } = useQuery({ queryKey: key, queryFn: () => get<Building>(`/api/setup/${enc(slug)}`) });
  const base = `/api/setup/${enc(slug)}`;
  const set = (x: Building) => qc.setQueryData(key, x);
  const refresh = () => { qc.invalidateQueries({ queryKey: key }); qc.invalidateQueries({ queryKey: ["questions", slug] }); qc.invalidateQueries({ queryKey: ["facts", slug] }); qc.invalidateQueries({ queryKey: ["setup-doc", slug] }); };
  // the selection (a fact) is in the address, so a link can open a unit, a room or a point at its place in the document
  const sel = params.get("sel");
  const setSel = (id: string | null, also?: { view?: View; work?: Work }) => {
    setParams((p) => { const n = new URLSearchParams(p); if (id) n.set("sel", id); else n.delete("sel"); return n; }, { replace: true });
    if (also?.view) setView(also.view);
    if (also?.work) setWork(also.work);
  };
  const [view, setView] = useState<View | null>(null);
  const [work, setWork] = useState<Work | null>(null);
  const [mode, setMode] = useState<Mode>(() => (prefs.get("pm.setup-out", "side") as Mode));
  const putMode = (m: Mode) => { setMode(m); prefs.set("pm.setup-out", m); };
  const [preview, setPreview] = useState<Place | null>(null); // a place picked in step 0, before it is saved

  const current = step ?? (b ? (!b.location ? "locate" : b.steps.find((s) => !s.done)?.id ?? "review") : "locate");
  useEffect(() => setView(null), [current]); // a new step: the side shows what that step builds (F11)
  const stepTitle = current === "locate" ? "The building" : current === "knowledge" ? "What people know" : current === "review" ? "Review and finish" : b?.steps.find((s) => s.id === current)?.title ?? current;
  const { data: all } = useQuery({ queryKey: ["facts", slug, "all", b?.updated], enabled: !!b, queryFn: () => get<{ facts: Fact[] }>(`${base}/facts`) });
  const selFact = useMemo(() => all?.facts.find((f) => f.id === sel) ?? null, [all, sel]);
  // What the agent is told: this building (so it reads this setup, not the project opened before), the step, the
  // selected item ("this device") and the document it was read on, else the step's own document.
  const stepFile = b?.steps.find((s) => s.id === current)?.files[0]?.name;
  usePublishScreen({
    page: "Add_building", title: b ? `Add a building · ${b.name}` : "Add a building", building: b ? slug : null,
    setup_step: { kind: "setup_step", id: current, label: stepTitle },
    selection: selFact ? [{ kind: selFact.kind, id: selFact.id, label: (selFact.data?.tag as string | undefined) ?? (selFact.data?.unit as string | undefined) ?? selFact.label }] : [],
    document: selFact?.src?.file ? { kind: "document", id: selFact.src.file, label: where(selFact) || selFact.src.file } : stepFile ? { kind: "document", id: stepFile, label: stepFile } : null,
    view: { built_so_far: view ?? "follows the step" },
  });

  const reset = useMutation({
    mutationFn: () => send<Building>("POST", `${base}/reset`),
    onSuccess: (x) => { set(x); refresh(); toast("Started over: uploads, facts and answers are gone."); nav(`/setup/${slug}`); },
  });
  const remove = useMutation({
    mutationFn: () => send("DELETE", base),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["setup"] }); toast("Building removed from the setup."); nav("/setup"); },
  });
  const answer = useMutation({
    mutationFn: ({ id, body }: { id: string; body: Record<string, unknown> }) => send<{ fact: Fact }>("POST", `${base}/facts/${enc(id)}/answer`, body),
    onSuccess: (r) => { toast(`Saved: ${r.fact.label}`); refresh(); },
    onError: (e) => toast((e as Error).message),
  });

  if (error) return <><SetupBar name={slug} slug={slug} /><Page><ErrorNote error={error} /></Page></>;
  if (isLoading || !b) return <><SetupBar name={slug} slug={slug} /><Loading what="Opening the building" /></>;
  const flow: { id: string; n: number; state: "done" | "open" | "todo"; open: number }[] = [
    { id: "locate", n: 0, state: b.location ? "done" : "todo", open: 0 },
    ...b.steps.map((s) => ({ id: s.id, n: s.n, state: (!s.done ? "todo" : s.questions ? "open" : "done") as "done" | "open" | "todo", open: s.done ? s.questions : 0 })),
    { id: "knowledge", n: b.steps.length + 1, state: (b.knowledge && b.knowledge.tags + b.knowledge.terms + b.knowledge.notes > 0 ? "done" : "todo") as "done" | "todo", open: 0 },
    { id: "review", n: b.steps.length + 2, state: (b.published ? "done" : "todo") as "done" | "todo", open: 0 },
  ];
  const i = flow.findIndex((f) => f.id === current);
  const go = (id: string) => { setWork(null); nav(`/setup/${slug}/${id}`); };
  const read = b.steps.filter((s) => s.done).length;
  const share = Math.round(100 * ((b.location ? 1 : 0) + read + (b.published ? 1 : 0)) / (b.steps.length + 2));
  const gaps: [string, string, string][] = [
    ...(!b.location ? [["locate", "todo", "The building is not located yet"] as [string, string, string]] : []),
    ...b.steps.filter((s) => !s.done).map((s) => [s.id, "todo", `${s.title}: not read yet`] as [string, string, string]),
    ...b.steps.filter((s) => s.done && s.questions).map((s) => [s.id, "ask", `${s.title}: ${s.questions} question${s.questions > 1 ? "s" : ""} for you`] as [string, string, string]),
    ...b.steps.filter((s) => s.stale.length).map((s) => [s.id, "gap", `${s.title}: read it again (${s.stale.join(", ")} changed)`] as [string, string, string]),
  ];
  const doc = b.steps.find((s) => s.id === current);
  // one line about the building, the head of its switcher (as a project's kind, place and size)
  const meta = ["In the guided setup", b.example ? "example project" : null, `${read} of ${b.steps.length} documents read`,
    b.published ? `published as revision ${b.published.revision}` : null].filter(Boolean).join(" · ");
  const onEvent = (ev: { name?: string; id?: string; view?: string; status?: string; value?: unknown; doc?: boolean }) => {
    if (!ev?.id) return;
    if (ev.name === "view") setSel(ev.id, { view: (ev.view === "graph" ? "graph" : ev.view === "seq" || ev.view === "sequences" ? "seq" : "twin") });
    else if (ev.name === "pick") setSel(ev.id, { work: "doc" });
    else if (ev.name === "answer") {
      const f = all?.facts.find((x) => x.id === ev.id);
      if (!f?.ask || f.status !== "proposed") return;
      const ask = f.ask;
      if (ask.spot) {
        if (ev.status === "rejected") answer.mutate({ id: f.id, body: { status: "rejected", given: null } });
        else if (ev.status === "fixed") answer.mutate({ id: f.id, body: { status: "fixed", given: typeof ev.value === "string" ? ev.value.trim().slice(0, 60) : ev.value } });
      } else if (ev.status === "fixed" && ask.field === "name" && typeof ev.value === "string" && ev.value.trim()) {
        answer.mutate({ id: f.id, body: { status: "fixed", value: ev.value.trim().slice(0, 60).replace(/\b\w/g, (c) => c.toUpperCase()), field: "name" } });
      } else if (ev.status === "fixed" && ask.options.some((o) => o.value === ev.value)) {
        answer.mutate({ id: f.id, body: { status: "fixed", value: ev.value, field: ask.field } });
      } else if (ev.status === "confirmed" || ev.status === "rejected") {
        answer.mutate({ id: f.id, body: { status: ev.status } });
      }
    }
  };

  const left = (
    <section className="setup-box card" aria-label={`Step ${flow[i]?.n ?? ""}`}>
      <div className="setup-box-head">
        <b className="row" style={{ gap: 8 }}>Step {flow[i]?.n} · {SHORT[current] ?? stepTitle}</b>
        <span className="grow" />
        {i > 0 && <button className="btn ghost icon sm" onClick={() => go(flow[i - 1].id)} title={`Back: ${SHORT[flow[i - 1].id]}`} aria-label={`Back: ${SHORT[flow[i - 1].id]}`}><ArrowLeft size={15} /></button>}
        {i + 1 < flow.length && <button className="btn primary sm" onClick={() => go(flow[i + 1].id)} title={SHORT[flow[i + 1].id]}>Next · {SHORT[flow[i + 1].id]} <ArrowRight size={14} /></button>}
      </div>
      <div className="setup-box-body">
        {current === "locate" && <Locate b={b} base={base} onPreview={(p) => { setPreview(p); setView("site"); }} onDone={(x) => { set(x); setPreview(null); nav(`/setup/${slug}/${x.steps[0].id}`); }} />}
        {doc && <DocStep key={doc.id} b={b} s={doc} base={base} slug={slug} set={set} refresh={refresh} sel={selFact}
          work={work} setWork={setWork} onPick={(id) => setSel(id, { work: "doc" })}
          toReview={() => { setView("review"); if (mode === "hidden") putMode("side"); }}
          showBuilt={() => { setView(null); if (mode === "hidden") putMode("side"); }} />}
        {current === "knowledge" && <KnowledgeStep slug={slug} goStep={go} />}
        {current === "review" && <Finish b={b} base={base} slug={slug} set={set} onPick={(id) => setSel(id, { work: "doc" })} sel={selFact} />}
      </div>
    </section>
  );

  return (
    <>
    <SetupBar name={b.name} slug={slug} meta={meta} aside={<><div className="setup-prog" title={`${read} of ${b.steps.length} documents read · ${b.review.open_questions} questions open`}><div className="bar"><i style={{ width: `${share}%` }} /></div>{share}% built</div>
        <Popover align="right" width={380} trigger={(_, toggle) => <button className="btn sm" onClick={toggle} title="What is missing"><ListChecks size={14} /> Missing · {gaps.length}</button>}>
          {(close) => (
            <div style={{ padding: 6 }}>
              {!gaps.length && <div className="small" style={{ padding: 6 }}>Nothing: the building is located, every document is read and every question answered.</div>}
              {gaps.map(([sid, kind, text], k) => (
                <button key={k} className="pop-item" onClick={() => { close(); go(sid); if (kind === "ask") setView("review"); }}>
                  {kind === "ask" ? <CircleDot size={14} /> : kind === "gap" ? <AlertTriangle size={14} /> : <FileUp size={14} />}
                  <div>{text}<small>Go to step {flow.find((f) => f.id === sid)?.n}</small></div>
                </button>
              ))}
            </div>
          )}
        </Popover>
        <Popover align="right" width={300} trigger={(_, toggle) => <button className="btn ghost icon sm" onClick={toggle} title={`Manage ${b.name}`} aria-label={`Manage ${b.name}`}><Settings size={16} /></button>}>
          {(close) => (
            <div style={{ padding: 8 }} className="col">
              <b>{b.name}</b>
              {b.example && <span className="xs mute">Example project · {b.example.owner}{b.example.plans_only && " · floor plans only, not a complete package"}</span>}
              <button className="pop-item" onClick={() => { close(); nav("/setup"); }}><Building2 size={14} /> Other buildings</button>
              <div className="xs mute" style={{ padding: "4px 2px" }}>Start over keeps the name and the location and removes every document, answer and fact. Remove takes the building out of the setup{b.published ? "; its project stays" : ""}.</div>
              <button className="pop-item" onClick={() => { close(); confirm("Start over? Uploads, facts and answers go.") && reset.mutate(); }}><RotateCcw size={14} /> Start over</button>
              <button className="pop-item" onClick={() => { close(); confirm(`Remove ${b.name} from the setup?`) && remove.mutate(); }}><Trash2 size={14} /> Remove this building</button>
            </div>
          )}
        </Popover></>}>
          {flow.map((f) => (
            <button key={f.id} className={`setup-step ${f.state}${f.id === current ? " on" : ""}`} onClick={() => go(f.id)} title={f.id === "locate" ? "The building: where it is" : b.steps.find((s) => s.id === f.id)?.title ?? "Review and finish"}>
              {f.state === "done" ? <CircleCheck size={15} /> : f.state === "open" ? <CircleDot size={15} /> : null}
              {f.n} {SHORT[f.id]}{f.open ? <span className="count" aria-label={`${f.open} open questions`}>{f.open}</span> : null}
            </button>
          ))}
    </SetupBar>
    <Page full className="setup-page">
      <div className={`setup-split ${mode}`}>
        {mode !== "full" && left}
        {mode === "hidden" ? (
          <button className="setup-reopen" onClick={() => putMode("side")} title="Show the site, the building, the knowledge graph and the review"><PanelRightOpen size={15} /> Built so far</button>
        ) : (
          <Built b={b} slug={slug} base={base} step={current} view={view} setView={setView} sel={sel} selFact={selFact} facts={all?.facts ?? []}
            setSel={setSel} onEvent={onEvent} mode={mode} setMode={putMode} preview={preview} refresh={refresh} />
        )}
      </div>
    </Page>
    </>
  );
}

/** The building's own header row (backlog item 26), the one an opened project has (ProjectLayout): its name, which
 * opens the other buildings and the Projects area, then the setup's steps where a project has its page groups, then how
 * far the build got, what is missing and the building's settings where a project has "Graph trusted" and "Build".
 * Only Add a building's start screen, before a building has a name, keeps the Projects header (Shell.tsx). */
export function SetupBar({ name, slug, meta, aside, children }: { name: string; slug: string; meta?: string; aside?: ReactNode; children?: ReactNode }) {
  return (
    <div className="proj-shell setup-shell">
      <div className="proj-bar">
        <BuildingSwitcher name={name} meta={meta ?? "In the guided setup"} here={{ setup: slug }} />
        {children && <SubTabs className="proj-tabs" label={`${name}: setup steps`}>{children}</SubTabs>}
        <span className="grow" />
        {aside}
      </div>
    </div>
  );
}

// what is built so far (right) --------------------------------------------------------------------------------------

function Built({ b, slug, base, step, view, setView, sel, selFact, facts, setSel, onEvent, mode, setMode, preview, refresh }: {
  b: Building; slug: string; base: string; step: string; view: View | null; setView: (v: View) => void; sel: string | null; selFact: Fact | null; facts: Fact[];
  setSel: (id: string | null, also?: { view?: View; work?: Work }) => void; onEvent: (e: any) => void; mode: Mode; setMode: (m: Mode) => void; preview: Place | null; refresh: () => void;
}) {
  const { theme } = useApp();
  const loc = preview ?? b.location;
  const seqs = b.steps.find((s) => s.id === "sequences")?.kinds?.sequence ?? 0;
  const tabs: [View, string, number?][] = [
    ...(loc ? [["site", "Site"] as [View, string]] : []),
    ["twin", "Building"], ["graph", "Knowledge graph"],
    ...(seqs ? [["seq", "Sequences", seqs] as [View, string, number]] : []),
    ["review", "Review", b.review.open_questions],
  ];
  // the side follows the step (F11): the map while locating, the floors while plans are read, the sequences beside
  // the sequences, and the graph for the rest, until a tab is picked by hand
  const follow: View = step === "locate" && loc ? "site" : step === "plans" ? "twin" : step === "sequences" && seqs ? "seq" : "graph";
  const v: View = view && tabs.some((t) => t[0] === view) ? view : follow;
  const stamp = b.updated;
  const { data: twinData } = useQuery({ queryKey: ["setup-view", slug, "twin", stamp, theme], enabled: v === "twin", queryFn: () => get(`${base}/views/twin/data?theme=${theme}`) });
  const twinMsg = useMemo(() => (twinData ? { ...(twinData as object), selected: sel } : undefined), [twinData, sel]);
  const graphMsg = useMemo(() => ({ select: sel }), [sel]);
  const empty = !b.steps.some((s) => s.done);
  return (
    <section className={`setup-box card built${mode === "full" ? " full" : ""}`} aria-label="Built so far">
      <div className="setup-box-head">
        <b className="row" style={{ gap: 6 }}><Boxes size={15} /> Built so far</b>
        <nav className="seg" aria-label="What is built">
          {tabs.map(([k, label, n]) => <button key={k} className={v === k ? "on" : ""} onClick={() => setView(k)}>{label}{n ? <span className="count">{n}</span> : null}</button>)}
        </nav>
        <span className="grow" />
        {v === "twin" && (twinData as { floors?: { walls?: unknown }[] } | undefined)?.floors?.some((f) => f.walls)
          && <a className="btn ghost icon sm" href={`${base}/building.ifc`} download title="Download the floors, rooms and wall lines as an IFC file, for a BIM tool" aria-label="Download as IFC"><Download size={15} /></a>}
        {mode === "full"
          ? <button className="btn ghost sm" onClick={() => setMode("side")} title="Back beside the step"><Minimize2 size={14} /> Exit full screen</button>
          : <>
            <button className="btn ghost icon sm" onClick={() => setMode("full")} title="Open full screen" aria-label="Open full screen"><Maximize2 size={15} /></button>
            <button className="btn ghost icon sm" onClick={() => setMode("hidden")} title="Hide what is built" aria-label="Hide what is built"><PanelRightClose size={15} /></button>
          </>}
      </div>
      {(v === "twin" || v === "graph") && selFact && <Selection f={selFact} facts={facts} onShow={(id) => setSel(id, { work: "doc" })} onClear={() => setSel(null)} onAnswer={() => setView("review")} />}
      <div className="setup-box-body built-body">
        {v === "site" && loc && (
          <div className="col" style={{ gap: 6, height: "100%" }}>
            {preview && <div className="xs mute">Preview of <b>{preview.address}</b>. It is saved only when you press <b>This is the place</b>.</div>}
            <SiteMap lat={loc.lat} lng={loc.lng} />
          </div>
        )}
        {v === "twin" && (empty ? <EmptyBuilt what="building" /> : <ViewerFrame src={`${base}/views/twin/page?theme=${theme}`} title="Building" msg={twinMsg} onEvent={onEvent} />)}
        {v === "graph" && (empty ? <EmptyBuilt what="graph" /> : <ViewerFrame src={`${base}/views/graph/page?theme=${theme}&v=${stamp}`} title="Knowledge graph" msg={graphMsg} onEvent={onEvent} />)}
        {v === "seq" && <SetupSequences slug={slug} base={base} stamp={stamp} sel={selFact} onEvent={onEvent} />}
        {v === "review" && <ReviewLive b={b} base={base} slug={slug} step={step} refresh={refresh} onPick={(id) => setSel(id, { work: "doc" })} sel={selFact} />}
      </div>
    </section>
  );
}

/** The sequences read so far, linked to the building (app/intake_sequences.html), opened on the selected one. */
function SetupSequences({ slug, base, stamp, sel, onEvent }: { slug: string; base: string; stamp: unknown; sel: Fact | null; onEvent?: (e: any) => void }) {
  const { theme } = useApp();
  const { data } = useQuery({ queryKey: ["setup-view", slug, "seq", stamp, theme], queryFn: () => get<{ start: string | null }>(`${base}/views/sequences/data?theme=${theme}`) });
  const msg = useMemo(() => (data ? { ...data, start: sel?.kind === "sequence" ? sel.id : data.start } : undefined), [data, sel]);
  if (!data) return <Loading what="Linking the sequences" />;
  return <ViewerFrame src={`${base}/views/sequences/page?theme=${theme}`} title="Sequences" msg={msg} onEvent={onEvent} />;
}

function EmptyBuilt({ what }: { what: string }) {
  return (
    <div className="note" style={{ margin: 4 }}>
      <Boxes size={15} />
      <span>The {what} is empty until the first document is read. Every document then adds to it: floors and rooms, units, their links, their points, the sequences that control them.</span>
    </div>
  );
}


/** One line above the building or the graph: what is selected, every document place that mentions it (a click opens
 * it on the left), its question, and a way to clear it. */
function Selection({ f, facts, onShow, onClear, onAnswer }: { f: Fact; facts: Fact[]; onShow: (id: string) => void; onClear: () => void; onAnswer: () => void }) {
  const tag = (f.data?.tag as string | undefined) ?? (f.data?.unit as string | undefined);
  const same = facts.filter((x) => x.id === f.id || (tag && (x.data?.tag === tag || x.data?.unit === tag) && x.src?.file)).slice(0, 8);
  const open = same.find((x) => x.status === "proposed" && x.ask);
  return (
    <div className="setup-sel">
      <b className="ellipsis" style={{ maxWidth: 220 }}>{tag ?? f.label}</b>
      <span className="xs mute">{KIND_NAME[f.kind] ?? f.kind}</span>
      {same.map((x) => (
        <button key={x.id} className={`chip${x.id === f.id ? " on" : ""}`} onClick={() => onShow(x.id)} title={`${KIND_NAME[x.kind] ?? x.kind}: open it in the document`}>
          <FileText size={12} /> {where(x) || x.label}
        </button>
      ))}
      {open && <button className="btn sm" onClick={onAnswer} title={open.ask!.q}><CircleDot size={13} /> Answer</button>}
      <span className="grow" />
      <button className="btn ghost icon sm" onClick={onClear} title="Clear the selection" aria-label="Clear the selection"><X size={14} /></button>
    </div>
  );
}

/** The map of the site (OpenStreetMap), with the pin at the place. `children` sit on the map (step 0's question). */
export function SiteMap({ lat, lng, children }: { lat: number; lng: number; children?: ReactNode }) {
  const d = 0.004;
  const src = `https://www.openstreetmap.org/export/embed.html?bbox=${lng - d * 1.6},${lat - d},${lng + d * 1.6},${lat + d}&layer=mapnik&marker=${lat},${lng}`;
  const frame = <iframe className="map-frame" title="Map" src={src} style={{ width: "100%", flex: 1, minHeight: 300, borderRadius: "var(--r)" }} loading="lazy" />;
  return children ? <div className="map-wrap">{frame}{children}</div> : frame;
}

/** The Review tab beside a step: this step's questions first, then the whole building as it stands. */
function ReviewLive({ b, base, slug, step, refresh, onPick, sel }: { b: Building; base: string; slug: string; step: string; refresh: () => void; onPick: (id: string) => void; sel: Fact | null }) {
  const s = b.steps.find((x) => x.id === step);
  const r = b.review;
  return (
    <div className="col" style={{ gap: 14, overflowY: "auto", height: "100%", paddingRight: 4 }}>
      {s && s.done && (
        <>
          <h4 style={{ margin: 0 }}>{s.title} · {s.questions ? `${s.questions} to answer` : "nothing to answer"}</h4>
          {sel?.ask && sel.status === "proposed" && <div className="xs mute">About <b>{sel.label}</b>, selected:</div>}
          <Questions slug={slug} step={s.id} base={base} refresh={refresh} onPick={onPick} first={sel?.id} />
        </>
      )}
      <h4 style={{ margin: 0 }}>The whole building</h4>
      {!r.facts && !b.location ? (
        <div className="note">Nothing to review yet. Every fact the reader finds lands here, with its source and confidence, as each document is read.</div>
      ) : (
        <>
          <div className="kpis">
            <div className="kpi"><small>Facts read</small><b className="num">{r.facts.toLocaleString()}</b></div>
            <div className="kpi"><small>Confirmed</small><b className="num">{r.confirmed.toLocaleString()}</b><small>{Math.round((100 * r.confirmed) / Math.max(1, r.facts))}%</small></div>
            <div className="kpi"><small>Waiting for you</small><b className="num">{r.waiting.toLocaleString()}</b></div>
            <div className="kpi"><small>Questions</small><b className="num">{r.open_questions.toLocaleString()}</b></div>
          </div>
          <table className="plain">
            <thead><tr><th>Step</th><th>Status</th><th className="num">Facts</th><th className="num">Confirmed</th><th className="num">Need you</th></tr></thead>
            <tbody>
              <tr><td>0 · Building</td><td>{b.location ? "confirmed" : "to do"}</td><td className="num">{b.location ? 1 : 0}</td><td className="num">{b.location ? 1 : 0}</td><td className="num">0</td></tr>
              {b.steps.map((x) => <tr key={x.id}><td>{x.n} · {x.title}</td><td>{x.done ? "read" : "to do"}</td><td className="num">{x.facts}</td><td className="num">{x.confirmed}</td><td className="num">{x.questions}</td></tr>)}
            </tbody>
          </table>
          {!s && r.open_questions > 0 && <Questions slug={slug} base={base} refresh={refresh} onPick={onPick} first={sel?.id} />}
        </>
      )}
    </div>
  );
}

// where it is -----------------------------------------------------------------------------------------------------

function Locate({ b, base, onDone, onPreview }: { b: Building; base: string; onDone: (b: Building) => void; onPreview: (p: Place | null) => void }) {
  const [q, setQ] = useState(b.location?.address ?? (b.address || b.name));
  const [places, setPlaces] = useState<Place[] | null>(null);
  const [pick, setPickRaw] = useState<Place | null>(b.location ?? null);
  const setPick = (p: Place | null) => { setPickRaw(p); onPreview(p && p.address !== b.location?.address ? p : null); };
  const [broader, setBroader] = useState("");
  const find = useMutation({
    mutationFn: () => get<{ provider: string; places: Place[]; query: string; broader: boolean }>(`${base}/locate?q=${enc(q)}`),
    onSuccess: (r) => { setPlaces(r.places); setBroader(r.broader ? r.query : ""); r.places[0] && setPick(r.places[0]); },
  });
  const save = useMutation({ mutationFn: (p: Place) => send<Building>("POST", `${base}/location`, { location: p }), onSuccess: onDone });
  // the address is filled in: look it up straight away, so the one click left is the confirm (F10)
  const searched = useRef(false);
  useEffect(() => {
    if (searched.current || b.location || !q.trim()) return;
    searched.current = true;
    find.mutate();
  }, []); // eslint-disable-line react-hooks/exhaustive-deps
  return (
    <div className="col" style={{ gap: 14 }}>
      <div><h3 style={{ margin: 0 }}>Where is the building?</h3><p className="mute small" style={{ margin: "4px 0 0" }}>The address places it on the map (beside, under Site), and names the project. Search by address or by the building's name.</p></div>
      <form className="row" style={{ gap: 8 }} onSubmit={(e) => { e.preventDefault(); q.trim() && find.mutate(); }}>
        <div className="input-icon grow"><Search size={14} /><input className="input" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Address or building name" autoFocus /></div>
        <button className="btn" disabled={find.isPending}>{find.isPending ? <Spinner size={14} /> : "Find"}</button>
      </form>
      {find.error && <ErrorNote error={find.error} />}
      {places && !places.length && <div className="note">No place found, even for the town. Try the street address.</div>}
      {broader && places && places.length > 0 && <div className="small mute">Nothing at that exact address, so these are places for <b>{broader}</b>. Pick the closest one.</div>}
      {places && places.length > 0 && (
        <div className="card">
          {places.slice(0, 6).map((p, i) => (
            <button key={i} className={`pop-item${pick === p ? " on" : ""}`} onClick={() => setPick(p)}>
              <div>{p.address}<small>{p.kind || p.provider}</small></div>
            </button>
          ))}
        </div>
      )}
      <div className="row">
        <button className="btn primary" disabled={!pick || save.isPending} onClick={() => pick && save.mutate(pick)}>
          {save.isPending ? <Spinner size={14} /> : <Check size={15} />} {b.location && pick?.address === b.location.address ? "Keep this place" : "This is the place"}
        </button>
        {b.location && <span className="small mute">Saved: {b.location.address}</span>}
      </div>
    </div>
  );
}

// a document step -------------------------------------------------------------------------------------------------

type Work = "pages" | "doc" | "built" | "log";

function DocStep({ b, s, base, slug, set, refresh, sel, work, setWork, onPick, toReview, showBuilt }: {
  b: Building; s: SetupStep; base: string; slug: string; set: (b: Building) => void; refresh: () => void;
  sel: Fact | null; work: Work | null; setWork: (w: Work) => void; onPick: (id: string) => void; toReview: () => void;
  showBuilt: () => void;
}) {
  const { toast } = useApp();
  const qc = useQueryClient();
  const [log, setLog] = useState<string[] | null>(null);
  const [reading, setReading] = useState(false);
  const [drag, setDrag] = useState(false);
  const [previewing, setPreviewing] = useState(false);
  const [file, setFile] = useState<string | null>(null);
  const run = useStages();
  const input = useRef<HTMLInputElement>(null);
  const logBox = useRef<HTMLDivElement>(null);
  const sb = `${base}/steps/${s.id}`;
  useEffect(() => { logBox.current?.scrollTo(0, logBox.current.scrollHeight); }, [log]);
  // the selected fact's document opens when the selection changes (a click on the building, the graph or a question)
  useEffect(() => { if (sel?.src?.file && s.files.some((f) => f.name === sel.src!.file)) setFile(sel.src.file); }, [sel?.id]); // eslint-disable-line react-hooks/exhaustive-deps

  const read = async () => {
    setReading(true);
    setLog([]);
    run.reset();
    setWork("log");
    try {
      const r = await stream<{ facts: number; building: Building }>(`${sb}/read`, {}, (ev, d) => { if (ev === "log") setLog((l) => [...(l ?? []), d.line]); else run.on(ev, d); });
      set(r.building);
      refresh();
      // land on the result (D4): the document with what was read marked on it, and beside it what the step built
      const asks = r.building.steps.find((x) => x.id === s.id)?.questions ?? 0;
      toast(`${s.title}: ${r.facts.toLocaleString()} facts read.${asks ? ` ${asks} question${asks > 1 ? "s" : ""} for you.` : ""}`,
        asks ? { label: "See the questions", run: toReview } : undefined);
      setWork("doc");
      showBuilt();
    } catch (e) {
      toast(`Reading failed: ${(e as Error).message}`);
    } finally {
      setReading(false);
      qc.invalidateQueries({ queryKey: ["cost", slug] }); // what this reading cost (D1)
      qc.invalidateQueries({ queryKey: ["setup-view", slug] });
    }
  };
  // a PDF added to the step opens its pages to pick (one package, many steps: only the ticked pages are read); a CSV
  // is read at once
  const added = (r: { added: string[]; building: Building }) => {
    set(r.building);
    const pdf = r.added.find((n) => n.toLowerCase().endsWith(".pdf"));
    if (pdf) { setFile(pdf); setWork("pages"); } else read();
  };
  const add = useMutation({
    mutationFn: (files: File[]) => upload<{ added: string[]; building: Building }>(`${sb}/files`, files),
    onSuccess: added,
    onError: (e) => toast(e instanceof ApiError ? e.message : `Could not add: ${(e as Error).message}`),
  });
  const example = useMutation({
    mutationFn: () => send<{ added: string[]; building: Building }>("POST", `${sb}/example`),
    onSuccess: (r) => { setPreviewing(false); added(r); },
    onError: (e) => toast((e as Error).message),
  });
  const share = useMutation({
    mutationFn: (name: string) => send<{ added: string[]; building: Building }>("POST", `${sb}/share`, { file: name }),
    onSuccess: added,
    onError: (e) => toast((e as Error).message),
  });
  const remove = useMutation({
    mutationFn: (name: string) => send<Building>("DELETE", `${sb}/files/${enc(name)}`),
    onSuccess: (x) => { set(x); refresh(); },
  });
  const ex = s.example && "name" in s.example ? s.example : null;
  const busy = reading || add.isPending || example.isPending || share.isPending;
  const shown = log ?? (s.log.length ? s.log : null);
  const files = s.files.map((f) => f.name);
  const pdfs = s.files.filter((f) => f.pdf).map((f) => f.name);
  const unpicked = s.files.filter((f) => f.pdf && f.picked == null);
  const cur = file && files.includes(file) ? file : files[0];
  const curPdf = cur && pdfs.includes(cur) ? cur : pdfs[0];
  const picked = s.files.filter((f) => f.pdf && f.picked != null).reduce((a, f) => a + (f.picked ?? 0), 0);
  const tab: Work = work ?? (reading ? "log" : !s.done && unpicked.length ? "pages" : s.id === "sequences" && s.done ? "built" : "doc");
  const offers = s.offers ?? [];
  const hidden = <input ref={input} type="file" multiple hidden accept={s.types.map((t) => "." + t).join(",")} onChange={(e) => { e.target.files?.length && add.mutate([...e.target.files]); e.target.value = ""; }} />;

  const head = (
    <div>
      <h3 style={{ margin: "0 0 4px" }}>{s.title}</h3>
      <p className="mute small" style={{ maxWidth: 720, margin: 0 }}>{s.ask}{/[.?!]$/.test(s.ask.trim()) ? "" : "."} It looks for {inSentence(s.looks_for)}; it builds {inSentence(s.builds)}</p>
      {s.needs.length > 0 && <p className="xs mute" style={{ margin: "2px 0 0" }}>Reads best after: {s.needs.join(", ")}.</p>}
    </div>
  );

  if (!s.files.length && !reading) {
    // an empty step: drop the files, or look through the example's document and use it
    return (
      <div className="col" style={{ gap: 12, minHeight: 0, height: "100%" }}>
        {head}
        {offers.length > 0 && !previewing && (
          <div className="card pp-offers">
            <b className="small">Already in this building</b>
            <div className="xs mute">One package can feed every step: take a file added to another step and pick the pages this step reads. Nothing is copied.</div>
            {offers.map((o) => (
              <div key={o.file} className="row wrap" style={{ gap: 8 }}>
                <FileText size={16} className="mute" />
                <div className="grow" style={{ minWidth: 180 }}>
                  <div className="ellipsis">{o.file}</div>
                  <div className="xs mute">Added in {SHORT[o.step] ?? o.step}{o.pages != null ? ` · ${o.pages} pages` : ""}{o.match != null ? ` · ${o.match ? `${o.match} look like ${inSentence(s.title)}` : `none looks like ${inSentence(s.title)}`}` : ""}</div>
                </div>
                <button className="btn primary sm" disabled={busy} onClick={() => share.mutate(o.file)}>{share.isPending ? <Spinner size={14} /> : <ListChecks size={14} />} Pick pages from it</button>
              </div>
            ))}
          </div>
        )}
        {!previewing && (
          <div className={`drop big${drag ? " on" : ""}`}
            onDragOver={(e) => { e.preventDefault(); setDrag(true); }} onDragLeave={() => setDrag(false)}
            onDrop={(e) => { e.preventDefault(); setDrag(false); e.dataTransfer.files.length && add.mutate([...e.dataTransfer.files]); }}>
            {hidden}
            <FileUp size={30} color="var(--accent)" />
            <b>Drop the {inSentence(s.title)} here</b>
            <div className="small mute">{s.types.map((t) => t.toUpperCase()).join(" or ")} · or <button className="link" onClick={() => input.current?.click()}>choose the files</button></div>
          </div>
        )}
        {ex && (
          <div className="card" style={{ padding: 12 }}>
            <div className="row wrap" style={{ gap: 8 }}>
              <FileText size={16} className="mute" />
              <div className="grow" style={{ minWidth: 200 }}>
                <div>The example has <b>{ex.name}</b>: {ex.what}{ex.stand_in ? ` (${ex.stand_in})` : ""}</div>
                <div className="xs mute">Look through it first: its pages, zoom and scroll. Nothing is read until you use it.</div>
              </div>
              <button className="btn sm" onClick={() => setPreviewing((p) => !p)} disabled={!ex.ready} title={ex.ready ? "" : "The file is not on this server"}>
                {previewing ? <><X size={14} /> Close the preview</> : <><Eye size={14} /> Preview</>}
              </button>
              <button className="btn primary sm" disabled={busy || !ex.ready} onClick={() => example.mutate()} title={ex.ready ? "Add it to this step and read it" : "The file is not on this server"}>
                {example.isPending ? <Spinner size={14} /> : <Play size={14} />} Use this document
              </button>
            </div>
          </div>
        )}
        {previewing && b.example && <div style={{ flex: 1, minHeight: 420 }}><ExampleDoc example={b.example.slug} step={s.id} height="100%" /></div>}
        {s.example && "missing" in s.example && <div className="small mute">{s.example.missing}</div>}
      </div>
    );
  }

  return (
    <div className="col" style={{ gap: 10, minHeight: 0, height: "100%" }}>
      <div className="row wrap" style={{ gap: 8 }}>
        <nav className="seg" aria-label="Step views">
          {pdfs.length > 0 && <button className={tab === "pages" ? "on" : ""} onClick={() => setWork("pages")} title="The pages this step reads">Pages{picked ? <span className="count">{picked}</span> : unpicked.length ? <span className="count warn" title="Pages not confirmed yet">!</span> : null}</button>}
          <button className={tab === "doc" ? "on" : ""} onClick={() => setWork("doc")}>Document</button>
          <button className={tab === "built" ? "on" : ""} onClick={() => setWork("built")}>{s.id === "sequences" ? "Sequences" : "Results"}{s.facts ? <span className="count">{s.facts}</span> : null}</button>
          <button className={tab === "log" ? "on" : ""} onClick={() => setWork("log")}>{reading ? <><Spinner size={12} /> Reading</> : "Log"}</button>
        </nav>
        <span className="grow" />
        {files.length > 1 && tab === "doc" && (
          <select className="input" style={{ width: 220, height: 30 }} value={cur} onChange={(e) => setFile(e.target.value)} aria-label="File">
            {files.map((f) => <option key={f}>{f}</option>)}
          </select>
        )}
        {hidden}
        <Popover align="right" width={340} trigger={(_, toggle) => <button className="btn sm" onClick={toggle} title={`${files.length} file(s): add, remove, read again`}><FolderOpen size={14} /> {files.length}</button>}>
          {() => (
            <div style={{ padding: 8 }} className="col">
              {s.files.map((f) => (
                <div key={f.name} className="row small" style={{ gap: 6 }}>
                  <FileText size={14} className="mute" /><span className="ellipsis grow" title={f.shared_from ? `Added in ${SHORT[f.shared_from] ?? f.shared_from}` : undefined}>{f.name}</span>
                  <span className="xs mute">{f.pdf && f.pages != null ? (f.picked != null ? `${f.picked} of ${f.pages} p.` : `${f.pages} p.`) : fmtBytes(f.size)}</span>
                  <a className="btn ghost icon sm" href={`${base}/file?file=${enc(f.name)}`} target="_blank" rel="noreferrer" title="Open the file" aria-label="Open the file"><ExternalLink size={13} /></a>
                  <button className="btn ghost icon sm" disabled={busy} title={`Remove ${f.name}: the step is read again without it`} aria-label={`Remove ${f.name}`} onClick={() => remove.mutate(f.name)}><Trash2 size={13} /></button>
                </div>
              ))}
              <div className="row" style={{ marginTop: 6 }}>
                <button className="btn sm" onClick={() => input.current?.click()} disabled={busy}><FileUp size={14} /> Add a file</button>
                <button className="btn sm" onClick={read} disabled={busy} title="Reads the files again with what the earlier steps know now. Your answers are kept.">{reading ? <Spinner size={14} /> : <RotateCcw size={14} />} Read again</button>
              </div>
            </div>
          )}
        </Popover>
      </div>
      {(s.done || s.files.length > 0) && <StepCost building={slug} step={s.id} files={s.files.length} />}
      {!s.done && !reading && s.files.length > 0 && tab !== "pages" && (
        unpicked.length
          ? <div className="note"><ListChecks size={15} /><div className="grow">Pick the pages this step reads from {unpicked.length === 1 ? unpicked[0].name : `${unpicked.length} files`}: the ones that look like {inSentence(s.title)} are ticked for you. Nothing is read until you confirm.</div>
            <button className="btn primary sm" onClick={() => { setFile(unpicked[0].name); setWork("pages"); }} disabled={busy}><ListChecks size={14} /> Pick the pages</button></div>
          : <div className="note"><FileText size={15} /><div className="grow">{s.files.length === 1 ? "1 document is" : `${s.files.length} documents are`} ready for this step (added when the building was started). Nothing is read until you start.</div>
            <button className="btn primary sm" onClick={read} disabled={busy}><Play size={14} /> Read {s.files.length === 1 ? "it" : "them"}</button></div>
      )}
      {s.stale.length > 0 && (
        <div className="note warn"><AlertTriangle size={15} /><div className="grow">{s.stale.join(", ")} changed since this step was read. Read it again to use the latest.</div>
          <button className="btn sm" onClick={read} disabled={busy}>Read again</button></div>
      )}
      {s.done && s.questions > 0 && !reading && <button className="link small" style={{ alignSelf: "flex-start" }} onClick={toReview}><CircleDot size={13} /> {s.questions} question{s.questions > 1 ? "s" : ""} from this document wait for you in Review</button>}
      <div style={{ flex: 1, minHeight: 0, display: "flex", flexDirection: "column" }}>
        {tab === "pages" && curPdf && <PagePicker slug={slug} base={base} step={s.id} file={curPdf} files={pdfs} onFile={setFile} busy={busy}
          onSaved={(x, next) => { set(x); if (next) setFile(next); else read(); }} />}
        {tab === "doc" && cur && <SetupDoc slug={slug} file={cur} sel={sel} onPick={onPick} stamp={b.updated} />}
        {tab === "built" && (s.id === "sequences"
          ? <SetupSequences slug={slug} base={base} stamp={b.updated} sel={sel} onEvent={(e) => e?.id && onPick(e.id)} />
          : <Facts slug={slug} step={s.id} base={base} onPick={onPick} sel={sel?.id} />)}
        {tab === "log" && (
          <div className="col" style={{ gap: 10, overflowY: "auto" }}>
            {(reading || run.stages.length > 0) && <StageList stages={run.stages} live={reading} />}
            {shown && shown.length > 0 && (
              <div className="card">
                <div className="card-head"><b className="row" style={{ gap: 6 }}>{reading ? <Spinner size={14} /> : <CircleDot size={14} className="mute" />} What the reader did</b>
                  {s.read_at && !reading && <span className="xs mute">{fmtWhen(s.read_at)}</span>}</div>
                <div ref={logBox} className="log">{shown.map((l, k) => <div key={k}>{l}</div>)}</div>
              </div>
            )}
            {!shown && !run.stages.length && <div className="note">Nothing read yet for this step.</div>}
          </div>
        )}
      </div>
    </div>
  );
}

// questions -------------------------------------------------------------------------------------------------------

function Questions({ slug, step, base, refresh, onPick, first }: { slug: string; step?: string; base: string; refresh: () => void; onPick?: (id: string) => void; first?: string | null }) {
  const { toast } = useApp();
  const key = ["questions", slug, step ?? "all"];
  const { data } = useQuery({ queryKey: key, queryFn: () => get<{ questions: Fact[]; answered: Fact[] }>(`${base}/questions${step ? `?step=${step}` : ""}`) });
  const [said, setSaid] = useState<string | null>(null);
  const [page, setPage] = useState(0);
  const [leaving, setLeaving] = useState<Set<string>>(() => new Set());
  const rule = useSaveAsRule(); // the same answer given twice: "Save this as a rule?" (D5)
  const qc = useQueryClient();
  type Qs = { questions: Fact[]; answered: Fact[] };
  // An answer shows at once: the question leaves the list before the server answers, and comes back if it refuses.
  // Then only this list and the building's counts are read again (ux-review S6: it was five reads after each answer).
  const settle = () => {
    qc.invalidateQueries({ queryKey: key });
    qc.invalidateQueries({ queryKey: ["setup", slug], exact: true });
    qc.invalidateQueries({ queryKey: ["questions", slug], refetchType: "none" });
    qc.invalidateQueries({ queryKey: ["facts", slug], refetchType: "none" });
  };
  const answer = useMutation({
    mutationFn: ({ f, body }: { f: Fact; body: Record<string, unknown> }) => send<{ fact: Fact; spot_right: boolean | null; asks?: Ask[] }>("POST", `${base}/facts/${enc(f.id)}/answer`, body),
    onMutate: async ({ f, body }) => {
      if (body.status === "undo") return {};
      await qc.cancelQueries({ queryKey: key });
      const before = qc.getQueryData<Qs>(key);
      if (before) qc.setQueryData<Qs>(key, { ...before, questions: before.questions.filter((x) => x.id !== f.id) });
      return { before };
    },
    onSettled: () => settle(),
    onSuccess: (r, { f, body }) => {
      rule.take(r.asks);
      if (f.ask?.spot && !body.skipped && body.status !== "undo") {
        const s = f.ask.said;
        setSaid(r.spot_right ? `${f.label}: the reader said ${s} too.` : r.spot_right === null ? `${f.label}: you rejected it; the reader had ${s}.` : `${f.label}: the reader said ${s}. Your answer is kept and counts as a miss for the reader.`);
      }
    },
    onError: (e, _v, ctx) => { if (ctx?.before) qc.setQueryData(key, ctx.before); toast(`Not saved: ${(e as Error).message}`); },
  });
  // Accept every suggestion: asked first with the count, and undone in one click from the toast (ux-review F8)
  const undoAll = useMutation({
    mutationFn: (ids: string[]) => send<{ undone: number }>("POST", `${base}/questions/undo`, { ids }),
    onSuccess: (r) => { toast(`Took back ${r.undone} ${r.undone === 1 ? "answer" : "answers"}: ${r.undone === 1 ? "it is" : "they are"} open again.`); refresh(); },
    onError: (e) => toast(`Could not undo: ${(e as Error).message}`),
  });
  const all = useMutation({
    mutationFn: () => send<{ confirmed: number; ids?: string[] }>("POST", `${base}/questions/accept-all${step ? `?step=${step}` : ""}`),
    onSuccess: (r) => {
      const ids = r.ids ?? [];
      toast(`Confirmed ${r.confirmed} ${r.confirmed === 1 ? "suggestion" : "suggestions"}.`, ids.length ? { label: "Undo", run: () => undoAll.mutate(ids) } : undefined);
      refresh();
    },
    onError: (e) => toast(`Could not save: ${(e as Error).message}`),
  });
  if (!data) return null;
  // the selected fact's question comes first (a click on the building, the graph or a document outline)
  const qs = first ? [...data.questions.filter((f) => f.id === first), ...data.questions.filter((f) => f.id !== first)] : data.questions;
  const spots = qs.filter((f) => f.ask?.spot).length;
  const PER = 8;
  const pg = Math.min(page, Math.max(0, Math.ceil(qs.length / PER) - 1));
  // An answered card folds away (150 ms, height and fade) before it leaves the list, so the eye follows (ux-review D3)
  const go = (f: Fact, body: Record<string, unknown>) => {
    if (body.status === "undo") { answer.mutate({ f, body }); return; }
    setLeaving((l) => new Set(l).add(f.id));
    window.setTimeout(() => {
      answer.mutate({ f, body });
      setLeaving((l) => { const n = new Set(l); n.delete(f.id); return n; });
    }, 150);
  };

  return (
    <section className="col" style={{ gap: 8 }}>
      <div className="row">
        <h3 className="grow">{qs.length ? `Needs you · ${qs.length}` : "Nothing to answer here"}</h3>
        {qs.length > spots && <button className="btn ghost sm" disabled={all.isPending}
          onClick={() => confirm(`Accept what the reader suggested for ${qs.length - spots} ${qs.length - spots === 1 ? "question" : "questions"}? Spot checks stay open. You can undo it right after.`) && all.mutate()}
          title="Confirm what the reader proposed for every open question here. Spot checks stay."><CheckCheck size={14} /> Accept {qs.length - spots === 1 ? "the suggestion" : `all ${qs.length - spots} suggestions`}</button>}
      </div>
      <SaveAsRule asks={rule.asks} onDone={rule.done} />
      {spots > 0 && <div className="xs mute"><Target size={12} /> {spots} are spot checks: facts the reader was sure of, asked blind to measure it. Its answer shows after yours.</div>}
      {said && <div className="note accent"><Target size={15} /><span className="grow">{said}</span><button className="btn icon ghost sm" onClick={() => setSaid(null)} title="Dismiss" aria-label="Dismiss"><X size={14} /></button></div>}
      {!qs.length && <div className="note good"><Check size={15} /> {data.answered.length} answered.</div>}
      {qs.slice(pg * PER, (pg + 1) * PER).map((f) => (
        <div key={f.id} className={`q-fold${leaving.has(f.id) ? " gone" : ""}`} aria-hidden={leaving.has(f.id) || undefined}>
          <div><QuestionCard f={f} go={go} busy={answer.isPending || leaving.has(f.id)} onPick={onPick} on={f.id === first} /></div>
        </div>
      ))}
      {qs.length > PER && (
        <div className="row">
          <button className="btn sm" disabled={pg === 0} onClick={() => setPage(pg - 1)}>Previous</button>
          <span className="small mute">{pg * PER + 1}–{Math.min(qs.length, (pg + 1) * PER)} of {qs.length}</span>
          <button className="btn sm" disabled={(pg + 1) * PER >= qs.length} onClick={() => setPage(pg + 1)}>Next</button>
        </div>
      )}
      {data.answered.length > 0 && (
        <details className="card" style={{ padding: "8px 12px" }}>
          <summary className="small">Your answers · {data.answered.length}</summary>
          <div className="col" style={{ gap: 2, marginTop: 6 }}>
            {data.answered.map((f) => (
              <div key={f.id} className="row small" style={{ gap: 8 }}>
                <span className="ellipsis grow">{f.label}{f.ask?.field && f.data[f.ask.field] != null && typeof f.data[f.ask.field] !== "object" ? ` → ${f.data[f.ask.field]}` : ""}</span>
                <StatusBadge status={f.status} />
                <button className="btn ghost sm" onClick={() => go(f, { status: "undo" })} title="Take this answer back"><Undo2 size={13} /> Undo</button>
              </div>
            ))}
          </div>
        </details>
      )}
    </section>
  );
}

function QuestionCard({ f, go, busy, onPick, on }: { f: Fact; go: (f: Fact, body: Record<string, unknown>) => void; busy: boolean; onPick?: (id: string) => void; on?: boolean }) {
  // where it was read, as a link: it opens the page (and the place on it) in the step's document view
  const src = f.src?.file && onPick
    ? <button className="link xs" onClick={() => onPick(f.id)} title="Open it in the document, at its place"><FileText size={12} /> {where(f)}</button>
    : <span>{where(f)}</span>;
  const ask = f.ask!;
  const [typed, setTyped] = useState("");
  const [choice, setChoice] = useState<number | "">("");
  const proposed = ask.field ? f.data[ask.field] : null;
  const shownProposed = Array.isArray(proposed) ? `${proposed.length} units` : proposed;
  const title = (v: string) => v.trim().slice(0, 60).replace(/\b\w/g, (c) => c.toUpperCase());

  if (ask.spot) {
    return (
      <div className={`card q-card${on ? " on" : ""}`}>
        <div className="row" style={{ gap: 6 }}><Target size={15} color="var(--accent)" /><span>{ask.q}</span></div>
        <div className="xs mute row" style={{ gap: 6 }}>{src} · spot check: answer from the document; the reader's answer shows after yours</div>
        <div className="row wrap" style={{ gap: 6 }}>
          {ask.field === "name" ? (
            <>
              <input className="input" style={{ width: 240 }} placeholder="Name on the plan" value={typed} onChange={(e) => setTyped(e.target.value)} />
              <button className="btn primary sm" disabled={!typed.trim() || busy} onClick={() => go(f, { status: "fixed", given: typed.trim().slice(0, 60) })}>Save</button>
            </>
          ) : ask.options.length > 5 ? (
            <>
              <select className="input" aria-label="Answer" style={{ width: 300 }} value={choice} onChange={(e) => setChoice(e.target.value === "" ? "" : Number(e.target.value))}>
                <option value="">Pick from the list</option>
                {ask.options.map((o, i) => <option key={i} value={i}>{o.label}</option>)}
              </select>
              <button className="btn primary sm" disabled={choice === "" || busy} onClick={() => choice !== "" && go(f, { status: "fixed", given: ask.options[choice].value })}>Save</button>
            </>
          ) : ask.options.map((o, i) => <button key={i} className="btn sm" disabled={busy} onClick={() => go(f, { status: "fixed", given: o.value })}>{o.label}</button>)}
          <button className="btn ghost sm" disabled={busy} onClick={() => go(f, { status: "confirmed", skipped: true })} title="The documents don't say. The fact stays as the reader had it and is not counted.">Can't tell</button>
          <button className="btn ghost sm" disabled={busy} onClick={() => go(f, { status: "rejected", given: null })} title="It is not real: no such room, unit or point."><X size={13} /> Reject</button>
        </div>
      </div>
    );
  }
  return (
    <div className={`card q-card${on ? " on" : ""}`}>
      <div>{ask.q}</div>
      <div className="row xs mute" style={{ gap: 8 }}>
        {src}<Method m={f.method} /><Confidence value={f.conf} />
        {shownProposed != null && shownProposed !== "" && typeof shownProposed !== "object" && <span>proposed: <b className="text">{String(shownProposed)}</b></span>}
      </div>
      <div className="row wrap" style={{ gap: 6 }}>
        {ask.field === "name" && (
          <>
            <input className="input" style={{ width: 240 }} placeholder="Name from the plan" value={typed} onChange={(e) => setTyped(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && typed.trim() && go(f, { status: "fixed", value: title(typed), field: "name" })} />
            <button className="btn sm" disabled={!typed.trim() || busy} onClick={() => go(f, { status: "fixed", value: title(typed), field: "name" })}>Save name</button>
          </>
        )}
        {ask.options.map((o, i) => (
          <button key={i} className="btn sm" disabled={busy} onClick={() => go(f, ask.field ? { status: "fixed", value: o.value, field: ask.field } : { status: "confirmed" })}>{o.label}</button>
        ))}
        {f.kind === "issue" ? (
          <>
            <button className="btn primary sm" disabled={busy} onClick={() => go(f, { status: "confirmed" })}><Check size={13} /> Noted</button>
            <button className="btn ghost sm" disabled={busy} onClick={() => go(f, { status: "rejected" })}>Not an issue</button>
          </>
        ) : (
          <>
            {!ask.options.length && <button className="btn primary sm" disabled={busy} onClick={() => go(f, { status: "confirmed" })}><Check size={13} /> Yes, keep it</button>}
            <button className="btn ghost sm" disabled={busy} onClick={() => go(f, { status: "rejected" })}><X size={13} /> Reject</button>
          </>
        )}
      </div>
    </div>
  );
}

// what was read ---------------------------------------------------------------------------------------------------

function Facts({ slug, step, base, onPick, sel }: { slug: string; step: string; base: string; onPick: (id: string) => void; sel?: string }) {
  const { data } = useQuery({ queryKey: ["facts", slug, step], queryFn: () => get<{ facts: Fact[]; kinds: Record<string, number> }>(`${base}/facts?step=${step}`) });
  const [kind, setKind] = useState("all");
  const [q, setQ] = useState("");
  const rows = useMemo(() => (data?.facts ?? []).filter((f) => (kind === "all" || f.kind === kind) && (!q || f.label.toLowerCase().includes(q.toLowerCase()))), [data, kind, q]);
  if (!data) return <Loading what="Reading the facts" />;
  if (!data.facts.length) return <div className="note">Nothing read from this step yet.</div>;
  return (
    <div className="col" style={{ gap: 6, minHeight: 0, height: "100%" }}>
      <div className="row wrap" style={{ gap: 4 }}>
        <button className={`chip${kind === "all" ? " on" : ""}`} onClick={() => setKind("all")}>All <span className="n">{data.facts.length}</span></button>
        {Object.entries(data.kinds).map(([k, n]) => <button key={k} className={`chip${kind === k ? " on" : ""}`} onClick={() => setKind(k)}>{KIND_NAME[k] ?? k} <span className="n">{n}</span></button>)}
        <span className="grow" />
        <div className="input-icon" style={{ width: 200 }}><Search size={13} /><input className="input" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Find a fact" /></div>
      </div>
      <div className="xs mute">A row opens its page and place in the document, and selects it in the building and the graph.</div>
      <div style={{ flex: 1, minHeight: 0, overflowY: "auto" }}>
        <table className="plain">
          <thead><tr><th>Fact</th><th>Kind</th><th>Where</th><th>How</th><th>Sure</th><th>Status</th></tr></thead>
          <tbody>
            {rows.slice(0, 600).map((f) => (
              <tr key={f.id} data-voice-row className={`click${f.id === sel ? " on" : ""}`} onClick={() => onPick(f.id)}>
                <td style={{ maxWidth: 320 }}><div className="ellipsis">{f.label}</div>{f.rules && <UsedRules refs={f.rules} compact />}</td>
                <td className="small mute">{KIND_NAME[f.kind] ?? f.kind}</td>
                <td className="small mute">{where(f)}</td>
                <td><Method m={f.method} /></td>
                <td><Confidence value={f.conf} /></td>
                <td><StatusBadge status={f.status} /></td>
              </tr>
            ))}
          </tbody>
        </table>
        {rows.length > 600 && <div className="xs mute" style={{ padding: 10 }}>Showing 600 of {rows.length.toLocaleString()}. Filter by kind or name.</div>}
      </div>
    </div>
  );
}

// review and finish -----------------------------------------------------------------------------------------------

function Finish({ b, base, slug, set, onPick, sel }: { b: Building; base: string; slug: string; set: (b: Building) => void; onPick: (id: string) => void; sel: Fact | null }) {
  const nav = useNavigate();
  const qc = useQueryClient();
  const { toast } = useApp();
  const refresh = () => { qc.invalidateQueries({ queryKey: ["setup", slug] }); qc.invalidateQueries({ queryKey: ["questions", slug] }); };
  const { data: score } = useQuery({
    queryKey: ["score", slug, b.updated], enabled: !!b.review.answer_key,
    queryFn: () => get<{ answer_key: string | null; rows: { measure: string; what: string; machine: number; "with you": number; "out of": number }[] }>(`${base}/score`),
  });
  // publishing streams its stages (facts to nodes, what each sequence controls, writing the graph) and its model calls
  const run = useStages();
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState<string | null>(null);
  const [show, setShow] = useState(false); // the finish animation over the dimmed page (FinishShow)
  const [made, setMade] = useState<string | null>(null);
  const finish = async () => {
    setBusy(true);
    setFailed(null);
    setMade(null);
    setShow(true);
    run.reset();
    try {
      const r = await stream<{ project: string; building: Building }>(`${base}/finish/stream`, {}, run.on);
      set(r.building);
      ["projects", "project", "tree", "review", "documents", "cost", "outputs", "iolist"].forEach((k) => qc.invalidateQueries({ queryKey: [k] }));
      toast(b.published ? `${b.name}: published again as revision ${r.building.published?.revision ?? ""}.` : `${b.name} is a project now.`);
      setMade(r.project);
    } catch (e) {
      setFailed((e as Error).message);
      toast(`Could not finish: ${(e as Error).message}`);
    } finally {
      setBusy(false);
    }
  };
  const r = b.review;
  const read = b.steps.filter((s) => s.done).length;
  const { data: cost } = useBuildingCost(slug); // D1: the setup's model cost so far
  return (
    <div className="col" style={{ gap: 16 }}>
      <div><h3 style={{ margin: 0 }}>Review and finish</h3><p className="mute small" style={{ margin: "4px 0 0" }}>Finishing turns what was read into the building's knowledge graph, then builds its point schedule and every deliverable. Open questions stay in Review, and you can read more documents later.</p></div>
      <div className="kpis">
        <div className="kpi"><small>Steps read</small><b className="num">{read} of {b.steps.length}</b></div>
        <div className="kpi"><small>Facts</small><b className="num">{r.facts.toLocaleString()}</b></div>
        <div className="kpi"><small>Confirmed</small><b className="num">{r.confirmed.toLocaleString()}</b></div>
        <div className="kpi"><small>Questions open</small><b className="num" style={{ color: r.open_questions ? "var(--warn)" : undefined }}>{r.open_questions.toLocaleString()}</b></div>
        <div className="kpi"><small>Rejected</small><b className="num">{r.rejected.toLocaleString()}</b></div>
        <div className="kpi"><small>Model cost</small><b className="num">{cost ? cost.cost : "…"}</b></div>
      </div>
      {cost && <div className="row xs mute" style={{ gap: 6, marginTop: -8 }}>{cost.summary} so far, every step and the agent included. <CostButton c={cost} label="by step" /></div>}
      {score && score.rows.length > 0 && (
        <div className="card">
          <div className="card-head"><b>Against the checked answers</b><span className="xs mute">{score.answer_key}</span></div>
          <table className="plain">
            <thead><tr><th>Measure</th><th className="num">Reader alone</th><th className="num">With your answers</th><th className="num">Out of</th></tr></thead>
            <tbody>
              {score.rows.map((x) => (
                <tr key={x.measure} title={x.what}>
                  <td>{x.measure}<div className="xs mute">{x.what}</div></td>
                  <td className="num">{x.machine}</td><td className="num">{x["with you"]}</td><td className="num mute">{x["out of"]}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <div className="row">
        <button className="btn primary" disabled={!read || busy} onClick={finish}>
          {busy ? <Spinner size={14} /> : <Check size={15} />} {b.published ? "Publish again" : "Finish: make it a project"}
        </button>
        {b.published && <button className="btn" onClick={() => nav(`/p/${b.published!.project}/twin`)}>Open the project</button>}
        {!read && <span className="small mute">Read at least one document first.</span>}
        {b.published && <span className="small mute">Published {fmtWhen(b.published.at)} · revision {b.published.revision}</span>}
      </div>
      {failed && <div className="note bad"><AlertTriangle size={15} /><span>Finishing stopped: {failed}. Nothing was half written: the graph is written in one transaction. Try again; if it fails again the log says where.</span></div>}
      {(busy || run.stages.length > 0) && <StageList stages={run.stages} live={busy} title="Making the project" />}
      {show && (
        <FinishShow name={b.name} plan={run.plan} stages={run.stages} live={busy} failed={failed} project={made}
          onOpen={() => { setShow(false); if (made) nav(`/p/${made}/twin`); }} onClose={() => setShow(false)} />
      )}
      {r.open_questions > 0 && <Questions slug={slug} base={base} refresh={refresh} onPick={onPick} first={sel?.id} />}
      {r.waiting > 0 && <Waiting slug={slug} onPick={onPick} refresh={refresh} />}
      <SpotReport slug={slug} />
      {read > 0 && <div className="row"><DownloadGraph slug={slug} /></div>}
    </div>
  );
}
