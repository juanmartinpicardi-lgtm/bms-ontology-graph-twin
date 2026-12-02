// A page that can't work on this building (ux-review F3): why, in plain words, and where to go instead, never an
// error. The reasons come from the server (api/graph.py page_limits).
import type { ReactNode } from "react";
import { Link } from "react-router";
import { Plus } from "lucide-react";
import { Empty } from "../../ui";
import { useProjects } from "../../shell/Shell";

export function NotHere({ icon, page, why }: { icon: ReactNode; page: string; why: string }) {
  const { data } = useProjects();
  // a building set up from its documents, where the page works: the way to see it now
  const other = data?.projects.find((x) => x.input === "documents");
  return (
    <Empty icon={icon} title="Not for this building">
      <div className="col" style={{ gap: 12, alignItems: "center", maxWidth: 520 }}>
        <span>{why}</span>
        <div className="row" style={{ gap: 8, flexWrap: "wrap", justifyContent: "center" }}>
          {other && <Link className="btn primary" to={`/p/${other.id}/${page}`}>See it on {other.name}</Link>}
          <Link className={`btn${other ? "" : " primary"}`} to="/setup"><Plus size={14} /> Add a building from its documents</Link>
        </div>
      </div>
    </Empty>
  );
}
