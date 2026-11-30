// Parametric AHU: build(payload, viewer) -> {group, parts: {name: Object3D}, paths, update, applyTheme, ...}.
// Part names match knowledge_model/templates/anchors.yaml. Topology from payload.variant:
//   OA inlet -> mixing box <- return duct (over the top, return fan inline) -> relief outlet;
//   filters -> coils -> supply fan -> supply duct -> riser -> branch manifold -> downstream VAVs.
const AHU = (() => {
  const { V, MAT, box, duct, joint, flow } = Parts;

  // Sensor model from the point class: the first *_Sensor class among a slot's points (or its first class).
  function sensorKind(classes) {
    const c = classes.find(c => c && c.endsWith("_Sensor"));
    if (!c) return null;
    for (const [k, word] of [["humidity", "Humidity"], ["pressure", "Pressure"], ["flow", "Flow"], ["temperature", "Temperature"]])
      if (c.includes(word)) return k;
    return null;  // frequency, power, speed: read on the VFD, no sensor head
  }

  function build(data, viewer) {
    const v = data.variant || {};
    const group = new THREE.Group(), parts = {}, paths = {}, flows = [], labels = [], ports = {};
    const add = (name, obj) => { obj.name = name; parts[name] = obj; group.add(obj); return obj; };
    const marker = (name, p) => { const o = new THREE.Object3D(); o.position.copy(p); return add(name, o); };
    const label = (text, p, cls) => { const l = viewer.label(text, cls); l.position.copy(p); group.add(l); labels.push(l); return l; };
    const stream = (key, pts, opts) => { const f = flow(pts, viewer.theme().air[key], opts); f.key = key; flows.push(f); group.add(f.mesh); return f; };

    // --- casing ----------------------------------------------------------------------------------
    const y0 = 0.3, H = 2.6, D = 2.4, t = 0.08, zf = D / 2, zb = -D / 2;
    const sections = [
      ["mixing_box", v.mixing_box ? 2.3 : 1.0],
      ["pre_filter", 0.75],
      ["bag_filter", 1.5],
      ["cooling_coil", 1.0],
      ...(v.heating_coil ? [["heating_coil", 0.8]] : []),
      ["supply_fan", 2.6],
      ["discharge", 0.9],
    ];
    const at = {};
    let L = 0;
    for (const [name, w] of sections) { at[name] = [L, L + w]; L += w; }
    const casing = new THREE.Group();
    add("casing", casing);
    const top = y0 + H;
    // plinth
    casing.add(box(V(0.12, 0, zb + 0.12), V(L - 0.12, y0, zf - 0.12), MAT.frame, 0.02));
    // skin (outer walls), front wall removed
    for (const [a, b] of [
      [V(0, y0, zb), V(L, y0 + t, zf)],          // floor
      [V(0, top - t, zb), V(L, top, zf)],        // roof
      [V(0, y0, zb), V(L, top, zb + t)],         // back
      [V(0, y0, zb), V(t, top, zf)],             // left end
      [V(L - t, y0, zb), V(L, top, zf)],         // right end
    ]) casing.add(box(a, b, MAT.skin, 0.02));
    // Cut-away illustration: the roof and its liner don't shadow the inside, so the components stay lit.
    casing.children.forEach(m => { if (m.position.y > top - t) m.castShadow = false; });
    // liner: the inside faces, lighter than the skin
    const li = 0.02;
    for (const [a, b] of [
      [V(t, y0 + t, zb + t), V(L - t, top - t, zb + t + li)],
      [V(t, y0 + t, zb + t), V(L - t, y0 + t + li, zf - 0.01)],
      [V(t, top - t - li, zb + t), V(L - t, top - t, zf - 0.01)],
      [V(t, y0 + t, zb + t), V(t + li, top - t, zf - 0.01)],
      [V(L - t - li, y0 + t, zb + t), V(L - t, top - t, zf - 0.01)],
    ]) { const m = box(a, b, MAT.liner); m.castShadow = false; casing.add(m); }
    // bright trims on the cut edges show the wall thickness
    const e = 0.012;
    for (const [a, b] of [
      [V(-e, top - t - e, zf - 0.03), V(L + e, top + e, zf + e)],
      [V(-e, y0 - e, zf - 0.03), V(L + e, y0 + t + e, zf + e)],
      [V(-e, y0, zf - 0.03), V(t + e, top, zf + e)],
      [V(L - t - e, y0, zf - 0.03), V(L + e, top, zf + e)],
    ]) casing.add(box(a, b, MAT.trim, 0.01));
    // section frames inside, and roof seams outside, at every section boundary
    for (const [, [x]] of Object.entries(at).slice(1)) {
      casing.add(box(V(x - 0.04, y0 + t, zb + t), V(x + 0.04, top - t, zb + t + 0.14), MAT.frame));
      casing.add(box(V(x - 0.04, top - t - 0.12, zb + t), V(x + 0.04, top - t, zf - 0.02), MAT.frame));
      casing.add(box(V(x - 0.04, y0 + t, zb + t), V(x + 0.04, y0 + t + 0.12, zf - 0.02), MAT.frame));
      casing.add(box(V(x - 0.014, top, zb + 0.02), V(x + 0.014, top + 0.008, zf - 0.02), MAT.seam));
    }
    // front wall: closed, an access door on every section that needs one (filters, coils, fans); X-ray ghosts it
    // and the cut-away toggle hides it, so the inside shows in those modes
    const doorFor = /filter|coil|fan|mixing|economizer/;
    const front = Parts.frontPanel(0, L, y0, top, zf + 0.014, { t: t + 0.012,
      seams: Object.values(at).slice(1).map(([x]) => x),
      doors: Object.entries(at).filter(([n, [a, b]]) => doorFor.test(n) && b - a > 0.6).map(([, s]) => s) });
    casing.add(front);
    // base rail: steel channel under the casing, lifting lugs at the ends
    for (const z of [zb + 0.06, zf - 0.06]) casing.add(box(V(-0.04, y0 - 0.16, z - 0.07), V(L + 0.04, y0, z + 0.07), MAT.frame, 0.01));
    for (const x of [0.1, L - 0.1]) for (const z of [zb + 0.06, zf - 0.06]) casing.add(box(V(x - 0.06, y0 - 0.12, z - 0.09), V(x + 0.06, y0 - 0.02, z + 0.09), MAT.trim));
    for (const [name, [a, b]] of Object.entries(at)) if (name !== "discharge") marker(name, V((a + b) / 2, y0 + H / 2, 0));

    // --- internals ----------------------------------------------------------------------------------
    const yc = y0 + H / 2, hIn = H - 2 * t - 0.12, dIn = D - 2 * t - 0.1, zc = (zb + t + zf) / 2 - 0.03;
    const mid = name => (at[name][0] + at[name][1]) / 2;
    const place = (name, obj, p) => { obj.position.copy(p).sub(parts[name].position); parts[name].add(obj); return obj; };
    const fans = {}, water = [];
    // belt guard: a flat orange housing over the belt from the motor pulley (a) to the fan shaft (b), on face z
    const GUARD = new THREE.MeshStandardMaterial({ color: 0xe0782a, metalness: 0.2, roughness: 0.55 });
    const beltGuard = (a, b, z) => {
      const g = new THREE.Group(), d = Math.hypot(b.x - a.x, b.y - a.y);
      // the guard is a cover (X-ray and the cut-away show the drive inside): motor sheave, fan sheave, the V-belt
      const shell = box(V(-0.16, -0.12, 0), V(d + 0.16, 0.12, 0.07), GUARD, 0.04);
      shell.name = "belt_guard";
      g.add(Parts.cover(shell));
      for (const [x, r] of [[0, 0.06], [d, 0.1]]) g.add(Parts.mesh(new THREE.CylinderGeometry(r, r, 0.035, 24), MAT.trim).rotateX(Math.PI / 2).translateY(0.035).translateX(x));
      const ang = Math.asin((0.1 - 0.06) / Math.max(d, 0.01));
      for (const sgn of [-1, 1]) {
        const belt = box(V(0, -0.006, 0.025), V(d, 0.006, 0.045), new THREE.MeshStandardMaterial({ color: 0x1c1d20, roughness: 0.8 }));
        belt.position.y = sgn * 0.08; belt.rotation.z = -sgn * ang;
        g.add(belt);
      }
      g.rotation.z = Math.atan2(b.y - a.y, b.x - a.x);
      g.position.set(a.x, a.y, z);
      return g;
    };
    // the upstream plant for a coil, from the fed-by links ("Waterside Chilled Water Plant")
    const plantFor = medium => (data.relations?.fed_by || []).find(r => r.template !== "ahu" &&
      (medium === "chilled_water" ? /chill|chw/i : /hot|hw|boiler/i).test(`${r.label} ${r.cls}`));

    place("pre_filter", Parts.pleatedFilter(hIn, dIn), V(mid("pre_filter"), yc, zc));
    place("bag_filter", Parts.bagFilter(hIn, dIn, { length: at.bag_filter[1] - at.bag_filter[0] - 0.4 }),
          V(at.bag_filter[0] + 0.15, yc, zc));
    for (const [c, medium] of [["cooling_coil", "chilled_water"], ["heating_coil", "hot_water"]]) {
      if (!parts[c]) continue;
      const k = Parts.coil(hIn - 0.1, dIn - 0.2, { medium });
      const kp = V(mid(c), yc, zc - 0.1);
      place(c, k, kp);
      // valve + actuator on the supply stub, where the pipe leaves the cut-away front
      const st = k.userData.stubs.supply.clone().add(kp);
      const vl = Parts.valve(0.5, k.userData.medium);
      vl.rotation.y = Math.PI / 2;
      vl.position.copy(st).add(V(0, 0, -0.2));
      add(`${c}.valve`, vl);
      // plant connection: supply and return pipes from the stubs down to the floor and out towards the viewer,
      // with water particles that run while the valve is open
      const color = Parts.MEDIUM[medium], zOut = zf + (medium === "chilled_water" ? 1.6 : 0.85);  // staggered, labels apart
      const ends = { supply: st, return: k.userData.stubs.return.clone().add(kp) };
      // counterflow: water in on the air-leaving face, out on the air-entering face (the stubs, see Parts.coil)
      label(`${medium === "chilled_water" ? "CHW" : "HW"} in on the leaving-air face · counterflow`, V(kp.x, y0 + 1.6, zf + 0.3), "note");
      for (const [side, e] of Object.entries(ends)) {
        const run = [e.clone(), V(e.x, 0.12 + (side === "return" ? 0.12 : 0), e.z), V(e.x, 0.12 + (side === "return" ? 0.12 : 0), zOut)];
        ports[`${medium}_${side}`] = { p: run[run.length - 1].clone(), dir: V(0, 0, 1), medium };
        group.add(Parts.pipeRun(side === "supply" ? run.slice().reverse() : run, medium,  // arrows with the flow
                                0.05, side === "return" ? { color: Parts.RETURN[medium] } : {}));
        const tag = `${medium === "chilled_water" ? "CHW" : "HW"}${side === "supply" ? "S" : "R"}`;
        label(tag, V(e.x + (side === "supply" ? 0.16 : -0.16), 0.55, zOut - 0.05), "note");
        const pr = Parts.particles(side === "supply" ? run.slice().reverse() : run, color);
        group.add(pr.mesh);
        water.push({ valve: `${c}.valve`, p: pr });
        // isolation valve on each riser just outside the casing, a union-style strainer on the supply
        const iv = Parts.isoValve(0.05);
        iv.rotation.z = Math.PI / 2;
        iv.position.set(e.x, y0 + 0.55, e.z);
        group.add(iv);
        if (side === "supply") { const sr = Parts.strainer(0.05); sr.rotation.y = Math.PI / 2; sr.position.set(e.x, 0.12, (e.z + zOut) / 2); group.add(sr); }
      }
      if (medium === "chilled_water") {  // drain pan under the cooling coil, condensate line out through a P-trap
        const pan = new THREE.Group(), SS = new THREE.MeshStandardMaterial({ color: 0xc9ced3, metalness: 0.8, roughness: 0.3 });
        const x0p = at[c][0] + 0.08, x1p = at[c][1] - 0.08, yp = y0 + t + 0.02;
        pan.add(box(V(x0p, yp, zb + t + 0.05), V(x1p, yp + 0.02, zf - 0.08), SS));
        for (const z of [zb + t + 0.05, zf - 0.1]) pan.add(box(V(x0p, yp, z), V(x1p, yp + 0.1, z + 0.02), SS));
        for (const x of [x0p, x1p - 0.02]) pan.add(box(V(x, yp, zb + t + 0.05), V(x + 0.02, yp + 0.1, zf - 0.08), SS));
        place(c, pan, V(0, 0, 0));
        const xd = x1p - 0.15, yd = yp + 0.03;
        group.add(Parts.pipeRun([V(xd, yd, zf - 0.1), V(xd, yd, zf + 0.25), V(xd, 0.08, zf + 0.25), V(xd, 0.08, zf + 0.45), V(xd, 0.22, zf + 0.45), V(xd, 0.22, zf + 0.7)],
                                "condensate", 0.025, { color: 0xe8e9eb, markers: false, flanges: false }));
      }
      const plant = plantFor(medium);
      const pl = label(`${medium === "chilled_water" ? "CHW" : "HW"}${plant ? " · " + plant.label : ""}`,
                       V(ends.supply.x, 0.2, zOut + 0.35), plant ? "stream nav" : "stream");
      if (plant) pl.element.dataset.eq = plant.id;
    }
    {
      const x = mid("supply_fan") - 0.25;
      const f = Parts.fan({ r: 0.66, width: 0.9, housing: [1.75, 1.9, 1.5] });
      place("supply_fan", f.group, V(x, yc + 0.02, zc - 0.2));
      fans.supply = f;
      const mp = V(at.supply_fan[1] - 0.42, y0 + t + 0.3, zc + 0.25);
      place("supply_fan", Parts.motor(), mp);
      place("supply_fan", beltGuard(mp, V(x, yc + 0.02, 0), 0), V(mp.x, mp.y, zc + 0.56));
      // the drive on a floor stand in front of the discharge section, its load conduit over and down to the motor
      const d = Parts.vfd(), dp = V(mid("discharge"), y0 + 1.0, zf + 0.5);
      d.position.copy(dp);
      add("supply_fan.vfd", d);
      for (const sx of [-0.15, 0.15]) group.add(box(V(dp.x + sx - 0.02, 0, dp.z - 0.12), V(dp.x + sx + 0.02, dp.y - 0.3, dp.z - 0.08), MAT.frame));
      group.add(Parts.pipeRun([V(dp.x, dp.y + 0.3, dp.z - 0.05), V(dp.x, top + 0.18, dp.z - 0.05), V(dp.x, top + 0.18, mp.z),
                               V(mp.x, top + 0.18, mp.z), V(mp.x, mp.y + 0.22, mp.z)],
                              "conduit", 0.022, { color: 0x8a8f96, markers: false, flanges: false }));
      label("SF VFD → motor", V(dp.x + 0.1, dp.y + 0.55, dp.z + 0.1), "note");
    }
    if (v.mixing_box) {
      const oa = Parts.damper(1.5, 1.2, { stack: "y", open: 0.6 });
      oa.position.set(t + 0.1, y0 + 1.1, 0);
      oa.userData.functional = true;
      add("mixing_box.oa_damper", oa);
      label("OA damper", V(t + 0.3, y0 + 0.35, zf + 0.1), "note");
    }
    // damper actuators on the outside, on each damper's shaft end, with a short linkage arm
    const act = (p, ry = 0) => {
      const g = new THREE.Group();
      g.add(box(V(-0.12, -0.08, 0), V(0.12, 0.08, 0.12), Parts.C.actuator, 0.02));
      g.add(box(V(-0.015, -0.2, 0.03), V(0.015, 0, 0.06), MAT.trim));
      g.rotation.y = ry; g.position.copy(p);
      return g;
    };
    if (v.mixing_box) {
      group.add(act(V(0.45, y0 + 1.45, zf + 0.06)));
      group.add(act(V(mid("mixing_box") - 0.4, top + 0.12, 0.85)));
    }
    {  // nameplates on the sections
      const names = { mixing_box: "MIXING", pre_filter: "PRE-FILTER", bag_filter: "BAG FILTERS", cooling_coil: "CHW COIL",
                      heating_coil: "HW COIL", supply_fan: "SUPPLY FAN" };
      for (const [n, [a, b]] of Object.entries(at)) {
        if (!names[n]) continue;
        const pl = Parts.plate(names[n], Math.min(0.62, b - a - 0.12), 0.11, "#2c3036", "#dfe3e8");
        pl.position.set((a + b) / 2, top - 0.22, zf + 0.03);
        casing.add(pl);
      }
    }
    const ctl = new THREE.Group();
    ctl.add(box(V(-0.3, -0.35, -0.1), V(0.3, 0.35, 0.1), new THREE.MeshStandardMaterial({ color: 0xd3d6da, roughness: 0.5 }), 0.03));
    ctl.add(box(V(-0.2, 0.12, 0.098), V(0.2, 0.26, 0.104), Parts.C.screen));
    ctl.position.set(mid("mixing_box") + 0.6, y0 + 1.5, zb + t + 0.12);
    add("controller", ctl);

    // --- ductwork ------------------------------------------------------------------------------------
    const yOA = y0 + 1.1, zFace = 0.78;
    // outside air inlet, left
    const oai = add("outside_air_inlet", duct(V(-3.2, yOA, 0), V(0, yOA, 0), 1.5, 1.2));
    {  // the intake's open end: a stationary louver (blades sloped down and out, against rain) with a bird screen
      const lv = new THREE.Group(), xl = -3.25;
      for (const [a0, a1] of [[V(xl - 0.06, yOA - 0.66, -0.81), V(xl + 0.04, yOA - 0.58, 0.81)], [V(xl - 0.06, yOA + 0.58, -0.81), V(xl + 0.04, yOA + 0.66, 0.81)],
                              [V(xl - 0.06, yOA - 0.66, -0.81), V(xl + 0.04, yOA + 0.66, -0.73)], [V(xl - 0.06, yOA - 0.66, 0.73), V(xl + 0.04, yOA + 0.66, 0.81)]])
        lv.add(box(a0, a1, MAT.frame));
      for (let k = 0; k < 7; k++) {
        const b = box(V(-0.09, -0.008, -0.74), V(0.09, 0.008, 0.74), MAT.trim);
        b.rotation.z = 0.75;  // down and out
        b.position.set(xl - 0.01, yOA - 0.5 + k * 0.165, 0);
        lv.add(b);
      }
      const scr = box(V(xl + 0.06, yOA - 0.58, -0.73), V(xl + 0.065, yOA + 0.58, 0.73), new THREE.MeshStandardMaterial({ color: 0x5a5e64, metalness: 0.6, roughness: 0.5, transparent: true, opacity: 0.55 }));
      lv.add(scr);
      oai.add(lv);
    }
    paths.outside_air_inlet = { pts: [V(-3.2, yOA, 0), V(0, yOA, 0)], off: [0.6], size: [1.2, 1.5] };
    paths.mixing_box = { pts: [V(at.mixing_box[0], top, 0), V(at.mixing_box[1], top, 0)], off: [0] };
    stream("outside", [V(-4.6, yOA, zFace), V(-0.25, yOA, zFace)]);
    label("Fresh Air", V(-4.0, yOA + 0.95, zFace));

    // return duct over the top, into the mixing box roof
    const yR = top + 1.75, rx = v.mixing_box ? mid("mixing_box") - 0.4 : null;
    const retEnd = L - 0.2;
    if (v.mixing_box) {
      const ret = new THREE.Group();
      add("return_duct", ret);
      ret.add(duct(V(rx, top, 0), V(rx, yR - 0.5, 0), 1.2, 1.5, { flanges: true }));
      ret.add(joint(V(rx, yR, 0), 1.2, 1.0, 1.5));
      let x0 = rx + 0.6;
      if (v.return_fan) {
        const fx = L * 0.62, rf = Parts.fan({ r: 0.5, width: 0.7, housing: [1.5, 1.44, 1.9], access: true });  // closed by an access door
        rf.group.position.set(fx, yR, 0);
        fans.return = rf;
        add("return_fan", rf.group);
        // its motor on top of the housing, belted down to the shaft on the near side
        const rm = Parts.motor(0.5, 0.17);
        rm.position.set(0.15, 0.72 + 0.25, 0.45);
        rf.group.add(rm);
        rf.group.add(beltGuard(V(0.15, 0.97, 0), V(0, 0, 0), 0.96));
        const d = Parts.vfd();
        d.position.set(fx + 1.25, yR - 0.05, 0.75 + 0.1);
        add("return_fan.vfd", d);
        ret.add(duct(V(x0, yR, 0), V(fx - 0.75, yR, 0), 1.5, 1.0));
        x0 = fx + 0.75;
      }
      ret.add(duct(V(x0, yR, 0), V(retEnd, yR, 0), 1.5, 1.0));
      // the trunk's far end turns back through an elbow to the building (behind), clear of the supply riser
      ret.add(joint(V(retEnd + 0.75, yR, 0), 1.5, 1.0, 1.5));
      ret.add(duct(V(retEnd + 0.75, yR, -0.75), V(retEnd + 0.75, yR, -3.4), 1.5, 1.0));
      paths.return_duct = { pts: [V(retEnd, yR, 0), V(rx, yR, 0), V(rx, top, 0)], off: [0.5, 0.75] };
      stream("return", [V(retEnd + 0.75, yR + 0.55, -3.6), V(retEnd + 0.75, yR + 0.55, -0.2)], { spacing: 0.35, groups: 2 });
      stream("return", [V(retEnd + 0.2, yR, zFace), V(rx + 0.5, yR, zFace)]);
      stream("return", [V(rx, yR - 0.55, 0.78), V(rx, top + 0.25, 0.78)], { spacing: 0.3, groups: 2 });
      label("Return Air · from the building", V(retEnd + 0.75, yR + 0.95, -2.6));
      const ra = Parts.damper(1.5, 1.1, { stack: "x", open: 0.4 });
      ra.position.set(rx, top - t - 0.08, 0);
      ra.userData.functional = true;  // solid in X-ray: where return air enters the mixing box
      add("mixing_box.ra_damper", ra);
      label("RA damper", V(rx + 0.85, top - 0.45, zf + 0.05), "note");
      marker("building_ref", V(retEnd - 0.5, yR + 0.5, 0));
      if (v.relief_outlet) {
        const xr = rx + 2.0, yt = yR + 1.9;
        const rel = new THREE.Group();
        add("relief_outlet", rel);
        rel.add(duct(V(xr, yR + 0.5, 0), V(xr, yt, 0), 1.0, 1.2));
        const rd = Parts.damper(1.2, 0.9, { stack: "x", open: 0.3 });
        rd.position.set(xr, yt - 0.35, 0);
        add("relief_outlet.damper", rd);
        group.add(act(V(xr, yt - 0.35, 0.62)));
        stream("return", [V(xr, yR + 0.6, 0.64), V(xr, yt + 1.1, 0.64)], { spacing: 0.3, groups: 2 });
        label("Relief Air", V(xr + 0.95, yt + 0.5, 0.6));
      }
    }

    // inside the unit: mixed air up to the cooling coil, supply air after it
    const yIn = y0 + H * 0.55, zIn = 0.8, xc = at.cooling_coil[0];
    stream("mixed", [V(0.35, yIn, zIn), V(xc - 0.1, yIn, zIn)], { size: 0.85 });
    stream("supply", [V(at.cooling_coil[1] + 0.1, yIn, zIn), V(L - 0.2, yIn, zIn)], { size: 0.85 });

    // supply duct, riser and branch manifold to the downstream VAVs
    const yS = y0 + 1.5, sx1 = L + 1.9, rxc = sx1 + 0.6;
    // In the plant view the air side draws every terminal itself: the riser goes up and out, no manifold here.
    const feeds = data.plant_mode ? [] : data.relations?.feeds || [];
    const n = data.plant_mode ? 0 : Math.min(4, Math.max(1, feeds.length));
    const lvl = i => y0 + 0.75 + i * 0.85;
    const riserTop = data.plant_mode ? yS + 3.2 : Math.max(yS + 0.9, lvl(n - 1) + 0.6);
    ports.supply_air = { p: V(rxc, riserTop, 0), dir: V(0, 1, 0), size: [1.2, 1.4] };
    const sup = new THREE.Group();
    add("supply_duct", sup);
    sup.add(duct(V(L, yS, 0), V(sx1, yS, 0), 1.4, 1.1));
    sup.add(duct(V(rxc, y0, 0), V(rxc, riserTop, 0), 1.2, 1.4, { capA: true, capB: true }));
    paths.supply_duct = { pts: [V(L, yS, 0), V(sx1, yS, 0)], off: [0.55], size: [1.1, 1.4] };
    stream("supply", [V(L + 0.2, yS, 0.72), V(sx1 - 0.15, yS, 0.72)]);
    stream("supply", [V(rxc, y0 + 0.3, 0.72), V(rxc, riserTop - 0.25, 0.72)], { spacing: 0.35, groups: 2 });
    label("Supply Air", V(L + 0.9, yS - 1.2, 0.72));
    const bx0 = rxc + 0.6, bx1 = bx0 + 1.7;
    for (let i = 0; i < n; i++) {
      const y = lvl(i), f = feeds[i];
      sup.add(duct(V(bx0, y, 0), V(bx1, y, 0), 0.8, 0.5));
      const vav = box(V(bx1, y - 0.32, -0.5), V(bx1 + 0.9, y + 0.32, 0.5), MAT.duct, 0.03);
      sup.add(vav);
      sup.add(duct(V(bx1 + 0.9, y, 0), V(bx1 + 1.4, y, 0), 0.7, 0.4));
      stream("supply", [V(bx0 + 0.1, y, 0.42), V(bx1 - 0.1, y, 0.42)], { size: 0.6, spacing: 0.4, groups: 2, gap: 0.12 });
      stream("supply", [V(bx1 + 1.55, y, 0), V(bx1 + 2.5, y, 0)], { size: 0.8, spacing: 0.3, groups: 3 });
      const l = label(f ? f.label.split("/").pop() : "VAV", V(bx1 + 3.1, y, 0), "stream vav nav");
      if (f) l.element.dataset.eq = f.id;
    }
    if (feeds.length > n) {
      const more = label(`+${feeds.length - n} more`, V(bx1 + 3.1, lvl(0) - 0.75, 0), "morechip");
      more.element.dataset.show = "feeds";
    }

    // --- anchors and sensors ------------------------------------------------------------------------------
    // anchor(part, at) -> {p, n}: the mounting point on the part's surface and the outward normal. Along a duct
    // `at` is 0-1 of its centreline; sensors sit on top of horizontal runs and on the front of vertical ones.
    // Parts inside the casing mount on the roof above them.
    function anchor(part, a) {
      const path = paths[part];
      if (path && a != null) {
        const pts = path.pts, lens = pts.slice(1).map((q, i) => q.distanceTo(pts[i]));
        let s = a * lens.reduce((x, y) => x + y, 0), i = 0;
        while (i < lens.length - 1 && s > lens[i]) s -= lens[i++];
        const d = pts[i + 1].clone().sub(pts[i]).normalize(), c = pts[i].clone().addScaledVector(d, s);
        const n = Math.abs(d.y) > 0.5 ? V(0, 0, 1) : V(0, 1, 0);
        return { p: c.addScaledVector(n, path.off[i]), n, center: pts[i].clone().addScaledVector(d, s), path, seg: i };
      }
      const o = parts[part];
      if (!o) return null;
      const p = o.getWorldPosition(V(0, 0, 0));
      if (p.x > 0 && p.x < L && p.y < top) return { p: V(p.x, top, Math.min(p.z, 0.5)), n: V(0, 1, 0) };
      return { p, n: V(0, 1, 0) };
    }
    group.updateMatrixWorld(true);
    // Where a pin's dot sits: on the sensor head for a duct anchor, else on the front of the part.
    function pinPoint(part, a) {
      // world coordinates: anchors and zf are in the unit's own frame (the plant view moves the unit into place)
      group.updateWorldMatrix(true, false);
      if (paths[part] && a != null) {
        const m = anchor(part, a);
        return group.localToWorld(m.p.clone().addScaledVector(m.n, 0.36));
      }
      const o = parts[part];
      if (!o) return null;
      const b = new THREE.Box3().setFromObject(o);
      if (b.isEmpty()) return o.getWorldPosition(V(0, 0, 0));
      const c = group.worldToLocal(b.getCenter(V(0, 0, 0))), zmax = group.worldToLocal(b.max.clone()).z;
      return group.localToWorld(V(c.x, c.y, Math.min(zmax, zf + 0.6)));
    }
    const mounted = new Map(), sensors = [];
    for (const slot of data.slots || []) {
      const pts = slot.points.map(id => data.points[id]).filter(Boolean);
      const kind = sensorKind(pts.length ? pts.map(p => p.cls) : slot.required ? slot.classes : []);
      if (!kind) continue;
      const key = `${slot.anchor.part}@${slot.anchor.at ?? ""}`;
      if (mounted.has(key)) continue;
      const a = anchor(slot.anchor.part, slot.anchor.at);
      if (!a) continue;
      const ghost = !pts.length;
      const sg = Parts.sensor(kind, { ghost });
      sg.position.copy(a.p);
      sg.quaternion.setFromUnitVectors(V(0, 1, 0), a.n);
      sg.name = `sensor:${slot.role}`;
      group.add(sg);
      if (kind === "flow" && a.center && a.path.size) {
        const fs = Parts.flowStation(a.path.size[0] - 0.1, a.path.size[1] - 0.1);
        fs.position.copy(a.center);
        group.add(fs);
      }
      mounted.set(key, sg);
      sensors.push({ role: slot.role, kind, ghost, object: sg });
    }

    group.traverse(o => { if (o.isMesh && !o.isInstancedMesh && o.material !== MAT.glass) o.castShadow = o.castShadow ?? true; });
    const bounds = new THREE.Box3().setFromObject(group);
    bounds.expandByPoint(V(-4.8, 0, 0)).expandByPoint(V(bx1 + 3.9, 0, 0));

    return {
      group, parts, paths, bounds, anchor, pinPoint, sensors, ports,
      update: (t, dt) => {
        flows.forEach(f => f.update(t, dt));
        water.forEach(w => w.p.update(t, dt));
        for (const k in fans) fans[k].wheel.rotation.z -= dt * 7 * (fans[k].speed || 0);
      },
      // Move with the simulated state (sim.js): fan spin and status glow, damper blades, valve needles, air
      // streams (speed from fan speed x damper, stopped when the fan is off) and water particles (valve %).
      setState: s => {
        const a = s.ahu;
        for (const [k, f] of Object.entries(fans)) {
          const st = a.fan[k];
          f.speed = st.run ? st.speed / 100 : 0;
          f.setStatus(st.run ? "on" : "off");
        }
        const open = (name, pct) => parts[name]?.userData.setOpen?.(pct / 100);
        open("mixing_box.oa_damper", a.oa); open("mixing_box.ra_damper", a.ra); open("relief_outlet.damper", a.relief);
        const valve = { "cooling_coil.valve": a.cool, "heating_coil.valve": a.heat };
        for (const [name, pct] of Object.entries(valve)) parts[name]?.userData.setCommand?.(pct / 100);
        for (const w of water) w.p.setSpeed(0.6 * (valve[w.valve] || 0) / 100);
        const sf = a.fan.supply.speed / 100, rf = (fans.return ? a.fan.return.speed : a.fan.supply.speed) / 100;
        const rate = { outside: sf * (0.3 + a.oa / 100), return: rf * (0.3 + Math.max(a.ra, a.relief) / 100), mixed: sf, supply: sf };
        for (const f of flows) {
          const r = 1.3 * (rate[f.key] ?? sf);
          f.setSpeed(r);
          f.setActive(r > 0.01);
        }
      },
      applyTheme: P => flows.forEach(f => f.setColor(P.air[f.key])),
      setFrontWall: on => { front.visible = on; },
    };
  }

  return { build };
})();
