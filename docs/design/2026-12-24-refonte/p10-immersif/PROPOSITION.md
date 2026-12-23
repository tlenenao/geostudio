# P10 — « Immersif »

**Nom** : Immersif. **Ouvrir** : `index.html` (file://, aucune requête réseau ; Figtree Variable en local, OFL). Dock à gauche pour passer d'un écran à l'autre, bouton « Thème » (clair/sombre), bouton « Mobile » (cadre 390 px). Paramètres de capture : `#carte`, `#dashboard`, `?theme=dark`, `?drawer=1`.

## Intention
La carte n'est pas un écran parmi d'autres : c'est le sol de l'application. Le catalogue est la même carte vue de plus haut, avec des objets posés dessus en vignettes (chaque vignette est un vrai recadrage du fond de carte). Tout le reste (couches, style, propriétés, recherche) est un objet flottant, compact, qui apparaît quand on en a besoin et s'efface après. On ne « change de page » pas : on se déplace (le fond zoome, les panneaux glissent). Le ton est aérien en clair, élégant en sombre, pensé pour qu'un élu ou un citoyen se sente « sur une carte » avant de se sentir « dans un logiciel ».

## Public
Primaire : agents de collectivités, élus, citoyens en consultation (le mobile est un écran de premier rang, pas un repli). Secondaire : géomaticiens (panneaux compacts et direct-manipulation ; peu dense pour l'analyste qui veut 12 panneaux ouverts).

## 5 principes
1. **La carte est l'interface** : plein écran partout, aucun cadre ni en-tête pleine largeur ; la navigation est un dock flottant.
2. **Apparaître au besoin, s'effacer ensuite** : un seul tiroir ouvert à la fois (Style, Propriétés), `Échap` ferme, les contrôles se décalent pour lui faire place.
3. **Le mouvement explique le lieu** : changer d'écran = zoomer/dézoomer le fond (520 ms) ; ouvrir un panneau = glisser depuis son bord ; mobile = feuille basculante.
4. **Pastilles, pas barres** : chaque action est une pastille de 44 px au minimum, groupée en îlots (zoom, outils, mode Édition/Aperçu), jamais une barre d'outils pleine largeur.
5. **Mots humains, couleur jamais seule** : « Carte », « Données », « Tableau de bord » ; les statuts portent icône + texte, les zones des motifs (hachures, points) en plus de la teinte.

## Système visuel (tout dans `tokens.css`)
- **Palette** : encre bleu nuit (`--prim-ink-*`) pour le texte, un seul accent **azur** `#1d5fd1` (clair) / `#8bb4ff` (sombre), un **corail** `#e4572e` réservé aux accents d'attention (avatar, itinéraire, mesure, barre mise en avant) pour ne pas diluer l'accent. Surfaces = verre blanc 86 % (clair) / ardoise 84 % (sombre) avec flou : les objets flottent *sur* la carte sans la cacher. La carte simulée a ses propres jetons (`--map-*`) : changer de look inclut le fond de carte.
- **Typographie** : Figtree Variable (chaleureux, formes rondes, accents français nets) ; 450/560/700 ; échelle 12→36 px. Plus de police monospace omniprésente (réservée aux raccourcis clavier).
- **Rayons** : 8/12/18/26 px et pastille 999 px. Plus l'objet est grand et flottant, plus il est arrondi (cartes et feuilles 26, panneaux 26, champs 12).
- **Ombres** : 3 niveaux d'élévation (`--sh-1..3`) + anneau 1 px (`--sh-ring`) qui garde la lisibilité des bords quand le verre se confond avec le fond ; en sombre, ombres plus profondes.
- **Mouvement** : 150 ms (survol), 220 ms (apparition), 520 ms (transition spatiale) ; courbes `ease-out` expo et `ease-spring` (léger dépassement sur les pastilles). `prefers-reduced-motion` supprime toutes les durées et le zoom de fond.
- **Abstraction** : un bloc `:root` (primitifs → sémantiques → composants) ; le sombre ne surcharge que les sémantiques. Les composants de `index.html` ne contiennent aucune valeur de couleur codée en dur, sauf les couleurs de *données* de la démo (pastilles de choix de couleur utilisateur). `tokens.json` est généré depuis `tokens.css` par `tokens-build.mjs` (identité garantie). La vue mobile et le sélecteur d'appareil du tableau de bord utilisent des *container queries* : le même composant réagit à la taille de son conteneur (aussi bon pour le SDK Lit et l'export d'apps).

## Forces
- Différenciation immédiate face à ArcGIS : on voit un territoire avant de voir un menu ; l'état vide, l'accueil et le catalogue sont déjà « de la carte ».
- Excellente économie d'espace : la carte garde 70-80 % de l'écran même avec deux panneaux ouverts.
- Mobile naturel (feuilles basculantes, dock en bas, cibles 44 px) ; le même modèle sert desktop et mobile.
- Thème/abstraction propres : look entier remplaçable en changeant un bloc.

## Faiblesses et risques
- **Lisibilité sur fond variable** : le verre dépend du fond (mesuré ci-dessous : AA tenu sur les 3 fonds testés, mais une couche très saturée sous un panneau est le pire cas) ; prévoir un repli opaque (`--c-surface-solid`) quand `backdrop-filter` est absent ou `prefers-reduced-transparency`.
- **Densité d'expert** : les analystes ouvrant 4 panneaux en même temps trouveront le modèle « un tiroir à la fois » contraignant ; un mode « épingler » est à concevoir.
- **Pages non cartographiques** (administration, alertes, atelier de données) : le « fond carte » n'a pas de sens ; elles ont besoin d'un fond neutre (la même grammaire de pastilles/panneaux sur `--c-canvas`) : non dessiné ici.
- **Coût GPU** : flou d'arrière-plan sur de grandes surfaces animées (surtout mobiles bas de gamme) ; la carte réelle (MapLibre) sera plus lourde que le SVG simulé.
- Dans la démo, le glisser-déposer des couches est remplacé par poignée + flèches clavier (le pointeur n'est pas implémenté).

## Effort de mise en œuvre (shell React / Radix / Tailwind v4)
Estimation : **moyen-fort, ~4-6 semaines d'une personne** (hors pages non cartographiques).
- Jetons : remplacer `shell/src/styles/tokens.css` par ce bloc (+ alias `--gs-*` → `--c-*` le temps de la migration) ; déclarer les jetons dans `@theme` de Tailwind v4 pour les utilitaires. Faible risque. **~2 j**.
- Kit Radix (~45 composants) : les composants gardent leurs primitives Radix, le restyle est de la CSS/classes ; `Popover`/`Dialog`/`Sheet` deviennent les panneaux flottants ; `Dialog` mobile → feuille basculante (vaul ou 40 lignes maison). **~1,5 sem.**
- Coque `AppLayout` : le plus gros changement. Passer d'une disposition « barre + contenu » à « carte au fond + calques flottants » (`MapStage`, `Dock`, `FloatingPanel`, gestion d'un tiroir actif unique) et rendre le catalogue au-dessus d'une carte légère (image/statique, pas MapLibre vivant, pour tenir le budget de 640 Ko). **~2 sem.**
- Éditeur de carte et builder : déplacer les panneaux existants dans les conteneurs flottants ; la logique est inchangée. **~1 sem.**
- CSP : aucun style dynamique à l'exécution requis (seules les variables custom changent) ; la démo pose quelques `style.setProperty` pour la visibilité/opacité, équivalent à un `style` géré par React sans `unsafe-inline` (via variables CSS sur un élément, ou classes).
- Bundle : pas de dépendance ; police variable Figtree latin ≈ 20 Ko woff2 (à comparer à Archivo + Plex Mono actuels).
- SDK Lit : les jetons traversent le Shadow DOM tels quels.

## Contraste AA mesuré
(Script `contrast.mjs`, sortie `contrast-report.txt` ; surfaces de verre composées sur le fond réel le plus défavorable.)

| Paire | Ratio |
|---|---|
| Clair : texte / surface de verre sur carte | 16,1 |
| Clair : texte atténué / verre sur carte (zone inondable : pire fond) | 5,6 (4,8) |
| Clair : blanc / accent (boutons primaires) | 5,8 |
| Clair : texte accent / fond d'accent doux | 6,0 |
| Clair : succès `#12603f` / fond doux · avertissement / fond doux · baisse / blanc | 6,3 · 5,1 · 5,9 |
| Clair : étiquettes de carte / fond | 5,3 |
| Sombre : texte / verre | 14,1 |
| Sombre : texte atténué / verre | 7,6 |
| Sombre : texte sur accent `#8bb4ff` | 8,7 |
| Sombre : succès / avertissement / verre | 9,0 · 9,8 |
| Sombre : étiquettes de carte / fond | 5,7 |
| Contours d'interface (3:1 requis) : clair / sombre | 3,1 / 4,7 |

Tous ≥ 4,5:1 (texte) et ≥ 3:1 (contours de champ). Autres points : focus 3 px visible partout (`--c-focus`), cibles ≥ 44 px (pastilles, boutons des couches, curseurs), onglets du dock navigables aux flèches, `aria-pressed`/`aria-selected`/`aria-expanded` sur les bascules, `aria-live` sur les messages, réordonnancement des couches au clavier (flèches haut/bas sur la poignée), statuts avec icône + texte.

## Fichiers
`index.html`, `tokens.css`, `tokens.json` (+ `tokens-build.mjs`), `fonts/` (Figtree, OFL), `capture.mjs`, `contrast.mjs`, captures `desktop-{catalogue,carte,dashboard}.png`, `mobile-{catalogue,carte}.png`, `desktop-{catalogue,carte}-dark.png` (+ `extra-*.png`).
