// SPDX-License-Identifier: Apache-2.0
import { useState } from "react";
import type { ActionMessage, Page, WidgetItem } from "../api/types";
import { getWidget } from "./registry";
import { validateExpression } from "./expr";
import { formatCelError } from "./celError";
import { t } from "../i18n";
import "../i18n/domains/widgets";
import { Input } from "../ui/kit/Input";
import { NativeSelect } from "../ui/kit/NativeSelect";

const selectCls = "h-9 rounded border border-rule bg-surface text-xs";

function widgetLabel(items: WidgetItem[], id: string): string {
  const it = items.find((i) => i.id === id);
  return (it && getWidget(it.widget)?.label) || id;
}
function actionsOf(items: WidgetItem[], id: string): readonly string[] {
  return getWidget(items.find((i) => i.id === id)?.widget ?? "")?.actions ?? [];
}

export function NavigationPanel({
  navigationMode,
  onNavigationModeChange,
  page,
  onPageChange,
}: {
  navigationMode: "tabs" | "story";
  onNavigationModeChange: (m: "tabs" | "story") => void;
  page: Page;
  onPageChange: (page: Page) => void;
}) {
  const items = page.layout.items;
  const receivers = items.filter((i) => (getWidget(i.widget)?.actions?.length ?? 0) > 0);
  const onEnter = page.onEnter ?? [];
  const [to, setTo] = useState("");
  const [action, setAction] = useState("");
  const [lon, setLon] = useState("");
  const [lat, setLat] = useState("");
  // Seule "flyTo" (map.flyTo, cf. ActionMessage.payload dans api/types.ts)
  // attend un payload de centrage {center: [lon, lat]} — les autres actions
  // (drawer.open, form.reset, data.setFilter...) n'ont rien à voir avec la
  // géographie et ne doivent recevoir aucun payload construit ici.
  const needsCenter = action === "flyTo";

  function add() {
    if (!to || !action) return;
    let payload: Record<string, unknown> | undefined;
    if (needsCenter) {
      const lonTrimmed = lon.trim();
      const latTrimmed = lat.trim();
      const lonNum = Number(lonTrimmed);
      const latNum = Number(latTrimmed);
      if (!lonTrimmed || !latTrimmed || Number.isNaN(lonNum) || Number.isNaN(latNum)) return;
      payload = { center: [lonNum, latNum] };
    }
    const message: ActionMessage = {
      id: crypto.randomUUID(),
      from: page.id,
      event: "enter",
      to,
      action,
      ...(payload ? { payload } : {}),
    };
    onPageChange({ ...page, onEnter: [...onEnter, message] });
    setTo("");
    setAction("");
    setLon("");
    setLat("");
  }
  // j10-006 : l'index est l'identité d'une action d'entrée. Le cœur conserve Message.id et
  // domains/apps.ts en attribue un aux actions qui n'en ont pas, mais d'autres chemins de
  // lecture (getPublicAppConfig, config importée) peuvent livrer des actions sans id.
  function remove(index: number) {
    onPageChange({ ...page, onEnter: onEnter.filter((_, i) => i !== index) });
  }
  function updateWhen(index: number, when: string) {
    onPageChange({
      ...page,
      onEnter: onEnter.map((m, i) => (i === index ? { ...m, when: when || undefined } : m)),
    });
  }

  return (
    <div className="flex flex-col gap-2 text-sm">
      <label className="flex flex-col gap-1 text-xs">
        {t("navigationPanel.modeLabel")}
        <NativeSelect
          className={selectCls}
          value={navigationMode}
          onChange={(e) => onNavigationModeChange(e.target.value as "tabs" | "story")}
        >
          <option value="tabs">{t("navigationPanel.tabsOption")}</option>
          <option value="story">{t("navigationPanel.storyOption")}</option>
        </NativeSelect>
      </label>

      {navigationMode === "story" && (
        <>
          <p className="text-xs text-ink-2">
            {t("navigationPanel.enterActionsHeading", { name: page.name })}
          </p>
          <ul className="flex flex-col gap-1">
            {onEnter.map((m, index) => {
              const when = m.when ?? "";
              const error = when ? validateExpression(when) : null;
              const center = m.payload?.center as [number, number] | undefined;
              return (
                <li
                  key={index}
                  className="flex flex-col gap-1 rounded border border-rule p-1 text-xs"
                >
                  <div className="flex items-center justify-between">
                    <span>
                      {widgetLabel(items, m.to)}.{m.action}
                      {center ? ` → [${center[0]}, ${center[1]}]` : ""}
                    </span>
                    <button
                      type="button"
                      aria-label={t("navigationPanel.removeActionAria", { id: index + 1 })}
                      className="text-danger"
                      onClick={() => remove(index)}
                    >
                      ✕
                    </button>
                  </div>
                  <Input
                    aria-label={t("navigationPanel.conditionAria", { id: index + 1 })}
                    placeholder={t("actionsPanel.conditionPlaceholder")}
                    className="h-7 px-1 font-mono"
                    value={when}
                    onChange={(e) => updateWhen(index, e.target.value)}
                  />
                  {error && (
                    <span role="alert" className="whitespace-pre-line text-danger">
                      {formatCelError(error)}
                    </span>
                  )}
                </li>
              );
            })}
            {onEnter.length === 0 && (
              <li className="text-xs text-ink-2">{t("navigationPanel.emptyEnterActions")}</li>
            )}
          </ul>

          <NativeSelect
            aria-label={t("actionsPanel.targetAria")}
            className={selectCls}
            value={to}
            onChange={(e) => {
              setTo(e.target.value);
              setAction("");
            }}
          >
            <option value="">{t("actionsPanel.targetPlaceholder")}</option>
            {receivers.map((i) => (
              <option key={i.id} value={i.id}>
                {widgetLabel(items, i.id)}
              </option>
            ))}
          </NativeSelect>
          <NativeSelect
            aria-label={t("actionsPanel.actionAria")}
            className={selectCls}
            value={action}
            disabled={!to}
            onChange={(e) => setAction(e.target.value)}
          >
            <option value="">{t("actionsPanel.actionPlaceholder")}</option>
            {actionsOf(items, to).map((a) => (
              <option key={a} value={a}>
                {a}
              </option>
            ))}
          </NativeSelect>
          {needsCenter && (
            <div className="flex gap-1">
              <Input
                aria-label={t("widgetForm.longitude")}
                placeholder={t("widgetForm.longitude")}
                className="w-1/2 px-1 text-xs"
                value={lon}
                onChange={(e) => setLon(e.target.value)}
              />
              <Input
                aria-label={t("widgetForm.latitude")}
                placeholder={t("widgetForm.latitude")}
                className="w-1/2 px-1 text-xs"
                value={lat}
                onChange={(e) => setLat(e.target.value)}
              />
            </div>
          )}
          <button
            type="button"
            className="rounded border border-rule px-2 py-1 text-sm hover:bg-sunken"
            onClick={add}
          >
            {t("navigationPanel.addToChapterButton")}
          </button>
        </>
      )}
    </div>
  );
}
