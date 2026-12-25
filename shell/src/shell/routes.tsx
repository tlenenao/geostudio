// SPDX-License-Identifier: Apache-2.0
import { editorPath } from "./editorPath";
import {
  loadMapEditor,
  loadAppBuilder,
  loadAppRuntime,
  loadDatasetEdit,
  loadItemDetail,
  loadPublicItem,
} from "./routePreload";
import { lazy, Suspense } from "react";
import {
  Routes,
  Route,
  Outlet,
  Navigate,
  useNavigate,
  useParams,
  useSearchParams,
  useLocation,
  createBrowserRouter,
  createMemoryRouter,
  createRoutesFromElements,
  type RouteObject,
} from "react-router-dom";
import { RequireAuth } from "../auth/RequireAuth";
import { RequirePrivilege } from "../auth/RequirePrivilege";
import { AppLayout } from "./AppLayout";
import { t } from "../i18n";
import { useOpenItem } from "./useOpenItem";
import { resolvePipelineEditorPath } from "./resolvePipelineEditorPath";
import { useItemClient } from "../api/ItemClientProvider";
import { useActiveExtensions, usePublicItem } from "../api/hooks";
import { AppErrorFallback } from "../AppErrorBoundary";
import { RouteTitle } from "./RouteTitle";
import type { CatalogTabId } from "../pages/catalog/CatalogTabs";
import { LoadingState } from "../ui/kit/LoadingState";

// Découpage par route (Task 8, SP-60/GAP-68) : chaque page lourde part dans
// son propre chunk, chargé seulement quand sa route est visitée — le chunk
// d'entrée ne porte plus que le socle partagé (routeur, chrome, kit UI).
// Patron identique à MapView (Task 7) : lazy() + import().then(pick export
// nommé) — aucune page de shell/src/pages/ n'a d'export default (vérifié par
// grep). <Suspense> unique autour de <Outlet/> dans ProtectedLayout (routes
// protégées) et un second autour du retour de AppRoutes() pour les 4 routes
// hors layout protégé (cf. plus bas) : React affiche le fallback pour
// n'importe quel enfant suspendu, pas seulement le premier rendu.
const AccessibilityStatementPage = lazy(() =>
  import("../pages/AccessibilityStatementPage").then((m) => ({
    default: m.AccessibilityStatementPage,
  })),
);
const PublicNotFound = lazy(() =>
  import("../pages/PublicNotFound").then((m) => ({ default: m.PublicNotFound })),
);
const PublicCatalogPage = lazy(() =>
  import("../pages/PublicCatalogPage").then((m) => ({ default: m.PublicCatalogPage })),
);
const DataPage = lazy(() => import("../pages/DataPage").then((m) => ({ default: m.DataPage })));
const CreatePage = lazy(() =>
  import("../pages/CreatePage").then((m) => ({ default: m.CreatePage })),
);
const CatalogPage = lazy(() =>
  import("../pages/CatalogPage").then((m) => ({ default: m.CatalogPage })),
);
// Même chunk que CatalogPage (réexporté par elle) : hors de la charge initiale (SHELL-02).
const CatalogTabs = lazy(() =>
  import("../pages/CatalogPage").then((m) => ({ default: m.CatalogTabs })),
);
const ItemDetailPage = lazy(() => loadItemDetail().then((m) => ({ default: m.ItemDetailPage })));
const MapEditorPage = lazy(() => loadMapEditor().then((m) => ({ default: m.MapEditorPage })));
const AppBuilderPage = lazy(() => loadAppBuilder().then((m) => ({ default: m.AppBuilderPage })));
const AppRuntimePage = lazy(() => loadAppRuntime().then((m) => ({ default: m.AppRuntimePage })));
const SitePublicPage = lazy(() =>
  import("../pages/SitePublicPage").then((m) => ({ default: m.SitePublicPage })),
);
const PublicItemPage = lazy(() => loadPublicItem().then((m) => ({ default: m.PublicItemPage })));
const DatasetPage = lazy(() =>
  import("../pages/DatasetPage").then((m) => ({ default: m.DatasetPage })),
);
const DatasetEditPage = lazy(() => loadDatasetEdit().then((m) => ({ default: m.DatasetEditPage })));
const PipelineBuilderPage = lazy(() =>
  import("../pages/PipelineBuilderPage").then((m) => ({ default: m.PipelineBuilderPage })),
);
const VisualQueryWizardPage = lazy(() =>
  import("../pages/VisualQueryWizardPage").then((m) => ({ default: m.VisualQueryWizardPage })),
);
const ReportEditPage = lazy(() =>
  import("../pages/ReportEditPage").then((m) => ({ default: m.ReportEditPage })),
);
const SqlLabPage = lazy(() =>
  import("../pages/SqlLabPage").then((m) => ({ default: m.SqlLabPage })),
);
const NotebookPage = lazy(() =>
  import("../pages/NotebookPage").then((m) => ({ default: m.NotebookPage })),
);
const AdminExtensionsPage = lazy(() =>
  import("../pages/AdminExtensionsPage").then((m) => ({ default: m.AdminExtensionsPage })),
);
const AdminInfrastructurePage = lazy(() =>
  import("../pages/AdminInfrastructurePage").then((m) => ({ default: m.AdminInfrastructurePage })),
);
const BrandAdminPage = lazy(() =>
  import("../pages/BrandAdminPage").then((m) => ({ default: m.BrandAdminPage })),
);
const CollectionsAdminPage = lazy(() =>
  import("../pages/CollectionsAdminPage").then((m) => ({ default: m.CollectionsAdminPage })),
);
const HarvestSourcesAdminPage = lazy(() =>
  import("../pages/HarvestSourcesAdminPage").then((m) => ({ default: m.HarvestSourcesAdminPage })),
);
const AdminWebhooksPage = lazy(() =>
  import("../pages/AdminWebhooksPage").then((m) => ({ default: m.AdminWebhooksPage })),
);
const RolesAdminPage = lazy(() =>
  import("../pages/RolesAdminPage").then((m) => ({ default: m.RolesAdminPage })),
);
const ComplianceAdminPage = lazy(() =>
  import("../pages/ComplianceAdminPage").then((m) => ({ default: m.ComplianceAdminPage })),
);
const LlmGovernancePage = lazy(() =>
  import("../pages/LlmGovernancePage").then((m) => ({ default: m.LlmGovernancePage })),
);
const UsersAdminPage = lazy(() =>
  import("../pages/UsersAdminPage").then((m) => ({ default: m.UsersAdminPage })),
);
// UX-10 : galerie de développement absente du build de production. Vite remplace
// import.meta.env.DEV statiquement : la branche et le chunk disparaissent du bundle.
const KitGalleryPage = import.meta.env.DEV
  ? lazy(() => import("../pages/KitGalleryPage").then((m) => ({ default: m.KitGalleryPage })))
  : null;
const UsagePage = lazy(() => import("../pages/UsagePage").then((m) => ({ default: m.UsagePage })));
const SettingsPage = lazy(() =>
  import("../pages/SettingsPage").then((m) => ({ default: m.SettingsPage })),
);
const CollectPage = lazy(() =>
  import("../pages/CollectPage").then((m) => ({ default: m.CollectPage })),
);
const EmbedPage = lazy(() => import("../pages/EmbedPage").then((m) => ({ default: m.EmbedPage })));

function CatalogRoute() {
  const [params] = useSearchParams();
  const raw = params.get("tab");
  const tab: CatalogTabId = raw === "views" || raw === "reports" ? raw : "all";
  const fixedType = tab === "views" ? "bookmark" : tab === "reports" ? "report" : undefined;
  const { onOpenItem, prefetchItem, openError } = useOpenItem();
  const errorKey =
    tab === "views"
      ? "routes.openBookmarkError"
      : tab === "reports"
        ? "routes.openReportError"
        : "routes.openItemError";
  return (
    <CatalogPage
      key={tab}
      onOpenItem={onOpenItem}
      onPrefetchItem={prefetchItem}
      fixedType={fixedType}
      tabs={
        <Suspense fallback={null}>
          <CatalogTabs active={tab} />
        </Suspense>
      }
      openError={openError ? t(errorKey) : undefined}
    />
  );
}

function ItemDetailRoute() {
  const { pk } = useParams();
  const navigate = useNavigate();
  const client = useItemClient();
  return (
    <ItemDetailPage
      pk={pk!}
      onDeleted={() => void navigate("/")}
      onOpenEditor={(type, item) => {
        if (type === "pipeline") {
          void resolvePipelineEditorPath(client, pk!).then((path) => navigate(path));
          return;
        }
        void navigate(editorPath(pk!, type, item));
      }}
    />
  );
}

function MapEditorRoute() {
  const { pk } = useParams();
  return <MapEditorPage pk={pk!} />;
}

function AppBuilderRoute() {
  const { pk } = useParams();
  return <AppBuilderPage pk={pk!} />;
}

function DatasetEditRoute() {
  const { pk } = useParams();
  return <DatasetEditPage pk={pk!} />;
}

function PipelineNewRoute() {
  const location = useLocation();
  const title = (location.state as { title?: string } | null)?.title;
  // j05-022/j06-013 : créer un pipeline exige automation.manage — refus
  // explicite avant l'éditeur, pas un 403 à l'enregistrement. Seules les
  // routes de CRÉATION sont gardées : l'édition d'un item existant reste
  // décidée par sa permission d'objet (lecture seule pour un partage).
  return (
    <RequirePrivilege privilege="automation.manage" deniedMessage={t("routes.automationOnly")}>
      <PipelineBuilderPage pk={null} initialTitle={title} />
    </RequirePrivilege>
  );
}

function PipelineEditRoute() {
  const { pk } = useParams();
  return <PipelineBuilderPage pk={pk!} />;
}

function VisualQueryWizardNewRoute() {
  const location = useLocation();
  const title = (location.state as { title?: string } | null)?.title;
  // j05b-009 : l'assistant écrit un pipeline ET une collection de sortie
  // (automation.manage + data.manage) ; l'Analyste en est écarté avec une
  // explication plutôt qu'un échec à la soumission.
  return (
    <RequirePrivilege privilege="automation.manage" deniedMessage={t("routes.visualQueryOnly")}>
      <RequirePrivilege privilege="data.manage" deniedMessage={t("routes.visualQueryOnly")}>
        <VisualQueryWizardPage pipelinePk={null} initialTitle={title} />
      </RequirePrivilege>
    </RequirePrivilege>
  );
}

function VisualQueryWizardEditRoute() {
  const { pipelinePk } = useParams();
  return <VisualQueryWizardPage pipelinePk={pipelinePk!} />;
}

function RedirectPreservingState({ to }: { to: string }) {
  const location = useLocation();
  return <Navigate to={to} replace state={location.state} />;
}

function VisualQueryLegacyRedirect() {
  const { pipelinePk = "" } = useParams();
  return <Navigate to={`/pipelines/${encodeURIComponent(pipelinePk)}/visual`} replace />;
}

function ReportNewRoute() {
  const location = useLocation();
  const bookmarkItemId = (location.state as { bookmarkItemId?: string } | null)?.bookmarkItemId;
  return <ReportEditPage pk={null} initialBookmarkItemId={bookmarkItemId} />;
}

function ReportEditRoute() {
  const { pk } = useParams();
  return <ReportEditPage pk={pk!} />;
}

function AppRuntimeRoute() {
  const { pk, pageId } = useParams();
  return <AppRuntimePage pk={pk!} pageId={pageId} />;
}

function SitePublicRoute() {
  const { slug } = useParams();
  return <SitePublicPage slug={slug!} />;
}

function PublicItemRoute() {
  const { pk } = useParams();
  // Données demandées pendant que le code de la page se télécharge ; elle les relit du cache.
  // La frontière est ici : suspendue plus haut, la route ne lancerait ses requêtes qu'après.
  usePublicItem(pk!);
  useActiveExtensions();
  return (
    <Suspense fallback={<LoadingState />}>
      <PublicItemPage pk={pk!} />
    </Suspense>
  );
}

function DatasetRoute() {
  const { collectionId } = useParams();
  return <DatasetPage collectionId={collectionId!} />;
}

function EmbedRoute() {
  const { token } = useParams();
  return <EmbedPage token={token!} />;
}

function CollectRoute() {
  const { token } = useParams();
  return <CollectPage token={token!} />;
}

function ProtectedLayout() {
  return (
    <RequireAuth>
      <AppLayout>
        <Suspense fallback={<LoadingState />}>
          <Outlet />
        </Suspense>
      </AppLayout>
    </RequireAuth>
  );
}

// Arbre de routes partagé entre AppRoutes() (component router, via
// createRoutesFromElements) et createAppRouter() (data router, via
// createBrowserRouter/createMemoryRouter) — Task 25/SP-B6a. Copié tel quel
// depuis l'ancien corps de AppRoutes(), aucun chemin/élément changé.
function routeElements() {
  return (
    <>
      <Route element={<ProtectedLayout />}>
        <Route path="/" element={<CatalogRoute />} />
        <Route
          path="/data"
          element={
            <RequirePrivilege privilege="data.view" deniedMessage={t("routes.dataOnly")}>
              <DataPage />
            </RequirePrivilege>
          }
        />
        <Route
          path="/create"
          element={
            <RequirePrivilege
              privilege={["maps.manage", "apps.manage"]}
              deniedMessage={t("routes.createOnly")}
            >
              <CreatePage />
            </RequirePrivilege>
          }
        />
        <Route path="/items/:pk" element={<ItemDetailRoute />} />
        <Route path="/bookmarks" element={<Navigate to="/?tab=views" replace />} />
        <Route path="/reports" element={<Navigate to="/?tab=reports" replace />} />
        <Route path="/tasks" element={<Navigate to="/activity" replace />} />
        <Route path="/maps/:pk" element={<MapEditorRoute />} />
        <Route path="/apps/:pk/edit" element={<AppBuilderRoute />} />
        <Route path="/datasets/:pk/edit" element={<DatasetEditRoute />} />
        <Route path="/pipelines/new" element={<PipelineNewRoute />} />
        <Route path="/pipelines/new/visual" element={<VisualQueryWizardNewRoute />} />
        <Route path="/pipelines/:pk/edit" element={<PipelineEditRoute />} />
        <Route path="/pipelines/:pipelinePk/visual" element={<VisualQueryWizardEditRoute />} />
        <Route
          path="/datasets/visual-query/new"
          element={<RedirectPreservingState to="/pipelines/new/visual" />}
        />
        <Route
          path="/datasets/visual-query/:pipelinePk/edit"
          element={<VisualQueryLegacyRedirect />}
        />
        <Route path="/reports/new" element={<ReportNewRoute />} />
        <Route path="/reports/:pk/edit" element={<ReportEditRoute />} />
        <Route
          path="/analytics/sql"
          element={
            <RequirePrivilege
              privilege="analytics.sql_lab.access"
              deniedMessage={t("routes.analystOnly")}
            >
              <SqlLabPage />
            </RequirePrivilege>
          }
        />
        <Route
          path="/analytics/notebook"
          element={
            <RequirePrivilege
              privilege="analytics.sql_lab.access"
              deniedMessage={t("routes.analystOnly")}
            >
              <NotebookPage />
            </RequirePrivilege>
          }
        />
        <Route
          path="/admin/extensions"
          element={
            <RequirePrivilege
              privilege="admin.extensions.manage"
              deniedMessage={t("routes.adminOnly")}
            >
              <AdminExtensionsPage />
            </RequirePrivilege>
          }
        />
        <Route
          path="/admin/collections"
          element={
            <RequirePrivilege
              privilege="admin.collections.manage"
              deniedMessage={t("routes.adminOnly")}
            >
              <CollectionsAdminPage />
            </RequirePrivilege>
          }
        />
        <Route
          path="/admin/harvest"
          element={
            <RequirePrivilege
              privilege="admin.harvest.manage"
              deniedMessage={t("routes.adminOnly")}
            >
              <HarvestSourcesAdminPage />
            </RequirePrivilege>
          }
        />
        <Route
          path="/admin/webhooks"
          element={
            <RequirePrivilege privilege="automation.manage" deniedMessage={t("routes.adminOnly")}>
              <AdminWebhooksPage />
            </RequirePrivilege>
          }
        />
        <Route
          path="/admin/roles"
          element={
            <RequirePrivilege privilege="admin.roles.manage" deniedMessage={t("routes.rolesOnly")}>
              <RolesAdminPage />
            </RequirePrivilege>
          }
        />
        <Route
          path="/admin/users"
          element={
            <RequirePrivilege privilege="admin.users.manage" deniedMessage={t("routes.usersOnly")}>
              <UsersAdminPage />
            </RequirePrivilege>
          }
        />
        <Route
          path="/admin/compliance"
          element={
            <RequirePrivilege
              privilege={["admin.users.manage", "compliance.manage"]}
              deniedMessage={t("routes.complianceOnly")}
            >
              <ComplianceAdminPage />
            </RequirePrivilege>
          }
        />
        <Route
          path="/admin/copilot"
          element={
            <RequirePrivilege
              privilege="settings.instance.manage"
              deniedMessage={t("routes.adminOnly")}
            >
              <LlmGovernancePage />
            </RequirePrivilege>
          }
        />
        <Route
          path="/admin/infrastructure"
          element={
            <RequirePrivilege
              privilege="settings.instance.manage"
              deniedMessage={t("routes.adminOnly")}
            >
              <AdminInfrastructurePage />
            </RequirePrivilege>
          }
        />
        <Route
          path="/admin/brand"
          element={
            <RequirePrivilege privilege="tenant.brand.manage" deniedMessage={t("routes.adminOnly")}>
              <BrandAdminPage />
            </RequirePrivilege>
          }
        />
        {KitGalleryPage && <Route path="/internal/kit-gallery" element={<KitGalleryPage />} />}
        <Route
          path="/activity"
          element={
            <RequirePrivilege privilege="tasks.view" deniedMessage={t("routes.tasksOnly")}>
              <UsagePage />
            </RequirePrivilege>
          }
        />
        <Route path="/settings" element={<SettingsPage />} />
      </Route>
      <Route path="/apps/:pk/:pageId?" element={<AppRuntimeRoute />} />
      <Route path="/embed/:token" element={<EmbedRoute />} />
      <Route path="/collect/:token" element={<CollectRoute />} />
      <Route path="/sites/:slug" element={<SitePublicRoute />} />
      <Route path="/accessibilite" element={<AccessibilityStatementPage />} />
      <Route path="/public" element={<PublicCatalogPage />} />
      <Route path="/public/items/:pk" element={<PublicItemRoute />} />
      <Route path="/public/datasets/:collectionId" element={<DatasetRoute />} />
      {/* Sans elle, une URL inconnue tombait dans l'errorElement (« Une erreur est survenue »). */}
      <Route path="*" element={<PublicNotFound />} />
    </>
  );
}

export function AppRoutes() {
  return (
    <Suspense fallback={<LoadingState />}>
      <RouteTitle />
      <Routes>{routeElements()}</Routes>
    </Suspense>
  );
}

// Data router de production (Task 25/SP-B6a) — nécessaire pour useBlocker
// (Task 26). `options.initialEntries` bascule sur createMemoryRouter pour
// les tests (sans naviguer le vrai navigateur) ; omis, createBrowserRouter
// (production, App.tsx). Le Suspense englobant l'Outlet couvre les 4 routes
// hors ProtectedLayout (qui ont chacune leurs propres pages lazy) — même
// rôle que le Suspense au sommet de AppRoutes() pour le component router ;
// ProtectedLayout garde son propre Suspense interne pour ses routes lazy,
// inchangé.
export function createAppRouter(options?: { initialEntries?: string[] }) {
  const routes: RouteObject[] = createRoutesFromElements(
    <Route
      element={
        <Suspense fallback={<LoadingState />}>
          <RouteTitle />
          <Outlet />
        </Suspense>
      }
      // Sans errorElement, le data router rend son propre écran d'erreur
      // anglais (pile d'appels comprise) et AppErrorBoundary n'est jamais
      // atteint — revue finale Vague B, I1.
      errorElement={<AppErrorFallback />}
    >
      {routeElements()}
    </Route>,
  );
  return options?.initialEntries
    ? createMemoryRouter(routes, { initialEntries: options.initialEntries })
    : createBrowserRouter(routes);
}
