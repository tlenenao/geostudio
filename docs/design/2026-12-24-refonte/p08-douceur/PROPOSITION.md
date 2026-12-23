# P08 — « Douceur »

## Nom et intention
**Douceur** : un GeoStudio qui ressemble à un jouet bien fait plutôt qu'à un outil d'ingénieur. Claymorphisme discret : volumes gonflés, ombres externes ET internes douces (effet argile/néomorphisme), boutons pilule qui rebondissent, très grands rayons, pastels pêche / lavande / menthe / ciel, police ronde (Nunito Variable, OFL, fichiers locaux), grandes icônes colorées dans des tuiles. Le but : désarmer l'utilisateur non expert devant une carte.

## Public
Agents de collectivités non géomaticiens, élus, citoyens en consultation ; premiers pas guidés. Moins adapté au géomaticien qui veut de la densité (voir faiblesses).

## 5 principes
1. **Rassurer avant d'expliquer** : onboarding en 3 pas (« 1 étape sur 3 »), vocabulaire humain (Carte, Données, Tableau de bord), états vides amicaux avec une action.
2. **Tout est un objet qu'on touche** : volume = affordance. Relief = cliquable, creux (ombre interne) = champ, zone de saisie ou état « enfoncé/actif ».
3. **Une couleur = une famille, jamais seule** : chaque famille (pêche, menthe, ciel, lavande) a 3 rôles (fond doux, encre foncée, aplat) ; l'information porte toujours aussi une icône, une lettre ou un texte (légende A/B/C, ✓ des filtres).
4. **Le pastel est un fond, jamais un texte** : texte toujours en encre foncée sur pastel ; contraste mesuré, pas supposé.
5. **Le mouvement confirme, il ne décore pas** : ressort doux (150-320 ms) au survol/appui, tout coupé sous `prefers-reduced-motion`.

## Palette (justifiée)
- Fond crème-pêche `#fff5ec`, cartes `#fffbf6` : chaud, éloigné du gris « techno ». Sombre : aubergine nuit `#1c1829` / `#2a2540` (pas de noir pur : les ombres d'argile n'existent que sur un fond non noir).
- Action principale : lavande `#b7a2ff` avec texte aubergine `#231552` (7,4:1) — on inverse la logique habituelle : pastel + encre foncée plutôt que couleur saturée + texte blanc, ce qui garde la douceur ET le contraste.
- Quatre familles `*-soft` (tuile), `*-ink` (texte/icône), `*-solid` (aplats de graphiques, pastilles de couleur).
- Focus : violet profond `#3b1fa8` (clair) / jaune `#ffe27a` (sombre), anneau plein de 4 px décalé de 3 px (10:1 et 13,5:1) — le plus visible possible, identique partout.

## Typographie
Nunito Variable (arrondie, OFL, 2 sous-ensembles woff2 locaux ≈ 75 Ko), poids 500/700/800. Titres en 800, interlignage serré ; corps 17 px (1,0625 rem) volontairement généreux. Pas de monospace dans l'interface. Échelle : 13 / 15 / 17 / 21 / 28 / 38 / 44 px (KPI).

## Rayons
14 / 22 / 32 / 44 px + pilule. Règle : plus l'objet est gros, plus le rayon est grand (carte 44, widget 32, tuile 22, puce 14) ; tout contrôle interactif est une pilule. Les ellipses d'angle 10 px sur le logo et le blob d'état vide donnent un petit côté « bulle de dialogue ».

## Ombres
Quatre recettes dans `tokens.css` : `raised` (relief), `float` (panneaux flottants, survol de carte), `soft` (petits objets), `pressed`/`well` (creux). Chacune combine ombre externe chaude, reflet blanc opposé, et deux ombres internes (haut-gauche clair, bas-droite teinté). Les couleurs d'ombre sont des jetons séparés (`--sh-*`), teintées pêche en clair, violet-noir en sombre : changer de look d'ombre ne touche pas aux compositions.

## Mouvement
`--dur-fast` 150 / `--dur` 220 / `--dur-slow` 320 ms ; `--ease-spring` (léger dépassement) pour tout ce qui se soulève (boutons +2 % et −3 px, cartes −6 px avec 0,4° de rotation, pastilles ×1,12) ; `--ease-out` pour les apparitions d'écran. Appui = bascule vers l'ombre interne (le bouton s'enfonce). `prefers-reduced-motion` : transitions et animations supprimées.

## Forces
- Très engageant et rassurant ; différenciateur fort face à ArcGIS (froid, dense).
- Hiérarchie nette : l'action principale (lavande) ne se confond jamais avec le reste.
- Focus bien plus visible que la moyenne ; cibles ≥ 44 px partout (48 px pour les boutons principaux) ; mobile naturel (barre basse + panneau de couches en « sheet »).
- Abstraction vraiment poussée : tout le look tient dans un bloc `:root` de ~80 jetons, thèmes clair/sombre via `light-dark()` (pas de second bloc de jetons).

## Faiblesses
- **Densité faible** : volumes, ombres et marges consomment ~25 % de place en plus ; pénible pour tables larges, inspecteurs chargés, gros catalogues. Prévoir un jeton de densité (`--control-h`, `--sp-*`) pour un mode « compact ».
- Image « grand public/jeunesse » : peut sembler peu sérieuse pour des géomaticiens ou un SIG réglementaire ; le public expert devra pouvoir choisir un autre thème.
- Les ombres multiples coûtent en rendu (cartes nombreuses, listes virtualisées longues) : à mesurer sur 500 cartes ; repli possible vers `--shadow-soft` seule.
- Le pastel est fragile : toute nouvelle couleur de série de données doit passer par la mesure (le script `contrast.py` le fait). Palettes de cartes thématiques denses : `*-solid` insuffisants au-delà de 4 séries.
- Les creux (ombre interne) et reliefs sont peu lisibles en forte lumière / écrans bas de gamme : le texte et le focus ne dépendent jamais de l'ombre.
- `light-dark()` : Chromium ≥ 123, Firefox ≥ 120, Safari ≥ 17.5 ; le repli (deux blocs) est nécessaire si le support ciblé est plus ancien.

## Effort de mise en oeuvre dans le shell (React / Radix / Tailwind v4)
**Moyen** (≈ 2 à 3 semaines pour le kit de 45 composants, sans refonte de structure).
1. `tokens.css` : mapper `--gs-*` sur ces jetons (alias) puis exposer les jetons à Tailwind v4 via `@theme` (couleurs, rayons, ombres, durées) — ~1 jour.
2. Kit Radix : seul le style change (Button, Input, Select, Switch, Slider, Tabs, Dialog, Popover, Chip) ; les ombres composées deviennent des utilitaires (`shadow-raised`, `shadow-well`, …) — ~1,5 semaine.
3. Écrans : bandeau d'onboarding, états vides, panneaux flottants, barre basse mobile : composants nouveaux ou ajustés — ~1 semaine.
4. Thème des apps (`builder/theme.ts`) : ajouter `radius` et `elevation` à côté de `primary/background/surface/text/muted/border` ; Web Components : les jetons traversent le Shadow DOM (variables CSS) sans changement.
5. Police : Nunito Variable ≈ 75 Ko woff2 (latin + latin-ext) à préchargeer ; budget bundle (640 Ko JS) non impacté. CSP : aucun style runtime ; seules les valeurs d'opacité de couche utilisent `style` (à passer en variable CSS posée par classe/attribut dans la vraie app).
6. Risque principal : performance des ombres multiples sur les grilles longues ; décision de densité à prendre avant la généralisation.

## Contraste AA mesuré
Script : `contrast.py` (WCAG 2.x, lit directement `tokens.css`) ; rapport complet : `contrast-report.md` (62 paires clair + sombre, **0 échec**). Extraits (clair / sombre) :
| Paire | Clair | Sombre | Seuil |
|---|---|---|---|
| Texte / fond | 12,65 | 15,63 | 4,5 |
| Texte atténué / carte | 6,58 | 8,35 | 4,5 |
| Texte atténué / creux de recherche | 5,65 | 10,61 | 4,5 |
| Bouton primaire (encre sur lavande) | 7,40 | 8,38 | 4,5 |
| Encre sur pastel (pêche / menthe / ciel / lavande) | 7,16 / 7,09 / 7,00 / 7,98 | 8,06 / 8,34 / 7,82 / 7,66 | 4,5 |
| Lien / icône `lav-strong` sur carte | 7,19 | 9,31 | 4,5 |
| Bordure de champ | 3,62-3,78 | 5,07-6,01 | 3 |
| Anneau de focus / fond, carte, creux | 10,03 / 10,47 / 8,99 | 13,54 / 11,42 / 14,51 | 3 |
| Aplats pêche / menthe / ciel / lavande sur carte | 3,56 / 3,30 / 4,02 / 4,86 | 7,25 / 7,30 / 6,59 / 4,84 | 3 |
| Étiquette de carte sur zone pêche | 4,50 | 4,75 | 4,5 |

Corrigés pendant la mesure : pêche solide clair (2,91 → 3,56), zone pêche sombre sous étiquette (3,31 → 4,75). Point limite à surveiller : étiquette sur zone pêche en clair à 4,50 (pile au seuil). Info jamais portée par la seule couleur : légende avec lettres A/B/C, ✓ sur filtres et pastille choisie, icône + libellé sur chaque badge de type, valeurs au-dessus des barres.

## Fichiers
`index.html` (3 écrans par onglets, bascule clair/sombre, bouton « vue mobile 390 px » ; s'ouvre aussi sur `#carte`, `#dash`, `?dark`), `tokens.css`, `tokens.json`, `fonts/` (Nunito, OFL), `contrast.py` + `contrast-report.md`, `shoot.mjs` (captures), `focus.mjs` (`desktop-focus.png`), captures PNG.
