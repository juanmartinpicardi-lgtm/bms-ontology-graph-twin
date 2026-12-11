// Shared pieces of the equipment library's families (coil.js, lab.js, humidifier.js, drive.js, specialties.js), on
// top of Parts and Plant.kit: a rectangular duct whose front wall is a cover (closed in the normal view, see-through
// in X-ray), a round duct the same way, a duct registered as an anchor path, a point's simulated value by slot role,
// and air streams that follow the theme.
const LibParts = (() => {
  const { V, MAT, box } = Parts;

  // Rectangular duct along x from x0 to x1, centred on (yc, zc): w across (z), h high. The front wall (+z, towards
  // the hero camera) is a cover, so X-ray and the cut-away show the inside. TDC flanges at the ends.
  function duct(x0, x1, yc, w, h, { zc = 0, t = 0.03, flanges = [true, true] } = {}) {
    const g = new THREE.Group(), y0 = yc - h / 2, y1 = yc + h / 2, z0 = zc - w / 2, z1 = zc + w / 2;
    g.add(box(V(x0, y0, z0), V(x1, y0 + t, z1), MAT.duct), box(V(x0, y1 - t, z0), V(x1, y1, z1), MAT.duct),
          box(V(x0, y0, z0), V(x1, y1, z0 + t), MAT.duct));
    const inner = box(V(x0, y0 + t, z0 + t), V(x1, y1 - t, z0 + t + 0.004), MAT.ductIn);
    inner.castShadow = false;
    g.add(inner);
    g.add(Parts.cover(box(V(x0, y0, z1 - t), V(x1, y1, z1), MAT.duct)));
    const f = 0.04, k = 0.025;
    [x0, x1].forEach((x, i) => {
      if (!flanges[i]) return;
      for (const s of [-1, 1]) {
        g.add(box(V(x - k / 2, s > 0 ? y1 : y0 - f, z0 - f), V(x + k / 2, s > 0 ? y1 + f : y0, z1 + f), MAT.flange));
        g.add(box(V(x - k / 2, y0, s > 0 ? z1 : z0 - f), V(x + k / 2, y1, s > 0 ? z1 + f : z0), MAT.flange));
      }
    });
    return g;
  }

  // Round duct (spiral seam) along x from x0 to x1 at (y, z), radius r: the back half solid, the front half a cover.
  function roundDuct(x0, x1, y, z, r, { mat = MAT.duct, seams = true } = {}) {
    const g = new THREE.Group(), len = x1 - x0;
    const back = Parts.mesh(new THREE.CylinderGeometry(r, r, len, 40, 1, true, Math.PI / 2, Math.PI), mat);
    const front = Parts.mesh(new THREE.CylinderGeometry(r, r, len, 40, 1, true, -Math.PI / 2, Math.PI), mat);
    for (const m of [back, front]) { m.rotation.z = -Math.PI / 2; m.position.set((x0 + x1) / 2, y, z); m.material = mat.clone(); m.material.side = THREE.DoubleSide; }
    g.add(back, Parts.cover(front));
    if (seams) for (let x = x0 + 0.12; x < x1 - 0.05; x += 0.16) {  // spiral lock seams
      const s = Parts.mesh(new THREE.TorusGeometry(r + 0.004, 0.006, 4, 40), MAT.seam, { cast: false });
      s.rotation.y = Math.PI / 2; s.rotation.x = 0.08; s.position.set(x, y, z);
      g.add(s);
    }
    for (const x of [x0, x1]) {  // slip couplings / band clamps
      const c = Parts.mesh(new THREE.TorusGeometry(r + 0.008, 0.014, 6, 40), MAT.flange);
      c.rotation.y = Math.PI / 2; c.position.set(x, y, z);
      g.add(c);
    }
    return g;
  }

  // The simulated value of the first point in a slot (null when the slot is empty or not simulated yet).
  function slotValue(data, s, role) {
    const slot = (data.slots || []).find(x => x.role === role);
    const id = slot?.points?.[0];
    return id != null && s?.values?.[id] ? s.values[id].value : null;
  }

  // Air streams in the theme's air colours (supply, return, outside, mixed): chevrons along a polyline.
  function streams(K, viewer) {
    const list = [];
    const add = (key, pts, opts) => {
      const f = Parts.flow(pts, viewer.theme().air[key], opts);
      f.key = key;
      list.push(f);
      K.group.add(f.mesh);
      return f;
    };
    return { list, add, update: (t, dt) => list.forEach(f => f.update(t, dt)),
             set: (on, speed = 1) => list.forEach(f => { f.setSpeed(on ? speed : 0); f.setActive(on); }),
             theme: P => list.forEach(f => f.setColor(P.air[f.key])) };
  }

  // A thin straight rod (capillary, tie rod, wire) from a to b.
  function rod(a, b, r, mat) {
    const len = a.distanceTo(b), m = Parts.mesh(new THREE.CylinderGeometry(r, r, len, 8), mat);
    m.position.copy(a).add(b).multiplyScalar(0.5);
    m.quaternion.setFromUnitVectors(V(0, 1, 0), b.clone().sub(a).normalize());
    return m;
  }

  // A small control enclosure (w x h x d) with a lit display and a status lamp, facing +z.
  function enclosure(w, h, d, { color = 0xd3d6da, screen = true } = {}) {
    const g = new THREE.Group();
    g.add(box(V(-w / 2, -h / 2, -d / 2), V(w / 2, h / 2, d / 2), new THREE.MeshStandardMaterial({ color, roughness: 0.5, metalness: 0.15 }), Math.min(0.02, d / 4)));
    if (screen) g.add(box(V(-w * 0.32, h * 0.05, d / 2 - 0.004), V(w * 0.32, h * 0.36, d / 2 + 0.004), Parts.C.screen));
    const l = Plant.lamp(Math.min(0.025, w * 0.08));
    l.position.set(w * 0.3, -h * 0.28, d / 2 + 0.012);
    g.add(l);
    g.userData.lamp = l;
    return g;
  }

  return { duct, roundDuct, slotValue, streams, rod, enclosure };
})();
