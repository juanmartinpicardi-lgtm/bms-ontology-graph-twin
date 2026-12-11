// The twin page: filters, floor nav, detail panel, and the wiring between the 3D viewer and the plan.
import { D, REAL, DRAWN, FLOORS, FLOOR_IDX, equip, byId, up, down, parts, sim, isZone, servedBy, chainUp, colorOf, C, pointValue, drift, floorById, IMPACT, TRACE, route, mountOf } from "./data.js";
import { createViewer } from "./viewer.js";
import { createPlan } from "./plan.js";
import { sunPosition, seasonState, weatherState, SEASON_WORDS } from "./env.js";

const $ = (s, el = document) => el.querySelector(s);
const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const ALL = { sys: ["Airside", "Waterside", "Metering"], type: [...new Set(equip.map(e => e.type))] };
const S = { surroundings: true, floor: null, sel: null, color: "status", q: "", f: { sys: new Set(), status: new Set(), type: new Set() },
  mode: "realistic", exploded: false, plan: false, hours: 15.5, cut: null, overlay: false, systems: true, labels: true, hq: true,
  now: true, date: null, season: true, weather: true };
const matchesExcept = (e, skip) => {
  if (S.q) { const q = S.q.toLowerCase();
    if (!(e.label + " " + e.name + " " + e.type + " " + e.cls + " " + e.points.map(p => p.n + " " + p.c).join(" ")).toLowerCase().includes(q)) return false; }
  for (const [k, v] of [["sys", e.sys], ["status", sim.get(e.id).status], ["type", e.type]]) if (k !== skip && S.f[k].size && !S.f[k].has(v)) return false;
  return true;
};
const matches = e => matchesExcept(e, null);
const filtersOn = () => !!S.q || Object.values(S.f).some(s => s.size);
const pill = st => `<span class="badge" style="border-color:${C[st]};color:${C[st]}"><i class="dot" style="background:${C[st]}"></i>${st}</span>`;

// ---------- where and when: the building's place, local time, season and weather (env.js, weather.py) ----------
// The page gets the place (the confirmed location) and where to ask for the weather; the weather comes from the app
// (Open-Meteo through weather.py, cached there) and is asked again every ten minutes. Without a location the sun is
// for 45° N at the viewer's own clock; without weather (offline, no location) the sky is clear.
const ENV = D.env || {};
const PLACE = ENV.place || null;
const LAT = PLACE ? PLACE.lat : 45, LNG = PLACE ? PLACE.lng : -new Date().getTimezoneOffset() / 4;
let WX = ENV.weather || null, CLIMATE = ENV.climate || null, wxStatus = WX ? "live" : ENV.weather_url && PLACE ? "loading" : "none";
// the building's UTC offset: Open-Meteo's for its time zone; before that, the longitude's (whole hours)
const offsetS = () => WX?.utc_offset_s ?? (PLACE ? Math.round(PLACE.lng / 15) * 3600 : -new Date().getTimezoneOffset() * 60);
const localNow = () => new Date(Date.now() + offsetS() * 1000);  // read with getUTC*: the building's wall clock
const todayLocal = () => localNow().toISOString().slice(0, 10);
function syncNow() {
  if (!S.now) return;
  const t = localNow(); S.date = t.toISOString().slice(0, 10); S.hours = t.getUTCHours() + t.getUTCMinutes() / 60;
}
syncNow();
function envOpts() {
  const [y, m, d] = S.date.split("-").map(Number);
  const ms = Date.UTC(y, m - 1, d) + S.hours * 3600e3 - offsetS() * 1e3;
  const wx = S.weather && WX && S.date === todayLocal() ? weatherState(WX) : null;  // the weather is today's
  return { sky: sunPosition(ms, LAT, LNG), wx, season: seasonState(S.season ? S.date : null, LAT, CLIMATE), hours: S.hours };
}
const WX_ICON = {
  clear: '<circle cx="12" cy="12" r="4.5"/><path d="M12 2v2.5M12 19.5V22M2 12h2.5M19.5 12H22M4.9 4.9l1.8 1.8M17.3 17.3l1.8 1.8M4.9 19.1l1.8-1.8M17.3 6.7l1.8-1.8"/>',
  night: '<path d="M20 14.5A8 8 0 0 1 9.5 4a8 8 0 1 0 10.5 10.5z"/>',
  cloudy: '<path d="M7 18h10a4 4 0 0 0 .5-8 6 6 0 0 0-11.5 1.5A3.3 3.3 0 0 0 7 18z"/><path d="M8 5.5l.8 1.2M3.5 9.5l1.3.6M12 3v1.4"/>',
  overcast: '<path d="M7 18h10a4 4 0 0 0 .5-8 6 6 0 0 0-11.5 1.5A3.3 3.3 0 0 0 7 18z"/>',
  fog: '<path d="M4 9h16M3 13h18M5 17h14"/>',
  rain: '<path d="M7 14h10a4 4 0 0 0 .5-8 6 6 0 0 0-11.5 1.5A3.3 3.3 0 0 0 7 14z"/><path d="M8 17l-1 3M12 17l-1 3M16 17l-1 3"/>',
  snow: '<path d="M7 14h10a4 4 0 0 0 .5-8 6 6 0 0 0-11.5 1.5A3.3 3.3 0 0 0 7 14z"/><path d="M8 18h.01M12 20h.01M16 18h.01M10 21.5h.01M14 21.5h.01"/>',
  storm: '<path d="M7 14h10a4 4 0 0 0 .5-8 6 6 0 0 0-11.5 1.5A3.3 3.3 0 0 0 7 14z"/><path d="M12 14l-2 4h3l-2 4"/>',
};
const icon = k => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">${WX_ICON[k] || WX_ICON.clear}</svg>`;
const DAYS = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"], MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
// The weather as a square widget (digital_twin.html .wx): the place, the temperature large, the sky, then the day
// and the season. What does not fit (the UTC offset, the sun's height, where the weather comes from) is in its tooltip.
function renderWx() {
  const el = $("#wxChip"); el.classList.toggle("on", S.mode === "realistic");
  if (S.mode !== "realistic") return;
  const [y, m, d] = S.date.split("-").map(Number), wd = DAYS[new Date(Date.UTC(y, m - 1, d)).getUTCDay()];
  const off = offsetS() / 3600, utc = `UTC${off >= 0 ? "+" : "−"}${Math.abs(off) % 1 ? Math.abs(off).toFixed(1) : Math.abs(off)}`;
  const sun = envOpts().sky, season = seasonState(S.season ? S.date : null, LAT, CLIMATE);
  const today = S.date === todayLocal(), live = S.weather && WX && today;
  const sky = live ? (WX.kind === "clear" && !WX.is_day ? "night" : WX.kind) : sun.elev > 0 ? "clear" : "night";
  // without a live reading the large line says why, in words
  const why = !S.weather ? "Weather off" : WX ? "Clear sky: the weather is for today"
    : wxStatus === "loading" ? "Asking for the weather…" : wxStatus === "offline" ? "Weather unavailable" : "No weather without a location";
  const temp = live && WX.temp_c != null ? `${Math.round(WX.temp_c)}°` : live ? "" : `<small>${why}</small>`;
  const text = live ? `${esc(WX.text)}${WX.wind_kmh ? ` · ${Math.round(WX.wind_kmh)} km/h` : ""}` : sun.elev > 0 ? "Sun up" : "Sun down";
  const where = PLACE ? PLACE.label : "No location: set it on the Location page";
  const seasonWords = !S.season ? "Season off (summer)" : season.tropics ? "Tropics: green all year"
    : `${SEASON_WORDS[season.name]}${season.snow ? " · snow lying" : season.name === "winter" && CLIMATE && !CLIMATE.snowy ? " · little snow here" : ""}`;
  const age = WX?.fetched_at ? Math.max(0, Math.round((Date.now() / 1000 - WX.fetched_at) / 60)) + " min ago" : "now";
  el.title = [where, `${wd} ${d} ${MONTHS[m - 1]} · ${fmt(S.hours)} ${PLACE ? utc : "your time"}${S.now ? " · now" : ""}`,
    live ? `${WX.text}${WX.temp_c != null ? `, ${Math.round(WX.temp_c)} °C` : ""}${WX.wind_kmh ? `, wind ${Math.round(WX.wind_kmh)} km/h` : ""}` : why,
    `${seasonWords} · sun ${sun.elev > 0 ? Math.round(sun.elev) + "° up" : "down"}`,
    live ? `Weather from Open-Meteo, ${age}${CLIMATE?.from ? ` · ${CLIMATE.from}` : ""}` : ""].filter(Boolean).join("\n");
  el.innerHTML = `<div class="place"><span>${esc(PLACE ? PLACE.label.split(",")[0] : "No location")}</span></div>
    <div class="temp">${temp}</div>
    <div class="sky">${icon(sky)}<span>${text}</span></div>
    <div class="when">${wd} ${d} ${MONTHS[m - 1]} · ${fmt(S.hours)}${S.now ? " · now" : ""}</div>
    <div class="more">${esc(seasonWords.split(" · ")[0])}${live ? " · Open-Meteo" : ""}</div>`;
}
async function loadWeather() {
  if (!ENV.weather_url || !PLACE) return;
  try {
    const r = await fetch(ENV.weather_url, { headers: { Accept: "application/json" } });
    if (!r.ok) throw new Error(r.status);
    const env = await r.json();
    WX = env.weather || null; CLIMATE = env.climate || CLIMATE; wxStatus = WX ? "live" : "offline";
  } catch (err) { wxStatus = WX ? "live" : "offline"; }
  syncNow(); applyEnv();
}

// ---------- viewer + plan ----------
const tip = $("#tip");
function showTip(id, at) {
  if (!id) { tip.style.display = "none"; return; }
  if (id.startsWith("room:")) { const [, fid, ...name] = id.split(":");
    tip.innerHTML = `<b>${esc(name.join(":"))}</b><span style="color:var(--muted)">${esc(floorById(fid).long)} · no terminal serves this room</span>`; }
  else if (id.startsWith("floor:")) { const f = floorById(id.slice(6)), list = equip.filter(e => e.floor === f.id);
    tip.innerHTML = `<b>${f.id} · ${f.long}</b><span style="color:var(--muted)">${list.length} assets · click to open this floor</span>`; }
  else { const e = byId.get(id), s = sim.get(id);
    tip.innerHTML = `<b>${esc(e.label)}</b><span style="color:var(--muted)">${e.type} · ${e.floor}${e.room_name ? ` · ${esc(e.room_name)}` : ""}${isZone(e) ? ` · ${s.temp.toFixed(1)} °F` : ""}</span>
      ${s.note ? `<div style="color:${C[s.status]};margin-top:3px">${esc(s.note)}</div>` : ""}`; }
  Object.assign(tip.style, { display: "block", left: (at.left + 14) + "px", top: (at.top + 12) + "px" });
}
const handlers = { onSelect: id => select(id), onFloor: f => selectFloor(f), onHover: showTip };
let viewer;
try { viewer = createViewer($("#view3d"), handlers); } catch (err) { $("#loading").textContent = "3D failed to start: " + err.message; throw err; }
$("#loading").remove();
const plan = createPlan($("#plan"), handlers);

// ---------- UI ----------
function renderFilters() {
  const had = document.activeElement?.id === "q", caret = had ? $("#q").selectionStart : 0;
  const count = (k, v) => equip.filter(e => matchesExcept(e, k) && (k === "sys" ? e.sys : k === "status" ? sim.get(e.id).status : e.type) === v).length;
  const chips = (k, vals, dot) => vals.map(v => `<button class="chip ${S.f[k].has(v) ? "on" : ""}" data-k="${k}" data-v="${v}">
    ${dot ? `<i class="dot" style="background:${C[v]}"></i>` : ""}${v}<span class="n">${count(k, v)}</span></button>`).join("");
  $("#filters").innerHTML = `<div class="grp soft">
    <label class="search"><svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="11" cy="11" r="7"/><path d="M20 20l-4-4"/></svg>
      <input id="q" placeholder="Search assets, zones, points…" value="${esc(S.q)}"><kbd>/</kbd></label>
    ${chips("sys", ALL.sys, true)}<span class="vsep"></span>${chips("status", ["alarm", "warning", "offline"], true)}<span class="vsep"></span>
    <select id="typeSel" aria-label="Type" class="chip" style="padding:4px 8px;background:var(--bg)"><option value="">All types</option>${ALL.type.map(t => `<option ${S.f.type.has(t) ? "selected" : ""}>${t}</option>`).join("")}</select>
    ${filtersOn() ? `<button class="link" id="clearF">Clear filters</button>` : ""}
    </div><span class="spacer"></span><div class="grp soft"><span class="lbl">Colour by</span>
    <div class="seg" id="colorSeg">${[["status", "Status"], ["temp", "Zone temp"], ["system", "System"], ["mapping", "Review"]]
      .map(([k, l]) => `<button data-c="${k}" class="${S.color === k ? "on" : ""}">${l}</button>`).join("")}</div></div>`;
  const q = $("#q"); q.oninput = () => { S.q = q.value; update(); };
  if (had) { q.focus(); q.setSelectionRange(caret, caret); }
  $("#filters").querySelectorAll(".chip[data-k]").forEach(b => b.onclick = () => { const s = S.f[b.dataset.k]; s.has(b.dataset.v) ? s.delete(b.dataset.v) : s.add(b.dataset.v); update(); });
  $("#typeSel").onchange = ev => { S.f.type = new Set(ev.target.value ? [ev.target.value] : []); update(); };
  $("#colorSeg").querySelectorAll("button").forEach(b => b.onclick = () => { S.color = b.dataset.c; update(); });
  if ($("#clearF")) $("#clearF").onclick = clearFilters;
}
function levelsSummary() {
  const n = k => FLOORS.filter(f => k(f)).length, basements = n(f => /^B\d*$/.test(f.id) || f.kind === "plant");
  const levels = n(f => f.kind === "zones" && !/^B\d*$/.test(f.id)), roof = n(f => f.kind === "roof");
  const rooms = REAL ? Object.values(D.rooms).reduce((a, r) => a + r.length, 0) : 0;
  return [`${levels} floor${levels === 1 ? "" : "s"}`, basements && (basements === 1 ? "basement" : basements + " basements"), roof && "roof"]
    .filter(Boolean).join(" + ") + (rooms ? ` · ${rooms} room${rooms === 1 ? "" : "s"}` : "");
}
// What the page says about where the building comes from: the graph's own floors and rooms, or inferred.
if (DRAWN) {
  const b = document.querySelector(".real .badge.inf"), drawn = FLOORS.filter(f => f.plan);
  const scales = [...new Set(drawn.map(f => f.plan.assumed ? "scale assumed" : f.plan.scale))].join(", ");
  b.textContent = "◆ Walls and rooms as drawn on the plans";
  b.title = `The walls and room outlines of ${drawn.map(f => f.name).join(", ")} are copied from the floor plans' own lines, at the printed scale (${scales})` + (drawn.some(f => f.plan.lined) ? ", with the floors lined up where they sit at the same place on their sheets" : "") + ". Wall height is not on a plan: 10 ft is assumed.";
  document.querySelector("#notes li:nth-child(2)").innerHTML = "<b>From the documents</b>: the levels; every room with its number, name and outline as drawn; each floor's walls as drawn, at the printed scale; which floor each unit is on, which room it serves or stands in, and where the plan draws it.";
  document.querySelector("#notes li:nth-child(3)").innerHTML = "<b>Assumed</b>: wall height (10 ft) and floor-to-floor height. A room whose walls do not close on the plan is a dashed square at its number. A floor without a plan keeps a generated layout. <b>Generated</b>: site and equipment models; no furniture, core or facade is drawn.";
  document.querySelector("#notes li:nth-child(4)").innerHTML = "<b>Simulated</b>: temperatures, alarms, fan speeds, point values. Units are inferred from each point's class.";
} else if (REAL) {
  const b = document.querySelector(".real .badge.inf");
  b.textContent = "◆ Floors & rooms from the plans · layout generated";
  b.title = "Levels, rooms and the room of every unit come from this project's knowledge graph (read from its floor plans and submittal). Room sizes, walls and geometry are generated; rooms keep the plan's arrangement.";
  document.querySelector("#notes li:nth-child(2)").innerHTML = "<b>From the documents</b>: the levels, every room with its number and name, which floor each unit is on and which room it serves or stands in, as published from the guided setup.";
  document.querySelector("#notes li:nth-child(3)").innerHTML = "<b>Generated</b>: room sizes and walls (rooms keep the plan's north–south, west–east order), furniture, facade, site, equipment models. Units are mounted by kind: boxes and heaters in the ceiling, mini-splits on a wall, plant on pads, air handlers and fans on the roof.";
  document.querySelector("#notes li:nth-child(4)").innerHTML = "<b>Simulated</b>: temperatures, alarms, fan speeds, point values. Units are inferred from each point's class.";
}
function clearFilters() { S.q = ""; Object.values(S.f).forEach(s => s.clear()); update(); }
function renderCrumbs() {
  const sel = S.sel && byId.get(S.sel), fl = sel ? sel.floor : S.floor;
  const c = [`<a data-go="site"><b>${esc(D.site.name)}</b></a>`];
  if (!fl) c.push(`<span>${equip.length} equipment · ${equip.reduce((a, x) => a + x.points.length, 0).toLocaleString()} points</span>`);
  if (fl) c.push(`<span class="sep">›</span><a data-go="floor" data-f="${fl}">${floorById(fl).long}</a>`);
  if (sel) c.push(`<span class="sep">›</span><span style="color:var(--text)">${esc(sel.label)}</span>`);
  $("#crumbs").innerHTML = c.join(" ");
  $("#crumbs").querySelectorAll("[data-go]").forEach(a => a.onclick = () => a.dataset.go === "site" ? (S.sel = null, selectFloor(null)) : selectFloor(a.dataset.f));
}
function renderFloorNav() {
  $("#floorNav").innerHTML = `<div class="lbl" style="margin:2px 2px 4px">Floors</div>` + FLOORS.map(f => {
    const list = equip.filter(e => e.floor === f.id), vis = list.filter(matches);
    const st = k => list.filter(e => sim.get(e.id).status === k).length;
    const zones = list.filter(isZone), avg = zones.length ? zones.reduce((a, e) => a + sim.get(e.id).temp, 0) / zones.length : null;
    const segs = ["alarm", "warning", "offline", "normal"].map(k => `<i style="width:${100 * st(k) / list.length}%;background:${C[k]}"></i>`).join("");
    const al = st("alarm"), wa = st("warning");
    return `<div class="floor ${S.floor === f.id ? "on" : ""}" data-f="${f.id}" style="${filtersOn() && !vis.length ? "opacity:.45" : ""}">
      <div class="fid">${f.id}</div><div class="fname">${f.long}</div>
      <div class="fstats"><span>${filtersOn() ? `<b style="color:var(--text)">${vis.length}</b>/` : ""}${list.length} assets</span>${avg ? `<span>${avg.toFixed(1)} °F</span>` : ""}</div>
      <div class="bar">${segs}</div>
      ${al || wa ? `<span class="pill badge" style="border-color:${al ? C.alarm : C.warning};color:${al ? "#F2948E" : "#F0C27A"}">${al ? al + " alarm" : wa + " warn"}</span>` : ""}</div>`;
  }).join("") + `<button class="btn" id="allFloors" ${S.floor ? "" : "disabled"}>Whole building</button>`;
  $("#floorNav").querySelectorAll(".floor").forEach(el => el.onclick = () => selectFloor(el.dataset.f === S.floor ? null : el.dataset.f));
  $("#allFloors").onclick = () => { S.sel = null; selectFloor(null); };
}
function legendHTML() {
  if (S.color === "impact") return `<span>Impact</span><span><i class="dot" style="background:${C.warning}"></i> shut down</span>`
    + `<span><i class="dot" style="background:${C.alarm}"></i> loses service</span><span><i class="dot" style="background:#5A6068"></i> not affected</span>`;
  if (S.color === "trace") return `<span>Trace</span><span><i class="dot" style="background:${C.Airside}"></i> on the path</span>`
    + `<span><i class="dot" style="background:${C.warning}"></i> warning</span><span><i class="dot" style="background:${C.alarm}"></i> alarm</span><span><i class="dot" style="background:#5A6068"></i> elsewhere</span>`;
  if (S.color === "temp") return `<span>Zone temp vs setpoint</span><span>−4°F</span><span class="grad"></span><span>+4°F</span>`;
  const keys = { status: ["normal", "warning", "alarm", "offline"], system: ALL.sys, mapping: ["confirmed", "proposed"] }[S.color];
  const name = { status: "Status (simulated)", system: "System", mapping: "Review status" }[S.color];
  return `<span>${name}</span>` + keys.map(k => `<span><i class="dot" style="background:${C[k]}"></i> ${k}</span>`).join("")
    + `<span class="vsep"></span><span><i class="dot" style="background:#4da3e8"></i> air</span><span><i class="dot" style="background:#5fd0ff"></i> chilled water</span><span><i class="dot" style="background:#ff8a4c"></i> hot water</span>`;
}
function renderDetail() {
  const el = $("#detail"), e = S.sel && byId.get(S.sel);
  if (!e) {
    const f = S.floor && floorById(S.floor), list = equip.filter(x => !f || x.floor === f.id);
    const order = ["alarm", "offline", "warning"], flagged = list.filter(x => sim.get(x.id).status !== "normal").sort((a, b) => order.indexOf(sim.get(a.id).status) - order.indexOf(sim.get(b.id).status));
    const types = {}; list.forEach(x => types[x.type] = (types[x.type] || 0) + 1);
    el.innerHTML = `<div class="dh"><div class="lbl">${f ? "Floor" : "Building"}</div><h2>${f ? f.id + " · " + f.long : esc(D.site.name)}</h2>
      <div class="tags"><span class="badge">${list.length} assets</span><span class="badge">${list.reduce((a, x) => a + x.points.length, 0)} points</span>${f ? "" : `<span class="badge">${levelsSummary()}</span>`}</div></div>
      <div class="sec"><h4>Needs attention <span>${flagged.length}</span></h4><div class="chain">${flagged.slice(0, 14).map(x =>
        `<div class="node" data-id="${x.id}"><i class="dot" style="background:${C[sim.get(x.id).status]}"></i><span>${esc(x.label)}</span><span class="fl">${x.floor}</span></div>
         <div class="via" style="padding:0 0 4px 24px">${esc(sim.get(x.id).note)}</div>`).join("") || `<div style="color:var(--muted)">All normal</div>`}</div></div>
      <div class="sec"><h4>Asset mix</h4><div class="chain">${Object.entries(types).sort((a, b) => b[1] - a[1]).map(([t, n]) =>
        `<div class="node" data-type="${esc(t)}"><span>${esc(t)}</span><span class="fl">${n}</span></div>`).join("")}</div></div>
      <div class="sec" style="color:var(--muted);border:0">Click ${f ? "a zone or piece of equipment" : "the building or a floor"} to go in. Lines show what feeds the selection: air, chilled water, hot water.</div>`;
  } else {
    const s = sim.get(e.id), chain = chainUp(e.id), dn = down.get(e.id) || [], kids = parts.get(e.id) || [], parent = e.parent && byId.get(e.parent);
    const kpis = isZone(e) ? [["Zone temp", s.temp.toFixed(1), "°F"], ["Setpoint", s.sp, "°F"], ["Airflow", s.flow, "cfm"], ["Damper", s.damper, "%"]]
      : [["Load", s.load, "%"], ["Speed", Math.round((s.speed || 0) * 100), "%"], ["Serves", dn.length, "assets"], ["Points", e.points.length, ""]];
    const node = (id, extra = "") => { const x = byId.get(id); return `<div class="node" data-id="${id}"><i class="dot" style="background:${C[sim.get(id).status]}"></i>
      <span>${esc(x.label)}</span><span class="fl">${x.type} · ${x.floor}</span></div>${extra}`; };
    el.innerHTML = `<div class="dh"><div class="crumbs"><a data-go="floor" data-f="${e.floor}">${e.floor}</a><span class="sep">›</span><span>${esc(e.type)}</span></div>
        <h2>${esc(e.label)} ${pill(s.status)}</h2>
        <div class="tags"><span class="badge">brick:${esc(e.cls)}</span><span class="badge"><i class="dot" style="background:${C[e.sys]}"></i>${e.sys}</span>${isZone(e) ? `<span class="badge">${esc(e.name)}</span>` : ""}</div>
        ${s.note ? `<div class="flag ${s.status}">${esc(s.note)}</div>` : ""}</div>
      <div class="sec"><h4>Live <span class="badge sim">simulated</span></h4><div class="kpis">${kpis.map(([k, v, u]) => `<div class="kpi"><div class="k">${k}</div><div class="v">${v} <small>${u}</small></div></div>`).join("")}</div></div>
      <div class="sec"><h4>Served by <span>${chain.length}</span></h4><div class="chain">${chain.length ? chain.map(c =>
        node(c.id, `<div class="via" style="padding:0 0 3px ${22 + c.depth * 12}px">↳ feeds ${esc(byId.get(c.from).label)} via ${c.via}</div>`)).join("") : `<div style="color:var(--muted)">Nothing upstream in the graph</div>`}</div></div>
      ${dn.length ? `<div class="sec"><h4>Serves <span>${dn.length}</span></h4><div class="chain">${dn.slice(0, 8).map(d => node(d.id)).join("")}${dn.length > 8 ? `<div class="via">+ ${dn.length - 8} more</div>` : ""}</div></div>` : ""}
      ${parent || kids.length ? `<div class="sec"><h4>Composition</h4><div class="chain">${parent ? `<div class="lbl" style="margin:2px 0">Part of</div>` + node(parent.id) : ""}
        ${kids.length ? `<div class="lbl" style="margin:6px 0 2px">Has parts (${kids.length})</div>` + kids.slice(0, 6).map(k => node(k)).join("") : ""}</div></div>` : ""}
      <div class="sec"><h4>Points <span>${e.points.length}</span></h4><input class="mini-input" placeholder="Filter points…" id="ptq"><table class="pts" id="ptsTable"></table></div>
      <div class="sec"><h4>Provenance</h4><div class="prov">
        <div>Source</div><div>${esc(e.file)} · ${esc(e.row)}</div><div>Equipment id</div><div>${esc(e.id)}</div>
        <div>Class method</div><div>${e.method} · confidence ${e.conf}</div><div>Review</div><div>${pill(e.status)}</div>
        ${e.floor_src === "plans" ? `<div>Floor</div><div><span class="badge">from the plans</span> ${esc(floorById(e.floor).name)}${floorById(e.floor).sheet ? ` · ${esc(floorById(e.floor).sheet)}` : ""}</div>`
          : `<div>Floor</div><div><span class="badge inf">inferred</span> ${isZone(e) && servedBy(e) ? `served by ${esc(servedBy(e))} → ${e.floor}` : `from type → ${e.floor}`}</div>`}
        ${e.room_name ? `<div>Room</div><div><span class="badge">from the documents</span> ${e.room_rel === "serves" ? "serves" : "in"} ${esc(e.room_name)}</div>` : ""}
        <div>Geometry</div><div><span class="badge inf">generated</span> ${isZone(e) ? (e.room_name ? "room layout, " : "room, ") + "box in the ceiling" : e.type.toLowerCase() + " model, " + ({ ceiling: "hung from the ceiling", wall: "on the wall", floor: "on a pad on the floor", roof: "on the roof" })[mountOf(e)]}</div></div></div>
      <div class="sec"><div class="actions">${D.links?.[e.id] ? `<a class="btn" href="${esc(D.links[e.id])}" target="_top" style="text-decoration:none">Open in Equipments ↗</a>` : ""}<button class="btn" id="clearSel">Close</button></div></div>`;
    const drawPts = q => { $("#ptsTable", el).innerHTML = e.points.filter(p => !q || (p.n + " " + p.c).toLowerCase().includes(q)).map(p =>
      `<tr><td>${esc(p.n)}<div class="cls">${esc(p.c || "unmapped")} · ${p.m} ${p.conf}${p.s !== "proposed" ? ` · <span style="color:${C[p.s] || "#999"}">${p.s}</span>` : ""}</div></td><td class="v">${pointValue(e, p)}</td></tr>`).join(""); };
    drawPts(""); $("#ptq", el).oninput = ev => drawPts(ev.target.value.toLowerCase());
    $("#clearSel", el).onclick = () => select(null);
  }
  el.querySelectorAll(".node[data-id]").forEach(n => n.onclick = () => select(n.dataset.id));
  el.querySelectorAll(".node[data-type]").forEach(n => n.onclick = () => { S.f.type = new Set([n.dataset.type]); update(); });
  el.querySelectorAll("[data-go=floor]").forEach(a => a.onclick = () => selectFloor(a.dataset.f));
}
function renderToolbar() {
  $("#modeSeg").querySelectorAll("button").forEach(b => b.classList.toggle("on", b.dataset.m === S.mode));
  $("#explodeSeg").style.display = S.mode === "analysis" ? "" : "none";
  $("#explodeSeg").querySelectorAll("button").forEach(b => b.classList.toggle("on", +b.dataset.x === +S.exploded));
  $("#overlayBtn").style.display = S.mode === "realistic" ? "" : "none";
  $("#surrBtn").style.display = S.mode === "realistic" ? "" : "none";
  for (const [id, on] of [["overlayBtn", S.overlay], ["systemsBtn", S.systems], ["labelsBtn", S.labels], ["cutBtn", S.cut != null], ["planBtn", S.plan], ["hqBtn", S.hq], ["surrBtn", S.surroundings]]) $("#" + id).classList.toggle("on", on);
  $("#cutBox").classList.toggle("on", S.cut != null);
  $("#timeBox").classList.toggle("on", S.mode === "realistic");
  $(".view").classList.toggle("analysis", S.mode !== "realistic");
  $("#sceneRows").style.display = S.mode === "realistic" ? "" : "none";
  for (const [id, on] of [["nowBtn", S.now], ["seasonBtn", S.season], ["weatherBtn", S.weather]]) $("#" + id).classList.toggle("on", on);
  $("#timeRange").value = S.hours; $("#timeLbl").textContent = fmt(S.hours); $("#dateIn").value = S.date;
  renderWx();
  $("#dock").classList.toggle("on", S.plan);
  $("#legend").innerHTML = legendHTML();
}
// Tells the app what is selected (the agent's context), once per change; only inside the app's bridge frame.
let sentContext = "";
function emitContext() {
  if (parent === window) return;
  const key = (S.floor || "") + "|" + (S.sel || "");
  if (key === sentContext) return;
  sentContext = key;
  const f = S.floor && floorById(S.floor), e = S.sel && byId.get(S.sel);
  parent.postMessage({ pm: "event", value: { name: "context",
    floor: f ? { id: f.id, label: f.name } : null,
    sel: e ? { id: e.id, label: e.label || e.name, type: e.type || "" } : null } }, "*");
}
function update(viewOpts = {}) {
  emitContext();
  renderFilters(); renderCrumbs(); renderFloorNav(); renderDetail(); renderToolbar();
  viewer.set({ color: S.color, match: matches, sel: S.sel, floor: S.floor, ...viewOpts });
  if (S.plan) plan.render({ ...S, match: matches, filtersOn: filtersOn() });
}
function clearTrace() { TRACE.src = null; TRACE.ids = new Set(); TRACE.edges = []; if (S.color === "trace") S.color = "status"; }
function select(id) { clearTrace(); S.sel = id; if (id) S.floor = byId.get(id).floor; update(); }
function selectFloor(fid) { S.floor = fid; if (S.sel && byId.get(S.sel).floor !== fid) S.sel = null; plan.fit(); update(); }

$("#modeSeg").querySelectorAll("button").forEach(b => b.onclick = () => { S.mode = b.dataset.m; update({ mode: S.mode }); });
$("#explodeSeg").querySelectorAll("button").forEach(b => b.onclick = () => { S.exploded = b.dataset.x === "1"; update({ exploded: S.exploded }); });
$("#overlayBtn").onclick = () => { S.overlay = !S.overlay; update({ overlay: S.overlay }); };
$("#systemsBtn").onclick = () => { S.systems = !S.systems; update({ systems: S.systems }); };
$("#labelsBtn").onclick = () => { S.labels = !S.labels; update({ labels: S.labels }); };
$("#surrBtn").onclick = () => { S.surroundings = !S.surroundings; update({ surroundings: S.surroundings }); };
$("#hqBtn").onclick = () => { S.hq = !S.hq; update({ hq: S.hq }); };
$("#cutBtn").onclick = () => { S.cut = S.cut == null ? +$("#cutRange").value : null; update({ cut: S.cut }); };
$("#cutRange").oninput = ev => { S.cut = +ev.target.value; viewer.set({ cut: S.cut }); };
$("#planBtn").onclick = () => { S.plan = !S.plan; update(); };
$("#resetCam").onclick = () => viewer.resetCamera();
function fmt(h) { const m = Math.round(h * 60) % 1440; return `${String(Math.floor(m / 60)).padStart(2, "0")}:${String(m % 60).padStart(2, "0")}`; }
let tTimer = 0;
function applyEnv() { update(envOpts()); }
$("#timeRange").oninput = ev => { S.hours = +ev.target.value; S.now = false; $("#timeLbl").textContent = fmt(S.hours);
  $("#nowBtn").classList.remove("on"); clearTimeout(tTimer); tTimer = setTimeout(applyEnv, 40); };
$("#dateIn").onchange = ev => { if (!ev.target.value) return; S.date = ev.target.value; S.now = false; applyEnv(); };
$("#nowBtn").onclick = () => { S.now = !S.now; syncNow(); applyEnv(); };
$("#seasonBtn").onclick = () => { S.season = !S.season; applyEnv(); };
$("#weatherBtn").onclick = () => { S.weather = !S.weather; applyEnv(); };
// Now follows the building's clock: once a minute, the sun moves on
setInterval(() => { if (S.now && S.mode === "realistic") { syncNow(); applyEnv(); } }, 60000);
setInterval(loadWeather, 10 * 60000);
$("#notesBtn").onclick = () => $("#notes").classList.toggle("on");

// ---------- Display: what floats on the 3D view ----------
// Each group (the tools, the legend, the time bar, the weather widget, the tips) can be switched off, or all of them
// at once (the menu's Hide all, or H). The choice is remembered on this browser; ?compact=1 always shows the tools.
const UI_KEYS = ["tools", "legend", "time", "wx", "tips"], COMPACT = document.documentElement.classList.contains("compact");
const UI = Object.fromEntries(UI_KEYS.map(k => [k, true]));
let uiBefore = null;  // what was on before H hid everything, so H brings the same back
try { if (!COMPACT) Object.assign(UI, JSON.parse(localStorage.getItem("twin.ui") || "{}")); } catch {}
function renderUi(save = true) {
  const view = $(".view");
  for (const k of UI_KEYS) view.classList.toggle("no-" + k, !UI[k]);
  view.classList.toggle("bare", UI_KEYS.every(k => !UI[k]));
  document.querySelectorAll(".sw[data-ui]").forEach(b => { b.classList.toggle("on", !!UI[b.dataset.ui]); b.setAttribute("aria-pressed", String(!!UI[b.dataset.ui])); });
  if (save && !COMPACT) try { localStorage.setItem("twin.ui", JSON.stringify(UI)); } catch {}
}
function setAllUi(on) { for (const k of UI_KEYS) UI[k] = on; renderUi(); if (on) showTips(); }
function toggleAllUi() {
  if (UI_KEYS.some(k => UI[k])) { uiBefore = { ...UI }; setAllUi(false); }
  else { Object.assign(UI, uiBefore && UI_KEYS.some(k => uiBefore[k]) ? uiBefore : Object.fromEntries(UI_KEYS.map(k => [k, true]))); renderUi(); showTips(); }
}
// the tips say how to move, then get out of the way: gone after a few seconds or the first drag
let tipsTimer = 0;
function showTips() { const h = $("#hint"); h.classList.remove("gone"); clearTimeout(tipsTimer); tipsTimer = setTimeout(() => h.classList.add("gone"), 9000); }
$("#view3d").addEventListener("pointerdown", () => $("#hint").classList.add("gone"));
document.querySelectorAll(".sw[data-ui]").forEach(b => b.onclick = () => { UI[b.dataset.ui] = !UI[b.dataset.ui]; renderUi(); if (b.dataset.ui === "tips" && UI.tips) showTips(); });
$("#uiNone").onclick = () => setAllUi(false);
$("#uiAll").onclick = () => setAllUi(true);
const uiPop = (on) => { $("#uiPop").classList.toggle("on", on); $("#uiMenu").setAttribute("aria-expanded", String(on)); };
$("#uiMenu").onclick = () => uiPop(!$("#uiPop").classList.contains("on"));
document.addEventListener("pointerdown", ev => { if (!ev.target.closest(".uimenu")) uiPop(false); });
renderUi(false); showTips();
document.addEventListener("keydown", ev => {
  if (ev.target.tagName === "INPUT" || ev.target.tagName === "SELECT") { if (ev.key === "Escape") ev.target.blur(); return; }
  if (ev.key === "/") { ev.preventDefault(); $("#q").focus(); }
  if ((ev.key === "h" || ev.key === "H") && !ev.metaKey && !ev.ctrlKey && !ev.altKey) toggleAllUi();
  if (ev.key === "Escape" && $("#uiPop").classList.contains("on")) { uiPop(false); return; }
  if (ev.key === "Escape") S.sel ? select(null) : S.floor ? selectFloor(null) : clearFilters();
  if (ev.key === "[" || ev.key === "]") {
    const top = FLOORS.length - 1, i = S.floor ? FLOOR_IDX[S.floor] : ev.key === "]" ? -1 : top + 1, n = Math.max(0, Math.min(top, i + (ev.key === "]" ? 1 : -1)));
    selectFloor(Object.keys(FLOOR_IDX).find(k => FLOOR_IDX[k] === n));
  }
});
setInterval(() => { drift(); viewer.repaint(); renderFloorNav();
  if (S.sel && isZone(byId.get(S.sel))) { const k = $("#detail .kpi .v"); if (k) k.innerHTML = sim.get(S.sel).temp.toFixed(1) + " <small>°F</small>"; } }, 3000);
update(envOpts());
loadWeather();
// impact(src, ids): colour the twin by what a shutdown of `src` takes out (agent tours); impact(null) clears it.
function impact(src, ids = []) {
  IMPACT.src = src; IMPACT.ids = new Set(ids); S.color = src ? "impact" : "status"; update();
}
window.__twin = { S, viewer, select, selectFloor, update, impact };

// ---------- command API (docs/viewer-commands.md): the React shell, the agent and voice drive the twin ----------
// Same protocol and receipts as the 3D viewers (equipment3d/commands.js, inlined by twin_view.render_html).
const norm = s => String(s ?? "").toLowerCase().replace(/[^a-z0-9]+/g, "");
const ORD = { first: 1, second: 2, third: 3, fourth: 4, fifth: 5, sixth: 6, seventh: 7, eighth: 8, ninth: 9, tenth: 10,
  one: 1, two: 2, three: 3, four: 4, five: 5, six: 6, seven: 7, eight: 8, nine: 9, ten: 10 };
function floorOf(text) {
  const t = String(text ?? "").trim().toLowerCase();
  if (!t || /^(all|whole|building|whole building|none|everything)$/.test(t)) return null;
  const exact = FLOORS.find(f => [f.id, f.name, f.long].some(x => norm(x) === norm(t)));
  if (exact) return exact.id;
  if (/roof|penthouse|top/.test(t)) { const f = FLOORS.find(f => f.kind === "roof"); if (f) return f.id; }
  if (/basement|plant|cellar|below/.test(t)) { const f = FLOORS.find(f => /^B/.test(f.id) || f.kind === "plant"); if (f) return f.id; }
  if (/ground/.test(t)) { const f = FLOORS.find(f => /^(L1|GF|G|1)$/i.test(f.id)); if (f) return f.id; }
  const word = Object.keys(ORD).find(w => new RegExp(`\\b${w}\\b`).test(t)), m = t.match(/-?\d+/);
  const n = m ? +m[0] : word ? ORD[word] : null;
  if (n != null) {
    const f = FLOORS.find(f => new RegExp(`^(L|F|LEVEL ?|FLOOR ?)0*${n}$`, "i").test(f.id) || new RegExp(`\\b0*${n}\\b`).test(f.name));
    if (f) return f.id;
  }
  throw new Error(`no floor “${text}”; floors: ${FLOORS.map(f => `${f.id} (${f.name})`).join(", ")}`);
}
function equipOf(text) {
  const t = norm(text);
  if (!t) throw new Error("say which unit");
  const hit = byId.get(text) || equip.find(e => norm(e.label || e.name) === t) || equip.find(e => norm(e.name) === t)
    || equip.find(e => norm(e.label || e.name).endsWith(t)) || equip.find(e => norm(e.label || e.name).includes(t));
  if (!hit) throw new Error(`no unit or room “${text}” in the twin`);
  return hit;
}
function twinState() {
  return { floor: S.floor, selected: S.sel, mode: S.plan ? "2d" : "3d", style: S.mode, explode: S.exploded ? 1 : 0,
    labels: S.labels, systems: S.systems, surroundings: S.surroundings, overlay: S.overlay, color: S.color, q: S.q,
    section: { on: S.cut != null, at: S.cut == null ? null : (S.cut + 36) / 72 }, hour: S.hours, quality: S.hq ? "high" : "low",
    now: S.now, date: S.date, season: S.season, weather: S.weather,
    trace: TRACE.src ? { from: TRACE.src, units: TRACE.ids.size } : null, values: D.state ? D.state.title : "page",
    place: PLACE ? PLACE.label : null, weather_now: WX && S.weather ? `${WX.text}, ${Math.round(WX.temp_c)} °C` : null };
}
function twinRestore(st) {
  clearTrace();
  Object.assign(S, { floor: st.floor, sel: st.selected, plan: st.mode === "2d", mode: st.style, exploded: !!st.explode,
    labels: st.labels, systems: st.systems, surroundings: st.surroundings, overlay: st.overlay, color: st.color, q: st.q,
    cut: st.section.on ? st.section.at * 72 - 36 : null, hours: st.hour, hq: st.quality !== "low",
    now: st.now ?? S.now, date: st.date ?? S.date, season: st.season ?? S.season, weather: st.weather ?? S.weather });
  syncNow();
  update({ mode: S.mode, exploded: S.exploded, labels: S.labels, systems: S.systems, surroundings: S.surroundings,
    overlay: S.overlay, cut: S.cut, hq: S.hq, ...envOpts() });
}
// "2026-07-15", a month ("July"), or a season ("winter": its middle, in the building's hemisphere)
const MONTH_NAMES = ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december"];
function dateOf(text) {
  const t = String(text ?? "").trim().toLowerCase(), year = +todayLocal().slice(0, 4);
  if (/^\d{4}-\d{2}-\d{2}$/.test(t)) return t;
  if (t === "today" || t === "now") return todayLocal();
  const mi = MONTH_NAMES.findIndex(n => t.startsWith(n.slice(0, 3)));
  const season = { winter: 0, spring: 3, summer: 6, autumn: 9, fall: 9 }[t];
  const month = mi >= 0 ? mi : season != null ? (season + (LAT < 0 ? 6 : 0)) % 12 : null;
  if (month == null) throw new Error(`date is YYYY-MM-DD, a month or a season, not “${text}”`);
  return `${year}-${String(month + 1).padStart(2, "0")}-${season != null ? "20" : "15"}`;
}
const bool = (v, cur) => (v === undefined || v === null || v === "toggle") ? !cur : !!v;
if (window.Commands) window.Commands.create({
  viewer: "digital_twin", state: twinState, restore: twinRestore,
  handlers: {
    show_floor: ({ floor }) => { const f = floorOf(floor); S.sel = null; selectFloor(f); return { floor: f, label: f ? floorById(f).long : "Whole building" }; },
    select: ({ target, unit, id }) => { const e = equipOf(target ?? unit ?? id); select(e.id); return { id: e.id, label: e.label || e.name, floor: e.floor }; },
    focus: ({ target, unit, id }) => {
      if (!(target ?? unit ?? id)) { select(null); return { cleared: true }; }
      const e = equipOf(target ?? unit ?? id); select(e.id); return { id: e.id, label: e.label || e.name, floor: e.floor };
    },
    // trace: what a unit feeds (direction down), what feeds it (up), or the way from one unit to another (to), drawn
    // as flow lines with the units on it lit and the rest greyed; a person's click clears it
    trace: ({ from, to, direction, clear }) => {
      if (clear || !from) { clearTrace(); update(); return { cleared: true }; }
      const a = equipOf(from), name = u => u.label || u.name;
      let edges, end = null;
      if (to) {
        end = equipOf(to); edges = route(a.id, end.id);
        if (!edges.length) throw new Error(`no way from ${name(a)} to ${name(end)} in the graph`);
        select(end.id);
      } else if (direction === "up") { edges = chainUp(a.id); select(a.id); }
      else { edges = (down.get(a.id) || []).map(d => ({ from: a.id, id: d.id, via: d.via, depth: 0 })); clearTrace(); S.sel = null; }
      if (!edges.length) throw new Error(`${name(a)} ${direction === "up" ? "has nothing feeding it" : "feeds nothing"} in the graph`);
      TRACE.src = a.id; TRACE.ids = new Set([a.id, ...edges.flatMap(e => [e.id, e.from])]); TRACE.edges = edges; S.color = "trace";
      update();
      const units = [...new Set(edges.map(e => e.id))].map(id => byId.get(id)), types = {}, floors = {};
      for (const u of units) { types[u.type] = (types[u.type] || 0) + 1; const f = floorById(u.floor)?.name || u.floor; floors[f] = (floors[f] || 0) + 1; }
      return { from: name(a), to: end ? name(end) : null, direction: to ? "path" : direction || "down", count: units.length,
        ...(to ? { steps: [name(a), ...edges.map(e => name(byId.get(e.id)))] } : { units: units.slice(0, 12).map(name) }),
        types, floors, flagged: units.filter(u => sim.get(u.id).status !== "normal").map(u => ({ name: name(u), status: sim.get(u.id).status, note: sim.get(u.id).note })).slice(0, 8) };
    },
    highlight: ({ targets, target, clear }) => {
      if (clear) { S.q = ""; update(); return { cleared: true }; }
      const list = targets ?? (target ? [target] : []);
      if (!list.length) throw new Error("say what to highlight");
      S.q = String(list[0]); update(); return { q: S.q, matches: equip.filter(matches).length };
    },
    set_view: (a) => {
      const v = {};
      if (a.mode) { if (!["2d", "3d"].includes(a.mode)) throw new Error("mode is 2d or 3d"); S.plan = a.mode === "2d"; }
      if (a.style) { if (!["analysis", "realistic"].includes(a.style)) throw new Error("style is analysis or realistic"); S.mode = a.style; v.mode = S.mode; }
      if ("explode" in a) { S.exploded = typeof a.explode === "number" ? a.explode > 0.05 : bool(a.explode, S.exploded); v.exploded = S.exploded; }
      for (const k of ["labels", "systems", "surroundings", "overlay"]) if (k in a) { S[k] = bool(a[k], S[k]); v[k] = S[k]; }
      if ("section" in a || "section_at" in a) {
        const on = "section" in a ? bool(a.section, S.cut != null) : true;
        S.cut = on ? ("section_at" in a ? window.Commands.num(a.section_at, "section_at") * 72 - 36 : (S.cut ?? 6)) : null; v.cut = S.cut;
      }
      if (a.color_by) { if (!["status", "system", "mapping"].includes(a.color_by)) throw new Error("color_by is status, system or mapping"); S.color = a.color_by; }
      if ("hour" in a) { S.hours = window.Commands.num(a.hour, "hour", 0, 24) % 24; S.now = false; }
      if ("date" in a) { S.date = dateOf(a.date); S.now = false; }
      if ("now" in a) { S.now = bool(a.now, S.now); syncNow(); }
      for (const k of ["season", "weather"]) if (k in a) S[k] = bool(a[k], S[k]);
      if (["hour", "date", "now", "season", "weather"].some(k => k in a)) Object.assign(v, envOpts());
      if (a.quality) { S.hq = a.quality !== "low" && a.quality !== "medium"; v.hq = S.hq; }
      update(v);
      if (a.preset || a.view) viewer.resetCamera();
      return twinState();
    },
  },
});
