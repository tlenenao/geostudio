// SPDX-License-Identifier: Apache-2.0
// K01 : carnet de données — suite de cellules SQL (exécutées par le bac à sable
// de SQL Lab, POST /analytics/sql) chacune rendue en tableau ou en graphique.
// Document déclaratif (SQL + choix de visualisation), jamais les résultats.
// ponytail: stocké par compte dans localStorage comme l'historique SQL Lab ;
// passer à un type d'item du cœur quand le partage d'un carnet sera demandé.
import type { EChartsOption } from "echarts";
import { userKey } from "./userStorage";

export type NotebookViz = { kind: "table" | "bar" | "line"; x?: string; y?: string };
export type NotebookCell = { id: string; sql: string; viz: NotebookViz };

export const NOTEBOOK_KEY = "geostudio.notebook";
const MAX_CELLS = 50;

function isCell(c: unknown): c is NotebookCell {
  const cell = c as NotebookCell;
  return (
    typeof cell?.id === "string" &&
    typeof cell.sql === "string" &&
    ["table", "bar", "line"].includes(cell.viz?.kind)
  );
}

export function newCell(): NotebookCell {
  return { id: crypto.randomUUID(), sql: "", viz: { kind: "table" } };
}

export function readNotebook(): NotebookCell[] {
  try {
    const parsed: unknown = JSON.parse(localStorage.getItem(userKey(NOTEBOOK_KEY)) ?? "[]");
    return Array.isArray(parsed) ? parsed.filter(isCell).slice(0, MAX_CELLS) : [];
  } catch {
    return [];
  }
}

export function writeNotebook(cells: NotebookCell[]): void {
  try {
    localStorage.setItem(userKey(NOTEBOOK_KEY), JSON.stringify(cells.slice(0, MAX_CELLS)));
  } catch {
    // localStorage indisponible : le carnet n'est pas conservé, l'exécution continue.
  }
}

function toNumber(v: unknown): number | null {
  if (v === null || v === undefined || v === "") return null;
  const n = Number(v);
  return Number.isFinite(n) ? n : null;
}

/** Option ECharts d'une cellule ; null quand il n'y a rien à tracer. */
export function notebookChartOption(
  result: { columns: string[]; rows: unknown[][] },
  viz: NotebookViz,
): EChartsOption | null {
  if (viz.kind === "table") return null;
  const xi = viz.x ? result.columns.indexOf(viz.x) : 0;
  const yi = viz.y
    ? result.columns.indexOf(viz.y)
    : result.columns.findIndex(
        (_, i) => i !== xi && result.rows.some((r) => toNumber(r[i]) !== null),
      );
  if (xi < 0 || yi < 0) return null;
  return {
    tooltip: { trigger: "axis" },
    xAxis: { type: "category", data: result.rows.map((r) => String(r[xi] ?? "")) },
    yAxis: { type: "value" },
    series: [
      { type: viz.kind, name: result.columns[yi], data: result.rows.map((r) => toNumber(r[yi])) },
    ],
  };
}
