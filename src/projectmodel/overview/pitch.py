"""The pitch: one line. First the graph, then the agents. A story in two acts that the person can drive.

Act 1, the graph: the five kinds of source a project already produces are read one at a time, and what each gives
(rooms, equipment, relationships, points, matched names) flies out of its row into a 3D graph.
Act 2, the agents: three questions, each answered by walking that graph hop by hop (why a room is warm, what stops if
an air handler shuts down, where a setpoint was read). A trace lists every hop with what was found and its source,
and ends in one line. The person can pick a question, hover or click a hop, turn the graph, pause and step.

The building is illustrative (a plant, three air handlers, twelve boxes and rooms, like Alpha's); the page says so.
Its two buttons open the projects and the guided setup.

The page is one standalone document: app/views/pitch.py shows it in Streamlit, api/overview.py serves it to the React
app. It uses the app's tokens in both themes (docs/design-language.md)."""

from __future__ import annotations

from ..fonts import with_fonts

PAGE = """<!doctype html>
<html lang="en" data-theme="__THEME__"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>The idea · Graph Builder</title>
<!--__FONTS__-->
<style>
/* The app's tokens (web/src/styles/tokens.css), dark first; the canvas reads the same colours as r,g,b. */
:root { --bg:#202020; --surface:#252525; --line:#454545; --line-strong:#585858; --text:#f0f0f0; --text-2:#d0d0d0;
  --mute:#b0b0b0; --faint:#8a8a8a; --accent:#7cc1fa; --accent-hover:#a6d5fc; --accent-soft:rgba(124,193,250,.12);
  --accent-line:rgba(124,193,250,.5); --on-accent:#202020; --good:#89b445; --warn:#da8a39; --bad:#ff644c;
  --c-bg:32,32,32; --c-text:240,240,240; --c-acc:124,193,250; --c-good:137,180,69; --c-warn:218,138,57; --c-bad:255,100,76;
  --mono:ui-monospace,"SF Mono",Menlo,monospace; --ease:cubic-bezier(.2,.7,.2,1); --left:clamp(380px,35vw,500px); }
[data-theme=light] { --bg:#f0f0f0; --surface:#ffffff; --line:#d8d8d8; --line-strong:#c0c0c0; --text:#303030; --text-2:#505050;
  --mute:#707070; --faint:#a0a0a0; --accent:#1792e5; --accent-hover:#005eac; --accent-soft:rgba(23,146,229,.08);
  --accent-line:rgba(23,146,229,.45); --on-accent:#ffffff; --good:#007000; --warn:#c98a12; --bad:#ee3124;
  --c-bg:240,240,240; --c-text:48,48,48; --c-acc:23,146,229; --c-good:0,112,0; --c-warn:201,138,18; --c-bad:238,49,36; }
* { box-sizing:border-box; margin:0; }
html,body { height:100%; background:var(--bg); color:var(--text); font:400 14px/1.45 "Roobert",system-ui,sans-serif; overflow:hidden; }
button { font:inherit; color:inherit; background:none; border:0; cursor:pointer; }
main { position:relative; height:100%; }
canvas { position:absolute; inset:0; width:100%; height:100%; cursor:grab; }
canvas.drag { cursor:grabbing; }

.left { position:absolute; left:0; top:0; bottom:0; width:var(--left); padding:36px 0 28px 40px; display:flex; flex-direction:column;
  pointer-events:none; }
.left > * { pointer-events:auto; }
h1 { font-weight:400; font-size:clamp(38px,4.1vw,58px); line-height:1.02; letter-spacing:-.035em; }
h1 span { display:block; opacity:0; transform:translateY(12px); animation:in .9s var(--ease) .1s forwards; }
h1 span + span { color:var(--accent); animation-delay:.35s; }
.sub { color:var(--mute); font-size:15px; margin-top:16px; max-width:430px; opacity:0; animation:in .9s ease .7s forwards; }
@keyframes in { to { opacity:1; transform:none; } }

.acts { display:flex; gap:12px; margin-top:26px; }
.acts button { flex:1; text-align:left; padding:0 0 9px; position:relative; color:var(--faint); font-size:16px; transition:color .18s; }
.acts button small { font:400 12px var(--mono); margin-right:8px; }
.acts button::before, .acts button i { content:""; position:absolute; left:0; bottom:0; height:2px; }
.acts button::before { right:0; background:var(--line); }
.acts button i { background:var(--accent); width:0; }
.acts button.on, .acts button:hover { color:var(--text); }

.panel { flex:1; min-height:0; margin-top:18px; display:none; flex-direction:column; }
.panel.on { display:flex; }

/* Act 1: what was read */
.src { display:flex; align-items:center; gap:12px; height:42px; border-bottom:1px solid var(--line); color:var(--faint); transition:color .3s; }
.src .ic { width:8px; height:8px; border:1px solid var(--faint); transform:rotate(45deg); flex:none; transition:all .3s; }
.src b { font-weight:400; flex:1; }
.src em { font-style:normal; font:400 12px var(--mono); opacity:0; transition:opacity .3s; }
.src.live { color:var(--text); } .src.live .ic { border-color:var(--accent); background:var(--accent); }
.src.live em { opacity:1; color:var(--accent); }
.src.done { color:var(--text-2); } .src.done .ic { border-color:var(--good); background:var(--good); }
.src.done em { opacity:1; color:var(--mute); }
.stats { display:flex; gap:28px; margin-top:22px; }
.stats div { font-size:12px; letter-spacing:1.2px; text-transform:uppercase; color:var(--faint); }
.stats b { display:block; font-weight:400; font-size:34px; letter-spacing:-.02em; color:var(--text); line-height:1.1; font-variant-numeric:tabular-nums; }

/* Act 2: the agent */
.chips { display:flex; flex-direction:column; gap:6px; }
.chips button { text-align:left; border:1px solid var(--line-strong); border-radius:4px; padding:7px 11px; color:var(--mute); transition:all .12s; display:flex; gap:10px; }
.chips button small { font:400 12px var(--mono); color:var(--faint); padding-top:1px; }
.chips button:hover { border-color:var(--text-2); color:var(--text); }
.chips button.on { border-color:var(--accent-line); background:var(--accent-soft); color:var(--text); }
.chips button.on small { color:var(--accent); }
.trace { list-style:none; padding:0; margin-top:16px; position:relative; }
.trace li { display:flex; gap:12px; opacity:0; transform:translateY(6px); transition:opacity .4s, transform .4s var(--ease); cursor:pointer; }
.trace li.lit { opacity:1; transform:none; }
.trace li .n { font:400 12px var(--mono); color:var(--faint); width:18px; flex:none; padding-top:5px; position:relative; }
.trace li .body { flex:1; min-width:0; padding:3px 0 7px; border-bottom:1px solid var(--line); }
.trace li .hd { display:flex; align-items:center; gap:8px; white-space:nowrap; }
.trace li .rel { font:400 12px var(--mono); color:var(--faint); }
.trace li .hd b { font-weight:500; overflow:hidden; text-overflow:ellipsis; }
.tag { margin-left:auto; font-size:12px; padding:0 7px; border-radius:4px; border:1px solid currentColor; line-height:18px; flex:none; }
.t-bad { color:var(--bad); } .t-warn { color:var(--warn); } .t-good { color:var(--good); } .t-acc { color:var(--accent); }
.trace li .more { max-height:0; overflow:hidden; transition:max-height .35s var(--ease); color:var(--text-2); font-size:13px; }
.trace li.open .more, .trace li:hover .more { max-height:80px; }
.trace li .more cite { display:block; font-style:normal; font:400 12px var(--mono); color:var(--faint); margin:2px 0 3px; }
.verdict { margin-top:14px; border:1px solid var(--accent-line); border-radius:4px; padding:11px 13px; background:var(--accent-soft);
  opacity:0; transform:translateY(6px); transition:opacity .5s, transform .5s var(--ease); }
.verdict.on { opacity:1; transform:none; }
.verdict small { display:block; font:400 12px var(--mono); color:var(--accent); margin-top:5px; }

.cta { display:flex; align-items:center; gap:10px; margin-top:16px; }
.btn { white-space:nowrap; height:36px; padding:0 14px; border-radius:4px; border:1px solid var(--line-strong); display:inline-flex; align-items:center; gap:8px; transition:all .12s; }
.btn:hover { border-color:var(--text-2); }
.btn.primary { background:var(--accent); border-color:var(--accent); color:var(--on-accent); font-weight:500; }
.btn.primary:hover { background:var(--accent-hover); border-color:var(--accent-hover); }
.cta span { white-space:nowrap; margin-left:auto; font-size:12px; color:var(--faint); }

.legend, .hint { position:absolute; right:24px; font-size:12px; color:var(--faint); display:flex; gap:16px; align-items:center; pointer-events:none; }
.legend { top:20px; } .hint { bottom:20px; pointer-events:auto; }
.legend i { display:inline-block; width:8px; height:8px; margin-right:6px; background:var(--text-2); }
.legend i.z { background:none; border:1px solid var(--text-2); }
.legend i.p { width:5px; height:5px; border-radius:50%; background:var(--accent); vertical-align:1px; }
.legend i.s { transform:rotate(45deg); background:none; border:1px solid var(--accent); }
.hint kbd { font:400 12px var(--mono); border:1px solid var(--line-strong); border-radius:4px; padding:0 5px; color:var(--mute); }
.hint button { color:var(--mute); border:1px solid var(--line-strong); border-radius:4px; padding:2px 9px; }
.hint button:hover { color:var(--text); border-color:var(--text-2); }
#tip { position:absolute; pointer-events:none; background:var(--surface); border:1px solid var(--line-strong); border-radius:4px; padding:5px 9px;
  font-size:12px; white-space:nowrap; opacity:0; transition:opacity .12s; transform:translate(12px,-50%); }
#tip small { display:block; color:var(--faint); }
#ask { position:absolute; pointer-events:none; transform:translate(-50%,-100%); border:1px solid var(--accent-line); background:var(--bg);
  border-radius:4px; padding:5px 10px; white-space:nowrap; opacity:0; transition:opacity .4s; }
#ask.on { opacity:1; } #ask i { font-style:normal; color:var(--accent); margin-right:8px; font:400 12px var(--mono); }
#ask u { text-decoration:none; border-right:1px solid var(--accent); margin-left:1px; animation:blink 1s steps(1) infinite; }
@keyframes blink { 50% { border-color:transparent; } }
@media (max-width:900px) { :root { --left:100%; } .left { padding-right:24px; padding-left:24px; } canvas { opacity:.35; } .legend,.hint { display:none; } }
</style></head><body>
<main>
  <canvas id="g"></canvas>
  <section class="left">
    <h1><span>First the graph.</span><span>Then the agents.</span></h1>
    <p class="sub">We build the building's graph from what every project already produces. Every fact traced to its source.</p>
    <div class="acts">
      <button data-act="0"><small>01</small>The graph<i></i></button>
      <button data-act="1"><small>02</small>The agents<i></i></button>
    </div>
    <div class="panel" id="p0">
      <div id="srcs"></div>
      <div class="stats"><div><b id="sN">0</b>nodes</div><div><b id="sE">0</b>links</div><div><b id="sT">0%</b>traced</div></div>
    </div>
    <div class="panel" id="p1">
      <div class="chips" id="chips"></div>
      <ol class="trace" id="trace"></ol>
      <div class="verdict" id="verdict"></div>
    </div>
    <div class="cta">
      <button class="btn primary" data-to="/projects">Open a building →</button>
      <button class="btn" data-to="/setup">Add a building</button>
      <span>Illustrative scenario</span>
    </div>
  </section>
  <div class="legend"><span><i></i>Equipment</span><span><i class="z"></i>Room</span><span><i class="p"></i>Point</span><span><i class="s"></i>Source</span></div>
  <div class="hint"><span>Drag to turn</span><span><kbd>Space</kbd> pause</span><span><kbd>←</kbd> <kbd>→</kbd> step</span><button id="replay">Replay</button></div>
  <div id="ask"></div>
  <div id="tip"></div>
</main>
<script>
const $ = s => document.querySelector(s);
const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
let seed = 7; const rnd = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
const ease = k => k < .5 ? 2 * k * k : 1 - (-2 * k + 2) ** 2 / 2;
const clamp = (v, a = 0, b = 1) => Math.max(a, Math.min(b, v));
const lerp = (a, b, k) => a + (b - a) * k;

// ---- The graph: one plant, three air handlers, twelve boxes and rooms, their points, and the five sources ----
const SRC = [
  { name: "Floor plans", unit: "rooms" }, { name: "Equipment schedules", unit: "equipment" },
  { name: "Sequences of operation", unit: "relationships" }, { name: "Controls submittals", unit: "points" },
  { name: "BMS export", unit: "names matched" } ];
const N = [], E = [], byId = {};
function node(id, type, cls, p, src, name) { const n = { id, type, cls, p, src, name: name || id }; N.push(n); byId[id] = n; return n; }
function edge(a, b, rel, src) { E.push({ a: byId[a], b: byId[b], rel, src }); }
const PTS = { zone: ["Zone temp", "Zone setpoint"], vav: ["Damper cmd", "Airflow", "Reheat valve"],
  ahu: ["Discharge air temp", "Cooling valve", "Supply fan", "Mixed air temp"], chiller: ["Run status", "Alarm", "CHW supply setpoint"],
  pump: ["Run status", "Speed"], plant: ["CHW supply temp", "CHW return temp"] };
function points(eq, kind) {
  PTS[kind].forEach((name, k) => {
    const a = k / PTS[kind].length * 6.283 + rnd() * 2, b = (rnd() - .5) * 1.6, r = eq.big ? .2 : .13;
    const n = node(eq.id + "/" + name, "point", "Point", [eq.p[0] + Math.cos(a) * Math.cos(b) * r, eq.p[1] + Math.sin(b) * r,
      eq.p[2] + Math.sin(a) * Math.cos(b) * r], 3, name);
    n.of = eq; edge(eq.id, n.id, "has point", 3);
  });
}
const PLANT = "Chilled water plant";
node(PLANT, "equip", "Chilled water plant", [0, 0, 0], 1).big = true;
[["Chiller 1", "chiller", "Chiller"], ["Chiller 2", "chiller", "Chiller"], ["CHWP-1", "pump", "Chilled water pump"], ["CHWP-2", "pump", "Chilled water pump"]]
  .forEach(([id, kind, cls], k) => {
    const a = .8 + k * 1.571; node(id, "equip", cls, [Math.cos(a) * .36, k % 2 ? .12 : -.12, Math.sin(a) * .36], 1);
    edge(PLANT, id, "has part", 2); byId[id].kind = kind;
  });
for (let k = 1; k <= 3; k++) {
  const a = k * 2.094 + .5, ahu = node("AHU-" + k, "equip", "Air handling unit", [Math.cos(a) * .82, -.04, Math.sin(a) * .82], 1);
  ahu.big = true; ahu.kind = "ahu"; edge(PLANT, ahu.id, "feeds", 2);
  for (let j = 0; j < 4; j++) {
    const aa = a + (j - 1.5) * .37, y = j % 2 ? .17 : -.17, tag = `${k}-1${j + 1}`;
    const vav = node("VAV-" + tag, "equip", "VAV box", [Math.cos(aa) * 1.3, y, Math.sin(aa) * 1.3], 1); vav.kind = "vav";
    const zone = node("Zone " + tag, "zone", "Room", [Math.cos(aa) * 1.74, y * 1.4, Math.sin(aa) * 1.74], 0); zone.kind = "zone";
    edge(ahu.id, vav.id, "feeds", 2); edge(vav.id, zone.id, "serves", 2);
  }
}
byId[PLANT].kind = "plant";
N.filter(n => n.kind).forEach(n => points(n, n.kind));
SRC.forEach((s, i) => { const n = node("src" + i, "source", "Source document", [-1.3 + i * .65, i % 2 ? -1.2 : -1.02, 0], i, s.name); n.isSrc = true; });
SRC[0].count = N.filter(n => n.type === "zone").length; SRC[1].count = N.filter(n => n.type === "equip").length;
SRC[2].count = E.filter(e => e.src === 2).length; SRC[3].count = SRC[4].count = N.filter(n => n.type === "point").length;

// When each thing appears in act 1: one source at a time, its nodes flying out of its row.
const T0 = 900, STG = 1500, ACT1 = T0 + 5 * STG + 900;
N.forEach(n => { n.born = T0 + n.src * STG + (n.isSrc ? 0 : 150 + rnd() * 1000); if (n.type === "point") n.matched = T0 + 4 * STG + rnd() * 1100; });
E.forEach(e => { e.born = e.src === 2 ? T0 + 2 * STG + 150 + rnd() * 1000 : Math.max(e.a.born, e.b.born) + 500; });

// ---- What the agent is asked: each step checks nodes reached over `links` ----
const TONE = { symptom: ["symptom", "bad"], root: ["root cause", "bad"], suspect: ["suspect", "warn"], affected: ["affected", "warn"],
  normal: ["normal", "good"], unaffected: ["unaffected", "good"], confirmed: ["confirmed", "good"], start: ["start", "acc"], found: ["found", "acc"] };
const zs = [1, 2, 3, 4].map(j => "Zone 2-1" + j), vs = [1, 2, 3, 4].map(j => "VAV-2-1" + j);
const CSP = "Chiller 2/CHW supply setpoint";
const ASK = [
  { q: "Why is Zone 2-14 too warm?", steps: [
      { ids: ["Zone 2-14"], title: "Zone 2-14", says: "78 °F against a 72 °F setpoint.", tone: "symptom", cite: "BMS export · row 214" },
      { ids: ["VAV-2-14"], links: [["Zone 2-14", "VAV-2-14"]], rel: "served by", title: "VAV-2-14", says: "Damper 100% open, airflow at max. The box is doing its job.", tone: "normal", cite: "Controls submittal · p. 31" },
      { ids: ["AHU-2"], links: [["VAV-2-14", "AHU-2"]], rel: "fed by", title: "AHU-2", says: "Discharge air 63 °F against 55 °F. Cooling valve already 100% open.", tone: "suspect", cite: "Sequence of operation · §2.4" },
      { ids: [PLANT], links: [["AHU-2", PLANT]], rel: "fed by", title: PLANT, says: "Chilled water leaves at 52 °F. Setpoint 44 °F.", tone: "suspect", cite: "Sequence of operation · §3.1" },
      { ids: ["Chiller 2"], links: [[PLANT, "Chiller 2"]], rel: "has part", title: "Chiller 2", says: "Off since 06:12. Lead chiller, no standby started.", tone: "root", cite: "Equipment schedule · M-601" } ],
    verdict: "Chiller 2 is off and no standby started, so the plant sends warm water to AHU-2 and Zone 2-14 can't cool.",
    stats: "4 hops · 5 nodes checked · 4 sources cited" },
  { q: "What stops if AHU-2 shuts down?", steps: [
      { ids: ["AHU-2"], title: "AHU-2", says: "Supply fan and cooling coil for the second floor.", tone: "start", cite: "Equipment schedule · M-401" },
      { ids: vs, links: vs.map(v => ["AHU-2", v]), rel: "feeds", title: "4 VAV boxes", says: "VAV-2-11 to VAV-2-14 lose their supply air.", tone: "affected", cite: "Controls submittal · p. 28 to 31" },
      { ids: zs, links: zs.map((z, i) => [vs[i], z]), rel: "serves", title: "4 rooms", says: "Zones 2-11 to 2-14 lose cooling and ventilation.", tone: "affected", cite: "Floor plan · A-201" },
      { ids: ["AHU-1", "AHU-3"], rel: "not downstream", title: "AHU-1, AHU-3", says: "Both keep running. The plant is untouched.", tone: "unaffected", cite: "Sequence of operation · §2.1" } ],
    verdict: "Shutting down AHU-2 takes out 4 boxes and 4 rooms on the second floor. Nothing else depends on it.",
    stats: "2 hops · 11 nodes checked · 4 sources cited" },
  { q: "Where does Chiller 2's 44 °F setpoint come from?", steps: [
      { ids: ["Chiller 2"], title: "Chiller 2", says: "Lead chiller of the chilled water plant.", tone: "start", cite: "Equipment schedule · M-601" },
      { ids: [CSP], links: [["Chiller 2", CSP]], rel: "has point", title: "CHW supply setpoint", says: "44 °F, classed as a chilled water supply temperature setpoint.", tone: "found", cite: "Controls submittal · p. 12" },
      { ids: ["src2"], links: [[CSP, "src2"]], rel: "read from", title: "Sequences of operation", says: "§3.1: “maintain chilled water supply at 44 °F”.", tone: "confirmed", cite: "Sequence of operation · §3.1, p. 12" },
      { ids: ["src4"], links: [[CSP, "src4"]], rel: "confirmed by", title: "BMS export", says: "Row 412: CH2_CHWS_SP = 44.", tone: "confirmed", cite: "BMS export · row 412" } ],
    verdict: "44 °F is written in the sequence of operation and matches the BMS export. Two sources agree, so the fact is confirmed.",
    stats: "3 hops · 2 sources agree" } ];
ASK.forEach(a => a.steps.forEach(s => { s.nodes = s.ids.map(i => byId[i]); s.L = (s.links || []).map(([x, y]) => [byId[x], byId[y]]); }));

// ---- The left side ----
$("#srcs").innerHTML = SRC.map((s, i) => `<div class="src" data-i="${i}"><span class="ic"></span><b>${s.name}</b><em></em></div>`).join("");
const srcRows = [...document.querySelectorAll(".src")];
$("#chips").innerHTML = ASK.map((a, i) => `<button data-i="${i}"><small>${i + 1}</small>${a.q}</button>`).join("");
const chipEls = [...document.querySelectorAll("#chips button")], actEls = [...document.querySelectorAll(".acts button")];
const TYPE = 1500, STEP = 2700, HOP = 1050, TAIL = 1500, HOLD = 9000;
let act = 0, at = 0, sc = 0, paused = false, hoverStep = null, auto = true, rows = [];
function setAct(a, s = 0) {
  act = a; at = 0; sc = s; hoverStep = null;
  $("#p0").classList.toggle("on", a === 0); $("#p1").classList.toggle("on", a === 1);
  actEls.forEach((b, i) => b.classList.toggle("on", i === a));
  if (a === 1) {
    chipEls.forEach((b, i) => b.classList.toggle("on", i === s));
    $("#trace").innerHTML = ASK[s].steps.map((st, i) => `<li data-i="${i}"><span class="n">${String(i + 1).padStart(2, "0")}</span><div class="body">
      <div class="hd">${st.rel ? `<span class="rel">${st.rel} →</span>` : ""}<b>${st.title}</b><span class="tag t-${TONE[st.tone][1]}">${TONE[st.tone][0]}</span></div>
      <div class="more">${st.says}<cite>${st.cite}</cite></div></div></li>`).join("");
    rows = [...document.querySelectorAll("#trace li")];
    rows.forEach((r, i) => { r.onmouseenter = () => hoverStep = i; r.onmouseleave = () => hoverStep = null; r.onclick = () => jump(i); });
    $("#verdict").innerHTML = `${ASK[s].verdict}<small>${ASK[s].stats}</small>`; $("#verdict").classList.remove("on");
  }
}
const total = () => TYPE + STEP * (ASK[sc].steps.length - 1) + HOP + TAIL;
function jump(i) { const n = ASK[sc].steps.length; if (i >= n) { at = total(); return; } at = TYPE + STEP * clamp(i, 0, n - 1) + HOP; auto = false; }
actEls.forEach((b, i) => b.onclick = () => { auto = i === 0; setAct(i); });
chipEls.forEach((b, i) => b.onclick = () => { auto = false; setAct(1, i); });
$("#replay").onclick = () => { auto = true; paused = false; setAct(0); };
addEventListener("keydown", e => {
  if (e.key === " ") { paused = !paused; e.preventDefault(); }
  if (act === 1 && (e.key === "ArrowRight" || e.key === "ArrowLeft")) { const r = reachedAt(); jump(r.lit + (e.key === "ArrowRight" ? 1 : -1)); }
});
function reachedAt() {
  const st = ASK[sc].steps, r = at < TYPE ? -1 : Math.min(st.length - 1, Math.floor((at - TYPE) / STEP));
  const into = r < 0 ? 0 : at - TYPE - STEP * r, moving = r >= 1 && st[r].L.length && into < HOP;
  // a step with nothing to travel over still waits a beat, so the list keeps one rhythm
  const lit = r < 0 ? -1 : (r === 0 || into >= HOP) ? r : r - 1;
  return { r, into, moving, lit, done: at >= total() - 200 };
}

// ---- The camera and the drawing ----
const cv = $("#g"), cx = cv.getContext("2d"), main = document.querySelector("main");
let W, H, LW;
function size() { const r = devicePixelRatio || 1; W = main.clientWidth; H = main.clientHeight; cv.width = W * r; cv.height = H * r;
  cx.setTransform(r, 0, 0, r, 0, 0); LW = W > 900 ? $(".left").offsetWidth : 0; }
size(); addEventListener("resize", size);
const cam = { f: [0, -.25, 0], z: .9, yaw: .4, pitch: .42, uy: 0 };
function proj(p) {
  const x0 = p[0] - cam.f[0], y0 = p[1] - cam.f[1], z0 = p[2] - cam.f[2];
  const cy = Math.cos(cam.yaw), sy = Math.sin(cam.yaw), x1 = x0 * cy + z0 * sy, z1 = -x0 * sy + z0 * cy;
  const cp = Math.cos(cam.pitch), sp = Math.sin(cam.pitch), y2 = y0 * cp - z1 * sp, z2 = y0 * sp + z1 * cp;
  const k = 4 / Math.max(1.2, 4 + z2 * 1.1) * cam.z, S = Math.min(W - LW, H) * .25;
  return { x: LW + (W - LW) / 2 + x1 * S * k, y: H * .5 + y2 * S * k, k, d: z2 };
}
let dragging = null, mouse = null;
cv.onpointerdown = e => { dragging = { x: e.clientX, y: e.clientY }; cv.setPointerCapture(e.pointerId); cv.classList.add("drag"); };
cv.onpointermove = e => { const r = cv.getBoundingClientRect(); mouse = { x: e.clientX - r.left, y: e.clientY - r.top };
  if (dragging) { cam.uy += (e.clientX - dragging.x) * .006; cam.pitch = clamp(cam.pitch + (e.clientY - dragging.y) * .004, .05, 1.1);
    dragging = { x: e.clientX, y: e.clientY }; } };
cv.onpointerup = cv.onpointercancel = () => { dragging = null; cv.classList.remove("drag"); };
cv.onpointerleave = () => mouse = null;
const centroid = ns => [0, 1, 2].map(i => ns.reduce((s, n) => s + n.p[i], 0) / ns.length);
const css = getComputedStyle(document.documentElement), RGB = {};
for (const k of ["bg", "text", "acc", "good", "warn", "bad"]) RGB[k] = css.getPropertyValue("--c-" + k).trim();
function shape(n, x, y, s, fill, stroke) {
  cx.beginPath();
  if (n.type === "point") cx.arc(x, y, s, 0, 6.283);
  else if (n.type === "source") { cx.moveTo(x, y - s * 1.3); cx.lineTo(x + s * 1.3, y); cx.lineTo(x, y + s * 1.3); cx.lineTo(x - s * 1.3, y); cx.closePath(); }
  else cx.rect(x - s, y - s, s * 2, s * 2);
  if (fill) { cx.fillStyle = fill; cx.fill(); } if (stroke) { cx.strokeStyle = stroke; cx.lineWidth = 1.4; cx.stroke(); }
}
let last = performance.now(), clock = 0, typed = "";
function frame(now) {
  const dt = Math.min(60, now - last); last = now;
  if (!paused) { at += dt; clock += dt; }
  if (still && act === 0) at = ACT1 + 1;
  try { draw(dt); } catch (e) { console.error(e); }
  requestAnimationFrame(frame);
}
function draw(dt) {
  // act 1 ends by itself; act 2 moves to the next question unless the person took over
  if (act === 0 && at > ACT1 + 1200 && auto) setAct(1, 0);
  if (act === 1 && auto && at > total() + HOLD) setAct(1, (sc + 1) % ASK.length);
  const st = ASK[sc].steps, R = act === 1 ? reachedAt() : null, T = act === 0 ? at : 1e9;
  // camera
  let tf = [0, -.25, 0], tz = .9;
  if (act === 1) {
    const s = hoverStep != null && hoverStep <= R.lit ? st[hoverStep] : R.done ? null : st[Math.max(0, R.r)];
    if (s) { tf = centroid(s.nodes); tz = s.nodes.length > 1 ? 1.15 : 1.45; }
    else { tf = centroid(st.flatMap(s => s.nodes)); tz = 1.02; }
  }
  const sp = 1 - Math.exp(-dt * .0028);
  cam.f = cam.f.map((v, i) => v + (tf[i] - v) * sp); cam.z += (tz - cam.z) * sp;
  if (!dragging && !paused && !still) cam.uy += dt * .00006;
  cam.yaw = cam.uy + .4;

  cx.clearRect(0, 0, W, H);
  // where each thing is on screen now; in act 1 a node flies out of its source's row
  const mr = main.getBoundingClientRect();
  const origin = srcRows.map(r => { const b = r.getBoundingClientRect(); return { x: b.right - mr.left - 20, y: b.top - mr.top + b.height / 2 }; });
  const trace = new Map();   // node -> tone, for what the agent has checked
  if (R) st.forEach((s, i) => { if (i <= R.lit) s.nodes.forEach(n => trace.set(n, s.tone)); });
  const dim = act === 1 ? .38 : 1;
  for (const n of N) {
    const q = proj(n.p), a = clamp((T - n.born) / 900), k = ease(a), o = origin[n.src];
    n.a = a; n.k = q.k; n.d = q.d;
    n.x = LW && a < 1 ? lerp(o.x, q.x, k) : q.x; n.y = LW && a < 1 ? lerp(o.y, q.y, k) : q.y;
    n.depth = clamp(q.k * .8, .25, 1);
  }
  // links
  cx.lineWidth = 1;
  for (const e of E) {
    const a = clamp((T - e.born) / 700) * Math.min(e.a.a, e.b.a); if (a <= 0) continue;
    const strong = e.src === 2, depth = (e.a.depth + e.b.depth) / 2;
    cx.strokeStyle = `rgba(${RGB.text},${(strong ? .3 : .12) * depth * a * (act === 1 ? .6 : 1)})`;
    cx.beginPath(); cx.moveTo(e.a.x, e.a.y); cx.lineTo(lerp(e.a.x, e.b.x, a), lerp(e.a.y, e.b.y, a)); cx.stroke();
  }
  // the agent's path
  let agent = null;
  if (R) st.forEach((s, i) => {
    if (!s.L.length || i > R.r) return;
    const k = i < R.r || R.into >= HOP ? 1 : ease(R.into / HOP);
    cx.strokeStyle = `rgba(${RGB.acc},.95)`; cx.lineWidth = 2;
    s.L.forEach(([a, b], j) => {
      const x = lerp(a.x, b.x, k), y = lerp(a.y, b.y, k);
      cx.beginPath(); cx.moveTo(a.x, a.y); cx.lineTo(x, y); cx.stroke();
      if (k < 1) (agent = agent || []).push([x, y]);
      if (k === 1 && j === 0 && s.L.length === 1) { cx.font = "12px ui-monospace, Menlo, monospace"; cx.textAlign = "center";
        cx.fillStyle = `rgba(${RGB.acc},.9)`; cx.fillText(s.rel, (a.x + b.x) / 2, (a.y + b.y) / 2 - 8); }
    });
  });
  // nodes, far ones first
  const cur = R && !R.done && R.lit >= 0 ? new Set(st[R.lit].nodes) : new Set();
  const pulse = (clock / 1400) % 1;
  for (const n of [...N].sort((a, b) => b.d - a.d)) {
    if (n.a <= 0) continue;
    const tone = trace.get(n), col = tone ? RGB[TONE[tone][1]] : null;
    const base = n.type === "point" ? 1.7 : n.type === "source" ? 4 : n.big ? 5.5 : n.type === "zone" ? 3.6 : 3.4;
    const s = base * clamp(n.k, .6, 2) * (tone ? 1.5 : 1), al = n.a * n.depth * (tone ? 1 : dim);
    if (tone && cur.has(n)) { cx.globalAlpha = (1 - pulse) * .7; shape({ type: n.type === "point" ? "equip" : n.type }, n.x, n.y, s + 4 + pulse * 14, null, `rgb(${col})`); cx.globalAlpha = 1; }
    if (col) shape(n, n.x, n.y, s, `rgb(${col})`);
    else if (n.type === "point") shape(n, n.x, n.y, s, `rgba(${T > n.matched ? RGB.acc : RGB.text},${(T > n.matched ? .7 : .3) * al})`);
    else if (n.type === "zone") shape(n, n.x, n.y, s, `rgba(${RGB.bg},${al})`, `rgba(${RGB.text},${.75 * al})`);
    else if (n.type === "source") shape(n, n.x, n.y, s, `rgba(${RGB.bg},${al})`, `rgba(${RGB.acc},${.9 * al})`);
    else shape(n, n.x, n.y, s, `rgba(${RGB.text},${.9 * al})`);
    // names: the big things always, the rest when near or checked, points only round what is being checked
    const near = n.k > 1.15, show = tone || n.big || n.type === "source" || (n.type !== "point" && near) || (n.type === "point" && n.of && cur.has(n.of));
    if (show && n.a > .9) {
      const away = n.type === "point" && n.of && n.x < n.of.x;
      cx.font = `${tone ? "500 14px" : n.type === "point" ? "12px" : "13px"} Roobert, system-ui, sans-serif`; cx.textAlign = tone ? "center" : away ? "right" : "left";
      cx.fillStyle = `rgba(${RGB.text},${tone ? 1 : (n.type === "point" ? .6 : n.big || n.type === "source" ? .75 : .55) * n.depth * (act === 1 && !cur.has(n.of) ? .6 : 1)})`;
      if (tone) cx.fillText(n.name, n.x, n.y - s - 9); else cx.fillText(n.name, n.x + (away ? -s - 7 : s + 7), n.y + 4);
    }
  }
  if (agent) for (const [x, y] of agent) { cx.fillStyle = `rgba(${RGB.acc},.2)`; cx.fillRect(x - 11, y - 11, 22, 22);
    cx.fillStyle = `rgb(${RGB.acc})`; cx.fillRect(x - 4.5, y - 4.5, 9, 9); }

  // the left side follows
  if (act === 0) {
    srcRows.forEach((r, i) => { const t0 = T0 + i * STG, live = at >= t0 && at < t0 + STG, done = at >= t0 + STG;
      r.classList.toggle("live", live); r.classList.toggle("done", done);
      const c = Math.round(SRC[i].count * clamp((at - t0) / (STG - 250)));
      r.lastElementChild.textContent = at >= t0 ? `${c} ${SRC[i].unit}` : ""; });
    const nb = N.filter(n => !n.isSrc && n.a > 0).length, eb = E.filter(e => at > e.born && e.a.a > 0 && e.b.a > 0).length;
    $("#sN").textContent = nb; $("#sE").textContent = eb; $("#sT").textContent = (nb ? 100 : 0) + "%";
    actEls[0].lastElementChild.style.width = clamp(at / ACT1) * 100 + "%"; actEls[1].lastElementChild.style.width = "0";
  } else {
    rows.forEach((r, i) => { r.classList.toggle("lit", i <= R.lit); r.classList.toggle("open", i === R.lit && !R.done && hoverStep == null); });
    $("#verdict").classList.toggle("on", R.done);
    actEls[0].lastElementChild.style.width = "100%"; actEls[1].lastElementChild.style.width = clamp(at / total()) * 100 + "%";
  }
  // the question, typed next to where the agent starts
  const ask = $("#ask"), q = ASK[sc].q, first = st[0].nodes[0];
  if (act === 1 && R.lit < 2 && !R.done) {
    const t = q.slice(0, Math.ceil(q.length * clamp(at / (TYPE - 400))));
    if (t !== typed) { typed = t; ask.innerHTML = `<i>Agent</i>${t}<u></u>`; }
    ask.style.left = clamp(first.x, LW + 170, W - 170) + "px"; ask.style.top = (first.y - 44) + "px"; ask.classList.add("on");
  } else ask.classList.remove("on");
  // what is under the pointer
  const tip = $("#tip"); let hit = null, best = 14;
  if (mouse && !dragging) for (const n of N) { if (n.a < 1) continue; const d = Math.hypot(n.x - mouse.x, n.y - mouse.y); if (d < best) { best = d; hit = n; } }
  if (hit) { tip.innerHTML = `${hit.of ? hit.of.name + " · " : ""}${hit.name}<small>${hit.cls} · read from ${SRC[hit.src].name.toLowerCase()}</small>`;
    tip.style.left = hit.x + "px"; tip.style.top = hit.y + "px"; tip.style.opacity = 1; } else tip.style.opacity = 0;
}
// a button that leaves the page asks the app to go there (the bridge every framed page uses, app/bridge.py)
const post = value => parent !== window && parent.postMessage({ pm: "event", value }, "*");
document.addEventListener("click", e => { const b = e.target.closest("[data-to]"); if (b) post({ name: "go", to: b.dataset.to }); });
if (parent !== window) parent.postMessage({ pm: "ready" }, "*");
setAct(0);
requestAnimationFrame(frame);
</script></body></html>"""


def render(theme: str | None = "dark") -> str:
    """The page in a theme (light, else dark), its typeface filled in."""
    return with_fonts(PAGE).replace("__THEME__", "light" if theme == "light" else "dark")
