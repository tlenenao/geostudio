# Étude d'architecture : l'abstraction du design de GeoStudio

> Nuit du 2026-12-24, étude seulement (aucune modification de `shell/src`). Base mesurée : `dev` @ `40f94a50d`.
> Objectif de Tanguy : **changer de look très facilement**.
> Prototype dans ce dossier : `tokens.json`, `themes/*.json`, `build-tokens.mjs`, `components.css`,
> `demo.html`, `capture.mjs`, `garde-css-compile.mjs`, captures `look-*.png`.

## 0. Verdict en dix lignes

1. Les fondations sont bonnes pour la **couleur** : 1 404 usages de classes couleur passent par des jetons,
   contre 2 classes de palette Tailwind et 18 `white`/`black` (presque tous sous pragma).
2. La **forme**, en revanche, n'est pas thémable aujourd'hui : `@theme inline` fige des **littéraux**.
   Les 182 usages de `rounded` / `-sm` / `-md` / `-lg`, les 29 `font-mono` et les 14 `shadow` nus sont
   compilés en dur (`border-radius: 4px`). Aucun jeton de mouvement ni de densité n'existe.
3. Le correctif tient en un seul fichier : rebrancher ces échelles sur des `var(--gs-*)` dans `@theme inline`.
   C'est **mesuré** : les fuites `border-radius`, `font-family` et `shadow` du CSS compilé passent de 7 à 0
   **sans toucher un seul composant**.
4. La source unique est `tokens.json` (format DTCG), organisée en trois couches : primitifs, sémantiques,
   composants. Un **look = un fichier `themes/<nom>.json`** qui ne surcharge que ce qui change
   (58 à 62 valeurs dans le prototype).
5. Le générateur est un script maison sans dépendance (229 lignes). Il émet un bloc CSS par look,
   `@theme inline`, et `resolved.json`. Il échoue sur une faute de frappe, une référence cassée,
   une palette incomplète, un contraste insuffisant (198 paires vérifiées) ou un littéral dans les composants.
6. La bascule à l'exécution se fait par attributs : `data-look`, `data-theme`, `data-density`, `data-motion`.
   Aucun style n'est généré à l'exécution, ce qui reste compatible avec une CSP sans `'unsafe-inline'`.
7. Les garde-fous sont prototypés et **falsifiés** (le défaut a été injecté, la garde a échoué, puis le défaut
   a été retiré). La plus forte est l'audit du **CSS compilé** avec cliquet : il voit ce qu'un grep rate.
8. La migration compte 16 tâches en 6 lots. Les lots 0 à 2 (9 tâches) suffisent à « changer de look
   facilement », avec zéro changement visuel au lot 0.

## 1. État des lieux mesuré

Les commandes sont reproductibles depuis `shell/`. Le corpus couvre 524 fichiers `.ts/.tsx` hors tests,
`.d.ts` et `generated/`.

| Mesure | Total | dont `ui/kit/` | Commentaire |
|---|---:|---:|---|
| Classes couleur sur jeton (`bg-surface`, `text-ink-2`…) | **1 404** | 196 | ✅ la couleur est déjà abstraite |
| Classes de palette Tailwind (`*-red-500`…) | 2 | 1 | dont `outline-blue-500` (`builder/GridCanvas.tsx:78`), **non vue** par `check-raw-colors` (sa regex ne couvre que `text|bg|border`) |
| `bg/text-white|black` | 18 | 4 | quasi tous sous pragma `gs-raw-color-ok` (impression, texte sur `--gs-color-primary`) |
| Hex entre guillemets dans `.ts/.tsx` | 96 (13 fichiers) | 0 | dont **28 dans `builder/theme.ts`**, parmi lesquels 22 sont des **copies** des sémantiques de `tokens.css` (risque de dérive) |
| Couleurs arbitraires `bg-[#…]` | 0 | 0 | ✅ |
| `rounded*` | 211 | 48 | `rounded-md` 85, `rounded` 80, `rounded-full` 30, `rounded-sm` 14, `rounded-lg` 3, `rounded-[var(--gs-radius)]` 9 |
| `shadow*` | 34 | 11 | `shadow` nu 14 (défaut Tailwind), `-sm/-md/-lg` 20 (sur jetons) |
| `font-mono` | 29 | – | figé à la compilation |
| `duration-*` / `ease-*` | 0 / 0 | – | 8 `transition*`, 4 `animate-*` ; aucun jeton de mouvement |
| `h-9` / `h-8` | 43 / 4 | 6 / 2 | hauteur des contrôles codée en dur, gardée par `hGuard.test.ts` ; aucune notion de densité |
| Tailles de texte `text-xs…4xl` | 1 127 | 57 | variables Tailwind par défaut (`var(--text-sm)`), donc thémables mais pas encore à nous |
| `style={{…}}` | 29 | 4 | appliqués par CSSOM (React), donc non bloqués par la CSP |
| Classes arbitraires `[var(--gs-color-*)]` | 123 | 1 | **second espace de noms** : celui du thème d'app (`--gs-color-text` à côté de `--gs-ink`) |

**Ce que Tailwind 4.3.3 compile réellement.** La sonde passe `@tailwindcss/node` et `oxide` sur `src/index.css`
et ses 15 890 candidats, soit 54,6 Ko de CSS. Résultats :

- `.rounded { border-radius: 0.25rem }`, `.rounded-md { border-radius: 4px }`, `.rounded-sm { 2px }`,
  `.rounded-lg { 8px }`. Tout est **littéral**. `@theme inline` recopie la valeur ; or `tokens.css` y met
  `--radius-md: 4px` et non une `var()`. Basculer le rayon au runtime est donc impossible aujourd'hui.
- `.font-mono`, `.font-ui` : piles de polices littérales, pour la même raison.
- `.shadow` : ombre par défaut de Tailwind (`rgb(0 0 0 / .1)`), qui ne suit pas le thème sombre.
- `.p-4 { padding: calc(var(--spacing) * 4) }` : tout l'espacement dépend d'**une** variable globale
  (voir §8 : levier rejeté).
- L'audit complet (`garde-css-compile.mjs`) relève **14 utilitaires qui fuient** : 5 rayons, 1 police,
  1 ombre, 4 fonds, 2 couleurs de texte, 1 contour.

**Les garde-fous qui existent déjà** et sur lesquels on s'appuie :

- `tokens.test.ts` : parité des 3 blocs, contraste AA des encres, surfaces et contours, aucun hex hors
  des blocs, présence de `prefers-reduced-motion` et `forced-colors`.
- `scripts/check-raw-colors.mjs` : classes de palette et hex hors du kit, pragma par ligne ou par région.
- `hGuard.test.ts` : liste blanche des fragments `h-8`.
- `rawControlGuard.test.ts` : **cliquet** par fichier avec une baseline JSON qui ne peut que baisser.

**Le thème des apps et le SDK.**

- `Theme` = `{ colors (6), font, radius, space }`. `themeToCssVars` et `themeToShellTokens` le posent sur
  la racine de la toile : par `style=` React (CSSOM) dans `AppRenderer.tsx:204`, par `setProperty` dans
  l'export statique `chooseRenderer.ts`.
- Les Web Components Lit héritent des variables CSS à travers le Shadow DOM. C'est vérifié : `gs-counter`
  lit `var(--gs-color-text, #0f172a)`. Le pont `WcHost` passe aussi `el.theme` comme objet.
- **Trou trouvé** : dans la sandbox iframe des extensions isolées (`public/sandbox/bridge.js`), le thème
  n'arrive **que** comme objet (`el.theme = state.theme`). Les variables CSS ne traversent pas une iframe,
  donc tout `var(--gs-*)` d'une extension isolée retombe sur sa valeur de repli.
- `lib/theme.ts` : `readToken()` sert MapLibre et les graphiques (13 appels). `onThemeChange()` n'observe
  **que** `data-theme` : un changement de look ne repeindrait pas la carte.

**La CSP réelle diffère du brief.** `core/app/security/traefik_render.py:51` et
`deploy/helm/geostudio/values.yaml:237` servent aujourd'hui `style-src 'self' 'unsafe-inline'`.
La contrainte « pas de style inline » est donc une **cible**, pas l'état actuel (piège n°12 : le récit
prime sur le code). L'architecture ci-dessous ne dépend pas de `'unsafe-inline'` et permet de le retirer.
La CSP ne bloque pas l'écriture par CSSOM (`el.style.setProperty`) ; elle bloque les attributs `style=""`
du balisage et les `<style>` injectés.

**Les propositions de la nuit ne sont pas interchangeables.** Les 9 dossiers `p0*` présents déclarent
entre 44 et 129 variables, sous 4 conventions de nommage (`--gs-*`, `--aur-*`, `--accent`, `--bg`).
Aucun ne peut remplacer un autre en changeant de fichier. Il manque un **contrat**, pas des couleurs.

## 2. Modèle de jetons à trois couches

| Couche | Rôle | Exposée en CSS ? | Qui la change | Exemples |
|---|---|---|---|---|
| **Primitive** | la matière : palettes, échelles de rayon, polices, durées, courbes | **Jamais** (résolue au build) | chaque look | `primitive.color.neutral.950`, `primitive.radius.lg`, `primitive.easing.spring` |
| **Sémantique** | le **contrat** stable, consommé par le kit, Tailwind, les apps, le SDK et MapLibre | oui, `--gs-<nom>` | un look re-mappe (ex. `radius.md → {primitive.radius.lg}`) | `--gs-surface`, `--gs-ink-3`, `--gs-on-accent`, `--gs-radius-md`, `--gs-duration-base`, `--gs-control-h` |
| **Composant** | dérogation **justifiée** d'un composant | oui, `--gs-<composant>-<prop>` | un look qui veut, par exemple, des boutons pilule et des cartes carrées | `--gs-button-radius`, `--gs-card-shadow`, `--gs-dialog-radius` |

Le contrat sémantique du prototype compte **75 jetons** :

- **Couleur (33)** : les 29 couleurs actuelles de `tokens.css` (dont les 4 de carte), plus `on-accent`,
  `on-danger`, `focus` et `scrim`. Les noms partagés avec `Theme` (`primary`, `text`, `muted`, `border`)
  sont des **alias générés** ; `background` et `surface` sont des jetons à part entière.
- **Ombre (3).**
- **Rayon (4)** : sm, md, lg, pill.
- **Police (3)** : ui, display, mono.
- **Typographie (9)** : 6 tailles, la graisse et l'approche des titres, la casse des étiquettes.
- **Mouvement (5)** : 3 durées, 2 courbes.
- **Densité (4)** : hauteur et marge des contrôles, gouttière, marge de panneau.
- **Bordure (1).**
- **Composant (13)** : bouton 4, champ 2, carte 3, dialogue 2, focus 2.

Règles :

1. **Primitive invisible.** Un composant ne peut pas écrire `var(--gs-teal-600)`, puisque ce nom n'existe pas.
   La sémantique est la seule porte, comme `can()` l'est pour l'autorisation.
2. **Noms conservés.** Le look `geostudio` reproduit `tokens.css` à l'identique : **32/32 en clair, 31/32 en
   sombre**. L'unique écart est volontaire : `--gs-control` sombre passe de `#667a80` à `#76868c` pour
   réutiliser un pas de la palette. Les 1 404 classes existantes restent valides.
3. **Couche composant parcimonieuse.** On ajoute un jeton composant seulement si un look réel en a besoin.
   Spectrum et Material en comptent des milliers, et c'est leur dette (voir §8).
4. **Nouveaux jetons qui corrigent des couplages réels.** `on-accent` remplace l'actuel
   `bg-accent text-surface` de `Button.tsx`, qui marche par chance : un look dont la surface est sombre
   en clair le casserait. `focus` remplace `ring-accent`.

## 3. Format source unique et génération

**Format : DTCG** (W3C Design Tokens Community Group). Il utilise `$value`, `$type` hérité des groupes,
et des références `{chemin.vers.jeton}`. Il est lisible par Style Dictionary 4+, Terrazzo, Tokens Studio
et Figma Variables via plugin, donc rien n'empêche d'adopter un outil plus tard.

Deux écarts assumés :

- **Modes** : la valeur sombre est dans `$extensions["org.geostudio"].dark`. C'est plus simple que le
  module « Resolver » de DTCG, encore jeune. Une référence se résout dans le mode courant, ce qui propage
  le sombre automatiquement : `field.bg → {semantic.color.raised}` devient sombre sans rien écrire.
- **Types composites** (`shadow`, `cubicBezier`) : chaînes CSS au lieu d'objets DTCG. Un validateur DTCG
  strict les refuserait ; un transform Style Dictionary de 10 lignes suffirait.

**Choix de l'outil.**

| Option | Pour | Contre | Verdict |
|---|---|---|---|
| **Style Dictionary 5** | standard de fait ; DTCG natif ; nombreuses plateformes (iOS, Android…) | ~10 dépendances transitives (glob, json5, lodash-es, tinycolor2, chalk…), donc surface npm-audit et licences (`check-licenses.mjs`, `check-npm-audit.mjs`) ; les modes et `@theme inline` demandent des formats maison ; contraste et complétude à écrire quand même | surdimensionné : on n'a qu'**une** plateforme, le CSS |
| Terrazzo (`@terrazzo/cli`) | DTCG strict ; plugin CSS avec modes | jeune, API mouvante ; mêmes besoins maison | à revoir si des apps natives arrivent |
| **Script maison** (`build-tokens.mjs`) | **0 dépendance**, Node 20 (contrainte CI, cf. `check-raw-colors.mjs`) ; 229 lignes **avec** les garde-fous ; même patron que les 20 scripts de `shell/scripts/` | à maintenir nous-mêmes | ✅ **retenu** |

**Sorties** (`node build-tokens.mjs`, ou `--check` en CI comme la dérive OpenAPI vers TS) :

| Fichier | Contenu | Taille (brut / gzip) |
|---|---|---|
| `build/<look>.css` | 1 bloc clair + bloc sombre système (media query) + bloc sombre explicite ; **valeurs résolues** | ~5,1 Ko / ~1,4 Ko par look |
| `build/modes.css` | `--gs-density`, `--gs-motion`, `--gs-touch-min` et leurs attributs | 0,4 Ko |
| `build/tailwind-theme.css` | `@theme inline` : couleurs, **rayons, ombres, polices, tailles, transition par défaut**, utilitaires `h-control`, `px-control-x`, `p-panel`, `gap-stack` ; **identique quel que soit le nombre de looks** | 2,3 Ko / 0,6 Ko |
| `build/resolved.json` | valeurs résolues par look et par mode, pour les tests de contraste, `readToken` (repli), `theme.ts` (fin des 22 hex copiés), le cœur (validation marque blanche) et `bridge.js` | – |

Le prototype a été **vérifié contre le Tailwind installé** (4.3.3, via `@tailwindcss/node`) :

```
.rounded { border-radius: var(--gs-radius-md); }
.rounded-md { border-radius: var(--gs-radius-md); }
.shadow { --tw-shadow: var(--gs-shadow-sm); … }
.font-display { font-family: var(--gs-font-display); }
.h-control { height: var(--gs-control-h); }
.text-sm { font-size: var(--gs-text-sm); … }
```

Décision de conception : les **références sont résolues au build**, et non émises en chaînes `var() → var()`.
Une propriété personnalisée qui en référence une autre se calcule **là où elle est déclarée**. Si l'on
écrivait `--gs-button-radius: var(--gs-radius-md)` sur `:root`, surcharger `--gs-radius-md` sur un
sous-arbre (la toile d'une app) ne changerait pas le bouton. C'est exactement pourquoi `tokens.css` utilise
`@theme inline`. Avec des valeurs résolues, `[data-look="x"]` fonctionne **sur n'importe quel élément**.
Seules exceptions, volontaires : la densité et le mouvement, qui sont des multiplicateurs à l'exécution.

## 4. Un thème = un fichier, forme comprise

`themes/aurore.json` (58 valeurs) et `themes/cadastre.json` (62 valeurs) ne contiennent **que** des
surcharges. `themes/geostudio.json` est vide à dessein : c'est la base. Un look peut changer :

| Axe | Jetons | Aurore | Cadastre |
|---|---|---|---|
| Palette | `primitive.color.neutral/brand/terrain` | blanc chaud, corail | gris papier, cobalt |
| **Rayons** | `semantic.radius.*`, `component.*.radius` | 8 / 12 / 24 px, boutons pilule | 0 / 0 / 2 px |
| **Élévation** | `semantic.shadow.*`, `component.card.shadow/border-width` | ombres diffuses teintées, cartes sans bordure | ombres « tampon » décalées, bordure 1,5 px |
| **Typographie** | `font.ui/display`, `type.text-*`, `heading-*`, `label-case`, `button.case/tracking` | titres serif, corps arrondi, plus grand | titres mono, étiquettes et boutons en capitales espacées, plus petit |
| **Mouvement** | `motion.duration-*`, `ease-*` | 240 / 420 ms, courbe **ressort** `linear()` | 60 / 100 ms, courbe sèche |
| **Densité de base** | `density.*` | contrôles de 44 px, marges larges | contrôles de 32 px, marges serrées |

Ce qu'un look **ne** change **pas** : la structure (mises en page, composition des pages), les icônes,
les illustrations, le vocabulaire. Ces aspects relèvent des propositions visuelles, pas de l'abstraction.
Si une proposition exige une autre **structure** (navigation latérale contre barre supérieure), c'est un
chantier de composants, pas un thème. Il faut le dire avant de promettre « un fichier ».

**Preuve.** `demo.html` charge les 3 CSS générés et `components.css`. Ce dernier ne contient **aucun**
littéral de style ; c'est vérifié par le générateur. La démo bascule en direct entre les looks, l'ambiance,
la densité et le mouvement, en ne posant **que des attributs**. Captures dans ce dossier :

- `look-geostudio-clair.png`, `look-geostudio-sombre.png`
- `look-aurore-clair.png`, `look-aurore-sombre.png`, `look-aurore-clair-compact.png`
- `look-cadastre-clair.png`, `look-cadastre-sombre.png`

Le même HTML et le même CSS de composants donnent trois produits visuellement distincts.

## 5. La bascule à l'exécution

| Attribut sur `<html>` (ou sur un sous-arbre) | Valeurs | Effet |
|---|---|---|
| `data-look` | `geostudio` (défaut, aussi sans attribut) / `aurore` / … / `tenant-<id>` | choisit le bloc généré |
| `data-theme` | absent (auto, suit l'OS) / `light` / `dark` | inchangé par rapport à l'existant (`lib/theme.ts`, tests, E2E) |
| `data-density` | absent / `compact` (×0,85) / `spacious` (×1,2) | multiplie `--gs-control-h`, `-px`, `gap`, `panel-pad` |
| `data-motion` | absent (suit `prefers-reduced-motion`) / `reduced` / `full` | multiplie les durées ; plancher à 0,01 ms |

Points de conception, tous vérifiés dans Chromium via Playwright :

- **Sélecteurs mutuellement exclusifs** par valeur de `data-look`. Le look par défaut cible
  `:root:not([data-look])` en plus de `[data-look="geostudio"]`, donc deux looks n'entrent jamais en
  conflit de spécificité.
- **Mouvement réduit = 0,01 ms, pas 0.** Une transition de durée nulle n'émet pas `transitionend`, et le
  code qui l'attend (sorties animées) resterait bloqué. C'est la même raison que le `0.01ms !important`
  actuel, qui reste en place comme ceinture.
- **Cible tactile.** `--gs-control-h` = `max(var(--gs-touch-min), base × densité)`, avec
  `--gs-touch-min: 44px` sous `(pointer: coarse)`. Mesuré : Cadastre compact donne 27 px à la souris et
  **44 px** sur iPhone 13 émulé. Sans cette borne, la densité aurait cassé l'exigence d'accessibilité mobile.
- **Aucune génération à l'exécution** : du JS qui pose des attributs, des feuilles statiques en
  `style-src 'self'`.

**Marque blanche par tenant.**

| Option | Mécanisme | CSP | Verdict |
|---|---|---|---|
| A. CSSOM | le shell lit la marque du tenant et fait `documentElement.style.setProperty(...)` | OK (le CSSOM n'est pas couvert) | flash du look par défaut au chargement ; valeurs non validées : ⚠️ pour l'aperçu seulement |
| **B. Fichier CSS servi par le cœur** | l'admin édite un **sous-ensemble** du contrat (palette accent, palette neutre optionnelle, échelle de rayons, police parmi une liste autorisée) ; le cœur **valide** (schéma, hex stricts, palette complète, contraste AA comme le générateur) puis sert `GET /looks/tenant-<id>.css` (cacheable, `'self'`) ; `<link>` dans `index.html` | OK, compatible sans `unsafe-inline` | ✅ **retenu** |
| C. Build par tenant | lancer le générateur Node par tenant | OK | lourd ; le cœur est en Python : non |

La règle de génération est simple : des valeurs résolues dans un gabarit. La porter en Python côté cœur
représente environ 40 lignes, contrôles inclus. **Le contrôle d'injection CSS est obligatoire** : on
n'accepte que `#rrggbb`, des enums et des longueurs bornées, jamais une chaîne libre. On garde A pour
l'aperçu en direct dans l'éditeur de marque.

**Toile des apps et SDK.**

- Le `Theme` d'app reste un choix d'**auteur**, appliqué en CSSOM sur la toile. À terme, `themeToShellTokens`
  écrit les **noms sémantiques** (déjà le cas pour `--gs-ink` etc.) en lisant ses sémantiques dans
  `resolved.json` (fin des 22 copies). Un auteur peut aussi choisir un look entier : `data-look` sur la
  racine de la toile, rendu possible par les valeurs résolues.
- **Web Components.** Les variables héritent à travers le Shadow DOM. On documente dans le SDK que le contrat
  public est la liste des `--gs-*` sémantiques (versionnée avec `SDK_VERSION`), et que les primitives
  n'existent pas.
- **Sandbox iframe.** `bridge.js` doit poser les variables du look et du thème sur le `:root` de l'iframe
  (environ 5 lignes, `setProperty` sur `resolved.json` fusionné avec `Theme`). Sinon les extensions isolées
  ne verront jamais le look.
- **MapLibre et graphiques.** `readToken` est inchangé, mais `onThemeChange` doit observer `data-look`,
  `data-density` et `data-motion` (une ligne). La symbologie **des données** ne suit pas le look :
  ce sont des données (pragma existant).

## 6. Garde-fous automatiques

| # | Garde | Statut | Ce qu'elle attrape | Falsifiée ? |
|---|---|---|---|---|
| G1 | `build-tokens.mjs --check` en CI | **prototypé** | sortie périmée ; jeton inconnu dans un look (faute de frappe) ; référence cassée ou circulaire ; **palette primitive surchargée à moitié** ; contraste < 4,5 / 3 sur **198 paires** (3 looks × 2 modes × 33) ; littéral dans `components.css` | ✅ 9 erreurs injectées, 9 détectées ; build périmé détecté |
| G2 | `garde-css-compile.mjs` : audit du **CSS compilé** + cliquet | **prototypé** | toute couleur, rayon, ombre, police, durée ou courbe littérale **quelle que soit l'écriture** (cva, gabarits, concaténation) ; baseline actuelle = 14 fuites | ✅ `GS_EXTRA=bg-red-500,rounded-xl,duration-300,shadow-2xl` donne 5 régressions et le code 1 |
| G3 | Élargir `check-raw-colors.mjs` | à faire (S) | préfixes `outline`/`ring`/`fill`/`stroke`/`divide`/`from`/`via`/`to`/`decoration`/`caret`/`accent`/`placeholder` ; arbitraires `-[#`, `rounded-[<non-var>]`, `shadow-[`, `duration-\d`, `ease-[` | trou réel : `outline-blue-500` passe aujourd'hui |
| G4 | Règle ESLint `geostudio/no-literal-style` | à faire (S) | objets `style={{ color: "#…", borderRadius: 6 }}` (29 sites) ; cliquet par fichier comme `rawControlGuard` | – |
| G5 | `tokens.test.ts` réécrit sur `resolved.json` | à faire (S) | parité par construction ; contraste pour **chaque** look | – |
| G6 | E2E : `KitGalleryPage` × looks (capture + axe-core) | à faire (M) | régressions visuelles et contraste non textuel | – |
| G7 | `tailwind-merge` connaît les nouveaux noms | à faire (S) | conflits silencieux mesurés (ci-dessous) | – |

G7 mesuré avec `tailwind-merge` 2.6.1 (celui du dépôt) :

- `twMerge("h-control h-9")` donne `"h-control h-9"` : **les deux sont gardés**, l'ordre du CSS décide.
- `twMerge("rounded-(--gs-x) rounded-full")` ne fusionne pas non plus ; c'est la syntaxe v4, inconnue de la 2.x.

Le dépôt utilise Tailwind v4 avec `tailwind-merge` 2.x. Il faut passer à la 3.x (la lignée v4) ou
`extendTailwindMerge` avec la liste générée.

**Effet mesuré du seul lot 0** : on importe `build/tailwind-theme.css` après `tokens.css` et on relance G2.
Les fuites passent de 14 à **7**. `border-radius` passe de 5 à 0, `font-family` de 1 à 0, `--tw-shadow`
de 1 à 0. Il reste les 7 `white`/`black`/`blue-500`, dont 6 sont des exceptions motivées.

## 7. Plan de migration incrémental

Tâches au format SDD (S ≈ ½ jour, M ≈ 1 jour, L ≈ 2 jours). Chaque lot laisse `dev` vert ; le lot 0 se vérifie
par **zéro diff visuel**.

| Lot | # | Tâche | Taille | Notes |
|---|---|---|---|---|
| **0 Fondation (aucun changement visuel)** | T1 | Déplacer `tokens.json`, `build-tokens.mjs` et `themes/` vers `shell/src/styles/tokens/` et `shell/scripts/` ; `npm run tokens` ; `--check` dans `npm run lint` | S | déjà prouvé : 32/32 et 31/32 identiques |
| | T2 | Remplacer les 3 blocs de `tokens.css` par `build/geostudio.css` et `tailwind-theme.css` ; garder `prefers-reduced-motion` et `forced-colors` ; réécrire `tokens.test.ts` sur `resolved.json` (G5) | M | rebranche d'office les 182 rayons, 14 ombres, 29 polices ; tester le rendu au pixel près sur la galerie du kit |
| | T3 | G2 (CSS compilé + cliquet) dans `lint` | S | baseline 7 après T2 |
| | T4 | G3 + corriger `GridCanvas.tsx:78` (`outline-blue-500` vers `outline-accent`) | S | |
| **1 Forme thémable** | T5 | Kit : `on-accent`/`on-danger`/`focus` à la place de `text-surface`/`ring-accent` (Button, Badge, IconButton, Chip…) | M | ~15 fichiers du kit |
| | T6 | Mouvement : les 8 `transition*` et 4 `animate-*` sur `--gs-duration-*`/`--gs-ease-*` ; Dialog/Drawer/Popover gagnent une entrée animée | M | Radix Presence : vérifier les sorties sous `data-motion=reduced` |
| | T7 | Densité : `h-9` vers `h-control` dans les 6 fichiers du kit, puis dans les 37 hors kit par cliquet ; `hGuard` mis à jour ; G7 (`tailwind-merge`) | M | **décision à consigner** : la convention CLAUDE.md « `h-9` par défaut » devient « `h-control` » |
| **2 Bascule** | T8 | `lib/theme.ts` : `data-look/density/motion` + persistance ; `onThemeChange` les observe ; réglage dans les préférences utilisateur | M | i18n FR/EN |
| | T9 | Convertir **une** proposition retenue de la nuit en `themes/<nom>.json` (contrat strict) ; E2E galerie × looks (G6) | M | c'est le vrai test du contrat |
| **3 Apps et SDK** | T10 | `builder/theme.ts` lit `resolved.json` (suppression des 22 hex copiés) | S | |
| | T11 | `bridge.js` pose les variables dans l'iframe sandbox ; test E2E d'extension isolée | S | trou actuel |
| | T12 | SDK : documenter et versionner le contrat `--gs-*` ; `gs-counter` sans repli hex | S | |
| **4 Marque blanche** | T13 | Cœur : schéma « marque » (sous-ensemble), validation (hex, enum, palette complète, contraste), `GET /looks/tenant-<id>.css`, audit, `can(user,"tenant.brand.manage")`, OpenAPI + types TS, inventaire | L | migration Alembic `tenant_id` et `audit_log` |
| | T14 | Shell : éditeur de marque avec aperçu CSSOM, `<link>` du look tenant | M | |
| **5 Purge** | T15 | Unifier `--gs-color-*` (thème d'app, 123 classes arbitraires) avec les noms sémantiques via alias, puis cliquet | M | |
| | T16 | G4 (ESLint `style={{}}`) et revue des 29 sites | S | |

Total : **16 tâches**, environ 12 à 14 jours. **Les lots 0 à 2 (9 tâches, ~6 à 7 jours) livrent l'objectif**
« changer de look facilement ». Le reste étend l'objectif aux apps, au SDK et aux tenants.

## 8. Ce qui peut mal tourner

1. **Contraste ne veut pas dire distinction.** Dans Aurore, l'accent corail (`#b83a27`) et le danger hérité
   (`#9a2c45`) passent tous les contrôles WCAG, mais « Créer » et « Supprimer » se ressemblent
   (`look-aurore-clair.png`). Aucune garde automatique ne le voit. Il faut une contrainte d'écart de teinte
   (ΔE OKLCH entre `accent` et `danger`, à calibrer) ou une revue humaine obligatoire d'un nouveau look.
2. **Looks hybrides par surcharge partielle.** **Vécu sur ce prototype** : Aurore sombre affichait la carte
   sarcelle du look par défaut, faute d'avoir surchargé `terrain.*-night`. Une garde est ajoutée : une palette
   primitive surchargée doit l'être en entier. Elle a été falsifiée. Le même risque existe sur les groupes
   sémantiques (changer `radius.md` sans `radius.lg`) ; c'est un jugement de design, non automatisable.
3. **Explosion de la couche composant.** Chaque « petit cas » ajoute un jeton. Au-delà de ~30 jetons
   composant, le contrat devient illisible et chaque look doit tout redéfinir. Règle : aucun jeton composant
   sans look réel qui diverge.
4. **Densité par `--spacing` : tentant, rejeté.** Tailwind v4 calcule tout l'espacement à partir d'une seule
   variable. La changer redimensionne aussi les `w-64` des panneaux, les marges des cartes, les grilles :
   c'est un zoom, pas une densité. D'où les 4 jetons dédiés, au prix d'une migration `h-9` vers `h-control`.
5. **Ordre et spécificité.** Le prototype évite les conflits par des sélecteurs mutuellement exclusifs. Un
   futur `[data-look]` imbriqué (look tenant dans une toile d'app dans le studio) ou un `[data-theme]` sur un
   sous-arbre demandera des tests dédiés. Le sombre d'un sous-arbre n'est **pas** couvert aujourd'hui.
6. **`tailwind-merge` désaccordé.** C'est mesuré (§6) : le dépôt combine Tailwind v4 et `tailwind-merge` 2.x.
   Toute nouvelle échelle nommée crée des conflits **silencieux**.
7. **Polices et budget.** Chaque look qui apporte sa police ajoute ses `woff2` : Archivo latin pèse 34,9 Ko
   à lui seul. Ce ne sont pas des octets JS (le plafond de 640 Ko vise le bundle), mais c'est du temps de
   premier rendu. Règle : `@font-face` déclaré dans le CSS du look, donc chargé seulement s'il est actif,
   `font-display: swap`, au plus 2 familles par look. Le prototype utilise des piles système, d'où un rendu
   de repli sur Linux (Ubuntu/DejaVu) dans les captures.
8. **Consommateurs JS.** MapLibre, les graphiques et le canvas ne lisent pas `var()`. Un changement de look
   sans re-rendu laisse une carte de l'ancien look. `onThemeChange` doit être étendu (T8) et chaque
   consommateur testé.
9. **Durées nulles.** Traité (plancher 0,01 ms), mais tout code qui attend `transitionend`/`animationend`
   doit être relu au lot 1.
10. **Le lot 0 n'est pas strictement « zéro diff ».** `--gs-control` sombre change d'une nuance (assumé, AA
    conservé). Le `shadow` nu passe de l'ombre Tailwind à `--gs-shadow-sm`, une différence visible de 1 px
    sur 14 sites. À valider sur captures avant fusion.
11. **Trois blocs par look, pas un.** Le brief demande « un bloc `:root` ». Avec le mode auto (OS) et le mode
    explicite, la sortie a 3 blocs ; la **source**, elle, reste un fichier. On pourrait obtenir un seul bloc
    avec `light-dark()` (Chrome 123, Firefox 120, Safari 17.5), mais cette fonction ne traite que les
    couleurs (les ombres devraient être recomposées) et elle exclut les vieux Firefox ESR encore présents
    en collectivité. Puisque la sortie est générée, la duplication ne coûte rien : on garde 3 blocs.
12. **Écarts DTCG.** Les modes en `$extensions` et les composites en chaînes sont propriétaires. Adopter Style
    Dictionary plus tard coûterait 2 transforms ; c'est un risque faible et connu.
13. **Marque blanche et injection.** Un champ « CSS libre » serait une faille (exfiltration par
    `background: url()`). Seules des valeurs typées et validées par le cœur sont acceptables.

## 9. Mode d'emploi du prototype

```bash
cd docs/design/2026-12-24-refonte/etude-abstraction
node build-tokens.mjs            # régénère build/ (✓ 3 looks × 2 modes × 75 jetons ; 198 paires de contraste)
node build-tokens.mjs --check    # porte CI : échoue si build/ est périmé ou si une règle casse
xdg-open demo.html               # bascule look / ambiance / densité / mouvement ; ?look=aurore&theme=dark
node capture.mjs                 # régénère les 7 captures look-*.png
cd ../../../.. && node docs/design/2026-12-24-refonte/etude-abstraction/garde-css-compile.mjs   # audit du shell réel
```

Créer un look = copier `themes/cadastre.json`, changer les valeurs, lancer `node build-tokens.mjs`, ajouter
un `<link>`. **Aucune ligne de `components.css` ne change.**
