// Zone units with their own controls: unit heater and ductless split. build(payload, viewer) -> the model API
// (see plant.js). Part names match anchors.yaml.
//   Unit heater: casing hung from the structure, fan at the back, heater (glowing electric elements, or a hot water
//   coil with its valve) and discharge louvers; a wall thermostat and a disconnect. Elements glow with the heat %.
//   Split system: indoor wall head with its cross-flow fan, refrigerant lines through the outside wall to the
//   condensing unit (fan and compressor), the vendor's BACnet gateway and the wired zone controller.
const UnitHeater = (() => {
  const { V, MAT, C, box, flow } = Parts;
  const WALL = new THREE.MeshStandardMaterial({ color: 0x8f949a, roughness: 0.92 });  // painted block, not glare white

  function build(data, viewer) {
    const K = Plant.kit(data, viewer), { add, label, navLabel, v } = K;
    const streams = [];
    const stream = (key, pts, opts) => { const f = flow(pts, viewer.theme().air[key], opts); f.key = key; streams.push(f); K.group.add(f.mesh); return f; };
    const yc = 2.5, L = 0.78, H = 0.62, D = 0.72, ya = yc - H / 2, yb = yc + H / 2;

    const cs = VAV.casing(0, L, ya, yb, D, { doors: [], seams: [L / 2], open: true });  // no side door; ends are fan and louvers
    {  // the fan panel closes the back end round the fan's orifice, so no gap shows between ring and casing
      const s = new THREE.Shape();
      s.moveTo(-D / 2, -H / 2); s.lineTo(D / 2, -H / 2); s.lineTo(D / 2, H / 2); s.lineTo(-D / 2, H / 2); s.closePath();
      const h = new THREE.Path(); h.absarc(0, 0, 0.3, 0, Math.PI * 2, true); s.holes.push(h);
      const fp = Parts.mesh(new THREE.ExtrudeGeometry(s, { depth: 0.03, bevelEnabled: false, curveSegments: 40 }), MAT.skin);
      fp.rotation.y = Math.PI / 2;  // shape plane to the y-z end; the depth runs along +x into the casing
      fp.position.set(0, yc, 0);
      cs.group.add(fp);
    }
    add("casing", cs.group);
    // hung from the deck above on threaded rods to a strut channel, angle brackets on the casing
    const yD = yb + 0.45;  // hung close under the deck
    const deck = box(V(-2.4, yD, -1.5), V(L + 1.0, yD + 0.13, 0.7), new THREE.MeshStandardMaterial({ color: 0x6f7378, roughness: 0.9 }));
    deck.castShadow = false;
    K.group.add(Parts.fabric(deck));
    K.group.add(box(V(-0.1, yD - 0.07, -0.03), V(L + 0.1, yD, 0.03), MAT.frame));
    for (const x of [0.15, L - 0.15]) {
      K.group.add(box(V(x - 0.012, yb, -0.012), V(x + 0.012, yD - 0.07, 0.012), MAT.trim));
      K.group.add(box(V(x - 0.06, yb, -0.05), V(x + 0.06, yb + 0.04, 0.05), MAT.frame));
    }

    // propeller fan at the back: hub, pitched blades, motor behind, concentric wire guard; the guard ring glows
    // with the status like the other fans
    const fg = new THREE.Group(), wheel = new THREE.Group();
    wheel.add(Parts.mesh(new THREE.CylinderGeometry(0.05, 0.05, 0.08, 16), MAT.trim).rotateZ(Math.PI / 2));
    for (let i = 0; i < 4; i++) {
      const bl = new THREE.Group(), b = box(V(-0.006, 0.04, -0.06), V(0.006, 0.25, 0.06), C.blade, 0.01);
      b.rotation.y = 0.45;
      bl.add(b); bl.rotation.x = i * Math.PI / 2; wheel.add(bl);
    }
    fg.add(wheel);
    const fm = Parts.motor(0.2, 0.08);
    fm.rotation.y = Math.PI / 2; fm.position.set(-0.14, 0, 0);
    fg.add(fm);
    // OSHA guard over the back: a short orifice ring round the blades, concentric wire rings and spokes behind the
    // motor, which mounts on them
    fg.add(Parts.mesh(new THREE.CylinderGeometry(0.3, 0.3, 0.1, 40, 1, true), new THREE.MeshStandardMaterial({ color: 0x8a8f96, metalness: 0.4, roughness: 0.5, side: THREE.DoubleSide })).rotateZ(Math.PI / 2).translateY(0.05));
    for (let i = 1; i <= 4; i++) fg.add(Parts.mesh(new THREE.TorusGeometry(0.07 * i, 0.005, 6, 32), MAT.frame).rotateY(Math.PI / 2).translateZ(-0.25));
    for (let i = 0; i < 4; i++) { const sp = new THREE.Group(); sp.add(box(V(-0.255, 0, -0.004), V(-0.245, 0.3, 0.004), MAT.frame)); sp.rotation.x = i * Math.PI / 2 + Math.PI / 4; fg.add(sp); }
    const ringMat = new THREE.MeshStandardMaterial({ color: 0x2fd36b, emissive: 0x2fd36b, emissiveIntensity: 2.2 });
    fg.add(Parts.mesh(new THREE.TorusGeometry(0.29, 0.012, 8, 40), ringMat).rotateY(Math.PI / 2).translateZ(0.03));
    fg.position.set(0.0, yc, 0);
    const f = { group: fg, wheel, setStatus: s => { const c = s === "on" ? 0x2fd36b : 0x6b7178; ringMat.color.set(c); ringMat.emissive.set(c); ringMat.emissiveIntensity = s === "on" ? 2.2 : 0.1; } };
    add("fan", fg);

    // heater: electric elements (U-shaped rods that glow) or a hot water coil with its valve
    const glow = new THREE.MeshStandardMaterial({ color: 0x5a2a1e, emissive: 0xff5a1f, emissiveIntensity: 0, metalness: 0.4, roughness: 0.5 });
    const water = [];
    if (v.hot_water) {
      const k = Parts.coil(H - 0.14, D - 0.2, { medium: "hot_water", thick: 0.14, pitch: 0.04 });
      const kp = V(L * 0.6, yc, -0.05);
      k.position.copy(kp);
      add("heater", k);
      const st = k.userData.stubs.supply.clone().add(kp);
      const vl = Parts.valve(0.5, k.userData.medium);
      vl.rotation.y = Math.PI / 2;
      vl.position.copy(st).add(V(0, 0, -0.2));
      add("heater.valve", vl);
      const ends = { supply: st, return: k.userData.stubs.return.clone().add(kp) };
      for (const [side, e] of Object.entries(ends)) {
        const run = [e.clone(), V(e.x, yb + 0.4 + (side === "return" ? 0.1 : 0), e.z), V(e.x, yb + 0.4 + (side === "return" ? 0.1 : 0), -1.4)];
        K.group.add(Parts.pipeRun(run, "hot_water", 0.03));
        const pr = Parts.particles(side === "supply" ? run.slice().reverse() : run, Parts.MEDIUM.hot_water, { size: 0.018, spacing: 0.09 });
        K.group.add(pr.mesh);
        water.push(pr);
      }
      navLabel("HW", null, V(st.x, yb + 0.7, -1.3));
    } else {
      const el = new THREE.Group();
      el.add(box(V(-0.04, -H / 2 + 0.06, -D / 2 + 0.06), V(0.04, -H / 2 + 0.09, D / 2 - 0.06), MAT.frame));
      el.add(box(V(-0.04, H / 2 - 0.09, -D / 2 + 0.06), V(0.04, H / 2 - 0.06, D / 2 - 0.06), MAT.frame));
      for (let i = 0; i < 6; i++) {
        const z = -D / 2 + 0.1 + i * (D - 0.2) / 5;
        const rod = Parts.mesh(new THREE.CylinderGeometry(0.014, 0.014, H - 0.16, 10), glow);
        rod.position.set(0, 0, z);
        el.add(rod);
        for (let j = 0; j < 4; j++) {  // fins on the element
          const fin = Parts.mesh(new THREE.TorusGeometry(0.03, 0.006, 6, 14), MAT.trim);
          fin.rotation.x = Math.PI / 2;
          fin.position.set(0, -H / 2 + 0.16 + j * (H - 0.32) / 3, z);
          el.add(fin);
        }
      }
      el.position.set(L * 0.6, yc, 0);
      add("heater", el);
      add("heater.valve", new THREE.Group());  // electric: no valve (the anchor list stays complete)
      label("Electric heat", V(L * 0.6, ya - 0.15, D / 2 + 0.05));  // under the casing, on the element, clear of the rods
    }

    // discharge louvers, angled down
    const lv = new THREE.Group();
    lv.add(box(V(-0.03, ya, -D / 2), V(0.0, yb, D / 2), MAT.frame));
    for (let i = 0; i < 5; i++) {
      const b = box(V(-0.06, -0.012, -D / 2 + 0.04), V(0.1, 0.012, D / 2 - 0.04), C.blade);
      b.rotation.z = -0.5;
      b.position.set(0.04, ya + 0.08 + i * 0.11, 0);
      lv.add(b);
    }
    lv.position.set(L, 0, 0);
    add("louvers", lv);
    // a heater: cool room air in (blue), warm air out (red), down along the louvers' angle
    // room air drawn in behind the fan, in free air in front of the wall; warm air starts clear of the louver blades
    // room air drawn straight into the fan guard (on its axis, and in from the side); warm air out of the louver
    // face, down at the blades' angle
    stream("supply", [V(-1.05, yc, 0), V(-0.3, yc, 0)], { size: 0.5, spacing: 0.3, groups: 2, gap: 0.11 });
    stream("supply", [V(-0.75, yc - 0.55, 0.35), V(-0.32, yc - 0.12, 0.08)], { size: 0.4, spacing: 0.3, groups: 1, gap: 0.1 });
    stream("return", [V(0.3, yc, D / 2 - 0.08), V(L - 0.05, yc, D / 2 - 0.08)], { size: 0.45, spacing: 0.28, groups: 2, gap: 0.1 });
    stream("return", [V(L + 0.08, yc, 0), V(L + 0.55, yc - 0.27, 0), V(L + 1.1, yc - 0.58, 0)], { size: 0.55, spacing: 0.28, groups: 2, gap: 0.12 });
    label("Room air", V(-0.95, yc + 0.28, 0));
    label("Warm air", V(L + 0.8, yc - 0.05, 0.3));

    // wall with the thermostat and the disconnect
    const zw = -1.5;
    K.group.add(Parts.fabric(box(V(-2.4, 0, zw - 0.08), V(L + 1.0, yD, zw), WALL, 0.01)));
    const ts = new THREE.Group();  // a white line-voltage thermostat with a dial
    ts.add(box(V(-0.08, -0.12, 0), V(0.08, 0.12, 0.05), new THREE.MeshStandardMaterial({ color: 0xeef0f2, roughness: 0.4 }), 0.02));
    ts.add(Parts.mesh(new THREE.CylinderGeometry(0.045, 0.045, 0.02, 24), MAT.frame).rotateX(Math.PI / 2).translateY(0.06).translateZ(-0.03));  // after the turn: y is out of the wall, -z is up
    ts.add(box(V(-0.05, -0.09, 0.05), V(0.05, -0.05, 0.055), C.screen));
    ts.scale.setScalar(0.6);  // a line-voltage thermostat is a small box
    ts.position.set(-2.0, 1.45, zw);  // upstream of the unit, out of its warm-air plume
    add("thermostat", ts);
    label("Thermostat", V(-2.0, 1.2, zw + 0.1));
    const dc = new THREE.Group();
    dc.add(box(V(-0.15, -0.2, 0), V(0.15, 0.2, 0.14), new THREE.MeshStandardMaterial({ color: 0xc9ccd0, roughness: 0.5 }), 0.02));
    const lamp = Plant.lamp(0.03);
    lamp.position.set(0, 0.1, 0.15);
    dc.add(lamp);
    dc.scale.setScalar(0.75);
    dc.position.set(-1.35, 1.6, zw);  // beside the unit, in reach, clear of it and below the air it draws in
    add("controller", dc);
    label("Disconnect", V(-1.35, 1.25, zw + 0.1));
    // the feed comes down the wall from the deck into the disconnect's top; the load conduit leaves its side, runs
    // along the wall, up, and over to the junction box on the unit's top at its back end
    const CON = { color: 0x8a8f96, markers: false, flanges: false };
    K.group.add(Parts.pipeRun([V(-1.35, yD, zw + 0.06), V(-1.35, 1.75, zw + 0.06)], "conduit", 0.018, CON));
    K.group.add(Parts.pipeRun([V(-1.22, 1.6, zw + 0.06), V(-0.55, 1.6, zw + 0.06), V(-0.55, yb + 0.12, zw + 0.06), V(-0.55, yb + 0.12, -0.12), V(0.12, yb + 0.12, -0.12), V(0.12, yb, -0.12)],
                              "conduit", 0.018, CON));
    K.group.add(box(V(0.04, yb, -0.2), V(0.2, yb + 0.08, -0.04), MAT.frame, 0.01));  // junction box

    const model = K.finish({
      front: cs.front,
      pad: [V(-1.6, 0, 0), V(L + 1.6, yb + 1.0, 0)],
      update: (t, dt) => {
        streams.forEach(s => s.update(t, dt));
        water.forEach(w => w.update(t, dt));
        f.wheel.rotation.x -= dt * 14 * (f.speed || 0);
      },
      setState: s => {
        const u = s.unit;
        if (!u) return;
        f.speed = u.run ? 1 : 0;
        f.setStatus(u.run ? "on" : "off");
        lamp.userData.set(u.run);
        glow.emissiveIntensity = 2.4 * u.heat / 100;
        K.parts["heater.valve"]?.userData.setCommand?.(u.heat / 100);
        water.forEach(w => w.setSpeed(0.5 * u.heat / 100));
        streams.forEach(st => { st.setSpeed(u.run ? 1.1 : 0); st.setActive(u.run); });
      },
      applyTheme: P => streams.forEach(st => st.setColor(P.air[st.key])),
    });
    // frame the unit with its thermostat and disconnect, not the whole wall
    const near = new THREE.Box3(V(-2.2, 1.0, zw), V(L + 1.3, yD, D / 2 + 0.3));
    model.viewBounds = { hero: near, fit: near };
    // a unit heater is read from its discharge side: the hero view looks at the louvers, the fan guard behind
    model.viewDirs = { hero: [0.45, 0.3, 1], fit: [0.45, 0.3, 1] };
    return model;
  }

  return { build };
})();

const Split = (() => {
  const { V, MAT, C, box, flow } = Parts;
  const WHITE = new THREE.MeshStandardMaterial({ color: 0xeef0f2, metalness: 0.05, roughness: 0.35 });
  const WALL = new THREE.MeshStandardMaterial({ color: 0xc9ccd1, roughness: 0.85 });

  function crossFlow(len, r) {  // tangential fan wheel along x
    const g = new THREE.Group();
    for (let i = 0; i < 18; i++) {
      const a = i / 18 * Math.PI * 2;
      const b = box(V(-len / 2, -0.004, -0.02), V(len / 2, 0.004, 0.02), MAT.frame);
      b.position.set(0, Math.sin(a) * r, Math.cos(a) * r);
      b.rotation.x = a + 0.6;
      g.add(b);
    }
    for (const x of [-len / 2, 0, len / 2]) g.add(Parts.mesh(new THREE.CylinderGeometry(r, r, 0.01, 24), MAT.trim).rotateZ(Math.PI / 2).translateY(x));
    return g;
  }

  function build(data, viewer) {
    const K = Plant.kit(data, viewer), { add, label, v } = K;
    const streams = [];
    const stream = (key, pts, opts) => { const f = flow(pts, viewer.theme().air[key], opts); f.key = key; streams.push(f); K.group.add(f.mesh); return f; };
    const zw = -0.9, xOut = 1.6;

    // room: back wall, outside wall
    K.group.add(Parts.fabric(box(V(-2.4, 0, zw - 0.1), V(xOut, 3.0, zw), WALL, 0.01)));
    // the outside wall: full height at the corner, cut low in front of it (a section) so the line set shows outside
    const CUT = new THREE.MeshStandardMaterial({ color: 0x3b3d41, roughness: 0.9 }), zCut = -0.4, hCut = 1.1;
    K.group.add(Parts.fabric(box(V(xOut, 0, zw - 0.1), V(xOut + 0.18, 3.0, zCut), WALL, 0.01)));
    K.group.add(Parts.fabric(box(V(xOut, 0, zCut), V(xOut + 0.18, hCut, 0.6), WALL, 0.01)));
    K.group.add(Parts.fabric(box(V(xOut - 0.002, hCut, zCut), V(xOut + 0.212, hCut + 0.02, 0.6), CUT)));
    K.group.add(Parts.fabric(box(V(xOut - 0.002, hCut, zCut), V(xOut + 0.212, 3.0, zCut + 0.012), CUT)));

    // indoor head: rounded white casing, front lower panel cut away to show the fan
    const yi = 2.35, hw = 1.0, hh = 0.32, hd = 0.26, zi = zw + hd / 2;
    const head = new THREE.Group();
    // the casing is a cover (X-ray and the cut-away show the evaporator coil and the fan inside); a back plate stays
    const hc = Parts.cover(box(V(-hw / 2, -hh / 2 + 0.08, -hd / 2 + 0.02), V(hw / 2, hh / 2, hd / 2), WHITE, 0.05));
    hc.name = "front_wall";
    head.add(hc);
    head.add(box(V(-hw / 2, -hh / 2 + 0.08, -hd / 2), V(hw / 2, hh / 2, -hd / 2 + 0.02), WHITE));
    const ec = Parts.coil(hh - 0.12, hw - 0.12, { medium: "chilled_water", thick: 0.05, pitch: 0.03, stubs: false });
    ec.rotation.set(0.45, Math.PI / 2, 0);  // slanted over the fan: turned to run along the unit, then tilted
    ec.position.set(0, 0.05, 0.0);
    head.add(ec);
    head.add(box(V(-hw / 2, -hh / 2, -hd / 2), V(hw / 2, -hh / 2 + 0.09, -hd / 2 + 0.06), WHITE, 0.02));
    const vane = box(V(-hw / 2 + 0.05, -0.008, 0), V(hw / 2 - 0.05, 0.008, 0.1), WHITE);
    vane.position.set(0, -hh / 2 + 0.02, hd / 2 - 0.08);
    vane.rotation.x = 0.5;
    head.add(vane);
    const disp = Plant.lamp(0.012);
    disp.position.set(hw / 2 - 0.1, 0.0, hd / 2 + 0.005);
    head.add(disp);
    head.position.set(-0.4, yi, zi);
    add("indoor_unit", head);
    const cf = crossFlow(hw - 0.12, 0.05);
    cf.position.set(-0.4, yi - hh / 2 + 0.06, zi + 0.03);
    add("indoor_unit.fan", cf);
    label("Indoor unit", V(-0.4, yi + 0.45, zi + 0.2));
    const supply = stream("supply", [V(-0.4, yi - 0.25, zi + 0.25), V(-0.4, yi - 0.7, zi + 0.9), V(-0.4, 0.8, zi + 1.4)], { size: 0.6, spacing: 0.3, groups: 2, gap: 0.12, normal: V(1, 0, 0) });
    stream("return", [V(-0.4, yi + 0.9, zi + 0.35), V(-0.4, yi + 0.2, zi + 0.35)], { size: 0.5, spacing: 0.28, groups: 2, gap: 0.11, normal: V(1, 0, 0) });

    // the line set: suction (larger, insulated) and liquid lines, with the condensate drain bundled under them.
    // Along the back wall in a cover from the indoor unit, through the outside wall high up, down its outside face in a
    // second cover, then along the pad's back to the outdoor unit's service valves
    const lines = new THREE.Group(), xV = xOut + 1.4 + 0.54, xR = xOut + 2.1, xE = xOut + 0.32, zp = zw + 0.35;
    // suction: the larger line, insulated (black), indoor coil -> compressor; liquid: the smaller bare copper line,
    // outdoor coil -> indoor coil. Arrows with the flow in cooling (a heat pump reverses them in heating)
    // the suction line in front (towards the room), the liquid line behind it and lower, so both show
    for (const [dz, dy, r, yv, suction] of [[0.09, 0, 0.04, 0.44, true], [0, -0.1, 0.016, 0.34, false]]) {
      const y = yi - 0.05 + dy, z = zw + 0.06 + dz, ze = zp + dz;
      const run = [V(0.12, y, z), V(1.45, y, z), V(1.45, y, ze), V(xE, y, ze), V(xE, 0.6 + dz, ze), V(xR, 0.6 + dz, ze),
                   V(xR, yv, ze), V(xR, yv, 0.05), V(xV, yv, 0.05)];
      lines.add(Parts.pipeRun(suction ? run : run.slice().reverse(), "refrigerant", r, { color: suction ? 0x1d1f22 : 0xc27a43, flanges: false }));
    }
    label("Suction · insulated →", V(0.8, yi + 0.12, zw + 0.25), "note");  // indoors, where both lines run open
    label("← Liquid line", V(0.8, yi - 0.25, zw + 0.3), "note");
    // condensate: from the indoor unit's drain pan, under the line set, out through the wall and down to grade
    lines.add(Parts.pipeRun([V(0.0, yi - 0.17, zw + 0.06), V(0.12, yi - 0.17, zw + 0.06), V(1.45, yi - 0.17, zw + 0.06), V(1.45, yi - 0.17, zp - 0.07),
         V(xE, yi - 0.17, zp - 0.07), V(xE, 0.15, zp - 0.07), V(xE + 0.15, 0.04, zp - 0.07)], "condensate", 0.016, { color: 0x8b9198, flanges: false }));
    label("Condensate drain · from the pan", V(1.0, yi - 0.42, zw + 0.3), "note");
    // no line-set covers: both lines and the drain run open on the wall, so their sizes and insulation read; a
    // sleeve and escutcheons at the penetration
    const LSC = new THREE.MeshStandardMaterial({ color: 0xe6e8ea, roughness: 0.5 });
    for (const x of [xOut - 0.01, xOut + 0.19]) {
      const es = Parts.mesh(new THREE.CylinderGeometry(0.13, 0.13, 0.02, 24), LSC);
      es.rotation.z = Math.PI / 2; es.position.set(x, yi - 0.1, zp + 0.02); lines.add(es);
    }
    add("refrigerant_lines", lines);
    label("Refrigerant lines", V(0.8, yi + 0.35, zw + 0.3));
    // outside: brick on the wall's outer face, grass to the pad
    const BRICK = new THREE.MeshStandardMaterial({ color: 0x8e5b48, roughness: 0.9 });
    K.group.add(Parts.fabric(box(V(xOut + 0.18, 0, zw - 0.1), V(xOut + 0.21, 3.0, -0.4), BRICK)));
    K.group.add(Parts.fabric(box(V(xOut + 0.18, 0, -0.4), V(xOut + 0.21, 1.1, 0.6), BRICK)));
    K.group.add(Parts.fabric(box(V(xOut + 0.21, 0, -1.2), V(xOut + 3.0, 0.015, 1.2), new THREE.MeshStandardMaterial({ color: 0x55684a, roughness: 1 }))));
    label("Inside", V(-1.9, 0.25, zw + 0.4));
    label("Outside", V(xOut + 2.6, 0.25, 0.9));

    // outdoor condensing unit on a pad, side panel cut away to show the compressor
    const xo = xOut + 1.4, wo = 1.0, ho = 0.8, dO = 0.4;
    K.group.add(box(V(xo - 0.65, 0, -0.5), V(xo + 0.65, 0.1, 0.5), new THREE.MeshStandardMaterial({ color: 0x9a9da2, roughness: 0.9 }), 0.01));
    const ou = new THREE.Group();
    ou.add(box(V(-wo / 2, 0, -dO / 2), V(wo / 2, ho, -dO / 2 + 0.03), WHITE));
    ou.add(box(V(-wo / 2, ho - 0.03, -dO / 2), V(wo / 2, ho, dO / 2), WHITE));
    ou.add(box(V(-wo / 2, 0, -dO / 2), V(-wo / 2 + 0.03, ho, dO / 2), WHITE));
    const front = new THREE.Shape();
    front.moveTo(-wo / 2, 0); front.lineTo(wo / 2 - 0.3, 0); front.lineTo(wo / 2 - 0.3, ho); front.lineTo(-wo / 2, ho); front.closePath();
    const hole = new THREE.Path(); hole.absarc(-0.12, ho / 2, 0.3, 0, Math.PI * 2, true); front.holes.push(hole);
    ou.add(Parts.mesh(new THREE.ExtrudeGeometry(front, { depth: 0.02, bevelEnabled: false, curveSegments: 40 }), WHITE).translateZ(dO / 2 - 0.02));
    for (let i = 0; i < 4; i++) ou.add(Parts.mesh(new THREE.TorusGeometry(0.08 + i * 0.07, 0.006, 6, 32), MAT.frame).translateX(-0.12).translateY(ho / 2).translateZ(dO / 2 + 0.01));
    {  // the compressor compartment closed (X-ray and the cut-away show it), the coil behind a grille on the left
      const cp = new THREE.Group();
      cp.add(box(V(wo / 2 - 0.3, 0, dO / 2 - 0.02), V(wo / 2, ho, dO / 2), WHITE));
      cp.add(box(V(wo / 2 - 0.03, 0, -dO / 2), V(wo / 2, ho, dO / 2), WHITE));
      for (let i = 0; i < 3; i++) cp.add(box(V(wo / 2 - 0.27, 0.12 + i * 0.05, dO / 2), V(wo / 2 - 0.05, 0.135 + i * 0.05, dO / 2 + 0.008), MAT.seam));
      cp.name = "front_wall";
      ou.add(Parts.cover(cp));
      const fins = new THREE.InstancedMesh(new THREE.BoxGeometry(0.004, ho - 0.08, 0.02), C.fin, 40), m4 = new THREE.Matrix4();
      for (let i = 0; i < 40; i++) fins.setMatrixAt(i, m4.makeTranslation(-wo / 2 + 0.02 + i * (wo - 0.04) / 40, ho / 2, -dO / 2 - 0.012));
      ou.add(fins);
      for (let i = 0; i < 9; i++) ou.add(box(V(-wo / 2 - 0.012, 0.06 + i * 0.08, -dO / 2 + 0.02), V(-wo / 2 - 0.004, 0.075 + i * 0.08, dO / 2 - 0.02), MAT.frame));
      for (const y of [0.18, 0.28]) {  // service valves where the line set lands
        const sv = Parts.mesh(new THREE.CylinderGeometry(0.025, 0.025, 0.07, 12), C.brass);
        sv.rotation.z = Math.PI / 2; sv.position.set(wo / 2 + 0.035, y, 0.05);
        ou.add(sv);
      }
      for (const x of [-wo / 2 + 0.1, wo / 2 - 0.1]) ou.add(box(V(x - 0.06, -0.06, -dO / 2 + 0.02), V(x + 0.06, 0, dO / 2 - 0.02), MAT.frame));  // feet
    }
    ou.position.set(xo, 0.16, 0);
    add("outdoor_unit", ou);
    const prop = new THREE.Group();
    for (let i = 0; i < 3; i++) {
      const b = box(V(0, -0.05, -0.005), V(0.26, 0.05, 0.005), MAT.frame);
      const g = new THREE.Group(); g.add(b); g.rotation.z = i * Math.PI * 2 / 3; prop.add(g);
    }
    prop.position.set(xo - 0.12, 0.16 + ho / 2, dO / 2 - 0.08);
    K.group.add(prop);
    const comp = new THREE.Group();
    const CMP = new THREE.MeshStandardMaterial({ color: 0x2b2d31, metalness: 0.5, roughness: 0.4 });
    comp.add(Parts.mesh(new THREE.CylinderGeometry(0.12, 0.12, 0.4, 24), CMP));
    comp.add(Parts.mesh(new THREE.SphereGeometry(0.12, 20, 10, 0, Math.PI * 2, 0, Math.PI / 2), CMP).translateY(0.2));
    comp.add(Parts.mesh(new THREE.CylinderGeometry(0.05, 0.05, 0.28, 14), CMP).translateX(-0.17).translateY(0.02));  // accumulator
    for (const [dx, y] of [[-0.06, 0.28], [0.05, 0.3]]) comp.add(Parts.pipeRun([V(dx, y, 0), V(dx, y + 0.12, 0), V(0.14, y + 0.12, 0.05)], "refrigerant", 0.012, { color: 0xc27a43, markers: false, flanges: false }));
    for (const x of [-0.08, 0.08]) comp.add(box(V(x - 0.03, -0.24, -0.08), V(x + 0.03, -0.2, 0.08), MAT.frame));  // rubber-mounted feet
    comp.position.set(xo + wo / 2 - 0.16, 0.16 + 0.26, 0);
    // condenser coil across the back, behind the fan (the fins outside are its face)
    const oc = Parts.coil(ho - 0.12, wo - 0.4, { medium: "condenser_water", thick: 0.05, pitch: 0.035, stubs: false });
    oc.rotation.y = Math.PI / 2;
    oc.position.set(xo - 0.15, 0.16 + ho / 2, -dO / 2 + 0.07);
    K.group.add(oc);
    add("outdoor_unit.compressor", comp);
    {  // the outdoor unit's disconnect on a post beside it, within sight, fed through the wall; a whip to the unit
      const CON = { color: 0x8a8f96, flanges: false }, xd = xOut + 0.55, zd = 0.3;
      const dsc = new THREE.Group();
      dsc.add(box(V(-0.12, -0.16, -0.05), V(0.12, 0.16, 0.05), new THREE.MeshStandardMaterial({ color: 0x6f767e, metalness: 0.35, roughness: 0.5 }), 0.01));
      dsc.add(box(V(0.05, -0.06, 0.05), V(0.09, 0.06, 0.08), new THREE.MeshStandardMaterial({ color: 0xc23a2e, roughness: 0.5 })));
      dsc.position.set(xd, 0.75, zd);
      dsc.userData.functional = true;
      K.group.add(dsc);
      K.group.add(box(V(xd - 0.025, 0, zd - 0.1), V(xd + 0.025, 0.95, zd - 0.05), MAT.frame));  // the post
      K.group.add(Parts.pipeRun([V(xOut + 0.21, 1.0, zd), V(xd, 1.0, zd), V(xd, 0.91, zd)], "conduit", 0.018, CON));
      K.group.add(Parts.pipeRun([V(xd, 0.59, zd), V(xd, 0.3, zd), V(xo - wo / 2 - 0.02, 0.3, zd)], "conduit", 0.014, CON));
      label("Disconnect · power feed", V(xd - 0.1, 1.3, zd + 0.3), "note");
    }
    label("Outdoor unit", V(xo, ho + 0.45, 0.3));
    stream("outside", [V(xo - 0.12, 0.16 + ho / 2, dO / 2 + 0.1), V(xo - 0.12, 0.16 + ho / 2, dO / 2 + 1.2)], { size: 0.5, spacing: 0.28, groups: 2, gap: 0.1, normal: V(0, 1, 0) });

    // gateway and wired controller on the wall
    const gw = new THREE.Group();
    gw.add(box(V(-0.16, -0.11, 0), V(0.16, 0.11, 0.07), new THREE.MeshStandardMaterial({ color: 0xd3d6da, roughness: 0.5 }), 0.015));
    const gl = Plant.lamp(0.018); gl.position.set(0.1, 0.05, 0.08); gw.add(gl);
    gw.position.set(-1.7, 2.3, zw);
    add("gateway", gw);
    label("BACnet gateway", V(-1.7, 2.65, zw + 0.1));
    const ts = new THREE.Group();
    ts.add(box(V(-0.1, -0.14, 0), V(0.1, 0.14, 0.04), WHITE, 0.02));
    ts.add(box(V(-0.07, 0.0, 0.039), V(0.07, 0.09, 0.044), C.screen));
    ts.position.set(-1.2, 1.45, zw);
    add("zone_sensor", ts);
    label("Zone controller", V(-1.2, 1.8, zw + 0.1));

    return K.finish({
      pad: [V(-2.4, 0, 0), V(xo + 0.8, 3.0, 0)],
      update: (t, dt) => {
        streams.forEach(s => s.update(t, dt));
        cf.rotation.x -= dt * 14 * (cf.speed || 0);
        prop.rotation.z -= dt * 10 * (prop.speed || 0);
      },
      setState: s => {
        const u = s.unit;
        if (!u) return;
        cf.speed = u.run ? 1 : 0;
        prop.speed = u.run ? 1 : 0;
        disp.userData.set(u.run);
        gl.userData.set(true);
        supply.setColor(u.mode ? viewer.theme().air.supply : viewer.theme().air.return);
        streams.forEach(st => { st.setSpeed(u.run ? 1.0 : 0); st.setActive(u.run); });
      },
      applyTheme: P => streams.forEach(st => st.setColor(P.air[st.key])),
    });
  }

  return { build };
})();
