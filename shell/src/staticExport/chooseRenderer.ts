// SPDX-License-Identifier: Apache-2.0
// Bascule de l'export statique (ADR 0042 § 6, amendement du 2026-12-22) : `renderDocument` (DOM,
// sans React) seulement si le document n'utilise rien que ce renderer ne sait pas rendre ; sinon
// `AppRenderer`, inchangé. Décision pure, prise avant tout rendu : jamais de repli silencieux.
import type { AppConfig, ItemClient } from "../api/types";
import { hasExprBinding } from "../builder/exprBindings";
import { themeToCssVars, themeToShellTokens } from "../builder/theme";
import { getLocale } from "../i18n";
import { DOM_MANIFESTS } from "../renderers/dom/manifests";
import { DOM_SUBSET, renderDocument, type DomSourceState } from "../renderers/dom/renderDocument";

export type ExportRenderer = "dom" | "react";

export function chooseRenderer(config: AppConfig, connected: boolean): ExportRenderer {
  // Connecté : données vivantes et pagination serveur, que le DOM statique ne rend pas.
  if (connected) return "react";
  const pages = config.pages ?? [];
  // Navigation (plusieurs pages, récit) et comportement (variables, messages, cross-filter)
  // n'existent que dans AppRenderer.
  if (pages.length > 1 || config.navigationMode === "story") return "react";
  if (config.variables?.length || config.messages?.length || config.interactions === "auto")
    return "react";
  const items = pages[0]?.layout.items ?? config.layout.items;
  for (const item of items) {
    const manifest = DOM_MANIFESTS[item.widget];
    if (!DOM_SUBSET.includes(item.widget) || !manifest || manifest.capabilities.effects.length)
      return "react";
    // P06 : la carte React lit toute la collection par URL (jeton de partage), le DOM ne dessine
    // que les lignes chargées ; le graphique suit la même bascule tant que l'export n'en décide
    // pas autrement (P07).
    if (item.widget === "map" || item.widget === "chart") return "react";
    // Visibilité conditionnelle et liaisons CEL sont évaluées par WidgetHost ; renderDocument
    // lirait les props brutes et afficherait un widget masqué ou « [object Object] ».
    if (item.visibleWhen || hasExprBinding(item.props)) return "react";
    if (item.widget === "table") {
      // La table DOM n'a pas de pagination : au-delà d'une page, des lignes seraient perdues.
      const source = config.dataSources.find((s) => s.id === item.props?.dataSourceId);
      const rows = (source?.query.records as unknown[] | undefined)?.length ?? 0;
      if (rows > (Number(item.props?.pageSize) || 10)) return "react";
    }
  }
  return "dom";
}

/** Rendu DOM d'un document admis par `chooseRenderer` : sources lues une fois, thème appliqué. */
export async function renderDomExport(
  container: HTMLElement,
  config: AppConfig,
  client: Pick<ItemClient, "queryDataSource">,
): Promise<void> {
  const data: Record<string, DomSourceState> = {};
  await Promise.all(
    config.dataSources.map(async (source) => {
      try {
        data[source.id] = { records: await client.queryDataSource(source), total: null };
      } catch {
        // Même message d'erreur que le widget React, par source.
        data[source.id] = { records: [], error: true };
      }
    }),
  );
  const style = { ...themeToShellTokens(config.theme), ...themeToCssVars(config.theme) };
  for (const [name, value] of Object.entries(style))
    container.style.setProperty(name, String(value));
  renderDocument(container, config, { manifests: DOM_MANIFESTS, data, locale: getLocale() });
}
