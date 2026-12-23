# Proposition 05 — « Bento »

**Fichiers** : `index.html` (3 écrans par onglets, bascule clair/sombre, responsive jusqu'à 390 px), `tokens.css`, `tokens.json`, captures `*.png`, `capture.mjs` (rejouable), `contrast.mjs` + `contrast.txt` (mesures AA), `fonts/` (Inter variable, OFL).

## Intention
Tout est une tuile. L'écran est une mosaïque de cartes arrondies (24 px) de tailles variées, teintées par type d'objet, posées sur un fond gris très clair. Chaque tuile a une seule idée et une seule action. On remplace la densité « outil d'ingénieur » par un rythme de blocs lisibles d'un coup d'œil, dans l'esprit Apple / Linear / Notion : sobre, net, un seul accent bleu.

## Public
Agents de collectivités et élus d'abord (reconnaissent immédiatement « Carte », « Données », « Tableau de bord » grâce à la couleur + l'icône + le mot), géomaticiens ensuite (panneaux flottants denses mais calmes). Le citoyen en consultation mobile profite de la grille qui se replie naturellement.

## Cinq principes
1. **Une tuile, une idée.** Bienvenue, actions rapides, progression, objets : jamais deux intentions dans la même carte.
2. **La taille dit l'importance.** Le dernier objet travaillé est la grande tuile (6 colonnes) ; les autres se partagent le reste.
3. **La teinte dit le type, jamais seule.** Cinq teintes (vert Carte, bleu Données, violet Tableau de bord, ambre Traitement, rose Formulaire) toujours doublées d'une icône et d'un libellé.
4. **Une seule couleur vive.** Le bleu d'accent est réservé à l'action principale, à la sélection et au focus ; tout le reste est neutre.
5. **Le mouvement confirme, il ne décore.** Lever de 3 px au survol, enfoncement au clic, ressort doux ; tout coupé sous `prefers-reduced-motion`.

## Système visuel (et pourquoi)
- **Palette** : neutres froids (`#f3f3f6` fond, `#fff` tuiles, `#17171a` texte) ; accent `#2a55d6` (clair) / `#93acff` (sombre). Sobriété : les teintes de type ne colorent que le fond des tuiles (très pâle) et un texte foncé. Le sombre n'est pas une inversion mécanique : surfaces `#17171b`, accent éclairci, teintes de type désaturées. Toute la carte simulée (eau, parcs, classes de légende) est aussi tokenisée.
- **Typographie** : Inter variable (OFL, fichiers locaux, ~100 Ko), graisses 450/550/680, interlettrage serré sur les titres (-0,022 em), chiffres tabulaires pour les indicateurs. Neutre et nette, lisible à 13 px dans les panneaux ; échelle 12 → 40 px. Repli sur la pile système si le fichier manque.
- **Rayons** : 24 px tuiles, 28 px cadre de carte, 20 px vignettes internes, 12-16 px champs, pilule pour boutons/onglets/puces. Rayons imbriqués décroissants pour garder une courbure cohérente.
- **Ombres** : trois niveaux, chacun en 3-4 couches (anneau 1 px + ambiante + clé + profonde) ; l'anneau remplace la bordure, donc pas de traits durs. Les couleurs d'ombre sont des jetons (renforcées en sombre).
- **Mouvement** : 150 ms (états), 200 ms (survol), 250 ms (entrée d'écran) ; courbe `out` expo douce, courbe `spring` (léger dépassement) pour boutons, puces, boussole.
- **Verre** : panneaux flottants de la carte en `backdrop-filter` (blur 18 px) pour que la carte reste lisible dessous.

## Forces
- Le plus « sexy » et rassurant des registres : accueil engageant, hiérarchie immédiate, états vides soignés (tuile Favoris animée).
- Responsive quasi gratuit : une grille de tuiles se replie en 6 puis 2 colonnes ; barre d'onglets flottante en bas sur mobile, cibles >= 44 px.
- Très tokenisé : 100 % des couleurs, rayons, ombres, durées passent par `:root` ; les teintes par type se changent en 15 variables.
- Un seul bloc `:root` en `light-dark()` : clair et sombre dans les mêmes déclarations, bascule par `data-theme` (qui ne fixe que `color-scheme`).
- Se transpose proprement au SDK Web Components (variables CSS traversant le Shadow DOM).

## Faiblesses
- La mosaïque consomme de l'espace : moins d'objets visibles à l'écran qu'une liste/table dense ; le catalogue de plusieurs centaines d'objets exigera une vue liste en alternative.
- Les tailles variées demandent un algorithme de placement (ordre, « tuile héros ») ; en recherche/filtre, les trous de grille sont à gérer (ici `grid-auto-flow` simple, pas de `dense`).
- Les panneaux en verre coûtent en rendu sur machines modestes (`backdrop-filter`) ; prévoir un repli opaque.
- `light-dark()` exige un navigateur récent (Chrome/Edge 123+, Safari 17.5+, Firefox 120+) ; un repli classique (deux blocs) reste possible sans changer les noms de jetons.
- Risque de monotonie (« tout est une carte ») si la hiérarchie des tailles n'est pas tenue.
- Aucune requête réseau à l'ouverture (vérifié) ; la maquette n'implémente pas le glisser-déposer réel des couches ni l'édition des widgets.

## Effort de mise en œuvre dans le shell (React / Radix / Tailwind v4)
Estimation : **moyen, ~2 à 3 semaines** pour un socle, sans casser le kit Radix.
1. **Jetons (1-2 j)** : porter `tokens.css` dans `shell/src/styles/tokens.css` en mappant les `--gs-*` existants vers les nouveaux noms (alias transitoires) ; exposer via `@theme` Tailwind v4 (couleurs, rayons, ombres, durées) pour des classes utilitaires.
2. **Kit (4-6 j)** : les ~45 composants Radix restent ; seul leur habillage change (rayons pilule, hauteurs 40/44, états de focus). Nouveaux composants : `Tile` (variants teinte/héros/glass), `BentoGrid`, `TypeBadge`, `Segmented`, `FloatingPanel`.
3. **Écrans (5-7 j)** : catalogue en `BentoGrid` (ordre + tuile héros pilotés par config), panneaux de l'éditeur de carte en `FloatingPanel` (les contenus existent déjà), canevas de widgets du builder déjà en grille 12 colonnes (alignement direct), barre d'onglets mobile.
4. **Thème des apps** (`builder/theme.ts`) : ajouter rayon de tuile et ombre aux champs existants ; le thème par variables CSS traverse le Shadow DOM.
5. **Bundle/CSP** : aucune dépendance JS ajoutée ; CSS statique ; police Inter variable ~100 Ko (latin + latin-ext) à charger à la demande — à mesurer contre le plafond de 640 Ko. Les styles inline de la maquette (opacité, couleurs de pastilles) deviendraient des variables/classes.
6. **E2E** : peu de sélecteurs changent (structure DOM stable), mais les captures d'`a11y-audit` et les tests de hauteur `hGuard` (h-8/h-9) sont à rebaser sur 40/44 px.

## Contraste AA mesuré
Script `contrast.mjs` sur les valeurs de `tokens.css` (détail dans `contrast.txt`) : **78 paires testées en clair et sombre, 0 échec**.
- Texte principal / fond : 16,15:1 (clair), texte atténué / fond 6,14:1 (clair), 7,88:1 (sombre) ; texte atténué / tuile 6,80:1.
- Bouton primaire (texte sur accent) : 6,23:1 clair, 8,38:1 sombre ; accent en texte sur surface >= 4,5:1.
- Texte du héros sur dégradé bleu : 5,05:1 (texte atténué, le plus faible) ; texte blanc >= 6:1.
- Texte coloré de chaque type sur sa tuile teintée et sur surface, texte atténué sur chaque teinte : tous >= 4,5:1.
- Composants non textuels (bordures de contrôle, accent, pastilles de type) >= 3:1 ; l'ancienne pastille ambre (2,77) a été foncée à `#bf7700` à la suite de la mesure.
- Hors texte : focus visible 2 px sur tout élément interactif, cibles tactiles >= 44 px en mobile, aucun type ni statut porté par la couleur seule (icône + libellé, flèche + signe sur les variations), `prefers-reduced-motion` respecté. Non mesuré : le texte posé directement sur la carte simulée (étiquettes de rues, avec halo de lisibilité).
