// Variable frequency drive on its own: build(payload, viewer) -> the model API (see plant.js). Part names match
// anchors.yaml (vfd).
//   The drive hangs on the plant-room wall with its disconnect switch beside it. Line power comes down in conduit to
//   the disconnect, then into the drive; the drive's output goes out in its own conduit (shielded motor cable, kept
//   apart from the line side) to the motor, which turns the fan or pump it serves (not drawn). The keypad on the
//   door shows the drive's readings and its hand / off / auto keys; the control terminals (run command, speed
//   reference, status and fault relays) are behind the door, at the bottom.
const VFD = (() => {
  const { V, MAT, C, box } = Parts;
  const DOOR = new THREE.MeshStandardMaterial({ color: 0xd8dade, metalness: 0.1, roughness: 0.5 });
  const CONDUIT = { color: 0x9aa0a6, flanges: false, markers: false };

  function build(data, viewer) {
    const K = Plant.kit(data, viewer), { add, label, navLabel } = K;
    const zw = -0.45, W = 0.46, H = 0.8, D = 0.28, x = 0, y0 = 1.15, y1 = y0 + H, z0 = zw + 0.05, z1 = z0 + D;
    const wall = box(V(-1.3, 0, zw - 0.05), V(2.6, 3.0, zw), new THREE.MeshStandardMaterial({ color: 0x5f646b, roughness: 0.95 }));
    wall.userData.noExplode = true;
    K.group.add(wall);

    // enclosure: back, sides, top and bottom, heat sink fins on the side; the door is a cover (X-ray shows inside)
    const enc = new THREE.Group(), xa = x - W / 2, xb = x + W / 2;
    enc.add(box(V(xa, y0, z0), V(xb, y1, z0 + 0.02), DOOR), box(V(xa, y0, z0), V(xa + 0.02, y1, z1), DOOR), box(V(xb - 0.02, y0, z0), V(xb, y1, z1), DOOR),
            box(V(xa, y1 - 0.02, z0), V(xb, y1, z1), DOOR), box(V(xa, y0, z0), V(xb, y0 + 0.02, z1), DOOR));
    // heat sink: vertical fins on the back plate, standing off the wall, so the air rises through them
    for (let i = 0; i < 9; i++) enc.add(box(V(xa + 0.04 + i * 0.047, y0 + 0.06, zw + 0.003), V(xa + 0.052 + i * 0.047, y1 - 0.06, zw + 0.05), MAT.frame));
    enc.add(Parts.cover(box(V(xa, y0, z1 - 0.02), V(xb, y1, z1), DOOR, 0.01)));
    // inside: the power module and DC bus capacitors (seen in X-ray)
    enc.add(box(V(xa + 0.05, y0 + 0.3, z0 + 0.03), V(xb - 0.05, y1 - 0.08, z0 + 0.12), MAT.frame));
    for (let i = 0; i < 3; i++) enc.add(Parts.mesh(new THREE.CylinderGeometry(0.03, 0.03, 0.12, 16), new THREE.MeshStandardMaterial({ color: 0x2f5fa8, metalness: 0.4, roughness: 0.4 })).translateX(xa + 0.1 + i * 0.08).translateY(y1 - 0.2).translateZ(z0 + 0.18));
    enc.add(Parts.plate("VARIABLE FREQUENCY\nDRIVE", 0.22, 0.06).translateX(x).translateY(y1 - 0.08).translateZ(z1 + 0.002));
    add("enclosure", enc);

    // keypad on the door
    const kp = new THREE.Group();
    kp.add(box(V(-0.09, -0.11, 0), V(0.09, 0.11, 0.02), new THREE.MeshStandardMaterial({ color: 0x2b2d31, roughness: 0.5 }), 0.008));
    kp.add(box(V(-0.07, 0.02, 0.02), V(0.07, 0.09, 0.024), C.screen));
    const keys = [0x2fd36b, 0xd8dade, 0xd6493f];  // hand (green), off, auto
    keys.forEach((c, i) => kp.add(box(V(-0.07 + i * 0.05, -0.08, 0.02), V(-0.03 + i * 0.05, -0.04, 0.028), new THREE.MeshStandardMaterial({ color: c, roughness: 0.5 }))));
    kp.position.set(x, y0 + H * 0.62, z1);
    add("keypad", kp);

    // control terminals behind the door, along the bottom
    const tm = new THREE.Group();
    tm.add(box(V(xa + 0.06, y0 + 0.06, z0 + 0.04), V(xb - 0.06, y0 + 0.13, z0 + 0.1), new THREE.MeshStandardMaterial({ color: 0x3a6e3a, roughness: 0.6 })));
    for (let i = 0; i < 12; i++) tm.add(box(V(xa + 0.075 + i * 0.026, y0 + 0.1, z0 + 0.1), V(xa + 0.09 + i * 0.026, y0 + 0.125, z0 + 0.12), MAT.trim));
    add("terminals", tm);

    // disconnect switch beside the drive: a box with a rotary handle
    const dx = xa - 0.38, ds = new THREE.Group();
    ds.add(box(V(dx - 0.12, y0 + 0.2, zw), V(dx + 0.12, y0 + 0.55, zw + 0.16), new THREE.MeshStandardMaterial({ color: 0x7b8087, metalness: 0.4, roughness: 0.5 }), 0.01));
    const hub = Parts.mesh(new THREE.CylinderGeometry(0.035, 0.035, 0.03, 16), new THREE.MeshStandardMaterial({ color: 0xd6493f, roughness: 0.5 }));
    hub.rotation.x = Math.PI / 2; hub.position.set(dx, y0 + 0.4, zw + 0.175);
    ds.add(hub);
    ds.add(box(V(dx - 0.012, y0 + 0.36, zw + 0.17), V(dx + 0.012, y0 + 0.44, zw + 0.2), new THREE.MeshStandardMaterial({ color: 0xf2b134, roughness: 0.5 })));
    add("disconnect", ds);

    // conduits: line down from the ceiling to the disconnect, then into the drive's bottom; motor out along the floor
    const cr = 0.022, line = [V(dx, 3.0, zw + 0.08), V(dx, y0 + 0.55, zw + 0.08)], feed = [V(dx, y0 + 0.2, zw + 0.08), V(dx, y0 - 0.15, zw + 0.08), V(xa + 0.1, y0 - 0.15, zw + 0.08), V(xa + 0.1, y0, zw + 0.08)];
    const lc = new THREE.Group();
    lc.add(Parts.pipeRun(line, "conduit", cr, CONDUIT), Parts.pipeRun(feed, "conduit", cr, CONDUIT));
    add("line_conduit", lc);
    K.paths.line_conduit = { pts: line, r: cr };
    // rigid down the wall and along the floor to the motor base, then a liquid-tight flexible whip up into the motor's
    // terminal box
    const xm = 1.75, ym = 0.36, mot = [V(xb - 0.1, y0, zw + 0.12), V(xb - 0.1, 0.06, zw + 0.12), V(xm - 0.35, 0.06, zw + 0.12), V(xm - 0.35, 0.06, -0.12)];
    add("motor_conduit", Parts.pipeRun(mot, "conduit", cr * 1.2, { ...CONDUIT, color: 0x6f747b }));
    K.paths.motor_conduit = { pts: mot, r: cr * 1.2 };

    // motor on a base, its shaft and coupling (they turn with the drive's speed)
    const mg = new THREE.Group();
    const m = Parts.motor(0.5, 0.2);
    m.position.set(xm, ym, 0.15);
    mg.add(m, box(V(xm - 0.3, 0, -0.2), V(xm + 0.3, ym - 0.2, 0.5), MAT.frame));
    mg.add(box(V(xm - 0.08, ym + 0.12, -0.2), V(xm + 0.08, ym + 0.24, -0.05), MAT.frame));  // terminal box
    const shaft = new THREE.Group();
    shaft.add(Parts.mesh(new THREE.CylinderGeometry(0.025, 0.025, 0.2, 12), MAT.trim).rotateX(Math.PI / 2));
    const cp = Parts.mesh(new THREE.CylinderGeometry(0.07, 0.07, 0.07, 16), new THREE.MeshStandardMaterial({ color: 0xf2b134, roughness: 0.5 }));
    cp.rotation.x = Math.PI / 2; cp.position.z = 0.1;
    shaft.add(cp, box(V(-0.012, 0.04, 0.07), V(0.012, 0.075, 0.13), MAT.frame));
    shaft.position.set(xm, ym, 0.5);
    mg.add(shaft);
    const whip = new THREE.CatmullRomCurve3([V(xm - 0.35, 0.06, -0.12), V(xm - 0.35, 0.06, -0.02), V(xm - 0.22, 0.3, -0.13), V(xm - 0.08, ym + 0.18, -0.13)]);
    mg.add(Parts.mesh(new THREE.TubeGeometry(whip, 20, cr * 1.15, 8), new THREE.MeshStandardMaterial({ color: 0x2b2d31, roughness: 0.7 })));
    add("motor", mg);

    navLabel("Line power", null, V(dx - 0.25, 2.6, zw + 0.1));
    navLabel("Motor: its shaft drives the fan or pump", null, V(xm + 0.2, ym + 0.55, 0.9));
    label("Variable frequency drive", V(x, y1 + 0.3, z1));
    label("Motor cable in its own conduit", V(1.0, 0.3, zw + 0.3), "note");

    let rate = 0;
    K.movers.push((t, dt) => { shaft.rotation.z += rate * dt; });
    return K.finish({
      pad: [V(-1.4, 0, 0), V(2.7, 3.1, 0)],
      setState: s => {
        const on = LibParts.slotValue(data, s, "status") ?? LibParts.slotValue(data, s, "run_cmd");
        const run = on == null ? (s.ahu ? s.ahu.run : true) : !!on;
        const cmd = LibParts.slotValue(data, s, "speed_cmd"), hz = LibParts.slotValue(data, s, "frequency");
        const f = cmd != null ? cmd / 100 : hz != null ? hz / 60 : 0.7;
        rate = run ? 4 + 18 * f : 0;
      },
    });
  }

  return { build };
})();
