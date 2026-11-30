// Parametric chiller: build(payload, viewer) -> the model API (see plant.js). Part names match anchors.yaml.
//   water-cooled: shell-and-tube evaporator (front, low) and condenser (behind, higher), cut away to show the tube
//   bundles; compressor and motor on top; CHW nozzles on the left end, CW nozzles on the right end.
//   air-cooled (no condenser-water point): the condenser is a finned coil deck with fans.
const Chiller = (() => {
  const { V, MAT, C, box } = Parts;

  // Tube bundle inside a shell along x (instanced tubes), for the cut-away.
  function bundle(x0, x1, y, z, r) {
    const pos = [];
    for (let a = -r; a <= r; a += 0.085) for (let b = -r; b <= r; b += 0.085) if (a * a + b * b < r * r) pos.push([a, b]);
    const tube = new THREE.CylinderGeometry(0.018, 0.018, x1 - x0, 8);
    const inst = new THREE.InstancedMesh(tube, C.copper, pos.length), m = new THREE.Matrix4();
    const q = new THREE.Quaternion().setFromAxisAngle(V(0, 0, 1), Math.PI / 2);
    pos.forEach(([a, b], i) => inst.setMatrixAt(i, m.compose(V((x0 + x1) / 2, y + a, z + b), q, V(1, 1, 1))));
    return inst;
  }

  function build(data, viewer) {
    const K = Plant.kit(data, viewer), { add, label, navLabel, pipe, onPipe, sib, v } = K;
    const water = !v.air_cooled, X0 = -1.8, X1 = 1.8;
    const E = { y: 0.75, z: 0.35, r: 0.46 }, Cd = { y: 1.2, z: -0.65, r: 0.42 };

    // skid and saddles
    K.group.add(box(V(X0 - 0.1, 0, -1.25), V(X1 + 0.1, 0.12, 0.95), MAT.frame, 0.02));
    for (const x of [X0 + 0.45, X1 - 0.45]) {
      K.group.add(box(V(x - 0.12, 0.12, E.z - 0.42), V(x + 0.12, E.y - 0.3, E.z + 0.42), MAT.frame));
      if (water) K.group.add(box(V(x - 0.12, 0.12, Cd.z - 0.38), V(x + 0.12, Cd.y - 0.3, Cd.z + 0.38), MAT.frame));
    }

    // evaporator
    const ev = new THREE.Group();
    ev.add(Plant.shell(X0, X1, E.y, E.z, E.r, MAT.skin, { cut: 0.72 }));
    ev.add(bundle(X0 + 0.05, X1 - 0.05, E.y, E.z, E.r - 0.1));
    for (const [x, s] of [[X0, -1], [X1, 1]]) Plant.waterBox(ev, x, E.y, E.z, E.r, s, MAT.duct);
    {  // cold side: closed-cell insulation on the evaporator barrel, aluminium straps (X-ray shows the tubes)
      const ins = new THREE.Group(), INS = new THREE.MeshStandardMaterial({ color: 0x1e2023, roughness: 0.92, metalness: 0 });
      const j = Parts.mesh(new THREE.CylinderGeometry(E.r + 0.05, E.r + 0.05, X1 - X0 - 0.1, 48, 1, true), INS);
      j.rotation.z = Math.PI / 2; j.position.set(0, E.y, E.z);
      ins.add(j);
      for (let x = X0 + 0.4; x < X1 - 0.2; x += 0.7) {
        const st = Parts.mesh(new THREE.CylinderGeometry(E.r + 0.056, E.r + 0.056, 0.035, 48, 1, true), MAT.trim);
        st.rotation.z = Math.PI / 2; st.position.set(x, E.y, E.z);
        ins.add(st);
      }
      ins.name = "insulation";
      ev.add(Parts.cover(ins));
    }
    add("evaporator", ev);
    label("Evaporator", V(-0.5, E.y - 0.1, E.z + E.r + 0.12));  // on the insulated lower barrel

    // condenser
    if (water) {
      const cd = new THREE.Group();
      cd.add(Plant.shell(X0, X1, Cd.y, Cd.z, Cd.r, MAT.skin, { cut: 0.6 }));
      cd.add(bundle(X0 + 0.05, X1 - 0.05, Cd.y, Cd.z, Cd.r - 0.1));
      for (const [x, s] of [[X0, -1], [X1, 1]]) Plant.waterBox(cd, x, Cd.y, Cd.z, Cd.r, s, MAT.duct);
      // liquid line from the bottom of the condenser down through the sight glass and the expansion valve into the
      // evaporator
      const ll = [V(1.05, Cd.y - Cd.r + 0.02, Cd.z), V(1.05, 0.32, Cd.z), V(1.05, 0.32, E.z - 0.2), V(1.05, E.y - E.r * 0.75, E.z - 0.2)];
      cd.add(Parts.pipeRun(ll, "refrigerant", 0.045, { color: 0xc27a43, flanges: false }));  // arrows: condenser -> evaporator
      label("Liquid line", V(1.15, 0.5, Cd.z + 0.1), "note");
      const xv = new THREE.Group();
      xv.name = "expansion_valve";
      xv.add(Parts.mesh(new THREE.SphereGeometry(0.075, 16, 12), C.brass));
      xv.add(Parts.mesh(new THREE.CylinderGeometry(0.06, 0.06, 0.2, 16), C.actuator).translateZ(0.14).rotateX(Math.PI / 2));
      xv.position.set(1.05, 0.32, (Cd.z + E.z - 0.2) / 2);
      xv.userData.functional = true;
      add("expansion_valve", xv);
      label("Expansion valve", V(1.35, 0.2, (Cd.z + E.z - 0.2) / 2 + 0.15), "note");
      const sg = Parts.mesh(new THREE.CylinderGeometry(0.06, 0.06, 0.05, 16), new THREE.MeshStandardMaterial({ color: 0x9bd36b, emissive: 0x2f7a2f, emissiveIntensity: 0.4 }));
      sg.rotation.x = Math.PI / 2; sg.position.set(1.05, (Cd.y - Cd.r + 0.32) / 2, Cd.z + 0.05);
      cd.add(sg);
      add("condenser", cd);
    } else {
      // packaged air-cooled chiller: condenser coil banks slanted along both long sides over the base section, a deck
      // on top with two rows of fans in raised shrouds under wire guards, corner posts; a louvered panel closes the
      // base section in front of the evaporator (a cover: X-ray and the cut-away show the barrel and compressors)
      const cd = new THREE.Group(), yb = 1.38, yt = 2.42, zf = 0.95, zk = -1.25, H = yt - yb;
      for (const [zIn, zOut] of [[0.62, zf - 0.04], [-0.92, zk + 0.04]]) {
        const ang = Math.atan2(zOut - zIn, H), len = Math.hypot(zOut - zIn, H);
        const slab = new THREE.Group();
        slab.add(box(V(X0 + 0.08, -len / 2, -0.06), V(X1 - 0.08, len / 2, 0.06), C.fin));
        for (const x of [X0 + 0.04, X1 - 0.04]) slab.add(box(V(x - 0.04, -len / 2, -0.08), V(x + 0.04, len / 2, 0.08), MAT.liner));  // tube sheets
        for (let k = 0; k < 6; k++) {  // return bends showing at the far end
          const b = Parts.mesh(new THREE.TorusGeometry(0.035, 0.012, 6, 12, Math.PI), C.copper);
          b.rotation.y = Math.PI / 2; b.position.set(X1 - 0.01, -len / 2 + 0.1 + k * (len - 0.2) / 5, 0);
          slab.add(b);
        }
        slab.rotation.x = ang;
        slab.position.set(0, (yb + yt) / 2, (zIn + zOut) / 2);
        cd.add(slab);
      }
      for (const [x, z] of [[X0 - 0.05, zf], [X1 + 0.05, zf], [X0 - 0.05, zk], [X1 + 0.05, zk]])  // corner posts
        cd.add(box(V(x - 0.05, 0.12, z - 0.05), V(x + 0.05, yt + 0.06, z + 0.05), MAT.frame));
      cd.add(box(V(X0 - 0.1, yt, zk - 0.05), V(X1 + 0.1, yt + 0.06, zf + 0.05), MAT.skin, 0.01));  // fan deck
      cd.add(box(V(X0 - 0.1, yb - 0.06, zk - 0.05), V(X1 + 0.1, yb, zf + 0.05), MAT.skin));  // floor of the coil section
      for (const z of [-0.72, 0.42]) for (const x of [-1.2, 0, 1.2]) {
        const f = new THREE.Group();
        f.add(Parts.mesh(new THREE.CylinderGeometry(0.47, 0.47, 0.28, 40, 1, true), new THREE.MeshStandardMaterial({ color: 0x8a8f96, metalness: 0.4, roughness: 0.5, side: THREE.DoubleSide })).translateY(0.14));
        const blades = new THREE.Group();
        for (let i = 0; i < 5; i++) {
          const b = box(V(0.06, -0.01, -0.07), V(0.42, 0.01, 0.07), C.blade);
          b.rotation.x = 0.3;
          const arm = new THREE.Group(); arm.add(b); arm.rotation.y = i * Math.PI * 2 / 5; blades.add(arm);
        }
        blades.add(Parts.mesh(new THREE.CylinderGeometry(0.07, 0.07, 0.1, 16), MAT.trim));
        blades.position.y = 0.12;
        f.add(blades);
        for (const r of [0.15, 0.3, 0.45]) f.add(Parts.mesh(new THREE.TorusGeometry(r, 0.006, 6, 40), MAT.frame).rotateX(Math.PI / 2).translateZ(-0.3));
        for (let i = 0; i < 4; i++) { const sp = box(V(0, 0.296, -0.006), V(0.47, 0.304, 0.006), MAT.frame); sp.rotation.y = i * Math.PI / 2; f.add(sp); }
        f.position.set(x, yt + 0.06, z);
        cd.add(f);
        K.movers.push((t, dt) => { blades.rotation.y += dt * 9 * (K.fanSpeed || 0); });
      }
      add("condenser", cd);
      const lv = new THREE.Group();  // louvered front of the base section
      lv.name = "front_wall";
      lv.add(box(V(X0 + 0.05, 0.13, zf - 0.03), V(X1 - 0.05, 0.18, zf + 0.02), MAT.frame));
      lv.add(box(V(X0 + 0.05, yb - 0.1, zf - 0.03), V(X1 - 0.05, yb - 0.05, zf + 0.02), MAT.frame));
      for (let k = 0; k < 9; k++) {
        const sl = box(V(X0 + 0.08, -0.012, -0.06), V(X1 - 0.08, 0.012, 0.06), MAT.skin);
        sl.rotation.x = -0.6; sl.position.set(0, 0.25 + k * (yb - 0.4) / 8, zf - 0.01);
        lv.add(sl);
      }
      for (const x of [-0.6, 0.6]) lv.add(box(V(x - 0.03, 0.18, zf - 0.03), V(x + 0.03, yb - 0.1, zf + 0.02), MAT.frame));
      K.group.add(Parts.cover(lv));
      const xv = new THREE.Group();  // air-cooled: the expansion valve sits under the evaporator (a place for its points)
      xv.add(Parts.mesh(new THREE.SphereGeometry(0.075, 16, 12), C.brass));
      xv.position.set(1.05, E.y - E.r - 0.05, E.z);
      xv.userData.functional = true;
      add("expansion_valve", xv);
      // liquid line from the coil headers back down through the expansion valve into the evaporator
      cd.add(Parts.pipeRun([V(X1 - 0.12, 1.25, 0.55), V(X1 - 0.12, 0.2, 0.55), V(1.05, 0.2, 0.55), V(1.05, 0.2, E.z), V(1.05, E.y - E.r - 0.1, E.z)],
                           "refrigerant", 0.035, { color: 0xc27a43, flanges: false }));
      label("Liquid line · expansion valve", V(1.3, 0.05, 0.75), "note");
    }
    label(water ? "Condenser" : "Air-cooled condenser", water ? V(1.25, Cd.y + 0.12, Cd.z + Cd.r + 0.08) : V(0, 3.05, -0.15));

    // compressor and motor on top, suction from the evaporator, discharge to the condenser
    const yc = water ? 2.1 : 0.62, zc = water ? -0.15 : -0.55;
    if (water) {
    const cp = new THREE.Group();
    cp.add(Plant.shell(-0.9, 0.2, yc, zc, 0.33, new THREE.MeshStandardMaterial({ color: 0x3d6f9e, metalness: 0.5, roughness: 0.4 })));
    cp.add(Plant.dish(-0.9, yc, zc, 0.33, -1, new THREE.MeshStandardMaterial({ color: 0x3d6f9e, metalness: 0.5, roughness: 0.4 })));
    {  // impeller volute scroll round the compressor's suction end, inlet guide vane actuator, oil sump below
      const blue = new THREE.MeshStandardMaterial({ color: 0x3d6f9e, metalness: 0.5, roughness: 0.4 });
      const vol = Parts.mesh(new THREE.TorusGeometry(0.36, 0.13, 16, 40), blue);
      vol.rotation.y = Math.PI / 2; vol.position.set(-0.62, yc, zc);
      cp.add(vol);
      cp.add(box(V(-1.25, yc + 0.17, zc - 0.1), V(-1.05, yc + 0.37, zc + 0.1), C.actuator, 0.02));
      cp.add(box(V(-0.75, yc - 0.6, zc - 0.22), V(0.05, yc - 0.33, zc + 0.22), blue, 0.03));
    }
    const mot = Parts.motor(0.9, 0.28);
    mot.rotation.y = Math.PI / 2;
    mot.position.set(0.75, yc, zc);
    cp.add(mot);
    const coupling = new THREE.Group();
    coupling.add(Parts.mesh(new THREE.CylinderGeometry(0.16, 0.16, 0.08, 24), MAT.trim));
    for (let i = 0; i < 4; i++) coupling.add(box(V(0.1, -0.05, -0.02), V(0.14, 0.05, 0.02), MAT.frame).rotateY(i * Math.PI / 2));
    coupling.rotation.z = Math.PI / 2;
    coupling.position.set(0.25, yc, zc);
    cp.add(coupling);
    K.movers.push((t, dt) => { coupling.rotation.y += dt * 14 * (K.running ? 1 : 0); });
    add("compressor", cp);
    // suction: up from the evaporator and into the impeller eye on the compressor's end (axially); discharge: out
    // of the top of the volute, over the motor and down into the condenser shell. Flanged steel, elbows at bends
    const gas = { color: 0x9aa0a8 }, INSUL = 0x26292d;  // arrows with the gas; the cold suction line insulated (black)
    const xs = -1.55;
    K.group.add(Parts.pipeRun([V(xs, E.y + E.r - 0.05, E.z), V(xs, yc, E.z), V(xs, yc, zc), V(-0.98, yc, zc)], "refrigerant", 0.11, { color: INSUL }));
    label("Suction · insulated", V(xs - 0.1, yc - 0.45, E.z + 0.2), "note");
    if (water) {
      K.group.add(Parts.pipeRun([V(-0.62, yc + 0.44, zc), V(-0.62, yc + 0.72, zc), V(0.3, yc + 0.72, zc), V(0.3, yc + 0.72, Cd.z), V(0.3, Cd.y + Cd.r - 0.05, Cd.z)], "refrigerant", 0.09, gas));
      label("Discharge", V(-0.15, yc + 0.95, zc), "note");
    }
    // motor terminal box where the power conduit lands
    cp.add(box(V(0.6, yc + 0.02, zc - 0.44), V(0.9, yc + 0.26, zc - 0.22), MAT.frame, 0.02));  // on the motor's back
    label("Compressor", V(-0.62, yc + 0.55, zc + 0.2));
    label("Motor", V(0.85, yc + 0.5, zc + 0.2));
    } else {
      // two semi-hermetic screw compressors on the base behind the evaporator: rotor housing, motor end, oil
      // separator; suction from the evaporator's top, discharge up into the coil headers at the far end
      const cp = new THREE.Group(), body = new THREE.MeshStandardMaterial({ color: 0x3d6f9e, metalness: 0.5, roughness: 0.4 });
      for (const x of [-0.75, 0.75]) {
        const sc = new THREE.Group();
        sc.add(Parts.mesh(new THREE.CylinderGeometry(0.24, 0.24, 0.55, 28), body).rotateZ(Math.PI / 2).translateY(-0.2));
        sc.add(Parts.mesh(new THREE.CylinderGeometry(0.2, 0.2, 0.5, 28), body).rotateZ(Math.PI / 2).translateY(0.33));
        sc.add(Parts.mesh(new THREE.CylinderGeometry(0.11, 0.11, 0.45, 20), MAT.skin).translateX(0.05).translateY(0.42));  // oil separator
        sc.add(box(V(0.25, 0.16, -0.12), V(0.45, 0.3, 0.1), MAT.frame, 0.02));  // terminal box
        for (const dx of [-0.35, 0.4]) sc.add(box(V(dx - 0.06, -0.38, -0.14), V(dx + 0.06, -0.24, 0.14), MAT.frame));
        sc.position.set(x, yc, zc);
        cp.add(sc);
        // suction from the evaporator's top to the compressor (insulated), discharge up to the coil headers
        cp.add(Parts.pipeRun([V(x - 0.35, E.y + E.r - 0.04, E.z), V(x - 0.35, E.y + E.r + 0.12, E.z), V(x - 0.35, E.y + E.r + 0.12, zc), V(x - 0.35, yc + 0.2, zc)],
                             "refrigerant", 0.06, { color: 0x26292d, flanges: false }));
        cp.add(Parts.pipeRun([V(x + 0.05, yc + 0.66, zc), V(x + 0.05, 1.3, zc), V(X1 - 0.12, 1.3, zc)], "refrigerant", 0.045, { color: 0xc27a43, flanges: false }));
      }
      add("compressor", cp);
      label("Compressors", V(0, 1.15, zc + 0.1));
    }

    // starter / VFD cabinet on the skid's right end, the control panel on its face; conduit up to the motor
    const CABM = new THREE.MeshStandardMaterial({ color: 0xc9ccd0, metalness: 0.2, roughness: 0.5 });
    const pn = Plant.panel(0.5, 0.6, 0.08);
    if (water) {
      // the starter stands behind the skid (out of the way of the water boxes); the control panel hangs on two
      // brackets off the evaporator's front, at eye height
      const st = new THREE.Group();
      st.add(box(V(X1 - 0.75, 0.12, -1.75), V(X1 - 0.05, 1.85, -1.32), CABM, 0.03));
      st.add(box(V(X1 - 0.75, 0.0, -1.75), V(X1 - 0.05, 0.12, -1.32), MAT.frame));
      st.userData.functional = true;
      add("starter", st);  // the power and current points sit here, where the feed lands
      label("Starter", V(X1 - 0.4, 2.05, -1.3), "note");
      for (const y of [0.55, 1.0]) K.group.add(box(V(X1 - 0.95, y - 0.02, E.z + E.r - 0.05), V(X1 - 0.35, y + 0.02, E.z + E.r + 0.16), MAT.frame));
      pn.position.set(X1 - 0.65, 0.78, E.z + E.r + 0.2);
    } else {  // on the packaged unit's far end, under the coil section, its door facing out
      const st = new THREE.Group();
      st.add(box(V(X1 + 0.1, 0.12, -0.55), V(X1 + 0.5, 1.3, 0.75), CABM, 0.03));
      st.userData.functional = true;
      add("starter", st);
      K.group.add(box(V(X1 + 0.5, 0.55, 0.45), V(X1 + 0.53, 0.75, 0.5), MAT.frame));  // door handle
      pn.rotation.y = Math.PI / 2;
      pn.position.set(X1 + 0.54, 0.75, 0.1);
    }
    add("control_panel", pn);
    // the electrical feed: from the building's distribution (overhead) down into the starter cabinet, and the control
    // wiring from the starter to the control panel
    const CON = { color: 0x8a8f96, markers: false, flanges: false };
    if (water) {
      K.group.add(Parts.pipeRun([V(X1 - 0.2, 3.3, -1.55), V(X1 - 0.2, 1.85, -1.55)], "conduit", 0.04, CON));
      K.group.add(Parts.pipeRun([V(X1 - 0.6, 1.2, -1.32), V(X1 - 0.6, 1.2, -0.9), V(X1 - 0.6, 0.5, -0.9), V(X1 - 0.6, 0.5, E.z + E.r + 0.12)], "conduit", 0.02, CON));
      label("Power feed · 480 V → starter", V(X1 - 0.2, 3.45, -1.55), "note");
      label("Starter → control panel", V(X1 - 0.6, 0.25, E.z + E.r + 0.35), "note");
    } else {
      K.group.add(Parts.pipeRun([V(X1 + 0.3, 3.3, -0.3), V(X1 + 0.3, 1.3, -0.3)], "conduit", 0.04, CON));
      label("Power feed · 480 V", V(X1 + 0.3, 3.45, -0.3), "note");
    }
    // power: rigid conduit up out of the starter cabinet behind the skid, over the condenser and into the terminal
    // box on the motor's back (square bends; it never touches the refrigerant side)
    if (water) K.group.add(Parts.pipeRun([V(X1 - 0.4, 1.85, -1.5), V(X1 - 0.4, yc + 0.14, -1.5), V(0.75, yc + 0.14, -1.5), V(0.75, yc + 0.14, zc - 0.44)],
                                         "conduit", 0.03, { color: 0x8a8f96, markers: false, flanges: false }));

    // pipe stubs: CHW on the left end (leaving on top), CW on the right end
    const xl = X0 - 0.14, xr = X1 + 0.14, top = 3.1;  // the pipes start inside the water boxes (seen in X-ray)
    for (const [x, y, z] of [[X0 - 0.36, E.y + 0.2, E.z], [X0 - 0.36, E.y - 0.22, E.z],
                             ...(water ? [[X1 + 0.36, Cd.y - 0.2, Cd.z], [X1 + 0.36, Cd.y + 0.2, Cd.z]] : [])]) {
      const nz = Parts.mesh(new THREE.CylinderGeometry(0.14, 0.14, 0.05, 24), MAT.flange);  // nozzle flange pair
      nz.rotation.z = Math.PI / 2; nz.position.set(x, y, z); K.group.add(nz);
      const nz2 = nz.clone(); nz2.position.x += x < 0 ? -0.06 : 0.06; K.group.add(nz2);
    }
    const chwPump = sib(/CHW|PCH|SCH/i), cwPump = sib(/^C(ond)?W|CWP/i);
    const flows = {
      chw: [pipe("chw_leaving_pipe", [V(xl, E.y + 0.2, E.z), V(-2.55, E.y + 0.2, E.z), V(-2.55, top, E.z)], "chilled_water"),
            pipe("chw_entering_pipe", [V(xl, E.y - 0.22, E.z), V(-3.25, E.y - 0.22, E.z), V(-3.25, top, E.z)], "chilled_water", { into: true })],
      cw: [],
    };
    navLabel("CHW supply · to building", null, V(-2.55, top + 0.3, E.z));
    label("CHW piping · insulated", V(-2.9, E.y + 0.75, E.z + 0.3), "note");
    navLabel(chwPump ? `CHW return · ${chwPump.label}` : "CHW return", chwPump, V(-3.4, top + 0.65, E.z));
    if (water) {
      flows.cw.push(pipe("cw_entering_pipe", [V(xr, Cd.y - 0.2, Cd.z), V(3.25, Cd.y - 0.2, Cd.z), V(3.25, top, Cd.z)], "condenser_water", { into: true }),
                    pipe("cw_leaving_pipe", [V(xr, Cd.y + 0.2, Cd.z), V(2.6, Cd.y + 0.2, Cd.z), V(2.6, top, Cd.z)], "condenser_water"));
      navLabel(cwPump ? `CW from tower · ${cwPump.label}` : "CW from tower", cwPump, V(3.35, top + 0.65, Cd.z));
      navLabel("CW to tower", null, V(2.55, top + 0.3, Cd.z));
    }
    // isolation valves on the entering pipes
    const iso = (pipeName, part) => {
      const vl = Parts.valve(1, MAT.flange);
      vl.scale.setScalar(1.5);
      add(part, onPipe(pipeName, 0.22, vl));
      return vl;
    };
    const valves = [iso("chw_entering_pipe", "chw_entering_pipe.valve")];
    if (water) valves.push(iso("cw_entering_pipe", "cw_entering_pipe.valve"));

    return K.finish({
      pad: [V(-3.6, top + 0.9, 0), V(3.6, 0, 0)],
      setState: s => {
        const p = s.plant;
        if (!p) return;
        K.running = p.run;
        K.fanSpeed = p.run ? 0.4 + 0.6 * p.plr : 0;
        pn.userData.lamp.userData.set(p.run);
        flows.chw.forEach(f => f.setSpeed(p.run ? 0.9 : 0));
        flows.cw.forEach(f => f.setSpeed(p.run ? 1.0 : 0));
        valves.forEach(vl => vl.userData.setCommand(p.run ? 1 : 0));
      },
    });
  }

  return { build };
})();
