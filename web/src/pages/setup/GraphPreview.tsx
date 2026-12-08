// A small drawing of what the building's knowledge graph will hold, for Add a building: the building in the middle,
// its levels around it (from the floor plans), its equipment further out (from the schedules), the equipment linked
// to each other (from the sequences), and the points on each unit (from the submittal and the BMS export). A layer
// whose documents are ready is drawn in the accent; the others are a faint dashed outline. It is a picture of what
// the steps add, not the graph itself: nothing has been read yet.

export type Layers = { plans: boolean; schedules: boolean; sequences: boolean; points: boolean };

function seeded(text: string) {
  let s = 7;
  for (const ch of text) s = (s * 31 + ch.charCodeAt(0)) % 233280;
  return () => (s = (s * 9301 + 49297) % 233280) / 233280;
}

export function GraphPreview({ name, levels, layers, size = 140 }: { name: string; levels: number; layers: Layers; size?: number }) {
  const rnd = seeded(name || "new");
  const c = size / 2;
  const nl = Math.min(4, Math.max(1, levels));
  const lv = Array.from({ length: nl }, (_, i) => {
    const a = -Math.PI / 2 + (i * 2 * Math.PI) / nl + 0.4;
    return { x: c + Math.cos(a) * size * 0.17, y: c + Math.sin(a) * size * 0.17, a };
  });
  const eq = Array.from({ length: 7 }, (_, i) => {
    const a = (i * 2 * Math.PI) / 7 + rnd() * 0.5;
    const r = size * (0.29 + rnd() * 0.05);
    return { x: c + Math.cos(a) * r, y: c + Math.sin(a) * r, a };
  });
  const near = (e: { a: number }) => lv.reduce((b, l) => (Math.abs(Math.atan2(Math.sin(l.a - e.a), Math.cos(l.a - e.a)))
    < Math.abs(Math.atan2(Math.sin(b.a - e.a), Math.cos(b.a - e.a))) ? l : b), lv[0]);
  const pts = eq.flatMap((e, i) => [0, 1].map((k) => {
    const a = e.a + (k ? 0.5 : -0.5) + i * 0.1;
    return { x1: e.x, y1: e.y, x2: e.x + Math.cos(a) * size * 0.07, y2: e.y + Math.sin(a) * size * 0.07 };
  }));
  const on = (b: boolean) => (b ? "gp-on" : "gp-off");
  return (
    <svg className="gp" width="100%" height={size} viewBox={`0 0 ${size} ${size}`} role="img"
      aria-label={`What the graph will hold: ${[layers.plans && "levels and rooms", layers.schedules && "equipment",
        layers.sequences && "how the equipment is linked", layers.points && "points"].filter(Boolean).join(", ") || "nothing yet"}`}>
      {pts.map((p, i) => <line key={`p${i}`} className={`gp-edge ${on(layers.points)}`} x1={p.x1} y1={p.y1} x2={p.x2} y2={p.y2} />)}
      {pts.map((p, i) => <circle key={`pd${i}`} className={`gp-pt ${on(layers.points)}`} cx={p.x2} cy={p.y2} r={1.6} />)}
      {eq.map((e, i) => { const l = near(e); return <line key={`le${i}`} className={`gp-edge ${on(layers.schedules)}`} x1={l.x} y1={l.y} x2={e.x} y2={e.y} />; })}
      {eq.map((e, i) => { const n = eq[(i + 1) % eq.length]; return i % 2 ? null : <line key={`ee${i}`} className={`gp-edge gp-feed ${on(layers.sequences)}`} x1={e.x} y1={e.y} x2={n.x} y2={n.y} />; })}
      {lv.map((l, i) => <line key={`bl${i}`} className={`gp-edge ${on(layers.plans)}`} x1={c} y1={c} x2={l.x} y2={l.y} />)}
      {eq.map((e, i) => <circle key={`e${i}`} className={`gp-node ${on(layers.schedules)}`} cx={e.x} cy={e.y} r={3.6} />)}
      {lv.map((l, i) => <circle key={`l${i}`} className={`gp-node ${on(layers.plans)}`} cx={l.x} cy={l.y} r={4.2} />)}
      <circle className="gp-node gp-root" cx={c} cy={c} r={6} />
    </svg>
  );
}
