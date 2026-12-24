// SPDX-License-Identifier: Apache-2.0
import { lazy, Suspense, useEffect, useRef, useState } from "react";
import { useInstanceInfo, useItem, useMapConfig, useSaveMap } from "../api/hooks";
import { useItemClient } from "../api/ItemClientProvider";
import type { MapConfig, MapLayer, MapTerrainConfig, PrintLayoutConfig } from "../api/types";
import { hasPermission } from "../auth/permissions";
import { LayerSymbologyLegends } from "../map/LayerSymbologyLegends";
import { PrintLayerTitles, PrintOverlays } from "../builder/print/PrintOverlays";
import type { MapViewHandle } from "../map/MapView";
// Lazy, comme mapWidget.tsx/ExplorerDrawer.tsx : un import statique ici
// neutralisait leur propre lazy() de MapView (Rollup ne peut isoler un
// module dans son propre chunk tant qu'un site l'importe statiquement),
// visible au build via le warning INEFFECTIVE_DYNAMIC_IMPORT (GAP-68).
const MapView = lazy(() => import("../map/MapView").then((m) => ({ default: m.MapView })));
// REV-102 : lazy, hors charge initiale (marge de bundle).
const AddressSearch = lazy(() =>
  import("../map/AddressSearch").then((m) => ({ default: m.AddressSearch })),
);
import { LayersPanel } from "../map/LayersPanel";
import { MapTimePlayer } from "../map/MapTimePlayer";
import { MapGpkgExportButton } from "../map/MapGpkgExportButton";
import { withDatetime } from "../lib/analyticsPatch";
import { BasemapSelect } from "../map/BasemapSelect";
import { TerrainPanel } from "../map/TerrainPanel";
import { CameraControls } from "../map/CameraControls";
import { PrintLayoutPanel } from "../builder/print/PrintLayoutPanel";
import { ExportPanel } from "../builder/print/ExportPanel";
import { ConfigHistoryPanel } from "../builder/ConfigHistoryPanel";
import { isConflictError } from "../api/ApiError";
import { SaveConflictNotice } from "../builder/SaveConflictNotice";
import { Button } from "../ui/kit/Button";
import { TriptychLayout } from "../shell/chrome/TriptychLayout";
import { useIsExportRender } from "../shell/useIsExportRender";
import { markExportReady } from "../shell/exportReady";
import { useDirtyGuard } from "../lib/useDirtyGuard";
import { useUndoableDraft } from "../builder/useUndoableDraft";
import { useUrlSyncedState } from "../lib/useUrlSyncedState";
import { MapCopilotPanel } from "../map/copilot/MapCopilotPanel";
import { DeriveDashboardButton } from "../shell/DeriveDashboardButton";
import { t } from "../i18n";
import { LoadingState } from "../ui/kit/LoadingState";
import { QueryErrorState } from "../ui/kit/QueryErrorState";
import "../i18n/domains/map";
import "../i18n/domains/misc";

const MAP_TABS = ["layers", "map", "settings"];

// F03 : la caméra n'est pas dans l'historique (réécrite à chaque déplacement,
// la restaurer ne bougerait pas la carte) — undo/redo gardent la vue courante.
const keepCurrentView = (restored: MapConfig, current: MapConfig): MapConfig => ({
  ...restored,
  view: current.view,
});
type MapCamera = MapConfig["view"];

export function MapEditorPage({ pk }: { pk: string }) {
  const client = useItemClient();
  const query = useMapConfig(pk);
  const save = useSaveMap(pk);
  const itemQuery = useItem(pk);
  // SP-42/F-shell-pages-04 : cf. commentaire jumeau sur DatasetEditPage.tsx —
  // même doctrine, même résidu documenté (permissions.write incomplet vs
  // garde de privilège de domaine).
  //
  // SP-42, revue finale (point 2, Critical) : `itemQuery.data` est
  // `undefined` pendant tout le chargement ET en cas d'erreur — hasPermission
  // renvoie alors `false`, verrouillant Enregistrer pour la mauvaise raison
  // (pas "lecture seule", "pas encore chargé"). Le garde de rendu ci-dessous
  // inclut désormais itemQuery.isLoading/isError (même patron que
  // DatasetEditPage.tsx:52-58) : `readOnly` n'est calculé qu'une fois l'item
  // effectivement résolu.
  const readOnly = !hasPermission(itemQuery.data, "write");
  // F03 : brouillon à historique borné (UNDO_STACK_MAX_DEPTH), même hook que le builder.
  const { draft, setDraft, seedDraft, resetDraft, undo, redo, canUndo, canRedo } =
    useUndoableDraft<MapConfig>({ carry: keepCurrentView });
  // SP-B6c : dérivé localement, pas comparé au serveur (design retenu au
  // brief) — mis à `true` par `updateDraft` (wrapper unique autour de
  // `setDraft`, utilisé sur tous les points de mutation du brouillon
  // ci-dessous), remis à `false` dans l'`onSuccess` de la sauvegarde. La
  // synchronisation initiale depuis `query.data` (effet ci-dessous) passe
  // volontairement par le `setDraft` brut : ce n'est pas une modification de
  // l'utilisateur, et le même effet se redéclenche après une sauvegarde
  // réussie (invalidation de la query), ce qui re-marquerait le brouillon
  // sale immédiatement après l'avoir marqué propre si on passait par
  // `updateDraft` ici.
  const [hasUnsavedChanges, setHasUnsavedChanges] = useState(false);
  // REV-207 : onglet actif du triptyque restauré depuis l'URL. Valeur inconnue
  // → onglet « map » par défaut.
  const [tabParam, setTabParam] = useUrlSyncedState<string>("tab", null);
  const activeTab = tabParam !== null && MAP_TABS.includes(tabParam) ? tabParam : "map";
  const updateDraft = (
    next: MapConfig | null | ((prev: MapConfig | null) => MapConfig | null),
    opts?: { record?: boolean },
  ) => {
    setHasUnsavedChanges(true);
    setDraft(next, opts);
  };
  const updateView = (fn: (view: MapCamera) => MapCamera) => {
    setHasUnsavedChanges(true);
    setDraft((d) => (d ? { ...d, view: fn(d.view) } : d), { record: false });
  };
  // F03 : undo/redo modifient le brouillon (le marquer non enregistré) —
  // seulement s'il y a quelque chose à défaire, sinon Ctrl+Z à vide armerait
  // la garde de navigation.
  const markDirty = () => setHasUnsavedChanges(true);
  const undoEdit = () => {
    if (!canUndo) return;
    markDirty();
    undo();
  };
  const redoEdit = () => {
    if (!canRedo) return;
    markDirty();
    redo();
  };
  const { ConfirmLeaveDialog } = useDirtyGuard(hasUnsavedChanges);
  const baseVersionRef = useRef<number | undefined>(undefined);
  const versionSeededRef = useRef(false);
  const mapViewRef = useRef<MapViewHandle>(null);
  const hasAutoFitted = useRef(false);
  // C1 (revue finale) : `onReady` (MapView.tsx:1017-1033/1063) ne se
  // déclenche qu'une fois la carte réellement prête (idle) — c'est le seul
  // signal fiable que `mapViewRef.current` est non-null, y compris quand le
  // chunk lazy de MapView n'a pas encore fini de charger. Sans lui, l'effet
  // d'auto-cadrage ci-dessous pouvait poser `hasAutoFitted.current = true`
  // avant même que `fitBounds` ait pu s'exécuter (no-op via `?.`), et ne se
  // redéclenchait jamais une fois le chunk chargé.
  const [mapReady, setMapReady] = useState(false);
  // ARC-09b : fenêtre courante du lecteur temps (jamais persistée telle quelle).
  const [timeRange, setTimeRange] = useState<{ from: string; to: string } | null>(null);
  const isExportRender = useIsExportRender();
  const instanceQuery = useInstanceInfo();
  const exportEnabled = instanceQuery.data?.exportEnabled === true;

  useEffect(() => {
    // Seed unique (REV-271) : un refetch (retour d'onglet) ne doit ni écraser
    // le brouillon ni rebaser la version — sinon le 412 ne se déclenche jamais.
    if (query.data && !versionSeededRef.current) {
      versionSeededRef.current = true;
      seedDraft(query.data);
      baseVersionRef.current = query.data.baseVersion;
    }
  }, [query.data, seedDraft]);

  // F03 : Ctrl/Cmd+Z annule, +Maj rétablit — jamais depuis un champ de saisie
  // (l'annulation native du texte y reste), même garde que le builder.
  useEffect(() => {
    function onKeyDown(e: KeyboardEvent) {
      if (!(e.metaKey || e.ctrlKey) || e.key.toLowerCase() !== "z") return;
      const target = document.activeElement;
      if (
        target instanceof HTMLInputElement ||
        target instanceof HTMLTextAreaElement ||
        (target instanceof HTMLElement && target.isContentEditable)
      )
        return;
      e.preventDefault();
      if (e.shiftKey) redoEdit();
      else undoEdit();
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
    // undoEdit/redoEdit ne capturent que undo/redo/canUndo/canRedo et un setter d'état.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [undo, redo, canUndo, canRedo]);

  // D18 : n'auto-cadrer que si la vue est encore la valeur par défaut
  // littérale posée à la création (layers.ts:43) — jamais écraser un
  // cadrage que l'utilisateur a explicitement enregistré. Le bouton manuel
  // "Ajuster à l'emprise des données" (ci-dessous) reste la voie pour
  // re-déclencher l'ajustement dans les autres cas.
  useEffect(() => {
    if (hasAutoFitted.current) return;
    if (!mapReady) return;
    if (!draft) return;
    const isDefaultView =
      draft.view.center[0] === 2.4 && draft.view.center[1] === 46.6 && draft.view.zoom === 5;
    if (!isDefaultView) return;
    const bbox = itemQuery.data?.bbox;
    if (!bbox) return;
    const view = mapViewRef.current;
    if (!view) return;
    hasAutoFitted.current = true;
    view.fitBounds(bbox);
  }, [draft, itemQuery.data?.bbox, mapReady]);

  // `draft` lags one render behind a successful load (it is synced in the
  // effect above), so keep showing the loader during that gap instead of
  // flashing the error.
  if (query.isLoading || itemQuery.isLoading || (!draft && !query.isError)) return <LoadingState />;
  if (query.isError || itemQuery.isError || !draft || !itemQuery.data)
    return (
      <QueryErrorState queries={[query, itemQuery]} notFoundMessage={t("mapEditor.notFound")} />
    );

  const setLayers = (layers: MapLayer[]) => updateDraft({ ...draft, layers });
  // ARC-09b : les couches `feature` à `timeField` interrogent le cœur avec le
  // filtre `datetime` (ARC-02) ; les `vector` sont filtrées par MapView.
  const viewConfig: MapConfig = {
    ...draft,
    layers: draft.layers.map((l) =>
      l.kind === "feature" && l.timeField
        ? { ...l, url: withDatetime(l.url, l.timeField, timeRange) }
        : l,
    ),
  };
  const hasTimeLayer = draft.layers.some((l) => "timeField" in l && l.timeField);
  const setStyle = (style: string) => updateDraft({ ...draft, basemap: { style } });
  const setView = (view: {
    center: [number, number];
    zoom: number;
    pitch: number;
    bearing: number;
  }) => updateView(() => view);
  function setPrintLayout(printLayout: PrintLayoutConfig | null) {
    updateDraft((d) => (d ? { ...d, printLayout } : d));
  }
  function setTerrain(terrain: MapTerrainConfig | null) {
    updateDraft((d) => (d ? { ...d, terrain } : d));
  }
  const currentDraft = draft;
  function goToAddress(center: [number, number]) {
    updateView((v) => ({ ...v, center, zoom: 16 }));
    mapViewRef.current?.flyTo({ center, zoom: 16 });
  }

  function setCamera(next: { pitch: number; bearing: number }) {
    updateView((v) => ({ ...v, ...next }));
    mapViewRef.current?.flyTo(
      { center: currentDraft.view.center, zoom: currentDraft.view.zoom, ...next },
      true,
    );
  }

  // Export/print chrome (SP-17a Task 10): the Playwright worker (Task 6)
  // navigates here with ?exportRender=1 to capture a clean shot of the map
  // plus the PrintLayoutConfig overlays — no builder aside, no editor UI, no
  // triptyque chrome. Ready signal = MapLibre "idle" (map.once), relayed via
  // MapView's onReady. showScaleBar/showNorthArrow were removed entirely
  // from the schema (REV-128) — never rendered, authorable-but-inert.
  // gs-raw-color-ok: bg-white/90 stays hardcoded here on purpose (a print artifact meant to
  // look like paper, not UI chrome — spec §2.2, the map itself also always
  // stays light regardless of ambiance).
  if (isExportRender) {
    return (
      <div className="relative h-full w-full">
        <Suspense fallback={<div className="text-xs text-ink-3">Carte…</div>}>
          <MapView
            config={draft}
            onReady={() => {
              markExportReady();
              setMapReady(true);
            }}
            hideLegend
            showScaleBar={draft.printLayout?.scaleBar}
            getAuthToken={client.getAuthToken}
            getCoreUrl={client.getCoreUrl}
            loadCustomIcon={(iconId) => client.fetchMapIconBlob(iconId)}
          />
        </Suspense>
        <PrintOverlays
          layout={draft.printLayout}
          legend={
            <>
              <PrintLayerTitles titles={draft.layers.filter((l) => l.visible)} />
              <LayerSymbologyLegends layers={draft.layers} />
            </>
          }
        />
      </div>
    );
  }

  const isConflict = isConflictError(save.error);
  async function reloadLatest() {
    const latest = await client.getMapConfig(pk);
    resetDraft(latest);
    baseVersionRef.current = latest.baseVersion;
    setHasUnsavedChanges(false);
    save.reset();
  }

  return (
    <div className="-m-6 flex flex-1 flex-col overflow-hidden">
      <h1 className="sr-only">{t("docTitle.map")}</h1>
      <TriptychLayout
        activeTabId={activeTab}
        onActiveTabChange={setTabParam}
        browse={{
          id: "layers",
          label: t("mapEditor.layersLabel"),
          content: (
            <div className="p-3">
              <LayersPanel layers={draft.layers} onChange={setLayers} timeFilterable />
            </div>
          ),
        }}
        work={{
          id: "map",
          label: t("mapEditor.mapLabel"),
          content: (
            <div className="relative h-full w-full">
              {(hasTimeLayer || draft.timePlayer) && (
                <div className="absolute left-2 top-2 z-10 rounded bg-surface p-2 shadow">
                  <MapTimePlayer
                    value={draft.timePlayer ?? null}
                    onChange={(timePlayer) => updateDraft((d) => (d ? { ...d, timePlayer } : d))}
                    onRange={setTimeRange}
                  />
                </div>
              )}
              <Suspense fallback={<div className="text-xs text-ink-3">Carte…</div>}>
                <MapView
                  ref={mapViewRef}
                  // AUD-049 : MapView ne construit son style qu'au montage ; un autre fond
                  // remonte la carte (la vue vient de `draft.view`, mise à jour au moveend).
                  key={viewConfig.basemap.style}
                  config={viewConfig}
                  timeRange={timeRange}
                  onViewChange={setView}
                  onReady={() => setMapReady(true)}
                  interactiveTools
                  getAuthToken={client.getAuthToken}
                  getCoreUrl={client.getCoreUrl}
                  loadCustomIcon={(iconId) => client.fetchMapIconBlob(iconId)}
                />
              </Suspense>
              {/* Correctif revue Tâche 35 : `MapView` affiche déjà, dans ce même
                  conteneur `relative`, `MapLegend` ancrée `bottom-2 left-2`
                  (noms de couches, actif ici car `hideLegend` n'est passé que
                  sur le chemin export). Ce bloc doit donc occuper un coin
                  distinct — bas-droite, cohérent avec l'unique instance de
                  `MapSymbologyLegend` déjà auto-positionnée à cet endroit
                  dans `mapWidget.tsx` — plutôt que reprendre bas-gauche, qui
                  superposait exactement les deux légendes. `variant="static"`
                  sur chaque enfant retire son propre `absolute` (qui, sorti
                  du flux, ignorait de toute façon le `flex-col`/`gap` de ce
                  conteneur et aurait empilé plusieurs couches au même point)
                  pour laisser ce conteneur gérer position et empilement. */}
              <div
                data-testid="map-symbology-legend-panel"
                className="pointer-events-none absolute bottom-2 right-2 z-10 flex flex-col gap-2"
              >
                <LayerSymbologyLegends layers={draft.layers} />
              </div>
            </div>
          ),
        }}
        inspect={{
          id: "settings",
          label: t("mapEditor.inspectLabel"),
          content: (
            <div className="flex flex-col gap-4 p-3">
              <BasemapSelect value={draft.basemap.style} onChange={setStyle} />
              <TerrainPanel value={draft.terrain ?? null} onChange={setTerrain} />
              <Suspense fallback={null}>
                <AddressSearch onSelect={goToAddress} />
              </Suspense>
              <CameraControls
                pitch={draft.view.pitch ?? 0}
                bearing={draft.view.bearing ?? 0}
                onChange={setCamera}
              />
              {!readOnly && (
                <MapCopilotPanel
                  config={draft}
                  onChange={(next, opts) =>
                    updateDraft(typeof next === "function" ? (d) => (d ? next(d) : d) : next, opts)
                  }
                />
              )}
              <Button
                variant="outline"
                size="sm"
                className="w-fit"
                disabled={!itemQuery.data?.bbox}
                onClick={() => {
                  const bbox = itemQuery.data?.bbox;
                  if (bbox) mapViewRef.current?.fitBounds(bbox);
                }}
              >
                {t("mapEditor.fitToDataButton")}
              </Button>
              <DeriveDashboardButton mapPk={pk} />
              <MapGpkgExportButton itemId={pk} dirty={hasUnsavedChanges} />
              <PrintLayoutPanel value={draft.printLayout ?? null} onChange={setPrintLayout} />
              <ConfigHistoryPanel
                pk={pk}
                currentVersion={null}
                onRestored={async () => {
                  const restored = await client.getMapConfig(pk);
                  // Écriture serveur : la pile locale ne peut pas la défaire (cf. resetDraft).
                  resetDraft(restored);
                  setHasUnsavedChanges(true);
                  baseVersionRef.current = restored.baseVersion;
                }}
              />
              {exportEnabled && <ExportPanel itemId={pk} />}
              <div className="flex gap-1">
                <Button size="sm" variant="outline" disabled={!canUndo} onClick={undoEdit}>
                  {t("mapEditor.undo")}
                </Button>
                <Button size="sm" variant="outline" disabled={!canRedo} onClick={redoEdit}>
                  {t("mapEditor.redo")}
                </Button>
              </div>
              <Button
                size="sm"
                className="w-fit"
                disabled={save.isPending || readOnly}
                onClick={() =>
                  save.mutate(
                    { ...draft, baseVersion: baseVersionRef.current },
                    {
                      onSuccess: (version) => {
                        baseVersionRef.current = version;
                        setHasUnsavedChanges(false);
                      },
                    },
                  )
                }
              >
                {t("common.save")}
              </Button>
              {readOnly && <p className="text-xs text-ink-2">{t("locked.needWrite")}</p>}
              {save.isError && !isConflict && (
                <p role="alert" className="text-sm text-danger">
                  {t("actions.saveFailed")}
                </p>
              )}
              {isConflict && <SaveConflictNotice onReload={() => void reloadLatest()} />}
            </div>
          ),
        }}
      />
      <ConfirmLeaveDialog />
    </div>
  );
}
