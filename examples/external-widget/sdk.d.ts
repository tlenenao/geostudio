// SPDX-License-Identifier: Apache-2.0
// Contrat DOM v1 d'un widget GeoStudio — GELÉ depuis la 1.0-rc (ADR 0031), événement `gs:ready` inclus. Identique en sandbox iframe et en mode de confiance.

export interface DataSourceState {
  loading: boolean;
  error: boolean;
  /** Enregistrements de la source référencée par `props.dataSourceId`. */
  records: Array<{ id?: string | number; properties: Record<string, unknown> }>;
  [key: string]: unknown;
}

export type GsMode = "edit" | "preview" | "runtime";

export interface GeoStudioWidgetElement extends HTMLElement {
  props: Record<string, unknown>;
  data?: DataSourceState;
  user?: { name: string };
  navigate?: (pageId: string) => void;
  /** v1 : variables d'app courantes (lecture). */
  variables: Record<string, unknown>;
  theme?: unknown;
  mode: GsMode;
  breakpoint?: string;
  sdkVersion: 1;
  /** v1 : écrit une variable d'app existante ; inerte en mode `edit`. */
  setVariable(name: string, value: unknown): void;
  /** v1 : pose le filtre d'une source de données ; inerte en mode `edit`. */
  setFilter(sourceId: string, query: Record<string, unknown>): void;
}

/** Émis une fois sur l'élément quand les propriétés ci-dessus sont posées. */
export type GsReadyEvent = CustomEvent<{ sdkVersion: 1 }>;
