// Steam humidifier serving a duct: build(payload, viewer) -> the model API (see plant.js). Part names match
// anchors.yaml (humidifier).
//   The humidifier boils water into steam in its own cabinet: a gas-fired unit (Carel gaSteam) stands on the floor,
//   a burner and heat exchanger under a stainless tank, the flue up through the roof; an electric unit hangs on the
//   wall, electrodes in a plastic steam cylinder. Its steam hose rises all the way to the dispersion tube (no low
//   points, so condensate runs back), which crosses the duct with its nozzles pointing across the air; a condensate
//   hose returns from the tube. Make-up water in, drain out to an air gap. Downstream, past the absorption distance,
//   the duct high-limit humidistat; the duct humidity sensor further on; the space humidistat on the room wall.
const Humidifier = (() => {
  const { V, MAT, C, box } = Parts;
  const STEEL = new THREE.MeshStandardMaterial({ color: 0xc8ccd1, metalness: 0.8, roughness: 0.28 });
  const CAB = new THREE.MeshStandardMaterial({ color: 0xe2e4e7, metalness: 0.2, roughness: 0.45 });
  const HOSE = new THREE.MeshStandardMaterial({ color: 0x2e3135, metalness: 0.05, roughness: 0.7 });
  const WATER = new THREE.MeshStandardMaterial({ color: 0x4aa3df, transparent: true, opacity: 0.55, roughness: 0.2, depthWrite: false });

  function tube(pts, r, mat) {
    return Parts.mesh(new THREE.TubeGeometry(new THREE.CatmullRomCurve3(pts, false, "centripetal"), 64, r, 10), mat);
  }

  function build(data, viewer) {
    const K = Plant.kit(data, viewer), { add, label, navLabel, pipe, v } = K;
    const gas = !!v.gas, air = LibParts.streams(K, viewer);
    const zw = -0.85;  // the plant-room wall behind the unit
    const wall = box(V(-1.9, 0, zw - 0.05), V(3.6, 3.2, zw), new THREE.MeshStandardMaterial({ color: 0x5f646b, roughness: 0.95 }));
    wall.userData.noExplode = true;
    K.group.add(wall);

    // duct overhead along +x
    // the duct starts right of the cabinet (the flue rises clear of it)
    const x0 = -0.05, x1 = 3.4, yc = 2.6, dw = 0.75, dh = 0.5, zc = -0.4, zF = zc + dw / 2;
    add("duct", LibParts.duct(x0, x1, yc, dw, dh, { zc }));
    K.paths.duct = { pts: [V(x0, yc, zc), V(x1, yc, zc)], r: dh / 2 };

    // cabinet
    const cab = new THREE.Group();
    let W, H, D, cx, cy0, cz;
    if (gas) { W = 1.0; H = 1.6; D = 0.75; cx = -0.75; cy0 = 0.1; cz = zw + D / 2 + 0.02; }
    else { W = 0.5; H = 0.78; D = 0.3; cx = -0.5; cy0 = 1.0; cz = zw + D / 2 + 0.02; }
    const xa = cx - W / 2, xb = cx + W / 2, ya = cy0, yb = cy0 + H, za = cz - D / 2, zb = cz + D / 2;
    if (gas) cab.add(box(V(xa + 0.04, 0, za + 0.04), V(xb - 0.04, cy0, zb - 0.04), MAT.frame));               // plinth
    cab.add(box(V(xa, ya, za), V(xb, yb, za + 0.02), CAB), box(V(xa, ya, za), V(xa + 0.02, yb, zb), CAB),        // back, sides
            box(V(xb - 0.02, ya, za), V(xb, yb, zb), CAB), box(V(xa, yb - 0.02, za), V(xb, yb, zb), CAB), box(V(xa, ya, za), V(xb, ya + 0.02, zb), CAB));
    cab.add(Parts.cover(box(V(xa, ya, zb - 0.02), V(xb, yb, zb), CAB, 0.006)));                                     // front panel
    if (gas) {
      // stainless boiling tank, water in its lower part, the heat exchanger's fire tubes through the water; the
      // burner and its combustion fan below
      const ty0 = ya + 0.62, ty1 = yb - 0.12;
      cab.add(box(V(xa + 0.08, ty0, za + 0.08), V(xb - 0.08, ty1, zb - 0.1), STEEL));
      const wtr = box(V(xa + 0.1, ty0 + 0.02, za + 0.1), V(xb - 0.1, ty0 + (ty1 - ty0) * 0.55, zb - 0.12), WATER);
      wtr.castShadow = false; cab.add(wtr);
      for (let i = 0; i < 4; i++) cab.add(LibParts.rod(V(xa + 0.12, ty0 + 0.08 + i * 0.07, cz - 0.02), V(xb - 0.12, ty0 + 0.08 + i * 0.07, cz - 0.02), 0.022, MAT.trim));
      cab.add(box(V(xa + 0.15, ya + 0.3, za + 0.15), V(xb - 0.15, ya + 0.5, zb - 0.15), MAT.frame));  // burner
      cab.add(box(V(xa + 0.2, ya + 0.5, za + 0.2), V(xb - 0.2, ya + 0.53, zb - 0.2), new THREE.MeshStandardMaterial({ color: 0x3a7bff, emissive: 0x3a7bff, emissiveIntensity: 1.2 })));
      const fan = Parts.mesh(new THREE.CylinderGeometry(0.11, 0.11, 0.14, 24), MAT.frame);  // combustion air fan
      fan.rotation.x = Math.PI / 2; fan.position.set(xa + 0.2, ya + 0.16, cz);
      cab.add(fan);
    } else {
      // steam cylinder (white plastic) with its electrodes; the water in it
      const cyl = Parts.mesh(new THREE.CylinderGeometry(0.1, 0.1, H * 0.62, 24), new THREE.MeshStandardMaterial({ color: 0xf2f3f4, transparent: true, opacity: 0.6, roughness: 0.3, depthWrite: false }));
      cyl.position.set(cx - 0.06, ya + H * 0.45, cz);
      cab.add(cyl);
      const wtr = Parts.mesh(new THREE.CylinderGeometry(0.094, 0.094, H * 0.34, 24), WATER);
      wtr.position.set(cx - 0.06, ya + H * 0.31, cz); wtr.castShadow = false; cab.add(wtr);
      for (let i = 0; i < 3; i++) cab.add(LibParts.rod(V(cx - 0.1 + i * 0.04, ya + H * 0.2, cz), V(cx - 0.1 + i * 0.04, ya + H * 0.74, cz), 0.006, MAT.trim));
    }
    const plate = Parts.plate(gas ? "GAS-FIRED STEAM\nHUMIDIFIER" : "ELECTRODE STEAM\nHUMIDIFIER", gas ? 0.3 : 0.2, gas ? 0.09 : 0.06);
    plate.position.set(cx, ya + H * 0.22, zb + 0.003);
    cab.add(plate);
    add("cabinet", cab);

    // controller: the display and keypad on the front panel
    const ctl = LibParts.enclosure(gas ? 0.26 : 0.18, gas ? 0.18 : 0.13, 0.03);
    ctl.position.set(cx + W * 0.18, yb - (gas ? 0.22 : 0.14), zb + 0.016);
    add("controller", ctl);

    // dispersion tube across the duct, entering through the front wall, nozzles pointing up across the air
    const xd = 0.55, yd = yc - 0.06, dt = new THREE.Group();
    dt.add(LibParts.rod(V(xd, yd, zc - dw / 2 + 0.05), V(xd, yd, zF + 0.1), 0.038, STEEL));
    dt.add(box(V(xd - 0.07, yd - 0.07, zF + 0.002), V(xd + 0.07, yd + 0.07, zF + 0.014), STEEL));  // mounting plate on the duct wall
    for (let z = zc - dw / 2 + 0.1; z < zF - 0.04; z += 0.08) dt.add(Parts.mesh(new THREE.CylinderGeometry(0.007, 0.007, 0.05, 6), STEEL).translateX(xd).translateY(yd + 0.045).translateZ(z));
    add("dispersion_tube", dt);

    // steam hose: rising all the way from the cabinet top to the tube's inlet; condensate hose back down
    const top = V(cx + W * 0.25, yb, cz + 0.05), inlet = V(xd, yd, zF + 0.1);
    const hosePts = [top, V(top.x, yb + 0.12, top.z)];
    const a = V(top.x + 0.06, yb + 0.22, top.z + 0.05), b = V(xd, yd - 0.1, zF + 0.24);  // a straight climb, no low point
    for (let i = 0; i <= 6; i++) hosePts.push(a.clone().lerp(b, i / 6));
    hosePts.push(V(xd, yd - 0.02, zF + 0.17), inlet);
    const sh = new THREE.Group();
    sh.add(tube(hosePts, gas ? 0.03 : 0.022, HOSE));
    sh.add(tube([V(xd + 0.03, yd - 0.03, zF + 0.1), V(xd + 0.12, yd - 0.3, zF + 0.15), V(top.x + 0.12, yb + 0.18, top.z + 0.1), V(top.x + 0.12, yb, top.z + 0.1)], 0.007, HOSE));
    add("steam_hose", sh);
    const steam = Parts.particles(hosePts, 0xf2f4f6, { size: 0.016, spacing: 0.08 });
    K.group.add(steam.mesh);
    K.water.push(steam);

    // high-limit humidistat on the duct, past the absorption distance; space humidistat on the room wall
    const hl = Parts.sensor("humidity", { probe: dh / 2 });
    hl.position.set(1.9, yc + dh / 2, zc);
    add("high_limit", hl);
    const sp = new THREE.Group();
    sp.add(box(V(-0.06, -0.08, 0), V(0.06, 0.08, 0.03), C.sensor, 0.01));
    for (let i = 0; i < 4; i++) sp.add(box(V(-0.04, -0.05 + i * 0.025, 0.03), V(0.04, -0.043 + i * 0.025, 0.034), MAT.seam));
    sp.position.set(xa - 0.45, 1.5, zw);
    add("space_sensor", sp);

    // water in, drain out: make-up water from the left to the fill valve; drain from the bottom to an air gap
    const wy = gas ? ya + 0.25 : ya + 0.08, dy = gas ? ya + 0.08 : ya + 0.02;
    pipe("water_supply", [V(xa, wy, cz + 0.12), V(xa - 0.3, wy, cz + 0.12), V(xa - 0.3, 0.05, cz + 0.12)], "water", { r: 0.016, into: true, markers: false });
    pipe("drain", [V(xa + 0.15, dy, zb), V(xa + 0.15, dy, zb + 0.25), V(xa + 0.15, 0.12, zb + 0.25)], "water", { r: 0.022, markers: false });
    const funnel = Parts.mesh(new THREE.CylinderGeometry(0.07, 0.03, 0.08, 16, 1, true), MAT.trim);
    funnel.position.set(xa + 0.15, 0.05, zb + 0.25); K.group.add(funnel);
    navLabel("Make-up water", null, V(xa - 0.3, 0.3, cz + 0.2));
    navLabel("Drain (air gap)", null, V(xa + 0.15, 0.32, zb + 0.4));
    if (gas) {
      // flue up through the ceiling; gas line in from the floor
      const fl = new THREE.Group(), fx = cx - W * 0.25;
      fl.add(LibParts.rod(V(fx, yb, cz - 0.1), V(fx, 3.3, cz - 0.1), 0.065, new THREE.MeshStandardMaterial({ color: 0x8c9097, metalness: 0.7, roughness: 0.35 })));
      add("flue", fl);
      K.group.add(Parts.pipeRun([V(xb + 0.25, 0.05, cz), V(xb + 0.25, ya + 0.4, cz), V(xb, ya + 0.4, cz)], "gas", 0.02, { color: 0xe3b52b, flanges: false }));
      navLabel("Gas", null, V(xb + 0.4, ya + 0.6, cz));
      navLabel("Flue", null, V(fx, 3.15, cz + 0.1));
    }

    air.add("supply", [V(x0 - 0.5, yc, zc), V(x1 + 0.5, yc, zc)], { size: 0.5, spacing: 0.38, groups: 2, gap: 0.12 });
    navLabel("Air in", null, V(x0 - 0.1, yc + dh / 2 + 0.3, zc));
    navLabel("Humidified air", null, V(x1 - 0.2, yc + dh / 2 + 0.3, zc));
    label(gas ? "Gas-fired steam humidifier" : "Electric steam humidifier", V(cx, yb + 0.35, zb + 0.3));
    label("Absorption distance: steam must be absorbed before the high limit", V((xd + 1.9) / 2 + 0.2, yc - dh / 2 - 0.15, zF + 0.05), "note");

    return K.finish({
      pad: [V(-2.0, 0, 0), V(3.7, 3.3, 0)],
      update: air.update,
      applyTheme: air.theme,
      setState: s => {
        const run = s.ahu ? s.ahu.run : true;
        const dem = LibParts.slotValue(data, s, "demand");
        const f = run ? Math.max(0, Math.min(1, (dem ?? 35) / 100)) : 0;
        steam.setSpeed(f > 0.02 ? 0.3 + f : 0);
        air.set(run, 1.1);
        ctl.userData.lamp?.userData.set(run && f > 0.02);
      },
    });
  }

  return { build };
})();
