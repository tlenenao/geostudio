# Proposition 03 — « Nordique »

## Intention
Une interface qui s'efface devant le contenu. Le territoire (la carte, les chiffres) est la seule chose
qui a de la couleur et du poids ; tout le reste est blanc cassé, gris chauds et filets fins. Là où l'outil
actuel dit « logiciel d'ingénieur », Nordique dit « publication soignée » : on se sent invité à montrer
quelque chose, pas à configurer quelque chose.

## Public
Agents de collectivités et élus (peu d'appétence SIG, besoin de calme et de lisibilité), citoyens en
consultation mobile, et géomaticiens qui apprécient une densité maîtrisée. Moins adapté aux
utilisateurs qui veulent un tableau de bord « vivant » très coloré.

## Cinq principes
1. **Un seul accent, le fjord.** Le bleu ne sert qu'à l'action, à la sélection et à la donnée. Aucun autre
   hue décoratif ; une terre cuite existe uniquement pour l'alerte (toujours doublée d'un texte).
2. **Le filet remplace l'ombre.** Cartes, champs, tableaux : un trait de 1 px. L'ombre n'apparaît que sur
   les panneaux flottants de la carte (elle dit « posé sur la carte »).
3. **Le blanc est une fonction.** Gouttières de 32 px, hero aéré, rythme de 4 px ; la respiration remplace
   les boîtes et les séparateurs lourds.
4. **Légèreté typographique.** Titres en graisse 300 à grande taille, corps en 400, jamais de gras lourd ;
   la hiérarchie vient de la taille et de la couleur du texte, pas du poids.
5. **Le mouvement est une politesse.** 150-250 ms, une courbe douce, un seul léger ressort (interrupteurs,
   boutons) ; tout s'arrête sous `prefers-reduced-motion`.

## Système visuel (et pourquoi)
- **Palette** : pierre chaude (`#F6F4F0` fond, `#FBFAF8` surface, `#26241F` encre) et sombre « charbon »
  (`#171715`). Accent fjord `#2C5B7A` en clair, `#8DB7D2` en sombre (éclairci pour rester AA). Les
  gris sont chauds : ils évitent la froideur « techno » reprochée à l'actuel sarcelle/gris d'usine.
  Les données (cartes choroplèthes, barres) utilisent la rampe de l'accent : on lit l'intensité, pas
  une teinte, ce qui reste lisible pour le daltonisme ; la zone inondable est en plus hachurée.
- **Typographie** : Outfit Variable (sans-serif géométrique, OFL, fichiers locaux ~50 Ko en latin),
  poids 300/400/500. Pas de police mono. Chiffres tabulaires dans les tableaux. Repli : Avenir Next,
  Segoe UI, system-ui.
- **Rayons** : 3 / 6 / 10 px (+ pilule pour chips et barre d'outils) : nets, sans gonflement « bulle ».
- **Ombres** : `none` par défaut ; `float` (flou large, très faible opacité) pour les panneaux de carte ;
  `overlay` pour menus et dialogues.
- **Mouvement** : 150 / 200 / 250 ms ; `cubic-bezier(.2,.7,.2,1)` pour les entrées, ressort doux
  `(.34,1.28,.64,1)` pour les interrupteurs et l'appui des boutons.
- **Icônes** : trait de 1,25 px, coins arrondis, jeu `<symbol>` inline (à remplacer par lucide en trait
  fin via `stroke-width` : un seul jeton `--gs-icon-stroke`).

## Contraste AA mesuré (WCAG 2.x, calcul de luminance relative)
| Couple | Clair | Sombre |
|---|---|---|
| Texte / fond | 14,1 | 15,2 |
| Texte / surface | 14,9 | 14,2 |
| Texte atténué / fond | 5,95 | 6,5 |
| Texte atténué / surface-2 | 5,5 | 5,6 |
| Accent (texte, liens) / fond | 6,6 | 8,4 |
| Accent / fond d'accent doux (chips) | 6,2 | 6,8 |
| Bouton primaire (texte / accent) | 7,3 | 7,8 |
| Alerte / fond | 5,6 | 8,5 |
| Bordure de contrôle `#6F6A60` / fond | 4,9 | 3,3 (3:1 requis) |

Tout le texte dépasse 4,5:1. Les filets décoratifs (`--gs-line`, ~1,3:1) sont volontairement faibles :
ils ne portent aucune information ; les contrôles de saisie, cases et interrupteurs utilisent le jeton
`--gs-control-border` (>= 3:1). Focus : anneau de 2 px accent + liseré de fond, visible partout. Cibles
tactiles : 44 px en mobile (chips, boutons, barre de navigation, visibilité des couches).

## Forces
- Très calme, très « publication » : élus et citoyens ne sont pas intimidés ; la carte respire.
- Abstraction exemplaire : l'accent est UN jeton ; changer le fjord en vert sapin = 11 valeurs dans
  `tokens.css`. Thème sombre résolu par `light-dark()` dans le même bloc `:root`.
- Coût de rendu quasi nul (pas d'ombres, pas de flous, pas de dégradés) ; compatible CSP stricte et export
  statique.
- Bon vieillissement : l'absence de tendance (pas de glassmorphism, pas de dégradés) évite le « daté ».

## Faiblesses
- Risque d'être jugé « froid » ou « fade » ; manque de signal pour les utilisateurs qui aiment les
  repères colorés (types d'objets, statuts) : un seul accent oblige à tout distinguer par icône et texte.
- Les types d'objets du catalogue se ressemblent ; la vignette en trait fin est élégante mais moins
  « sexy » qu'une vraie capture de carte (à compenser par de vraies vignettes en production).
- Un seul accent limite les graphiques multi-séries (au-delà de 5 séries : motifs, étiquettes directes).
- Filets fins : en plein soleil sur mobile ou écran bas de gamme, les séparateurs peuvent disparaître.
- Police variable : +~50 Ko à embarquer (latin seul), à arbitrer face au plafond de 640 Ko.

## Effort de mise en oeuvre (shell React / Radix / Tailwind v4)
**Faible à moyen (~2 à 3 semaines pour un SP).**
1. Remplacer le bloc de `shell/src/styles/tokens.css` par `tokens.css` (renommage `--gs-*` existants à
   cartographier : bg, surface, line, text, accent déjà proches ; ajouter `control-border`, `data-1..5`).
   Les 3 blocs clair/sombre actuels deviennent un seul bloc via `light-dark()` (Baseline 2024, OK pour les
   navigateurs cibles ; sinon conserver deux blocs).
2. `@theme` Tailwind v4 pointe déjà sur des variables : mapper `--color-*`, `--radius-*`, `--font-sans`.
3. Kit Radix (~45 composants) : pas de casse, tous les styles passent par des classes tokenisées ; le gros
   du travail est de retirer les ombres (`shadow-*` -> filet) et d'ajuster les rayons et les hauteurs.
4. Typographie : ajouter `@fontsource-variable/outfit` (latin) et retirer Archivo + IBM Plex Mono.
5. Thème des apps (`builder/theme.ts`) : inchangé (primary/background/surface/text/muted/border existent) ;
   la rampe `data-*` s'ajoute comme champ optionnel.
6. Web Components (Lit) : les variables CSS traversent le Shadow DOM, rien à adapter.
7. Vocabulaire : « Explorer / Carte / Tableau de bord / Données » (pas de jargon) ; états vides narratifs.
Risque principal : le plan de migration visuel des widgets existants à fort contraste (badges colorés).

## Contenu du dossier
`index.html` (3 écrans, bascule clair/sombre, mobile < 760 px) · `tokens.css` · `tokens.json` ·
`fonts/` (Outfit Variable, OFL) · `shoot.mjs` (captures) · `desktop-*.png`, `mobile-*.png`.
Aucune requête réseau à l'ouverture (vérifié par le script de capture).
