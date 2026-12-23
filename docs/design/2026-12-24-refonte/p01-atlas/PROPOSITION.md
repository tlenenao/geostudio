# Proposition 01 — « Atlas »

## Intention
Faire de GeoStudio un outil qui se feuillette comme un atlas : papier crème, titres en serif expressive,
terre cuite et bleu encre, chaque objet présenté comme une « planche » (double filet, numéro, légende).
On quitte l'esthétique « console d'ingénieur » pour un ton éditorial, humain, rassurant, où la carte est
le héros. Le vocabulaire suit : « planches », « Une page blanche dans votre atlas », « Votre première
planche en trois gestes ».

## Public
Agents de collectivités et élus d'abord (à l'aise avec le papier, l'urbanisme, les plans), citoyens en
consultation ; les géomaticiens y gagnent un outil moins austère sans perdre la densité de l'éditeur.
Moins adapté à un public « data / BI » qui attend un look sobre et technique.

## 5 principes
1. **La carte est une planche** : vignettes encadrées d'un double filet, numérotées, légendées en italique.
2. **Chaleur avant technicité** : papier crème (jamais blanc pur), ombres brunes, encre brune plutôt que noire.
3. **Un serif pour parler, un sans arrondi pour agir** : Fraunces pour titres, chiffres clés et légendes ; Figtree pour l'interface.
4. **Une seule couleur d'action** (terre cuite) ; le bleu encre est réservé à la donnée, à la sélection et aux liens.
5. **Respiration et douceur** : grands espaces, pastilles, mouvement à ressort léger ; jamais d'information portée par la seule couleur (hachures, pointillés, icônes + texte sur les statuts).

## Système visuel (tout est dans `tokens.css`, un seul bloc `:root`)
- **Palette** : papier `#f5edda` / surface `#fffaf0` / encre `#2a2118` ; terre cuite `#a8452a` (action) ; bleu encre `#243b6b` (donnée, focus) ; sauge et ocre pour les zones et graphiques. Sombre : « papier à la bougie » `#1a1511`, terre cuite éclaircie `#e8936f`, bleu `#a9bff0`. Justification : tons terreux = cartographie ancienne, rassurant et distinctif face au bleu/gris d'ArcGIS ; l'accent chaud encourage à l'action. La carte simulée reprend les mêmes jetons (`--gs-map-*`), donc le thème s'applique aussi à la cartographie.
- **Typographie** : Fraunces Variable (display, OFL, ~36 Ko) + Figtree Variable (corps, OFL, ~20 Ko), fichiers locaux. Échelle 12/14/16/18/24/34/48 px. Justification : le serif donne la personnalité « éditoriale », Figtree reste très lisible en petite taille et chaleureux.
- **Rayons** : 4 / 8 / 12 / 18 px, boutons et chips en pilule. Cartes à 8 px (aspect planche, presque papier), panneaux flottants à 18 px.
- **Ombres** : 3 niveaux, teinte brune (`60 40 15`, noire en sombre), larges et diffuses pour un effet « feuille posée ».
- **Mouvement** : 150 / 220 / 360 ms ; `ease-out` standard et ressort léger `cubic-bezier(.3,1.35,.5,1)` (carte qui se soulève avec une micro-rotation de 0,2°, boutons, interrupteurs). `prefers-reduced-motion` neutralise tout.
- **Détails** : léger grain de papier (SVG en data-URI, aucune requête), courbes de niveau décoratives dans le bandeau, focus en double anneau bleu encre.
- **Bascule clair/sombre** : `light-dark()` dans le bloc `:root` unique ; `data-theme` fixe seulement `color-scheme`.

## Accessibilité mesurée (contraste WCAG, script Node sur `tokens.css`)
| Paire | Clair | Sombre |
|---|---|---|
| Texte / fond | 13,55 | 15,04 |
| Texte / surface | 15,19 | 13,80 |
| Texte atténué / fond | 6,22 | 8,90 |
| Texte atténué / surface 2 | 6,40 | 7,50 |
| Texte sur bouton terre cuite | 5,92 | 7,62 |
| Terre cuite (texte) / fond | 6,58 | 8,99 |
| Bleu encre (lien) / fond | 9,41 | 9,83 |
| Statut succès / fond doux | 5,79 | 7,35 |
| Statut alerte / fond doux | 4,80 | 7,54 |
| Statut erreur / fond doux | 5,57 | 6,16 |
| Bordure de champ / surface (non-texte, seuil 3) | 4,26 | 4,01 |

Toutes les paires texte ≥ 4,5:1 (minimum : 4,80, alerte clair). Cibles tactiles mobiles 44 px (chips, boutons, onglets), focus visible partout, statuts = icône + texte, couches de carte distinguées par motif (aplat, hachures, pointillés).
Limite : les teintes de carte et la grille décorative n'ont pas été mesurées (éléments non textuels, redondants avec les motifs).

## Forces
- Identité forte, mémorable, très éloignée d'ArcGIS ; la carte en vignette « planche » rend le catalogue désirable.
- Toute la personnalité tient dans les jetons : abstraction réelle (couleurs, rayons, ombres, polices, durées).
- Clair et sombre tous deux soignés ; cartes et graphiques thémés par les mêmes variables.
- Poids de police faible (~100 Ko pour trois fichiers).

## Faiblesses
- Le serif display + papier peut paraître « décoratif » ou rétro pour un public analytics/BI ; moins neutre pour du white-label (une collectivité voulant ses couleurs devra surcharger accent ET papier).
- Le grain et les filets doubles demandent de la retenue : sur de grands tableaux denses, il faudra une variante « compacte » sans cadre.
- Fraunces à fort contraste est moins lisible en très petits corps : ne l'utiliser qu'à partir de 18 px.
- `light-dark()` exige Chromium 123+/Safari 17.5+/Firefox 120+ (acceptable en 2026, à confirmer avec le parc cible).

## Effort de mise en oeuvre dans le shell (React / Radix / Tailwind v4)
Estimation : **moyen, 8 à 12 jours** pour le socle, sans refonte des composants Radix.
1. Remplacer le contenu de `shell/src/styles/tokens.css` par le bloc `:root` (les noms `--gs-*` sont déjà ceux du shell ; prévoir une table de correspondance pour les jetons manquants) et mapper `@theme` Tailwind v4 sur les variables : 1 à 2 j.
2. Adapter le kit `ui/kit` (≈ 45 composants) : surtout rayons, ombres, hauteurs, états focus, transitions ; Radix gère déjà le comportement : 4 à 5 j.
3. Composants propres : `PlateCard` (planche), `Hero`/onboarding, bascule d'appareil, panneaux flottants de carte : 2 à 3 j.
4. Polices : 2 `@font-face` locaux, +~100 Ko hors bundle JS (le plafond de 640 Ko n'est pas touché) ; CSP stricte respectée (aucun style inline dynamique, grain en data-URI à autoriser dans `img-src`/`style-src` ou à servir en fichier) : 0,5 j.
5. Pont `builder/theme.ts` et SDK Lit : les variables traversent le Shadow DOM ; ajouter `accent`, `ink-accent`, `font-display` au thème d'app : 1 j.
Risque principal : réglage visuel des écrans denses (admin, atelier de données) ; prévoir une classe de densité `compact`.

## Fichiers
`index.html` (3 écrans + mobile, bascule clair/sombre, interactions : filtres, couches, opacité, mode Édition/Aperçu/Publier, appareils, ⌘K), `tokens.css`, `tokens.json`, `fonts/` (Fraunces, Figtree : OFL), `shoot.mjs` (captures), 8 PNG (`desktop-*`, `mobile-*`, plus `desktop-dashboard-dark.png`).
Aucune requête réseau à l'ouverture (vérifié par Playwright : 0 requête non locale, 0 erreur console).
