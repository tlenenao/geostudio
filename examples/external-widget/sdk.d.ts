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

/** Valeur de sélection : égalité, appartenance (liste) ou intervalle. */
export type GsSelectionValue = string | string[] | { from: string; to: string };

/** Entrée du filtrage croisé : une par jeu de données ET par widget émetteur. */
export interface GsCrossFilterEntry {
  field: string;
  value: GsSelectionValue;
  originSourceId: string;
  geometry?: Record<string, unknown> | null;
}

/**
 * Contrat DOM v2 (manifeste `sdkVersion: 2`), servi en parallèle du v1 gelé. Le manifeste déclare
 * `capabilities.selection` ({ emits, consumes }, fermé par défaut) et, au besoin, le payload typé
 * d'un événement ou d'une action (`eventPayloads`/`actionPayloads`, validés par l'hôte).
 */
export interface GeoStudioWidgetElementV2 extends Omit<
  GeoStudioWidgetElement,
  "sdkVersion"
> {
  sdkVersion: 2;
  /** Filtrage croisé courant, par jeu de données puis par émetteur ; `{}` sans `consumes`. */
  crossFilter: Record<string, Record<string, GsCrossFilterEntry>>;
  /** Sélection de CE widget sur un jeu de données ; inerte en `edit` ou sans `emits`. */
  setSelection(datasetId: string, field: string, value: GsSelectionValue): void;
  /** Retire la sélection de CE widget sur un jeu de données. */
  clearSelection(datasetId: string): void;
}

/** Émis une fois sur un élément v2. */
export type GsReadyEventV2 = CustomEvent<{ sdkVersion: 2 }>;
