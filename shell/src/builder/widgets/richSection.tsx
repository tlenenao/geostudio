// SPDX-License-Identifier: Apache-2.0
import { lazy, Suspense, useEffect } from "react";
import { registerWidget } from "../registry";
import type { WidgetPropsOf } from "../widgetProps";
import { trackExportTask } from "../../shell/exportReady";
import { LoadingState } from "../../ui/kit/LoadingState";
import { t } from "../../i18n";
import "../../i18n/domains/widgets";
import { Textarea } from "../../ui/kit/Textarea";

const MarkdownView = lazy(() => import("./MarkdownView"));

// AUD-001 : un export attend que le texte soit rendu.
function MarkdownPending() {
  useEffect(() => trackExportTask(), []);
  return <LoadingState />;
}

export function registerRichSectionWidget(): void {
  registerWidget<WidgetPropsOf<"richSection">>({
    type: "richSection",
    label: t("widgetRichSection.paletteLabel"),
    defaultProps: { markdown: "" },
    defaultSize: { w: 12, h: 4 },
    configSchema: [
      {
        name: "markdown",
        type: "string",
        label: t("widgetRichSection.markdownConfig"),
        default: "",
      },
    ],
    PropsPanel: ({ props, onChange }) => (
      <div className="flex flex-col gap-2 text-sm">
        <label className="flex flex-col gap-1">
          {t("widgetRichSection.markdownConfig")}
          <Textarea
            className="p-2 font-mono text-xs"
            rows={8}
            value={props.markdown ?? ""}
            onChange={(e) => onChange({ ...props, markdown: e.target.value })}
          />
        </label>
      </div>
    ),
    Component: ({ props, ctx }) => {
      const markdown = props.markdown ?? "";
      if (!markdown.trim()) {
        return ctx.mode === "edit" ? (
          <p className="text-xs text-muted">{t("widgetRichSection.emptyState")}</p>
        ) : null;
      }
      return (
        <Suspense fallback={<MarkdownPending />}>
          <MarkdownView markdown={markdown} />
        </Suspense>
      );
    },
  });
}
