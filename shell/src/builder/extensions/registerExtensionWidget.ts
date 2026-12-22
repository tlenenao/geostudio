// SPDX-License-Identifier: Apache-2.0
import { createElement, lazy, Suspense, useContext } from "react";
import { registerWidget, type WidgetContext } from "../registry";
import { makeGeneratedPropsPanel } from "../wc/generatedPropsPanel";
import { makeLazyWcHost } from "./LazyWcHost";
import { EphemeralSurfaceContext } from "./ephemeralSurface";
import type { ExtensionManifest } from "../../api/types";

/** Hôte sandbox chargé à la demande : rien de la sandbox n'entre dans le chunk initial. */
function makeLazySandboxHost(manifest: ExtensionManifest) {
  const Host = lazy(() =>
    import("../sandbox/SandboxHost").then((m) => ({ default: m.makeSandboxHost(manifest) })),
  );
  return function LazySandboxHost(p: { props: Record<string, unknown>; ctx: WidgetContext }) {
    return createElement(Suspense, { fallback: null }, createElement(Host, p));
  };
}

export function registerExtensionWidget(manifest: ExtensionManifest): void {
  const Sandbox = makeLazySandboxHost(manifest);
  // D6 : in-DOM seulement pour une origine de confiance déclarée par l'opérateur (isolation
  // effective calculée par le cœur) ; absente ou inconnue = sandbox iframe.
  const Host = manifest.isolation === "trusted" ? makeLazyWcHost(manifest) : Sandbox;
  function ExtensionWidget(p: { props: Record<string, unknown>; ctx: WidgetContext }) {
    const surface = useContext(EphemeralSurfaceContext);
    if (!surface) return createElement(Host, p);
    // ADR 0043 § 3 : surface éphémère = sandbox sans exception ; montage soumis à `gate` (§ 4).
    return surface.gate(manifest.type) ?? createElement(Sandbox, p);
  }
  registerWidget({
    type: manifest.type,
    label: manifest.label,
    defaultProps: Object.fromEntries(manifest.props.map((p) => [p.name, p.default])),
    defaultSize: manifest.defaultSize,
    events: manifest.events,
    actions: manifest.actions,
    // Sans ça, toute écriture de prop passant par le configSchema du
    // registre (copilote SP-20, applyClientOp) est silencieusement filtrée
    // pour un widget d'extension.
    configSchema: manifest.props,
    PropsPanel: makeGeneratedPropsPanel(manifest),
    Component: ExtensionWidget,
  });
}
