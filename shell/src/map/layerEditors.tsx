// SPDX-License-Identifier: Apache-2.0
import { lazy, Suspense, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { useItemClient } from "../api/ItemClientProvider";
import type { ClusterConfig, MapLayer } from "../api/types";
import {
  fetchFeatureCollection,
  listFields,
  makeSampleFieldFn,
  makeStatQueryFn,
} from "./geojsonIntrospect";
import { MapSymbologyEditor } from "./MapSymbologyEditor";
import { PopupEditor } from "./PopupEditor";
import { usePanelTrigger } from "../ui/kit/usePanelTrigger";
import { t } from "../i18n";
import "../i18n/domains/map";
import { NativeSelect } from "../ui/kit/NativeSelect";
import { qk } from "../api/queryKeys";
import { Input } from "../ui/kit/Input";
import { Checkbox } from "../ui/kit/Checkbox";
import { Textarea } from "../ui/kit/Textarea";

// UX-24 : chargé à l'ouverture du panneau avancé seulement (marge de bundle initiale).
const LayerSldImport = lazy(() => import("./LayerSldImport"));

// Une couche "feature" n'a pas de collection interrogeable : son schéma vient
// du GeoJSON qu'elle pointe elle-même. Une seule requête partagée par les
// deux éditeurs ci-dessous (react-query dédoublonne par clé — un seul fetch
// réseau même si popup et symbologie sont montés en même temps, ce qui est
// le cas ici).
function useFeatureLayerGeoJson(layer: Extract<MapLayer, { kind: "vector" | "feature" }>) {
  const client = useItemClient();
  const url = layer.kind === "feature" ? layer.url : undefined;
  return useQuery({
    queryKey: qk.featureGeojson(url),
    queryFn: () => fetchFeatureCollection(client, url!),
    enabled: Boolean(url),
  });
}

// Charge le schéma de la collection sous-jacente pour offrir la liste des
// champs à l'auteur — patron déjà établi par CrossFilterLinkEditor.tsx:28-34
// (useQuery inline, pas de hook dédié dans api/hooks.ts pour ce besoin).
export function LayerPopupEditor({
  layer,
  onChangeLayer,
}: {
  layer: Extract<MapLayer, { kind: "vector" | "feature" }>;
  onChangeLayer: (next: MapLayer) => void;
}) {
  const client = useItemClient();
  const collectionId = layer.kind === "vector" ? layer.collectionId : undefined;
  const schema = useQuery({
    queryKey: qk.collectionSchema(collectionId),
    queryFn: () => client.getCollectionSchema(collectionId!),
    enabled: Boolean(collectionId),
  });
  const featureGeojson = useFeatureLayerGeoJson(layer);
  return (
    <PopupEditor
      value={layer.popup}
      // Sans collectionId : couche "feature" (URL GeoJSON), les champs
      // viennent de l'introspection côté client (geojsonIntrospect.ts,
      // Task 2 SP-28) une fois son fetch résolu ; avant ça, liste vide comme
      // pour une collection dont le schéma charge encore.
      availableFields={
        collectionId
          ? (schema.data?.fields.filter((f) => f.type !== "attachment").map((f) => f.name) ?? [])
          : featureGeojson.data
            ? listFields(featureGeojson.data)
            : []
      }
      attachmentFields={
        collectionId
          ? (schema.data?.fields.filter((f) => f.type === "attachment").map((f) => f.name) ?? [])
          : []
      }
      onChange={(popup) => onChangeLayer({ ...layer, popup })}
    />
  );
}

// Même patron que LayerPopupEditor ci-dessus. Sans collectionId (couche
// "feature", URL GeoJSON) : les trois fonctions que MapSymbologyEditor
// attend (availableFields/runStatistics/sampleField) sont dérivées du
// GeoJSON introspecté côté client (Task 2, SP-28) au lieu d'une requête au
// cœur — jenksAvailable reste à son défaut `true` : contrairement à la
// couche "feature" du widget carte (mapWidget.tsx, adossée à un DataSource
// distant sans valeurs brutes disponibles), ici les valeurs sont locales et
// Jenks fonctionne réellement.
export function LayerSymbologyEditor({
  layer,
  onChangeLayer,
}: {
  layer: Extract<MapLayer, { kind: "vector" | "feature" }>;
  onChangeLayer: (next: MapLayer) => void;
}) {
  const client = useItemClient();
  const collectionId = layer.kind === "vector" ? layer.collectionId : undefined;
  const schema = useQuery({
    queryKey: qk.collectionSchema(collectionId),
    queryFn: () => client.getCollectionSchema(collectionId!),
    enabled: Boolean(collectionId),
  });
  const featureGeojson = useFeatureLayerGeoJson(layer);
  const fc = featureGeojson.data;
  const notReady = async (): Promise<never> => {
    throw new Error(t("layersPanel.geojsonNotLoadedError"));
  };
  return (
    <MapSymbologyEditor
      value={layer.symbology}
      availableFields={
        collectionId
          ? (schema.data?.fields.filter((f) => f.type !== "attachment").map((f) => f.name) ?? [])
          : fc
            ? listFields(fc)
            : []
      }
      themeColors={undefined} // no Theme on a standalone MapConfig (spec §1)
      runStatistics={
        collectionId
          ? (query) =>
              client.queryDataSource({
                id: `map-symbology-${collectionId}`,
                type: "statistics",
                service: "core",
                layer: collectionId,
                query,
              })
          : fc
            ? makeStatQueryFn(fc)
            : notReady
      }
      sampleField={
        collectionId
          ? (field, limit) => client.sampleCollectionField(collectionId, field, limit)
          : fc
            ? makeSampleFieldFn(fc)
            : notReady
      }
      // `?.()` OBLIGATOIRE, pas cosmétique (défaut n° 5 de la brief Task 12) :
      // ce hôte est rendu dans des tests existants avec des ItemClient
      // PARTIELS (LayersPanel.test.tsx:48 et :103). Sans `?.`,
      // `client.listMapIcons()` lève SYNCHRONIQUEMENT dans le callback
      // d'effet et fait échouer le rendu de ces tests, verts aujourd'hui —
      // le `.catch()` de l'effet n'attrape rien, il n'y a pas encore de
      // promesse.
      listCustomIcons={() => client.listMapIcons?.() ?? Promise.resolve([])}
      uploadCustomIcon={(file, title, category) =>
        // UN SEUL appel (D7) : plus de presign → PUT → POST. Le cœur reçoit
        // les octets, choisit la clé S3, assainit, puis écrit.
        client.uploadMapIcon(file, title, category)
      }
      deleteCustomIcon={(id) => client.deleteMapIcon(id)}
      onChange={(symbology) => onChangeLayer({ ...layer, symbology })}
    />
  );
}

// REV-304 : champ date/datetime d'une couche, filtré par le lecteur temporel.
// Sans collectionId (couche "feature" URL GeoJSON) le type des champs est
// inconnu : on propose tous les champs introspectés.
// AUD-051 : plage d'échelle — la couche n'est dessinée qu'entre ces deux niveaux de zoom.
export function LayerZoomRangeEditor({
  layer,
  onChangeLayer,
}: {
  layer: Extract<MapLayer, { kind: "vector" | "feature" }>;
  onChangeLayer: (next: MapLayer) => void;
}) {
  const set = (key: "minZoom" | "maxZoom", v: string) => {
    const { [key]: _drop, ...rest } = layer;
    onChangeLayer(v === "" ? rest : { ...rest, [key]: Number(v) });
  };
  const field = (key: "minZoom" | "maxZoom", label: string) => (
    <label className="flex items-center gap-1 text-xs">
      {label}
      <Input
        type="number"
        min={0}
        max={24}
        step={0.5}
        className="w-16"
        value={layer[key] ?? ""}
        onChange={(e) => set(key, e.target.value)}
      />
    </label>
  );
  return (
    <div className="flex flex-wrap gap-2">
      {field("minZoom", t("layersPanel.minZoom"))}
      {field("maxZoom", t("layersPanel.maxZoom"))}
    </div>
  );
}

export function LayerTimeFieldEditor({
  layer,
  onChangeLayer,
}: {
  layer: Extract<MapLayer, { kind: "vector" | "feature" }>;
  onChangeLayer: (next: MapLayer) => void;
}) {
  const client = useItemClient();
  const collectionId = layer.collectionId;
  const schema = useQuery({
    queryKey: qk.collectionSchema(collectionId),
    queryFn: () => client.getCollectionSchema(collectionId!),
    enabled: Boolean(collectionId),
  });
  const featureGeojson = useFeatureLayerGeoJson(layer);
  const fields = collectionId
    ? (schema.data?.fields
        .filter((f) => f.type === "date" || f.type === "datetime")
        .map((f) => f.name) ?? [])
    : featureGeojson.data
      ? listFields(featureGeojson.data)
      : [];
  return (
    <NativeSelect
      aria-label={t("layersPanel.timeFieldAria")}
      className="h-control rounded border border-rule bg-surface text-xs w-auto"
      value={layer.timeField ?? ""}
      onChange={(e) => {
        const { timeField: _drop, ...rest } = layer;
        onChangeLayer(e.target.value ? { ...rest, timeField: e.target.value } : rest);
      }}
    >
      <option value="">{t("layersPanel.timeFieldNone")}</option>
      {fields.map((f) => (
        <option key={f} value={f}>
          {f}
        </option>
      ))}
    </NativeSelect>
  );
}

// ARC-01 : regroupement de points (MapLibre cluster) d'une couche `feature`
// rendue en cercles. Décocher retire la clé `cluster` (jamais `cluster: null`,
// rejeté par le schéma cœur). Une heatmap deck sur les mêmes données est
// signalée : elle ignore le regroupement et double l'affichage.
export function LayerClusterEditor({
  layer,
  layers,
  onChangeLayer,
}: {
  layer: Extract<MapLayer, { kind: "feature" }>;
  layers: MapLayer[];
  onChangeLayer: (next: MapLayer) => void;
}) {
  const cluster = layer.cluster;
  const set = (patch: Partial<ClusterConfig>) =>
    onChangeLayer({ ...layer, cluster: { ...cluster, ...patch } });
  const num = (v: string, key: "radius" | "maxZoom") => {
    const { [key]: _drop, ...rest } = cluster ?? {};
    onChangeLayer({ ...layer, cluster: v === "" ? rest : { ...rest, [key]: Number(v) } });
  };
  const heatmapConflict = layers.some(
    (l) => l.kind === "deck" && l.deckType === "heatmap" && l.dataUrl === layer.url,
  );
  return (
    <div className="flex flex-col gap-1 text-sm">
      <label className="flex items-center gap-2">
        <Checkbox
          checked={cluster !== undefined}
          onCheckedChange={(checked) => {
            const { cluster: _drop, ...rest } = layer;
            onChangeLayer(checked ? { ...rest, cluster: {} } : rest);
          }}
        />
        {t("layersPanel.clusterEnable")}
      </label>
      {cluster !== undefined && (
        <>
          <label className="flex flex-col gap-1">
            {t("layersPanel.clusterRadius")}
            <Input
              type="number"
              min={1}
              placeholder="50"
              value={cluster.radius ?? ""}
              onChange={(e) => num(e.target.value, "radius")}
            />
          </label>
          <label className="flex flex-col gap-1">
            {t("layersPanel.clusterMaxZoom")}
            <Input
              type="number"
              min={0}
              max={22}
              placeholder="14"
              value={cluster.maxZoom ?? ""}
              onChange={(e) => num(e.target.value, "maxZoom")}
            />
          </label>
          <label className="flex items-center gap-2">
            <Checkbox
              checked={cluster.label !== false}
              onCheckedChange={(checked) => set({ label: checked })}
            />
            {t("layersPanel.clusterLabel")}
          </label>
          {heatmapConflict && (
            <p role="alert" className="text-xs text-warn">
              {t("layersPanel.clusterHeatmapWarning")}
            </p>
          )}
        </>
      )}
    </div>
  );
}

// GAP-45 : layer.paint fait un round-trip API complet (toFrontLayer()) et
// sert de repli au rendu quand symbology est absent, mais aucune UI ne
// l'écrivait jamais avant ce panneau — seul un document édité hors produit
// (MCP/API) pouvait l'utiliser. Repliée par défaut (mode « Avancé »
// explicite, pas un formulaire structuré par propriété MapLibre — rule
// CLAUDE.md n°2, `paint` reste une échappatoire volontaire). État local
// `draft` distinct de `layer.paint` tant que le JSON n'est pas valide, pour
// ne jamais perdre la frappe de l'auteur sur une faute de frappe
// temporaire ; un JSON invalide affiche une erreur sans jamais committer
// une peinture cassée (onChangeLayer n'est appelé qu'après parse réussi).
export function LayerPaintAdvancedEditor({
  layer,
  onChangeLayer,
}: {
  layer: Extract<MapLayer, { kind: "vector" | "feature" }>;
  onChangeLayer: (next: MapLayer) => void;
}) {
  const [open, setOpen] = useState(false);
  const panel = usePanelTrigger(open);
  const [draft, setDraft] = useState(() => JSON.stringify(layer.paint ?? {}, null, 2));
  const [error, setError] = useState<string | null>(null);
  function commit() {
    try {
      const parsed = JSON.parse(draft) as Record<string, unknown>;
      setError(null);
      onChangeLayer({ ...layer, paint: parsed });
    } catch {
      setError(t("layersPanel.paintInvalidJson"));
    }
  }
  return (
    <div className="basis-full pl-2">
      <button
        type="button"
        {...panel.triggerProps}
        className="min-h-6 text-xs underline pointer-coarse:min-h-11"
        onClick={() => setOpen((o) => !o)}
      >
        {t("layersPanel.paintAdvancedButton")}
      </button>
      {open && (
        <div id={panel.panelId}>
          <Textarea
            aria-label={t("layersPanel.paintAria")}
            className="mt-1 h-24 font-mono text-xs"
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            onBlur={commit}
          />
          {error && (
            <p role="alert" className="text-xs text-danger">
              {error}
            </p>
          )}
          <Suspense fallback={null}>
            <LayerSldImport layer={layer} onChangeLayer={onChangeLayer} onPaint={setDraft} />
          </Suspense>
        </div>
      )}
    </div>
  );
}
