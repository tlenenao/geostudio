# Proposition 02 — « Aurora »

## Intention
Une interface qui se comporte comme une lumière douce posée sur le territoire : des panneaux de verre dépoli
flottent au-dessus de la carte, un voile aurore (violet, cyan, rose) respire en fond, et la seule chose qui
brille vraiment est l'action principale (halo). On cherche l'effet « waouh » et la chaleur d'une app grand
public, sans sacrifier la lisibilité d'un outil de travail.

## Public
Agents de collectivités et élus (premier contact séduisant, onboarding visible), citoyens en consultation
mobile ; les géomaticiens y gagnent une carte qui reste la vedette (les panneaux ne la masquent jamais
entièrement). Moins adapté aux écrans très denses d'administration (voir faiblesses).

## 5 principes
1. **La carte reste dessous, tout le reste flotte** : chaque panneau est un verre (blur 22-34 px) qui laisse deviner la carte.
2. **Une seule chose brille** : le dégradé + halo est réservé à l'action principale de l'écran (Créer, Publier, Appliquer, mode actif).
3. **Profondeur par niveaux** : fond aurore, verre, verre fort (en-tête, inspecteur, cartes), puis ombres 1-3 ; la hauteur dit l'importance.
4. **Fluidité mesurée** : 150-220 ms, ressort doux sur les pressions et survols, entrée d'écran 600 ms, dérive aurore 28 s (coupée si mouvement réduit).
5. **Lisible d'abord** : le verre est assez opaque pour tenir AA sur le pire fond, rien n'est porté par la couleur seule (cases cochées, hachures sur les classes fortes, libellés « Hausse/Baisse »).

## Choix de design (justifiés)
- **Palette** : violet #5b3df0/#6d4aff (accent, identité « sexy » loin du sarcelle d'usine), cyan (données, pistes, focus), rose (alerte douce, fin de dégradé). Sombre par défaut (le verre y est plus beau et les halos y lisent), clair soigné (verre blanc laiteux, texte #17133a). Tous les couples en `light-dark()` dans un seul bloc `:root`.
- **Typographie** : Plus Jakarta Sans Variable (OFL, fichiers locaux latin + latin-ext, ~60 Ko), chaleureuse et géométrique ; remplace Archivo + Plex Mono (le mono disparaît de l'UI courante). Graisses 450/600/750, titres en interlettrage serré.
- **Rayons** : 10 / 16 / 24 / pilule. Grands rayons = douceur ; toutes les actions et onglets sont des pilules.
- **Ombres** : teintées violet en clair, noires en sombre ; une ombre « halo » (lueur + liseré interne) réservée au primaire.
- **Mouvement** : ease-out expo (`.22,1,.36,1`) + ressort (`.34,1.56,.64,1`), entrée d'écran et de cartes en cascade (60 ms), pulsation du halo, dérive des blobs aurore (transform seul, pas de filtre animé).
- **Repli** : `@supports not (backdrop-filter)`, `prefers-reduced-transparency`, et bascule manuelle (bouton « verre » de l'en-tête, capture `desktop-carte-sans-verre.png`) remplacent le verre par `--gs-glass-solid` opaque ; la mise en page ne change pas.

## Forces
- Effet d'engagement immédiat, très différenciant face à ArcGIS ; onboarding et vide soignés.
- Le look change par le seul bloc `:root` (verre, flou, teintes, rayons modulables : un « mode sobre » = flou 0 + glass-solid).
- Cohabite avec Radix (les primitives restent, seuls les jetons et quelques classes de surface changent).
- Bonne lecture carte : les panneaux sont compacts et flottants.

## Faiblesses
- Coût GPU du flou sur les machines modestes (voir plus bas) ; plusieurs couches de verre superposées sont à éviter (règle : un seul niveau de verre empilé).
- Le contraste dépend de ce qui est dessous : on le garantit par l'opacité plancher, au prix d'un verre moins « transparent » qu'un pur effet visionOS.
- Risque de « tout est lumineux » : la discipline du halo unique est indispensable.
- Les tableaux denses (admin, tables de données) gagnent à passer en surfaces `glass-solid`.
- Export statique d'apps / SDK Shadow DOM : `backdrop-filter` fonctionne, mais flouter un fond de page tiers est imprévisible ; prévoir le repli opaque par défaut en intégration.

## Effort de mise en oeuvre (shell React / Radix / Tailwind v4)
**Moyen (~2-3 semaines d'une personne).**
1. Remplacer `shell/src/styles/tokens.css` par ce bloc (renommer `--gs-*` déjà alignés ; ajouter les jetons verre/halo/aurore) et exposer dans `@theme` Tailwind v4 (couleurs, rayons, ombres, polices) : 1-2 j.
2. Primitives du kit `ui/kit` : ajouter une variante `surface="glass"` (Popover, Dialog, Sheet, Tooltip, Select, Card, Tabs, Button primary + halo) : 1 sem.
3. Fond aurore (composant `<AuroraBackdrop/>` en `position:fixed`, 3 divs) et bascule `data-theme` + `glass` (persistance utilisateur) : 1-2 j.
4. Écrans : cartes catalogue, panneaux flottants de l'éditeur, inspecteur du builder : 1 sem. ; `theme.ts` des apps : mapper primary/surface sur les mêmes jetons.
5. `light-dark()` exige un navigateur récent (2024+) ; sinon le garder derrière un fallback `data-theme` (génération de deux blocs par un script). Aucun style runtime : compatible CSP stricte. Poids : police ~60 Ko + CSS < 10 Ko, bien sous le plafond de 640 Ko.

## Contraste AA mesuré
Calcul WCAG sur le pire fond sous le verre (zones colorées de la carte, rose clair, violet) sans compter le flou (qui moyenne, donc pessimiste) :

| Cas | Sombre | Clair |
|---|---|---|
| Texte principal sur verre | 7,4 à 13,8:1 | 9,8 à 17,6:1 |
| Texte atténué sur verre | 4,5 (pire cas rose #ff7ac0) à 8,3:1 | 4,6 (pire cas violet foncé) à 8,3:1 |
| Lien / accent texte | 4,8 à 9,0:1 | 4,5 à 8,1:1 |
| Blanc sur bouton (violet → rose) | 5,2 / 5,0 / 4,8:1 | 6,2 / 5,6 / 4,8:1 |
| Succès / danger / alerte | 9,9 / 7,3 / 10,6:1 | 5,4 / 6,6 / 5,9:1 |
| Contour de champ (3:1 requis) | 4,9:1 | 4,0:1 |

Tous >= 4,5:1 (texte). Limite : le pire cas « muted sombre sur rose vif » est à 4,5 pile, ne pas éclaircir le rose de la rampe sans foncer le verre. Focus : anneau 2 px cyan, visible sur les deux thèmes. Cibles mobiles >= 44 px, `prefers-reduced-motion` respecté.

## Coût de performance du flou
Mesure faite ici : Chromium headless **sans GPU** (rendu logiciel SwiftShader), 150 images en défilement : ~165 ms/image avec verre vs ~140-165 ms sans, bruit supérieur à l'écart ; donc **non concluante pour un vrai GPU** (le rendu logiciel est dominé par le raster des blobs aurore plein écran). À retenir qualitativement : sur GPU, le coût d'un `backdrop-filter` est proportionnel à la surface floutée × rayon ; ici ~6 surfaces, la plus grande (inspecteur / couches) ~300 × 800 px, ce qui est modeste (cible : < 3 couches de verre visibles qui se chevauchent, pas de verre sur plein écran). Mesures conseillées avant adoption : Lighthouse/trace sur un portable d'entrée de gamme et mobile milieu de gamme ; leviers prévus : `--gs-blur` réduit, `glass-solid` sur mobile bas de gamme (`prefers-reduced-transparency` déjà câblé), blobs aurore figés.

## Fichiers
`index.html` (3 écrans par onglets, bascule clair/sombre, bascule du verre, mobile < 700 px), `tokens.css` (un seul bloc `:root`), `tokens.json`, `fonts/` (Plus Jakarta Sans, OFL), `shoot.mjs` (captures), captures PNG (clair, sombre, mobile, sans verre).
