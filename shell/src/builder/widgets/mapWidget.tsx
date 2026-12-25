// SPDX-License-Identifier: Apache-2.0
import { Fragment, lazy, Suspense, useEffect, useMemo, useRef, useState } from "react";
import { registerWidget } from "../registry";
import { useBusAction } from "../ActionBusContext";
import { useAnalyticsContext, useSetCrossFilter, useSetExtent } from "../AnalyticsContext";
import { withTimeRange } from "../../lib/analyticsPatch";
import { useItemClient } from "../../api/ItemClientProvider";
import {
  buildLegend,
  paintExtrasOf,
  detectGeometryKind,
  renderAsFor,
  symbologyToPaintInputs,
} from "./mapSymbology";
import type { LayerSymbology } from "./mapSymbology";
import { MapSymbologyLegend } from "../../map/MapSymbologyLegend";
import { resultFromPayload, resultLegend } from "./resultSymbology";
import type { MapConfig, PopupConfig } from "../../api/types";
import { useMapConfig } from "../../api/hooks";
import { composeWidgetMapConfig, inlineMapConfig, textKeyedData } from "./mapWidgetConfig";
import type { MapViewHandle } from "../../map/MapView";
import { ExplorerMenu } from "./ExplorerMenu";
import { defaultBasemapStyle } from "../../map/basemaps";
import { useExternalBasemapsEnabled } from "../../map/useBasemaps";
import { bboxFromFeatureCollection } from "../../lib/geometryBbox";
import { t } from "../../i18n";
import { DataError } from "./DataError";
import type { MapLayer } from "../../api/types";
import { trackExportTask } from "../../shell/exportReady";
import { capSelection } from "../../map/mapSelection";
import { SampleBadge } from "./SampleBadge";
import { useMapDataVersion } from "./useMapDataVersion";
import "../../i18n/domains/widgets";
import { LoadingState } from "../../ui/kit/LoadingState";

const MapWidgetPanel = lazy(() =>
  import("./mapWidgetPanel").then((m) => ({ default: m.MapWidgetPanel })),
);
const MapView = lazy(() => import("../../map/MapView").then((m) => ({ default: m.MapView })));

function centerFromPayload(p: unknown): [number, number] | null {
  const rec = p as
    { center?: [number, number]; geometry?: { type?: string; coordinates?: number[] } } | undefined;
  if (rec?.center) return rec.center;
  const g = rec?.geometry;
  if (g?.type === "Point" && Array.isArray(g.coordinates))
    return [g.coordinates[0], g.coordinates[1]];
  return null;
}

function geometryFromPayload(p: unknown): unknown | null {
  return (p as { geometry?: unknown } | undefined)?.geometry ?? null;
}

function coarsePointer(): boolean {
  return typeof window.matchMedia === "function" && window.matchMedia("(pointer: coarse)").matches;
}

export function registerMapWidget(): void {
  registerWidget({
    type: "map",
    label: t("widgetMap.paletteLabel"),
    defaultProps: { dataSourceId: "", layers: [] },
    defaultSize: { w: 6, h: 6 },
    configSchema: [
      {
        name: "dataSourceId",
        type: "dataSource",
        label: t("widgetMap.dataSourceConfig"),
        default: "",
      },
    ],
    events: ["extentChanged", "itemSelected", "selectionChanged"],
    actions: ["flyTo", "highlight", "setBasemap", "showResult", "clearResult"],
    // Panneau d'édition (symbologie, popups, couches) hors du chunk du runtime : ~200 Ko.
    PropsPanel: (p) => (
      <Suspense fallback={<LoadingState />}>
        <MapWidgetPanel {...p} />
      </Suspense>
    ),
    Component: ({ props, ctx }) => {
      const handle = useRef<MapViewHandle>(null);
      const fallbackStyle = defaultBasemapStyle(useExternalBasemapsEnabled());
      const client = useItemClient();
      // I1 (revue finale) : keyed sur l'id de source de données du widget,
      // pas sur l'URL brute — SP-A4 (auto-cadrage) et SP-A29 (contexte
      // d'emprise, `reactsToExtent`) bouclaient sinon : `onViewChange` →
      // `setExtent` → un dataset `reactsToExtent` change d'URL (bbox injecté)
      // → `lastFittedUrl` ne correspond plus → nouveau `fitBounds` → nouveau
      // `moveend` → boucle. L'identité du dataset lié à ce widget ne change
      // pas quand seule l'URL de fetch varie pour cette raison.
      const lastFittedDataSourceId = useRef<string | null>(null);
      // C1 (revue finale) : cf. commentaire jumeau sur MapEditorPage.tsx —
      // `onReady` (MapView.tsx) est le seul signal fiable que `handle.current`
      // est non-null, y compris pendant que le chunk lazy de MapView charge.
      const [mapReady, setMapReady] = useState(false);
      // AUD-001 : un export attend le `idle` de chaque carte d'app.
      useEffect(() => {
        if (mapReady) return;
        return trackExportTask();
      }, [mapReady]);
      const setExtent = useSetExtent();
      const analyticsCtx = useAnalyticsContext();
      const setCrossFilter = useSetCrossFilter();
      useBusAction(ctx.bus, ctx.widgetId, "flyTo", (payload) => {
        const center = centerFromPayload(payload);
        if (center) handle.current?.flyTo({ center, zoom: 12 });
      });
      // ARC-26 : fond choisi par une galerie de fonds (action `setBasemap`) ;
      // MapView ne lit le style qu'au montage, d'où le `key` plus bas.
      const [basemapOverride, setBasemapOverride] = useState<string | null>(null);
      useBusAction(ctx.bus, ctx.widgetId, "setBasemap", (payload) => {
        const style = (payload as { style?: unknown } | undefined)?.style;
        if (typeof style === "string" && style) {
          setMapReady(false);
          setBasemapOverride(style);
        }
      });
      useBusAction(ctx.bus, ctx.widgetId, "highlight", (payload) => {
        handle.current?.highlight(geometryFromPayload(payload));
      });
      const [selectedIds, setSelectedIds] = useState<string[]>([]);
      // Résultat temporaire (analyse, itinéraire), jamais écrit dans la config.
      const [shownResult, setShownResult] = useState<ReturnType<typeof resultFromPayload>>(null);
      useBusAction(ctx.bus, ctx.widgetId, "showResult", (payload) =>
        setShownResult(resultFromPayload(payload)),
      );
      useBusAction(ctx.bus, ctx.widgetId, "clearResult", () => setShownResult(null));
      const url = ctx.data?.url;
      // Source « Analyse » : couche locale, avec un id neuf à chaque résultat (cf. mapRelevantLayer).
      const analysis = ctx.data?.analysis;
      const analysisResult = useMemo(
        () => (analysis ? resultFromPayload(analysis) : null),
        [analysis],
      );
      const records = ctx.data?.records;
      const keyedData = useMemo(
        () => textKeyedData(records, ctx.data?.pkColumn),
        [records, ctx.data?.pkColumn],
      );
      const dataSourceId = String(props.dataSourceId ?? "");
      // D13 : carte référencée (hooks avant tout retour anticipé).
      const mapItemId =
        typeof props.mapItemId === "string" && props.mapItemId ? props.mapItemId : null;
      const dataVersion = useMapDataVersion(dataSourceId, ctx.data?.resolvedSource);
      const mapItem = useMapConfig(mapItemId ?? "", { enabled: mapItemId !== null });
      // Revue finale Vague C (point 6) : le cadrage automatique (D18, Vague
      // A) écrasait systématiquement le centre/zoom par défaut choisi par
      // l'auteur (D12, Task 34, ci-dessus dans PropsPanel) dès qu'un jeu de
      // données avec géométrie était lié — le cas normal. Un centre/zoom
      // n'est présent dans `props` QUE si l'auteur a explicitement modifié
      // au moins un des deux champs (les valeurs par défaut affichées dans
      // les <Input> ci-dessus, [2.4, 46.6] et 5, ne sont écrites dans props
      // qu'au premier changement) — absent = jamais réglé, présent = intention
      // explicite de piloter la vue manuellement, qui doit primer sur
      // l'auto-cadrage.
      const authorSetView =
        mapItemId !== null || props.center !== undefined || props.zoom !== undefined;
      useEffect(() => {
        if (authorSetView) return;
        if (!mapReady) return;
        if ((!url && !analysis) || !records || records.length === 0) return;
        if (lastFittedDataSourceId.current === dataSourceId) return;
        const features: GeoJSON.Feature[] = records
          .filter((r) => r.geometry)
          .map((r) => ({
            type: "Feature",
            properties: {},
            geometry: r.geometry as GeoJSON.Geometry,
          }));
        const bbox = bboxFromFeatureCollection(features);
        if (!bbox) return;
        const view = handle.current;
        if (!view) return;
        lastFittedDataSourceId.current = dataSourceId;
        view.fitBounds(bbox);
      }, [url, analysis, records, mapReady, dataSourceId, authorSetView]);

      if (ctx.data?.error)
        return <DataError status={ctx.data.errorStatus} needsLogin={ctx.data.needsLogin} />;

      const symbology = props.symbology as LayerSymbology | undefined;
      const geometryKind = detectGeometryKind(ctx.data?.records?.[0]?.geometry);
      // Le widget ne compile PLUS la peinture : il transmet la symbologie et
      // les couleurs de thème, et MapView compile — c'est le seul chemin qui
      // fait bénéficier les apps/dashboards du contour, des icônes, des
      // étiquettes et de l'opacité (SP-27). `renderAs` reste ici : c'est un
      // champ de la couche `feature`, et MapView en dérive sa géométrie.
      const renderAs = renderAsFor(geometryKind);
      const { encodings, colorDomain, sizeDomain, palette, stroke } = symbologyToPaintInputs(
        symbology,
        ctx.theme?.colors,
      );
      const legend = buildLegend(
        encodings,
        colorDomain,
        sizeDomain,
        geometryKind,
        palette,
        paintExtrasOf(symbology, stroke),
      );

      const overlay: MapLayer | null = analysisResult
        ? { ...analysisResult.layer, popup: props.popup as PopupConfig | undefined }
        : url
          ? ({
              id: `ds-${String(props.dataSourceId)}`,
              title: t("widgetMap.layerTitle"),
              visible: true,
              kind: "feature" as const,
              url,
              ...(keyedData ? { data: keyedData } : {}),
              renderAs,
              ...(symbology ? { symbology } : {}),
              popup: props.popup as PopupConfig | undefined,
              collectionId: ctx.data?.collectionId,
              pkColumn: ctx.data?.pkColumn,
            } as MapLayer)
          : null;
      const results = [shownResult, analysisResult].filter((r) => r !== null);
      const { collectionId, pkColumn } = ctx.data ?? {};
      // Sans destinataire, ni bouton ni geste de sélection : la carte reste celle d'avant. Câblage
      // posé dans un effet de l'app, donc connu au rendu qui suit `mapReady`.
      const selectable = ctx.bus?.isWired(ctx.widgetId ?? "", "selectionChanged");
      const selection =
        overlay && collectionId && pkColumn && ctx.mode !== "edit" && selectable
          ? {
              layerId: overlay.id,
              pkColumn,
              ids: selectedIds,
              onChange: (next: string[]) => {
                const { ids, truncated } = capSelection(next);
                setSelectedIds(ids);
                ctx.bus?.emit(ctx.widgetId ?? "", "selectionChanged", {
                  collectionId,
                  pkColumn,
                  ids,
                  count: ids.length,
                  truncated,
                });
              },
            }
          : undefined;
      if (mapItemId && mapItem.isError) {
        return (
          <p role="alert" className="text-xs text-danger">
            {t("widgetMap.mapItemError")}
          </p>
        );
      }
      const base = mapItemId ? mapItem.data : inlineMapConfig(props, fallbackStyle);
      if (!base) {
        return <div className="text-xs text-ink-2">{t("widgetMap.loadingFallback")}</div>;
      }
      // Héritage inline : la superposition reste sous les couches additionnelles.
      const composed = mapItemId
        ? composeWidgetMapConfig(base, overlay)
        : { ...base, layers: [...(overlay ? [overlay] : []), ...base.layers] };
      const config: MapConfig = {
        ...composed,
        basemap: { style: basemapOverride ?? composed.basemap.style },
        layers: composed.layers.map((l) =>
          l.kind === "feature" && l.timeField
            ? { ...l, url: withTimeRange(l.url, l.timeField, analyticsCtx.timeRange) }
            : l,
        ),
      };
      return (
        <div className="relative h-full">
          <ExplorerMenu
            datasetId={ctx.data?.datasetId}
            dataSourceId={String(props.dataSourceId ?? "")}
            resolvedSource={ctx.data?.resolvedSource}
            hasGeometry={ctx.data?.hasGeometry}
          />
          <Suspense
            fallback={<div className="text-xs text-ink-2">{t("widgetMap.loadingFallback")}</div>}
          >
            <MapView
              key={basemapOverride ?? "props"}
              ref={handle}
              config={config}
              timeRange={analyticsCtx.timeRange}
              dataVersion={dataVersion}
              popupContext={{
                vars: ctx.variables ?? {},
                user: ctx.user ?? { name: "" },
                ctx: analyticsCtx,
              }}
              themeColors={ctx.theme?.colors}
              selection={selection}
              resultLayer={shownResult?.layer}
              interactiveTools={ctx.mode !== "edit"}
              // F07 : sur écran tactile, la carte d'un tableau de bord ne capture plus le défilement.
              cooperativeGestures={ctx.mode !== "edit" && coarsePointer()}
              getAuthToken={client.getAuthToken}
              getCoreUrl={client.getCoreUrl}
              getShareLinkToken={client.getShareLinkToken}
              loadCustomIcon={(iconId) => client.fetchMapIconBlob(iconId)}
              onReady={() => setMapReady(true)}
              onViewChange={(v) => {
                ctx.bus?.emit(ctx.widgetId ?? "", "extentChanged", v);
                setExtent(v.bbox);
              }}
              onFeatureClick={(record, { additive }) => {
                if (additive) return; // compose la sélection, sans changer l'entité courante
                ctx.bus?.emit(ctx.widgetId ?? "", "itemSelected", record);
                const datasetId = ctx.data?.datasetId;
                if (datasetId && pkColumn)
                  setCrossFilter(
                    datasetId,
                    pkColumn,
                    String(record.id),
                    String(props.dataSourceId ?? ""),
                    record.geometry,
                  );
              }}
            />
          </Suspense>
          {results.length > 0 ? (
            <div className="absolute bottom-2 right-2 z-10 flex flex-col items-end gap-2">
              {results.map((r) => (
                <Fragment key={r.layer.id}>
                  <MapSymbologyLegend {...resultLegend(r)} variant="static" />
                  {r.notice && (
                    <p className="rounded-md bg-surface/90 p-2 text-xs text-ink shadow">
                      {r.notice}
                    </p>
                  )}
                </Fragment>
              ))}
              {legend && !analysisResult && <MapSymbologyLegend legend={legend} variant="static" />}
            </div>
          ) : (
            legend && <MapSymbologyLegend legend={legend} />
          )}
          {ctx.data && url && (
            <div className="pointer-events-none absolute bottom-2 left-2 z-10 rounded bg-surface/90 px-1">
              <SampleBadge data={ctx.data} />
            </div>
          )}
        </div>
      );
    },
  });
}
