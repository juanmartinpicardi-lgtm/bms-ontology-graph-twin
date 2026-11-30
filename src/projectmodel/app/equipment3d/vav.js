// Parametric VAV terminal: build(payload, viewer) -> {group, parts, paths, update, applyTheme, ...}, like AHU.build.
// Part names match knowledge_model/templates/anchors.yaml. Topology from payload.variant:
//   round inlet (flow cross, butterfly damper) -> box [series fan] [reheat coil] -> discharge duct -> diffuser;
//   zone thermostat on a wall stub. Dual duct: two inlets (cold deck = inlet_duct, hot deck = inlet_duct_2), each
//   with its own flow cross and damper, keyed "flow_cross@hot" etc. (the payload tags DD points with their deck).
const VAV = (() => {
  const { V, MAT, C, box, duct, joint, flow } = Parts;
  const ROOM = new THREE.MeshStandardMaterial({ color: 0xc9ccd1, metalness: 0, roughness: 0.85 });
  const INNER = new THREE.MeshStandardMaterial({ color: 0xa4a8ae, metalness: 0.35, roughness: 0.55, side: THREE.BackSide });

  // Round duct along x, cut away on the front-top quarter (towards the hero camera) so the damper and flow cross
  // inside show. Around the axis, angle 0 is +z and negative angles go up.
  function roundDuct(x0, x1, y, r) {
    const g = new THREE.Group(), len = x1 - x0, mid = -0.5, cut = 1.15;
    for (const [rr, mat] of [[r, MAT.duct], [r - 0.025, INNER]]) {
      const m = Parts.mesh(new THREE.CylinderGeometry(rr, rr, len, 48, 1, true, mid + cut, Math.PI * 2 - 2 * cut), mat);
      m.rotation.z = -Math.PI / 2;
      m.position.set((x0 + x1) / 2, y, 0);
      g.add(m);
    }
    for (const s of [-1, 1]) {  // bright strips on the cut edges show the wall
      const a = mid + s * cut, yy = y - r * Math.sin(a), zz = r * Math.cos(a);
      g.add(box(V(x0, yy - 0.014, zz - 0.014), V(x1, yy + 0.014, zz + 0.014), MAT.seam));
    }
    g.add(Parts.wedge(x0, x1, y, 0, r, cut, MAT.duct, mid));  // closed in the normal view
    for (const x of [x0, x1]) {
      const ring = Parts.mesh(new THREE.TorusGeometry(r + 0.012, 0.022, 8, 48), MAT.flange);
      ring.rotation.y = Math.PI / 2;
      ring.position.set(x, y, 0);
      g.add(ring);
    }
    return g;
  }

  // Butterfly damper on a vertical shaft, actuator on top of the duct. open 0 = closed, 1 = fully open.
  function butterfly(r, open = 0.5) {
    const g = new THREE.Group(), leaf = new THREE.Group();
    const disk = Parts.mesh(new THREE.CylinderGeometry(r - 0.03, r - 0.03, 0.016, 40), C.blade);
    disk.rotation.z = Math.PI / 2;  // disk normal along x: closed
    leaf.add(disk);
    leaf.rotation.y = open * Math.PI / 2;
    g.add(leaf);
    const shaft = Parts.mesh(new THREE.CylinderGeometry(0.014, 0.014, r + 0.1, 10), MAT.trim);  // bearing at the bottom, out the top
    shaft.position.y = 0.05;
    g.add(shaft);
    g.add(box(V(-0.05, r - 0.01, -0.06), V(0.05, r + 0.07, 0.06), MAT.frame));       // mounting bracket on the duct
    g.add(box(V(-0.11, r + 0.06, -0.09), V(0.11, r + 0.24, 0.09), C.actuator, 0.025));
    g.userData.setOpen = o => { leaf.rotation.y = o * Math.PI / 2; };
    return g;
  }

  // Flow cross: two perforated tubes across the duct section with a hub, impulse tubes out the top.
  function flowCross(r) {
    // brass sensing tubes across the section, a ring of them round the wall (averaging), drilled holes facing the air
    const g = new THREE.Group(), m = C.brass;
    g.add(Parts.mesh(new THREE.CylinderGeometry(0.024, 0.024, 2 * r - 0.04, 12), m));
    g.add(Parts.mesh(new THREE.CylinderGeometry(0.024, 0.024, 2 * r - 0.04, 12), m).rotateX(Math.PI / 2));
    g.add(Parts.mesh(new THREE.TorusGeometry(r - 0.04, 0.012, 8, 40), m).rotateY(Math.PI / 2));
    g.add(Parts.mesh(new THREE.SphereGeometry(0.045, 14, 10), m));
    const HOLE = new THREE.MeshBasicMaterial({ color: 0x1a1a1a });
    for (const k of [-0.6, -0.3, 0.3, 0.6]) for (const rot of [0, 1]) {
      const h = Parts.mesh(new THREE.CircleGeometry(0.009, 10), HOLE);
      h.rotation.y = -Math.PI / 2; h.position.set(-0.025, rot ? 0 : k * r, rot ? k * r : 0);
      g.add(h);
    }
    g.userData.functional = true;  // stays solid in X-ray: it is what the airflow point measures
    const blue = new THREE.MeshStandardMaterial({ color: 0x2f80d8, roughness: 0.6 });
    for (const dx of [-0.04, 0.04]) g.add(Parts.mesh(new THREE.CylinderGeometry(0.008, 0.008, 0.3, 8), blue).translateX(dx).translateY(r + 0.1));
    return g;
  }

  // Box casing from x0 to x1. Its front is a cover (Parts.frontPanel): closed in the normal view, ghosted in X-ray,
  // hidden by the cut-away toggle. `doors`: [x0, x1] spans with an access door; `seams`: x of panel joints.
  // `open`: leave the end walls off (an intake or discharge face that is all grille or louvers).
  function casing(x0, x1, ya, yb, d, { doors, seams = [], open = false, frontTo = x1 } = {}) {  // frontTo: the front panel stops there
    const g = new THREE.Group(), t = 0.05, zf = d / 2, zb = -d / 2;
    for (const [a, b] of [
      [V(x0, ya, zb), V(x1, ya + t, zf)], [V(x0, yb - t, zb), V(x1, yb, zf)], [V(x0, ya, zb), V(x1, yb, zb + t)],
      ...(open ? [] : [[V(x0, ya, zb), V(x0 + t, yb, zf)], [V(x1 - t, ya, zb), V(x1, yb, zf)]]),
    ]) g.add(box(a, b, MAT.skin, 0.015));
    for (const [a, b] of [
      [V(x0 + t, ya + t, zb + t), V(x1 - t, yb - t, zb + t + 0.02)], [V(x0 + t, ya + t, zb + t), V(x1 - t, ya + t + 0.02, zf - 0.01)],
      [V(x0 + t, yb - t - 0.02, zb + t), V(x1 - t, yb - t, zf - 0.01)],
    ]) { const m = box(a, b, MAT.liner); m.castShadow = false; g.add(m); }
    const e = 0.01;
    for (const [a, b] of [
      [V(x0 - e, yb - t - e, zf - 0.03), V(x1 + e, yb + e, zf + e)], [V(x0 - e, ya - e, zf - 0.03), V(x1 + e, ya + t + e, zf + e)],
      [V(x0 - e, ya, zf - 0.03), V(x0 + t + e, yb, zf + e)], [V(x1 - t - e, ya, zf - 0.03), V(x1 + e, yb, zf + e)],
    ]) g.add(box(a, b, MAT.trim, 0.008));
    g.children.forEach(m => { if (m.position.y > yb - t) m.castShadow = false; });  // keep the inside lit
    const front = Parts.frontPanel(x0, frontTo, ya, yb, zf + 0.012, { t: t + 0.01, seams,
                                   doors: doors ?? (x1 - x0 < 2.2 ? [[x0 + (x1 - x0) * 0.15, x1 - (x1 - x0) * 0.15]] : []) });
    g.add(front);
    return { group: g, front };
  }

  function build(data, viewer) {
    const v = data.variant || {};
    const group = new THREE.Group(), parts = {}, paths = {}, flows = [], water = [];
    let fan = null;
    const add = (name, obj) => { obj.name = name; parts[name] = obj; group.add(obj); return obj; };
    const label = (text, p, cls) => { const l = viewer.label(text, cls); l.position.copy(p); group.add(l); return l; };
    const stream = (key, pts, opts) => { const f = flow(pts, viewer.theme().air[key], opts); f.key = key; flows.push(f); group.add(f.mesh); return f; };
    const navLabel = (text, rel, p) => { const l = label(text, p, rel ? "stream nav" : "stream"); if (rel) l.element.dataset.eq = rel.id; return l; };

    const yc = 2.3, D = 1.3;
    const dd = !!v.dual_duct, r = dd ? 0.3 : 0.36, BH = dd ? 1.6 : 1.1;
    const fanLen = v.fan_powered ? 1.0 : 0, BL = 1.5 + fanLen + (v.reheat ? 0.45 : 0);
    const ya = yc - BH / 2, yb = yc + BH / 2;
    const hwCoil = !!(v.reheat && !v.electric), KS = 0.34;  // a hot-water reheat coil's own section after the box
    const ahu = (data.relations?.fed_by || []).find(r => r.template === "ahu");
    const plant = (data.relations?.fed_by || []).find(r => r.template !== "ahu");

    // --- inlets: flow cross, then damper, then the box -------------------------------------------------
    // round branch duct (spiral seams) up to a short inlet collar on the box; the flow cross and the damper sit in
    // the collar, the damper's actuator on the side by the controller
    const x0 = -1.8, xCol = -0.6, xFlow = -0.47, xDmp = -0.2, xt = x0 - 0.42;  // xt: the supply main the branch leaves
    const decks = dd ? [["cold", yc + 0.42, "inlet_duct", "supply"], ["hot", yc - 0.42, "inlet_duct_2", "return"]]
                     : [[null, yc, "inlet_duct", "supply"]];
    for (const [deck, y, name, air] of decks) {
      const rd = roundDuct(x0, 0, y, r);
      for (let x = x0 + 0.35; x < xCol - 0.1; x += 0.42) {
        const sm = Parts.mesh(new THREE.TorusGeometry(r + 0.004, 0.007, 6, 48), MAT.seam);
        sm.rotation.y = Math.PI / 2; sm.position.set(x, y, 0); rd.add(sm);
      }
      const bead = Parts.mesh(new THREE.TorusGeometry(r + 0.02, 0.028, 8, 48), MAT.flange);  // collar joint
      bead.rotation.y = Math.PI / 2; bead.position.set(xCol, y, 0); rd.add(bead);
      add(name, rd);
      // the AHU's rectangular supply main across the end, the round branch leaving its side through a spin-in fitting
      const tr = duct(V(xt, y, -1.7), V(xt, y, 1.5), 0.8, 2 * r + (dd ? 0.1 : 0.22));
      tr.name = `${name}_main`;
      Parts.fabric(tr);
      group.add(tr);
      const spin = Parts.mesh(new THREE.CylinderGeometry(r + 0.05, r + 0.05, 0.06, 40), MAT.flange);
      spin.rotation.z = Math.PI / 2; spin.position.set(x0 + 0.01, y, 0); rd.add(spin);
      const key = n => deck ? `${n}@${deck}` : n;
      const fc = flowCross(r);
      fc.position.set(xFlow, y, 0);
      add(key("flow_cross"), fc);
      const dm = butterfly(r, 0.55);
      dm.rotation.x = Math.PI / 2;  // shaft across, actuator on the near side
      dm.position.set(xDmp, y, 0);
      add(key("damper"), dm);
      stream(air, [V(xt, y, 0), V(0.3, y, 0)], { size: dd ? 0.55 : 0.65, spacing: 0.36, groups: 2, gap: 0.12 }).tag = deck || "primary";
      const what = deck ? `${deck === "cold" ? "Cold" : "Hot"} deck` : "Primary air";
      navLabel(ahu ? `${what} · from ${ahu.label}` : what, ahu, V(xt, y + r + 0.35, -0.9));
    }
    // aliases so un-decked anchors (and ghosts) resolve on a dual-duct box
    if (dd) for (const n of ["flow_cross", "damper"]) parts[n] = parts[`${n}@cold`];

    // --- box -------------------------------------------------------------------------------------------
    // electric reheat sits in its own flanged duct heater after the box; a hot-water coil stays inside the box
    const ductHeater = !!(v.reheat && v.electric), BLb = ductHeater ? BL - 0.5 : BL;
    const cs = casing(0, BLb, ya, yb, D);
    add("box", cs.group);
    const ctl = new THREE.Group();
    ctl.add(box(V(-0.22, -0.09, -0.16), V(0.22, 0.09, 0.16), new THREE.MeshStandardMaterial({ color: 0xd3d6da, roughness: 0.5 }), 0.025));
    ctl.add(box(V(-0.14, 0.089, -0.06), V(0.14, 0.095, 0.08), C.screen));
    ctl.rotation.x = Math.PI / 2;  // on the side of the box by the inlet, display facing out
    ctl.position.set(0.32, yc + (dd ? 0.0 : 0.18), D / 2 + 0.11);
    add("controller", ctl);
    // pressure tubing from the flow cross to the controller's transducer, wiring to the damper actuator
    const tubeMat = new THREE.MeshStandardMaterial({ color: 0x2f80d8, roughness: 0.6 }), wire = new THREE.MeshStandardMaterial({ color: 0x2b2d31, roughness: 0.6 });
    const y0d = decks[0][1];
    for (const dx of [-0.04, 0.04]) group.add(Parts.mesh(new THREE.TubeGeometry(new THREE.CatmullRomCurve3([
      V(xFlow + dx, y0d + r + 0.25, 0), V(xFlow + dx, y0d + r + 0.32, 0.1), V(-0.3, y0d + r + 0.2, 0.45), V(0.15 + dx, ctl.position.y + 0.1, D / 2 + 0.11)]), 30, 0.007, 6), tubeMat));
    group.add(Parts.mesh(new THREE.TubeGeometry(new THREE.CatmullRomCurve3([
      V(xDmp, y0d + 0.05, r + 0.25), V(xDmp + 0.12, y0d + 0.1, r + 0.36), V(0.1, ctl.position.y + 0.05, D / 2 + 0.12)]), 24, 0.008, 6), wire));
    // hung from the deck above: threaded rods down from a strut channel to angle clips on the box
    const deck = box(V(-2.6, yb + 0.95, -1.4), V(BL + 2.4, yb + 1.06, 1.2), new THREE.MeshStandardMaterial({ color: 0x9a9da2, roughness: 0.9 }));
    deck.castShadow = false;
    deck.userData.keep = true;
    Parts.fabric(deck);
    group.add(deck);
    // trapeze hangers: a strut channel under the box at each end, threaded rods either side up to the deck
    for (const x of [0.25, BLb - 0.25]) {
      group.add(box(V(x - 0.04, ya - 0.08, -D / 2 - 0.14), V(x + 0.04, ya, D / 2 + 0.14), MAT.frame));
      for (const z of [-D / 2 - 0.08, D / 2 + 0.08]) {
        group.add(Parts.mesh(new THREE.CylinderGeometry(0.011, 0.011, yb + 0.95 - (ya - 0.1), 8), MAT.trim).translateX(x).translateY((yb + 0.95 + ya - 0.1) / 2).translateZ(z));
        group.add(box(V(x - 0.025, ya - 0.12, z - 0.025), V(x + 0.025, ya - 0.08, z + 0.025), MAT.trim));  // nut and washer
      }
    }
    let xIn = 0.15;
    if (v.fan_powered) {
      const fx = 0.2 + fanLen / 2;
      const f = Parts.fan({ r: 0.28, width: 0.4, housing: [0.8, 0.8, 0.7] });
      f.group.rotation.x = -Math.PI / 2;  // its inlet up, under the plenum inlet it draws the room air through
      f.group.position.set(fx, yc - 0.05, 0);
      fan = f;
      add("fan", f.group);
      // plenum inlet on the roof over the fan: a raised collar with a filter and a bar grille; induced room air is
      // drawn down into it from the ceiling plenum
      const gr = new THREE.Group(), FILT = new THREE.MeshStandardMaterial({ color: 0xd8cfae, roughness: 0.95 });
      for (const [a, b] of [[V(-0.4, 0, -0.42), V(0.4, 0.14, -0.38)], [V(-0.4, 0, 0.38), V(0.4, 0.14, 0.42)],
                            [V(-0.4, 0, -0.42), V(-0.36, 0.14, 0.42)], [V(0.36, 0, -0.42), V(0.4, 0.14, 0.42)]]) gr.add(box(a, b, MAT.skin, 0.008));
      gr.add(box(V(-0.36, 0.02, -0.38), V(0.36, 0.08, 0.38), FILT));
      for (let i = 0; i < 12; i++) gr.add(box(V(-0.35 + i * 0.062, 0.08, -0.37), V(-0.33 + i * 0.062, 0.1, 0.37), MAT.seam));  // pleats
      for (let i = 0; i < 9; i++) gr.add(box(V(-0.36, 0.115, -0.36 + i * 0.09), V(0.36, 0.135, -0.34 + i * 0.09), MAT.trim));  // grille bars
      gr.position.set(fx, yb, 0);
      add("plenum_inlet", gr);
      label("Plenum inlet", V(fx - 0.2, yb + 0.5, 0.5));
      stream("return", [V(fx, yb + 0.85, 0), V(fx, yb + 0.1, 0)], { size: 0.5, spacing: 0.25, groups: 2, gap: 0.11 }).tag = "induced";
      xIn = 0.2 + fanLen;
    }
    let heatGlow = null;
    if (v.reheat && v.electric) {
      // electric reheat (RVAV): open-coil elements in a frame across the box, an SCR panel on top; they glow with
      // the heat %. No water.
      heatGlow = new THREE.MeshStandardMaterial({ color: 0x5a2a1e, emissive: 0xff5a1f, emissiveIntensity: 0, metalness: 0.4, roughness: 0.5 });
      // the duct heater housing: a short casing with bolted flanges at both ends, its access door on the front
      const xh0 = BLb + 0.04, xh = (xh0 + BL) / 2, hs = casing(xh0, BL, ya + 0.1, yb - 0.1, D - 0.2, { doors: [] });
      add("heater_box", hs.group);
      for (const x of [xh0, BL - 0.02]) {
        const fl = new THREE.Group();
        Parts.frameAround(fl, 0.03, BH - 0.13, D - 0.13, 0.07);
        fl.position.set(x + 0.01, yc, 0);
        group.add(fl);
      }
      const el = new THREE.Group(), h = BH - 0.45, d = D - 0.5;
      Parts.frameAround(el, 0.08, h, d, 0.04);
      for (let i = 0; i < 3; i++) for (let j = 0; j < 7; j++) {
        const sp = Parts.mesh(new THREE.TorusGeometry(0.035, 0.008, 6, 16), heatGlow);
        sp.rotation.y = Math.PI / 2;
        sp.scale.set(1, 1, 3.5);
        sp.position.set(0, -h / 2 + 0.1 + i * (h - 0.2) / 2, -d / 2 + 0.08 + j * (d - 0.16) / 6);
        el.add(sp);
      }
      for (let i = 0; i < 3; i++) el.add(box(V(-0.01, -h / 2 + 0.1 + i * (h - 0.2) / 2 - 0.006, -d / 2), V(0.01, -h / 2 + 0.1 + i * (h - 0.2) / 2 + 0.006, d / 2), MAT.trim));
      el.position.set(xh, yc, 0);
      add("reheat_coil", el);
      // the heater's control panel on its side: a hinged door (seam, latch), the door-interlocked disconnect handle,
      // a status lamp; the SCR's heat sink fins under it
      const scr = new THREE.Group(), PNL = new THREE.MeshStandardMaterial({ color: 0x6f767e, metalness: 0.35, roughness: 0.5 });
      scr.add(box(V(-0.26, -0.24, -0.09), V(0.26, 0.24, 0.09), PNL, 0.015));
      scr.add(box(V(-0.235, -0.215, 0.09), V(0.235, 0.215, 0.096), new THREE.MeshStandardMaterial({ color: 0x7c838b, metalness: 0.35, roughness: 0.5 })));  // door
      scr.add(box(V(0.18, -0.03, 0.096), V(0.205, 0.05, 0.12), MAT.frame));  // latch
      scr.add(box(V(-0.17, -0.12, 0.096), V(-0.05, 0.0, 0.11), MAT.frame));  // disconnect handle base
      scr.add(box(V(-0.125, -0.14, 0.11), V(-0.095, 0.02, 0.135), new THREE.MeshStandardMaterial({ color: 0xc23a2e, roughness: 0.5 })));
      scr.add(box(V(-0.2, 0.1, 0.096), V(0.05, 0.17, 0.1), new THREE.MeshBasicMaterial({ color: 0xf2c230 })));  // warning label
      for (let i = 0; i < 5; i++) scr.add(box(V(-0.2 + i * 0.09, -0.3, -0.07), V(-0.18 + i * 0.09, -0.24, 0.07), MAT.frame));  // SCR fins
      const l = Plant.lamp(0.022);
      l.position.set(0.12, 0.13, 0.1);
      scr.add(l);
      scr.userData.lamp = l;
      scr.position.set(xh, yc - 0.02, (D - 0.2) / 2 + 0.1);
      add("reheat_coil.scr", scr);
      // power feed: a conduit from above into the top of the heater's panel (the disconnect is on its door)
      group.add(Parts.pipeRun([V(xh + 0.12, yb + 0.95, (D - 0.2) / 2 + 0.1), V(xh + 0.12, yc + 0.22, (D - 0.2) / 2 + 0.1)], "conduit", 0.02, { color: 0x8a8f96, flanges: false }));
      label("Power feed → disconnect", V(xh + 0.35, yb + 0.7, (D - 0.2) / 2 + 0.2), "note");
      // airflow proving switch: a pressure switch on the heater housing, its sensing tube through the top into the
      // airstream; the heater runs only with air proven. No source point: the source note marks it assumed
      const aps = new THREE.Group();
      aps.add(box(V(-0.06, 0, -0.05), V(0.06, 0.1, 0.05), new THREE.MeshStandardMaterial({ color: 0x2f5d8a, roughness: 0.5 }), 0.01));
      aps.add(Parts.mesh(new THREE.CylinderGeometry(0.008, 0.008, 0.3, 8), C.copper).translateY(-0.12));
      aps.position.set(xh0 + 0.12, yb - 0.1, 0.1);
      aps.userData.functional = true;
      add("heater_box.airflow_switch", aps);
      label("Airflow switch", V(xh0 + 0.05, yb + 0.15, 0.3), "note");
      label("Electric duct heater", V(xh, yb + 0.35, 0.6));
    } else if (v.reheat) {
      // a flanged hot-water coil section between the box outlet and the discharge duct; the coil's headers and
      // U-bends stand outside its near side, where the piping connects
      const sw = 0.9 + 0.12, sh = 0.55 + 0.12, x1 = BL + KS;
      const sec = casing(BL, x1, yc - sh / 2, yc + sh / 2, sw, { doors: [] });
      add("coil_section", sec.group);
      for (const x of [BL + 0.01, x1 - 0.01]) {
        const fl = new THREE.Group();
        Parts.frameAround(fl, 0.03, sh + 0.06, sw + 0.06, 0.05);
        fl.position.set(x, yc, 0);
        group.add(fl);
      }
      const k = Parts.coil(0.55 - 0.04, 0.9 - 0.06 + 0.12, { medium: "hot_water", thick: 0.18, pitch: 0.035 });
      const kp = V(BL + KS / 2, yc, 0);
      k.position.copy(kp);
      add("reheat_coil", k);
      label("Reheat coil", V(BL + KS / 2, yc + sh / 2 + 0.25, sw / 2));
      const st = k.userData.stubs.supply.clone().add(kp);
      const vl = Parts.valve(0.5, k.userData.medium);
      vl.rotation.y = Math.PI / 2;
      vl.position.copy(st).add(V(0, 0, -0.2));
      add("reheat_coil.valve", vl);
      // plant connection: hot water pipes down under the box and out towards the viewer, particles while open
      // branches down under the box and out to the hot water mains, which run across in front of the unit
      const zOut = 1.7, ends = { supply: st, return: k.userData.stubs.return.clone().add(kp) };
      for (const [side, e] of Object.entries(ends)) {
        const ret = side === "return", y = ya - 0.35 - (ret ? 0.16 : 0), col = ret ? Parts.RETURN.hot_water : undefined;
        const run = [e.clone(), V(e.x, y, e.z), V(e.x, y, zOut)];
        group.add(Parts.pipeRun(ret ? run : run.slice().reverse(), "hot_water", 0.035, { color: col }));  // arrows with the flow
        label(ret ? "HWR ← coil" : "HWS → coil", V(e.x + (ret ? 0.18 : -0.18), y + 0.12, zOut - 0.6), "note");
        const iv = Parts.isoValve(0.035);  // isolation valve near the branch
        iv.rotation.y = Math.PI / 2; iv.position.set(e.x, y, zOut - 0.35);
        group.add(iv);
        const main = Parts.pipeRun([V(e.x - 1.6, y, zOut + 0.08), V(e.x + 1.4, y, zOut + 0.08)], "hot_water", 0.055, { color: col, markers: false });
        Parts.fabric(main);
        group.add(main);
        const tee = Parts.mesh(new THREE.SphereGeometry(0.065, 14, 10), MAT.flange);
        tee.position.set(e.x, y, zOut + 0.08); group.add(tee);
        const pr = Parts.particles(ret ? run : run.slice().reverse(), col ?? Parts.MEDIUM.hot_water, { size: 0.02, spacing: 0.1 });
        group.add(pr.mesh);
        water.push(pr);
      }
      navLabel(plant ? `HW mains · ${plant.label}` : "HW mains", plant, V(st.x - 1.2, ya - 0.2, zOut + 0.1));
    }
    stream("supply", [V(xIn, yc, 0.42), V(BL - (v.reheat ? 0.5 : 0.1), yc, 0.42)], { size: 0.55, spacing: 0.32, groups: 2, gap: 0.11 });

    // --- discharge duct, diffuser, zone -----------------------------------------------------------------
    const dw = 0.9, dh = 0.55, xs = BL + (hwCoil ? KS : 0), dEnd = xs + 1.7, xd = dEnd + 0.3;
    const dis = new THREE.Group();
    add("discharge_duct", dis);
    dis.add(duct(V(xs, yc, 0), V(dEnd, yc, 0), dw, dh));
    dis.add(joint(V(xd, yc, 0), 0.6, dh, dw));
    dis.add(duct(V(xd, yc - dh / 2, 0), V(xd, yc - 0.85, 0), 0.46, 0.46));  // neck down to a 600 mm diffuser
    const dif = new THREE.Group();
    dif.add(box(V(-0.29, -0.03, -0.29), V(0.29, 0.03, 0.29), MAT.trim, 0.01));
    for (const s of [0.23, 0.16, 0.09]) dif.add(box(V(-s, -0.05, -s), V(s, -0.03, s), MAT.frame).translateY(-0.002 * s));
    dif.position.set(xd, yc - 0.88, 0);
    dis.add(dif);
    paths.discharge_duct = { pts: [V(xs, yc, 0), V(dEnd, yc, 0)], off: [dh / 2], size: [dh, dw] };
    stream("supply", [V(xs + 0.15, yc, dw / 2 + 0.02), V(dEnd - 0.1, yc, dw / 2 + 0.02)], { size: 0.6, spacing: 0.36, groups: 2, gap: 0.12 });
    stream("supply", [V(xd, yc - 1.0, 0.65), V(xd, yc - 1.9, 0.65)], { size: 0.6, spacing: 0.3, groups: 2, gap: 0.12 });
    label("Supply Air", V(xs + 1.1, yc + 0.75, dw / 2));

    // suspended ceiling the diffuser sits in: a faint tile plane on a T-bar grid
    const yCeil = yc - 0.86, ceil = new THREE.Group();
    const gx0 = xd - 2.1, gx1 = xd + 2.7, gz = 1.5;  // T-bars every 600 mm, the diffuser centred in a tile
    const tile = box(V(gx0, yCeil - 0.01, -gz), V(gx1, yCeil, gz), new THREE.MeshStandardMaterial({ color: 0xd9dbde, roughness: 0.9, transparent: true, opacity: 0.28, depthWrite: false }));
    tile.castShadow = false;
    tile.receiveShadow = false;
    ceil.add(tile);
    for (let x = gx0; x <= gx1 + 0.01; x += 0.6) ceil.add(box(V(x - 0.012, yCeil - 0.02, -gz), V(x + 0.012, yCeil + 0.005, gz), MAT.trim));
    for (let z = -gz; z <= gz + 0.01; z += 0.6) ceil.add(box(V(gx0, yCeil - 0.02, z - 0.012), V(gx1, yCeil + 0.005, z + 0.012), MAT.trim));
    ceil.userData.keep = true;
    Parts.fabric(ceil);
    group.add(ceil);
    const wx0 = xd + 0.75, wx1 = wx0 + 1.6, zw = -0.66;  // stops just under the ceiling grid, between T-bars
    const wall = box(V(wx0, 0, zw - 0.08), V(wx1, yCeil - 0.03, zw), ROOM, 0.01);
    wall.castShadow = true;
    group.add(wall);
    const ts = new THREE.Group();
    ts.add(box(V(-0.15, -0.19, 0), V(0.15, 0.19, 0.06), C.sensor, 0.03));
    ts.add(box(V(-0.1, 0.02, 0.059), V(0.1, 0.13, 0.064), C.screen));
    ts.position.set((wx0 + wx1) / 2, 0.95, zw);
    add("zone_sensor", ts);
    label("Zone", V((wx0 + wx1) / 2, 1.3, zw + 0.1));

    // --- sensors on duct runs (discharge temperature) ------------------------------------------------------
    function anchor(part, a) {
      const path = paths[part];
      if (!path || a == null) {
        const o = parts[part];
        return o ? { p: o.getWorldPosition(V(0, 0, 0)), n: V(0, 1, 0) } : null;
      }
      const [p0, p1] = path.pts, c = p0.clone().lerp(p1, a), n = V(0, 1, 0);
      return { p: c.clone().addScaledVector(n, path.off[0]), n, center: c, path, seg: 0 };
    }
    for (const slot of data.slots || []) {
      const a = slot.anchor;
      if (!paths[a.part] || a.at == null || !(slot.points.length || slot.required)) continue;
      const pts = slot.points.map(id => data.points[id]).filter(Boolean);
      const cls = (pts.length ? pts.map(p => p.cls) : slot.classes).find(c => c && c.endsWith("_Sensor")) || "";
      const kind = cls.includes("Humidity") ? "humidity" : cls.includes("Pressure") ? "pressure" : "temperature";
      const sg = Parts.sensor(kind, { ghost: !pts.length });
      sg.position.copy(anchor(a.part, a.at).p);
      sg.name = `sensor:${slot.role}`;
      group.add(sg);
    }

    // --- ghosts: required parts with no point in the source --------------------------------------------------
    const ghosts = new Set((data.slots || []).filter(s => s.required && !s.points.length).map(s => s.anchor.part));
    for (const name of Object.keys(parts)) {
      if (!ghosts.has(name.split("@")[0])) continue;
      parts[name].traverse(o => { if (o.isMesh) { o.material = C.ghost; o.castShadow = false; } });
    }

    group.updateMatrixWorld(true);
    // Where a pin's dot sits: on the sensor head for a duct anchor, else on the front of the part (its deck's,
    // for a dual-duct damper or flow cross).
    function pinPoint(part, a) {
      // world coordinates: path anchors are in the unit's own frame (the plant view moves the unit into place)
      group.updateWorldMatrix(true, false);
      if (paths[part] && a != null) return group.localToWorld(anchor(part, a).p.add(V(0, 0.36, 0)));
      const o = parts[a && parts[`${part}@${a}`] ? `${part}@${a}` : part];
      if (!o) return null;
      const b = new THREE.Box3().setFromObject(o), c = b.getCenter(V(0, 0, 0));
      return V(c.x, c.y, b.max.z);
    }

    group.traverse(o => { if (o.isMesh && !o.isInstancedMesh && o.material !== MAT.glass && o.material !== C.ghost) o.castShadow = o.castShadow ?? true; });
    const bounds = new THREE.Box3().setFromObject(group);
    bounds.expandByPoint(V(x0 - 1.4, 0, 0)).expandByPoint(V(x0 - 0.3, yb + 0.9, 0));

    return {
      group, parts, paths, bounds, anchor, pinPoint, ghosts: [...ghosts],
      update: (t, dt) => {
        flows.forEach(f => f.update(t, dt));
        water.forEach(w => w.update(t, dt));
        if (fan) fan.wheel.rotation.z -= dt * 7 * (fan.speed || 0);
      },
      // Move with the simulated state: damper(s), reheat valve and water, terminal fan, air streams by damper %.
      setState: s => {
        const st = s.vav;
        if (!st) return;
        const open = (name, pct) => parts[name]?.userData.setOpen?.(pct / 100);
        if (dd) { open("damper@cold", st.deck.cold.damper); open("damper@hot", st.deck.hot.damper); }
        else open("damper", st.damper);
        parts["reheat_coil.valve"]?.userData.setCommand?.(st.reheat / 100);
        if (heatGlow) { heatGlow.emissiveIntensity = 2.4 * st.reheat / 100; parts["reheat_coil.scr"].userData.lamp.userData.set(st.reheat > 0); }
        for (const w of water) w.setSpeed(0.5 * st.reheat / 100);
        if (fan) { fan.speed = st.run ? 1 : 0; fan.setStatus(st.run ? "on" : "off"); }
        const pct = { primary: st.damper, cold: st.deck.cold.damper, hot: st.deck.hot.damper, induced: st.run && fan ? 60 : 0 };
        const out = dd ? (st.deck.cold.damper + st.deck.hot.damper) / 2 : st.damper;
        for (const f of flows) {
          const r = 1.4 * (pct[f.tag] ?? out) / 100;
          f.setSpeed(r);
          f.setActive(r > 0.01);
        }
      },
      applyTheme: P => flows.forEach(f => f.setColor(P.air[f.key])),
      setFrontWall: on => { cs.front.visible = on; },
    };
  }

  return { build, casing };
})();
