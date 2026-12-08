// Add a building: one screen to start a new building. On the left, a small picture of its twin and of its graph,
// what to start from (nothing, an example project, or the documents of a building already here), and the steps; a
// template preloads the steps with its documents. On the right, the building's basics: name, type, floor area, the
// first documents and the address. Buildings already started are on All projects (Continue setup), not here.
import { useRef, useState, type DragEvent } from "react";
import { useNavigate } from "react-router";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { FileText, Upload, X } from "lucide-react";
import { get, send, upload } from "../../api/client";
import type { Building, Example, SetupStep } from "../../api/types";
import { useApp, usePublishScreen } from "../../state";
import { ErrorNote, Loading, Spinner, fmtWhen } from "../../ui";
import { Page } from "../../shell/PageLayout";
import { BuildingPicture } from "../projects/BuildingPicture";
import { GraphPreview } from "./GraphPreview";
import type { InProgress } from "./progress";

type Index = { buildings: InProgress[]; examples: Example[]; steps: SetupStep[] };
type Form = { name: string; kind: string; area: string; country: string; state: string; line1: string; line2: string; city: string; zip: string };
type Queued = { file: File; step: string };

const EMPTY: Form = { name: "", kind: "", area: "", country: "United States", state: "", line1: "", line2: "", city: "", zip: "" };
const KINDS = ["Office", "Laboratory", "Healthcare", "School", "Public safety", "Industrial", "Mixed use", "Other"];
const COUNTRIES = ["United States", "Canada", "Switzerland", "United Kingdom", "Other"];
const SUB: Record<string, string> = {
  plans: "Floors and rooms", schedules: "What is installed", sequences: "How it runs",
  submittal: "Controllers and points", bms: "The BMS's own point list", review: "Publish the graph and the twin",
};
const plural = (n: number, w: string) => `${n} ${w}${n === 1 ? "" : "s"}`;

/** The type a person would pick for an example ("Crime lab and offices" → Public safety). */
function kindOf(text: string) {
  const t = text.toLowerCase();
  if (/crime lab|police|fire/.test(t)) return "Public safety";
  if (/lab/.test(t)) return "Laboratory";
  if (/clinic|hospital|medical|dental/.test(t)) return "Healthcare";
  if (/school|college/.test(t)) return "School";
  if (/office/.test(t)) return "Office";
  return "";
}

/** How many levels an example's description gives ("3 floors + roof", "single-storey"): for the outline only. */
function levelsOf(text: string) {
  const t = text.toLowerCase();
  const n = t.match(/(\d+)\s*(floors|levels|storeys|stories)/);
  if (n) return Math.min(4, +n[1]);
  if (/single-storey|one floor|one large floor|one-storey/.test(t)) return 1;
  if (/two-storey|basement \+ main/.test(t)) return 2;
  return 2;
}

/** "425 East Phelps Street, Springfield, MO 65806, USA" into the address fields. */
function addressOf(a: string): Partial<Form> {
  const parts = a.split(",").map((p) => p.trim()).filter(Boolean);
  if (!parts.length) return {};
  const out: Partial<Form> = {};
  if (/^(usa|united states)$/i.test(parts[parts.length - 1])) { out.country = "United States"; parts.pop(); }
  const sz = parts[parts.length - 1]?.match(/^([A-Z]{2})\s+(\d{5})/);
  if (sz) { out.state = sz[1]; out.zip = sz[2]; parts.pop(); }
  if (parts.length > 1) out.city = parts.pop();
  out.line1 = parts.join(", ");
  return out;
}

const addressText = (f: Form) => [f.line1, f.line2, f.city, `${f.state} ${f.zip}`.trim(), f.country].map((x) => x.trim()).filter(Boolean).join(", ");

/** Which step a dropped file most likely belongs to, from its name; the person can change it. */
function stepFor(name: string) {
  const n = name.toLowerCase();
  if (/\.(csv|zinc|trio|json)$/.test(n) || /bms|export|points list/.test(n)) return "bms";
  if (/schedule/.test(n)) return "schedules";
  if (/sequence|soo\b/.test(n)) return "sequences";
  if (/submittal|controls|point/.test(n)) return "submittal";
  return "plans";
}

export function SetupHome() {
  const nav = useNavigate();
  const qc = useQueryClient();
  const { toast } = useApp();
  const { data, error, isLoading } = useQuery({ queryKey: ["setup"], queryFn: () => get<Index>("/api/setup") });
  const [from, setFrom] = useState("fresh");
  const [f, setF] = useState<Form>(EMPTY);
  const [queued, setQueued] = useState<Queued[]>([]);
  const [over, setOver] = useState(false);
  const picker = useRef<HTMLInputElement>(null);
  usePublishScreen({ page: "Add_building", title: "Add a building", view: { start_from: from, name: f.name } });

  const create = useMutation({
    mutationFn: async (then: "continue" | "close") => {
      const [kind, ref] = from.split(":");
      const b = await send<Building>("POST", "/api/setup", {
        name: f.name.trim(), address: addressText(f), kind: f.kind, area: f.area,
        example: kind === "ex" ? ref : null, reuse: kind === "reuse" ? ref : null,
      });
      const failed: string[] = [];
      for (const step of [...new Set(queued.map((q) => q.step))]) {
        try {
          await upload(`/api/setup/${encodeURIComponent(b.slug)}/steps/${step}/files`, queued.filter((q) => q.step === step).map((q) => q.file));
        } catch (e) {
          failed.push(`${step}: ${(e as Error).message}`);
        }
      }
      return { b, then, failed };
    },
    onSuccess: ({ b, then, failed }) => {
      for (const k of ["setup", "projects"]) qc.invalidateQueries({ queryKey: [k] });
      if (failed.length) toast(`Some files were not added: ${failed.join("; ")}`);
      if (then === "continue") nav(`/setup/${b.slug}`);
      else { toast(`${b.name} is saved. Continue it from All projects.`); nav("/projects"); }
    },
    onError: (e) => toast(`Could not start: ${(e as Error).message}`),
  });

  if (error) return <Page><ErrorNote error={error} /></Page>;
  if (isLoading || !data) return <Loading />;

  const docSteps = data.steps.filter((s) => s.types.length);
  const review = data.steps.find((s) => !s.types.length);
  const [kind, ref] = from.split(":");
  const ex = kind === "ex" ? data.examples.find((e) => e.slug === ref) ?? null : null;
  const src = kind === "reuse" ? data.buildings.find((b) => b.slug === ref) ?? null : null;
  const reusable = data.buildings.filter((b) => Object.values(b.files ?? {}).some((n) => n > 0));
  const twice = (b: InProgress) => data.buildings.filter((x) => x.name === b.name).length > 1;
  const preloaded = (step: string) => (ex ? (ex.docs[step] ? 1 : 0) : src ? src.files?.[step] ?? 0 : 0);
  const ready = (step: string) => preloaded(step) + queued.filter((q) => q.step === step).length;
  const nPre = docSteps.reduce((a, s) => a + preloaded(s.id), 0);
  const levels = ex ? levelsOf(ex.kind) : 2;
  const name = f.name.trim();

  const choose = (v: string) => {
    const [k, r] = v.split(":");
    const e = k === "ex" ? data.examples.find((x) => x.slug === r) : null;
    // an example fills in the basics; leaving it clears what it filled
    if (e) setF({ ...EMPTY, name: e.name, kind: kindOf(e.kind), ...addressOf(e.address) });
    else if (ex && f.name === ex.name) setF(EMPTY);
    setFrom(v);
  };
  const add = (files: FileList | null) => files && setQueued((q) => [...q, ...Array.from(files).map((file) => ({ file, step: stepFor(file.name) }))]);
  const drop = (e: DragEvent) => { e.preventDefault(); setOver(false); add(e.dataTransfer.files); };
  const field = (k: keyof Form) => ({ value: f[k], onChange: (e: { target: { value: string } }) => setF((x) => ({ ...x, [k]: e.target.value })) });

  return (
    <Page>
      <div className="wiz">
        <aside className="wiz-side">
          <div className="wiz-previews">
            <figure className="wiz-tile">
              <BuildingPicture name={name || "new"} twin={null} ghostLevels={levels} height={132} scale={0.5} />
              <figcaption><b>Twin</b>{ready("plans") ? "floors from the plans" : "grows as steps are read"}</figcaption>
            </figure>
            <figure className="wiz-tile">
              <GraphPreview name={name || ex?.slug || src?.slug || "new"} levels={levels} size={132}
                layers={{ plans: !!ready("plans"), schedules: !!ready("schedules"), sequences: !!ready("sequences"), points: !!(ready("submittal") || ready("bms")) }} />
              <figcaption><b>Graph</b>{(() => { const k = docSteps.filter((s) => ready(s.id)).length; return k ? `${k} of ${docSteps.length} kinds ready` : "nothing read yet"; })()}</figcaption>
            </figure>
          </div>
          <label className="field wiz-from">
            <span className="wiz-caps">Start from</span>
            <select className="input" value={from} onChange={(e) => choose(e.target.value)} aria-label="Start from">
              <option value="fresh">Nothing: a new building</option>
              <optgroup label="Example projects">
                {data.examples.map((e) => <option key={e.slug} value={`ex:${e.slug}`}>{e.name}{e.plans_only ? " (floor plans only)" : ""}</option>)}
              </optgroup>
              {reusable.length > 0 && (
                <optgroup label="Documents from your buildings">
                  {reusable.map((b) => {
                    const n = Object.values(b.files ?? {}).reduce((a, x) => a + x, 0);
                    return <option key={b.slug} value={`reuse:${b.slug}`}>{b.name}{twice(b) ? ` (started ${fmtWhen(b.created)})` : ""} · {plural(n, "document")}</option>;
                  })}
                </optgroup>
              )}
            </select>
            <span className="xs faint">{ex ? ex.blurb : src ? "Its documents are copied into the new building's steps, untouched." : "A template preloads the steps below with its documents."}</span>
          </label>
          <ol className="wiz-steps">
            <li className="cur"><i /><div><b>The building</b><span>Name, type and address</span></div></li>
            {docSteps.map((s) => {
              const n = ready(s.id);
              return <li key={s.id} className={n ? "ready" : ""}><i /><div><b>{s.title}</b><span>{n ? `${plural(n, "document")} ready` : SUB[s.id] ?? ""}</span></div></li>;
            })}
            {review && <li><i /><div><b>{review.title}</b><span>{SUB.review}</span></div></li>}
          </ol>
        </aside>

        <form className="wiz-main" onSubmit={(e) => { e.preventDefault(); if (name) create.mutate("continue"); }}>
          <div className="wiz-body">
            <h1 className="wiz-title">Add a building</h1>
            <p className="mute">Start with the basics. Each next step reads one kind of document and asks only what it cannot tell.</p>
            {(ex || src) && (
              <div className="wiz-loaded">
                <FileText size={16} />
                <span className="grow">{ex ? `Example ${ex.name}` : `Documents from ${src!.name}`}: {plural(nPre, "document")} preloaded in {plural(docSteps.filter((s) => preloaded(s.id)).length, "step")}.</span>
                <button type="button" className="btn ghost sm" onClick={() => choose("fresh")}>Start fresh instead</button>
              </div>
            )}
            <div className="wiz-grid3">
              <label className="field"><span>Building name <em className="req">*</em></span>
                <input className="input" placeholder="e.g. Northgate Science Hall" autoFocus {...field("name")} /></label>
              <label className="field"><span>Building type</span>
                <select className="input" {...field("kind")}><option value="">Select a type</option>{KINDS.map((k) => <option key={k}>{k}</option>)}</select></label>
              <label className="field"><span>Floor area</span>
                <div className="wiz-unit"><input className="input" inputMode="numeric" placeholder="0" {...field("area")} /><span>ft²</span></div></label>
            </div>

            <div className={`wiz-drop${over ? " over" : ""}`} onDragOver={(e) => { e.preventDefault(); setOver(true); }} onDragLeave={() => setOver(false)} onDrop={drop}>
              <div className="wiz-drop-in">
                <Upload size={22} />
                <span>Drop the first documents here, or</span>
                <button type="button" className="btn sm" onClick={() => picker.current?.click()}>Browse</button>
                <span className="xs faint">Plans, schedules, sequences, a submittal (PDF), a BMS export (CSV). Each goes to its step; the rest you add there.</span>
                <input ref={picker} type="file" multiple hidden aria-label="Choose documents" accept=".pdf,.csv,.zinc,.trio,.json"
                  onChange={(e) => { add(e.target.files); e.target.value = ""; }} />
              </div>
              <div className="wiz-ready">
                <div className="wiz-caps">Ready for the steps</div>
                {docSteps.map((s) => (
                  <div key={s.id} className="wiz-ready-row"><span>{s.title}</span><b className={ready(s.id) ? "on" : ""}>{ready(s.id) ? plural(ready(s.id), "document") : "—"}</b></div>
                ))}
              </div>
            </div>
            {queued.length > 0 && (
              <ul className="wiz-queue">
                {queued.map((q, i) => (
                  <li key={`${q.file.name}${i}`}>
                    <FileText size={14} /><span className="grow ellipsis">{q.file.name}</span>
                    <select className="input" aria-label={`Step for ${q.file.name}`} value={q.step}
                      onChange={(e) => setQueued((all) => all.map((x, j) => (j === i ? { ...x, step: e.target.value } : x)))}>
                      {docSteps.map((s) => <option key={s.id} value={s.id}>{s.title}</option>)}
                    </select>
                    <button type="button" className="btn icon ghost sm" aria-label={`Remove ${q.file.name}`} title="Remove"
                      onClick={() => setQueued((all) => all.filter((_, j) => j !== i))}><X size={14} /></button>
                  </li>
                ))}
              </ul>
            )}

            <h2 className="wiz-h2">Address</h2>
            <div className="wiz-grid2">
              <label className="field"><span>Country</span>
                <select className="input" {...field("country")}>{COUNTRIES.map((c) => <option key={c}>{c}</option>)}</select></label>
              <label className="field"><span>State or region</span><input className="input" placeholder="e.g. MO" {...field("state")} /></label>
              <label className="field"><span>Address line 1</span><input className="input" placeholder="Street and number" {...field("line1")} /></label>
              <label className="field"><span>Address line 2 <em>· optional</em></span><input className="input" placeholder="Building, wing" {...field("line2")} /></label>
              <label className="field"><span>City</span><input className="input" placeholder="City" {...field("city")} /></label>
              <label className="field"><span>ZIP</span><input className="input" placeholder="ZIP" {...field("zip")} /></label>
            </div>
          </div>
          <div className="wiz-foot">
            <span className="grow xs faint">{name ? `Next: ${ready("plans") ? "read the floor plans" : "add the floor plans"}. You can place it on the map there.` : "A name is all it needs to start."}</span>
            <button type="button" className="btn ghost" onClick={() => nav("/projects")}>Cancel</button>
            <button type="button" className="btn" disabled={!name || create.isPending} onClick={() => create.mutate("close")}>Save and close</button>
            <button type="submit" className="btn primary" disabled={!name || create.isPending}>
              {create.isPending ? <Spinner size={14} /> : null} Continue{name ? " to floor plans" : ""}
            </button>
          </div>
        </form>
      </div>
    </Page>
  );
}
