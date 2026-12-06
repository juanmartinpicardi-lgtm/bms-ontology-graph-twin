/* Welcome tour prototypes: the four feature demos, the engine that plays them, the waves and the app behind.
   Each layout (a.html, b.html, c.html) places the chips, the steps and the buttons its own way and calls WN.create.
   Everything on the stage is scripted on Alpha with made-up readings, marked "simulated values" as the app does. */
(function () {
  const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const $ = (html) => { const t = document.createElement("template"); t.innerHTML = html.trim(); return t.content.firstElementChild; };
  const ic = (d, extra = "") => `<svg class="ic" viewBox="0 0 24 24" ${extra}>${d}</svg>`;
  const I = {
    voice: `<svg class="ic vbars" viewBox="0 0 24 24">${[[3, 9, 6], [7.5, 5, 14], [12, 2, 20], [16.5, 6, 12], [21, 9.5, 5]].map(([x, y, h], i) => `<rect x="${x - 1.1}" y="${y}" width="2.2" height="${h}" rx="1.1" style="--i:${i}"/>`).join("")}</svg>`,
    plan: ic('<path d="M12 3 3 8l9 5 9-5-9-5Z"/><path d="m3 12.5 9 5 9-5"/><path d="m3 17 9 5 9-5"/>'),
    graph: ic('<circle cx="5.5" cy="12" r="2.5"/><circle cx="18.5" cy="5.5" r="2.5"/><circle cx="18.5" cy="18.5" r="2.5"/><path d="M7.8 10.9 16.2 6.6M7.8 13.1l8.4 4.3"/>'),
    test: ic('<path d="M3 12h4l3-8 4 16 3-8h4"/>'),
    check: ic('<path d="m5 12.5 4.5 4.5L19 7"/>'),
    x: ic('<path d="M6 6l12 12M18 6 6 18"/>'),
    right: ic('<path d="m9 6 6 6-6 6"/>'),
    left: ic('<path d="m15 6-6 6 6 6"/>'),
    play: ic('<path d="M7 5v14l12-7z"/>'),
    pause: ic('<path d="M8 5v14M16 5v14"/>'),
    circle: ic('<circle cx="12" cy="12" r="8"/>'),
    spin: ic('<path d="M12 4a8 8 0 1 0 8 8"/>'),
    fail: ic('<circle cx="12" cy="12" r="8"/><path d="m9 9 6 6M15 9l-6 6"/>'),
    file: ic('<path d="M6 3h8l4 4v14H6z"/><path d="M14 3v4h4"/>'),
    shield: ic('<path d="M12 3 5 6v6c0 4 3 7 7 9 4-2 7-5 7-9V6z"/><path d="m9 12 2 2 4-4"/>'),
    sound: ic('<path d="M4 10v4h3l5 4V6L7 10z"/><path d="M16 9a4 4 0 0 1 0 6M18.5 6.5a8 8 0 0 1 0 11"/>'),
    mute: ic('<path d="M4 10v4h3l5 4V6L7 10z"/><path d="m16 9 5 6M21 9l-5 6"/>'),
    sparkle: '<svg viewBox="0 0 24 24" width="18" height="18"><defs><linearGradient id="aig" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="var(--accent)"/><stop offset="1" stop-color="var(--ai-violet)"/></linearGradient></defs><path fill="url(#aig)" d="M19 9l1.25-2.75L23 5l-2.75-1.25L19 1l-1.25 2.75L15 5l2.75 1.25L19 9zm-7.5.5L9 4 6.5 9.5 1 12l5.5 2.5L9 20l2.5-5.5L17 12l-5.5-2.5zM19 15l-1.25 2.75L15 19l2.75 1.25L19 23l1.25-2.75L23 19l-2.75-1.25L19 15z"/></svg>',
    mark: '<svg class="mark" viewBox="0 0 32 32"><path d="M26.5 9.5 21 4H10.5L4 10.5v11L10.5 28H21l6-6v-6H17" fill="none" stroke="currentColor" stroke-width="3" stroke-miterlimit="6"/></svg>',
  };

  /* ── an isometric building: N floors, zones on one of them, a unit on the roof ── */
  function iso({ W = 10, D = 6, N = 4, S = 22, H = 30, zf = -1, pad = 14, tags = false } = {}) {
    const c = 0.866, s = 0.5, ox = D * c * S + 14, oy = N * H + pad;
    const xy = (x, y, z) => [ox + (x - y) * c * S, oy + (x + y) * s * S - z];
    const P = (x, y, z) => xy(x, y, z).map((n) => n.toFixed(1)).join(",");
    const poly = (pts, cls) => `<polygon class="${cls}" points="${pts.map((p) => P(...p)).join(" ")}"/>`;
    let out = "";
    for (let i = 0; i < N; i++) {
      const z0 = i * H, z1 = z0 + H, a = z0 + H * 0.3, b = z0 + H * 0.74;
      let g = `<g class="fl fl-${i}">` + poly([[0, 0, z1], [W, 0, z1], [W, D, z1], [0, D, z1]], "top");
      if (i === zf) for (let u = 0; u < 5; u++) for (let v = 0; v < 3; v++)
        g += poly([[u * 2, v * 2, z1], [u * 2 + 2, v * 2, z1], [u * 2 + 2, v * 2 + 2, z1], [u * 2, v * 2 + 2, z1]], `zone${u === 3 && v === 1 ? " warm" : ""}`);
      g += poly([[0, D, z0], [W, D, z0], [W, D, z1], [0, D, z1]], "fa") + poly([[W, 0, z0], [W, D, z0], [W, D, z1], [W, 0, z1]], "fb");
      g += poly([[0.4, D, a], [W - 0.4, D, a], [W - 0.4, D, b], [0.4, D, b]], "gl") + poly([[W, 0.4, a], [W, D - 0.4, a], [W, D - 0.4, b], [W, 0.4, b]], "gl");
      if (i === N - 1) {
        const [x0, x1, y0, y1, h] = [1.2, 3.8, 1.2, 3, 13];
        g += poly([[x0, y1, z1], [x1, y1, z1], [x1, y1, z1 + h], [x0, y1, z1 + h]], "unit") + poly([[x1, y0, z1], [x1, y1, z1], [x1, y1, z1 + h], [x1, y0, z1 + h]], "unit")
          + poly([[x0, y0, z1 + h], [x1, y0, z1 + h], [x1, y1, z1 + h], [x0, y1, z1 + h]], "unit");
      }
      out += g + "</g>";
    }
    if (tags) {
      const tag = (cls, [x, y], text, up, w) => `<g class="${cls}"><line x1="${x}" y1="${y}" x2="${x}" y2="${y - up}"/><rect x="${x - w / 2}" y="${y - up - 20}" width="${w}" height="20" rx="4"/><text x="${x}" y="${y - up - 6}" text-anchor="middle">${text}</text></g>`;
      out += tag("v-tag", xy(7, 3, (zf + 1) * H), "VAV 1-2-81 · 78 °F", 34, 118) + tag("v-ahu", xy(2.5, 2.1, N * H + 13), "AHU-2", 22, 54);
    }
    const w = (W + D) * c * S + 28, h = oy + (W + D) * s * S + 10;
    return `<svg class="iso" viewBox="0 0 ${w.toFixed(0)} ${h.toFixed(0)}">${out}</svg>`;
  }

  /* ── 1 · Voice commands ── */
  const V = [
    { say: "Show me the building as it is right now.", cmd: "set_view { style: realistic, now: true }", reply: "Here is Alpha at 16:40 its time, clear sky. The sun and the season follow the building’s own clock." },
    { say: "Go to the second floor.", cmd: "show_floor { floor: 2 }", reply: "Level 2. The floors above lift away so you can see in." },
    { say: "Which zone is running warm? Show me.", cmd: "select { target: VAV 1-2-81 }", reply: "VAV 1-2-81 is warm, about 78 °F with its damper wide open. It’s selected on the floor." },
    { say: "Rename AHU-2 to AHU North.", cmd: "propose_rename { AHU-2 → AHU North }", card: true, reply: "That changes the project, so it waits for your yes. Confirm the card and it goes in your journal." },
  ];
  const turn = (t, done, old) => `<div class="turn${old ? " old" : ""}"><div class="said">${done ? t.say : ""}</div>
    <div class="rc"${done ? "" : " hidden"}>${I.check}<span>${t.cmd}</span></div>
    ${t.card ? `<div class="card"${done ? "" : " hidden"}><div class="row">${I.shield}<span>Rename AHU-2 → AHU North</span></div><code>waits for your confirm, then goes in your journal</code>
      <div class="row"><button class="btn sm" disabled>Confirm</button><button class="btn sm ghost" disabled>Dismiss</button></div></div>` : ""}
    <div class="reply">${done ? t.reply : ""}</div></div>`;
  async function type(el, text, ms, ctx) {
    const w = text.split(" ");
    for (let i = 1; i <= w.length; i++) { el.textContent = w.slice(0, i).join(" "); if (!(await ctx.sleep(ms))) return false; }
    return true;
  }
  const voice = {
    id: "voice", chip: "Voice commands", icon: I.voice, title: "Say it, and the screen does it",
    lead: "Talk to the agent and it drives the twin and the units: a floor, a time of day, the zone that runs warm. A change to the project still waits for your yes.",
    cta: "Open the voice tour", where: "Overview › Voice tour",
    steps: [
      { label: "Ask for a view", say: "Ask for the building as it is now. The twin follows the building’s own clock.", ms: 6200 },
      { label: "Go to a floor", say: "Name a floor. The ones above lift away so you can see in.", ms: 5200 },
      { label: "Find what’s wrong", say: "Ask which zone runs warm. The agent finds it, selects it and says why.", ms: 6200 },
      { label: "Edits wait for you", say: "A change to the project is never made by voice alone. It waits for your yes.", ms: 6800 },
    ],
    build: () => $(`<div class="win"><div class="win-bar"><span>Alpha</span><em>›</em><b>Digital twin</b><span class="sp"></span><span class="badge">simulated values</span></div>
      <div class="win-body"><div class="v-grid" data-v="-1">
        <div class="v-view">${iso({ zf: 1, pad: 96, tags: true })}<div class="v-chips"><span class="v-live">16:40 · clear · live</span><span class="v-lvl">Level 2</span></div></div>
        <div class="v-chat"><div class="v-turns"></div>
          <div class="v-bar ai-edge"><div class="blobs"><i></i><i></i><i></i><i></i></div>${I.voice.replace("vbars", "vbars live")}<span class="v-state">Listening</span><span class="sp"></span><kbd>hold space</kbd></div></div>
      </div></div></div>`),
    async enter(el, k, ctx) {
      const root = el.querySelector(".v-grid"), turns = el.querySelector(".v-turns"), bar = el.querySelector(".v-bar"), st = el.querySelector(".v-state");
      const mode = (m, word) => { bar.className = `v-bar ai-edge ${m}`; st.textContent = word; };
      root.dataset.v = k - 1;
      turns.innerHTML = V.slice(0, k).map((t) => turn(t, true, true)).join("");
      const t = V[k], node = $(turn(t, false, false));
      turns.append(node);
      mode("listening", "Listening");
      if (!(await ctx.sleep(450))) return;
      if (!(await type(node.querySelector(".said"), t.say, 115, ctx))) return;
      mode("working", "Working");
      const rc = node.querySelector(".rc");
      rc.hidden = false; rc.classList.add("wait"); rc.firstElementChild.outerHTML = I.spin;
      if (!(await ctx.sleep(520))) return;
      root.dataset.v = k; rc.classList.remove("wait"); rc.firstElementChild.outerHTML = I.check;
      if (t.card) node.querySelector(".card").hidden = false;
      if (!(await ctx.sleep(380))) return;
      mode("speaking live", "Speaking");
      if (!(await type(node.querySelector(".reply"), t.reply, 46, ctx))) return;
      mode("listening", "Listening");
    },
  };

  /* ── 2 · PDF floor plans to digital twin ── */
  const WALLS = "M30 30H490V290H30Z M30 140H70 M100 140H170 M200 140H270 M300 140H370 M400 140H440 M470 140H490 M30 180H80 M110 180H210 M240 180H330 M360 180H430 M460 180H490 M130 30V140 M230 30V140 M330 30V140 M410 30V140 M160 180V290 M290 180V290 M400 180V290";
  const DOORS = [70, 170, 270, 370, 440].map((x) => `M${x} 140v-30a30 30 0 0 1 30 30`).join("") + [80, 210, 330, 430].map((x) => `M${x} 180v30a30 30 0 0 0 30-30`).join("");
  const ROOMS = [[80, 85, "201", "Office"], [180, 85, "202", "Office"], [280, 85, "203", "Meeting"], [370, 85, "204", "Lab"], [450, 85, "205", "Office"],
    [95, 235, "206", "Open office"], [225, 235, "207", "Lab"], [345, 235, "208", "Server"], [445, 235, "209", "Stair"]];
  const ZONES = [[30, 30, 200, 110, "VAV 2-1"], [230, 30, 100, 110, "VAV 2-2"], [330, 30, 160, 110, "VAV 2-3"], [30, 180, 130, 110, "VAV 2-4"], [160, 180, 240, 110, "VAV 2-5"]];
  const svg520 = (inner) => `<svg viewBox="0 0 520 320" preserveAspectRatio="none">${inner}</svg>`;
  const plans = {
    id: "plans", chip: "Floor plans to twin", icon: I.plan, title: "A PDF floor plan becomes the digital twin",
    lead: "Drop the drawings. Walls, rooms and zones are read from the sheets and raised into the 3D building, and every one of them keeps the sheet and page it came from.",
    cta: "Add floor plans", where: "Setup › Floor plans",
    steps: [
      { label: "Drop the drawings", say: "Drop the floor plan PDFs. There is nothing else to prepare.", ms: 3600 },
      { label: "Read the sheet", say: "Walls, rooms and their names are read from the sheet, with its scale.", ms: 5200 },
      { label: "Raise the floor", say: "The plan is raised into 3D, at its own level in the building.", ms: 4600 },
      { label: "Place the units", say: "Zones and units land in their rooms. Every wall keeps its sheet and page.", ms: 5600 },
    ],
    build: () => $(`<div class="win"><div class="win-bar"><span>Alpha</span><em>›</em><span>Setup</span><em>›</em><b>Floor plans</b><span class="sp"></span><span>6 sheets</span></div>
      <div class="win-body"><div class="p-grid">
        <div class="p-stage"><div class="p-tilt">
          <div class="p-paper">${svg520(`<path class="ink" d="${WALLS}"/><path class="thin" d="${DOORS}"/>
            ${ROOMS.map(([x, y, n, name]) => `<text class="n" x="${x}" y="${y}">${n}</text><text x="${x}" y="${y + 11}">${name}</text>`).join("")}
            <text x="260" y="163">Corridor 200</text><path class="thin" d="M380 298h130v16H380zM440 298v16"/><text x="410" y="309">A-201</text><text x="475" y="309">Level 2 · 1:100</text>`)}</div>
          <div class="p-zones">${svg520(ZONES.map(([x, y, w, h], i) => `<rect x="${x}" y="${y}" width="${w}" height="${h}" style="--i:${i}"/>`).join(""))}</div>
          <div class="p-trace">${svg520(`<path d="${WALLS}"/>`)}</div>
          ${Array.from({ length: 12 }, (_, i) => `<div class="p-wall${i === 11 ? " cap" : ""}" style="--i:${i + 1}">${svg520(`<path d="${WALLS}"/>`)}</div>`).join("")}
          ${ROOMS.slice(0, 8).map(([x, y, n, name]) => `<div class="p-tag" style="left:${x / 5.2}%;top:${(y - 22) / 3.2}%;--x:${(x / 520).toFixed(2)}">${name} ${n}</div>`).join("")}
          ${ZONES.map(([x, y, w, h, name], i) => `<div class="p-pin" style="left:${(x + w / 2) / 5.2}%;top:${(y + h / 2) / 3.2}%;--i:${i}"><b>${name}</b></div>`).join("")}
          <div class="p-scan"></div>
        </div><div class="p-drop">${I.file}<span>A-201 Level 2 floor plan.pdf</span></div></div>
        <div class="p-read"><div class="caps" style="margin-bottom:6px">What was read</div>
          <div class="src" data-a="0"><i class="d"></i><b>Sheet A-201</b><em>page 3 of 6</em></div>
          <div class="src" data-a="1" style="--dl:900ms"><i class="d"></i><b>Scale</b><em>1:100, from the title block</em></div>
          <div class="src" data-a="1" style="--dl:1700ms"><i class="d"></i><b>Walls</b><em>38 segments</em></div>
          <div class="src" data-a="1" style="--dl:2500ms"><i class="d"></i><b>Rooms</b><em>9, named from their tags</em></div>
          <div class="src" data-a="2" style="--dl:1200ms"><i class="d"></i><b>Level</b><em>2 of 4, at 4.2 m</em></div>
          <div class="src" data-a="3" style="--dl:500ms"><i class="d"></i><b>Zones</b><em>5, from sheet M-201</em></div>
          <div class="src" data-a="3" style="--dl:1100ms"><i class="d"></i><b>Units placed</b><em>5 VAV boxes</em></div>
          <div class="p-note">Each wall, room and unit points back to its sheet. What the reading wasn’t sure of waits in Review.</div>
        </div>
      </div></div></div>`),
  };

  /* ── 3 · Sequences of operation to a graph ── */
  const QN = [
    ["ahu", "AHU-2", "eq", 52, 9, "1 2 3 4", ""], ["fan", "Supply fan", "eq", 24, 31, "1 3", "AHU-2 SF-Cmd · <u>0.96</u>"],
    ["clg", "Cooling valve", "eq", 60, 31, "2", "AHU-2 ClgVlv · <u>0.94</u>"], ["eco", "Economizer", "eq", 87, 31, "4", "AHU-2 OaDmpr · <u>0.91</u>"],
    ["occ", "Occupied mode", "pt", 11, 56, "1", "AHU-2 OccMode · <u>0.97</u>"], ["dsp", "Duct static", "pt", 36, 56, "3", "AHU-2 DuctSP · <u>0.93</u>"],
    ["sat", "Supply air temp", "pt", 61, 56, "2", "AHU-2 SaTemp · <u>0.95</u>"], ["oat", "Outside air temp", "pt miss", 87, 56, "4", "no point found"],
    ["s1", "1.2 in. w.c.", "sp", 36, 78, "3", ""], ["s2", "55 °F", "sp", 61, 78, "2", ""], ["s3", "70 °F", "sp", 87, 78, "4", ""],
  ];
  const QE = [["ahu", "fan", "1 3", ""], ["ahu", "clg", "2", ""], ["ahu", "eco", "4", ""], ["fan", "occ", "1", "enabled by"], ["fan", "dsp", "3", "holds"],
    ["clg", "sat", "2", "holds"], ["eco", "oat", "4", "locked out by"], ["dsp", "s1", "3", "at"], ["sat", "s2", "2", "at"], ["oat", "s3", "4", "above"]];
  const CL = ["The supply fan shall run whenever the unit is in occupied mode.", "The cooling valve shall modulate to hold the supply air temperature at 55 °F.",
    "Fan speed shall modulate to hold duct static pressure at 1.2 in. w.c.", "The economizer shall be locked out when outside air is above 70 °F."];
  const seq = {
    id: "seq", chip: "Sequences to graph", icon: I.graph, title: "Sequences of operation, as a graph",
    lead: "Each sentence of the sequence becomes equipment, points and setpoints you can follow, matched to the project’s real points. What can’t be matched becomes a question, not a guess.",
    cta: "Open sequences", where: "Setup › Sequences",
    steps: [
      { label: "Read the sequence", say: "Each sentence of the sequence is read as one rule.", ms: 4200 },
      { label: "Draw the graph", say: "Equipment, points and setpoints become nodes. The rule becomes the links between them.", ms: 5200 },
      { label: "Match the points", say: "Each node is matched to a real point in the project, with how sure the match is.", ms: 4600 },
      { label: "Ask what’s missing", say: "What can’t be matched becomes a question in Review. Rest on a node to see its sentence.", ms: 6000 },
    ],
    build() {
      const pos = Object.fromEntries(QN.map((n) => [n[0], n]));
      const el = $(`<div class="win"><div class="win-bar"><span>Alpha</span><em>›</em><span>Setup</span><em>›</em><b>Sequences</b><span class="sp"></span><span>23 09 93 Sequences of operation.pdf · page 14</span></div>
        <div class="win-body"><div class="q-grid">
          <div class="q-doc"><div class="q-page"><h5>3.2 Air handling unit AHU-2</h5><div class="sub">Sequence of operation</div>
            <p>${CL.map((t, i) => `<span class="cl" data-c="${i + 1}" style="--n:${i + 1}"><sup>${i + 1}</sup>${t}</span>`).join(" ")}</p></div></div>
          <div class="q-graph"><svg viewBox="0 0 100 100" preserveAspectRatio="none">${QE.map(([a, b, c]) => `<line class="qe" data-c="${c}" style="--c:${c[0]}" x1="${pos[a][3]}" y1="${pos[a][4]}" x2="${pos[b][3]}" y2="${pos[b][4]}"/>`).join("")}</svg>
            ${QE.filter((e) => e[3]).map(([a, b, c, t]) => `<span class="ql" data-c="${c}" style="--c:${c[0]};left:${pos[a][3] + (pos[b][3] - pos[a][3]) * 0.56}%;top:${pos[a][4] + (pos[b][4] - pos[a][4]) * 0.56}%">${t}</span>`).join("")}
            ${QN.map(([id, t, k, x, y, c, pt]) => `<div class="qn ${k}" data-c="${c}" style="--c:${id === "ahu" ? 0 : c[0]};left:${x}%;top:${y}%">${t}${pt ? `<small>${pt}</small>` : ""}</div>`).join("")}
            <div class="q-sum"><span class="badge">4 sentences</span><span class="badge">11 nodes</span><span class="badge">10 links</span><span class="badge warn">1 question in Review</span></div>
          </div>
        </div></div></div>`);
      const grid = el.querySelector(".q-grid");
      grid.addEventListener("pointerover", (e) => { const n = e.target.closest(".cl, .qn:not(.eq), .qn.eq:not([data-c*=' '])"); if (n) grid.dataset.hot = n.dataset.c[0]; else delete grid.dataset.hot; });
      grid.addEventListener("pointerleave", () => delete grid.dataset.hot);
      return el;
    },
  };

  /* ── 4 · Simulated testing and the equipment workflow ── */
  const STAGES = ["Install", "Check out", "Test", "Fix", "Hand over"];
  const FLOW = [ // per step: class and note for each stage
    [["done", "as built"], ["done", "42 of 42 points"], ["now", "3 steps"], ["", ""], ["", ""]],
    [["done", "as built"], ["done", "42 of 42 points"], ["now", "running"], ["", ""], ["", ""]],
    [["done", "as built"], ["done", "42 of 42 points"], ["done", "2 of 3 passed"], ["hold", "1 open"], ["", ""]],
    [["done", "as built"], ["done", "42 of 42 points"], ["done", "3 of 3 passed"], ["done", "1 closed"], ["now", "ready to sign"]],
  ];
  const TESTS = [["Start the unit in occupied mode", "expect fan status on within 30 s ▸ §3.2 ¹"], ["Hold duct static at 1.2 in. w.c.", "expect fan speed to settle ▸ §3.2 ³"], ["Hold supply air at 55 °F", "expect 56 °F or less within 5 min ▸ §3.2 ²"]];
  const RESULT = { pass: ["fan status on in 12 s", "settled at 72 %", "55.2 °F after the fix"], fail: [, , "read 61.4 °F with the valve at 100 %"] };
  async function count(el, a, b, ms, fmt, ctx) {
    const t0 = performance.now();
    while (ctx.alive()) {
      const p = Math.min(1, (performance.now() - t0) / ms), e = 1 - Math.pow(1 - p, 3);
      el.textContent = fmt(a + (b - a) * e);
      if (p >= 1) return true;
      await new Promise(requestAnimationFrame);
    }
    return false;
  }
  const testing = {
    id: "test", chip: "Simulated testing", icon: I.test, title: "Test a unit before anyone is on site",
    lead: "Functional tests are written from the sequence and run on simulated values. A failed step raises an issue on the unit, and the unit moves from install to hand-over on its own clock.",
    cta: "Open commissioning", where: "Alpha › Commissioning",
    steps: [
      { label: "Open the unit", say: "Every unit carries its own stage, from install to hand-over.", ms: 3800 },
      { label: "Run the test", say: "The test steps come from the sequence and run on simulated values.", ms: 5600 },
      { label: "Catch the failure", say: "A failed step raises an issue on the unit, with the reading as proof.", ms: 5600 },
      { label: "Re-test, hand over", say: "Fixed, re-tested, passed. Signing still waits for you and a witness.", ms: 6400 },
    ],
    build: () => $(`<div class="win"><div class="win-bar"><span>Alpha</span><em>›</em><span>Commissioning</span><em>›</em><b>AHU-2</b><span class="sp"></span><span class="badge">simulated values</span></div>
      <div class="win-body"><div class="t-grid">
        <div class="t-flow">${STAGES.map((s, i) => `<div class="t-st"><span class="d">${i + 1}</span><span>${s}</span><em></em></div>`).join("")}</div>
        <div class="t-script"><div class="caps">Functional test · from the sequence</div>
          ${TESTS.map(([a, b]) => `<div class="t-row"><span class="i">${I.circle}</span><div>${a}<small>${b}</small></div></div>`).join("")}
          <div class="t-issue"><div class="hd"><span class="badge warn">Issue 14</span><span>Cooling valve doesn’t pull the supply air down</span></div><span class="m">Raised from the failed step · assigned to mechanical</span></div>
        </div>
        <div class="t-unit"><div class="t-scn"><span class="badge">Hot afternoon</span><span class="badge">8× speed</span></div>
          <svg class="ahu" viewBox="0 0 560 270">
            <path d="M12 110H60M12 170H60M500 110H548M500 170H548"/><rect class="case" x="60" y="90" width="440" height="100"/>
            <path d="M150 90V190M250 90V190M350 90V190"/>
            <path class="part" d="M90 112l30-10M90 134l30-10M90 156l30-10M90 178l30-10"/>
            <polyline class="part" points="192,96 208,111 192,126 208,141 192,156 208,171 192,184"/>
            <path class="part coil" d="M285 98V182M300 98V182M315 98V182M285 98h30M285 182h30"/>
            <path class="part valve" d="M300 190v22M290 212l20 14v-14l-20 14z"/>
            <circle class="part" cx="425" cy="140" r="34"/><path class="part fan" d="M425 110V170M399 125l52 30M399 155l52-30"/>
            <path class="air" d="M16 140H544"/>
            <path class="lead" d="M105 76V90M425 76V106M524 76V110"/>
            <text x="105" y="50">Outside air</text><text class="v" x="105" y="68">94 °F</text>
            <text x="425" y="50">Fan speed</text><text class="v" data-k="fan" x="425" y="68">0 %</text>
            <text x="524" y="50">Supply air</text><text class="v" data-k="sat" x="524" y="68">68.0 °F</text>
            <text class="v" data-k="vlv" x="300" y="246">0 %</text><text x="300" y="260">Cooling valve</text>
          </svg></div>
      </div></div></div>`),
    async enter(el, k, ctx) {
      const st = [...el.querySelectorAll(".t-st")], rows = [...el.querySelectorAll(".t-row")], issue = el.querySelector(".t-issue"), ahu = el.querySelector(".ahu");
      const val = (n) => el.querySelector(`[data-k="${n}"]`), pct = (v) => `${Math.round(v)} %`, deg = (v) => `${v.toFixed(1)} °F`;
      const flow = (n) => st.forEach((s, i) => { const [c, note] = FLOW[n][i]; s.className = `t-st ${c}`; s.lastElementChild.textContent = note; s.querySelector(".d").innerHTML = c === "done" ? I.check : i + 1; });
      const row = (i, state) => { rows[i].className = `t-row ${state}`; rows[i].querySelector(".i").innerHTML = { run: I.spin, pass: I.check, fail: I.fail }[state] || I.circle;
        rows[i].querySelector("small").textContent = RESULT[state]?.[i] ?? TESTS[i][1]; };
      const fixed = (on) => { issue.querySelector(".badge").className = `badge ${on ? "good" : "warn"}`; issue.querySelector(".badge").textContent = on ? "Fixed" : "Issue 14";
        issue.querySelector(".m").textContent = on ? "The actuator was wired in reverse. Re-test passed." : "Raised from the failed step · assigned to mechanical"; };
      const sat = val("sat");
      flow(Math.max(0, k - 1)); if (k === 1) flow(1);
      ahu.classList.toggle("run", k >= 1); ahu.classList.toggle("bad", k === 2);
      [0, 1, 2].forEach((i) => row(i, k >= 2 && i < 2 ? "pass" : ""));
      issue.classList.toggle("show", k === 3); fixed(false);
      val("fan").textContent = pct(k ? 72 : 0); val("vlv").textContent = pct(k ? 100 : 0); sat.textContent = deg(k >= 2 ? 61.4 : 68); sat.setAttribute("class", `v${k === 2 ? " bad" : ""}`);
      if (k === 1) {
        row(0, "run"); count(val("fan"), 0, 72, 2600, pct, ctx); count(val("vlv"), 0, 100, 3000, pct, ctx); count(sat, 68, 61.4, 3200, deg, ctx);
        if (!(await ctx.sleep(1100))) return; row(0, "pass"); row(1, "run");
        if (!(await ctx.sleep(1500))) return; row(1, "pass"); row(2, "run");
      } else if (k === 2) {
        row(2, "run");
        if (!(await ctx.sleep(900))) return; row(2, "fail");
        if (!(await ctx.sleep(700))) return; issue.classList.add("show"); flow(2);
      } else if (k === 3) {
        row(2, "fail");
        if (!(await ctx.sleep(900))) return; fixed(true); row(2, "run"); val("vlv").textContent = pct(64);
        if (!(await count(sat, 61.4, 55.2, 1900, deg, ctx))) return; sat.setAttribute("class", "v good"); row(2, "pass");
        if (!(await ctx.sleep(500))) return; flow(3);
      }
    },
  };

  const FEATURES = [voice, plans, seq, testing];

  /* ── the engine: one stage, four scenes, a step timer ── */
  function create({ stage, autoplay = true }) {
    const scenes = FEATURES.map((f) => { const el = $(`<div class="scene" data-f="${f.id}"></div>`); el.append(f.build()); stage.append(el); return el; });
    const st = { f: 0, s: 0, playing: autoplay && !reduced, ended: false, seen: new Set() };
    const subs = [], ticks = [];
    let elapsed = 0, token = 0, last = performance.now(), started = false;
    const emit = () => subs.forEach((fn) => fn(st));
    function apply() {
      scenes.forEach((el, i) => el.classList.toggle("on", i === st.f));
      const el = scenes[st.f];
      for (let k = 0; k < 6; k++) { el.classList.toggle("s" + k, k <= st.s); el.classList.toggle("at-" + k, k === st.s); }
      const my = ++token, ctx = { alive: () => token === my, sleep: (ms) => new Promise((r) => setTimeout(() => r(token === my), reduced ? 0 : ms)) };
      FEATURES[st.f].enter?.(el, st.s, ctx);
      elapsed = 0; started = true; ticks.forEach((fn) => fn(0, st)); emit();
    }
    const api = {
      state: st, features: FEATURES,
      on(fn) { subs.push(fn); return api; },
      tick(fn) { ticks.push(fn); return api; },
      go(f, s = 0) { st.f = f; st.s = s; st.ended = false; apply(); },
      next() {
        const n = FEATURES[st.f].steps.length;
        if (st.s + 1 < n) api.go(st.f, st.s + 1);
        else { st.seen.add(st.f); if (st.f + 1 < FEATURES.length) api.go(st.f + 1, 0); else { st.playing = false; st.ended = true; emit(); } }
      },
      prev() { if (st.s > 0) api.go(st.f, st.s - 1); else if (st.f > 0) api.go(st.f - 1, FEATURES[st.f - 1].steps.length - 1); },
      nextFeature() { st.seen.add(st.f); if (st.f + 1 < FEATURES.length) api.go(st.f + 1, 0); else { st.playing = false; st.ended = true; emit(); } },
      toggle(on) { st.playing = on ?? !st.playing; if (st.playing && st.ended) return api.go(0, 0); emit(); },
      start() { if (!started) apply(); },
      stop() { token++; st.playing = false; },
    };
    (function loop(now) {
      const dt = Math.min(100, now - last); last = now;
      if (started && st.playing && !document.hidden) {
        elapsed += dt;
        const ms = FEATURES[st.f].steps[st.s].ms;
        ticks.forEach((fn) => fn(Math.min(1, elapsed / ms), st));
        if (elapsed >= ms) api.next();
      }
      requestAnimationFrame(loop);
    })(last);
    return api;
  }

  /* chips and steps: the same parts in every layout, so their states stay the same */
  function chips(box, tour) {
    box.innerHTML = FEATURES.map((f, i) => `<button class="wn-chip" role="tab" data-f="${i}">${f.icon}<span>${f.chip}</span><i></i></button>`).join("");
    const els = [...box.children];
    box.setAttribute("role", "tablist");
    box.addEventListener("click", (e) => { const b = e.target.closest("[data-f]"); if (b) tour.go(+b.dataset.f, 0); });
    tour.on((st) => els.forEach((b, i) => { b.classList.toggle("on", i === st.f); b.classList.toggle("done", st.seen.has(i) && i !== st.f); b.setAttribute("aria-selected", i === st.f); }));
    tour.tick((p, st) => els[st.f].style.setProperty("--p", (st.s + p) / FEATURES[st.f].steps.length));
  }
  function steps(box, tour) {
    let f = -1, els = [];
    box.addEventListener("click", (e) => { const b = e.target.closest("[data-s]"); if (b) tour.go(tour.state.f, +b.dataset.s); });
    tour.on((st) => {
      if (st.f !== f) { f = st.f; box.innerHTML = FEATURES[f].steps.map((s, i) => `<button class="wn-step" data-s="${i}"><small>${i + 1}</small><span>${s.label}</span><i></i></button>`).join(""); els = [...box.children]; }
      els.forEach((b, i) => { b.classList.toggle("on", i === st.s); b.classList.toggle("done", i < st.s); });
    });
    tour.tick((p, st) => els[st.s]?.style.setProperty("--p", p));
  }

  /* ── waves on a canvas: four slow ribbons in the assistant's colours. mode "fill" (soft, blurred by CSS) or "line" ── */
  function ribbons(canvas, { mode = "fill", level = 0.6, height = 0.5 } = {}) {
    const g = canvas.getContext("2d"), css = getComputedStyle(document.documentElement);
    const rgb = (name) => { const h = css.getPropertyValue(name).trim().replace("#", ""); return [0, 2, 4].map((i) => parseInt(h.slice(i, i + 2), 16)).join(","); };
    const cols = ["--accent", "--ai-violet", "--ai-pink", "--ai-amber"].map(rgb), k = parseFloat(css.getPropertyValue("--wave")) || 0.5;
    let w = 0, h = 0, cur = level, want = level, t = 0, last = performance.now();
    const size = () => { const d = Math.min(2, devicePixelRatio || 1); w = canvas.clientWidth; h = innerHeight * height; canvas.style.height = h + "px"; canvas.width = w * d; canvas.height = h * d; g.setTransform(d, 0, 0, d, 0, 0); };
    size(); addEventListener("resize", size);
    function draw(now) {
      t += Math.min(50, now - last) / 1000; last = now; cur += (want - cur) * 0.04;
      g.clearRect(0, 0, w, h);
      cols.forEach((c, i) => {
        const base = h * (0.5 + i * 0.09), amp = h * 0.2 * cur, f = (1.1 + i * 0.37) * Math.PI / w, sp = 0.22 + i * 0.07;
        g.beginPath();
        for (let x = 0; x <= w + 12; x += 12) {
          const y = base - Math.sin(x * f + t * sp + i * 1.9) * amp - Math.sin(x * f * 2.3 - t * sp * 1.4 + i) * amp * 0.38;
          x ? g.lineTo(x, y) : g.moveTo(x, y);
        }
        if (mode === "line") { g.strokeStyle = `rgba(${c},${0.3 + cur * 0.4})`; g.lineWidth = 1.2; g.stroke(); return; }
        g.lineTo(w, h); g.lineTo(0, h); g.closePath();
        const grad = g.createLinearGradient(0, base - amp, 0, h);
        grad.addColorStop(0, `rgba(${c},${k * 0.95})`); grad.addColorStop(1, `rgba(${c},0)`);
        g.fillStyle = grad; g.fill();
      });
      if (!reduced) requestAnimationFrame(draw);
    }
    requestAnimationFrame(draw);
    return { set(v) { want = v; } };
  }

  /* ── the page around a prototype: theme, the app behind, the switcher, closing ── */
  function boot(id) {
    const q = new URLSearchParams(location.search), theme = q.get("theme") === "light" ? "light" : "dark";
    document.documentElement.dataset.theme = theme;
    const r = (d) => `<div>${ic(d)}</div>`;
    document.body.prepend($(`<div class="app" aria-hidden="true">
      <div class="top"><span class="menu">${ic('<path d="M4 7h16M4 12h16M4 17h16"/>')}</span>${I.mark}<span class="wm">Graph <i>Builder</i></span><span class="sp"></span>${ic('<circle cx="11" cy="11" r="6"/><path d="m20 20-4.5-4.5"/>')}${ic('<circle cx="12" cy="12" r="9"/><path d="M12 8v5M12 16.5v.5"/>')}</div>
      <div class="rail">${r('<path d="M4 11 12 4l8 7v9H4z"/>')}<div class="on">${ic('<path d="M4 20V8l8-4 8 4v12M4 20h16M9 20v-6h6v6"/>')}</div>${r('<rect x="4" y="4" width="16" height="16"/><path d="M4 10h16M10 4v16"/>')}${r('<circle cx="6" cy="12" r="2.5"/><circle cx="18" cy="6" r="2.5"/><circle cx="18" cy="18" r="2.5"/><path d="M8 11l8-4M8 13l8 4"/>')}${r('<path d="M6 3h8l4 4v14H6z"/>')}</div>
      <div class="page"><div class="proj"><b>Alpha</b><span>Model</span><span class="seg">Digital twin</span><span>Equipment</span><span>Graph</span><span>Review</span><span class="sp"></span><span>Graph 92 %</span></div>
        <div class="view">${iso({ S: 30, H: 40 })}<div class="strip"><span>Alpha</span><span>All floors</span><span>Realistic</span></div><div class="side"><span class="caps">Selection</span><i style="width:70%"></i><i></i><i style="width:85%"></i><i style="width:40%"></i></div></div></div>
    </div>`));
    const sw = (t) => { const u = new URL(location.href); u.searchParams.set("theme", t); return u.search; };
    document.body.append($(`<div class="proto" title="Prototype switcher">${["a", "b", "c"].map((p) => `<a href="${p}.html${location.search}" class="${p === id ? "on" : ""}">${p.toUpperCase()}</a>`).join("")}<u></u>
      <a href="${sw(theme === "light" ? "dark" : "light")}">${theme === "light" ? "Dark" : "Light"}</a><u></u><button onclick="location.reload()">Replay</button></div>`));
    return { theme };
  }
  function close(root, tour, text = "You can replay the tour from Help › What’s new.") {
    tour.stop(); speechSynthesis?.cancel?.();
    root.classList.add("out");
    setTimeout(() => { root.hidden = true; root.style.display = "none"; }, 420);
    const t = $(`<div class="toast"><span>${text}</span><button class="btn sm">Replay</button></div>`);
    t.querySelector("button").onclick = () => location.reload();
    document.body.append(t); setTimeout(() => t.remove(), 9000);
  }
  function keys(root, tour, onClose) {
    addEventListener("keydown", (e) => {
      if (root.hidden) return;
      if (e.key === "Escape") onClose();
      else if (e.key === "ArrowRight") tour.next();
      else if (e.key === "ArrowLeft") tour.prev();
      else if (e.key === " " && e.target === document.body) { e.preventDefault(); tour.toggle(); }
    });
  }

  window.WN = { FEATURES, I, $, iso, create, chips, steps, ribbons, boot, close, keys, type, reduced };
})();
