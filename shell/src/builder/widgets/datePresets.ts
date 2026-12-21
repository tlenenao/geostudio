// SPDX-License-Identifier: Apache-2.0
// UX-14 : plages usuelles du décideur, en dates locales (le filtre de période manipule des jours).
export type DatePreset = "last7" | "last30" | "monthToDate" | "yearToDate";
export const DATE_PRESETS: DatePreset[] = ["last7", "last30", "monthToDate", "yearToDate"];

const iso = (d: Date) =>
  `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;

export function presetRange(preset: DatePreset, today: Date): { from: string; to: string } {
  const y = today.getFullYear();
  const m = today.getMonth();
  const d = today.getDate();
  const from = {
    last7: new Date(y, m, d - 6),
    last30: new Date(y, m, d - 29),
    monthToDate: new Date(y, m, 1),
    yearToDate: new Date(y, 0, 1),
  }[preset];
  return { from: iso(from), to: iso(today) };
}
