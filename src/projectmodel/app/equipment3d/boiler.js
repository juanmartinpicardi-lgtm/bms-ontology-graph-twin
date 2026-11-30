// Parametric boiler: build(payload, viewer) -> the model API (see plant.js). Part names match anchors.yaml.
//   Packaged fire-tube boiler: casing cut away to show the furnace tube and the flame (its size follows the firing
//   rate), burner and blower on the left end, flue stack on the right, HW nozzles on top.
const Boiler = (() => {
  const { V, MAT, C, box } = Parts;

  function build(data, viewer) {
    const K = Plant.kit(data, viewer), { add, label, navLabel, pipe } = K;
    const X0 = -1.4, X1 = 1.4, yc = 1.05, R = 0.72;

    K.group.add(box(V(X0 - 0.75, 0, -0.8), V(X1 + 0.2, 0.12, 0.8), MAT.frame, 0.02));
    for (const x of [X0 + 0.4, X1 - 0.4]) K.group.add(box(V(x - 0.14, 0.12, -0.5), V(x + 0.14, yc - R + 0.15, 0.5), MAT.frame));

    // casing (red jacket), refractory-lined furnace tube, fire tubes
    const jacket = new THREE.MeshStandardMaterial({ color: 0xa33a2c, metalness: 0.35, roughness: 0.45 });
    const cs = new THREE.Group();
    cs.add(Plant.shell(X0, X1, yc, 0, R, jacket, { cut: 0.7 }));
    for (const [x, s] of [[X0, -1], [X1, 1]]) cs.add(Plant.dish(x, yc, 0, R, s, MAT.skin));
    const refr = new THREE.MeshStandardMaterial({ color: 0x5a4a42, roughness: 0.9, side: THREE.DoubleSide });
    // furnace (Morrison) tube the full length to the rear turnaround chamber, tube sheets at both ends
    const furn = Parts.mesh(new THREE.CylinderGeometry(0.3, 0.3, X1 - X0 - 0.25, 40, 1, true), refr);
    furn.rotation.z = Math.PI / 2; furn.position.set((X0 + X1) / 2 - 0.08, yc - 0.12, 0);
    cs.add(furn);
    for (const x of [X0 + 0.04, X1 - 0.18]) {
      const ts = Parts.mesh(new THREE.CylinderGeometry(R - 0.04, R - 0.04, 0.03, 40), MAT.flange);
      ts.rotation.z = Math.PI / 2; ts.position.set(x, yc, 0);
      cs.add(ts);
    }
    cs.add(box(V(X1 - 0.17, yc - R + 0.08, -R + 0.15), V(X1 - 0.02, yc + R - 0.08, R - 0.15), refr));  // rear turnaround chamber
    const tubes = new THREE.InstancedMesh(new THREE.CylinderGeometry(0.03, 0.03, X1 - X0 - 0.1, 8), MAT.trim, 14), m = new THREE.Matrix4();
    const q = new THREE.Quaternion().setFromAxisAngle(V(0, 0, 1), Math.PI / 2);
    for (let i = 0; i < 14; i++) {
      const a = Math.PI * (0.15 + 0.7 * (i % 7) / 6), rr = i < 7 ? 0.45 : 0.56;
      tubes.setMatrixAt(i, m.compose(V(0, yc + 0.05 + rr * Math.sin(a) * 0.6, -rr * Math.cos(a) * 0.9), q, V(1, 1, 1)));
    }
    cs.add(tubes);
    // the pressure parts (furnace, tube sheets, turnaround chamber, fire tubes) stay solid in X-ray
    for (const o of cs.children.slice(-5)) o.userData.keep = true;
    furn.userData.keep = true;
    add("casing", cs);

    // flame in the furnace tube: two nested cones, scaled by the firing rate, flickering
    const flame = new THREE.Group(), hot = [];
    for (const [r, len, col, op] of [[0.22, 1.5, 0xff7a1a, 0.55], [0.12, 1.0, 0xffd27a, 0.85]]) {
      const mat = new THREE.MeshStandardMaterial({ color: col, emissive: col, emissiveIntensity: 2.4, transparent: true, opacity: op, depthWrite: false });
      const c = new THREE.Mesh(new THREE.ConeGeometry(r, len, 24, 1, true), mat);
      c.rotation.z = -Math.PI / 2;
      c.position.x = len / 2;
      flame.add(c);
      hot.push(mat);
    }
    flame.position.set(X0 + 0.02, yc - 0.12, 0);
    K.group.add(flame);
    let firing = 0;
    K.movers.push(t => {
      const f = firing / 100, k = f > 0 ? 0.35 + 0.65 * f : 0;
      flame.visible = k > 0;
      flame.scale.set(k * (1 + 0.06 * Math.sin(t * 23)), 0.8 + 0.4 * k + 0.05 * Math.sin(t * 17), 0.8 + 0.4 * k + 0.05 * Math.sin(t * 19));
    });

    // burner and blower on the left end
    const bn = new THREE.Group();
    bn.add(box(V(X0 - 0.7, yc - 0.35, -0.35), V(X0 - 0.2, yc + 0.35, 0.35), new THREE.MeshStandardMaterial({ color: 0xc9cdd2, metalness: 0.3, roughness: 0.45 }), 0.04));
    const throat = Parts.mesh(new THREE.CylinderGeometry(0.22, 0.22, 0.3, 28), MAT.duct);
    throat.rotation.z = Math.PI / 2;
    throat.position.set(X0 - 0.12, yc - 0.12, 0);
    bn.add(throat);
    const blower = Parts.motor(0.4, 0.15);
    blower.position.set(X0 - 0.45, yc + 0.52, 0);
    bn.add(blower);
    const port = Parts.mesh(new THREE.CircleGeometry(0.07, 20), new THREE.MeshStandardMaterial({ color: 0xff8a2a, emissive: 0xff8a2a, emissiveIntensity: 0 }));
    port.position.set(X0 - 0.45, yc, 0.355);
    bn.add(port);
    add("burner", bn);
    label("Burner", V(X0 - 0.45, yc + 0.95, 0));

    // gas train along the front of the burner: up from the floor, manual shutoff, regulator, two safety shutoff
    // valves with low / high gas pressure switches, into the burner
    const gt = new THREE.Group(), gy = yc - 0.3, gz = 0.6, gx0 = X0 - 2.2, gx1 = X0 - 0.45, gr = 0.045;
    gt.add(Parts.pipeRun([V(gx0, 0.12, gz), V(gx0, gy, gz), V(gx1, gy, gz), V(gx1, gy, 0.36)], "gas", gr,
                         { color: 0xe3b52b, flanges: false, arrow: 2 }));  // arrows: gas from the floor into the burner
    const gxa = f => gx0 + (gx1 - gx0) * f;
    gt.add(Parts.isoValve(gr).translateX(gxa(0.12)).translateY(gy).translateZ(gz));
    {  // regulator: body with a spring bonnet over a diaphragm bell
      const rg = new THREE.Group(), grey = new THREE.MeshStandardMaterial({ color: 0x8b9096, metalness: 0.5, roughness: 0.4 });
      rg.add(Parts.mesh(new THREE.SphereGeometry(0.075, 16, 12), grey));
      rg.add(Parts.mesh(new THREE.CylinderGeometry(0.13, 0.13, 0.05, 24), grey).translateY(0.11));
      rg.add(Parts.mesh(new THREE.ConeGeometry(0.13, 0.1, 24), grey).translateY(0.18));
      rg.add(Parts.mesh(new THREE.CylinderGeometry(0.025, 0.025, 0.12, 10), grey).translateY(0.27));
      rg.position.set(gxa(0.3), gy, gz);
      gt.add(rg);
    }
    const ssov = new THREE.MeshStandardMaterial({ color: 0x23262b, metalness: 0.3, roughness: 0.5 });
    for (const f of [0.52, 0.72]) {  // safety shutoff valves: body and the actuator with its open indicator
      const s = new THREE.Group();
      s.add(box(V(-0.08, -0.07, -0.07), V(0.08, 0.07, 0.07), MAT.flange, 0.01));
      s.add(Parts.mesh(new THREE.CylinderGeometry(0.075, 0.075, 0.2, 18), ssov).translateY(0.17));
      s.add(Parts.mesh(new THREE.CylinderGeometry(0.03, 0.03, 0.02, 12), new THREE.MeshStandardMaterial({ color: 0xd9452b, emissive: 0xd9452b, emissiveIntensity: 0.3 })).translateY(0.28));
      s.position.set(gxa(f), gy, gz);
      gt.add(s);
    }
    for (const f of [0.42, 0.86]) {  // pressure switches on short nipples
      const s = new THREE.Group();
      s.add(Parts.mesh(new THREE.CylinderGeometry(0.012, 0.012, 0.12, 8), C.brass).translateY(0.06));
      s.add(box(V(-0.05, 0.1, -0.04), V(0.05, 0.19, 0.04), new THREE.MeshStandardMaterial({ color: 0x4a6fa5, roughness: 0.5 }), 0.008));
      s.position.set(gxa(f), gy, gz);
      gt.add(s);
    }
    const gp = Parts.gauge(0.05);
    gp.position.set(gxa(0.4), gy, gz);
    gp.rotation.x = Math.PI / 2;  // on the front of the pipe
    gt.add(gp);
    gt.name = "gas_train";
    K.group.add(gt);
    label("Gas train", V(gxa(0.5), gy + 0.55, gz));

    // flue stack from the rear top
    const fl = new THREE.Group();
    fl.add(Parts.mesh(new THREE.CylinderGeometry(0.2, 0.2, 2.9, 28), MAT.duct).translateX(X1 - 0.25).translateY(yc + R + 1.35));
    fl.add(Parts.mesh(new THREE.CylinderGeometry(0.26, 0.26, 0.08, 28), MAT.flange).translateX(X1 - 0.25).translateY(yc + R - 0.05));
    // rain cap lifted clear of the outlet on three struts
    fl.add(Parts.mesh(new THREE.ConeGeometry(0.34, 0.22, 28), MAT.frame).translateX(X1 - 0.25).translateY(yc + R + 3.07));
    for (let i = 0; i < 3; i++) {
      const a = i * Math.PI * 2 / 3;
      fl.add(Parts.mesh(new THREE.CylinderGeometry(0.012, 0.012, 0.2, 6), MAT.frame)
        .translateX(X1 - 0.25 + 0.17 * Math.cos(a)).translateY(yc + R + 2.88).translateZ(0.17 * Math.sin(a)));
    }
    // rear smokebox: a flanged box on the back of the shell top that collects the flue gas into the stack
    fl.add(box(V(X1 - 0.6, yc + R - 0.3, -0.36), V(X1 + 0.08, yc + R + 0.08, 0.36), MAT.skin, 0.03));
    fl.add(box(V(X1 - 0.64, yc + R + 0.06, -0.4), V(X1 + 0.12, yc + R + 0.11, 0.4), MAT.flange, 0.01));
    fl.add(Parts.mesh(new THREE.CylinderGeometry(0.2, 0.3, 0.2, 28), MAT.duct).translateX(X1 - 0.25).translateY(yc + R + 0.2));
    add("flue", fl);
    label("Flue · to outdoors", V(X1 - 0.25, yc + R + 3.45, 0));
    {  // flue gas rising up the stack, drawn in front of it
      const fg = Parts.flow([V(X1 - 0.25, yc + R + 0.5, 0.26), V(X1 - 0.25, yc + R + 2.8, 0.26)], 0x9aa0a8, { size: 0.55, spacing: 0.35, groups: 2, gap: 0.12 });
      K.group.add(fg.mesh);
      K.movers.push((t, dt) => fg.update(t, dt));
    }

    // boiler trim: safety relief valve with its discharge pipe, pressure / temperature gauge by the supply nozzle,
    // low-water cutoff column on the side, bottom drain valve
    {
      const trim = new THREE.Group();
      trim.name = "trim";
      const rv = new THREE.Group();
      rv.add(Parts.mesh(new THREE.CylinderGeometry(0.06, 0.07, 0.2, 16), C.brass).translateY(0.1));
      rv.add(Parts.mesh(new THREE.CylinderGeometry(0.035, 0.05, 0.2, 14), C.brass).translateY(0.3));
      rv.add(box(V(0.02, 0.32, -0.015), V(0.14, 0.35, 0.015), MAT.trim));  // test lever
      const xv = -0.72;  // on the outlet side, beside the supply nozzle (ASME IV: on the boiler, at the outlet)
      rv.position.set(xv, yc + R - 0.03, 0);
      trim.add(rv);
      // discharge piped from the valve outlet over the back of the shell down to a drain by the floor
      // to the front, down the boiler's front face to an open drain funnel by the floor (seen from the front)
      const xr = xv, zr = R + 0.22;
      trim.add(Parts.pipeRun([V(xv, yc + R + 0.3, 0), V(xr, yc + R + 0.3, zr), V(xr, 0.22, zr)], "relief", 0.03, { color: 0x6c7178, flanges: false }));
      const fun = Parts.mesh(new THREE.CylinderGeometry(0.09, 0.04, 0.12, 16, 1, true), MAT.trim);
      fun.material = MAT.trim.clone(); fun.material.side = THREE.DoubleSide;
      fun.position.set(xr, 0.1, zr);
      trim.add(fun);
      rv.userData.functional = true;
      label("Relief valve (outlet side) → drain", V(xr - 0.2, 0.45, zr + 0.15), "note");
      const pt = Parts.gauge(0.07);
      pt.position.set(-1.05, yc + R - 0.03, 0.0);
      trim.add(pt);
      const lw = new THREE.Group();  // LWCO: a float chamber piped to the shell's side, its switch head on top
      lw.add(Parts.mesh(new THREE.CylinderGeometry(0.07, 0.07, 0.45, 16), new THREE.MeshStandardMaterial({ color: 0x3d4248, metalness: 0.5, roughness: 0.5 })));
      lw.add(box(V(-0.08, 0.22, -0.07), V(0.08, 0.36, 0.07), new THREE.MeshStandardMaterial({ color: 0xc23b2f, roughness: 0.5 }), 0.01));
      for (const dy of [-0.15, 0.15]) lw.add(Parts.mesh(new THREE.CylinderGeometry(0.02, 0.02, 0.2, 8), MAT.trim).rotateX(Math.PI / 2).translateZ(0).translateY(dy).translateX(0));
      lw.children.slice(-2).forEach(c => { c.position.z = -0.12; });
      lw.position.set(0.3, yc + 0.1, R + 0.17);
      trim.add(lw);
      const dv = Parts.isoValve(0.035);
      dv.rotation.y = Math.PI / 2; dv.position.set(X1 - 0.5, yc - R + 0.02, R * 0.55);
      trim.add(dv);
      K.group.add(trim);
    }

    // control panel on the front of the skid
    const pn = Plant.panel(0.55, 0.75, 0.22);
    pn.position.set(0.2, 0.55, 0.92);
    K.group.add(box(V(-0.05, 0, 0.8), V(0.45, 0.18, 1.04), MAT.frame));
    add("control_panel", pn);

    // HW nozzles on top: leaving to the left, entering (return) from the right
    const ytop = yc + R - 0.02;
    const flows = [pipe("hw_leaving_pipe", [V(-0.35, ytop, 0), V(-0.35, 2.85, 0), V(-2.5, 2.85, 0)], "hot_water", { r: 0.08 }),
                   pipe("hw_entering_pipe", [V(0.55, ytop, 0), V(0.55, 2.45, 0), V(2.6, 2.45, 0)], "hot_water", { r: 0.08, into: true })];
    // nozzles: a welded neck on a reinforcing pad, a bolted flange pair, then a manual isolation valve on each riser
    for (const [x, name] of [[-0.35, "hw_leaving_pipe"], [0.55, "hw_entering_pipe"]]) {
      K.group.add(Parts.mesh(new THREE.CylinderGeometry(0.17, 0.17, 0.03, 28), jacket).translateX(x).translateY(ytop + 0.0));
      K.group.add(Parts.mesh(new THREE.CylinderGeometry(0.1, 0.1, 0.18, 24), MAT.duct).translateX(x).translateY(ytop + 0.1));
      for (const dy of [0.2, 0.245]) K.group.add(Parts.mesh(new THREE.CylinderGeometry(0.15, 0.15, 0.04, 28), MAT.flange).translateX(x).translateY(ytop + dy));
      const n = 8, bolts = new THREE.InstancedMesh(new THREE.CylinderGeometry(0.012, 0.012, 0.12, 6), MAT.trim, n), m4 = new THREE.Matrix4();
      for (let i = 0; i < n; i++) { const a = i / n * Math.PI * 2; bolts.setMatrixAt(i, m4.makeTranslation(x + Math.cos(a) * 0.125, ytop + 0.222, Math.sin(a) * 0.125)); }
      K.group.add(bolts);
      K.group.add(K.onPipe(name, 0.17, Parts.isoValve(0.08)));
    }
    const pump = K.sib(/HW|HHW|P[-_ ]?\d/i);
    navLabel("HW supply · to building", null, V(-2.3, 3.2, 0));
    navLabel(pump ? `HW return · ${pump.label}` : "HW return", pump, V(2.45, 2.8, 0));

    return K.finish({
      pad: [V(X0 - 2.5, 0, 0), V(2.9, 4.6, 0)],
      setState: s => {
        const p = s.plant;
        if (!p) return;
        firing = p.run ? p.firing : 0;
        port.material.emissiveIntensity = firing ? 0.6 + firing / 60 : 0;
        hot.forEach(mt => { mt.emissiveIntensity = 1.2 + 2 * firing / 100; });
        pn.userData.lamp.userData.set(p.run);
        flows.forEach(f => f.setSpeed(p.run ? 0.8 : 0.15));  // the loop keeps moving through an idle boiler, slowly
      },
    });
  }

  return { build };
})();
