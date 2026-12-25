// SPDX-License-Identifier: Apache-2.0
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { RouterProvider } from "react-router-dom";
import { useLayoutEffect, useMemo, useRef } from "react";
import * as TooltipPrimitive from "@radix-ui/react-tooltip";
import { loadRuntimeConfig } from "./config";
import { ConfigProvider } from "./ConfigContext";
import { AuthProvider } from "./auth/AuthProvider";
import { useAuth, type AuthState } from "./auth/useAuth";
import { useClearCacheOnUserChange } from "./auth/useClearCacheOnUserChange";
import { buildExportAwareToken, readExportToken } from "./auth/exportAwareToken";
import { createItemClient } from "./api/itemClient";
import type { ItemClient } from "./api/types";
import { ItemClientProvider } from "./api/ItemClientProvider";
import { createAppRouter } from "./shell/routes";
import { AppErrorBoundary } from "./AppErrorBoundary";
// Import direct (pas le barrel ui/kit) : le barrel tire les ~40 primitives du
// kit dans le chunk initial (revue finale Vague B, REV-253).
import { ToastProvider } from "./ui/kit/ToastProvider";
import { ConnectivityBanner } from "./shell/ConnectivityBanner";
import { OutboxProvider } from "./offline/useOutbox";
import { SessionExpiredBanner } from "./shell/SessionExpiredBanner";
import { UpdateBanner } from "./shell/UpdateBanner";

const config = loadRuntimeConfig();
// SP-B7 (étape 6) : borne le retry par défaut de React Query à 1 (2 appels
// fetch au total) au lieu de 3 (4 appels, backoff exponentiel) — sans ce
// réglage, le timeout de 15s de fetchWithTimeout (base.ts) se multiplierait
// par le retry par défaut avant qu'une query ne se stabilise en erreur,
// retardant l'apparition de ConnectivityBanner de ~45s+ sur une vraie panne
// cœur. Exporté (plutôt que privé au module) pour être testable
// directement depuis App.test.tsx sans avoir à monter <App /> en entier
// (ce qui nécessiterait des variables d'environnement de config absentes
// de l'environnement de test).
export const queryClient = new QueryClient({ defaultOptions: { queries: { retry: 1 } } });

// Data router (Task 25/SP-B6a) : créé une seule fois au niveau module, comme
// queryClient ci-dessus — jamais recréé aux rendus de AppShell, sinon chaque
// re-render de AppShell (ex: getAccessToken qui change) réinitialiserait la
// navigation. Nécessaire pour useBlocker (Task 26, data router uniquement).
const router = createAppRouter();

/** Client unique par utilisateur : l'état OIDC change à chaque renouvellement de jeton, et un client
 *  recréé perdrait son cache de datasets (URL de carte vers une collection vide). */
export function useStableItemClient(auth: AuthState): ItemClient {
  const latest = useRef(auth);
  useLayoutEffect(() => {
    latest.current = auth;
  });
  const canRenew = auth.renewToken !== undefined;
  const canReauthenticate = auth.reauthenticate !== undefined;
  return useMemo(
    () =>
      createItemClient({
        coreUrl: config.coreUrl,
        getToken: buildExportAwareToken(() => latest.current.getAccessToken()),
        // P07.06 : 401 -> renouvellement silencieux, sinon reconnexion.
        // Jamais pour le worker d'export (jeton injecté, pas de session).
        onUnauthorized: canRenew
          ? async () => {
              if (readExportToken() !== null) return undefined;
              const fresh = await latest.current.renewToken?.();
              if (!fresh) latest.current.signIn();
              return fresh;
            }
          : undefined,
        onSecondFactorRequired: canReauthenticate
          ? () => latest.current.reauthenticate?.()
          : undefined,
      }),
    // eslint-disable-next-line react-hooks/exhaustive-deps -- un client neuf par utilisateur
    [auth.username, canRenew, canReauthenticate],
  );
}

function AppShell() {
  const auth = useAuth();
  useClearCacheOnUserChange(queryClient, auth.username);
  const client = useStableItemClient(auth);
  return (
    <ItemClientProvider client={client}>
      <OutboxProvider>
        <RouterProvider router={router} useTransitions={false} />
      </OutboxProvider>
    </ItemClientProvider>
  );
}

export default function App() {
  return (
    <ToastProvider>
      <TooltipPrimitive.Provider>
        <AppErrorBoundary>
          <AuthProvider config={config}>
            <QueryClientProvider client={queryClient}>
              <ConfigProvider config={config}>
                <ConnectivityBanner />
                <SessionExpiredBanner />
                <UpdateBanner />
                <AppShell />
              </ConfigProvider>
            </QueryClientProvider>
          </AuthProvider>
        </AppErrorBoundary>
      </TooltipPrimitive.Provider>
    </ToastProvider>
  );
}
