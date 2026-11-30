// Parametric exhaust fan: build(payload, viewer) -> the model API (see plant.js). Part names match anchors.yaml.
//   Roof (variant.roof): exhaust duct up through the roof deck into a curb, backdraft damper in the duct, an upblast
//   centrifugal fan in a cut-away windband, motor beside it, starter / disconnect and (with speed points) a VFD.
//   Inline (variant.inline): horizontal duct with an inline centrifugal fan in a cut-away casing, damper downstream.
//   The wheel turns with the simulated fan, the inlet ring glows with its status, chevrons show the exhaust air.
const ExhaustFan = (() => {
  const { V, MAT, C, box, flow } = Parts;
  const DECK = new THREE.MeshStandardMaterial({ color: 0x9a9da2, metalness: 0.05, roughness: 0.9 });
  const BAND = new THREE.MeshStandardMaterial({ color: 0xb4b9be, metalness: 0.55, roughness: 0.52, side: THREE.DoubleSide });  // spun aluminium

  // Open vertical cylinder from y0 to y1, its front (towards +z, the hero camera) cut away.
  function band(r, y0, y1, cut = 0.9) {
    const g = new THREE.Group();
    const m = Parts.mesh(new THREE.CylinderGeometry(r, r, y1 - y0, 56, 1, true, cut, Math.PI * 2 - 2 * cut), BAND);
    m.position.y = (y0 + y1) / 2;
    g.add(m);
    const c = Parts.mesh(new THREE.CylinderGeometry(r, r, y1 - y0, 24, 1, true, -cut, 2 * cut), BAND);  // closed front
    c.position.y = (y0 + y1) / 2;
    g.add(Parts.cover(c));
    for (const y of [y0, y1]) {
      const rim = Parts.mesh(new THREE.TorusGeometry(r, 0.025, 8, 56, Math.PI * 2 - 2 * cut), MAT.trim);
      rim.rotation.x = Math.PI / 2;
      rim.rotation.z = -Math.PI / 2 + cut;
      rim.position.y = y;
      g.add(rim);
    }
    return g;
  }

  // Starter / disconnect: a grey box with a rotary handle and a status lamp.
  function starter() {
    const g = new THREE.Group();
    g.add(box(V(-0.18, -0.24, -0.08), V(0.18, 0.24, 0.08), new THREE.MeshStandardMaterial({ color: 0xc9ccd0, roughness: 0.5 }), 0.02));
    const h = Parts.mesh(new THREE.CylinderGeometry(0.05, 0.05, 0.04, 16), new THREE.MeshStandardMaterial({ color: 0xd23b2f, roughness: 0.5 }));
    h.rotation.x = Math.PI / 2;
    h.position.set(0, -0.05, 0.1);
    g.add(h);
    const l = Plant.lamp(0.03);
    l.position.set(0, 0.14, 0.1);
    g.add(l);
    g.userData.lamp = l;
    return g;
  }

  function stand(x, z, y1) {  // unistrut stand for a drive or starter on the roof
    const g = new THREE.Group();
    for (const dx of [-0.16, 0.16]) g.add(box(V(x + dx - 0.02, 1.4, z - 0.02), V(x + dx + 0.02, y1, z + 0.02), MAT.frame));
    return g;
  }

  function build(data, viewer) {
    const K = Plant.kit(data, viewer), { add, label, v } = K;
    const streams = [];
    const stream = (key, pts, opts) => { const f = flow(pts, viewer.theme().air[key], opts); f.key = key; streams.push(f); K.group.add(f.mesh); return f; };
    let fan, damper, lampOf = [], extra = {};

    if (v.inline) {
      // --- inline: duct along x through a fan casing ---------------------------------------------------
      const yc = 2.2, dw = 0.7, dh = 0.6, x0 = -2.6, x1 = 2.6, cx0 = -0.6, cx1 = 0.6, CH = 1.05, CD = 1.05;
      const dg = new THREE.Group();
      dg.add(Parts.duct(V(x0, yc, 0), V(cx0, yc, 0), dw, dh));
      dg.add(Parts.duct(V(cx1, yc, 0), V(x1, yc, 0), dw, dh));
      add("duct", dg);
      K.paths.duct = { pts: [V(x0, yc, 0), V(x1, yc, 0)], r: dh / 2 };
      const cs = VAV.casing(cx0, cx1, yc - CH / 2, yc + CH / 2, CD);
      add("housing", cs.group);
      extra.front = cs.front;
      const f = Parts.fan({ r: 0.34, width: 0.36, housing: [0.86, 0.86, 0.6] });
      f.group.rotation.y = -Math.PI / 2;  // shaft along x, inlet facing the incoming air
      f.group.position.set(0, yc, 0);
      add("fan", f.group);
      fan = f;
      const mot = Parts.motor(0.42, 0.15);
      mot.rotation.y = Math.PI / 2;
      mot.position.set(0, yc + CH / 2 + 0.2, -0.15);
      K.group.add(mot);
      // hangers to the structure above
      for (const x of [x0 + 0.3, cx0 - 0.3, cx1 + 0.3, x1 - 0.3]) K.group.add(box(V(x - 0.012, yc + dh / 2, -0.012), V(x + 0.012, yc + 1.3, 0.012), MAT.trim));
      const dm = Parts.damper(dw - 0.06, dh - 0.06, { stack: "y", open: 0.8 });
      dm.position.set(1.5, yc, 0);
      add("damper", dm);
      damper = dm;
      add("curb", new THREE.Group());  // no curb indoors: an empty part keeps the anchor list honest
      stream("return", [V(x0 - 1.0, yc, dw / 2 + 0.05), V(x1 + 0.4, yc, dw / 2 + 0.05)], { size: 0.6, spacing: 0.36, groups: 2, gap: 0.12 });
      label("Exhaust air", V(x0 + 0.2, yc + 0.75, 0.3));
      label("To outside", V(x1 + 0.2, yc + 0.75, 0.3));
      // drive and starter on the wall behind
      const wall = box(V(-1.8, 0.2, -1.0), V(1.8, 1.9, -0.92), new THREE.MeshStandardMaterial({ color: 0xc9ccd1, roughness: 0.85 }), 0.01);
      K.group.add(wall);
      const st = starter();
      st.position.set(-0.9, 1.15, -0.84);
      add("controller", st);
      K.group.add(Parts.pipeRun([V(-0.9, 1.9, -0.86), V(-0.9, 1.39, -0.86)], "conduit", 0.02, { color: 0x8a8f96, markers: false, flanges: false }));  // the feed into the disconnect
      lampOf.push(st.userData.lamp);
      if (v.vfd) {
        const d = Parts.vfd();
        d.position.set(0.6, 1.15, -0.82);
        add("fan.vfd", d);
      }
      label("Exhaust fan (inline)", V(0, yc + CH / 2 + 0.75, 0.3));
      extra.pad = [V(x0 - 1.0, 0, 0), V(x1 + 0.6, yc + 1.4, 0)];
    } else {
      // --- roof: duct up through the deck into the curb, upblast fan on top ----------------------------
      const yDeck = 1.4, yCurb = 2.0, dw = 0.85;
      // the roof deck with the opening the curb stands over
      const o = 0.5;
      for (const [a, b] of [[V(-2.6, yDeck - 0.22, -1.8), V(2.6, yDeck, -o)], [V(-2.6, yDeck - 0.22, o), V(2.6, yDeck, 1.8)],
                            [V(-2.6, yDeck - 0.22, -o), V(-o, yDeck, o)], [V(o, yDeck - 0.22, -o), V(2.6, yDeck, o)]]) {
        const d = box(a, b, DECK, 0.01);
        d.receiveShadow = true;
        K.group.add(Parts.fabric(d));
      }
      const dg = new THREE.Group();
      dg.add(Parts.duct(V(0, 0.15, 0), V(0, yDeck - 0.22, 0), dw, dw));
      add("duct", dg);
      K.paths.duct = { pts: [V(0, 0.15, 0), V(0, yCurb, 0)], r: dw / 2 };
      const curb = new THREE.Group();
      for (const [a, b] of [[V(-0.62, yDeck, -0.62), V(0.62, yCurb, -0.52)], [V(-0.62, yDeck, 0.52), V(0.62, yCurb, 0.62)],
                            [V(-0.62, yDeck, -0.52), V(-0.52, yCurb, 0.52)], [V(0.52, yDeck, -0.52), V(0.62, yCurb, 0.52)]]) curb.add(box(a, b, MAT.skin, 0.01));
      curb.add(box(V(-0.66, yDeck, -0.66), V(0.66, yDeck + 0.2, 0.66), new THREE.MeshStandardMaterial({ color: 0x2e3135, roughness: 0.95 }), 0.01));  // membrane flashing up the curb
      curb.add(box(V(-0.7, yCurb - 0.04, -0.7), V(0.7, yCurb, 0.7), MAT.trim, 0.01));
      add("curb", curb);
      // backdraft damper across the top of the curb (its blades stay solid in X-ray), its actuator on the curb's side
      // with the linkage through the wall
      const dm = Parts.damper(dw + 0.12, dw + 0.12, { stack: "x", open: 0.8 });
      dm.position.set(0, yCurb - 0.1, 0);
      dm.userData.functional = true;
      dm.add(box(V(0.63, -0.09, -0.12), V(0.75, 0.09, 0.12), C.actuator, 0.015));
      dm.add(Parts.mesh(new THREE.CylinderGeometry(0.012, 0.012, 0.3, 8), MAT.trim).rotateZ(Math.PI / 2).translateY(-0.5));
      add("damper", dm);
      label("Backdraft damper", V(1.05, yCurb - 0.25, 0.3));
      damper = dm;
      // fan: shaft vertical, inlet facing down into the curb
      // backward-inclined wheel turning in the windband over a spun inlet cone, its shaft up to the drive
      const f = Parts.fan({ r: 0.42, width: 0.32, housing: false });
      // spun-aluminium wheel: its blades light, so they read against the dark back plate (and in X-ray)
      f.wheel.traverse(o => { if (o.isInstancedMesh) { o.material.color.set(0xc9ced4); o.material.emissiveIntensity = 0.6; } });
      f.group.rotation.x = Math.PI / 2;
      f.group.position.set(0, yCurb + 0.42, 0);
      const cone = Parts.mesh(new THREE.LatheGeometry([new THREE.Vector2(0.5, 0), new THREE.Vector2(0.44, 0.06), new THREE.Vector2(0.37, 0.16), new THREE.Vector2(0.35, 0.24)], 40), BAND);
      cone.rotation.x = -Math.PI / 2;  // in the fan's frame: up the shaft is -z
      cone.position.z = 0.42;
      f.group.add(cone);
      f.group.add(Parts.mesh(new THREE.CylinderGeometry(0.03, 0.03, 0.5, 12), MAT.trim).rotateX(Math.PI / 2).translateY(-0.35));
      add("fan", f.group);
      fan = f;
      const housing = band(0.78, yCurb + 0.3, yCurb + 1.25);
      // aluminium base shroud over the curb, flared windband top with a drain gutter, bird screen across the outlet
      housing.add(box(V(-0.74, yCurb, -0.74), V(0.74, yCurb + 0.06, 0.74), BAND, 0.015));
      const skirt = Parts.mesh(new THREE.CylinderGeometry(0.8, 0.74 * Math.SQRT2 * 0.98, 0.26, 4, 1, true, Math.PI / 4), BAND);
      skirt.position.y = yCurb + 0.18;
      housing.add(skirt);
      const flare = Parts.mesh(new THREE.LatheGeometry([new THREE.Vector2(0.78, 0), new THREE.Vector2(0.82, 0.1), new THREE.Vector2(0.92, 0.2), new THREE.Vector2(0.96, 0.24)], 48), BAND);
      flare.position.y = yCurb + 1.25;
      housing.add(flare);
      const gut = Parts.mesh(new THREE.TorusGeometry(0.8, 0.035, 8, 48), BAND);
      gut.rotation.x = Math.PI / 2; gut.position.y = yCurb + 0.34;
      housing.add(gut);
      for (let i = 1; i <= 4; i++) housing.add(Parts.mesh(new THREE.TorusGeometry(0.19 * i, 0.006, 6, 40), MAT.frame).rotateX(Math.PI / 2).translateZ(-(yCurb + 1.42)));
      for (let i = 0; i < 6; i++) { const bar = new THREE.Group(); bar.add(box(V(-0.006, yCurb + 1.415, 0), V(0.006, yCurb + 1.425, 0.94), MAT.frame)); bar.rotation.y = i * Math.PI / 3; housing.add(bar); }
      add("housing", housing);
      // the fan shaft in two bearings on a pair of bars across the windband; its pulley belted to the motor's through
      // a belt tube in the windband wall
      const yd = yCurb + 0.98;
      for (const z of [-0.09, 0.09]) K.group.add(box(V(-0.78, yd - 0.1, z - 0.02), V(0.78, yd - 0.06, z + 0.02), MAT.frame));
      for (const y of [yd - 0.13, yd - 0.03]) { const br = Parts.mesh(new THREE.CylinderGeometry(0.06, 0.06, 0.05, 16), MAT.flange); br.position.set(0, y, 0); K.group.add(br); }
      for (const [x, z, r] of [[0, 0, 0.11], [1.0, -0.1, 0.07]]) { const pl = Parts.mesh(new THREE.CylinderGeometry(r, r, 0.05, 20), MAT.trim); pl.position.set(x, yd + 0.04, z); K.group.add(pl); }
      K.group.add(box(V(-0.15, yd, -0.25), V(1.1, yd + 0.09, 0.15), new THREE.MeshStandardMaterial({ color: 0xd8b13a, roughness: 0.55 }), 0.02));  // belt guard
      // motor in a weather hood on the side of the windband
      const mot = Parts.motor(0.45, 0.16);
      mot.rotation.x = Math.PI / 2;
      mot.position.set(1.0, yCurb + 0.62, -0.1);
      K.group.add(mot);
      K.group.add(box(V(0.76, yCurb + 0.36, -0.3), V(1.02, yCurb + 0.4, 0.1), MAT.frame));
      const hood = new THREE.Group();
      hood.add(box(V(0.8, yCurb + 0.4, -0.38), V(1.28, yCurb + 1.02, 0.18), BAND, 0.04));
      hood.name = "motor_hood";
      K.group.add(Parts.cover(hood));
      stream("return", [V(0, 0.2, dw / 2 + 0.05), V(0, yCurb + 0.2, dw / 2 + 0.05)], { size: 0.55, spacing: 0.3, groups: 2, gap: 0.11, normal: V(0, 0, 1) });
      stream("return", [V(0, yCurb + 0.7, 0.55), V(0, yCurb + 2.3, 0.55)], { size: 0.65, spacing: 0.32, groups: 2, gap: 0.12, normal: V(0, 0, 1) });
      label("Exhaust air", V(0.75, 0.6, 0.6));
      label("Discharge", V(0, yCurb + 2.55, 0.5));
      // the disconnect on the curb's face; a drive (when there is one) on a stand on the roof
      const st = starter();
      st.position.set(-0.3, yDeck + 0.33, 0.74);
      add("controller", st);
      lampOf.push(st.userData.lamp);
      if (v.vfd) {
        K.group.add(stand(1.7, -0.9, 2.4));
        const d = Parts.vfd();
        d.position.set(1.7, 2.2, -0.82);
        add("fan.vfd", d);
      }
      // power: liquid-tight conduit from the starter down its stand, across the deck on pipe supports, up into the
      // motor's junction box under the hood (and through the drive when there is one)
      const lt = new THREE.MeshStandardMaterial({ color: 0x3a3d42, roughness: 0.6 });
      const jb = box(V(1.04, yCurb + 0.38, 0.12), V(1.2, yCurb + 0.52, 0.24), MAT.skin, 0.01);
      K.group.add(jb);
      const ys = yDeck + 0.33;  // out of the disconnect's side, along the curb face and up into the motor's junction box
      const runs = v.vfd ? [[V(-0.12, ys, 0.74), V(1.4, ys, 0.74), V(1.7, ys, 0.2), V(1.7, 1.96, -0.7)],
                            [V(1.7, 1.96, -0.7), V(1.7, yDeck + 0.12, -0.6), V(1.12, yDeck + 0.12, 0.18), V(1.12, yCurb + 0.38, 0.18)]]
                         : [[V(-0.12, ys, 0.74), V(0.85, ys, 0.74), V(1.12, ys, 0.4), V(1.12, yCurb + 0.38, 0.18)]];
      for (const pts of runs) {
        K.group.add(Parts.mesh(new THREE.TubeGeometry(new THREE.CatmullRomCurve3(pts, false, "catmullrom", 0.05), 48, 0.022, 8), lt));
        for (let i = 1; i < pts.length - 1; i++) if (Math.abs(pts[i].y - (yDeck + 0.12)) < 0.01)  // supports on the deck
          K.group.add(box(V(pts[i].x - 0.06, yDeck, pts[i].z - 0.05), V(pts[i].x + 0.06, yDeck + 0.1, pts[i].z + 0.05), MAT.frame, 0.01));
      }
      // the feed: up from the building's panel below, through a roof penetration into the disconnect's bottom
      K.group.add(Parts.mesh(new THREE.TubeGeometry(new THREE.CatmullRomCurve3([V(-0.3, yDeck - 0.9, 0.9), V(-0.3, yDeck + 0.05, 0.9), V(-0.3, yDeck + 0.07, 0.76), V(-0.3, ys - 0.24, 0.76)], false, "catmullrom", 0.05), 32, 0.022, 8), lt));
      label("Power feed", V(-0.75, yDeck - 0.55, 0.9), "note");
      label("Exhaust fan (roof)", V(-1.55, yCurb + 1.0, 0.3));
      extra.pad = [V(-2.6, 0, 0), V(2.6, yCurb + 2.6, 0)];
    }

    // Nothing drawn for an optional part with no point (a VFD the source doesn't have): give the anchor a stand-in so
    // the anchor list stays complete, without geometry.
    for (const name of ["fan.vfd"]) if (!K.parts[name]) add(name, new THREE.Group());

    return K.finish({
      front: extra.front,
      pad: extra.pad,
      update: (t, dt) => {
        streams.forEach(s => s.update(t, dt));
        fan.wheel.rotation.z -= dt * 9 * (fan.speed || 0);
      },
      setState: s => {
        const f = s.ahu?.fan?.exhaust;
        if (!f) return;
        fan.speed = f.run ? f.speed / 100 : 0;
        fan.setStatus(f.run ? "on" : "off");
        damper.userData.setOpen(f.run ? 0.9 : 0.05);
        lampOf.forEach(l => l.userData.set(f.run));
        streams.forEach(st => { st.setSpeed(f.run ? 1.3 * f.speed / 100 : 0); st.setActive(f.run); });
      },
      applyTheme: P => streams.forEach(st => st.setColor(P.air[st.key])),
    });
  }

  return { build };
})();
