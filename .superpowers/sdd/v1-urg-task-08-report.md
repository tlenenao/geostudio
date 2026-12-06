# Task 08 (CORE-14) - rapport
Implemente selon le brief (SET LOCAL par transaction via event "begin" sur make_engine, moteur API borne dans main.py, rls_scope restaure la valeur precedente).
Variables introduites : CORE_DB_API_STATEMENT_TIMEOUT_MS, CORE_DB_API_IDLE_TX_TIMEOUT_MS (defaut 60000), cablees .env.example, compose (service core), helm values.
CORE_DB_STATEMENT_TIMEOUT_MS (rls_scope) inchange. Falsification : restauration par '0' -> 2 tests RLS rouges.
Tests : test_db_transaction_bounds + test_features_rls + test_deployability : 224 passed.
Concerns : (1) borne idle-in-tx 60 s s'applique aussi aux sessions API tenant une transaction ouverte pendant un calcul DuckDB/export long (non verifie route par route) ; (2) les set_config(..., true) de tiles/routes (10-15 s) restent plus stricts et prevalent ; (3) CORE_DB_STATEMENT_TIMEOUT_MS absent de .env.example (preexistant).

## Correctifs de revue
- Défaut `CORE_DB_API_IDLE_TX_TIMEOUT_MS` = 300000 (main.py, .env.example, compose, helm, test); statement reste 60000.
- `apply_collection_ddl` (point commun de register/PUT collections, xlsform, provisioning) fait `SET LOCAL statement_timeout = 0` en tête et restaure la valeur en fin. Test `test_ddl_is_not_bounded_by_the_api_statement_timeout` (moteur borné à 1 ms) : rouge avant déplacement du SET LOCAL en tête, vert ensuite.
- `.env.example` : commentaires (borne idle > étapes longues, 0 désactive) + `CORE_DB_STATEMENT_TIMEOUT_MS` documenté ET câblé (compose core + helm), retiré des exemptions de test_deployability.
- CHANGELOG `[Unreleased]/Fixed` : une ligne.
- Tests : `pytest tests/test_db_transaction_bounds.py test_deployability.py test_collections_ddl.py test_collections_routes.py test_features_rls.py` -> 289 passed. ruff check/format OK.
