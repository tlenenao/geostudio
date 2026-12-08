// SPDX-License-Identifier: Apache-2.0
// Hôte parent de la sandbox des extensions (D6, GEO-20, ADR 0031). Chargé à la demande par
// registerExtensionWidget : ne rien importer d'ici depuis le chunk initial.
import { useEffect, useRef, useState } from "react";
import type { ExtensionManifest, Variable } from "../../api/types";
import { t } from "../../i18n";
import "../../i18n/domains/widgets";
import { useDataStates } from "../DataContext";
import type { WidgetContext } from "../registry";
import { useVariableDefs } from "../VariablesContext";
import { frameManifest, parseFrameMessage, SANDBOX_FRAME_PATH, type FrameState } from "./protocol";

const FRAME_URL = `${import.meta.env.BASE_URL}${SANDBOX_FRAME_PATH}`;
/** Délai de garde entre l'init et le montage de l'élément (module lent, tag jamais défini). */
export const MOUNT_TIMEOUT_MS = 15_000;

/** État servi à la sandbox : JSON pur (aucune fonction, aucun jeton ne traverse le canal). */
export function toFrameState(props: Record<string, unknown>, ctx: WidgetContext): FrameState {
  return JSON.parse(
    JSON.stringify({
      props,
      data: ctx.data,
      user: ctx.user,
      variables: ctx.variables ?? {},
      theme: ctx.theme,
      mode: ctx.mode,
      breakpoint: ctx.breakpoint,
    }),
  ) as FrameState;
}

const isPlainObject = (v: unknown) => typeof v === "object" && v !== null && !Array.isArray(v);

/** Valeur compatible avec le type déclaré de la variable (non typée : toute valeur JSON). */
function fitsType(def: Variable | undefined, value: unknown): boolean {
  if (value === null || !def?.type) return true;
  switch (def.type) {
    case "string":
    case "date":
      return typeof value === "string";
    case "number":
      return typeof value === "number" && Number.isFinite(value);
    case "bool":
      return typeof value === "boolean";
    case "record":
      return isPlainObject(value);
    case "list":
      return Array.isArray(value);
  }
}

function reject(reason: string) {
  if (import.meta.env.DEV) console.warn(`extension sandbox: ignored ${reason}`);
}

/** D6 / GEO-20 : widget d'extension rendu dans une iframe d'origine opaque (ADR 0031). */
export function makeSandboxHost(manifest: ExtensionManifest) {
  const shape = frameManifest(manifest);
  return function SandboxHost({
    props,
    ctx,
  }: {
    props: Record<string, unknown>;
    ctx: WidgetContext;
  }) {
    const frameRef = useRef<HTMLIFrameElement>(null);
    const sourceIds = Object.keys(useDataStates());
    const variableDefs = useVariableDefs();
    // Le gestionnaire de messages lit toujours le contexte courant.
    const live = useRef({ props, ctx, sourceIds, variableDefs });
    live.current = { props, ctx, sourceIds, variableDefs };
    const initedRef = useRef(false);
    const mountTimer = useRef<ReturnType<typeof setTimeout>>(undefined);
    const [failed, setFailed] = useState(false);

    useEffect(() => {
      function onMessage(e: MessageEvent) {
        // Origine opaque ("null") : seule la fenêtre émettrice identifie l'iframe de CETTE instance ;
        // event.origin n'est jamais consulté.
        const win = frameRef.current?.contentWindow;
        if (!win || e.source !== win) return;
        const msg = parseFrameMessage(e.data, manifest);
        if (!msg) return reject("malformed message");
        const { ctx: c, sourceIds: sources, variableDefs: defs } = live.current;
        switch (msg.type) {
          case "hello":
            // Salut du pont (aussi après un rechargement de la frame) : init complet. Cible "*"
            // imposée par l'origine opaque : le message ne porte que FrameState (aucun jeton,
            // aucune URL authentifiée du cœur).
            initedRef.current = true;
            clearTimeout(mountTimer.current);
            mountTimer.current = setTimeout(() => setFailed(true), MOUNT_TIMEOUT_MS);
            win.postMessage(
              { gs: 1, type: "init", manifest: shape, state: toFrameState(live.current.props, c) },
              "*",
            );
            return;
          case "mounted":
            clearTimeout(mountTimer.current);
            return;
          case "error":
            setFailed(true);
            return;
          case "event":
            if (c.bus && c.widgetId) c.bus.emit(c.widgetId, msg.name, msg.detail);
            return;
        }
        // Écritures : inertes en édition (le builder n'est pas un runtime).
        if (c.mode === "edit") return;
        switch (msg.type) {
          case "setVariable": {
            const declared = c.variables !== undefined && msg.name in c.variables;
            const def = defs.find((d) => d.name === msg.name);
            if (!declared || !fitsType(def, msg.value)) return reject(`setVariable "${msg.name}"`);
            c.setVariable?.(msg.name, msg.value);
            return;
          }
          case "setFilter":
            if (!sources.includes(msg.sourceId)) return reject(`setFilter "${msg.sourceId}"`);
            c.setFilter?.(msg.sourceId, msg.query);
            return;
          case "navigate":
            if (!c.pages?.some((p) => p.id === msg.pageId)) {
              return reject(`navigate "${msg.pageId}"`);
            }
            c.navigate?.(msg.pageId);
            return;
        }
      }
      window.addEventListener("message", onMessage);
      return () => {
        window.removeEventListener("message", onMessage);
        clearTimeout(mountTimer.current);
      };
    }, []);

    useEffect(() => {
      const win = frameRef.current?.contentWindow;
      if (initedRef.current && win) {
        win.postMessage({ gs: 1, type: "state", state: toFrameState(props, ctx) }, "*");
      }
    });

    const { bus, widgetId } = ctx;
    useEffect(() => {
      if (!bus || !widgetId) return;
      const unregs = (manifest.actions ?? []).map((name) =>
        bus.register(widgetId, name, (payload) =>
          frameRef.current?.contentWindow?.postMessage(
            { gs: 1, type: "action", name, payload: JSON.parse(JSON.stringify(payload ?? null)) },
            "*",
          ),
        ),
      );
      return () => unregs.forEach((unreg) => unreg());
    }, [bus, widgetId]);

    if (failed) {
      return (
        <div className="flex h-full items-center justify-center bg-danger-soft text-xs text-danger">
          {t("extensionSandbox.unavailable")}
        </div>
      );
    }
    return (
      <iframe
        ref={frameRef}
        title={manifest.label}
        src={FRAME_URL}
        sandbox="allow-scripts"
        referrerPolicy="no-referrer"
        className="h-full w-full border-0"
      />
    );
  };
}
