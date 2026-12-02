// The digital twin: how complete the graph is, then the building in 3D (app/digital_twin.html, unchanged).
import { useEffect, useState } from "react";
import { useNavigate, useSearchParams } from "react-router";
import { useQueryClient } from "@tanstack/react-query";
import { ListTree } from "lucide-react";
import * as bus from "../../dock/viewerBus";
import { SourceLink } from "../../viewers/Source";
import { get, pp } from "../../api/client";
import { useApp, usePublishScreen, type Ref } from "../../state";
import { ViewerFrame } from "../../ui";
import { lastUnit, preload, unitViewerSrc, withShell } from "../../viewer3d/pool";
import { useProject, useProjectId } from "./ProjectLayout";
import { Page } from "../../shell/PageLayout";

const TONE: Record<string, string> = { good: "var(--good)", warn: "var(--warn)", bad: "var(--bad)" };

/**
 * While the twin is on screen and the browser is idle, load the two units most likely asked for next ("explode the
 * AHU") in hidden, paused 3D viewers (viewer3d/pool.ts), one after the other, so that command changes the screen at
 * once instead of loading the unit's viewer from cold. Likely, in order: the unit picked on the twin, the unit last
 * opened on Equipments in this project, then the air handlers with a model in list order ("the AHU" resolves to the
 * first). The equipment list fetched here is the Equipments page's own query.
 */
function useWarmUnit(project: string, theme: string, focus: string | null) {
  const qc = useQueryClient();
  useEffect(() => {
    let off = false;
    const w = window as any;
    const idle = (f: () => void): number => (w.requestIdleCallback ? w.requestIdleCallback(f, { timeout: 2500 }) : setTimeout(f, 1200));
    const stop = (h: number) => (w.cancelIdleCallback ? w.cancelIdleCallback(h) : clearTimeout(h));
    let h = 0;
    h = idle(async () => {
      try {
        type Eq = { id: string; label: string; type: string };
        const list = await qc.fetchQuery({
          queryKey: ["equipment3d", project], staleTime: 60_000,
          queryFn: () => get<{ equipment: Eq[] }>(`${pp(project)}/equipment3d`),
        });
        const units = list.equipment ?? [];
        const has = new Set(units.map((e) => e.id));
        const likely = [focus, lastUnit(project), ...units.filter((e) => e.type === "ahu").map((e) => e.id), units[0]?.id]
          .filter((id, i, a): id is string => !!id && has.has(id) && a.indexOf(id) === i).slice(0, 2);
        // the server's name resolver ("the AHU" -> a unit) builds its index on first use, up to 1 s: build it now
        const first = units.find((e) => e.id === likely[0]);
        if (first) get(`${pp(project)}/resolve?q=${encodeURIComponent(first.label)}&kind=equipment`).catch(() => undefined);
        for (const id of likely) {
          if (off) return;
          await new Promise<void>((go) => { h = idle(() => go()); });
          if (off) return;
          await preload(withShell(unitViewerSrc(project, theme, id)), "Equipment 3D");
        }
      } catch {
        /* no list, no warm unit: the page opens it from cold, as before */
      }
    });
    return () => { off = true; stop(h); };
  }, [project, theme, focus, qc]);
}

export function Twin() {
  const project = useProjectId();
  const { data: p } = useProject();
  const { theme } = useApp();
  const [picked, setPicked] = useState<{ floor?: Ref | null; focus?: Ref | null }>({});
  usePublishScreen({ page: "digital-twin", title: "Digital twin", project, ...picked });
  useWarmUnit(project, theme, picked.focus?.id ?? null);
  const nav = useNavigate();
  // ?sel=<id>: a link from elsewhere (the source panel, a citation) selects that unit or room once the view is up
  const [params] = useSearchParams();
  const sel = params.get("sel");
  useEffect(() => {
    if (!sel) return;
    let off = false;
    bus.waitFor("digital_twin", 20000).then((v) => { if (v && !off) bus.command(v, "select", { target: sel }); });
    return () => { off = true; };
  }, [sel]);
  return (
    <Page full>
      {picked.focus && (
        <div className="row sel-bar">
          <b className="ellipsis">{picked.focus.label}</b>
          <span className="xs mute">selected</span>
          <span className="grow" />
          <button className="chip" onClick={() => nav(`/p/${project}/tree?node=${encodeURIComponent(picked.focus!.id)}`)} title="Its provenance in the tree"><ListTree size={12} /> Tree</button>
          <SourceLink refId={picked.focus.id} label="Where it was read" />
        </div>
      )}
      {/* one compact strip, so the 3D view gets the height (ux-review K2); each tile's detail is in its hint */}
      {p?.completeness && (
        <div className="twin-strip" role="list" aria-label="How complete the graph is">
          {p.completeness.map((c) => (
            <div key={c.key} role="listitem" className="card twin-tile" title={`${c.title}: ${c.sub}`}>
              <div className="row" style={{ gap: 8, alignItems: "baseline" }}>
                <span className="xs mute ellipsis grow">{c.title}</span>
                {/* "—" in grey when there is nothing to count: a red 0% read as a failure on the demo (ux-review C9) */}
                <span className="num" style={{ color: c.measured === false ? "var(--faint)" : TONE[c.tone] }}>
                  {c.measured === false ? "—" : `${Math.round(c.share * 100)}%`}
                </span>
              </div>
              <div className="meter"><i style={{ width: c.measured === false ? 0 : `${c.share * 100}%`, background: TONE[c.tone] }} /></div>
            </div>
          ))}
        </div>
      )}
      <ViewerFrame
        src={`${pp(project)}/views/twin?theme=${theme}`}
        title="Digital twin"
        onEvent={(v) => {
          if (v?.name !== "context") return;
          setPicked({
            floor: v.floor ? { kind: "floor", id: v.floor.id, label: v.floor.label } : null,
            focus: v.sel ? { kind: "equipment", id: v.sel.id, label: v.sel.label } : null,
          });
        }}
      />
    </Page>
  );
}
