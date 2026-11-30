// Plant view: one water plant assembled from the knowledge graph (plant_view.plant_payload), then its air side.
//   - each unit is built by its own parametric builder (Chiller, Pump, AHU ...), so its points keep their anchors;
//   - units stand in rows by stage (the order the `feeds` edges give: pumps -> chillers), consumers to the side;
//   - headers run between the rows; each unit's ports (the outer ends of its pipe stubs) branch into them;
//   - mains carry supply out to the consumers and return back, with a flow meter and the plant's own sensors
//     where its points are (anchors.yaml `_plant_system`);
//   - the air side: the AHU's riser up to one trunk per floor, every VAV it feeds on a branch, instanced.
// build(DATA, viewer) -> a model for Core.setModel plus what the page needs (units, plant parts, tags).
const PlantView = (() => {
  const { V, MAT, box } = Parts;
  const BUILD = () => ({ ahu: AHU.build, vav: VAV.build, rvav: VAV.build, fcu: FCU.build, chiller: Chiller.build,
                         boiler: Boiler.build, pump: Pump.build, rtu: RTU.build, cooling_tower: CoolingTower.build,
                         heat_exchanger: HeatExchanger.build });
  // Supply and return of the same medium: supply in the medium's colour, return lighter ("cold / warm").
  const RETURN = { chilled_water: 0x9f8cff, hot_water: 0xf2b24a, condenser_water: 0x8fe0cf, water: 0xb8c2cc };
  const ROW_GAP = 5.5, UNIT_GAP = 1.4, SOURCE = /chiller|boiler|heat_exchanger/;

  function build(data, viewer) {
    const group = new THREE.Group(), med = data.system.medium || "chilled_water";
    const supplyColor = Parts.MEDIUM[med] ?? 0x2f80d8, returnColor = RETURN[med] ?? 0xb8c2cc;
    const B = BUILD(), units = [], flows = [], movers = [];

    // ---- units -------------------------------------------------------------------------------------------------
    for (const u of data.units) {
      const fn = B[u.template];
      if (!fn) continue;
      const m = fn(u.payload, viewer);
      m.group.userData.unit = u.id;
      m.group.name = `unit:${u.id}`;
      m.pointParts = new Set(Object.values(u.payload.points).flatMap(p => p.part ? [p.part, p.part.split(".")[0]] : []));
      const b = new THREE.Box3().setFromObject(m.group);
      units.push({ ...u, model: m, local: b, size: b.getSize(V(0, 0, 0)) });
    }
    const plantUnits = units.filter(u => u.role !== "consumer"), consumers = units.filter(u => u.role === "consumer");
    const stages = [...new Set(plantUnits.map(u => u.stage))].sort((a, b) => a - b);
    // Rows: the last stage (the chillers) at the back, earlier stages in front of it.
    let z = 0, rowZ = {};
    for (const s of stages.slice().reverse()) {
      const row = plantUnits.filter(u => u.stage === s);
      const depth = Math.max(...row.map(u => u.size.z));
      rowZ[s] = z;
      z += depth + ROW_GAP;
    }
    for (const s of stages) {
      const row = plantUnits.filter(u => u.stage === s);
      const width = row.reduce((w, u) => w + u.size.x, 0) + UNIT_GAP * (row.length - 1);
      let x = -width / 2;
      for (const u of row) {
        u.model.group.position.set(x - u.local.min.x, 0, rowZ[s] - (u.local.min.z + u.local.max.z) / 2);
        x += u.size.x + UNIT_GAP;
      }
    }
    // housekeeping pads: every plant unit stands on a concrete pad, as installed
    const PAD = 0.15, padMat = new THREE.MeshStandardMaterial({ color: 0x9c9a94, roughness: 0.92, metalness: 0 });
    const pads = new THREE.Group();
    pads.name = "pads";
    pads.userData.noExplode = true;
    for (const u of plantUnits) {
      u.model.group.position.y += PAD;
      const p = u.model.group.position, m = 0.3;
      const pad = box(V(p.x + u.local.min.x - m, 0, p.z + u.local.min.z - m), V(p.x + u.local.max.x + m, PAD, p.z + u.local.max.z + m), padMat, 0.02);
      pad.castShadow = false;
      pads.add(pad);
      group.add(u.model.group);
    }
    group.add(pads);
    group.updateMatrixWorld(true);
    const plantBox = new THREE.Box3();
    for (const u of plantUnits) plantBox.expandByObject(u.model.group);
    if (plantBox.isEmpty()) plantBox.set(V(-1, 0, -1), V(1, 1, 1));

    // ---- ports, in world coordinates -------------------------------------------------------------------------------
    const portsOf = u => Object.entries(u.model.ports || {}).map(([name, p]) => ({
      unit: u, name, medium: p.medium, into: !!p.into, r: p.r || 0.1,
      p: u.model.group.localToWorld(p.p.clone()), dir: p.dir.clone().transformDirection(u.model.group.matrixWorld),
    }));
    const water = p => p.medium === med || (med === "chilled_water" && p.medium === "water");
    const inlets = u => portsOf(u).filter(p => water(p) && p.into);
    const outlets = u => portsOf(u).filter(p => water(p) && !p.into);

    // ---- headers between the rows, mains to the consumers ----------------------------------------------------------
    const parts = {}, paths = {};
    const stands = new THREE.Group();
    stands.name = "pipe_stands";
    stands.userData.noExplode = true;
    const pipe = (name, pts, color, r = 0.13, speed = 1) => {
      const g = Parts.pipeRun(pts, med, r, { color });
      g.userData.functional = true;
      // stands under the long horizontal runs, about every 3 m (a plant room's pipe supports)
      for (let i = 1; i < pts.length; i++) {
        const a = pts[i - 1], b = pts[i], len = a.distanceTo(b);
        if (Math.abs(a.y - b.y) > 0.01 || len < 2.5 || a.y > 7) continue;
        const n = Math.floor(len / 3);
        for (let k = 0; k <= n; k++) stands.add(Parts.pipeStand(a.clone().lerp(b, (k + 0.5) / (n + 1)), r));
      }
      const pr = Parts.particles(pts, color, { size: r * 0.42, spacing: r * 1.9 });
      pr.mesh.userData.functional = true;
      group.add(g, pr.mesh);
      flows.push({ pr, speed });
      if (name) { g.name = name; parts[name] = g; paths[name] = { pts, r }; }
      return { g, pr };
    };
    // A branch from a port to a header at (y, z) running along x: out along the port, up or down, then along z.
    const branch = (port, y, hz) => {
      const a = port.p.clone().addScaledVector(port.dir, 0.35);
      const pts = [port.p.clone(), a, V(a.x, y, a.z)];
      if (Math.abs(a.z - hz) > 0.01) pts.push(V(a.x, y, hz));
      return port.into ? pts.reverse() : pts;  // water runs from the header into an inlet
    };
    const headers = [];
    const y0 = plantBox.max.y + 0.6;  // headers ride above the units
    stages.forEach((s, i) => {
      const next = stages[i + 1];
      if (next === undefined) return;
      const from = plantUnits.filter(u => u.stage === s).flatMap(outlets);
      const to = plantUnits.filter(u => u.stage === next).flatMap(inlets);
      if (!from.length || !to.length) return;
      const hz = (rowZ[s] + rowZ[next]) / 2, y = y0 + 0.5 * i;
      const xs = [...from, ...to].map(p => p.p.x + p.dir.x * 0.35);
      const name = i === 0 ? "distribution_header" : `header_${i}`;
      // the water between two stages is supply only once a source (chiller, boiler, exchanger) is upstream of it
      const sourced = stages.slice(0, i + 1).some(st => plantUnits.some(u => u.stage === st && SOURCE.test(u.template)));
      const c = sourced ? supplyColor : returnColor;
      pipe(name, [V(Math.min(...xs) - 0.4, y, hz), V(Math.max(...xs) + 0.4, y, hz)], c, 0.16, 0.6);
      for (const p of from) pipe(null, branch(p, y, hz), c, 0.1);
      for (const p of to) pipe(null, branch(p, y, hz), c, 0.1);
      headers.push(name);
    });
    // Supply header behind the last row; return header in front of the first.
    const last = stages[stages.length - 1], first = stages[0];
    const supplyFrom = plantUnits.filter(u => u.stage === last).flatMap(outlets);
    const returnTo = plantUnits.filter(u => u.stage === first).flatMap(inlets);
    const sZ = rowZ[last] - (Math.max(...plantUnits.filter(u => u.stage === last).map(u => u.size.z)) / 2 + 2.2);
    const rZ = rowZ[first] + (Math.max(...plantUnits.filter(u => u.stage === first).map(u => u.size.z)) / 2 + 2.2);
    const sY = y0 + 0.5 * stages.length + 0.3, rY = Math.max(1.0, Math.min(...returnTo.map(p => p.p.y), 1.2));

    // Consumers stand to the right of the plant, in line with the back row.
    let cx = plantBox.max.x + 4.5;
    for (const u of consumers) {
      u.model.group.position.set(cx - u.local.min.x, 0, rowZ[last] - (u.local.min.z + u.local.max.z) / 2);
      cx += u.size.x + 4;
      group.add(u.model.group);
    }
    group.updateMatrixWorld(true);
    const supplyIn = consumers.flatMap(u => portsOf(u).filter(p => water(p) && /supply/.test(p.name)));
    const returnOut = consumers.flatMap(u => portsOf(u).filter(p => water(p) && /return/.test(p.name)));

    const sxs = supplyFrom.map(p => p.p.x + p.dir.x * 0.35), rxs = returnTo.map(p => p.p.x + p.dir.x * 0.35);
    const sx0 = Math.min(...sxs, plantBox.min.x) - 0.4, sx1 = Math.max(...sxs, plantBox.max.x + 2.5);
    const rx0 = Math.min(...rxs, plantBox.min.x) - 0.4, rx1 = Math.max(...rxs, plantBox.max.x + 3.5);
    if (supplyFrom.length) {
      pipe("supply_header", [V(sx0, sY, sZ), V(sx1, sY, sZ)], supplyColor, 0.18, 0.9);
      for (const p of supplyFrom) pipe(null, branch(p, sY, sZ), supplyColor, 0.1, 0.9);
    }
    if (returnTo.length) {
      pipe("return_header", [V(rx1, rY, rZ), V(rx0, rY, rZ)], returnColor, 0.18, 0.9);
      for (const p of returnTo) pipe(null, branch(p, rY, rZ), returnColor, 0.1, 0.9);
    }
    // Mains: supply from the header's end over to each consumer's supply connection (a riser down to it), return
    // from each consumer back over to the return header. Lanes are staggered so the mains never share a line.
    const mains = [];
    supplyIn.forEach((p, i) => {
      const a = p.p.clone().addScaledVector(p.dir, 1.0 + 0.5 * i), y = sY + 0.6 + 0.5 * i;
      const pts = [V(sx1, sY, sZ), V(sx1 + 0.8, sY, sZ), V(sx1 + 0.8, y, sZ), V(a.x, y, sZ), V(a.x, y, a.z), V(a.x, a.y, a.z), p.p.clone()];
      mains.push(pipe(i ? `supply_main_${i}` : "supply_main", pts, supplyColor, 0.15, 1));
    });
    returnOut.forEach((p, i) => {
      const a = p.p.clone().addScaledVector(p.dir, 1.6 + 0.5 * i), y = sY + 1.6 + 0.5 * i;
      const pts = [p.p.clone(), V(a.x, a.y, a.z), V(a.x, y, a.z), V(a.x, y, rZ), V(rx1 + 0.8, y, rZ), V(rx1 + 0.8, rY, rZ), V(rx1, rY, rZ)];
      mains.push(pipe(i ? `return_main_${i}` : "return_main", pts, returnColor, 0.15, 1));
    });

    // ---- plant parts that carry the plant's own points --------------------------------------------------------------
    const along = (name, at) => Plant.along(paths[name].pts, at);
    const onPath = (name, at, obj, up = true) => {
      const { p, dir } = along(name, at);
      obj.position.copy(p);
      if (!up) obj.quaternion.setFromUnitVectors(V(1, 0, 0), dir);
      group.add(obj);
      return obj;
    };
    const mainName = paths.supply_main ? "supply_main" : paths.supply_header ? "supply_header" : null;
    if (mainName) {  // flow meter: a spool with a transmitter head on the supply main
      const fm = new THREE.Group();
      const spool = Parts.mesh(new THREE.CylinderGeometry(0.24, 0.24, 0.5, 28), MAT.flange);
      spool.rotation.z = Math.PI / 2;
      fm.add(spool);
      fm.add(box(V(-0.12, 0.24, -0.1), V(0.12, 0.52, 0.1), new THREE.MeshStandardMaterial({ color: 0x2b6cb0, metalness: 0.3, roughness: 0.4 }), 0.03));
      fm.name = "flow_meter";
      fm.userData.functional = true;
      const { dir } = along(mainName, 0.08);
      fm.quaternion.setFromUnitVectors(V(1, 0, 0), dir.y > 0.7 || dir.y < -0.7 ? V(1, 0, 0) : dir);
      onPath(mainName, 0.08, fm);
      parts.flow_meter = fm;
    }
    for (const [name, at] of [["supply_header", 0.7], ["return_header", 0.3]]) {
      if (!paths[name]) continue;
      const s = Parts.sensor("temperature");
      s.name = `sensor:${name}`;
      const { p } = along(name, at);
      s.position.copy(p).add(V(0, paths[name].r, 0));
      group.add(s);
    }
    {  // plant controller: a cabinet in front of the first row, by the return header
      const pc = Plant.panel(0.8, 1.1, 0.3);
      pc.position.set(plantBox.min.x - 1.6, 0.7, rZ);
      pc.add(box(V(-0.25, -0.7, -0.15), V(0.25, -0.5, 0.15), MAT.frame));
      pc.name = "plant_controller";
      pc.userData.functional = true;
      group.add(pc);
      parts.plant_controller = pc;
    }
    if (paths.supply_header && paths.return_header) {  // dp sensor and bypass only as places for points, when used
      const used = new Set(Object.values(data.points).map(p => p.part));
      if (used.has("dp_sensor")) {
        const s = Parts.sensor("pressure");
        s.name = "dp_sensor";
        onPath("supply_header", 0.95, s);
        parts.dp_sensor = s;
      }
      if (used.has("bypass_valve")) {
        const vl = Parts.valve(0.2, MAT.flange);
        vl.name = "bypass_valve";
        onPath("supply_header", 0.98, vl, false);
        parts.bypass_valve = vl;
      }
    }

    // ---- air side: the AHU's riser up to a trunk per floor, a branch to every terminal ----------------------------
    const air = [];
    for (const a of data.air || []) {
      const u = consumers.find(c => c.id === a.ahu);
      const port = u?.model.ports?.supply_air;
      if (!u || !port || !a.terminals.length) continue;
      air.push(airSide(a, u, u.model.group.localToWorld(port.p.clone())));
    }
    function airSide(a, u, top) {
      const floors = [...new Set(a.terminals.map(t => t.floor || "—"))];
      const g = new THREE.Group();
      g.name = `air:${a.ahu}`;
      const H = 3.2, base = top.y + 0.6, X = top.x;
      // riser from the AHU up through the floors; each floor's trunk runs back (-z) from it
      const riserTop = base + H * (floors.length - 1);
      g.add(Parts.duct(V(X, top.y - 0.2, top.z), V(X, riserTop + 0.45, top.z), 1.2, 1.4, { capB: true }));
      const fl = Parts.flow([V(X + 0.75, top.y, top.z), V(X + 0.75, riserTop, top.z)], viewer.theme().air.supply,
                            { normal: V(1, 0, 0), spacing: 0.5, groups: 2 });
      g.add(fl.mesh); flows.push({ chev: fl });
      const boxes = [], per = new Map();
      floors.forEach(f => per.set(f, a.terminals.filter(t => (t.floor || "—") === f)));
      const maxN = Math.max(...[...per.values()].map(v => Math.ceil(v.length / 2)));
      const pitch = 1.55, z0 = top.z - 1.4, trunkLen = maxN * pitch + 1.0;
      floors.forEach((f, k) => {
        const y = base + H * k, ts = per.get(f);
        const slab = box(V(X - 3.4, y - 1.15, z0 - trunkLen - 0.6), V(X + 3.4, y - 1.1, top.z + 1.0),
                         new THREE.MeshStandardMaterial({ color: 0x8aa0b8, transparent: true, opacity: 0.07, depthWrite: false, roughness: 0.9 }));
        slab.castShadow = false;
        slab.userData.keep = true;  // already faint: X-ray leaves it as it is
        g.add(slab);
        // the floor's edge beams (a steel frame round the faint slab)
        const xa = X - 3.4, xb = X + 3.4, za = z0 - trunkLen - 0.6, zb = top.z + 1.0, yb = y - 1.15;
        for (const [p0, p1] of [[V(xa, yb - 0.25, za), V(xb, yb, za + 0.15)], [V(xa, yb - 0.25, zb - 0.15), V(xb, yb, zb)],
                                [V(xa, yb - 0.25, za), V(xa + 0.15, yb, zb)], [V(xb - 0.15, yb - 0.25, za), V(xb, yb, zb)]])
          g.add(box(p0, p1, MAT.frame));
        g.add(Parts.duct(V(X, y, top.z - 0.6), V(X, y, z0 - trunkLen), 0.9, 0.7, { capB: true }));
        const tf = Parts.flow([V(X, y + 0.42, top.z - 0.7), V(X, y + 0.42, z0 - trunkLen + 0.2)], viewer.theme().air.supply,
                              { normal: V(0, 1, 0), spacing: 0.7, groups: 2, size: 0.8 });
        g.add(tf.mesh); flows.push({ chev: tf });
        const lab = viewer.label(`${f} · ${ts.length} terminal${ts.length === 1 ? "" : "s"}`, "stream floorTag");
        lab.position.set(X + 3.6, y - 0.6, top.z + 0.4);
        g.add(lab);
        ts.forEach((t, i) => {
          const side = i % 2 ? -1 : 1, z = z0 - 0.4 - Math.floor(i / 2) * pitch;
          boxes.push({ t, p: V(X + side * 2.2, y, z), side, branchFrom: V(X + side * 0.45, y, z) });
        });
      });
      // steel columns at the floors' corners, from the plant room floor up to the top floor's edge beam
      {
        const xa = X - 3.4, xb = X + 3.4, za = z0 - trunkLen - 0.6, zb = top.z + 1.0, yTop = base + H * (floors.length - 1) - 1.15;
        for (const [x, z] of [[xa, za], [xb, za], [xa, zb], [xb, zb], [xa, (za + zb) / 2], [xb, (za + zb) / 2]]) {
          g.add(box(V(x - 0.1, 0, z - 0.1), V(x + 0.1, yTop, z + 0.1), MAT.frame));
          g.add(box(V(x - 0.2, 0, z - 0.2), V(x + 0.2, 0.03, z + 0.2), MAT.frame));  // base plate
        }
      }
      // instanced terminals: box, inlet collar, branch duct, status strip (damper %)
      const n = boxes.length, m4 = new THREE.Matrix4(), q = new THREE.Quaternion(), s = V(1, 1, 1);
      const body = new THREE.InstancedMesh(new RoundedBoxGeometry(1.0, 0.5, 0.75, 2, 0.04), MAT.duct, n);  // long side along x
      const fan = new THREE.InstancedMesh(new THREE.CylinderGeometry(0.22, 0.22, 0.3, 20), new THREE.MeshStandardMaterial({ color: 0x3d6f9e, metalness: 0.5, roughness: 0.4 }), n);
      const run = new THREE.InstancedMesh(new THREE.CylinderGeometry(0.16, 0.16, 1, 16), MAT.trim, n);
      const strip = new THREE.InstancedMesh(new THREE.BoxGeometry(0.62, 0.06, 0.02),
        new THREE.MeshStandardMaterial({ color: 0xffffff, emissive: 0xffffff, emissiveIntensity: 0.9, roughness: 0.5 }), n);
      boxes.forEach((b, i) => {
        body.setMatrixAt(i, m4.compose(b.p, q.identity(), s.set(1, 1, 1)));
        fan.setMatrixAt(i, b.t.fan_powered ? m4.compose(b.p.clone().add(V(0, 0.38, 0)), q.identity(), s.set(1, 1, 1))
                                           : m4.makeScale(0, 0, 0));
        const len = Math.abs(b.p.x - b.branchFrom.x) - 0.5, mid = b.branchFrom.clone().add(V(b.side * len / 2, 0, 0));
        run.setMatrixAt(i, m4.compose(mid, q.setFromAxisAngle(V(0, 0, 1), Math.PI / 2), s.set(1, len, 1)));
        strip.setMatrixAt(i, m4.compose(b.p.clone().add(V(0, 0.12, 0.385)), q.identity(), s.set(1, 1, 1)));
        strip.setColorAt(i, new THREE.Color(0x3fb4ff));
      });
      for (const im of [body, fan, run, strip]) { im.castShadow = im !== strip; im.receiveShadow = true; im.userData.keep = im === strip; g.add(im); }
      body.userData.terminals = boxes;
      // a name tag per terminal (small; detail on hover)
      for (const b of boxes) {
        const l = viewer.label(b.t.label, "ttag");
        l.position.copy(b.p).add(V(b.side * 0.2, 0.5, 0));
        l.element.dataset.term = b.t.id;
        g.add(l);
        b.tag = l;
      }
      g.userData.noExplode = true;
      group.add(g);
      return { a, u, g, boxes, body, strip, floors };
    }

    group.add(stands);
    // the plant room floor: a concrete slab under the plant and its consumers
    group.updateMatrixWorld(true);
    const room = new THREE.Box3();
    for (const u of units) room.expandByObject(u.model.group);
    for (const n of ["supply_header", "return_header"]) if (parts[n]) room.expandByObject(parts[n]);
    if (!room.isEmpty()) {
      // a thick slab with a lighter chamfered edge, so it reads as a floor with depth, not a sheet in the void
      const slab = box(V(room.min.x - 1.5, -0.3, room.min.z - 1.5), V(room.max.x + 1.5, 0.0, room.max.z + 1.5),
                       new THREE.MeshStandardMaterial({ color: 0x5b5d61, roughness: 0.95, metalness: 0 }), 0.04);
      slab.castShadow = false;
      slab.name = "floor_slab";
      slab.userData.noExplode = true;
      slab.userData.keep = true;
      group.add(slab);
      // air-cooled chillers stand outdoors: a gravel equipment yard behind the building's exterior wall (cut low,
      // as in a section), with a louvered screen round its other three sides
      const yardUnits = plantUnits.filter(u => u.template === "chiller" && u.payload.variant?.air_cooled);
      if (yardUnits.length) {
        const yard = new THREE.Box3();
        for (const u of yardUnits) yard.expandByObject(u.model.group);
        const x0 = Math.max(room.min.x - 1.5, yard.min.x - 1.2), x1 = Math.min(room.max.x + 1.5, yard.max.x + 1.2), z0 = room.min.z - 1.5, zw = yard.max.z + 0.9;
        const yg = new THREE.Group();
        yg.name = "equipment_yard";
        yg.userData.noExplode = true;
        const gravel = box(V(x0, 0, z0), V(x1, 0.03, zw), new THREE.MeshStandardMaterial({ color: 0x77756e, roughness: 1, metalness: 0 }));
        gravel.castShadow = false; gravel.receiveShadow = true;
        yg.add(gravel);
        const WALLM = new THREE.MeshStandardMaterial({ color: 0xb9b2a5, roughness: 0.9 }), CUT = new THREE.MeshStandardMaterial({ color: 0x3b3d41, roughness: 0.9 });
        yg.add(box(V(x0, 0, zw), V(x1, 1.1, zw + 0.3), WALLM, 0.01));           // exterior wall, cut at 1.1 m
        yg.add(box(V(x0, 1.1, zw - 0.002), V(x1, 1.12, zw + 0.302), CUT));       // the cut face
        const SCREEN = new THREE.MeshStandardMaterial({ color: 0x8c9399, metalness: 0.4, roughness: 0.5 });
        const H = Math.min(3.2, yard.max.y + 0.4);
        const screen = (a, b) => {  // posts every 2.5 m, horizontal louvre slats
          const len = a.distanceTo(b), dir = b.clone().sub(a).normalize(), n = Math.max(1, Math.round(len / 2.5));
          for (let i = 0; i <= n; i++) { const p = a.clone().addScaledVector(dir, len * i / n); yg.add(box(V(p.x - 0.06, 0, p.z - 0.06), V(p.x + 0.06, H, p.z + 0.06), SCREEN)); }
          for (let y = 0.4; y < H; y += 0.28) {
            const sl = box(V(-len / 2, -0.012, -0.08), V(len / 2, 0.012, 0.08), SCREEN);
            sl.position.copy(a).lerp(b, 0.5).setY(y); sl.rotation.y = -Math.atan2(dir.z, dir.x); sl.rotateX(0.5);
            yg.add(sl);
          }
        };
        screen(V(x0, 0, z0), V(x1, 0, z0));
        screen(V(x0, 0, z0), V(x0, 0, zw));
        screen(V(x1, 0, z0), V(x1, 0, zw));
        const tag = viewer.label("Outdoor equipment yard", "stream");
        tag.position.set(x0 + 2.2, 0.5, zw - 0.6);
        yg.add(tag);
        group.add(yg);
      }
    }

    // ---- bounds and the model API -----------------------------------------------------------------------------
    group.updateMatrixWorld(true);
    const bounds = new THREE.Box3().setFromObject(group);
    // the plant room (units, headers, the consumers): what the hero view frames; the air side has its own view
    const roomBox = room.isEmpty() ? bounds.clone() : room.clone().expandByVector(V(0.8, 0.6, 0.8));
    const plantModel = {  // the plant's own parts, for Labels (system points)
      group, parts, paths, bounds,
      pinPoint(part, at) {
        if (paths[part] && at != null) {
          const { p } = Plant.along(paths[part].pts, at);
          return p.clone().add(V(0, paths[part].r + 0.45, 0));
        }
        const o = parts[part];
        if (!o) return null;
        const b = new THREE.Box3().setFromObject(o), c = b.getCenter(V(0, 0, 0));
        return V(c.x, b.max.y + 0.1, c.z);
      },
    };
    // Labels drawn by the builders (part names, pipe ends) and terminal tags clutter the whole-plant view: they show
    // only when the camera is close to their unit or floor, or when the unit is focused.
    const near = [];
    for (const u of units) {
      const ls = [];
      u.model.group.traverse(o => { if (o.isCSS2DObject && /\bstream\b/.test(o.element.className)) ls.push(o); });
      const c = new THREE.Box3().setFromObject(u.model.group);
      near.push({ ls, c: c.getCenter(V(0, 0, 0)), r: c.getSize(V(0, 0, 0)).length() * 1.15, unit: u.id });
    }
    for (const a of air) {
      const byFloor = new Map();
      for (const b of a.boxes) { const k = b.t.floor || "—"; if (!byFloor.has(k)) byFloor.set(k, []); byFloor.get(k).push(b); }
      for (const bs of byFloor.values()) {
        const bb = new THREE.Box3(); for (const b of bs) bb.expandByPoint(b.p);
        near.push({ ls: bs.map(b => b.tag), c: bb.getCenter(V(0, 0, 0)), r: Math.max(9, bb.getSize(V(0, 0, 0)).length() * 0.9) });
      }
    }
    let focusUnit = null, nf = 0;
    const proximity = cam => {
      if (nf++ % 6) return;
      for (const n of near) {
        const on = (n.unit && n.unit === focusUnit) || cam.position.distanceTo(n.c) < n.r;
        for (const l of n.ls) l.visible = on;
      }
    };
    let flowRate = 1;
    return {
      viewBounds: { hero: roomBox, fit: roomBox },
      setFocusUnit: id => { focusUnit = id; nf = 0; },
      group, bounds, units, consumers, plantUnits, air, parts, paths, plantModel, headers,
      explodeRoots: () => units.map(u => u.model.group),
      setFlow: on => { flowRate = on ? 1 : 0; },
      setFlowSpeed: k => { for (const f of flows) if (f.pr) f.pr.setSpeed(k * (f.speed ?? 1)); },
      update: (t, dt) => {
        proximity(viewer.camera);
        for (const u of units) u.model.update?.(t, dt * flowRate);
        for (const f of flows) { if (f.pr) f.pr.update(t, dt * flowRate); if (f.chev) f.chev.update(t, dt * flowRate); }
      },
      applyTheme: P => { for (const u of units) u.model.applyTheme?.(P); },
    };
  }

  return { build };
})();
