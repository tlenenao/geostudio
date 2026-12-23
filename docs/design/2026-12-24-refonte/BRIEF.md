# Brief commun — refonte du design de GeoStudio (nuit du 2026-12-24)

Demande de Tanguy : « une refonte complète du design : 1) que l'abstraction soit très importante pour
changer facilement de look ; 2) un design beaucoup plus fluide, élégant et moderne. Là c'est trop
techno : il faut que ce soit plus sexy et plus user-friendly qu'ArcGIS. 10 propositions visuelles
différentes ; étudier une solution full personnalisée ou l'intégration d'une bibliothèque UI. »
Cette nuit = EXPLORATION ET ÉTUDE. On ne modifie PAS le code de production du shell (`shell/src`).

## Le produit (à comprendre avant de dessiner)
GeoStudio : plateforme d'applications géospatiales open source (Apache-2.0). Le shell React offre : un
catalogue (cartes, tableaux de bord/apps, jeux de données, pipelines), un éditeur de cartes (couches,
symbologie, mesure, croquis), un constructeur d'apps/dashboards no-code (widgets, inspecteur, modes
édition/aperçu/exécution), un atelier de données, des alertes, de l'administration. Public visé :
agents de collectivités, géomaticiens, analystes, élus et citoyens (consultation), pas seulement des experts SIG.
Langue : français (accents corrects). Tout est « config-driven » : l'abstraction visuelle doit rester
déclarative (jetons, thèmes), jamais de style codé en dur dans les composants.

## Constat actuel (à dépasser)
Palette sarcelle/gris d'usine, police Archivo + IBM Plex Mono omniprésente, jargon (« item », « dataset »,
« pipeline »), densité d'outil d'ingénieur, peu d'animation, états vides secs. Fondations existantes :
`shell/src/styles/tokens.css` (jetons `--gs-*`, 3 blocs clair/sombre), kit Radix de ~45 composants dans
`shell/src/ui/kit/`, Tailwind v4, `shell/src/builder/theme.ts` (thème des apps : primary, background,
surface, text, muted, border).

## Les écrans de référence (mêmes contenus pour toutes les propositions, pour comparer à armes égales)
1. **Accueil / catalogue** : recherche globale (⌘K), bouton « Créer », filtres (type, thème, auteur),
   grille de cartes d'objets avec vignette. Données d'exemple : « Plan local d'urbanisme », « Zones
   inondables (PPRI) », « Mobilité douce — tableau de bord », « Arbres remarquables », « Collecte des
   déchets — tournées », « Enquête de terrain — voirie ». Un bandeau d'accueil/onboarding et un état vide.
2. **Éditeur de carte** : carte plein cadre, panneau de couches (réordonnables, visibilité, opacité),
   panneau de symbologie (couleur, classes, légende), barre d'outils (mesure, croquis, recherche
   d'adresse), fond de carte, échelle, boussole. La carte est SIMULÉE (SVG/CSS : fond, routes, zones
   colorées, points) — aucun tuile externe.
3. **Constructeur de tableau de bord** : canevas de widgets (carte, 3 indicateurs chiffrés, graphique en
   barres, liste/table, filtre), inspecteur de propriétés à droite, bascule Édition | Aperçu |
   Publier, sélecteur d'appareil (ordinateur/tablette/mobile).
4. **Mobile (390 × 844)** : le catalogue ET la carte consultée au doigt.

## Qualité attendue
- Plus engageant, chaleureux et fluide qu'ArcGIS : hiérarchie claire, respiration, micro-interactions
  CSS (survol, focus, transitions 150-250 ms, ressort doux), états vide/chargement soignés, vocabulaire
  humain (« Carte », « Données », « Tableau de bord »), actions principales évidentes.
- Accessibilité : contraste AA minimum (texte 4,5:1), focus visible partout, cibles tactiles >= 44 px
  sur mobile, `prefers-reduced-motion` respecté, pas d'info portée par la seule couleur.
- Clair ET sombre pour chaque proposition (bascule fonctionnelle par un attribut `data-theme`).
- ABSTRACTION : 100 % des choix visuels passent par des variables CSS déclarées dans UN bloc `:root`
  (couleurs, rayons, ombres, espacements, typographie, durées, courbes). Changer de look = remplacer ce
  bloc. Fournir aussi `tokens.json` (les mêmes jetons, structurés primitif → sémantique → composant).
- Hermétique : aucune requête réseau à l'ouverture du HTML (pas de CDN, pas de Google Fonts). Polices :
  pile système, ou fichiers locaux récupérés par `npm pack @fontsource-variable/<nom>` (licence OFL) puis
  copiés dans le dossier de la proposition. Pas de bibliothèque JS requise : HTML + CSS + un peu de JS.
- Licences : tout ce qui est copié doit être compatible Apache-2.0 (MIT, OFL, Apache, CC0).

## Contraintes techniques du produit (pour que les propositions soient réalisables)
Bundle initial plafonné à 640 Ko ; CSP stricte en production (pas de styles inline dynamiques générés au
runtime, donc pas de CSS-in-JS à l'exécution) ; export statique d'apps ; SDK Web Components (Lit)
avec pont React (thème par variables CSS traversant le Shadow DOM) ; i18n (français d'abord) ; kit Radix
existant à ne pas casser sans plan de migration.

## Règles d'exécution
- Écris UNIQUEMENT dans ton sous-dossier de `/home/lenen/projets/geostudio-design/docs/design/2026-12-24-refonte/`.
  Ne modifie ni `shell/src`, ni `CLAUDE.md`, ni un autre sous-dossier. NE FAIS AUCUN commit, aucun push,
  aucune action GitHub (le contrôleur committera). Aucun secret.
- Captures : Playwright est installé (`/home/lenen/projets/geostudio-design/shell/node_modules/playwright`,
  Chromium déjà téléchargé). Écris un petit script Node dans ton dossier qui ouvre ton `index.html`
  (file://) et produit `desktop-catalogue.png`, `desktop-carte.png`, `desktop-dashboard.png`,
  `mobile-catalogue.png`, `mobile-carte.png` en clair, plus `desktop-catalogue-dark.png` et
  `desktop-carte-dark.png`. REGARDE tes captures (outil de lecture d'image) et corrige ce qui est laid,
  désaligné, illisible ou vide AVANT de rendre la main. Une proposition médiocre ne vaut rien.
- Les captures lourdes passent par `/home/lenen/projets/geostudio/scripts/dev/gs-heavy -- <commande>`.
