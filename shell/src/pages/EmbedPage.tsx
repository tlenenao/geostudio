// SPDX-License-Identifier: Apache-2.0
import { useMemo } from "react";
import { useQuery } from "@tanstack/react-query";
import { useAppConfig } from "../api/hooks";
import { loadRuntimeConfig } from "../config";
import { createItemClient } from "../api/itemClient";
import { ItemClientProvider } from "../api/ItemClientProvider";
import { AppRenderer } from "../builder/AppRenderer";
import { LiveDomDocument } from "../renderers/LiveDomDocument";
import { useVisitorTenantLook } from "../builder/theme";
import { useRegisterExtensions } from "../builder/extensions/useRegisterExtensions";
import { registerBuiltinWidgets } from "../builder/widgets";
import { registerExampleWidgets } from "../builder/examples";
import { CoreUnreachableError } from "../api/CoreUnreachableError";
import { resolveShareLink } from "./embed/resolveShareLink";
import { t } from "../i18n";
import { LoadingState } from "../ui/kit/LoadingState";
import { AccessibilityLink } from "./accessibility/AccessibilityLink";
import "../i18n/domains/widgets";

registerBuiltinWidgets();
await registerExampleWidgets();

// EmbedPage est monté hors `<ProtectedLayout>` (route publique `/embed/:token`,
// cf. shell/src/shell/routes.tsx) : ce module n'a donc jamais accès à
// l'AuthProvider/getAccessToken du shell authentifié. loadConfig() est déjà
// appelé (et sa validation déjà passée) au chargement du module racine
// App.tsx avant que cette route lazy() ne soit jamais atteinte — cet appel
// séparé ne fait que relire les mêmes variables d'environnement déjà
// disponibles pour le bundle entier, sans dépendance à un état d'auth.
const embedConfig = loadRuntimeConfig();

const EMBEDDABLE_RESOURCE_TYPES = new Set(["app", "dashboard"]);

type EmbedAppProps = { itemId: string; title: string; tenantId?: string };

function EmbedApp({ token, ...app }: EmbedAppProps & { token: string }) {
  // Client dédié à l'embed, jamais partagé avec l'ItemClient du shell
  // authentifié : `getToken` renvoie toujours `undefined` — aucune
  // requête émise par ce client ne doit jamais porter d'en-tête
  // Authorization, seulement X-Share-Link-Token (cf. createBase()).
  const client = useMemo(
    () =>
      createItemClient({
        coreUrl: embedConfig.coreUrl,
        getToken: () => undefined,
        getShareLinkToken: () => token,
      }),
    [token],
  );
  return (
    <ItemClientProvider client={client}>
      <EmbedAppRenderer {...app} />
    </ItemClientProvider>
  );
}

function EmbedAppRenderer({ itemId, title, tenantId }: EmbedAppProps) {
  const query = useAppConfig(itemId, { mode: "runtime" });
  useVisitorTenantLook(query.data?.look, tenantId);
  // AUD-107 : widgets d'extension enregistrés avant le rendu (client sans jeton, lien de partage).
  const extensionsReady = useRegisterExtensions();
  if (!extensionsReady || query.isLoading) {
    return <LoadingState />;
  }
  if (query.isError || !query.data) {
    return (
      <p role="alert" className="text-sm text-danger">
        {t("appRuntime.notFound")}
      </p>
    );
  }
  return (
    <main className="flex h-screen w-screen flex-col">
      {/* REV-284(b) : titre résolu par le lien de partage (AppConfig n'en porte pas). */}
      <h1 className="sr-only">{title}</h1>
      {/* P07 : document du sous-ensemble -> renderer DOM, sinon AppRenderer inchangé. */}
      <div className="min-h-0 flex-1">
        <LiveDomDocument
          config={query.data}
          fallback={<AppRenderer config={query.data} mode="runtime" />}
        />
      </div>
      {/* REV-467 (d) : lien vers la déclaration RGAA, comme /sites et /collect. */}
      <p className="px-2">
        <AccessibilityLink />
      </p>
    </main>
  );
}

export function EmbedPage({ token }: { token: string }) {
  const linkQuery = useQuery({
    queryKey: ["embed-share-link", token],
    queryFn: () => resolveShareLink(embedConfig.coreUrl, token),
    retry: false,
  });

  if (linkQuery.isLoading) {
    return <LoadingState />;
  }
  if (linkQuery.isError || !linkQuery.data) {
    return (
      <p role="alert" className="p-4 text-sm text-danger">
        {linkQuery.error instanceof CoreUnreachableError
          ? t("errors.coreUnreachable")
          : t("embed.linkExpiredOrRevoked")}
      </p>
    );
  }
  if (!EMBEDDABLE_RESOURCE_TYPES.has(linkQuery.data.resourceType)) {
    return (
      <p role="alert" className="p-4 text-sm text-danger">
        {t("embed.notEmbeddable")}
      </p>
    );
  }
  const { itemId, title, tenantId } = linkQuery.data;
  return <EmbedApp itemId={itemId} token={token} title={title} tenantId={tenantId} />;
}
