// SPDX-License-Identifier: Apache-2.0
import { useEffect, useId, useRef, useState } from "react";
import {
  computeColorDomain,
  computeSizeDomain,
  type IconRef,
  type LayerStroke,
  type LayerSymbology,
  type SampleFieldFn,
  type StatQueryFn,
  type StrokeStyle,
} from "../builder/widgets/mapSymbology";
import { LUCIDE_ICONS, type IconCategory } from "../builder/widgets/iconLibrary";
import { Button } from "../ui/kit/Button";
import { ConfirmDialog } from "../ui/kit/ConfirmDialog";
import { usePanelTrigger } from "../ui/kit/usePanelTrigger";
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
import { FileInput } from "../ui/kit/FileInput";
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

  const icon = value?.icon;
  // Booléen dédié : `useState("")` + `iconField !== undefined` était
  // toujours vrai, donc le bloc s'affichait en permanence et le bouton
  // « Ajouter des icônes » n'avait aucun effet observable.
  const [iconDraft, setIconDraft] = useState(false);
  const iconPanel = usePanelTrigger(Boolean(icon || iconDraft));
  const [iconField, setIconField] = useState(icon?.field ?? "");
  // Fix I4 de la revue finale SP-27 : `iconField` ne se resynchronisait
  // qu'au montage (initialiseur de useState, jamais réévalué) — TOUS les
  // autres contrôles de cet éditeur lisent `value` directement (`stroke`,
  // `value?.opacity`…) et suivent donc naturellement un changement externe de
  // `value`, mais `iconField` gardait sa propre copie. Ça désynchronise à
  // travers l'undo/redo de SP-19 (le composant ne démonte pas ; `value.icon`
  // change sous lui sans que `iconField` ne suive), et « Recalculer les
  // valeurs » pouvait alors réécrire dans le document le NOM DE CHAMP
  // périmé, ré-appliquant un changement que l'utilisateur venait d'annuler.
  //
  // Effet clé sur `icon?.field` (un primitif), pas sur `icon` (l'objet) :
  // il ne se redéclenche donc QUE quand le nom de champ committé change
  // réellement, jamais à cause d'un rendu du parent qui touche une autre
  // partie de `value` (couleur, contour…) pendant que l'auteur tape encore
  // un nom de champ non validé — `iconField` reste la brouillon local tant
  // que « Recalculer les valeurs » (recomputeIconDomain) n'a pas committé le
  // même nom dans `icon.field`, moment où cet effet et le state restent de
  // toute façon déjà d'accord (no-op).
  useEffect(() => {
    setIconField(icon?.field ?? "");
  }, [icon?.field]);
  const [iconBusy, setIconBusy] = useState(false);
  const [iconError, setIconError] = useState<string | null>(null);
  const [editingValue, setEditingValue] = useState<string | null>(null);
  const [pendingIconId, setPendingIconId] = useState<string | null>(null);
  const [customIcons, setCustomIcons] = useState<{ id: string; title: string; category: string }[]>(
    [],
  );

  // La prop peut être une flèche inline recréée à chaque rendu de l'hôte
  // (c'est le style des autres props fonction de ce composant) : la lire par
  // ref et ne dépendre de rien évite la boucle « effet → setState → nouvelle
  // identité → effet ».
  const listCustomIconsRef = useRef(listCustomIcons);
  useEffect(() => {
    listCustomIconsRef.current = listCustomIcons;
  }, [listCustomIcons]);
  useEffect(() => {
    const fn = listCustomIconsRef.current;
    if (!fn) return;
    let cancelled = false;
    // try/catch OBLIGATOIRE autour de l'appel lui-même : `fn` peut LEVER
    // SYNCHRONIQUEMENT (un hôte dont le client est partiel — voir le défaut
    // n° 5 de l'en-tête de cette tâche, mesuré). Un `.catch()` seul
    // n'attraperait rien, parce qu'il n'y a pas encore de promesse quand
    // l'exception part, et l'exception sortirait du callback d'effet en
    // faisant échouer le rendu.
    try {
      void fn()
        .then((icons) => {
          if (!cancelled) setCustomIcons(icons);
        })
        .catch(() => {
          // Bibliothèque indisponible : la grille Lucide reste utilisable.
          if (!cancelled) setCustomIcons([]);
        });
    } catch {
      setCustomIcons([]);
    }
    return () => {
      cancelled = true;
    };
  }, []);

  async function recomputeIconDomain() {
    if (!iconField) return;
    setIconBusy(true);
    setIconError(null);
    try {
      const domain = await computeColorDomain(
        { field: iconField, mode: "categorical" },
        { runStatistics, sampleField },
      );
      if (domain.kind !== "categorical") {
        setIconError(t("mapSymbology.notCategoricalError"));
        return;
      }
      onChange({
        ...value,
        icon: {
          field: iconField,
          domain,
          mapping: icon?.mapping ?? {},
          ...(icon?.fallback ? { fallback: icon.fallback } : {}),
        },
      });
    } catch (e) {
      setIconError(e instanceof Error ? e.message : String(e));
    } finally {
      setIconBusy(false);
    }
  }

  function assignIcon(forValue: string, ref: IconRef) {
    if (!icon) return;
    onChange({ ...value, icon: { ...icon, mapping: { ...icon.mapping, [forValue]: ref } } });
    setEditingValue(null);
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
      {!icon && !iconDraft && (
        <Button
          type="button"
          size="sm"
          variant="outline"
          className="self-start"
          {...iconPanel.triggerProps}
          onClick={() => setIconDraft(true)}
        >
          {t("mapSymbology.addIconsButton")}
        </Button>
      )}
      {(icon || iconDraft) && (
        <div
          {...iconPanel.panelProps}
          className="flex flex-col gap-2 border-l-2 border-rule-2 pl-2"
        >
          <label className={labelCls}>
            {t("mapSymbology.iconFieldLabel")}
            <Input
              list={`${listId}-fields`}
              value={iconField}
              onChange={(e) => setIconField(e.target.value)}
            />
          </label>
          <Button
            type="button"
            size="sm"
            variant="outline"
            className="self-start"
            disabled={iconBusy || !iconField}
            onClick={() => void recomputeIconDomain()}
          >
            {iconBusy
              ? t("mapSymbology.computingButton")
              : t("mapSymbology.recomputeIconValuesButton")}
          </Button>
          {iconError && <p className="text-xs text-danger">{iconError}</p>}

          {icon?.domain.values.map((v) => {
            const assigned = icon.mapping[v];
            return (
              <div key={v} className="flex items-center gap-2">
                <span className="text-xs font-medium">{v}</span>
                <button
                  type="button"
                  aria-label={t("mapSymbology.chooseIconAria", { value: v })}
                  className="rounded-md border border-rule px-2 py-1 text-xs"
                  onClick={() => setEditingValue(editingValue === v ? null : v)}
                >
                  {assigned
                    ? assigned.source === "lucide"
                      ? assigned.name
                      : (customIcons.find((c) => c.id === assigned.id)?.title ??
                        t("mapSymbology.unknownIconLabel"))
                    : t("mapSymbology.noIconAssignedLabel")}
                </button>
              </div>
            );
          })}

          {/* UNE seule grille, pour la seule valeur en cours d'édition : la
              rendre par valeur de domaine produisait 140 × N boutons et des
              noms accessibles dupliqués, donc un getByRole ambigu. */}
          {editingValue !== null && (
            <div className="flex flex-col gap-1" data-testid="icon-grid">
              <p className="text-xs">
                {t("mapSymbology.iconForValueText", { value: editingValue })}
              </p>
              {(
                [
                  "generic",
                  "buildings",
                  "nature",
                  "transport",
                  "services",
                  "safety-health",
                  "leisure",
                ] as IconCategory[]
              ).map((category) => (
                <div key={category} className="flex flex-col gap-1">
                  <h4 className="text-xs uppercase text-ink-3">{category}</h4>
                  <div className="flex flex-wrap gap-1">
                    {LUCIDE_ICONS.filter((li) => li.category === category).map((li) => (
                      <button
                        key={li.name}
                        type="button"
                        // Pas de `role="img"` : ce bouton est cliquable
                        // (choisit l'icône), sa sémantique native de bouton
                        // ne doit pas être écrasée par un rôle
                        // non-interactif (même classe de défaut que
                        // l'attribution MapLibre corrigée par SP-57a).
                        aria-label={li.name}
                        title={li.name}
                        className="h-6 w-6 rounded border border-rule-2"
                        onClick={() =>
                          assignIcon(editingValue, { source: "lucide", name: li.name })
                        }
                      />
                    ))}
                  </div>
                </div>
              ))}
              {customIcons.length > 0 && (
                <div className="flex flex-col gap-1">
                  <h4 className="text-xs uppercase text-ink-3">
                    {t("mapSymbology.customIconsHeading")}
                  </h4>
                  <div className="flex flex-wrap gap-1">
                    {customIcons.map((ci) => (
                      <span key={ci.id} className="flex items-center gap-1">
                        <button
                          type="button"
                          // Idem ci-dessus : bouton cliquable, pas de `role="img"`.
                          aria-label={ci.title}
                          className="h-6 w-6 rounded border border-rule-2"
                          onClick={() => assignIcon(editingValue, { source: "custom", id: ci.id })}
                        />
                        {deleteCustomIcon && (
                          <button
                            type="button"
                            aria-label={t("mapSymbology.deleteIconAria", { title: ci.title })}
                            className="text-xs text-danger underline"
                            // Fix I3 (Part B) de la revue finale SP-27 : le cœur ne fait
                            // AUCUN comptage de références — supprimer une icône laisse
                            // toute entrée `symbology.icon.mapping` qui la référençait
                            // encore (`{source: "custom", id}`) pointer dans le vide.
                            // `loadIconImages`/`fetchMapIconBlob` avalent alors le 404
                            // dans un `console.warn` (MapView.tsx) : la catégorie
                            // affectée perd silencieusement son icône sur TOUTE carte qui
                            // l'utilisait, sans rien qui l'explique dans cet éditeur. Un
                            // comptage de références ou une tombe côté cœur est hors
                            // périmètre de ce correctif (suivi non bloquant) — seule cette
                            // confirmation, qui nomme la conséquence, est demandée ici.
                            onClick={() => setPendingIconId(ci.id)}
                          >
                            ×
                          </button>
                        )}
                      </span>
                    ))}
                  </div>
                </div>
              )}
            </div>
          )}

          {uploadCustomIcon && (
            <label className={labelCls}>
              {t("mapSymbology.uploadIconLabel")}
              <FileInput
                className="w-full"
                accept="image/png,image/svg+xml"
                onChange={(e) => {
                  const file = e.target.files?.[0];
                  if (!file) return;
                  setIconError(null);
                  void uploadCustomIcon(file, file.name, "generic")
                    .then((created) =>
                      setCustomIcons((prev) => [
                        ...prev,
                        { id: created.id, title: file.name, category: "generic" },
                      ]),
                    )
                    .catch((err) => setIconError(err instanceof Error ? err.message : String(err)));
                }}
              />
            </label>
          )}

          {icon && (
            <button
              type="button"
              className="self-start text-xs text-danger underline"
              onClick={() => {
                setIconDraft(false);
                setEditingValue(null);
                clearEncoding("icon");
              }}
            >
              {t("mapSymbology.removeIconsButton")}
            </button>
          )}
        </div>
      )}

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
      {deleteCustomIcon && (
        <ConfirmDialog
          open={pendingIconId !== null}
          title={t("mapSymbology.deleteIconConfirmTitle")}
          message={t("mapSymbology.deleteIconConfirm", {
            title: customIcons.find((c) => c.id === pendingIconId)?.title ?? "",
          })}
          confirmLabel={t("mapSymbology.deleteIconConfirmLabel")}
          onCancel={() => setPendingIconId(null)}
          onConfirm={() => {
            const iconId = pendingIconId;
            setPendingIconId(null);
            if (iconId === null) return;
            // Fix I3 (Part A) : même convention d'erreur que le champ
            // d'import juste en dessous — sans elle, un échec (404,
            // réseau, session révoquée) devenait une rejection non gérée
            // et l'icône restait affichée comme si de rien n'était.
            setIconError(null);
            void deleteCustomIcon(iconId)
              .then(() => setCustomIcons((prev) => prev.filter((c) => c.id !== iconId)))
              .catch((err) => setIconError(err instanceof Error ? err.message : String(err)));
          }}
        />
      )}
    </div>
  );
}
