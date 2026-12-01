import { StrictMode, Suspense, lazy } from "react";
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
import { Later } from "./pages/Later";
import { SetupHome } from "./pages/setup/SetupHome";
import { SetupBuilding } from "./pages/setup/SetupBuilding";
import { ProjectLayout } from "./pages/project/ProjectLayout";
import { Twin } from "./pages/project/Twin";
import { Tree } from "./pages/project/Tree";
import { Graph3D } from "./pages/project/Graph3D";
import { Equipment } from "./pages/project/Equipment";
import { CostTab } from "./pages/project/CostTab";
import { Documents } from "./pages/project/Documents";
import { Plant } from "./pages/project/Plant";
import { Outputs } from "./pages/project/Outputs";
import { Sketches } from "./pages/project/Sketches";
import { Niagara } from "./pages/project/Niagara";
import { Graphics } from "./pages/project/Graphics";
import { Sequences } from "./pages/project/Sequences";
import { Location } from "./pages/project/Location";
import { Notes } from "./pages/project/Notes";
import { MemoryPage } from "./memory/MemoryPage";
import { ProjectMemory } from "./memory/ProjectMemory";
import { ConsentAsk } from "./memory/Consent";
import { OverviewPage } from "./pages/overview/Overview";
import { Complete } from "./pages/overview/Complete";
import { Tour } from "./pages/overview/Tour";
import { Accuracy } from "./pages/Accuracy";
import { KnowledgeModel } from "./pages/shared/KnowledgeModel";
import { Tribal } from "./pages/shared/Tribal";
import { EquipmentLibrary } from "./pages/shared/EquipmentLibrary";
import { ProjectTribal } from "./pages/project/ProjectTribal";

// The data grid is large: it loads with the review page, not before.
const Review = lazy(() => import("./pages/project/Review").then((m) => ({ default: m.Review })));
const Changes = lazy(() => import("./pages/project/Changes").then((m) => ({ default: m.Changes })));
const PointSchedule = lazy(() => import("./pages/project/PointSchedule").then((m) => ({ default: m.PointSchedule })));
const DataTables = lazy(() => import("./pages/project/DataTables").then((m) => ({ default: m.DataTables })));

const qc = new QueryClient({ defaultOptions: { queries: { staleTime: 20_000, retry: 1, refetchOnWindowFocus: false } } });

function RouteError() {
  const e = useRouteError() as Error;
  return (
    <div className="page">
      <div className="note bad">Something went wrong on this page: {e?.message ?? String(e)}</div>
    </div>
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
      { path: "idea", element: <OverviewPage which="idea" /> },
      { path: "why", element: <OverviewPage which="why" /> },
      { path: "how", element: <OverviewPage which="how" /> },
      { path: "architecture", element: <OverviewPage which="architecture" /> },
      { path: "ontology", element: <OverviewPage which="ontology" /> },
      { path: "roadmap", element: <OverviewPage which="roadmap" /> },
      { path: "complete", element: <Complete /> },
      { path: "tour", element: <Tour /> },
      { path: "accuracy", element: <Accuracy /> },
      { path: "km", element: <KnowledgeModel /> },
      { path: "tribal", element: <Tribal /> },
      { path: "equipment-library", element: <EquipmentLibrary /> },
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
          { path: "review", element: <Suspense fallback={<Loading what="Opening the review" />}><Review /></Suspense> },
          { path: "points", element: <Suspense fallback={<Loading what="Opening the point schedule" />}><PointSchedule /></Suspense> },
          { path: "documents", element: <Documents /> },
          { path: "cost", element: <CostTab /> },
          { path: "outputs", element: <Outputs /> },
          { path: "sketches", element: <Sketches /> },
          { path: "niagara", element: <Niagara /> },
          { path: "location", element: <Location /> },
          { path: "graphics", element: <Graphics /> },
          { path: "sequences", element: <Sequences /> },
          { path: "data", element: <Suspense fallback={<Loading what="Opening the data tables" />}><DataTables /></Suspense> },
          { path: "notes", element: <Notes /> },
          { path: "changes", element: <Suspense fallback={<Loading what="Opening the changes" />}><Changes /></Suspense> },
          { path: "memory", element: <ProjectMemory /> },
          { path: "project-tribal", element: <ProjectTribal /> },
          { path: "later/:page", element: <Later /> },
        ],
      },
      { path: "*", element: <Navigate to="/projects" replace /> },
    ],
  },
]);

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <QueryClientProvider client={qc}>
      <AppState>
        <RouterProvider router={router} />
        <Toasts />
        <ConsentAsk />
      </AppState>
    </QueryClientProvider>
  </StrictMode>,
);
