// A plain table of rows as the API gives them (a list of objects), for the pages that show reference data: the
// knowledge model, the library, tribal knowledge. Columns are the keys of the first row unless given.
import type { ReactNode } from "react";

export type Col<T> = { key: string; label?: string; render?: (row: T) => ReactNode; num?: boolean; width?: number | string };

export function cell(v: unknown): ReactNode {
  if (v === null || v === undefined || v === "") return <span className="faint">—</span>;
  if (typeof v === "boolean") return v ? "yes" : "no";
  if (typeof v === "number") return v.toLocaleString(undefined, { maximumFractionDigits: 2 });
  if (Array.isArray(v)) return v.map((x) => (typeof x === "object" ? JSON.stringify(x) : String(x))).join(", ");
  if (typeof v === "object") return JSON.stringify(v);
  return String(v);
}

export function Table<T extends Record<string, any>>({ rows, cols, onPick, picked, rowKey, empty = "Nothing here.", max }: {
  rows: T[];
  cols?: Col<T>[];
  onPick?: (row: T) => void;
  picked?: string | null;
  rowKey?: (row: T, i: number) => string;
  empty?: string;
  max?: number;
}) {
  if (!rows.length) return <p className="small mute" style={{ padding: "8px 0" }}>{empty}</p>;
  const columns: Col<T>[] = cols ?? Object.keys(rows[0]).map((key) => ({ key }));
  const shown = max ? rows.slice(0, max) : rows;
  return (
    <div style={{ overflowX: "auto" }}>
      <table className="plain">
        <thead>
          <tr>{columns.map((c) => <th key={c.key} style={{ width: c.width, textAlign: c.num ? "right" : undefined }}>{c.label ?? c.key}</th>)}</tr>
        </thead>
        <tbody>
          {shown.map((r, i) => {
            const k = rowKey ? rowKey(r, i) : String(i);
            return (
              <tr key={k} data-voice-row={onPick ? true : undefined} onClick={onPick ? () => onPick(r) : undefined}
                style={{ cursor: onPick ? "pointer" : undefined, background: picked && picked === k ? "var(--accent-soft)" : undefined }}>
                {columns.map((c) => (
                  <td key={c.key} className={c.num ? "num" : undefined} style={{ textAlign: c.num ? "right" : undefined }}>
                    {c.render ? c.render(r) : cell(r[c.key])}
                  </td>
                ))}
              </tr>
            );
          })}
        </tbody>
      </table>
      {max && rows.length > max && <p className="xs mute" style={{ padding: "6px 10px" }}>The first {max} of {rows.length.toLocaleString()}.</p>}
    </div>
  );
}

/** A row of filter chips (the agent's navigate `filter` clicks them by label). */
export function Chips<K extends string>({ value, onChange, options }: {
  value: K;
  onChange: (k: K) => void;
  options: [K, string, number?][];
}) {
  return (
    <div className="row wrap" style={{ gap: 6 }}>
      {options.map(([k, label, n]) => (
        <button key={k} className={`chip${value === k ? " on" : ""}`} onClick={() => onChange(k)}>
          {label}{n !== undefined && <span className="n">{n.toLocaleString()}</span>}
        </button>
      ))}
    </div>
  );
}

export function Kpis({ items }: { items: [ReactNode, string, string?][] }) {
  return (
    <div className="kpis">
      {items.map(([v, label, title], i) => (
        <div key={i} className="kpi" title={title}><b>{v}</b><span>{label}</span></div>
      ))}
    </div>
  );
}
