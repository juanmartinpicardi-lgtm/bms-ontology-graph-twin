// A 3D viewer (equipment or plant page, served by the API) in the shell: the frame, the shell's own controls for every
// mode, the point drawer with provenance and the scenario player. Controls only send commands (channel.ts), so a
// voice command or the agent changing the view shows here too.
import { Fragment, useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { SourceLink, hasDoc } from "../viewers/Source";
import { useNavigate } from "react-router";
import { useQuery } from "@tanstack/react-query";
import {
  Box, ChevronLeft, ChevronRight, Eye, FlaskConical, Layers, ListTree, MessageSquare, Pause, Play, Scissors, SkipBack, Tag, Waves, X,
  PanelTopOpen,
} from "lucide-react";
import { get, pp } from "../api/client";
import type { NodeDetail } from "../api/types";
import { useApp } from "../state";
import { Confidence, ErrorNote, Method, Spinner, StatusBadge } from "../ui";
import { useViewerChannel, type PickedPoint, type ViewState, type ViewerEvent } from "./channel";
import * as pool from "./pool";
import "./viewer3d.css";
import { shortPath, sourceText } from "../pages/project/Prov";

export type ViewPreset = { key: string; label: string; title?: string };
export const EQUIPMENT_VIEWS: ViewPreset[] = [
  { key: "hero", label: "Hero" }, { key: "front", label: "Front" }, { key: "top", label: "Top" },
  { key: "side", label: "Side" }, { key: "back", label: "Back" }, { key: "iso", label: "Iso" },
];
export const PLANT_VIEWS: ViewPreset[] = [
  { key: "hero", label: "Plant", title: "The whole plant from the front and above" }, { key: "top", label: "Plan" },
  { key: "front", label: "Front" }, { key: "air", label: "Air side", title: "The AHU and the terminals it feeds" },
  { key: "water", label: "Water side" },
];
const SPEEDS = [0.5, 1, 4, 16];
// The render quality levels (equipment3d/core.js QUALITY), each with what it means, for the picker's tooltip (item 11).
const QUALITY: [string, string][] = [
  ["auto", "starts at high and steps down while the view drops under 55 fps, so it holds 60"],
  ["ultra", "screen resolution, ambient occlusion (soft shading where parts meet), glow and soft shadows: the heaviest"],
  ["high", "screen resolution, smooth edges (4x multisampling), glow and soft shadows: the default"],
  ["medium", "up to 1.5x resolution, smooth edges and shadows, no glow"],
  ["low", "1x resolution, no shadows or glow: for a slow machine"],
];
const QUALITY_TIP = `Render quality\n${QUALITY.map(([k, v]) => `${k}: ${v}`).join("\n")}`;
const clock = (s: number) => `${Math.floor(s / 60)}:${String(Math.round(s) % 60).padStart(2, "0")}`;

export function Viewer3D({ src, title, project, views, scenarioQuery, onSelect, onOpenEquipment, toolbar, variant, keep, partNav, pointDrawer }: {
  src: string;                       // the viewer page; ?shell=1 is added here
  title: string;
  project: string;
  views: ViewPreset[];
  scenarioQuery?: string | null;     // "equip=<id>" or "system=<id>": which system tests may play here
  onSelect?: (e: ViewerEvent & { event: "select" }) => void;
  onOpenEquipment?: (id: string) => void;
  toolbar?: ReactNode;               // the page's own buttons, top right
  variant?: "plant";                 // the plant page keeps a unit strip along the bottom
  keep?: boolean;                    // keep the viewer warm when the page closes, and use a warm one (pool.ts)
  partNav?: boolean;                 // a strip of the unit's parts along the bottom: open one to see it alone, with its points
  pointDrawer?: (point: PickedPoint, close: () => void) => ReactNode; // the picked point's panel, when it is not a project's node
}) {
  const frame = useRef<HTMLIFrameElement | null>(null);
  const host = useRef<HTMLDivElement>(null);
  const att = useRef<pool.Attached | null>(null);
  const url = pool.withShell(src);
  // The theme is not a reason to reload: the unit and plant viewers re-theme when their <html data-theme> changes, so
  // a theme switch (or its Undo) is handed to the open frame instead (ux-review F18). Any other change reloads.
  const theme = new URLSearchParams(url.split("?")[1] ?? "").get("theme");
  const page = url.replace(/([?&])theme=[^&]*&?/, "$1").replace(/[?&]$/, "");
  const urlNow = useRef(url);
  urlNow.current = url;
  const [loaded, setLoaded] = useState(false);
  // The frame is made here, not in JSX, so a warm one (preloaded, or kept from the last visit) can be moved in alive.
  // Layout effect: it is in place before the channel below looks for it, and goes back before the page is removed.
  useLayoutEffect(() => {
    const a = pool.attach(urlNow.current, host.current!, title, !!keep);
    att.current = a;
    frame.current = a.frame;
    setLoaded(a.loaded());
    const on = () => setLoaded(true);
    a.frame.addEventListener("load", on);
    return () => {
      a.frame.removeEventListener("load", on);
      if (att.current === a) att.current = null;
      frame.current = null;
      a.detach();
    };
  }, [page, title, keep]); // eslint-disable-line react-hooks/exhaustive-deps -- the theme goes by the effect below
  useEffect(() => {
    try {
      const root = frame.current?.contentDocument?.documentElement;
      if (theme && root && root.dataset.theme !== theme) root.dataset.theme = theme;
    } catch { /* another origin: it keeps the theme it opened with */ }
  }, [theme]);
  const [point, setPoint] = useState<PickedPoint | null>(null);
  const { patchScreen } = useApp();
  const ch = useViewerChannel(frame, {
    title, src: page, onOpenEquipment, readyNow: () => att.current?.ready() ?? null,
    onEvent: (e) => {
      if (e.event !== "select") return;
      if (e.point) {
        setPoint(e.point);
        patchScreen({ selection: [{ kind: "point", id: e.point.id, label: e.point.label || e.point.id }] });
      }
      onSelect?.(e);
    },
  });
  useEffect(() => { setPoint(null); }, [page]);
  const nav = usePartNav(!!partNav && ch.ready && ch.viewer === "equipment3d", page, ch.run);
  // Tell the view how much of it the bars cover (top bar, mode bar), so its camera presets frame the model in the
  // band between them at any size (item 10). Sent again whenever the box or the bars change size.
  const box = useRef<HTMLDivElement>(null);
  const bars = ch.ready && !!ch.state;
  useEffect(() => {
    const el = box.current;
    if (!el || !bars) return;
    const send = () => {
      const r = el.getBoundingClientRect();
      const top = el.querySelector(".v3d-top")?.getBoundingClientRect();
      const modes = [...el.querySelectorAll(".v3d-modes, .v3d-scen")].map((m) => m.getBoundingClientRect().top);
      const inset = { pm: "inset", top: top ? Math.round(top.bottom - r.top) : 0, bottom: modes.length ? Math.round(r.bottom - Math.min(...modes)) : 0 };
      frame.current?.contentWindow?.postMessage(inset, "*");
    };
    const ro = new ResizeObserver(send);
    ro.observe(el);
    el.querySelectorAll(".v3d-top, .v3d-modes, .v3d-scen").forEach((m) => ro.observe(m));
    send();
    return () => ro.disconnect();
  }, [bars, page, nav.parts.length]);
  const s = ch.state;
  // what the agent sees of the view (Screen.view)
  const summary = s && JSON.stringify({ viewer: ch.viewer, view: s.view, xray: s.xray, explode: s.explode, section: s.section.on ? s.section : false,
    flow: s.flow, playing: s.playing, scenario: s.scenario, playback: s.playback ? `${s.playback.title} on ${s.playback.unit}, step ${s.playback.step + 1} of ${s.playback.steps}` : null });
  useEffect(() => { if (summary) patchScreen({ view: JSON.parse(summary) }); }, [summary, patchScreen]);

  return (
    <div ref={box} className={`v3d${variant ? " v3d-" + variant : ""}${nav.parts.length ? " v3d-nav" : ""}`}>
      <div ref={host} className="v3d-frame" />
      {!ch.ready && (
        <div className="v3d-loading" role="status">
          <div className="skeleton skel-fill" />
          <div className="row"><Spinner /> {loaded ? "Drawing" : "Opening"} the {title.toLowerCase()}…</div>
        </div>
      )}
      {ch.ready && s && (
        <>
          <div className="v3d-top">
            <div className="seg v3d-glass" role="group" aria-label="Camera presets">
              {views.map((v) => (
                <button key={v.key} className={s.view === v.key ? "on" : ""} title={v.title} onClick={() => ch.run("set_view", { view: v.key })}>{v.label}</button>
              ))}
            </div>
            <span className="grow" />
            {toolbar}
            <div className="v3d-glass row" style={{ gap: 2, padding: 2 }}>
              <Toggle on={s.labels} onClick={() => ch.run("set_view", { labels: !s.labels })} title="Point pins (L)"><Tag size={14} /> Points</Toggle>
              {s.tags !== undefined && <Toggle on={!!s.tags} onClick={() => ch.run("set_view", { tags: !s.tags })} title="Unit and terminal tags"><Layers size={14} /> Tags</Toggle>}
              <Toggle on={s.flow} onClick={() => ch.run("set_view", { flow: !s.flow })} title="Animated flow in pipes and ducts"><Waves size={14} /> Flow</Toggle>
              <select className="v3d-select" aria-label="Quality" title={QUALITY_TIP}
                onChange={(e) => ch.run("set_view", { quality: e.target.value })} defaultValue="auto">
                {QUALITY.map(([q, what]) => <option key={q} value={q} title={what}>{q}</option>)}
              </select>
            </div>
          </div>

          <ModeBar s={s} run={ch.run} shift={nav.parts.length} />
          {scenarioQuery !== undefined && <ScenarioPlayer project={project} query={scenarioQuery} s={s} run={ch.run} />}
          {nav.parts.length > 0 && <PartNav nav={nav} run={ch.run} picked={point?.id ?? null} />}
          {point && (pointDrawer
            ? pointDrawer(point, () => { setPoint(null); ch.run("highlight", { clear: true }); })
            : <PointDrawer project={project} point={point} s={s} onClose={() => { setPoint(null); ch.run("highlight", { clear: true }); }} />)}
        </>
      )}
    </div>
  );
}

// --- part navigation: the unit's parts as a strip; one opened is shown alone, with the points on it -----------------
type Part = { name: string; points: string[]; subs: { name: string; points: string[] }[] };
type NavPoint = { id: string; label: string; cls: string | null; part: string | null; role: string | null };
type Run = (c: string, a?: Record<string, unknown>) => Promise<any>;
type Nav = { parts: Part[]; points: Map<string, NavPoint>; open: string | null; setOpen: (name: string | null) => void };
const SHORT: Record<string, string> = { vfd: "VFD", oa: "OA", ra: "RA", chw: "CHW", hw: "HW", cw: "CW", dx: "DX", ref: "ref." };
/** "supply_fan.vfd" -> "VFD", "outside_air_inlet" -> "Outside air inlet" */
export const partLabel = (name: string) => {
  const words = name.split(".").pop()!.split("_").map((w) => SHORT[w] ?? w).join(" ");
  return words.charAt(0).toUpperCase() + words.slice(1);
};

/** The parts and points of the unit on screen (the viewer's `parts` and `points` commands), read once it is drawn. */
function usePartNav(on: boolean, page: string, run: Run): Nav {
  const [parts, setParts] = useState<Part[]>([]);
  const [points, setPoints] = useState<Map<string, NavPoint>>(new Map());
  const [open, setOpenState] = useState<string | null>(null);
  useEffect(() => {
    setParts([]); setPoints(new Map()); setOpenState(null);
    if (!on) return;
    let live = true;
    Promise.all([run("parts"), run("points")]).then(([a, b]) => {
      if (!live || !a.ok || !b.ok) return;
      const all = a.result as { name: string; points: string[] }[];
      setParts(all.filter((x) => !x.name.includes(".")).map((x) => ({ ...x, subs: all.filter((y) => y.name.startsWith(x.name + ".")) })));
      setPoints(new Map((b.result as NavPoint[]).map((x) => [x.id, x])));
    });
    return () => { live = false; };
  }, [on, page, run]);
  const setOpen = useCallback((name: string | null) => {
    setOpenState(name);
    run("focus", name ? { part: name, pad: 0.35 } : {}); // nothing: every part back, the whole unit in view
  }, [run]);
  return { parts, points, open, setOpen };
}

function PartNav({ nav, run, picked }: { nav: Nav; run: Run; picked: string | null }) {
  const { parts, points, open, setOpen } = nav;
  const top = open ? parts.find((x) => x.name === open.split(".")[0]) : undefined;
  const ids = open === top?.name ? top?.points ?? [] : top?.subs.find((x) => x.name === open)?.points ?? [];
  // the values of the open part's points, read again while it is open (simulated, as the pins)
  const [values, setValues] = useState<Record<string, { text: string; state?: string } | null>>({});
  const key = ids.join("|");
  useEffect(() => {
    if (!key) { setValues({}); return; }
    let live = true;
    const read = () => run("values", { points: key.split("|") }).then((r) => { if (live && r.ok) setValues(r.result); });
    read();
    const t = window.setInterval(read, 2000);
    return () => { live = false; clearInterval(t); };
  }, [key, run]);
  const step = (d: number) => {
    const names = [null, ...parts.map((x) => x.name)];
    const i = names.indexOf(top?.name ?? null);
    setOpen(names[(i + d + names.length) % names.length]);
  };
  const strip = useRef<HTMLDivElement>(null);
  useEffect(() => { strip.current?.querySelector(".on")?.scrollIntoView({ block: "nearest", inline: "nearest" }); }, [open]);
  return (
    <>
      {top && (
        <aside className="v3d-part v3d-glass" aria-label="Part details">
          <div className="row" style={{ gap: 6 }}>
            <div className="grow" style={{ minWidth: 0 }}>
              <div className="xs mute">Part {parts.indexOf(top) + 1} of {parts.length}</div>
              <h3 className="ellipsis" style={{ margin: "1px 0 0", fontSize: "var(--fs-md)" }}>{partLabel(top.name)}</h3>
            </div>
            <button className="btn ghost icon sm" onClick={() => step(-1)} title="Previous part" aria-label="Previous part"><ChevronLeft size={15} /></button>
            <button className="btn ghost icon sm" onClick={() => step(1)} title="Next part" aria-label="Next part"><ChevronRight size={15} /></button>
            <button className="btn ghost icon sm" onClick={() => setOpen(null)} title="Back to the whole unit" aria-label="Back to the whole unit"><X size={15} /></button>
          </div>
          {top.subs.length > 0 && (
            <div className="row wrap" style={{ gap: 4, marginTop: 8 }}>
              <button className={`chip${open === top.name ? " on" : ""}`} onClick={() => setOpen(top.name)}>All of it <span className="n">{top.points.length}</span></button>
              {top.subs.map((x) => (
                <button key={x.name} className={`chip${open === x.name ? " on" : ""}`} onClick={() => setOpen(x.name)}>{partLabel(x.name)} <span className="n">{x.points.length}</span></button>
              ))}
            </div>
          )}
          <div className="panel-title" style={{ margin: "12px 0 4px" }}>{ids.length ? `${ids.length} point${ids.length === 1 ? "" : "s"} here` : "No point sits on this part"}</div>
          <div className="v3d-part-list">
            {ids.map((id) => {
              const pt = points.get(id);
              const v = values[id];
              return (
                <button key={id} className={`eq-row${picked === id ? " on" : ""}`} onClick={() => run("select", { point: id })} title="Show this point on the model">
                  <div className="row" style={{ gap: 8 }}>
                    <span className="ellipsis grow" style={{ minWidth: 0 }}>{pt?.label ?? id}</span>
                    {v?.text && <span className="mono xs nowrap" style={{ color: "var(--accent)" }}>{v.text}</span>}
                  </div>
                  <div className="xs mute ellipsis">{(pt?.cls ?? "no class").replace(/_/g, " ")}</div>
                </button>
              );
            })}
          </div>
          <div className="xs mute" style={{ marginTop: 8 }}>Values are simulated.</div>
        </aside>
      )}
      <div ref={strip} className="v3d-parts v3d-glass" role="tablist" aria-label="Parts of the unit">
        <button role="tab" aria-selected={!open} className={!open ? "on" : ""} onClick={() => setOpen(null)}><i>00</i>Whole unit</button>
        {parts.map((x, i) => (
          <button key={x.name} role="tab" aria-selected={top?.name === x.name} className={top?.name === x.name ? "on" : ""} onClick={() => setOpen(x.name)}
            title={`${partLabel(x.name)}: ${x.points.length} point${x.points.length === 1 ? "" : "s"}`}>
            <i>{String(i + 1).padStart(2, "0")}</i>{partLabel(x.name)}{x.points.length > 0 && <span className="n">{x.points.length}</span>}
          </button>
        ))}
      </div>
    </>
  );
}

function Toggle({ on, onClick, title, children }: { on: boolean; onClick: () => void; title?: string; children: ReactNode }) {
  return <button className={`v3d-tog${on ? " on" : ""}`} aria-pressed={on} onClick={onClick} title={title}>{children}</button>;
}

/** Explode, X-ray, section (axis, position, flip), play / pause, speed. */
function ModeBar({ s, run, shift = 0 }: { s: ViewState; run: (c: string, a?: Record<string, unknown>) => Promise<unknown>; shift?: number }) {
  // sliders send at most one command per frame; the viewer's answer (state) moves them back if it clamps
  const [explode, setExplode] = useState(s.explode);
  const [at, setAt] = useState(s.section.at);
  useEffect(() => setExplode(s.explode), [s.explode]);
  useEffect(() => setAt(s.section.at), [s.section.at]);
  // one command per 40 ms at most while dragging (a timer, not an animation frame: those stop in a hidden tab)
  const timer = useRef(0);
  const later = (f: () => void) => { clearTimeout(timer.current); timer.current = window.setTimeout(f, 40); };
  // The system test card and the point drawer sit above this bar, however tall it gets when it wraps: the bar says
  // where its top is (--modes-top on the view), and they keep clear of it (ux-review K4, the card over the toolbar)
  const bar = useRef<HTMLDivElement>(null);
  useLayoutEffect(() => {
    const el = bar.current, box = el?.parentElement;
    if (!el || !box) return;
    const place = () => box.style.setProperty("--modes-top", `${Math.round(box.clientHeight - el.offsetTop)}px`);
    place();
    const ro = new ResizeObserver(place);
    ro.observe(el);
    ro.observe(box);
    return () => ro.disconnect();
  }, [shift]); // the part strip under the bar moves it up
  return (
    <div ref={bar} className="v3d-modes v3d-glass" role="toolbar" aria-label="View modes">
      <label className="v3d-slider" title="Pull the parts apart (E)">
        <Box size={14} /> Explode
        <input type="range" min={0} max={100} value={Math.round(explode * 100)} aria-label="Explode"
          onChange={(e) => { const v = +e.target.value / 100; setExplode(v); later(() => run("explode", { amount: v })); }} />
      </label>
      <Toggle on={s.xray} onClick={() => run("xray", { on: !s.xray })} title="See through the casings; parts with points stay solid (X)">
        <Eye size={14} /> X-ray
      </Toggle>
      {s.cutaway !== undefined && (
        <Toggle on={!!s.cutaway} onClick={() => run("cutaway", { on: !s.cutaway })} title="Take the casing fronts off to show the inside (W)">
          <PanelTopOpen size={14} /> Cut-away
        </Toggle>
      )}
      <span className="v3d-sep" />
      <Toggle on={s.section.on} onClick={() => run("section", { on: !s.section.on })} title="Cut the model with a plane (S)">
        <Scissors size={14} /> Section
      </Toggle>
      {s.section.on && (
        <>
          <select className="v3d-select" value={s.section.axis} aria-label="Section axis" onChange={(e) => run("section", { on: true, axis: e.target.value })}>
            <option value="x">across</option><option value="z">front to back</option><option value="y">height</option>
          </select>
          <input type="range" min={0} max={100} value={Math.round(at * 100)} aria-label="Section position"
            onChange={(e) => { const v = +e.target.value / 100; setAt(v); later(() => run("section", { on: true, at: v })); }} />
          <button className="v3d-tog" onClick={() => run("section", { on: true, flip: !s.section.flip })} title="Keep the other side">Flip</button>
        </>
      )}
      <span className="v3d-sep" />
      <Toggle on={s.playing} onClick={() => run(s.playing ? "pause" : "play")} title={s.playing ? "Pause the simulated values (P)" : "Play the simulated values (P)"}>
        {s.playing ? <Pause size={14} /> : <Play size={14} />} {s.playing ? "Pause" : "Play"}
      </Toggle>
      <select className="v3d-select" value={String(s.speed)} aria-label="Playback speed" onChange={(e) => run("play", { speed: +e.target.value })}>
        {(SPEEDS.includes(s.speed) ? SPEEDS : [...SPEEDS, s.speed].sort((a, b) => a - b)).map((x) => <option key={x} value={x}>{x === 0.5 ? "½" : x}×</option>)}
      </select>
      {!s.playback && <span className="v3d-clock mono" title="Simulated time of day">{clock(s.sim_hour * 60)}</span>}
      <button className="v3d-tog" title="Undo the last view change" onClick={() => run("undo")}><SkipBack size={14} /></button>
    </div>
  );
}

type ScenarioList = { available: boolean; why?: string; label?: string; scenarios: { id: string; title: string; unit: string; system_label: string; applies: boolean; why: string | null }[] };
type Playback = { id: string; title: string; unit: string; duration: number; status: string; label: string;
  steps: { id: string; text: string; window: [number, number] | null; status: string; observed: string | null; cites: { text: string; file: string | null; page: number | null; status: string }[] }[] };

/** System tests (D6) played on the view: pick a scenario, then a timeline with its steps, pass or fail. */
function ScenarioPlayer({ project, query, s, run }: { project: string; query: string | null; s: ViewState; run: (c: string, a?: Record<string, unknown>) => Promise<any> }) {
  const { data } = useQuery({ queryKey: ["scenarios", project, query], enabled: query !== null,
    queryFn: () => get<ScenarioList>(`${pp(project)}/systest/scenarios?${query}`) });
  // ?systest=1 (Simulate on the Sequences page): the list of tests opens with the view (ux-review F7)
  const [open, setOpen] = useState(() => new URLSearchParams(window.location.search).get("systest") === "1");
  const [busy, setBusy] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [pb, setPb] = useState<Playback | null>(null);
  const live = s.playback;
  useEffect(() => { if (!live) setPb(null); }, [live]);
  const list = useMemo(() => (data?.scenarios ?? []).filter((x) => x.applies), [data]);
  if (query === null || !data) return null;

  const start = async (id: string, unit: string) => {
    setBusy(id); setErr(null);
    try {
      const p = await get<Playback>(`${pp(project)}/systest/playback?scenario=${encodeURIComponent(id)}&unit=${encodeURIComponent(unit)}`);
      const r = await run("scenario", { playback: p, step: 0 });
      if (!r.ok) throw new Error(r.error);
      setPb(p); setOpen(false);
    } catch (e) { setErr(e instanceof Error ? e.message : String(e)); }
    finally { setBusy(null); }
  };

  return (
    <div className="v3d-scen v3d-glass">
      {!live || !pb ? (
        <>
          <button className="v3d-tog" onClick={() => setOpen((o) => !o)} disabled={!data.available || !list.length}
            title={data.available ? "Play a simulated system test on this view" : data.why}>
            <FlaskConical size={14} /> System test{list.length ? ` · ${list.length}` : ""}
          </button>
          {!data.available && <span className="xs mute" style={{ maxWidth: 260 }}>{data.why}</span>}
          {open && (
            <div className="v3d-scen-list">
              {list.map((x) => (
                <button key={`${x.id}@${x.unit}`} className="pop-item" onClick={() => start(x.id, x.unit)} disabled={!!busy}>
                  <div>{x.title}<small>{x.unit} · {x.system_label}</small></div>
                  {busy === x.id && <Spinner size={13} />}
                </button>
              ))}
            </div>
          )}
          {err && <span className="xs" style={{ color: "var(--bad)" }}>{err}</span>}
        </>
      ) : (
        <div className="col" style={{ gap: 6, minWidth: 0 }}>
          <div className="row" style={{ gap: 8 }}>
            <FlaskConical size={14} />
            <b className="ellipsis">{pb.title}</b>
            <span className="mute xs">{pb.unit}</span>
            <span className={`badge ${pb.status === "pass" ? "good" : "bad"}`}>{pb.status}</span>
            <span className="badge" title={pb.label}>simulated</span>
            <span className="grow" />
            <button className="btn ghost icon sm" title="Stop the system test" aria-label="Stop the system test" onClick={() => run("scenario", { clear: true })}><X size={14} /></button>
          </div>
          <div className="row" style={{ gap: 8 }}>
            <button className="v3d-tog" onClick={() => run(s.playing ? "pause" : "play")}>{s.playing ? <Pause size={13} /> : <Play size={13} />}</button>
            <span className="mono xs">{clock(live.t)}</span>
            <input type="range" style={{ flex: 1 }} min={0} max={Math.round(pb.duration)} value={live.t} aria-label="Scenario time"
              onChange={(e) => run("seek", { t: +e.target.value })} />
            <span className="mono xs mute">{clock(pb.duration)}</span>
          </div>
          <ol className="v3d-steps">
            {pb.steps.map((st, i) => (
              <li key={st.id} role="button" aria-pressed={i === live.step} className={i === live.step ? "on" : ""} onClick={() => run("seek", { step: i })} title={st.cites.map((c) => c.text).join("\n")}>
                <span className={`dot ${st.status === "pass" ? "good" : "bad"}`} />
                <span>{st.text}</span>
                {i === live.step && st.observed && <small className="mute">{st.observed}</small>}
              </li>
            ))}
          </ol>
        </div>
      )}
    </div>
  );
}

/** The picked point: its value now, where the pin sits and why, and its provenance from the graph. */
function PointDrawer({ project, point, s, onClose }: { project: string; point: PickedPoint; s: ViewState; onClose: () => void }) {
  const nav = useNavigate();
  const { ask } = useApp();
  const { data, error, isLoading } = useQuery({ queryKey: ["node", project, point.id],
    queryFn: () => get<NodeDetail>(`${pp(project)}/nodes/${encodeURIComponent(point.id)}`) });
  const pr = data?.prov;
  const placed = point.role ? `template slot ${point.role}` : point.pinned_by === "pin rule" ? "name rule (anchors.yaml)"
    : point.pinned_by === "fallback" ? "the unit's controller (no rule matched)" : point.part ? "anchor" : "not placed";
  return (
    <aside className="v3d-drawer v3d-glass" aria-label="Point details">
      <div className="row" style={{ alignItems: "flex-start" }}>
        <div className="grow" style={{ minWidth: 0 }}>
          <div className="xs mute ellipsis">{point.equipment?.label}</div>
          <h3 style={{ margin: "2px 0 6px", fontSize: "var(--fs-md)", wordBreak: "break-word" }}>{data?.node.label ?? point.label}</h3>
        </div>
        <button className="btn ghost icon sm" onClick={onClose} aria-label="Close"><X size={15} /></button>
      </div>
      <div className="row wrap" style={{ gap: 6 }}>
        <span className="badge">{data?.node.class ?? point.cls ?? "no class"}</span>
        {point.value && <span className="badge accent mono">{point.value.text}</span>}
        <span className="badge" title={s.playback ? "Values from a simulated system test" : "Values are simulated: the sources have no live readings"}>simulated</span>
      </div>
      <div className="v3d-kv">
        <span>On the model</span><b>{point.part ?? "—"}</b>
        <span>Placed by</span><b>{placed}</b>
      </div>
      <div className="panel-title" style={{ marginTop: 12 }}>Provenance</div>
      {error ? <ErrorNote error={error} /> : isLoading || !pr ? <div className="row mute small"><Spinner size={13} /> Reading the graph…</div> : (
        <div className="v3d-kv">
          <span>Method</span><b><Method m={pr.method} /></b>
          <span>Confidence</span><b><Confidence value={pr.confidence} /></b>
          <span>Status</span><b><StatusBadge status={pr.status} by={pr.confirmed_by} /></b>
          <span>Source</span><b className="ellipsis" title={sourceText(pr.source_file, pr.source_ref)}>{shortPath(pr.source_file) || pr.source || "—"}</b>
          <span>Row / path</span><b className="ellipsis" title={pr.source_ref}>{pr.source_ref || "—"}</b>
          <span>Revision</span><b>{pr.revision}</b>
          {data!.aliases.slice(0, 3).map((a) => <Fragment key={a.scheme + a.value}><span>{a.scheme}</span><b className="ellipsis">{a.value}</b></Fragment>)}
        </div>
      )}
      {data && data.in.length + data.out.length > 0 && (
        <>
          <div className="panel-title" style={{ marginTop: 12 }}>Links</div>
          <div className="col" style={{ gap: 3 }}>
            {[...data.in.map((e) => ({ e, dir: "←" })), ...data.out.map((e) => ({ e, dir: "→" }))].slice(0, 6).map(({ e, dir }) => (
              <div key={`${e.src}${e.rel}${e.dst}`} className="small ellipsis"><span className="mute">{e.rel} {dir}</span> {e.other_label}</div>
            ))}
          </div>
        </>
      )}
      <div className="row" style={{ marginTop: 14, gap: 6 }}>
        <button className="btn sm" onClick={() => nav(`/p/${project}/tree?node=${encodeURIComponent(point.id)}`)}><ListTree size={14} /> In the tree</button>
        {pr && hasDoc(pr.source_file) && <SourceLink refId={point.id} label="Where it was read" />}
        <button className="btn sm" onClick={() => ask(`What is the point ${data?.node.label ?? point.label} on ${point.equipment?.label}, and where does it come from?`)}>
          <MessageSquare size={14} /> Ask
        </button>
      </div>
    </aside>
  );
}

