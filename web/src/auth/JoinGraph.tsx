// The story's background on the "Come build with us" screens (Join.tsx, pages/Collaborate.tsx): a knowledge graph in
// 3D, turning slowly. A building at the centre, its units around it, their zones further out, their points on the
// outside; facts travel out along the edges. Drawn on a 2D canvas with its own projection: no 3D library is loaded
// for a background. With reduced motion it is one still frame.
import { useEffect, useRef } from "react";

type V3 = [number, number, number];
type N = { label: string; lvl: number; parent: N | null; at: V3; ph: number; hot: number; x: number; y: number; z: number; k: number };

const UNITS = ["AHU-1", "AHU-2", "AHU-3", "CH-1", "B-1"];
const SUB = [
  ["VAV 1-1", "VAV 1-2", "VAV 1-3", "VAV 1-4"], ["VAV 2-1", "VAV 2-2", "VAV 2-3", "VAV 2-4"],
  ["VAV 3-1", "VAV 3-2", "VAV 3-3", "VAV 3-4"], ["P-1", "P-2", "CT-1", "HX-1"], ["HWP-1", "HWP-2", "FCU-1", "FCU-2"],
];
const RAD = [0, 0.36, 0.72, 1];        // each level's distance from the centre
const TURN = 0.16, TILT = 0.42;        // radians per second around the vertical axis; how far we look down on it
const CAMERA = 3.2;                    // the eye's distance, in graph radii: what makes near nodes larger

/** A point on a sphere: `a` around the vertical axis, `e` above or below the middle. */
const onSphere = (r: number, a: number, e: number): V3 => [Math.cos(a) * Math.cos(e) * r, Math.sin(e) * r, Math.sin(a) * Math.cos(e) * r];

function build() {
  const nodes: N[] = [], edges: [N, N][] = [];
  const add = (label: string, lvl: number, parent: N | null, a: number, e: number) => {
    const n: N = { label, lvl, parent, at: onSphere(RAD[lvl], a, e), ph: Math.random() * 6.3, hot: 0, x: 0, y: 0, z: 0, k: 1 };
    nodes.push(n);
    if (parent) edges.push([parent, n]);
    return n;
  };
  const root = add("Alpha", 0, null, 0, 0);
  UNITS.forEach((u, i) => {
    const a0 = (i / UNITS.length) * Math.PI * 2, e0 = (i % 2 ? -1 : 1) * 0.3;
    const unit = add(u, 1, root, a0, e0);
    SUB[i].forEach((s, j) => {
      const a1 = a0 + (j - 1.5) * 0.3, e1 = e0 * 0.5 + (j % 2 ? 0.42 : -0.42) + (j - 1.5) * 0.08;
      const zone = add(s, 2, unit, a1, e1);
      for (let k = 0; k < 3; k++) add("", 3, zone, a1 + (k - 1) * 0.13, e1 + (k - 1) * 0.16 * (j % 2 ? 1 : -1));
    });
  });
  return { nodes, edges, root, leaves: nodes.filter((n) => n.lvl === 3) };
}

export function JoinGraph() {
  const ref = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const cv = ref.current;
    const g = cv?.getContext("2d");
    if (!cv || !g) return;
    const { nodes, edges, root, leaves } = build();
    const pulses: { path: N[]; k: number }[] = [];
    const C: Record<string, string> = {};
    let W = 0, H = 0, t = 0, last = performance.now(), next = 0, raf = 0;
    const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (still) t = 2.4;  // a frame where no label hides another

    const size = () => {
      const d = Math.min(2, devicePixelRatio || 1);
      W = cv.clientWidth; H = cv.clientHeight;
      cv.width = W * d; cv.height = H * d;
      g.setTransform(d, 0, 0, d, 0, 0);
      const s = getComputedStyle(document.documentElement);
      for (const k of ["--line-strong", "--line", "--accent", "--text-2", "--faint", "--surface"]) C[k] = s.getPropertyValue(k).trim();
    };
    /** Where a node is on screen now: turned around the vertical axis, tilted towards us, then seen in perspective. */
    const place = (n: N) => {
      const R = Math.min(W * 0.44, H * 0.45);
      const [x0, y0, z0] = n.at;
      const y1 = y0 + Math.sin(t * 0.5 + n.ph) * 0.012 * n.lvl;   // each node drifts a little
      const ca = Math.cos(t * TURN), sa = Math.sin(t * TURN);
      const x = x0 * ca - z0 * sa, z1 = x0 * sa + z0 * ca;
      const ct = Math.cos(TILT), st = Math.sin(TILT);
      const y = y1 * ct - z1 * st, z = y1 * st + z1 * ct;         // z > 0 is away from us
      n.k = CAMERA / (CAMERA + z);
      n.x = W * 0.5 + x * n.k * R;
      n.y = H * 0.6 - y * n.k * R;
      n.z = z;
    };
    /** Near things are clear, far things fade: 1 at the front, about 0.25 at the back. */
    const near = (z: number) => Math.max(0.22, Math.min(1, 0.62 - z * 0.42));

    const draw = (now: number) => {
      const dt = Math.min(50, now - last) / 1000;
      last = now;
      if (!still) t += dt;
      g.clearRect(0, 0, W, H);
      for (const n of nodes) { place(n); n.hot = Math.max(0, n.hot - dt * 0.7); }

      g.lineWidth = 1;
      for (const [a, b] of edges) {
        g.globalAlpha = near((a.z + b.z) / 2) * (b.lvl === 3 ? 0.7 : 1);
        g.strokeStyle = b.lvl === 3 ? C["--line"] : C["--line-strong"];
        g.beginPath(); g.moveTo(a.x, a.y); g.lineTo(b.x, b.y); g.stroke();
      }

      if (!still && t > next) {
        next = t + 0.45 + Math.random() * 0.6;
        const l = leaves[(Math.random() * leaves.length) | 0];
        pulses.push({ path: [root, l.parent!.parent!, l.parent!, l], k: 0 });
      }
      for (let i = pulses.length - 1; i >= 0; i--) {
        const p = pulses[i];
        p.k += dt * 1.1;
        const s = Math.floor(p.k);
        if (s >= 3) { p.path[3].hot = p.path[2].hot = 1; pulses.splice(i, 1); continue; }
        const a = p.path[s], b = p.path[s + 1], f = p.k - s, tail = Math.max(0, f - 0.25);
        const x = a.x + (b.x - a.x) * f, y = a.y + (b.y - a.y) * f;
        g.strokeStyle = g.fillStyle = C["--accent"];
        g.globalAlpha = 0.55 * near((a.z + b.z) / 2) + 0.2;
        g.beginPath(); g.moveTo(a.x + (b.x - a.x) * tail, a.y + (b.y - a.y) * tail); g.lineTo(x, y); g.stroke();
        g.globalAlpha = 1;
        g.beginPath(); g.arc(x, y, 2.2 * (a.k + (b.k - a.k) * f), 0, 6.3); g.fill();
      }

      // far nodes first, so the near ones are drawn over them
      for (const n of [...nodes].sort((a, b) => b.z - a.z)) {
        const al = near(n.z);
        if (n.lvl === 3) {
          g.fillStyle = n.hot ? C["--accent"] : C["--faint"];
          g.globalAlpha = Math.min(1, al * 0.8 + n.hot * 0.5);
          g.beginPath(); g.arc(n.x, n.y, (2.4 + n.hot * 1.5) * n.k, 0, 6.3); g.fill();
          continue;
        }
        const big = n.lvl < 2, lit = n.hot > 0.05 || n.lvl === 0;
        const fs = (big ? 12 : 10.5) * n.k;
        g.font = `${big ? 500 : 400} ${fs}px Roobert, system-ui, sans-serif`;
        const w = g.measureText(n.label).width + (big ? 18 : 12) * n.k, h = (big ? 24 : 18) * n.k;
        g.globalAlpha = 1;  // the box hides what is behind it, whatever its own strength
        g.fillStyle = C["--surface"];
        g.beginPath(); g.roundRect(n.x - w / 2, n.y - h / 2, w, h, 4); g.fill();
        g.globalAlpha = lit ? 1 : al;
        g.strokeStyle = lit ? C["--accent"] : C["--line-strong"];
        g.stroke();
        g.fillStyle = C["--text-2"]; g.textAlign = "center"; g.textBaseline = "middle";
        g.fillText(n.label, n.x, n.y + 0.5);
      }
      g.globalAlpha = 1;
      if (!still) raf = requestAnimationFrame(draw);
    };
    const resize = () => { size(); if (still) draw(performance.now()); };
    size();
    raf = requestAnimationFrame(draw);
    const ro = new ResizeObserver(resize);  // the window, or the agent's panel opening beside the page
    ro.observe(cv);
    const theme = new MutationObserver(resize);  // the theme changed: read the colours again
    theme.observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
    return () => { cancelAnimationFrame(raf); ro.disconnect(); theme.disconnect(); };
  }, []);
  return <canvas ref={ref} aria-hidden="true" />;
}
