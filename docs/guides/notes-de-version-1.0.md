# Notes de version GeoStudio 1.0

GeoStudio 1.0 est une plateforme géospatiale open-source (Apache-2.0), auto-hébergée, où l'on passe d'un
fichier à un tableau de bord partagé et juste, et que des agents IA peuvent opérer sous vos droits.
Montée de version supportée depuis la 0.2.0 : [guide](montee-de-version.md).

## Ruptures depuis la 0.2

Chaque rupture du contrat (REST, MCP, documents, webhooks, variables d'environnement) publiée depuis la 0.2.0,
avec ce qu'il faut faire. Une ligne par rupture du CHANGELOG (vérifié par
`scripts/release/check_release_notes.py`).

## Frontières assumées

- **Une instance dédiée par organisation** (D1) : pas de multi-tenant mutualisé. Le cloisonnement entre
  organisations est celui de deux instances.
- **Sécurité auto-évaluée** (D10) : DAST, matrice ASVS niveau 2 et modèle de menace, sans test d'intrusion
  externe ([auto-évaluation](../securite/auto-evaluation-1.0.md)).
- **Aucun engagement de support** ni de rétroportage (D11, `SUPPORT.md`) : seule la dernière version reçoit les
  correctifs.
- **Mono-réplica supporté** : la haute disponibilité multi-réplicas reste hors contrat.
- **Lac analytique** : GeoParquet par réplication logique ; pas de lac transactionnel.
- **Connecteurs à pilote optionnel** (SQL Server, Oracle, MongoDB, RabbitMQ) : absents des images publiées ;
  les utiliser demande une image construite avec `--build-arg CORE_EXTRAS=connectors`.
- **Standards** : seules les classes listées par `/conformance` sont garanties (ADR « périmètre OGC 1.0 ») ;
  pas de FeatureServer ArcGIS, de WFS-T (ADR 0046) ni de WCS.
- **Hors 1.0** (feuille de route § 4) : notebooks, hors-ligne avancé (Background Sync), langues à écriture de
  droite à gauche, certification OGC payante, connecteurs SaaS supplémentaires.

## Ce qui reste en préversion

Hors du contrat de stabilité 1.0 (ADR 0030) : peut changer ou disparaître sans version majeure.

- **desktop-etl** (application de bureau Tauri) et son sidecar `create_sidecar_app`
  (`core/app/pipelines/sidecar/`) : gelés, sans publication ni support.
- Routes REST marquées `x-experimental` dans `core/openapi.json` :
  - `POST /v1/admin-tools/launch/{tool}`
  - `POST /v1/admin-tools/session/{tool}`
  - `GET /v1/admin-tools/verify`
  - `POST /v1/app-exports`
  - `GET /v1/app-exports/jobs/{job_id}`
  - `POST /v1/copilot/turn`
  - `POST /v1/copilot/turn/stream`
  - `POST /v1/export`
  - `GET /v1/export/jobs/{job_id}`
  - `POST /v1/export/jobs/{job_id}/cancel`
  - `GET/POST /v1/extensions`
  - `DELETE/PATCH /v1/extensions/{extension_id}`
  - `POST /v1/raster/uploads`
  - `POST /v1/raster/uploads/presign`
  - `GET /v1/raster/uploads/{job_id}`
  - `GET /v1/raster/{item_id}`
  - `GET /v1/raster/{item_id}/cog`
  - `GET /v1/raster/{item_id}/point`
  - `GET /v1/raster/{item_id}/tiles/{z}/{x}/{y}`
  - `POST /v1/raster/{item_id}/zonal-stats`
  - `POST /v1/routing/isochrone`
  - `POST /v1/routing/matrix`
  - `POST /v1/routing/route`
  - `POST /v1/routing/service-area`
  - `POST /v1/terrain3d/uploads`
  - `POST /v1/terrain3d/uploads/presign`
  - `GET /v1/terrain3d/uploads/{job_id}`
  - `GET /v1/terrain3d/{item_id}/tiles/{z}/{x}/{y}.png`
  - `POST /v1/tileset3d/uploads`
  - `GET /v1/tileset3d/uploads/{job_id}`
  - `POST /v1/tileset3d/uploads/{job_id}/complete`
  - `POST /v1/tileset3d/uploads/{job_id}/parts/{part_number}/presign`
  - `GET /v1/tileset3d/{item_id}/{path}`

## Sécurité auto-évaluée

La posture de sécurité de la 1.0 est décrite, avec ses écarts connus, dans
l'[auto-évaluation 1.0](../securite/auto-evaluation-1.0.md). Signaler une vulnérabilité : `SECURITY.md`.
