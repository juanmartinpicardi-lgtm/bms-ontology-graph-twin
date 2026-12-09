// Add a building: step 0 of the guided setup, in the same frame as every later step. The building's bar has the steps
// left to right (0 Building · 1 Floor plans · … · 7 Review), the step on the left, what is built so far on the right.
// Step 0 asks what to start from (nothing, an example project, or the documents of a building already here: a template
// preloads the later steps), the name, type and floor area, and where it is: the address is looked up and shown on the
// map, where the person confirms the place. No documents here: each later step asks for its own.
import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Boxes, Check, FileText, MapPin, Search } from "lucide-react";
import { enc, get, send } from "../../api/client";
import type { Building, Example, SetupStep } from "../../api/types";
import { useApp, usePublishScreen } from "../../state";
import { ErrorNote, Loading, Spinner, fmtWhen } from "../../ui";
import { Page } from "../../shell/PageLayout";
import { BuildingPicture } from "../projects/BuildingPicture";
import { GraphPreview } from "./GraphPreview";
import { type Place, SHORT, SetupBar, SiteMap } from "./SetupBuilding";
import type { InProgress } from "./progress";

type Index = { buildings: InProgress[]; examples: Example[]; steps: SetupStep[] };
type Form = { name: string; kind: string; area: string; country: string; state: string; line1: string; line2: string; city: string; zip: string };
type Tab = "site" | "twin" | "graph" | "review";

const EMPTY: Form = { name: "", kind: "", area: "", country: "United States", state: "", line1: "", line2: "", city: "", zip: "" };
const KINDS = ["Office", "Laboratory", "Healthcare", "School", "Public safety", "Industrial", "Mixed use", "Other"];
const COUNTRIES = ["United States", "Canada", "Switzerland", "United Kingdom"];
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

/** A place picked on the map into the address fields (what the map search knows of it; the rest stays as typed). */
function fieldsOf(p: Place): Partial<Form> {
  const c = p.components ?? {};
  const out: Partial<Form> = {};
  const street = [c.street_number, c.street].filter(Boolean).join(" ");
  if (street) out.line1 = street;
  if (c.city) out.city = c.city;
  if (c.region) out.state = c.region;
  if (c.postcode) out.zip = c.postcode;
  if (c.country) out.country = /united states|^usa?$/i.test(c.country) ? "United States" : c.country;
  return Object.keys(out).length ? out : addressOf(p.address);
}

const addressText = (f: Form) => [f.line1, f.line2, f.city, `${f.state} ${f.zip}`.trim(), f.country].map((x) => x.trim()).filter(Boolean).join(", ");

export function SetupHome() {
  const nav = useNavigate();
  const qc = useQueryClient();
  const { toast } = useApp();
  const { data, error, isLoading } = useQuery({ queryKey: ["setup"], queryFn: () => get<Index>("/api/setup") });
  const [from, setFrom] = useState("fresh");
  const [f, setF] = useState<Form>(EMPTY);
  const [q, setQ] = useState("");
  const [places, setPlaces] = useState<Place[] | null>(null);
  const [broader, setBroader] = useState("");
  const [pick, setPick] = useState<Place | null>(null);
  const [confirmed, setConfirmed] = useState(false);
  const [tab, setTab] = useState<Tab>("site");
  const autoFind = useRef("");
  usePublishScreen({ page: "Add_building", title: "Add a building", setup_step: { kind: "setup_step", id: "locate", label: "The building" },
    view: { start_from: from, name: f.name, place: pick?.address ?? null, place_confirmed: confirmed } });

  const choosePlace = (p: Place) => { setPick(p); setConfirmed(false); setF((x) => ({ ...x, ...fieldsOf(p) })); setTab("site"); };
  const find = useMutation({
    mutationFn: (text: string) => get<{ places: Place[]; query: string; broader: boolean }>(`/api/setup/locate?q=${enc(text)}&name=${enc(f.name.trim())}`),
    onSuccess: (r) => { setPlaces(r.places); setBroader(r.broader ? r.query : ""); if (r.places[0]) choosePlace(r.places[0]); else setPick(null); },
  });
  const search = (text = q || addressText(f)) => { const t = text.trim(); if (t) { setQ(t); find.mutate(t); } };

  // an example's address is looked up straight away, so the one click left is the confirm on the map
  useEffect(() => {
    if (autoFind.current && autoFind.current === q) find.mutate(q);
  }, [q]); // eslint-disable-line react-hooks/exhaustive-deps

  const create = useMutation({
    mutationFn: async (then: string) => {
      const [kind, ref] = from.split(":");
      const b = await send<Building>("POST", "/api/setup", {
        name: f.name.trim(), address: addressText(f), kind: f.kind, area: f.area,
        example: kind === "ex" ? ref : null, reuse: kind === "reuse" ? ref : null,
        location: confirmed && pick ? pick : null,
      });
      return { b, then };
    },
    onSuccess: ({ b, then }) => {
      for (const k of ["setup", "projects"]) qc.invalidateQueries({ queryKey: [k] });
      if (then === "close") { toast(`${b.name} is saved. Continue it from All projects.`); nav("/projects"); }
      else nav(`/setup/${b.slug}/${then}`);
    },
    onError: (e) => toast(`Could not start: ${(e as Error).message}`),
  });

  if (error) return <Page><ErrorNote error={error} /></Page>;
  if (isLoading || !data) return <Loading />;

  const docSteps = data.steps.filter((s) => s.types.length);
  const [kind, ref] = from.split(":");
  const ex = kind === "ex" ? data.examples.find((e) => e.slug === ref) ?? null : null;
  const src = kind === "reuse" ? data.buildings.find((b) => b.slug === ref) ?? null : null;
  const reusable = data.buildings.filter((b) => Object.values(b.files ?? {}).some((n) => n > 0));
  const twice = (b: InProgress) => data.buildings.filter((x) => x.name === b.name).length > 1;
  const preloaded = (step: string) => (ex ? (ex.docs[step] ? 1 : 0) : src ? src.files?.[step] ?? 0 : 0);
  const nPre = docSteps.reduce((a, s) => a + preloaded(s.id), 0);
  const levels = ex ? levelsOf(ex.kind) : 2;
  const name = f.name.trim();
  const first = docSteps[0]?.id ?? "plans";

  const choose = (v: string) => {
    const [k, r] = v.split(":");
    const e = k === "ex" ? data.examples.find((x) => x.slug === r) : null;
    // an example fills in the basics and looks its address up; leaving it clears what it filled
    if (e) {
      setF({ ...EMPTY, name: e.name, kind: kindOf(e.kind), ...addressOf(e.address) });
      setPick(null); setPlaces(null); setConfirmed(false);
      autoFind.current = e.address; setQ(e.address);
    } else if (ex && f.name === ex.name) {
      setF(EMPTY); setPick(null); setPlaces(null); setConfirmed(false); setQ(""); autoFind.current = "";
    }
    setFrom(v);
  };
  const field = (k: keyof Form) => ({ value: f[k], onChange: (e: { target: { value: string } }) => setF((x) => ({ ...x, [k]: e.target.value })) });
  const go = (step: string) => name && !create.isPending && create.mutate(step);
  const later = (id: string, n: number, label: string) => {
    const k = preloaded(id);
    return (
      <button key={id} className={`setup-step${k ? " ready" : ""}`} disabled={!name || create.isPending} onClick={() => go(id)}
        title={name ? `Create ${name} and open step ${n}${k ? `: ${plural(k, "document")} ready` : ""}` : "Give the building a name first"}>
        {k ? <FileText size={14} aria-label={`${plural(k, "document")} ready`} /> : null}{n} {label}
      </button>
    );
  };
  const note = !name ? "A name is all it needs to start."
    : confirmed ? `Saved as you go. Next: ${preloaded(first) ? "read" : "add"} the floor plans.`
      : pick ? "Confirm the place on the map, or do it later in step 0." : "Saved as you go. You can find the place later.";

  return (
    <>
      <SetupBar name={name || "New building"} slug="" meta="Add a building · not saved until you continue">
        <button className="setup-step on" aria-current="step" aria-label="Step 0: the building" title="The building: name, type and where it is">0 {SHORT.locate}</button>
        {docSteps.map((s) => later(s.id, s.n, SHORT[s.id] ?? s.title))}
        {later("knowledge", docSteps.length + 1, SHORT.knowledge)}
        {later("review", docSteps.length + 2, SHORT.review)}
      </SetupBar>
      <Page full className="setup-page">
        <div className="setup-split side">
          <form className="setup-box card" aria-label="Step 0" onSubmit={(e) => { e.preventDefault(); go(first); }}>
            <div className="setup-box-head"><b>Step 0 · {SHORT.locate}</b></div>
            <div className="setup-box-body s0">
              <label className="field">
                <span className="s0-caps">Start from</span>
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
                <span className="xs faint">
                  {ex ? ex.blurb : src ? "Its documents are copied into the new building's steps, untouched." : "An example or one of your buildings fills the later steps with its documents."}
                  {nPre > 0 && <> <b className="s0-pre">{plural(nPre, "document")} go into {plural(docSteps.filter((s) => preloaded(s.id)).length, "step")}.</b></>}
                </span>
              </label>
              <label className="field"><span>Building name <em className="req">*</em></span>
                <input className="input" placeholder="e.g. Northgate Science Hall" autoFocus {...field("name")} /></label>
              <div className="s0-grid">
                <label className="field"><span>Building type</span>
                  <select className="input" {...field("kind")}><option value="">Select a type</option>{KINDS.map((k) => <option key={k}>{k}</option>)}</select></label>
                <label className="field"><span>Floor area</span>
                  <div className="s0-unit"><input className="input" inputMode="numeric" placeholder="0" {...field("area")} /><span>ft²</span></div></label>
              </div>

              <div className="s0-where">
                <h3>Where it is</h3>
                <span className="xs faint">Find it, then confirm the place on the map</span>
              </div>
              <div className="row" style={{ gap: 8 }}>
                <div className="input-icon grow"><Search size={14} />
                  <input className="input" value={q} onChange={(e) => { autoFind.current = ""; setQ(e.target.value); }} aria-label="Find the address"
                    placeholder="Address or the building's name" onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); search(); } }} /></div>
                <button type="button" className="btn" onClick={() => search()} disabled={find.isPending || !(q || addressText(f)).trim()}>{find.isPending ? <Spinner size={14} /> : "Find"}</button>
              </div>
              {find.error && <ErrorNote error={find.error} />}
              {places && !places.length && <div className="note">No place found, even for the town. Try the street address.</div>}
              {broader && places && places.length > 0 && <div className="xs mute">Nothing at that exact address, so these are places for <b>{broader}</b>. Pick the closest one.</div>}
              {places && places.length > 1 && (
                <div className="card s0-places">
                  {places.slice(0, 5).map((p, i) => (
                    <button type="button" key={i} className={`pop-item${pick === p ? " on" : ""}`} onClick={() => choosePlace(p)}>
                      <MapPin size={14} /><div>{p.address}<small>{p.kind || p.provider}</small></div>
                    </button>
                  ))}
                </div>
              )}
              <div className="s0-grid">
                <label className="field"><span>Country</span>
                  <select className="input" {...field("country")}>{[...new Set([...COUNTRIES, f.country, "Other"])].map((c) => <option key={c}>{c}</option>)}</select></label>
                <label className="field"><span>State or region</span><input className="input" placeholder="e.g. MO" {...field("state")} /></label>
                <label className="field s0-wide"><span>Address line 1</span><input className="input" placeholder="Street and number" {...field("line1")} /></label>
                <label className="field s0-wide"><span>Address line 2 <em>· optional</em></span><input className="input" placeholder="Building, wing" {...field("line2")} /></label>
                <label className="field"><span>City</span><input className="input" placeholder="City" {...field("city")} /></label>
                <label className="field"><span>ZIP</span><input className="input" placeholder="ZIP" {...field("zip")} /></label>
              </div>
            </div>
            <div className="s0-foot">
              <span className="grow xs faint">{note}</span>
              <button type="button" className="btn ghost" onClick={() => nav("/projects")}>Cancel</button>
              <button type="button" className="btn" disabled={!name || create.isPending} onClick={() => create.mutate("close")}>Save and close</button>
              <button type="submit" className="btn primary" disabled={!name || create.isPending}>{create.isPending ? <Spinner size={14} /> : null} Continue</button>
            </div>
          </form>

          <section className="setup-box card built" aria-label="Built so far">
            <div className="setup-box-head">
              <b className="row" style={{ gap: 6 }}><Boxes size={15} /> Built so far</b>
              <nav className="seg" aria-label="What is built">
                {([["site", "Site"], ["twin", "Building"], ["graph", "Knowledge graph"], ["review", "Review"]] as [Tab, string][]).map(([k, label]) => (
                  <button key={k} className={tab === k ? "on" : ""} onClick={() => setTab(k)}>{label}</button>
                ))}
              </nav>
            </div>
            <div className="setup-box-body built-body">
              {tab === "site" && (pick ? (
                <SiteMap lat={pick.lat} lng={pick.lng}>
                  {confirmed ? (
                    <div className="map-ask done" role="status">
                      <Check size={15} /><span className="grow">Located: {pick.address}</span>
                      <button type="button" className="btn ghost sm" onClick={() => setConfirmed(false)}>Change</button>
                    </div>
                  ) : (
                    <div className="map-ask">
                      <b>Is this the building?</b>
                      <span className="small mute">{pick.address}</span>
                      <div className="row" style={{ gap: 8 }}>
                        <button type="button" className="btn primary sm" onClick={() => setConfirmed(true)}><Check size={14} /> This is the place</button>
                        {places && places.length > 1 && <span className="xs faint">or pick another place on the left</span>}
                      </div>
                    </div>
                  )}
                </SiteMap>
              ) : (
                <div className="s0-nomap">
                  <MapPin size={22} />
                  <span>{find.isPending ? "Looking the address up…" : "Find the address on the left: the map shows it here for you to confirm."}</span>
                </div>
              ))}
              {tab === "twin" && (
                <div className="s0-pic">
                  <BuildingPicture name={name || "new"} twin={null} ghostLevels={levels} height={360} scale={1.1} />
                  <span className="xs faint">{preloaded("plans") ? "The floors firm up when the plans are read (step 1)." : "The floors appear when the plans are read (step 1)."}</span>
                </div>
              )}
              {tab === "graph" && (
                <div className="s0-pic">
                  <GraphPreview name={name || ex?.slug || src?.slug || "new"} levels={levels} size={360}
                    layers={{ plans: !!preloaded("plans"), schedules: !!preloaded("schedules"), sequences: !!preloaded("sequences"), points: !!(preloaded("submittal") || preloaded("bms")) }} />
                  <span className="xs faint">{nPre ? `What the ${plural(docSteps.filter((s) => preloaded(s.id)).length, "ready step")} will add, in blue. Nothing is read yet.` : "What the steps add: levels, equipment, how it is linked, its points. Nothing is read yet."}</span>
                </div>
              )}
              {tab === "review" && <div className="note" style={{ margin: 4 }}>Nothing to review yet. Every fact the steps read lands here, with its source and how sure it is.</div>}
            </div>
          </section>
        </div>
      </Page>
    </>
  );
}
