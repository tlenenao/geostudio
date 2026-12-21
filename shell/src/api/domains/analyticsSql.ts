// SPDX-License-Identifier: Apache-2.0
// POST /analytics/sql : importé dynamiquement par exportsIngestion.ts (hors charge initiale).
import type { FieldError, ItemClient } from "../types";
import type { ItemClientBase } from "../base";
import { SqlQueryError, parseErrorResponse } from "../base";
import { t } from "../../i18n";

export async function requestAnalyticsSql(
  authFetch: ItemClientBase["authFetch"],
  coreUrl: string,
  sql: string,
): ReturnType<ItemClient["runAnalyticsSql"]> {
  const res = await authFetch(`${coreUrl}/analytics/sql`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ sql }),
  });
  if (res.status === 400) {
    const data = (await res.json().catch(() => null)) as {
      errors?: FieldError[];
    } | null;
    throw new SqlQueryError(data?.errors?.[0]?.message ?? t("errors.invalidSql"));
  }
  if (!res.ok) {
    throw await parseErrorResponse(res);
  }
  return (await res.json()) as Awaited<ReturnType<ItemClient["runAnalyticsSql"]>>;
}
