// SPDX-License-Identifier: Apache-2.0
// Éditions pures du brouillon d'app qui purgent aussi les messages câblés devenus orphelins.
import type { AppConfig } from "../api/types";
import { pruneMessagesForIds } from "./actionMessages";
import { getPages } from "./pages";

type Page = ReturnType<typeof getPages>[number];

// P10.07 : une page retirée emporte ses widgets — leurs messages câblés sont purgés.
export function withPages(d: AppConfig, nextPages: Page[]): AppConfig {
  const kept = new Set(nextPages.map((p) => p.id));
  const removedIds = getPages(d)
    .filter((p) => !kept.has(p.id))
    .flatMap((p) => p.layout.items.map((i) => i.id));
  return {
    ...d,
    pages: nextPages,
    layout: nextPages[0]?.layout ?? d.layout,
    messages: pruneMessagesForIds(d.messages, removedIds),
  };
}

// Une variable retirée emporte les messages qui la référencent.
export function withVariables(d: AppConfig, variables: AppConfig["variables"]): AppConfig {
  const before = new Set((d.variables ?? []).map((v) => v.id));
  const after = new Set((variables ?? []).map((v) => v.id));
  const removedIds = [...before].filter((id) => !after.has(id)).map((id) => `var:${id}`);
  return { ...d, variables, messages: pruneMessagesForIds(d.messages, removedIds) };
}
