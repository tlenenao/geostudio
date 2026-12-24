// SPDX-License-Identifier: Apache-2.0
// Hôte parent de la sandbox des extensions (D6, GEO-20, ADR 0031). Chargé à la demande par
// registerExtensionWidget : ne rien importer d'ici depuis le chunk initial.
import { useEffect, useRef, useState } from "react";
import type { ExtensionManifest, Variable } from "../../api/types";
import { t } from "../../i18n";
import "../../i18n/domains/widgets";
import { useAnalyticsContext, useClearCrossFilter, useSetCrossFilter } from "../AnalyticsContext";
import { useDataStates } from "../DataContext";
import type { WidgetContext } from "../registry";
import { useVariableDefs } from "../VariablesContext";
import {
  frameManifest,
  parseFrameMessage,
  SANDBOX_CSS_VARS,
  SANDBOX_FRAME_PATH,
  sandboxProtocol,
  type FrameState,
} from "./protocol";

const FRAME_URL = `${import.meta.env.BASE_URL}${SANDBOX_FRAME_PATH}`;
/** Délai de garde entre l'init et le montage de l'élément (module lent, tag jamais défini). */
export const MOUNT_TIMEOUT_MS = 15_000;

/** État servi à la sandbox : JSON pur (aucune fonction, aucun jeton ne traverse le canal). */
/** Débit maximal par instance et par type de message (`setVariable`, `setFilter`, `event`) ;
 *  au-delà : ignoré. `setFilter` déclenche des requêtes au cœur, `event` des actions du bus. */
export const FRAME_WRITES_MAX_PER_SECOND = 10;

/** Seuls ces champs de l'état de source atteignent la frame : ni URL du cœur, ni `resolvedSource`. */
function frameData(d: WidgetContext["data"]) {
  if (!d) return undefined;
  const { loading, error, records, total, stale } = d;
  return { loading, error, records, total, stale };
}

/** Valeurs résolues (look, thème de l'app, mode) des variables de la liste blanche, lues sur
 *  l'élément de l'iframe : elles héritent de la racine de la toile et du document. */
export function readCssVars(from: Element): Record<string, string> {
  const cs = getComputedStyle(from);
  const out: Record<string, string> = {};
  for (const name of SANDBOX_CSS_VARS) {
    const v = cs.getPropertyValue(name).trim();
    if (v) out[name] = v;
  }
  return out;
}

export function toFrameState(
  props: Record<string, unknown>,
  ctx: WidgetContext,
  cssVars: Record<string, string> = {},
  /** Passé au protocole v2 seulement (P08) : l'état v1 reste celui du contrat gelé. */
  crossFilter?: unknown,
): FrameState {
  return JSON.parse(
    JSON.stringify({
      props,
      data: frameData(ctx.data),
      user: ctx.user,
      variables: ctx.variables ?? {},
      theme: ctx.theme,
      cssVars,
      mode: ctx.mode,
      breakpoint: ctx.breakpoint,
      ...(crossFilter === undefined ? {} : { crossFilter }),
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
  const gs = sandboxProtocol(manifest);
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
    // P08 : portée de sélection déjà appliquée par WidgetHost (AnalyticsSelectionScope).
    const analyticsCrossFilter = useAnalyticsContext().crossFilter;
    const crossFilter = gs === 2 ? analyticsCrossFilter : undefined;
    const setCrossFilter = useSetCrossFilter();
    const clearCrossFilter = useClearCrossFilter();
    // Le gestionnaire de messages lit toujours le contexte courant.
    const current = {
      props,
      ctx,
      sourceIds,
      variableDefs,
      crossFilter,
      setCrossFilter,
      clearCrossFilter,
    };
    const live = useRef(current);
    live.current = current;
    const initedRef = useRef(false);
    // Dernier état sérialisé envoyé : un module qui renvoie sa variable à chaque `state` ne boucle pas.
    const lastState = useRef("");
    const writes = useRef<Record<string, number[]>>({});
    // ponytail: égalité comparée au dernier filtre posé PAR CETTE instance ; si un autre widget
    // change le filtre entre-temps, la même requête renvoyée est ignorée (lire l'état courant
    // des filtres de DataContext si ce cas compte).
    const lastFilters = useRef<Record<string, string>>({});
    /** Fenêtre glissante d'une seconde par type de message. */
    const withinRate = (kind: string) => {
      const now = Date.now();
      const recent = (writes.current[kind] ?? []).filter((at) => now - at < 1000);
      writes.current[kind] = recent;
      if (recent.length >= FRAME_WRITES_MAX_PER_SECOND) return false;
      recent.push(now);
      return true;
    };
    const liveVars = () => (frameRef.current ? readCssVars(frameRef.current) : {});
    const [, setLookTick] = useState(0);
    const mountTimer = useRef<ReturnType<typeof setTimeout>>(undefined);
    const [failed, setFailed] = useState(false);

    useEffect(() => {
      function onMessage(e: MessageEvent) {
        // Origine opaque ("null") : seule la fenêtre émettrice identifie l'iframe de CETTE instance ;
        // event.origin n'est jamais consulté.
        const win = frameRef.current?.contentWindow;
        if (!win || e.source !== win) return;
        const msg = parseFrameMessage(e.data, manifest, gs);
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
            {
              const state = toFrameState(
                live.current.props,
                c,
                liveVars(),
                live.current.crossFilter,
              );
              lastState.current = JSON.stringify(state);
              win.postMessage({ gs, type: "init", manifest: shape, state }, "*");
            }
            return;
          case "mounted":
            clearTimeout(mountTimer.current);
            return;
          case "error":
            setFailed(true);
            return;
          case "event":
            if (!withinRate("event")) return reject(`event "${msg.name}" (rate limit)`);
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
            // Valeur déjà en place : rien à propager (coupe la boucle état → variable → état).
            if (JSON.stringify(c.variables?.[msg.name] ?? null) === JSON.stringify(msg.value))
              return;
            if (!withinRate("setVariable")) return reject(`setVariable "${msg.name}" (rate limit)`);
            c.setVariable?.(msg.name, msg.value);
            return;
          }
          case "setFilter": {
            if (!sources.includes(msg.sourceId)) return reject(`setFilter "${msg.sourceId}"`);
            const query = JSON.stringify(msg.query);
            if (lastFilters.current[msg.sourceId] === query) return;
            if (!withinRate("setFilter")) return reject(`setFilter "${msg.sourceId}" (rate limit)`);
            lastFilters.current[msg.sourceId] = query;
            c.setFilter?.(msg.sourceId, msg.query);
            return;
          }
          case "navigate":
            if (!c.pages?.some((p) => p.id === msg.pageId)) {
              return reject(`navigate "${msg.pageId}"`);
            }
            c.navigate?.(msg.pageId);
            return;
          // P08 (v2) : la sélection du widget, origine = son id (une entrée par émetteur, AUD-059).
          case "setSelection":
            if (!c.widgetId) return;
            if (!withinRate("selection")) return reject(`setSelection (rate limit)`);
            live.current.setCrossFilter(msg.datasetId, msg.field, msg.value, c.widgetId);
            return;
          case "clearSelection":
            if (!c.widgetId) return;
            if (!withinRate("selection")) return reject(`clearSelection (rate limit)`);
            live.current.clearCrossFilter(msg.datasetId, c.widgetId);
            return;
        }
      }
      window.addEventListener("message", onMessage);
      // Garde armée dès le montage : une iframe dont le pont ne dit jamais « hello » ne reste pas blanche.
      mountTimer.current = setTimeout(() => setFailed(true), MOUNT_TIMEOUT_MS);
      return () => {
        window.removeEventListener("message", onMessage);
        clearTimeout(mountTimer.current);
      };
    }, []);

    // Changement de look/thème/densité (attributs ou style de la racine, ou de la toile de l'app
    // qui porte son propre look) : renvoi à chaud.
    useEffect(() => {
      const observer = new MutationObserver(() => setLookTick((n) => n + 1));
      const attributeFilter = [
        "data-theme",
        "data-look",
        "data-density",
        "data-motion",
        "class",
        "style",
      ];
      observer.observe(document.documentElement, { attributes: true, attributeFilter });
      const canvas = frameRef.current?.closest("[data-gs-app-canvas]");
      if (canvas) observer.observe(canvas, { attributes: true, attributeFilter });
      return () => observer.disconnect();
    }, []);

    useEffect(() => {
      const win = frameRef.current?.contentWindow;
      if (initedRef.current && win) {
        const state = toFrameState(props, ctx, liveVars(), crossFilter);
        const serialized = JSON.stringify(state);
        if (serialized === lastState.current) return;
        lastState.current = serialized;
        win.postMessage({ gs, type: "state", state }, "*");
      }
    });

    const { bus, widgetId } = ctx;
    useEffect(() => {
      if (!bus || !widgetId) return;
      const unregs = (manifest.actions ?? []).map((name) =>
        bus.register(widgetId, name, (payload) =>
          frameRef.current?.contentWindow?.postMessage(
            { gs, type: "action", name, payload: JSON.parse(JSON.stringify(payload ?? null)) },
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
