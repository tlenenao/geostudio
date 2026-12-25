// SPDX-License-Identifier: Apache-2.0
import { usePublicItem } from "../api/hooks";
import { AppRenderer } from "../builder/AppRenderer";
import { PUBLIC_TENANT_ID, useCanvasTenantLook } from "../builder/theme";
import { useRegisterExtensions } from "../builder/extensions/useRegisterExtensions";
import { useWidgetsFor } from "../builder/widgetsOnDemand";
import { useDocumentMeta } from "../shell/useDocumentMeta";
import { t } from "../i18n";
import { PublicNotFound } from "./PublicNotFound";
import { LoadingState } from "../ui/kit/LoadingState";
import "../i18n/domains/misc";

export function PublicItemPage({ pk }: { pk: string }) {
  // AUD-107 : les widgets d'extension doivent être connus avant le rendu public.
  const extensionsReady = useRegisterExtensions();
  const { itemQuery, configQuery } = usePublicItem(pk);
  const widgetsReady = useWidgetsFor(configQuery.data);

  useCanvasTenantLook(configQuery.data?.look, PUBLIC_TENANT_ID);

  // Complète (ne remplace pas) le chemin robot rendu côté serveur — utile
  // pour l'onglet navigateur d'un humain et pour Googlebot, même patron que
  // SitePublicPage.tsx (SP-55 §3.4, GAP-07). Rien ne s'affiche
  // avant l'item (garde plus bas) : le contenu n'apparaît jamais avec un
  // titre/meta encore au repli "GeoStudio", même si la config répond d'abord.
  const notFound =
    itemQuery.isError || configQuery.isError || (configQuery.isSuccess && !configQuery.data);
  useDocumentMeta({
    title: notFound ? t("publicPage.notFound") : (itemQuery.data?.title ?? "GeoStudio"),
    noindex: notFound,
    description: itemQuery.data?.abstract ?? "",
    canonicalUrl: `${window.location.origin}/public/items/${pk}`,
  });

  if (!extensionsReady || itemQuery.isLoading || (configQuery.isLoading && !itemQuery.isError)) {
    return <LoadingState />;
  }
  if (itemQuery.isError || configQuery.isError || !configQuery.data) {
    return <PublicNotFound />;
  }
  if (!widgetsReady) return <LoadingState />;
  return (
    <main className="h-full w-full">
      {/* REV-284(b) : repère de titre pour les technologies d'assistance. */}
      <h1 className="sr-only">{itemQuery.data?.title}</h1>
      <AppRenderer config={configQuery.data} mode="runtime" />
    </main>
  );
}
