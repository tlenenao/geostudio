// SPDX-License-Identifier: Apache-2.0
import { t } from "../i18n";
import { formatBytes } from "../lib/format";
import { ApiError } from "./ApiError";
import "../i18n/domains/misc";

// ADR 0044 §4 : le seul formateur d'erreur du shell. Message affichable : le quota
// atteint traduit (P26.09), sinon la raison du cœur — `errors[]` par champ
// (REV-278e) ou `detail` RFC 7807 —, avec « Réessayez dans N s » sur un 429 ;
// `fallback` pour toute autre erreur. `context` : la raison suit `fallback`
// (« Échec de l'import. <raison> ») au lieu de le remplacer.
export function apiErrorMessage(
  error: unknown,
  fallback: string,
  options?: { context?: boolean },
): string {
  if (!(error instanceof ApiError)) return fallback;
  if (error.problemType === "quota-exceeded" && error.quota) {
    const { kind, current, limit } = error.quota;
    const fmt = kind === "storage" ? formatBytes : (n: number) => String(n);
    const vars = { current: fmt(current), limit: fmt(limit) };
    if (kind === "items") return t("quota.itemsExceeded", vars);
    if (kind === "collections") return t("quota.collectionsExceeded", vars);
    if (kind === "storage") return t("quota.storageExceeded", vars);
  }
  const reason =
    error.status !== 429 && error.errors?.length
      ? error.errors.map((e) => (e.field ? `${e.field} : ${e.message}` : e.message)).join(" ; ")
      : error.detail;
  const message = !reason ? fallback : options?.context ? `${fallback} ${reason}` : reason;
  const retry =
    error.status === 429 && error.retryAfter !== undefined
      ? t("errors.retryAfter", { seconds: error.retryAfter })
      : "";
  return `${message} ${retry}`.trim();
}
