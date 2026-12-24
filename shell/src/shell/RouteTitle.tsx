// SPDX-License-Identifier: Apache-2.0
import { useEffect } from "react";
import { matchPath, useLocation } from "react-router-dom";
import { t, type MessageKey } from "../i18n";

// WCAG 2.4.2 (P33.01) : un titre de document distinct par vue, « Vue — GeoStudio ».
// Ordre significatif : la première correspondance gagne (`/apps/:pk/edit`
// avant la route publique `/apps/:pk/:pageId?`).
const ROUTE_TITLES: [path: string, key: MessageKey][] = [
  ["/", "docTitle.catalog"],
  ["/data", "docTitle.data"],
  ["/create", "docTitle.create"],
  ["/items/:pk", "docTitle.item"],
  ["/bookmarks", "docTitle.bookmarks"],
  ["/maps/:pk", "docTitle.map"],
  ["/apps/:pk/edit", "docTitle.appEdit"],
  ["/datasets/:pk/edit", "docTitle.datasetEdit"],
  ["/pipelines/new", "docTitle.pipelineNew"],
  ["/pipelines/:pk/edit", "docTitle.pipelineEdit"],
  ["/pipelines/new/visual", "docTitle.visualQueryNew"],
  ["/pipelines/:pipelinePk/visual", "docTitle.visualQueryEdit"],
  ["/reports", "docTitle.reports"],
  ["/reports/new", "docTitle.reportNew"],
  ["/reports/:pk/edit", "docTitle.reportEdit"],
  ["/analytics/sql", "docTitle.sqlLab"],
  ["/analytics/notebook", "docTitle.notebook"],
  ["/admin/extensions", "docTitle.adminExtensions"],
  ["/admin/collections", "docTitle.adminCollections"],
  ["/admin/harvest", "docTitle.adminHarvest"],
  ["/admin/webhooks", "docTitle.adminWebhooks"],
  ["/admin/roles", "docTitle.adminRoles"],
  ["/admin/users", "docTitle.adminUsers"],
  ["/admin/compliance", "docTitle.adminCompliance"],
  ["/admin/infrastructure", "docTitle.adminInfrastructure"],
  ["/admin/copilot", "docTitle.adminCopilot"],
  ["/admin/brand", "docTitle.adminBrand"],
  ["/internal/kit-gallery", "docTitle.kitGallery"],
  ["/activity", "docTitle.activity"],
  ["/settings", "docTitle.settings"],
  ["/apps/:pk/:pageId?", "docTitle.app"],
  ["/embed/:token", "docTitle.embed"],
  ["/collect/:token", "docTitle.collect"],
  ["/sites/:slug", "docTitle.site"],
  ["/accessibilite", "docTitle.accessibility"],
  ["/public", "docTitle.publicCatalog"],
  ["/public/items/:pk", "docTitle.publicItem"],
  ["/public/datasets/:collectionId", "docTitle.publicDataset"],
];

// L'Accueil à onglets (`/?tab=views|reports`) : le titre suit l'onglet actif.
const HOME_TAB_TITLES: Record<string, MessageKey> = {
  views: "docTitle.bookmarks",
  reports: "docTitle.reports",
};

export function routeTitle(pathname: string, search = ""): string {
  const tabKey =
    pathname === "/" ? HOME_TAB_TITLES[new URLSearchParams(search).get("tab") ?? ""] : undefined;
  if (tabKey) return t("docTitle.format", { view: t(tabKey) });
  const hit = ROUTE_TITLES.find(([path]) => matchPath({ path, end: true }, pathname));
  return hit ? t("docTitle.format", { view: t(hit[1]) }) : t("docTitle.appName");
}

/** Pose `document.title` à chaque navigation. Les pages qui fixent leur propre
 * titre (`useDocumentMeta`, sites publics) s'exécutent après et l'emportent. */
export function RouteTitle(): null {
  const { pathname, search } = useLocation();
  useEffect(() => {
    document.title = routeTitle(pathname, search);
  }, [pathname, search]);
  return null;
}
