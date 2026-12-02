// The site around the building (Realistic mode): a painted ground plan, trees, parked cars, street lights and a
// few neighbouring blocks. Everything is procedural; nothing here is data. `setSeason` dresses it for the time of
// year and the weather (env.js): autumn colours, bare winter crowns, snow lying, wet ground.
import * as THREE from "three";
import { W, DEP } from "./data.js";

const SIZE = 420, PX = 4096, S = PX / SIZE;           // ground texture covers SIZE metres
const toPx = v => (v + SIZE / 2) * S;

// A 512 px tile of 3 px light and dark specks of random strength, painted once as pixels and laid as a pattern. The
// ground used to paint each speck with its own fillRect (260,000 on the lawn alone): a quarter of a second with the
// page frozen on every visit (ux-review S4).
let NOISE = null;
function noiseTile() {
  if (NOISE) return NOISE;
  const N = 512, c = document.createElement("canvas"); c.width = c.height = N; const g = c.getContext("2d");
  const img = g.createImageData(N, N), d = img.data;
  for (let i = 0, n = N * N / 55; i < n; i++) {
    const v = Math.random() - .5, x0 = Math.random() * N | 0, y0 = Math.random() * N | 0, col = v > 0 ? 255 : 0, a = Math.abs(v) * 255;
    for (let dy = 0; dy < 3; dy++) for (let dx = 0; dx < 3; dx++) {
      const k = (((y0 + dy) % N) * N + (x0 + dx) % N) * 4; d[k] = d[k + 1] = d[k + 2] = col; d[k + 3] = a; }
  }
  g.putImageData(img, 0, 0);
  return NOISE = c;
}

function groundTexture() {
  const c = document.createElement("canvas"); c.width = c.height = PX; const g = c.getContext("2d");
  const specks = g.createPattern(noiseTile(), "repeat");
  // a base colour, then the specks at up to ±amp/2 (as the per-speck painting did)
  const fillNoise = (x, y, w, h, base, amp) => { g.fillStyle = base; g.fillRect(x, y, w, h);
    g.save(); g.globalAlpha = amp; g.fillStyle = specks; g.fillRect(x, y, w, h); g.restore(); };
  fillNoise(0, 0, PX, PX, "#5d7346", .18);                                           // lawn
  for (let i = 0; i < 300; i++) { g.fillStyle = `rgba(40,60,25,${Math.random() * .12})`; g.beginPath(); g.arc(Math.random() * PX, Math.random() * PX, 20 + Math.random() * 120, 0, 7); g.fill(); }
  const rect = (x0, z0, x1, z1, col, amp = .08) => fillNoise(toPx(x0), toPx(z0), (x1 - x0) * S, (z1 - z0) * S, col, amp);
  // roads: a main street to the south and one to the west
  rect(-SIZE / 2, 62, SIZE / 2, 78, "#3a3c3f", .1); rect(-92, -SIZE / 2, -78, SIZE / 2, "#3a3c3f", .1);
  g.strokeStyle = "rgba(240,220,120,.85)"; g.lineWidth = .25 * S; g.setLineDash([3 * S, 3 * S]);
  g.beginPath(); g.moveTo(0, toPx(70)); g.lineTo(PX, toPx(70)); g.stroke(); g.beginPath(); g.moveTo(toPx(-85), 0); g.lineTo(toPx(-85), PX); g.stroke(); g.setLineDash([]);
  // sidewalks
  rect(-SIZE / 2, 58, SIZE / 2, 62, "#b9b5ac", .06); rect(-78, -SIZE / 2, -74, SIZE / 2, "#b9b5ac", .06);
  // plaza around the building, entry walk to the street
  rect(-W / 2 - 7, -DEP / 2 - 6, W / 2 + 7, DEP / 2 + 9, "#c4c0b6", .07);
  g.strokeStyle = "rgba(0,0,0,.07)"; g.lineWidth = 2;
  for (let x = -W / 2 - 7; x < W / 2 + 7; x += 1.5) { g.beginPath(); g.moveTo(toPx(x), toPx(-DEP / 2 - 6)); g.lineTo(toPx(x), toPx(DEP / 2 + 9)); g.stroke(); }
  rect(-10, DEP / 2 + 9, -2, 58, "#c4c0b6", .07);
  // parking lot east, with stalls
  rect(W / 2 + 14, -DEP / 2 - 4, W / 2 + 74, DEP / 2 + 26, "#45474a", .1);
  g.strokeStyle = "rgba(255,255,255,.8)"; g.lineWidth = .15 * S;
  for (const row of [-DEP / 2 + 1, -DEP / 2 + 6.2, 4, 9.2, 20, 25.2]) for (let x = W / 2 + 18; x <= W / 2 + 70; x += 2.6) {
    g.beginPath(); g.moveTo(toPx(x), toPx(row)); g.lineTo(toPx(x), toPx(row + 5)); g.stroke(); }
  rect(W / 2 + 7, 2, W / 2 + 14, 8, "#45474a", .1); // drive aisle from the plaza
  // planting beds around the plaza
  for (const [x0, z0, x1, z1] of [[-W / 2 - 7, DEP / 2 + 9, -12, DEP / 2 + 16], [0, DEP / 2 + 9, W / 2 + 7, DEP / 2 + 16]]) rect(x0, z0, x1, z1, "#4a5a35", .25);
  const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 16;
  return t;
}

function snowTexture() {
  const N = 1024, k = N / SIZE, c = document.createElement("canvas"); c.width = c.height = N; const g = c.getContext("2d");
  const at = v => (v + SIZE / 2) * k;
  g.fillStyle = "rgba(250,252,255,.97)"; g.fillRect(0, 0, N, N);
  for (let i = 0; i < 40000; i++) { g.fillStyle = `rgba(200,210,225,${Math.random() * .25})`; g.fillRect(Math.random() * N, Math.random() * N, 2, 2); }
  // cleared: roads and sidewalks, the plaza and the entry walk, the car park; a little slush stays
  g.globalCompositeOperation = "destination-out";
  const clear = (x0, z0, x1, z1, a) => { g.fillStyle = `rgba(0,0,0,${a})`; g.fillRect(at(x0), at(z0), (x1 - x0) * k, (z1 - z0) * k); };
  clear(-SIZE / 2, 58, SIZE / 2, 78, .8); clear(-92, -SIZE / 2, -74, SIZE / 2, .8);
  clear(-W / 2 - 7, -DEP / 2 - 6, W / 2 + 7, DEP / 2 + 9, .6); clear(-10, DEP / 2 + 9, -2, 58, .65);
  clear(W / 2 + 14, -DEP / 2 - 4, W / 2 + 74, DEP / 2 + 26, .55); clear(W / 2 + 7, 2, W / 2 + 14, 8, .6);
  g.globalCompositeOperation = "source-over";
  const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; return t;
}

export function buildSite() {
  const site = new THREE.Group();
  // ground with a hole for the basement, so peeling floors reveals the plant room
  const shape = new THREE.Shape([new THREE.Vector2(-SIZE / 2, -SIZE / 2), new THREE.Vector2(SIZE / 2, -SIZE / 2), new THREE.Vector2(SIZE / 2, SIZE / 2), new THREE.Vector2(-SIZE / 2, SIZE / 2)]);
  shape.holes.push(new THREE.Path([new THREE.Vector2(-W / 2, -DEP / 2), new THREE.Vector2(-W / 2, DEP / 2), new THREE.Vector2(W / 2, DEP / 2), new THREE.Vector2(W / 2, -DEP / 2)]));
  const gg = new THREE.ShapeGeometry(shape);
  const uv = gg.attributes.uv, p = gg.attributes.position;
  for (let i = 0; i < uv.count; i++) uv.setXY(i, (p.getX(i) + SIZE / 2) / SIZE, (p.getY(i) + SIZE / 2) / SIZE);
  const groundMat = new THREE.MeshStandardMaterial({ map: groundTexture(), roughness: .95 });
  const ground = new THREE.Mesh(gg, groundMat);
  ground.rotation.x = -Math.PI / 2; ground.position.y = -.02; ground.receiveShadow = true;
  // Rotating -90° about X maps local +Y to world -Z; with the canvas's flipY that keeps north (−z) at the top row.
  site.add(ground);

  // trees: trunk + two foliage clusters, instanced, varied size and colour
  const rnd = (a, b) => a + Math.random() * (b - a);
  const spots = [];
  for (let x = -SIZE / 2 + 10; x < SIZE / 2; x += 11) { spots.push([x + rnd(-2, 2), 56]); spots.push([x + rnd(-2, 2), 81]); }
  for (let z = -SIZE / 2 + 10; z < SIZE / 2; z += 11) { spots.push([-72, z + rnd(-2, 2)]); spots.push([-96, z + rnd(-2, 2)]); }
  for (let i = 0; i < 26; i++) spots.push([rnd(-W / 2 - 4, -14), rnd(DEP / 2 + 10, DEP / 2 + 15)], [rnd(2, W / 2 + 4), rnd(DEP / 2 + 10, DEP / 2 + 15)]);
  for (let i = 0; i < 70; i++) { const a = Math.random() * Math.PI * 2, r = rnd(70, 190); spots.push([Math.cos(a) * r, Math.sin(a) * r - 60]); }
  const ok = ([x, z]) => !(Math.abs(x) < W / 2 + 8 && z > -DEP / 2 - 7 && z < DEP / 2 + 9) && !(x > W / 2 + 12 && x < W / 2 + 76 && z > -DEP / 2 - 6 && z < DEP / 2 + 28)
    && !(z > 60 && z < 80) && !(x > -94 && x < -76) && Math.hypot(x - 160, z + 120) > 40;
  const trees = spots.filter(ok);
  const trunk = new THREE.InstancedMesh(new THREE.CylinderGeometry(.18, .28, 1, 8).translate(0, .5, 0), new THREE.MeshStandardMaterial({ color: 0x4b3a2a, roughness: 1 }), trees.length);
  // foliage: a lumpy sphere (low-frequency noise on the radius) reads as a canopy rather than a gem
  const leafGeo = new THREE.IcosahedronGeometry(1, 5), pos = leafGeo.attributes.position;
  const seeds = Array.from({ length: 6 }, () => new THREE.Vector3().randomDirection());
  for (let i = 0; i < pos.count; i++) {
    const v = new THREE.Vector3().fromBufferAttribute(pos, i).normalize();
    let r = 1; seeds.forEach((s, k) => r += Math.max(0, v.dot(s)) ** 3 * (k % 2 ? .16 : -.1));
    r += Math.sin(v.x * 9) * Math.sin(v.y * 11) * Math.sin(v.z * 7) * .05; v.multiplyScalar(r); pos.setXYZ(i, v.x, v.y, v.z);
  }
  leafGeo.computeVertexNormals();
  const leafTex = (() => { const c = document.createElement("canvas"); c.width = c.height = 256; const g = c.getContext("2d");
    g.fillStyle = "#808080"; g.fillRect(0, 0, 256, 256);
    for (let i = 0; i < 5000; i++) { g.fillStyle = `rgba(${Math.random() > .5 ? "255,255,255" : "0,0,0"},${Math.random() * .35})`; g.beginPath(); g.arc(Math.random() * 256, Math.random() * 256, 1 + Math.random() * 3, 0, 7); g.fill(); }
    const t = new THREE.CanvasTexture(c); t.wrapS = t.wrapT = THREE.RepeatWrapping; t.repeat.set(3, 3); return t; })();
  const leaves = new THREE.InstancedMesh(leafGeo, new THREE.MeshStandardMaterial({ color: 0xffffff, roughness: .95, bumpMap: leafTex, bumpScale: 2.5 }), trees.length * 2);
  const o = new THREE.Object3D(), col = new THREE.Color();
  // per leaf cluster: where it sits, its summer and autumn colours, whether its tree keeps its leaves (a quarter are
  // evergreens) and when in the season it turns (so a street doesn't change colour all at once)
  const leafData = [];
  const AUTUMN = [[.02, .62, .28], [.05, .68, .31], [.08, .72, .34], [.11, .66, .36], [.13, .55, .32], [.0, .5, .23]];
  trees.forEach(([x, z], i) => {
    const s = rnd(.8, 1.4), h = rnd(3, 5) * s;
    o.position.set(x, 0, z); o.scale.set(s, h, s); o.rotation.set(0, 0, 0); o.updateMatrix(); trunk.setMatrixAt(i, o.matrix);
    for (let k = 0; k < 2; k++) {
      o.position.set(x + rnd(-.6, .6) * s, h + (k ? 1.6 : .6) * s, z + rnd(-.6, .6) * s); const r = (k ? 1.7 : 2.4) * s;
      o.scale.set(r, r * rnd(.85, 1.1), r); o.rotation.y = Math.random() * 6; o.updateMatrix(); leaves.setMatrixAt(i * 2 + k, o.matrix);
      leaves.setColorAt(i * 2 + k, col.setHSL(rnd(.2, .29), rnd(.3, .48), rnd(.18, .28)));
      if (k === 0) leafData.push({ ever: Math.random() < .25, when: Math.random(), blossom: Math.random() < .15,
        autumn: new THREE.Color().setHSL(...AUTUMN[Math.floor(Math.random() * AUTUMN.length)]) });
      const d = leafData[i]; (d.parts ??= []).push({ m: o.matrix.clone(), summer: col.clone() });
    }
  });
  // Everything that is not the building or its ground sits in `extras`, so it can be switched off.
  const extras = new THREE.Group(); site.add(extras);
  trunk.castShadow = leaves.castShadow = true; leaves.receiveShadow = true; extras.add(trunk, leaves);

  // parked cars
  const cars = [];
  for (const [row, ry] of [[-DEP / 2 + 3.5, 0], [-DEP / 2 + 8.7, 0], [6.5, 0], [11.7, 0], [22.5, 0], [27.7, 0]])
    for (let x = W / 2 + 19.3; x <= W / 2 + 69; x += 2.6) if (Math.random() < .72) cars.push([x, row - 1, ry]);
  for (let i = 0; i < 9; i++) cars.push([rnd(-SIZE / 2, SIZE / 2), i % 2 ? 66.5 : 73.5, Math.PI / 2]);
  const bodyG = new THREE.BoxGeometry(1.8, .7, 4.3).translate(0, .55, 0), cabG = new THREE.BoxGeometry(1.6, .55, 2.2).translate(0, 1.15, -.2);
  const body = new THREE.InstancedMesh(bodyG, new THREE.MeshPhysicalMaterial({ color: 0xffffff, roughness: .25, metalness: .6, clearcoat: 1 }), cars.length);
  const cab = new THREE.InstancedMesh(cabG, new THREE.MeshPhysicalMaterial({ color: 0x1a2128, roughness: .05, metalness: .5, clearcoat: 1 }), cars.length);
  const palette = [0xe8e8e8, 0x1c1c1c, 0x8a8f96, 0x2e4a6b, 0x8c2a24, 0xd0d3d6, 0x3b3f44];
  cars.forEach(([x, z, ry], i) => { o.position.set(x, 0, z); o.scale.set(1, 1, 1); o.rotation.set(0, ry, 0); o.updateMatrix();
    body.setMatrixAt(i, o.matrix); cab.setMatrixAt(i, o.matrix); body.setColorAt(i, col.setHex(palette[i % palette.length])); });
  body.castShadow = cab.castShadow = true; extras.add(body, cab);

  // street and plaza lights (their heads glow at night)
  const lamps = [];
  for (let x = -SIZE / 2 + 15; x < SIZE / 2; x += 30) lamps.push([x, 60.5]);
  for (const [x, z] of [[-W / 2 - 5, -DEP / 2 - 4], [W / 2 + 5, -DEP / 2 - 4], [-W / 2 - 5, DEP / 2 + 7], [W / 2 + 5, DEP / 2 + 7]]) lamps.push([x, z]);
  for (let x = W / 2 + 20; x < W / 2 + 72; x += 16) lamps.push([x, 17]);
  const pole = new THREE.InstancedMesh(new THREE.CylinderGeometry(.07, .1, 6, 8).translate(0, 3, 0), new THREE.MeshStandardMaterial({ color: 0x2a2d31, metalness: .7, roughness: .4 }), lamps.length);
  const headMat = new THREE.MeshStandardMaterial({ color: 0x222222, emissive: 0xffd9a0, emissiveIntensity: 0 });
  const head = new THREE.InstancedMesh(new THREE.BoxGeometry(.8, .15, .35).translate(.3, 6, 0), headMat, lamps.length);
  lamps.forEach(([x, z], i) => { o.position.set(x, 0, z); o.scale.set(1, 1, 1); o.rotation.set(0, 0, 0); o.updateMatrix(); pole.setMatrixAt(i, o.matrix); head.setMatrixAt(i, o.matrix); });
  pole.castShadow = true; extras.add(pole, head);

  // neighbouring blocks (context), simple massing with glass and stone
  const ctx = new THREE.Group();
  const glass = new THREE.MeshPhysicalMaterial({ color: 0x6d8494, roughness: .08, metalness: .5, envMapIntensity: 1.6, clearcoat: 1 });
  const stone = new THREE.MeshStandardMaterial({ color: 0xbdb7aa, roughness: .9 });
  const bandTex = (() => { const c = document.createElement("canvas"); c.width = 64; c.height = 256; const g = c.getContext("2d");
    for (let y = 0; y < 256; y += 32) { g.fillStyle = "#e9e6df"; g.fillRect(0, y, 64, 9); g.fillStyle = "#3d4b55"; g.fillRect(0, y + 9, 64, 23); }
    const t = new THREE.CanvasTexture(c); t.wrapS = t.wrapT = THREE.RepeatWrapping; t.colorSpace = THREE.SRGBColorSpace; return t; })();
  for (const [x, z, w, d, h, kind] of [[-150, -40, 50, 34, 38, "glass"], [-140, 120, 44, 40, 22, "band"], [40, 125, 70, 36, 18, "band"],
    [170, -110, 40, 40, 64, "glass"], [140, 130, 46, 30, 30, "glass"], [-40, -130, 80, 30, 26, "band"], [80, -150, 40, 30, 46, "glass"]]) {
    const m = kind === "glass" ? glass : new THREE.MeshStandardMaterial({ map: (() => { const t = bandTex.clone(); t.needsUpdate = true; t.repeat.set(w / 6, h / 14); return t; })(), roughness: .6 });
    const b = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), m); b.position.set(x, h / 2, z); b.castShadow = b.receiveShadow = true; ctx.add(b);
    const cap = new THREE.Mesh(new THREE.BoxGeometry(w + .6, .8, d + .6), stone); cap.position.set(x, h + .4, z); ctx.add(cap);
  }
  extras.add(ctx);

  // snow on the ground: a white layer over the lawn, thinner on the roads, paths and car park (cleared and driven on)
  const snowMat = new THREE.MeshStandardMaterial({ map: snowTexture(), transparent: true, opacity: 0, roughness: .85,
    depthWrite: false, polygonOffset: true, polygonOffsetFactor: -2 });
  const snowLayer = new THREE.Mesh(gg, snowMat); snowLayer.rotation.x = -Math.PI / 2; snowLayer.position.y = .01;
  snowLayer.receiveShadow = true; snowLayer.visible = false; site.add(snowLayer);

  const EVER = new THREE.Color().setHSL(.33, .32, .15), BARE = new THREE.Color().setHSL(.07, .14, .2);
  const FRESH = new THREE.Color().setHSL(.24, .55, .34), BLOSSOM = new THREE.Color().setHSL(.95, .45, .82);
  const SNOWY = new THREE.Color(0xf4f7fa), STONE = stone.color.clone(), LAWN = new THREE.Color(1, 1, 1);
  const scaleM = new THREE.Matrix4(), m4 = new THREE.Matrix4(), c = new THREE.Color();
  /** The season on the site (env.js seasonState): leaf colours and crowns, the lawn's tint, snow lying (0-1) and wet
   *  ground after rain (0-1). */
  function setSeason({ phase = "summer", k = 0, snow = 0, wet = 0 } = {}) {
    leafData.forEach((d, i) => d.parts.forEach((part, j) => {
      let s = 1; c.copy(part.summer);
      if (d.ever) c.copy(EVER);
      else if (phase === "bare") { c.copy(BARE); s = .72; }
      else if (phase === "bud") { const g = THREE.MathUtils.clamp(k * 1.5 - d.when * .5, 0, 1);
        c.copy(BARE).lerp(d.blossom && k > .25 && k < .8 ? BLOSSOM : FRESH, g); s = .72 + .28 * g; }
      else if (phase === "turn") c.lerp(d.autumn, THREE.MathUtils.clamp(k * 1.7 - d.when * .7, 0, 1));
      else if (phase === "fall") { const g = THREE.MathUtils.clamp(k * 1.4 - d.when * .4, 0, 1); c.copy(d.autumn).lerp(BARE, g); s = 1 - .28 * g; }
      if (snow) c.lerp(SNOWY, (d.ever ? .45 : .3) * snow);
      leaves.setColorAt(i * 2 + j, c);
      leaves.setMatrixAt(i * 2 + j, s === 1 ? part.m : m4.copy(part.m).multiply(scaleM.makeScale(s, s, s)));
    }));
    leaves.instanceColor.needsUpdate = true; leaves.instanceMatrix.needsUpdate = true;
    // lawn: dormant and browner in a bare winter, a little gold in autumn; darker and glossy when wet
    LAWN.setRGB(1, 1, 1);
    if (phase === "bare") LAWN.setRGB(.9, .86, .74); else if (phase === "fall") LAWN.setRGB(.96, .92, .8);
    else if (phase === "turn") LAWN.setRGB(1, .97, .88);
    groundMat.color.copy(LAWN).multiplyScalar(1 - .22 * wet); groundMat.roughness = .95 - .5 * wet;
    snowMat.opacity = snow; snowLayer.visible = snow > .01;
    stone.color.copy(STONE).lerp(SNOWY, .8 * snow);
  }
  return { site, lampHeads: headMat, extras, setSeason };
}
