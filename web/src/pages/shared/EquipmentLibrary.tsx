// Equipment library: everything the library holds in one list on the left (make-and-model entries, representative
// stand-ins and controller profiles), filtered by brand, type, protocol, status and what is on hand, and one item's
// workspace on the right (library/Workspace.tsx): its 3D drawing to walk through part by part, its point list, its
// documents in the same slots for every item, and its details. The list folds to a rail ([ or the button) so the
// workspace takes the page; ↑/↓ or J/K still move through it. The address names the item and the tab (a deep link).
// A machine proposes an entry; a person approves or rejects it once, and every later project reuses it.
import { useEffect, useMemo, useRef, useState } from "react";
import { useSearchParams } from "react-router";
import { useQuery } from "@tanstack/react-query";
import { ChevronDown, ChevronLeft, ChevronRight, ChevronUp, Package, PanelLeftClose, PanelLeftOpen, Search } from "lucide-react";
import { get } from "../../api/client";
import { prefs, useKeys, usePublishScreen } from "../../state";
import { Empty, ErrorNote, Loading } from "../../ui";
import { Page } from "../../shell/PageLayout";
import { ControllerWorkspace, EntryWorkspace } from "../../library/Workspace";
import { Thumb } from "../../library/Picture";
import { PROTOCOLS, STATUS, rowKey, type Facet, type Lib, type Row } from "../../library/types";
import "../../library/library.css";

type Filters = { kind: string; brand: string; type: string; protocol: string; status: string; has: string };
const NONE: Filters = { kind: "", brand: "", type: "", protocol: "", status: "", has: "" };
const KINDS: [string, string][] = [["", "All"], ["model", "Make and model"], ["representative", "Stand-ins"], ["controller", "Controllers"]];
const HAS: [string, string][] = [["documents", "With documents"], ["no_documents", "No document yet"], ["point_list", "With a point list"], ["graphic", "With a drawing"], ["no_picture", "No picture yet"]];
const OURS = "Ours (stand-in)";
type SortKey = "model" | "type" | "documents" | "points" | "status";

const brandOf = (r: Row) => r.manufacturer || OURS;
function passes(r: Row, f: Filters, words: string[], skip?: keyof Filters) {
  const on = (k: keyof Filters) => k !== skip && f[k] !== "";
  if (on("kind") && r.kind !== f.kind) return false;
  if (on("brand") && brandOf(r) !== f.brand) return false;
  if (on("type") && r.family !== f.type) return false;
  if (on("protocol") && !r.protocols.includes(f.protocol)) return false;
  if (on("status") && r.status !== f.status) return false;
  if (on("has")) {
    if (f.has === "documents" && !r.documents) return false;
    if (f.has === "no_documents" && r.documents) return false;
    if (f.has === "point_list" && !r.point_list) return false;
    if (f.has === "graphic" && !r.graphic) return false;
    if (f.has === "no_picture" && r.picture) return false;
  }
  return words.every((w) => `${r.id} ${r.manufacturer} ${r.type_label} ${r.model_family} ${r.model_codes.join(" ")}`.toLowerCase().includes(w));
}

export function EquipmentLibrary() {
  const [params, setParams] = useSearchParams();
  const { data, error, isLoading } = useQuery({ queryKey: ["library"], queryFn: () => get<Lib>("/api/library") });
  const [q, setQ] = useState("");
  const [f, setF] = useState<Filters>(NONE);
  const [sort, setSort] = useState<{ key: SortKey; dir: 1 | -1 } | null>(null); // null: the library's own order
  const [listOpen, setListOpen] = useState(() => prefs.get("pm.library.list", "1") === "1");
  const fold = (open: boolean) => { setListOpen(open); prefs.set("pm.library.list", open ? "1" : "0"); };

  const all = useMemo(() => [...(data?.entries ?? []), ...(data?.controllers ?? [])], [data]);
  const words = useMemo(() => q.toLowerCase().split(/\s+/).filter(Boolean), [q]);
  const view = useMemo(() => {
    const rows = all.filter((r) => passes(r, f, words));
    if (!sort) return rows;
    const val = (r: Row) => sort.key === "model" ? `${r.model_family} ${r.manufacturer}`.toLowerCase() : sort.key === "type" ? r.type_label.toLowerCase()
      : sort.key === "documents" ? r.documents : sort.key === "points" ? r.points : r.status;
    return [...rows].sort((a, b) => { const x = val(a), y = val(b); return (x < y ? -1 : x > y ? 1 : 0) * sort.dir; });
  }, [all, f, words, sort]);
  // each filter's choices, counted over what the other filters leave: a choice never leads to an empty list
  const options = useMemo(() => {
    const count = (k: keyof Filters, of: (r: Row) => string[]) => {
      const n = new Map<string, number>();
      for (const r of all) if (passes(r, f, words, k)) for (const v of of(r)) n.set(v, (n.get(v) ?? 0) + 1);
      return n;
    };
    const labelled = (facet: Facet[] | undefined, n: Map<string, number>, name: (v: string) => string) =>
      (facet ?? []).map((x) => ({ value: x.value, label: x.label ?? name(x.value), count: n.get(x.value) ?? 0 })).filter((x) => x.count > 0);
    return {
      kind: count("kind", (r) => [r.kind]),
      brand: labelled(data?.facets.brand, count("brand", (r) => [brandOf(r)]), (v) => v),
      type: labelled(data?.facets.type, count("type", (r) => [r.family]), (v) => v),
      protocol: labelled(data?.facets.protocol, count("protocol", (r) => r.protocols), (v) => PROTOCOLS[v] ?? v),
      status: labelled(data?.facets.status, count("status", (r) => [r.status]), (v) => v),
      has: count("has", (r) => [r.documents ? "documents" : "no_documents", ...(r.point_list ? ["point_list"] : []), ...(r.graphic ? ["graphic"] : []), ...(r.picture ? [] : ["no_picture"])]),
    };
  }, [all, f, words, data]);

  const asked = params.get("item");
  const current = all.find((r) => rowKey(r) === asked) ?? view[0] ?? null;
  const go = (r: Row) => setParams((p) => { p.set("item", rowKey(r)); return p; }, { replace: true });
  const tab = params.get("tab");
  const setTab = (t: string) => setParams((p) => { p.set("tab", t); return p; }, { replace: true });
  const idx = current ? view.findIndex((r) => rowKey(r) === rowKey(current)) : -1;
  const step = (d: number) => { if (view.length) go(view[(Math.max(idx, d > 0 ? -1 : 0) + d + view.length) % view.length]); };
  useKeys({ arrowdown: () => step(1), arrowup: () => step(-1), j: () => step(1), k: () => step(-1), "[": () => fold(!listOpen) }, [view, idx, listOpen]);
  usePublishScreen({ page: "equipment-library", title: "Equipment library",
    focus: current ? { kind: current.kind === "controller" ? "controller" : "library_entry", id: current.id, label: `${current.manufacturer} ${current.model_family}`.trim() } : null });
  const scroll = useRef<HTMLDivElement>(null);
  const curKey = current ? rowKey(current) : null;
  useEffect(() => { scroll.current?.querySelector("tr.on")?.scrollIntoView({ block: "nearest" }); }, [curKey, listOpen]);

  if (error) return <Page><ErrorNote error={error} /></Page>;
  if (isLoading || !data) return <Loading what="Reading the equipment library" />;
  const c = data.counts;
  const active = Object.values(f).some(Boolean) || !!q;
  const set = (k: keyof Filters, v: string) => setF((x) => ({ ...x, [k]: v }));
  const head = (key: SortKey, label: string, cls?: string, title?: string) => (
    <th className={cls} aria-sort={sort?.key === key ? (sort.dir === 1 ? "ascending" : "descending") : undefined}>
      {/* a real button inside the header, so the keyboard and voice reach it and the cell stays a column header */}
      <button className="lib-sort" title={title ?? `Sort by ${key}`} aria-label={`Sort by ${key}`}
        onClick={() => setSort((s) => (s?.key !== key ? { key, dir: 1 } : s.dir === 1 ? { key, dir: -1 } : null))}>
        {label}{sort?.key === key && (sort.dir === 1 ? " ↑" : " ↓")}
      </button>
    </th>
  );
  const lead = (
    <div className="row" style={{ gap: 4 }}>
      <button className="btn icon sm" onClick={() => step(-1)} title="Previous (↑ or K)" aria-label="Previous"><ChevronLeft size={15} /></button>
      <button className="btn icon sm" onClick={() => step(1)} title="Next (↓ or J)" aria-label="Next"><ChevronRight size={15} /></button>
      <span className="mute xs nowrap" style={{ marginLeft: 4 }}>{idx >= 0 ? `${idx + 1} of ${view.length}` : "not in the filtered list"}</span>
    </div>
  );

  return (
    <Page full className="fade-in" style={{ flexDirection: "row", gap: 14 }}>
      {listOpen ? (
        <aside className="card lib-list" aria-label="The library">
          <div className="lib-list-head">
            <div className="row" style={{ gap: 6 }}>
              <div className="input-icon grow">
                <Search size={14} />
                <input className="input" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Find a make, model, type or code" />
              </div>
              <button className="btn icon sm" onClick={() => fold(false)} title="Fold the list away ([)" aria-label="Fold the list away"><PanelLeftClose size={15} /></button>
            </div>
            <div className="lib-filters">
              {KINDS.map(([k, label]) => (
                <button key={k} className={`chip${f.kind === k ? " on" : ""}`} onClick={() => set("kind", k)}>
                  {label}<span className="n">{k ? options.kind.get(k) ?? 0 : [...options.kind.values()].reduce((a, b) => a + b, 0)}</span>
                </button>
              ))}
            </div>
            <div className="lib-filters">
              <Pick label="Brand" value={f.brand} onChange={(v) => set("brand", v)} options={options.brand} />
              <Pick label="Type" value={f.type} onChange={(v) => set("type", v)} options={options.type} />
              <Pick label="Protocol" value={f.protocol} onChange={(v) => set("protocol", v)} options={options.protocol} />
              <Pick label="Status" value={f.status} onChange={(v) => set("status", v)} options={options.status} />
              <Pick label="On hand" value={f.has} onChange={(v) => set("has", v)}
                options={HAS.map(([value, label]) => ({ value, label, count: options.has.get(value) ?? 0 }))} />
              {active && <button className="btn ghost sm" onClick={() => { setF(NONE); setQ(""); }}>Clear</button>}
            </div>
          </div>
          <div className="lib-scroll" ref={scroll}>
            {view.length === 0 ? <Empty icon={<Package size={22} />} title="Nothing matches">Clear a filter to see more.</Empty> : (
              <table className="lib-table">
                <colgroup><col /><col style={{ width: "24%" }} /><col style={{ width: 58 }} /><col style={{ width: 50 }} /><col style={{ width: 84 }} /></colgroup>
                <thead><tr>
                  {head("model", "Model")}{head("type", "Type")}
                  {head("documents", "Docs", undefined, "Kinds of document on hand: points, manual, wiring, service, data sheet. Click to sort")}
                  {head("points", "Pts", "num", "Points in its list (a controller: its inputs and outputs). Click to sort")}
                  {head("status", "Status")}
                </tr></thead>
                <tbody>
                  {view.map((r) => (
                    <tr key={rowKey(r)} className={rowKey(r) === curKey ? "on" : ""} data-voice-row onClick={() => go(r)} aria-selected={rowKey(r) === curKey}>
                      <td title={r.id}><span className="lib-model"><Thumb row={r} /><span className="lib-model-t">{r.model_family}<span className="sub">{r.manufacturer || "ours"}{r.model_codes.length > 0 && ` · ${r.model_codes.join(", ")}`}</span></span></span></td>
                      <td title={r.type_label}>{r.type_label}</td>
                      <td title={r.slots.length ? data.slots.filter((s) => r.slots.includes(s.key)).map((s) => s.label).join(", ") : "No document yet"}>
                        {r.kind === "representative" && !r.documents ? <span className="faint">—</span> : (
                          <span className="lib-dots">{data.slots.filter((s) => s.key !== "other" && (r.kind !== "controller" || s.key !== "service")).map((s) => <i key={s.key} className={r.slots.includes(s.key) ? "on" : ""} />)}</span>
                        )}
                      </td>
                      <td className="num">{r.points || <span className="faint">—</span>}</td>
                      <td><span className={`badge ${STATUS[r.status] ?? ""}`}>{r.status}</span></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>
          <div className="lib-foot xs mute">
            {view.length} of {all.length} · {c.models} models, {c.controllers} controllers · {c.with_documents} with documents · {c.drawn} drawn · {c.waiting} waiting for a person
          </div>
        </aside>
      ) : (
        <aside className="card lib-rail" aria-label="The library, folded">
          <button className="btn icon sm" onClick={() => fold(true)} title="Show the list ([)" aria-label="Show the list"><PanelLeftOpen size={15} /></button>
          <button className="btn ghost icon sm" onClick={() => step(-1)} title="Previous (↑ or K)" aria-label="Previous"><ChevronUp size={15} /></button>
          <button className="btn ghost icon sm" onClick={() => step(1)} title="Next (↓ or J)" aria-label="Next"><ChevronDown size={15} /></button>
          <span className="n">{idx >= 0 ? `${idx + 1} / ${view.length}` : view.length}</span>
        </aside>
      )}
      <section className="lib-main">
        {!current ? <div className="card lib-fill"><Empty icon={<Package size={26} />} title="The library is empty" /></div>
          : current.kind === "controller"
            ? <ControllerWorkspace key={curKey} row={current} tab={tab} onTab={setTab} docTypes={data.doc_types} lead={lead} />
            : <EntryWorkspace key={curKey} row={current} tab={tab} onTab={setTab} docTypes={data.doc_types} lead={lead} />}
      </section>
    </Page>
  );
}

/** One filter as a small select; it takes the accent when set. Each choice shows how many items it leaves. */
function Pick({ label, value, onChange, options }: {
  label: string; value: string; onChange: (v: string) => void; options: { value: string; label: string; count: number }[];
}) {
  const known = options.some((o) => o.value === value);
  return (
    <select className={`input${value ? " set" : ""}`} value={value} onChange={(e) => onChange(e.target.value)} aria-label={label} title={label}>
      <option value="">{label}: any</option>
      {value && !known && <option value={value}>{value} (0)</option>}
      {options.map((o) => <option key={o.value} value={o.value}>{o.label} ({o.count})</option>)}
    </select>
  );
}
