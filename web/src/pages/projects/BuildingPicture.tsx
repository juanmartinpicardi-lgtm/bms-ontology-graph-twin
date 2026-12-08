// A building's twin drawn small, for its card on All projects: its levels stacked as plates seen from above at an
// angle, each with a dot per few pieces of equipment. A dot's colour is the graph (confirmed or to review); a hollow
// dot is equipment whose place the twin guessed rather than read from the documents. A plate drawn from the plans
// has a solid edge, an inferred one a dashed edge. A building still in the guided setup is a faint outline.
import type { CSSProperties } from "react";
import type { TwinSummary } from "../../api/types";

type Level = TwinSummary["levels"][number];

/** Plate footprint for a plan shape (depth / width): the same visual size whatever the shape. */
function footprint(aspect: number | null | undefined, scale: number) {
  const a = Math.min(1.2, Math.max(0.35, aspect ?? 0.62));
  const sum = 290 * scale;
  return { w: sum / (1 + a), d: (sum * a) / (1 + a) };
}

/** A small repeatable random series, so a building's dots stay where they are between visits. */
function seeded(text: string) {
  let s = 0;
  for (const ch of text) s = (s * 31 + ch.charCodeAt(0)) % 233280;
  return () => (s = (s * 9301 + 49297) % 233280) / 233280;
}

export function BuildingPicture({ name, twin, ghostLevels = 2, height = 252, scale = 0.92, note }: {
  name: string;
  /** null: still in the guided setup, drawn as an outline */
  twin: TwinSummary | null;
  ghostLevels?: number;
  height?: number;
  scale?: number;
  note?: string;
}) {
  const ghost = !twin;
  const levels: (Level | null)[] = twin?.levels.length ? twin.levels : Array.from({ length: ghostLevels }, () => null);
  const { w, d } = footprint(twin?.aspect, scale);
  const hv = (w + d) * 0.1768; // half the plate's drawn height: 45° turn, then seen at 60°
  const n = levels.length;
  const gap = n > 1 ? Math.min(30 * scale, (height - 2 * hv - 34) / (n - 1)) : 0;
  const bottom = height / 2 + ((n - 1) * gap) / 2 + 4 * scale;
  const rnd = seeded(name);
  const plans = twin?.source === "graph";
  const dot = Math.max(7, Math.round(10 * scale));

  return (
    <div className="bp" style={{ height }} role="img" aria-label={label(name, twin)}>
      <div className="bp-plate bp-ground" style={plate(w + 30 * scale, d + 30 * scale, bottom + 6 * scale)} />
      {levels.map((lv, i) => {
        const roof = lv?.kind === "roof";
        const k = roof ? 0.62 : 1;
        const cy = bottom - i * gap;
        const per = lv ? Math.min(12, lv.equipment ? Math.max(1, Math.round(lv.equipment / 3)) : 0) : 0;
        const cols = Math.max(2, Math.round(Math.sqrt((per * w) / d)));
        const rows = Math.max(1, Math.ceil(per / cols));
        const dots = lv ? Array.from({ length: per }, (_, j) => {
          const ok = rnd() < (lv.equipment ? lv.confirmed / lv.equipment : 0);
          const placed = rnd() < (lv.equipment ? lv.placed / lv.equipment : 0);
          return {
            x: ((j % cols) + 0.5) / cols * 100 - 4 + rnd() * 4,
            y: (Math.floor(j / cols) + 0.5) / rows * 100 - 6 + rnd() * 6,
            cls: `bp-dot ${ok ? "ok" : "rev"}${placed ? "" : " guess"}`,
          };
        }) : [];
        const edge = ghost ? "ghost" : plans ? "plans" : "inferred";
        return (
          <div key={lv?.id ?? i}>
            <div className="bp-plate bp-side" style={plate(w * k, d * k, cy + 5 * scale)} />
            <div className={`bp-plate bp-top ${edge}`} style={plate(w * k, d * k, cy)}>
              {dots.map((p, j) => <i key={j} className={p.cls} style={{ left: `${p.x}%`, top: `${p.y}%`, width: dot, height: dot }} />)}
            </div>
          </div>
        );
      })}
      {note && <span className="bp-note">{note}</span>}
    </div>
  );
}

function plate(w: number, d: number, cy: number): CSSProperties {
  return { width: w, height: d, marginLeft: -w / 2, top: cy - d / 2 };
}

function label(name: string, twin: TwinSummary | null) {
  if (!twin) return `${name}: not built yet`;
  const floors = twin.levels.length;
  return `${name}: ${floors} level${floors === 1 ? "" : "s"}, ${twin.confirmed} of ${twin.equipment} equipment confirmed, `
    + `${twin.placed} placed from the documents`;
}
