# Op de pipeline expérimentales (lot 9, release v0.2.0)

## Bilan v0.6 (2026-12-06) : 0 op expérimentale

`EXPERIMENTAL_OPS == frozenset()` (porte DATA P6, `core/tests/test_pipeline_catalog_v1.py`). Les 32
op ci-dessous ont été soit **graduées** (rejeu contre le vrai service : tests
`core/tests/realservice/test_real_<famille>.py`, workflow `connectors-real` et job `core-s3-real`),
soit **supprimées** (`REMOVED_OPS` dans `contracts.py`, avec l'op de remplacement conseillée). Le
registre brut compte 140 op (relevé du 2026-12-22) ; la palette du builder met en avant 18
« Essentiels » (`ESSENTIAL_OPS`). Le mécanisme (`CORE_PIPELINE_EXPERIMENTAL_OPS_ENABLED`, champs
`experimental`) subsiste, hors contrat. Le classement ci-dessous fait foi ; les sections suivantes
sont **historiques**.

## Classement (#279)

Relevé dans le code le 2026-12-22, gardé par `core/tests/test_pipeline_ops_qualification.py`
(une op qualifiée dont le test réel disparaît ou n'est plus lancé par un workflow, une op retirée
réintroduite, une ligne de ce tableau qui diverge du code font échouer la suite). Classes :
**qualifiée** (rejouée contre le vrai service conteneurisé, `core/tests/realservice/`) ou
**retirée** (`REMOVED_OPS`, refus explicite avec remplacement conseillé). Aucune op n'est
« expérimentale non vérifiée ».

Preuve récente : `connectors-real` vert sur les 5 familles le 2026-12-22 (run 51016728153) et le
2026-12-23 (run 51275716955) ; un test réel dédié par op depuis P21 (2026-12-23) ;
`core-s3-real` (job de `ci.yml`, MinIO construit depuis les sources) vert le 2026-12-22 (run
51143863134). Les services sont des conteneurs jetables du runner (`scripts/ci/real-services.sh
up|down`) : aucune ressource externe créée, aucun secret dans le dépôt. Le cron hebdomadaire de
`connectors-real` (lundi 03:17 UTC, branche par défaut) n'a encore produit aucun run planifié : les
preuves ci-dessus viennent des déclenchements `pull_request`.

| Op | Classe | Preuve / remplacement |
|---|---|---|
| `writer.email` | qualifiée | `test_real_mail_ftp.py` (Mailpit, STARTTLS) — famille `mail-ftp` |
| `reader.ftp` | qualifiée | `test_real_mail_ftp.py` (pure-ftpd TLS, lecture d'un fichier déposé hors op) — `mail-ftp` |
| `writer.ftp` | qualifiée | `test_real_mail_ftp.py` — `mail-ftp` |
| `writer.rabbitmq` | qualifiée | `test_real_nosql_mq.py` (RabbitMQ TLS, confirmations) — `nosql-mq` |
| `reader.mongodb` | qualifiée | `test_real_nosql_mq.py` (MongoDB TLS) — `nosql-mq` |
| `reader.connector.mssql` | qualifiée | `test_real_sql.py` (SQL Server 2022) — `sql` |
| `reader.connector.oracle` | qualifiée | `test_real_sql.py` (Oracle Free 23) — `sql` |
| `reader.connector.blob` | qualifiée | `test_real_blob.py` (MinIO, s3://) — job `core-s3-real` |
| `reader.wfs` | qualifiée | `test_real_ogc.py` (GeoServer 2.26) — `ogc` |
| `reader.wms` | qualifiée | `test_real_ogc.py` (GeoServer) — `ogc` |
| `reader.wcs` | qualifiée | `test_real_ogc.py` (GeoServer) — `ogc` |
| `transform.imageFetch` | qualifiée | `test_real_ogc.py` (GeoServer) — `ogc` |
| `transform.webMapTiler` | qualifiée | `test_real_ogc.py` (tuiles publiées sur MinIO) — `ogc` |
| `transform.geocode` | qualifiée | `test_real_geo.py` (Nominatim) — `geo` |
| `transform.route` | qualifiée | `test_real_geo.py` (Valhalla) — `geo` |
| `transform.isochrone` | qualifiée | `test_real_geo.py` (Valhalla) — `geo` |
| `writer.slack` | retirée | `transform.httpCall` (webhook entrant) ou `writer.email` |
| `writer.trello` | retirée | `transform.httpCall` |
| `writer.sns` | retirée | `transform.httpCall` ou `writer.rabbitmq` |
| `writer.kinesis` | retirée | `writer.rabbitmq` |
| `reader.kinesis` | retirée | `reader.connector.rest` |
| `writer.servicebus` | retirée | `writer.rabbitmq` |
| `writer.azurequeue` | retirée | `writer.rabbitmq` |
| `reader.azurequeue` | retirée | `reader.connector.rest` |
| `reader.cloudfile` | retirée | `reader.ftp` ou `reader.connector.blob` |
| `transform.mcpCall` | retirée | `transform.httpCall` |
| `reader.arcgisonline` | retirée | `reader.wfs` ou moissonnage ArcGIS |
| `reader.connector.googlesheets` | retirée | `reader.connector.rest` (export CSV publié) |
| `reader.ckan` | retirée | moissonnage CKAN ou `reader.connector.rest` |
| `reader.connector.snowflake` | retirée | `reader.connector.postgres` ou Parquet s3:// |
| `reader.connector.bigquery` | retirée | Parquet s3:// lu par `reader.connector.blob` |
| `reader.connector.databricks` | retirée | Parquet s3:// lu par `reader.connector.blob` |

Les writers à effet externe (messagerie, FTP) ne sont rejoués que contre ces conteneurs, jamais
contre un service de production. Une op future qui parle à un service tiers sans test réel entre
dans `EXPERIMENTAL_OPS` (masquée, refusée à l'écriture et à l'exécution tant que
`CORE_PIPELINE_EXPERIMENTAL_OPS_ENABLED=false`).

Décision de Tanguy : les vagues ARC/FME sont dans la release grand public, mais les op
qui parlent à un service tiers sans jamais avoir été rejouées contre le vrai service sont
**expérimentales** : `experimental: True` sur leur `OperationContract` (posé depuis
`EXPERIMENTAL_OPS`, `core/app/pipelines/ops/contracts.py`), derrière
`CORE_PIPELINE_EXPERIMENTAL_OPS_ENABLED` (défaut `false`).

## Critère

Une op est expérimentale quand **les deux** conditions sont vraies, relevées dans le code et
les tests, pas de mémoire :

1. elle appelle un service tiers à protocole ou API propre (messagerie, cloud, base ou
   entrepôt externe, serveur OGC/STAC, moteur de routage, géocodeur, serveur MCP) ;
2. aucun test d'intégration ne la rejoue contre ce service réel : les tests n'utilisent que
   des doubles (`monkeypatch` d'un client, `pytest-httpserver` imitant l'API, session HTTP
   factice), ou aucun appel réseau n'est exercé. L'ADR 0028 (« Conséquences ») le dit des
   connecteurs Trello, Service Bus, Kinesis, MCP, Dropbox/Box/Graph ; la matrice
   (`matrice-couverture-fme.jsonl`) le dit de Snowflake, Databricks et Google Drive.

Restent **stables** : les op DuckDB/Shapely/attributs/géométrie/raster fichier, les lecteurs de
fichiers locaux (`reader.file`, NetCDF, GRIB, OSM, CityJSON…), et les op qui ont un test
contre un vrai service local :

| Op stable | Preuve |
|---|---|
| `reader.connector.postgres`, `writer.connector.postgres.update/delete`, `transform.databaseJoin` | tests contre le vrai PostGIS de test (`CORE_TEST_DATABASE_URL`) : `test_pipeline_connector_runtime.py`, `test_pipeline_ops_dbio.py`, `test_pipeline_ops_reliquats.py` |
| `reader.connector.rest`, `transform.httpCall` | client HTTP générique, testé contre un vrai serveur HTTP local (`pytest-httpserver`) ; aucune API tierce spécifique |
| `transform.sqlExecutor` | DuckDB local |
| `reader.sentinel2`, `reader.landsat8`, `reader.netcdf`, `reader.osm`… | lisent un produit/fichier local (`CORE_PIPELINE_FILE_IO_ENABLED`), aucun service tiers |

## Liste (27 op)

| Op | Service | Raison / preuve |
|---|---|---|
| `writer.email` | SMTP | `test_pipeline_ops_messaging.py` : client SMTP remplacé, jamais de vrai serveur |
| `writer.trello` | Trello | ADR 0028 : forme d'API testée contre un double |
| `writer.servicebus`, `writer.azurequeue`, `reader.azurequeue` | Azure Service Bus / Queue | ADR 0028 ; doubles HTTP |
| `writer.sns` | AWS SNS | double (`test_pipeline_ops_messaging.py`) |
| `writer.kinesis`, `reader.kinesis` | AWS Kinesis | ADR 0028 ; double |
| `writer.rabbitmq` | RabbitMQ | `pika` remplacé par un double (en-tête de `test_pipeline_ops_messaging.py`) |
| `transform.mcpCall` | serveur MCP tiers | ADR 0028 ; double |
| `reader.cloudfile` (Drive, Dropbox, Box, Graph, Azure Files, HDFS…) | API fichiers cloud | `test_pipeline_ops_cloudfiles.py` : `pytest-httpserver` redirigeant `cf._API` ; matrice : « non testé contre le v[rai service] » |
| `reader.arcgisonline` | ArcGIS Online | idem (`httpserver`) |
| `reader.ftp`, `writer.ftp` | serveur FTPS | `FakeFtp` substitué à `ftplib.FTP_TLS` |
| `reader.connector.googlesheets` | Google Sheets | `test_pipeline_ops_dbio.py` : `pytest-httpserver` imitant l'API v4 |
| `reader.connector.mssql`, `reader.connector.oracle` | SQL Server / Oracle | `test_pipeline_connector_runtime.py` : gardes (non-SELECT, type de secret, secret absent) et résolution du dialecte SQLAlchemy sans réseau ; aucun aller-retour contre un serveur |
| `reader.connector.blob` | S3/GCS/Azure Blob externes | `test_pipeline_connector_runtime.py` : internes de `duckdb`/credentials interceptés (`_patch_blob_internals`) |
| `reader.mongodb` | MongoDB | `test_pipeline_ops_secretkinds.py` ne valide que le schéma du secret ; aucun test de connexion |
| `reader.wms`, `reader.wcs`, `reader.wfs` | serveurs OGC | `pytest-httpserver` (WMS/WCS) et session HTTP factice (WFS) imitant la réponse, jamais GeoServer/MapServer |
| `transform.imageFetch`, `transform.webMapTiler` | serveurs d'images/tuiles | `test_pipeline_ops_raster2.py` : `_fetch` remplacé par un double |
| `transform.geocode` | BAN / Nominatim | `test_pipeline_ops_arc4m.py` : `_FakeGeocoder` |
| `transform.isochrone`, `transform.route` | Valhalla | `test_pipeline_ops_routing.py` : `httpx.MockTransport` (`fake_valhalla`), jamais de Valhalla réel |

(Le décompte exact et à jour est `len(EXPERIMENTAL_OPS)` ; `test_pipeline_experimental_ops.py`
vérifie que chaque nom existe dans `OPERATIONS`.)

## Comportement

| Surface | Flag éteint (défaut) | Flag allumé |
|---|---|---|
| `GET /v1/pipelines/ops` | op absentes | présentes, `experimental: true` (les autres : `false`) |
| écriture d'une config (REST `/configs`, MCP `create_pipeline`/`update_config`) | 422 RFC 7807 « Opération expérimentale désactivée : … » | acceptée |
| exécution (run manuel, cron, webhook, aperçu, sidecar) | échec lisible du run, même message, avant toute exécution | normale |
| palette du builder | op absente | op présente, badge « Expérimental » |
| `GET /v1/instance`, `GET /v1/me` | `experimentalOpsEnabled: false` | `true` |

Jumelles vérifiées (piège n°14) : toutes les écritures de config pipeline passent par
`validate_pipeline_payload` (REST create/update/restore, MCP `create_pipeline` et
`update_config`) ; toute exécution passe par `_prepare()` (`run_pipeline`, `preview_pipeline`,
tâches procrastinate, planification, webhook, sidecar). `explain_pipeline` (lecture seule) ne
filtre pas. Le copilote n'a aucun outil de pipeline dans son allowlist.

## Pour sortir une op de l'expérimental

Rejouer l'op contre le vrai service (test d'intégration ou rejeu manuel documenté), puis la
retirer de `EXPERIMENTAL_OPS` et de ce document, et mentionner la bascule dans `CHANGELOG.md`.

## Pilotes (CORE-07)

Supprimées le 2026-12-07 (décision produit) : `writer.slack`, `reader.ckan`,
`reader.connector.snowflake`, `reader.connector.bigquery`, `reader.connector.databricks`
(pilotes retirés). Les autres op à pilote tiers sortent de l'image par défaut :
extra `connectors` (`--build-arg CORE_EXTRAS=connectors`), refus clair à l'exécution
(`missing_drivers`) si le pilote manque ; `playwright` : extra `export` (export-worker).

| Op | Modules requis |
|---|---|
| `reader.connector.mssql` | `pymssql` |
| `reader.connector.oracle` | `oracledb` |
| `reader.connector.blob` | `s3fs`, `aiohttp` |
| `reader.mongodb` | `pymongo` |
| `writer.rabbitmq` | `pika` |
