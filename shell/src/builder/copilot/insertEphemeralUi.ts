// SPDX-License-Identifier: Apache-2.0
// ADR 0043 § 5 : « Insérer dans l'app » (builder). Fusion pure du document éphémère dans la page
// active ; l'appelant l'applique par un seul `setDraft` (une étape annulable, SP-19), rien n'est
// écrit en base avant l'enregistrement habituel.
import type { AppConfig, WidgetItem } from "../../api/types";
import { nextFreePosition, nextOrdinal } from "../grid";
import { getPageLayout, getPages, setPageLayout } from "../pages";

type WithId = { id: string };

/** Ajoute les entrées absentes ; une entrée de même id identique est partagée, différente =
 * conflit (`null`) : les widgets insérés la référencent, la renommer changerait leur sens. */
// ponytail: égalité par JSON.stringify (ordre des clés compris) ; un faux conflit refuse
// l'insertion, jamais ne l'altère.
function mergeById<T extends WithId>(current: T[], added: T[]): T[] | null {
  const byId = new Map(current.map((x) => [x.id, x]));
  const out = [...current];
  for (const x of added) {
    const existing = byId.get(x.id);
    if (!existing) out.push(x);
    else if (JSON.stringify(existing) !== JSON.stringify(x)) return null;
  }
  return out;
}

/** Ids de tout nœud `widget`, imbriqués compris (onglets, tiroirs). */
function widgetIds(node: unknown, out: string[] = []): string[] {
  if (Array.isArray(node)) node.forEach((v) => widgetIds(v, out));
  else if (typeof node === "object" && node !== null) {
    const n = node as Record<string, unknown>;
    if (typeof n.widget === "string" && typeof n.id === "string") out.push(n.id);
    Object.values(n).forEach((v) => widgetIds(v, out));
  }
  return out;
}

/** Config avec les widgets du document empilés sous ceux de la page, ou `null` si un id entre en
 * conflit (widget déjà présent, source/variable/message de même id mais différent). */
export function insertEphemeralUi(
  config: AppConfig,
  doc: AppConfig,
  pageId: string,
): AppConfig | null {
  const dataSources = mergeById(config.dataSources, doc.dataSources ?? []);
  const variables = mergeById(config.variables ?? [], doc.variables ?? []);
  const messages = mergeById(config.messages ?? [], doc.messages ?? []);
  if (!dataSources || !variables || !messages) return null;
  const taken = new Set(widgetIds(getPages(config).map((p) => p.layout)));
  if (widgetIds(doc.layout).some((id) => taken.has(id))) return null;

  const layout = getPageLayout(config, pageId);
  const dy = nextFreePosition(layout.items).y;
  const items = doc.layout.items.reduce<WidgetItem[]>(
    (acc, item) => [
      ...acc,
      // Positions responsives du document ignorées : elles visaient une page vide.
      { ...item, y: item.y + dy, layouts: undefined, ordinal: nextOrdinal(acc, item.widget) },
    ],
    layout.items,
  );
  return setPageLayout(
    {
      ...config,
      dataSources,
      messages,
      ...(variables.length > 0 ? { variables } : {}),
    },
    pageId,
    { ...layout, items },
  );
}
