// SPDX-License-Identifier: Apache-2.0
// B06 (spec C0 § 6) : manifestes de composant v2 lus par WidgetHost, derrière AppRenderer.
// Hors provider (WidgetHost monté seul, tests) : aucun manifeste, comportement historique.
import { createContext, useContext, type ReactNode } from "react";
import type { components } from "../api/generated/core-schema";

type ComponentManifest = components["schemas"]["ComponentManifest"];
import { useWidgetManifests } from "../api/domains/items.hooks";
import { resolveExprBindings } from "./exprBindings";
import type { ExprContext } from "./expr";

const NONE: Record<string, ComponentManifest> = {};

export const WidgetManifestsContext = createContext<Record<string, ComponentManifest>>(NONE);

export function WidgetManifestsProvider({ children }: { children: ReactNode }) {
  const { data } = useWidgetManifests();
  return (
    <WidgetManifestsContext.Provider value={data ?? NONE}>
      {children}
    </WidgetManifestsContext.Provider>
  );
}

export function useWidgetManifest(type: string): ComponentManifest | undefined {
  return useContext(WidgetManifestsContext)[type];
}

/** Liaisons CEL des props ; une prop `x-bindable: false` du manifeste reste brute (D13). */
export function resolveWidgetProps(
  props: Record<string, unknown>,
  ctx: ExprContext,
  manifest: ComponentManifest | undefined,
): Record<string, unknown> {
  const schema = manifest?.props.properties as
    Record<string, { "x-bindable"?: boolean } | undefined> | undefined;
  const out: Record<string, unknown> = {};
  for (const [k, v] of Object.entries(props)) {
    out[k] = schema?.[k]?.["x-bindable"] === false ? v : resolveExprBindings(v, ctx);
  }
  return out;
}
