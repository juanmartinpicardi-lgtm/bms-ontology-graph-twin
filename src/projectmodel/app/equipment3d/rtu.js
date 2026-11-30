// Parametric packaged rooftop unit: build(payload, viewer) -> the model API (see plant.js). Part names match
// anchors.yaml. One casing on a roof curb, cut away at the front, sections in the air's order:
//   outside air hood -> economizer (outside damper, return from below) -> filter -> DX evaporator coil -> supply fan
//   -> heat section (gas tubes or electric elements, glowing with the heat %) -> supply down through the curb;
//   condensing section at the end: compressor, condenser coil, condenser fan on top. Zone sensor on a wall below.
const RTU = (() => {
  const { V, MAT, C, box, flow } = Parts;
  const DECK = new THREE.MeshStandardMaterial({ color: 0x5f6266, metalness: 0.05, roughness: 0.92 });  // membrane roof
  const WALL = new THREE.MeshStandardMaterial({ color: 0xc9ccd1, roughness: 0.85 });

  function build(data, viewer) {
    const K = Plant.kit(data, viewer), { add, label, navLabel, v } = K;
    const streams = [];
    const stream = (key, pts, opts) => { const f = flow(pts, viewer.theme().air[key], opts); f.key = key; streams.push(f); K.group.add(f.mesh); return f; };
    const yDeck = 1.5, ya = yDeck + 0.5, H = 1.3, yb = ya + H, yc = (ya + yb) / 2, D = 1.5, L = 4.6;

    {  // the roof, cut at its edges: membrane over insulation board over a ribbed metal deck, on steel bar joists
      // (top and bottom chords, a zig-zag web) to two beams on columns down to the floor below
      const roof = new THREE.Group(), x0 = -1.6, x1 = L + 0.8, z0 = -1.4, z1 = 1.4;
      roof.add(box(V(x0, yDeck - 0.03, z0), V(x1, yDeck, z1), DECK));
      roof.add(box(V(x0, yDeck - 0.13, z0), V(x1, yDeck - 0.03, z1), new THREE.MeshStandardMaterial({ color: 0xc9b98f, roughness: 0.95 })));
      roof.add(box(V(x0, yDeck - 0.18, z0), V(x1, yDeck - 0.13, z1), MAT.duct));
      for (let x = x0 + 0.15; x < x1; x += 0.3) roof.add(box(V(x - 0.04, yDeck - 0.21, z0), V(x + 0.04, yDeck - 0.18, z1), MAT.duct));  // deck ribs
      const STEEL = new THREE.MeshStandardMaterial({ color: 0x6b7076, metalness: 0.5, roughness: 0.55 });
      const yt = yDeck - 0.24, yl = yDeck - 0.52;  // shallow joists: the room below keeps its height
      for (const z of [-0.9, 0.0, 0.9]) {  // joists along x
        roof.add(box(V(x0, yt - 0.04, z - 0.04), V(x1, yt, z + 0.04), STEEL));
        roof.add(box(V(x0 + 0.3, yl, z - 0.03), V(x1 - 0.3, yl + 0.04, z + 0.03), STEEL));
        for (let x = x0 + 0.3, k = 0; x < x1 - 0.6; x += 0.45, k++) {
          const a = V(x, k % 2 ? yt - 0.04 : yl + 0.04, z), b = V(x + 0.45, k % 2 ? yl + 0.04 : yt - 0.04, z);
          const w = Parts.mesh(new THREE.CylinderGeometry(0.012, 0.012, a.distanceTo(b), 6), STEEL);
          w.position.copy(a).add(b).multiplyScalar(0.5);
          w.quaternion.setFromUnitVectors(V(0, 1, 0), b.clone().sub(a).normalize());
          roof.add(w);
        }
      }
      for (const x of [x0 + 0.15, x1 - 0.15]) {  // beams across, on columns
        roof.add(box(V(x - 0.1, yl - 0.12, z0), V(x + 0.1, yt, z1), STEEL));
        roof.add(box(V(x - 0.1, 0, -1.25), V(x + 0.1, yl - 0.12, -1.05), STEEL));
      }
      K.group.add(Parts.fabric(roof));
    }
    {  // a galvanised perimeter roof curb under the whole cabinet: wood nailer on top, membrane flashed up its sides
      const yt = ya - 0.13, GALV = new THREE.MeshStandardMaterial({ color: 0xa9aeb4, metalness: 0.55, roughness: 0.45 });
      const curb = new THREE.Group(), c0 = 0.06, c1 = L - 0.06, w = D / 2 - 0.06, t = 0.05;
      for (const [a, b] of [[V(c0, yDeck, -w), V(c1, yt, -w + t)], [V(c0, yDeck, w - t), V(c1, yt, w)],
                            [V(c0, yDeck, -w), V(c0 + t, yt, w)], [V(c1 - t, yDeck, -w), V(c1, yt, w)]]) curb.add(box(a, b, GALV, 0.005));
      const WOOD = new THREE.MeshStandardMaterial({ color: 0xa8875a, roughness: 0.85 });
      for (const [a, b] of [[V(c0, yt - 0.04, -w - 0.01), V(c1, yt, -w + t)], [V(c0, yt - 0.04, w - t), V(c1, yt, w + 0.01)]]) curb.add(box(a, b, WOOD));
      curb.add(box(V(c0 - 0.04, yDeck, -w - 0.04), V(c1 + 0.04, yDeck + 0.12, -w + 0.01), DECK));  // flashing
      curb.add(box(V(c0 - 0.04, yDeck, w - 0.01), V(c1 + 0.04, yDeck + 0.12, w + 0.04), DECK));
      curb.add(box(V(c0 - 0.04, yDeck, -w), V(c0 + 0.01, yDeck + 0.12, w), DECK));
      curb.add(box(V(c1 - 0.01, yDeck, -w), V(c1 + 0.04, yDeck + 0.12, w), DECK));
      curb.name = "roof_curb";
      K.group.add(Parts.fabric(curb));
    }
    // closed casing: access doors on the filter / coil, fan, heat and compressor compartments
    // the condensing section has no door on the front: its condenser coil wraps round the end and the front
    const cs = VAV.casing(0, L, ya, yb, D, { doors: [[0.75, 1.85], [1.85, 2.75], [2.75, L - 1.3]],
                                             seams: [0.75, 1.85, 2.75], frontTo: L - 1.25 });
    add("casing", cs.group);
    // partition between the air side and the condensing section
    K.group.add(box(V(L - 1.3, ya, -D / 2), V(L - 1.25, yb, D / 2 - 0.05), MAT.skin));

    // outside air hood with the economizer's outside damper in its face
    const hood = new THREE.Group();
    const hs = new THREE.Shape();
    hs.moveTo(0, 0); hs.lineTo(0, H * 0.8); hs.lineTo(-0.5, H * 0.8); hs.lineTo(-0.5, H * 0.35); hs.closePath();
    const hg = new THREE.ExtrudeGeometry(hs, { depth: D - 0.2, bevelEnabled: false });
    const hm = Parts.mesh(hg, MAT.skin);
    hm.position.set(0, ya + 0.1, -(D - 0.2) / 2);
    hood.add(hm);
    for (let i = 0; i < 4; i++) hood.add(box(V(-0.48, ya + 0.25 + i * 0.13, -D / 2 + 0.12), V(-0.36, ya + 0.27 + i * 0.13, D / 2 - 0.12), MAT.trim));
    add("outside_air_hood", hood);
    const eco = new THREE.Group();
    add("economizer", eco);
    const oa = Parts.damper(D - 0.3, H * 0.55, { stack: "y", open: 0.4 });
    oa.position.set(0.08, yc + 0.15, 0);
    add("economizer.oa_damper", oa);
    eco.position.set(0.9, yc, 0);  // the mixing section: downstream of both dampers, before the filter
    // the mixed air sensor there: an averaging element strung across the section, its head inside the front panel
    for (const y of [-0.3, 0, 0.3]) eco.add(Parts.mesh(new THREE.CylinderGeometry(0.006, 0.006, D - 0.3, 6), C.copper).rotateX(Math.PI / 2).translateZ(-y));
    eco.add(box(V(-0.05, -0.06, D / 2 - 0.2), V(0.05, 0.06, D / 2 - 0.12), C.sensor, 0.01));
    eco.userData.functional = true;
    stream("outside", [V(-1.4, yc + 0.15, 0.2), V(0.4, yc + 0.15, 0.2)], { size: 0.55, spacing: 0.34, groups: 2, gap: 0.12 });
    label("Outside air", V(-1.0, yb + 0.25, 0.3));

    // return and supply ducts down through the curb into the building
    const rg = new THREE.Group(), xr = 0.6, xs = L - 1.6, dw = 0.6;
    rg.add(Parts.duct(V(xr, 0.25, 0), V(xr, yDeck - 0.2, 0), dw, dw));
    add("return_duct", rg);
    K.paths.return_duct = { pts: [V(xr, 0.25, 0), V(xr, ya, 0)], r: dw / 2 };
    const sg = new THREE.Group();
    sg.add(Parts.duct(V(xs, yDeck - 0.2, 0), V(xs, 0.25, 0), dw, dw));
    add("supply_duct", sg);
    K.paths.supply_duct = { pts: [V(xs, ya, 0), V(xs, 0.25, 0)], r: dw / 2 };
    stream("return", [V(xr, 0.3, dw / 2 + 0.05), V(xr, ya + 0.3, dw / 2 + 0.05)], { size: 0.5, spacing: 0.3, groups: 2, gap: 0.11 });
    const rad = Parts.damper(dw, dw, { stack: "x", open: 0.6 });  // economizer return damper over the curb opening
    rad.position.set(xr, ya + 0.12, 0);
    rad.userData.functional = true;
    add("economizer.ra_damper", rad);  // no source point of its own: the page's source note marks it assumed
    label("RA damper", V(xr - 0.25, ya + 0.2, D / 2 + 0.1), "note");
    stream("mixed", [V(0.7, yc, 0.45), V(1.6, yc, 0.45)], { size: 0.5, spacing: 0.3, groups: 2, gap: 0.11 });
    stream("supply", [V(2.0, yc, 0.45), V(xs - 0.1, yc, 0.45)], { size: 0.5, spacing: 0.3, groups: 2, gap: 0.11 });
    stream("supply", [V(xs, ya - 0.1, dw / 2 + 0.05), V(xs, 0.3, dw / 2 + 0.05)], { size: 0.5, spacing: 0.3, groups: 2, gap: 0.11 });
    label("Return air", V(xr + 0.05, 0.55, 0.55));
    label("Supply air", V(xs + 0.05, 0.55, 0.55));

    // filter, evaporator coil
    const flt = Parts.pleatedFilter(H - 0.16, D - 0.16, { depth: 0.1, pitch: 0.06 });
    flt.position.set(1.15, yc, 0);
    add("filter", flt);
    const evap = Parts.coil(H - 0.16, D - 0.3, { medium: "chilled_water", thick: 0.22, pitch: 0.05, stubs: false });
    evap.position.set(1.55, yc, -0.07);
    add("evaporator_coil", evap);
    label("DX coil", V(1.55, yb + 0.25, 0.3));

    // supply fan (and its drive on the casing front when the source has speed points)
    const f = Parts.fan({ r: 0.38, width: 0.5, housing: [0.95, 0.95, 0.85] });
    f.group.position.set(2.2, yc, -0.2);
    add("supply_fan", f.group);
    if (v.vfd) {
      const d = Parts.vfd();
      d.position.set(2.2, yb + 0.45, -D / 2 + 0.2);
      add("supply_fan.vfd", d);
    } else add("supply_fan.vfd", new THREE.Group());

    // heat section: gas heat exchanger tubes or electric elements, both glow with the heat %
    const glow = new THREE.MeshStandardMaterial({ color: 0x5a2a1e, emissive: 0xff5a1f, emissiveIntensity: 0, metalness: 0.5, roughness: 0.45 });
    const heat = new THREE.Group();
    for (let i = 0; i < 5; i++) {
      const z = -D / 2 + 0.25 + i * (D - 0.5) / 4;
      if (v.heat === "electric") heat.add(Parts.mesh(new THREE.CylinderGeometry(0.016, 0.016, H - 0.25, 10), glow).translateZ(z));
      else {
        const tube = new THREE.CatmullRomCurve3([V(-0.12, -H / 2 + 0.15, z), V(0.12, -H / 2 + 0.25, z), V(0.12, H / 2 - 0.2, z), V(-0.12, H / 2 - 0.15, z)]);
        heat.add(Parts.mesh(new THREE.TubeGeometry(tube, 24, 0.035, 10), glow));
      }
    }
    const xh = 2.86;  // downstream of the blower, before the supply drop
    heat.position.set(xh, yc, 0);
    add("heat_section", heat);
    label(v.heat === "electric" ? "Electric heat" : "Gas heat", V(xh, yb + 0.25, 0.3));
    if (v.heat !== "electric") {
      // burner manifold across the tube inlets, inducer blower to the flue, and on the outside the flue hood and the
      // combustion air louver on the heat compartment's door
      const gas = new THREE.Group();
      gas.add(Parts.pipeRun([V(xh - 0.14, ya + 0.12, -D / 2 + 0.2), V(xh - 0.14, ya + 0.12, D / 2 - 0.15)], "gas", 0.025, { color: 0xe3b52b, markers: false, flanges: false }));
      gas.add(box(V(xh + 0.12, yb - 0.32, D / 2 - 0.36), V(xh + 0.3, yb - 0.12, D / 2 - 0.12), new THREE.MeshStandardMaterial({ color: 0x3d4248, metalness: 0.4, roughness: 0.5 }), 0.02));
      const hoodM = new THREE.MeshStandardMaterial({ color: 0x9ea3a9, metalness: 0.6, roughness: 0.4 });
      gas.add(box(V(xh - 0.05, yb - 0.38, D / 2 + 0.02), V(xh + 0.25, yb - 0.1, D / 2 + 0.16), hoodM, 0.02));
      for (let i = 0; i < 4; i++) gas.add(box(V(xh - 0.03, yb - 0.36 + i * 0.06, D / 2 + 0.161), V(xh + 0.23, yb - 0.34 + i * 0.06, D / 2 + 0.17), MAT.frame));
      for (let i = 0; i < 6; i++) gas.add(box(V(xh - 0.18, ya + 0.12 + i * 0.05, D / 2 + 0.02), V(xh + 0.2, ya + 0.135 + i * 0.05, D / 2 + 0.045), MAT.frame).rotateX(-0.4));
      // gas service: up from the roof on a pipe stand, through a shutoff valve, into the side of the heat compartment
      // to the burner manifold
      const zg = D / 2 + 0.35, gp = [V(xh + 0.45, yDeck + 0.02, zg), V(xh + 0.45, ya + 0.12, zg), V(xh - 0.14, ya + 0.12, zg), V(xh - 0.14, ya + 0.12, D / 2 - 0.15)];
      gas.add(Parts.pipeRun(gp, "gas", 0.025, { color: 0xe3b52b, flanges: false, arrow: 2.5 }));
      const gv = Parts.isoValve(0.025);
      gv.position.set(xh + 0.15, ya + 0.12, zg);
      gv.rotation.z = Math.PI / 2;
      gas.add(gv);
      label("Gas supply · shutoff", V(xh + 0.5, ya + 0.35, zg + 0.1), "note");
      label("Flue", V(xh + 0.1, yb - 0.05, D / 2 + 0.25), "note");
      gas.name = "gas_heat_trim";
      K.group.add(gas);
    }

    // condensing section: compressor inside, condenser coil on the end, fan on top
    const xc = L - 0.65;
    const comp = new THREE.Group();
    const cm = new THREE.MeshStandardMaterial({ color: 0x46505c, metalness: 0.5, roughness: 0.4 });
    for (const dz of [0, -0.5]) {  // tandem scroll compressors on rubber feet, terminal box on each
      const c1 = new THREE.Group();
      c1.add(Parts.mesh(new THREE.CylinderGeometry(0.17, 0.17, 0.55, 24), cm));
      c1.add(Parts.mesh(new THREE.SphereGeometry(0.17, 20, 10, 0, Math.PI * 2, 0, Math.PI / 2), cm).translateY(0.27));
      c1.add(box(V(-0.2, -0.3, -0.12), V(0.2, -0.26, 0.12), MAT.frame));
      c1.add(box(V(0.12, 0.02, -0.08), V(0.24, 0.16, 0.08), MAT.trim, 0.01));
      c1.position.z = dz;
      comp.add(c1);
    }
    comp.position.set(xc - 0.2, ya + 0.35, 0.2);
    comp.userData.functional = true;  // solid in X-ray: the cooling stages run these
    add("compressor", comp);
    const cl = Plant.lamp(0.035);
    cl.position.set(xc - 0.2, ya + 0.85, 0.2);
    K.group.add(cl);
    // its copper headers stay inside the cabinet (behind the front wall)
    const cond = Parts.coil(H - 0.2, D - 0.45, { medium: "condenser_water", thick: 0.12, pitch: 0.05, stubs: false });
    cond.position.set(L - 0.1, yc, -0.08);
    add("condenser_coil", cond);
    // two condenser fans side by side on top: shroud, guard, motor, blades
    const props = [];
    const cfan = z => {
      const g = new THREE.Group();
      // the fan orifice in the top panel: a low venturi lip, the opening dark below, blades just under the wire guard
      const yG = 0.07;
      g.add(Parts.mesh(new THREE.CircleGeometry(0.37, 40), new THREE.MeshBasicMaterial({ color: 0x0c0d0f })).rotateX(-Math.PI / 2).translateZ(0.004));
      const guard = new THREE.Group();
      guard.add(Parts.mesh(new THREE.TorusGeometry(0.37, 0.022, 8, 40), MAT.frame).rotateX(Math.PI / 2));
      for (let i = 0; i < 4; i++) guard.add(Parts.mesh(new THREE.TorusGeometry(0.08 + i * 0.07, 0.005, 6, 32), MAT.trim).rotateX(Math.PI / 2));
      for (let i = 0; i < 6; i++) { const bar = new THREE.Group(); bar.add(box(V(-0.005, 0.0, 0), V(0.005, 0.01, 0.37), MAT.trim)); bar.rotation.y = i * Math.PI / 3; guard.add(bar); }
      guard.position.y = yG;
      g.add(guard);
      const pr = new THREE.Group();
      for (let i = 0; i < 4; i++) { const b = new THREE.Group(); b.add(box(V(0.04, -0.01, -0.06), V(0.33, 0.01, 0.06), MAT.frame)); b.rotation.y = i * Math.PI / 2; pr.add(b); }
      pr.position.y = 0.035;
      g.add(pr);
      g.add(Parts.mesh(new THREE.CylinderGeometry(0.37, 0.4, yG, 40, 1, true), new THREE.MeshStandardMaterial({ color: 0x3a3d42, metalness: 0.4, roughness: 0.5, side: THREE.DoubleSide })).translateY(yG / 2));
      g.add(Parts.mesh(new THREE.CylinderGeometry(0.07, 0.07, 0.04, 16), MAT.frame).translateY(0.03));
      g.position.z = z;
      props.push(pr);
      return g;
    };
    const cf = new THREE.Group();
    cf.add(cfan(-0.37), cfan(0.37));
    const prop = { rotation: { y: 0 }, speed: 0 };  // both fans turn together
    K.movers.push((t2, dt) => { for (const p of props) p.rotation.y -= dt * 10 * (prop.speed || 0); });
    cf.position.set(xc, yb, 0);
    // condenser coil guards: wire grille over the coil on the end and the front of the condensing section
    const grille = new THREE.Group(), GR = new THREE.MeshStandardMaterial({ color: 0x2c2f33, metalness: 0.5, roughness: 0.5 });
    for (let i = 0; i <= 12; i++) grille.add(box(V(L + 0.02, ya + 0.08 + i * (H - 0.16) / 12 - 0.004, -D / 2 + 0.06), V(L + 0.03, ya + 0.08 + i * (H - 0.16) / 12 + 0.004, D / 2 - 0.06), GR));
    for (let i = 0; i <= 14; i++) grille.add(box(V(L + 0.03, ya + 0.08, -D / 2 + 0.06 + i * (D - 0.12) / 14 - 0.004), V(L + 0.04, yb - 0.08, -D / 2 + 0.06 + i * (D - 0.12) / 14 + 0.004), GR));
    // the coil's front leg along the condensing section's front, behind the same wire guard
    const condFront = Parts.coil(H - 0.2, 1.05, { medium: "condenser_water", thick: 0.1, pitch: 0.05, stubs: false });
    condFront.rotation.y = Math.PI / 2;
    condFront.position.set(L - 0.7, yc, D / 2 - 0.09);
    cond.add(condFront);
    condFront.position.sub(cond.position);
    for (let i = 0; i <= 12; i++) grille.add(box(V(L - 1.25, ya + 0.08 + i * (H - 0.16) / 12 - 0.004, D / 2 + 0.01), V(L - 0.05, ya + 0.08 + i * (H - 0.16) / 12 + 0.004, D / 2 + 0.02), GR));
    for (let i = 0; i <= 16; i++) grille.add(box(V(L - 1.25 + i * 1.2 / 16 - 0.004, ya + 0.08, D / 2 + 0.02), V(L - 1.25 + i * 1.2 / 16 + 0.004, yb - 0.08, D / 2 + 0.03), GR));
    K.group.add(grille);
    // base rails under the cabinet, with lifting holes
    for (const z of [-D / 2 + 0.02, D / 2 - 0.02]) {
      K.group.add(box(V(-0.02, ya - 0.13, z - 0.03), V(L + 0.02, ya, z + 0.03), MAT.frame));
      for (const x of [0.3, L / 2, L - 0.3]) K.group.add(box(V(x - 0.08, ya - 0.1, z - 0.032), V(x + 0.08, ya - 0.04, z + 0.032), new THREE.MeshBasicMaterial({ color: 0x0d0e10 })));
    }
    add("condenser_fan", cf);
    label("Condensing section", V(xc, yb + 0.55, 0.3));

    // refrigerant circuit: suction (insulated) from the DX coil to the compressors, hot gas to the condenser coil,
    // liquid back through the filter-drier, sight glass and expansion valve to the coil
    const ref = new THREE.Group();
    ref.name = "refrigerant_piping";
    const zf = 0.6, top = yb - 0.14, low = ya + 0.14, xe = 1.55, cx = xc - 0.2;
    ref.add(Parts.pipeRun([V(xe + 0.07, yc + 0.3, zf), V(xe + 0.07, top, zf), V(cx, top, zf), V(cx, top, 0.25), V(cx, ya + 0.75, 0.25)],
                          "refrigerant", 0.035, { color: 0x1d1e20, markers: false, flanges: false }));
    ref.add(Parts.pipeRun([V(cx + 0.12, ya + 0.6, 0.2), V(L - 0.35, ya + 0.6, 0.2), V(L - 0.35, yb - 0.3, 0.2), V(L - 0.2, yb - 0.3, 0.2)],
                          "refrigerant", 0.022, { color: 0xc27a43, markers: false, flanges: false }));
    ref.add(Parts.pipeRun([V(L - 0.2, low + 0.1, 0.55), V(L - 0.35, low, 0.55), V(xe + 0.25, low, 0.55), V(xe + 0.25, low, zf), V(xe - 0.07, low, zf), V(xe - 0.07, yc - 0.3, zf)],
                          "refrigerant", 0.016, { color: 0xc27a43, markers: false, flanges: false }));
    {
      const drier = Parts.mesh(new THREE.CylinderGeometry(0.04, 0.04, 0.26, 16), C.copper);
      drier.rotation.z = Math.PI / 2; drier.position.set(3.0, low, 0.55);
      const sight = Parts.mesh(new THREE.SphereGeometry(0.03, 12, 8), new THREE.MeshStandardMaterial({ color: 0x9bd36b, emissive: 0x2f7a2f, emissiveIntensity: 0.4 }));
      sight.position.set(2.6, low + 0.025, 0.55);
      const txv = new THREE.Group();
      txv.add(Parts.mesh(new THREE.SphereGeometry(0.04, 12, 10), C.brass));
      txv.add(Parts.mesh(new THREE.CylinderGeometry(0.035, 0.035, 0.05, 12), C.brass).translateY(0.05));
      txv.add(new THREE.Mesh(new THREE.TubeGeometry(new THREE.CatmullRomCurve3([V(0, 0.08, 0), V(0.1, 0.2, 0), V(0.3, 0.6, 0), V(0.32, 0.9, 0)]), 20, 0.004, 6), C.copper));
      txv.position.set(xe + 0.12, low, 0.55);
      ref.add(drier, sight, txv);
    }
    K.group.add(ref);

    // controls: panel on the casing front, zone sensor on a wall below the roof
    // the unit's control compartment door, flush in the cabinet skin: a small window onto the unit controller's
    // display, quarter-turn latches, and the unit disconnect handle beside it
    const ctl = new THREE.Group();
    ctl.add(box(V(-0.3, -0.36, -0.015), V(0.3, 0.36, 0.015), MAT.skin, 0.01));
    ctl.add(box(V(-0.17, 0.08, 0.012), V(0.13, 0.26, 0.02), new THREE.MeshStandardMaterial({ color: 0x1a1c1f, roughness: 0.3 })));
    ctl.add(box(V(-0.14, 0.11, 0.019), V(0.1, 0.23, 0.023), C.screen));
    for (const y of [-0.24, 0.3]) ctl.add(Parts.mesh(new THREE.CylinderGeometry(0.018, 0.018, 0.02, 12), MAT.trim).rotateX(Math.PI / 2).translateX(0.24).translateY(y).translateZ(0.02));
    ctl.add(box(V(-0.26, -0.3, 0.012), V(-0.06, -0.2, 0.018), new THREE.MeshBasicMaterial({ color: 0xf2c230 })));  // warning label
    const lmp = Plant.lamp(0.025);
    lmp.position.set(0.2, 0.17, 0.03);
    ctl.add(lmp);
    ctl.userData.lamp = lmp;
    ctl.position.set(0.55, yb - 0.5, D / 2 + 0.03);
    add("controller", ctl);
    const disc = new THREE.Group();  // disconnect: a rotary handle on a small plate
    disc.add(box(V(-0.07, -0.1, 0), V(0.07, 0.1, 0.02), MAT.frame));
    disc.add(box(V(-0.02, -0.07, 0.02), V(0.02, 0.07, 0.06), new THREE.MeshStandardMaterial({ color: 0xc23a2e, roughness: 0.5 })));
    disc.position.set(0.98, yb - 0.5, D / 2 + 0.02);
    // its power feed: a conduit from the roof up into the bottom of the disconnect
    disc.add(Parts.pipeRun([V(0, -(yb - 0.5 - yDeck) + 0.02, 0.06), V(0, -0.1, 0.06)], "conduit", 0.018, { color: 0x8a8f96, flanges: false }));
    disc.userData.functional = true;
    K.group.add(disc);
    label("Disconnect · power feed", V(1.25, ya + 0.1, D / 2 + 0.2), "note");
    K.group.add(Parts.fabric(box(V(-1.2, 0, -1.2), V(-0.3, yDeck - 0.57, -1.12), WALL, 0.01)));  // a wall of the zone below, under the joists
    const ts = new THREE.Group();
    ts.add(box(V(-0.15, -0.19, 0), V(0.15, 0.19, 0.06), C.sensor, 0.03));
    ts.add(box(V(-0.1, 0.02, 0.059), V(0.1, 0.13, 0.064), C.screen));
    ts.scale.setScalar(0.7);
    ts.position.set(-0.75, 0.5, -1.12);
    add("zone_sensor", ts);
    label("Zone (below the roof)", V(-0.95, 1.05, -1.0));
    for (const rel of (data.relations?.feeds || []).slice(0, 1)) navLabel(`Feeds ${rel.label}`, rel, V(xs + 0.9, 0.5, 0.4));

    return K.finish({
      front: cs.front,
      pad: [V(-1.6, 0, 0), V(L + 0.8, yb + 0.8, 0)],
      update: (t, dt) => {
        streams.forEach(s => s.update(t, dt));
        f.wheel.rotation.z -= dt * 7 * (f.speed || 0);
      },
      setState: s => {
        const a = s.ahu;
        if (!a) return;
        const fs = a.fan.supply;
        f.speed = fs.run ? fs.speed / 100 : 0;
        f.setStatus(fs.run ? "on" : "off");
        oa.userData.setOpen(a.oa / 100);
        rad.userData.setOpen(a.ra / 100);
        const dx = a.cool > 5;
        prop.speed = dx ? 1 : 0;
        cl.userData.set(dx);
        glow.emissiveIntensity = 2.4 * a.heat / 100;
        ctl.userData.lamp.userData.set(a.run);
        for (const st of streams) {
          const r = !a.run ? 0 : st.key === "outside" ? 1.2 * a.oa / 100 : st.key === "return" ? 1.2 * a.ra / 100 : 1.2 * fs.speed / 100;
          st.setSpeed(r);
          st.setActive(r > 0.01);
        }
      },
      applyTheme: P => streams.forEach(st => st.setColor(P.air[st.key])),
    });
  }

  return { build };
})();
