// SPDX-License-Identifier: Apache-2.0
// Panneau de propriétés du widget carte, chargé à la demande par l'éditeur (cf. mapWidget.tsx).
import { useQuery } from "@tanstack/react-query";
import { DataSourceSelect } from "../DataSourceSelect";
import { useItemClient } from "../../api/ItemClientProvider";
import type { LayerSymbology } from "./mapSymbology";
import type { MapTerrainConfig, PopupConfig } from "../../api/types";
import { useCreateMap, useItems } from "../../api/hooks";
import { useAuth } from "../../auth/useAuth";
import { Button } from "../../ui/kit/Button";
import { NativeSelect } from "../../ui/kit/NativeSelect";
import { hasInlineMapSettings, INLINE_MAP_KEYS, inlineMapConfig } from "./mapWidgetConfig";
import { PopupEditor } from "../../map/PopupEditor";
import { MapSymbologyEditor } from "../../map/MapSymbologyEditor";
import { BasemapSelect } from "../../map/BasemapSelect";
import { defaultBasemapStyle } from "../../map/basemaps";
import { useExternalBasemapsEnabled } from "../../map/useBasemaps";
import { TerrainPanel } from "../../map/TerrainPanel";
import { CameraControls } from "../../map/CameraControls";
import { t } from "../../i18n";
import { LayersPanel } from "../../map/LayersPanel";
import type { MapLayer } from "../../api/types";
import "../../i18n/domains/widgets";
import { qk } from "../../api/queryKeys";
import { Input } from "../../ui/kit/Input";
import type { WidgetDefinition } from "../registry";

function MapItemSection({
  props,
  onChange,
  fallbackStyle,
}: {
  props: Record<string, unknown>;
  onChange: (next: Record<string, unknown>) => void;
  fallbackStyle: string;
}) {
  const client = useItemClient();
  const { username } = useAuth();
  const maps = useItems({ type: "map", scope: "all", page: 1, pageSize: 100, sort: "title_asc" });
  const createMap = useCreateMap();
  const mapItemId = typeof props.mapItemId === "string" ? props.mapItemId : "";
  const withoutInline = () =>
    Object.fromEntries(
      Object.entries(props).filter(([k]) => !(INLINE_MAP_KEYS as readonly string[]).includes(k)),
    );

  async function newMap(fromInline: boolean) {
    const item = await createMap.mutateAsync({
      title: t("widgetMap.newMapTitle"),
      owner: username ?? "",
    });
    if (fromInline) await client.saveMapConfig(item.pk, inlineMapConfig(props, fallbackStyle));
    onChange({ ...withoutInline(), mapItemId: item.pk });
  }

  return (
    <div className="flex flex-col gap-2 border-b border-rule pb-2">
      <label className="flex flex-col gap-1">
        {t("widgetMap.mapItemLabel")}
        <NativeSelect
          value={mapItemId}
          onChange={(e) => onChange({ ...withoutInline(), mapItemId: e.target.value || undefined })}
        >
          <option value="">{t("widgetMap.noMapItem")}</option>
          {(maps.data?.items ?? []).map((m) => (
            <option key={m.pk} value={m.pk}>
              {m.title}
            </option>
          ))}
        </NativeSelect>
      </label>
      <div className="flex flex-wrap gap-2">
        {mapItemId ? (
          <a
            href={`/maps/${mapItemId}`}
            target="_blank"
            rel="noopener noreferrer"
            className="text-accent hover:underline"
          >
            {t("widgetMap.editMapItem")}
          </a>
        ) : hasInlineMapSettings(props) ? (
          <Button
            size="sm"
            variant="outline"
            disabled={createMap.isPending}
            onClick={() => void newMap(true)}
          >
            {t("widgetMap.convertInline")}
          </Button>
        ) : (
          <Button
            size="sm"
            variant="outline"
            disabled={createMap.isPending}
            onClick={() => void newMap(false)}
          >
            {t("widgetMap.createMapItem")}
          </Button>
        )}
      </div>
    </div>
  );
}

type PanelProps = Parameters<WidgetDefinition["PropsPanel"]>[0];

export function MapWidgetPanel({ props, onChange, dataSources, theme }: PanelProps) {
  const client = useItemClient();
  const fallbackStyle = defaultBasemapStyle(useExternalBasemapsEnabled());
  const dataSourceId = String(props.dataSourceId ?? "");
  const dataSource = dataSources.find((d) => d.id === dataSourceId);
  const datasetId = dataSource?.datasetId;
  // Résout le schéma de la collection liée — même source d'id que
  // runStatistics juste en dessous (dataSource.layer, patron
  // FormPropsPanel). Sert désormais aux DEUX sélecteurs : les champs
  // `attachment` pour le sélecteur « Pièces jointes » de PopupEditor
  // (revue finale de branche, I6), et tous les autres champs pour
  // `availableFields` de MapSymbologyEditor/PopupEditor (D11, SP-C6) —
  // un `availableFields={[]}` codé en dur empêchait jusqu'ici toute
  // configuration de symbologie/popup par champ depuis ce PropsPanel.
  const collectionId = dataSource?.layer ?? "";
  const schemaQuery = useQuery({
    queryKey: qk.collectionSchema(collectionId),
    queryFn: () => client.getCollectionSchema(collectionId),
    enabled: collectionId !== "",
  });
  const attachmentFields =
    schemaQuery.data?.fields.filter((f) => f.type === "attachment").map((f) => f.name) ?? [];
  const availableFields =
    schemaQuery.data?.fields.filter((f) => f.type !== "attachment").map((f) => f.name) ?? [];
  const center = props.center as [number, number] | undefined;
  const showInline = hasInlineMapSettings(props) && !props.mapItemId;
  return (
    <div className="flex flex-col gap-2 text-sm">
      <DataSourceSelect
        value={dataSourceId}
        dataSources={dataSources.filter((s) => s.type === "features" || s.type === "analysis")}
        onChange={(id) => onChange({ ...props, dataSourceId: id })}
      />
      <MapItemSection props={props} onChange={onChange} fallbackStyle={fallbackStyle} />
      {showInline && (
        <>
          <BasemapSelect
            value={String(props.basemapStyle ?? fallbackStyle)}
            onChange={(style) => onChange({ ...props, basemapStyle: style })}
          />
          <TerrainPanel
            value={(props.terrain as MapTerrainConfig | null) ?? null}
            onChange={(terrain) => onChange({ ...props, terrain })}
          />
          <CameraControls
            pitch={Number(props.cameraPitch ?? 0)}
            bearing={Number(props.cameraBearing ?? 0)}
            onChange={({ pitch, bearing }) =>
              onChange({ ...props, cameraPitch: pitch, cameraBearing: bearing })
            }
          />
          {/* D12 (SP-C6/Tâche 34) : la vue par défaut (centre/zoom) du
          Component runtime était un littéral en dur ([2.4, 46.6], zoom
          5) — aucune app ne pouvait cadrer sa carte par défaut ailleurs
          qu'en France métropolitaine. */}
          <div className="flex gap-2">
            <label className="flex flex-col gap-1 text-xs">
              {t("widgetMap.defaultCenterLngAria")}
              <Input
                type="number"
                value={Number(center?.[0] ?? 2.4)}
                onChange={(e) =>
                  onChange({
                    ...props,
                    center: [Number(e.target.value), center?.[1] ?? 46.6],
                  })
                }
              />
            </label>
            <label className="flex flex-col gap-1 text-xs">
              {t("widgetMap.defaultCenterLatAria")}
              <Input
                type="number"
                value={Number(center?.[1] ?? 46.6)}
                onChange={(e) =>
                  onChange({
                    ...props,
                    center: [center?.[0] ?? 2.4, Number(e.target.value)],
                  })
                }
              />
            </label>
            <label className="flex flex-col gap-1 text-xs">
              {t("widgetMap.defaultZoomAria")}
              <Input
                type="number"
                value={Number(props.zoom ?? 5)}
                onChange={(e) => onChange({ ...props, zoom: Number(e.target.value) })}
              />
            </label>
          </div>
        </>
      )}
      {dataSource?.type === "analysis" ? (
        <p className="text-xs text-ink-2">{t("widgetMap.analysisStyleHint")}</p>
      ) : (
        <MapSymbologyEditor
          value={props.symbology as LayerSymbology | undefined}
          availableFields={availableFields}
          themeColors={theme?.colors}
          runStatistics={(query) =>
            client.queryDataSource({
              id: `map-domain-${datasetId}`,
              type: "statistics",
              service: "core",
              // `datasetId` se résout automatiquement côté queryDataSource
              // (types.ts:438) ; sans lui (source "features" branchée
              // directement sur une collection, cas valide et
              // sélectionnable — DataSourceSelect ne filtre que sur
              // `type === "features"`), c'est `dataSource.layer` qui porte
              // l'id de collection. Le hardcode précédent à "" produisait
              // un POST vers `/collections//aggregate` (I5 de la revue
              // finale SP-25) — la garde `enabled: Boolean(datasetId &&
              // field)` d'avant SP-25 avait été retirée sans repli.
              layer: dataSource?.layer ?? "",
              datasetId,
              query,
            })
          }
          // GAP-52 (4/4) : Jenks fonctionne désormais sur ce host via
          // ItemClient.sampleDataSourceField (résout collectionId depuis
          // dataSource.layer ou datasetId, symétrique de queryStatistics
          // ci-dessus) — `?.()` obligatoire (défaut n°5, brief Task 12) :
          // un ItemClient de test partiel n'implémente pas forcément cette
          // méthode.
          jenksAvailable={true}
          sampleField={(field, limit) =>
            client.sampleDataSourceField?.(
              { layer: dataSource?.layer ?? "", datasetId },
              field,
              limit,
            ) ?? Promise.reject(new Error(t("widgetMap.sampleFieldUnavailable")))
          }
          // `?.()` OBLIGATOIRE, pas cosmétique (défaut n° 5 de la brief
          // Task 12) : ce PropsPanel est rendu inconditionnellement, et
          // `renderPropsPanel` (mapWidget.test.tsx:126) le monte avec
          // `client={{} as unknown as ItemClient}` — un client entièrement
          // vide. Sans `?.`, `client.listMapIcons()` lève SYNCHRONIQUEMENT
          // dans le callback d'effet et fait échouer le rendu de tous les
          // tests passant par `renderPropsPanel` — le `.catch()` de
          // l'effet n'attrape rien, il n'y a pas encore de promesse.
          listCustomIcons={() => client.listMapIcons?.() ?? Promise.resolve([])}
          uploadCustomIcon={(file, title, category) =>
            // UN SEUL appel (D7) : plus de presign → PUT → POST. Le cœur
            // reçoit les octets, choisit la clé S3, assainit, puis écrit.
            client.uploadMapIcon(file, title, category)
          }
          deleteCustomIcon={(id) => client.deleteMapIcon(id)}
          onChange={(symbology) => onChange({ ...props, symbology })}
        />
      )}
      <PopupEditor
        value={props.popup as PopupConfig | undefined}
        availableFields={availableFields}
        attachmentFields={attachmentFields}
        onChange={(popup) => onChange({ ...props, popup })}
      />
      {showInline && (
        <>
          {/* LayersPanel embarque déjà son propre LayerPicker (source de
          recherche + formulaires tiles3d/deck/URL GeoJSON, cf.
          LayersPanel.tsx:421) pour ajouter à la liste qu'on lui passe —
          même patron que MapEditorPage.tsx:161. Un second <LayerPicker />
          autonome à côté produirait deux listes de sources identiques
          (constaté en test : deux boutons "Orthophoto (WMS)" dans la
          même liste). */}
          <div className="flex flex-col gap-2 border-t border-rule pt-2">
            <h3 className="text-xs font-semibold uppercase text-ink-2">
              {t("widgetMap.additionalLayersHeading")}
            </h3>
            <LayersPanel
              layers={(props.layers as MapLayer[] | undefined) ?? []}
              onChange={(layers) => onChange({ ...props, layers })}
              timeFilterable
            />
          </div>
        </>
      )}
    </div>
  );
}
