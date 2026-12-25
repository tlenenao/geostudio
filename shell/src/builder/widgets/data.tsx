// SPDX-License-Identifier: Apache-2.0
import { lazy, Suspense, useState } from "react";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { registerWidget } from "../registry";
import { DataSourceSelect } from "../DataSourceSelect";
import { useBusAction } from "../ActionBusContext";
import { useSetFilter } from "../DataContext";
import { refreshIntervalMs } from "../dataSourceQuery";
import { useSetCrossFilter } from "../AnalyticsContext";
import { evaluateExpression } from "../expr";
import { formatFieldValue } from "../fieldFormat";
import { useCollectionSchema } from "../../api/domains/datasets.hooks";
import { useItemClient } from "../../api/ItemClientProvider";
import type { CollectionFieldType, DataRecord, DataSource } from "../../api/types";
import { formatNumber } from "../../lib/format";
import type { WidgetContext } from "../registry";
import { ExplorerMenu } from "./ExplorerMenu";
import { DataTable } from "../../ui/kit/DataTable";
import { SourceMissing } from "./SourceMissing";
import { SampleBadge } from "./SampleBadge";
import { DataError, errorStatusOf } from "./DataError";
import { t } from "../../i18n";
import { LoadingState } from "../../ui/kit/LoadingState";
import "../../i18n/domains/widgets";
import { Input } from "../../ui/kit/Input";

// REV-183 : lazy — n'alourdit pas la charge initiale (marge de bundle).
const CelGenerator = lazy(() =>
  import("../copilot/VisibleWhenGenerator").then((m) => ({ default: m.CelGenerator })),
);

// SHELL-05 / AUD-002 (B) : une page de 100 lignes triée côté client ne trie que la page.
// Dès que la source est un échantillon d'une collection du cœur, le tableau demande au
// cœur la page voulue, triée sur toute la collection, avec le total exact.
export function serverPageSource(
  source: DataSource,
  o: { page: number; pageSize: number; sortCol: string | null; sortDir: "asc" | "desc" },
): DataSource {
  const query: Record<string, unknown> = {
    ...source.query,
    limit: o.pageSize,
    offset: o.page * o.pageSize,
  };
  delete query.sortby;
  if (o.sortCol) query.sortby = `${o.sortDir === "desc" ? "-" : "+"}${o.sortCol}`;
  return { ...source, query };
}

type CalculatedColumn = { label: string; expr: string };
type TableColumn = string | CalculatedColumn;

function isCalculatedColumn(c: TableColumn): c is CalculatedColumn {
  return typeof c === "object" && c !== null;
}

function columnKey(c: TableColumn): string {
  return isCalculatedColumn(c) ? c.label : c;
}
function columnLabel(c: TableColumn): string {
  return isCalculatedColumn(c) ? c.label : c;
}
function cellValue(
  c: TableColumn,
  r: DataRecord,
  ctx: Pick<WidgetContext, "variables" | "user">,
  fieldTypes: Map<string, CollectionFieldType>,
): string {
  // Une colonne calculée CEL (`isCalculatedColumn`) est un résultat
  // d'expression, sans type de champ connu — seul un nom de champ simple a
  // un type dans le schéma de la collection, donc seul lui passe par
  // `formatFieldValue` (D35, Vague C, SP-C6).
  if (!isCalculatedColumn(c)) return formatFieldValue(r.properties[c], fieldTypes.get(c));
  const value = evaluateExpression(c.expr, {
    vars: ctx.variables ?? {},
    record: r.properties,
    user: ctx.user ?? { name: "" },
  });
  return value === undefined || value === null ? "" : String(value);
}

/**
 * Adapte les colonnes du widget table (clé de champ simple ou colonne
 * calculée CEL) vers la forme attendue par `DataTable` — privé au fichier,
 * pas de nouvelle interface publique.
 */
function toDataTableColumns(
  columns: TableColumn[],
  ctx: Pick<WidgetContext, "variables" | "user">,
  fieldTypes: Map<string, CollectionFieldType>,
): { key: string; label: string; render: (row: DataRecord) => string }[] {
  return columns.map((c) => ({
    key: columnKey(c),
    label: columnLabel(c),
    render: (row: DataRecord) => cellValue(c, row, ctx, fieldTypes),
  }));
}

function firstField(records: DataRecord[]): string | undefined {
  return records[0] ? Object.keys(records[0].properties)[0] : undefined;
}

export function registerDataWidgets(): void {
  registerWidget({
    type: "list",
    label: t("widgetData.listPaletteLabel"),
    defaultProps: { dataSourceId: "", titleField: "" },
    defaultSize: { w: 4, h: 4 },
    configSchema: [
      { name: "dataSourceId", type: "dataSource", label: t("widgetData.dataSource"), default: "" },
      { name: "titleField", type: "string", label: t("widgetData.titleField"), default: "" },
    ],
    events: ["itemSelected"],
    actions: ["setFilter"],
    PropsPanel: ({ props, onChange, dataSources }) => (
      <div className="flex flex-col gap-2 text-sm">
        <DataSourceSelect
          value={String(props.dataSourceId ?? "")}
          dataSources={dataSources}
          onChange={(id) => onChange({ ...props, dataSourceId: id })}
        />
        <label className="flex flex-col gap-1">
          {t("widgetData.titleField")}
          <Input
            value={String(props.titleField ?? "")}
            onChange={(e) => onChange({ ...props, titleField: e.target.value })}
          />
        </label>
      </div>
    ),
    Component: ({ props, ctx }) => {
      const setFilter = useSetFilter();
      const setCrossFilter = useSetCrossFilter();
      useBusAction(ctx.bus, ctx.widgetId, "setFilter", (payload) => {
        const dsId = String(props.dataSourceId ?? "");
        if (dsId) setFilter(dsId, (payload as Record<string, unknown>) ?? {});
      });
      const data = ctx.data;
      if (!data && props.dataSourceId) return <SourceMissing />;
      if (!data || data.loading) return <LoadingState />;
      if (data.error) return <DataError status={data.errorStatus} needsLogin={data.needsLogin} />;
      if (data.records.length === 0)
        return <p className="text-xs text-muted">{t("common.noData")}</p>;
      const field = String(props.titleField || firstField(data.records) || "");

      function selectRecord(r: DataRecord) {
        ctx.bus?.emit(ctx.widgetId ?? "", "itemSelected", r);
        const datasetId = ctx.data?.datasetId;
        const pkColumn = ctx.data?.pkColumn;
        if (datasetId && pkColumn)
          setCrossFilter(
            datasetId,
            pkColumn,
            String(r.id),
            String(props.dataSourceId ?? ""),
            r.geometry,
          );
      }

      return (
        <div className="relative h-full">
          <ExplorerMenu
            datasetId={data.datasetId}
            dataSourceId={String(props.dataSourceId ?? "")}
            resolvedSource={data.resolvedSource}
            hasGeometry={data.hasGeometry}
          />
          <ul className="flex flex-col gap-0.5 text-sm">
            {data.records.map((r) => (
              <li key={String(r.id)}>
                {/* <button> natif : action répétée par ligne dans une liste
                    dense (convention CLAUDE.md 2026-09-01), et corrige au
                    passage jsx-a11y/click-events-have-key-events —
                    l'ancien <li onClick> n'exposait ce sélecteur qu'à la
                    souris. */}
                <button
                  type="button"
                  className="w-full cursor-pointer truncate border-b border-border py-0.5 text-left text-text hover:bg-surface"
                  onClick={() => selectRecord(r)}
                >
                  {String(r.properties[field] ?? r.id)}
                </button>
              </li>
            ))}
          </ul>
        </div>
      );
    },
  });

  registerWidget({
    type: "table",
    label: t("widgetData.tablePaletteLabel"),
    defaultProps: { dataSourceId: "", columns: [], pageSize: 10 },
    defaultSize: { w: 6, h: 4 },
    configSchema: [
      { name: "dataSourceId", type: "dataSource", label: t("widgetData.dataSource"), default: "" },
      { name: "pageSize", type: "number", label: t("widgetData.pageSizeConfig"), default: 10 },
    ],
    events: ["itemSelected"],
    actions: ["setFilter"],
    PropsPanel: ({ props, onChange, dataSources, variables, generateItemId }) => {
      const columns = (props.columns as TableColumn[] | undefined) ?? [];
      const plainColumns = columns.filter((c): c is string => typeof c === "string");
      const calculatedColumns = columns.filter(isCalculatedColumn);

      function setPlainColumns(next: string[]) {
        onChange({ ...props, columns: [...next, ...calculatedColumns] });
      }
      function addCalculatedColumn() {
        onChange({
          ...props,
          columns: [
            ...plainColumns,
            ...calculatedColumns,
            { label: t("widgetData.newColumnDefault"), expr: "" },
          ],
        });
      }
      function updateCalculatedColumn(index: number, patch: Partial<CalculatedColumn>) {
        const next = calculatedColumns.map((c, i) => (i === index ? { ...c, ...patch } : c));
        onChange({ ...props, columns: [...plainColumns, ...next] });
      }
      function removeCalculatedColumn(index: number) {
        onChange({
          ...props,
          columns: [...plainColumns, ...calculatedColumns.filter((_, i) => i !== index)],
        });
      }

      return (
        <div className="flex flex-col gap-2 text-sm">
          <DataSourceSelect
            value={String(props.dataSourceId ?? "")}
            dataSources={dataSources}
            onChange={(id) => onChange({ ...props, dataSourceId: id })}
          />
          <label className="flex flex-col gap-1">
            {t("widgetData.columnsLabel")}
            <Input
              value={plainColumns.join(",")}
              onChange={(e) =>
                setPlainColumns(
                  e.target.value
                    .split(",")
                    .map((c) => c.trim())
                    .filter(Boolean),
                )
              }
            />
          </label>
          {calculatedColumns.map((col, i) => (
            <div key={i} className="flex flex-col gap-1 rounded border border-rule p-2">
              <label className="flex flex-col gap-1">
                {t("widgetData.calcColumnLabelText")}
                {/* eslint-disable-next-line geostudio/label-no-aria-label -- le nom accessible contient le texte visible et ajoute le contexte dynamique (champ/ligne) */}
                <Input
                  aria-label={t("widgetData.calcColumnLabelAria", { n: i + 1 })}
                  value={col.label}
                  onChange={(e) => updateCalculatedColumn(i, { label: e.target.value })}
                />
              </label>
              <label className="flex flex-col gap-1">
                {t("widgetData.calcColumnExprText")}
                {/* eslint-disable-next-line geostudio/label-no-aria-label -- le nom accessible contient le texte visible et ajoute le contexte dynamique (champ/ligne) */}
                <Input
                  aria-label={t("widgetData.calcColumnExprAria", { n: i + 1 })}
                  className="font-mono"
                  value={col.expr}
                  onChange={(e) => updateCalculatedColumn(i, { expr: e.target.value })}
                />
              </label>
              {generateItemId && (
                <Suspense fallback={null}>
                  <CelGenerator
                    itemId={generateItemId}
                    context="computedColumn"
                    availableFields={[
                      ...plainColumns.map((c) => `record.${c}`),
                      ...(variables ?? []).map((v) => `vars.${v.name}`),
                      "user.name",
                    ]}
                    current={col.expr}
                    onApply={(expr) => updateCalculatedColumn(i, { expr })}
                  />
                </Suspense>
              )}
              <button
                type="button"
                className="self-start text-xs text-danger underline"
                onClick={() => removeCalculatedColumn(i)}
              >
                {t("widgetData.removeCalcColumn")}
              </button>
            </div>
          ))}
          <button
            type="button"
            className="self-start rounded border border-rule px-2 py-1 text-xs hover:bg-sunken"
            onClick={addCalculatedColumn}
          >
            {t("widgetData.addCalcColumn")}
          </button>
        </div>
      );
    },
    Component: ({ props, ctx }) => {
      const setFilter = useSetFilter();
      const setCrossFilter = useSetCrossFilter();
      useBusAction(ctx.bus, ctx.widgetId, "setFilter", (payload) => {
        const dsId = String(props.dataSourceId ?? "");
        if (dsId) setFilter(dsId, (payload as Record<string, unknown>) ?? {});
      });
      const [sortCol, setSortCol] = useState<string | null>(null);
      const [sortDir, setSortDir] = useState<"asc" | "desc">("asc");
      const [page, setPage] = useState(0);
      const data = ctx.data;
      // D35 (Vague C, SP-C6) : formatage fr-FR des valeurs de champ simple —
      // le hook partagé déjà posé par EditCollectionPanel.tsx (GAP-22), pas
      // un `useQuery` en ligne de plus. Hors de tout `return` conditionnel
      // (règle des Hooks) : appelé même sans dataset lié, désactivé alors
      // par `enabled`.
      const schemaQuery = useCollectionSchema(data?.collectionId ?? "", {
        enabled: Boolean(data?.collectionId),
      });
      const fieldTypes = new Map(
        (schemaQuery.data?.fields ?? []).map((f) => [f.name, f.type] as const),
      );
      const client = useItemClient();
      const pageSize = Number(props.pageSize) || 10;
      const resolved = data?.resolvedSource;
      const serverMode = Boolean(
        resolved?.type === "features" &&
        data?.collectionId &&
        client.queryDataSourcePage &&
        data.total != null &&
        data.total > data.records.length,
      );
      // m1 : un filtre peut faire passer le total sous l'offset courant — la requête vise
      // alors la dernière page valide, pas une page vide.
      const serverPageIndex =
        serverMode && data?.total != null
          ? Math.min(page, Math.max(0, Math.ceil(data.total / pageSize) - 1))
          : page;
      const serverPage = useQuery({
        queryKey: [
          "table-page",
          resolved?.id,
          resolved?.layer,
          resolved?.datasetId,
          resolved?.query,
          serverPageIndex,
          pageSize,
          sortCol,
          sortDir,
        ],
        queryFn: () =>
          client.queryDataSourcePage!(
            serverPageSource(resolved as DataSource, {
              page: serverPageIndex,
              pageSize,
              sortCol,
              sortDir,
            }),
          ),
        enabled: serverMode,
        placeholderData: keepPreviousData,
        refetchInterval: refreshIntervalMs(resolved), // I2 : suit le rafraîchissement de la source
      });
      if (!data && props.dataSourceId) return <SourceMissing />;
      if (!data || data.loading || (serverMode && serverPage.isPending)) return <LoadingState />;
      if (data.error || (serverMode && serverPage.isError))
        return (
          <DataError
            status={data.errorStatus ?? errorStatusOf(serverPage.error)}
            needsLogin={data.needsLogin}
          />
        );
      if (data.records.length === 0)
        return <p className="text-xs text-muted">{t("common.noData")}</p>;
      const rawColumns = (props.columns as TableColumn[] | undefined) ?? [];
      const columns: TableColumn[] = rawColumns.length
        ? rawColumns
        : Object.keys(data.records[0]?.properties ?? {});
      // Seules les colonnes de champ simple sont triables — inchangé de
      // l'implémentation manuelle précédente, où seul le <th> d'une colonne
      // non calculée portait un onClick vers toggleSort.
      const sortableKeys = new Set(columns.filter((c): c is string => !isCalculatedColumn(c)));

      let shown: DataRecord[];
      let pageCount: number;
      let current: number;
      if (serverMode) {
        const total = serverPage.data?.total ?? data.total ?? 0;
        pageCount = Math.max(1, Math.ceil(total / pageSize));
        current = Math.min(serverPageIndex, pageCount - 1);
        shown = serverPage.data?.records ?? [];
      } else {
        const sorted = [...data.records];
        if (sortCol) {
          const dir = sortDir === "asc" ? 1 : -1;
          sorted.sort((a, b) => {
            const av = a.properties[sortCol];
            const bv = b.properties[sortCol];
            // #275a : NULL comme le tri serveur PostgreSQL (ASC NULLS LAST, DESC NULLS
            // FIRST), sinon l'ordre change en franchissant le seuil de pagination serveur.
            const an = av === null || av === undefined;
            const bn = bv === null || bv === undefined;
            if (an || bn) return (Number(an) - Number(bn)) * dir;
            if (typeof av === "number" && typeof bv === "number") return (av - bv) * dir;
            return String(av).localeCompare(String(bv)) * dir;
          });
        }
        pageCount = Math.max(1, Math.ceil(sorted.length / pageSize));
        current = Math.min(page, pageCount - 1);
        shown = sorted.slice(current * pageSize, current * pageSize + pageSize);
      }
      const serverTotal = serverPage.data?.total ?? data.total ?? 0;
      const lowerBound = Boolean(serverPage.data?.totalIsLowerBound);

      function toggleSort(c: string) {
        if (!sortableKeys.has(c)) return;
        if (sortCol === c) setSortDir((d) => (d === "asc" ? "desc" : "asc"));
        else {
          setSortCol(c);
          setSortDir("asc");
        }
        setPage(0);
      }

      function selectRecord(r: DataRecord) {
        ctx.bus?.emit(ctx.widgetId ?? "", "itemSelected", r);
        const datasetId = ctx.data?.datasetId;
        const pkColumn = ctx.data?.pkColumn;
        if (datasetId && pkColumn)
          setCrossFilter(
            datasetId,
            pkColumn,
            String(r.id),
            String(props.dataSourceId ?? ""),
            r.geometry,
          );
      }

      return (
        <div className="relative flex h-full flex-col text-xs">
          <ExplorerMenu
            datasetId={data.datasetId}
            dataSourceId={String(props.dataSourceId ?? "")}
            resolvedSource={data.resolvedSource}
            hasGeometry={data.hasGeometry}
          />
          <DataTable
            columns={toDataTableColumns(columns, ctx, fieldTypes)}
            rows={shown}
            getRowId={(r) => String(r.id)}
            sortKey={sortCol ?? undefined}
            sortDirection={sortDir}
            onSortChange={toggleSort}
            onRowClick={selectRecord}
          />
          {serverMode ? (
            <p role="status" className="pt-1 text-xs text-muted">
              {t(lowerBound ? "widgetData.serverTotalLowerBound" : "widgetData.serverTotal", {
                count: formatNumber(serverTotal, 0),
              })}
            </p>
          ) : (
            data.total != null &&
            data.total > data.records.length && (
              <p role="status" className="pt-1 text-xs text-muted">
                {t("widgetData.truncated", { count: data.records.length, total: data.total })}
              </p>
            )
          )}
          {data.analysis && <SampleBadge data={data} />}
          {pageCount > 1 && (
            <div className="mt-auto flex items-center justify-between pt-1 text-xs text-muted">
              <button
                type="button"
                className="rounded border border-border px-1 disabled:opacity-40"
                disabled={current === 0}
                onClick={() => setPage(current - 1)}
              >
                {t("widgetData.previous")}
              </button>
              <span>{t("widgetData.pageOf", { page: current + 1, totalPages: pageCount })}</span>
              <button
                type="button"
                className="rounded border border-border px-1 disabled:opacity-40"
                disabled={current >= pageCount - 1}
                onClick={() => setPage(current + 1)}
              >
                {t("widgetData.next")}
              </button>
            </div>
          )}
        </div>
      );
    },
  });
}
