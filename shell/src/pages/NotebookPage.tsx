// SPDX-License-Identifier: Apache-2.0
// K01 : carnet de données — cellules SQL (bac à sable SQL Lab) + visualisation.
import { lazy, Suspense, useEffect, useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { Trash2 } from "lucide-react";
import { useItemClient } from "../api/ItemClientProvider";
import {
  newCell,
  notebookChartOption,
  readNotebook,
  writeNotebook,
  type NotebookCell,
  type NotebookViz,
} from "../lib/notebook";
import { Banner } from "../ui/kit/Banner";
import { Button } from "../ui/kit/Button";
import { IconButton } from "../ui/kit/IconButton";
import { NativeSelect } from "../ui/kit/NativeSelect";
import { PageTitle } from "../ui/kit/PageTitle";
import { Panel } from "../ui/kit/Panel";
import { Textarea } from "../ui/kit/Textarea";
import { t } from "../i18n";
import { SqlResultTable } from "./SqlResultTable";
import "../i18n/domains/automation";
import "../i18n/domains/misc";

const EChart = lazy(() => import("../builder/EChart").then((m) => ({ default: m.EChart })));

function CellView({
  cell,
  index,
  onChange,
  onRemove,
}: {
  cell: NotebookCell;
  index: number;
  onChange: (cell: NotebookCell) => void;
  onRemove: () => void;
}) {
  const client = useItemClient();
  const run = useMutation({ mutationFn: (sql: string) => client.runAnalyticsSql(sql) });
  const n = index + 1;
  const setViz = (patch: Partial<NotebookViz>) =>
    onChange({ ...cell, viz: { ...cell.viz, ...patch } });
  const option = run.data ? notebookChartOption(run.data, cell.viz) : null;
  const columnOptions = (run.data?.columns ?? []).map((c) => (
    <option key={c} value={c}>
      {c}
    </option>
  ));

  return (
    <Panel className="flex flex-col gap-2 p-3">
      <div className="flex items-center gap-2">
        <Textarea
          aria-label={t("notebook.cellLabel", { n })}
          value={cell.sql}
          onChange={(e) => onChange({ ...cell, sql: e.target.value })}
          className="font-mono text-xs"
        />
        <IconButton
          icon={<Trash2 size={14} />}
          aria-label={t("notebook.removeCell", { n })}
          size="sm"
          onClick={onRemove}
        />
      </div>
      <div className="flex flex-wrap items-center gap-2">
        <Button
          size="sm"
          disabled={!cell.sql.trim() || run.isPending}
          aria-label={t("notebook.runCell", { n })}
          onClick={() => run.mutate(cell.sql)}
        >
          {t("sqlLab.runButton")}
        </Button>
        <NativeSelect
          className="w-40"
          aria-label={t("notebook.vizLabel", { n })}
          value={cell.viz.kind}
          onChange={(e) => setViz({ kind: e.target.value as NotebookViz["kind"] })}
        >
          <option value="table">{t("notebook.vizTable")}</option>
          <option value="bar">{t("notebook.vizBar")}</option>
          <option value="line">{t("notebook.vizLine")}</option>
        </NativeSelect>
        {cell.viz.kind !== "table" && run.data && (
          <>
            <NativeSelect
              className="w-40"
              aria-label={t("notebook.xLabel", { n })}
              value={cell.viz.x ?? ""}
              onChange={(e) => setViz({ x: e.target.value || undefined })}
            >
              <option value="">{t("notebook.auto")}</option>
              {columnOptions}
            </NativeSelect>
            <NativeSelect
              className="w-40"
              aria-label={t("notebook.yLabel", { n })}
              value={cell.viz.y ?? ""}
              onChange={(e) => setViz({ y: e.target.value || undefined })}
            >
              <option value="">{t("notebook.auto")}</option>
              {columnOptions}
            </NativeSelect>
          </>
        )}
      </div>
      {run.isError && <Banner variant="danger">{(run.error as Error).message}</Banner>}
      {run.data &&
        (cell.viz.kind === "table" ? (
          <SqlResultTable result={run.data} />
        ) : option ? (
          <Suspense fallback={null}>
            <EChart option={option} className="h-64 w-full" />
          </Suspense>
        ) : (
          <p className="text-xs text-ink-2">{t("notebook.noNumericColumn")}</p>
        ))}
    </Panel>
  );
}

export function NotebookPage() {
  const [cells, setCells] = useState<NotebookCell[]>(() => {
    const stored = readNotebook();
    return stored.length ? stored : [newCell()];
  });
  useEffect(() => writeNotebook(cells), [cells]);

  return (
    <div className="flex flex-col gap-4">
      <div className="flex items-center gap-3">
        <PageTitle>{t("notebook.heading")}</PageTitle>
        <Link to="/analytics/sql" className="text-sm text-accent hover:underline">
          {t("sqlLab.heading")}
        </Link>
      </div>
      <p className="text-sm text-ink-2">{t("notebook.intro")}</p>
      {cells.map((cell, i) => (
        <CellView
          key={cell.id}
          cell={cell}
          index={i}
          onChange={(next) => setCells((cs) => cs.map((c) => (c.id === next.id ? next : c)))}
          onRemove={() => setCells((cs) => cs.filter((c) => c.id !== cell.id))}
        />
      ))}
      <Button
        size="sm"
        variant="outline"
        className="w-fit"
        onClick={() => setCells((cs) => [...cs, newCell()])}
      >
        {t("notebook.addCell")}
      </Button>
    </div>
  );
}
