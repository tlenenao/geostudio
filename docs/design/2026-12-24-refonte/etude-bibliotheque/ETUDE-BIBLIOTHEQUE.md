# Étude — kit sur mesure ou bibliothèque UI pour la refonte de GeoStudio

> Nuit du 2026-12-24 · livrable d'étude, aucun code de production touché, aucun commit.
> Page de synthèse en tableau : [`COMPARATIF.md`](COMPARATIF.md). Mesures rejouables : [`bench/`](bench/).

## 0. En une phrase

**Garder le kit Radix maison derrière sa façade actuelle et le re-skinner par jetons** (option a),
en reprenant de shadcn/ui ce qu'il a de bon (le modèle « composant copié », pas son look). On ouvre
**une seule porte conditionnelle vers React Aria Components**, limitée à 2-3 composants SIG
complexes (arbre de couches à glisser-déposer au clavier, table dense virtualisée) et chargée dans
des chunks à la demande. Aucune bibliothèque « tout-en-un » (Mantine, Chakra, MUI, Fluent, Carbon)
ne passe les deux portes dures du dépôt : le **budget de bundle** pendant la cohabitation et
l'**unicité des jetons `--gs-*`**. Le DSFR est **juridiquement exclu**.

Le rendu « sexy » demandé ne viendra d'aucune bibliothèque. Il viendra des jetons et d'une
poignée de compositions signature. C'est le constat central de la section 2.

---

## 1. État actuel mesuré (pas recopié)

Mesures prises le 2026-12-23 sur `geostudio-design` (= `dev` @ `40f94a50d`) et sur le dernier
build présent (`geostudio/shell/dist`, 2026-12-22).

| Fait | Mesure | Comment |
|---|---|---|
| Composants du kit | **55** fichiers `.tsx`/`.ts` hors tests dans `shell/src/ui/kit/` (≈ 49 composants + 2 hooks + barrel), **2 368 lignes** | `ls`, `wc -l` |
| …dont adossés à Radix | **19** (Avatar, Checkbox, Combobox, Dialog, Drawer, Menu, Popover, Progress, Radio, Segmented, Select, Slider, Switch, Tabs, Toast, ToastLayer, Toolbar, Tooltip, Tree) | `grep -l @radix-ui` |
| Imports Radix hors kit | **2** fichiers (`App.tsx` : Tooltip/Toast providers ; `KitGalleryPage.tsx`) | idem |
| Paquets Radix | 17 paquets `@radix-ui/react-*` épinglés (1.x / 2.x) | `package.json` |
| Fichiers consommateurs du kit | **172** fichiers hors kit importent `ui/kit` | `rg` |
| Composants les plus consommés | Button 89 fichiers, Input 87, NativeSelect 58, LoadingState 51, Checkbox 33, ConfirmDialog 22, Textarea 21, PageTitle 21 ; **17 composants n'ont qu'un seul consommateur** | `rg -U` multi-lignes sur les imports |
| Tests vitest | **446** fichiers de test dans `shell/src`, dont **51** pour le kit ; **34** fichiers de test touchent aux polyfills jsdom liés à Radix (`hasPointerCapture`, `ResizeObserver`, `scrollIntoView`, `data-state`) | `rg` |
| E2E | 234 specs ; **102** s'appuient sur des rôles ARIA (`combobox`, `option`, `menuitem`, `dialog`, `tab`, `switch`, `slider`) ; **0** sélecteur Radix-spécifique | `rg` |
| Style des composants | Patron **déjà « shadcn »** : `cva` + `cn` (clsx + tailwind-merge) + utilitaires Tailwind sémantiques (`bg-accent`, `text-ink`, `border-rule`) | lecture de `Button.tsx` |
| Pont jetons → Tailwind | `@theme inline` dans `tokens.css` mappe 26 couleurs `--gs-*`, 3 rayons, 3 ombres, 3 polices | lecture |
| Style hors kit | **2 244** `className=` dans 199 fichiers ; 1 065 tailles de texte Tailwind brutes (`text-xs`…`text-2xl`), 96 `rounded-*`, 9 `shadow-*`, **0** `duration-*` | `rg -o` |
| Charge initiale | **571,8 Ko** bruts sur le build du 22/12 (le dernier rapport cite 584 Ko), seuil **640 Ko**, avec une règle de **marge minimale de 5 % (32 Ko)** dans `check-bundle-size.mjs` | `node scripts/check-bundle-size.mjs` |
| Marge réellement utilisable | **24 à 36 Ko bruts** (640 − 32 − 584 / 571,8) | calcul |
| Radix dans le bundle | ≤ **197 Ko bruts / 63 Ko gzip** pour les 17 paquets (borne haute, espaces de noms entiers conservés) | esbuild, voir `bench/` |
| CSP réelle | `style-src 'self' 'unsafe-inline'` (Traefik : `core/app/security/traefik_render.py:51` ; Helm : `values.yaml:237`) | `rg style-src` |
| Shadow DOM | **Aucun** `attachShadow` dans `shell/src` ni dans `sdk/`. Les widgets d'extension reçoivent le thème par variables `--gs-color-*`, `--gs-radius`, `--gs-font` (`builder/theme.ts`) | `rg` |
| Garde-fous a11y/style | Règles ESLint `panel-trigger-aria`, `label-no-aria-label`, `no-hardcoded-french` ; `lint:colors` (couleurs brutes interdites) ; `hGuard.test.ts` (hauteurs) ; `a11y-audit.spec.ts` (~17 pages) | `shell/eslint-rules/`, `package.json` |

### Deux corrections aux prémisses du brief

1. **La CSP n'interdit pas aujourd'hui le CSS-in-JS à l'exécution.** `style-src` contient
   `'unsafe-inline'` dans les deux rendus (Traefik et Helm). Emotion ou Griffel *fonctionneraient*.
   Ils restent à écarter, pour trois raisons : ils ferment la porte au durcissement
   (`'unsafe-inline'` → nonce/hash) ; ils injectent dans `document.head`, donc rien n'arrive dans un
   éventuel Shadow DOM ; ils ajoutent un coût d'exécution à chaque rendu. Dans la notation, c'est un
   **malus fort, pas un critère éliminatoire**.
2. **Le kit actuel est déjà un kit « shadcn-like ».** Les options (a) et (b) ne diffèrent que par la
   provenance du code source des composants, pas par l'architecture.

---

## 2. Ce que la question tranche vraiment

La demande de Tanguy mêle deux choses : changer de look facilement, et avoir un look plus
élégant. Aucune des deux ne dépend des primitives de comportement (focus trap, positionnement,
typeahead, ARIA). Elles dépendent de trois couches.

| Couche | Où elle vit aujourd'hui | Ce qui fait le « sexy » | Effet d'un changement de bibliothèque |
|---|---|---|---|
| 1. Jetons | `tokens.css` (3 blocs) + `@theme inline` | Palette, typographie, rayons, ombres, **durées et courbes (absentes aujourd'hui)** | Aucun. Il faut au mieux traduire `--gs-*` vers `--mantine-*`, `--chakra-*`, etc., donc maintenir **deux systèmes** |
| 2. Kit (55 fichiers) | `cva` + Tailwind | États (hover/focus/pressed), micro-interactions, densité | Réécriture des 55 fichiers, consommateurs inchangés si la façade tient |
| 3. Pages (199 fichiers, 2 244 `className`) | Tailwind direct | Mise en page, hiérarchie, respiration, compositions (cartes, panneaux flottants, états vides) | **Aucun.** Ce travail est le même quelle que soit la bibliothèque |

Conséquence chiffrée : le gros du travail de refonte est la couche 3 (plus de 1 000 tailles de texte
brutes, rayons, espacements) et la couche 1. Adopter une bibliothèque ne retire pas une seule de
ces tâches. Elle en ajoute 55 à 70 (couche 2 et tests) et une dette de cohabitation de styles
(Tailwind + CSS de la bibliothèque, ordre des `@layer`).

Les bibliothèques à identité forte (MUI, Fluent, Carbon, Spectrum) poussent même dans le mauvais
sens : leur look est leur produit. Les en sortir coûte plus cher que de partir d'un kit nu.

---

## 3. Critères et pondération

| # | Critère | Poids | Ce qu'on regarde |
|---|---|---:|---|
| 1 | Coût de migration | **20** | Fichiers et tâches touchés ; possibilité de strangler sans casser les 446 tests et 234 E2E |
| 2 | Look distinctif et thémabilité par variables CSS | **20** | Peut-on piloter 100 % du rendu par `--gs-*` sans second système de thème ? Le résultat ressemble-t-il à « la bibliothèque X » ? |
| 3 | Poids de bundle | **15** | Delta mesuré face à Radix, comparé à la marge utilisable de 24 à 36 Ko |
| 4 | CSP / pas de CSS-in-JS à l'exécution | **10** | Styles extraits au build ; compatibilité future nonce/hash |
| 5 | Accessibilité | **10** | Qualité ARIA/clavier/tactile, i18n des libellés internes (fr), compatibilité avec les règles ESLint locales |
| 6 | Cartes / SIG | **10** | Panneaux flottants non modaux, arbre de couches (réordonnable au clavier), tables denses (virtualisation, redimensionnement), sélecteur de couleur |
| 7 | Licence | **5** | Compatible Apache-2.0 **et** sans clause d'usage. **Éliminatoire** si incompatible |
| 8 | Maturité / maintenance | **5** | Dernière publication, rythme, bus factor |
| 9 | Shadow DOM / Lit / export statique | **5** | Styles qui traversent un shadow root, portails, runtime d'export autonome |

Chaque critère est noté de 0 à 5. Score = Σ (note / 5 × poids), sur 100.

---

## 4. Poids mesuré (pas recopié de bundlephobia)

Méthode (`bench/mesurer.sh`) : installation des candidats dans un répertoire jetable, **hors de
`shell/`**. Un même jeu de 10 primitives (Dialog, Popover, Menu, Select, Tooltip, Tabs, Checkbox,
Switch, Slider, Toast, plus Button et Provider quand la bibliothèque les impose) est bundlé par
esbuild (minifié, ESM, React externe, `NODE_ENV=production`). Le moteur de style est **inclus** :
Emotion pour Chakra et MUI, Griffel pour Fluent.

Limite assumée : pour les bibliothèques à espaces de noms (Radix, Base UI, Ark), l'objet entier est
conservé, ce qui donne des **bornes hautes**. Les tailles sont en Ko **bruts**, l'unité de la porte
`check-bundle-size.mjs`.

| Candidat (version du 2026-12-23) | JS brut | JS gzip | CSS à ajouter | Δ JS face à Radix | Tient dans la marge de 24 à 36 Ko en cohabitation ? |
|---|---:|---:|---|---:|---|
| Radix (`radix-ui` 1.9.1), référence | 180 | 58 | 0 (Tailwind) | 0 | déjà là |
| Carbon (`@carbon/react` 1.123.0) | 183 | 56 | **1 117 Ko** bruts (`styles.min.css`) ou Sass à compiler | +3 | non (CSS) |
| React Aria Components 1.23.0 | 235 | 74 | 0 (Tailwind) | +55 | **non dans le chunk initial** ; oui en chunk à la demande |
| Ark UI 5.40.3 | 249 | 71 | 0 (Tailwind) ou Panda | +68 | non |
| Mantine 9.9.1 | 258 | 80 | 94 Ko bruts (sous-ensemble), 310 Ko (`styles.css` complet) | +78 | non |
| MUI 9.6.0 + Emotion | 295 | 95 | 0 (runtime) | +114 | non |
| Base UI 1.10.0 (hors liste, cf. §5.k) | 305 | 102 | 0 (Tailwind) | +125 (borne haute) | non |
| Fluent UI v9.75.3 + Griffel | 403 | 112 | 0 (runtime) | +223 | non |
| Chakra 3.38.0 + Emotion | 523 | 140 | 0 (runtime) | +343 | non |
| DSFR 1.15.4 (vanilla) | 113 (module JS) | 29 | **711 Ko** bruts | n/a | non |

**Lecture :** aucune bibliothèque ne peut cohabiter avec Radix dans le chunk initial sans faire
sauter la porte de bundle. Toute migration de bibliothèque est donc soit un **big-bang** (remplacer
les 19 composants Radix dans une même release), soit une migration limitée aux **chunks chargés à
la demande** (éditeur de carte, builder, atelier de données). C'est l'argument quantitatif le plus
fort de l'étude. Le strangler composant par composant que le brief demande n'est possible sans
relever le seuil que si le nouveau code reste hors de la charge initiale. Or relever le seuil est
une rustine interdite par le message même de la porte.

Note React Aria : les chaînes i18n de toutes les locales sont embarquées (vérifié :
`fr-FR` présent dans `react-aria/dist/private/*/intlStrings.mjs`). Le plugin
`@react-aria/optimize-locales-plugin` 2.1.1 les réduit au français et à l'anglais : le delta réel
serait inférieur à +55 Ko.

---

## 5. Fiches candidats

Versions et licences relevées par `npm view` le 2026-12-23. Les points non vérifiables par le
registre l'ont été par recherche web (sources en §11).

### (a) Rester sur le kit Radix actuel et le re-skinner
- **Licence** : MIT. **Maintenance** : `radix-ui` 1.9.1 publié le 2026-12-23, actif.
  Point de vigilance : shadcn/ui a fait de **Base UI** son défaut pour les nouveaux projets
  (changelog de juillet 2026), mais déclare explicitement ne pas déprécier Radix.
- **Migration** : couche 2 seulement, sans changement d'API. Les 172 consommateurs, les 446 tests
  et les 234 E2E restent valides par construction.
- **Look** : contrôle total. Le kit est déjà piloté par `--gs-*` via `@theme inline`. Il manque
  les jetons de mouvement, d'espacement et d'échelle typographique, ainsi qu'une discipline dans
  les pages (1 065 tailles de texte brutes).
- **SIG** : `Tree` (105 lignes) et `DataTable` (124 lignes) sont maison et basiques (pas de
  virtualisation ni de redimensionnement). Les couches se réordonnent par boutons haut/bas
  (accessibles, mais sans glisser-déposer).
- **Faiblesse** : les composants complexes non fournis par Radix (Combobox, Tree, DataTable,
  ColorField, NumberField) restent notre responsabilité a11y.

### (b) shadcn/ui (composants copiés, Radix ou Base UI + Tailwind)
- **Licence** : MIT ; CLI `shadcn` 4.24.1. Depuis juillet 2026, Base UI est le défaut des nouveaux
  projets et Radix reste supporté (`init -b radix`).
- **Constat** : on fait déjà du shadcn sans le CLI. Importer ses sources apporterait des variantes
  et des composants tout faits (Sidebar, Calendar, Chart, Data Table avec TanStack) au prix d'un
  **look shadcn immédiatement reconnaissable**, l'inverse de l'objectif « distinctif ». À traiter
  comme **un catalogue à piller composant par composant**, pas comme une adoption.

### (c) Ark UI / Park UI
- **Ark UI** 5.40.3 (MIT) : headless, machines à états `zag-js`, riche (TreeView, ColorPicker,
  DatePicker, Splitter, Combobox, Tour). Supporte un environnement Shadow DOM (`EnvironmentProvider`).
- **Park UI** : le preset Panda (`@park-ui/panda-preset`) n'a **plus été publié depuis 2024-11-22**
  et le CLI est en 1.0.1 (2025-11). L'ensemble stagne. Il impose aussi **Panda CSS**, un second
  moteur de style à côté de Tailwind v4.
- **Bilan** : Ark seul vaut une alternative headless à Radix, mais il pèse +68 Ko et oblige à
  réécrire les 19 composants pour un gain SIG que React Aria couvre mieux.

### (d) Mantine 9
- **Licence** : MIT ; 9.9.1 publié le 2026-12-18 ; très actif, mainteneur principal quasi unique.
- **Style** : fichiers CSS (plus d'Emotion depuis la v7), variante `styles.layer.css` en
  `@layer mantine`, thème en variables `--mantine-*`. Le `MantineProvider` **injecte un bloc de
  variables au runtime** (nonce supporté).
- **Problème de fond** : c'est un second système de thème. Il faudrait un résolveur
  `--gs-*` → `--mantine-*` et une cohabitation Tailwind + CSS Mantine sur 199 fichiers de pages.
  +78 Ko JS et jusqu'à 310 Ko de CSS : incompatible avec la porte de bundle.
- **Atouts** : Tree, Combobox, dates, hooks ; documentation excellente.

### (e) Chakra UI v3
- **Licence** : MIT ; 3.38.0. Construit sur Ark UI. La documentation officielle confirme que v3
  **utilise toujours Emotion à l'exécution** ; le zéro-runtime (façon Panda) est un objectif à
  phases, non livré. Des billets tiers de 2026 affirment le contraire : ils sont démentis par la
  documentation officielle.
- **Bilan** : le plus lourd mesuré (+343 Ko), CSS-in-JS runtime, styles injectés dans `head`.
  **Écarté.**

### (f) MUI (Material UI 9) / Joy UI
- **MUI** 9.6.0 (MIT) : Emotion reste le moteur par défaut ; Pigment CSS (extraction au build)
  reste optionnel et son paquet est en 0.0.31. Look Material difficile à quitter. MUI X : Tree View
  sous MIT, mais **Data Grid Pro/Premium sous licence commerciale** (`SEE LICENSE IN LICENSE`), un
  piège pour les tables denses.
- **Joy UI** : bloqué en `5.0.0-beta.52`, plus publié depuis 2026-07, développement arrêté.
  **Écarté.**

### (g) Fluent UI React v9
- **Licence** : MIT ; 9.75.3, très actif (Microsoft). Excellente accessibilité, Tree et DataGrid.
- **Style** : Griffel (CSS-in-JS atomique), extraction possible via `@griffel/vite-plugin` 1.0.1
  (exige Vite 8). Problème ouvert connu : `FluentProvider` ne gère pas complètement le Shadow DOM.
- **Bilan** : +223 Ko et l'identité Microsoft 365 au premier coup d'œil, l'inverse du
  « plus sexy qu'ArcGIS ». **Écarté.**

### (h) React Aria Components (Adobe) + Tailwind
- **Licence** : **Apache-2.0**, la même que GeoStudio ; 1.23.0 publié le 2026-12-02 (Adobe, rythme
  mensuel).
- **Style** : aucun. États exposés en `data-*` et en render props ; plugin
  `tailwindcss-react-aria-components` 2.2.0 (Apache-2.0). Le pilotage 100 % `--gs-*` est préservé.
- **Accessibilité** : la référence du marché. Libellés internes traduits (fr-FR embarqué),
  interactions tactiles et clavier unifiées, annonces de lecteur d'écran.
- **SIG** : c'est là qu'il se distingue. Vérifié dans 1.23.0 : `Tree`, `GridList`, `Table` +
  `ResizableTableContainer`, `Virtualizer`, `useDragAndDrop` (**glisser-déposer au clavier et au
  lecteur d'écran**, Tree inclus), `ColorPicker`, `DatePicker`, `Autocomplete`. Le Toast est
  encore `UNSTABLE_`.
- **Coût** : réécrire les 19 composants Radix si on remplace tout ; adapter environ 34 tests à
  polyfills. Les E2E par rôle ARIA survivent. +55 Ko (moins après optimisation des locales).
- **Bilan** : **le meilleur candidat si l'on repartait de zéro** (cf. §6, score hors coût de
  migration), et la bonne cible pour les composants SIG complexes.

### (i) Carbon, Spectrum, DSFR
- **Carbon** (`@carbon/react` 1.123.0, Apache-2.0) : Sass, CSS précompilée de 1,1 Mo, look IBM
  très marqué. Le paquet déclare une **télémétrie à l'installation** (`@ibm/telemetry-js`, point
  d'envoi `www-api.ibm.com`, désactivable). À noter : `@carbon/web-components` 2.70.0 est construit
  sur **Lit**, ce qui intéresserait le SDK mais pas le shell. **Écarté pour le shell.**
- **React Spectrum S2** (`@react-spectrum/s2` 1.9.0, Apache-2.0) : styles par macro au build
  (zéro runtime), mais c'est le design d'Adobe et un paquet de 54 Mo décompressé. Son socle,
  React Aria, est retenu en (h) ; la peau Spectrum n'apporte rien. **Écarté.**
- **DSFR** (`@gouvfr/dsfr` 1.15.4) : code sous licence Etalab 2.0, mais **usage encadré par des
  CGU**. Le README dit, mot pour mot, « Utilisation interdite en dehors des sites Internet de
  l'État » : le DSFR « ne doit pas être utilisé par des entités extérieures à l'administration »
  et sa réplication est limitée aux domaines `.gouv.fr`. L'usage par une administration est
  « soumis à une demande d'agrément », et la police Marianne est exclue de la licence. Un produit
  open-source générique, déployé par des collectivités territoriales (qui ne sont pas « l'État »)
  sur leurs propres domaines, **ne peut pas l'embarquer**. **Éliminatoire.** On peut s'inspirer
  de ses *principes* (RGAA, contrastes, sobriété), sans copier ni code ni actifs.

### (j) Sur mesure total, sans Radix
- Primitives natives : `<dialog>` et l'API Popover sont disponibles dans les trois moteurs ; le
  positionnement ancré CSS n'est pas uniformément disponible, à vérifier au moment du choix, sinon
  `@floating-ui/dom` reste nécessaire.
- **Coût réel** : réimplémenter focus trap, `inert`, typeahead, navigation au clavier des menus et
  listes, gestion de pile des couches et des portails, Select accessible et Toast annoncé sur
  19 composants. C'est précisément la classe de défauts que le dépôt a déjà payée (piège n°10 :
  jsdom face au positionnement). Gain de bundle modeste (~100 à 150 Ko bruts au mieux) pour un
  **risque a11y élevé** et une maintenance perpétuelle. **Écarté.** Le gain de liberté visuelle est
  nul : Radix est déjà sans style.

### (k) Hors liste, à connaître
- **Base UI** 1.10.0 (MIT, équipe issue de Radix et Floating UI, défaut shadcn depuis juillet 2026) :
  c'est **le plan B naturel si Radix s'essouffle**. API proche de Radix, sans style. Mesuré à
  +125 Ko en borne haute (espaces de noms entiers) ; à remesurer composant par composant si on
  l'envisage.
- **Web Awesome** 3.16.0 (MIT, successeur de Shoelace) et **Spectrum Web Components** 1.12.6
  (Apache-2.0) : bibliothèques **Lit** natives. Elles ne sont pas pertinentes pour le shell React,
  mais candidates sérieuses pour fournir aux auteurs d'extensions SDK des primitives thémées par
  `--gs-*`. Sujet séparé (ADR 0040, plateforme universelle de composants).

---

## 6. Matrice de notation pondérée

Notes de 0 à 5. Poids : migration 20 · look 20 · bundle 15 · CSP 10 · a11y 10 · SIG 10 · licence 5 ·
maturité 5 · Shadow DOM/Lit 5.

| Option | Migr. | Look | Bundle | CSP | a11y | SIG | Lic. | Mat. | WC | **Score /100** | Hors migration (/80) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **(a) Kit Radix re-skinné** | 5 | 5 | 5 | 5 | 4 | 3 | 5 | 4 | 4 | **92** | 72 |
| (h) React Aria + Tailwind | 2,5 | 5 | 3 | 5 | 5 | 5 | 5 | 5 | 4 | **83** | **73** |
| (b) shadcn/ui (registre) | 4 | 3 | 5 | 5 | 4 | 3 | 5 | 5 | 4 | 81 | 65 |
| (j) Sur mesure sans Radix | 2 | 5 | 4,5 | 5 | 1,5 | 3 | 5 | 1 | 5 | 72 | 64 |
| (c) Ark UI (+ Park UI) | 2 | 4 | 3 | 5 | 4 | 4 | 5 | 3 | 4 | 71 | 63 |
| (d) Mantine 9 | 2 | 3 | 2 | 4 | 3,5 | 4 | 5 | 5 | 3 | 62 | 54 |
| (i) Carbon | 1 | 1 | 1 | 4 | 5 | 3 | 4 | 5 | 4 | 48 | 44 |
| (e) Chakra v3 | 1 | 3 | 0,5 | 1 | 4 | 4 | 5 | 4 | 1 | 46 | 42 |
| (f) MUI 9 / Joy | 1 | 1,5 | 2 | 1 | 4 | 4 | 4 | 4 | 1,5 | 44 | 40 |
| (g) Fluent UI v9 | 1 | 1 | 1 | 2 | 5 | 4 | 5 | 5 | 1 | 44 | 40 |
| (i) DSFR | éliminé (CGU : usage réservé à l'État, `.gouv.fr`) | | | | | | | | | **0** | 0 |

Lecture honnête : (a) gagne **parce qu'il est déjà en place**. Si on repartait de zéro, (h)
React Aria le devance d'un point grâce à l'a11y et au SIG. D'où la recommandation hybride : on ne
paie pas la migration générale, mais on prend React Aria là où il apporte quelque chose que Radix
n'a pas.

---

## 7. Recommandation

**Option (a) renforcée : kit Radix maison re-skinné par jetons, façade stable, et une porte
React Aria limitée aux composants SIG complexes chargés à la demande.**

Arguments, dans l'ordre de poids :

1. **Le look ne se joue pas dans la bibliothèque.** Le « sexy » tient aux jetons (couleur, type,
   rayons, ombres, **mouvement**), à la discipline des pages et à 5-6 compositions signature
   (carte d'objet, panneau flottant, état vide, palette de commandes, bandeau d'accueil). Aucune
   bibliothèque ne retire une seule de ces tâches.
2. **La porte de bundle interdit toute cohabitation** dans le chunk initial : marge de 24 à 36 Ko
   pour des deltas mesurés de +55 à +343 Ko. Seule une migration big-bang passerait, ce qui
   contredit le strangler et la règle « tout rouge est réel ».
3. **Un seul système de jetons.** `--gs-*` est déjà le contrat partagé avec le thème des apps
   (`builder/theme.ts`) et avec les widgets d'extension. Mantine, Chakra, MUI, Fluent et Carbon
   imposent chacun leur propre espace de variables, donc un pont à maintenir et une seconde
   vérité.
4. **Zéro régression mécanique.** La façade du kit est consommée par 172 fichiers ; la garder
   protège les 446 tests et les 234 E2E, qui reposent sur les rôles ARIA.
5. **La porte React Aria** traite le seul vrai manque fonctionnel (arbre de couches avec
   glisser-déposer accessible, table dense virtualisée) sans toucher la charge initiale : ces
   écrans sont déjà dans des chunks à la demande (`MapView`, `AppBuilderPage`, `SqlLabPage`…). La
   licence Apache-2.0 est identique à la nôtre.
6. **Plan B déjà identifié** : si Radix décroche, on bascule les 19 composants vers Base UI ou
   React Aria **à l'intérieur du kit**, sans toucher aux consommateurs. La façade est l'assurance.

Ce qu'on prend de shadcn/ui : la discipline « composant copié et possédé », et à l'occasion le
code d'un composant absent (Calendar, Sidebar), **re-stylé par nos jetons** avant de l'intégrer.

---

## 8. Plan de migration par étapes (strangler, composant par composant)

Unité d'estimation : une **tâche SDD** (une revue par tâche), soit environ une demi-journée de
session. Chaque étape se livre et se fusionne seule ; l'ancien look reste fonctionnel tant que la
suivante n'est pas faite.

| Étape | Contenu | Fichiers | Tâches | Filet |
|---|---|---|---:|---|
| **0. Jetons v2** | Direction retenue parmi p01-p10 → `tokens.json` (primitif → sémantique → composant) → `tokens.css` (3 blocs). Ajout au `@theme inline` : échelle typographique sémantique, rayons, ombres, **durées et courbes**, espacements de panneau. Thème « classique » conservé comme thème de repli | `tokens.css`, `tokens.test.ts`, `index.css` | 3-4 | `tokens.test.ts` (parité des 3 blocs) ; contrastes AA outillés |
| **1. Galerie de référence** | Capture Playwright de `KitGalleryPage` en clair et en sombre = référence visuelle du kit, avant et après chaque lot | 1 spec | 1 | E2E |
| **2. Kit, par familles** | Re-skin sans changement d'API, 6 lots : actions (Button, IconButton, Chip, Badge, Kbd) · champs (Input, Textarea, NativeSelect, Select, Combobox, NumberField, ColorField, Checkbox, Radio, Switch, Slider, Field, FileInput) · surcouches (Dialog, ConfirmDialog, Drawer, Popover, Menu, Tooltip, Toast*) · navigation (Tabs, Segmented, Breadcrumb, Toolbar, CommandPalette) · retours (Banner, EmptyState, LoadingState, Skeleton, Spinner, Progress, QueryErrorState) · structure (Panel, Section, Splitter, PageTitle, ItemCard, Table, DataTable, Tree) | 55 kit + 51 tests | 8-10 | vitest du kit ; `hGuard` ; ESLint a11y ; galerie |
| **3. Garde-fous anti-dérive** | Étendre `lint:colors` aux tailles de texte, rayons et ombres bruts (comme `check-arbitrary-text-size`), avec une liste de cliquet qui ne peut que descendre | scripts `lint:*` | 1-2 | CI |
| **4. Pages, par domaine** | Codemod puis revue : 1 065 `text-*` → échelle sémantique, 96 `rounded-*`, 9 `shadow-*`, vocabulaire humain (i18n). Lots : catalogue/accueil · éditeur de carte · builder · données/pipelines · alertes/admin | 199 fichiers | 6-8 | E2E complète ; `a11y-audit.spec.ts` ; cliquet de l'étape 3 |
| **5. Compositions signature** | Carte d'objet avec vignette, panneau flottant de carte (non modal, repliable), états vides illustrés, bandeau d'onboarding, transitions 150-250 ms avec `prefers-reduced-motion` | kit + 5-10 pages | 4-5 | E2E par feature ; audit a11y |
| **6. Porte React Aria (conditionnelle)** | Spike, puis `LayerTree` (Tree + `useDragAndDrop`) et `DenseTable` (Table + `Virtualizer` + redimensionnement) **dans les chunks de l'éditeur de carte et de l'atelier**, derrière la façade du kit ; `optimize-locales-plugin` fr/en | 2-3 composants | 4-6 | `.bundle-chunk-budgets.json` (budget par chunk) ; charge initiale inchangée ; a11y clavier E2E |
| **7. Clôture** | Suppression de l'ancien thème si abandonné, `livre.md`, historique, GAP, bilan de fonctionnalités | docs | 1 | portes CI |

**Total : 28 à 37 tâches**, soit 2 couloirs SDD. Sans l'étape 6 : 24 à 31. Pour comparaison,
une adoption de Mantine coûterait les étapes 0, 1, 3, 4 et 5 (identiques) **plus** 55 à 70 tâches
de couche 2, de pont de thème et de tests, et devrait se livrer en big-bang à cause du budget.

Ordre conseillé : 0 → 1 → 2 → 3 → 4 et 5 en parallèle par domaine → 6 → 7. L'étape 6 peut être
lancée seule à tout moment, puisqu'elle ne dépend que de la façade.

---

## 9. Risques

| Risque | Proba. | Impact | Parade |
|---|---|---|---|
| Re-skin « cosmétique » : jetons changés mais pages incohérentes (les 1 065 tailles brutes) | haute | fort | Étape 3 **avant** l'étape 4 : cliquet CI qui n'autorise que la baisse |
| Radix ralentit (l'équipe d'origine pousse Base UI) | moyenne | moyen | La façade isole ; plan B Base UI ou React Aria par composant ; veille trimestrielle `npm view radix-ui time.modified` |
| Deux bibliothèques headless (Radix + React Aria) = deux modèles mentaux, incohérences de focus et de portail | moyenne | moyen | React Aria limité à une liste fermée de composants nommés dans le kit ; aucun import direct hors kit (règle ESLint `no-restricted-imports`) |
| React Aria dans le chunk initial par accident (import depuis un composant commun) | moyenne | fort | `.bundle-chunk-budgets.json` + porte de charge initiale ; import dynamique imposé |
| Régression a11y sur Combobox, Tree, DataTable maison pendant le re-skin | moyenne | fort | `a11y-audit.spec.ts` + E2E par rôles ; falsification des filets (piège n°10) |
| jsdom et Radix (piège n°10) sur les nouveaux états animés | haute | faible | Polyfills locaux au fichier de test ; tester les états par `data-state`, pas par animation |
| Durcissement CSP futur (retrait de `'unsafe-inline'`) | faible | moyen | Aucun CSS-in-JS introduit ; vérifier que `themeToCssVars` (propriété `style` via CSSOM) reste autorisé |

---

## 10. Ce qui rendrait cette recommandation caduque

1. **Radix cesse d'être maintenu**, ou devient incompatible avec la version majeure suivante de
   React. Bascule vers **Base UI** (API voisine) ou **React Aria** : on réécrit les 19 composants
   dans le kit, sans toucher aux consommateurs. Environ 10 à 14 tâches.
2. **La porte React Aria ressort de l'étape 6 avec plus de 6 composants.** À ce stade, deux
   bibliothèques headless coûtent plus qu'une : on migre le reste du kit vers React Aria. La
   matrice place déjà (h) devant hors coût de migration.
3. **Le seuil de bundle est relevé fortement (≥ 800 Ko) par décision produit**, ou la charge
   initiale descend sous ~450 Ko après un découpage. Une cohabitation devient alors possible et
   Mantine ou Ark redeviennent discutables, sans gagner pour autant sur le look ni les jetons.
4. **Le shell doit être rendu dans un Shadow DOM** (shell embarquable comme Web Component, export
   d'apps encapsulé). Les portails vers `document.body` de Radix posent alors problème ; Ark
   (`EnvironmentProvider`) ou React Aria (`UNSAFE_PortalProvider`, exporté par `react-aria`) prennent l'avantage.
5. **Une décision produit vise explicitement les services de l'État** (domaines `.gouv.fr`, avec
   agrément). Le DSFR devient alors une **obligation** pour ces déploiements : il faudrait un thème
   DSFR distinct, pas un remplacement du kit.
6. **On renonce au rendu distinctif** au profit de la vitesse de livraison d'écrans d'admin
   standard. Une bibliothèque complète (Mantine) se défendrait pour un back-office séparé, mais
   pas pour le shell.

---

## 11. Sources

Registre npm (`npm view <paquet> version license time.modified dependencies`, 2026-12-23) pour
toutes les versions, licences et dépendances citées. Mesures de bundle : `bench/mesurer.sh`.
Code : `shell/` @ `40f94a50d`.

- [README DSFR, licence et restriction d'usage](https://github.com/GouvernementFR/dsfr), et
  `@gouvfr/dsfr/LICENSE.md` (paquet 1.15.4) ; [CGU du système de design de l'État](https://www.systeme-de-design.gouv.fr/version-courante/fr/composants) ; [Note SIG d'application du DSFR (2023)](https://www.systeme-de-design.gouv.fr/uploads/2_Note_SIG_d_application_du_DSFR_et_gouv_fr_13_07_2023_e4824418a3.pdf)
- [Chakra UI v3, annonce (Emotion conservé)](https://chakra-ui.com/blog/announcing-v3) ; [documentation Chakra](https://chakra-ui.com/docs) ; [performance du style](https://chakra-ui.com/guides/styling-performance)
- [Material UI v9, annonce (retrait d'Emotion « à venir »)](https://mui.com/blog/introducing-material-ui-v9/) ; [migrer vers Pigment CSS](https://mui.com/material-ui/migration/migrating-to-pigment-css/)
- [Griffel avec Vite](https://griffel.js.org/react/build-optimization/with-vite) ; [Fluent UI, problème Shadow DOM de FluentProvider](https://github.com/microsoft/fluentui/issues/30241)
- [shadcn/ui, Base UI par défaut (juillet 2026)](https://ui.shadcn.com/docs/changelog/2026-07-base-ui-default) ; [shadcn/ui, support de Base UI](https://ui.shadcn.com/docs/changelog/2026-01-base-ui)
- [Mantine, styles et `@layer`](https://mantine.dev/styles/mantine-styles) ; [variables CSS Mantine](https://mantine.dev/styles/css-variables)
- [React Aria, glisser-déposer](https://react-aria.adobe.com/dnd) ; [notes de version React Aria](https://react-aria.adobe.com/releases/) ; [Virtualizer](https://react-spectrum.adobe.com/react-aria/Virtualizer.html)
