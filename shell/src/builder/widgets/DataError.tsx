// SPDX-License-Identifier: Apache-2.0
import { ApiError } from "../../api/ApiError";
import { t } from "../../i18n";

/** Statut HTTP d'une erreur de requête du cœur, s'il est connu. */
export const errorStatusOf = (err: unknown): number | undefined =>
  err instanceof ApiError ? err.status : undefined;

// UX-08 (REV-474) : un lecteur à qui les données d'un tableau de bord ne sont pas partagées
// (403, ou 404 qui ne divulgue pas l'existence) apprend la cause et qui peut agir.
export function DataError({
  status,
  needsLogin,
  className,
}: {
  status?: number;
  needsLogin?: boolean;
  className?: string;
}) {
  if (needsLogin)
    return <p className={className ?? "text-xs text-ink-2"}>{t("common.analysisNeedsLogin")}</p>;
  const noAccess = status === 403 || status === 404;
  return (
    <p className={className ?? "text-xs text-danger"}>
      {t(noAccess ? "common.dataErrorNoAccess" : "common.dataError")}
    </p>
  );
}
