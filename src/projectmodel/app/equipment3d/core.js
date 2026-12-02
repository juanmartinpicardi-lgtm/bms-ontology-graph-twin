// Scene, renderer, camera, lights, post-processing, the view modes (X-ray, section, explode, isolate, highlight),
// camera presets, adaptive quality and the animation loop. Shared by the equipment and plant viewers.
// The modules in this folder are inlined into one <script type="module"> by equipment_view.render_html (and
// plant_view.render_html), after the three.js imports: THREE is the WebGPU build (three.webgpu.js), TSL the node
// functions (three.tsl.js), plus OrbitControls, CSS2DRenderer, RoomEnvironment, RoundedBoxGeometry, ao, bloom, fxaa.
// Each module is one const, so they share one scope.
//
// Renderer: three.js WebGPURenderer. It runs on WebGPU where the browser has it and falls back to its WebGL 2
// backend by itself; `?renderer=webgl` forces the fallback (for comparisons and old GPUs).
const Core = (() => {
  const css = n => getComputedStyle(document.documentElement).getPropertyValue(n).trim();
  const theme = () => ({
    bg: css("--bg"), text: css("--text"), muted: css("--muted"), accent: css("--accent"),
    air: { outside: css("--air-outside"), return: css("--air-return"), mixed: css("--air-mixed"), supply: css("--air-supply") },
    shadow: parseFloat(css("--shadow")), bloom: parseFloat(css("--bloom")), exposure: parseFloat(css("--exposure")),
    xray: css("--xray") || "#5fb8ff",
    dark: getComputedStyle(document.documentElement).colorScheme === "dark",
  });
  const V = (x, y, z) => new THREE.Vector3(x, y, z);

  // Quality steps, best first (item 11). The viewer starts at "high" (crisp at the screen's own pixel ratio, 4x MSAA,
  // bloom and shadows: what looks best and holds 60 fps on a laptop) and, on auto, steps down while the frame rate
  // stays under 55 fps. Each level renders at the screen's own resolution or the stated cap, never upscaled more:
  //   ultra   screen resolution, ambient occlusion at full resolution, bloom, soft shadows, FXAA (AO needs the
  //           depth and normals, so no MSAA here)
  //   high    screen resolution, 4x MSAA, bloom, soft shadows            (the default)
  //   medium  up to 1.5x, 4x MSAA, soft shadows, no bloom
  //   low     1x, FXAA only, no bloom
  // Shadows stay on at every level: the shadow map is redrawn only when the scene changes, so it costs next to nothing
  // per frame, and turning the light's shadow off and on again left it without a shadow map (a black view after
  // going from low back up). Before, every level used FXAA alone and ambient occlusion at half resolution, which left
  // blocky edges on ultra, high and medium: that is why "low" (no AO) looked cleanest.
  const QUALITY = [
    { name: "ultra", dpr: 1.5, msaa: 0, ao: true, bloom: true, shadows: true },
    { name: "high", dpr: 1.5, msaa: 4, ao: false, bloom: true, shadows: true },
    { name: "medium", dpr: 1.5, msaa: 4, ao: false, bloom: false, shadows: true },
    { name: "low", dpr: 1, msaa: 0, ao: false, bloom: false, shadows: true },
  ];
  const DEFAULT_QUALITY = 1;

  // A soft floor: fine grid with a radial fade, drawn once on a canvas (no asset file).
  function floorTexture(dark) {
    const n = 1024, c = document.createElement("canvas");
    c.width = c.height = n;
    const g = c.getContext("2d");
    const line = dark ? "rgba(140,190,255,0.07)" : "rgba(40,60,90,0.06)";
    g.strokeStyle = line;
    for (let i = 0; i <= 64; i++) {
      g.lineWidth = i % 8 === 0 ? 1.6 : 0.8;
      const p = i * n / 64;
      g.beginPath(); g.moveTo(p, 0); g.lineTo(p, n); g.stroke();
      g.beginPath(); g.moveTo(0, p); g.lineTo(n, p); g.stroke();
    }
    // radial fade to transparent
    g.globalCompositeOperation = "destination-in";
    const r = g.createRadialGradient(n / 2, n / 2, n * 0.05, n / 2, n / 2, n / 2);
    r.addColorStop(0, "rgba(0,0,0,1)"); r.addColorStop(0.45, "rgba(0,0,0,0.6)"); r.addColorStop(1, "rgba(0,0,0,0)");
    g.fillStyle = r;
    g.fillRect(0, 0, n, n);
    g.globalCompositeOperation = "source-over";
    const t = new THREE.CanvasTexture(c);
    t.colorSpace = THREE.SRGBColorSpace;
    t.anisotropy = 8;
    return t;
  }

  async function createViewer(container, labelLayer, { forceWebGL = false, inset = null } = {}) {
    // inset: {top, bottom} in px of the view covered by panels; camera presets frame the model in the rest
    inset ||= { top: 0, bottom: 0 };
    forceWebGL ||= new URLSearchParams(location.search).get("renderer") === "webgl";
    const renderer = new THREE.WebGPURenderer({ antialias: false, alpha: false, forceWebGL });
    renderer.setPixelRatio(Math.min(1.5, devicePixelRatio));  // at most 1.5 (ux-review S7)
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    renderer.outputColorSpace = THREE.SRGBColorSpace;
    renderer.shadowMap.enabled = true;
    renderer.shadowMap.type = THREE.PCFSoftShadowMap;
    container.appendChild(renderer.domElement);
    await renderer.init();
    const backend = renderer.backend?.isWebGPUBackend ? "webgpu" : "webgl2";

    const labels = new CSS2DRenderer({ element: labelLayer });
    const scene = new THREE.Scene();
    // Everything drawn sits under one clipping group, so the section cut is one plane for the whole scene.
    const root = new THREE.ClippingGroup();
    const cutPlane = new THREE.Plane(V(-1, 0, 0), 0);
    root.clippingPlanes = [cutPlane];
    root.enabled = false;
    root.clipShadows = true;
    scene.add(root);
    const camera = new THREE.PerspectiveCamera(32, 1, 0.1, 600);
    const controls = new OrbitControls(camera, renderer.domElement);
    controls.enableDamping = true;
    controls.dampingFactor = 0.08;
    controls.zoomToCursor = true;  // scroll zooms towards what is under the pointer
    controls.autoRotateSpeed = 0.7;
    controls.maxPolarAngle = Math.PI * 0.495;  // stay above the floor

    // Image-based lighting from a generated studio room (no asset file), a soft key light with shadows, a cool rim.
    const pmrem = new THREE.PMREMGenerator(renderer);
    scene.environment = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
    scene.environmentIntensity = 0.45;
    const key = new THREE.DirectionalLight(0xffffff, 2.4);
    key.position.set(-5, 20, 8);
    key.castShadow = true;
    key.shadow.mapSize.set(2048, 2048);
    key.shadow.radius = 5;
    key.shadow.bias = -0.0004;
    key.shadow.normalBias = 0.03;
    // The shadow map is drawn only when the scene changes (a model, explode, X-ray, a section, quality, a command),
    // not every frame: it is most of the draw calls and almost everything in it stands still. Fan wheels and flow
    // particles keep the shadow they had.
    key.shadow.autoUpdate = false;
    let shadowFrames = 2;
    const shadowDirty = (n = 2) => { shadowFrames = Math.max(shadowFrames, n); };
    scene.add(key, key.target);
    const rim = new THREE.DirectionalLight(0xbcd2ff, 0.7);
    rim.position.set(14, 8, -12);
    const fill = new THREE.HemisphereLight(0xdfe9ff, 0x1a1d22, 0.35);
    scene.add(rim, fill);

    // Floor: a shadow catcher plus the faded grid, so the equipment stands on something in either theme.
    const ground = new THREE.Mesh(new THREE.PlaneGeometry(400, 400), new THREE.ShadowMaterial({ opacity: 0.4 }));
    ground.rotation.x = -Math.PI / 2;
    ground.receiveShadow = true;
    ground.renderOrder = -2;
    const grid = new THREE.Mesh(new THREE.PlaneGeometry(1, 1),
      new THREE.MeshBasicMaterial({ transparent: true, depthWrite: false, toneMapped: false }));
    grid.rotation.x = -Math.PI / 2;
    grid.position.y = 0.002;
    grid.renderOrder = -1;
    scene.add(ground, grid);

    // Post-processing (TSL), one chain per quality level, made when first used:
    //   AO:    scene pass with normals -> ground-truth ambient occlusion (GTAO, full resolution) -> bloom -> FXAA
    //   MSAA:  scene pass with 4x multisampling -> bloom -> output transform (the edges are already smooth)
    //   plain: scene pass -> output transform -> FXAA
    const post = new THREE.PostProcessing(renderer);
    const bloomAmount = TSL.uniform(0.6), aoAmount = TSL.uniform(1), aoRadius = TSL.uniform(0.35);
    const graphs = {};
    function buildGraph(q) {
      const k = `${q.msaa}|${q.ao}|${q.bloom}`;
      if (!graphs[k]) {
        let n;
        if (q.ao) {
          const p = TSL.pass(scene, camera);
          p.setMRT(TSL.mrt({ output: TSL.output, normal: TSL.normalView }));
          const color = p.getTextureNode("output");
          const aoPass = ao(p.getTextureNode("depth"), p.getTextureNode("normal"), camera);
          aoPass.resolutionScale = 1;
          aoPass.radius = aoRadius;  // set to the model's size (fitLights)
          aoPass.thickness.value = 1;
          n = TSL.vec4(color.rgb.mul(TSL.mix(TSL.float(1), aoPass.getTextureNode().r, aoAmount)), color.a);
        } else {
          n = TSL.pass(scene, camera, q.msaa ? { samples: q.msaa } : {}).getTextureNode("output");
        }
        if (q.bloom) n = n.add(bloom(n, 0.6, 0.45, 0.85).mul(bloomAmount));
        n = TSL.renderOutput(n);
        graphs[k] = q.msaa ? n : fxaa(n);
      }
      post.outputColorTransform = false;
      post.outputNode = graphs[k];
      post.needsUpdate = true;
    }

    const frameFns = [];
    let model = null, P = theme(), fly = null, qi = DEFAULT_QUALITY, xrayOn = false, explodeF = 0, isolated = null, highlighted = null;

    function setQuality(i) {
      qi = Math.max(0, Math.min(QUALITY.length - 1, i));
      const q = QUALITY[qi];
      renderer.setPixelRatio(Math.min(q.dpr, devicePixelRatio));
      shadowDirty();
      buildGraph({ msaa: q.msaa, ao: q.ao && !xrayOn && P.ao !== false, bloom: q.bloom && P.bloom > 0 });
      resize();
    }

    function applyTheme() {
      P = theme();
      scene.background = new THREE.Color(P.bg);
      ground.material.opacity = P.shadow;
      bloomAmount.value = P.bloom;
      renderer.toneMappingExposure = P.exposure;
      grid.material.map?.dispose();
      grid.material.map = floorTexture(P.dark);
      grid.material.needsUpdate = true;
      xrayMat.color.set(P.xray);
      edgeMat.color.set(P.xray);
      setQuality(qi);
      model?.applyTheme?.(P);
    }

    function resize() {
      const w = container.clientWidth, h = container.clientHeight;
      renderer.setSize(w, h);
      labels.setSize(w, h);
      camera.aspect = w / h;
      camera.updateProjectionMatrix();
    }
    addEventListener("resize", resize);

    // ---- camera presets, relative to the model's bounds ----------------------------------------------------------
    // "hero" is the three-quarter view from the front and above.
    const DIRS = { hero: [-0.3, 0.36, 1], front: [0, 0.08, 1], top: [0, 1, 0.02], side: [1, 0.12, 0.02],
                   back: [0.35, 0.4, -1], iso: [1, 0.8, 1], fit: [-0.3, 0.36, 1] };
    // Camera on `dir` from the bounds' centre, just far enough that every corner of the bounds is in view.
    function preset(name, box = model.viewBounds?.[name] || model.bounds) {
      const c = box.getCenter(V(0, 0, 0));
      const dir = V(...(model.viewDirs?.[name] || DIRS[name] || DIRS.hero)).normalize();  // a model may face its own way
      const fwd = dir.clone().negate(), right = fwd.clone().cross(camera.up).normalize(), up = right.clone().cross(fwd);
      const H = container.clientHeight || innerHeight, free = Math.max(0.4, 1 - (inset.top + inset.bottom) / H);
      const tv = Math.tan(THREE.MathUtils.degToRad(camera.fov / 2)) * free, th = tv / free * camera.aspect;
      const margin = name === "fit" ? 1.12 : 1.08;  // room for the pins round the model
      // Centre the bounds on screen: shift the target to the middle of the corners' extent across the view.
      let x0 = Infinity, x1 = -Infinity, y0 = Infinity, y1 = -Infinity;
      const corners = [];
      for (const x of [box.min.x, box.max.x]) for (const y of [box.min.y, box.max.y]) for (const z of [box.min.z, box.max.z]) {
        const d = V(x, y, z).sub(c);
        corners.push(d);
        x0 = Math.min(x0, d.dot(right)); x1 = Math.max(x1, d.dot(right));
        y0 = Math.min(y0, d.dot(up)); y1 = Math.max(y1, d.dot(up));
      }
      const target = c.clone().addScaledVector(right, (x0 + x1) / 2).addScaledVector(up, (y0 + y1) / 2);
      let dist = 0;
      for (const d0 of corners) {
        const d = d0.clone().add(c).sub(target);
        const f = d.dot(fwd);
        dist = Math.max(dist, f + Math.abs(d.dot(right)) * margin / th, f + Math.abs(d.dot(up)) * margin / tv);
      }
      // panels cover the top and bottom: move the camera so the model sits in the middle of the free band
      const shift = (inset.bottom - inset.top) / H * dist * tv / free;
      target.addScaledVector(up, -shift);
      return { pos: target.clone().addScaledVector(dir, dist), target };
    }
    let lastView = "hero", userMoved = false;
    controls.addEventListener("start", () => { userMoved = true; fly = null; });
    addEventListener("resize", () => { if (model && !userMoved && lastView) view(lastView, false); });
    // The React shell draws its bars over the view and says how much they cover ({pm: "inset", top, bottom} in px),
    // so the camera presets frame the model in the band left between them (item 10).
    addEventListener("message", (e) => {
      const d = e.data;
      if (!d || d.pm !== "inset" || e.source !== parent) return;
      const next = { top: Math.max(0, +d.top || 0), bottom: Math.max(0, +d.bottom || 0) };
      if (next.top === inset.top && next.bottom === inset.bottom) return;
      inset = next;
      if (model && !userMoved && lastView) view(lastView, false);
    });
    const flyTo = (to, secs = 0.8) => { fly = { from: camera.position.clone(), fromT: controls.target.clone(), to, t: 0, secs }; };
    function view(name, animate = true) {
      if (!DIRS[name]) throw new Error(`unknown view ${name}; known: ${Object.keys(DIRS).join(", ")}`);
      lastView = name;
      userMoved = false;
      const to = preset(name);
      if (!animate) {
        camera.position.copy(to.pos);
        controls.target.copy(to.target);
        controls.update();
        return;
      }
      flyTo(to);
    }
    // Fly to a point, keeping the current viewing direction, close enough to read its labels.
    function focus(p, dist = 7) {
      const dir = camera.position.clone().sub(controls.target).normalize();
      lastView = null;
      flyTo({ pos: p.clone().addScaledVector(dir, dist), target: p.clone() });
    }
    // Fly so that a box fills the view, from the current direction (or a named one).
    function focusBox(box, dirName = null) {
      const dir = dirName ? null : camera.position.clone().sub(controls.target).normalize();
      if (dir) DIRS._cur = [dir.x, dir.y, dir.z];
      const to = preset(dirName || "_cur", box);
      lastView = null;
      flyTo(to);
    }
    // Zoom by a factor along the current line of sight, animated, within the orbit limits.
    function zoom(f) {
      const off = camera.position.clone().sub(controls.target);
      const d = THREE.MathUtils.clamp(off.length() * f, controls.minDistance, controls.maxDistance);
      lastView = null;
      flyTo({ pos: controls.target.clone().addScaledVector(off.normalize(), d), target: controls.target.clone() });
    }
    // Set the camera exactly (an external caller restoring a view).
    function setCamera({ position, target, fov } = {}, animate = true) {
      if (fov) { camera.fov = fov; camera.updateProjectionMatrix(); }
      const to = { pos: position ? V(...position) : camera.position.clone(), target: target ? V(...target) : controls.target.clone() };
      lastView = null;
      if (animate) flyTo(to); else { camera.position.copy(to.pos); controls.target.copy(to.target); controls.update(); }
    }

    function fitLights(box) {
      const c = box.getCenter(V(0, 0, 0)), s = box.getSize(V(0, 0, 0)), r = Math.max(s.x, s.z, s.y) * 0.75 + 2;
      key.target.position.copy(c);
      key.position.copy(c).add(V(-0.25, 1, 0.4).normalize().multiplyScalar(r * 2.2));
      Object.assign(key.shadow.camera, { left: -r, right: r, top: r, bottom: -r, near: 0.5, far: r * 5 });
      key.shadow.camera.updateProjectionMatrix();
      key.shadow.mapSize.setScalar(r > 18 ? 4096 : 2048);
      shadowDirty();
      grid.scale.set(r * 2.6, r * 2.6, 1);
      grid.position.set(c.x, 0.002, c.z);
      aoRadius.value = THREE.MathUtils.clamp(s.length() * 0.02, 0.25, 0.9);
    }

    function setModel(m) {
      model = m;
      if (m.group.parent !== root) root.add(m.group);
      model.bounds ??= new THREE.Box3().setFromObject(model.group);
      model.heroDistance = preset("hero").pos.distanceTo(preset("hero").target);
      const s = model.bounds.getSize(V(0, 0, 0)).length();
      controls.maxDistance = s * 2.5;
      controls.minDistance = 1.2;
      camera.far = Math.max(200, s * 6);
      camera.updateProjectionMatrix();
      fitLights(model.bounds);
      applyTheme();
    }

    // ---- view modes ----------------------------------------------------------------------------------------------
    // X-ray: shells turn into a fresnel glass in the theme's x-ray colour with their edges drawn; the parts that
    // carry points, pipes, flow and sensors stay solid, so what the graph knows stands out.
    const xrayMat = new THREE.MeshBasicNodeMaterial({ transparent: true, depthWrite: false, side: THREE.DoubleSide,
                                                     blending: THREE.AdditiveBlending, toneMapped: false });
    {
      const f = TSL.float(1).sub(TSL.normalView.dot(TSL.positionViewDirection).abs()).pow(2.2);
      xrayMat.colorNode = TSL.color(P.xray);
      xrayMat.opacityNode = f.mul(0.55).add(0.035);
      xrayMat.color = new THREE.Color(P.xray);
      // the colour follows the theme through a uniform
      const u = TSL.uniform(new THREE.Color(P.xray));
      xrayMat.colorNode = u;
      xrayMat.color = u.value;
    }
    const edgeMat = new THREE.LineBasicMaterial({ color: P.xray, transparent: true, opacity: 0.5, depthWrite: false,
                                                  toneMapped: false });
    const edgeCache = new Map();
    const swapped = new Map();  // mesh -> original material
    function solid(o) {
      // what stays solid in X-ray / isolate: tagged functional, sensors, flow particles, pipes, and point parts;
      // never a cover (the closed front of a casing: X-ray is how the inside shows)
      if (o.userData.cover) return false;
      for (let n = o; n && n !== model.group; n = n.parent) {
        if (n.userData.functional || n.userData.keep) return true;
        if (n.name?.startsWith("sensor:")) return true;
        if (model.pointParts?.has(n.name)) return true;
      }
      return o.isInstancedMesh && o.material?.emissiveIntensity > 0.5;  // particles and chevrons
    }
    // building fabric (deck, roof, wall) in X-ray: a faint flat glass with no edges, so stacked members (joists, ribs)
    // do not add up to a glare over the unit, and what is behind it still shows
    const fabricMat = new THREE.MeshBasicMaterial({ color: 0x8fa3b8, transparent: true, opacity: 0.07, depthWrite: false });
    const isFabric = o => { for (let n = o; n && n !== model.group; n = n.parent) if (n.userData.noExplode) return true; return false; };
    function ghostMesh(o, keep) {
      if (!o.isMesh || o === ground) return;
      if (keep(o)) {
        restoreMesh(o);
        if (xrayOn && isPipe(o)) { if (!o.userData.castX) o.userData.castX = { cast: o.castShadow }; o.castShadow = false; }
        return;
      }
      if (!swapped.has(o)) swapped.set(o, { mat: o.material, cast: o.castShadow });
      o.castShadow = false;
      if (isFabric(o)) { o.material = fabricMat; return; }
      o.material = xrayMat;
      // outlines only on parts big enough to read (bolts, rods and the like add draw calls and glare, not shape)
      const gb = o.geometry?.boundingSphere || (o.geometry?.computeBoundingSphere(), o.geometry?.boundingSphere);
      const big = gb && gb.radius * Math.max(o.scale.x, o.scale.y, o.scale.z) > 0.09;
      if (big && !o.isInstancedMesh && o.geometry?.attributes?.position?.count < 6000) {
        let e = o.userData.edges;
        if (!e) {
          let g = edgeCache.get(o.geometry);
          if (!g) { g = new THREE.EdgesGeometry(o.geometry, 28); edgeCache.set(o.geometry, g); }
          e = o.userData.edges = new THREE.LineSegments(g, edgeMat);
          e.raycast = () => {};
          o.add(e);
        }
        e.visible = true;
      }
    }
    const isPipe = o => { for (let n = o; n && n !== model.group; n = n.parent) if (n.userData.pipe) return true; return false; };
    function restoreMesh(o) {
      if (o.userData.castX && !xrayOn) { o.castShadow = o.userData.castX.cast; delete o.userData.castX; }
      const s = swapped.get(o);
      if (s) { o.material = s.mat; o.castShadow = s.cast; swapped.delete(o); }
      if (o.userData.edges) o.userData.edges.visible = false;
    }
    function applyGhosts() {
      if (!model) return;
      const isoSet = isolated && new Set(isolated);
      const inIso = o => { for (let n = o; n; n = n.parent) if (isoSet.has(n)) return true; return false; };
      const keep = isoSet ? (o => inIso(o)) : (o => solid(o));
      const ghosting = xrayOn || !!isoSet;
      model.group.traverse(o => { if (o.isMesh && !o.isLineSegments) (ghosting ? ghostMesh(o, keep) : restoreMesh(o)); });
      setQuality(qi);  // marks the shadow for a redraw
    }
    function setXray(on) {
      xrayOn = !!on;
      if (typeof Parts !== "undefined") Parts.setPipeGlass(xrayOn);  // pipe jackets turn to glass: the water shows
      applyGhosts();
    }
    // Isolate: only these objects stay solid (a component chapter, a unit in the plant); null shows everything.
    function isolate(objs) { isolated = objs && objs.length ? objs : null; applyGhosts(); }

    // Highlight: the objects glow in the accent colour, pulsing, until cleared.
    const glowMats = new Map();
    function highlight(objs) {
      for (const [o, mat] of glowMats) { if (o.material?.userData?.glow) o.material = mat; }
      glowMats.clear();
      highlighted = objs && objs.length ? objs : null;
      if (!highlighted) return;
      const accent = new THREE.Color(P.accent || "#1792e5");
      for (const obj of highlighted) obj.traverse(o => {
        if (!o.isMesh || o.isLineSegments || o.material === xrayMat || glowMats.has(o)) return;
        const m = o.material.clone();
        if (m.emissive) { m.emissive = accent.clone(); m.emissiveIntensity = 0.6; }
        m.userData = { glow: true };
        glowMats.set(o, o.material);
        o.material = m;
      });
    }
    frameFns.push(t => {
      if (!highlighted) return;
      const k = 0.35 + 0.45 * (0.5 + 0.5 * Math.sin(t * 4));
      for (const o of glowMats.keys()) if (o.material.userData?.glow && o.material.emissive) o.material.emissiveIntensity = k;
    });

    // Explode: parts move away from the model's centre (more sideways than up), the enclosure panels furthest, so
    // the inside opens up. Point pins ride with their parts (they are children of the parts).
    let explodeBase = null;
    const SHELL = /casing|cabinet|enclosure|shell|housing_panel|front_wall|roof|door|panel_set|skin/;
    function explodeTargets() {
      const out = [];
      let c = model.bounds.getCenter(V(0, 0, 0)), size = model.bounds.getSize(V(0, 0, 0)).length();
      const push = (o, shell) => {
        const b = new THREE.Box3().setFromObject(o);
        if (b.isEmpty()) return;
        const d = b.getCenter(V(0, 0, 0)).sub(c).multiply(V(1, 0.55, 1));
        d.y = Math.max(d.y, 0);  // nothing goes down: parts stay above the floor and clear of the bottom toolbar
        if (d.length() < size * 0.02) d.set(0, shell ? size * 0.1 : 0, shell ? size * 0.06 : 0);
        const ks = model.explodeScale || 1;
        out.push({ o, base: o.position.clone(), dir: o.parent.worldToLocal(o.getWorldPosition(V(0, 0, 0)).add(d)).sub(o.position), k: (shell ? 1.6 : 1) * ks,
                   wb: b, wd: d.clone() });
      };
      const roots = model.explodeRoots?.() || [model.group];
      for (const unit of roots) {
        if (roots.length > 1) {  // several units (the plant): each opens up round its own centre, in place
          const ub = new THREE.Box3().setFromObject(unit);
          c = ub.getCenter(V(0, 0, 0)); size = ub.getSize(V(0, 0, 0)).length() * 0.5;
        }
        const from = out.length;
        for (const o of unit.children) {
          if (o.isCSS2DObject || o.userData.noExplode) continue;
          if (SHELL.test(o.name || "") && o.children.length > 1) { for (const ch of o.children) if (!ch.isCSS2DObject) push(ch, true); }
          else push(o, false);
        }
        // a label rides with the part it names: the nearest part that is not a casing panel (else the nearest one)
        const mine = out.slice(from).map(t => ({ t, b: new THREE.Box3().setFromObject(t.o) }));
        for (const l of unit.children) {
          if (!l.isCSS2DObject || l.userData.noExplode || !mine.length) continue;
          const at = l.getWorldPosition(V(0, 0, 0));
          const near = arr => arr.reduce((a, m) => { const d = m.b.distanceToPoint(at); return d < a.d ? { m, d } : a; }, { m: null, d: Infinity }).m;
          const m = near(mine.filter(m => m.t.k === 1)) || near(mine);
          if (!m) continue;
          const o = m.t.o, w0 = o.parent.localToWorld(m.t.base.clone()), w1 = o.parent.localToWorld(m.t.base.clone().add(m.t.dir));
          const wd = w1.clone().sub(w0);
          out.push({ o: l, base: l.position.clone(), dir: l.parent.worldToLocal(at.clone().add(wd)).sub(l.position), k: m.t.k,
                     wb: new THREE.Box3(at.clone(), at.clone()), wd });
        }
      }
      return out;
    }
    function setExplode(f) {
      explodeF = THREE.MathUtils.clamp(+f || 0, 0, 1);
      if (!model) return;
      if (!explodeBase) { if (!explodeF) return; explodeBase = explodeTargets(); }
      const e = explodeF * explodeF * (3 - 2 * explodeF) * 1.1;  // smoothstep
      for (const t of explodeBase) t.o.position.copy(t.base).addScaledVector(t.dir, e * t.k);
      shadowDirty();
      // on a preset view the camera keeps the opened-up model (and its labels) in frame
      if (lastView && !userMoved) {
        const box = (model.viewBounds?.[lastView] || model.bounds).clone();
        for (const t of explodeBase) if (t.wb) box.union(t.wb.clone().translate(t.wd.clone().multiplyScalar(e * t.k)));
        const to = preset(lastView, box);
        if (lastView === "hero") model.heroDistance = to.pos.distanceTo(to.target);  // cards keep their detail level
        fly = null;
        camera.position.copy(to.pos); controls.target.copy(to.target); controls.update();
      }
      if (!explodeF) { explodeBase = null; }
      model.onExplode?.(explodeF);
    }

    // Section cut: one plane across the scene along x, y or z, at 0-1 of the model's extent; `flip` keeps the
    // other side.
    let section = { on: false, axis: "x", at: 0.5, flip: false };
    function setSection(s = {}) {
      section = { ...section, ...s };
      const b = model.bounds, ax = section.axis;
      const pos = b.min[ax] + (b.max[ax] - b.min[ax]) * section.at;
      const n = V(0, 0, 0); n[ax] = section.flip ? 1 : -1;
      cutPlane.normal.copy(n);
      cutPlane.constant = section.flip ? -pos : pos;
      root.enabled = !!section.on;
      shadowDirty();
      return section;
    }
    const clipped = p => root.enabled && cutPlane.distanceToPoint(p) < 0;

    // ---- loop ----------------------------------------------------------------------------------------------------
    const clock = new THREE.Clock();
    let running = true, frames = 0, adapt = { t: 0, n: 0, fps: 0, auto: true, lowFor: 0, highFor: 0 }, info = {};
    function frame() {
      if (!running) return;
      frames++;
      const dt = Math.min(clock.getDelta(), 0.1), t = clock.elapsedTime;
      // frame rate over half-second windows; step quality down below 50 fps, up again above 58 fps after a while
      adapt.t += dt; adapt.n++;
      if (adapt.t >= 0.5) {
        adapt.fps = adapt.n / adapt.t;
        adapt.t = 0; adapt.n = 0;
        if (adapt.auto && !document.hidden) {
          // Below 55 fps for 2 s: one step down, and never back above it (a level that could not hold 60 once will
          // not later; going back up only to drop again shows as stutter). Above 58 for 10 s: try one step up.
          if (adapt.fps < 55) { adapt.lowFor++; adapt.highFor = 0; } else if (adapt.fps > 58) { adapt.highFor++; adapt.lowFor = 0; }
          // A step down that did not raise the frame rate means the browser caps it (battery saver, a 30 Hz screen,
          // a background tab), not the GPU: go back up and stop stepping down, rather than ending at "low" for nothing.
          if (adapt.tried && ++adapt.tried.windows >= 4) {
            if (adapt.fps < adapt.tried.fps + 4) { setQuality(adapt.tried.qi); adapt.cap = adapt.tried.qi; adapt.floor = adapt.tried.qi; }
            adapt.tried = null; adapt.lowFor = 0;
          }
          if (adapt.lowFor >= 4 && qi < QUALITY.length - 1 && !adapt.tried && (adapt.floor === undefined || qi < adapt.floor)) {
            adapt.tried = { qi, fps: adapt.fps, windows: 0 };
            setQuality(qi + 1); adapt.lowFor = 0; adapt.cap = qi;
          }
          if (adapt.highFor >= 20 && qi > (adapt.cap ?? DEFAULT_QUALITY)) { setQuality(qi - 1); adapt.highFor = 0; adapt.lowFor = -6; }
        }
      }
      if (fly) {
        fly.t = Math.min(1, fly.t + dt / fly.secs);
        const e = fly.t < 0.5 ? 4 * fly.t ** 3 : 1 - (-2 * fly.t + 2) ** 3 / 2;
        camera.position.lerpVectors(fly.from, fly.to.pos, e);
        controls.target.lerpVectors(fly.fromT, fly.to.target, e);
        if (fly.t === 1) fly = null;
      }
      controls.update();
      for (const f of frameFns) f(t, dt);
      model?.update?.(t, dt);
      key.shadow.needsUpdate = shadowFrames > 0;
      if (shadowFrames > 0) shadowFrames--;
      post.render();
      labels.render(scene, camera);
      if (!(++nFrame % 6)) declutter();
      info = renderer.info?.render || {};
    }
    // Component names (the model's own labels) and the "no point in source" chip keep clear of each other: where
    // two meet on screen, the later one fades until the view moves apart. Point cards place themselves round the
    // ones shown (labels.js).
    let nFrame = 0;
    // In order of what matters: a unit's tag (plant) always shows and takes its place first, then the air and water
    // stream names, then part names ("Isolation valve", "Discharge"), then the "no point" chip (ux-review K4: part
    // names piled up on the plant).
    function declutter() {
      const kept = [];
      // Unit tags always show. One that would land on another is lifted above it (CSS `translate`, which the label
      // renderer's `transform` leaves alone), so pumps side by side stack their tags instead of piling them up.
      const tags = [...labelLayer.querySelectorAll(".tag")].map(el => {
        const lift = +(el.dataset.lift || 0), r = el.getBoundingClientRect();
        return { el, lift, r: { left: r.left, right: r.right, top: r.top - lift, bottom: r.bottom - lift, width: r.width } };
      }).filter(t => t.r.width).sort((a, b) => b.r.bottom - a.r.bottom);
      for (const t of tags) {
        let { top, bottom } = t.r, lift = 0;
        for (let i = 0; i < 6; i++) {
          const k = kept.find(k => t.r.left < k.right + 4 && t.r.right + 4 > k.left && top < k.bottom + 2 && bottom + 2 > k.top);
          if (!k) break;
          const up = bottom - k.top + 4;
          lift -= up; top -= up; bottom -= up;
        }
        if (lift !== t.lift) { t.el.dataset.lift = String(lift); t.el.style.translate = lift ? `0 ${lift}px` : ""; }
        kept.push({ left: t.r.left, right: t.r.right, top, bottom });
      }
      for (const sel of [".stream", ".note", ".nopoint"]) for (const el of labelLayer.querySelectorAll(sel)) {
        if (el.style.display === "none") continue;
        const r = el.getBoundingClientRect();
        if (!r.width) continue;
        const hit = kept.some(k => r.left < k.right + 4 && r.right + 4 > k.left && r.top < k.bottom + 2 && r.bottom + 2 > k.top);
        el.dataset.crowd = hit ? "1" : "";
        el.style.opacity = hit ? "0" : "";
        el.style.pointerEvents = hit ? "none" : "";
        if (!hit) kept.push(r);
      }
    }
    renderer.setAnimationLoop(frame);
    // Pause rendering when the tab is hidden.
    document.addEventListener("visibilitychange", () => {
      if (document.hidden) { running = false; renderer.setAnimationLoop(null); }
      else if (!running) { running = true; clock.getDelta(); renderer.setAnimationLoop(frame); }
    });
    applyTheme();
    resize();

    return {
      scene, root, camera, renderer, controls, backend, labelLayer,
      view, focus, focusBox, zoom, setCamera, setModel, applyTheme, preset,
      setXray, isolate, highlight, setExplode, setSection, clipped,
      onFrame: f => frameFns.push(f),
      frames: () => frames,
      shadowDirty,
      theme: () => P,
      views: () => Object.keys(DIRS).filter(k => !k.startsWith("_")),
      setQuality: (name) => {
        if (name === "auto") { Object.assign(adapt, { auto: true, tried: null, floor: undefined, cap: undefined }); return; }
        const i = QUALITY.findIndex(q => q.name === name);
        if (i < 0) throw new Error(`unknown quality ${name}; known: auto, ${QUALITY.map(q => q.name).join(", ")}`);
        adapt.auto = false;
        setQuality(i);
      },
      state: () => ({
        camera: { position: camera.position.toArray().map(v => +v.toFixed(3)), target: controls.target.toArray().map(v => +v.toFixed(3)) },
        view: lastView, xray: xrayOn, explode: +explodeF.toFixed(3), section: { ...section },
      }),
      stats: () => ({ fps: +adapt.fps.toFixed(1), backend, quality: QUALITY[qi].name, auto: adapt.auto,
                      calls: info.drawCalls ?? info.calls ?? null, triangles: info.triangles ?? null }),
      label: (text, cls = "stream") => {
        const d = document.createElement("div");
        d.className = cls;
        d.textContent = text;
        return new CSS2DObject(d);
      },
    };
  }

  return { createViewer, theme, QUALITY };
})();
