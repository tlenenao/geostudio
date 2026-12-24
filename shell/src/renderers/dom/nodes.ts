// SPDX-License-Identifier: Apache-2.0
// Fabriques de nœuds du renderer DOM : texte par `textContent` seulement.
import type { DomSourceState } from "./renderDocument";
import { t } from "../../i18n";
import "../../i18n/domains/widgets";

export function el<K extends keyof HTMLElementTagNameMap>(
  tag: K,
  text?: string,
): HTMLElementTagNameMap[K] {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  return node;
}

export function status(text: string): HTMLElement {
  const p = el("p", text);
  p.setAttribute("role", "status");
  return p;
}

// Avis d'échantillon (`SampleBadge`) : total serveur au-delà des lignes chargées.
export function sampled(data: DomSourceState | undefined): HTMLElement[] {
  if (data?.total == null || data.total <= data.records.length) return [];
  return [status(t("widgetData.sampled", { count: data.records.length, total: data.total }))];
}
