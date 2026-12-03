// Point labels: one pin per anchor (a dot on the part, a leader line and a card). Several points at one anchor stack
// in one card. Detail follows distance: names only when zoomed out, value when at overview, class and confidence
// when close or hovered. Cards are pushed apart in screen space so they never overlap.
const Labels = (() => {
  const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  // A value chip, refreshed in place by the page (`.pval[data-v]`); `v` is {text, state} from sim.js.
  const chip = (id, v) => `<span class="pval sim ${v?.state ? "st-" + v.state : ""}" data-v="${esc(id)}" ` +
    `title="Simulated value; unit inferred from the class">${esc(v?.text ?? "—")}</span>`;

  // Pins are children of the part they sit on, so they follow it when the view explodes and when the plant view
  // moves a unit into place. `heroDistance` sets the detail levels (the plant view passes the unit's own size).
  // board: an array shared by several pin sets on one page (the plant view): the caller empties it before each
  // frame's layouts, so the sets keep clear of each other's cards.
  // A busy anchor (a chiller's compressor carries a dozen points) shows its first rows and "+N more" until it is
  // close, hovered or selected, so the cards leave the machine visible at the overview.
  const FOLD = 3;
  if (!document.getElementById("pm-fold-css")) {
    const st = document.createElement("style");
    st.id = "pm-fold-css";
    st.textContent = '.pin:not([data-mode="near"]) .pextra { display: none; } .pin[data-mode="near"] .pmore { display: none; }'
      + " .pmore { opacity: 0.7; font-size: 0.92em; justify-content: center; }";
    document.head.appendChild(st);
  }
  // Where the machine is on screen: a coarse grid of cells its meshes cover (boxes projected; building fabric, glass,
  // particles and anything bigger than half the screen left out). Cards prefer spots off the machine, so it stays
  // visible and they read as callouts round it. Shared by every pin set on a page; redrawn at most every 250 ms.
  const OCC = new WeakMap(), CELL = 24;
  function occupancy(viewer, W, H) {
    const now = performance.now();
    let o = OCC.get(viewer);
    if (o && now - o.t < 250 && o.W === W && o.H === H) return o;
    const cols = Math.ceil(W / CELL), rows = Math.ceil(H / CELL), g = new Uint8Array(cols * rows);
    const cam = viewer.camera, bb = new THREE.Box3(), q = new THREE.Vector3();
    const walk = obj => {
      if (!obj.visible || obj.userData.noExplode || obj.isCSS2DObject) return;
      if (obj.isMesh && !obj.isInstancedMesh && !obj.material?.transparent && obj.geometry) {
        if (!obj.geometry.boundingBox) obj.geometry.computeBoundingBox();
        bb.copy(obj.geometry.boundingBox).applyMatrix4(obj.matrixWorld);
        let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity, behind = false;
        for (let i = 0; i < 8; i++) {
          q.set(i & 1 ? bb.max.x : bb.min.x, i & 2 ? bb.max.y : bb.min.y, i & 4 ? bb.max.z : bb.min.z).project(cam);
          if (q.z > 1) { behind = true; break; }
          const x = (q.x + 1) / 2 * W, y = (1 - q.y) / 2 * H;
          x0 = Math.min(x0, x); x1 = Math.max(x1, x); y0 = Math.min(y0, y); y1 = Math.max(y1, y);
        }
        if (!behind && (x1 - x0) * (y1 - y0) < W * H * 0.25) {
          const c0 = Math.max(0, Math.floor(x0 / CELL)), c1 = Math.min(cols - 1, Math.floor(x1 / CELL));
          const r0 = Math.max(0, Math.floor(y0 / CELL)), r1 = Math.min(rows - 1, Math.floor(y1 / CELL));
          for (let r = r0; r <= r1; r++) for (let c = c0; c <= c1; c++) g[r * cols + c] = 1;
        }
      }
      for (const ch of obj.children) walk(ch);
    };
    walk(viewer.root);
    o = { t: now, W, H, cols, rows, g };
    OCC.set(viewer, o);
    return o;
  }
  // Share (0-1) of a screen rectangle that lies over the machine.
  function overMachine(o, x, y, w, h) {
    const c0 = Math.max(0, Math.floor(x / CELL)), c1 = Math.min(o.cols - 1, Math.floor((x + w) / CELL));
    const r0 = Math.max(0, Math.floor(y / CELL)), r1 = Math.min(o.rows - 1, Math.floor((y + h) / CELL));
    let n = 0, on = 0;
    for (let r = r0; r <= r1; r++) for (let c = c0; c <= c1; c++) { n++; on += o.g[r * o.cols + c]; }
    return n ? on / n : 0;
  }

  // Pixels of a leader (pin -> card corner) that run over the machine, past the first few round its own pin: a
  // long leader drawn across the unit reads as pointing at whatever it crosses.
  function leaderOver(o, [x0, y0, x1, y1]) {
    const len = Math.hypot(x1 - x0, y1 - y0), n = Math.floor(len / (CELL / 2));
    let on = 0;
    for (let i = 1; i < n; i++) {
      const t = i / n;
      if (t * len < 16) continue;
      const c = Math.floor((x0 + (x1 - x0) * t) / CELL), r = Math.floor((y0 + (y1 - y0) * t) / CELL);
      if (c >= 0 && r >= 0 && c < o.cols && r < o.rows) on += o.g[r * o.cols + c];
    }
    return on * CELL / 2;
  }

  function create(viewer, model, data, { onSelect, value = () => null, heroDistance = null, dotFar = 2.4, board = null } = {}) {
    const pins = [], byPoint = new Map();
    // Group placed points by their (possibly sub-equipment-shifted) anchor.
    const groups = new Map();
    for (const [id, p] of Object.entries(data.points)) {
      if (!p.part) continue;
      const key = `${p.part}@${p.at ?? ""}`;
      if (!groups.has(key)) groups.set(key, { part: p.part, at: p.at, ids: [] });
      groups.get(key).ids.push(id);
    }
    // Required slots with nothing in them: not drawn as cards (every card in the drawing is a source point); the page
    // lists them in its source note ("expected, not in the source"), see sourceNote.
    const missing = (data.slots || []).filter(s => s.required && !s.points.length).map(s => s.role);
    for (const [key, g] of groups) {
      const pos = model.pinPoint(g.part, g.at);
      if (!pos) continue;
      g.ids.sort((a, b) => data.points[a].label.localeCompare(data.points[b].label));
      const el = document.createElement("div");
      el.className = "pin";
      el.innerHTML = `<span class="dot"></span><svg class="leader"><line x1="0" y1="0" x2="0" y2="0"/></svg><div class="pcard"></div>`;
      const card = el.querySelector(".pcard"), line = el.querySelector("line");
      card.innerHTML = g.ids.map((id, i) => {
            const p = data.points[id];
            return `<div class="prow${i >= FOLD ? " pextra" : ""}" data-id="${esc(id)}"><span class="sdot s-${esc(p.status)}" title="${esc(p.status)}"></span>` +
                   `<span class="pname">${esc(p.label)}</span>${chip(id, value(id))}` +
                   `<span class="pcls">${esc(p.cls)} · ${(p.confidence ?? 0).toFixed(2)}</span></div>`;
          }).join("") + (g.ids.length > FOLD ? `<div class="prow pmore">+${g.ids.length - FOLD} more</div>` : "");
      const obj = new CSS2DObject(el);
      const host = model.parts[g.part] || model.parts[g.part.split(".")[0]] || model.group;
      host.updateMatrixWorld(true);
      obj.position.copy(host.worldToLocal(pos.clone()));
      host.add(obj);
      const pin = { key, el, card, line, obj, pos, ids: g.ids, ghost: false, w: 0, h: 0, mode: "", part: g.part,
                    world: () => obj.getWorldPosition(new THREE.Vector3()) };
      pins.push(pin);
      for (const id of g.ids) byPoint.set(id, pin);
      card.addEventListener("mouseenter", () => { pin.hover = true; });
      card.addEventListener("mouseleave", () => { pin.hover = false; });
      card.addEventListener("click", e => {
        const row = e.target.closest(".prow");
        if (row?.dataset.id) onSelect?.(row.dataset.id);
      });
    }

    // One "no point in source" chip under the filter bank when the export has no point for any filter (Alpha).
    const fixed = [];  // chips that stay put; cards avoid them
    const filters = ["pre_filter", "bag_filter"].filter(f => model.parts[f]);
    if (filters.length && !Object.values(data.points).some(p => filters.includes(p.part))) {
      const el = document.createElement("div");
      el.className = "nopoint";
      el.textContent = "filters · no point in source";
      const o = new CSS2DObject(el), c = new THREE.Vector3();
      for (const f of filters) c.add(model.pinPoint(f, null));
      c.divideScalar(filters.length);
      model.group.updateWorldMatrix(true, false);
      o.position.copy(model.group.worldToLocal(c)).setY(0.05);  // on the floor, under the casing (pinPoint is world)
      model.group.add(o);
      fixed.push({ el, obj: o, pos: o.position });
    }

    const v3 = new THREE.Vector3(), wp = new THREE.Vector3();
    let selected = null, frame = 0, shown = true;
    function layout() {
      if (frame++ % 2) return;  // every other frame is plenty
      const cam = viewer.camera, W = innerWidth, H = innerHeight, hero = heroDistance || model.heroDistance || 25;
      const placed = board || [];
      for (const f of fixed) {
        v3.copy(f.obj.getWorldPosition(wp)).project(cam);
        const w = f.el.offsetWidth, h = f.el.offsetHeight, x = (v3.x + 1) / 2 * W - w / 2, y = (1 - v3.y) / 2 * H - h / 2;
        if (v3.z <= 1) placed.push({ x, y, w, h });
      }
      // screen chrome (details panel, component dock) and the model's own labels (air streams, links) are taken
      for (const el of [...["panel", "dock", "tools", "header", "modes", "strip", "legend", "help"].map(id => document.getElementById(id)),
                        ...viewer.labelLayer.querySelectorAll('.stream:not([data-crowd="1"]), .note:not([data-crowd="1"]), .tag, .morechip')]) {
        const r = el?.getBoundingClientRect();
        if (r?.width) placed.push({ x: r.left, y: r.top, w: r.width, h: r.height });
      }
      const vis = [];
      for (const p of pins) {
        p.obj.getWorldPosition(wp);
        const cut = viewer.clipped?.(wp) || false;
        p.obj.visible = shown && !cut && (!onlySet || p.ids.some(i => onlySet.has(i)));
        if (!p.obj.visible) continue;
        v3.copy(wp).project(cam);
        if (v3.z > 1) continue;  // behind the camera (CSS2DRenderer hides it)
        const d = cam.position.distanceTo(wp);
        const mode = p.hover || selected === p || p.flagged || d < hero * 0.45 ? "near"
          : d > hero * dotFar ? "dot" : d > hero * 1.35 ? "far" : "mid";
        if (mode !== p.mode) { p.el.dataset.mode = p.mode = mode; p.w = 0; }
        if (mode === "dot") continue;  // a dot only: no card to place
        if (!p.w) { p.w = p.card.offsetWidth; p.h = p.card.offsetHeight; }
        vis.push({ p, sx: (v3.x + 1) / 2 * W, sy: (1 - v3.y) / 2 * H });
      }
      // the selected, flagged and hovered cards get their place first; then top to bottom
      const rank = p => (p === selected || p.flagged || p.hover ? 0 : 1);
      vis.sort((a, b) => rank(a.p) - rank(b.p) || a.sy - b.sy || a.sx - b.sx);
      const free = (x, y, w, h) => x > 4 && y > 60 && x + w < W - 4 && y + h < H - 4 &&
        !placed.some(r => x < r.x + r.w + 6 && x + w + 6 > r.x && y < r.y + r.h + 4 && y + h + 4 > r.y);
      const occ = occupancy(viewer, W, H);
      // leaders drawn so far: a new leader that crosses one reads as pointing at the wrong part, so it costs
      const leaders = [];
      const ccw = (ax, ay, bx, by, cx, cy) => (cy - ay) * (bx - ax) > (by - ay) * (cx - ax);
      const crosses = (a, b) => ccw(a[0], a[1], b[0], b[1], b[2], b[3]) !== ccw(a[2], a[3], b[0], b[1], b[2], b[3]) &&
                                ccw(a[0], a[1], a[2], a[3], b[0], b[1]) !== ccw(a[0], a[1], a[2], a[3], b[2], b[3]);
      const leaderOf = (sx, sy, dx, dy, w, h) => [sx, sy, sx + (dx < 0 ? dx + w : dx), sy + (dy < 0 ? dy + h : dy)];
      for (const { p, sx, sy } of vis) {
        const { w, h } = p, cands = [];
        for (const k of [0, 1, 2, 3, 4, 5, 6]) {
          const up = 22 + k * (h + 8), down = 18 + k * (h + 8);
          for (const side of [0, 1, 2]) {  // beside the pin, then further out to the side
            const out = 14 + side * 70;
            cands.push([out, -up - h], [-w - out, -up - h], [out, down], [-w - out, down]);
          }
        }
        // the free spot that covers the least of the machine; a longer leader costs a little
        let spot = null, best = Infinity;
        for (const [dx, dy] of cands) {
          if (!free(sx + dx, sy + dy, w, h)) continue;
          const seg = leaderOf(sx, sy, dx, dy, w, h);
          const cost = overMachine(occ, sx + dx, sy + dy, w, h) + Math.hypot(dx + w / 2, dy + h / 2) / 2500
            + leaderOver(occ, seg) / 500 + 0.6 * leaders.filter(l => crosses(l, seg)).length;
          if (cost < best) { best = cost; spot = [dx, dy]; }
          if (cost < 0.02) break;  // off the machine and close: good enough
        }
        // no free spot: the card folds to its dot (hover or zoom in to read it) rather than cover another card
        const crowded = !spot && rank(p) === 1;
        p.el.classList.toggle("crowded", crowded);
        if (crowded) continue;
        const [dx, dy] = spot || cands[0];
        placed.push({ x: sx + dx, y: sy + dy, w, h });
        leaders.push(leaderOf(sx, sy, dx, dy, w, h));
        p.card.style.transform = `translate(${dx}px, ${dy}px)`;
        // leader to the nearest corner of the card
        const lx = dx < 0 ? dx + w : dx, ly = dy < 0 ? dy + h : dy;
        p.line.setAttribute("x2", lx); p.line.setAttribute("y2", ly);
      }
    }

    function select(id) {
      const pin = byPoint.get(id);
      for (const p of pins) p.el.classList.toggle("selected", p === pin);
      for (const r of document.querySelectorAll(".prow.sel")) r.classList.remove("sel");
      pin?.card.querySelector(`[data-id="${CSS.escape(id)}"]`)?.classList.add("sel");
      selected = pin || null;
      return pin;
    }
    function setVisible(on) { shown = !!on; for (const p of pins) p.obj.visible = shown; }
    // Only these points' pins show (a part opened on its own); null shows every pin again.
    let onlySet = null;
    function only(ids) { onlySet = ids ? new Set(ids) : null; for (const p of pins) p.w = 0; }
    // Flag pins (a highlight command): their cards open fully whatever the distance.
    function flag(ids) {
      const set = new Set(ids || []);
      for (const p of pins) { p.flagged = p.ids.some(i => set.has(i)); p.el.classList.toggle("flagged", p.flagged); }
    }

    // values changed: cards may change width, so measure again on the next layout
    const remeasure = () => { for (const p of pins) p.w = 0; };
    return { pins, layout, select, setVisible, only, flag, remeasure, missing, pinOf: id => byPoint.get(id), visible: () => shown };
  }

  // Parts that are the unit's body or its connections, not components a point could evidence (the same list as
  // scoring/engineering.py CONTEXT_PARTS).
  const CONTEXT_PARTS = new Set(["casing", "building_ref", "supply_duct", "return_duct", "discharge_duct", "inlet_duct",
                                 "exhaust_duct", "duct", "curb", "roof", "zone", "ceiling", "wall", "base", "skid", "pipes",
                                 "piping"]);
  const isContext = name => {
    const h = String(name).split(".")[0];
    return CONTEXT_PARTS.has(h) || /_(duct|pipe|header|main)$/.test(h) || h.startsWith("unit:");
  };
  // The drawn components with no source point on them: drawn as typical of the type, so marked assumed.
  function assumedParts(parts, points) {
    const on = new Set();
    for (const p of Object.values(points)) if (p.part) { on.add(p.part); on.add(p.part.split(".")[0]); }
    return Object.keys(parts).filter(n => !isContext(n) && !on.has(n)
                                          && !Object.values(points).some(p => p.part && p.part.startsWith(n + ".")));
  }
  const nice = n => n.replace(/[._]/g, " ").replace(/\b(ra|oa|vfd|chw|hw|cw)\b/g, m => m.toUpperCase());
  // The page's source note: what is drawn without a source point (assumed) and what the template expects but the
  // source lacks. `rows`: [{who, assumed: [part names], missing: [roles]}]; `keys`: the data-assumed list (checked by
  // scripts/engineering_check.py).
  function sourceNote(el, rows, keys) {
    const parts = [];
    for (const r of rows) {
      const who = r.who ? `${esc(r.who)}: ` : "";
      if (r.assumed.length) parts.push(`${who}<b>assumed</b> (typical, no source point) ${r.assumed.map(n => esc(nice(n))).join(", ")}`);
      if (r.missing.length) parts.push(`${who}<b>expected, not in the source</b> ${r.missing.map(n => esc(nice(n))).join(", ")}`);
    }
    el.innerHTML = parts.length ? "Source · " + parts.join(" · ") : "Source · every drawn component carries a source point";
    el.dataset.assumed = JSON.stringify(keys);
  }

  return { create, esc, chip, assumedParts, sourceNote, isContext };
})();
