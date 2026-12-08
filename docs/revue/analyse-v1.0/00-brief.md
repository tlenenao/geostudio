# Analyse profonde v1.0 — brief commun (2026-12-06)

Objectif : construire la feuille de route **v0.2.0 → v1.0** (« version parfaite », traduite en portes
mesurables). Branche `analyse-v1.0` (= `origin/main` @ `5bb44ab8`, release v0.2.0).

## Règles pour chaque analyste

1. **Ne pas refaire les audits existants.** Lire d'abord, pour son domaine :
   `docs/revue/audit-2026-10-16/99-synthese.md`, `100-reliquats-partiels.md`, `101-*`, `102-*`,
   les `dimensions/dNN.md` et `concurrents/*.md` pertinents, `docs/revue/2026-10-23-plan-lancement-grand-public.md`,
   les entrées `ouvert`/`partiellement fermé` de `docs/revue/2026-09-04-backlog.md`,
   et `CLAUDE.md` (décisions figées, pièges). Un item déjà connu = le citer par son id (AUD-nnn,
   REV-nnn, GAP-nn) et dire s'il est **toujours vrai dans le code** (piège n°12 : le récit ment souvent).
2. **Tout constat est vérifié dans le code** avec une preuve `chemin:ligne`. Pas de preuve = marqué `(nv)`.
3. **Ne modifier aucun fichier hors de son rapport.** Pas de commit.
4. **Commandes légères seulement** : grep, wc, lecture, `codegraph explore "<question>"` (index présent),
   `git log`. **Interdit** : suite pytest/vitest/E2E complète, `docker compose up`, builds lourds
   (plafond RAM WSL ~12 Go, 8 analystes en parallèle). Un test ciblé d'un seul fichier est toléré.
5. Rédiger en **français**, concis, tableaux plutôt que prose.

## Format du rapport (`docs/revue/analyse-v1.0/NN-<domaine>.md`)

```
# NN — <domaine>
## 1. État des lieux mesuré      (chiffres : taille, couverture, dettes comptées)
## 2. Forces à préserver         (5 lignes max)
## 3. Constats                    tableau : id | type | constat | preuve | impact | effort | v1.0
```

- `id` = préfixe du domaine + numéro (ex. `CORE-01`).
- `type` ∈ **optimiser** (perf, coût, simplification, suppression), **améliorer** (bug, robustesse,
  dette, sécurité, UX d'existant), **enrichir** (capacité nouvelle).
- `impact` ∈ critique / fort / moyen / faible. `effort` ∈ S (≤1 j) / M (2-5 j) / L (>1 sem.) / XL (>1 mois).
- `v1.0` ∈ **bloquant** (pas de 1.0 sans) / **souhaitable** (1.0 meilleure avec) / **post-1.0**.

```
## 4. Ce que « parfait en 1.0 » veut dire pour ce domaine
   3 à 6 portes go/no-go mesurables (ex. « p95 tuile < 200 ms à 10^6 entités »).
## 5. Ce qu'il faut supprimer ou geler avant 1.0   (surface sans usage, flags morts, op expérimentales…)
## 6. Questions produit pour Tanguy                (seulement ce que le code ne tranche pas)
```

Viser 20 à 40 constats, **classés par valeur/effort**, pas un inventaire exhaustif. Préférer
peu de constats forts et prouvés à beaucoup de constats faibles.
