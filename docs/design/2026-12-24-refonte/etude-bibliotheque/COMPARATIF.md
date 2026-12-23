# Comparatif synthétique : bibliothèques UI pour le shell GeoStudio

> Synthèse de [`ETUDE-BIBLIOTHEQUE.md`](ETUDE-BIBLIOTHEQUE.md), qui donne le détail, les sources et la méthode.
> Versions et licences issues du registre npm le 2026-12-23. Δ JS mesuré par esbuild ([`bench/`](bench/)),
> en Ko bruts, face à Radix, pour le même jeu de 10 primitives.
> **Marge utilisable dans la charge initiale : 24 à 36 Ko** (seuil 640, mesure 572-584, marge imposée de 5 %).

| Option | Version · licence | Δ JS (Ko) | Style / CSP | Thème par `--gs-*` | a11y | SIG (arbre, table dense) | Look distinctif ? | Coût de migration | Score /100 | Verdict |
|---|---|---:|---|---|---|---|---|---|---:|---|
| **(a) Kit Radix re-skinné** | radix-ui 1.9.1 · MIT | **0** | Tailwind, CSS au build ✅ | natif ✅ | bonne (Radix) ; Combobox, Tree, Table maison | basique | ✅ total | **24 à 31 tâches**, 0 consommateur touché | **92** | **Retenu** |
| (h) React Aria + Tailwind | RAC 1.23.0 · **Apache-2.0** | +55 | Tailwind, `data-*` ✅ | natif ✅ | **référence**, fr intégré | **Tree DnD clavier, Table redim., Virtualizer** | ✅ total | 19 composants + environ 34 tests | 83 | **Porte ciblée** (2-3 composants SIG, chunks à la demande) |
| (b) shadcn/ui | CLI 4.24.1 · MIT | 0 | Tailwind ✅ | ✅ | = (a) | Data Table (TanStack) | ⚠️ look shadcn reconnaissable | faible, mais c'est déjà notre patron | 81 | Catalogue à piller, pas à adopter |
| (j) Sur mesure sans Radix | — | −100 à −150 (max) | CSS ✅ | ✅ | ❌ risque élevé (focus, typeahead) | à écrire | ✅ | 19 composants à réinventer | 72 | Écarté |
| (c) Ark UI (+ Park UI) | Ark 5.40.3 · MIT ; Park figé depuis 2024-11 | +68 | Tailwind ou Panda (2ᵉ moteur) | ✅ (Ark) | bonne (zag) | TreeView, ColorPicker | ✅ (Ark) | 19 composants | 71 | Écarté (Park stagne ; React Aria fait mieux sur le SIG) |
| (d) Mantine 9 | 9.9.1 · MIT | +78 | CSS + bloc de variables injecté au runtime | ❌ pont `--gs` → `--mantine` | correcte | Tree, Combobox, dates | ⚠️ look Mantine | 55 à 70 tâches **en big-bang** | 62 | Écarté (bundle, 2ᵉ système de thème) |
| (i) Carbon | @carbon/react 1.123.0 · Apache-2.0 | +3 JS, **+1,1 Mo CSS** | Sass | ❌ | excellente | moyen | ❌ IBM ; télémétrie à l'installation | big-bang | 48 | Écarté (le shell) ; `@carbon/web-components` (Lit) à garder en tête pour le SDK |
| (e) Chakra v3 | 3.38.0 · MIT | **+343** | ❌ Emotion à l'exécution | ❌ | bonne (Ark) | bon | ⚠️ | big-bang | 46 | Écarté |
| (f) MUI 9 / Joy | MUI 9.6.0 · MIT ; Joy beta abandonnée | +114 | ❌ Emotion (Pigment optionnel) | ❌ | bonne | Data Grid Pro **commerciale** | ❌ Material | big-bang | 44 | Écarté |
| (g) Fluent UI v9 | 9.75.3 · MIT | +223 | ❌ Griffel (extraction possible) ; Shadow DOM imparfait | ❌ | excellente | Tree, DataGrid | ❌ Microsoft 365 | big-bang | 44 | Écarté |
| (i) DSFR | 1.15.4 · Etalab 2.0 **+ CGU** | n/a (711 Ko CSS) | CSS | ❌ | RGAA | — | ❌ marque de l'État | — | **0** | **Éliminatoire** : « Utilisation interdite en dehors des sites Internet de l'État » |
| (i) Spectrum S2 | 1.9.0 · Apache-2.0 | n/m | macro au build ✅ | ❌ | excellente | via React Aria | ❌ Adobe | big-bang | — | Écarté ; son socle React Aria est retenu en (h) |
| Base UI (hors liste) | 1.10.0 · MIT | +125 (borne haute) | Tailwind ✅ | ✅ | bonne | Combobox | ✅ | 19 composants | — | **Plan B** si Radix décroche |

**Pondération** : migration 20 · look et thème 20 · bundle 15 · CSP 10 · a11y 10 · SIG 10 · licence 5 (éliminatoire) ·
maturité 5 · Shadow DOM/Lit 5.

**Hors coût de migration** (score sur 80), React Aria passe devant d'un point (73 contre 72). C'est pourquoi
on ouvre une porte React Aria au lieu d'une migration générale.

**Recommandation** : (a) + porte (h). Le look se joue dans les jetons et les compositions, pas dans
la bibliothèque. La porte de bundle interdit toute cohabitation dans le chunk initial. `--gs-*`
reste l'unique système de thème.
