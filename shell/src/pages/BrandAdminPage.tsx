// SPDX-License-Identifier: Apache-2.0
// Éditeur de la marque blanche du tenant (refonte UI, T14). Le cœur valide et sert le CSS du look
// `tenant-<id>` (T13) ; ici, un aperçu en direct par CSSOM sur deux sous-arbres (clair, sombre),
// puis PUT /v1/tenant/brand. Route gardée par tenant.brand.manage (routes.tsx).
import { useEffect, useId, useMemo, useRef, useState } from "react";
import { ApiError } from "../api/ApiError";
import { useDeleteTenantBrand, useMe, useSaveTenantBrand, useTenantBrand } from "../api/hooks";
import type { TenantBrand } from "../api/types";
import { useConfig } from "../ConfigContext";
import { t, type MessageKey } from "../i18n";
import { looksLikeDanger } from "../lib/colorDistance";
import { loadTenantLook } from "../lib/theme";
import {
  applyBrandPreview,
  contrastFailures,
  resolveBrand,
  type BrandMode,
  type ContrastFailure,
} from "../lib/tenantBrand";
import { SettingsNav } from "../shell/chrome/SettingsNav";
import { TriptychLayout } from "../shell/chrome/TriptychLayout";
import tokens from "../styles/tokens/tokens.json";
import { Button } from "../ui/kit/Button";
import { Checkbox } from "../ui/kit/Checkbox";
import { ColorField } from "../ui/kit/ColorField";
import { ConfirmDialog } from "../ui/kit/ConfirmDialog";
import { Field } from "../ui/kit/Field";
import { LoadingState } from "../ui/kit/LoadingState";
import { NativeSelect } from "../ui/kit/NativeSelect";
import { PageTitle } from "../ui/kit/PageTitle";
import { Banner } from "../ui/kit/Banner";
import "../i18n/domains/misc";
// Aperçu de la police IBM Plex Sans (hors feuille initiale, cf. styles/fonts.css).
import "../styles/fonts/plex-sans.css";

type Palette = Record<string, string>;
const primitive = (name: "brand" | "neutral"): Palette =>
  Object.fromEntries(
    Object.entries(tokens.primitive.color[name]).map(([k, v]) => [
      k,
      (v as { $value: string }).$value,
    ]),
  );
const GEOSTUDIO_ACCENT = primitive("brand");
const GEOSTUDIO_NEUTRAL = primitive("neutral");

const DEFAULT_BRAND = {
  accent: GEOSTUDIO_ACCENT,
  neutral: null,
  radius: "standard",
  shadow: "standard",
  density: "standard",
  motion: "standard",
  fontUi: "archivo",
  fontDisplay: "archivo",
} as unknown as TenantBrand;

// Nuance de la palette d'accent -> rôle (ACCENT_MAP du cœur : accent, fond doux, texte sur doux).
const ACCENT_STEPS: [string, MessageKey][] = [
  ["600", "brand.accent600"],
  ["400", "brand.accent400"],
  ["100", "brand.accent100"],
  ["900", "brand.accent900"],
  ["700", "brand.accent700"],
  ["300", "brand.accent300"],
];

type Choice = "radius" | "shadow" | "density" | "motion" | "fontUi" | "fontDisplay";
const FONT_OPTIONS: [string, MessageKey][] = [
  ["archivo", "brand.fontArchivo"],
  // i18n-ok: valeur d'enum du contrat TenantBrand.fontUi, pas du texte
  ["plex-sans", "brand.fontPlexSans"],
  ["plex-mono", "brand.fontPlexMono"],
  // i18n-ok: valeur d'enum du contrat TenantBrand.fontUi, pas du texte
  ["system-sans", "brand.fontSystemSans"],
  ["system-serif", "brand.fontSystemSerif"],
  ["system-rounded", "brand.fontSystemRounded"],
];
const CHOICES: { key: Choice; label: MessageKey; options: [string, MessageKey][] }[] = [
  {
    key: "radius",
    label: "brand.radius",
    options: [
      ["sharp", "brand.radiusSharp"],
      ["standard", "brand.standard"],
      ["rounded", "brand.radiusRounded"],
    ],
  },
  {
    key: "shadow",
    label: "brand.shadow",
    options: [
      ["flat", "brand.shadowFlat"],
      ["standard", "brand.standard"],
      ["pronounced", "brand.shadowPronounced"],
    ],
  },
  {
    key: "density",
    label: "brand.density",
    options: [
      ["compact", "settings.densityCompact"],
      ["standard", "settings.densityStandard"],
      ["spacious", "settings.densitySpacious"],
    ],
  },
  {
    key: "motion",
    label: "brand.motion",
    options: [
      ["brisk", "brand.motionBrisk"],
      ["standard", "brand.standard"],
      ["gentle", "brand.motionGentle"],
    ],
  },
  { key: "fontUi", label: "brand.fontUi", options: FONT_OPTIONS },
  { key: "fontDisplay", label: "brand.fontDisplay", options: FONT_OPTIONS },
];

function ChoiceField({
  label,
  value,
  options,
  onChange,
}: {
  label: string;
  value: string;
  options: [string, MessageKey][];
  onChange: (value: string) => void;
}) {
  const id = useId();
  return (
    <Field label={label} htmlFor={id}>
      <NativeSelect id={id} value={value} onChange={(e) => onChange(e.target.value)}>
        {options.map(([v, key]) => (
          <option key={v} value={v}>
            {t(key)}
          </option>
        ))}
      </NativeSelect>
    </Field>
  );
}

function PaletteFields({
  legend,
  steps,
  palette,
  onChange,
}: {
  legend: string;
  steps: [string, string][];
  palette: Palette;
  onChange: (step: string, value: string) => void;
}) {
  return (
    <fieldset className="flex flex-col gap-2">
      <legend className="mb-1 text-sm font-medium text-ink-2">{legend}</legend>
      <div className="grid gap-2 sm:grid-cols-2">
        {steps.map(([step, label]) => (
          <div key={step} className="flex flex-col gap-1">
            <span className="text-xs text-ink-3" aria-hidden>
              {label}
            </span>
            <ColorField
              aria-label={label}
              value={palette[step]}
              onValueChange={(v) => onChange(step, v.toLowerCase())}
            />
          </div>
        ))}
      </div>
    </fieldset>
  );
}

// Aperçu décoratif (aria-hidden, rien de focalisable) : les classes du kit lisent les jetons
// posés par CSSOM sur ce sous-arbre, exactement comme le look servi par le cœur sur <html>.
function BrandPreview({ mode, values }: { mode: BrandMode; values: Record<string, string> }) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (ref.current) applyBrandPreview(ref.current, values);
  }, [values]);
  return (
    <figure className="flex flex-col gap-1">
      <figcaption className="text-xs font-medium text-ink-2">
        {t(mode === "light" ? "brand.previewLight" : "brand.previewDark")}
      </figcaption>
      <div
        ref={ref}
        aria-hidden
        data-testid={`brand-preview-${mode}`}
        className="flex flex-col gap-stack rounded-card border border-rule bg-background p-panel font-ui text-ink shadow-card"
      >
        <span className="font-display text-lg font-heading">{t("brand.previewHeading")}</span>
        <span className="text-sm text-ink-2">{t("brand.previewBody")}</span>
        <span className="flex flex-wrap items-center gap-2">
          <span className="inline-flex h-control items-center rounded-button bg-accent px-control-x text-sm text-on-accent">
            {t("brand.previewPrimary")}
          </span>
          <span className="inline-flex h-control items-center rounded-button border border-rule bg-surface px-control-x text-sm text-ink">
            {t("brand.previewSecondary")}
          </span>
          <span className="rounded-field bg-accent-soft px-2 py-0.5 text-xs text-accent-ink">
            {t("brand.previewBadge")}
          </span>
        </span>
        <span className="flex h-control items-center rounded-field border border-control bg-raised px-control-x text-sm text-ink-3">
          {t("brand.previewField")}
        </span>
      </div>
    </figure>
  );
}

function FailureList({ failures }: { failures: ContrastFailure[] }) {
  return (
    <div role="alert" className="flex flex-col gap-1 text-sm text-danger">
      <p>{t("brand.contrastRefused")}</p>
      <ul className="list-disc pl-5">
        {failures.map((f) => (
          <li key={`${f.mode}${f.fg}${f.bg}`}>
            {t("brand.contrastPair", {
              mode: t(f.mode === "light" ? "brand.modeLight" : "brand.modeDark"),
              fg: f.fg,
              bg: f.bg,
              ratio: f.ratio,
              min: f.min,
            })}
          </li>
        ))}
      </ul>
    </div>
  );
}

function BrandEditor({
  initial,
  onDraft,
}: {
  initial: TenantBrand | null;
  onDraft: (brand: TenantBrand) => void;
}) {
  const { coreUrl } = useConfig();
  const me = useMe();
  const save = useSaveTenantBrand();
  const remove = useDeleteTenantBrand();
  const [brand, setBrand] = useState<TenantBrand>(initial ?? DEFAULT_BRAND);
  const [failures, setFailures] = useState<ContrastFailure[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [status, setStatus] = useState<MessageKey | null>(null);
  const [confirming, setConfirming] = useState(false);
  // Averti, pas refusé : une charte rouge est légitime, et le cœur revalide les marques déjà posées.
  const likeDanger = useMemo(() => {
    const r = resolveBrand(brand);
    return (["light", "dark"] as const)
      .filter((m) => looksLikeDanger(r[m]["--gs-accent"], r[m]["--gs-danger"]))
      .map((m) => t(m === "light" ? "brand.modeLight" : "brand.modeDark"));
  }, [brand]);
  const deleteRef = useRef<HTMLButtonElement>(null);

  useEffect(() => onDraft(brand), [brand, onDraft]);

  const update = (patch: Partial<TenantBrand>) => {
    setStatus(null);
    setBrand((b) => ({ ...b, ...patch }));
  };
  const refreshLook = () => loadTenantLook(coreUrl, me.data?.tenantId ?? null, true);

  async function onSave() {
    setFailures([]);
    setError(null);
    setStatus(null);
    try {
      await save.mutateAsync(brand);
      refreshLook();
      setStatus("brand.saved");
    } catch (e) {
      const messages =
        e instanceof ApiError ? (e.errors?.map((x) => x.message) ?? [e.detail ?? ""]) : [];
      const pairs = e instanceof ApiError && e.status === 422 ? contrastFailures(messages) : [];
      if (pairs.length) setFailures(pairs);
      else setError(e instanceof Error ? e.message : String(e));
    }
  }

  async function onDelete() {
    setError(null);
    try {
      await remove.mutateAsync();
      setConfirming(false);
      refreshLook(); // 404 désormais : le shell retombe sur le look par défaut
      setStatus("brand.deleted");
    } catch (e) {
      setConfirming(false);
      setError(e instanceof Error ? e.message : String(e));
    }
  }

  const accent = brand.accent as unknown as Palette;
  const neutral = brand.neutral as unknown as Palette | null | undefined;
  return (
    <div className="flex h-full flex-col gap-4 overflow-y-auto p-4">
      <PageTitle>{t("brand.title")}</PageTitle>
      <p className="text-sm text-ink-2">{t("brand.intro")}</p>
      <PaletteFields
        legend={t("brand.accentLegend")}
        steps={ACCENT_STEPS.map(([s, key]) => [s, t(key)])}
        palette={accent}
        onChange={(step, v) =>
          update({ accent: { ...accent, [step]: v } as TenantBrand["accent"] })
        }
      />
      <label className="flex items-center gap-2 text-sm text-ink">
        <Checkbox
          checked={!!neutral}
          onCheckedChange={(on) =>
            update({
              neutral: (on
                ? (initial?.neutral ?? GEOSTUDIO_NEUTRAL)
                : null) as TenantBrand["neutral"],
            })
          }
        />
        {t("brand.customNeutral")}
      </label>
      {neutral && (
        <PaletteFields
          legend={t("brand.neutralLegend")}
          steps={Object.keys(GEOSTUDIO_NEUTRAL).map((s) => [
            s,
            t("brand.neutralStep", { step: s }),
          ])}
          palette={neutral}
          onChange={(step, v) =>
            update({ neutral: { ...neutral, [step]: v } as TenantBrand["neutral"] })
          }
        />
      )}
      <div className="grid gap-3 sm:grid-cols-2">
        {CHOICES.map((c) => (
          <ChoiceField
            key={c.key}
            label={t(c.label)}
            value={brand[c.key]}
            options={c.options}
            onChange={(v) => update({ [c.key]: v } as Partial<TenantBrand>)}
          />
        ))}
      </div>
      <div role="status">
        {likeDanger.length > 0 && (
          <Banner variant="warn">
            {t("brand.accentLikeDanger", { modes: likeDanger.join(", ") })}
          </Banner>
        )}
      </div>
      {failures.length > 0 && <FailureList failures={failures} />}
      {error && (
        <p role="alert" className="text-sm text-danger">
          {t("brand.saveError", { detail: error })}
        </p>
      )}
      <p role="status" className="text-sm text-ok">
        {status ? t(status) : ""}
      </p>
      <div className="flex flex-wrap gap-2">
        <Button type="button" onClick={() => void onSave()} disabled={save.isPending}>
          {t("brand.save")}
        </Button>
        {initial && (
          <Button
            ref={deleteRef}
            type="button"
            variant="outline"
            onClick={() => setConfirming(true)}
            disabled={remove.isPending}
          >
            {t("brand.delete")}
          </Button>
        )}
      </div>
      <ConfirmDialog
        open={confirming}
        title={t("brand.deleteTitle")}
        message={t("brand.deleteMessage")}
        confirmLabel={t("brand.delete")}
        pending={remove.isPending}
        returnFocusRef={deleteRef}
        onConfirm={() => void onDelete()}
        onCancel={() => setConfirming(false)}
      />
    </div>
  );
}

export function BrandAdminPage() {
  const query = useTenantBrand();
  const [draft, setDraft] = useState<TenantBrand | null>(null);
  const resolved = useMemo(() => (draft ? resolveBrand(draft) : null), [draft]);
  const work = query.isLoading ? (
    <LoadingState />
  ) : query.isError ? (
    <Banner variant="danger" onRetry={() => void query.refetch()}>
      {t("common.loadError")}
    </Banner>
  ) : (
    <BrandEditor initial={query.data ?? null} onDraft={setDraft} />
  );
  return (
    <div className="-m-6 flex flex-1 flex-col overflow-hidden">
      <TriptychLayout
        browse={{ id: "back", label: t("domain.catalog"), content: <SettingsNav /> }}
        work={{ id: "brand", label: t("brand.title"), content: work }}
        inspect={{
          id: "preview",
          label: t("brand.preview"),
          content: resolved && (
            <div className="flex flex-col gap-4 overflow-y-auto p-4">
              <BrandPreview mode="light" values={resolved.light} />
              <BrandPreview mode="dark" values={resolved.dark} />
            </div>
          ),
        }}
      />
    </div>
  );
}
