# ADR 0036 — Rebasage de la chaîne Alembic sur le schéma de v0.2.0 (révision 0163)

- Statut : **acceptée** (proposée le 2026-12-08, couloir v0.6-L, tâche 6 ; décision D-L1 validée par Tanguy le 2026-12-25).
- Contexte : CORE-24 (`docs/revue/analyse-v1.0/01-core-architecture.md`). La chaîne compte 90 révisions jusqu'à v0.2.0 ;
  une quarantaine de tests de migrations la rejouent depuis une base vide. Des instances v0.1 et
  v0.2 existent : une fusion destructive des révisions est exclue.

## Constat vérifié

La tête Alembic de v0.2.0 est **`0163`**, pas `0180` : la numérotation n'est pas chronologique
(`… 0172 → 0180 → 0160 → 0161 → 0162 → 0163 → 0200 → …`, calculé depuis les `down_revision` au
tag `v0.2.0`). Les tags `v0.2.0-rc1` à `rc4` sont aussi à `0163`, avec un `core/alembic`
identique ; `v0.1.0` est à `0027`. Aucune révision ≤ `0163` n'a été modifiée depuis v0.2.0.

## Décision

1. **Livré en 1.0 (tâche 6) : l'instantané et sa preuve, sans effet sur la chaîne.**
   `core/alembic/baseline/` contient `prelude.sql` (extensions postgis/vector/pg_trgm, rôles
   `gis_rls`/`gis_rls_masked` et leur `GRANT … TO current_user`, objets de cluster que `pg_dump`
   n'émet pas), `v0_2_0_schema.sql` et `v0_2_0_data.sql`, générés par
   `core/scripts/dump_baseline_schema.py`. `core/tests/test_baseline_schema.py` prouve que
   l'instantané, appliqué sur une base vierge sans extension, redonne exactement le dump (schéma et
   lignes semées, aux uuid4/`now()` près) de la chaîne `0001→0163`. `alembic/env.py` et les
   révisions historiques sont inchangés.
2. **Reporté après la 1.0 (tâche 7, REV-532) : la révision de base.** Une révision
   `0163_baseline_v0_2_0.py` (`revision = "0163"`, `down_revision = None`) remplacerait les 90
   révisions ; `0200` garde `down_revision = "0163"` sans modification. Une instance déjà en `0163`
   ne rejoue rien ; une installation neuve exécute l'instantané en une transaction
   (`SET LOCAL check_function_bodies = false`, puis prélude, schéma, données).
3. **Plancher (D14).** v0.2.0, rc1 à rc4 comprises (`0163`). Une instance v0.1.x (`0027`) monte
   d'abord en v0.2.0 avec l'image v0.2.0. Tout état intermédiaire de `dev` antérieur à `0163`
   serait refusé. Sans effet tant que la tâche 7 n'est pas livrée.
4. **Retour arrière.** La révision de base refusera tout downgrade (`RuntimeError`). Revenir de la
   1.0+ vers v0.2.0 passe **uniquement** par `deploy/backup/restore.sh` d'une sauvegarde prise avant
   la montée, comme déjà prescrit (AUD-192, `scripts/upgrade.sh`).

## Preuves exigées avant la tâche 7

- `upgrade-test.yml` (`from: v0.2.0` → branche) joué au vert sur un runner réel (REV-407).
- Une sauvegarde d'une instance v0.2.0 réelle (Proxmox ou OCI) restaurée puis montée à `head` avec
  la nouvelle image.
- `test_baseline_schema.py` vert, et `test_db_roles_runtime.py` vert avec la révision de base :
  installation neuve en rôle non superutilisateur (chemin `db-init`), seule preuve que le prélude
  fonctionne sans superutilisateur.

## Conséquences

- Tant que la tâche 7 est reportée, les fichiers de `core/alembic/baseline/` sont inertes : ils
  sont embarqués dans l'image (`COPY alembic`) mais jamais exécutés. L'instantané reste juste tant
  qu'aucune révision ≤ `0163` n'est modifiée ; le test d'identité le signalerait.
- À la tâche 7 : retirer de `migration_guard.DROPPED_TABLES` et `DROPPED_COLUMNS` toutes les clés des
  révisions supprimées (calculées par la chaîne, pas par l'ordre des noms), garder les tests 0200+,
  `test_model_alembic_parity.py`, `test_migration_concurrent.py`, `test_db_roles*.py` et les helpers
  de `test_migrations_p09.py`. Plus aucune migration restante n'utilisera `CREATE INDEX
  CONCURRENTLY` : le verrou anti-interblocage d'`env.py` ne sera plus exercé (accepté).
- Les uuid de rôles et la date de génération sont figés dans `v0_2_0_data.sql` : la tâche 7 devra
  trancher (les garder tels quels ou les régénérer).
- `pg_dump` doit être de la même version majeure que le serveur : la CI et `make test` passent par
  le `pg_dump` du conteneur (`PG_DUMP`).
