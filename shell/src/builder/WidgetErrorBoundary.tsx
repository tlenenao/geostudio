// SPDX-License-Identifier: Apache-2.0
import { Component, type ReactNode } from "react";
import { t } from "../i18n";
import "../i18n/domains/widgets";

/** Une partie d'écran qui plante (ou dont le morceau de code ne se charge pas) n'emporte pas la page. */
export class WidgetErrorBoundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false };
  static getDerivedStateFromError() {
    return { failed: true };
  }
  componentDidCatch(err: unknown) {
    console.error("WidgetHost: widget crashed", err);
  }
  render() {
    if (this.state.failed) {
      return (
        <div className="flex h-full items-center justify-center bg-danger-soft text-xs text-danger">
          {t("widgetHost.crashedFallback")}
        </div>
      );
    }
    return this.props.children;
  }
}
