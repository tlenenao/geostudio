# Proposition 06 — « Terroir »

Ouvrir `index.html` (hermétique, aucune requête réseau). Trois écrans par onglets (Catalogue, Carte, Tableau de bord), bouton lune/soleil (clair/sombre via `data-theme`), bouton téléphone (vue mobile 390 px). Paramètres d'URL utiles : `#map`, `#dash`, `?theme=dark`, `?mobile`.

## Intention
Une plateforme qui ressemble au territoire qu'elle sert : un carnet de terrain plutôt qu'un cockpit. On remplace le froid « outil d'ingénieur » par des matières naturelles (sauge, ocre, argile, eau), des formes douces et des courbes de niveau en filigrane qui rappellent d'où viennent les données. La carte reste la star ; l'interface s'efface autour d'elle avec des panneaux flottants arrondis.

## Public
Agents de collectivités (urbanisme, environnement, voirie, propreté), élus et citoyens en consultation. Moins marqué « SIG pro » : le ton chaleureux rassure les non-experts, la densité reste suffisante pour les géomaticiens.

## Cinq principes
1. **Le territoire en filigrane** : courbes de niveau SVG (une seule `<symbol>`, couleur via `--gs-contour`) sur bandeaux, barre latérale, vignettes, états vides et fond du canevas.
2. **Doux mais lisible** : grands rayons (18 à 36 px), pilules pour les actions, ombres teintées de mousse ; le contraste n'est jamais sacrifié (AA partout, voir mesures).
3. **Chaleur typographique** : titres en serif humaniste (Fraunces), texte en Nunito Sans ; jamais de monospace dans l'interface courante.
4. **Un vocabulaire humain** : « Carte », « Données », « Enquête », « Vos premiers pas » ; des états vides illustrés (paysage) avec une action claire.
5. **La couleur ne porte jamais seule l'information** : zones agricoles hachurées/pointillées, crues hachurées, valeurs chiffrées sur les barres, icône + texte dans chaque badge.

## Palette (justification)
| Rôle | Clair | Sombre | Pourquoi |
|---|---|---|---|
| Fond | parchemin `#F6F1E6` | nuit mousse `#181F17` | papier cartographique ; sombre teinté de vert, pas de noir pur |
| Surface | papier `#FFFCF6` | `#1F271D` | cartes légèrement plus claires que le fond |
| Texte | encre `#232A20` | os `#EDE8D8` | 13:1 / 13,7:1 |
| Primaire | sauge profond `#3C5A35` | sauge clair `#A6C093` | action principale, sans le vert « bancaire » |
| Accent | ocre `#E8C070` | idem | avatars, compteurs, mise en avant chaude |
| Danger | argile `#8A3D26` | `#E0A58B` | alerte sans rouge criard |
| Info | bleu eau `#265F79` | `#8CC0D2` | eau, liens d'information |
Données : sauge, ocre, eau, argile (`--gs-data-1..4`), distinguables aussi par motif. Carte simulée : `--gs-map-*`.

**Typographie** : Fraunces Variable (titres, chiffres clés, étiquettes de carte en italique) + Nunito Sans Variable (corps), fichiers WOFF2 locaux (OFL, 67 Ko pour les deux) ; pile de repli Georgia / système. **Rayons** : xs 8, sm 12, md 18, lg 26, xl 36, pilule ; cartes 26, panneaux 26, champs 12, boutons pilule. **Ombres** : 3 niveaux, couleur d'ombre teintée vert-olive en clair, noire en sombre (`--gs-shadow-color`). **Mouvement** : 150 / 220 / 360 ms, courbe standard `cubic-bezier(.3,.7,.2,1)` et ressort `cubic-bezier(.34,1.45,.5,1)` pour les rebonds (boutons, cartes qui se soulèvent, vignette qui zoome de 4 %) ; `prefers-reduced-motion` neutralise tout.

## Abstraction
`tokens.css` : un seul bloc `:root` (117 jetons : primitifs `--gs-p-*` → sémantiques `--gs-*` → composants `--gs-c-*`), clair/sombre par `light-dark()` dans les mêmes déclarations ; seules deux lignes `color-scheme` suivent `[data-theme]`. `tokens.json` est généré depuis ce fichier (`tools/build.mjs`) avec les références `{gs-p-...}` et les paires `light/dark`. Aucune couleur, rayon, durée ou ombre en dur dans `index.html` (hors géométrie SVG). Changer de look = remplacer le bloc `:root`.

## Contraste AA mesuré
Script `tools/build.mjs`, détail dans `tools/contrastes.txt` (44 paires, clair et sombre : toutes conformes).
- Texte principal / fond : 13,1 (clair), 13,7 (sombre) ; sur surface : 14,4 / 12,5.
- Texte atténué / fond : 5,85 / 8,14 ; sur surface-2 : 5,26 / 6,38 (le plus bas : 5,26).
- Bouton primaire (texte / fond) : 7,58 / 7,14.
- Texte primaire (liens) sur surface : 7,58 / 7,75 ; ocre-texte sur surface : 6,52 / 8,93.
- Badges : 5,3 à 5,8 (danger, info, ocre) ; le plus bas = danger sombre 5,30.
- Composants non textuels (bordure de champ / surface) : 3,83 / 4,20 (seuil 3) ; anneau de focus : 3,45 à 9,79.
Cibles tactiles mobile : 44 px (boutons, puces, onglets, interrupteurs de couches).

## Forces
- Identité immédiatement reconnaissable, très éloignée d'ArcGIS ; chaleureuse pour élus et citoyens.
- Les états vides et l'onboarding sont de vrais moments de marque (paysage, progression).
- Excellente lisibilité cartographique : la carte simulée partage la même palette que l'interface.
- Peu coûteux à décliner en thèmes « régionaux » (changer 6 primitifs).

## Faiblesses
- Le serif et le filigrane donnent un ton « éditorial » qui peut paraître trop doux pour un outil d'analyse dense ou pour une marque très institutionnelle.
- Les courbes de niveau, si on les multiplie, peuvent concurrencer le contenu (réglées ici à 28 % / 16 % d'opacité) ; elles pèsent ~33 Ko dans le DOM si dupliquées en inline (ici partagées par `<use>`).
- Les grands rayons réduisent un peu la densité utile des inspecteurs.
- Le palette-vert/ocre/argile risque d'être confondue en daltonisme rouge-vert : atténué par les motifs, mais à vérifier avec un simulateur sur les vraies cartes thématiques.

## Effort de mise en œuvre dans le shell (React / Radix / Tailwind v4)
Faible à moyen, environ **6 à 9 jours-personne** :
1. Remplacer `shell/src/styles/tokens.css` par ce bloc (mappage `--gs-*` existants vers les nouveaux, 1 j) ; exposer les jetons à Tailwind v4 via `@theme inline` (0,5 j).
2. Polices : ajouter deux WOFF2 locaux dans `public/` (≈ 67 Ko, hors des 640 Ko de JS) ; `font-display: swap` (0,5 j). CSP : aucun style inline nécessaire, `font-src 'self'` suffit.
3. Kit Radix (~45 composants) : changements essentiellement de classes (rayons pilule, tailles tactiles, anneau de focus) ; pas de casse d'API (3 j).
4. Composants nouveaux : `ContourBackdrop` (symbole SVG unique), `EmptyState` avec illustration paysage, panneaux flottants de l'éditeur de carte, barre d'onglets mobile (2 à 3 j).
5. SDK Web Components : les jetons traversent le Shadow DOM par héritage de variables ; `light-dark()` fonctionne tel quel (support navigateur 2024+).
6. Thème des apps (`builder/theme.ts`) : correspondance directe primary/background/surface/text/muted/border sur les sémantiques ; la palette de données devient un thème proposé.
Risque : `light-dark()` + `color-mix()` exigent des navigateurs récents ; prévoir une valeur de repli si le parc de collectivités est ancien.

## Contenu du dossier
`index.html`, `tokens.css`, `tokens.json`, `fonts/` (Fraunces + Nunito Sans, OFL), captures `desktop-*.png`, `mobile-*.png`, `tools/` (générateur : courbes de niveau, assemblage, captures, mesure de contraste).
