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
  const RETURN = Parts.RETURN;
  const ROW_GAP = 5.5, UNIT_GAP = 1.4, SOURCE = /chiller|boiler|heat_exchanger/;

  // Sealed concrete floor: a mottled texture with a saw-cut control joint round each 3 m panel (one repeat).
  let CONCRETE = null;
  function concrete(rx, rz) {
    if (!CONCRETE) {
      const c = document.createElement("canvas"), N = 256;
      c.width = c.height = N;
      const x = c.getContext("2d");
      x.fillStyle = "#77797d"; x.fillRect(0, 0, N, N);
      let s = 7;
      const rnd = () => (s = (s * 16807) % 2147483647) / 2147483647;
      for (let i = 0; i < 2600; i++) {  // mottling: soft blotches lighter and darker
        const v = 100 + Math.floor(rnd() * 40);
        x.fillStyle = `rgba(${v},${v + 2},${v + 5},${0.05 + rnd() * 0.08})`;
        const r = 2 + rnd() * 9;
        x.beginPath(); x.arc(rnd() * N, rnd() * N, r, 0, Math.PI * 2); x.fill();
      }
      x.strokeStyle = "rgba(30,32,36,0.75)"; x.lineWidth = 2;
      x.strokeRect(1, 1, N - 2, N - 2);
      CONCRETE = new THREE.CanvasTexture(c);
      CONCRETE.colorSpace = THREE.SRGBColorSpace;
      CONCRETE.wrapS = CONCRETE.wrapT = THREE.RepeatWrapping;
      CONCRETE.anisotropy = 4;
    }
    const t = CONCRETE.clone();
    t.repeat.set(rx, rz);
    t.needsUpdate = true;
    return t;
  }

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
      const g = Parts.pipeRun(pts, med, r, { color, arrow: 2.2 });
      g.userData.functional = true;
      // stands under the long horizontal runs, about every 3 m (a plant room's pipe supports)
      for (let i = 1; i < pts.length; i++) {
        const a = pts[i - 1], b = pts[i], len = a.distanceTo(b);
        if (Math.abs(a.y - b.y) > 0.01 || len < 2.5 || a.y > 7) continue;
        const tall = a.y > 2.2, n = Math.floor(len / (tall ? 6 : 3)), along = b.clone().sub(a).normalize();
        for (let k = 0; k <= n; k++) {
          const p = a.clone().lerp(b, (k + 0.5) / (n + 1));
          stands.add(tall ? rack(p, r, along) : Parts.pipeStand(p, r));
        }
      }
      const pr = Parts.particles(pts, color, { size: r * 0.42, spacing: r * 1.9 });
      pr.mesh.userData.functional = true;
      group.add(g, pr.mesh);
      flows.push({ pr, speed });
      if (name) { g.name = name; parts[name] = g; paths[name] = { pts, r }; }
      return { g, pr };
    };
    // An overhead run's support: a goalpost frame of two steel posts on base plates, a cross beam under the pipe and
    // a U-bolt round it (a pipe rack, as plant rooms carry their overhead mains).
    const RACK = new THREE.MeshStandardMaterial({ color: 0xa3a9b0, metalness: 0.55, roughness: 0.45 });  // galvanised
    function rack(p, r, along) {
      const g = new THREE.Group(), side = V(-along.z, 0, along.x), w = r + 0.45, yb = p.y - r - 0.02;
      for (const s of [-1, 1]) {
        const q = p.clone().addScaledVector(side, s * w);
        g.add(box(V(q.x - 0.06, 0, q.z - 0.06), V(q.x + 0.06, yb, q.z + 0.06), RACK));
        g.add(box(V(q.x - 0.15, 0, q.z - 0.15), V(q.x + 0.15, 0.025, q.z + 0.15), RACK));
      }
      const c0 = p.clone().addScaledVector(side, -w - 0.08), c1 = p.clone().addScaledVector(side, w + 0.08);
      g.add(box(V(Math.min(c0.x, c1.x) - 0.05, yb - 0.14, Math.min(c0.z, c1.z) - 0.05), V(Math.max(c0.x, c1.x) + 0.05, yb, Math.max(c0.z, c1.z) + 0.05), RACK));
      const ub = Parts.mesh(new THREE.TorusGeometry(r + 0.012, 0.012, 6, 20, Math.PI), MAT.trim);
      ub.position.set(p.x, yb + r + 0.02, p.z);
      ub.rotation.y = Math.atan2(along.x, along.z);
      g.add(ub);
      return g;
    }
    // A cap on a header's dead end: a blind flange.
    const cap = (p, dir, r) => {
      const f = Parts.mesh(new THREE.CylinderGeometry(r * 1.5, r * 1.5, 0.07, 24), MAT.flange);
      f.quaternion.setFromUnitVectors(V(0, 1, 0), dir);
      f.position.copy(p);
      group.add(f);
    };
    const header = (name, a, b, c, r, speed) => {
      pipe(name, [a, b], c, r, speed);
      const d = b.clone().sub(a).normalize();
      cap(a, d, r); cap(b, d, r);
    };
    // A branch from a port to a header at (y, z) running along x: out along the port, up or down, then along z.
    const branch = (port, y, hz) => {
      const a = port.p.clone().addScaledVector(port.dir, 0.35);
      const pts = [port.p.clone(), a, V(a.x, y, a.z)];
      if (Math.abs(a.z - hz) > 0.01) pts.push(V(a.x, y, hz));
      return port.into ? pts.reverse() : pts;  // water runs from the header into an inlet
    };
    // a branch with its isolation valve (butterfly, lever up) just off the unit's connection
    const BR = 0.12;
    const branchPipe = (port, y, hz, c, speed) => {
      const pts = branch(port, y, hz);
      pipe(null, pts, c, BR, speed);
      const p0 = port.p.clone(), p1 = pts[port.into ? pts.length - 2 : 1], vy = pts[port.into ? pts.length - 3 : 2];
      const vl = Parts.isoValve(BR);
      // on the riser off the connection when there is one (it is longer), else on the stub
      const onRiser = vy && Math.abs(vy.y - p1.y) > 0.6;
      const at = onRiser ? p1.clone().lerp(vy, Math.min(0.5, 0.45 / p1.distanceTo(vy))) : p0.clone().lerp(p1, 0.55);
      const dir = (onRiser ? vy.clone().sub(p1) : p1.clone().sub(p0)).normalize();
      vl.quaternion.setFromUnitVectors(V(1, 0, 0), dir);
      if (Math.abs(dir.y) > 0.7) vl.rotateX(Math.PI / 2);
      vl.position.copy(at);
      vl.userData.functional = true;
      group.add(vl);
      vl.scale.setScalar(1.4);
      // every branch valve tagged (the first on each unit in full): at plant scale the valve alone does not read
      const l = viewer.label(isoTagged.has(port.unit) ? "Iso" : "Isolation valve", "note");
      isoTagged.add(port.unit);
      l.position.copy(at).add(V(0, 0.45, 0.2));
      group.add(l);
    };
    const isoTagged = new Set();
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
      header(name, V(Math.min(...xs) - 0.4, y, hz), V(Math.max(...xs) + 0.4, y, hz), c, 0.18, 0.6);
      for (const p of from) branchPipe(p, y, hz, c);
      for (const p of to) branchPipe(p, y, hz, c);
      headers.push(name);
    });
    // Supply header behind the last row; return header in front of the first.
    const last = stages[stages.length - 1], first = stages[0];
    const supplyFrom = plantUnits.filter(u => u.stage === last).flatMap(outlets);
    const returnTo = plantUnits.filter(u => u.stage === first).flatMap(inlets);
    const sZ = rowZ[last] - (Math.max(...plantUnits.filter(u => u.stage === last).map(u => u.size.z)) / 2 + 2.2);
    const rZ = rowZ[first] + (Math.max(...plantUnits.filter(u => u.stage === first).map(u => u.size.z)) / 2 + 2.2);
    const sY = y0 + 0.5 * stages.length + 0.3, rY = Math.max(1.0, Math.min(...returnTo.map(p => p.p.y), 1.2));

    // Consumers stand to the right of the plant, in line with the back row; when the chillers are air-cooled (out in
    // a yard behind the plant room's back wall) in line with the front row, inside the room.
    const outdoors = u => u.template === "chiller" && u.payload.variant?.air_cooled;
    const yardRow = plantUnits.some(u => u.stage === last && outdoors(u));
    let cx = plantBox.max.x + 4.5;
    for (const u of consumers) {
      u.model.group.position.set(cx - u.local.min.x, 0, rowZ[yardRow ? first : last] - (u.local.min.z + u.local.max.z) / 2);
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
      header("supply_header", V(sx0, sY, sZ), V(sx1, sY, sZ), supplyColor, 0.18, 0.9);
      for (const p of supplyFrom) branchPipe(p, sY, sZ, supplyColor, 0.9);
    }
    if (returnTo.length) {
      header("return_header", V(rx1, rY, rZ), V(rx0, rY, rZ), returnColor, 0.18, 0.9);
      for (const p of returnTo) branchPipe(p, rY, rZ, returnColor, 0.9);
    }
    // Mains: supply from the header's end over to each consumer's supply connection (a riser down to it), return
    // from each consumer back over to the return header. Lanes are staggered so the mains never share a line.
    const mains = [];
    const cTop = consumers.reduce((m, u) => Math.max(m, new THREE.Box3().setFromObject(u.model.group).max.y), 0);
    supplyIn.forEach((p, i) => {
      const a = p.p.clone().addScaledVector(p.dir, 1.0 + 0.5 * i), y = Math.max(sY, cTop + 0.5) + 0.5 * i;
      const pts = [V(sx1, sY, sZ), V(a.x, y, sZ), V(a.x, y, a.z), V(a.x, a.y, a.z), p.p.clone()];
      if (y > sY + 0.01) pts.splice(1, 0, V(sx1 + 0.4, sY, sZ), V(sx1 + 0.4, y, sZ));
      mains.push(pipe(i ? `supply_main_${i}` : "supply_main", pts, supplyColor, 0.18, 1));
    });
    returnOut.forEach((p, i) => {
      const a = p.p.clone().addScaledVector(p.dir, 1.6 + 0.5 * i), y = rY + 0.45 * i;
      const pts = [p.p.clone(), V(a.x, a.y, a.z), V(a.x, y, a.z), V(a.x, y, rZ), V(rx1, y, rZ)];
      if (i) pts.push(V(rx1, rY, rZ));
      mains.push(pipe(i ? `return_main_${i}` : "return_main", pts, returnColor, 0.18, 1));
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
    const mainName = paths.supply_header ? "supply_header" : paths.supply_main ? "supply_main" : null;
    if (mainName) {  // flow meter: a spool with a transmitter head on the supply main
      const fm = new THREE.Group();
      const spool = Parts.mesh(new THREE.CylinderGeometry(0.24, 0.24, 0.5, 28), MAT.flange);
      spool.rotation.z = Math.PI / 2;
      fm.add(spool);
      fm.add(box(V(-0.12, 0.24, -0.1), V(0.12, 0.52, 0.1), new THREE.MeshStandardMaterial({ color: 0x2b6cb0, metalness: 0.3, roughness: 0.4 }), 0.03));
      fm.name = "flow_meter";
      fm.userData.functional = true;
      const at = mainName === "supply_header" ? 0.82 : 0.08, { dir } = along(mainName, at);
      fm.quaternion.setFromUnitVectors(V(1, 0, 0), dir.y > 0.7 || dir.y < -0.7 ? V(1, 0, 0) : dir);
      onPath(mainName, at, fm);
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
    if (paths.return_header) {  // air separator inline on the return header, its expansion tank beside it
      const TANK = new THREE.MeshStandardMaterial({ color: 0x8b2f2f, metalness: 0.35, roughness: 0.5 });
      const ET = new THREE.MeshStandardMaterial({ color: 0xd9dbde, metalness: 0.3, roughness: 0.45 });
      const xs = rx1 - 1.3, h = 1.3;
      const sep = new THREE.Group();
      sep.name = "air_separator";
      sep.add(Parts.mesh(new THREE.CylinderGeometry(0.3, 0.3, h, 28), TANK).translateY(rY));
      for (const s of [-1, 1]) {
        const cap = Parts.mesh(new THREE.SphereGeometry(0.3, 24, 12, 0, Math.PI * 2, 0, Math.PI / 2), TANK);
        cap.position.y = rY + s * h / 2; cap.scale.y = 0.45 * s;
        sep.add(cap);
      }
      for (const s of [-1, 1]) sep.add(box(V(s * 0.24 - 0.03, 0, -0.03), V(s * 0.24 + 0.03, rY - h / 2 + 0.05, 0.03), MAT.frame));  // legs
      sep.add(Parts.mesh(new THREE.CylinderGeometry(0.04, 0.04, 0.18, 10), MAT.trim).translateY(rY + h / 2 + 0.2));  // air vent
      sep.position.set(xs, 0, rZ);
      sep.userData.functional = true;
      group.add(sep);
      const et = new THREE.Group();
      et.name = "expansion_tank";
      et.add(Parts.mesh(new THREE.CylinderGeometry(0.33, 0.33, 0.9, 28), ET).translateY(0.65));
      for (const s of [-1, 1]) { const c = Parts.mesh(new THREE.SphereGeometry(0.33, 24, 12, 0, Math.PI * 2, 0, Math.PI / 2), ET); c.position.y = 0.65 + s * 0.45; c.scale.y = 0.4 * s; et.add(c); }
      et.add(Parts.mesh(new THREE.CylinderGeometry(0.3, 0.34, 0.2, 24), MAT.frame).translateY(0.1));  // base ring
      et.position.set(xs + 1.0, 0, rZ + 0.9);
      et.userData.functional = true;
      group.add(et);
      for (const [o, t, p] of [[sep, "Air separator", V(-0.5, rY + h / 2 + 0.6, 0)], [et, "Expansion tank", V(0.5, 1.5, 0.2)]]) {
        const l = viewer.label(t, "note");
        l.position.copy(p);
        o.add(l);
      }
      // the tank's line from the separator's bottom
      group.add(Parts.pipeRun([V(xs, rY - h / 2 - 0.1, rZ), V(xs, 0.3, rZ), V(xs, 0.3, rZ + 0.9), V(xs + 0.67, 0.3, rZ + 0.9)], med, 0.035, { markers: false, flanges: false, color: returnColor }));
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
    for (const u of plantUnits) {  // each pump's discharge check valve, tagged so it reads at plant scale
      const cv = u.template === "pump" && u.model.group.getObjectByName("check_valve");
      if (!cv) continue;
      const l = viewer.label("Check valve", "note");
      l.position.copy(cv.getWorldPosition(V(0, 0, 0))).add(V(0, 0.35, 0.25));
      group.add(l);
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
      } else {
        // the source has no bypass point: a minimum-flow bypass is typical (G36), so it is drawn from the supply
        // header over to the return header with its valve, and the page's source note lists it as assumed
        const xb = plantBox.max.x + 1.2;
        pipe(null, [V(xb, sY, sZ), V(xb, sY, rZ - 0.6), V(xb, rY, rZ - 0.6), V(xb, rY, rZ)], supplyColor, 0.1, 0.3);
        const vl = Parts.valve(0.2, MAT.flange);
        vl.name = "bypass_valve";
        vl.position.set(xb, (sY + rY) / 2, rZ - 0.6);
        vl.rotation.z = Math.PI / 2;
        vl.scale.setScalar(2.2);
        vl.userData.functional = true;
        group.add(vl);
        parts.bypass_valve = vl;
        const l = viewer.label("Bypass · assumed", "note");
        l.position.set(xb + 0.3, (sY + rY) / 2 + 0.4, rZ - 0.4);
        group.add(l);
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
      const boxes = [], per = new Map(), rods = [];
      floors.forEach(f => per.set(f, a.terminals.filter(t => (t.floor || "—") === f)));
      const maxN = Math.max(...[...per.values()].map(v => Math.ceil(v.length / 2)));
      const pitch = 1.55, z0 = top.z - 1.4, trunkLen = maxN * pitch + 1.0;
      const SLAB = new THREE.MeshStandardMaterial({ color: 0x9aa3ad, transparent: true, opacity: 0.09, depthWrite: false, roughness: 0.9 });
      const CUT = new THREE.MeshStandardMaterial({ color: 0x8e9095, roughness: 0.92 });
      floors.forEach((f, k) => {
        const y = base + H * k, ts = per.get(f);
        // the ductwork and terminals ride in the ceiling space: they hang from the slab of the floor above (its
        // underside at y + 0.75), drawn as a section: a faint top so the floor shows through, a solid cut edge
        const xa = X - 3.4, xb = X + 3.4, za = z0 - trunkLen - 0.6, zb = top.z + 1.0, yd = y + 0.75, T = 0.18;
        const slab = box(V(xa, yd, za), V(xb, yd + T, zb), SLAB);
        slab.castShadow = false;
        slab.userData.keep = true;  // already faint: X-ray leaves it as it is
        g.add(slab);
        for (const [p0, p1] of [[V(xa, yd, za), V(xb, yd + T, za + 0.05)], [V(xa, yd, zb - 0.05), V(xb, yd + T, zb)],
                                [V(xa, yd, za), V(xa + 0.05, yd + T, zb)], [V(xb - 0.05, yd, za), V(xb, yd + T, zb)]]) {
          const e = box(p0, p1, CUT);
          e.castShadow = false;
          g.add(e);
        }
        // the floor's edge beams under the slab (a steel frame)
        for (const [p0, p1] of [[V(xa, yd - 0.3, za), V(xb, yd, za + 0.15)], [V(xa, yd - 0.3, zb - 0.15), V(xb, yd, zb)],
                                [V(xa, yd - 0.3, za), V(xa + 0.15, yd, zb)], [V(xb - 0.15, yd - 0.3, za), V(xb, yd, zb)]])
          g.add(box(p0, p1, MAT.frame));
        // trunk hangers: a pair of rods every 1.5 m
        for (let zz = top.z - 1.0; zz > z0 - trunkLen + 0.2; zz -= 1.5) for (const s of [-1, 1]) rods.push([V(X + s * 0.5, y + 0.35, zz), yd]);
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
          for (const dx of [-0.42, 0.42]) rods.push([V(X + side * 2.2 + dx, y + 0.25, z), yd]);  // the box's two hangers
        });
      });
      // steel columns at the floors' corners, from the plant room floor up to the top floor's edge beam
      {
        const xa = X - 3.4, xb = X + 3.4, za = z0 - trunkLen - 0.6, zb = top.z + 1.0, yTop = base + H * (floors.length - 1) + 0.75;
        for (const [x, z] of [[xa, za], [xb, za], [xa, zb], [xb, zb], [xa, (za + zb) / 2], [xb, (za + zb) / 2]]) {
          g.add(box(V(x - 0.1, 0, z - 0.1), V(x + 0.1, yTop, z + 0.1), MAT.frame));
          g.add(box(V(x - 0.2, 0, z - 0.2), V(x + 0.2, 0.03, z + 0.2), MAT.frame));  // base plate
        }
      }
      {  // threaded hanger rods, instanced
        const im = new THREE.InstancedMesh(new THREE.CylinderGeometry(0.012, 0.012, 1, 6), MAT.trim, rods.length), m4 = new THREE.Matrix4();
        rods.forEach(([p, yd], i) => { const h = yd - p.y; im.setMatrixAt(i, m4.compose(V(p.x, p.y + h / 2, p.z), new THREE.Quaternion(), V(1, h, 1))); });
        im.castShadow = false;
        g.add(im);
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
      g.visible = false;  // shown by the Air side view (showAir)
      group.add(g);
      // in the plant view: the AHU's supply duct rises out of the plant room (cut at the top, as in a section)
      const stub = new THREE.Group(), yc = top.y + 2.3;
      stub.name = `air_stub:${a.ahu}`;
      stub.userData.noExplode = true;
      stub.add(Parts.duct(V(X, top.y - 0.2, top.z), V(X, yc + 0.5, top.z), 1.2, 1.4));
      const sl = viewer.label(`Supply air up to ${floors.length > 1 ? `${floors[0]}–${floors[floors.length - 1]}` : floors[0]} · ${boxes.length} terminals`, "note");
      sl.position.set(X + 1.2, yc - 1.0, top.z + 1.0);
      stub.add(sl);
      group.add(stub);
      return { a, u, g, stub, boxes, body, strip, floors };
    }

    group.add(stands);
    // the plant room floor: a concrete slab under the plant and its consumers
    group.updateMatrixWorld(true);
    const room = new THREE.Box3();
    for (const u of units) room.expandByObject(u.model.group);
    for (const n of ["supply_header", "return_header"]) if (parts[n]) room.expandByObject(parts[n]);
    if (!room.isEmpty()) {
      // a thick slab with a lighter chamfered edge, so it reads as a floor with depth, not a sheet in the void
      // air-cooled chillers stand outdoors, in a gravel equipment yard behind the plant room's back wall. The room's
      // walls (back and sides) are cut low, as in a section; its front is open to the viewer.
      const M = 0.9, yardUnits = plantUnits.filter(outdoors);
      const yard = yardUnits.length ? new THREE.Box3() : null;
      for (const u of yardUnits) yard.expandByObject(u.model.group);
      const z0 = room.min.z - M, zw = yard && yard.max.z + 0.9, WT = 0.3, rx0 = room.min.x - M, rx1 = room.max.x + M, zf = room.max.z + M;
      const FLOOR = new THREE.MeshStandardMaterial({ color: 0x75777b, roughness: 0.95, metalness: 0 });
      const slabs = new THREE.Group();
      slabs.name = "floor_slab";
      slabs.userData.noExplode = true;
      const slab = (a, b) => {  // a concrete slab piece, its texture one repeat per 3 m panel
        const m = FLOOR.clone();
        m.map = concrete((b.x - a.x) / 3, (b.z - a.z) / 3);
        const sl = box(V(a.x, -0.3, a.z), V(b.x, 0, b.z), m, 0.04);
        sl.castShadow = false; sl.userData.keep = true;
        slabs.add(sl);
      };
      slab(V(rx0, 0, yard ? zw + WT : z0), V(rx1, 0, zf));
      group.add(slabs);
      if (yard) {
        const yg = new THREE.Group();
        yg.name = "equipment_yard";
        yg.userData.noExplode = true;
        const gravel = box(V(Math.min(rx0, yard.min.x - 1.5), -0.06, z0), V(Math.max(yard.max.x + 1.5, rx0 + 4), 0.0, zw),
                           new THREE.MeshStandardMaterial({ color: 0x6f6d66, roughness: 1, metalness: 0 }));
        gravel.castShadow = false; gravel.receiveShadow = true;
        yg.add(gravel);
        const WALLM = new THREE.MeshStandardMaterial({ color: 0xb9b2a5, roughness: 0.9 }), CUTM = new THREE.MeshStandardMaterial({ color: 0x3b3d41, roughness: 0.9 });
        const H = 1.4;
        const wall = (a, b) => {  // a wall from a to b (min / max corners at the floor), cut at H
          yg.add(box(a, V(b.x, H, b.z), WALLM, 0.01));
          yg.add(box(V(a.x - 0.002, H, a.z - 0.002), V(b.x + 0.002, H + 0.02, b.z + 0.002), CUTM));
        };
        wall(V(rx0 - WT, -0.3, zw), V(rx1 + WT, 0, zw + WT));  // back wall: the yard beyond it
        wall(V(rx0 - WT, -0.3, zw + WT), V(rx0, 0, zf));       // side walls
        wall(V(rx1, -0.3, zw + WT), V(rx1 + WT, 0, zf));
        group.add(yg);
        // the two sides of the back wall, named: the chillers' yard is outdoors (the source says air-cooled)
        for (const [t, z] of [["Outdoors · equipment yard (air-cooled chillers)", (z0 + zw) / 2], ["Plant room (indoors)", zw + 1.6]]) {
          const l = viewer.label(t, "note");
          l.position.set(rx0 + 0.6, 0.3, z);
          group.add(l);
        }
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
    const showAir = on => { for (const a of air) { a.g.visible = !!on; a.stub.visible = !on; } };
    return {
      showAir, explodeScale: 1.8,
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
