// A page that has not moved yet: it still works in the Streamlit app, one click away.
import { useParams } from "react-router";
import { ArrowUpRight } from "lucide-react";
import { ALL_LATER, STREAMLIT } from "../nav";
import { usePublishScreen } from "../state";

export function Later() {
  const { page, site, input } = useParams();
  const item = ALL_LATER.find((i) => i.key === page);
  const project = site && input ? `${site}/${input}` : null;
  usePublishScreen({ page: item?.later ?? "", title: item?.title ?? "Page", project });
  if (!item) return <div className="page"><div className="note">No such page.</div></div>;
  const href = `${STREAMLIT}/${item.later}${project ? `?project=${encodeURIComponent(project)}` : ""}`;
  const Icon = item.icon;
  return (
    <div className="page fade-in">
      <div className="card pad" style={{ maxWidth: 560, margin: "8vh auto", textAlign: "center", padding: "40px 32px" }}>
        <div style={{ width: 48, height: 48, borderRadius: "var(--r)", background: "var(--surface-3)", display: "grid", placeItems: "center", margin: "0 auto 16px" }}>
          <Icon size={22} color="var(--mute)" />
        </div>
        <h2>{item.title}</h2>
        <p className="mute" style={{ margin: "8px 0 20px" }}>
          This page has not moved to the new app yet. It works as before in the current app, with the same data once
          both run on the same database.
        </p>
        <a className="btn primary" href={href} target="_blank" rel="noreferrer">
          Open in the current app <ArrowUpRight size={15} />
        </a>
      </div>
    </div>
  );
}
