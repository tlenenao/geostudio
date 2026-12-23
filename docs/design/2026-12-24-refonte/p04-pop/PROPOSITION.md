# Proposition 04 — « Pop »

## Nom et intention
**Pop** : néo-brutalisme joueur. Bordures encre de 3 px, ombres dures décalées, aplats francs (jaune, rose, bleu, menthe), coins semi-arrondis, Nunito en graisses 800-900, micro-animations à ressort. L'intention est de dédramatiser le SIG : une carte doit donner envie de cliquer comme une appli grand public, tout en gardant un texte très lisible (contrastes 9:1 à 17:1) pour un usage professionnel.

## Public
Agents de collectivités non géomaticiens en premier (accueil, onboarding en 3 étapes, vocabulaire humain), puis analystes. Élus et citoyens en consultation (mobile). Moins adapté aux experts qui veulent une densité maximale.

## 5 principes
1. **Tout est un objet tangible** : chaque carte, bouton ou panneau a un contour encre et une ombre dure ; on voit ce qui se clique.
2. **La couleur sert un rôle, jamais seule** : jaune = sélection/action, rose = créer, bleu = information, menthe = succès ; chaque type d'objet a aussi une icône et un libellé.
3. **Le texte reste sobre** : les aplats vifs portent toujours de l'encre (jamais de blanc sur couleur vive) ; le gras est réservé aux titres et libellés.
4. **Le mouvement confirme l'action** : survol = l'élément se soulève, clic = il s'enfonce dans son ombre, ressort court (120-320 ms) ; désactivé sous `prefers-reduced-motion`.
5. **Dédramatiser sans infantiliser** : ton chaleureux (« On cartographie quoi aujourd'hui ? »), états vides accueillants, mais structure et libellés métier inchangés.

## Palette (jetons dans `tokens.css`)
- Encre `#16121A` / crème `#FFF6E0` : fond crème chaud en clair (pas de blanc clinique), encre quasi noire pour bordures et texte. En sombre, nuit violette `#17131F` et bordures crème : le contour reste la signature.
- Accents `#FFD23F` jaune, `#FF74B8` rose, `#5B9BFF` bleu, `#5EEAB4` menthe, identiques en clair et sombre (ils portent de l'encre dans les deux cas). Versions « soft » assombries en mode sombre pour les fonds de sélection.
- Choix : 4 teintes franches bien espacées en teinte, suffisamment claires pour que l'encre passe largement AA, ce qui évite d'avoir à ajuster par thème.
- Bascule clair/sombre : `light-dark()` + `color-scheme` piloté par `data-theme`, donc UN seul bloc `:root` porte les deux valeurs (une ligne `:root[data-theme="dark"]{color-scheme:dark}` suit le bloc).

## Typographie
**Nunito Variable** (OFL, fichiers locaux latin + latin-ext, ~100 Ko), graisse 600 corps, 800 libellés, 900 titres. Ronde, très lisible en petit, accents français corrects ; pile de repli `ui-rounded`/`system-ui`. Échelle 13 / 15 / 16 / 20 / 28 / 40 px. Remplace Archivo + Plex Mono (le mono n'est plus omniprésent).

## Rayons
10 / 16 / 24 px et pilule 999 px : boutons, puces, onglets en pilule (action), cartes et panneaux à 24 px (contenant), champs à 16 px. Arrondi généreux mais pas bulle : le côté « brutaliste » reste visible via les bordures.

## Ombres
Aucun flou : décalage dur 3 / 5 / 8 px de la couleur d'encre (noir pur en sombre). Repos 5 px, survol 7-8 px avec translation -2 px, appui 0 px avec translation +3 px : l'effet « bouton physique » donne un retour immédiat sans animation lourde.

## Mouvement
120 ms (appui), 200 ms (survol), 320 ms (apparition d'écran, bascule d'appareil). Courbe ressort `cubic-bezier(.34,1.56,.64,1)` pour les éléments qui se soulèvent, `ease-out` sinon. Vignette « idée de carte » qui oscille doucement ; logo qui pivote. Tout est coupé par `prefers-reduced-motion`.

## Forces
- Identité immédiate et mémorable, très éloignée d'ArcGIS et de l'esthétique « outil d'ingénieur ».
- Hiérarchie très lisible : contours épais = zones cliquables évidentes, bon pour les débutants et le tactile.
- Contrastes élevés (texte ≥ 8,9:1), bordures 3 px = indicateurs non-texte très au-dessus de 3:1.
- Se décline à coût quasi nul en clair/sombre ; les jetons sont simples (peu de teintes).
- Les widgets de tableau de bord colorés rendent les KPI attractifs pour les élus.

## Faiblesses
- Visuellement bruyant en forte densité : tableaux, inspecteurs chargés, listes de 200 couches perdent en finesse (les bordures épaisses mangent de la place).
- Ton ludique risqué pour certains contextes institutionnels (préfecture, rapports officiels) : prévoir un jeu de jetons « sobre » (bordure 1-2 px, ombre 2 px, une seule teinte) pour l'export d'apps.
- Les ombres dures disparaissent presque en mode sombre (noir sur nuit) : la bordure crème compense mais l'effet de relief est moindre.
- Les couleurs de la carte réelle (symbologie utilisateur) entrent en concurrence avec des chromes très saturés ; il faut garder l'UI neutre autour de la carte (panneaux blancs/surface).
- Nunito ajoute ~100 Ko hors bundle JS (fichier statique) mais pèse sur le premier rendu.

## Effort de mise en oeuvre (shell React/Radix/Tailwind v4)
**Moyen (≈ 6-9 jours).**
- Jetons : remplacer `shell/src/styles/tokens.css` (mapper `--gs-*` sur ces variables) et exposer en `@theme` Tailwind v4 ; `builder/theme.ts` reçoit les mêmes jetons (primary = accent-1/2, border = encre).
- Kit Radix (~45 composants) : peu de logique à changer, car tout passe par classes ; il faut surtout recâbler bordure 3 px, ombre dure et états `:hover/:active` dans une poignée de recettes partagées (Button, Card, Input, Select, Tabs, Badge, Dialog, Popover). Radix gère déjà le focus et l'accessibilité.
- `light-dark()` : supporté par les navigateurs récents (Chromium 123+, Firefox 120+, Safari 17.5+) ; sinon dupliquer les valeurs en `[data-theme]`.
- SDK Web Components : les variables CSS traversent le Shadow DOM, aucun changement d'architecture. CSP : zéro style inline généré ; animations en CSS pur.
- Polices : Nunito en `@fontsource-variable/nunito` (déjà la voie prévue), hors plafond 640 Ko du bundle JS.
- Refonte des écrans : le catalogue (hero, puces, vignettes générées) et la carte (panneaux flottants, feuille basse mobile) demandent un travail réel de mise en page ; le constructeur de dashboard est le plus délicat (poignées de redimensionnement et surbrillance de sélection à adapter).

## Contraste AA mesuré (WCAG 2.x, rapport calculé sur les valeurs des jetons)
| Paire | Rapport |
|---|---|
| Clair : texte / fond | 17,18 |
| Clair : texte / surface | 18,49 |
| Clair : texte atténué / fond | 8,90 |
| Clair : texte atténué / surface | 9,58 |
| Encre / jaune, rose, bleu, menthe | 12,81 / 7,43 / 6,67 / 12,24 |
| Clair : focus `#2F54FF` / fond | 5,09 (non-texte ≥ 3) |
| Clair : danger `#C81E3A` / surface | 5,67 (corrigé : `#E5384F` ne donnait que 4,19) |
| Sombre : texte / fond | 16,98 |
| Sombre : texte / surface | 14,97 |
| Sombre : texte atténué / surface | 9,79 |
| Sombre : texte / fonds « soft » (jaune, bleu) | 9,67 / 11,26 |
| Sombre : danger / surface | 7,34 |
| Sombre : focus jaune / fond | 12,65 |
| Bordures (3:1 requis) clair / sombre | 17,18 / 16,98 |

Tous les couples de texte dépassent 4,5:1. Hors contraste : focus visible (anneau 3 px), cibles 44 px (boutons, onglets mobiles, interrupteurs 56×32 + zone), état porté par icône + texte + contour, `prefers-reduced-motion` respecté, onglets au clavier (flèches).

## Fichiers
`index.html` (3 écrans à onglets, bascule thème, responsive 390 px avec barre d'onglets basse et feuille de couches), `tokens.css`, `tokens.json`, polices locales + licence OFL, `shots.mjs` et les 7 captures PNG. Aucune requête réseau à l'ouverture (vérifié).
