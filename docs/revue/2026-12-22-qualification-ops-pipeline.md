# Qualification des 32 opérations de pipeline « expérimentales » (issue #279)

Date : 2026-12-22. Document de constat ; la politique proposée est dans l'ADR 0039. Établi par lecture du code
et des tests, **aucun test rejoué** pour ce document.

## Constat : la prémisse de l'issue est périmée

L'issue cite les lignes ~674 et ~1205 du `CHANGELOG.md`, qui décrivent la v0.2 (« 32 opérations
expérimentales »). Depuis le couloir v0.6-J :

- `core/app/pipelines/ops/contracts.py:713` : `EXPERIMENTAL_OPS = frozenset()` ; verrouillé par
  `core/tests/test_pipeline_catalog_v1.py:7` (`test_no_experimental_op_in_1_0`). `blocked_experimental_ops`
  (`core/app/pipelines/config_validation.py:134`) tourne donc à vide : le mécanisme (flag
  `CORE_PIPELINE_EXPERIMENTAL_OPS_ENABLED`, champs `experimental`) subsiste, sans opération.
- `CHANGELOG.md:248` (« No experimental pipeline operation left ») : 16 opérations « graduées » et
  `CHANGELOG.md:190` / `contracts.py:895` (`REMOVED_OPS`) : 16 opérations **supprimées**. 16 + 16 = 32.
- **Réserve essentielle** : « gradué » repose sur des tests écrits dans `core/tests/realservice/` et sur le
  workflow `.github/workflows/connectors-real.yml` (matrice geo, sql, nosql-mq, mail-ftp, ogc ; manuel,
  lundi 03:17 UTC, et sur PR touchant `core/app/pipelines/**`). Ce workflow n'a **jamais été joué sur un
  runner** (REV-485, `docs/revue/2026-09-04-backlog.md:4554`). La graduation est donc « test écrit »,
  pas « preuve récente » au sens du critère d'acceptation de l'issue.

## Tableau opération × statut

Légende : **Q** = qualifiée par test sur service réel (test écrit, preuve CI à produire) ; **R** = retirée
(`REMOVED_OPS`, refus 422 `REMOVED_OP`, remplacement indiqué) ; **E** = expérimentale (aucune aujourd'hui).

| Opération | Service | Statut | Test réel (`core/tests/realservice/`) |
|---|---|---|---|
| `writer.email` | SMTP (STARTTLS) | Q | `test_real_mail_ftp.py::test_email_is_delivered_over_starttls`, `…without_tls_is_refused…` |
| `reader.ftp`, `writer.ftp` | FTPS | Q | `test_ftps_write_then_read_round_trip`, garde d'egress, portée du secret |
| `writer.rabbitmq` | RabbitMQ (TLS) | Q | `test_real_nosql_mq.py::test_rabbitmq_publishes_confirmed_messages_over_tls`, non routable, egress |
| `reader.mongodb` | MongoDB | Q | `test_mongodb_reads_and_flattens`, egress, refus clair |
| `reader.connector.mssql` | SQL Server | Q | `test_real_sql.py::test_mssql_round_trip` |
| `reader.connector.oracle` | Oracle | Q | `test_oracle_round_trip`, `test_oracle_reads_a_table_created_just_before` (ORA-01466) |
| `reader.connector.blob` | S3 (MinIO) | Q | `test_real_blob.py` (CSV, Parquet, refus de préfixe) ; aussi en CI bloquante (`ci.yml:168`, job `core-s3-real`). **Seul S3 est rejoué** : GCS et Azure Blob ne le sont pas |
| `reader.wms`, `reader.wcs` | serveur OGC | Q | `test_real_ogc.py::test_wms_and_wcs_return_rasters` |
| `reader.wfs` | serveur WFS | Q | `test_wfs_reads_states` (appel direct `wfs.read_wfs`, pas via le graphe) |
| `transform.imageFetch`, `transform.webMapTiler` | WMS/tuiles | Q | `test_image_fetch_then_web_map_tiler` (un seul test pour deux op) |
| `transform.geocode` | Nominatim | Q | `test_real_geo.py::test_geocode_finds_a_monaco_address` |
| `transform.route`, `transform.isochrone` | Valhalla | Q | `test_route_and_isochrone_against_valhalla` (un test pour deux op) |
| `writer.slack` | Slack | R | `transform.httpCall` vers un webhook, ou `writer.email` |
| `writer.trello` | Trello | R | `transform.httpCall` |
| `writer.sns` | AWS SNS | R | `transform.httpCall` ou `writer.rabbitmq` |
| `writer.kinesis`, `reader.kinesis` | AWS Kinesis | R | `writer.rabbitmq` / `reader.connector.rest` |
| `writer.servicebus`, `writer.azurequeue`, `reader.azurequeue` | Azure | R | `writer.rabbitmq` / `reader.connector.rest` |
| `reader.cloudfile` | Drive/Dropbox/Box/Graph… | R | `reader.ftp` ou `reader.connector.blob` |
| `transform.mcpCall` | serveur MCP tiers | R | `transform.httpCall` |
| `reader.arcgisonline` | ArcGIS Online | R | `reader.wfs` ou moissonnage `app.harvest` |
| `reader.connector.googlesheets` | Google Sheets | R | `reader.connector.rest` (CSV publié) |
| `reader.ckan` | CKAN | R | moissonnage CKAN ou `reader.connector.rest` |
| `reader.connector.snowflake`, `…bigquery`, `…databricks` | entrepôts | R | export Parquet vers `s3://` lu par `reader.connector.blob` |

Total : 16 Q, 16 R, 0 E.

## Écarts à combler (par priorité)

1. **Jouer `connectors-real` une fois, famille par famille, et consigner l'URL du run** (action propriétaire,
   `docs/revue/2026-12-22-actions-proprietaire.md`). Sans cela, aucune des 16 Q n'a de « preuve récente ».
   Ordre par valeur produit : `sql` (mssql, oracle : le plus de risque d'interopérabilité, pilotes optionnels
   `OPTIONAL_DRIVERS`), `mail-ftp` (`writer.email` est dans les « Essentiels »), `ogc` (`reader.wfs` aussi),
   `geo`, `nosql-mq`.
2. **Un test par opération, pas par couple** : `transform.webMapTiler`, `transform.isochrone`, `reader.wfs`
   (via le graphe de pipeline, pas l'appel direct) n'ont pas d'assertion propre.
3. **Blob : GCS et Azure Blob** annoncés par `reader.connector.blob` mais non rejoués. Soit un test
   (émulateurs `fake-gcs-server`/Azurite), soit restreindre la documentation à S3 compatible.
4. **Nettoyage des ressources créées** (critère de l'issue) : à vérifier famille par famille dans les
   fixtures de `conftest.py` ; non audité ici.
5. **Documentation** : le mécanisme « expérimental » est vide mais l'API expose encore `experimental` /
   `experimentalOpsEnabled` ; décision de politique dans l'ADR 0039.

## Non vérifié

Aucun test réel n'a été exécuté pour ce document ; l'état vert de `connectors-real` est inconnu.
La couverture « nettoyage des ressources » n'a pas été lue test par test.

## Suivi P21 (2026-12-23) : état des écarts, revérifié dans le code

1. **Fermé.** `connectors-real` a déjà tourné sur runner (le constat « jamais joué » ci-dessus était
   périmé) : vert sur les 5 familles les 2026-12-22 (run 51016728153) et 2026-12-23 (run 51275716955,
   déclenchement `pull_request`). Le cron hebdomadaire n'a encore produit aucun run planifié.
2. **Fermé.** Un test réel dédié par op : `test_route_against_valhalla` / `test_isochrone_against_valhalla`,
   `test_wms_returns_a_raster` / `test_wcs_returns_a_raster`, `test_image_fetch_publishes_a_raster_item` /
   `test_web_map_tiler_cuts_png_tiles`, `test_ftps_writer_uploads_and_replaces` (vérifié par FTPS direct) /
   `test_ftps_reader_reads_a_seeded_file` (fichier déposé par FTPS direct), et
   `test_wfs_reads_states_through_the_pipeline_graph` (`preview_pipeline`, reader → `transform.filter`).
   Gardé par `core/tests/test_pipeline_ops_qualification.py` : chaque op est liée à **son** test (un test
   ne peut qualifier deux op) et l'appel de son exécuteur doit figurer dans ce test ou un de ses helpers.
3. **Fermé dans le code** : `ReaderConnectorBlobParams` refuse tout chemin hors `s3://` (« Azure Blob et
   GCS retirés, DATA-08 »), et `docs/guides/deploiement.md` le dit. Restent les types de secret
   `azure_blob_credentials`/`gcs_credentials` (utilisés par d'autres surfaces que cette op).
4. **Acté.** Les ressources créées vivent dans les conteneurs jetables de `real-services.sh` (`down`, ou
   runner éphémère en CI) ; aucun service externe ni compte payant. Les tests ne dépendent plus de leur
   ordre (le refus non-SELECT SQL recrée sa table) et le test FTPS supprime ses fichiers.
5. Inchangé (ADR 0039 : mécanisme conservé).

Rejeu local du 2026-12-23 (même script que la CI, `scripts/ci/real-services.sh up|env|down`) : voir le
ledger de la tâche P21. Hors #279 : `reader.connector.rest`, `transform.httpCall`,
`reader.connector.postgres`, `reader.landsat8`/`reader.sentinel2` parlent aussi à des services tiers sans
figurer dans `tests/realservice/` ; les intégrer à la règle de l'ADR 0039 est à arbitrer.
