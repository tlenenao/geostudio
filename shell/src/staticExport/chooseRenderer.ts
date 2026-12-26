// SPDX-License-Identifier: Apache-2.0
// Bascule de l'export statique (ADR 0042 § 6, amendement du 2026-12-22) : `renderDocument` (DOM,
// sans React) seulement si le document n'utilise rien que ce renderer ne sait pas rendre ; sinon
// `AppRenderer`, inchangé. Décision pure, prise avant tout rendu : jamais de repli silencieux.
import type { AppConfig, DataSource, ItemClient } from "../api/types";
import { hasExprBinding } from "../builder/exprBindings";
import { appLookAttr, canvasLookAttrs, canvasStyle } from "../builder/theme";
import { getLocale } from "../i18n";
import { loadLook } from "../lib/theme";
import { DOM_MANIFESTS } from "../renderers/dom/manifests";
import { DOM_SUBSET, renderDocument, type DomSourceState } from "../renderers/dom/renderDocument";

export type ExportRenderer = "dom" | "react";

/** Source lue pour le renderer DOM ; `lake` (fraîcheur) n'est affiché que par WidgetHost. */
export type LiveSourceState = DomSourceState & { lake?: unknown };

export function chooseRenderer(config: AppConfig, connected: boolean): ExportRenderer {
  // Connecté : données vivantes et pagination serveur, que le DOM statique ne rend pas.
  if (connected) return "react";
  return decide(config, (source) => (source?.query.records as unknown[] | undefined)?.length ?? 0);
}

/**
 * Consommateurs vivants (P07 : intégration légère `/embed`, rendu de rapport `?exportRender=1`).
 * Sans `data` : décision structurelle, prise avant toute lecture. Avec `data` (sources lues une
 * fois par l'hôte) : la table doit tenir dans sa page et aucune source ne doit être tronquée.
 */
export function chooseLiveRenderer(
  config: AppConfig,
  data?: Record<string, LiveSourceState>,
): ExportRenderer {
  // Source rafraîchie ou en direct : AppRenderer la relit, le DOM figerait un instantané.
  if (config.dataSources.some((s) => s.refreshSeconds || s.live)) return "react";
  const states = Object.values(data ?? {});
  // Avis de fraîcheur lakehouse et pagination serveur : seulement dans AppRenderer.
  if (states.some((s) => s.lake || (s.total ?? 0) > s.records.length)) return "react";
  return decide(config, (source) => (source && data?.[source.id]?.records.length) || 0);
}

function decide(
  config: AppConfig,
  tableRows: (source: DataSource | undefined) => number,
): ExportRenderer {
  const pages = config.pages ?? [];
  // Navigation (plusieurs pages, récit) et comportement (variables, messages, cross-filter)
  // n'existent que dans AppRenderer.
  if (pages.length > 1 || config.navigationMode === "story") return "react";
  if (config.variables?.length || config.messages?.length || config.interactions === "auto")
    return "react";
  if (config.dataSources.some((s) => s.type === "analysis")) return "react"; // lue par DataContext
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
      const rows = tableRows(source);
      if (rows > (Number(item.props?.pageSize) || 10)) return "react";
    }
  }
  return "dom";
}

/** Sources lues une fois ; une source en erreur ne rejette pas (message du widget, par source). */
export async function loadDomSources(
  config: AppConfig,
  client: Pick<ItemClient, "queryDataSource" | "queryDataSourcePage">,
): Promise<Record<string, LiveSourceState>> {
  const data: Record<string, LiveSourceState> = {};
  await Promise.all(
    config.dataSources.map(async (source) => {
      try {
        // Même lecture que DataContext : la page porte le total et la fraîcheur.
        data[source.id] = client.queryDataSourcePage
          ? await client.queryDataSourcePage(source)
          : { records: await client.queryDataSource(source), total: null };
      } catch {
        data[source.id] = { records: [], error: true };
      }
    }),
  );
  return data;
}

/** Rendu DOM d'un document admis par `chooseRenderer` : sources lues une fois, thème appliqué. */
export async function renderDomExport(
  container: HTMLElement,
  config: AppConfig,
  client: Pick<ItemClient, "queryDataSource" | "queryDataSourcePage">,
): Promise<void> {
  await applyDomDocument(container, config, await loadDomSources(config, client));
}

/** Thème (ou look propre à l'app, comme AppRenderer) posé sur le conteneur, puis rendu par
 *  `renderDocument`. Résout quand la feuille du look est chargée (la capture d'un rapport
 *  l'attend) ; échec de chargement : le conteneur garde le look de la page. */
export async function applyDomDocument(
  container: HTMLElement,
  config: AppConfig,
  data: Record<string, DomSourceState>,
  { grid = false }: { grid?: boolean } = {},
): Promise<void> {
  const look = appLookAttr(config.look);
  const style = canvasStyle(config.theme, look !== null);
  // setProperty attend le nom CSS : `fontFamily` (objet React) → `font-family`.
  for (const [name, value] of Object.entries(style))
    container.style.setProperty(
      name.replace(/[A-Z]/g, (c) => `-${c.toLowerCase()}`),
      String(value),
    );
  renderDocument(container, config, {
    manifests: DOM_MANIFESTS,
    data,
    locale: getLocale(),
    grid,
  });
  if (look && (await loadLook(look)))
    // Relu : la marque de l'organisation a pu arriver pendant ce chargement.
    for (const [name, value] of Object.entries(canvasLookAttrs(appLookAttr(config.look) ?? look)))
      container.setAttribute(name, value);
}
