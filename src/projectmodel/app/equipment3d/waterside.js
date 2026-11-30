// Waterside equipment beyond the plant's chillers, boilers and pumps: cooling tower, heat exchanger, meter.
// build(payload, viewer) -> the model API (see plant.js). Part names match anchors.yaml.
//   Cooling tower: induced-draft cell, casing cut away to show the fill and the spray, basin, fan in a stack on top
//   (turns with the simulated speed), condenser water in at the top and out of the basin, isolation valve.
//   Heat exchanger: shell-and-tube shell, primary (steam or water) in through its control valve, hot water out.
//   Meter: a meter body on its line (pipe for water / gas / thermal, conduit for electricity) with a lit display.
const CoolingTower = (() => {
  const { V, MAT, C, box, flow } = Parts;
  const PANEL = new THREE.MeshStandardMaterial({ color: 0x7d8f9c, metalness: 0.4, roughness: 0.5 });
  const FILL = new THREE.MeshStandardMaterial({ color: 0xd8d2b8, roughness: 0.8 });

  function build(data, viewer) {
    const K = Plant.kit(data, viewer), { add, label, navLabel, pipe, onPipe, v } = K;
    const W = 2.4, Dd = 2.0, y0 = 0.5, H = 2.2, y1 = y0 + H;
    const streams = [];

    // casing: back wall full height; front and sides closed above the air inlet, with vertical stiffening ribs; the
    // front panel is a cover (X-ray and the cut-away show the fill and the spray behind it)
    const cs = new THREE.Group(), yl = y0 + 0.35, yu = y0 + 1.15;  // air inlet band (louvers) from yl to yu
    cs.add(box(V(-W / 2, y0, -Dd / 2), V(W / 2, y1, -Dd / 2 + 0.05), PANEL, 0.01));
    for (const s of [-1, 1]) cs.add(box(V(s * W / 2 - 0.025 - 0.025 * s, yu, -Dd / 2), V(s * W / 2 + 0.025 - 0.025 * s, y1, Dd / 2), PANEL, 0.01));
    cs.add(box(V(-W / 2, y1 - 0.06, -Dd / 2), V(W / 2, y1, Dd / 2), PANEL, 0.01));
    const front = new THREE.Group();
    front.add(box(V(-W / 2, yu, Dd / 2 - 0.05), V(W / 2, y1, Dd / 2), PANEL, 0.01));
    for (let i = 1; i < 8; i++) front.add(box(V(-W / 2 + i * W / 8 - 0.02, yu, Dd / 2), V(-W / 2 + i * W / 8 + 0.02, y1 - 0.06, Dd / 2 + 0.03), PANEL));
    front.name = "front_wall";
    cs.add(Parts.cover(front));
    for (const s of [-1, 1]) for (let i = 1; i < 7; i++)
      cs.add(box(V(s * W / 2 + 0.0 * s - 0.015 + 0.015 * s, yu, -Dd / 2 + i * Dd / 7 - 0.02), V(s * W / 2 + 0.015 + 0.015 * s, y1 - 0.06, -Dd / 2 + i * Dd / 7 + 0.02), PANEL));
    // corner posts and the support steel under the basin
    for (const x of [-W / 2, W / 2]) for (const z of [-Dd / 2, Dd / 2]) {
      cs.add(box(V(x - 0.05, 0, z - 0.05), V(x + 0.05, y0, z + 0.05), MAT.frame));
      cs.add(box(V(x - 0.04, y0, z - 0.04), V(x + 0.04, y1, z + 0.04), MAT.frame));
    }
    // inlet louvers on the front and both sides: angled blades in a frame (air in, water kept in)
    const LOUVER = new THREE.MeshStandardMaterial({ color: 0x8f969e, metalness: 0.35, roughness: 0.5 });
    const nl = 7, pitchL = (yu - yl) / nl;
    for (let i = 0; i < nl; i++) {
      const y = yl + (i + 0.5) * pitchL;
      cs.add(box(V(-W / 2 + 0.05, y - 0.008, Dd / 2 - 0.09), V(W / 2 - 0.05, y + 0.008, Dd / 2 - 0.01), LOUVER).rotateX(-0.6));
      for (const s of [-1, 1]) cs.add(box(V(s * W / 2 - 0.09 * (s > 0) - 0.01, y - 0.008, -Dd / 2 + 0.05), V(s * W / 2 + 0.09 * (s < 0) - 0.01 * s, y + 0.008, Dd / 2 - 0.05), LOUVER).rotateZ(0.6 * s));
    }
    for (const y of [yl, yu]) {
      cs.add(box(V(-W / 2, y - 0.025, Dd / 2 - 0.08), V(W / 2, y + 0.025, Dd / 2), MAT.frame));
      for (const s of [-1, 1]) cs.add(box(V(s * W / 2 - 0.04, y - 0.025, -Dd / 2), V(s * W / 2 + 0.04, y + 0.025, Dd / 2), MAT.frame));
    }
    // ladder up the right side, handrail round the fan deck
    const lx = W / 2 + 0.18;
    for (const z of [0.35, 0.75]) cs.add(box(V(lx - 0.02, 0, z - 0.02), V(lx + 0.02, y1 + 1.0, z + 0.02), MAT.trim));
    for (let y = 0.3; y < y1 + 0.05; y += 0.3) cs.add(box(V(lx - 0.015, y - 0.015, 0.35), V(lx + 0.015, y + 0.015, 0.75), MAT.trim));  // rungs to the deck; the rails go on up as grab bars
    // handrail round the fan deck (top and mid rails), open on the right where the ladder arrives, closed by a gate
    for (const yr of [y1 + 1.0, y1 + 0.5]) {
      for (const [a, b] of [[V(-W / 2, yr, -Dd / 2), V(W / 2, yr + 0.03, -Dd / 2 + 0.03)], [V(-W / 2, yr, Dd / 2 - 0.03), V(W / 2, yr + 0.03, Dd / 2)],
                            [V(-W / 2, yr, -Dd / 2), V(-W / 2 + 0.03, yr + 0.03, Dd / 2)],
                            [V(W / 2 - 0.03, yr, -Dd / 2), V(W / 2, yr + 0.03, 0.3)], [V(W / 2 - 0.03, yr, 0.8), V(W / 2, yr + 0.03, Dd / 2)]]) cs.add(box(a, b, MAT.trim));
    }
    for (const z of [0.3, 0.8]) cs.add(box(V(W / 2 - 0.03, y1, z - 0.015), V(W / 2, y1 + 1.03, z + 0.015), MAT.trim));  // posts either side of the opening
    {  // self-closing safety gate across the opening, swung a little open
      const gate = new THREE.Group(), YEL = new THREE.MeshStandardMaterial({ color: 0xe8c22a, roughness: 0.5 });
      for (const yy of [0.5, 1.0]) gate.add(box(V(0, yy - 0.015, 0), V(0.02, yy + 0.015, 0.48), YEL));
      gate.add(box(V(0, 0.5, 0.45), V(0.02, 1.0, 0.48), YEL));
      gate.position.set(W / 2 - 0.02, y1, 0.31); gate.rotation.y = -0.35;
      cs.add(gate);
    }
    for (const x of [-W / 2, 0, W / 2]) for (const z of [-Dd / 2, Dd / 2]) cs.add(box(V(x - 0.015, y1, z - 0.015), V(x + 0.015, y1 + 1.0, z + 0.015), MAT.trim));
    add("casing", cs);
    const basin = box(V(-W / 2, y0, -Dd / 2), V(W / 2, y0 + 0.35, Dd / 2), MAT.skin, 0.02);
    add("basin", basin);
    const water = box(V(-W / 2 + 0.06, y0 + 0.3, -Dd / 2 + 0.06), V(W / 2 - 0.06, y0 + 0.31, Dd / 2 - 0.06), new THREE.MeshStandardMaterial({ color: 0x2fb39c, emissive: 0x2fb39c, emissiveIntensity: 0.25, transparent: true, opacity: 0.7 }));
    K.group.add(water);
    // fill: corrugated sheets
    const fill = new THREE.Group();
    for (let i = 0; i < 14; i++) fill.add(box(V(-W / 2 + 0.12 + i * (W - 0.24) / 13 - 0.008, y0 + 0.8, -Dd / 2 + 0.1), V(-W / 2 + 0.12 + i * (W - 0.24) / 13 + 0.008, y1 - 0.55, Dd / 2 - 0.1), FILL));
    add("fill", fill);
    // spray: falling drops (particles) from the distribution header to the basin
    const drops = [];
    for (let i = 0; i < 5; i++) {
      const x = -W / 2 + 0.35 + i * (W - 0.7) / 4;
      const pr = Parts.particles([V(x, y1 - 0.45, Dd / 2 - 0.05), V(x, y0 + 0.35, Dd / 2 - 0.05)], Parts.MEDIUM.condenser_water, { size: 0.02, spacing: 0.12 });
      K.group.add(pr.mesh);
      drops.push(pr);
    }
    // fan stack and fan on top
    const stack = new THREE.Group();
    stack.add(Parts.mesh(new THREE.CylinderGeometry(0.85, 0.95, 0.7, 40, 1, true), new THREE.MeshStandardMaterial({ color: 0x7d8f9c, metalness: 0.4, roughness: 0.5, side: THREE.DoubleSide })).translateY(y1 + 0.35));
    stack.add(Parts.mesh(new THREE.TorusGeometry(0.85, 0.03, 8, 40), MAT.trim).rotateX(Math.PI / 2).translateZ(-(y1 + 0.7)));
    K.group.add(stack);
    const fan = new THREE.Group();
    for (let i = 0; i < 6; i++) { const g = new THREE.Group(); g.add(box(V(0.08, -0.012, -0.1), V(0.78, 0.012, 0.1), MAT.frame)); g.rotation.y = i * Math.PI / 3; g.children[0].rotation.x = 0.25; fan.add(g); }
    fan.add(Parts.mesh(new THREE.CylinderGeometry(0.12, 0.12, 0.12, 20), MAT.trim));
    // fan guard over the stack: rings and radial bars
    for (let i = 1; i <= 4; i++) stack.add(Parts.mesh(new THREE.TorusGeometry(0.21 * i, 0.008, 6, 40), MAT.frame).rotateX(Math.PI / 2).translateZ(-(y1 + 0.72)));
    for (let i = 0; i < 8; i++) { const bar = new THREE.Group(); bar.add(box(V(-0.008, y1 + 0.71, 0), V(0.008, y1 + 0.73, 0.85), MAT.frame)); bar.rotation.y = i * Math.PI / 4; stack.add(bar); }
    fan.position.set(0, y1 + 0.3, 0);
    add("fan", fan);
    // drive: the fan on a right-angle gear reducer at the centre, carried on two steel beams across the cell; the motor
    // sits outside the fan stack and turns the reducer through a drive shaft with a coupling at each end
    const drive = new THREE.Group(), STL = new THREE.MeshStandardMaterial({ color: 0x5d646b, metalness: 0.5, roughness: 0.5 });
    for (const z of [-0.32, 0.32]) drive.add(box(V(-W / 2 + 0.05, y1 - 0.02, z - 0.06), V(W / 2 - 0.05, y1 + 0.1, z + 0.06), STL));
    drive.add(box(V(-0.2, y1 + 0.1, -0.22), V(0.2, y1 + 0.24, 0.22), new THREE.MeshStandardMaterial({ color: 0x2f5d8c, metalness: 0.45, roughness: 0.45 }), 0.03));  // gear reducer
    drive.add(Parts.mesh(new THREE.CylinderGeometry(0.05, 0.05, 0.08, 16), MAT.trim).translateY(y1 + 0.27));  // output shaft to the hub
    const mot = Parts.motor(0.32, 0.1);
    mot.rotation.y = Math.PI / 2;  // its shaft along x, towards the reducer
    mot.position.set(1.06, y1 + 0.17, 0);
    drive.add(box(V(0.9, y1 + 0.06, -0.38), V(1.2, y1 + 0.08, 0.38), STL));  // motor base plate across the beams' ends
    drive.add(mot);
    drive.add(Parts.mesh(new THREE.CylinderGeometry(0.025, 0.025, 0.7, 12), MAT.trim).rotateZ(Math.PI / 2).translateY(-0.55).translateX(y1 + 0.17));
    for (const x of [0.22, 0.88]) drive.add(Parts.mesh(new THREE.CylinderGeometry(0.06, 0.06, 0.05, 16), MAT.flange).rotateZ(Math.PI / 2).translateY(-x).translateX(y1 + 0.17));
    drive.name = "fan_drive";
    K.group.add(drive);
    label("Fan", V(0, y1 + 1.2, 0.5));
    const out = flow([V(0, y1 + 0.8, 0.3), V(0, y1 + 2.2, 0.3)], viewer.theme().air.return, { size: 0.65, spacing: 0.32, groups: 2, gap: 0.12 });
    out.key = "return"; streams.push(out); K.group.add(out.mesh);
    // outside air drawn in sideways through the louvers on both ends (seen face-on from the front) and the front
    const ym = (yl + yu) / 2;
    for (const [pts, normal] of [[[V(-W / 2 - 1.3, ym, 0.65), V(-W / 2 - 0.05, ym, 0.65)], V(0, 0, 1)],
                                 [[V(W / 2 + 1.3, ym, -0.35), V(W / 2 + 0.05, ym, -0.35)], V(0, 0, 1)],
                                 [[V(0.5, ym, Dd / 2 + 1.1), V(0.5, ym, Dd / 2 + 0.1)], V(0, 1, 0)]]) {
      const inn = flow(pts, viewer.theme().air.outside, { size: 0.5, spacing: 0.3, groups: 2, gap: 0.11, normal });
      inn.key = "outside"; streams.push(inn); K.group.add(inn.mesh);
    }

    // condenser water: entering (hot, from the chillers) at the top header, leaving from the basin
    const flows = [pipe("cw_entering_pipe", [V(W / 2 + 1.6, y1 - 0.4, 0), V(W / 2 - 0.1, y1 - 0.4, 0), V(-W / 2 + 0.2, y1 - 0.4, 0)], "condenser_water", { r: 0.09 }),
                   pipe("cw_leaving_pipe", [V(-W / 2, y0 + 0.15, 0.4), V(-W / 2 - 1.6, y0 + 0.15, 0.4), V(-W / 2 - 1.6, 0.25, 0.4)], "condenser_water", { r: 0.09 })];
    const iv = Parts.butterflyValve(0.09, 0.45);
    add("cw_entering_pipe.valve", onPipe("cw_entering_pipe", 0.22, iv));
    // spray distribution: laterals off the header across the cell, a nozzle under each every 0.3 m
    const sp = new THREE.Group();
    const nz = new THREE.InstancedMesh(new THREE.ConeGeometry(0.035, 0.06, 10), MAT.trim, 4 * 6), mn = new THREE.Matrix4();
    let ni = 0;
    for (const x of [-0.8, -0.27, 0.27, 0.8]) {
      sp.add(Parts.mesh(new THREE.CylinderGeometry(0.035, 0.035, Dd - 0.3, 12), MAT.duct).rotateX(Math.PI / 2).translateX(x).translateZ(-(y1 - 0.47)));
      for (let k = 0; k < 6; k++) nz.setMatrixAt(ni++, mn.makeTranslation(x, y1 - 0.53, -Dd / 2 + 0.3 + k * (Dd - 0.6) / 5));
    }
    sp.add(nz);
    add("spray_header", sp);
    // drift eliminators over the spray header: a bank of chevron blades that catch the droplets before the fan
    const de = new THREE.Group(), DE = new THREE.MeshStandardMaterial({ color: 0x5f6a70, roughness: 0.7 });
    for (let i = 0; i < 22; i++) {
      const z = -Dd / 2 + 0.1 + i * (Dd - 0.2) / 21;
      for (const [dy, a] of [[0, 0.6], [0.09, -0.6]]) {
        const b = box(V(-W / 2 + 0.08, -0.05, -0.006), V(W / 2 - 0.08, 0.05, 0.006), DE);
        b.rotation.x = a; b.position.set(0, y1 - 0.25 + dy, z);
        de.add(b);
      }
    }
    add("drift_eliminator", de);
    navLabel("CW from chillers", null, V(W / 2 + 1.4, y1 - 0.05, 0));
    navLabel("CW to chillers", null, V(-W / 2 - 1.4, y0 + 0.55, 0.4));

    // drive and controls on a strut stand on the left, clear of the ladder
    const xd = -W / 2 - 0.6;
    for (const z of [-0.65, 0.05]) for (const dx of [-0.16, 0.16]) K.group.add(box(V(xd + dx - 0.02, 0, z - 0.12), V(xd + dx + 0.02, 1.5, z - 0.08), MAT.frame));
    const d = Parts.vfd();
    d.position.set(xd, 1.05, -0.55);
    add("fan.vfd", d);
    const pn = Plant.panel(0.5, 0.6, 0.2);
    pn.position.set(xd, 1.05, 0.05);
    add("control_panel", pn);
    K.group.add(new THREE.Mesh(new THREE.TubeGeometry(new THREE.CatmullRomCurve3([V(xd, 1.35, -0.55), V(xd, 1.6, -0.6), V(-W / 2 + 0.2, y1 + 0.2, -0.6), V(0.9, y1 + 0.2, -0.75), V(1.1, y1 + 0.25, -0.2), V(1.1, y1 + 0.26, -0.05)]), 40, 0.025, 8), MAT.trim));  // power to the fan motor outside the stack

    return K.finish({
      pad: [V(-W / 2 - 1.9, 0, 0), V(W / 2 + 1.8, y1 + 2.4, 0)],
      update: (t, dt) => { streams.forEach(s => s.update(t, dt)); drops.forEach(p => p.update(t, dt)); fan.rotation.y -= dt * 8 * (fan.speed || 0); },
      setState: s => {
        const p = s.plant;
        if (!p) return;
        fan.speed = p.run ? p.speed / 100 : 0;
        pn.userData.lamp.userData.set(p.run);
        iv.userData.setCommand(p.run ? 1 : 0);
        drops.forEach(d => d.setSpeed(p.run ? 1.2 : 0));
        flows.forEach(f => f.setSpeed(p.run ? 0.8 : 0));
        streams.forEach(st => { st.setSpeed(p.run ? 1.2 * p.speed / 100 : 0); st.setActive(p.run); });
      },
      applyTheme: P => streams.forEach(st => st.setColor(P.air[st.key])),
    });
  }

  return { build };
})();

const HeatExchanger = (() => {
  const { V, MAT, C, box } = Parts;

  function build(data, viewer) {
    const K = Plant.kit(data, viewer), { add, label, navLabel, pipe, onPipe, v } = K;
    const X0 = -1.3, X1 = 1.3, yc = 1.0, R = 0.42, steam = v.primary === "steam";
    K.group.add(box(V(X0 - 0.2, 0, -0.6), V(X1 + 0.6, 0.1, 0.6), MAT.frame, 0.02));
    // saddles with curved cradles, clear of the nozzles
    for (const x of [X0 + 0.8, X1 - 0.55]) {
      K.group.add(box(V(x - 0.1, 0.1, -0.35), V(x + 0.1, yc - R * 0.75, 0.35), MAT.frame));
      const cr = Parts.mesh(new THREE.CylinderGeometry(R + 0.03, R + 0.03, 0.2, 32, 1, true, Math.PI / 2 + 0.75, Math.PI - 1.5), MAT.frame);
      cr.rotation.z = Math.PI / 2; cr.position.set(x, yc, 0);
      cr.material = MAT.frame.clone(); cr.material.side = THREE.DoubleSide;
      K.group.add(cr);
    }
    // shell (primary side) from X0 to the tube sheet at X1; the channel head (hot water side) beyond, bolted on
    const sh = new THREE.Group();
    sh.add(Plant.shell(X0, X1, yc, 0, R, MAT.skin, { cut: 0.8 }));
    sh.add(Plant.dish(X0, yc, 0, R, -1, MAT.skin));
    const tsheet = Parts.mesh(new THREE.CylinderGeometry(R - 0.01, R - 0.01, 0.04, 40), MAT.flange);
    tsheet.rotation.z = Math.PI / 2; tsheet.position.set(X1, yc, 0);
    sh.add(tsheet);
    const XH = Plant.waterBox(sh, X1, yc, 0, R, 1, MAT.duct);
    const part = Parts.mesh(new THREE.BoxGeometry(XH - X1 - 0.02, 0.03, 2 * R - 0.04), MAT.flange);  // pass partition
    part.position.set((X1 + XH) / 2, yc, 0);
    sh.add(part);
    // U-tube bundle: legs from the tube sheet, bends at the far end; segmental baffles along the bundle. One group,
    // so it slides out of the shell in one piece when the view explodes
    const bundle = new THREE.Group();
    bundle.name = "tube_bundle";
    const xb = X0 + 0.3, m = new THREE.Matrix4();
    const tubes = new THREE.InstancedMesh(new THREE.CylinderGeometry(0.02, 0.02, X1 - xb, 8), C.copper, 16);
    const q = new THREE.Quaternion().setFromAxisAngle(V(0, 0, 1), Math.PI / 2);
    let n = 0;
    for (let i = 0; i < 4; i++) for (const dy of [-0.3, -0.15, 0.15, 0.3]) tubes.setMatrixAt(n++, m.compose(V((xb + X1) / 2, yc + dy, -0.24 + i * 0.16), q, V(1, 1, 1)));
    bundle.add(tubes);
    for (let i = 0; i < 4; i++) for (const rr of [0.15, 0.3]) {
      const bd = Parts.mesh(new THREE.TorusGeometry(rr, 0.02, 6, 14, Math.PI), C.copper);
      bd.rotation.z = Math.PI / 2; bd.position.set(xb, yc, -0.24 + i * 0.16);
      bundle.add(bd);
    }
    for (const [x, up] of [[-0.55, true], [0.05, false], [0.65, true]]) {  // baffle: a disc with one segment cut off
      const shp = new THREE.Shape(), a0 = up ? Math.PI * 0.75 : Math.PI * 1.75;  // the open segment at the top, then the bottom
      shp.absarc(0, 0, R - 0.03, a0, a0 + Math.PI * 1.5, false);
      shp.closePath();
      const bf = Parts.mesh(new THREE.ShapeGeometry(shp, 24), new THREE.MeshStandardMaterial({ color: 0x9aa0a6, metalness: 0.5, roughness: 0.45, side: THREE.DoubleSide }));
      bf.rotation.y = Math.PI / 2; bf.position.set(x, yc, 0);
      bundle.add(bf);
    }
    sh.add(bundle);
    add("shell", sh);
    label("Heat exchanger", V(0, yc + R + 0.4, 0.3));

    const prim = steam ? "steam" : "hot_water", pm = steam ? 0xd9dde2 : Parts.MEDIUM.hot_water;
    Parts.MEDIUM.steam = 0xd9dde2;
    const xn = (X1 + XH) / 2;
    const flows = [
      // steam enters large and leaves as condensate in a much smaller line
      pipe("primary_in_pipe", [V(X0 + 0.4, yc + R - 0.02, 0), V(X0 + 0.4, 2.6, 0), V(X0 - 1.4, 2.6, 0)], prim, { r: steam ? 0.1 : 0.07, into: true }),
      pipe("primary_out_pipe", [V(X0 + 0.3, yc - R + 0.02, 0.15), V(X0 + 0.3, 0.3, 0.15), V(X0 - 1.4, 0.3, 0.15)], prim, { r: steam ? 0.04 : 0.05 }),
      pipe("hw_leaving_pipe", [V(xn, yc + R - 0.02, 0), V(xn, 2.3, 0), V(X1 + 1.7, 2.3, 0)], "hot_water", { r: 0.08 }),
      pipe("hw_entering_pipe", [V(xn, yc - R + 0.02, 0), V(xn, 0.35, 0), V(X1 + 1.7, 0.35, 0)], "hot_water", { r: 0.08, into: true }),
    ];
    // nozzles: a welded neck on a reinforcing pad where each pipe leaves the shell or the channel head
    for (const [x, y, z, r, d] of [[X0 + 0.4, yc + R, 0, steam ? 0.1 : 0.07, 1], [X0 + 0.3, yc - R, 0.15, steam ? 0.04 : 0.05, -1], [xn, yc + R, 0, 0.08, 1], [xn, yc - R, 0, 0.08, -1]]) {
      K.group.add(Parts.mesh(new THREE.CylinderGeometry(r * 1.2, r * 1.2, 0.16, 20), MAT.duct).translateX(x).translateY(y + d * 0.06).translateZ(z));
      K.group.add(Parts.mesh(new THREE.CylinderGeometry(r * 2.1, r * 2.1, 0.03, 24), MAT.skin).translateX(x).translateY(y - d * 0.03).translateZ(z));
      K.group.add(Parts.mesh(new THREE.CylinderGeometry(r * 1.7, r * 1.7, 0.04, 24), MAT.flange).translateX(x).translateY(y + d * 0.15).translateZ(z));
    }
    if (steam) {  // steam trap on the condensate line
      const tr = new THREE.Group();
      tr.add(Parts.mesh(new THREE.CylinderGeometry(0.09, 0.09, 0.16, 18), new THREE.MeshStandardMaterial({ color: 0x5a5f66, metalness: 0.6, roughness: 0.4 })));
      tr.add(Parts.mesh(new THREE.CylinderGeometry(0.1, 0.1, 0.03, 18), MAT.flange).translateY(0.09));
      tr.rotation.z = Math.PI / 2;
      K.group.add(onPipe("primary_out_pipe", 0.6, tr));
    }
    let cv = Parts.valve(0.5, new THREE.MeshStandardMaterial({ color: pm }));
    if (steam) {
      // a 1/3 - 2/3 steam station: the large (2/3) valve in the line, the small (1/3) one on a parallel branch behind
      // it; the small valve opens first, the large one takes over above a third of the load
      const st = new THREE.Group(), big = cv, small = Parts.valve(0.5, new THREE.MeshStandardMaterial({ color: pm }));
      big.scale.setScalar(1.5);
      small.scale.setScalar(1.0);
      small.position.set(0, 0, 0.45);
      st.add(big, small);
      const sm = new THREE.MeshStandardMaterial({ color: 0xb9bec4, metalness: 0.5, roughness: 0.45 });
      for (const [a, b] of [[V(-0.42, 0, 0), V(-0.42, 0, 0.45)], [V(0.42, 0, 0), V(0.42, 0, 0.45)], [V(-0.42, 0, 0.45), V(-0.16, 0, 0.45)], [V(0.16, 0, 0.45), V(0.42, 0, 0.45)]]) {
        const c = Parts.mesh(new THREE.CylinderGeometry(0.045, 0.045, a.distanceTo(b), 14), sm);
        c.position.copy(a).add(b).multiplyScalar(0.5);
        c.quaternion.setFromUnitVectors(V(0, 1, 0), b.clone().sub(a).normalize());
        st.add(c);
      }
      for (const x of [-0.42, 0.42]) st.add(Parts.mesh(new THREE.SphereGeometry(0.06, 14, 10), sm).translateX(x));  // tees
      st.userData.setCommand = c => { small.userData.setCommand(Math.min(1, c * 3)); big.userData.setCommand(Math.max(0, (c - 1 / 3) * 1.5)); };
      cv = st;
    }
    add("primary_in_pipe.valve", onPipe("primary_in_pipe", 0.7, cv));
    navLabel(steam ? "Steam in" : "Primary in", null, V(X0 - 1.2, 2.95, 0));
    navLabel(steam ? "Condensate" : "Primary out", null, V(X0 - 1.2, 0.65, 0.15));
    navLabel("HW supply", null, V(X1 + 1.5, 2.65, 0));
    navLabel("HW return", null, V(X1 + 1.5, 0.7, 0));
    const pn = Plant.panel(0.5, 0.6, 0.2);
    pn.position.set(0, 0.5, 0.75);
    add("control_panel", pn);

    return K.finish({
      pad: [V(X0 - 1.6, 0, 0), V(X1 + 1.9, 3.0, 0)],
      setState: s => {
        const p = s.plant;
        if (!p) return;
        cv.userData.setCommand(p.firing / 100);
        pn.userData.lamp.userData.set(p.run);
        flows.forEach((f, i) => f.setSpeed(i < 2 ? 0.9 * p.firing / 100 : p.run ? 0.8 : 0.15));
      },
    });
  }

  return { build };
})();

const Meter = (() => {
  const { V, MAT, C, box } = Parts;
  const LINE = { electric: 0x3a3e44, gas: 0xe0b23a, water: 0x2f80d8, chilled_water: 0x2f80d8, hot_water: 0xd6493f };

  function build(data, viewer) {
    const K = Plant.kit(data, viewer), { add, label, pipe, onPipe, v } = K;
    const kind = v.kind || "electric", yc = 1.2;
    Parts.MEDIUM[`meter_${kind}`] = LINE[kind] ?? 0x888888;
    const elec = kind === "electric", lz = elec ? -0.12 : 0;
    // electric: the service conduit rises from the floor into the CT cabinet, a nipple joins it to the fused disconnect,
    // and the load conduit drops out of the disconnect; the cabinets hide the conductors inside them
    const line = pipe("line", elec ? [V(-1.2, 0, lz), V(-1.2, yc - 0.2, lz), V(1.12, yc - 0.2, lz), V(1.12, 0, lz)]
                                   : [V(-2.2, yc, lz), V(2.2, yc, lz)], `meter_${kind}`, { r: elec ? 0.04 : 0.08, markers: !elec });
    const GREY = new THREE.MeshStandardMaterial({ color: 0xb9bdc2, metalness: 0.35, roughness: 0.45 });
    const body = new THREE.Group();
    if (elec) {
      // on a plywood backboard: CT cabinet, meter socket with the round meter, fused disconnect, joined by the conduit
      K.group.add(Parts.fabric(box(V(-1.85, 0.3, -0.32), V(1.85, 2.6, -0.28), new THREE.MeshStandardMaterial({ color: 0xa8956f, roughness: 0.9 }))));
      // CT cabinet to the meter socket: a short conduit from the cabinet top into the socket's side, locknut rings
      const sec = Parts.pipeRun([V(-1.3, yc + 0.55, -0.14), V(-1.3, yc + 0.75, -0.14), V(-0.3, yc + 0.75, -0.14)], `meter_${kind}`, 0.025, { markers: false, flanges: false });
      K.group.add(sec);
      // and on from the socket's other side down into the disconnect: the metering circuit runs CT -> meter -> load
      const sec2 = [V(0.3, yc + 0.75, -0.14), V(1.12, yc + 0.75, -0.14), V(1.12, yc + 0.4, -0.14)];
      K.group.add(Parts.pipeRun(sec2, `meter_${kind}`, 0.025, { markers: false, flanges: false }));
      for (const pts of [[V(-1.3, yc + 0.55, -0.14), V(-1.3, yc + 0.75, -0.14), V(-0.3, yc + 0.75, -0.14)], sec2]) {
        const pr = Parts.particles(pts, 0xf2c230, { size: 0.02, spacing: 0.08 });
        K.group.add(pr.mesh); K.water.push(pr);
      }
      for (const [p, rx, rz] of [[V(-1.3, yc + 0.56, -0.14), 0, 0], [V(-0.31, yc + 0.75, -0.14), 0, Math.PI / 2],
                                 [V(-1.2, yc - 0.54, lz), 0, 0], [V(1.12, yc - 0.39, lz), 0, 0],
                                 [V(-0.86, yc - 0.2, lz), 0, Math.PI / 2], [V(0.86, yc - 0.2, lz), 0, Math.PI / 2]]) {
        const ln = Parts.mesh(new THREE.CylinderGeometry(0.06, 0.06, 0.025, 6), MAT.flange);
        ln.rotation.set(rx, 0, rz); ln.position.copy(p); K.group.add(ln);
      }
      // straps holding the risers to the board
      for (const [x, y] of [[-1.2, 0.35], [1.12, 0.35]]) K.group.add(box(V(x - 0.07, y - 0.02, -0.28), V(x + 0.07, y + 0.02, -0.06), MAT.trim));
      body.add(box(V(-0.3, -0.42, -0.2), V(0.3, 0.42, 0.1), GREY, 0.02));
      const ring = Parts.mesh(new THREE.TorusGeometry(0.21, 0.025, 10, 40), MAT.trim);
      ring.position.set(0, 0.05, 0.11); body.add(ring);
      body.add(Parts.mesh(new THREE.CylinderGeometry(0.2, 0.2, 0.04, 32), new THREE.MeshStandardMaterial({ color: 0xf2f2ef, roughness: 0.4 })).rotateX(Math.PI / 2).translateY(0.05).translateZ(-0.12));
      const dome = Parts.mesh(new THREE.SphereGeometry(0.2, 32, 16, 0, Math.PI * 2, 0, Math.PI / 2), MAT.glass);
      dome.rotation.x = Math.PI / 2; dome.scale.set(1, 0.55, 1); dome.position.set(0, 0.05, 0.12); body.add(dome);
      const ct = box(V(-1.55, yc - 0.55, -0.27), V(-0.85, yc + 0.55, 0.0), GREY, 0.02);
      const disc = box(V(0.85, yc - 0.4, -0.27), V(1.4, yc + 0.4, 0.0), GREY, 0.02);
      const handle = box(V(1.41, yc - 0.1, -0.12), V(1.47, yc + 0.18, -0.06), new THREE.MeshStandardMaterial({ color: 0x2b2d31 }));
      K.group.add(ct, disc, handle);
      for (const x of [-1.2, 1.12]) K.group.add(box(V(x - 0.08, yc + 0.25, 0.0), V(x + 0.08, yc + 0.33, 0.01), new THREE.MeshBasicMaterial({ color: 0xf2c230 })));  // warning labels
    } else {
      body.add(Parts.mesh(new THREE.CylinderGeometry(0.2, 0.2, 0.5, 28), new THREE.MeshStandardMaterial({ color: 0x2f5d8c, metalness: 0.4, roughness: 0.45 })).rotateZ(Math.PI / 2));
      for (const x of [-0.27, 0.27]) body.add(Parts.mesh(new THREE.CylinderGeometry(0.15, 0.15, 0.05, 24), MAT.flange).rotateZ(Math.PI / 2).translateY(-x));
      body.add(box(V(-0.2, 0.15, -0.16), V(0.2, 0.5, 0.16), new THREE.MeshStandardMaterial({ color: 0xd8dade, roughness: 0.5 }), 0.02));
      // isolation valves either side, a strainer upstream, stands under the line
      K.group.add(onPipe("line", 0.12, Parts.isoValve(0.08)), onPipe("line", 0.88, Parts.isoValve(0.08)), onPipe("line", 0.28, Parts.strainer(0.08)));
      for (const x of [-1.9, 1.9]) K.group.add(Parts.pipeStand(V(x, yc, 0), 0.08));
      if (/water/.test(kind)) for (const x of [-0.8, 0.8]) {  // thermal meter: a temperature sensor each side, wired to it
        const s = Parts.sensor("temperature");
        s.scale.setScalar(0.7);
        s.position.set(x, yc + 0.08, 0);
        K.group.add(s);
      }
    }
    body.position.set(0, elec ? yc + 0.75 : yc, elec ? -0.05 : 0);
    add("meter_body", body);
    // an LCD with segment digits (a drawn texture; the live value is on the point's card)
    let lcd = C.screen;
    if (elec && typeof document !== "undefined") {
      const cv = document.createElement("canvas"); cv.width = 256; cv.height = 96;
      const x = cv.getContext("2d");
      x.fillStyle = "#9fb59a"; x.fillRect(0, 0, 256, 96);
      x.fillStyle = "#1d2a1d"; x.font = "bold 58px 'Courier New', monospace"; x.textBaseline = "middle";
      x.fillText("012794", 12, 50); x.font = "bold 22px sans-serif"; x.fillText("kWh", 200, 74);
      const tex = new THREE.CanvasTexture(cv);
      tex.colorSpace = THREE.SRGBColorSpace;
      lcd = new THREE.MeshStandardMaterial({ map: tex, emissive: 0x30402c, emissiveIntensity: 0.4, roughness: 0.4 });
    }
    const disp = Parts.mesh(new THREE.PlaneGeometry(0.14, 0.05), lcd);
    disp.position.set(0, elec ? yc + 0.72 : yc + 0.36, elec ? 0.07 : 0.17);
    add("display", disp);
    label({ electric: "Electric meter", gas: "Gas meter", water: "Water meter", chilled_water: "Thermal meter (CHW)", hot_water: "Thermal meter (HW)" }[kind] || "Meter", V(0, yc + 1.4, 0.3));
    return K.finish({
      pad: [V(-2.4, 0, 0), V(2.4, yc + 1.6, 0)],
      setState: s => { line.setSpeed(s.plant ? 0.4 + 0.8 * (s.plant.load || 0) : 0.4); },
    });
  }

  return { build };
})();
