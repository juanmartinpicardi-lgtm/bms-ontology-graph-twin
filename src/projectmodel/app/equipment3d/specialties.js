// Hydronic specialties and water treatment: build(payload, viewer) -> the model API (see plant.js). Part names match
// anchors.yaml (hydronic_specialty, water_treatment). Pipes are plain water (grey): the schedules do not say which
// loop a specialty is on.
const Vessels = (() => {
  const { V, MAT } = Parts;
  const PAINT = new THREE.MeshStandardMaterial({ color: 0x737a83, metalness: 0.45, roughness: 0.45, side: THREE.DoubleSide });

  // A vertical vessel: straight shell from y0 to y1 at (x, z), radius R, dished heads (2:1 ellipsoidal). The shell's
  // front half (+z) is a cover, so X-ray shows what is inside.
  function vessel(x, z, y0, y1, R, mat = PAINT) {
    const g = new THREE.Group(), h = y1 - y0;
    const back = Parts.mesh(new THREE.CylinderGeometry(R, R, h, 40, 1, true, Math.PI / 2, Math.PI), mat);
    const front = Parts.mesh(new THREE.CylinderGeometry(R, R, h, 40, 1, true, -Math.PI / 2, Math.PI), mat);
    for (const m of [back, front]) m.position.set(x, (y0 + y1) / 2, z);
    g.add(back, Parts.cover(front));
    for (const [y, top] of [[y1, true], [y0, false]]) {
      const head = Parts.mesh(new THREE.SphereGeometry(R, 40, 12, 0, Math.PI * 2, top ? 0 : Math.PI / 2, Math.PI / 2), mat);
      head.scale.y = 0.5;
      head.position.set(x, y, z);
      g.add(head);
      const seam = Parts.mesh(new THREE.TorusGeometry(R + 0.003, 0.008, 6, 40), MAT.seam);  // girth weld
      seam.rotation.x = Math.PI / 2; seam.position.set(x, y, z);
      g.add(seam);
    }
    return g;
  }

  // A short stub nozzle with a flange, from a to b.
  function nozzle(a, b, r) {
    const g = new THREE.Group();
    g.add(LibParts.rod(a, b, r, PAINT));
    const f = Parts.mesh(new THREE.CylinderGeometry(r * 1.6, r * 1.6, 0.03, 24), MAT.flange);
    f.quaternion.setFromUnitVectors(V(0, 1, 0), b.clone().sub(a).normalize());
    f.position.copy(b);
    g.add(f);
    return g;
  }

  // A ball valve with a lever handle and hose-end cap (a blowdown or drain), pointing down from p.
  function blowdown(p, r = 0.02) {
    const g = new THREE.Group();
    g.add(LibParts.rod(p, p.clone().add(V(0, -0.16, 0)), r, Parts.C.brass));
    g.add(Parts.mesh(new THREE.SphereGeometry(r * 1.8, 14, 10), Parts.C.brass).translateX(p.x).translateY(p.y - 0.08).translateZ(p.z));
    g.add(Parts.box(V(p.x - 0.005, p.y - 0.09, p.z), V(p.x + 0.005, p.y - 0.07, p.z + 0.14), new THREE.MeshStandardMaterial({ color: 0xd6493f, roughness: 0.5 })));
    g.add(Parts.mesh(new THREE.CylinderGeometry(r * 1.3, r * 1.3, 0.04, 12), MAT.trim).translateX(p.x).translateY(p.y - 0.18).translateZ(p.z));
    return g;
  }

  // An automatic float air vent: a small brass body with a cap, on a stub up from p.
  function airVent(p, s = 1) {
    const g = new THREE.Group();
    g.add(LibParts.rod(p, p.clone().add(V(0, 0.1 * s, 0)), 0.015 * s, Parts.C.brass));
    g.add(Parts.mesh(new THREE.CylinderGeometry(0.04 * s, 0.04 * s, 0.11 * s, 20), Parts.C.brass).translateX(p.x).translateY(p.y + 0.15 * s).translateZ(p.z));
    g.add(Parts.mesh(new THREE.CylinderGeometry(0.012 * s, 0.012 * s, 0.04 * s, 10), MAT.frame).translateX(p.x).translateY(p.y + 0.22 * s).translateZ(p.z));
    return g;
  }

  function helix(x, z, yA, yB, r, turns) {
    const pts = [];
    for (let i = 0; i <= turns * 20; i++) {
      const t = i / (turns * 20), a = t * turns * Math.PI * 2;
      pts.push(V(x + Math.sin(a) * r, yA + (yB - yA) * t, z + Math.cos(a) * r));
    }
    return pts;
  }

  return { PAINT, vessel, nozzle, blowdown, airVent, helix };
})();

// Hydronic specialty, by kind (from the model):
//   air_separator: a tangential air separator (B&G Rolairtrol CRS). The inlet and outlet nozzles meet the shell
//     tangentially on opposite sides, so the water spins in a vortex; the air gathers in the calm centre, rises and
//     leaves through the vent connection on top. Blowdown at the bottom.
//   air_dirt_separator: an inline air-and-dirt separator (Taco 4900). Inlet and outlet on one axis; a coalescing
//     medium fills the body (microbubbles cling, merge, rise to the vent on top; dirt drops into the collection
//     chamber below, flushed through the blowdown valve).
//   expansion_tank: a bladder expansion tank (Taco CA, B&G D-V). A vertical tank on a ring base; the system water
//     enters a bladder through the bottom connection; the air charge above the bladder, set through the charge valve
//     on top, takes up the water's expansion.
const HydronicSpecialty = (() => {
  const { V, MAT, C } = Parts;
  const { vessel, nozzle, blowdown, airVent, helix } = Vessels;

  function build(data, viewer) {
    const K = Plant.kit(data, viewer), { add, label, navLabel, pipe, v } = K;
    const kind = v.kind || "air_separator";
    const flows = [];
    let pad;

    if (kind === "expansion_tank") {
      const R = 0.3, y0 = 0.42, y1 = 1.45, vs = new THREE.Group();
      vs.add(vessel(0, 0, y0, y1, R));
      // ring base with a cut-out at the front for the system connection
      const ring = Parts.mesh(new THREE.CylinderGeometry(R * 0.86, R * 0.86, y0 - 0.02, 40, 1, true, 0.35, Math.PI * 2 - 0.7), Vessels.PAINT);
      ring.position.set(0, (y0 - 0.02) / 2, 0);
      vs.add(ring);
      vs.add(Parts.plate("EXPANSION TANK\nASME · BLADDER", 0.24, 0.08).translateY((y0 + y1) / 2 + 0.15).translateZ(R + 0.003));
      add("vessel", vs);
      // bladder: hangs from the bottom connection, filled with system water; the air charge is above and around it
      const prof = [new THREE.Vector2(0.03, y0 - R * 0.48), new THREE.Vector2(0.045, y0 - R * 0.35)];
      for (let i = 0; i <= 16; i++) {  // a teardrop up from the neck, sealed on the bottom nozzle
        const t = i / 16, a = t * Math.PI;
        prof.push(new THREE.Vector2(Math.max(t < 0.5 ? 0.045 : 0, R * 0.9 * Math.sin(a) * (t < 0.5 ? 0.6 + 0.8 * t : 1)), y0 - R * 0.3 + t * (y1 - y0) * 0.75));
      }  // closed at the top
      const bl = Parts.mesh(new THREE.LatheGeometry(prof, 32), new THREE.MeshStandardMaterial({ color: 0x2b2d31, roughness: 0.8, transparent: true, opacity: 0.55, depthWrite: false, side: THREE.DoubleSide }));
      const bg = new THREE.Group();
      bg.add(bl);
      add("bladder", bg);
      // charge valve (Schrader) on the top head
      const cv = new THREE.Group();
      cv.add(LibParts.rod(V(0, y1 + R * 0.5, 0), V(0, y1 + R * 0.5 + 0.07, 0), 0.012, C.brass));
      cv.add(Parts.mesh(new THREE.CylinderGeometry(0.016, 0.016, 0.03, 12), MAT.frame).translateY(y1 + R * 0.5 + 0.085));
      add("charge_valve", cv);
      // system connection: down from the bottom head through the base, out to the system
      const r = 0.035;
      flows.push(pipe("inlet_pipe", [V(0, y0 - R * 0.5, 0), V(0, 0.14, 0), V(0, 0.14, 0.45), V(1.4, 0.14, 0.45)], "water", { r }));
      navLabel("To the system (pump suction)", null, V(1.2, 0.42, 0.5));
      label("Air charge (precharge) above the bladder", V(-0.75, y1 - 0.1, 0.3), "note");
      label("Expansion tank", V(0, y1 + 0.45, 0.2));
      pad = [V(-1.1, 0, 0), V(1.6, y1 + 0.6, 0)];
    } else {
      const ad = kind === "air_dirt_separator", R = ad ? 0.17 : 0.18, y0 = ad ? 0.35 : 0.45, y1 = ad ? 1.55 : 1.3;
      const ym = ad ? y1 - 0.38 : (y0 + y1) / 2 + 0.05, r = 0.06;
      const vs = new THREE.Group();
      vs.add(vessel(0, 0, y0, y1, R));
      for (let i = 0; i < 3; i++) {  // legs
        const a = i / 3 * Math.PI * 2 + Math.PI / 6;
        vs.add(LibParts.rod(V(Math.sin(a) * R * 0.8, y0 + 0.05, Math.cos(a) * R * 0.8), V(Math.sin(a) * R * 1.3, 0.012, Math.cos(a) * R * 1.3), 0.028, MAT.frame));
        vs.add(Parts.box(V(Math.sin(a) * R * 1.3 - 0.05, 0, Math.cos(a) * R * 1.3 - 0.05), V(Math.sin(a) * R * 1.3 + 0.05, 0.012, Math.cos(a) * R * 1.3 + 0.05), MAT.frame));  // base plate
      }
      // nozzles: tangential (offset in z, on opposite sides) or inline
      const zo = ad ? 0 : R * 0.8, xs = Math.sqrt(R * R - zo * zo);
      vs.add(nozzle(V(-xs + 0.02, ym, zo), V(-R - 0.14, ym, zo), r), nozzle(V(xs - 0.02, ym, -zo), V(R + 0.14, ym, -zo), r));
      vs.add(Parts.plate(ad ? "AIR & DIRT\nSEPARATOR" : "TANGENTIAL AIR\nSEPARATOR", 0.18, 0.07).translateY(ad ? (y0 + ym) / 2 : ym - 0.25).translateZ(R + 0.003));
      if (ad) {  // coalescing medium (rings) in the body, seen in X-ray
        const rings = new THREE.InstancedMesh(new THREE.TorusGeometry(0.018, 0.005, 4, 10), C.copper, 160), m = new THREE.Matrix4(), q = new THREE.Quaternion();
        let k = 0, seed = 7;
        const rnd = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
        while (k < 160) {
          const a = rnd() * Math.PI * 2, rr = Math.sqrt(rnd()) * (R - 0.03), y = y0 + 0.35 + rnd() * (y1 - y0 - 0.4);
          q.setFromEuler(new THREE.Euler(rnd() * 3, rnd() * 3, rnd() * 3));
          rings.setMatrixAt(k++, m.compose(V(Math.sin(a) * rr, y, Math.cos(a) * rr), q, V(1, 1, 1)));
        }
        vs.add(rings);
        const plateMat = new THREE.MeshStandardMaterial({ color: 0x5d6065, roughness: 0.6, side: THREE.DoubleSide });
        const div = Parts.mesh(new THREE.CircleGeometry(R - 0.005, 32), plateMat);  // perforated plate over the dirt chamber
        div.rotation.x = -Math.PI / 2; div.position.y = y0 + 0.32;
        vs.add(div);
      }
      add("vessel", vs);
      const ventP = V(0, y1 + R * 0.5, 0);
      add("air_vent", airVent(ventP, ad ? 1.3 : 1));
      add("blowdown", blowdown(V(0, y0 - R * 0.5, 0)));
      flows.push(pipe("inlet_pipe", [V(-R - 0.14, ym, zo), V(-1.5, ym, zo)], "water", { r, into: true }));
      flows.push(pipe("outlet_pipe", [V(R + 0.14, ym, -zo), V(1.5, ym, -zo)], "water", { r }));
      // inside: the water's path (a vortex round the shell, or straight through the medium), the air rising
      const inside = ad ? [V(-R + 0.02, ym, 0), V(0, ym - 0.05, 0), V(R - 0.02, ym, 0)]
                        : [V(-xs + 0.02, ym, zo), ...helix(0, 0, ym, ym - 0.35, R * 0.75, 1.5), V(xs - 0.02, ym, -zo)];
      const sw = Parts.particles(inside, 0x9aa3ad, { size: 0.018, spacing: 0.06 });
      K.group.add(sw.mesh); K.water.push(sw); flows.push(sw);
      const bub = Parts.particles([V(0, ym - 0.2, 0), V(0, y1 + R * 0.45, 0)], 0xf2f4f6, { size: 0.012, spacing: 0.05 });
      K.group.add(bub.mesh); K.water.push(bub); flows.push(bub);
      navLabel("Water in", null, V(-1.3, ym + 0.25, zo));
      navLabel("Water out", null, V(1.3, ym + 0.25, -zo));
      label(ad ? "Air and dirt separator" : "Tangential air separator", V(0, y1 + 0.55, 0.2));
      label(ad ? "Dirt settles below the medium; blow down to flush" : "Tangential entry: the water spins, the air collects in the centre", V(0.95, y0 - 0.05, 0.3), "note");
      pad = [V(-1.6, 0, 0), V(1.6, y1 + 0.7, 0)];
    }

    return K.finish({
      pad,
      setState: s => {
        const run = s.ahu ? s.ahu.run : true;
        flows.forEach(f => f.setSpeed(run ? 0.8 : 0));
      },
    });
  }

  return { build };
})();

// Water treatment, by kind:
//   glycol_feed: a glycol make-up package. A poly tank of premixed glycol on a skid; a small feed pump draws from the
//     tank bottom and pumps into the system when the system pressure drops (its pressure switch on the discharge);
//     a low-level float switch in the tank stops the pump and alarms; the controller on its post.
//   shot_feeder: a pot (shot) feeder. A steel pot on legs, bypassed across the loop: chemical goes in through the
//     fill cap, the bypass flow carries it into the system.
const WaterTreatment = (() => {
  const { V, MAT, C } = Parts;
  const { vessel } = Vessels;
  const GLYCOL = 0x7fd18b;

  function build(data, viewer) {
    const K = Plant.kit(data, viewer), { add, label, navLabel, pipe, onPipe, v } = K;
    const shot = v.kind === "shot_feeder", flows = [];
    let liquid = null, tankY0 = 0, tankH = 0, pad;

    if (shot) {
      const R = 0.14, y0 = 0.55, y1 = 1.05, tk = new THREE.Group();
      tk.add(vessel(0, 0, y0, y1, R));
      for (let i = 0; i < 3; i++) {
        const a = i / 3 * Math.PI * 2;
        tk.add(LibParts.rod(V(Math.sin(a) * R * 0.8, y0, Math.cos(a) * R * 0.8), V(Math.sin(a) * R * 1.2, 0, Math.cos(a) * R * 1.2), 0.014, MAT.frame));
      }
      add("tank", tk);
      const fc = new THREE.Group();
      fc.add(Parts.mesh(new THREE.CylinderGeometry(0.09, 0.03, 0.1, 20, 1, true), MAT.trim).translateY(y1 + R * 0.5 + 0.12));
      fc.add(Parts.mesh(new THREE.CylinderGeometry(0.095, 0.095, 0.025, 20), MAT.frame).translateY(y1 + R * 0.5 + 0.18));
      fc.add(LibParts.rod(V(0, y1 + R * 0.5, 0), V(0, y1 + R * 0.5 + 0.08, 0), 0.025, MAT.trim));
      add("fill_cap", fc);
      const r = 0.02;
      flows.push(pipe("suction_pipe", [V(-R, y1 - 0.08, 0), V(-0.6, y1 - 0.08, 0), V(-0.6, 1.6, 0)], "water", { r, into: true }));
      flows.push(pipe("feed_pipe", [V(0, y0 - R * 0.5, 0), V(0, 0.3, 0), V(0.6, 0.3, 0), V(0.6, 1.6, 0)], "water", { r }));
      for (const n of ["suction_pipe", "feed_pipe"]) { const iv = Parts.isoValve(r); iv.userData.functional = true; K.group.add(onPipe(n, 0.5, iv)); }
      navLabel("From the loop", null, V(-0.6, 1.75, 0));
      navLabel("Back to the loop", null, V(0.6, 1.75, 0));
      label("Pot feeder", V(0, y1 + 0.55, 0.2));
      pad = [V(-1.0, 0, 0), V(1.0, 1.9, 0)];
    } else {
      // skid
      const skid = Parts.box(V(-0.75, 0, -0.4), V(0.85, 0.1, 0.4), MAT.frame, 0.01);
      skid.userData.keep = true;
      K.group.add(skid);
      // poly tank on the skid, the glycol inside (its level follows the level point)
      const R = 0.3, tx = -0.35, ty0 = 0.1, tH = 0.95, tk = new THREE.Group();
      const POLY = new THREE.MeshStandardMaterial({ color: 0xeef0ee, roughness: 0.6, transparent: true, opacity: 0.55, depthWrite: false, side: THREE.DoubleSide });
      tk.add(Parts.mesh(new THREE.CylinderGeometry(R, R, tH, 40, 1, true), POLY).translateX(tx).translateY(ty0 + tH / 2));
      tk.add(Parts.mesh(new THREE.CircleGeometry(R, 40), POLY).rotateX(-Math.PI / 2).translateX(tx).translateZ(ty0 + tH));
      tk.add(Parts.plate("GLYCOL FEED", 0.22, 0.05).translateX(tx).translateY(ty0 + tH * 0.82).translateZ(R + 0.004));
      for (let i = 1; i < 4; i++) {  // gallon marks
        tk.add(Parts.box(V(tx - 0.05, ty0 + tH * i / 4, R - 0.002), V(tx + 0.05, ty0 + tH * i / 4 + 0.006, R + 0.002), MAT.seam));
      }
      liquid = Parts.mesh(new THREE.CylinderGeometry(R - 0.01, R - 0.01, 1, 40), new THREE.MeshStandardMaterial({ color: GLYCOL, transparent: true, opacity: 0.6, roughness: 0.2, depthWrite: false }));
      liquid.castShadow = false;
      liquid.position.x = tx;
      tk.add(liquid);
      tankY0 = ty0 + 0.01; tankH = tH - 0.05;
      add("tank", tk);
      const fc = new THREE.Group();
      fc.add(Parts.mesh(new THREE.CylinderGeometry(0.07, 0.07, 0.05, 24), new THREE.MeshStandardMaterial({ color: 0x2b2d31, roughness: 0.5 })).translateX(tx + 0.1).translateY(ty0 + tH + 0.025).translateZ(0.08));
      add("fill_cap", fc);
      // low-level float switch: a stem down from the lid, the float near the bottom, its cable to the controller
      const ls = new THREE.Group();
      ls.add(LibParts.rod(V(tx - 0.12, ty0 + tH + 0.05, -0.05), V(tx - 0.12, ty0 + 0.18, -0.05), 0.008, MAT.trim));
      ls.add(Parts.mesh(new THREE.CylinderGeometry(0.03, 0.03, 0.06, 16), new THREE.MeshStandardMaterial({ color: 0xf2b134, roughness: 0.5 })).translateX(tx - 0.12).translateY(ty0 + 0.24).translateZ(-0.05));
      ls.add(Parts.box(V(tx - 0.16, ty0 + tH, -0.09), V(tx - 0.08, ty0 + tH + 0.06, -0.01), MAT.frame));
      add("level_switch", ls);
      // feed pump on the skid: motor and pump head
      const px = 0.4, py = 0.24, pg = new THREE.Group();
      const mot = Parts.motor(0.24, 0.08);
      mot.rotation.y = Math.PI / 2; mot.position.set(px + 0.15, py, 0);
      pg.add(mot);
      const head = Parts.mesh(new THREE.CylinderGeometry(0.075, 0.075, 0.08, 20), new THREE.MeshStandardMaterial({ color: 0x4a5058, metalness: 0.45, roughness: 0.5 }));
      head.rotation.z = Math.PI / 2; head.position.set(px - 0.06, py, 0);
      pg.add(head);
      add("feed_pump", pg);
      // suction from the tank bottom to the pump inlet; discharge up and off to the system
      const r = 0.016;
      flows.push(pipe("suction_pipe", [V(tx + R - 0.02, ty0 + 0.06, 0), V(px - 0.12, ty0 + 0.06, 0), V(px - 0.12, py, 0)], "water", { r, ret: false }));
      flows.push(pipe("feed_pipe", [V(px - 0.06, py + 0.08, 0), V(px - 0.06, 1.25, 0), V(1.3, 1.25, 0)], "water", { r }));
      const st = Parts.strainer(r); st.userData.functional = true; K.group.add(onPipe("suction_pipe", 0.4, st));
      // relief valve on the discharge, piped back to the tank top (the pump never dead-heads)
      K.group.add(Parts.pipeRun([V(px - 0.06, 1.05, 0), V(tx + 0.12, 1.05, 0), V(tx + 0.12, ty0 + tH + 0.02, 0)], "water", 0.01, { markers: false, flanges: false }));
      const rv = Parts.mesh(new THREE.CylinderGeometry(0.022, 0.022, 0.07, 12), C.brass);
      rv.rotation.z = Math.PI / 2; rv.position.set(px - 0.2, 1.05, 0);
      K.group.add(rv);
      const ck = Parts.checkValve(r); ck.userData.functional = true; K.group.add(onPipe("feed_pipe", 0.55, ck));
      const iv = Parts.isoValve(r); iv.userData.functional = true; K.group.add(onPipe("feed_pipe", 0.8, iv));
      // pressure switch on the discharge (it starts the pump on a pressure drop)
      const ps = new THREE.Group();
      ps.add(LibParts.rod(V(px - 0.06, 0.85, 0), V(px + 0.06, 0.85, 0), 0.008, MAT.trim));
      ps.add(Parts.box(V(px + 0.06, 0.78, -0.05), V(px + 0.17, 0.92, 0.05), new THREE.MeshStandardMaterial({ color: 0x55606b, roughness: 0.5 }), 0.008));
      add("pressure_switch", ps);
      // controller on its post
      const ct = LibParts.enclosure(0.26, 0.3, 0.12);
      ct.position.set(0.7, 0.75, -0.25);
      ct.add(LibParts.rod(V(0, -0.15, -0.04), V(0, -0.65, -0.04), 0.02, MAT.frame));
      add("controller", ct);
      navLabel("To the system (make-up)", null, V(1.15, 1.45, 0));
      label("Glycol make-up package", V(-0.2, 1.55, 0.3));
      label("Pump starts on low system pressure; stops on low tank level", V(0.3, 0.05, 0.6), "note");
      pad = [V(-0.9, 0, 0), V(1.5, 1.7, 0)];
    }

    return K.finish({
      pad,
      setState: s => {
        const lvl = LibParts.slotValue(data, s, "level");
        if (liquid) {
          const h = tankH * Math.max(0.05, Math.min(1, (lvl ?? 65) / 100));
          liquid.scale.y = h; liquid.position.y = tankY0 + h / 2;
        }
        const pump = LibParts.slotValue(data, s, "pump_status") ?? LibParts.slotValue(data, s, "pump_cmd");
        flows.forEach(f => f.setSpeed(shot ? 0.5 : pump ? 0.8 : 0));
        K.parts.controller?.userData.lamp?.userData.set(true);
      },
    });
  }

  return { build };
})();
