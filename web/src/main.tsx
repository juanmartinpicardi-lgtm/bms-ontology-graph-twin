import { StrictMode, Suspense, lazy, type ComponentType } from "react";
import { createRoot } from "react-dom/client";
import { Navigate, RouterProvider, createBrowserRouter, useRouteError } from "react-router";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import "./styles/tokens.css";
import "./styles/base.css";
import "./styles/components.css";
import { AppState, useApp } from "./state";
import { Shell } from "./shell/Shell";
import { Loading } from "./ui";
import { Projects } from "./pages/Projects";
import { ProjectLayout } from "./pages/project/ProjectLayout";
import { ConsentAsk } from "./memory/Consent";
import { Page } from "./shell/PageLayout";
import { NotFound } from "./pages/NotFound";
import { AuthGate } from "./auth/AuthGate";
import { SetPassword } from "./auth/SetPassword";

// Every page's code loads when the page is first opened, not with the app (ux-review S3): the first screen waits only
// for the frame, Projects and the agent's button. Each page is its own file in dist/assets.
type Mod = Record<string, unknown>;
const page = <M extends Mod>(load: () => Promise<M>, name: keyof M & string) =>
  lazy(() => load().then((m) => ({ default: m[name] as ComponentType<any> })));

const Review = page(() => import("./pages/project/Review"), "Review");
const Changes = page(() => import("./pages/project/Changes"), "Changes");
const PointSchedule = page(() => import("./pages/project/PointSchedule"), "PointSchedule");
const DataTables = page(() => import("./pages/project/DataTables"), "DataTables");
const Later = page(() => import("./pages/Later"), "Later");
const Collaborate = page(() => import("./pages/Collaborate"), "Collaborate");
const SetupHome = page(() => import("./pages/setup/SetupHome"), "SetupHome");
const SetupBuilding = page(() => import("./pages/setup/SetupBuilding"), "SetupBuilding");
const Twin = page(() => import("./pages/project/Twin"), "Twin");
const Tree = page(() => import("./pages/project/Tree"), "Tree");
const Graph3D = page(() => import("./pages/project/Graph3D"), "Graph3D");
const Equipment = page(() => import("./pages/project/Equipment"), "Equipment");
const CostTab = page(() => import("./pages/project/CostTab"), "CostTab");
const Documents = page(() => import("./pages/project/Documents"), "Documents");
const Plant = page(() => import("./pages/project/Plant"), "Plant");
const Outputs = page(() => import("./pages/project/Outputs"), "Outputs");
const Niagara = page(() => import("./pages/project/Niagara"), "Niagara");
const Graphics = page(() => import("./pages/project/Graphics"), "Graphics");
const Sequences = page(() => import("./pages/project/Sequences"), "Sequences");
const Location = page(() => import("./pages/project/Location"), "Location");
const Notes = page(() => import("./pages/project/Notes"), "Notes");
const MemoryPage = page(() => import("./memory/MemoryPage"), "MemoryPage");
const ProjectMemory = page(() => import("./memory/ProjectMemory"), "ProjectMemory");
const OverviewPage = page(() => import("./pages/overview/Overview"), "OverviewPage");
const Tour = page(() => import("./pages/overview/Tour"), "Tour");
const Accuracy = page(() => import("./pages/Accuracy"), "Accuracy");
const Settings = page(() => import("./pages/Settings"), "Settings");
const KnowledgeModel = page(() => import("./pages/shared/KnowledgeModel"), "KnowledgeModel");
const Tribal = page(() => import("./pages/shared/Tribal"), "Tribal");
const EquipmentLibrary = page(() => import("./pages/shared/EquipmentLibrary"), "EquipmentLibrary");
const ProjectTribal = page(() => import("./pages/project/ProjectTribal"), "ProjectTribal");
const Docs = page(() => import("./docs/DocsPage"), "DocsPage");
const Admin = page(() => import("./pages/admin/Admin"), "Admin");
const FeedbackPage = page(() => import("./pages/feedback/Feedback"), "FeedbackPage");

const qc = new QueryClient({ defaultOptions: { queries: { staleTime: 20_000, retry: 1, refetchOnWindowFocus: false } } });

function RouteError() {
  const e = useRouteError() as Error;
  return (
    <Page>
      <div className="note bad">Something went wrong on this page: {e?.message ?? String(e)}</div>
    </Page>
  );
}

function Toasts() {
  const { toasts } = useApp();
  return (
    <div className="toasts" role="status">
      {toasts.map((t) => (
        <div key={t.id} className="toast">
          {t.text}
          {t.action && <button onClick={t.action.run}>{t.action.label}</button>}
        </div>
      ))}
    </div>
  );
}

const router = createBrowserRouter([
  {
    element: <Shell />,
    errorElement: <RouteError />,
    children: [
      { index: true, element: <Navigate to="/projects" replace /> },
      { path: "projects", element: <Projects /> },
      { path: "setup", element: <SetupHome /> },
      { path: "setup/:slug/:step?", element: <SetupBuilding /> },
      { path: "later/:page", element: <Later /> },
      { path: "memory", element: <MemoryPage /> },
      { path: "memory/journal/:eid", element: <MemoryPage /> },
      // F1 part 2: the Overview pages, shared knowledge and the accuracy page (Q1)
      { path: "flow", element: <OverviewPage which="flow" /> },
      { path: "idea", element: <OverviewPage which="idea" /> },
      { path: "why", element: <OverviewPage which="why" /> },
      { path: "how", element: <OverviewPage which="how" /> },
      { path: "ontology", element: <OverviewPage which="ontology" /> },
      { path: "tour", element: <Tour /> },
      { path: "accuracy", element: <Accuracy /> },
      { path: "settings", element: <Settings /> },
      { path: "km", element: <KnowledgeModel /> },
      { path: "tribal", element: <Tribal /> },
      { path: "equipment-library", element: <EquipmentLibrary /> },
      { path: "docs/:section?", element: <Suspense fallback={<Loading what="Opening the documentation" />}><Docs /></Suspense> },
      { path: "admin", element: <Admin /> },
      { path: "feedback", element: <FeedbackPage /> },
      { path: "join", element: <Collaborate /> },  // signed in: "Come build with us" (signed out, AuthGate shows the ask for access)
      {
        path: "p/:site/:input",
        element: <ProjectLayout />,
        children: [
          { index: true, element: <Navigate to="twin" replace /> },
          { path: "twin", element: <Twin /> },
          { path: "tree", element: <Tree /> },
          { path: "graph", element: <Graph3D /> },
          { path: "equipment", element: <Equipment /> },
          { path: "plant", element: <Plant /> },
          { path: "review", element: <Suspense fallback={<Loading what="Opening the review" shape="table" />}><Review /></Suspense> },
          { path: "points", element: <Suspense fallback={<Loading what="Opening the point schedule" shape="table" />}><PointSchedule /></Suspense> },
          { path: "documents", element: <Documents /> },
          { path: "cost", element: <CostTab /> },
          { path: "outputs", element: <Outputs /> },
          { path: "niagara", element: <Niagara /> },
          { path: "location", element: <Location /> },
          { path: "graphics", element: <Graphics /> },
          { path: "sequences", element: <Sequences /> },
          { path: "data", element: <Suspense fallback={<Loading what="Opening the data tables" shape="table" />}><DataTables /></Suspense> },
          { path: "notes", element: <Notes /> },
          { path: "changes", element: <Suspense fallback={<Loading what="Opening the changes" shape="table" />}><Changes /></Suspense> },
          { path: "memory", element: <ProjectMemory /> },
          { path: "project-tribal", element: <ProjectTribal /> },
          { path: "later/:page", element: <Later /> },
          { path: "*", element: <NotFound /> },
        ],
      },
      { path: "*", element: <NotFound /> },
    ],
  },
]);

// A short set-password link (/i/XXXX-XXXX) opens before any sign-in: it is how an invited person gets a password.
const setPasswordCode = window.location.pathname.match(/^\/i\/([^/]+)\/?$/)?.[1];

createRoot(document.getElementById("root")!).render(
  setPasswordCode ? <StrictMode><SetPassword code={decodeURIComponent(setPasswordCode)} /></StrictMode> :
  <StrictMode>
    <QueryClientProvider client={qc}>
      <AppState>
        <AuthGate router={router}>
          <RouterProvider router={router} />
          <Toasts />
          <ConsentAsk />
        </AuthGate>
      </AppState>
    </QueryClientProvider>
  </StrictMode>,
);
