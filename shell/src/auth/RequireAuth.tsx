// SPDX-License-Identifier: Apache-2.0
import { useEffect, useRef } from "react";
import { t } from "../i18n";
import { readExportToken } from "./exportAwareToken";
import { useAuth } from "./useAuth";

export function RequireAuth({ children }: { children: React.ReactNode }) {
  const { isLoading, isAuthenticated, error, signIn } = useAuth();
  // P07.01 : un signinSilent() (jeton MCP, renouvellement) repasse
  // isLoading à true (et peut poser `error`) alors que la session est
  // vivante ; démonter les enfants perdrait le brouillon et la pile d'undo.
  const wasAuthenticated = useRef(false);
  if (isAuthenticated) wasAuthenticated.current = true;
  // The Playwright export worker (core/app/export/jobs.py) navigates straight
  // to a protected route with its token injected in sessionStorage (AUD-024 :
  // never a ?exportToken= query param) instead of a real Keycloak session — redirecting it to signIn() would break every
  // export. The actual security boundary lives entirely on the core side
  // (Task 4's decode_export_token / tenant / user checks); this is purely
  // "don't redirect away" and grants no elevated trust here.
  const hasExportToken = readExportToken() !== null;

  useEffect(() => {
    if (!isLoading && !isAuthenticated && !error && !hasExportToken) {
      signIn();
    }
  }, [isLoading, isAuthenticated, error, hasExportToken, signIn]);

  if (hasExportToken) {
    return <>{children}</>;
  }

  if (wasAuthenticated.current && isAuthenticated) {
    return <>{children}</>;
  }

  if (isLoading) {
    return (
      <div role="status" className="p-8 text-sm text-ink-3">
        {t("auth.connecting")}
      </div>
    );
  }
  if (error) {
    return (
      <div role="alert" className="p-8 text-sm text-danger">
        {t("auth.connectionFailed", { error })}{" "}
        <button className="underline" onClick={signIn}>
          {t("common.retry")}
        </button>
      </div>
    );
  }
  if (!isAuthenticated) {
    return null;
  }
  return <>{children}</>;
}
