// A link that leads nowhere: say so in words and offer the way back (ux-review F12). It replaced a silent redirect to
// Projects for an unknown address, and raw JSON ({"detail": "No project …"}) for an unknown project.
import { Link, useLocation } from "react-router";
import { SearchX } from "lucide-react";
import { Page } from "../shell/PageLayout";
import { usePublishScreen } from "../state";

export function NotFound({ what, why }: { what?: string; why?: string }) {
  const loc = useLocation();
  usePublishScreen({ page: "not-found", title: "Not found" });
  return (
    <Page>
      <div className="empty fade-in">
        <SearchX size={28} strokeWidth={1.4} />
        <b>{what ?? "There is no page here"}</b>
        <div className="small">
          {why ?? <>Nothing lives at <code>{loc.pathname}</code>. The link may be old, or mistyped.</>}{" "}
          <Link className="link" to="/projects">Go to all projects</Link>, or press <span className="kbd">⌘K</span> to search.
        </div>
      </div>
    </Page>
  );
}
