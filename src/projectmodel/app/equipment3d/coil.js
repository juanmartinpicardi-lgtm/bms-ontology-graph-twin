// Duct water coil (a booster or reheat coil, or a heating or cooling coil in its own duct section): build(payload,
// viewer) -> the model API (see plant.js). Part names match anchors.yaml (coil).
//   Air runs along +x through a duct; the coil sits between two duct sections in a galvanised channel casing with
//   flanges. Inside: vertical aluminium fins stacked across the face, copper tubes through them, return bends on the
//   far end. The headers stand outside the duct on the connection end: water enters at the bottom of the header on
//   the air-leaving side and leaves at the top of the header on the air-entering side (counterflow, and the coil
//   vents itself at the top). Two-way control valve on the return, isolation valves on both lines. A booster coil
//   (Daikin 5B) is one row and small; others two rows. A freeze stat's capillary crosses the leaving face when the
//   source has one.
const Coil = (() => {
  const { V, MAT, C, box } = Parts;
  const GALV = new THREE.MeshStandardMaterial({ color: 0xa9afb5, metalness: 0.6, roughness: 0.4 });
  const SHORT = { hot_water: ["HW supply", "HW return"], chilled_water: ["CHW supply", "CHW return"] };

  function build(data, viewer) {
    const K = Plant.kit(data, viewer), { add, label, navLabel, pipe, onPipe, v } = K;
    const med = v.medium || "hot_water", booster = !!v.booster, rows = booster ? 1 : 2;
    // face (y high, z across) and depth along the air (x): a booster coil is a small 1-row reheat coil
    const H = booster ? 0.46 : 0.66, W = booster ? 0.76 : 1.06, T = booster ? 0.1 : 0.17;
    const yc = booster ? 1.2 : 1.45, x0 = booster ? -1.5 : -2.2, x1 = -x0, dw = W + 0.08, dh = H + 0.08;
    const zh = dw / 2 + 0.17;  // the headers, outside the duct's front wall
    const pr = booster ? 0.028 : 0.038;  // connection pipe radius
    const air = LibParts.streams(K, viewer);

    // ducts either side; their front walls are covers (X-ray shows the coil's face)
    add("upstream_duct", LibParts.duct(x0, -T / 2 - 0.035, yc, dw, dh, { flanges: [false, true] }));
    add("downstream_duct", LibParts.duct(T / 2 + 0.035, x1, yc, dw, dh, { flanges: [true, false] }));
    K.paths.upstream_duct = { pts: [V(x0, yc, 0), V(-T / 2 - 0.035, yc, 0)], r: dh / 2 };
    K.paths.downstream_duct = { pts: [V(T / 2 + 0.035, yc, 0), V(x1, yc, 0)], r: dh / 2 };

    // casing: top and bottom channels and the two tube sheets, flanged to the ducts; the connection end reaches out
    // past the duct's front wall to the headers
    const cs = new THREE.Group(), y0 = yc - H / 2, y1 = yc + H / 2, zA = -W / 2 - 0.03, zB = zh + 0.06;
    for (const s of [-1, 1]) {
      const y = s > 0 ? y1 : y0 - 0.035;
      cs.add(box(V(-T / 2 - 0.035, y, zA - 0.03), V(T / 2 + 0.035, y + 0.035, W / 2 + 0.03), GALV, 0.004));  // channel
      for (const x of [-T / 2 - 0.035, T / 2 + 0.01]) cs.add(box(V(x, y - (s > 0 ? 0 : 0.03), zA - 0.05), V(x + 0.025, y + 0.035 + (s > 0 ? 0.03 : 0), W / 2 + 0.05), GALV));  // flange lips
    }
    cs.add(box(V(-T / 2 - 0.035, y0 - 0.035, zA - 0.03), V(T / 2 + 0.035, y1 + 0.035, zA), GALV));              // far tube sheet
    cs.add(box(V(-T / 2 - 0.035, y0 - 0.035, W / 2), V(T / 2 + 0.035, y1 + 0.035, W / 2 + 0.03), GALV));       // near tube sheet
    const plate = Parts.plate(booster ? "BOOSTER COIL\n1 ROW · HW" : `WATER COIL\n${rows} ROW · ${med === "hot_water" ? "HW" : "CHW"}`, 0.2, 0.09, "#e9ebee", "#1d1f22");
    plate.position.set(0, y1 + 0.036, W / 2 - 0.12); plate.rotation.x = -Math.PI / 2;
    cs.add(plate);
    add("casing", cs);

    // fins: thin plates parallel to the air, stacked across the face (z); in X-ray and when opened alone
    const pitch = 0.022, nf = Math.floor(W / pitch), fins = new THREE.InstancedMesh(new THREE.BoxGeometry(T, H, 0.0025), C.fin, nf);
    const m = new THREE.Matrix4();
    for (let i = 0; i < nf; i++) fins.setMatrixAt(i, m.makeTranslation(0, yc, -W / 2 + (i + 0.5) * pitch));
    const fg = new THREE.Group();
    fg.add(fins);
    // tubes through the fins, rows along the air
    const tp = 0.072, ny = Math.max(2, Math.floor((H - 0.04) / tp) & ~1), ys = Array.from({ length: ny }, (_, j) => yc - (ny - 1) * tp / 2 + j * tp);
    const xs = rows === 1 ? [0] : [-T / 4, T / 4];
    const tube = new THREE.CylinderGeometry(0.0095, 0.0095, W + 0.1, 10), tubes = new THREE.InstancedMesh(tube, C.copper, rows * ny);
    const qz = new THREE.Quaternion().setFromUnitVectors(V(0, 1, 0), V(0, 0, 1));
    let ti = 0;
    for (const x of xs) for (const y of ys) tubes.setMatrixAt(ti++, m.compose(V(x, y, 0.02), qz, V(1, 1, 1)));
    fg.add(tubes);
    // return bends on the far end: one row, a bend joins each pair of tubes up the face; two rows, each tube to the
    // one behind it (the water crosses from the air-leaving row to the air-entering row: counterflow)
    const zf = -W / 2 - 0.03;
    if (rows === 1) {
      const bend = new THREE.InstancedMesh(new THREE.TorusGeometry(tp / 2, 0.0095, 6, 10, Math.PI), C.copper, ny / 2);
      const q = new THREE.Quaternion().setFromEuler(new THREE.Euler(0, Math.PI / 2, -Math.PI / 2));
      for (let j = 0; j < ny; j += 2) bend.setMatrixAt(j / 2, m.compose(V(0, (ys[j] + ys[j + 1]) / 2, zf), q, V(1, 1, 1)));
      fg.add(bend);
    } else {
      const bend = new THREE.InstancedMesh(new THREE.TorusGeometry(T / 4, 0.0095, 6, 10, Math.PI), C.copper, ny);
      const q = new THREE.Quaternion().setFromEuler(new THREE.Euler(Math.PI / 2, 0, Math.PI));
      for (let j = 0; j < ny; j++) bend.setMatrixAt(j, m.compose(V(0, ys[j], zf), q, V(1, 1, 1)));
      fg.add(bend);
    }
    add("fins", fg);

    // headers on the connection end, outside the duct: supply on the air-leaving side (+x), return on the entering side
    const xS = rows === 1 ? 0.045 : xs[1], xR = rows === 1 ? -0.045 : xs[0];
    const hdr = (x, name, feeds) => {
      const g = new THREE.Group();
      g.add(LibParts.rod(V(x, y0 - 0.02, zh), V(x, y1 + 0.02, zh), 0.024, C.copper));
      for (const y of [y0 - 0.02, y1 + 0.02]) g.add(Parts.mesh(new THREE.SphereGeometry(0.024, 12, 8), C.copper).translateX(x).translateY(y).translateZ(zh));  // capped ends
      // stubs from each tube end it feeds to the header (a jog along x when the header is beside the row)
      for (const [tx, ty] of feeds) {
        g.add(LibParts.rod(V(tx, ty, W / 2 + 0.07), V(tx, ty, zh), 0.009, C.copper));
        if (Math.abs(tx - x) > 0.002) g.add(LibParts.rod(V(tx, ty, zh), V(x, ty, zh), 0.009, C.copper));
      }
      // vent plug at the top, drain plug at the bottom
      g.add(Parts.mesh(new THREE.CylinderGeometry(0.008, 0.008, 0.04, 8), C.brass).translateX(x).translateY(y1 + 0.055).translateZ(zh));
      g.add(Parts.mesh(new THREE.CylinderGeometry(0.008, 0.008, 0.04, 8), C.brass).translateX(x).translateY(y0 - 0.055).translateZ(zh));
      add(name, g);
    };
    const feedsS = rows === 1 ? ys.filter((_, j) => j % 2 === 0).map(y => [0, y]) : ys.map(y => [xs[1], y]);
    const feedsR = rows === 1 ? ys.filter((_, j) => j % 2 === 1).map(y => [0, y]) : ys.map(y => [xs[0], y]);
    hdr(xS, "supply_header", feedsS);
    hdr(xR, "return_header", feedsR);

    // connections: supply into the bottom of the supply header, return out of the top of the return header; both
    // drop to the floor-level mains running off either side
    const ySc = ys[0], yRc = ys[ys.length - 1], yMain = booster ? 0.32 : 0.42;
    const flows = [
      pipe("supply_pipe", [V(xS, ySc, zh), V(xS, ySc, zh + 0.26), V(xS, yMain, zh + 0.26), V(x1 - 0.2, yMain, zh + 0.26)], med, { r: pr, into: true }),
      pipe("return_pipe", [V(xR, yRc, zh), V(xR, yRc, zh + 0.5), V(xR, yMain + 0.16, zh + 0.5), V(x0 + 0.2, yMain + 0.16, zh + 0.5)], med, { r: pr }),
    ];
    const cv = Parts.valve(0.4);
    cv.scale.setScalar(booster ? 0.62 : 0.78);
    add("return_pipe.valve", onPipe("return_pipe", 0.36, cv));
    for (const [name, at] of [["supply_pipe", 0.12], ["return_pipe", 0.12], ["supply_pipe", 0.62], ["return_pipe", 0.62]]) {
      const iv = Parts.isoValve(pr);
      iv.userData.functional = true;
      K.group.add(onPipe(name, at, iv));
    }
    const [sup, ret] = SHORT[med] || ["Supply", "Return"];
    navLabel(`${sup} in`, null, V(x1 - 0.45, yMain + 0.36, zh + 0.3));
    navLabel(`${ret} out`, null, V(x0 + 0.5, yMain + 0.52, zh + 0.55));
    label("Two-way valve on the return", V(xR - 0.5, (yRc + yMain) / 2 + 0.2, zh + 0.6), "note");

    // freeze stat: its capillary in a serpentine across the leaving face, its switch on the duct's side
    if (v.freeze_stat) {
      const fz = new THREE.Group(), xc = T / 2 + 0.09, cap = new THREE.MeshStandardMaterial({ color: 0xc27a43, metalness: 0.7, roughness: 0.35 });
      const lv = [y0 + 0.08, yc, y1 - 0.08];
      lv.forEach((y, i) => {
        fz.add(LibParts.rod(V(xc, y, -W / 2 + 0.06), V(xc, y, W / 2 - 0.06), 0.005, cap));
        if (i < lv.length - 1) fz.add(LibParts.rod(V(xc, y, i % 2 ? -W / 2 + 0.06 : W / 2 - 0.06), V(xc, lv[i + 1], i % 2 ? -W / 2 + 0.06 : W / 2 - 0.06), 0.005, cap));
      });
      const sw = LibParts.enclosure(0.12, 0.16, 0.07, { screen: false });
      sw.position.set(xc + 0.08, y1 + 0.17, dw / 2 + 0.02);
      fz.add(sw);
      fz.add(LibParts.rod(V(xc, y1 - 0.08, W / 2 - 0.06), V(xc + 0.08, y1 + 0.1, dw / 2 + 0.02), 0.005, cap));
      add("freeze_stat", fz);
    }

    // air: in from the left, through the coil
    air.add("supply", [V(x0 - 0.6, yc, 0.0), V(-T / 2 - 0.1, yc, 0.0)], { size: 0.5, spacing: 0.34, groups: 2, gap: 0.12 });
    air.add("supply", [V(T / 2 + 0.1, yc, 0.0), V(x1 + 0.6, yc, 0.0)], { size: 0.5, spacing: 0.34, groups: 2, gap: 0.12 });
    navLabel("Air in", null, V(x0 - 0.2, yc + dh / 2 + 0.3, 0));
    navLabel("Air out", null, V(x1 + 0.2, yc + dh / 2 + 0.3, 0));
    label(booster ? "Booster coil" : med === "hot_water" ? "Hot water coil" : "Chilled water coil", V(0, y1 + 0.5, 0.2));
    if (med === "chilled_water") {  // a cooling coil sweats: a drain pan under it, piped to a trap
      const pan = box(V(-T / 2 - 0.08, y0 - 0.1, -W / 2 - 0.05), V(T / 2 + 0.08, y0 - 0.05, W / 2 + 0.05), GALV);
      pan.name = "drain_pan";
      K.group.add(pan);
    }

    return K.finish({
      pad: [V(x0 - 0.7, 0, 0), V(x1 + 0.7, y1 + 0.8, 0)],
      update: air.update,
      applyTheme: air.theme,
      setState: s => {
        const run = s.ahu ? s.ahu.run : true;
        const cmd = LibParts.slotValue(data, s, "valve");
        cv.userData.setCommand(cmd != null ? cmd / 100 : 0.4);
        air.set(run, 1.1);
        flows.forEach(f => f.setSpeed(run ? 0.3 + 0.9 * (cmd != null ? cmd / 100 : 0.4) : 0));
      },
    });
  }

  return { build };
})();
