# Proposition 09 — « Helvète »

## Nom et intention
Style typographique suisse appliqué à un SIG : la **typographie est l'interface**. Très grands titres, grille de
12 colonnes, filets noirs, numérotation des objets, un seul rouge « signal ». L'outil se lit comme une revue
d'urbanisme : on sait où l'on est par la taille et le poids du texte, pas par des cartes, ombres ou dégradés.

## Public
Élus, agents de collectivité et citoyens en consultation (lisibilité immédiate, ton institutionnel et sûr de lui) ;
géomaticiens qui apprécient une densité nette et prévisible. Moins adapté à un public « grand public ludique ».

## Cinq principes
1. **La hiérarchie, c'est la taille.** Un titre d'écran à ~116 px, puis 32, 20, 16, 12 capitales : pas de pastilles ni de cadres pour dire « important ».
2. **Une grille, des filets.** 12 colonnes, marges de 40 px, gouttière de 24 px ; les filets (1, 2, 6 px) structurent à la place des cartes ombrées.
3. **Un seul rouge.** Il marque l'action principale (Créer), l'élément actif (onglet, couche sélectionnée, widget sélectionné), la classe la plus forte et la valeur à retenir. Jamais décoratif.
4. **Tout est numéroté et aligné à gauche.** N° d'objets, de couches, d'indicateurs, d'étapes : repères stables, utiles aussi à l'oral en réunion.
5. **Mouvement précis, jamais joueur.** 120-320 ms, courbe `cubic-bezier(.2,0,0,1)`, sans rebond : un filet qui se déploie, un titre qui glisse de 12 px au survol.

## Choix justifiés
- **Palette** : noir/blanc (contraste 19,8:1) et un rouge `#d90000` (clair) / `#ff4b3e` (sombre). Gris chaud réservé aux surfaces et au texte secondaire. Le rouge évoque le signal et la cartographie réglementaire (PPRI), il n'entre pas en conflit avec le noir. Les classes de légende ajoutent une trame (hachures) : l'information ne repose jamais sur la couleur seule.
- **Typographie** : Inter Tight variable (OFL, fichiers locaux : 44 Ko latin + 88 Ko latin-ext optionnel), repli Helvetica Neue/Arial. Graisse 800 et interlettrage serré (-0,032 em) pour les titres ; chiffres tabulaires partout ; capitales espacées pour les étiquettes.
- **Rayons** : 0 partout (le seul rond est le point de marque et les pastilles de type « formulaire »). Les angles droits font la rigueur du style.
- **Ombres** : aucune. Une « élévation » est un filet de 2 px (`--gs-shadow-float`).
- **Mouvement** : 120 ms (couleurs), 200 ms (déplacements), 320 ms (panneaux, appareil du canevas) ; `prefers-reduced-motion` ramène tout à 0.

## Forces
- Identité immédiate, très différente des SIG habituels ; sobre donc rapide à rendre (aucune image, aucune ombre).
- Excellent contraste et lisibilité, impression papier et captures en réunion superbes.
- Très abstractible : tout passe par ~90 jetons ; le thème d'app (primary/background/surface/text/muted/border) se mappe directement.
- Vue mobile naturelle : la grille se réduit à une colonne, la hiérarchie typographique tient.

## Faiblesses
- Austère : peu « chaleureux » ; il faut soigner le ton des textes et les états vides.
- Les grands titres consomment de la hauteur écran (peu adaptés aux écrans d'outil denses ; je les réserve à l'accueil).
- Un seul accent limite les thèmes d'apps (couleurs de données multiples) : prévoir une rampe de données séparée.
- Le style suppose une vraie rigueur d'alignement : un composant tiers non aligné se voit tout de suite.

## Effort de mise en oeuvre (shell React/Radix/Tailwind v4)
**Faible à moyen (~6-9 jours).** Remplacer `shell/src/styles/tokens.css` (jetons `--gs-*` déjà en place, mêmes noms de familles) et exposer les jetons dans `@theme` Tailwind v4. Le kit Radix est stylé par classes : il faut remettre à zéro rayons/ombres (jetons à 0/none, donc sans toucher aux composants) et redessiner Button, Input/Select (soulignés), Tabs (filet de 6 px), Switch, Dialog/Popover (filet de 2 px au lieu d'ombre), Table. Nouveauté réelle : le composant « ligne éditoriale » du catalogue et l'en-tête à titre géant. Police : 1 fichier variable local, à budgéter dans les 640 Ko (44 Ko pour le sous-ensemble latin, mesuré ; le latin-ext de 88 Ko est facultatif). Aucun style inline runtime ; compatible CSP et Shadow DOM (variables CSS).

## Contraste AA mesuré (WCAG, calcul sur les valeurs des jetons)
| Paire | Clair | Sombre |
|---|---|---|
| Texte `ink` / `paper` | 19,80 | 17,85 |
| Texte secondaire `grey-600` / `paper` | 7,04 | 7,67 |
| Texte secondaire / `surface` | 6,27 | 6,93 |
| `ink` / `surface` | 17,65 | 16,11 |
| Rouge signal / `paper` (texte, titres, filets) | 5,32 | 5,93 |
| Texte sur bouton rouge (`on-signal` / `signal`) | 5,32 | 5,93 |
Tous >= 4,5:1. Le gris de filet doux (1,5:1) est décoratif : chaque ligne séparatrice porteuse de sens utilise le filet noir. Focus : contour de 6 px en rouge signal, décalé de 2 px. Cibles >= 44 px (contrôles, onglets, curseurs).

## Fichiers
`index.html` (3 écrans par onglets, bascule clair/sombre, responsive 390 px, recherche et filtres fonctionnels, état vide, couches réordonnables, modes Édition/Aperçu/Publier, appareils) ; `tokens.css` (un bloc `:root` + une surcharge de couleurs `[data-theme="dark"]`, plus deux requêtes média de pas d'espacement/mouvement) ; `tokens.json` ; `fonts/` (Inter Tight, OFL) ; `shoot.mjs` ; captures PNG.
