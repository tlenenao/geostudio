// SPDX-License-Identifier: Apache-2.0
import { useEffect, useRef } from "react";
import type { QueryClient } from "@tanstack/react-query";

/** Vide le cache de requêtes quand l'utilisateur change ou se déconnecte : les clés (ex.
 * `["datasource", id]`) ne portent ni tenant ni sujet, or RLS/masquage diffèrent par compte. */
export function useClearCacheOnUserChange(queryClient: QueryClient, username: string | null) {
  const prev = useRef(username);
  useEffect(() => {
    // null -> nom = connexion OIDC en cours de chargement : rien à purger.
    if (prev.current !== null && prev.current !== username) queryClient.clear();
    prev.current = username;
  }, [queryClient, username]);
}
