# Spike OpenUI et A2UI : licence, maturité, sous-ensemble traduisible (C01)

- Date : 2026-12-22. Tâche C01 du couloir C (ADR 0043 § 7, « spike préalable »).
- Emplacement : `docs/superpowers/specs/`, comme le demande l'ADR 0043 § 7 (le backlog de nuit disait
  `docs/revue` ; l'ADR acceptée prime, écart consigné dans le ledger).
- Méthode : lecture des **sources primaires** (dépôts, schémas, fichiers de licence, API GitHub), jamais de la
  presse ni de la mémoire (piège 3). Révisions lues :
  - A2UI : `a2ui-project/a2ui@e5b34f59902b` (2026-12-21). `github.com/google/A2UI` redirige (301) vers ce dépôt.
  - OpenUI : `thesysdev/openui@96cbaec170c2` (2026-12-22).
- Aucune dépendance ajoutée, aucun code copié. Les traducteurs (C03, C04) seront écrits par nous à partir de ces
  spécifications publiques.

## 1. Verdict

| Critère (ADR 0040, critère 6) | A2UI | OpenUI |
|---|---|---|
| Licence compatible Apache-2.0 | **Oui** : Apache-2.0 (`LICENSE`, API GitHub `spdx_id`) | **Oui** : MIT (`LICENSE`, « Copyright (c) 2011-2024 Thesys Inc. ») |
| Maturité | **Bonne** : protocole v1.0 « stable », « breaking changes go into a future major version » | **Moyenne** : langage 1.x, mais le vocabulaire de composants est une bibliothèque 0.x |
| Indépendance fournisseur LLM/cloud | **Oui** : protocole agnostique du transport (A2A, MCP, AG-UI, HTTP) | **Oui** pour le langage ; « OpenUI Cloud » (Thesys) est optionnel et hors de notre chemin |
| Traduction vers `EphemeralUi` | **Partielle, démontrée ci-dessous** : sous-ensemble de présentation | **Partielle, démontrée ci-dessous** : sous-ensemble de présentation |

Conclusion : les deux formats sont admissibles. Ni l'un ni l'autre ne sait **nommer une source de données
GeoStudio** : leurs données sont inline (A2UI `dataModel`, OpenUI tableaux littéraux ou `Query(tool, …)`). Or
`EphemeralUi` n'admet que des sources référençant une collection ou un dataset existant et lisible (ADR 0043 § 1).
Le sous-ensemble traduisible **sans extension** est donc la présentation (texte, Markdown, onglets, séparateur,
mise en page). KPI, graphique et tableau exigent une extension GeoStudio du vocabulaire (§ 6, décision à prendre).

## 2. Licence

- **A2UI** : Apache-2.0, identique à GeoStudio. Les fichiers sources portent l'en-tête « Copyright 2024 Google
  LLC ». Si l'on reprend un jour des fixtures de conformance, conserver l'en-tête et la `NOTICE` éventuelle.
- **OpenUI** : MIT. Compatible ; reprendre un fichier imposerait de garder la notice de copyright Thesys.
- **Choix** : on n'importe ni SDK ni fixture. Les cas de test de C03/C04 sont écrits par nous ; les noms de nœuds
  et de propriétés relèvent de l'interface, pas d'une œuvre protégée.

## 3. Maturité (constat daté)

### A2UI

- `specification/versions.json` : v1.0 `current`, v0.9.1 et v0.9 `previous`, v0.8 `deprecated`.
- `specification/v1_0/README.md` : « This specification is stable. Breaking changes go into a future major
  version. » La v1.0 s'appelait auparavant v0.10.
- `docs/a2ui_protocol.md` : version 1.0, créé le 8 juin 2026, mis à jour le 15 décembre 2026.
- Schémas JSON normatifs (`specification/v1_0/json/*.json`), catalogue de base
  (`catalogs/basic/v1/catalog.json`, `catalogId` = `https://a2ui.org/specification/v1_0/catalogs/basic/catalog.json`),
  suite de conformance (`conformance/`), SDK Python, TypeScript, Dart, Swift.
- Activité : ~20 000 étoiles, publications quotidiennes (SDK Python `a2ui-core` v0.10.0 le 2026-12-22).
- Gouvernance : le dépôt est passé de `google/A2UI` à l'organisation `a2ui-project`.
- Point d'attention : v1.0 a renommé les clés réservées avec un `@` (`@path`, `@call`, `@catalogId`,
  `@accessibility`, `@metadata`). Un traducteur écrit sur un exemple v0.9 serait faux.

### OpenUI

- `spec/overview.md` annonce **1.0**, `spec/language.md` annonce **1.1** : incohérence de version interne au dépôt.
  On cible la révision lue et on la cite dans le code.
- Paquets : `@openuidev/lang-core` 1.4.1, `@openuidev/react-lang` 1.4.1, mais `@openuidev/react-ui` **0.20.8**.
  Or le langage ne fixe **aucun composant** : le vocabulaire (`Card`, `Table`, `BarChart`…) vient de la
  bibliothèque de référence `openuiLibrary` de `react-ui`, encore en 0.x. C'est la cible la moins stable.
- Activité : ~24 800 étoiles, publications quotidiennes, fixtures de conformance `spec/fixtures/1.0/`.
- Pièges vérifiés :
  - **Arguments positionnels** mappés « par l'ordre des clés Zod » (`language.md` § 2) : le traducteur doit figer
    l'ordre des propriétés de chaque composant, à la révision citée.
  - **Nom exporté ≠ nom du langage** : l'export `BarChartCondensed` s'appelle `BarChart` dans le langage,
    `LineChartCondensed` s'appelle `LineChart`. Se fier au champ `name:` de `defineComponent`.
  - **Philosophie d'erreur opposée à la nôtre** : OpenUI « drop and render » (composant inconnu retiré, argument
    excédentaire ignoré, la page s'affiche quand même ; `language.md` § 8.1). Notre traducteur est fermé par
    défaut : la même entrée produit un **refus**. Ne pas reprendre leur sémantique.

## 4. Écarts structurels avec `EphemeralUi`

| Sujet | A2UI 1.0 | OpenUI Lang 1.x | `EphemeralUi` (ADR 0043 § 1) | Règle du traducteur |
|---|---|---|---|---|
| Arbre | Liste d'adjacence plate, racine `id: "root"` | Programme `nom = Expression`, racine `root` | Une page, grille `layout.items[]` | Aplatir en grille (§ 7) |
| Données | `dataModel` inline, `@path`, gabarits de liste | Littéraux, `$variables`, `Query(tool, args)` | Sources = collections existantes | Donnée inline ou liaison : **refus** |
| Calcul | `@call` (fonctions du catalogue) | Opérateurs, ternaire, `@Each`, `@Fn(...)` | CEL `$expr` | **Refus** (pas de traduction d'expression en v1) |
| Actions | `action.event` (vers l'agent), `action.functionCall` (`openUrl`) | `@ToAssistant`, `@OpenUrl`, `@Set`, `@Run`, `Mutation` | Aucun natif à effet | **Refus** |
| URL | `Image.url`, `Video.url`, `AudioPlayer.url` | `Image(src)`, `@OpenUrl` | Aucune URL dans une entrée étrangère (§ 7) | **Refus** |
| Erreurs | Codes de validation (`UNALLOWED_PARENT`…) | Drop and render | Refus typé, aucune traduction partielle | Refus listant chemin, type, motif |

## 5. Table exacte A2UI 1.0 (catalogue de base) → natif

Entrée admise : une liste d'enveloppes `{"version": "1.0", ...}` portant uniquement `createSurface` (avec
`components`) puis zéro ou plusieurs `updateComponents` sur le **même** `surfaceId`, appliqués dans l'ordre. Le
`catalogId` doit être celui du catalogue de base ; un `@catalogId` de composant différent = refus. `dataModel`
non vide, `updateDataModel`, `deleteSurface`, `callRendererFunction`, `agentFunctionResponse`, `sendDataModel: true`
= refus. Propriétés communes : `id` (obligatoire, devient l'id du widget), `weight` (largeur relative dans un
`Row`), `@accessibility` absorbé uniquement sur les nœuds de présentation (le natif porte son propre nom
accessible) ; `@metadata` = refus.

| Nœud A2UI | Cible | Propriétés traduites | Refus |
|---|---|---|---|
| `Text` | `text` | `text` (chaîne littérale) → `props.text` ; `variant`, `weight` absorbés en mise en page | `text` = `@path` ou `@call` |
| `Column` | structure | `children` (liste d'ids) → empilement vertical | `children` gabarit (`{componentId, path}`) ; `justify`/`align` absorbés |
| `Row` | structure | `children` → côte à côte, largeur au prorata de `weight` | idem `Column` |
| `List` | structure | `children` liste d'ids, `direction` → comme `Column`/`Row` | `children` gabarit |
| `Card` | structure | `child` → aplati (pas de natif « carte ») | — |
| `Tabs` | `tabs` | `tabs[].title` (littéral) → `tabs[].label`, `tabs[].child` → `tabs[].items` | `title` lié |
| `Divider` | `richSection` | `props.markdown = "---"` ; `axis` vertical = refus | `axis: "vertical"` |
| `Modal` | — | — | Toujours (ouverture = action) |
| `Button` | — | — | Toujours (`action` obligatoire) |
| `Image`, `Video`, `AudioPlayer` | — | — | Toujours (URL) |
| `Icon` | — | — | Toujours (aucun natif) |
| `TextField`, `CheckBox`, `ChoicePicker`, `Slider`, `DateTimeInput` | — | — | Toujours (liaison bidirectionnelle vers le `dataModel` de l'agent) |
| Tout autre nom | — | — | `unknown_node` |

## 6. Table exacte OpenUI Lang (bibliothèque `openuiLibrary`, `react-ui` 0.20.8) → natif

Entrée admise : un programme texte, sans lignes `]]>openui:` (marqueurs de l'hôte = refus). Sous-ensemble de
syntaxe : statements `nom = Composant(args)` ; arguments littéraux (chaîne, nombre, booléen, `null`, tableau,
objet) ou référence à un autre statement. Refus : `$variable`, `Query`, `Mutation`, `Action(...)`, tout `@Nom`,
opérateur, ternaire, accès membre ; référence non résolue ou cyclique ; statement orphelin ; nom redéfini
(« last definition wins » n'est pas admis) ; absence de `root` (pas de repli sur le composant racine). Arguments
positionnels mappés dans l'ordre des clés Zod ci-dessous ; argument excédentaire = refus.

| Nœud OpenUI (ordre des args) | Cible | Propriétés traduites | Refus |
|---|---|---|---|
| `Stack(children, direction?, gap?, align?, justify?, wrap?)` | structure | `children` ; `direction: "row"` → côte à côte, sinon vertical ; le reste absorbé | — |
| `Card(children, variant?, …flex)` | structure | aplati comme `Stack` vertical | — |
| `CardHeader(title?, subtitle?)` | `richSection` | `## title` + `subtitle` en Markdown échappé | `url` si URL nue (autolien GFM) |
| `TextContent(text, size?)` | `text` | `text` → `props.text` ; `size` absorbé | — |
| `MarkDownRenderer(textMarkdown, variant?)` | `richSection` | `textMarkdown` → `props.markdown` (assaini au rendu, `richSection.tsx`) | `url` si lien, image, autolien, définition de référence ou balise HTML (ADR 0043 § 7) |
| `Tabs(items)` / `TabItem(value, trigger, content)` | `tabs` | `value` → `id`, `trigger` → `label`, `content` → `items` | — |
| `Separator(orientation?, decorative?)` | `richSection` | `"---"` | `orientation: "vertical"` |
| `Table(columns)` / `Col(label, data, type?)` | — | — | Données inline (cf. § 7) |
| `BarChart`, `LineChart`, `PieChart`, `Series`, `Slice`, autres graphiques | — | — | Données inline (cf. § 7) |
| `Image`, `ImageBlock`, `ImageGallery` | — | — | URL |
| `Button`, `Buttons`, `IconButton` | — | — | Action (un `Button` sans action envoie `continue_conversation`) |
| `Form`, `Input`, `TextArea`, `Select`, `DatePicker`, `Slider`, groupes de cases, `EditableTable` | — | — | Saisie renvoyée à l'agent |
| `Modal`, `Accordion`, `Carousel`, `Steps`, `Callout`, `CodeBlock`, cartes composites, `Tag`, `Icon`, `MetricIndicator*`… | — | — | Pas de natif équivalent en v1 |
| Tout autre nom | — | — | `unknown_node` |

## 7. Mise en page, bornes et motifs de refus (pour C02)

- **Aplatissement** : parcours en profondeur depuis la racine ; un empilement vertical incrémente `y`, un `Row`
  ou `Stack(direction: "row")` partage les 12 colonnes au prorata de `weight` (1 par défaut, minimum 1 colonne).
  Les nœuds de structure ne comptent pas comme widgets mais **comptent dans la profondeur**.
- **Bornes** (ADR 0043 § 1 et § 7) appliquées **avant** traduction : 32 000 caractères d'entrée, profondeur ≤ 8,
  puis ≤ 12 widgets après traduction. La sortie repasse toujours par le validateur `EphemeralUi`.
- **Motifs de refus proposés** (`Refusal` = liste de `{path, type, reason}`) : `unknown_node`, `unsupported_prop`,
  `binding` (`@path`, `$var`, `@call`, expression), `action`, `url`, `inline_data`, `limit`, `syntax`,
  `envelope` (A2UI : message ou version non admis). Déterministes : même entrée, même liste, même ordre.

## 8. Décision à prendre (hors spike)

Pour traduire KPI, graphique et tableau (les cas de #281), il faut que l'entrée étrangère **référence une
collection GeoStudio** au lieu de porter ses données. Deux voies, toutes deux permises par les formats :

1. A2UI : un catalogue GeoStudio (`catalogId` propre, composants `GeoIndicator`, `GeoChart`, `GeoTable` avec
   `collectionId` et champs) ; les catalogues multiples sont prévus par la spécification (« mixable catalogs »).
2. OpenUI : une bibliothèque étendue (`library.extend()`) avec les mêmes composants.

Sans cette décision, C03/C04 livrent le sous-ensemble de présentation des § 5 et 6, et refusent le reste avec
`inline_data`. Ces vocabulaires seraient une surface publique nouvelle : à arbitrer par Tanguy (amendement de
l'ADR 0043 § 7), pas à improviser dans un traducteur.

## Sources

- A2UI : <https://github.com/a2ui-project/a2ui> (`LICENSE`, `specification/versions.json`,
  `specification/v1_0/README.md`, `specification/v1_0/docs/a2ui_protocol.md`, `catalogs/basic/v1/catalog.json`,
  `python/a2ui_core/src/a2ui/core/basic_catalog/v1_0/components.py`).
- OpenUI : <https://github.com/thesysdev/openui> (`LICENSE`, `spec/overview.md`, `spec/language.md`,
  `docs/content/docs/openui-lang/specification/index.mdx`, `packages/react-ui/src/genui-lib/openuiLibrary.tsx`
  et les `schema.ts` des composants cités).
