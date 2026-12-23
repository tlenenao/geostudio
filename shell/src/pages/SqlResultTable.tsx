// SPDX-License-Identifier: Apache-2.0
// Tableau de résultat du bac à sable SQL, partagé par SQL Lab et le carnet (K01).
import { t } from "../i18n";
import { formatDateTime } from "../lib/format";
import "../i18n/domains/automation";

export type SqlResult = {
  columns: string[];
  rows: unknown[][];
  truncated: boolean;
  asOf?: Record<string, string | null>;
};

// DATA-03 : la plus ancienne fraîcheur des collections lues borne celle du résultat.
export function lakeFreshnessNotice(
  asOf: Record<string, string | null> | undefined,
): string | null {
  const entries = Object.entries(asOf ?? {});
  if (entries.length === 0) return null;
  const dated = entries
    .filter(([, v]) => v !== null)
    .map(([, v]) => v as string)
    .sort();
  const pending = entries.filter(([, v]) => v === null).map(([k]) => k);
  const parts: string[] = [];
  if (dated.length) parts.push(t("sqlLab.lakeAsOf", { date: formatDateTime(dated[0]) }));
  if (pending.length) parts.push(t("sqlLab.lakePending", { collections: pending.join(", ") }));
  return parts.join(" — ");
}

export function SqlResultTable({ result }: { result: SqlResult }) {
  const freshness = lakeFreshnessNotice(result.asOf);
  return (
    <div>
      <table className="w-full text-left text-sm">
        <thead>
          <tr>
            {result.columns.map((col) => (
              <th key={col} className="border-b border-rule p-1 text-ink">
                {col}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {result.rows.map((row, i) => (
            <tr key={i}>
              {row.map((cell, j) => (
                <td key={j} className="border-b border-rule-2 p-1 text-ink">
                  {cell === null || cell === undefined ? (
                    <span className="italic text-ink-2">{t("sqlLab.nullCell")}</span>
                  ) : (
                    String(cell)
                  )}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
      {result.truncated && (
        <p className="mt-1 text-xs text-ink-2">
          {t("sqlLab.truncatedMessage", { n: result.rows.length })}
        </p>
      )}
      {freshness && (
        <p role="status" className="mt-1 text-xs text-ink-2">
          {freshness}
        </p>
      )}
    </div>
  );
}
