/* Sign-up and feedback prototypes: the shell, the agent dock, feedback mode, the interview, the report, the files.
   Each page (signup-a/b/c, feedback-a/b/c) lays these out its own way.
   Nothing here talks to a server or a microphone: voice is played from a script ("sample"), typing is real, files are
   read by the browser only to show their name and size. */
(function () {
  const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const $ = (html) => { const t = document.createElement("template"); t.innerHTML = html.trim(); return t.content.firstElementChild; };
  const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const sleep = (ms) => new Promise((r) => setTimeout(r, reduced ? 0 : ms));
  const ic = (d, extra = "") => `<svg class="ic" viewBox="0 0 24 24" ${extra}>${d}</svg>`;
  const I = {
    menu: ic('<path d="M4 7h16M4 12h16M4 17h16"/>'), search: ic('<circle cx="11" cy="11" r="6"/><path d="m20 20-4.5-4.5"/>'),
    help: ic('<circle cx="12" cy="12" r="9"/><path d="M9.5 9.5a2.5 2.5 0 1 1 3.5 2.3c-.7.4-1 .9-1 1.7M12 17v.2"/>'),
    bell: ic('<path d="M6 16v-5a6 6 0 1 1 12 0v5l1.5 2h-15zM10 20.5a2 2 0 0 0 4 0"/>'),
    home: ic('<path d="M4 11 12 4l8 7v9H4z"/>'), building: ic('<path d="M4 20V8l8-4 8 4v12M4 20h16M9 20v-6h6v6"/>'),
    shapes: ic('<rect x="4" y="4" width="16" height="16"/><path d="M4 10h16M10 4v16"/>'), book: ic('<path d="M5 4h11a3 3 0 0 1 3 3v13H8a3 3 0 0 1-3-3zM5 17a3 3 0 0 1 3-3h11"/>'),
    message: ic('<path d="M4 5h16v11H9l-5 4z"/>'), shield: ic('<path d="M12 3 5 6v6c0 4 3 7 7 9 4-2 7-5 7-9V6z"/>'),
    users: ic('<circle cx="9" cy="8" r="3.2"/><path d="M3 20c0-3.3 2.7-6 6-6s6 2.7 6 6M16 5.2a3.2 3.2 0 0 1 0 5.8M17.5 14.3c2 .8 3.5 2.9 3.5 5.7"/>'),
    userPlus: ic('<circle cx="10" cy="8" r="3.2"/><path d="M4 20c0-3.3 2.7-6 6-6s6 2.7 6 6M19 8v6M16 11h6"/>'),
    copy: ic('<rect x="8" y="8" width="12" height="12"/><path d="M16 8V4H4v12h4"/>'), check: ic('<path d="m5 12.5 4.5 4.5L19 7"/>'),
    x: ic('<path d="M6 6l12 12M18 6 6 18"/>'), right: ic('<path d="m9 6 6 6-6 6"/>'), left: ic('<path d="m15 6-6 6 6 6"/>'), down: ic('<path d="m6 9 6 6 6-6"/>'),
    mic: ic('<rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5 11a7 7 0 0 0 14 0M12 18v3"/>'),
    clip: ic('<path d="M20 11.5 12.5 19a5 5 0 0 1-7-7L13 4.5a3.3 3.3 0 0 1 4.7 4.7l-7.5 7.5a1.7 1.7 0 0 1-2.4-2.4l6.7-6.7"/>'),
    up: ic('<path d="M12 19V5M6 11l6-6 6 6"/>'), file: ic('<path d="M6 3h8l4 4v14H6z"/><path d="M14 3v4h4"/>'),
    upload: ic('<path d="M12 16V4M7 9l5-5 5 5M4 17v3h16v-3"/>'), pin: ic('<path d="M12 21s-6-5.6-6-10a6 6 0 1 1 12 0c0 4.4-6 10-6 10z"/><circle cx="12" cy="11" r="2"/>'),
    clock: ic('<circle cx="12" cy="12" r="8.5"/><path d="M12 7.5V12l3 2"/>'), pencil: ic('<path d="M4 20h4L19 9l-4-4L4 16zM13.5 6.5l4 4"/>'),
    plus: ic('<path d="M12 5v14M5 12h14"/>'), bulb: ic('<path d="M9 18h6M10 21h4M8.5 14.5a6 6 0 1 1 7 0c-.6.5-1 1.2-1 2h-5c0-.8-.4-1.5-1-2z"/>'),
    alert: ic('<path d="M12 4 3 20h18zM12 10v5M12 17.5v.3"/>'), heart: ic('<path d="M12 20s-7-4.6-7-10a4 4 0 0 1 7-2.5A4 4 0 0 1 19 10c0 5.4-7 10-7 10z"/>'),
    cursor: ic('<path d="M5 4l5.5 15 2.2-6.3L19 10.5z"/>'), inbox: ic('<path d="M4 13 6.5 5h11L20 13v6H4zM4 13h5a3 3 0 0 0 6 0h5"/>'),
    link: ic('<path d="M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1 1M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1-1"/>'),
    undo: ic('<path d="M4 9h11a5 5 0 0 1 0 10h-4M8 5 4 9l4 4"/>'), keyboard: ic('<rect x="3" y="6" width="18" height="12"/><path d="M7 10h.1M11 10h.1M15 10h.1M8 14h8"/>'),
    camera: ic('<path d="M4 8h3.5l1.5-2h6l1.5 2H20v11H4z"/><circle cx="12" cy="13" r="3.2"/>'), spin: ic('<path d="M12 4a8 8 0 1 0 8 8"/>', 'style="animation:spin 900ms linear infinite"'),
    focus: ic('<path d="M4 9V5h4M16 5h4v4M20 15v4h-4M8 19H4v-4"/><path d="M12 8.5l1 2.5 2.5 1-2.5 1-1 2.5-1-2.5-2.5-1 2.5-1z" fill="currentColor" stroke="none"/>'),
    layers: ic('<path d="M12 3 3 8l9 5 9-5-9-5Z"/><path d="m3 12.5 9 5 9-5"/>'), stop: ic('<rect x="7" y="7" width="10" height="10"/>'),
    voice: `<svg class="ic vbars" viewBox="0 0 24 24">${[[3, 9, 6], [7.5, 5, 14], [12, 2, 20], [16.5, 6, 12], [21, 9.5, 5]].map(([x, y, h], i) => `<rect x="${x - 1.1}" y="${y}" width="2.2" height="${h}" rx="1.1" style="--i:${i}"/>`).join("")}</svg>`,
    sparkle: '<svg viewBox="0 0 24 24" width="18" height="18"><defs><linearGradient id="aig" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="var(--accent)"/><stop offset="1" stop-color="var(--ai-violet)"/></linearGradient></defs><path fill="url(#aig)" d="M19 9l1.25-2.75L23 5l-2.75-1.25L19 1l-1.25 2.75L15 5l2.75 1.25L19 9zm-7.5.5L9 4 6.5 9.5 1 12l5.5 2.5L9 20l2.5-5.5L17 12l-5.5-2.5zM19 15l-1.25 2.75L15 19l2.75 1.25L19 23l1.25-2.75L23 19l-2.75-1.25L19 15z"/></svg>',
    mark: '<svg class="mark" viewBox="0 0 32 32" width="24" height="24"><path d="M26.5 9.5 21 4H10.5L4 10.5v11L10.5 28H21l6-6v-6H17" fill="none" stroke="currentColor" stroke-width="3" stroke-miterlimit="6"/><rect x="13" y="12.5" width="7" height="7" fill="currentColor"/></svg>',
  };
  const BLOBS = (cls = "") => `<div class="blobs ${cls}" aria-hidden="true"><i></i><i></i><i></i><i></i></div>`;

  async function type(el, text, ms = 55) {
    const w = text.split(" ");
    for (let i = 1; i <= w.length; i++) { el.textContent = w.slice(0, i).join(" "); el.closest(".dock-body")?.scrollTo(0, 1e6); await sleep(ms); }
  }
  function toast(text, action, fn, ms = 6000) {
    let box = document.querySelector(".toasts"); if (!box) document.body.append((box = $('<div class="toasts"></div>')));
    const t = $(`<div class="toast" role="status"><span>${text}</span>${action ? `<button class="btn sm">${action}</button>` : ""}</div>`);
    if (action) t.querySelector("button").onclick = () => { t.remove(); fn?.(); };
    box.append(t); setTimeout(() => t.remove(), ms); return t;
  }
  function boot(group, id, extra = []) {
    const q = new URLSearchParams(location.search), theme = q.get("theme") === "light" ? "light" : "dark";
    document.documentElement.dataset.theme = theme;
    const u = new URL(location.href); u.searchParams.set("theme", theme === "light" ? "dark" : "light");
    const bar = $(`<div class="proto" title="Prototype controls, not part of the product"><a href="index.html${location.search}">All</a><u></u>
      ${["a", "b", "c"].map((p) => `<a href="${group}-${p}.html${location.search}" class="${p === id ? "on" : ""}">${p.toUpperCase()}</a>`).join("")}<u></u>
      <span class="x"></span><a href="${u.search}">${theme === "light" ? "Dark" : "Light"}</a><button data-r>Restart</button></div>`);
    bar.querySelector("[data-r]").onclick = () => location.reload();
    const slot = bar.querySelector(".x");
    extra.forEach((e) => { const b = $(`<button>${e.label}</button>`); b.onclick = () => e.fn(b); slot.before(b); e.el = b; });
    if (extra.length) slot.before($("<u></u>")); slot.remove();
    document.body.append(bar);
    return { theme, bar };
  }

  /* ── an isometric building, as on the digital twin ── */
  function iso({ W = 10, D = 6, N = 4, S = 30, H = 40 } = {}) {
    const c = 0.866, s = 0.5, ox = D * c * S + 14, oy = N * H + 14;
    const P = (x, y, z) => [ox + (x - y) * c * S, oy + (x + y) * s * S - z].map((n) => n.toFixed(1)).join(",");
    const poly = (pts, cls, pick = "") => `<polygon class="${cls}" ${pick} points="${pts.map((p) => P(...p)).join(" ")}"/>`;
    let out = "";
    for (let i = 0; i < N; i++) {
      const z0 = i * H, z1 = z0 + H, a = z0 + H * 0.3, b = z0 + H * 0.74;
      out += `<g data-pick="Level ${i + 1}">` + poly([[0, 0, z1], [W, 0, z1], [W, D, z1], [0, D, z1]], "top") + poly([[0, D, z0], [W, D, z0], [W, D, z1], [0, D, z1]], "fa") + poly([[W, 0, z0], [W, D, z0], [W, D, z1], [W, 0, z1]], "fb")
        + poly([[0.4, D, a], [W - 0.4, D, a], [W - 0.4, D, b], [0.4, D, b]], "gl") + poly([[W, 0.4, a], [W, D - 0.4, a], [W, D - 0.4, b], [W, 0.4, b]], "gl") + "</g>";
      if (i === N - 1) { const [x0, x1, y0, y1, h] = [1.2, 3.8, 1.2, 3, 13];
        out += '<g data-pick="AHU-2">' + poly([[x0, y1, z1], [x1, y1, z1], [x1, y1, z1 + h], [x0, y1, z1 + h]], "unit") + poly([[x1, y0, z1], [x1, y1, z1], [x1, y1, z1 + h], [x1, y0, z1 + h]], "unit") + poly([[x0, y0, z1 + h], [x1, y0, z1 + h], [x1, y1, z1 + h], [x0, y1, z1 + h]], "unit") + "</g>"; }
    }
    return `<svg class="iso" viewBox="0 0 ${((W + D) * c * S + 28).toFixed(0)} ${(oy + (W + D) * s * S + 10).toFixed(0)}">${out}</svg>`;
  }

  /* ── stand-in project screens, so there is a real app to walk through ── */
  const conf = (v) => `<span class="meter${v < 0.8 ? " w" : ""}"><i style="width:${v * 100}%"></i></span>${v.toFixed(2)}`;
  const REVIEW = [["AHU-2 SaTemp", "AHU-2", "Supply Air Temperature Sensor", "rule", 0.95], ["AHU-2 ClgVlv", "AHU-2", "Cooling Valve Command", "rule", 0.94], ["VAV 1-2-81 ZnTmp", "VAV 1-2-81", "Zone Air Temperature Sensor", "rule", 0.97],
    ["VAV 1-2-81 DmpPos", "VAV 1-2-81", "Damper Position Command", "llm", 0.62], ["CH-1 ChwSt", "CH-1", "Chilled Water Supply Temperature Sensor", "llm", 0.78], ["AHU-2 OaDmpr", "AHU-2", "Outside Air Damper Command", "rule", 0.91], ["P-3 Run", "P-3", "Pump Run Status", "parsed", 0.99]];
  const POINTS = [["AHU-2 SaTemp", "AI", "DDC-2.1", "UI-1", "10k thermistor"], ["AHU-2 ClgVlv", "AO", "DDC-2.1", "AO-1", "0–10 V"], ["AHU-2 SF-Cmd", "BO", "DDC-2.1", "BO-1", "24 V relay"], ["AHU-2 SF-Sts", "BI", "DDC-2.1", "BI-1", "dry contact"],
    ["VAV 1-2-81 ZnTmp", "AI", "VAV-C 81", "UI-1", "10k thermistor"], ["VAV 1-2-81 DmpPos", "AO", "VAV-C 81", "AO-1", "floating"], ["CH-1 ChwSt", "AI", "DDC-P.1", "UI-3", "1k RTD"]];
  const SCREENS = {
    twin: { title: "Digital twin", html: () => `<div class="view"><div class="twin">${iso()}<div class="strip"><span data-pick="Floor filter">All floors</span><span data-pick="Style">Realistic</span><span data-pick="Time of day">16:40 · clear</span></div>
      <div class="card side" data-pick="Selection panel"><span class="panel-title">Selection</span><div class="kv"><span>Unit</span><b>AHU-2</b></div><div class="kv"><span>Serves</span><b>Levels 1–2</b></div><div class="kv"><span>Supply air</span><b>55.2 °F</b></div><div class="kv"><span>Fan speed</span><b>72 %</b></div><div class="kv"><span>Points</span><b>42</b></div><span class="sp"></span><span class="badge">simulated values</span></div></div></div>` },
    review: { title: "Review", html: () => `<div class="view padded"><div class="wrap"><div class="row"><div class="seg"><button class="on">Needs a look <span class="count">2</span></button><button>Proposed <span class="count">412</span></button><button>Confirmed</button></div><span class="sp"></span><button class="btn sm" data-pick="Accept all button">Accept all above 0.9</button></div>
      <section class="card"><table class="plain"><thead><tr><th>Point</th><th>Equipment</th><th>Proposed class</th><th>Method</th><th data-pick="Confidence column">Confidence</th><th></th></tr></thead><tbody>
      ${REVIEW.map(([n, e, c, m, v]) => `<tr data-pick="Row ${n}"><td>${n}</td><td>${e}</td><td>${c}</td><td><span class="badge${m === "llm" ? " violet" : ""}">${m}</span></td><td>${conf(v)}</td><td style="text-align:right;white-space:nowrap"><button class="btn sm good">Accept</button> <button class="btn sm ghost">Fix</button></td></tr>`).join("")}</tbody></table></section></div></div>` },
    points: { title: "Point schedule", html: () => `<div class="view padded"><div class="wrap"><div class="row"><div class="seg"><button class="on">Points <span class="count">1842</span></button><button>Controllers <span class="count">31</span></button><button>What to order</button></div><span class="sp"></span><button class="btn sm" data-pick="Export button">${I.upload} Export</button></div>
      <section class="card"><table class="plain"><thead><tr><th>Point</th><th>Type</th><th data-pick="Controller column">Controller</th><th>Terminal</th><th>Signal</th></tr></thead><tbody>
      ${POINTS.map(([n, t, c, x, s]) => `<tr data-pick="Row ${n}"><td>${n}</td><td><span class="badge">${t}</span></td><td>${c}</td><td class="mono">${x}</td><td class="mute">${s}</td></tr>`).join("")}</tbody></table></section></div></div>` },
    sequences: { title: "Sequences", html: () => `<div class="view padded"><div class="wrap seq-page"><section class="card pad" data-pick="Sequence text"><span class="panel-title">3.2 Air handling unit AHU-2</span>
      ${["The supply fan shall run whenever the unit is in occupied mode.", "The cooling valve shall modulate to hold the supply air temperature at 55 °F.", "Fan speed shall modulate to hold duct static pressure at 1.2 in. w.c.", "The economizer shall be locked out when outside air is above 70 °F."].map((t, i) => `<div class="cl" data-pick="Sentence ${i + 1}"><sup>${i + 1}</sup><span>${t}</span></div>`).join("")}</section>
      <section class="card pad col" data-pick="Tests list"><span class="panel-title">Tests from this sequence</span>${[["Start the unit in occupied mode", "good", "passed"], ["Hold duct static at 1.2 in. w.c.", "good", "passed"], ["Hold supply air at 55 °F", "warn", "1 issue"], ["Economizer lockout above 70 °F", "", "not run"]].map(([t, c, w], i) => `<div class="row" data-pick="Test ${i + 1}" style="padding:8px 0;border-bottom:1px solid var(--line)"><span class="grow">${t}</span><span class="badge ${c}">${w}</span></div>`).join("")}<span class="badge" style="align-self:flex-start">simulated values</span></section></div></div>` },
  };

  /* ── the shell ── */
  const RAIL = [["overview", "Overview", I.home], ["projects", "Projects", I.building], ["knowledge", "Shared knowledge", I.shapes], ["docs", "Documentation", I.book]];
  function shell({ feedback = true, admin = true, user = "AO" } = {}) {
    const app = $(`<div class="app"><header class="topbar"><button class="menu-btn" aria-label="Menu">${I.menu}</button>${I.mark}<span class="wm">Graph <i>Builder</i></span><span class="sp"></span>
        <span class="tools row" style="gap:2px"></span><button class="tb" aria-label="Search">${I.search}</button><button class="tb" aria-label="Help">${I.help}</button><span class="avatar" style="margin-left:6px">${user}</span></header>
      <nav class="rail" aria-label="Areas">${RAIL.map(([k, t, i]) => `<button data-k="${k}">${i}<span>${t}</span></button>`).join("")}<span class="sp"></span>
        ${feedback ? `<button data-k="feedback">${I.message}<span>Feedback</span></button>` : ""}${admin ? `<button data-k="admin">${I.shield}<span>Admin</span></button>` : ""}</nav>
      <main class="main"></main><aside class="dock" aria-label="Agent" hidden></aside><button class="dock-fab ai-edge" aria-label="Open the agent">${I.sparkle}</button></div>`);
    document.body.prepend(app);
    const sh = { app, top: app.querySelector(".topbar"), tools: app.querySelector(".tools"), rail: app.querySelector(".rail"), main: app.querySelector(".main"), dockEl: app.querySelector(".dock"), fab: app.querySelector(".dock-fab"),
      screen: null, onRail: null, onScreen: null,
      active(k) { sh.rail.querySelectorAll("button").forEach((b) => b.classList.toggle("on", b.dataset.k === k)); },
      /** an area page: the one header row (name, tabs, line) and a padded view */
      area(title, tabs, sub, on = 0) {
        sh.screen = null;
        sh.main.innerHTML = `<div class="proj-bar"><span class="area-title">${title}</span>${tabs?.length ? `<div class="seg" role="tablist">${tabs.map((t, i) => `<button role="tab" data-t="${i}" class="${i === on ? "on" : ""}">${t}</button>`).join("")}</div>` : ""}<span class="area-sub ellipsis">${sub ?? ""}</span></div><div class="view padded"><div class="wrap"></div></div>`;
        return sh.main.querySelector(".wrap");
      },
      /** a project page */
      project(key) {
        sh.screen = key; sh.active("projects");
        sh.main.innerHTML = `<div class="proj-bar"><span class="area-title">Alpha ${I.down}</span><div class="seg">${Object.entries(SCREENS).map(([k, s]) => `<button data-s="${k}" class="${k === key ? "on" : ""}">${s.title}</button>`).join("")}</div><span class="sp"></span><span class="chip" data-pick="Graph score">Graph 92 %</span></div>${SCREENS[key].html()}`;
        sh.onScreen?.(key);
      },
      where() { return sh.screen ? { key: sh.screen, title: SCREENS[sh.screen].title, path: `Alpha › ${SCREENS[sh.screen].title}` } : { key: "other", title: sh.main.querySelector(".area-title")?.textContent ?? "", path: sh.main.querySelector(".area-title")?.textContent ?? "" }; },
    };
    sh.main.addEventListener("click", (e) => { const b = e.target.closest("[data-s]"); if (b) sh.project(b.dataset.s); });
    sh.rail.addEventListener("click", (e) => { const b = e.target.closest("button"); if (!b) return; if (b.dataset.k === "projects") sh.project("twin"); else sh.onRail?.(b.dataset.k); });
    return sh;
  }

  /* ── the agent dock, as today's: head, turns, the composer with voice ── */
  function dock(sh) {
    const el = sh.dockEl;
    el.innerHTML = `<div class="dock-head"><span class="dock-avatar">${I.sparkle}</span><div class="grow"><div class="dock-title">Agent</div><div class="dock-sub ellipsis">Opus 5.5 · Alpha</div></div><span class="head-tools row" style="gap:2px"></span><button class="btn ghost icon sm" data-x aria-label="Hide">${I.x}</button></div>
      <div class="dock-body"></div>
      <div class="dock-compose">${BLOBS("sm")}<div class="dock-chips"></div>
        <div class="composer ai-edge"><textarea rows="1" placeholder="Ask about this building" aria-label="Message"></textarea><button class="voice-btn" data-clip title="Attach a file" aria-label="Attach a file">${I.clip}</button><button class="voice-btn" data-mic title="Talk (prototype: plays a sample sentence)" aria-label="Talk">${I.mic}</button><button class="send" aria-label="Send">${I.up}</button></div>
        <div class="voice-bar" hidden><i class="dot"></i><span class="w"></span><span class="grow"></span><span class="faint">prototype: voice is a sample</span></div></div>`;
    const q = (s) => el.querySelector(s), body = q(".dock-body"), ta = q("textarea"), blobs = q(".blobs"), bar = q(".voice-bar");
    blobs.hidden = true;
    const dk = { el, body, ta, onSend: null, onMic: null, onClip: null, tools: q(".head-tools"),
      open() { el.hidden = false; }, close() { el.hidden = true; },
      head(t, s) { q(".dock-title").textContent = t; q(".dock-sub").textContent = s; },
      hint(t) { ta.placeholder = t; },
      add(node) { body.append(node); body.scrollTop = 1e6; return node; },
      clear() { body.innerHTML = ""; },
      chips(html) { q(".dock-chips").innerHTML = html; },
      user(text, about, via) { const n = dk.add($(`<div class="turn user"><div class="bubble"></div>${about ? `<div class="about">${via === "voice" ? I.mic.replace("ic", "ic\" style=\"width:11px;height:11px") : ""}${about}</div>` : ""}</div>`)); n.firstChild.textContent = text; return n.firstChild; },
      async agent(text, speak = true) { const n = dk.add($('<div class="turn agent"><div></div></div>')).firstChild; if (speak) dk.state("speaking", "Speaking"); await type(n, text, 34); if (speak) dk.state(dk.live ? "listening" : null, "Listening"); return n; },
      /** voice state: null hides the bar and the wave */
      state(s, word) { bar.hidden = blobs.hidden = !s; if (!s) return q(".composer").classList.remove("live"); bar.className = `voice-bar ${s}`; bar.querySelector(".w").textContent = word; blobs.className = `blobs sm ${s}`; q(".composer").classList.add("live"); q("[data-mic]").classList.toggle("on", s === "listening" && !!dk.hearing); },
    };
    const send = () => { const t = ta.value.trim(); if (!t) return; ta.value = ""; dk.onSend?.(t); };
    q(".send").onclick = send;
    ta.addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); send(); } });
    q("[data-mic]").onclick = () => dk.onMic?.();
    q("[data-clip]").onclick = () => dk.onClip?.();
    q("[data-x]").onclick = () => (dk.onClose ? dk.onClose() : dk.close());
    sh.fab.onclick = () => dk.open();
    return dk;
  }

  /* ── the frame around the screen ── */
  function frame(kind) {
    const el = $(`<div class="fb-frame ${kind}" aria-hidden="true">${kind === "glow" ? "<i></i><i></i><i></i><i></i>" : kind === "wave" ? "<canvas></canvas>" : ""}</div>`);
    document.body.append(el);
    let want = 0, cur = 0;
    if (kind === "wave") {
      const cv = el.firstChild, g = cv.getContext("2d"); let w, h, t = 0, last = performance.now();
      const size = () => { const d = Math.min(2, devicePixelRatio || 1); w = innerWidth; h = innerHeight; cv.width = w * d; cv.height = h * d; g.setTransform(d, 0, 0, d, 0, 0); };
      size(); addEventListener("resize", size);
      const cols = () => ["--fb-1", "--fb-2", "--fb-3"].map((n) => { const x = getComputedStyle(document.documentElement).getPropertyValue(n).trim().replace("#", ""); return [0, 2, 4].map((i) => parseInt(x.slice(i, i + 2), 16)).join(","); });
      let C = cols();
      // one edge: ribbons that rise from the edge inward. L is the edge's length; drawn along x, growing in +y.
      const edge = (L, k) => C.forEach((c, i) => {
        const base = 3 + i * 2 + cur * 5, amp = 2.5 + cur * 5, f = (2.2 + i * 0.9) * Math.PI / L * (L / 500), sp = 0.5 + i * 0.17;
        g.beginPath(); g.moveTo(0, 0);
        for (let x = 0; x <= L + 10; x += 10) g.lineTo(x, base + Math.sin(x * f + t * sp + i * 2 + k) * amp + Math.sin(x * 0.011 - t * sp * 0.7 + k * 3) * amp * 0.5);
        g.lineTo(L, 0); g.closePath();
        const gr = g.createLinearGradient(0, 0, 0, base + amp * 1.5); gr.addColorStop(0, `rgba(${c},${0.2 + cur * 0.14})`); gr.addColorStop(1, `rgba(${c},0)`);
        g.fillStyle = gr; g.fill();
      });
      (function draw(now) {
        const dt = Math.min(50, now - last) / 1000; last = now; cur += (want - cur) * 0.05;
        if (document.body.classList.contains("fb-on")) {
          t += dt * (0.4 + cur * 0.5); g.clearRect(0, 0, w, h);
          g.save(); edge(w, 0); g.restore();
          g.save(); g.translate(w, 0); g.rotate(Math.PI / 2); edge(h, 1); g.restore();
          g.save(); g.translate(w, h); g.rotate(Math.PI); edge(w, 2); g.restore();
          g.save(); g.translate(0, h); g.rotate(-Math.PI / 2); edge(h, 3); g.restore();
        }
        if (!reduced) requestAnimationFrame(draw);
      })(last);
      new MutationObserver(() => (C = cols())).observe(document.documentElement, { attributes: true });
    }
    return { el, set(v) { want = v; el.style.setProperty("--lvl", v); } };
  }

  /* a small copy of the screen as it was when the note was made */
  function shot(sh) { const c = sh.main.cloneNode(true); c.removeAttribute("id"); return c; }
  function thumb(node, n, width) {
    const t = $(`<div class="thumb"${width ? ` style="width:${width}px"` : ""}><div class="thumb-in"></div>${n ? `<span class="num">${n}</span>` : ""}</div>`);
    const c = node.cloneNode(true); c.style.cssText = "flex:1;grid-area:auto"; t.firstChild.append(c);
    new ResizeObserver(() => (t.firstChild.style.transform = `scale(${t.clientWidth / 1100})`)).observe(t);
    return t;
  }

  /* ── what a note is ── */
  const KIND = { Idea: ["accent", I.bulb], Problem: ["warn", I.alert], Question: ["", I.help], Praise: ["good", I.heart], Note: ["", I.message] };
  const kindBadge = (k) => `<span class="badge ${KIND[k][0]} kind" title="Click to change">${KIND[k][1].replace('class="ic"', 'class="ic" style="width:12px;height:12px"')}${k}</span>`;
  function kindOf(t) {
    const s = t.toLowerCase();
    if (/(love|great|nice|like that|works well|really good|useful)/.test(s)) return "Praise";
    if (/(doesn.t|does not|isn.t|not right|wrong|broken|bug|confus|can.t|cannot|hard to|missing|slow|stuck|no way)/.test(s)) return "Problem";
    if (/(would add|i.d add|i would|i.d like|should|could we|wish|i want|add a|let me|it would help)/.test(s)) return "Idea";
    return s.trim().endsWith("?") ? "Question" : "Note";
  }
  const ASK = { Idea: "Noted. What would that let you do that you can’t do today?", Problem: "Got it. What did you expect to see instead?", Question: "Good question, I’ve kept it. What were you trying to do when it came up?",
    Praise: "Good to hear. What makes it work for you?", Note: "Kept. Can you say a bit more about why it matters?" };
  const SAY = {
    twin: [["On this screen I’d like to compare two floors side by side.", "When a zone runs warm I want to see whether the floor below has the same problem."], ["The time and weather chip is really useful.", "It tells me at a glance whether today is a cooling or a heating day."]],
    review: [["This doesn’t look right. The confidence says 0.62 and I can’t tell why it’s that low.", "I expected the two or three reasons, like which document it came from."], ["I would add a step here: review by controller, in the order we install.", "Then I only look at the points that matter for this week’s order."]],
    points: [["Here I’d like to export only the controllers I need to order this week.", "We order floor by floor, as the install moves up the building."]],
    sequences: [["I love that every sentence links to its test.", "I can show the commissioning agent exactly where a test comes from."]],
    other: [["It would help to see what’s new since my last visit.", "I only come in once a week."]],
  };
  const fmtT = (s) => `${String(Math.floor(s / 60)).padStart(2, "0")}:${String(Math.floor(s % 60)).padStart(2, "0")}`;

  /* ── feedback mode: walk the app, say or type what you see; the agent keeps each note with its screen ── */
  function feedbackMode({ sh, dk, fr, pick = false, pickAlt = false, onFinish, onNote }) {
    const st = { on: false, notes: [], files: [], pending: null, played: {}, t0: 0, busy: false, target: null };
    const pill = $(`<div class="fb-pill" role="status"><i class="dot"></i><b>Feedback mode</b><span class="q" data-w></span><span class="q mono" data-t>00:00</span><button class="btn sm ghost" data-f>Finish ${I.right}</button></div>`);
    sh.top.append(pill);
    const upd = () => { const w = sh.where(); pill.querySelector("[data-w]").textContent = `${w.path} · ${st.notes.length} ${st.notes.length === 1 ? "note" : "notes"}`;
      dk.chips(`<span class="dchip fb">${I.camera}${w.path}</span>${st.target ? `<span class="dchip fb">${I.pin}${esc(st.target.label)}</span>` : ""}${st.files.map((f) => `<span class="dchip">${I.file}${esc(f.name)}</span>`).join("")}`); };
    setInterval(() => { if (st.on) pill.querySelector("[data-t]").textContent = fmtT((Date.now() - st.t0) / 1000); }, 1000);
    const noteCard = (n) => { const c = $(`<div class="fnote" data-n="${n.n}"><div class="hd"><span class="num">${n.n}</span>${kindBadge(n.kind)}<span class="sp"></span><span class="xs faint ellipsis">${n.path}${n.target ? " · " + esc(n.target) : ""}</span></div><div class="t"></div></div>`);
      c.querySelector(".t").textContent = n.text; c.querySelector(".hd").after(thumb(n.shot, 0)); return c; };
    const api = { st, pill,
      async enter(intro = "Feedback mode is on. Move around the app as usual. When something is worth saying, say it or type it here: I keep each note with the screen you’re on.") {
        if (st.on) return; st.on = true; st.t0 = Date.now(); document.body.classList.add("fb-on"); if (pick && !pickAlt) document.body.classList.add("fb-pick");
        dk.open(); dk.clear(); dk.live = true; dk.head("Agent · taking feedback", "Listens, asks one short question, keeps notes"); dk.hint("Say or type what you see on this screen");
        dk.onSend = (t) => api.capture(t, "typed"); dk.onMic = () => api.mic(); upd(); fr.set(0.25);
        await dk.agent(intro); fr.set(0);
      },
      exit() { st.on = false; dk.live = false; document.body.classList.remove("fb-on", "fb-pick"); dk.state(null); dk.chips(""); dk.head("Agent", "Opus 5.5 · Alpha"); dk.hint("Ask about this building"); dk.onSend = dk.onMic = null; },
      moved() { if (!st.on) return; st.pending = null; st.target = null; upd(); dk.add($(`<div class="caps" style="align-self:center">${sh.where().path}</div>`)); },
      async capture(text, via) {
        if (st.busy && via !== "voice") return; st.busy = true;
        const w = sh.where();
        if (via !== "voice") dk.user(text, w.path, via);
        if (st.pending && st.pending.key === w.key) {
          const n = st.pending; st.pending = null; n.why = text;
          dk.body.querySelector(`.fnote[data-n="${n.n}"]`)?.append(Object.assign($('<div class="why"></div>'), { textContent: "Why: " + text }));
          await dk.agent(`Thanks. Added to note ${n.n}.`);
        } else {
          const n = { n: st.notes.length + 1, key: w.key, path: w.path, text, kind: kindOf(text), via, target: st.target?.label, shot: shot(sh) };
          st.notes.push(n); st.pending = n; st.target = null; sh.main.querySelector(".pin.next")?.classList.remove("next"); dk.add(noteCard(n)); upd(); onNote?.(n);
          await dk.agent(ASK[n.kind]);
        }
        st.busy = false;
      },
      /** the microphone: plays the next sample sentence for this screen, as if it were heard */
      async mic() {
        if (st.busy) return; st.busy = true;
        const w = sh.where(), set = SAY[w.key] ?? SAY.other, i = st.played[w.key] ?? 0;
        const line = st.pending && st.pending.key === w.key ? set[Math.max(0, i - 1)]?.[1] : set[i]?.[0];
        if (!line) { st.busy = false; return void dk.agent("(Prototype: no more sample sentences for this screen. Type one, or open another page.)", false); }
        if (!(st.pending && st.pending.key === w.key)) st.played[w.key] = i + 1;
        dk.hearing = true; dk.state("listening", "Listening"); fr.set(1);
        const b = dk.user("", w.path, "voice"); await type(b, line, 85);
        dk.hearing = false; dk.state("thinking", "Working"); fr.set(0.3); await sleep(350);
        await api.capture(line, "voice"); fr.set(0);
      },
      pickAt(e) { const p = e.target.closest("[data-pick]"); if (!st.on || !pick || !p || (pickAlt && !e.altKey)) return; e.preventDefault(); e.stopPropagation();
        const v = sh.main.querySelector(".view"), r = v.getBoundingClientRect(); sh.main.querySelector(".pin.next")?.remove();
        v.append($(`<span class="num pin next" style="left:${e.clientX - r.left + v.scrollLeft}px;top:${e.clientY - r.top + v.scrollTop}px">${st.notes.length + 1}</span>`));
        st.target = { label: p.dataset.pick }; st.pending = null; upd(); dk.ta.focus(); },
      addFiles(list) { [...list].forEach((f) => st.files.push({ name: f.name, size: f.size, type: f.type })); upd(); dk.add($(`<div class="turn agent"><div>Attached ${[...list].map((f) => esc(f.name)).join(", ")}. ${st.on ? "It goes with this session’s report." : ""}</div></div>`)); },
      report() { const by = (k) => st.notes.filter((n) => n.kind === k).length, scr = new Set(st.notes.map((n) => n.path)).size;
        return { title: "Feedback from a walk through Alpha", summary: st.notes.length ? `${st.notes.length} ${st.notes.length === 1 ? "note" : "notes"} on ${scr} ${scr === 1 ? "screen" : "screens"}: ${["Idea", "Problem", "Question", "Praise", "Note"].filter(by).map((k) => `${by(k)} ${k.toLowerCase()}${by(k) > 1 && k !== "Praise" ? "s" : ""}`).join(", ")}.${st.notes.length > 2 ? " The strongest thread is reviewing and ordering in the order the building is installed." : ""}` : "No notes were taken in this session.",
          items: st.notes.map((n) => ({ ...n })), files: st.files, quotes: [] }; },
    };
    pill.querySelector("[data-f]").onclick = () => onFinish?.(api);
    if (pick) sh.main.addEventListener("click", (e) => api.pickAt(e), true);
    const prev = sh.onScreen; sh.onScreen = (k) => { prev?.(k); api.moved(); };
    return api;
  }

  /* ── the interview: the agent as a calm product manager. One short question at a time; it digs once. ── */
  const IV = [
    { topic: "What you were doing", q: "Thanks for taking the time. To start: what were you trying to get done in Graph Builder this week?", a: "I was setting up the Alpha building to get a point schedule out before Friday’s order.", item: null },
    { topic: "What worked", q: "Where did it go smoothly?", a: "The floor plans. I dropped six sheets and the rooms and zones were just there.", item: { kind: "Praise", text: "Floor plans to twin worked first time: six sheets in, rooms and zones placed.", where: "Setup › Floor plans" } },
    { topic: "What got in the way", q: "And where did you slow down, or get stuck?", a: "Review. I had four hundred proposed points and no way to see which ones matter for the order.", item: { kind: "Problem", text: "Review shows 400 proposed points with no way to see which ones matter for this week’s order.", where: "Alpha › Review" } },
    { topic: "What got in the way", dig: true, q: "You said you couldn’t see which ones matter. How did you decide in the end?", a: "I filtered by controller by hand in a spreadsheet. It took about an hour.", why: "Worked around it in a spreadsheet, filtering by controller. About an hour per order." },
    { topic: "What you’d change", q: "If you could change one thing before the next building, what would it be?", a: "Let me review by controller, in the order we install.", item: { kind: "Idea", text: "Review by controller, in install order, so the week’s order can be confirmed first.", where: "Alpha › Review" } },
  ];
  const IV_END = "That’s all I need. I’ve written it up. Change anything before you send it.";
  /** ui: { ask(q, i, entry) async, answer(sample, i) → Promise<string|null> } */
  async function interview(ui, script = IV) {
    const out = [];
    for (let i = 0; i < script.length; i++) { await ui.ask(script[i].q, i, script[i]); const said = await ui.answer(script[i].a, i); if (said == null) break; out.push({ ...script[i], said, sample: said === script[i].a }); }
    return out;
  }
  function interviewReport(out) {
    const items = [];
    out.forEach((o) => { if (o.dig) { const last = items[items.length - 1]; if (last) last.why = o.sample ? o.why : o.said; } else if (o.item || !o.sample) { if (o.topic === "What you were doing") return; items.push(o.sample ? { ...o.item, path: o.item.where } : { kind: kindOf(o.said), text: o.said, path: o.topic }); } });
    items.forEach((it, i) => (it.n = i + 1));
    return { title: "Feedback interview", summary: out[0] ? (out[0].sample ? "Set up Alpha to get a point schedule out before a Friday order. Floor plans were effortless. Review was the slow part: too many proposed points and no way to see the ones the order depends on, so an hour went into a spreadsheet." : out[0].said) : "", items, quotes: out.map((o) => o.said), files: [] };
  }
  /** answer a question in the dock: typed for real, or the microphone plays the sample */
  function dockAnswer(dk, fr, sample) {
    return new Promise((res) => {
      dk.state("listening", "Listening");
      dk.onSend = (t) => { dk.user(t); res(t); };
      dk.onMic = async () => { dk.onMic = null; dk.hearing = true; dk.state("listening", "Listening"); fr?.set(1); const b = dk.user("", null, "voice"); await type(b, sample, 85); dk.hearing = false; fr?.set(0.2); dk.state("thinking", "Working"); await sleep(400); res(sample); };
    });
  }

  /* ── files: any file. Names and sizes only; nothing leaves the browser in the prototype. ── */
  const fmtSize = (b) => (b > 1e6 ? (b / 1e6).toFixed(1) + " MB" : Math.max(1, Math.round(b / 1e3)) + " KB");
  function files(list, { compact = false, onChange } = {}) {
    const el = $(`<div class="col"><label class="drop" tabindex="0">${I.upload}<span>${compact ? "Drop a file, or choose one" : "Drop files here, or choose them"}</span>${compact ? "" : '<span class="xs faint">Any file: a marked-up PDF, a screenshot, a spreadsheet, a recording, a station export</span>'}<input type="file" multiple hidden></label><div class="col lst" style="gap:6px"></div></div>`);
    const drop = el.querySelector(".drop"), lst = el.querySelector(".lst");
    const draw = () => { lst.innerHTML = ""; list.forEach((f, i) => { const r = $(`<div class="file">${I.file}<span class="grow ellipsis">${esc(f.name)}</span><span class="xs faint">${fmtSize(f.size)}</span><button class="x" aria-label="Remove ${esc(f.name)}">${I.x}</button></div>`); r.querySelector(".x").onclick = () => { list.splice(i, 1); draw(); onChange?.(); }; lst.append(r); }); };
    const add = (fl) => { [...fl].forEach((f) => list.push({ name: f.name, size: f.size, type: f.type })); draw(); onChange?.(); };
    el.querySelector("input").onchange = (e) => add(e.target.files);
    drop.ondragover = (e) => { e.preventDefault(); drop.classList.add("over"); }; drop.ondragleave = () => drop.classList.remove("over");
    drop.ondrop = (e) => { e.preventDefault(); drop.classList.remove("over"); add(e.dataTransfer.files); };
    draw(); return el;
  }

  /* ── the report: what the agent wrote, for the person to change before it is sent ── */
  function report(el, R, { group = "kind", thumbs = false } = {}) {
    const order = ["Problem", "Idea", "Question", "Praise", "Note"], heads = { Problem: "What’s in the way", Idea: "Ideas", Question: "Questions", Praise: "What works", Note: "Other notes" };
    function draw() {
      el.innerHTML = `<div class="report col" style="gap:18px"><div class="col" style="gap:6px"><h2 class="ed" contenteditable spellcheck="false" data-f="title"></h2>
        <div class="row xs faint"><span class="badge violet">Written by the agent</span><span>Click any text to change it. Nothing is sent until you send it.</span></div><p class="ed" contenteditable data-f="summary" style="color:var(--text-2)"></p></div><div class="secs col" style="gap:18px"></div>
        <button class="btn sm ghost" data-add style="justify-self:start;align-self:flex-start">${I.plus} Add a point</button>
        ${R.quotes?.length ? `<details><summary class="panel-title" style="cursor:pointer">In your words (${R.quotes.length})</summary><div class="col" style="margin-top:10px">${R.quotes.map((q) => `<blockquote>${esc(q)}</blockquote>`).join("")}</div></details>` : ""}</div>`;
      el.querySelector('[data-f="title"]').textContent = R.title; el.querySelector('[data-f="summary"]').textContent = R.summary;
      const secs = el.querySelector(".secs"), keys = group === "screen" ? [...new Set(R.items.map((i) => i.path))] : order.filter((k) => R.items.some((i) => i.kind === k));
      keys.forEach((k) => {
        const its = R.items.filter((i) => (group === "screen" ? i.path : i.kind) === k), sec = $(`<section class="sec"><div class="row"><span class="panel-title">${group === "screen" ? esc(k) : heads[k]}</span><span class="count">${its.length}</span></div><div class="${group === "screen" && thumbs ? "row" : ""}" style="align-items:flex-start;gap:16px"><div class="grow lst"></div></div></section>`);
        if (group === "screen" && thumbs && its[0].shot) { const t = thumb(its[0].shot, 0, 260); sec.querySelector(".row + div").prepend(t); }
        its.forEach((it) => {
          const row = $(`<div class="item">${group === "screen" || thumbs ? `<span class="num">${it.n}</span>` : ""}<div class="t col" style="gap:4px"><div class="row" style="gap:6px">${kindBadge(it.kind)}${group !== "screen" && it.path ? `<span class="xs faint">${esc(it.path)}${it.target ? " · " + esc(it.target) : ""}</span>` : it.target ? `<span class="xs faint">${esc(it.target)}</span>` : ""}</div><div class="ed" contenteditable data-k="text"></div><div class="ed mute small" contenteditable data-k="why"></div></div>${thumbs && group !== "screen" && it.shot ? "" : ""}<button class="x" aria-label="Remove this point">${I.x}</button></div>`);
          row.querySelector('[data-k="text"]').textContent = it.text; const why = row.querySelector('[data-k="why"]'); why.textContent = it.why ? "Why: " + it.why : ""; if (!it.why) why.dataset.ph = "1";
          if (thumbs && group !== "screen" && it.shot) row.querySelector(".x").before(thumb(it.shot, 0, 120));
          row.addEventListener("input", (e) => { const k = e.target.dataset.k; if (k) it[k] = e.target.textContent.replace(/^Why: /, ""); });
          row.querySelector(".kind").onclick = () => { it.kind = order[(order.indexOf(it.kind) + 1) % order.length]; draw(); };
          row.querySelector(".x").onclick = () => { R.items.splice(R.items.indexOf(it), 1); draw(); };
          sec.querySelector(".lst").append(row);
        });
        secs.append(sec);
      });
      if (!R.items.length) secs.append($('<div class="note">No points yet. Add one, or go back and say more.</div>'));
      el.querySelector("[data-add]").onclick = () => { R.items.push({ n: R.items.length + 1, kind: "Note", text: "", path: R.items[R.items.length - 1]?.path ?? "General" }); draw(); const eds = el.querySelectorAll('[data-k="text"]'); [...eds].find((e) => !e.textContent)?.focus(); };
      el.querySelectorAll("[data-f]").forEach((n) => n.addEventListener("input", () => (R[n.dataset.f] = n.textContent)));
    }
    draw(); return { redraw: draw };
  }
  const sent = (R) => `<div class="col fade-in" style="align-items:center;text-align:center;gap:12px;padding:40px 20px"><span class="avatar" style="width:44px;height:44px;background:var(--good-soft);color:var(--good)">${I.check}</span><h2 style="font-size:24px">Sent. Thank you.</h2>
    <p class="mute" style="max-width:460px">${R.items.length} ${R.items.length === 1 ? "point" : "points"}${R.files?.length ? ` and ${R.files.length} ${R.files.length === 1 ? "file" : "files"}` : ""} went to the product team’s Feedback inbox. You can follow each one under Feedback › Sent: seen, planned, or shipped.</p></div>`;

  /* ── sign-up: the people and the requests both sides of the prototype share ── */
  const PEOPLE = [{ name: "Okafor, Ada", email: "ada.okafor@honeywell.com", role: "admin", status: "active", by: "", last: "today, 09:12" }, { name: "Lindqvist, Tomas", email: "tomas.lindqvist@honeywell.com", role: "user", status: "active", by: "ada.okafor", last: "yesterday" },
    { name: "Marchetti, Elena", email: "elena.marchetti@buildings.honeywell.com", role: "user", status: "active", by: "ada.okafor", last: "2 Dec" }, { name: "Nguyen, Bao", email: "bao.nguyen@honeywell.com", role: "user", status: "invited", by: "ada.okafor", last: "never" }];
  const REQUESTS = [{ id: 141, name: "Brandt, Sofie", email: "sofie.brandt@honeywell.com", job: "Controls engineer", team: "Buildings, Nordics", want: ["Point schedule", "Sequences"], time: "A few hours a week", note: "We have two hospital jobs starting in January. I’d like to see if the point schedule holds up.", at: "2 h ago", status: "waiting" },
    { id: 140, name: "Reyes, Marco", email: "marco.reyes@buildings.honeywell.com", job: "Commissioning lead", team: "Buildings, Iberia", want: ["Simulated testing", "Voice agent"], time: "Once, 30 minutes", note: "Curious about testing a unit before we’re on site.", at: "yesterday", status: "waiting" }];
  const okEmail = (e) => /^[^@\s]+@(buildings\.)?honeywell\.com$/i.test(e.trim());
  const STATUS = { active: ["good", "Active"], invited: ["warn", "Invited, no password yet"], disabled: ["bad", "Disabled"], waiting: ["accent", "Asked for access"] };
  const initials = (n) => n.split(/[ ,]+/).filter(Boolean).slice(0, 2).map((w) => w[0]).join("").toUpperCase();
  /** approving is what Invite does today: the person becomes "Invited", and the admin gets a link to send by hand */
  function approve(r) { r.status = "approved"; PEOPLE.push({ name: r.name, email: r.email, role: "user", status: "invited", by: "ada.okafor", last: "never" }); }
  function linkNote(email, withMessage = false) {
    const link = `https://graph-builder.example/set-password?code=${Math.random().toString(36).slice(2, 12)}`;
    const n = $(`<div class="note accent fade-in" role="status" style="display:grid;gap:8px"><span>Send this link to ${esc(email)} yourself (no email goes out). On it they choose their password and land in the app. It works once, for about an hour; New password link makes a fresh one.</span>
      <div class="row"><input class="input grow" readonly value="${link}" aria-label="Set-password link"><button class="btn sm" data-c>${I.copy} Copy link</button>${withMessage ? `<button class="btn sm ghost" data-m>${I.copy} Copy a message to send</button>` : ""}</div></div>`);
    n.querySelector("[data-c]").onclick = () => { navigator.clipboard?.writeText(link); toast("Link copied"); };
    if (withMessage) n.querySelector("[data-m]").onclick = () => { navigator.clipboard?.writeText(`Hi, you’re in. Set your password here (the link works once, for about an hour): ${link}`); toast("Message copied. Paste it in Teams or an email."); };
    return n;
  }
  /** the three steps a person sees after asking */
  function statusSteps(req) {
    const ok = req.status === "approved", no = req.status === "declined";
    const s = [["Request sent", req.at === "just now" ? "Just now" : req.at, "done"], [no ? "Not this time" : ok ? "Approved by the admin" : "The admin looks at it", no ? "The admin declined this request. You can ask again later." : ok ? "A moment ago" : "Usually within a working day", no ? "bad" : ok ? "done" : "now"],
      ["You get a link to set your password", ok ? "The admin sends it to you directly. It works once, for about an hour." : "The admin sends it to you directly, not the app.", ok ? "now" : ""]];
    return `<div class="steps3">${s.map(([t, d, c]) => `<div class="s3 ${c}"><i>${c === "done" ? I.check : c === "bad" ? I.x : ""}</i><div><div>${t}</div><div class="xs mute">${d}</div></div></div>`).join("")}</div>`;
  }

  /** today's Admin › People, unchanged: the invite card and the table. extra rows go on top (prototype C). */
  const inviteCard = () => `<form class="card pad col" style="gap:10px" onsubmit="return false"><span class="panel-title">Invite someone</span><div class="row" style="gap:10px;align-items:flex-end;flex-wrap:wrap">
    <label class="field grow" style="min-width:220px">Work email<input class="input" type="email" placeholder="name@honeywell.com"></label><label class="field grow" style="min-width:200px">Name as shown<input class="input" placeholder="Last, First (optional)"></label><button class="btn primary">${I.userPlus} Invite</button></div>
    <div class="xs mute">Only @honeywell.com and @buildings.honeywell.com addresses. You get a link to send them; with it they set their own password.</div></form>`;
  const personRow = (p) => `<tr><td>${esc(p.name)}${p.role === "admin" ? ' <span class="xs mute">(you)</span>' : ""}</td><td>${esc(p.email)}</td><td><span class="badge${p.role === "admin" ? " accent" : ""}">${p.role === "admin" ? "Admin" : "User"}</span></td><td><span class="badge ${STATUS[p.status][0]}">${STATUS[p.status][1]}</span></td><td class="small mute">${p.by}</td><td class="small mute">${p.last}</td>
    <td style="text-align:right;white-space:nowrap"><button class="btn ghost sm">New password link</button>${p.role === "admin" ? "" : ' <button class="btn sm">Disable</button> <button class="btn danger sm">Remove</button>'}</td></tr>`;
  const peopleTable = (top = "") => `<section class="card"><div class="card-head"><h3 class="grow">People who can sign in</h3><span class="count">${PEOPLE.length}</span></div><div style="overflow-x:auto"><table class="plain"><thead><tr><th>Name</th><th>Email</th><th>Role</th><th>Status</th><th>Invited by</th><th>Last sign-in</th><th></th></tr></thead><tbody>${top}${PEOPLE.map(personRow).join("")}</tbody></table></div></section>`;
  /** the bell in the top bar: a count, and a floating list under it */
  function bell(sh, render) {
    const b = $(`<button class="tb" aria-label="Notifications">${I.bell}</button>`); sh.tools.append(b); let pop = null;
    const close = () => { pop?.remove(); pop = null; };
    b.onclick = (e) => { e.stopPropagation(); if (pop) return close(); pop = $('<div class="pop" style="right:8px;top:calc(var(--top-h) - 4px);width:380px;padding:6px"></div>'); render(pop, close); sh.app.append(pop); };
    document.addEventListener("click", (e) => { if (pop && !pop.contains(e.target)) close(); });
    return { set(n) { b.querySelector(".dotn")?.remove(); if (n) b.append($(`<span class="dotn">${n}</span>`)); sh.rail.querySelector('[data-k="admin"] .dotn')?.remove(); if (n) sh.rail.querySelector('[data-k="admin"]').append($('<i class="dotn"></i>')); }, close, redraw() { if (pop) { pop.innerHTML = ""; render(pop, close); } } };
  }
  /** the two sides of a sign-up prototype: the person asking (a full-screen page) and the admin (the app) */
  function sides(testerEl, btns, onAdmin) {
    const set = (v) => { testerEl.hidden = v !== "tester"; btns[0].el.classList.toggle("on", v === "tester"); btns[1].el.classList.toggle("on", v !== "tester"); if (v === "admin") onAdmin?.(); };
    btns[0].fn = () => set("tester"); btns[1].fn = () => set("admin"); return set;
  }

  window.P = { inviteCard, peopleTable, personRow, bell, sides, $, esc, sleep, ic, I, BLOBS, type, toast, boot, iso, shell, dock, frame, thumb, shot, KIND, kindBadge, kindOf, feedbackMode, IV, IV_END, interview, interviewReport, dockAnswer, files, fmtSize, fmtT, report, sent,
    PEOPLE, REQUESTS, okEmail, STATUS, initials, approve, linkNote, statusSteps, SCREENS, reduced };
})();
