// SPDX-License-Identifier: Apache-2.0
import { Navigate, useNavigate, useSearchParams } from "react-router-dom";
import { useAppConfig, useInstanceInfo, useItem } from "../api/hooks";
import { useQueries } from "@tanstack/react-query";
import { useItemClient } from "../api/ItemClientProvider";
import { legendLayersOf } from "../builder/widgets/mapWidgetConfig";
import { AppRenderer } from "../builder/AppRenderer";
import { WidgetErrorBoundary } from "../builder/WidgetErrorBoundary";
import { LiveDomDocument } from "../renderers/LiveDomDocument";
import { EXTENT_DEBOUNCE_MS, type AnalyticsContextState } from "../builder/AnalyticsContext";
import { getPageLayout, getPages } from "../builder/pages";
import type { MapLayer } from "../api/types";
import { decodeAnalyticsContext, encodeAnalyticsContext } from "../lib/analyticsContextUrl";
import { registerBuiltinWidgets } from "../builder/widgets";
import { registerExampleWidgets } from "../builder/examples";
import { lazy, Suspense, useEffect, useMemo, useRef, useState } from "react";
import { useCreateBookmark, useMe } from "../api/hooks";
import { holdsAnyPrivilege } from "../auth/holdsAnyPrivilege";
import { useRegisterExtensions } from "../builder/extensions/useRegisterExtensions";
import { ApiError } from "../api/ApiError";
import { useAuth } from "../auth/useAuth";
import { Button } from "../ui/kit/Button";
import { Dialog } from "../ui/kit/Dialog";
import { Input } from "../ui/kit/Input";
import { useIsExportRender } from "../shell/useIsExportRender";
import { useExportReadiness } from "../shell/exportReady";
import { ExportPanel } from "../builder/print/ExportPanel";
import { RuntimeHeader } from "./appRuntime/RuntimeHeader";
import { t } from "../i18n";
import { LoadingState } from "../ui/kit/LoadingState";
import { PrintLayerTitles, PrintOverlays } from "../builder/print/PrintOverlays";
import "../i18n/domains/misc";
import "../i18n/domains/widgets";
import "../i18n/domains/exportPrint";
import { qk } from "../api/queryKeys";
import { PUBLIC_TENANT_ID, useCanvasTenantLook } from "../builder/theme";

// Hors du premier affichage : rendu d'impression et copilote, chargés s'ils servent.
const AtlasPages = lazy(() =>
  import("../builder/print/AtlasPages").then((m) => ({ default: m.AtlasPages })),
);
const ReaderCopilotDrawer = lazy(() =>
  import("../builder/copilot/ReaderCopilotDrawer").then((m) => ({
    default: m.ReaderCopilotDrawer,
  })),
);

registerBuiltinWidgets();
await registerExampleWidgets();

export function AppRuntimePage({ pk, pageId }: { pk: string; pageId?: string }) {
  // P07.03 : la route /apps/:pk est hors RequireAuth (lecture publique
  // possible) ; au rechargement le jeton OIDC n'est pas encore là. On
  // attend l'auth avant toute requête, puis un 401 sans session mène à la
  // connexion (returnTo conservé) au lieu de « Accès refusé ».
  const { username, isLoading: authLoading, isAuthenticated, signIn } = useAuth();
  const itemQuery = useItem(pk, { enabled: !authLoading });
  const needsSignIn =
    !authLoading &&
    !isAuthenticated &&
    itemQuery.error instanceof ApiError &&
    itemQuery.error.status === 401;
  useEffect(() => {
    if (needsSignIn) signIn();
  }, [needsSignIn, signIn]);
  // En parallèle de l'item : le cœur vérifie l'accès sur chacune des deux routes.
  const query = useAppConfig(pk, { enabled: !authLoading, mode: "runtime" });
  const navigate = useNavigate();
  // D13 : la légende lit les cartes référencées (clé `["map", pk]` = cache du widget).
  const itemClient = useItemClient();
  const pageLayoutItems = query.data
    ? (pageId ? getPageLayout(query.data, pageId) : query.data.layout).items
    : [];
  const pageMapIds = [
    ...new Set(
      pageLayoutItems
        .map((i) => i.props.mapItemId)
        .filter((v): v is string => typeof v === "string" && v !== ""),
    ),
  ];
  const mapQueries = useQueries({
    queries: pageMapIds.map((pk) => ({
      queryKey: qk.map(pk),
      queryFn: () => itemClient.getMapConfig(pk),
    })),
  });
  const mapConfigsById = Object.fromEntries(pageMapIds.map((pk, i) => [pk, mapQueries[i]?.data]));
  const isExportRender = useIsExportRender();
  const me = useMe().data;
  // Export : pas de session, le tenant vient de /me (jeton injecté).
  const anonymous = !authLoading && !isAuthenticated && !isExportRender;
  useCanvasTenantLook(query.data?.look, me?.tenantId ?? (anonymous ? PUBLIC_TENANT_ID : undefined));
  const instanceQuery = useInstanceInfo();
  const exportEnabled = instanceQuery.data?.exportEnabled === true;
  const copilotEnabled = instanceQuery.data?.copilotEnabled === true;
  const [askOpen, setAskOpen] = useState(false);
  // Monté à la première ouverture : rien à charger pour qui ne pose pas de question.
  const [askUsed, setAskUsed] = useState(false);

  const extensionsRegistered = useRegisterExtensions();

  // Export/print chrome (SP-17a Task 10): the Playwright worker (Task 6)
  // navigates here with ?exportRender=1 (signal : cf. useExportReadiness
  // ci-dessous). `extensionsRegistered`
  // must also be true (fix round, finding I3): without it, the page can still
  // be showing the "Chargement…" spinner below (gated on the same flag) while
  // query.isSuccess alone would already fire the ready signal — the worker
  // would then capture a spinner, not the rendered app.
  // ARC-30 : atlas / fiche d'entité — AtlasPages signale lui-même « prêt ».
  const exportParams = useSearchParams()[0];
  const exportEntityId = exportParams.get("entityId") ?? undefined;
  const atlasMode =
    isExportRender &&
    !!query.data?.printLayout?.atlas &&
    (exportParams.get("atlas") === "1" || !!exportEntityId);
  // AUD-001 : signal = config chargée + extensions + plus aucune requête en
  // vol ni carte en cours de chargement. Le hook ne s'arme qu'en mode export.
  useExportReadiness(isExportRender && !atlasMode && query.isSuccess && extensionsRegistered);

  const [searchParams, setSearchParams] = useSearchParams();
  // Read once at mount ("au montage" per spec) — this component itself
  // writes ?ctx= back, so re-reading on every searchParams change would
  // create a feedback loop. Le disable ci-dessous vise le tableau de
  // dépendances (ESLint y rapporte le problème, pas sur la ligne
  // `useMemo(` elle-même — `eslint-disable-next-line` posé plus haut ne le
  // couvrait pas réellement, jamais remarqué avant le premier vrai passage
  // d'ESLint sur ce fichier, SP-22 Task 3).
  const initialAnalyticsContext = useMemo(
    () => decodeAnalyticsContext(searchParams.get("ctx")),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [],
  );
  const writeTimer = useRef<ReturnType<typeof setTimeout> | null>(null);
  // Toujours écrire via le setSearchParams du dernier rendu : ce setter est lié
  // à la localisation courante, donc il préserve le pathname (ex. le segment
  // :pageId d'une story). Le débounce peut se déclencher après une navigation
  // de page ; sans ce ref, la fermeture capturée au montage réécrirait l'URL
  // relative à l'ancien pathname (avec replace) et ferait « reculer » la page.
  const setSearchParamsRef = useRef(setSearchParams);
  useEffect(() => {
    setSearchParamsRef.current = setSearchParams;
  });
  useEffect(
    () => () => {
      if (writeTimer.current) clearTimeout(writeTimer.current);
    },
    [],
  );

  function handleAnalyticsContextChange(state: AnalyticsContextState) {
    // Additivité (contrainte globale #1) : une app sans interactions="auto"
    // (absent ou "manual") ne doit jamais gagner de ?ctx= dans l'URL — même le
    // contexte vide émis au montage par AnalyticsContextProvider. On ignore
    // silencieusement tout changement tant que le mode auto n'est pas actif ;
    // ne pas planifier le debounce du tout (pas seulement l'écriture finale),
    // pour ne laisser aucune trace d'un timer en attente.
    if (query.data?.interactions !== "auto") return;
    if (writeTimer.current) clearTimeout(writeTimer.current);
    writeTimer.current = setTimeout(() => {
      setSearchParamsRef.current(
        (prev) => {
          const next = new URLSearchParams(prev);
          next.set("ctx", encodeAnalyticsContext(state));
          return next;
        },
        { replace: true },
      );
    }, EXTENT_DEBOUNCE_MS);
  }

  const [currentAnalyticsContext, setCurrentAnalyticsContext] =
    useState<AnalyticsContextState>(initialAnalyticsContext);
  const [saveDialogOpen, setSaveDialogOpen] = useState(false);
  const [viewTitle, setViewTitle] = useState("");
  const createBookmark = useCreateBookmark();
  // Le cœur exige analytics.view pour créer un signet : sans ce privilège (lecteur,
  // visiteur anonyme) le bouton échouerait à coup sûr — masqué (P35.09).
  const canSaveView = holdsAnyPrivilege(me?.privileges ?? [], "analytics.view");

  function handleAnalyticsContextChangeAndTrack(state: AnalyticsContextState) {
    setCurrentAnalyticsContext(state);
    handleAnalyticsContextChange(state);
  }

  async function saveView() {
    const title = viewTitle.trim();
    if (!title) return;
    try {
      await createBookmark.mutateAsync({
        title,
        owner: username ?? "",
        appId: pk,
        pageId: pageId ?? query.data?.pages?.[0]?.id ?? "",
        ...currentAnalyticsContext,
      });
      setSaveDialogOpen(false);
      setViewTitle("");
      createBookmark.reset();
    } catch {
      // surfaced via createBookmark.isError
    }
  }

  if (
    authLoading ||
    needsSignIn ||
    itemQuery.isLoading ||
    (itemQuery.isSuccess && query.isLoading) ||
    !extensionsRegistered
  ) {
    return <LoadingState />;
  }
  if (itemQuery.isError) {
    return (
      <main className="p-8">
        <p role="alert" className="text-sm text-danger">
          {t("appRuntime.accessDenied")}
        </p>
      </main>
    );
  }
  if (query.isError || !query.data) {
    return (
      <main className="p-8">
        <p role="alert" className="text-sm text-danger">
          {t("appRuntime.notFound")}
        </p>
      </main>
    );
  }
  // j04-015 : un pageId inconnu (URL périmée) ne doit pas afficher en silence
  // la première page sous une URL trompeuse — on revient à la racine de l'app.
  // Les paramètres sont gardés : sans ?exportRender=1, le rendu d'export d'un
  // signet à page périmée n'aboutissait jamais (timeout du worker à 120 s).
  if (pageId && !getPages(query.data).some((p) => p.id === pageId)) {
    return (
      <Navigate
        replace
        to={{ pathname: `/apps/${encodeURIComponent(pk)}`, search: searchParams.toString() }}
      />
    );
  }
  // Fix round (finding I1): the export bar/button must show whenever
  // exportEnabled is true, regardless of interactions === "auto" — that flag
  // is an unrelated save-view/cross-filter feature and defaults to
  // absent/"manual", which previously trapped ExportPanel inside a condition
  // that hid it on most apps/dashboards. The interactions-gated "Enregistrer
  // la vue" button keeps its own independent gate.
  if (atlasMode && query.data.printLayout?.atlas) {
    return (
      <Suspense fallback={<LoadingState />}>
        <AtlasPages
          atlas={query.data.printLayout.atlas}
          dataSources={query.data.dataSources}
          {...(exportEntityId ? { entityId: exportEntityId } : {})}
        />
      </Suspense>
    );
  }
  const showActionBar =
    !isExportRender && (exportEnabled || (query.data.interactions === "auto" && canSaveView));
  // Finition SP-B12/D14 (cf. plan SP-C3) : une app/dashboard n'a pas de
  // `layers` de premier niveau comme MapConfig — ses couches vivent dans les
  // widgets "map" de la page actuellement affichée. `pageId` est absent sur
  // la route racine `/apps/:pk` (config mono-page) : dans ce cas
  // `query.data.layout` EST déjà la page unique (invariant documenté dans
  // builder/pages.ts).
  const legendLayout = pageId ? getPageLayout(query.data, pageId) : query.data.layout;
  const legendLayers: MapLayer[] = legendLayersOf(legendLayout.items, mapConfigsById);
  const exportCtx =
    currentAnalyticsContext.timeRange ||
    currentAnalyticsContext.extent ||
    Object.keys(currentAnalyticsContext.crossFilter).length > 0
      ? encodeAnalyticsContext(currentAnalyticsContext)
      : undefined;
  const appRenderer = (
    <AppRenderer
      config={query.data}
      mode="runtime"
      pageId={pageId}
      onNavigate={(nextPageId) =>
        void navigate(`/apps/${encodeURIComponent(pk)}/${encodeURIComponent(nextPageId)}`)
      }
      initialAnalyticsContext={initialAnalyticsContext}
      onAnalyticsContextChange={handleAnalyticsContextChangeAndTrack}
    />
  );
  return (
    <main className="relative flex h-full w-full flex-col">
      {/* REV-284 : repère <main> + h1 pour les lecteurs d'écran (route hors AppLayout). */}
      {isExportRender ? (
        <h1 className="sr-only">{itemQuery.data?.title}</h1>
      ) : (
        <RuntimeHeader
          title={itemQuery.data?.title ?? ""}
          onAsk={
            copilotEnabled
              ? () => {
                  setAskUsed(true);
                  setAskOpen(true);
                }
              : undefined
          }
        />
      )}
      {showActionBar && (
        <div className="flex justify-end gap-2 border-b border-rule p-2">
          {exportEnabled && <ExportPanel itemId={pk} ctx={exportCtx} />}
          {exportEnabled && query.data.printLayout?.atlas && (
            <ExportPanel itemId={pk} atlas label={t("atlas.exportPdf")} />
          )}
          {query.data.interactions === "auto" && canSaveView && (
            <Button size="sm" variant="outline" onClick={() => setSaveDialogOpen(true)}>
              {t("appRuntime.saveView")}
            </Button>
          )}
        </div>
      )}
      <div className="min-h-0 flex-1">
        {/* P07 : rendu de rapport (export, rapports planifiés) d'un document du sous-ensemble
            -> renderer DOM. Un contexte analytique (?ctx=) filtre les sources : AppRenderer. */}
        {isExportRender && !searchParams.get("ctx") ? (
          <LiveDomDocument config={query.data} fallback={appRenderer} grid />
        ) : (
          appRenderer
        )}
      </div>
      {/* Export/print chrome (fix round, finding I4): mirrors MapEditorPage's
          title/cartouche overlay markup so PrintLayout authoring isn't
          silently dropped for app/dashboard exports. showScaleBar/
          showNorthArrow were removed entirely from the schema (REV-128) —
          never rendered, authorable-but-inert either way.
          gs-raw-color-ok: bg-white/90 stays hardcoded here on purpose, same rationale as
          MapEditorPage (SP-B12a grounding): a print artifact meant to look
          like paper, not UI chrome — it must stay light regardless of
          ambiance, so it is deliberately NOT a --gs-* token. */}
      {isExportRender && (
        <PrintOverlays
          layout={query.data.printLayout}
          legend={legendLayers.length > 0 ? <PrintLayerTitles titles={legendLayers} /> : undefined}
        />
      )}
      {copilotEnabled && askUsed && (
        <WidgetErrorBoundary>
          <Suspense fallback={null}>
            <ReaderCopilotDrawer
              open={askOpen}
              onOpenChange={setAskOpen}
              itemId={pk}
              config={query.data}
            />
          </Suspense>
        </WidgetErrorBoundary>
      )}
      <Dialog
        open={saveDialogOpen}
        onOpenChange={setSaveDialogOpen}
        title={t("appRuntime.saveView")}
      >
        <div className="flex flex-col gap-3">
          <label className="flex flex-col gap-1 text-sm">
            {t("appRuntime.viewNameLabel")}
            <Input value={viewTitle} onChange={(e) => setViewTitle(e.target.value)} />
          </label>
          {createBookmark.isError && (
            <p role="alert" className="text-sm text-danger">
              {t("actions.saveFailed")}
            </p>
          )}
          <div className="flex justify-end gap-2">
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={() => setSaveDialogOpen(false)}
            >
              {t("confirmDialog.cancel")}
            </Button>
            <Button
              type="button"
              size="sm"
              disabled={createBookmark.isPending || !viewTitle.trim()}
              onClick={() => void saveView()}
            >
              {t("common.save")}
            </Button>
          </div>
        </div>
      </Dialog>
    </main>
  );
}
