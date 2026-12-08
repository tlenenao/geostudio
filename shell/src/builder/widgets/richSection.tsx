// SPDX-License-Identifier: Apache-2.0
import { registerWidget } from "../registry";
import type { WidgetPropsOf } from "../widgetProps";
import { sanitizeMarkdown } from "./sanitizeMarkdown";
import { t } from "../../i18n";
import "../../i18n/domains/widgets";
import { Textarea } from "../../ui/kit/Textarea";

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
          <p className="text-xs text-[var(--gs-color-muted)]">
            {t("widgetRichSection.emptyState")}
          </p>
        ) : null;
      }
      const html = sanitizeMarkdown(markdown);
      return (
        <div
          className="prose max-w-none text-[var(--gs-color-text)]"
          dangerouslySetInnerHTML={{ __html: html }}
        />
      );
    },
  });
}
