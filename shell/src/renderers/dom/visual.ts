// SPDX-License-Identifier: Apache-2.0
// Graphique et carte du renderer DOM (P06, ADR 0042 § 8), sans React : même option ECharts et
// même arbre d'accessibilité que les widgets React ; tracés chargés à la demande.
import { chartTable, seriesList } from "../../builder/chartTable";
import { buildOption, type ChartProps } from "../../builder/widgets/chartOption";
import { t } from "../../i18n";
import "../../i18n/domains/widgets";
import { el, sampled } from "./nodes";
import type { DomSourceState } from "./renderDocument";

type Props = Record<string, unknown>;

let surfaceSeq = 0;
// Bibliothèques de tracé chargées une fois, à la première surface.
let echartsModule: Promise<typeof import("../../builder/echartsSetup")> | undefined;
let mapModule: Promise<typeof import("./mapSurface")> | undefined;

// Graphique (P06) : même option que le widget React (`buildOption`), même surface nommée et même
// alternative en tableau que `EChart` ; le tracé ECharts est chargé à la demande.
export function renderChart(props: Props, data: DomSourceState): HTMLElement {
  const option = buildOption(props as ChartProps, data.records);
  const series = seriesList(option);
  const root = el("div");
  const surface = el("div");
  surface.setAttribute("role", "img");
  surface.setAttribute(
    "aria-label",
    t("echart.ariaLabel", { type: series[0]?.type ?? "", count: series.length }),
  );
  root.append(surface);
  const table = chartTable(option);
  if (table) {
    const panel = el("div");
    panel.id = `gs-dom-chart-table-${++surfaceSeq}`;
    panel.hidden = true;
    const toggle = el("button", t("echart.showTable"));
    toggle.type = "button";
    toggle.setAttribute("aria-expanded", "false");
    toggle.setAttribute("aria-controls", panel.id);
    toggle.addEventListener("click", () => {
      const open = panel.hidden;
      panel.hidden = !open;
      toggle.setAttribute("aria-expanded", String(open));
      toggle.textContent = t(open ? "echart.hideTable" : "echart.showTable");
      panel.replaceChildren();
      if (!open) return;
      const tbl = el("table");
      tbl.append(el("caption", t("echart.tableCaption")));
      const head = el("tr");
      for (const h of table.head) {
        const th = el("th", h);
        th.scope = "col";
        head.append(th);
      }
      tbl.append(el("thead"));
      tbl.tHead!.append(head);
      const body = el("tbody");
      for (const r of table.rows) {
        const row = el("tr");
        const th = el("th", r[0]);
        th.scope = "row";
        row.append(th, ...r.slice(1).map((c) => el("td", c)));
        body.append(row);
      }
      tbl.append(body);
      panel.append(tbl);
    });
    const wrap = el("div");
    wrap.append(toggle, panel);
    root.append(wrap);
  }
  root.append(...sampled(data));
  // ponytail: pas d'API de démontage ; l'instance est libérée quand la surface quitte le DOM
  // (observateur de taille), suffisant pour un hôte qui rend une fois.
  void (echartsModule ??= import("../../builder/echartsSetup")).then(({ echarts }) => {
    const chart = echarts.init(surface);
    // AUD-114 : mêmes réglages qu'`EChart` (description générée, motifs).
    chart.setOption({ aria: { enabled: true, decal: { show: true } }, ...option }, true);
    const ro = new ResizeObserver(() => {
      if (surface.isConnected) return chart.resize();
      ro.disconnect();
      chart.dispose();
    });
    ro.observe(surface);
  });
  return root;
}

// Carte (P06) : surface MapLibre chargée à la demande, légende et avis comme le widget React.
export function renderMap(props: Props, data: DomSourceState | undefined): HTMLElement {
  const root = el("div");
  if (data?.error) {
    root.append(el("p", t("common.dataError")));
    return root;
  }
  const surface = el("div");
  root.append(surface);
  if (data) {
    // Légende de `MapLegend` : la couche des données de la source.
    const legend = el("ul");
    legend.append(el("li", t("widgetMap.layerTitle")));
    root.append(legend, ...sampled(data));
  }
  const records = data?.records ?? [];
  void (mapModule ??= import("./mapSurface")).then(({ mountMap }) =>
    mountMap(surface, props, records),
  );
  return root;
}
