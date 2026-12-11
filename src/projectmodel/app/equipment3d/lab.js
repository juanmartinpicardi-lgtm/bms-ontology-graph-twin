// Laboratory airflow: a venturi air valve (LabValve) and a fume hood, canopy hood or snorkel arm (FumeHood).
// build(payload, viewer) -> the model API (see plant.js). Part names match anchors.yaml (lab_valve, fume_hood).
const LabParts = (() => {
  const { V, MAT, C } = Parts;
  const ALU = new THREE.MeshStandardMaterial({ color: 0xc3c8ce, metalness: 0.75, roughness: 0.3, side: THREE.DoubleSide });
  const CONE = new THREE.MeshStandardMaterial({ color: 0xd7dade, metalness: 0.6, roughness: 0.35 });
  const SPRING = new THREE.MeshStandardMaterial({ color: 0x3a3d42, metalness: 0.8, roughness: 0.35 });

  // A helix (a compression spring) along x from x0 to x1 around (y, z).
  function spring(x0, x1, y, z, r, turns = 7) {
    const pts = [];
    for (let i = 0; i <= turns * 24; i++) {
      const a = i / 24 * Math.PI * 2, t = i / (turns * 24);
      pts.push(V(x0 + (x1 - x0) * t, y + Math.cos(a) * r, z + Math.sin(a) * r));
    }
    return Parts.mesh(new THREE.TubeGeometry(new THREE.CatmullRomCurve3(pts), turns * 24, r * 0.12, 6), SPRING);
  }
  return { ALU, CONE, SPRING, spring, V, MAT, C };
})();

// Venturi air valve (Phoenix Controls Accel / Theris): a spun aluminium body, round, with a cone on a shaft inside it.
//   The shaft runs on the body's axis, held by spiders at both ends; the cone slides on it against a spring. That
//   spring-and-cone is the pressure-independent part: when the duct static rises the cone moves into the throat
//   (a narrowing ring inside the body) and keeps the flow. The actuator outside turns a lever that sets the shaft's
//   end stop, so its command sets the flow. A valve controller (flow feedback, alarms, mode) rides on the body.
//   Air runs along +x. A dual valve (BSVA2nn) is two bodies side by side with one controller; supply air valves draw
//   supply air, exhaust valves exhaust air.
const LabValve = (() => {
  const { ALU, CONE, spring, V, MAT, C } = LabParts;

  function build(data, viewer) {
    const K = Plant.kit(data, viewer), { add, label, navLabel, v } = K;
    const inches = parseInt(v.size || "10", 10) || 10, r = Math.max(0.07, inches * 0.0254 / 2), dual = !!v.dual;
    const L = 0.38 + inches * 0.03, yc = 1.0, gap = 2 * r + 0.08;
    const zs = dual ? [-gap / 2, gap / 2] : [0];
    const key = v.service === "exhaust" ? "return" : "supply";
    const air = LibParts.streams(K, viewer);
    const xa = -L / 2, xb = L / 2, xThroat = 0.02;

    const body = new THREE.Group(), cones = new THREE.Group(), acts = new THREE.Group(), coneMeshes = [], levers = [];
    for (const z of zs) {
      // body: the spun shell, pinched to the venturi throat where the cone works (front half a cover), rolled
      // beads at the ends
      const prof = [];
      for (let i = 0; i <= 40; i++) {
        const x = xa + (xb - xa) * i / 40, d = (x - xThroat) / (x < xThroat ? xThroat - xa : xb - xThroat);
        prof.push(new THREE.Vector2(r * (1 - 0.13 * Math.pow(Math.cos(Math.min(1, Math.abs(d)) * Math.PI / 2), 2)), x));
      }
      for (const [ph, front] of [[Math.PI / 2, false], [-Math.PI / 2, true]]) {
        const m = Parts.mesh(new THREE.LatheGeometry(prof, 40, ph, Math.PI), ALU);
        m.rotation.z = -Math.PI / 2; m.position.set(0, yc, z);
        body.add(front ? Parts.cover(m) : m);
      }
      for (const x of [xa + 0.03, xb - 0.03]) {
        const bead = Parts.mesh(new THREE.TorusGeometry(r + 0.004, 0.01, 8, 40), ALU);
        bead.rotation.y = Math.PI / 2; bead.position.set(x, yc, z);
        body.add(bead);
      }
      // shaft on the axis and the two spiders that hold it
      body.add(LibParts.rod(V(xa + 0.04, yc, z), V(xb - 0.04, yc, z), 0.008, MAT.trim));
      for (const x of [xa + 0.06, xb - 0.06]) for (let i = 0; i < 3; i++) {
        const a = i / 3 * Math.PI * 2 + Math.PI / 2;
        body.add(LibParts.rod(V(x, yc, z), V(x, yc + Math.sin(a) * (r - 0.006), z + Math.cos(a) * (r - 0.006)), 0.005, MAT.trim));
      }
      // cone (point upstream) and its spring behind it
      const cg = new THREE.Group();
      const cone = Parts.mesh(new THREE.ConeGeometry(r * 0.72, r * 0.95, 36, 1, false), CONE);
      cone.rotation.z = Math.PI / 2;  // apex towards -x: the air meets the point
      cg.add(cone);
      cg.add(Parts.mesh(new THREE.CylinderGeometry(r * 0.72, r * 0.72, 0.012, 36), CONE).rotateZ(Math.PI / 2).translateY(-r * 0.48));
      cg.add(spring(r * 0.48, r * 0.48 + 0.14, 0, 0, r * 0.2));
      cg.position.set(xThroat - r * 0.55, yc, z);
      cg.userData.x0 = cg.position.x;
      cones.add(cg);
      coneMeshes.push(cg);
      // actuator on top, by the outlet: its lever reaches down to the shaft through a sealed bushing
      const ag = new THREE.Group(), xA = xb - 0.15;
      ag.add(Parts.box(V(xA - 0.09, yc + r + 0.03, z - 0.06), V(xA + 0.09, yc + r + 0.16, z + 0.06), C.actuator, 0.02));
      ag.add(Parts.mesh(new THREE.CylinderGeometry(0.018, 0.018, 0.05, 12), MAT.trim).translateX(xA).translateY(yc + r + 0.01).translateZ(z));
      // the shaft penetration boss on the body, the crank lever and the clevis rod from the actuator's crank
      ag.add(Parts.mesh(new THREE.CylinderGeometry(0.016, 0.02, 0.035, 12), MAT.flange).translateX(xA - 0.1).translateY(yc + r * 0.9 + 0.012).translateZ(z));
      ag.add(LibParts.rod(V(xA - 0.06, yc + r + 0.1, z + 0.065), V(xA - 0.1, yc + r + 0.05, z + 0.012), 0.004, MAT.trim));
      const lever = new THREE.Group();
      lever.add(Parts.box(V(-0.006, -0.08, -0.006), V(0.006, 0, 0.006), MAT.trim));
      lever.add(Parts.mesh(new THREE.CylinderGeometry(0.01, 0.01, 0.02, 10), MAT.frame).rotateX(Math.PI / 2));
      lever.position.set(xA - 0.1, yc + r + 0.1, z);
      ag.add(lever);
      levers.push(lever);
      acts.add(ag);
    }
    add("valve_body", body);
    add("cone", cones);
    add("actuator", acts);
    const plate = Parts.plate(`${dual ? "DUAL " : ""}VENTURI VALVE\n${inches} IN`, 0.18, 0.06, "#e9ebee", "#1d1f22");
    plate.position.set(-0.05, yc + r + 0.003, zs[zs.length - 1] + r * 0.45); plate.rotation.x = -Math.PI / 2;
    body.add(plate);

    // mounting rails clamped over the body (across both bodies of a dual valve), carrying the actuators and the
    // controller
    const rails = new THREE.Group(), zr = [zs[0] - r * 0.5, zs[zs.length - 1] + r * 0.5];
    for (const x of [xa + 0.15, xb - 0.15]) {
      rails.add(Parts.box(V(x - 0.03, yc + r - 0.005, zr[0] - 0.02), V(x + 0.03, yc + r + 0.025, zr[1] + 0.02), MAT.frame));
      for (const z of zs) for (const s of [-1, 1]) rails.add(LibParts.rod(V(x, yc + r + 0.01, z + s * r * 0.5), V(x, yc + r * 0.2, z + s * r * 0.98), 0.006, MAT.frame));
    }
    rails.add(Parts.box(V(xa + 0.15, yc + r + 0.01, -0.03), V(xb - 0.15, yc + r + 0.03, 0.03), MAT.frame));
    body.add(rails);
    // valve controller on the rail, upstream of the actuator; a cable to each actuator
    const ctl = LibParts.enclosure(0.16, 0.1, 0.12, { screen: false });
    ctl.position.set(xa + 0.15, yc + r + 0.08, 0);
    ctl.add(LibParts.rod(V(0.08, 0, 0), V(xb - 0.24 - (xa + 0.15), 0, zs[0]), 0.006, MAT.frame));
    add("controller", ctl);

    // ducts: round in and out (one per body); register them so the cut-away and pins have a path
    const inl = new THREE.Group(), outl = new THREE.Group(), lin = 0.55;
    for (const z of zs) {
      inl.add(LibParts.roundDuct(xa - lin, xa, yc, z, r * 1.01));
      outl.add(LibParts.roundDuct(xb, xb + lin, yc, z, r * 1.01));
    }
    add("inlet_duct", inl);
    add("outlet_duct", outl);
    K.paths.inlet_duct = { pts: [V(xa - lin, yc, 0), V(xa, yc, 0)], r };
    K.paths.outlet_duct = { pts: [V(xb, yc, 0), V(xb + lin, yc, 0)], r };

    for (const z of zs) {
      air.add(key, [V(xa - lin - 0.35, yc, z), V(xa - 0.02, yc, z)], { size: Math.min(0.5, r * 2.4), spacing: 0.28, groups: 1 });
      air.add(key, [V(xb + 0.02, yc, z), V(xb + lin + 0.35, yc, z)], { size: Math.min(0.5, r * 2.4), spacing: 0.28, groups: 1 });
    }
    navLabel("Air in", null, V(xa - lin, yc + r + 0.25, 0));
    navLabel("Air out", null, V(xb + lin, yc + r + 0.25, 0));
    label(`${dual ? "Dual " : ""}${v.service === "supply" ? "supply" : v.service === "exhaust" ? "exhaust" : ""} venturi air valve`.replace(/\s+/g, " ").replace(/^ /, "").replace(/^./, c => c.toUpperCase()), V(0, yc + r + 0.55, 0));
    label("Spring-loaded cone: holds the flow when the duct pressure changes", V(xThroat, yc - r - 0.28, zs[zs.length - 1] + 0.1), "note");

    return K.finish({
      pad: [V(xa - lin - 0.4, 0.4, 0), V(xb + lin + 0.4, yc + r + 0.7, 0)],
      update: air.update,
      applyTheme: air.theme,
      setState: s => {
        const pos = LibParts.slotValue(data, s, "position") ?? LibParts.slotValue(data, s, "command");
        const f = Math.max(0, Math.min(1, (pos ?? 45) / 100));
        // more open: the cone backs away upstream from the throat
        coneMeshes.forEach(cg => { cg.position.x = cg.userData.x0 - f * r * 0.5; });
        levers.forEach(l => { l.rotation.z = (0.5 - f) * 1.2; });
        air.set(true, 0.6 + f);
        ctl.userData.lamp?.userData.set(true);
      },
    });
  }

  return { build };
})();

// Fume hood, by the schedule's kind:
//   bench: a benchtop chemical fume hood. A superstructure on a base cabinet, a vertical sliding sash with its
//     counterweight, an airfoil sill at the work surface, baffles across the back (the slots pull air evenly across
//     the opening), and the exhaust collar on top into the exhaust duct with its exhaust valve. The sash monitor
//     (face velocity, alarm) on the right post; a zone presence sensor over the sash.
//   canopy: a canopy hood over a work table (heat and vapour rising off the bench; no sash and no face velocity).
//   snorkel: an articulated exhaust arm (a snorkel) from a wall bracket down to a capture bell over the work.
//   All three: the exhaust duct rises to the exhaust valve and on to the exhaust main.
const FumeHood = (() => {
  const { V, MAT, C } = LabParts;
  const WHITE = new THREE.MeshStandardMaterial({ color: 0xe4e6e8, metalness: 0.15, roughness: 0.5 });
  const LINER = new THREE.MeshStandardMaterial({ color: 0xc9ccd0, metalness: 0.05, roughness: 0.7 });
  const TOP = new THREE.MeshStandardMaterial({ color: 0x2b2e33, metalness: 0.05, roughness: 0.6 });  // epoxy resin
  const GLASS = new THREE.MeshPhysicalMaterial({ color: 0xcfe4f2, metalness: 0, roughness: 0.05, transparent: true, opacity: 0.22, depthWrite: false, side: THREE.DoubleSide });
  const ARM = new THREE.MeshStandardMaterial({ color: 0xd9dcdf, metalness: 0.3, roughness: 0.4 });

  function build(data, viewer) {
    const K = Plant.kit(data, viewer), { add, label, navLabel, v } = K;
    const kind = v.kind || "bench", air = LibParts.streams(K, viewer);
    const box = Parts.box;
    let duct0, sashGroup = null, sashY0 = 0, sashTravel = 0, hoodTop;

    if (kind === "bench") {
      const W = 1.8, D = 0.86, yb = 0.9, H = 1.45, yt = yb + H, zf = D / 2, ys = yb + 0.08;
      const hood = new THREE.Group();
      hood.add(box(V(-W / 2, 0, -D / 2), V(W / 2, yb - 0.04, D / 2 - 0.04), WHITE, 0.01));                         // base cabinet
      for (const x of [-W / 4, W / 4]) hood.add(box(V(x - 0.003, 0.08, D / 2 - 0.04), V(x + 0.003, yb - 0.08, D / 2 - 0.035), MAT.seam));
      hood.add(box(V(-W / 2 - 0.02, yb - 0.04, -D / 2), V(W / 2 + 0.02, yb, D / 2 + 0.02), TOP));                    // work surface
      for (const s of [-1, 1]) hood.add(box(V(s * W / 2 - (s > 0 ? 0.12 : 0), yb, -D / 2), V(s * W / 2 + (s < 0 ? 0.12 : 0), yt, zf), WHITE, 0.01));  // posts / side walls
      hood.add(box(V(-W / 2, yt - 0.04, -D / 2), V(W / 2, yt, zf), WHITE, 0.01));                                   // roof
      hood.add(box(V(-W / 2 + 0.12, yt - 0.32, zf - 0.12), V(W / 2 - 0.12, yt - 0.04, zf), WHITE));                 // header over the sash
      hood.add(box(V(-W / 2, yb, -D / 2), V(W / 2, yt, -D / 2 + 0.03), LINER));                                    // back wall
      // baffles: a lower slot at the work surface, a mid slot and the top; air leaves through the slots
      const xb0 = -W / 2 + 0.12, xb1 = W / 2 - 0.12, zb = -D / 2 + 0.12;
      for (const [a, b] of [[yb + 0.06, yb + 0.62], [yb + 0.68, yt - 0.18]]) hood.add(box(V(xb0, a, zb), V(xb1, b, zb + 0.012), LINER));
      // airfoil sill
      const sill = Parts.mesh(new THREE.CylinderGeometry(0.025, 0.025, W - 0.24, 16), MAT.trim);
      sill.rotation.z = Math.PI / 2; sill.position.set(0, yb + 0.03, zf + 0.02); hood.add(sill);
      // collar on the roof
      hood.add(Parts.mesh(new THREE.CylinderGeometry(0.16, 0.16, 0.12, 32), MAT.duct).translateY(yt + 0.06).translateZ(-0.08));
      hood.add(Parts.plate("FUME HOOD", 0.4, 0.07, "#e9ebee", "#1d1f22").translateY(yt - 0.18).translateZ(zf + 0.002));
      add("hood", hood);
      // sash: a framed glass panel in the opening, on cables over pulleys to a counterweight in the post
      const sg = new THREE.Group(), sw = W - 0.26, sh = 0.78;
      sg.add(box(V(-sw / 2, 0, -0.015), V(sw / 2, 0.05, 0.015), MAT.frame));
      sg.add(box(V(-sw / 2, sh - 0.03, -0.015), V(sw / 2, sh, 0.015), MAT.frame));
      for (const s of [-1, 1]) sg.add(box(V(s * sw / 2 - 0.02, 0, -0.015), V(s * sw / 2 + 0.02, sh, 0.015), MAT.frame));
      const glass = box(V(-sw / 2, 0.05, -0.006), V(sw / 2, sh - 0.03, 0.006), GLASS);
      glass.castShadow = false; sg.add(glass);
      sg.add(box(V(-0.2, 0.012, 0.015), V(0.2, 0.035, 0.04), MAT.trim));  // pull handle
      sashY0 = ys; sashTravel = 0.72;
      sg.position.set(0, ys + 0.3, zf - 0.07);
      sashGroup = sg;
      add("sash", sg);
      // monitor on the right post; presence sensor centred over the sash
      const mon = LibParts.enclosure(0.09, 0.14, 0.03, { color: 0xeceef0 });
      mon.position.set(W / 2 - 0.06, yb + 1.05, zf + 0.016);
      add("monitor", mon);
      const pres = new THREE.Group();
      pres.add(box(V(-0.05, -0.025, -0.02), V(0.05, 0.025, 0.02), C.sensor, 0.008));
      pres.add(Parts.mesh(new THREE.SphereGeometry(0.022, 14, 10, 0, Math.PI * 2, 0, Math.PI / 2), new THREE.MeshStandardMaterial({ color: 0xf3f4f6, roughness: 0.2 })).rotateX(Math.PI / 2).translateY(0.02));
      pres.position.set(0, yt - 0.12, zf + 0.022);
      add("presence_sensor", pres);
      duct0 = V(0, yt + 0.12, -0.08);
      hoodTop = yt;
      // air: into the opening under the sash, along the work surface, through the baffle slots, up the duct
      air.add("mixed", [V(0, yb + 0.25, zf + 0.6), V(0, yb + 0.22, zf - 0.1), V(0, yb + 0.12, -D / 2 + 0.2), V(0, yt - 0.12, -D / 2 + 0.07), V(0, yt - 0.06, -0.08)], { size: 0.32, spacing: 0.24, groups: 3, gap: 0.3 });
      navLabel("Room air in", null, V(-0.5, yb + 0.35, zf + 0.55));
    } else if (kind === "canopy") {
      // a canopy hood: an inverted, flared box over a table, its lower edge ~1 m above the work
      const W = 1.5, D = 1.0, yb = 0.9, y0 = yb + 1.0, y1 = y0 + 0.5, w1 = 0.36;
      const hood = new THREE.Group();
      hood.add(box(V(-W / 2 - 0.1, yb - 0.04, -D / 2 - 0.1), V(W / 2 + 0.1, yb, D / 2 + 0.1), TOP));
      for (const [x, z] of [[-1, -1], [1, -1], [-1, 1], [1, 1]]) hood.add(box(V(x * (W / 2) - 0.03, 0, z * (D / 2) - 0.03), V(x * (W / 2) + 0.03, yb - 0.04, z * (D / 2) + 0.03), MAT.frame));
      // frustum: four sloped skins from the W x D skirt to the collar
      const g = new THREE.CylinderGeometry(w1 / Math.SQRT2, (W + 0.2) / Math.SQRT2, y1 - y0, 4, 1, true);
      const m = Parts.mesh(g, new THREE.MeshStandardMaterial({ color: 0xb9bdc2, metalness: 0.7, roughness: 0.32, side: THREE.DoubleSide }));
      m.rotation.y = Math.PI / 4;  // square in plan, then stretched to the skirt's depth
      const fr = new THREE.Group();
      fr.add(m); fr.scale.set(1, 1, (D + 0.2) / (W + 0.2)); fr.position.set(0, (y0 + y1) / 2, 0);
      hood.add(fr);
      // the vertical skirt round the lower edge (an open band: the hood is open underneath)
      const SK = m.material, sw = (W + 0.2) / 2, sd = (D + 0.2) / 2;
      for (const s of [-1, 1]) {
        hood.add(box(V(-sw, y0 - 0.14, s * sd - 0.01), V(sw, y0, s * sd + 0.01), SK));
        hood.add(box(V(s * sw - 0.01, y0 - 0.14, -sd), V(s * sw + 0.01, y0, sd), SK));
      }
      hood.add(Parts.mesh(new THREE.CylinderGeometry(0.16, 0.16, 0.12, 32), MAT.duct).translateY(y1 + 0.06));
      add("hood", hood);
      duct0 = V(0, y1 + 0.12, 0);
      hoodTop = y1;
      air.add("mixed", [V(0, yb + 0.15, 0), V(0, y0, 0), V(0, y1 + 0.05, 0)], { size: 0.4, spacing: 0.26, groups: 3, gap: 0.35, normal: V(1, 0, 0) });
      navLabel("Heat and vapour off the bench", null, V(W / 2 + 0.35, yb + 0.45, 0.2));
    } else {
      // snorkel: wall bracket, upper arm, knuckle, lower arm, capture bell; a hose inside the arm tubes
      const yw = 2.25, zw = -0.7, hood = new THREE.Group();
      hood.add(box(V(-0.6, 0, zw - 0.05), V(0.6, 2.7, zw), new THREE.MeshStandardMaterial({ color: 0x9aa0a6, roughness: 0.9 })));  // wall
      hood.children[0].userData.noExplode = true;
      hood.add(box(V(-0.12, yw - 0.14, zw), V(0.12, yw + 0.14, zw + 0.06), MAT.frame, 0.01));                    // bracket
      const k0 = V(0, yw, zw + 0.12), k1 = V(0.35, yw + 0.12, 0.05), k2 = V(0.55, 1.4, 0.35), bell = V(0.55, 1.2, 0.35);
      for (const [a, b] of [[k0, k1], [k1, k2]]) {
        hood.add(LibParts.rod(a, b, 0.05, ARM));
        // the parallel friction struts along each arm
        hood.add(LibParts.rod(a.clone().add(V(0, 0.07, 0)), b.clone().add(V(0, 0.07, 0)), 0.008, MAT.frame));
      }
      for (const k of [k0, k1, k2]) hood.add(Parts.mesh(new THREE.SphereGeometry(0.065, 16, 12), MAT.frame).translateX(k.x).translateY(k.y).translateZ(k.z));
      const cap = Parts.mesh(new THREE.CylinderGeometry(0.06, 0.2, 0.2, 32, 1, true), new THREE.MeshStandardMaterial({ color: 0xe8eaec, metalness: 0.2, roughness: 0.35, side: THREE.DoubleSide }));
      cap.position.copy(bell); hood.add(cap);
      const rim = Parts.mesh(new THREE.TorusGeometry(0.2, 0.012, 8, 32), MAT.trim);
      rim.rotation.x = Math.PI / 2; rim.position.set(bell.x, bell.y - 0.1, bell.z);
      hood.add(rim);
      // the bench under it
      hood.add(box(V(0.0, 0.86, -0.05), V(1.2, 0.9, 0.75), TOP));
      for (const x of [0.04, 1.16]) for (const z of [-0.01, 0.71]) hood.add(box(V(x - 0.03, 0, z - 0.03), V(x + 0.03, 0.86, z + 0.03), MAT.frame));
      add("hood", hood);
      duct0 = V(0, yw + 0.14, zw + 0.03);
      hoodTop = yw;
      air.add("mixed", [V(bell.x, 0.95, bell.z), V(bell.x, bell.y + 0.15, bell.z), k2, k1, k0], { size: 0.28, spacing: 0.22, groups: 3, gap: 0.3 });
      navLabel("Fumes captured at the source", null, V(bell.x + 0.45, 1.0, bell.z + 0.2));
    }

    // exhaust duct: up from the collar, a bend, along to the exhaust main; the exhaust valve on the riser
    const r = kind === "snorkel" ? 0.1 : 0.16, yTop = hoodTop + 0.95;
    const pts = kind === "snorkel"
      ? [duct0, V(duct0.x, yTop, duct0.z), V(duct0.x + 1.4, yTop, duct0.z)]
      : [duct0, V(duct0.x, yTop, duct0.z), V(duct0.x + 1.6, yTop, duct0.z)];
    const ed = new THREE.Group();
    // riser (vertical) and run (horizontal), round
    // the riser in two lengths: the exhaust valve sits between them, flanged in
    const yv = duct0.y + (yTop - duct0.y) * 0.5, hv = 0.21;
    for (const [a, b] of [[duct0.y, yv - hv], [yv + hv, yTop]]) {
      const riser = Parts.mesh(new THREE.CylinderGeometry(r, r, b - a, 32), MAT.duct);
      riser.position.set(duct0.x, (a + b) / 2, duct0.z);
      ed.add(riser);
    }
    ed.add(Parts.mesh(new THREE.SphereGeometry(r, 24, 16), MAT.duct).translateX(duct0.x).translateY(yTop).translateZ(duct0.z));
    ed.add(LibParts.roundDuct(duct0.x, pts[2].x, yTop, duct0.z, r));
    if (kind === "canopy")  // the canopy hangs from the structure on four threaded rods
      for (const sx of [-1, 1]) for (const sz of [-1, 1]) ed.add(LibParts.rod(V(sx * 0.65, hoodTop - 0.4, sz * 0.45), V(sx * 0.65, yTop + r + 0.3, sz * 0.45), 0.008, MAT.frame));
    add("exhaust_duct", ed);
    K.paths.exhaust_duct = { pts, r };
    // the exhaust valve on the riser: a venturi body (its own actuator) at 0.55 of the riser
    const vg = new THREE.Group();
    const vb = Parts.mesh(new THREE.CylinderGeometry(r * 1.06, r * 1.06, 2 * hv, 32, 1, true), LabParts.ALU);
    vg.add(vb);
    const vc = Parts.mesh(new THREE.ConeGeometry(r * 0.7, r * 0.9, 28), LabParts.CONE);  // its cone, pointing down into the air
    vc.rotation.x = Math.PI; vc.position.y = -0.04;
    vg.add(vc, LibParts.rod(V(0, -hv + 0.02, 0), V(0, hv - 0.02, 0), 0.006, MAT.trim));
    for (const y of [-0.19, 0.19]) {
      const bead = Parts.mesh(new THREE.TorusGeometry(r * 1.07, 0.01, 8, 32), LabParts.ALU);
      bead.rotation.x = Math.PI / 2; bead.position.y = y;
      vg.add(bead);
    }
    vg.add(Parts.box(V(r * 1.06, 0.02, -0.06), V(r * 1.06 + 0.13, 0.16, 0.06), C.actuator, 0.02));
    vg.position.set(duct0.x, yv, duct0.z);
    add("exhaust_duct.valve", vg);
    air.add("return", [V(duct0.x, duct0.y + 0.05, duct0.z), V(duct0.x, yTop, duct0.z), V(pts[2].x + 0.4, yTop, duct0.z)], { size: r * 2.6, spacing: 0.3, groups: 1, normal: V(1, 0, 0) });
    navLabel("To the exhaust fan", null, V(pts[2].x + 0.2, yTop + r + 0.25, duct0.z));
    label(kind === "bench" ? "Fume hood" : kind === "canopy" ? "Canopy hood" : "Snorkel exhaust arm", V(kind === "snorkel" ? 0.9 : -0.75, hoodTop + (kind === "snorkel" ? -0.3 : 0.3), 0.5));
    label("Exhaust valve", V(duct0.x - 0.6, yv - 0.15, duct0.z + 0.3), "note");

    return K.finish({
      pad: [V(-1.2, 0, 0), V(pts[2].x + 0.6, yTop + 0.5, 0)],
      update: air.update,
      applyTheme: air.theme,
      setState: s => {
        const sash = LibParts.slotValue(data, s, "sash_position");
        if (sashGroup) sashGroup.position.y = sashY0 + sashTravel * Math.max(0, Math.min(1, (sash ?? 40) / 100));
        const fl = LibParts.slotValue(data, s, "exhaust_valve");
        air.set(true, 0.6 + (fl ?? 55) / 100);
        K.parts.monitor?.userData.lamp?.userData.set(true);
      },
    });
  }

  return { build };
})();
