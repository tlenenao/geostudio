# Spike JSON Forms : troisième traducteur GenUI (I08)

- Date : 2026-12-23. Tâche I08 du plan post-nuit (ADR 0043 § 7), après le
  [bilan OpenUI/A2UI](2026-12-22-spike-openui-a2ui.md).
- Méthode : source primaire seulement (piège 3). Révision lue : `eclipsesource/jsonforms@0c1b50579755`
  (2026-12-22), fichier normatif `packages/core/src/models/uischema.ts`. Dernière publication : v3.9.0
  (2026-12-07). Licence : **MIT** (API GitHub `spdx_id`), compatible Apache-2.0.
- Aucune dépendance ajoutée, aucun code copié : le traducteur (`core/app/genui/jsonforms.py`) est écrit par nous.

## Pourquoi JSON Forms

Format ouvert, stable (3.x), répandu, indépendant de tout fournisseur LLM, et produit couramment par les agents
(JSON Schema + UI schema). Ses éléments de présentation (layouts, `Label`, `Group`, `Categorization`) se traduisent
vers les mêmes natifs que les deux premiers traducteurs. Son cœur, `Control`, est une **saisie liée aux données du
formulaire** : il n'a pas d'équivalent sans effet dans `EphemeralUi` (le natif `form` est exclu, ADR 0043 § 1) et
reste donc refusé. Comme pour OpenUI et A2UI, seul le sous-ensemble de présentation passe.

## Table exacte (UI schema → natif)

Entrée : objet JSON `{"uischema": …, "schema"?: {…}, "data"?: {}}` (forme des props de `<JsonForms>`). `schema` est
admis mais pas lu (il ne décrit que les données des `Control`, tous refusés) ; `data` non vide = `inline_data` ;
toute autre clé = `envelope`.

| Élément | Cible | Propriétés traduites | Refus |
|---|---|---|---|
| `VerticalLayout` | structure | `elements` empilés | — |
| `HorizontalLayout` | structure | `elements` côte à côte, parts égales | plus d'enfants que de colonnes = `limit` |
| `Group` | structure + `richSection` | `label` → `## label` échappé, puis `elements` empilés | `label` avec lien ou HTML = `url` |
| `Categorization` | `richSection` + `tabs` | `label` → titre ; chaque `Category` → un onglet (`label`, `elements`) | `elements` vide, élément non `Category` = `unsupported_prop` ; `Categorization` imbriquée = `unknown_node` |
| `Category` | onglet | seulement dans une `Categorization` | ailleurs = `syntax` |
| `Label` | `text` | `text` littéral | `text` absent ou non chaîne |
| `Control` | — | — | toujours `binding` |
| tout autre `type` | — | — | `unknown_node` |

Propriétés communes : `rule` (condition sur les données) = `binding` ; `options` et `i18n` = `unsupported_prop` ;
toute clé hors table = `unsupported_prop`. Bornes et revalidation : celles de l'adaptateur (32 000 caractères,
profondeur 8 dont les `Category`, 12 widgets, validateur `EphemeralUi`). Ids de widget dérivés de la position
(`jf`, `jf-0`, `jf-0-1`, `jf-2-tabs`), stables et uniques.
