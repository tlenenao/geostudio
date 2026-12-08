// SPDX-License-Identifier: Apache-2.0
// Protocole postMessage v1 entre le shell et la sandbox d'une extension (D6, ADR 0031).
// Gelé avec le contrat DOM v1 : tout ajout est additif, tout retrait passe par une v2.
import type { ExtensionManifest } from "../../api/types";

export const SANDBOX_PROTOCOL = 1;
export const SANDBOX_FRAME_PATH = "sandbox/frame.html";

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
  mode: "edit" | "preview" | "runtime";
  breakpoint?: string;
};

export type ParentMessage =
  | { gs: 1; type: "init"; manifest: FrameManifest; state: FrameState }
  | { gs: 1; type: "state"; state: FrameState }
  | { gs: 1; type: "action"; name: string; payload?: unknown };

export type FrameMessage =
  | { gs: 1; type: "hello" }
  | { gs: 1; type: "mounted" }
  | { gs: 1; type: "error"; message: string }
  | { gs: 1; type: "event"; name: string; detail?: unknown }
  | { gs: 1; type: "setVariable"; name: string; value: unknown }
  | { gs: 1; type: "setFilter"; sourceId: string; query: Record<string, unknown> }
  | { gs: 1; type: "navigate"; pageId: string };

const isRecord = (v: unknown): v is Record<string, unknown> =>
  typeof v === "object" && v !== null && !Array.isArray(v);

export function parseFrameMessage(
  data: unknown,
  manifest: { events?: readonly string[] },
): FrameMessage | null {
  if (!isRecord(data) || data.gs !== SANDBOX_PROTOCOL) return null;
  switch (data.type) {
    case "hello":
    case "mounted":
      return { gs: 1, type: data.type };
    case "error":
      return typeof data.message === "string"
        ? { gs: 1, type: "error", message: data.message }
        : null;
    case "event":
      return typeof data.name === "string" && (manifest.events ?? []).includes(data.name)
        ? { gs: 1, type: "event", name: data.name, detail: data.detail }
        : null;
    case "setVariable":
      return typeof data.name === "string"
        ? { gs: 1, type: "setVariable", name: data.name, value: data.value }
        : null;
    case "setFilter":
      return typeof data.sourceId === "string" && isRecord(data.query)
        ? { gs: 1, type: "setFilter", sourceId: data.sourceId, query: data.query }
        : null;
    case "navigate":
      return typeof data.pageId === "string"
        ? { gs: 1, type: "navigate", pageId: data.pageId }
        : null;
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
