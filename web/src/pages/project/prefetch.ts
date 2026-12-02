// What a project tab needs first, fetched while the pointer rests on the tab (ux-review S5): the page's code and its
// main list, under the page's own query key, so the click opens a page that already has both. The imports are the same
// files main.tsx loads lazily, so the browser fetches each chunk once.
import type { QueryClient } from "@tanstack/react-query";
import { get, pp } from "../../api/client";

const CODE: Record<string, () => Promise<unknown>> = {
  twin: () => import("./Twin"), location: () => import("./Location"), tree: () => import("./Tree"),
  graph: () => import("./Graph3D"), equipment: () => import("./Equipment"), plant: () => import("./Plant"),
  review: () => import("./Review"), changes: () => import("./Changes"), points: () => import("./PointSchedule"),
  sequences: () => import("./Sequences"), graphics: () => import("./Graphics"), data: () => import("./DataTables"),
  outputs: () => import("./Outputs"), niagara: () => import("./Niagara"), cost: () => import("./CostTab"),
  documents: () => import("./Documents"), sketches: () => import("./Sketches"), notes: () => import("./Notes"),
  "project-tribal": () => import("./ProjectTribal"), memory: () => import("../../memory/ProjectMemory"),
};

// the page's first query: [its key, its URL], as the page itself asks for it
const DATA: Record<string, (p: string) => [unknown[], string]> = {
  equipment: (p) => [["equipment3d", p], `${pp(p)}/equipment3d`],
  plant: (p) => [["plant3d", p], `${pp(p)}/plant3d`],
  tree: (p) => [["tree", p], `${pp(p)}/tree`],
  points: (p) => [["iolist", p], `${pp(p)}/iolist`],
  sequences: (p) => [["sequences", p], `${pp(p)}/sequences`],
  graphics: (p) => [["graphics", p], `${pp(p)}/graphics`],
  data: (p) => [["tables", p], `${pp(p)}/tables`],
  changes: (p) => [["changes", p], `${pp(p)}/changes`],
};

export function prefetchPage(qc: QueryClient, project: string, page: string) {
  CODE[page]?.().catch(() => undefined);
  const d = DATA[page]?.(project);
  if (d) qc.prefetchQuery({ queryKey: d[0], queryFn: () => get(d[1]), staleTime: 30_000 });
}
