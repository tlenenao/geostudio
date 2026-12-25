// SPDX-License-Identifier: Apache-2.0
// Documents de carte (MapConfig) : vue, fonds, couches, popups, impression, atlas, icônes.
import type { components } from "../generated/core-schema";

export type MapViewport = {
  center: [number, number];
  zoom: number;
  pitch?: number;
  bearing?: number;
};

export type BaseMap = components["schemas"]["BaseMap"];

export type PopupField = { name: string; label?: string };

// Le popup d'une couche, déclaratif (règle 2 de CLAUDE.md). `template` non
// vide l'emporte sur titleField/fields. L'absence de `popup` sur la couche EST
// l'état désactivé : il n'y a pas de drapeau `enabled`.
export type PopupConfig = {
  titleField?: string;
  fields?: PopupField[];
  template?: string;
  attachmentField?: string;
};

// ARC-01 : regroupement de points d'une couche `feature` (MapLibre `cluster: true`).
// Défauts côté rendu : radius 50, maxZoom 14, label vrai.
export type ClusterConfig = { radius?: number; maxZoom?: number; label?: boolean };

// AUD-051 : clause de filtre par couche (ET entre clauses) compilée en filtre MapLibre.
export type LayerFilterClause = components["schemas"]["LayerFilterClause"];

export type MapLayer =
  | {
      id: string;
      title: string;
      visible: boolean;
      kind: "vector";
      tilesUrl: string;
      sourceLayer: string;
      // AUD-051 : plage d'échelle (zoom MapLibre) hors de laquelle la couche est masquée.
      minZoom?: number;
      maxZoom?: number;
      filter?: LayerFilterClause[];
      // REV-304 : champ temporel filtré par le contexte temps global (widget carte).
      timeField?: string;
      paint?: Record<string, unknown>;
      collectionId?: string;
      geometryKind?: "point" | "line" | "polygon";
      pkColumn?: string;
      popup?: PopupConfig;
      symbology?: import("../../builder/widgets/mapSymbology").LayerSymbology;
    }
  | {
      id: string;
      title: string;
      visible: boolean;
      kind: "raster";
      tilesUrl: string;
      opacity?: number;
    }
  | {
      id: string;
      title: string;
      visible: boolean;
      kind: "feature";
      url: string;
      // Couche locale (résultat d'analyse) : prime sur `url`. En mémoire, jamais enregistrée.
      data?: GeoJSON.FeatureCollection;
      // AUD-051 : plage d'échelle (zoom MapLibre) hors de laquelle la couche est masquée.
      minZoom?: number;
      maxZoom?: number;
      filter?: LayerFilterClause[];
      paint?: Record<string, unknown>;
      renderAs?: "fill" | "circle" | "line";
      cluster?: ClusterConfig;
      popup?: PopupConfig;
      symbology?: import("../../builder/widgets/mapSymbology").LayerSymbology;
      collectionId?: string;
      pkColumn?: string;
      // REV-304 : champ temporel filtré par le contexte temps global (widget carte).
      timeField?: string;
    }
  | {
      id: string;
      title: string;
      visible: boolean;
      kind: "deck";
      deckType: "heatmap" | "hexbin" | "column";
      dataUrl: string;
      props?: Record<string, unknown>;
    }
  | { id: string; title: string; visible: boolean; kind: "tiles3d"; url: string };

export type MapTerrainConfig = { tilesUrl: string; encoding: "terrarium"; exaggeration?: number };

// ARC-09b : état persisté du lecteur temps de l'éditeur de carte.
export type MapTimePlayerConfig = components["schemas"]["MapTimePlayer"];

export type PrintLayoutConfig = {
  pageSize?: "a4" | "a3";
  orientation?: "portrait" | "landscape";
  title?: string | null;
  showLegend?: boolean;
  cartouche?: string | null;
  // ARC-16 : éléments de gabarit (logo = data URI, jamais une URL).
  scaleBar?: boolean;
  northArrow?: boolean;
  // AUD-058 : résolution de rendu de l'export (cœur : 150 par défaut).
  dpi?: 96 | 150 | 300 | 600;
  freeText?: string | null;
  logo?: string | null;
  // ARC-30 : atlas = une page par entité de la source (apps/dashboards).
  atlas?: AtlasConfig | null;
};

export type AtlasConfig = {
  dataSourceId: string;
  titleTemplate?: string | null;
  fields: { label: string; template: string }[];
  maxPages: number;
  // AUD-057 : `champ` ou `-champ` (décroissant) ; absent = ordre du cœur.
  sortBy?: string | null;
};

export type PublicMapConfig = Pick<MapConfig, "basemap" | "view" | "layers" | "terrain">;

export type MapConfig = {
  basemap: BaseMap;
  view: MapViewport;
  layers: MapLayer[];
  printLayout?: PrintLayoutConfig | null;
  terrain?: MapTerrainConfig | null;
  timePlayer?: MapTimePlayerConfig | null;
  // Version serveur lue au chargement (REV-271) : renvoyée en `If-Match` à
  // l'enregistrement pour que le cœur refuse (412) une écriture périmée.
  // Jamais persistée dans le corps de la config.
  baseVersion?: number;
};

export type LayerSource = {
  id: string;
  title: string;
  service: "core" | "external" | "tileset3d";
  kind: "vector" | "feature" | "raster" | "tiles3d";
  tilesUrl?: string;
  sourceLayer?: string;
  url?: string;
  featureCount?: number | null;
  collectionId?: string;
  geometryKind?: "point" | "line" | "polygon";
  pkColumn?: string;
};

export type MapIconOut = components["schemas"]["MapIconOut"];

/** Fond de carte partagé du tenant (`GET /v1/basemaps`, REV-367 i). */
export type TenantBasemapOut = components["schemas"]["BasemapOut"];
