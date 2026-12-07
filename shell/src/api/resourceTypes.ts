// SPDX-License-Identifier: Apache-2.0
import { t } from "../i18n";
import type { ResourceType, ResourceTypeFilter } from "./types";
import "../i18n/domains/misc";

// Source unique des libellés de type de ressource, lue par le filtre du
// catalogue (CatalogPage) ET par la pastille des cartes d'item (ItemCard).
//
// Le type est `Record<ResourceType, string>` et NON `Partial<Record<…>>` :
// c'est ce qui donne le critère de sortie du chantier 4.6 (« aucun type de
// ResourceType n'est absent du sélecteur »). Ajouter un 13e type à
// ResourceType casse la compilation tant qu'il n'a pas son libellé ici —
// même argument d'exhaustivité prouvée par le typage que StaticItemClient
// (SP-18a).
// UX-09 (§ 6 « UX ») : un seul type visible « App » ; dashboard et site restent des kinds
// internes (API, MCP), distingués seulement par leur gabarit.
// Glossaire arrêté (P34.18) : Application / Tableau de bord / Carte / Jeu de données.
export const RESOURCE_TYPE_LABELS: Record<ResourceType, string> = {
  app: t("resourceType.app"),
  dashboard: t("resourceType.app"),
  map: t("resourceType.map"),
  site: t("resourceType.app"),
  dataset: t("resourceType.dataset"),
  bookmark: t("resourceType.bookmark"),
  pipeline: t("resourceType.pipeline"),
  alert: t("resourceType.alert"),
  report: t("resourceType.report"),
  tileset3d: t("resourceType.tileset3d"),
  terrain3d: t("resourceType.terrain3d"),
  raster: t("resourceType.raster"),
  external: t("resourceType.external"),
};

// Ordre d'affichage dans le filtre : les objets que l'on crée le plus
// souvent d'abord, les objets techniques et moissonnés ensuite.
export const RESOURCE_TYPE_ORDER: ResourceType[] = [
  "app",
  "dashboard",
  "map",
  "site",
  "dataset",
  "bookmark",
  "pipeline",
  "alert",
  "report",
  "tileset3d",
  "terrain3d",
  "raster",
  "external",
];

export const APP_KINDS = ["app", "dashboard", "site"] as const;

export const CATALOG_TYPE_FILTERS: { value: ResourceTypeFilter; label: string }[] = [
  { value: "apps", label: t("resourceType.app") },
  ...(
    [
      "map",
      "dataset",
      "bookmark",
      "pipeline",
      "alert",
      "report",
      "tileset3d",
      "terrain3d",
      "raster",
      "external",
    ] as const
  ).map((value) => ({ value, label: RESOURCE_TYPE_LABELS[value] })),
];
