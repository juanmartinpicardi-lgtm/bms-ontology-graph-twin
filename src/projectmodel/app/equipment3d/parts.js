// Shared parts, drawn in code: panels, ducts, flanges and flow arrows. Units are metres; x runs with the
// air through the unit, y is up, z points at the viewer (the cut-away side).
const Parts = (() => {
  const V = (x, y, z) => new THREE.Vector3(x, y, z);

  // Sheet-metal finishes. Casing skin darker than its liner, so the cut-away reads as a box with depth.
  const MAT = {
    skin:  new THREE.MeshStandardMaterial({ color: 0x8a8f96, metalness: 0.5, roughness: 0.42 }),  // painted galvanised
    liner: new THREE.MeshStandardMaterial({ color: 0x80838a, metalness: 0.3, roughness: 0.6 }),
    trim:  new THREE.MeshStandardMaterial({ color: 0xb4b7bb, metalness: 0.7, roughness: 0.32 }),
    frame: new THREE.MeshStandardMaterial({ color: 0x2c2e32, metalness: 0.5, roughness: 0.5 }),
    seam:  new THREE.MeshStandardMaterial({ color: 0x4a4d52, metalness: 0.3, roughness: 0.7 }),
    duct:  new THREE.MeshStandardMaterial({ color: 0x80838a, metalness: 0.55, roughness: 0.42 }),
    ductIn: new THREE.MeshStandardMaterial({ color: 0x5d6065, metalness: 0.4, roughness: 0.6, side: THREE.DoubleSide }),
    flange: new THREE.MeshStandardMaterial({ color: 0x74777c, metalness: 0.6, roughness: 0.38 }),
    glass: new THREE.MeshPhysicalMaterial({ color: 0x9aa3ad, metalness: 0.1, roughness: 0.15, transparent: true,
                                            opacity: 0.18, depthWrite: false, side: THREE.DoubleSide }),
  };

  function mesh(geo, mat, { cast = true, receive = true } = {}) {
    const m = new THREE.Mesh(geo, mat);
    m.castShadow = cast;
    m.receiveShadow = receive;
    return m;
  }

  // Axis-aligned box from its min and max corners; rounded edges when `r` > 0 (bevelled panels).
  function box(min, max, mat, r = 0) {
    const s = max.clone().sub(min);
    const geo = r > 0 ? new RoundedBoxGeometry(s.x, s.y, s.z, 2, Math.min(r, s.x / 2, s.y / 2, s.z / 2))
                      : new THREE.BoxGeometry(s.x, s.y, s.z);
    const m = mesh(geo, mat);
    m.position.copy(min).add(max).multiplyScalar(0.5);
    return m;
  }

  // Rectangular duct between two points on one axis. `w` is its size on the first other axis (z for a horizontal
  // duct, x for a vertical one), `h` on the second (y, or z). Open ends show the wall thickness; flanges at both.
  function duct(a, b, w, h, { t = 0.04, flanges = true, capA = false, capB = false, name } = {}) {
    const g = new THREE.Group();
    g.name = name || "";
    const d = b.clone().sub(a), axis = Math.abs(d.x) > 1e-6 ? "x" : Math.abs(d.y) > 1e-6 ? "y" : "z";
    const [u, v] = { x: ["z", "y"], y: ["x", "z"], z: ["x", "y"] }[axis];
    const lo = a[axis] < b[axis] ? a : b, hi = a[axis] < b[axis] ? b : a;
    const c = a.clone().add(b).multiplyScalar(0.5);
    const wall = (du, dv, su, sv, mat) => {
      const min = c.clone(), max = c.clone();
      min[axis] = lo[axis]; max[axis] = hi[axis];
      min[u] += du - su / 2; max[u] += du + su / 2;
      min[v] += dv - sv / 2; max[v] += dv + sv / 2;
      return box(min, max, mat);
    };
    for (const s of [-1, 1]) {
      g.add(wall(s * (w / 2 - t / 2), 0, t, h, MAT.duct));
      g.add(wall(0, s * (h / 2 - t / 2), w - 2 * t, t, MAT.duct));
    }
    const ring = (p) => {
      const f = 0.05, k = 0.035;
      for (const s of [-1, 1]) {
        for (const [du, dv, su, sv] of [[s * (w / 2 + f / 2), 0, f, h + 2 * f], [0, s * (h / 2 + f / 2), w, f]]) {
          const min = p.clone(), max = p.clone();
          min[axis] -= k / 2; max[axis] += k / 2;
          min[u] += du - su / 2; max[u] += du + su / 2;
          min[v] += dv - sv / 2; max[v] += dv + sv / 2;
          g.add(box(min, max, MAT.flange));
        }
      }
    };
    if (flanges) { ring(lo); ring(hi); }
    const cap = p => {
      const min = p.clone(), max = p.clone();
      min[axis] -= t / 2; max[axis] += t / 2;
      min[u] -= w / 2; max[u] += w / 2;
      min[v] -= h / 2; max[v] += h / 2;
      g.add(box(min, max, MAT.duct));
    };
    if (capA) cap(a);
    if (capB) cap(b);
    return g;
  }

  // Closed box where ducts meet (a mitred elbow or tee seen from outside).
  function joint(center, sx, sy, sz, name) {
    const m = box(center.clone().sub(V(sx / 2, sy / 2, sz / 2)), center.clone().add(V(sx / 2, sy / 2, sz / 2)), MAT.duct, 0.03);
    m.name = name || "";
    return m;
  }

  // Flow arrows: chevrons that scroll along a polyline, lying in the plane whose normal is `normal`.
  const CHEVRON = (() => {
    const s = new THREE.Shape();
    s.moveTo(-0.07, 0.16); s.lineTo(0.09, 0); s.lineTo(-0.07, -0.16);
    s.lineTo(-0.15, -0.16); s.lineTo(0.01, 0); s.lineTo(-0.15, 0.16); s.closePath();
    return new THREE.ExtrudeGeometry(s, { depth: 0.012, bevelEnabled: false });
  })();

  function flow(points, color, { normal = V(0, 0, 1), spacing = 0.42, speed = 0.9, size = 1, groups = 3, gap = 0.16 } = {}) {
    const pts = points.map(p => p.clone()), seg = [];
    let L = 0;
    for (let i = 1; i < pts.length; i++) {
      const len = pts[i].distanceTo(pts[i - 1]);
      seg.push({ a: pts[i - 1], dir: pts[i].clone().sub(pts[i - 1]).normalize(), s0: L, len });
      L += len;
    }
    // Chevrons come in small trains (">>>" as in BAS graphics), one train every `spacing * groups + gap`.
    const pitch = groups * gap + spacing;
    const trains = Math.max(1, Math.floor(L / pitch)), count = trains * groups;
    const mat = new THREE.MeshStandardMaterial({ color, emissive: color, emissiveIntensity: 1.15, roughness: 0.5,
                                                 metalness: 0, transparent: true });
    const inst = new THREE.InstancedMesh(CHEVRON, mat, count);
    inst.frustumCulled = false;
    const m = new THREE.Matrix4(), q = new THREE.Quaternion(), sc = V(1, 1, 1), basis = new THREE.Matrix4();
    let rate = speed;
    function at(s) {
      s = ((s % L) + L) % L;
      const k = seg.find(k => s <= k.s0 + k.len) || seg[seg.length - 1];
      return { p: k.a.clone().addScaledVector(k.dir, s - k.s0), dir: k.dir };
    }
    let phase = 0;
    function update(t, dt) {
      phase += dt * rate;
      for (let i = 0; i < count; i++) {
        const train = Math.floor(i / groups), j = i % groups;
        const s = train * (L / trains) + j * gap + phase;
        const { p, dir } = at(s);
        const y = normal.clone().cross(dir).normalize();
        basis.makeBasis(dir, y, normal);
        q.setFromRotationMatrix(basis);
        const u = ((s % L) + L) % L, fade = Math.min(1, u / 0.35, (L - u) / 0.35);
        sc.setScalar(size * Math.max(0.001, fade));
        m.compose(p, q, sc);
        inst.setMatrixAt(i, m);
      }
      inst.instanceMatrix.needsUpdate = true;
    }
    update(0, 0);
    return { mesh: inst, update, setColor: c => { mat.color.set(c); mat.emissive.set(c); },
             setSpeed: r => { rate = r; },
             // a stopped stream stays in place, dimmed, so the path still reads
             setActive: on => { mat.opacity = on ? 1 : 0.22; mat.emissiveIntensity = on ? 1.15 : 0.15; } };
  }

  // --- components ------------------------------------------------------------------------------------
  // Each builder returns a Group centred on its own origin; x is the airflow direction.

  // Filter media: a canvas-generated fibre texture (no asset file), tinted per filter.
  const FIBRE = (() => {
    const c = document.createElement("canvas");
    c.width = c.height = 256;
    const g = c.getContext("2d");
    g.fillStyle = "#cfcfcf";
    g.fillRect(0, 0, 256, 256);
    let seed = 7;
    const rnd = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
    for (let i = 0; i < 2600; i++) {
      const x = rnd() * 256, y = rnd() * 256, a = rnd() * Math.PI, l = 4 + rnd() * 14, v = 150 + rnd() * 105;
      g.strokeStyle = `rgba(${v},${v},${v},${0.25 + rnd() * 0.4})`;
      g.lineWidth = 0.6 + rnd();
      g.beginPath(); g.moveTo(x, y); g.lineTo(x + Math.cos(a) * l, y + Math.sin(a) * l); g.stroke();
    }
    const t = new THREE.CanvasTexture(c);
    t.wrapS = t.wrapT = THREE.RepeatWrapping;
    t.colorSpace = THREE.SRGBColorSpace;
    return t;
  })();
  const media = (color, repeat) => {
    const map = FIBRE.clone();
    map.repeat.set(...repeat);
    map.needsUpdate = true;
    return new THREE.MeshStandardMaterial({ color, map, roughness: 0.95, metalness: 0, side: THREE.DoubleSide });
  };
  const C = {
    copper: new THREE.MeshStandardMaterial({ color: 0xc27a43, metalness: 0.9, roughness: 0.28 }),
    brass:  new THREE.MeshStandardMaterial({ color: 0xc9a443, metalness: 0.9, roughness: 0.3 }),
    fin:    new THREE.MeshStandardMaterial({ color: 0xc4c9cf, metalness: 0.85, roughness: 0.32 }),
    actuator: new THREE.MeshStandardMaterial({ color: 0x2b2d31, metalness: 0.2, roughness: 0.55 }),
    sensor: new THREE.MeshStandardMaterial({ color: 0xe9ebee, metalness: 0.05, roughness: 0.45 }),
    blade:  new THREE.MeshStandardMaterial({ color: 0xa7abb1, metalness: 0.75, roughness: 0.3 }),
    wheel:  new THREE.MeshStandardMaterial({ color: 0x23262a, metalness: 0.6, roughness: 0.4 }),
    screen: new THREE.MeshStandardMaterial({ color: 0x0b1a2a, emissive: 0x1c6fd1, emissiveIntensity: 0.6, roughness: 0.3 }),
    // expected but not in the source: translucent blue, so it reads as "should be here" against the metal
    ghost:  new THREE.MeshStandardMaterial({ color: 0x8fb8e8, emissive: 0x2f6fc0, emissiveIntensity: 0.45, transparent: true,
                                             opacity: 0.5, depthWrite: false }),
  };
  const MEDIUM = { chilled_water: 0x2f80d8, hot_water: 0xd6493f, condenser_water: 0x2fb39c };
  // The water coming back, in a hue clearly apart from its supply (and from the yellow gas train): chilled water
  // return green, hot water return orange. One table for the equipment views, the plant and the legends.
  const RETURN = { chilled_water: 0x35b97c, hot_water: 0xe8772e, condenser_water: 0x8fe0cf, water: 0xb8c2cc };

  function frameAround(g, w, h, d, t = 0.05) {  // rectangular frame in the y-z plane: h along y, d along z
    for (const s of [-1, 1]) {
      g.add(box(V(-w / 2, s * h / 2 - t / 2, -d / 2), V(w / 2, s * h / 2 + t / 2, d / 2), MAT.frame));
      g.add(box(V(-w / 2, -h / 2, s * d / 2 - t / 2), V(w / 2, h / 2, s * d / 2 + t / 2), MAT.frame));
    }
  }

  // Pleated panel filter: the media folds in a zigzag up the face (horizontal pleats), so the cut-away edge shows
  // the pleat profile. Frame top, bottom and back only: the front post is cut away with the casing.
  function pleatedFilter(h, d, { depth = 0.2, pitch = 0.09, color = 0xd9c07a } = {}) {
    const g = new THREE.Group(), n = Math.round(h / pitch) * 2, pos = [], uv = [], idx = [];
    for (let i = 0; i <= n; i++) {
      const y = -h / 2 + (i / n) * h, x = (i % 2 ? 1 : -1) * depth / 2;
      for (const z of [-d / 2, d / 2]) { pos.push(x, y, z); uv.push((z + d / 2) / d * 6, i / n * 8); }
      if (i) { const k = 2 * i; idx.push(k - 2, k, k - 1, k - 1, k, k + 1); }
    }
    const geo = new THREE.BufferGeometry();
    geo.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3));
    geo.setAttribute("uv", new THREE.Float32BufferAttribute(uv, 2));
    geo.setIndex(idx);
    geo.computeVertexNormals();
    g.add(mesh(geo, media(color, [1, 1])));
    const w = depth + 0.06, t = 0.05;
    for (const s of [-1, 1]) g.add(box(V(-w / 2, s * h / 2 - t / 2, -d / 2), V(w / 2, s * h / 2 + t / 2, d / 2), MAT.frame));
    g.add(box(V(-w / 2, -h / 2, -d / 2 - t / 2), V(w / 2, h / 2, -d / 2 + t / 2), MAT.frame));
    return g;
  }

  // Bag filter: a header frame with pockets reaching downstream (lathe profiles, flattened), stacked up the face
  // so their tapered profiles read from the cut-away side.
  function bagFilter(h, d, { length = 1.0, pockets = 6, color = 0xd98a35 } = {}) {
    const g = new THREE.Group(), pw = h / pockets;
    const prof = [];
    for (let i = 0; i <= 16; i++) {
      const u = i / 16, r = u < 0.92 ? 1 - 0.28 * u : (1 - 0.28 * 0.92) * Math.sqrt(Math.max(0, 1 - ((u - 0.92) / 0.08) ** 2));
      prof.push(new THREE.Vector2(Math.max(r, 0.001), u * length));
    }
    const geo = new THREE.LatheGeometry(prof, 24);
    const mat = media(color, [3, 2]);
    for (let i = 0; i < pockets; i++) {
      const p = mesh(geo, mat);
      p.rotation.z = -Math.PI / 2;               // lathe axis y -> +x (downstream)
      p.scale.set(pw / 2 * 0.84, 1, d / 2 * 0.96);  // flat and as wide as the unit
      p.position.set(0.04, -h / 2 + pw * (i + 0.5), 0);
      g.add(p);
    }
    frameAround(g, 0.08, h, d, 0.07);
    return g;
  }

  // Finned coil: a fin pack (instanced plates parallel to the airflow), copper U-bends and headers on the front
  // end, supply / return stubs coloured by medium. `stub` is where the pipes leave the unit (in coil coordinates).
  function coil(h, d, { thick = 0.34, medium = "chilled_water", pitch = 0.05, stubs = true } = {}) {
    const g = new THREE.Group();
    const nf = Math.floor(d / pitch), fin = new THREE.BoxGeometry(thick, h, 0.01);
    const fins = new THREE.InstancedMesh(fin, C.fin, nf), m = new THREE.Matrix4();
    for (let i = 0; i < nf; i++) fins.setMatrixAt(i, m.makeTranslation(0, 0, -d / 2 + (i + 0.5) * pitch));
    fins.castShadow = fins.receiveShadow = true;
    g.add(fins);
    // tube sheet at both ends, U-bends on the front end
    for (const s of [-1, 1]) g.add(box(V(-thick / 2 - 0.02, -h / 2, s * d / 2 - 0.02), V(thick / 2 + 0.02, h / 2, s * d / 2 + 0.02), MAT.liner));
    const rows = Math.floor(h / 0.13), bend = new THREE.TorusGeometry(thick * 0.3, 0.017, 8, 16, Math.PI);
    const bends = new THREE.InstancedMesh(bend, C.copper, rows), q = new THREE.Quaternion().setFromEuler(new THREE.Euler(Math.PI / 2, 0, 0));
    // one row (a short coil) sits mid-height; never divide by rows - 1 = 0, which puts NaN in the scene bounds
    for (let i = 0; i < rows; i++) bends.setMatrixAt(i, m.compose(V(0, rows > 1 ? -h / 2 + 0.09 + i * (h - 0.18) / (rows - 1) : 0, d / 2 + 0.02), q, V(1, 1, 1)));
    g.add(bends);
    const pipe = (a, b, r, mat) => {
      const len = a.distanceTo(b), c = new THREE.Mesh(new THREE.CylinderGeometry(r, r, len, 16), mat);
      c.position.copy(a).add(b).multiplyScalar(0.5);
      c.quaternion.setFromUnitVectors(V(0, 1, 0), b.clone().sub(a).normalize());
      c.castShadow = true;
      return c;
    };
    const hz = d / 2 + 0.12, med = new THREE.MeshStandardMaterial({ color: MEDIUM[medium] ?? 0x888888, metalness: 0.2, roughness: 0.5 });
    const ends = {};
    // counterflow: the supply enters on the air-leaving face (+x, air runs along +x), the return leaves on the
    // air-entering face
    for (const [k, x] of [["supply", thick * 0.3], ["return", -thick * 0.3]]) {
      g.add(pipe(V(x, -h / 2 + 0.05, hz), V(x, h / 2 - 0.05, hz), 0.04, C.copper));       // header
      const y = k === "supply" ? -h / 2 + 0.12 : -h / 2 + 0.32;
      if (stubs) g.add(pipe(V(x, y, hz), V(x, y, hz + 0.55), 0.05, med));                  // stub, insulated colour
      ends[k] = V(x, y, hz + 0.55);
    }
    g.userData.stubs = ends;
    g.userData.pipe = pipe;
    g.userData.medium = med;
    return g;
  }

  // Two-way valve with actuator; the indicator needle shows the command (0-1).
  function valve(command = 0.5, medMat) {
    const g = new THREE.Group();
    const body = new THREE.Mesh(new THREE.SphereGeometry(0.08, 20, 14), C.brass);
    body.scale.set(1.2, 1, 1);
    g.add(body);
    for (const s of [-1, 1]) {
      const f = new THREE.Mesh(new THREE.CylinderGeometry(0.055, 0.055, 0.08, 16), medMat || C.brass);
      f.rotation.z = Math.PI / 2;
      f.position.x = s * 0.12;
      g.add(f);
    }
    g.add(new THREE.Mesh(new THREE.CylinderGeometry(0.02, 0.02, 0.14, 10), MAT.trim).translateY(0.12));
    g.add(box(V(-0.11, 0.18, -0.08), V(0.11, 0.36, 0.08), C.actuator, 0.025));
    const needle = box(V(-0.006, 0, 0.081), V(0.006, 0.07, 0.086), new THREE.MeshStandardMaterial({ color: 0xf2b134, emissive: 0xf2b134, emissiveIntensity: 0.6 }));
    needle.position.set(0, 0.24, 0);
    needle.rotation.z = (0.5 - command) * Math.PI * 0.8;
    g.add(needle);
    g.userData.setCommand = c => { needle.rotation.z = (0.5 - c) * Math.PI * 0.8; };
    g.traverse(o => { if (o.isMesh) o.castShadow = true; });
    return g;
  }

  // Building fabric round a unit (wall, deck, roof, backboard): it stays put when the view explodes.
  function fabric(obj) { obj.userData.noExplode = true; return obj; }

  // Line-size motorised butterfly valve for a pipe of radius r (x along the pipe): a lug body between the flanges,
  // a neck and a compact actuator on top with a position needle. Same setCommand as valve().
  function butterflyValve(r, command = 0.5) {
    const g = new THREE.Group();
    g.add(mesh(new THREE.CylinderGeometry(r * 1.55, r * 1.55, 0.07, 28), MAT.flange).rotateZ(Math.PI / 2));
    for (let i = 0; i < 4; i++) {  // lugs
      const a = i * Math.PI / 2 + Math.PI / 4;
      g.add(box(V(-0.04, Math.sin(a) * r * 1.6 - 0.025, Math.cos(a) * r * 1.6 - 0.025), V(0.04, Math.sin(a) * r * 1.6 + 0.025, Math.cos(a) * r * 1.6 + 0.025), MAT.flange));
    }
    g.add(mesh(new THREE.CylinderGeometry(0.025, 0.025, 0.12, 10), MAT.trim).translateY(r * 1.55 + 0.05));
    const top = r * 1.55 + 0.1;
    g.add(box(V(-0.07, top, -0.06), V(0.07, top + 0.12, 0.06), C.actuator, 0.02));
    const needle = box(V(-0.005, 0, 0.061), V(0.005, 0.05, 0.065), new THREE.MeshStandardMaterial({ color: 0xf2b134, emissive: 0xf2b134, emissiveIntensity: 0.6 }));
    needle.position.set(0, top + 0.05, 0);
    needle.rotation.z = (0.5 - command) * Math.PI * 0.8;
    g.add(needle);
    g.userData.setCommand = c => { needle.rotation.z = (0.5 - c) * Math.PI * 0.8; };
    g.traverse(o => { if (o.isMesh) o.castShadow = true; });
    return g;
  }

  // Opposed-blade damper. Blades run along z (length `w`), stacked over `span` along the axis `stack` ("y" for a
  // damper across a horizontal duct, "x" for one across a vertical duct). `open` 0 = closed, 1 = fully open.
  function damper(w, span, { stack = "y", open = 0.5, chord = 0.17 } = {}) {
    const g = new THREE.Group(), n = Math.max(2, Math.round(span / (chord * 0.92)));
    const blades = [];
    for (let i = 0; i < n; i++) {
      const b = new THREE.Mesh(new THREE.BoxGeometry(stack === "y" ? 0.012 : chord, stack === "y" ? chord : 0.012, w), C.blade);
      const p = -span / 2 + (i + 0.5) * span / n;
      b.position[stack] = p;
      b.castShadow = true;
      g.add(b);
      blades.push(b);
    }
    const set = o => blades.forEach((b, i) => { b.rotation.z = (i % 2 ? 1 : -1) * o * Math.PI / 2 * (stack === "y" ? 1 : -1); });
    set(open);
    // frame
    const t = 0.05;
    if (stack === "y") frameAround(g, 0.08, span + t, w + t, t);
    else for (const s of [-1, 1]) {
      g.add(box(V(s * (span / 2 + t / 2) - t / 2, -0.04, -w / 2 - t), V(s * (span / 2 + t / 2) + t / 2, 0.04, w / 2 + t), MAT.frame));
      g.add(box(V(-span / 2, -0.04, s * (w / 2 + t / 2) - t / 2), V(span / 2, 0.04, s * (w / 2 + t / 2) + t / 2), MAT.frame));
    }
    g.userData.setOpen = set;
    return g;
  }

  // Housed centrifugal fan, shaft along z (across the unit, as in a DWDI AHU fan). The inlet ring glows with the
  // fan status: green running, red tripped, grey off. Returns {group, wheel, setStatus}.
  function fan({ r = 0.62, width = 0.8, housing = [1.7, 1.7, 1.3], access = false } = {}) {
    const g = new THREE.Group(), [hw, hh, hd] = housing || [0, 0, width + 0.04];
    // housing: front panel with a round inlet, back, sides (none for a wheel that turns in a windband: housing false)
    if (housing) {
    const sh = new THREE.Shape();
    sh.moveTo(-hw / 2, -hh / 2); sh.lineTo(hw / 2, -hh / 2); sh.lineTo(hw / 2, hh / 2); sh.lineTo(-hw / 2, hh / 2); sh.closePath();
    const hole = new THREE.Path(); hole.absarc(0, 0, r * 1.02, 0, Math.PI * 2, true);
    sh.holes.push(hole);
    const panel = new THREE.ExtrudeGeometry(sh, { depth: 0.04, bevelEnabled: true, bevelSize: 0.012, bevelThickness: 0.012, bevelSegments: 2, curveSegments: 48 });
    g.add(mesh(panel, MAT.skin).translateZ(hd / 2 - 0.04));
    g.add(box(V(-hw / 2, -hh / 2, -hd / 2), V(hw / 2, hh / 2, -hd / 2 + 0.04), MAT.skin));
    for (const s of [-1, 1]) {
      g.add(box(V(s * hw / 2 - 0.02, -hh / 2, -hd / 2), V(s * hw / 2 + 0.02, hh / 2, hd / 2), MAT.skin));
      g.add(box(V(-hw / 2, s * hh / 2 - 0.02, -hd / 2), V(hw / 2, s * hh / 2 + 0.02, hd / 2), MAT.skin));
    }
    }
    // inlet bell + status ring
    const bell = new THREE.Mesh(new THREE.TorusGeometry(r * 1.03, 0.045, 12, 64), MAT.trim);
    bell.position.z = hd / 2 + 0.01;
    g.add(bell);
    const glowMat = new THREE.MeshStandardMaterial({ color: 0x2fd36b, emissive: 0x2fd36b, emissiveIntensity: 2.2, roughness: 0.4 });
    const ring = new THREE.Mesh(new THREE.TorusGeometry(r * 0.96, 0.018, 8, 64), glowMat);
    ring.position.z = hd / 2 + 0.02;
    g.add(ring);
    // wheel: back plate, shroud ring, hub, backward-curved blades (instanced)
    const wheel = new THREE.Group();
    wheel.add(new THREE.Mesh(new THREE.CylinderGeometry(r, r, 0.03, 48), C.wheel).rotateX(Math.PI / 2).translateY(-width / 2));
    wheel.add(new THREE.Mesh(new THREE.TorusGeometry(r * 0.9, 0.03, 8, 48), C.wheel).translateZ(width / 2));
    wheel.add(new THREE.Mesh(new THREE.CylinderGeometry(r * 0.2, r * 0.2, width, 24), MAT.trim).rotateX(Math.PI / 2));
    const nb = 28, blade = new THREE.BoxGeometry(r * 0.42, 0.012, width * 0.96);
    const bladeMat = new THREE.MeshStandardMaterial({ color: 0x3a3e44, emissive: 0x2fd36b, emissiveIntensity: 0.12, metalness: 0.6, roughness: 0.35 });
    const blades = new THREE.InstancedMesh(blade, bladeMat, nb), m = new THREE.Matrix4(), q = new THREE.Quaternion();
    for (let i = 0; i < nb; i++) {
      const a = (i / nb) * Math.PI * 2;
      q.setFromAxisAngle(V(0, 0, 1), a + 0.55);
      blades.setMatrixAt(i, m.compose(V(Math.cos(a) * r * 0.74, Math.sin(a) * r * 0.74, 0), q, V(1, 1, 1)));
    }
    wheel.add(blades);
    wheel.traverse(o => { if (o.isMesh) o.castShadow = true; });
    g.add(wheel);
    if (housing && access) {
      // a fan section inside a duct run: its open face is closed by a hinged access door (a cover: X-ray and the
      // cut-away show the wheel), with a small window over the wheel, two hinges and a latch handle
      const door = new THREE.Group();
      door.name = "door";
      door.add(box(V(-hw / 2 + 0.02, -hh / 2 + 0.02, hd / 2 + 0.04), V(hw / 2 - 0.02, hh / 2 - 0.02, hd / 2 + 0.08), MAT.skin, 0.02));
      door.add(box(V(-hw / 2 + 0.1, -hh / 2 + 0.1, hd / 2 + 0.08), V(hw / 2 - 0.1, hh / 2 - 0.1, hd / 2 + 0.09), MAT.seam));
      door.add(box(V(-hw / 2 + 0.12, -hh / 2 + 0.12, hd / 2 + 0.085), V(hw / 2 - 0.12, hh / 2 - 0.12, hd / 2 + 0.095), MAT.skin));
      for (const y of [-hh / 3, hh / 3]) door.add(box(V(-hw / 2 + 0.03, y - 0.06, hd / 2 + 0.08), V(-hw / 2 + 0.07, y + 0.06, hd / 2 + 0.11), MAT.frame));
      door.add(box(V(hw / 2 - 0.16, -0.12, hd / 2 + 0.095), V(hw / 2 - 0.11, 0.12, hd / 2 + 0.14), MAT.frame));
      const win = new THREE.Mesh(new THREE.CircleGeometry(0.11, 32), MAT.glass);
      win.position.set(0, hh / 2 - 0.3, hd / 2 + 0.1);
      door.add(win);
      g.add(cover(door));
    }
    const STATUS = { on: 0x2fd36b, tripped: 0xf04438, off: 0x6b7178 };
    const setStatus = s => {
      const c = STATUS[s] ?? STATUS.off;
      glowMat.color.set(c); glowMat.emissive.set(c);
      glowMat.emissiveIntensity = s === "off" ? 0.1 : 2.2;
      bladeMat.emissive.set(c); bladeMat.emissiveIntensity = s === "off" ? 0 : 0.12;
    };
    return { group: g, wheel, setStatus };
  }

  function motor(len = 0.55, r = 0.2) {
    const g = new THREE.Group();
    // TEFC motor frame in machinery grey-green (a blue frame read as chilled water supply)
    g.add(new THREE.Mesh(new THREE.CylinderGeometry(r, r, len, 28), new THREE.MeshStandardMaterial({ color: 0x55605a, metalness: 0.5, roughness: 0.45 })).rotateX(Math.PI / 2));
    for (let i = 0; i < 10; i++) {  // cooling fins
      const a = i / 10 * Math.PI * 2;
      g.add(box(V(Math.cos(a) * r - 0.01, Math.sin(a) * r - 0.01, -len / 2 + 0.05), V(Math.cos(a) * r + 0.01, Math.sin(a) * r + 0.01, len / 2 - 0.05), MAT.frame));
    }
    g.add(box(V(-r * 0.9, -r - 0.08, -len / 2), V(r * 0.9, -r, len / 2), MAT.frame));
    g.traverse(o => { if (o.isMesh) o.castShadow = true; });
    return g;
  }

  // VFD: a wall-mounted drive box with a lit display (the readout text is a label, added with the point labels).
  function vfd() {
    const g = new THREE.Group();
    g.add(box(V(-0.2, -0.3, -0.09), V(0.2, 0.3, 0.09), new THREE.MeshStandardMaterial({ color: 0xd8dade, metalness: 0.1, roughness: 0.5 }), 0.025));
    g.add(box(V(-0.13, 0.08, 0.088), V(0.13, 0.22, 0.096), C.screen));
    for (let i = 0; i < 3; i++) g.add(box(V(-0.12 + i * 0.09, -0.06, 0.088), V(-0.06 + i * 0.09, -0.02, 0.096), MAT.frame));
    g.traverse(o => { if (o.isMesh) o.castShadow = true; });
    return g;
  }

  // Sensor heads on a stalk; the probe goes the other way into the duct. `kind`: temperature, humidity, pressure,
  // flow, generic. Built pointing up (+y); the caller orients it to the mounting surface normal.
  function sensor(kind = "temperature", { ghost = false, probe = 0.3 } = {}) {
    const g = new THREE.Group(), mat = ghost ? C.ghost : C.sensor;
    g.add(new THREE.Mesh(new THREE.CylinderGeometry(0.018, 0.018, 0.16, 10), ghost ? C.ghost : MAT.trim).translateY(0.08));
    // the probe (thermowell) reaches into the duct or to the pipe's centreline, never through it
    g.add(new THREE.Mesh(new THREE.CylinderGeometry(0.008, 0.008, probe, 8), ghost ? C.ghost : MAT.trim).translateY(-probe / 2));
    g.add(new THREE.Mesh(new THREE.CylinderGeometry(0.028, 0.028, 0.035, 12), ghost ? C.ghost : MAT.flange).translateY(0.005));  // boss
    if (kind === "humidity") {
      g.add(new THREE.Mesh(new THREE.CylinderGeometry(0.075, 0.075, 0.16, 20), mat).translateY(0.24));
      for (let i = 0; i < 4; i++) g.add(new THREE.Mesh(new THREE.TorusGeometry(0.077, 0.006, 6, 20), MAT.frame).rotateX(Math.PI / 2).translateZ(-0.19 - i * 0.03));
    } else {
      g.add(box(V(-0.1, 0.16, -0.075), V(0.1, 0.32, 0.075), mat, 0.03));
      const dial = new THREE.Mesh(new THREE.CylinderGeometry(0.03, 0.03, 0.03, 14), ghost ? C.ghost : MAT.frame);
      dial.rotation.x = Math.PI / 2;
      dial.position.set(0, 0.24, 0.08);
      g.add(dial);
    }
    if (kind === "pressure" && !ghost) {  // impulse tubes from the transmitter down to the duct
      const path = new THREE.CatmullRomCurve3([V(0.1, 0.22, 0), V(0.22, 0.2, 0), V(0.26, 0.02, 0), V(0.26, -0.06, 0)]);
      g.add(new THREE.Mesh(new THREE.TubeGeometry(path, 16, 0.01, 6), new THREE.MeshStandardMaterial({ color: 0x2f80d8, roughness: 0.6 })));
    }
    g.traverse(o => { if (o.isMesh) o.castShadow = !ghost; });
    return g;
  }

  // Pipe run along a polyline. In the normal view an insulated pipe as installed: an opaque jacket in the medium's
  // colour (as plants paint or band their lines), long-radius elbows at the bends, flanged joints on long runs and
  // pipe markers (a band with an arrow pointing with the flow, from pts[0] to the end). In X-ray the jacket turns to
  // glass (setPipeGlass, called by core) so the water particles inside show.
  // Insulated lines (chilled and hot water, steam) carry a pipe marker (band and arrow) every ~4 m; the jacket has a
  // PVC sheen. In X-ray it turns to a glass still tinted in the line's colour, so supply and return read apart.
  const INSULATED = new Set(["chilled_water", "hot_water", "steam", "condensate"]);
  const PIPE_MATS = new Map();  // medium|colour -> jacket material
  function pipeMat(medium, color) {
    const k = `${medium}|${color ?? ""}`;
    if (!PIPE_MATS.has(k)) {
      const tint = new THREE.Color(color ?? MEDIUM[medium] ?? 0x9aa0a6), ins = INSULATED.has(medium);
      // the jacket in its service colour (judges and operators trace the circuits by colour), with a PVC sheen
      const base = tint.clone().lerp(new THREE.Color(0xb8bcc2), 0.18);
      const m = new THREE.MeshStandardMaterial({ color: base, metalness: ins ? 0.3 : 0.15, roughness: ins ? 0.42 : 0.55 });
      m.userData.pipe = { base, tint: tint.clone().lerp(new THREE.Color(0xb8bcc2), 0.12), ins };
      PIPE_MATS.set(k, m);
    }
    return PIPE_MATS.get(k);
  }
  function setPipeGlass(on) {
    for (const m of PIPE_MATS.values()) {
      m.transparent = on; m.opacity = on ? 0.32 : 1; m.depthWrite = !on;
      m.color.copy(on ? m.userData.pipe.tint : m.userData.pipe.base);
      m.needsUpdate = true;
    }
  }
  const MARK = new THREE.MeshStandardMaterial({ color: 0xaab0b7, roughness: 0.75, metalness: 0.1 });
  // `arrow`: a scale for the flow arrows (above 1: larger, on top of the pipe, read at plant scale)
  const ARROW = new THREE.MeshStandardMaterial({ color: 0xf2f4f6, roughness: 0.5, metalness: 0.05 });
  function pipeRun(pts, medium, r = 0.05, { markers = true, flanges = true, color, arrow: big = 1 } = {}) {
    const g = new THREE.Group(), mat = pipeMat(medium, color), ins = mat.userData.pipe.ins;
    g.userData.pipe = true;
    const segs = [];
    for (let i = 1; i < pts.length; i++) {
      const a = pts[i - 1], b = pts[i], len = a.distanceTo(b);
      if (len < 1e-4) continue;
      const dir = b.clone().sub(a).normalize();
      // trim the ends at the bends so the elbow fills the corner
      const ta = i > 1 ? Math.min(r * 1.5, len / 3) : 0, tb = i < pts.length - 1 ? Math.min(r * 1.5, len / 3) : 0;
      const a2 = a.clone().addScaledVector(dir, ta), b2 = b.clone().addScaledVector(dir, -tb);
      const c = mesh(new THREE.CylinderGeometry(r, r, a2.distanceTo(b2), 18, 1, true), mat);
      c.position.copy(a2).add(b2).multiplyScalar(0.5);
      c.quaternion.setFromUnitVectors(V(0, 1, 0), dir);
      g.add(c);
      segs.push({ a: a2, b: b2, dir, len: a2.distanceTo(b2) });
    }
    // elbows: a quarter (or any angle) torus between the trimmed ends
    for (let i = 1; i < pts.length - 1; i++) {
      const p = pts[i], d0 = p.clone().sub(pts[i - 1]).normalize(), d1 = pts[i + 1].clone().sub(p).normalize();
      const ang = Math.acos(THREE.MathUtils.clamp(d0.dot(d1), -1, 1));
      if (ang < 0.05) continue;
      const t = Math.min(r * 1.5, p.distanceTo(pts[i - 1]) / 3, p.distanceTo(pts[i + 1]) / 3);
      const R = t / Math.tan(ang / 2);
      const n = d0.clone().cross(d1).normalize(), toC = n.clone().cross(d0).normalize();  // in-plane, towards the centre
      const start = p.clone().addScaledVector(d0, -t), centre = start.clone().addScaledVector(toC, R);
      const el = mesh(new THREE.TorusGeometry(R, r, 12, 10, ang), mat);
      // torus lies in its x-y plane, arc from +x round towards +y: map +x to (start - centre), +y to d0, z to n
      const ex = start.clone().sub(centre).normalize(), ey = d0.clone();
      el.quaternion.setFromRotationMatrix(new THREE.Matrix4().makeBasis(ex, ey, ex.clone().cross(ey)));
      el.position.copy(centre);
      g.add(el);
    }
    // flanged joints every ~3 m on long runs, and pipe markers near the start and the end of each long segment
    const fl = new THREE.CylinderGeometry(r * 1.45, r * 1.45, Math.max(0.03, r * 0.35), 20);
    const band = new THREE.CylinderGeometry(r * 1.03, r * 1.03, r * 2.2, 18, 1, true);
    // the arrow stays readable on small pipes (coil and terminal connections): at least ~6 cm long
    // a full cone in a light colour on the side facing the viewer: it reads from any angle, on any pipe colour
    const arrow = big > 1 ? new THREE.ConeGeometry(r * 0.75 * big, r * 1.6 * big, 4)
                          : new THREE.ConeGeometry(Math.max(r * 0.8, 0.04), Math.max(r * 1.8, 0.11), 4);
    let marked = 0;
    // every run shows its direction: a run too short for markers gets one arrow on its longest segment
    const longest = segs.reduce((m, s) => (!m || s.len > m.len ? s : m), null);
    for (const s of segs) {
      const q = new THREE.Quaternion().setFromUnitVectors(V(0, 1, 0), s.dir);
      if (flanges && s.len > 3) for (let k = 1; k < Math.floor(s.len / 3) + 1 && k * 3 < s.len - 0.5; k++) {
        const f = mesh(fl, MAT.flange);
        f.quaternion.copy(q);
        f.position.copy(s.a).addScaledVector(s.dir, k * 3);
        g.add(f);
      }
      // insulated lines carry a band every ~2.5 m (their colour is on the bands); painted lines one or two
      let ats = !markers || s.len <= r * 14 ? [] : ins && s.len > 5 ? Array.from({ length: Math.round(s.len / 4) }, (_, k) => (k + 0.5) / Math.round(s.len / 4))
                : s.len > r * 40 ? [0.2, 0.8] : [0.5];
      if (markers && !ats.length && s === longest && !segs.some(o => o.len > r * 14) && s.len > r * 3) ats = [0.5];
      marked += ats.length;
      for (const at of ats) {
        const p = s.a.clone().addScaledVector(s.dir, s.len * at);
        const m = mesh(band, MARK, { cast: false });
        m.quaternion.copy(q); m.position.copy(p);
        g.add(m);
        // arrow on the side facing the viewer (+z, or +x on a run along z)
        const side = Math.abs(s.dir.z) > 0.7 ? V(1, 0, 0) : Math.abs(s.dir.y) > 0.7 ? V(0, 0, 1) : V(0, 0, 1);
        const ar = mesh(arrow, ARROW, { cast: false });
        ar.quaternion.copy(q);
        if (big > 1) ar.position.copy(p).addScaledVector(V(0, 1, 0), Math.abs(s.dir.y) > 0.7 ? 0 : r * 1.05);  // on top
        else ar.position.copy(p).addScaledVector(side, r + Math.max(r * 0.8, 0.04) * 0.5);
        g.add(ar);
      }
    }
    return g;
  }

  // --- pipe trim (built along x, the pipe's axis; +y is up / towards the viewer on a riser) ---------------------
  const RUBBER = new THREE.MeshStandardMaterial({ color: 0x1b1c1e, roughness: 0.85, metalness: 0 });
  const LEVER = new THREE.MeshStandardMaterial({ color: 0xd9452b, roughness: 0.5, metalness: 0.2 });
  const IRON = new THREE.MeshStandardMaterial({ color: 0x3d4248, roughness: 0.55, metalness: 0.5 });
  function flangePair(r, gap, g) {
    for (const s of [-1, 1]) {
      const f = mesh(new THREE.CylinderGeometry(r * 1.5, r * 1.5, r * 0.3, 22), MAT.flange);
      f.rotation.z = Math.PI / 2; f.position.x = s * (gap / 2 + r * 0.15);
      g.add(f);
      for (let i = 0; i < 6; i++) {  // bolts round the flange
        const a = i / 6 * Math.PI * 2, b = mesh(new THREE.CylinderGeometry(r * 0.09, r * 0.09, gap + r * 0.75, 6), MAT.trim, { cast: false });
        b.rotation.z = Math.PI / 2; b.position.set(0, Math.cos(a) * r * 1.3, Math.sin(a) * r * 1.3);
        if (s > 0) g.add(b);
      }
    }
  }
  // Butterfly isolation valve: wafer body between flanges, lever handle.
  function isoValve(r) {
    const g = new THREE.Group();
    g.add(mesh(new THREE.CylinderGeometry(r * 1.25, r * 1.25, r * 0.5, 22), IRON).rotateZ(Math.PI / 2));
    flangePair(r, r * 0.5, g);
    g.add(mesh(new THREE.CylinderGeometry(r * 0.18, r * 0.18, r * 0.9, 10), MAT.trim).translateY(r * 1.6));
    g.add(box(V(-r * 0.25, r * 2.0, -r * 0.25), V(r * 0.25, r * 2.25, r * 0.25), IRON));
    g.add(box(V(-r * 0.12, r * 2.15, -r * 0.1), V(r * 1.9, r * 2.3, r * 0.1), LEVER, 0.01));
    return g;
  }
  // Check valve (swing or triple-duty): a body with a bolted bonnet on top.
  function checkValve(r) {
    const g = new THREE.Group();
    const body = mesh(new THREE.SphereGeometry(r * 1.35, 22, 14), IRON);
    body.scale.set(1.5, 1, 1);
    g.add(body);
    flangePair(r, r * 3.4, g);
    g.add(mesh(new THREE.CylinderGeometry(r * 0.8, r * 0.9, r * 0.6, 18), IRON).translateY(r * 1.3));
    g.add(mesh(new THREE.CylinderGeometry(r * 0.95, r * 0.95, r * 0.14, 18), MAT.flange).translateY(r * 1.62));
    return g;
  }
  // Y-strainer: body with the screen leg angled down, blow-down cap.
  function strainer(r) {
    const g = new THREE.Group();
    g.add(mesh(new THREE.CylinderGeometry(r * 1.15, r * 1.15, r * 3, 18), IRON).rotateZ(Math.PI / 2));
    const leg = mesh(new THREE.CylinderGeometry(r * 0.8, r * 0.8, r * 2.4, 16), IRON);
    leg.rotation.z = Math.PI / 4; leg.position.set(r * 0.6, -r * 1.0, 0);
    g.add(leg);
    const cap = mesh(new THREE.CylinderGeometry(r * 0.9, r * 0.9, r * 0.25, 16), MAT.flange);
    cap.rotation.z = Math.PI / 4; cap.position.set(r * 1.4, -r * 1.85, 0);
    g.add(cap);
    flangePair(r, r * 3, g);
    return g;
  }
  // Flexible connector: a rubber sphere between two flanges.
  function flexConnector(r) {
    const g = new THREE.Group();
    const s = mesh(new THREE.SphereGeometry(r * 1.3, 20, 14), RUBBER);
    s.scale.set(0.8, 1, 1);
    g.add(s);
    flangePair(r, r * 1.8, g);
    return g;
  }
  // Pressure gauge on a short nipple with a gauge cock, dial facing +z.
  const DIAL = new THREE.MeshStandardMaterial({ color: 0xf4f4f2, roughness: 0.4 });
  function gauge(r = 0.07) {
    const g = new THREE.Group();
    g.add(mesh(new THREE.CylinderGeometry(0.012, 0.012, 0.16, 8), C.brass).translateY(0.08));
    g.add(box(V(-0.02, 0.07, -0.02), V(0.02, 0.1, 0.02), C.brass));
    const face = mesh(new THREE.CylinderGeometry(r, r, 0.04, 24), MAT.trim);
    face.rotation.x = Math.PI / 2; face.position.y = 0.16 + r;
    g.add(face);
    const dial = mesh(new THREE.CircleGeometry(r * 0.86, 24), DIAL, { cast: false });
    dial.position.set(0, 0.16 + r, 0.021);
    g.add(dial);
    g.add(box(V(-0.003, 0.16 + r, 0.022), V(0.003, 0.16 + r * 1.7, 0.025), new THREE.MeshBasicMaterial({ color: 0x1a1a1a })).rotateZ(0));
    return g;
  }

  // Pipe stand: a post from the floor (y = 0) to a saddle under a pipe at p, on a base plate.
  // A pipe support: a galvanised steel post on an anchored base plate, a saddle and U-bolt under the pipe.
  const STAND_GEO = { post: new THREE.BoxGeometry(0.1, 1, 0.1), plate: new THREE.BoxGeometry(0.28, 0.025, 0.28) };
  const GALV = new THREE.MeshStandardMaterial({ color: 0x9ea4ab, metalness: 0.55, roughness: 0.45 });
  function pipeStand(p, r) {
    const g = new THREE.Group(), h = p.y - r - 0.02;
    if (h < 0.15) return g;
    const post = mesh(STAND_GEO.post, GALV);
    post.scale.y = h; post.position.set(p.x, h / 2, p.z);
    g.add(post, mesh(STAND_GEO.plate, GALV).translateX(p.x).translateY(0.0125).translateZ(p.z));
    g.add(box(V(p.x - r - 0.06, h - 0.03, p.z - 0.06), V(p.x + r + 0.06, h + 0.02, p.z + 0.06), GALV));  // saddle
    const ub = mesh(new THREE.TorusGeometry(r + 0.012, 0.01, 6, 20, Math.PI), MAT.trim);
    ub.position.set(p.x, h + r + 0.02, p.z);
    g.add(ub);
    return g;
  }

  // Water particles: glowing beads moving along a polyline; setSpeed in m/s (0 stops them, and they dim).
  function particles(points, color, { spacing = 0.13, size = 0.024 } = {}) {
    const pts = points.map(p => p.clone()), seg = [];
    let L = 0;
    for (let i = 1; i < pts.length; i++) {
      const len = pts[i].distanceTo(pts[i - 1]);
      seg.push({ a: pts[i - 1], dir: pts[i].clone().sub(pts[i - 1]).normalize(), s0: L, len });
      L += len;
    }
    const n = Math.max(2, Math.floor(L / spacing));
    // a soft glow (bright enough to read as moving water through the glass in X-ray, not a neon tube under bloom)
    const mat = new THREE.MeshStandardMaterial({ color, emissive: color, emissiveIntensity: 0.65, roughness: 0.4, transparent: true });
    const inst = new THREE.InstancedMesh(new THREE.SphereGeometry(size, 10, 8), mat, n);
    inst.frustumCulled = false;
    const m = new THREE.Matrix4(), p = V(0, 0, 0);
    let rate = 0, phase = 0;
    function update(t, dt) {
      phase = (phase + dt * rate) % L;
      for (let i = 0; i < n; i++) {
        const s = (i * spacing + phase) % L, k = seg.find(k => s <= k.s0 + k.len) || seg[seg.length - 1];
        p.copy(k.a).addScaledVector(k.dir, s - k.s0);
        inst.setMatrixAt(i, m.makeTranslation(p.x, p.y, p.z));
      }
      inst.instanceMatrix.needsUpdate = true;
    }
    update(0, 0);
    return { mesh: inst, update, setSpeed: r => { rate = r; mat.opacity = r > 0 ? 1 : 0.3; mat.emissiveIntensity = r > 0 ? 0.65 : 0.1; } };
  }

  // --- closed casings ----------------------------------------------------------------------------------
  // A cover closes a cut-away: it shows in the normal view, so the unit reads as it stands in the plant room, and
  // X-ray ghosts it (core.solid: a cover is never solid, even on a part that carries points) and a section cuts it,
  // so the inside shows only in those modes.
  function cover(obj) {
    obj.userData.cover = true;
    obj.traverse(o => { o.userData.cover = true; });
    return obj;
  }

  // The missing segment of a cut cylinder (axis along x at y, z): `cut` half-angle around `mid`, as in the cut-away
  // shells (CylinderGeometry angle 0 is +z, negative angles go up).
  function wedge(x0, x1, y, z, r, cut, mat = MAT.skin, mid = -0.5) {
    const m = mesh(new THREE.CylinderGeometry(r, r, x1 - x0, 40, 1, true, mid - cut, 2 * cut), mat);
    m.rotation.z = -Math.PI / 2;
    m.position.set((x0 + x1) / 2, y, z);
    return cover(m);
  }

  // Closed front of a box casing (the x-y plane at z, the outer face): skin panel, panel seams at `seams` (x), and
  // an access door on each [x0, x1] of `doors` with hinges on its upstream edge and two handles. Named front_wall so
  // explode moves it out first.
  const HANDLE = new THREE.MeshStandardMaterial({ color: 0x1d1f22, metalness: 0.4, roughness: 0.5 });
  function frontPanel(x0, x1, y0, y1, z, { t = 0.04, doors = [], seams = [], mat = MAT.skin } = {}) {
    const g = new THREE.Group();
    g.name = "front_wall";
    g.add(box(V(x0, y0, z - t), V(x1, y1, z), mat, 0.012));
    for (const x of seams) g.add(box(V(x - 0.012, y0 + 0.01, z - 0.004), V(x + 0.012, y1 - 0.01, z + 0.006), MAT.seam));
    const h = y1 - y0;
    for (const [a, b] of doors) {
      const m = Math.min(0.08, (b - a) * 0.08), da = a + m, db = b - m, ya = y0 + Math.min(0.1, h * 0.08), yb = y1 - Math.min(0.1, h * 0.08);
      if (db - da < 0.25 || yb - ya < 0.25) continue;
      g.add(box(V(da, ya, z - 0.002), V(db, yb, z + 0.012), mat, 0.01));                        // door leaf, proud
      g.add(box(V(da - 0.006, ya - 0.006, z - 0.003), V(db + 0.006, yb + 0.006, z + 0.004), MAT.seam));  // gasket line
      for (const f of [0.18, 0.82]) {                                                          // hinges
        const k = mesh(new THREE.CylinderGeometry(0.024, 0.024, Math.min(0.16, h * 0.12), 10), MAT.trim);
        k.position.set(da + 0.004, ya + (yb - ya) * f, z + 0.026);
        g.add(k);
      }
      for (const f of yb - ya > 0.9 ? [0.3, 0.7] : [0.5]) {                                    // handles
        g.add(box(V(db - 0.1, ya + (yb - ya) * f - 0.035, z + 0.012), V(db - 0.06, ya + (yb - ya) * f + 0.035, z + 0.03), HANDLE, 0.006));  // boss
        g.add(box(V(db - 0.095, ya + (yb - ya) * f - 0.13, z + 0.03), V(db - 0.065, ya + (yb - ya) * f + 0.02, z + 0.052), HANDLE, 0.008));  // lever
      }
    }
    return cover(g);
  }

  // A printed plate facing +z (w x h): text on a flat colour, lines split on \n, shrunk to fit the width. Flat colour
  // only where there is no DOM (node tests).
  function plate(text, w, h, bg = "#e9ebee", fg = "#1d1f22") {
    let m = new THREE.MeshBasicMaterial({ color: new THREE.Color(bg) });
    if (typeof document !== "undefined") {
      const cv = document.createElement("canvas"); cv.width = 256; cv.height = Math.max(16, Math.round(256 * h / w));
      const x = cv.getContext("2d");
      x.fillStyle = bg; x.fillRect(0, 0, cv.width, cv.height);
      x.fillStyle = fg; x.textAlign = "center"; x.textBaseline = "middle";
      const lines = text.split("\n");
      let fs = Math.min(cv.height / (lines.length + 0.6), 44);
      x.font = `bold ${fs}px sans-serif`;
      const wide = Math.max(...lines.map(t => x.measureText(t).width));
      if (wide > 232) { fs *= 232 / wide; x.font = `bold ${fs}px sans-serif`; }
      lines.forEach((t, i) => x.fillText(t, 128, cv.height / 2 + (i - (lines.length - 1) / 2) * fs * 1.1));
      const tex = new THREE.CanvasTexture(cv); tex.colorSpace = THREE.SRGBColorSpace;
      m = new THREE.MeshBasicMaterial({ map: tex });
    }
    return mesh(new THREE.PlaneGeometry(w, h), m);
  }

  // Flow measuring station: a grid of pitot tubes across the duct section (y-z plane).
  function flowStation(h, d) {
    const g = new THREE.Group();
    for (let i = 1; i < 5; i++) g.add(box(V(-0.012, -h / 2, -d / 2 + i * d / 5 - 0.012), V(0.012, h / 2, -d / 2 + i * d / 5 + 0.012), MAT.trim));
    for (let i = 1; i < 4; i++) g.add(box(V(-0.012, -h / 2 + i * h / 4 - 0.012, -d / 2), V(0.012, -h / 2 + i * h / 4 + 0.012, d / 2), MAT.trim));
    frameAround(g, 0.06, h, d, 0.04);
    return g;
  }

  return { V, MAT, C, MEDIUM, RETURN, mesh, box, duct, joint, flow, pleatedFilter, bagFilter, coil, valve, butterflyValve, fabric, damper, fan, motor,
           vfd, sensor, flowStation, plate, pipeRun, pipeStand, setPipeGlass, isoValve, checkValve, strainer, flexConnector, gauge, particles, frameAround, cover, wedge, frontPanel };
})();
