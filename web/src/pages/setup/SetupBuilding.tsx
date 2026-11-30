// One building in the guided setup: where it is, then one step per kind of document, then review and finish.
// Each document step: add the files (or the example's), read them (the reader's log streams), answer what it asks.
import { useEffect, useMemo, useRef, useState } from "react";
import { useNavigate, useParams } from "react-router";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, Check, CheckCheck, CircleDot, FileUp, MapPin, Play, RotateCcw, Search, Target, Trash2, Undo2, X } from "lucide-react";
import { ApiError, enc, get, send, stream, upload } from "../../api/client";
import type { Building, Fact, SetupStep } from "../../api/types";
import { useApp, usePublishScreen } from "../../state";
import { Confidence, ErrorNote, Loading, Method, Spinner, StatusBadge, fmtBytes, fmtWhen } from "../../ui";
import { type Ask, useSaveAsRule } from "../../memory/api";
import { SaveAsRule } from "../../memory/SaveAsRule";
import { UsedRules } from "../../memory/UsedRules";
import "../../memory/memory.css";
import { CostButton, StepCost, useBuildingCost } from "../../costs/Cost";

type Place = { address: string; lat: number; lng: number; provider: string; kind: string; components: Record<string, string> };

const where = (f: Fact) => {
  const s = f.src;
  if (!s) return "";
  return `${s.sheet || s.file || ""}${s.page != null ? ` p${s.page + 1}` : ""}`;
};

export function SetupBuilding() {
  const { slug = "", step } = useParams();
  const nav = useNavigate();
  const qc = useQueryClient();
  const { toast } = useApp();
  const key = ["setup", slug];
  const { data: b, error, isLoading } = useQuery({ queryKey: key, queryFn: () => get<Building>(`/api/setup/${enc(slug)}`) });
  const base = `/api/setup/${enc(slug)}`;
  const set = (x: Building) => qc.setQueryData(key, x);
  const refresh = () => { qc.invalidateQueries({ queryKey: key }); qc.invalidateQueries({ queryKey: ["questions", slug] }); qc.invalidateQueries({ queryKey: ["facts", slug] }); };

  const current = step ?? (b ? (!b.location ? "locate" : b.steps.find((s) => !s.done)?.id ?? "review") : "locate");
  const stepTitle = current === "locate" ? "Where it is" : current === "review" ? "Review and finish" : b?.steps.find((s) => s.id === current)?.title ?? current;
  usePublishScreen({ page: "Add_building", title: b ? `Add a building · ${b.name}` : "Add a building", setup_step: { kind: "setup_step", id: current, label: stepTitle } });

  const reset = useMutation({
    mutationFn: () => send<Building>("POST", `${base}/reset`),
    onSuccess: (x) => { set(x); refresh(); toast("Started over: uploads, facts and answers are gone."); nav(`/setup/${slug}`); },
  });

  if (error) return <div className="page"><ErrorNote error={error} /></div>;
  if (isLoading || !b) return <Loading what="Opening the building" />;
  const rail: { id: string; n: number; title: string; done: boolean; sub: string; warn?: boolean }[] = [
    { id: "locate", n: 0, title: "Where it is", done: !!b.location, sub: b.location ? b.location.address.split(",").slice(0, 2).join(",") : "Find it on a map" },
    ...b.steps.map((s) => ({ id: s.id, n: s.n, title: s.title, done: s.done, warn: s.stale.length > 0,
      sub: s.done ? `${s.facts} facts${s.questions ? ` · ${s.questions} to answer` : ""}` : s.files.length ? "Ready to read" : "Not added yet" })),
    { id: "review", n: b.steps.length + 1, title: "Review and finish", done: !!b.published, sub: b.published ? "Published" : `${b.review.open_questions} questions open` },
  ];
  const doc = b.steps.find((s) => s.id === current);

  return (
    <div className="page" style={{ display: "flex", gap: 18, alignItems: "flex-start" }}>
      <aside className="card" style={{ width: 250, flex: "none", padding: 10, position: "sticky", top: 0 }}>
        <div style={{ padding: "6px 8px 10px" }}>
          <b>{b.name}</b>
          {b.example && <div className="xs mute">Example project · {b.example.owner}</div>}
        </div>
        <nav className="col" style={{ gap: 2 }} aria-label="Setup steps">
          {rail.map((r) => (
            <button key={r.id} className={`step-item${r.id === current ? " on" : ""}`} onClick={() => nav(`/setup/${slug}/${r.id}`)}>
              <span className={`step-n${r.done ? " done" : ""}${r.warn ? " warn" : ""}`}>{r.done ? <Check size={12} /> : r.n || <MapPin size={12} />}</span>
              <span className="col" style={{ gap: 0, minWidth: 0 }}>
                <span className="ellipsis">{r.title}</span>
                <span className="xs mute ellipsis">{r.warn ? "Changed: read again" : r.sub}</span>
              </span>
            </button>
          ))}
        </nav>
        <div className="row" style={{ padding: "10px 6px 2px", borderTop: "1px solid var(--line)", marginTop: 8 }}>
          <button className="btn ghost sm" onClick={() => confirm("Start over? Uploads, facts and answers go.") && reset.mutate()}><RotateCcw size={13} /> Start over</button>
        </div>
      </aside>
      <div className="grow" style={{ minWidth: 0 }}>
        {current === "locate" && <Locate b={b} base={base} onDone={(x) => { set(x); nav(`/setup/${slug}/${x.steps[0].id}`); }} />}
        {doc && <DocStep key={doc.id} b={b} s={doc} base={base} slug={slug} set={set} refresh={refresh}
          next={() => { const i = b.steps.findIndex((s) => s.id === doc.id); nav(`/setup/${slug}/${b.steps[i + 1]?.id ?? "review"}`); }} />}
        {current === "review" && <Finish b={b} base={base} slug={slug} set={set} />}
      </div>
    </div>
  );
}

// where it is -----------------------------------------------------------------------------------------------------

function Map({ lat, lng }: { lat: number; lng: number }) {
  const d = 0.004;
  const src = `https://www.openstreetmap.org/export/embed.html?bbox=${lng - d * 1.6},${lat - d},${lng + d * 1.6},${lat + d}&layer=mapnik&marker=${lat},${lng}`;
  return <iframe title="Map" src={src} style={{ width: "100%", height: 300, border: 0, borderRadius: "var(--r)", background: "var(--sunken)" }} loading="lazy" />;
}

function Locate({ b, base, onDone }: { b: Building; base: string; onDone: (b: Building) => void }) {
  const [q, setQ] = useState(b.location?.address ?? (b.address || b.name));
  const [places, setPlaces] = useState<Place[] | null>(null);
  const [pick, setPick] = useState<Place | null>(b.location ?? null);
  const find = useMutation({ mutationFn: () => get<{ provider: string; places: Place[] }>(`${base}/locate?q=${enc(q)}`), onSuccess: (r) => { setPlaces(r.places); r.places[0] && setPick(r.places[0]); } });
  const save = useMutation({ mutationFn: (p: Place) => send<Building>("POST", `${base}/location`, { location: p }), onSuccess: onDone });
  return (
    <div className="col" style={{ gap: 14 }}>
      <div><h2>Where is the building?</h2><p className="mute small">The address places it on the map, and names the project. Search by address or by the building's name.</p></div>
      <form className="row" style={{ gap: 8 }} onSubmit={(e) => { e.preventDefault(); q.trim() && find.mutate(); }}>
        <div className="input-icon grow"><Search size={14} /><input className="input" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Address or building name" autoFocus /></div>
        <button className="btn" disabled={find.isPending}>{find.isPending ? <Spinner size={14} /> : "Find"}</button>
      </form>
      {find.error && <ErrorNote error={find.error} />}
      {places && !places.length && <div className="note">No place found. Try the street address.</div>}
      {places && places.length > 0 && (
        <div className="card">
          {places.slice(0, 6).map((p, i) => (
            <button key={i} className={`pop-item${pick === p ? " on" : ""}`} onClick={() => setPick(p)}>
              <div>{p.address}<small>{p.kind || p.provider}</small></div>
            </button>
          ))}
        </div>
      )}
      {pick && <Map lat={pick.lat} lng={pick.lng} />}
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

function DocStep({ b, s, base, slug, set, refresh, next }: {
  b: Building; s: SetupStep; base: string; slug: string; set: (b: Building) => void; refresh: () => void; next: () => void;
}) {
  const { toast } = useApp();
  const qc = useQueryClient();
  const [log, setLog] = useState<string[] | null>(null);
  const [reading, setReading] = useState(false);
  const [drag, setDrag] = useState(false);
  const input = useRef<HTMLInputElement>(null);
  const logBox = useRef<HTMLDivElement>(null);
  const sb = `${base}/steps/${s.id}`;
  useEffect(() => { logBox.current?.scrollTo(0, logBox.current.scrollHeight); }, [log]);

  const read = async () => {
    setReading(true);
    setLog([]);
    try {
      const r = await stream<{ facts: number; building: Building }>(`${sb}/read`, {}, (ev, d) => ev === "log" && setLog((l) => [...(l ?? []), d.line]));
      set(r.building);
      refresh();
      toast(`Read: ${r.facts.toLocaleString()} facts.`);
    } catch (e) {
      toast(`Reading failed: ${(e as Error).message}`);
    } finally {
      setReading(false);
      qc.invalidateQueries({ queryKey: ["cost", slug] }); // what this reading cost (D1)
    }
  };
  const add = useMutation({
    mutationFn: (files: File[]) => upload<{ building: Building }>(`${sb}/files`, files),
    onSuccess: (r) => { set(r.building); read(); },
    onError: (e) => toast(e instanceof ApiError ? e.message : `Could not add: ${(e as Error).message}`),
  });
  const example = useMutation({
    mutationFn: () => send<{ building: Building }>("POST", `${sb}/example`),
    onSuccess: (r) => { set(r.building); read(); },
    onError: (e) => toast((e as Error).message),
  });
  const remove = useMutation({
    mutationFn: (name: string) => send<Building>("DELETE", `${sb}/files/${enc(name)}`),
    onSuccess: (x) => { set(x); refresh(); },
  });
  const ex = s.example && "name" in s.example ? s.example : null;
  const busy = reading || add.isPending || example.isPending;
  const shown = log ?? (s.log.length ? s.log : null);

  return (
    <div className="col" style={{ gap: 16 }}>
      <div>
        <div className="xs mute" style={{ textTransform: "uppercase", letterSpacing: "var(--track-caps)", fontWeight: 500 }}>Step {s.n}</div>
        <h2>{s.title}</h2>
        <p className="mute small" style={{ maxWidth: 720 }}>{s.ask}{/[.?!]$/.test(s.ask.trim()) ? "" : "."} It looks for {s.looks_for}; it builds {s.builds}.</p>
        {s.needs.length > 0 && <p className="xs mute">Reads best after: {s.needs.join(", ")}.</p>}
        {(s.done || s.files.length > 0) && <StepCost building={slug} step={s.id} files={s.files.length} />}
      </div>

      {s.stale.length > 0 && (
        <div className="note warn"><AlertTriangle size={15} /><div className="grow">Something this step depends on changed ({s.stale.join(", ")}). Read it again so its facts match.</div>
          <button className="btn sm" onClick={read} disabled={busy}>Read again</button></div>
      )}

      <div
        className={`drop${drag ? " on" : ""}`}
        onDragOver={(e) => { e.preventDefault(); setDrag(true); }}
        onDragLeave={() => setDrag(false)}
        onDrop={(e) => { e.preventDefault(); setDrag(false); e.dataTransfer.files.length && add.mutate([...e.dataTransfer.files]); }}
      >
        <input ref={input} type="file" multiple hidden accept={s.types.map((t) => "." + t).join(",")} onChange={(e) => { e.target.files?.length && add.mutate([...e.target.files]); e.target.value = ""; }} />
        {s.files.length > 0 ? (
          <div className="col" style={{ gap: 4, width: "100%" }}>
            {s.files.map((f) => (
              <div key={f.name} className="row" style={{ gap: 8 }}>
                <FileUp size={15} className="mute" /><span className="ellipsis grow">{f.name}</span>
                <span className="xs mute">{fmtBytes(f.size)} · {fmtWhen(f.added)}</span>
                <button className="btn icon ghost sm" title="Remove: the step is read again without it" disabled={busy} onClick={() => remove.mutate(f.name)}><Trash2 size={14} /></button>
              </div>
            ))}
            <div className="row" style={{ marginTop: 6 }}>
              <button className="btn sm" onClick={() => input.current?.click()} disabled={busy}>Add another</button>
              <button className="btn sm" onClick={read} disabled={busy}>{reading ? <Spinner size={14} /> : <Play size={14} />} {s.done ? "Read again" : "Read"}</button>
            </div>
          </div>
        ) : (
          <div className="col" style={{ alignItems: "center", gap: 8, textAlign: "center" }}>
            <FileUp size={24} className="mute" />
            <div>Drop {s.types.map((t) => t.toUpperCase()).join(" or ")} files here, or <button className="link" onClick={() => input.current?.click()}>choose them</button>.</div>
            {ex && (
              <div className="col" style={{ alignItems: "center", gap: 6, marginTop: 6 }}>
                <div className="small mute">The example has <b>{ex.name}</b>: {ex.what}{ex.stand_in ? ` (${ex.stand_in})` : ""}</div>
                <button className="btn primary sm" disabled={busy || !ex.ready} onClick={() => example.mutate()} title={ex.ready ? "" : "The file is not on this server"}>
                  {example.isPending ? <Spinner size={14} /> : <Play size={14} />} Use this document
                </button>
              </div>
            )}
            {s.example && "missing" in s.example && <div className="small mute">{s.example.missing}</div>}
          </div>
        )}
      </div>

      {shown && shown.length > 0 && (
        <div className="card">
          <div className="card-head"><b className="row" style={{ gap: 6 }}>{reading ? <Spinner size={14} /> : <CircleDot size={14} className="mute" />} What the reader did</b>
            {s.read_at && !reading && <span className="xs mute">{fmtWhen(s.read_at)}</span>}</div>
          <div ref={logBox} className="log">{shown.map((l, i) => <div key={i}>{l}</div>)}</div>
        </div>
      )}

      {s.done && !reading && <Questions slug={slug} step={s.id} base={base} refresh={refresh} />}
      {s.done && !reading && <Facts slug={slug} step={s.id} base={base} />}
      {s.done && !reading && <div className="row"><button className="btn primary" onClick={next}>Next step</button>{b.review.open_questions > 0 && <span className="small mute">{b.review.open_questions} questions open across the building. You can answer them later.</span>}</div>}
    </div>
  );
}

// questions -------------------------------------------------------------------------------------------------------

function Questions({ slug, step, base, refresh }: { slug: string; step?: string; base: string; refresh: () => void }) {
  const { toast } = useApp();
  const key = ["questions", slug, step ?? "all"];
  const { data } = useQuery({ queryKey: key, queryFn: () => get<{ questions: Fact[]; answered: Fact[] }>(`${base}/questions${step ? `?step=${step}` : ""}`) });
  const [said, setSaid] = useState<string | null>(null);
  const [page, setPage] = useState(0);
  const rule = useSaveAsRule(); // the same answer given twice: "Save this as a rule?" (D5)
  const answer = useMutation({
    mutationFn: ({ f, body }: { f: Fact; body: Record<string, unknown> }) => send<{ fact: Fact; spot_right: boolean | null; asks?: Ask[] }>("POST", `${base}/facts/${enc(f.id)}/answer`, body),
    onSuccess: (r, { f, body }) => {
      rule.take(r.asks);
      if (f.ask?.spot && !body.skipped && body.status !== "undo") {
        const s = f.ask.said;
        setSaid(r.spot_right ? `${f.label}: the reader said ${s} too.` : r.spot_right === null ? `${f.label}: you rejected it; the reader had ${s}.` : `${f.label}: the reader said ${s}. Your answer is kept and counts as a miss for the reader.`);
      }
      refresh();
    },
    onError: (e) => toast((e as Error).message),
  });
  const all = useMutation({
    mutationFn: () => send<{ confirmed: number }>("POST", `${base}/questions/accept-all${step ? `?step=${step}` : ""}`),
    onSuccess: (r) => { toast(`Confirmed ${r.confirmed} suggestions.`); refresh(); },
  });
  if (!data) return null;
  const qs = data.questions;
  const spots = qs.filter((f) => f.ask?.spot).length;
  const PER = 8;
  const pg = Math.min(page, Math.max(0, Math.ceil(qs.length / PER) - 1));
  const go = (f: Fact, body: Record<string, unknown>) => answer.mutate({ f, body });

  return (
    <section className="col" style={{ gap: 8 }}>
      <div className="row">
        <h3 className="grow">{qs.length ? `Needs you · ${qs.length}` : "Nothing to answer here"}</h3>
        {qs.length > spots && <button className="btn ghost sm" disabled={all.isPending} onClick={() => all.mutate()} title="Confirm what the reader proposed for every open question here. Spot checks stay."><CheckCheck size={14} /> Accept every suggestion</button>}
      </div>
      <SaveAsRule asks={rule.asks} onDone={rule.done} />
      {spots > 0 && <div className="xs mute"><Target size={12} /> {spots} are spot checks: facts the reader was sure of, asked blind to measure it. Its answer shows after yours.</div>}
      {said && <div className="note accent"><Target size={15} /><span className="grow">{said}</span><button className="btn icon ghost sm" onClick={() => setSaid(null)}><X size={14} /></button></div>}
      {!qs.length && <div className="note good"><Check size={15} /> {data.answered.length} answered.</div>}
      {qs.slice(pg * PER, (pg + 1) * PER).map((f) => <QuestionCard key={f.id} f={f} go={go} busy={answer.isPending} />)}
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

function QuestionCard({ f, go, busy }: { f: Fact; go: (f: Fact, body: Record<string, unknown>) => void; busy: boolean }) {
  const ask = f.ask!;
  const [typed, setTyped] = useState("");
  const [choice, setChoice] = useState<number | "">("");
  const proposed = ask.field ? f.data[ask.field] : null;
  const shownProposed = Array.isArray(proposed) ? `${proposed.length} units` : proposed;
  const title = (v: string) => v.trim().slice(0, 60).replace(/\b\w/g, (c) => c.toUpperCase());

  if (ask.spot) {
    return (
      <div className="card q-card">
        <div className="row" style={{ gap: 6 }}><Target size={15} color="var(--accent)" /><span>{ask.q}</span></div>
        <div className="xs mute">{where(f)} · spot check: answer from the document; the reader's answer shows after yours</div>
        <div className="row wrap" style={{ gap: 6 }}>
          {ask.field === "name" ? (
            <>
              <input className="input" style={{ width: 240 }} placeholder="Name on the plan" value={typed} onChange={(e) => setTyped(e.target.value)} />
              <button className="btn primary sm" disabled={!typed.trim() || busy} onClick={() => go(f, { status: "fixed", given: typed.trim().slice(0, 60) })}>Save</button>
            </>
          ) : ask.options.length > 5 ? (
            <>
              <select className="input" style={{ width: 300 }} value={choice} onChange={(e) => setChoice(e.target.value === "" ? "" : Number(e.target.value))}>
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
    <div className="card q-card">
      <div>{ask.q}</div>
      <div className="row xs mute" style={{ gap: 8 }}>
        <span>{where(f)}</span><Method m={f.method} /><Confidence value={f.conf} />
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

function Facts({ slug, step, base }: { slug: string; step: string; base: string }) {
  const { data } = useQuery({ queryKey: ["facts", slug, step], queryFn: () => get<{ facts: Fact[]; kinds: Record<string, number> }>(`${base}/facts?step=${step}`) });
  const [kind, setKind] = useState("all");
  const rows = useMemo(() => (data?.facts ?? []).filter((f) => kind === "all" || f.kind === kind), [data, kind]);
  if (!data || !data.facts.length) return null;
  return (
    <details className="card">
      <summary className="card-head" style={{ cursor: "pointer" }}><b>What it read · {data.facts.length.toLocaleString()} facts</b></summary>
      <div className="row wrap" style={{ gap: 4, padding: "0 14px 8px" }}>
        <button className={`chip${kind === "all" ? " on" : ""}`} onClick={() => setKind("all")}>All</button>
        {Object.entries(data.kinds).map(([k, n]) => <button key={k} className={`chip${kind === k ? " on" : ""}`} onClick={() => setKind(k)}>{k} <span className="n">{n}</span></button>)}
      </div>
      <div style={{ maxHeight: 420, overflowY: "auto" }}>
        <table className="plain">
          <thead><tr><th>Fact</th><th>Kind</th><th>Where</th><th>How</th><th>Sure</th><th>Status</th></tr></thead>
          <tbody>
            {rows.slice(0, 400).map((f) => (
              <tr key={f.id}>
                <td style={{ maxWidth: 320 }}><div className="ellipsis">{f.label}</div>{f.rules && <UsedRules refs={f.rules} compact />}</td>
                <td className="small mute">{f.kind}</td>
                <td className="small mute">{where(f)}</td>
                <td><Method m={f.method} /></td>
                <td><Confidence value={f.conf} /></td>
                <td><StatusBadge status={f.status} /></td>
              </tr>
            ))}
          </tbody>
        </table>
        {rows.length > 400 && <div className="xs mute" style={{ padding: 10 }}>Showing 400 of {rows.length.toLocaleString()}.</div>}
      </div>
    </details>
  );
}

// review and finish -----------------------------------------------------------------------------------------------

function Finish({ b, base, slug, set }: { b: Building; base: string; slug: string; set: (b: Building) => void }) {
  const nav = useNavigate();
  const qc = useQueryClient();
  const { toast } = useApp();
  const refresh = () => { qc.invalidateQueries({ queryKey: ["setup", slug] }); qc.invalidateQueries({ queryKey: ["questions", slug] }); };
  const { data: score } = useQuery({
    queryKey: ["score", slug, b.updated], enabled: !!b.review.answer_key,
    queryFn: () => get<{ answer_key: string | null; rows: { measure: string; what: string; machine: number; "with you": number; "out of": number }[] }>(`${base}/score`),
  });
  const finish = useMutation({
    mutationFn: () => send<{ project: string; building: Building }>("POST", `${base}/finish`),
    onSuccess: (r) => {
      set(r.building);
      ["projects", "project", "tree", "review", "documents"].forEach((k) => qc.invalidateQueries({ queryKey: [k] }));
      toast(`${b.name} is a project now.`);
      nav(`/p/${r.project}/twin`);
    },
    onError: (e) => toast(`Could not finish: ${(e as Error).message}`),
  });
  const r = b.review;
  const read = b.steps.filter((s) => s.done).length;
  const { data: cost } = useBuildingCost(slug); // D1: the setup's model cost so far
  return (
    <div className="col" style={{ gap: 16 }}>
      <div><h2>Review and finish</h2><p className="mute small">Finishing turns what was read into the building's knowledge graph. Open questions stay in Review, and you can read more documents later.</p></div>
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
          <div className="card-head"><b>Against the answer key</b><span className="xs mute">{score.answer_key}</span></div>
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
      {r.open_questions > 0 && <Questions slug={slug} base={base} refresh={refresh} />}
      <div className="row">
        <button className="btn primary" disabled={!read || finish.isPending} onClick={() => finish.mutate()}>
          {finish.isPending ? <Spinner size={14} /> : <Check size={15} />} {b.published ? "Publish again" : "Finish: make it a project"}
        </button>
        {b.published && <button className="btn" onClick={() => nav(`/p/${b.published!.project}/twin`)}>Open the project</button>}
        {!read && <span className="small mute">Read at least one document first.</span>}
        {b.published && <span className="small mute">Published {fmtWhen(b.published.at)} · revision {b.published.revision}</span>}
      </div>
    </div>
  );
}
