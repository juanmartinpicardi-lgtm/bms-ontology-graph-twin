// Parametric pump: build(payload, viewer) -> the model API (see plant.js). Part names match anchors.yaml.
//   End-suction pump on a base: volute cut away to show the impeller (it turns with the simulated speed), coupling,
//   motor; suction in from the left, discharge up and over. The VFD is drawn when the source has speed points.
//   Pipes are coloured by the medium (variant.medium, from the pump's or its system's name).
const Pump = (() => {
  const { V, MAT, C, box } = Parts;
  const SHORT = { chilled_water: "Chilled water", hot_water: "Hot water", condenser_water: "Condenser water" };  // spelled out: "CW" reads as chilled water too

  function build(data, viewer) {
    const K = Plant.kit(data, viewer), { add, label, navLabel, pipe, onPipe, sib, v } = K;
    const yc = 0.8, R = 0.46, ZN = R * 0.55, med = v.medium || "water";  // ZN: the discharge nozzle's offset

    // a pump has nothing inside to show but its impeller (through the cut volute): in X-ray its base, bearing frame
    // and motor stay solid, so it does not vanish from the plant
    const base = box(V(-0.9, 0, -0.65), V(2.1, 0.14, 0.65), MAT.frame, 0.02);
    base.userData.keep = true;
    K.group.add(base);

    // volute and impeller
    // cast-iron casing in a dark machinery grey (blue would read as chilled water supply)
    const casing = new THREE.MeshStandardMaterial({ color: 0x4a5058, metalness: 0.45, roughness: 0.5 });
    const vo = new THREE.Group();
    vo.add(Plant.shell(-0.2, 0.2, yc, 0, R, casing, { cut: 1.0 }));
    for (const x of [-0.2, 0.2]) {
      const side = Parts.mesh(new THREE.CircleGeometry(R, 48), casing);
      side.rotation.y = x < 0 ? -Math.PI / 2 : Math.PI / 2;
      side.material = casing.clone();
      side.material.side = THREE.DoubleSide;
      side.position.set(x, yc, 0);
      vo.add(x < 0 ? Parts.cover(side) : side);  // the suction face: X-ray shows the impeller through it
    }
    vo.add(box(V(-0.22, 0.14, -0.3), V(0.22, yc - R + 0.08, 0.3), casing));  // foot
    // the volute's discharge neck: it leaves the scroll tangentially, off to one side of the top, widening into the
    // casing, with the discharge flange on top
    const neck = Parts.mesh(new THREE.CylinderGeometry(0.13, 0.2, R + 0.1, 28), casing);
    neck.position.set(0, yc + (R + 0.1) / 2 + 0.02, ZN);
    neck.scale.x = 0.9;
    vo.add(neck);
    vo.add(Parts.mesh(new THREE.CylinderGeometry(0.19, 0.19, 0.04, 28), MAT.flange).translateY(yc + R + 0.12).translateZ(ZN));
    // cutwater lip and a casing rib round the scroll
    const rib = Parts.mesh(new THREE.TorusGeometry(R + 0.005, 0.025, 8, 48, Math.PI * 1.6), casing);
    rib.rotateY(Math.PI / 2).rotateZ(-Math.PI * 0.35);
    rib.position.set(0, yc, 0);
    vo.add(rib);
    const imp = new THREE.Group();
    imp.add(Parts.mesh(new THREE.CylinderGeometry(0.08, 0.08, 0.3, 20), MAT.trim).rotateZ(Math.PI / 2));
    for (let i = 0; i < 6; i++) {
      const b = box(V(-0.12, 0.06, -0.015), V(0.12, R - 0.08, 0.015), C.blade);
      const g = new THREE.Group();
      g.add(b);
      g.rotation.x = i * Math.PI / 3;
      imp.add(g);
    }
    imp.position.set(0, yc, 0);
    vo.add(imp);
    add("volute", vo);
    label("Pump", V(0, yc + R + 0.35, 0.45));

    // bearing frame, coupling, motor
    // cast bearing frame bolted to the volute's back cover: a housing with a bearing cap at each end, ribs, a foot
    const frame = new THREE.Group();
    frame.add(Parts.mesh(new THREE.CylinderGeometry(0.2, 0.2, 0.05, 32), casing).rotateZ(Math.PI / 2).translateY(-0.225));  // adapter flange
    frame.add(Parts.mesh(new THREE.CylinderGeometry(0.12, 0.15, 0.34, 24), casing).rotateZ(Math.PI / 2).translateY(-0.42));
    for (const x of [0.27, 0.58]) frame.add(Parts.mesh(new THREE.CylinderGeometry(0.135, 0.135, 0.04, 24), MAT.flange).rotateZ(Math.PI / 2).translateY(-x));
    for (const z of [-1, 1]) frame.add(box(V(0.28, yc - 0.12, z * 0.1 - 0.012), V(0.56, yc + 0.04, z * 0.1 + 0.012), casing));
    frame.add(box(V(0.3, 0.14, -0.18), V(0.56, yc - 0.12, 0.18), casing, 0.02));  // foot
    frame.add(Parts.mesh(new THREE.CylinderGeometry(0.035, 0.035, 0.14, 12), MAT.trim).rotateZ(Math.PI / 2).translateY(-0.67));  // shaft out to the coupling
    for (const c of frame.children) if (c.geometry?.type === "CylinderGeometry") c.position.y += yc;
    frame.userData.keep = true;
    K.group.add(frame);
    const coupling = new THREE.Group();
    coupling.add(Parts.mesh(new THREE.CylinderGeometry(0.15, 0.15, 0.1, 24), MAT.trim));
    for (let i = 0; i < 4; i++) coupling.add(box(V(0.1, -0.06, -0.025), V(0.16, 0.06, 0.025), MAT.frame).rotateY(i * Math.PI / 2));
    coupling.rotation.z = Math.PI / 2;
    coupling.position.set(0.72, yc, 0);
    K.group.add(coupling);
    // coupling guard: safety-orange sheet over the bearing frame and coupling (X-ray shows the coupling)
    const GUARD = new THREE.MeshStandardMaterial({ color: 0xe8862a, metalness: 0.3, roughness: 0.5, side: THREE.DoubleSide });
    // OSHA guard over the coupling only, between the bearing frame and the motor, on two legs to the base
    const guard = Parts.mesh(new THREE.CylinderGeometry(0.2, 0.2, 0.24, 28, 1, true, -Math.PI / 2 - 1.95, 3.9), GUARD);
    guard.rotation.z = -Math.PI / 2;
    guard.position.set(0.73, yc, 0);
    const gl = new THREE.Group();
    gl.name = "coupling_guard";
    gl.add(guard);
    for (const s of [-1, 1]) gl.add(box(V(0.73 + s * 0.12 - 0.008, 0.14, -0.2), V(0.73 + s * 0.12 + 0.008, yc - 0.05, 0.2), GUARD));
    K.group.add(Parts.cover(gl));
    const mot = Parts.motor(1.0, 0.34);
    mot.rotation.y = Math.PI / 2;
    mot.position.set(1.35, yc, 0);
    mot.userData.keep = true;
    add("motor", mot);
    // terminal box and conduit on the motor
    const tb = box(V(1.2, yc + 0.3, -0.12), V(1.45, yc + 0.48, 0.12), new THREE.MeshStandardMaterial({ color: 0x4a5058, metalness: 0.5, roughness: 0.45 }), 0.015);
    K.group.add(tb);
    K.group.add(new THREE.Mesh(new THREE.TubeGeometry(new THREE.CatmullRomCurve3([V(1.33, yc + 0.48, 0), V(1.33, yc + 0.8, -0.1), V(1.9, 1.2, -0.3), V(2.45, 1.15, 0.0)]), 24, 0.022, 8), MAT.trim));
    const lmp = Plant.lamp(0.05);
    lmp.position.set(1.35, yc + 0.4, 0);
    K.group.add(lmp);
    label("Motor", V(1.7, yc + 0.36, 0.15));  // on the motor's far end, clear of the terminal box and its conduit
    let rpm = 0;
    K.movers.push((t, dt) => { imp.rotation.x += dt * 16 * rpm; coupling.rotation.y += dt * 16 * rpm; });

    // VFD on a stand
    let vfdBox = null;
    if (v.vfd) {
      vfdBox = Parts.vfd();
      vfdBox.scale.setScalar(1.4);
      vfdBox.position.set(2.6, 1.35, 0.1);
      K.group.add(box(V(2.55, 0, 0), V(2.65, 0.95, 0.06), MAT.frame));
      add("vfd", vfdBox);
      label("VFD", V(2.6, 2.05, 0.1));
    }

    // suction in from the left, discharge up and over
    // a pump feeding a chiller moves the water coming back to it: both its pipes in the return shade
    const chiller = med !== "hot_water" && sib(/^CH[-_ ]?\d/i), ret = !!chiller;
    const flows = [pipe("suction_pipe", [V(-0.21, yc, 0), V(-2.2, yc, 0)], med, { r: 0.12, into: true, ret }),
                   pipe("discharge_pipe", [V(0, yc + R + 0.14, ZN), V(0, 2.55, ZN), V(-2.2, 2.55, ZN)], med, { r: 0.1, ret })];
    const vl = Parts.butterflyValve(0.1, 1);  // line-size motorised isolation valve
    add("discharge_pipe.valve", onPipe("discharge_pipe", 0.25, vl));
    // pump trim: flexible connectors at both nozzles, suction isolation valve and strainer, discharge check valve,
    // isolation valve, a pressure gauge on each side
    // eccentric reducer (flat on top) into the suction nozzle, then flex connector, strainer (basket pointing
    // downstream, towards the pump) and isolation valve; on the discharge a flex connector, the check valve and the
    // valve above. Gauges on the nozzles themselves, inside the valves.
    const red = Parts.mesh(new THREE.CylinderGeometry(0.1, 0.13, 0.16, 24), MAT.flange);
    red.rotation.z = Math.PI / 2; red.position.set(-0.3, yc - 0.015, 0);
    K.group.add(red);
    K.group.add(onPipe("suction_pipe", 0.12, Parts.flexConnector(0.12)));
    K.group.add(onPipe("suction_pipe", 0.36, Parts.strainer(0.12)).rotateY(Math.PI));
    K.group.add(onPipe("suction_pipe", 0.64, Parts.isoValve(0.12)));
    K.group.add(onPipe("discharge_pipe", 0.07, Parts.flexConnector(0.1)));
    const cv = Parts.checkValve(0.1);
    cv.name = "check_valve";  // the plant view labels it
    K.group.add(onPipe("discharge_pipe", 0.15, cv));
    for (const [p, z] of [[V(-0.32, yc + 0.13, 0), 0], [V(0.12, yc + R + 0.06, ZN), 1]]) {
      const gg = Parts.gauge(0.06);
      if (z) gg.rotation.x = Math.PI / 2;  // off the side of the discharge nozzle
      gg.position.copy(p);
      K.group.add(gg);
    }
    // supports under the horizontal runs
    K.group.add(Parts.pipeStand(V(-1.7, yc, 0), 0.12), Parts.pipeStand(V(-1.7, 2.55, ZN), 0.1));
    const what = SHORT[med] || "Water";
    navLabel(`${what} suction`, null, V(-2.0, yc + 0.4, 0));
    navLabel(chiller ? `${what} discharge · to ${chiller.label}` : `${what} discharge`, chiller || null, V(-1.9, 2.9, 0));

    return K.finish({
      pad: [V(-2.5, 0, 0), V(3.0, 3.2, 0)],
      setState: s => {
        const p = s.plant;
        if (!p) return;
        rpm = p.run ? p.speed / 100 : 0;
        lmp.userData.set(p.run);
        flows.forEach(f => f.setSpeed(p.run ? 0.3 + 1.0 * p.speed / 100 : 0));
        vl.userData.setCommand(p.run ? 1 : 0);
      },
    });
  }

  return { build };
})();
