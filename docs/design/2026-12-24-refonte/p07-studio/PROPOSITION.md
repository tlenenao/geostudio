# Proposition 07 — « Studio »

## Intention
Un atelier de création, pas un portail. GeoStudio se présente comme les outils que les créateurs aiment
(Linear, Figma, Raycast) : charbon bleuté, un seul accent électrique indigo, panneaux ancrés séparés par
des filets de 1 px, raccourcis clavier toujours visibles. La carte et le constructeur sont le décor,
l'interface s'efface autour. Plus « sexy » qu'ArcGIS par la précision (états de survol nets, micro-mouvements
de 120-260 ms) et non par la décoration.

## Public
Géomaticiens, analystes et agents qui passent des heures dans l'éditeur et le constructeur ; les élus et
citoyens en consultation passent par la vue mobile et les apps publiées (même jetons, rendu plus aéré).
Moins adapté à un public qui ne veut jamais voir un raccourci clavier : les `Kbd` restent discrets mais omniprésents.

## Cinq principes
1. **Une commande, partout** : la palette `⌘K` (bouton central du bandeau) crée, ouvre et bascule ; chaque
   action de l'interface affiche son raccourci (`Kbd`).
2. **Un seul accent** : l'indigo ne marque que ce qui est actif, sélectionné ou primaire. Tout le reste est neutre.
3. **Panneaux ancrés, pas flottants** : couches à gauche, propriétés à droite, filets fins ; seuls les outils de
   carte flottent (verre dépoli), au-dessus du contenu.
4. **Dense mais respirant** : lignes de 30-38 px, texte 13,5 px, mais blocs séparés par des filets et 12-16 px de marge.
5. **Précision de l'état** : survol, sélection, focus (anneau 2 px), pressé (échelle 0,97) sont tous distincts ;
   l'information n'est jamais portée par la seule couleur (icônes, libellés chiffrés, ▲●■).

## Système visuel
- **Palette** : gris charbon bleutés en 16 crans (`ink-0…950`, teinte ≈ 225°) pour que carte et interface partagent
  une même température ; accent indigo (`#4649d0` clair, `#5a5ee8` fond de bouton sombre, `#b0b3ff` texte sombre).
  Choix de l'indigo plutôt que du citron : meilleur contraste blanc-sur-bouton, plus neutre sur une carte colorée.
  Citron envisageable en remplaçant 8 variables. Données de carte : rampe indigo (faible → fort), points verts.
- **Typographie** : Inter Variable (OFL, fichier local latin, ~48 Ko) en 10,5 → 30 px ; chiffres tabulaires pour
  toutes les valeurs ; interlettrage serré (-0,015 em) sur les titres ; pas de monospace (les `Kbd` sont en sans).
- **Rayons** : 4 / 6 / 8 / 12 / 16 px. Petit sur les contrôles (précision d'outil), 12 px sur cartes et widgets.
- **Ombres** : anneau 1 px (`box-shadow: 0 0 0 1px`) plutôt que des bordures, qui évite les décalages de
  1 px ; halo diffus réservé aux éléments flottants (palette, barre d'outils) ; lueur indigo sur le logo.
- **Mouvement** : 120 ms (survol), 180 ms (apparitions), 260 ms (écrans, palette) ; courbe `cubic-bezier(.2,.7,.2,1)` ;
  ressort léger (`1.4`) pour curseurs, interrupteurs et palette ; `prefers-reduced-motion` coupe tout.

## Abstraction
`tokens.css` : un seul bloc `:root` (primitifs, sémantiques, composants, rayons, ombres, espacements, typo, mouvement).
Clair/sombre : l'attribut `data-theme` ne change que `color-scheme` ; toutes les couleurs sémantiques sont des
`light-dark(clair, sombre)` : un seul jeu de jetons, pas de bloc dupliqué. `tokens.json` reprend la même
structure primitif → sémantique → composant. Le HTML ne contient aucune valeur de couleur.

## Contraste AA mesuré (`node contrast.mjs`, sortie dans `contrast.txt`)
Texte : tous les couples ≥ 4,5:1. Clair : texte/fond 17,5 ; atténué 7,5 ; discret 5,0-5,7 (corrigé de 4,26 sur
fond enfoncé) ; blanc sur bouton 6,7 ; accent-texte 6,7. Sombre : texte 15,5 ; atténué 8,0 ; discret 6,1 ;
blanc sur bouton 5,0 ; accent-texte 9,4 ; succès/alerte/danger 8-10. Éléments non textuels (bordure de champ
3,1 clair / 3,8 sombre, anneau de focus 5,0 / 6,9, 2e série des barres 3,5-3,7) ≥ 3:1. Correctifs faits après
mesure : survol du bouton primaire sombre (3,7 → 6,7) et couleur de la 2e série du graphique (2,0 → 3,7).
Reste à faire : cibles tactiles 44 px vérifiées seulement sur les boutons mobiles (nav, outils, calques) ;
pas d'audit axe.

## Forces
- Éditeur de carte et constructeur très crédibles pour des utilisateurs avancés ; palette de commandes prête pour le MCP/copilote.
- Abstraction la plus propre du lot : un `:root`, `light-dark()`, aucun doublon clair/sombre.
- Peu de pixels décoratifs : léger (pas d'image, pas d'ombre lourde), compatible CSP stricte et Web Components (variables traversant le Shadow DOM).
- Excellent en sombre, élégant en clair.

## Faiblesses
- Ton froid et technique : l'exact contraire de « chaleureux » pour un élu ou un citoyen ; il faudrait une
  surcouche de thème « public » (chaleur, illustrations) pour les apps publiées.
- Densité 13,5 px : à vérifier avec des agents peu familiers ; les raccourcis n'ont de valeur que s'ils sont appris.
- `light-dark()` exige Chromium 123+, Safari 17.5+, Firefox 120+ (acceptable en 2026, à confirmer pour les postes de collectivités).
- Carte simulée : le rendu réel dépendra du style de tuiles vectorielles, qui devra lui aussi être dérivé des jetons (`--gs-map-*`).

## Effort de mise en oeuvre (shell React / Radix / Tailwind v4)
**Moyen (≈ 2-3 semaines).** 
1. Jetons : remplacer `shell/src/styles/tokens.css` par ce bloc et le déclarer dans `@theme` Tailwind v4
   (`--color-*: var(--gs-*)`) ; les 3 blocs clair/sombre actuels disparaissent. 1-2 jours, faible risque.
2. Kit Radix (~45 composants) : pas de migration structurelle, uniquement des classes (rayons, anneaux, hauteurs
   de 30 px au lieu de 36 px : la règle `h-9`/`hGuard` serait à réécrire). 1 semaine.
3. Nouveaux composants : `Kbd`, palette `⌘K` (cmdk ou Radix Dialog + liste, ~3 Ko), barre d'outils flottante,
   panneaux redimensionnables. 1 semaine.
4. Police : Inter variable locale ≈ 48 Ko dans le plafond de 640 Ko ; tuiles de carte : style vectoriel dérivé des jetons `--gs-map-*`.
5. Thème des apps (`builder/theme.ts`) : les 6 clés actuelles se mappent sur `accent`, `bg-app`, `bg-raised`, `text`, `text-muted`, `border`.

## Fichiers
`index.html` (3 écrans par onglets, palette `⌘K`/`Ctrl K`, bascule clair/sombre, mobile < 760 px ; `?theme=light|dark#carte`),
`tokens.css`, `tokens.json`, `fonts/` (Inter, OFL), `shoot.mjs` (captures), `contrast.mjs`/`contrast.txt`, captures PNG
(`desktop-*`, `mobile-*`, plus `desktop-dashboard-dark.png` et `desktop-palette-dark.png`).
