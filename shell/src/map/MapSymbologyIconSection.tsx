// SPDX-License-Identifier: Apache-2.0
// Section « icônes par valeur » de MapSymbologyEditor (REV-582 : extraite sans changement de
// comportement ; l'état des icônes ne concerne que ce bloc).
import { useEffect, useRef, useState } from "react";
import {
  computeColorDomain,
  type IconRef,
  type LayerSymbology,
  type SampleFieldFn,
  type StatQueryFn,
} from "../builder/widgets/mapSymbology";
import { LUCIDE_ICONS, type IconCategory } from "../builder/widgets/iconLibrary";
import { Button } from "../ui/kit/Button";
import { ConfirmDialog } from "../ui/kit/ConfirmDialog";
import { usePanelTrigger } from "../ui/kit/usePanelTrigger";
import { labelCls } from "./formFieldStyles";
import { t } from "../i18n";
import "../i18n/domains/map";
import { Input } from "../ui/kit/Input";
import { FileInput } from "../ui/kit/FileInput";

export function MapSymbologyIconSection({
  value,
  listId,
  runStatistics,
  sampleField,
  listCustomIcons,
  uploadCustomIcon,
  deleteCustomIcon,
  onChange,
  onClear,
}: {
  value: LayerSymbology | undefined;
  listId: string;
  runStatistics: StatQueryFn;
  sampleField: SampleFieldFn;
  listCustomIcons?: () => Promise<{ id: string; title: string; category: string }[]>;
  uploadCustomIcon?: (file: File, title: string, category: string) => Promise<{ id: string }>;
  deleteCustomIcon?: (id: string) => Promise<void>;
  onChange: (value: LayerSymbology | undefined) => void;
  onClear: () => void;
}) {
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
    <>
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
                onClear();
              }}
            >
              {t("mapSymbology.removeIconsButton")}
            </button>
          )}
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
    </>
  );
}
