// SPDX-License-Identifier: Apache-2.0
import { useSyncExternalStore } from "react";
import type { AppConfig, Theme } from "../api/types";
import type { MessageKey } from "../i18n";
import {
  LOOKS,
  subscribeTenantLook,
  TENANT_LOOK,
  tenantLookId,
  type Look,
  type LookChoice,
} from "../lib/theme";
import {
  DEFAULT_THEME_COLORS,
  DEFAULT_FONT,
  DEFAULT_RADIUS,
  DEFAULT_SPACE,
  contrastRatio,
  themeToShellTokens,
} from "./theme";
import { looksLikeDanger } from "../lib/colorDistance";
import { t } from "../i18n";
import { formatNumber } from "../lib/format";
import "../i18n/domains/look";
import "../i18n/domains/builderPanels";
import { NativeSelect } from "../ui/kit/NativeSelect";
import { ColorField } from "../ui/kit/ColorField";

const FONTS: [string, string][] = [
  [DEFAULT_FONT, t("themePanel.fontSystem")],
  ["Georgia, serif", t("themePanel.fontSerif")],
  ['"Courier New", monospace', t("themePanel.fontMonospace")],
];
const RADII: [string, string][] = [
  ["0px", t("themePanel.radiusSquare")],
  ["0.25rem", t("themePanel.radiusLight")],
  ["0.375rem", t("themePanel.radiusStandard")],
  ["0.75rem", t("themePanel.radiusRounded")],
  ["1rem", t("themePanel.radiusVeryRounded")],
];
const SPACES: [string, string][] = [
  ["0.25rem", t("themePanel.spaceCompact")],
  ["0.5rem", t("themePanel.spaceStandard")],
  ["1rem", t("themePanel.spaceAiry")],
];

const COLOR_FIELDS: [keyof NonNullable<Theme["colors"]>, string][] = [
  ["primary", t("themePanel.colorPrimary")],
  ["background", t("themePanel.colorBackground")],
  ["surface", t("themePanel.colorSurface")],
  ["text", t("themePanel.colorText")],
  ["muted", t("themePanel.colorMuted")],
  ["border", t("themePanel.colorBorder")],
];

const LOOK_LABEL: Record<Look, MessageKey> = {
  bento: "settings.lookBento",
  nordique: "settings.lookNordique",
  terroir: "settings.lookTerroir",
  geostudio: "settings.lookGeostudio",
};

// REV-284(e) : paires vérifiées contre le fond — le texte courant et la
// couleur atténuée (texte secondaire) ; seuil AA texte normal.
const MIN_CONTRAST = 4.5;
const CONTRAST_CHECKED: (keyof NonNullable<Theme["colors"]>)[] = ["text", "muted"];

export function ThemePanel({
  theme,
  onChange,
  look = null,
  onLookChange,
}: {
  theme: Theme;
  onChange: (theme: Theme) => void;
  /** Look propre à l'app (AppConfig.look) ; sous un look, seul l'espacement reste réglable. */
  look?: AppConfig["look"];
  onLookChange?: (look: LookChoice | null) => void;
}) {
  const tenantId = useSyncExternalStore(subscribeTenantLook, tenantLookId);
  function setColor(key: keyof NonNullable<Theme["colors"]>, value: string) {
    onChange({ ...theme, colors: { ...theme.colors, [key]: value } });
  }
  const colorOf = (key: keyof NonNullable<Theme["colors"]>) =>
    theme.colors?.[key] ?? DEFAULT_THEME_COLORS[key];
  const lowContrast = CONTRAST_CHECKED.flatMap((key) => {
    const ratio = contrastRatio(colorOf(key), colorOf("background"));
    if (ratio === null || ratio >= MIN_CONTRAST) return [];
    const label = COLOR_FIELDS.find(([k]) => k === key)?.[1] ?? key;
    return [{ key, label, ratio }];
  });
  const danger = (themeToShellTokens(theme) as Record<string, string>)["--gs-danger"];
  const lookOptions: [string, string][] = [
    ["", t("appLook.custom")],
    ...LOOKS.map((l): [string, string] => [l, t(LOOK_LABEL[l])]),
    ...(tenantId || look === TENANT_LOOK
      ? [[TENANT_LOOK, t("settings.lookTenant")] as [string, string]]
      : []),
  ];
  return (
    <div className="flex flex-col gap-2 text-sm">
      {onLookChange && (
        <label className="flex flex-col gap-1">
          {t("appLook.label")}
          <NativeSelect
            className="w-auto"
            value={look ?? ""}
            onChange={(e) => onLookChange((e.target.value || null) as LookChoice | null)}
          >
            {lookOptions.map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </NativeSelect>
          <span className="text-xs text-ink-2">{t("appLook.hint")}</span>
        </label>
      )}
      {!look && (
        <>
          {COLOR_FIELDS.map(([key, label]) => (
            <div key={key} className="flex items-center justify-between gap-2">
              <span>{label}</span>
              <ColorField
                aria-label={label}
                value={theme.colors?.[key] ?? DEFAULT_THEME_COLORS[key]}
                onValueChange={(v) => setColor(key, v)}
              />
            </div>
          ))}
          {lowContrast.map(({ key, label, ratio }) => (
            <p key={key} role="status" className="text-xs text-warn">
              {t("themePanel.lowContrast", { label, ratio: formatNumber(ratio, 1) })}
            </p>
          ))}
          {looksLikeDanger(colorOf("primary"), danger) && (
            <p role="status" className="text-xs text-warn">
              {t("themePanel.primaryLikeDanger")}
            </p>
          )}
          <label className="flex flex-col gap-1">
            {t("themePanel.fontLabel")}
            <NativeSelect
              className="w-auto"
              value={theme.font ?? DEFAULT_FONT}
              onChange={(e) => onChange({ ...theme, font: e.target.value })}
            >
              {FONTS.map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </NativeSelect>
          </label>
          <label className="flex flex-col gap-1">
            {t("themePanel.radiusFieldLabel")}
            <NativeSelect
              className="w-auto"
              value={theme.radius ?? DEFAULT_RADIUS}
              onChange={(e) => onChange({ ...theme, radius: e.target.value })}
            >
              {RADII.map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </NativeSelect>
          </label>
        </>
      )}
      <label className="flex flex-col gap-1">
        {t("themePanel.spaceLabel")}
        <NativeSelect
          className="w-auto"
          value={theme.space ?? DEFAULT_SPACE}
          onChange={(e) => onChange({ ...theme, space: e.target.value })}
        >
          {SPACES.map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </NativeSelect>
      </label>
    </div>
  );
}
