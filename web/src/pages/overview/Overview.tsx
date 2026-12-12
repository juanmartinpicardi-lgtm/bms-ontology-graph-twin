// The Overview pages (F1): built once on the server (projectmodel/overview/,
// api/overview.py) and shown here in a frame, in the app's theme, like the viewers. A link inside a page posts
// {name: "go", to} and opens that page here. The workflow, idea and ontology pages are this
// one component; the agent tours add their own controls (Tour.tsx).
import { useNavigate } from "react-router";
import { OVERVIEW } from "../../nav";
import { useActiveProject } from "../../shell/Shell";
import { useApp, usePublishScreen } from "../../state";
import { ViewerFrame } from "../../ui";
import { Page } from "../../shell/PageLayout";

const TITLES: Record<string, string> = Object.fromEntries(OVERVIEW.map((i) => [i.key, i.title]));

/** A path from a page (story_html.route) to this app's: the open project fills "{project}". */
export function resolveTo(to: string, project: string | null): string {
  if (to.includes("{project}")) {
    if (!project) return "/projects";
    to = to.replace("{project}", project);
  }
  const [path, query] = to.split("?");
  const q = query ? `?${query}` : "";
  return `${path}${q}`;
}

export function useGo() {
  const nav = useNavigate();
  const project = useActiveProject();
  return (v: any) => {
    if (v?.name === "go" && typeof v.to === "string") nav(resolveTo(v.to, project));
  };
}

export function OverviewPage({ which }: { which: "flow" | "idea" | "ontology" }) {
  const { theme } = useApp();
  const go = useGo();
  const title = TITLES[which] ?? which;
  usePublishScreen({ page: which, title });
  return (
    <Page full className="fade-in">
      <ViewerFrame key={`${which}-${theme}`} src={`/api/overview/${which}/page?theme=${theme}`} title={title} onEvent={go} />
    </Page>
  );
}
