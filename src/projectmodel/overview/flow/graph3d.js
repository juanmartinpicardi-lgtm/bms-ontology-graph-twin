/* A small layered 3D graph on a canvas, no libraries. Used by the Overview page The workflow (overview/workflow.py); first made for the v2 "The idea" prototypes.
   Layers run from the whole building down to single points, like the "organising principles over instance data"
   picture: an optional ontology layer sits on top. Drag to turn it.

   Graph3D(canvas, {ontology, ortho, rows, labels, layerNames, spin, pitch})
     .build(ms)        nodes appear layer by layer, top to bottom
     .showAll()
     .highlight(ids)   light these nodes and the links between them; [] clears
     .flash(id)        a ring that grows from one node (an update arrived)
     .layer(i)         light one layer's plane (-1 for none)
   The equipment, rooms and points are examples. */
(function () {
  const LAYERS = [
    { id: 'onto', name: 'Ontology', onto: true },
    { id: 'bld', name: 'Building' },
    { id: 'spc', name: 'Floors & spaces' },
    { id: 'eq', name: 'Equipment' },
    { id: 'seq', name: 'Sequences' },
    { id: 'pt', name: 'Points' },
  ];
  // id, label, layer, x, z, key (labelled when labels = 'key')
  const NODES = [
    ['c_bld', 'Building', 'onto', -0.8, -0.3],
    ['c_spc', 'Space', 'onto', -0.4, 0.45],
    ['c_ahu', 'AHU', 'onto', 0.0, -0.4],
    ['c_vav', 'VAV box', 'onto', 0.3, 0.45],
    ['c_seq', 'Sequence', 'onto', 0.6, -0.35],
    ['c_pt', 'Point', 'onto', 0.88, 0.3],
    ['bld', 'Lab building', 'bld', 0, 0, 1],
    ['f1', 'Floor 1', 'spc', -0.55, 0.45],
    ['f2', 'Floor 2', 'spc', 0.35, 0.5, 1],
    ['r101', 'Room 101', 'spc', -0.85, -0.15],
    ['r102', 'Room 102', 'spc', -0.45, -0.55],
    ['r204', 'Room 204', 'spc', 0.1, -0.45, 1],
    ['r205', 'Room 205', 'spc', 0.55, -0.5],
    ['l210', 'Lab 210', 'spc', 0.88, 0.05],
    ['ch1', 'Chiller-1', 'eq', -0.8, 0.5],
    ['ahu1', 'AHU-1', 'eq', -0.4, 0.05],
    ['ahu2', 'AHU-2', 'eq', 0.25, 0.4, 1],
    ['v103', 'VAV-1-03', 'eq', -0.75, -0.5],
    ['v214', 'VAV-2-14', 'eq', 0.05, -0.4, 1],
    ['v215', 'VAV-2-15', 'eq', 0.6, -0.35],
    ['s_eco', 'Economizer', 'seq', 0.3, 0.15, 1],
    ['s_sp', 'Static pressure reset', 'seq', -0.5, 0.4],
    ['s_occ', 'Occupied mode', 'seq', -0.7, -0.35],
    ['s_zone', 'Zone temperature', 'seq', 0.55, -0.45],
    ['p_oat', 'Outside air temp', 'pt', -0.05, 0.65, 1],
    ['p_mat', 'Mixed air temp', 'pt', 0.4, 0.7],
    ['p_oad', 'OA damper', 'pt', 0.72, 0.38, 1],
    ['p_sat', 'Supply air temp', 'pt', 0.78, -0.1, 1],
    ['p_sasp', 'SAT setpoint', 'pt', 0.35, -0.25],
    ['p_dsp', 'Duct static', 'pt', -0.45, 0.3],
    ['p_fan', 'Fan speed', 'pt', -0.85, 0.05],
    ['p_zt', 'Zone temp 204', 'pt', 0.0, -0.62],
    ['p_vd', 'VAV damper', 'pt', -0.4, -0.5],
  ];
  // from, to, link name, 'type' for a link up to the ontology
  const EDGES = [
    ['bld', 'f1', 'contains'], ['bld', 'f2', 'contains'],
    ['f1', 'r101', 'has'], ['f1', 'r102', 'has'], ['f2', 'r204', 'has'], ['f2', 'r205', 'has'], ['f2', 'l210', 'has'],
    ['ch1', 'ahu1', 'feeds'], ['ch1', 'ahu2', 'feeds'], ['ahu1', 'v103', 'feeds'], ['ahu2', 'v214', 'feeds'], ['ahu2', 'v215', 'feeds'],
    ['v103', 'r101', 'serves'], ['v214', 'r204', 'serves'], ['v215', 'r205', 'serves'], ['ahu2', 'l210', 'serves'],
    ['s_eco', 'ahu2', 'controls'], ['s_sp', 'ahu1', 'controls'], ['s_sp', 'ahu2', 'controls'], ['s_occ', 'ahu1', 'controls'], ['s_zone', 'v214', 'controls'],
    ['s_eco', 'p_oat', 'reads'], ['s_eco', 'p_mat', 'reads'], ['s_eco', 'p_oad', 'writes'], ['s_eco', 'p_sat', 'reads'], ['s_eco', 'p_sasp', 'reads'],
    ['s_sp', 'p_dsp', 'reads'], ['s_sp', 'p_fan', 'writes'], ['s_zone', 'p_zt', 'reads'], ['s_zone', 'p_vd', 'writes'],
    ['p_zt', 'r204', 'measures'],
    ['bld', 'c_bld', 'is a', 'type'], ['r204', 'c_spc', 'is a', 'type'], ['ahu2', 'c_ahu', 'is a', 'type'],
    ['v214', 'c_vav', 'is a', 'type'], ['s_eco', 'c_seq', 'is a', 'type'], ['p_sat', 'c_pt', 'is a', 'type'],
  ];

  function css(name) { return getComputedStyle(document.documentElement).getPropertyValue(name).trim(); }
  function rgba(hex, a) {
    const h = hex.replace('#', '');
    const n = parseInt(h.length === 3 ? h.split('').map(c => c + c).join('') : h, 16);
    return `rgba(${n >> 16 & 255},${n >> 8 & 255},${n & 255},${a})`;
  }

  function Graph3D(canvas, o) {
    o = Object.assign({ ontology: false, ortho: false, rows: null, labels: 'key', layerNames: true, spin: 0.1, pitch: 0.5, yaw: -0.5 }, o);
    const reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;
    const layers = LAYERS.filter(l => o.ontology || !l.onto);
    const L = Object.fromEntries(layers.map((l, i) => [l.id, i]));
    const nodes = NODES.filter(n => n[2] in L).map(n => ({ id: n[0], label: n[1], li: L[n[2]], onto: n[2] === 'onto', x: n[3], z: n[4], key: !!n[5], h: 0, ht: 0, t0: 0, fl: -1 }));
    const N = Object.fromEntries(nodes.map(n => [n.id, n]));
    const edges = EDGES.filter(e => N[e[0]] && N[e[1]]).map(e => ({ a: N[e[0]], b: N[e[1]], label: e[2], type: e[3] === 'type' }));
    const C = {
      text: css('--text'), text2: css('--text-2'), mute: css('--mute'), faint: css('--faint'), line: css('--line'),
      strong: css('--line-strong'), s3: css('--surface-3'), bg: css('--surface'), acc: css('--accent'), violet: css('--violet'),
    };
    const ctx = canvas.getContext('2d');
    let labelSet = null, W = 0, H = 0, dpr = 1, yaw = o.yaw, pitch = o.pitch, spin = reduce ? 0 : o.spin, last = 0, drag = null, lit = -1, anyHi = 0;
    const GAP = o.gap || 0.8, PW = 1.08, PD = 0.62;
    nodes.forEach(n => { n.z *= 0.72; });

    function size() {
      const r = canvas.getBoundingClientRect(); dpr = window.devicePixelRatio || 1;
      if (r.width !== W || r.height !== H) { W = r.width; H = r.height; canvas.width = W * dpr; canvas.height = H * dpr; }
    }
    function proj(x, li, z) {
      const cy = Math.cos(yaw), sy = Math.sin(yaw);
      const xr = x * cy - z * sy, zr = x * sy + z * cy;
      if (o.ortho) {
        const rows = o.rows();
        const sc = (W - 40) / 2 / Math.hypot(PW, PD);
        return { x: W / 2 + xr * sc, y: rows[li] - zr * Math.min(sc, o.depthMax || 1e9) * Math.sin(pitch), d: zr, s: 1 };
      }
      const n = layers.length, y = ((n - 1) / 2 - li) * GAP;
      const cp = Math.cos(pitch), sp = Math.sin(pitch);
      const yv = y * cp + zr * sp, depth = -y * sp + zr * cp;
      const ext = Math.hypot(PW, PD);
      const sc = Math.min((W - 56) / 2 / ext, (H - 36) / ((n - 1) * GAP * cp + 2 * ext * sp));
      const s = 7 / (7 + depth);
      return { x: W / 2 + xr * sc * s, y: H / 2 + 4 - yv * sc * s, d: depth, s };
    }

    function frame(now) {
      size();
      const dt = last ? Math.min(0.05, (now - last) / 1000) : 0; last = now;
      if (!drag) yaw += spin * dt;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0); ctx.clearRect(0, 0, W, H);
      anyHi = nodes.some(n => n.ht) ? 1 : 0;
      nodes.forEach(n => {
        n.h += (n.ht - n.h) * Math.min(1, dt * 8);
        n.a = n.t0 ? Math.max(0, Math.min(1, (now - n.t0) / 450)) : 1;
        n.p = proj(n.x, n.li, n.z);
      });

      // planes, bottom first
      for (let i = layers.length - 1; i >= 0; i--) {
        const c = [[-PW, -PD], [PW, -PD], [PW, PD], [-PW, PD]].map(([x, z]) => proj(x, i, z));
        const on = layers[i].onto, hot = i === lit;
        const shown = nodes.some(n => n.li === i && n.a > 0);
        ctx.globalAlpha = shown ? 1 : 0.35;
        ctx.beginPath(); c.forEach((p, k) => k ? ctx.lineTo(p.x, p.y) : ctx.moveTo(p.x, p.y)); ctx.closePath();
        ctx.fillStyle = on ? rgba(C.violet, hot ? 0.1 : 0.04) : rgba(hot ? C.acc : C.s3, hot ? 0.16 : 0.42);
        ctx.fill();
        ctx.setLineDash(on ? [4, 4] : []);
        ctx.strokeStyle = on ? rgba(C.violet, 0.6) : hot ? C.acc : rgba(C.strong, 0.9); ctx.lineWidth = 1; ctx.stroke();
        ctx.setLineDash([]);
        if (o.layerNames) {
          const p = c.reduce((m, q) => q.x < m.x ? q : m);
          ctx.font = '500 10px Roobert, system-ui, sans-serif'; ctx.textAlign = 'left';
          ctx.fillStyle = on ? C.violet : hot ? C.acc : C.faint;
          ctx.fillText(layers[i].name.toUpperCase(), Math.max(4, p.x - 2), p.y - 6);
        }
      }
      ctx.globalAlpha = 1;

      // links
      edges.forEach(e => {
        const a = Math.min(e.a.a, e.b.a); if (!a) return;
        const hi = e.a.h > 0.5 && e.b.h > 0.5;
        ctx.globalAlpha = a * (hi ? 1 : anyHi ? 0.22 : e.type ? 0.55 : 0.8);
        ctx.strokeStyle = hi ? C.acc : e.type ? C.violet : C.faint;
        ctx.lineWidth = hi ? 1.8 : 1; ctx.setLineDash(e.type ? [3, 3] : []);
        ctx.beginPath(); ctx.moveTo(e.a.p.x, e.a.p.y); ctx.lineTo(e.b.p.x, e.b.p.y); ctx.stroke(); ctx.setLineDash([]);
        if (hi && !e.type) {
          ctx.font = '10px Roobert, system-ui, sans-serif'; ctx.textAlign = 'center';
          const mx = (e.a.p.x + e.b.p.x) / 2, my = (e.a.p.y + e.b.p.y) / 2;
          ctx.lineWidth = 3; ctx.strokeStyle = C.bg; ctx.strokeText(e.label, mx, my - 3);
          ctx.fillStyle = C.mute; ctx.fillText(e.label, mx, my - 3);
        }
      });

      // nodes, far first
      const order = nodes.filter(n => n.a > 0).sort((p, q) => q.p.d - p.p.d);
      order.forEach(n => {
        const r = (n.key ? 5.5 : 4.5) * n.p.s * (0.6 + 0.4 * n.a);
        ctx.globalAlpha = n.a * (anyHi && n.h < 0.5 ? 0.4 : 1);
        if (n.fl > 0) {
          const k = (now - n.fl) / 1400;
          if (k < 1) { ctx.beginPath(); ctx.arc(n.p.x, n.p.y, r + 4 + k * 22, 0, 7); ctx.strokeStyle = rgba(C.acc, 1 - k); ctx.lineWidth = 1.5; ctx.stroke(); }
          else n.fl = -1;
        }
        if (n.h > 0.05) { ctx.beginPath(); ctx.arc(n.p.x, n.p.y, r + 4 * n.h, 0, 7); ctx.fillStyle = rgba(C.acc, 0.25 * n.h); ctx.fill(); }
        ctx.beginPath(); ctx.arc(n.p.x, n.p.y, r, 0, 7);
        if (n.onto) { ctx.setLineDash([2, 2]); ctx.strokeStyle = C.violet; ctx.fillStyle = C.bg; ctx.fill(); ctx.stroke(); ctx.setLineDash([]); }
        else { ctx.fillStyle = n.h > 0.5 ? C.acc : C.s3; ctx.strokeStyle = n.h > 0.5 ? C.acc : C.text2; ctx.lineWidth = 1.2; ctx.fill(); ctx.stroke(); }
      });
      // labels last, so links never cross them
      order.forEach(n => {
        const show = labelSet ? labelSet.has(n.id) || n.onto : o.labels === 'all' || n.h > 0.5 || n.onto || (o.labels === 'key' && n.key && !anyHi);
        if (!show) return;
        ctx.globalAlpha = n.a;
        ctx.font = (n.h > 0.5 ? '500 ' : '') + '11px Roobert, system-ui, sans-serif'; ctx.textAlign = 'left';
        const tx = n.p.x + 8, ty = n.p.y + 4;
        ctx.lineWidth = 3; ctx.strokeStyle = C.bg; ctx.strokeText(n.label, tx, ty);
        ctx.fillStyle = n.onto ? C.violet : n.h > 0.5 ? C.acc : C.text2; ctx.fillText(n.label, tx, ty);
      });
      ctx.globalAlpha = 1;
      requestAnimationFrame(frame);
    }

    canvas.style.cursor = 'grab'; canvas.style.touchAction = 'none';
    canvas.addEventListener('pointerdown', e => { drag = { x: e.clientX, y: e.clientY }; canvas.setPointerCapture(e.pointerId); canvas.style.cursor = 'grabbing'; });
    canvas.addEventListener('pointermove', e => {
      if (!drag) return;
      yaw += (e.clientX - drag.x) * 0.01;
      if (!o.ortho) pitch = Math.max(0.15, Math.min(1.1, pitch + (e.clientY - drag.y) * 0.006));
      drag = { x: e.clientX, y: e.clientY };
    });
    const up = () => { drag = null; canvas.style.cursor = 'grab'; };
    canvas.addEventListener('pointerup', up); canvas.addEventListener('pointercancel', up);
    requestAnimationFrame(frame);

    return {
      nodes, layers,
      build(ms) {
        if (reduce) { nodes.forEach(n => n.t0 = 0); return; }
        const now = performance.now(), list = nodes.slice().sort((a, b) => a.li - b.li), step = ms / list.length;
        list.forEach((n, i) => n.t0 = now + i * step);
      },
      buildLayer(i, ms) { // only one layer appears now; earlier layers stay, later ones wait
        const now = performance.now(), list = nodes.filter(n => n.li === i);
        list.forEach((n, k) => n.t0 = now + k * (ms / list.length));
      },
      hideAll() { nodes.forEach(n => n.t0 = 1e12); },
      showAll() { nodes.forEach(n => n.t0 = 0); },
      highlight(ids) { const s = new Set(ids || []); nodes.forEach(n => n.ht = s.has(n.id) ? 1 : 0); },
      flash(id) { if (N[id]) N[id].fl = performance.now(); },
      layer(i) { lit = i; },
      labels(ids) { labelSet = ids ? new Set(ids) : null; }, // only these nodes get a label; null goes back to the default
    };
  }
  window.Graph3D = Graph3D;
})();
