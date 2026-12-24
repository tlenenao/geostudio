// SPDX-License-Identifier: Apache-2.0
// Enregistrement ECharts sans React : partagé par le wrapper `EChart` et le renderer DOM
// (ADR 0042 § 8, P06), pour que les deux rendent les mêmes familles de graphiques.
import * as echarts from "echarts/core";
import {
  BarChart,
  LineChart,
  PieChart,
  ScatterChart,
  RadarChart,
  HeatmapChart,
  GaugeChart,
  BoxplotChart,
  CandlestickChart,
  FunnelChart,
  SankeyChart,
  TreemapChart,
  SunburstChart,
} from "echarts/charts";
import {
  TooltipComponent,
  LegendComponent,
  GridComponent,
  DataZoomComponent,
  VisualMapComponent,
  TitleComponent,
  ToolboxComponent,
  PolarComponent,
  DatasetComponent,
  MarkLineComponent,
  MarkAreaComponent,
  AriaComponent,
} from "echarts/components";
import { CanvasRenderer } from "echarts/renderers";

// Register a broad set once so the config-driven Chart widget (and the raw
// "advanced option" escape hatch) can reach most panel families.
echarts.use([
  BarChart,
  LineChart,
  PieChart,
  ScatterChart,
  RadarChart,
  HeatmapChart,
  GaugeChart,
  BoxplotChart,
  CandlestickChart,
  FunnelChart,
  SankeyChart,
  TreemapChart,
  SunburstChart,
  TooltipComponent,
  LegendComponent,
  GridComponent,
  DataZoomComponent,
  VisualMapComponent,
  TitleComponent,
  ToolboxComponent,
  PolarComponent,
  DatasetComponent,
  MarkLineComponent,
  MarkAreaComponent,
  AriaComponent,
  CanvasRenderer,
]);

export { echarts };
