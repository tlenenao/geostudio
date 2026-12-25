# ADR 0030 : stabilité et dépréciation du contrat public

- Statut : acceptée (v0.6, 1.0-rc)
- Source : constats CORE-16, GEO-02, GEO-03, GEO-04 ; porte V2 de la feuille de route 1.0
  (`docs/vision/2026-12-06-feuille-de-route-v1.0.md`)

## Contexte

La 0.2.0 a cassé une dizaine de points de `/v1` sans politique écrite ; le contrat publié omettait
~50 routes (export flags éteints) ; les documents déclaratifs n'avaient pas de version. La 1.0 promet
un contrat gelé : il faut dire ce qui est gelé, comment on le change, et l'outiller.

## Décision

### Ce qui est contractuel

| Surface | Contrat | Outil |
|---|---|---|
| REST `/v1` | `core/openapi.json`, exporté avec **toutes** les capacités allumées | `scripts/check_api_breaking.sh` (oasdiff), job CI `api-breaking` |
| Codes d'erreur | `components.schemas.ErrorCode` + `core/tests/fixtures/error_codes.txt` | oasdiff (`x-extensible-enum`, voir ci-dessous) + test du catalogue |
| Documents déclaratifs | `schemaVersion` (`app/configs/document_migrations.py`) ; JSON Schema par kind à livrer (tâche 5 du couloir v0.6-H) | `test_document_migrations.py` ; corpus 0.2 à livrer (tâche 5) |
| MCP `/mcp` | noms d'outils, schémas d'entrée, resources `schema://…` | `test_mcp_catalog_doc.py` |
| Webhooks sortants | corps JSON et en-têtes `X-GeoStudio-*` | `test_webhook_signing.py` |
| Variables d'environnement | noms et sémantique de `Settings` | `test_settings.py`, `test_deployability.py` |
| SDK d'extensions | contrat DOM v1 + protocole `postMessage` v1 (ADR 0031, à venir) | tests du contrat DOM, E2E de sandbox (à venir) |

### Surfaces expérimentales

Publiées mais hors gel : chaque opération porte `x-experimental: true` et `x-stability-level: alpha`
(oasdiff n'y signale alors pas de rupture). Le marquage est posé au montage du routeur
(`experimental()` dans `core/app/main.py`, `core/app/api_contract.py`), jamais par une liste de chemins.

**Critère** (prudent, réversible) : est expérimentale toute opération (a) montée seulement par un
interrupteur éteint par défaut (`export`, `appexport`, `ows`, `ows_wms`, `tileset3d`, `terrain3d`,
`raster`, copilote, `admin_tools`, plus `/v1/routing/` tant que `CORE_ROUTING_URL` est vide), ou
(b) explicitement en préversion : `/v1/extensions*` (SDK ouvert en préversion, D5) et
`/v1/referentiels*` (dépend d'un service IGN externe, REV-575, validé par Tanguy le 2026-12-25). `CORE_ETL_ENABLED`
est éteint dans `Settings` mais allumé par le compose et `.env.example` (D8) : les pipelines sont
dans le contrat. Quand un interrupteur passe allumé par défaut (ex. les 4 services OGC, ADR 0033), son
routeur perd `experimental()` : sa surface entre alors dans le gel.
`test_experimental_is_exactly_flag_gated_plus_declared_previews` compare le montage par défaut au
montage tous interrupteurs allumés : un nouveau routeur sous interrupteur non marqué fait échouer la CI.

À valider par Tanguy : la classification de `/v1/copilot/` et `/v1/extensions*` en préversion.

Précisions :

- L'annotation n'apparaît que dans l'export tous interrupteurs (`core/openapi.json`) : un déploiement
  qui n'allume pas l'interrupteur ne monte pas ces routes.
- Les op de pipeline `experimental` (`CORE_PIPELINE_EXPERIMENTAL_OPS_ENABLED`, ADR 0028) ne montent aucune
  route : elles sont hors contrat REST, gouvernées par le catalogue d'op (`GET /v1/pipelines/ops`).
- Sans route dédiée donc rien à marquer : MCP HTTP (`/mcp`, voir plus bas), SQL Lab (`/v1/analytics`,
  stable) et le sidecar desktop.

### Ce qu'est une rupture

Tout ce qu'oasdiff classe `ERR` sur une surface non expérimentale : retrait d'une route, d'un champ de
réponse ou d'une valeur d'enum ; champ de requête devenu obligatoire ; type resserré. Ajouter est libre.

### Le catalogue d'erreurs est une enum extensible (amendement du 2026-12-24)

`ErrorCode` est publié en `x-extensible-enum` (`app/api_contract.py`), sans `enum` fermé : oasdiff 1.42
signalait chaque nouveau code comme rupture (`response-property-enum-value-added`, une ligne par
opération et statut, soit 985 pour `brand_not_found`). Avec l'extension, ajouter un code est libre
(prouvé : valeur factice ajoutée, aucune rupture signalée). Retirer un code n'est plus vu par oasdiff
mais reste interdit : `tests/test_error_codes.py` compare au catalogue figé (`fixtures/error_codes.txt`).
`strip-openapi-extensions.mjs` rend l'enum à openapi-typescript : l'union TS du shell est inchangée.
Le passage `enum` → `x-extensible-enum` est lui-même vu comme rupture face à v0.6.0
(`response-property-became-not-enum`) : ses lignes, comme celle de `brand_not_found`, restent dans
`core/api-breaking-accepted.txt` jusqu'au tag suivant, qui vide le fichier.

### Changer le contrat

- **Avant 1.0** : une rupture est permise si elle a (1) sa ligne dans `core/api-breaking-accepted.txt`,
  (2) son entrée `Breaking` au CHANGELOG. Le fichier est vidé à chaque tag ; la base de comparaison est
  le dernier tag `v*` (à la 1.0 : `v1.0.0-rc`). Un tag, plutôt que `origin/main`, parce que `main` bouge
  à chaque promotion de `dev` : la porte compare à ce qui a été réellement publié aux clients. Les
  routes ajoutées depuis le tag (ex. celles que l'export tous flags a fait apparaître) sont des
  ajouts, jamais des ruptures.
- **Après 1.0** : aucune rupture hors version majeure. On déprécie : `deprecated: true` dans l'OpenAPI,
  `x-sunset` (date ISO, au moins 6 mois plus tard), en-têtes `Deprecation` (RFC 9745) et `Sunset`
  (RFC 8594) sur la réponse, `Link: rel="successor-version"` quand un successeur existe. Patron :
  `POST /v1/geocode/batch`.

### Documents déclaratifs

Chaque document de config (`BuilderConfig`, tous kinds) porte `schemaVersion` (absent = 1, forme 0.2 ;
courant = 2). Tout chemin qui valide un `BuilderConfig` — corps REST, outils MCP, relecture lenient du
repository, rollback (la révision N+1 est réécrite au format courant), gabarits, importeur,
jobs, export d'app — passe d'abord par `upgrade_document` (`app/configs/document_migrations.py`), appelé
par le validateur `before` du modèle. Une version plus récente que le cœur, ou non entière, est refusée
(422 à l'écriture, 409 en relecture, tous deux avec le code `unsupported_schema_version`; les balayages
ignorent le document en le journalisant) : jamais réinterprétée en silence. L'historique des révisions ne
renvoie que des métadonnées : rien à migrer. Le schéma publié accepte `schemaVersion` de 1 (forme 0.2,
migrée) à la version courante. Un migrateur est pur,
idempotent sur un document déjà migré, ne mute jamais son entrée. Le corpus figé
`core/tests/fixtures/documents_v0_2/` sur lequel chaque migrateur sera testé est à livrer (tâche 5). Un
migrateur qui change un chemin lu en SQL brut (`ConfigRevision.data[...]`) livre aussi une migration
Alembic de données (l'étape 1→2 ne retire que la clé `version`, lue nulle part).

### MCP

`/mcp` reste hors version d'URL (le protocole MCP négocie sa propre version). Le contrat est le catalogue
d'outils : ajout libre ; retrait ou paramètre devenu obligatoire = rupture, précédée d'une version mineure
où l'outil annonce sa dépréciation dans sa description.

### Webhooks et environnement

Webhooks : champs additifs seulement ; la signature v1 reste émise en parallèle de la v2 jusqu'à la
prochaine majeure. Environnement : une variable renommée reste lue sous son ancien nom pendant une version
mineure, avec un avertissement au démarrage.

## Conséquences

- Le contrat publié décrit tout ce qui peut être monté ; les clients générés couvrent toutes les surfaces.
- Toute PR qui casse `/v1` sans ligne assumée est rouge.
- Coût : régénérer l'OpenAPI reste obligatoire à chaque changement de route (piège n°1) ; la CI le vérifie.
