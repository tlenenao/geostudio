// SPDX-License-Identifier: Apache-2.0
// Protocole postMessage v1 entre le shell et la sandbox d'une extension (D6, ADR 0031).
// Gelé avec le contrat DOM v1 : tout ajout est additif, tout retrait passe par une v2.
// P08 : protocole v2 (contrat DOM v2, `sdkVersion: 2`), servi en parallèle. Négocié par l'enveloppe
// de l'init (`gs: 2`) ; le salut du pont, émis avant l'init, reste en enveloppe 1. v2 = v1 +
// `crossFilter` dans l'état + messages `setSelection`/`clearSelection` de la frame.
import type { ExtensionManifest } from "../../api/types";
import { isCrossFilterValue, type CrossFilterValue } from "../AnalyticsContext";

export const SANDBOX_PROTOCOL = 1;
export const SANDBOX_PROTOCOL_V2 = 2;
export type SandboxProtocol = typeof SANDBOX_PROTOCOL | typeof SANDBOX_PROTOCOL_V2;

/** Protocole d'une extension : celui de son contrat DOM (absent ou inconnu = v1 gelé). */
export function sandboxProtocol(m: { sdkVersion?: number }): SandboxProtocol {
  return m.sdkVersion === SANDBOX_PROTOCOL_V2 ? SANDBOX_PROTOCOL_V2 : SANDBOX_PROTOCOL;
}
export const SANDBOX_FRAME_PATH = "sandbox/frame.html";

/** Contrat CSS public du SDK (T12) : les seules variables `--gs-*` garanties aux extensions, de
 *  confiance (héritées à travers le shadow DOM) comme isolées (relayées à la frame : les variables
 *  ne traversent pas une iframe, le pont les repose sur son `:root`). Versionné avec le contrat DOM
 *  (`SDK_VERSION`) : ajout seulement, tout retrait ou changement de sens ouvre une v2. Documenté
 *  dans docs/guides/2026-07-13-ecrire-un-widget-web-component.md. cssContract.test.ts vérifie la parité
 *  avec `CSS_VARS` de bridge.js, avec resolved.json (tout jeton est classé) et avec le guide. */
export const SANDBOX_CSS_VARS = [
  // Thème d'app de l'auteur (historique) ; --gs-color-* = alias dépréciés.
  "--gs-color-primary",
  "--gs-color-background",
  "--gs-color-surface",
  "--gs-color-text",
  "--gs-color-muted",
  "--gs-color-border",
  "--gs-font",
  "--gs-radius",
  "--gs-space",
  // Couleurs sémantiques (look, ambiance, marque du tenant, thème d'app).
  "--gs-background",
  "--gs-surface",
  "--gs-raised",
  "--gs-sunken",
  "--gs-ink",
  "--gs-ink-2",
  "--gs-ink-3",
  "--gs-rule",
  "--gs-rule-2",
  "--gs-control",
  "--gs-accent",
  "--gs-accent-soft",
  "--gs-accent-ink",
  "--gs-on-accent",
  "--gs-focus",
  "--gs-ai",
  "--gs-ai-soft",
  "--gs-ok",
  "--gs-ok-soft",
  "--gs-warn",
  "--gs-warn-soft",
  "--gs-danger",
  "--gs-danger-soft",
  "--gs-on-danger",
  "--gs-primary",
  "--gs-text",
  "--gs-muted",
  "--gs-border",
  // Forme : rayons, ombres, polices.
  "--gs-radius-sm",
  "--gs-radius-md",
  "--gs-radius-lg",
  "--gs-radius-pill",
  "--gs-shadow-sm",
  "--gs-shadow-md",
  "--gs-shadow-lg",
  "--gs-font-ui",
  "--gs-font-display",
  "--gs-font-mono",
] as const;

export type FrameManifest = {
  moduleUrl: string;
  integrity: string | null;
  tag: string;
  events: string[];
  actions: string[];
  connectHosts: string[];
  imgHosts: string[];
};

export type FrameState = {
  props: Record<string, unknown>;
  data?: unknown;
  user?: { name: string };
  variables: Record<string, unknown>;
  theme?: unknown;
  /** Valeurs résolues des variables de SANDBOX_CSS_VARS (additif, protocole v1). */
  cssVars?: Record<string, string>;
  mode: "edit" | "preview" | "runtime";
  breakpoint?: string;
  /** v2 seulement : filtrage croisé courant, déjà soumis à `selection.consumes`. */
  crossFilter?: unknown;
};

export type ParentMessage =
  | { gs: SandboxProtocol; type: "init"; manifest: FrameManifest; state: FrameState }
  | { gs: SandboxProtocol; type: "state"; state: FrameState }
  | { gs: SandboxProtocol; type: "action"; name: string; payload?: unknown };

export type FrameMessage =
  | { gs: 1; type: "hello" }
  | { gs: SandboxProtocol; type: "mounted" }
  | { gs: SandboxProtocol; type: "error"; message: string }
  | { gs: SandboxProtocol; type: "event"; name: string; detail?: unknown }
  | { gs: SandboxProtocol; type: "setVariable"; name: string; value: unknown }
  | { gs: SandboxProtocol; type: "setFilter"; sourceId: string; query: Record<string, unknown> }
  | { gs: SandboxProtocol; type: "navigate"; pageId: string }
  | {
      gs: 2;
      type: "setSelection";
      datasetId: string;
      field: string;
      value: CrossFilterValue;
    }
  | { gs: 2; type: "clearSelection"; datasetId: string };

const isRecord = (v: unknown): v is Record<string, unknown> =>
  typeof v === "object" && v !== null && !Array.isArray(v);

export function parseFrameMessage(
  data: unknown,
  manifest: { events?: readonly string[] },
  protocol: SandboxProtocol = SANDBOX_PROTOCOL,
): FrameMessage | null {
  if (!isRecord(data)) return null;
  if (data.type === "hello") return data.gs === SANDBOX_PROTOCOL ? { gs: 1, type: "hello" } : null;
  if (data.gs !== protocol) return null;
  const gs = protocol;
  switch (data.type) {
    case "mounted":
      return { gs, type: "mounted" };
    case "error":
      return typeof data.message === "string" ? { gs, type: "error", message: data.message } : null;
    case "event":
      return typeof data.name === "string" && (manifest.events ?? []).includes(data.name)
        ? { gs, type: "event", name: data.name, detail: data.detail }
        : null;
    case "setVariable":
      return typeof data.name === "string"
        ? { gs, type: "setVariable", name: data.name, value: data.value }
        : null;
    case "setFilter":
      return typeof data.sourceId === "string" && isRecord(data.query)
        ? { gs, type: "setFilter", sourceId: data.sourceId, query: data.query }
        : null;
    case "navigate":
      return typeof data.pageId === "string" ? { gs, type: "navigate", pageId: data.pageId } : null;
  }
  if (gs !== SANDBOX_PROTOCOL_V2 || typeof data.datasetId !== "string") return null;
  switch (data.type) {
    case "setSelection":
      return typeof data.field === "string" && isCrossFilterValue(data.value)
        ? {
            gs,
            type: "setSelection",
            datasetId: data.datasetId,
            field: data.field,
            value: data.value,
          }
        : null;
    case "clearSelection":
      return { gs, type: "clearSelection", datasetId: data.datasetId };
    default:
      return null;
  }
}

export function frameManifest(m: ExtensionManifest): FrameManifest {
  return {
    moduleUrl: m.moduleUrl,
    integrity: m.integrity ?? null,
    tag: m.tag,
    events: [...(m.events ?? [])],
    actions: [...(m.actions ?? [])],
    connectHosts: [...(m.connectHosts ?? [])],
    imgHosts: [...(m.imgHosts ?? [])],
  };
}

/** CSP posée par bridge.js avant le chargement du module (doit rester identique à `csp()` du pont). */
export function sandboxCsp(m: FrameManifest): string {
  const connect = m.connectHosts.length ? m.connectHosts.join(" ") : "'none'";
  const img = m.imgHosts.length ? ` ${m.imgHosts.join(" ")}` : "";
  return (
    `default-src 'none'; script-src ${new URL(m.moduleUrl).origin}; connect-src ${connect}; ` +
    `img-src data: blob:${img}; style-src 'unsafe-inline'; font-src data:; base-uri 'none'; ` +
    `form-action 'none'`
  );
}
