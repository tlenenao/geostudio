// SPDX-License-Identifier: Apache-2.0
import type { AlertChannel, ReportPageLayout, ReportSchedulePayload } from "../../api/types";
import { t } from "../../i18n";
import { PipelineScheduleEditor } from "../pipeline/PipelineScheduleEditor";
import { CollectionParamSelect } from "../pipeline/CollectionParamSelect";
import { NativeSelect } from "../../ui/kit/NativeSelect";
import { Input } from "../../ui/kit/Input";
import { Button } from "../../ui/kit/Button";
import "../../i18n/domains/automation";

// Plafond aligné sur le cœur (ReportSchedulePayload.channels, max_length=20).
const MAX_CHANNELS = 20;

// K04 : une feuille = format de page + orientation ; "" = celle de l'application.
const SHEETS = {
  "a4-portrait": "reportSchedule.sheetA4Portrait",
  "a4-landscape": "reportSchedule.sheetA4Landscape",
  "a3-portrait": "reportSchedule.sheetA3Portrait",
  "a3-landscape": "reportSchedule.sheetA3Landscape",
} as const;

function sheetOf(layout: ReportPageLayout | null | undefined): string {
  return layout ? `${layout.pageSize}-${layout.orientation}` : "";
}

function layoutOf(sheet: string): ReportPageLayout | undefined {
  if (!sheet) return undefined;
  const [pageSize, orientation] = sheet.split("-") as [
    ReportPageLayout["pageSize"],
    ReportPageLayout["orientation"],
  ];
  return { pageSize, orientation };
}

// Composant contrôlé (reproduit la forme value/onChange de
// PipelineScheduleEditor, pas la forme autonome création-et-réinitialisation
// d'AlertRuleEditor) : ReportEditPage (SP-17b) a besoin à la fois d'un
// cycle de création ET d'édition plus un panneau d'historique des runs à
// côté, donc c'est le parent qui possède la persistance — même raison que
// PipelineBuilderPage possède l'état PipelinePayload au lieu que
// PipelineScheduleEditor le possède.
export function ReportScheduleEditor({
  value,
  onChange,
  bookmarks,
}: {
  value: ReportSchedulePayload;
  onChange: (next: ReportSchedulePayload) => void;
  bookmarks: { pk: string; title: string }[];
}) {
  const format = value.format ?? "pdf";

  function setChannel(index: number, channel: AlertChannel) {
    onChange({ ...value, channels: value.channels.map((c, i) => (i === index ? channel : c)) });
  }

  function setFormat(next: "pdf" | "png" | "xlsx") {
    // La source change avec le format : vue rendue (pdf/png) ou collection exportée (xlsx).
    if (next === "xlsx") {
      onChange({ ...value, format: next, bookmarkItemId: undefined, layout: undefined });
    } else {
      onChange({ ...value, format: next, collectionId: undefined });
    }
  }

  return (
    <div className="flex flex-col gap-4">
      <label className="flex flex-col gap-1 text-sm">
        {t("reportSchedule.formatLabel")}
        <NativeSelect
          value={format}
          onChange={(e) => setFormat(e.target.value as "pdf" | "png" | "xlsx")}
        >
          <option value="pdf">{t("reportSchedule.formatPdf")}</option>
          <option value="png">{t("reportSchedule.formatPng")}</option>
          <option value="xlsx">{t("reportSchedule.formatXlsx")}</option>
        </NativeSelect>
      </label>

      {format === "xlsx" ? (
        <label className="flex flex-col gap-1 text-sm">
          {t("reportSchedule.collectionLabel")}
          <CollectionParamSelect
            ariaLabel={t("reportSchedule.collectionLabel")}
            variant="readable"
            value={value.collectionId ?? ""}
            onChange={(collectionId) => onChange({ ...value, collectionId })}
          />
        </label>
      ) : (
        <>
          <label className="flex flex-col gap-1 text-sm">
            {t("reportSchedule.targetedViewLabel")}
            <NativeSelect
              required
              value={value.bookmarkItemId ?? ""}
              onChange={(e) => onChange({ ...value, bookmarkItemId: e.target.value })}
            >
              <option value="">{t("reportSchedule.bookmarkPlaceholder")}</option>
              {/* Un id hors liste (page tronquée, droit retiré) reste affiché plutôt que perdu. */}
              {value.bookmarkItemId && !bookmarks.some((b) => b.pk === value.bookmarkItemId) && (
                <option value={value.bookmarkItemId}>{value.bookmarkItemId}</option>
              )}
              {bookmarks.map((b) => (
                <option key={b.pk} value={b.pk}>
                  {b.title}
                </option>
              ))}
            </NativeSelect>
          </label>
          <label className="flex flex-col gap-1 text-sm">
            {t("reportSchedule.sheetLabel")}
            <NativeSelect
              value={sheetOf(value.layout)}
              onChange={(e) => onChange({ ...value, layout: layoutOf(e.target.value) })}
            >
              <option value="">{t("reportSchedule.sheetApp")}</option>
              {Object.entries(SHEETS).map(([sheet, label]) => (
                <option key={sheet} value={sheet}>
                  {t(label)}
                </option>
              ))}
            </NativeSelect>
          </label>
        </>
      )}

      {value.channels.map((channel, index) => (
        <div key={index} className="flex flex-col gap-2 border-t border-rule pt-3">
          <label className="flex flex-col gap-1 text-sm">
            {t("reportSchedule.channelLabel")}
            <NativeSelect
              value={channel.kind}
              onChange={(e) => {
                if (e.target.value === "webhook") setChannel(index, { kind: "webhook", url: "" });
                else setChannel(index, { kind: "email", to: "", smtpSecretName: "" });
              }}
            >
              <option value="webhook">{t("reportSchedule.channelWebhook")}</option>
              <option value="email">{t("reportSchedule.channelEmail")}</option>
            </NativeSelect>
          </label>

          {channel.kind === "webhook" && (
            <label className="flex flex-col gap-1 text-sm">
              {t("reportSchedule.webhookUrlLabel")}
              <Input
                value={channel.url}
                onChange={(e) => setChannel(index, { kind: "webhook", url: e.target.value })}
              />
            </label>
          )}

          {channel.kind === "email" && (
            <>
              <label className="flex flex-col gap-1 text-sm">
                {t("reportSchedule.recipientLabel")}
                <Input
                  value={channel.to}
                  onChange={(e) =>
                    setChannel(index, {
                      kind: "email",
                      to: e.target.value,
                      smtpSecretName: channel.smtpSecretName,
                    })
                  }
                />
              </label>
              <label className="flex flex-col gap-1 text-sm">
                {t("reportSchedule.smtpSecretLabel")}
                <Input
                  value={channel.smtpSecretName}
                  onChange={(e) =>
                    setChannel(index, {
                      kind: "email",
                      to: channel.to,
                      smtpSecretName: e.target.value,
                    })
                  }
                />
              </label>
            </>
          )}

          {value.channels.length > 1 && (
            <Button
              type="button"
              variant="outline"
              size="sm"
              className="self-start"
              onClick={() =>
                onChange({ ...value, channels: value.channels.filter((_, i) => i !== index) })
              }
            >
              {t("reportSchedule.removeRecipient")}
            </Button>
          )}
        </div>
      ))}

      {value.channels.length < MAX_CHANNELS && (
        <Button
          type="button"
          variant="outline"
          size="sm"
          className="self-start"
          onClick={() => {
            // Le dernier canal sert de modèle (même secret SMTP) ; e-mail par défaut.
            const last = value.channels.at(-1);
            const smtpSecretName = last?.kind === "email" ? last.smtpSecretName : "";
            onChange({
              ...value,
              channels: [...value.channels, { kind: "email", to: "", smtpSecretName }],
            });
          }}
        >
          {t("reportSchedule.addRecipient")}
        </Button>
      )}

      <PipelineScheduleEditor
        value={value.refreshPolicy}
        onChange={(policy) =>
          onChange({ ...value, refreshPolicy: policy ?? { enabled: false, cron: "0 8 * * MON" } })
        }
      />
    </div>
  );
}
