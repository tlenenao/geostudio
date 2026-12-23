# Mesures des tuiles MVT (v0.6-I, GEO-07)

Rejouable : `core/scripts/measure_tiles.py`. Référence 10^6 : workflow `Tiles bench` (hebdomadaire,
artefact `tiles-bench`, porte P4 bloquante) — **jamais joué sur un runner à la date de rédaction**.
Remplace `2026-10-16-mesures-rev283-1e6.md` (antérieure à l'échantillon `hashtextextended`
d'AUD-055 et au cache GEO-06).

La mesure « à froid » exige `X-Tile-Cache: miss` et celle « en cache » `hit` sur chaque requête
(sinon le script s'arrête : mesure invalide) ; le débit est mesuré cache entièrement réchauffé.

## Passage local réduit (10^5 entités) — indicatif, porte P4 NON attestée

Environnement : 2026-12-08, `uvicorn`-less (`create_app` + `TestClient`, administrateur surchargé)
sur la base `gs_v1_std_live` (PostGIS du conteneur `gs-v1-test`, localhost:5433), poste de
développement partagé avec d'autres sessions (load average ≈ 15 pendant la mesure), 5 s à 50 req/s
demandées. Les chiffres reflètent donc la charge de la machine autant que le code.

| zoom | n | froide p50 (ms) | froide p95 (ms) | en cache p95 (ms) |
|---|---|---|---|---|
| 0 | 1 | 459.8 | 459.8 | 27.4 |
| 2 | 9 | 70.3 | 97.3 | 70.1 (*) |
| 5 | 9 | 67.4 | 95.9 | 24.8 |
| 8 | 9 | 46.5 | 55.3 | 25.6 |
| 11 | 9 | 44.3 | 50.6 | 27.1 |
| 14 | 9 | 43.1 | 54.0 | 23.9 |

(*) Valeur non interprétable : n = 9 est un échantillon trop petit et la base est partagée (bruit) ; chiffre conservé tel que mesuré.

Débit : 40.7 req/s (250/250 hits), 503 : 0, autres erreurs : 0.
Sortie du script : `P4 ✗` sur « en cache p95 31 ms ≥ 30 » et « débit 40.7 req/s < 50 ».

## Lecture

- Froide : coût SQL réel (échantillon déterministe trié par hash de la PK, AUD-055). Le z0 inclut
  l'échauffement du premier appel (une seule tuile, donc p95 = valeur unique).
- En cache : clé de visibilité + lookup ; inclut autorisation, introspection, version de données.
- Le plafond de débit observé vient du client de mesure (`TestClient` + 16 threads, GIL partagé avec
  le serveur dans un seul process) et de la charge machine : à confirmer sur le runner.
- Résiduel : mesure en processus unique, hors réseau ; la latence Traefik/TLS s'ajoute. La
  référence 10^6 reste à produire par le workflow.

Commande : `cd core && DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_std_live
CORE_AUTH_MODE=mock CORE_ENV=development CORE_SECRETS_MASTER_KEY=<clé de test>
uv run python scripts/measure_tiles.py --rows 100000 --seconds 5`.

## Plafond de 5000 entités par tuile, mesuré à 50k et 500k (O06, REV-412)

Rejouable : `core/scripts/measure_tile_cap.py` (gardé par `core/tests/test_measure_tile_cap.py`).
Semis de `measure_tiles` (points uniformes sur la France, graine fixe) + index GiST ; chaque tuile
couvrant l'emprise rejoue la décision de la route avec ses propres requêtes SQL (sonde bornée,
agrégation `point_count`, plafond `MAX_TILE_FEATURES`). Mesure du 2026-12-23 sur PostgreSQL 16
(conteneur `gs-plan-A-pg`), `CORE_TILE_AGG_MAX_ZOOM=7` (défaut).

| entités | zoom | tuiles | agrégées | tronquées | entités représentées |
|---|---|---|---|---|---|
| 50000 | 0 | 1 | 1 | 0 | 50000 (100.0 %) |
| 50000 | 5 | 4 | 3 | 0 | 50000 (100.0 %) |
| 50000 | 7 | 30 | 0 | 0 | 50002 (100.0 %) |
| 50000 | 8 | 100 | 0 | 0 | 50002 (100.0 %) |
| 50000 | 10 | 1406 | 0 | 0 | 50005 (100.0 %) |
| 500000 | 0 | 1 | 1 | 0 | 500000 (100.0 %) |
| 500000 | 5 | 4 | 4 | 0 | 500000 (100.0 %) |
| 500000 | 7 | 30 | 25 | 0 | 500000 (100.0 %) |
| 500000 | 8 | 100 | 0 | 68 | 442951 (88.6 %) |
| 500000 | 10 | 1406 | 0 | 0 | 500031 (100.0 %) |

Lecture :

- Jusqu'à z7 inclus, aucune entité n'est perdue : les tuiles denses sont agrégées et la somme des
  `point_count` vaut exactement le nombre d'entités ; à z5, 500k se distingue de 50k d'un facteur 10
  exact côté cœur (le reliquat M1 de REV-412, comptage `queryRenderedFeatures` côté navigateur, ne
  porte que sur la mesure E2E, pas sur les tuiles).
- Au premier zoom brut (z8), 500k entités sur la France saturent 68 tuiles sur 100 à 5000 entités :
  11,4 % des entités ne sont pas dessinées (en-tête `X-Tile-Truncated`, badge « Tuile tronquée »).
  À z10, plus aucune tuile ne dépasse le plafond. `CORE_TILE_AGG_MAX_ZOOM=8` supprime la troncature
  à z8 pour ce semis (68 tuiles agrégées, 500 000 entités représentées, z9 sans troncature).
- Les quelques entités en trop des tuiles brutes (50002, 500031) sont des points posés sur l'arête
  de deux tuiles, présents dans les deux enveloppes : double comptage de la mesure, pas une perte.
