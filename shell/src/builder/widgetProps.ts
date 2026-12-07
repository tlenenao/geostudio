// SPDX-License-Identifier: Apache-2.0
// SHELL-10 : props d'un widget natif, dérivées du schéma publié par le cœur (WidgetPropsCatalog).
// Les liaisons {"$expr"} sont résolues par WidgetHost avant le rendu : le composant reçoit la valeur.
import type { components } from "../api/generated/core-schema";

type Catalog = components["schemas"]["WidgetPropsCatalog"];
type Binding = components["schemas"]["ExprBinding"];
type Resolved<T> = { [K in keyof T]: Exclude<T[K], Binding> };

export type WidgetPropsType = keyof Catalog;
export type WidgetPropsOf<T extends WidgetPropsType> = Resolved<NonNullable<Catalog[T]>> &
  Record<string, unknown>;
