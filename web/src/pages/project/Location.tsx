// Location (moved from Streamlit, app/views/location.py): find the building on the map. Type a name or address, pick
// the right result, confirm it. The site keeps the address, its parts, the coordinates, the provider, what was searched
// for, and who confirmed it and when; the page shows all of it. Only the searched text leaves the app (to Google with a
// key on the server, else OpenStreetMap). Nothing is saved until "Use this location".
import { Fragment, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, MapPin, MapPinOff, Search } from "lucide-react";
import { enc, get, pp, send } from "../../api/client";
import { useApp, usePublishScreen } from "../../state";
import { ErrorNote, Loading, Spinner, StatusBadge, Method } from "../../ui";
import { type Ask, useSaveAsRule } from "../../memory/api";
import { SaveAsRule } from "../../memory/SaveAsRule";
import { useProjectId } from "./ProjectLayout";
import { Page } from "../../shell/PageLayout";

type MapRef = { kind: "google" | "openstreetmap"; url: string } | null;
type Place = { address: string; lat: number; lng: number; provider: string; place_id: string; components: Record<string, string>; kind: string; query: string; map?: MapRef };
type Saved = Place & { site: string; confirmed_by: string; confirmed_at: string; method: string };
type Loc = { site: string; name: string; query: string; provider: "google" | "openstreetmap"; saved: Saved | null; map: MapRef };

const PROVIDER: Record<string, string> = { google: "Google Maps", openstreetmap: "OpenStreetMap" };

export function Location() {
  const project = useProjectId();
  const qc = useQueryClient();
  const { toast, theme } = useApp();
  const rule = useSaveAsRule();
  const key = ["location", project];
  const { data, error, isLoading } = useQuery({ queryKey: key, queryFn: () => get<Loc>(`${pp(project)}/location`) });
  const [q, setQ] = useState<string | null>(null);
  const [who, setWho] = useState("");
  const [pick, setPick] = useState(0);
  const query = q ?? data?.query ?? "";
  const search = useMutation({
    mutationFn: (text: string) => get<{ provider: string; places: Place[] }>(`${pp(project)}/location/search?q=${enc(text)}`),
    onSuccess: () => setPick(0),
  });
  const places = search.data?.places;
  const shown = places?.[pick];
  const save = useMutation({
    mutationFn: (p: Place) => send<Loc & { asks: Ask[] }>("POST", `${pp(project)}/location`, { location: p, confirmed_by: who.trim() || null }),
    onSuccess: (r) => {
      qc.setQueryData(key, r);
      qc.invalidateQueries({ queryKey: ["project", project] });
      rule.take(r.asks);
      search.reset();
      toast(`Saved: ${r.saved?.address}`);
    },
    onError: (e) => toast(`Could not save: ${(e as Error).message}`),
  });
  usePublishScreen({ page: "location", title: "Location", project, focus: data?.saved ? { kind: "site", id: data.site, label: data.saved.address } : null });

  if (error) return <Page><ErrorNote error={error} /></Page>;
  if (isLoading || !data) return <Loading what="Finding the building" />;
  const s = data.saved;
  const parts = s?.components ?? {};
  const map = shown?.map ?? data.map;
  const mapUrl = map ? (map.kind === "google" ? `${map.url}&theme=${theme}` : map.url) : null;
  const rows: [string, string | undefined][] = s ? [
    ["Street", [parts.street_number, parts.street].filter(Boolean).join(" ")], ["City", parts.city], ["County", parts.county], ["Region", parts.region],
    ["Postcode", parts.postcode], ["Country", parts.country], ["Latitude", s.lat.toFixed(6)], ["Longitude", s.lng.toFixed(6)],
    ["Found as", s.kind], ["Place id", s.place_id], ["Searched for", s.query],
  ] : [];
  return (
    <Page style={{ display: "grid", gridTemplateColumns: "minmax(320px, 2fr) minmax(0, 3fr)", gap: 14, maxWidth: "none" }}>
      <div className="col" style={{ gap: 14, minWidth: 0 }}>
        <section className="card pad">
          <div className="panel-title" style={{ marginBottom: 8 }}>Where it is</div>
          {s ? (
            <>
              <h2 style={{ margin: "0 0 6px" }}>{s.address}</h2>
              <div className="row wrap" style={{ gap: 6, marginBottom: 10 }}>
                <StatusBadge status="confirmed" by={s.confirmed_by} />
                <Method m={s.method} />
                <span className="small mute">on {s.confirmed_at.slice(0, 10)} · from {PROVIDER[s.provider] ?? s.provider}</span>
              </div>
              <dl className="kv">{rows.filter(([, v]) => v).map(([k, v]) => <Fragment key={k}><dt>{k}</dt><dd>{v}</dd></Fragment>)}</dl>
            </>
          ) : (
            <div className="note"><MapPinOff size={15} /><div>{data.name} is not located yet. Search for it below.</div></div>
          )}
        </section>
        <section className="card pad">
          <div className="panel-title" style={{ marginBottom: 8 }}>{s ? "Change the location" : "Find the building"}</div>
          <form className="col" style={{ gap: 8 }} onSubmit={(e) => { e.preventDefault(); query.trim() && search.mutate(query.trim()); }}>
            <div className="row" style={{ gap: 8 }}>
              <div className="input-icon grow">
                <Search size={14} />
                <input className="input" placeholder="Building name or address" value={query} onChange={(e) => setQ(e.target.value)} />
              </div>
              <button className="btn sm" type="submit" disabled={!query.trim() || search.isPending}>{search.isPending ? <Spinner size={14} /> : <Search size={14} />} Search</button>
            </div>
            <input className="input" placeholder="Your name (recorded with the location; your sign-in name if empty)" value={who} onChange={(e) => setWho(e.target.value)} />
          </form>
          <div className="xs mute" style={{ marginTop: 8 }}>The text you search for is sent to {PROVIDER[data.provider]}. Nothing else leaves the app.{data.provider === "openstreetmap" ? " With a Google Maps key on the server the search uses Google and the map has a 3D view." : ""}</div>
          {search.error && <div style={{ marginTop: 10 }}><ErrorNote error={search.error} /></div>}
          {places && !places.length && <div className="note warn" style={{ marginTop: 10 }}>Nothing found. Try the street address with the city.</div>}
          {places && places.length > 0 && (
            <div className="col" style={{ gap: 4, marginTop: 10 }}>
              {places.map((p, i) => (
                <label key={i} className={`pop-item${i === pick ? " on" : ""}`} style={{ cursor: "pointer", alignItems: "flex-start" }}>
                  <input type="radio" name="place" checked={i === pick} onChange={() => setPick(i)} style={{ marginTop: 3 }} />
                  <div>{p.address}<small>{p.lat.toFixed(5)}, {p.lng.toFixed(5)}{p.kind ? ` · ${p.kind}` : ""} · {PROVIDER[p.provider] ?? p.provider}</small></div>
                </label>
              ))}
              <div className="row" style={{ gap: 8, marginTop: 6 }}>
                <button className="btn primary sm" disabled={!shown || save.isPending} onClick={() => shown && save.mutate(shown)}>
                  {save.isPending ? <Spinner size={14} /> : <Check size={14} />} Use this location
                </button>
                <span className="xs mute">Saved only when you press it, with your name and the time.</span>
              </div>
            </div>
          )}
          {rule.asks.length > 0 && <div style={{ marginTop: 10 }}><SaveAsRule asks={rule.asks} onDone={rule.done} /></div>}
        </section>
      </div>
      <section className="card" style={{ display: "flex", flexDirection: "column", minHeight: 560 }}>
        <div className="card-head"><h3>Map</h3>{shown && <span className="badge warn">Preview of the selected result, not saved</span>}<span className="mute small">{map ? (map.kind === "google" ? "Google Maps" : "OpenStreetMap") : ""}</span></div>
        {mapUrl ? (
          <iframe key={mapUrl} src={mapUrl} title="Map" className={map?.kind === "google" ? undefined : "map-frame"} style={{ flex: 1, border: 0, width: "100%", minHeight: 520 }} />
        ) : (
          <div className="empty"><MapPin size={28} /><span>The map appears once the building is found.</span></div>
        )}
      </section>
    </Page>
  );
}
