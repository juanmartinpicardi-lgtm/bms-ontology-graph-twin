// Equipments: one unit at a time as its 3D model (app/equipment3d.html in Viewer3D: the shell's controls for every
// mode, a point drawer with provenance, system tests played on the pins), with every point pinned.
// Left: every unit with a model, by type and name. ↑/↓ or J/K move through the list; the address is a deep link.
import { useEffect, useMemo, useRef, useState } from "react";
import { useSearchParams } from "react-router";
import { useQuery } from "@tanstack/react-query";
import { ArrowUp, Box, ChevronLeft, ChevronRight, Search } from "lucide-react";
import { get, pp } from "../../api/client";
import { useApp, useKeys, usePublishScreen } from "../../state";
import { Empty, ErrorNote, Loading } from "../../ui";
import { EQUIPMENT_VIEWS, Viewer3D } from "../../viewer3d/Viewer3D";
import { setLastUnit, unitViewerSrc } from "../../viewer3d/pool";
import { useProjectId } from "./ProjectLayout";
import { ModelCardView } from "../../library/ModelCard"; // D2: the unit's model card, or "representative"
import { SourceLink } from "../../viewers/Source";
import { Page } from "../../shell/PageLayout";

type Eq = { id: string; label: string; type: string; type_label: string; points: number; fed_by: { id: string; label: string }[] };
const SCENARIOS: Record<string, string> = { normal: "Normal day", hot: "Hot afternoon", stuck: "Stuck reheat valve", chw_warm: "Chilled water running warm" };

export function Equipment() {
  const project = useProjectId();
  const { theme } = useApp();
  const [params, setParams] = useSearchParams();
  const { data, error, isLoading } = useQuery({
    queryKey: ["equipment3d", project],
    queryFn: () => get<{ equipment: Eq[]; types: { id: string; label: string; count: number }[]; without_model: number }>(`${pp(project)}/equipment3d`),
  });
  const [type, setType] = useState("all");
  const [q, setQ] = useState("");
  const scenario = params.get("scenario") ?? "normal";
  const list = useMemo(() => {
    const all = data?.equipment ?? [];
    const s = q.trim().toLowerCase();
    if (s) return all.filter((e) => e.label.toLowerCase().includes(s) || e.fed_by.some((f) => f.label.toLowerCase().includes(s)));
    return all.filter((e) => type === "all" || e.type === type);
  }, [data, type, q]);
  const byId = useMemo(() => new Map((data?.equipment ?? []).map((e) => [e.id, e])), [data]);
  const asked = params.get("equip");
  const current = (asked && byId.get(asked)) || list[0] || data?.equipment[0];
  const go = (id: string) => setParams((p) => { p.set("equip", id); return p; }, { replace: true });
  const step = (d: number) => {
    if (!current || !list.length) return;
    const i = list.findIndex((e) => e.id === current.id);
    go(list[(i + d + list.length) % list.length].id);
  };
  useKeys({ arrowdown: () => step(1), arrowup: () => step(-1), j: () => step(1), k: () => step(-1) }, [list, current?.id]);
  usePublishScreen({ page: "Equipment_3D", title: "Equipment", project, focus: current ? { kind: "equipment", id: current.id, label: current.label } : null,
    ...(scenario !== "normal" ? { view: { scenario: SCENARIOS[scenario] + " (simulated)" } } : {}) });

  useEffect(() => { if (current) setLastUnit(project, current.id); }, [project, current?.id]); // the twin warms it next time
  const listRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    listRef.current?.querySelector(".eq-row.on")?.scrollIntoView({ block: "nearest" });
  }, [current?.id]);

  // A deep link names the unit: its viewer starts loading at once, in parallel with the list (the slow part of
  // opening this page was the list first, then the viewer).
  const viewId = current?.id ?? (isLoading ? asked : null);
  if (error) return <Page><ErrorNote error={error} /></Page>;
  if (isLoading && !asked) return <Loading what="Finding the equipment with a 3D model" shape="viewer" />;
  if (!isLoading && !data?.equipment.length) return <Empty icon={<Box size={28} />} title="No equipment with a 3D model yet" />;
  const idx = current ? list.findIndex((e) => e.id === current.id) : -1;
  const total = data?.equipment.length ?? 0;

  return (
    <Page full style={{ flexDirection: "row", gap: 14 }}>
      <div className="card" style={{ width: 290, flex: "none", display: "flex", flexDirection: "column", minHeight: 0 }}>
        <div style={{ padding: 12, borderBottom: "1px solid var(--line)" }} className="col">
          <div className="input-icon">
            <Search size={14} />
            <input className="input" placeholder="Find by name, or what feeds it…" value={q} onChange={(e) => setQ(e.target.value)} />
          </div>
          <div className="row wrap" style={{ gap: 4 }}>
            <button className={`chip${type === "all" ? " on" : ""}`} onClick={() => setType("all")}>All <span className="n">{total}</span></button>
            {(data?.types ?? []).map((t) => (
              <button key={t.id} className={`chip${type === t.id ? " on" : ""}`} onClick={() => setType(t.id)}>{t.label} <span className="n">{t.count}</span></button>
            ))}
          </div>
        </div>
        <div ref={listRef} style={{ overflowY: "auto", flex: 1, padding: 6 }} role="listbox" aria-label="Equipment">
          {list.map((e) => (
            <button key={e.id} role="option" aria-selected={e.id === current?.id} className={`eq-row${e.id === current?.id ? " on" : ""}`} onClick={() => go(e.id)}>
              <div className="ellipsis">{e.label.toLowerCase().includes(e.type_label.toLowerCase()) ? e.label : `${e.type_label} · ${e.label}`}</div>
              <div className="xs mute ellipsis">{e.points} points{e.fed_by[0] ? ` · fed by ${e.fed_by[0].label}` : ""}</div>
            </button>
          ))}
          {isLoading && <div className="mute small" style={{ padding: 12 }}>Finding the equipment with a 3D model…</div>}
          {!isLoading && !list.length && <div className="mute small" style={{ padding: 12 }}>No equipment matches.</div>}
        </div>
        <div className="xs mute" style={{ padding: "8px 12px", borderTop: "1px solid var(--line)" }}>
          {data?.without_model ?? "…"} more have no model: drives, plant groups, passive parts.
        </div>
      </div>

      <div style={{ flex: 1, minWidth: 0, display: "flex", flexDirection: "column", gap: 10 }}>
        <div className="row wrap" style={{ minHeight: 32, rowGap: 6 }}>
          <button className="btn icon sm" onClick={() => step(-1)} title="Previous (↑ or K)" aria-label="Previous (↑ or K)"><ChevronLeft size={15} /></button>
          <button className="btn icon sm" onClick={() => step(1)} title="Next (↓ or J)" aria-label="Next (↓ or J)"><ChevronRight size={15} /></button>
          <b>{current?.label ?? ""}</b>
          <span className="mute small nowrap">{isLoading ? "" : idx >= 0 ? `${idx + 1} of ${list.length}` : "not in the filtered list"}</span>
          {current?.fed_by.slice(0, 2).map((f) => (
            byId.has(f.id)
              ? <button key={f.id} className="btn ghost sm" onClick={() => go(f.id)} title={`${current.label} is fed by ${f.label}`}><ArrowUp size={13} /> {f.label}</button>
              : <span key={f.id} className="badge" title="Fed by">{f.label}</span>
          ))}
          <span className="grow" />
          {current && <SourceLink refId={current.id} label="Where it was read" />}
          <select className="input" style={{ width: "auto", minWidth: 140, maxWidth: 210, height: 28 }} value={scenario} title="Simulated values: the scenario keeps running as you move between equipment"
            onChange={(e) => setParams((p) => { e.target.value === "normal" ? p.delete("scenario") : p.set("scenario", e.target.value); return p; }, { replace: true })}>
            {Object.entries(SCENARIOS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>
        </div>
        {current && <ModelCardView project={project} node={current.id} compact />}
        {viewId && (
          <Viewer3D
            key={viewId}
            // one simulated clock across units and visits (pool.SIM_STARTED); kept warm for the next visit
            src={unitViewerSrc(project, theme, viewId, scenario)}
            keep
            title="Equipment 3D"
            project={project}
            views={EQUIPMENT_VIEWS}
            partNav
            scenarioQuery={`equip=${encodeURIComponent(viewId)}`}
            onOpenEquipment={(id) => byId.has(id) && go(id)}
          />
        )}
      </div>
    </Page>
  );
}
