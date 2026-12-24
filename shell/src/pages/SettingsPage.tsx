// SPDX-License-Identifier: Apache-2.0
import { useEffect, useState, useSyncExternalStore, type ReactNode } from "react";
import { useMe, useNotificationPreference, useUpdateNotificationPreference } from "../api/hooks";
import type { NotificationPreferenceValue } from "../api/types";
import { roleLabel } from "../auth/roleLabel";
import { useConfig } from "../ConfigContext";
import { ApiKeysSection } from "./ApiKeysSection";
import { Badge } from "../ui/kit/Badge";
import { Banner } from "../ui/kit/Banner";
import { Radio } from "../ui/kit/Radio";
import { SettingsNav } from "../shell/chrome/SettingsNav";
import { TriptychLayout } from "../shell/chrome/TriptychLayout";
import { getLocale, setLocalePreference, t, type Locale, type MessageKey } from "../i18n";
import {
  LOOKS,
  TENANT_LOOK,
  isLookReady,
  loadLook,
  readPreference,
  savePreference,
  subscribeTenantLook,
  tenantLookId,
  type Look,
  type LookChoice,
  type ThemePreference,
} from "../lib/theme";
import { LoadingState } from "../ui/kit/LoadingState";
import { PageTitle } from "../ui/kit/PageTitle";

function ProfileSection() {
  const meQuery = useMe();
  return (
    <section className="flex flex-col gap-2">
      <h2 className="text-base font-semibold text-ink">{t("settings.profileTitle")}</h2>
      {meQuery.isLoading && <LoadingState />}
      {meQuery.isError && (
        <Banner variant="danger" onRetry={() => void meQuery.refetch()}>
          {t("common.loadError")}
        </Banner>
      )}
      {meQuery.data && (
        <dl className="grid grid-cols-[auto_1fr] gap-x-2 gap-y-1 text-sm text-ink-2">
          <dt>{t("settings.profileId")}</dt>
          <dd className="font-mono text-xs">{meQuery.data.id}</dd>
          <dt>{t("settings.profileUsername")}</dt>
          <dd>{meQuery.data.username}</dd>
          <dt>{t("settings.profileEmail")}</dt>
          <dd>{meQuery.data.email ?? "—"}</dd>
          <dt>{t("settings.profileName")}</dt>
          <dd>
            {[meQuery.data.firstName, meQuery.data.lastName].filter(Boolean).join(" ") || "—"}
          </dd>
          <dt>{t("settings.profileRole")}</dt>
          <dd>
            <Badge>{roleLabel(meQuery.data)}</Badge>
          </dd>
          <dt>{t("settings.profileTenant")}</dt>
          <dd>{meQuery.data.tenantSlug}</dd>
        </dl>
      )}
    </section>
  );
}

function NotificationsSection() {
  const preferenceQuery = useNotificationPreference();
  const updatePreference = useUpdateNotificationPreference();
  const [saveError, setSaveError] = useState(false);

  async function handleChange(value: NotificationPreferenceValue) {
    setSaveError(false);
    try {
      await updatePreference.mutateAsync(value);
    } catch {
      setSaveError(true);
    }
  }

  return (
    <section className="flex flex-col gap-2">
      <h2 className="text-base font-semibold text-ink">{t("settings.notificationsTitle")}</h2>
      {preferenceQuery.isLoading && <LoadingState />}
      {preferenceQuery.isError && (
        <Banner variant="danger" onRetry={() => void preferenceQuery.refetch()}>
          {t("common.loadError")}
        </Banner>
      )}
      {preferenceQuery.data && (
        <Radio.Group
          aria-label={t("settings.notificationsTitle")}
          value={preferenceQuery.data}
          disabled={updatePreference.isPending}
          onValueChange={(value) => void handleChange(value as NotificationPreferenceValue)}
        >
          <Radio.Item value="all">{t("settings.notificationsAll")}</Radio.Item>
          <Radio.Item value="failuresOnly">{t("settings.notificationsFailuresOnly")}</Radio.Item>
          <Radio.Item value="none">{t("settings.notificationsNone")}</Radio.Item>
        </Radio.Group>
      )}
      {saveError && (
        <p role="alert" className="text-sm text-danger">
          {t("settings.notificationsSaveError")}
        </p>
      )}
    </section>
  );
}

type Option<V extends string> = [V, ReactNode];

function PreferenceGroup<V extends string>({
  title,
  value,
  options,
  onChange,
}: {
  title: string;
  value: V;
  options: Option<V>[];
  onChange: (value: V) => void;
}) {
  return (
    <div className="flex flex-col gap-2">
      <h3 className="text-sm font-medium text-ink-2">{title}</h3>
      <Radio.Group aria-label={title} value={value} onValueChange={(v) => onChange(v as V)}>
        {options.map(([v, label]) => (
          <Radio.Item key={v} value={v}>
            {label}
          </Radio.Item>
        ))}
      </Radio.Group>
    </div>
  );
}

const LOOK_LABEL: Record<Look, MessageKey> = {
  bento: "settings.lookBento",
  nordique: "settings.lookNordique",
  terroir: "settings.lookTerroir",
  geostudio: "settings.lookGeostudio",
};

// Aperçu rendu PAR le look : les feuilles générées résolvent les jetons sur tout élément qui
// porte data-look (cf. build-tokens.mjs), pas seulement sur <html>. data-theme suit le réglage
// explicite, sinon le sous-arbre prendrait l'ambiance du système. Un look non défaut n'est posé
// qu'une fois sa feuille chargée (cf. LOOK_SHEETS de lib/theme.ts) : jamais d'aperçu sans jetons.
function LookPreview({ look, theme }: { look: string; theme: ThemePreference }) {
  return (
    <span
      aria-hidden
      data-look={isLookReady(look) ? look : undefined}
      data-theme={theme === "auto" ? undefined : theme}
      className="ml-2 inline-flex items-center gap-1.5 rounded-card border border-rule bg-background px-2 py-1 align-middle font-display text-ink shadow-card"
    >
      <span className="text-sm font-heading">Aa</span>
      <span className="h-3 w-6 rounded-button bg-accent" />
      <span className="h-3 w-3 rounded-field border border-control bg-surface" />
    </span>
  );
}

function AppearanceSection() {
  const [theme, setTheme] = useState(() => readPreference("theme"));
  const [density, setDensity] = useState(() => readPreference("density"));
  const [motion, setMotion] = useState(() => readPreference("motion"));
  // Lu à chaque rendu (pas d'état local) : suit la marque du tenant quand elle arrive.
  const [, rerender] = useState(0);
  const look = readPreference("look");
  // T14 : la marque du tenant (quand le cœur en sert une) est un choix, et le défaut.
  const tenantId = useSyncExternalStore(subscribeTenantLook, tenantLookId);
  // Les aperçus sont rendus par les looks eux-mêmes : charger leurs feuilles (à la demande).
  useEffect(() => {
    void Promise.all(LOOKS.map(loadLook)).then(() => rerender((n) => n + 1));
  }, []);
  const lookOptions: Option<LookChoice>[] = LOOKS.map((l) => [
    l,
    <>
      {t(LOOK_LABEL[l])}
      <LookPreview look={l} theme={theme} />
    </>,
  ]);
  if (tenantId)
    lookOptions.unshift([
      TENANT_LOOK,
      <>
        {t("settings.lookTenant")}
        <LookPreview look={`tenant-${tenantId}`} theme={theme} />
      </>,
    ]);
  return (
    <section className="flex flex-col gap-4">
      <h2 className="text-base font-semibold text-ink">{t("settings.appearanceTitle")}</h2>
      <PreferenceGroup
        title={t("settings.lookTitle")}
        value={look}
        options={lookOptions}
        onChange={(v) => {
          savePreference("look", v);
          rerender((n) => n + 1);
        }}
      />
      <PreferenceGroup
        title={t("settings.colorSchemeTitle")}
        value={theme}
        options={[
          ["auto", t("settings.appearanceAuto")],
          ["light", t("settings.appearanceLight")],
          ["dark", t("settings.appearanceDark")],
        ]}
        onChange={(v) => {
          setTheme(v);
          savePreference("theme", v);
        }}
      />
      <PreferenceGroup
        title={t("settings.densityTitle")}
        value={density}
        options={[
          ["standard", t("settings.densityStandard")],
          ["compact", t("settings.densityCompact")],
          ["spacious", t("settings.densitySpacious")],
        ]}
        onChange={(v) => {
          setDensity(v);
          savePreference("density", v);
        }}
      />
      <PreferenceGroup
        title={t("settings.motionTitle")}
        value={motion}
        options={[
          ["auto", t("settings.motionAuto")],
          ["reduced", t("settings.motionReduced")],
          ["full", t("settings.motionFull")],
        ]}
        onChange={(v) => {
          setMotion(v);
          savePreference("motion", v);
        }}
      />
    </section>
  );
}

function LanguageSection() {
  return (
    <section className="flex flex-col gap-2">
      <h2 className="text-base font-semibold text-ink">{t("settings.languageTitle")}</h2>
      <Radio.Group
        aria-label={t("settings.languageTitle")}
        value={getLocale()}
        onValueChange={(value) => setLocalePreference(value as Locale)}
      >
        <Radio.Item value="fr">{t("settings.languageFr")}</Radio.Item>
        <Radio.Item value="en">{t("settings.languageEn")}</Radio.Item>
      </Radio.Group>
    </section>
  );
}

function AccountSection() {
  const config = useConfig();
  if (config.authMode === "mock") return null;
  return (
    <section className="flex flex-col gap-2">
      <h2 className="text-base font-semibold text-ink">{t("settings.accountTitle")}</h2>
      <a
        href={`${config.oidcAuthority}/account`}
        target="_blank"
        rel="noopener noreferrer"
        className="text-accent hover:underline"
      >
        {t("settings.accountKeycloakLink")}
      </a>
    </section>
  );
}

export function SettingsPage() {
  return (
    <div className="-m-6 flex flex-1 flex-col overflow-hidden">
      <TriptychLayout
        browse={{
          id: "back",
          label: t("domain.catalog"),
          content: <SettingsNav />,
        }}
        work={{
          id: "settings",
          label: t("domain.settings"),
          content: (
            <div className="flex h-full flex-col gap-6 overflow-y-auto p-4">
              <PageTitle>{t("settings.heading")}</PageTitle>
              <ProfileSection />
              <NotificationsSection />
              <AppearanceSection />
              <LanguageSection />
              <ApiKeysSection />
              <AccountSection />
            </div>
          ),
        }}
        inspect={{
          id: "help",
          label: t("settings.detail"),
          content: (
            <div className="flex flex-col gap-2 p-3 text-sm text-ink-2">
              <p>{t("settings.helpText")}</p>
            </div>
          ),
        }}
      />
    </div>
  );
}
