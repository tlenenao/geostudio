// SPDX-License-Identifier: Apache-2.0
import { useId, useState } from "react";
import {
  computeColorDomain,
  computeSizeDomain,
  type LayerStroke,
  type LayerSymbology,
  type SampleFieldFn,
  type StatQueryFn,
  type StrokeStyle,
} from "../builder/widgets/mapSymbology";
import { Button } from "../ui/kit/Button";
import { MapSymbologyIconSection } from "./MapSymbologyIconSection";
import { AdvancedSymbologyEditor } from "./AdvancedSymbologyEditor";
import { FieldClassificationPicker, type ClassifiedEncoding } from "./FieldClassificationPicker";
import { labelCls } from "./formFieldStyles";
import type { ThemeColors } from "../api/types";
import { t } from "../i18n";
import { formatDateTime } from "../lib/format";
import "../i18n/domains/map";
import { Input } from "../ui/kit/Input";
import { ColorField } from "../ui/kit/ColorField";
import { Slider } from "../ui/kit/Slider";
import { NativeSelect } from "../ui/kit/NativeSelect";
import { Textarea } from "../ui/kit/Textarea";

// gs-raw-color-ok: contour par défaut de symbologie utilisateur (valeur de donnée, pas un style)
const DEFAULT_STROKE_COLOR = "#000000";

// Éditeur partagé par les DEUX surfaces (éditeur de cartes et PropsPanel du
// widget carte) — même précédent que PopupEditor.tsx (SP-24). Les deux
// hôtes ne diffèrent que par comment `runStatistics`/`sampleField`
// résolvent (collectionId direct vs datasetId), jamais par l'UI elle-même.
export function MapSymbologyEditor({
  value,
  availableFields,
  themeColors,
  runStatistics,
  sampleField,
  jenksAvailable = true,
  listCustomIcons,
  uploadCustomIcon,
  deleteCustomIcon,
  onChange,
}: {
  value: LayerSymbology | undefined;
  availableFields: string[];
  themeColors: ThemeColors | undefined;
  runStatistics: StatQueryFn;
  sampleField: SampleFieldFn;
  // Certains hôtes (mapWidget.tsx) n'ont pas de collectionId résolu pour
  // échantillonner un champ : `sampleField` y lève systématiquement, donc
  // Jenks ne peut jamais fonctionner. Même précédent que l'option
  // "theme-primary" de la palette, conditionnelle sur `themeColors` : on
  // n'offre pas une méthode vouée à l'échec plutôt que de laisser l'auteur
  // la découvrir en cliquant "Recalculer" (I5 de la revue finale SP-25).
  jenksAvailable?: boolean;
  // Optionnelles : ce composant est rendu inline dans 18 tests et à deux
  // sites de production ; les rendre obligatoires ferait échouer
  // `tsc --noEmit` partout. Absentes ⇒ la section « icônes personnalisées »
  // n'est simplement pas proposée.
  listCustomIcons?: () => Promise<{ id: string; title: string; category: string }[]>;
  uploadCustomIcon?: (file: File, title: string, category: string) => Promise<{ id: string }>;
  deleteCustomIcon?: (id: string) => Promise<void>;
  onChange: (value: LayerSymbology | undefined) => void;
}) {
  const [busy, setBusy] = useState<"color" | "size" | null>(null);
  const [colorError, setColorError] = useState<string | null>(null);
  const [sizeError, setSizeError] = useState<string | null>(null);
  const [strokeBusy, setStrokeBusy] = useState(false);
  const [strokeError, setStrokeError] = useState<string | null>(null);
  // Id de datalist unique par instance : avec un id global, deux couches
  // stylées sur la même carte partageaient le même <datalist>, et le
  // navigateur résolvait toujours le `list=` de la 2e+ instance contre les
  // champs de la 1re (I2 de la revue finale SP-25). Même patron que
  // PopupEditor.tsx.
  const listId = useId();
  const color = value?.color;
  const size = value?.size;

  function setColorField(patch: Partial<NonNullable<LayerSymbology["color"]>>) {
    // SP-42 F-shell-carte-02 : changer de champ invalide le domaine figé de
    // l'ancien champ — sinon le domaine de A reste appliqué à B en silence,
    // et le bandeau « Classes non calculées » ne se redéclenche jamais
    // puisqu'il ne teste que !computedAt.
    const fieldChanged = patch.field !== undefined && patch.field !== (color?.field ?? "");
    onChange({
      ...value,
      color: {
        field: color?.field ?? "",
        mode: color?.mode ?? "categorical",
        classification: color?.classification,
        palette: color?.palette ?? "categorical-a",
        domain: fieldChanged
          ? { kind: "categorical", values: [] }
          : (color?.domain ?? { kind: "categorical", values: [] }),
        computedAt: fieldChanged ? "" : (color?.computedAt ?? ""),
        ...patch,
      },
    });
  }

  // Un seul chemin de retrait pour TOUS les encodages : la version
  // précédente testait « reste-t-il l'AUTRE encodage historique ? »
  // (rest.size / rest.color), ce qui détruisait silencieusement stroke,
  // opacity, label et icon (piège n°4 de CLAUDE.md, régression C1 de
  // SP-25). Ne jamais réintroduire de test nommant un encodage précis.
  function clearEncoding(key: keyof LayerSymbology) {
    const rest = { ...(value ?? {}) };
    delete rest[key];
    onChange(Object.keys(rest).length > 0 ? rest : undefined);
  }

  function clearColor() {
    clearEncoding("color");
  }

  function clearSize() {
    clearEncoding("size");
  }

  const stroke = value?.stroke;

  function setStroke(patch: Partial<LayerStroke>) {
    onChange({
      ...value,
      stroke: {
        color: stroke?.color ?? { fixed: DEFAULT_STROKE_COLOR },
        width: stroke?.width ?? { fixed: 1 },
        style: stroke?.style ?? "solid",
        ...patch,
      },
    });
  }

  const strokeColorIsFixed = !!stroke && "fixed" in stroke.color;

  function setStrokeColorPatch(patch: Partial<ClassifiedEncoding>) {
    if (!stroke || "fixed" in stroke.color) return;
    // SP-42 F-shell-carte-02 : même invalidation du domaine figé que
    // setColorField sur changement de champ.
    const current = stroke.color;
    const fieldChanged = patch.field !== undefined && patch.field !== current.field;
    setStroke({
      color: {
        ...current,
        ...(fieldChanged ? { domain: { kind: "categorical", values: [] }, computedAt: "" } : {}),
        ...patch,
      },
    });
  }

  async function recomputeStrokeDomain() {
    if (!stroke || "fixed" in stroke.color || !stroke.color.field) return;
    const encoding = stroke.color;
    setStrokeBusy(true);
    setStrokeError(null);
    try {
      const domain = await computeColorDomain(
        {
          field: encoding.field,
          mode: encoding.mode,
          classification: encoding.classification,
        },
        { runStatistics, sampleField },
      );
      // Invariant SP-25 : on FIGE le domaine et l'horodatage dans le
      // document ; le rendu (buildMapPaint) ne recalcule jamais.
      setStroke({ color: { ...encoding, domain, computedAt: new Date().toISOString() } });
    } catch (e) {
      setStrokeError(e instanceof Error ? e.message : String(e));
    } finally {
      setStrokeBusy(false);
    }
  }

  async function recomputeColor() {
    if (!color?.field) return;
    setBusy("color");
    setColorError(null);
    try {
      const domain = await computeColorDomain(
        { field: color.field, mode: color.mode, classification: color.classification },
        { runStatistics, sampleField },
      );
      onChange({ ...value, color: { ...color, domain, computedAt: new Date().toISOString() } });
    } catch (e) {
      setColorError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(null);
    }
  }

  async function recomputeSize() {
    if (!size?.field) return;
    setBusy("size");
    setSizeError(null);
    try {
      const domain = await computeSizeDomain(size.field, { runStatistics });
      onChange({ ...value, size: { ...size, domain, computedAt: new Date().toISOString() } });
    } catch (e) {
      // Miroir exact de recomputeColor : sans ce catch, une requête en échec
      // (réseau, champ inconnu, ou le bug I5 "layer: ''" côté widget carte)
      // devenait une rejection non gérée sans aucun signal visible (I3 de
      // la revue finale SP-25).
      setSizeError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(null);
    }
  }

  return (
    <div className="flex flex-col gap-2 text-sm">
      <FieldClassificationPicker
        labels={{
          field: t("mapSymbology.colorFieldLabel"),
          palette: t("mapSymbology.colorPaletteLabel"),
          mode: t("mapSymbology.colorModeLabel"),
          method: t("mapSymbology.colorMethodLabel"),
          classes: t("mapSymbology.colorClassesLabel"),
          recompute: t("mapSymbology.colorRecomputeButton"),
        }}
        listId={listId}
        themeColors={themeColors}
        jenksAvailable={jenksAvailable}
        busy={busy === "color"}
        error={colorError}
        value={color}
        onChange={setColorField}
        onRecompute={() => void recomputeColor()}
      />
      {/* UN SEUL <datalist> par instance d'éditeur, chez l'hôte : deux
          pickers coexistants (couleur et contour) partagent cet id, et le
          champ « Champ taille » plus bas le référence aussi. */}
      <datalist id={`${listId}-fields`}>
        {availableFields.map((f) => (
          <option key={f} value={f} />
        ))}
      </datalist>
      {/* Le retrait d'un encodage appartient à l'éditeur, pas au
          sous-éditeur : le contour a son propre bouton de retrait. */}
      {color && (
        <button
          type="button"
          className="self-start text-xs text-danger underline"
          onClick={clearColor}
        >
          {t("mapSymbology.removeColorButton")}
        </button>
      )}
      <label className={labelCls}>
        {t("mapSymbology.sizeFieldLabel")}
        <Input
          list={`${listId}-fields`}
          value={size?.field ?? ""}
          onChange={(e) => {
            // SP-42 F-shell-carte-02 : même invalidation que la couleur/le
            // contour sur changement de champ (ici recopiée délibérément
            // avant ce correctif, pas un oubli de merge).
            const nextField = e.target.value;
            const fieldChanged = nextField !== (size?.field ?? "");
            onChange({
              ...value,
              size: {
                field: nextField,
                domain: fieldChanged ? { min: 0, max: 0 } : (size?.domain ?? { min: 0, max: 0 }),
                computedAt: fieldChanged ? "" : (size?.computedAt ?? ""),
              },
            });
          }}
        />
      </label>
      {size && (
        <button
          type="button"
          className="self-start text-xs text-danger underline"
          onClick={clearSize}
        >
          {t("mapSymbology.removeSizeButton")}
        </button>
      )}
      {size?.field && (
        <>
          <Button
            type="button"
            size="sm"
            variant="outline"
            className="self-start"
            disabled={busy === "size"}
            onClick={() => void recomputeSize()}
          >
            {busy === "size"
              ? t("mapSymbology.computingButton")
              : t("mapSymbology.recomputeSizeButton")}
          </Button>
          {sizeError && (
            <p role="alert" className="text-xs text-danger">
              {sizeError}
            </p>
          )}
          {!size.computedAt && (
            <p className="text-xs text-warn">{t("mapSymbology.sizeNotComputedHint")}</p>
          )}
          {size.computedAt && (
            <p className="text-xs text-ink-3">
              {t("mapSymbology.sizeComputedAtText", {
                date: formatDateTime(size.computedAt),
                min: size.domain.min,
                max: size.domain.max,
              })}
            </p>
          )}
        </>
      )}
      <div className={labelCls}>
        {t("mapSymbology.opacityLabel")}
        <Slider
          aria-label={t("mapSymbology.opacityLabel")}
          min={0}
          max={100}
          step={5}
          value={[value?.opacity ?? 100]}
          onValueChange={([opacity]) => onChange({ ...value, opacity })}
        />
      </div>
      {!stroke && (
        <Button
          type="button"
          size="sm"
          variant="outline"
          className="self-start"
          onClick={() => setStroke({})}
        >
          {t("mapSymbology.addStrokeButton")}
        </Button>
      )}
      {stroke && (
        <div className="flex flex-col gap-2 border-l-2 border-rule-2 pl-2">
          <div className="flex gap-1">
            <button
              type="button"
              className={`rounded-md border border-rule px-2 py-1 text-xs text-ink ${
                strokeColorIsFixed ? "bg-sunken" : ""
              }`}
              aria-pressed={strokeColorIsFixed}
              onClick={() => {
                // Reclic sur le mode déjà actif : no-op. Sans ce garde, une
                // couleur fixe choisie par l'utilisateur (ex. #ff0000) était
                // écrasée par la valeur par défaut à chaque reclic (Important
                // de la revue finale Task 5, SP-27).
                if (strokeColorIsFixed) return;
                // Miroir du reset de colorError/sizeError sur les chemins
                // d'écriture voisins : sans lui, une erreur de recalcul du
                // contour survivait au passage en mode fixe et réapparaissait
                // telle quelle au retour en mode « par attribut ».
                setStrokeError(null);
                setStroke({ color: { fixed: DEFAULT_STROKE_COLOR } });
              }}
            >
              {t("mapSymbology.strokeFixedButton")}
            </button>
            <button
              type="button"
              className={`rounded-md border border-rule px-2 py-1 text-xs text-ink ${
                !strokeColorIsFixed ? "bg-sunken" : ""
              }`}
              aria-pressed={!strokeColorIsFixed}
              onClick={() => {
                // Reclic sur le mode déjà actif : no-op. Sans ce garde, un
                // champ/palette/classification déjà choisis — et surtout un
                // domaine déjà calculé via `runStatistics` — étaient perdus à
                // chaque reclic (Important de la revue finale Task 5, SP-27).
                if (!strokeColorIsFixed) return;
                // Même reset qu'au passage en mode fixe (constat D de la
                // revue finale Task 5, SP-27) : sans lui, le chemin erreur de
                // recalcul → « Retirer le contour » → « Ajouter un contour »
                // → « par attribut » faisait réapparaître une erreur périmée.
                setStrokeError(null);
                setStroke({
                  color: {
                    field: "",
                    mode: "categorical",
                    palette: "categorical-a",
                    domain: { kind: "categorical", values: [] },
                    computedAt: "",
                  },
                });
              }}
            >
              {t("mapSymbology.strokeByAttributeButton")}
            </button>
          </div>
          {strokeColorIsFixed ? (
            <div className={labelCls}>
              {t("mapSymbology.strokeColorLabel")}
              <ColorField
                aria-label={t("mapSymbology.strokeColorLabel")}
                value={"fixed" in stroke.color ? stroke.color.fixed : DEFAULT_STROKE_COLOR}
                onValueChange={(fixed) => setStroke({ color: { fixed } })}
              />
            </div>
          ) : (
            <FieldClassificationPicker
              // Libellés structurellement distincts de ceux de l'usage
              // couleur (constat A de la revue finale Task 5, SP-27) : aucun
              // des six ne doit contenir un libellé couleur comme
              // sous-chaîne, ni l'inverse — `getByLabel`/`getByRole({ name })`
              // de Playwright matchent en sous-chaîne (et insensible à la
              // casse) par défaut, contrairement à `getByLabelText` de
              // Testing Library qui matche exact. Vérifié mécaniquement
              // (cf. rapport de tâche), pas seulement à l'œil.
              labels={{
                field: t("mapSymbology.strokeFieldLabel"),
                palette: t("mapSymbology.strokePaletteLabel"),
                mode: t("mapSymbology.strokeModeLabel"),
                method: t("mapSymbology.strokeMethodLabel"),
                classes: t("mapSymbology.strokeClassesLabel"),
                recompute: t("mapSymbology.strokeRecomputeButton"),
              }}
              listId={listId}
              themeColors={themeColors}
              jenksAvailable={jenksAvailable}
              busy={strokeBusy}
              error={strokeError}
              value={"fixed" in stroke.color ? undefined : stroke.color}
              onChange={setStrokeColorPatch}
              onRecompute={() => void recomputeStrokeDomain()}
            />
          )}
          <label className={labelCls}>
            {t("mapSymbology.strokeWidthLabel")}
            <Input
              type="number"
              min={0}
              max={20}
              value={"fixed" in stroke.width ? stroke.width.fixed : 1}
              onChange={(e) => setStroke({ width: { fixed: Number(e.target.value) } })}
            />
          </label>
          <label className={labelCls}>
            {t("mapSymbology.strokeStyleLabel")}
            <NativeSelect
              value={stroke.style}
              onChange={(e) => setStroke({ style: e.target.value as StrokeStyle })}
            >
              <option value="solid">{t("mapSymbology.strokeStyleSolidOption")}</option>
              <option value="dashed">{t("mapSymbology.strokeStyleDashedOption")}</option>
              <option value="dotted">{t("mapSymbology.strokeStyleDottedOption")}</option>
            </NativeSelect>
          </label>
          <button
            type="button"
            className="self-start text-xs text-danger underline"
            onClick={() => clearEncoding("stroke")}
          >
            {t("mapSymbology.removeStrokeButton")}
          </button>
        </div>
      )}
      <MapSymbologyIconSection
        value={value}
        listId={listId}
        runStatistics={runStatistics}
        sampleField={sampleField}
        listCustomIcons={listCustomIcons}
        uploadCustomIcon={uploadCustomIcon}
        deleteCustomIcon={deleteCustomIcon}
        onChange={onChange}
        onClear={() => clearEncoding("icon")}
      />
      <AdvancedSymbologyEditor
        value={value}
        availableFields={availableFields}
        runStatistics={runStatistics}
        onChange={onChange}
      />
      {!value?.label && (
        <Button
          type="button"
          size="sm"
          variant="outline"
          className="self-start"
          onClick={() =>
            onChange({
              ...value,
              label: {
                template: "",
                size: 12,
                // gs-raw-color-ok: étiquette par défaut de symbologie utilisateur
                color: "#1e293b",
                // gs-raw-color-ok: halo d'étiquette par défaut de symbologie utilisateur
                haloColor: "#ffffff",
                haloWidth: 1,
              },
            })
          }
        >
          {t("mapSymbology.addLabelButton")}
        </Button>
      )}
      {value?.label && (
        <div className="flex flex-col gap-2 border-l-2 border-rule-2 pl-2">
          <label className={labelCls}>
            {t("mapSymbology.labelTemplateLabel")}
            <Textarea
              rows={2}
              value={value.label.template}
              onChange={(e) =>
                onChange({ ...value, label: { ...value.label!, template: e.target.value } })
              }
            />
          </label>
          <p className="text-xs text-ink-3">{t("mapSymbology.labelSyntaxHint")}</p>
          <label className={labelCls}>
            {t("mapSymbology.labelSizeLabel")}
            <Input
              type="number"
              min={8}
              max={32}

              value={value.label.size}
              onChange={(e) =>
                onChange({
                  ...value,
                  label: { ...value.label!, size: Number(e.target.value) },
                })
              }
            />
          </label>
          <div className={labelCls}>
            {t("mapSymbology.labelColorLabel")}
            <ColorField
              aria-label={t("mapSymbology.labelColorLabel")}
              value={value.label.color}
              onValueChange={(color) => onChange({ ...value, label: { ...value.label!, color } })}
            />
          </div>
          <button
            type="button"
            className="self-start text-xs text-danger underline"
            onClick={() => clearEncoding("label")}
          >
            {t("mapSymbology.removeLabelButton")}
          </button>
        </div>
      )}
    </div>
  );
}
