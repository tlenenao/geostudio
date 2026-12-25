# ADR 0032 — Périmètre OGC 1.0 : on n'annonce que ce qui est vérifié

- Statut : acceptée (2026-12-06, couloir v0.6-I)
- Contexte : GEO-01/24 (`docs/revue/analyse-v1.0/07-geo-standards-ia-sdk.md`). 20+ classes annoncées,
  aucune ETS exécutée ; deux classes CQL2 fausses.

## Décision

1. **Règle d'annonce.** Une classe figure dans `/conformance`, `/stac/conformance` ou
   `/records/conformance` si et seulement si `core/app/features/conformance.py` lui associe une
   preuve exécutée en CI : ETS TeamEngine officielle quand elle existe, sinon stac-api-validator,
   sinon un module pytest qui nomme l'URI. Une ETS en échec retire la classe, jamais l'inverse.
2. **Retirées en 0.6 :** `cql2/advanced-comparison-operators` (ACCENTI absent),
   `cql2/temporal-functions` (5 fonctions sur 14).
3. **ETS exécutées (job `ogc-conformance`) :** `ogcapi-features-1.0` (Part 1 + Part 2), `ogcapi-tiles-1.0`,
   `wms13` (informative : le WMS n'a pas de `/conformance`). Images et digests : script CI.
4. **Frontières gelées (non comblées en 1.0) :** WFS 2.0 = lecture seule, une `typeName`, pas de
   WFS-T (l'écriture est OGC API Features Part 4, ADR 0018 ; décision dédiée : ADR 0046) ; WMS = rendu « aperçu » sans étiquettes
   ni antialiasing (GEO-12) ; pas de FeatureServer, pas de WCS, pas de CSW ; un seul TMS
   (WebMercatorQuad) ; cql2-json non supporté.
5. **STAC :** chaque item vecteur porte un asset `data` (entité GeoJSON via OGC API Features) ; les
   COG hébergés forment la collection `geostudio-rasters`, asset `cog` = redirection 307 vers une URL
   S3 présignée courte, émise après `can()` et les limites géographiques (amende ADR 0024 : le client
   reçoit une URL présignée pour le **téléchargement** d'un COG, jamais pour les tuiles).
6. **Certification OGC payante :** non poursuivie (feuille de route § 4).
7. **Document OpenAPI 3.0 dérivé (décision du propriétaire, 2026-12-07).** Les ETS valident
   l'OpenAPI en 3.0 ; le document général `/openapi.json` (source des types TS) reste en 3.1. Le
   lien `service-desc` de la page d'accueil pointe `GET /v1/api`
   (`application/vnd.oai.openapi+json;version=3.0`) : sous-ensemble OGC de la 3.1 (Features
   Part 1/2/4, queryables, Tiles ; chemins relatifs à `/v1`, `servers` = `{hôte}/v1`), converti en
   3.0.3 par `core/app/features/oas30.py` (`anyOf [X, null]`/`type: [X, "null"]` → `nullable`,
   `examples` → `example`, `const` → `enum`, bornes exclusives numériques → booléennes ; `style:
   form`/`explode` explicites sur les paramètres de requête, `bbox` décrit en tableau de 4 à 6
   nombres), calculé une fois par process. **La conformité `conf/oas30` est servie par ce document
   dérivé**, validé par le méta-schéma officiel 3.0 en pytest et par l'ETS Features en CI.

## Conséquences

Un client qui s'appuyait sur les deux classes CQL2 retirées doit tester la fonctionnalité, pas
l'annonce (`CHANGELOG.md`, section non publiée).

## Résultats du premier passage (rejeu local, 2026-12-07)

| ETS | Image (digest) | Passés | Échecs | Exceptions (ETS) | Classes retirées |
|---|---|---|---|---|---|
| ogcapi-features-1.0 | `…a1c1345a` | 403 | 0 | 0 | aucune (premier passage 3/4 sous OpenAPI 3.1 ; voir ci-dessous) |
| ogcapi-tiles-1.0 | `…af8e8ab4` | 15 | 0 | 0 | aucune (premier passage : 7 passés, 6 échecs, corrigés dans le cœur) |
| wms13 (informatif) | `…0ac80eb3` | 127 | 12 | 0 | aucune |

Tiles : le premier passage a trouvé deux défauts réels du cœur, corrigés : lien
`…/rel/ogc/1.0/tilesets-vector` absent des collections (exigence 13) et variables de chemin de la
route de tuile nommées `tile_matrix`/`tile_row`/`tile_col` au lieu de `tileMatrix`/`tileRow`/
`tileCol` dans l'OpenAPI. WMS 1.3 : les nombres sont ceux du journal CTL (étapes terminées avec
résultat 1 = passé, 6 = échec ; 13 étapes avec résultat 5, non élucidées). Les 12 échecs
(`normative-schema`, `bbox-present`, préconditions GetMap, `invalid-layer`…) restent à analyser,
rendu « aperçu » : non bloquant. Le journal CTL n'est pas du TestNG : `teamengine_verdict.py` le
signale « format non TestNG, informatif » (avertissement CI attendu, jamais bloquant).

Features (rejeu du 2026-12-07, document 3.0 dérivé servi) : 1er passage 200 passés / 20 sautés /
23 échecs, 2e passage 402 / 10 / 1, 3e passage **403 passés, 10 sautés, 0 échec, 0 exception**
(deux collections ponctuelles servies). Défauts du cœur trouvés et corrigés, chacun reproduit par
un test pytest (`tests/test_ows_wfs.py`) : `null` 3.1 mal converti (`anyOf [string, {nullable}]`),
`style`/`explode` implicites, maximum de `limit` non publié (l'ETS pagine au maximum annoncé),
`bbox` décrit en chaîne, 422 au lieu de 400 sur paramètre de requête invalide (lecture des
entités), `Content-Crs` absent sans paramètre `crs`, entité sans liens `self`/`collection`,
`extent`/`crs` absents de `GET /collections` (différents de `GET /collections/{id}`). Les 10 SKIP
sont légitimes : `FeaturesBBox.validateFeaturesWithBoundingBoxResponse` sur 5 emprises fixes de
l'ETS qui ne contiennent aucune entité de la donnée de test. Tiles (même rejeu) : le document 3.0
fait désormais tourner `ApiDefinition`, qui exige des operationId « .getTile » (tableau 11) :
operationId OGC posés sur les routes de tuiles ; le SKIP restant porte sur la classe
`dataset-tilesets`, non annoncée.

`teamengine_verdict.py` : rouge sur tout FAIL non excepté, toute méthode de configuration sautée,
zéro PASS, ou plus de SKIP que de PASS (cas « 3 PASS + 40 SKIP » du premier passage).

## Réserves connues (clôture du couloir v0.6-I, 2026-12-08)

- Les chiffres ci-dessus viennent de rejeux **locaux** (images ETS lancées par `docker run`) ; le job
  `ogc-conformance` n'a **jamais été joué sur un runner** (REV-492). Un job rouge n'est jamais fusionné : le
  premier passage CI décide, par défaut, du retrait de classe ou d'une exception documentée.
- Action propriétaire : exiger le contexte `ogc-conformance` dans la protection de branche de `main`.
- Les 12 échecs WMS 1.3 (informatif) ne sont pas analysés.
- Le cache de tuiles (GEO-06) a sa porte P4 mesurée sur runner à 10^6 entités (`Tiles bench` ; premier vert
  2026-12-25, chiffres variables d'un runner à l'autre : `docs/revue/2026-09-04-backlog.md`, REV-492).
- `X-Tile-Cache: hit` laisse deviner à un appelant qu'un autre, **de mêmes droits**, a déjà demandé la tuile.
  Limite acceptée (REV-497) : aucun contenu ne fuit, et le banc et l'exploitation lisent cet en-tête.
- Aucune ETS publiée pour Records : preuve pytest ; WFS 2.0, cql2-json, STAC 1.1, TMS supplémentaires et PMTiles
  restent des frontières gelées.

## Amendement I01 (2026-12-23) : OGC API Processes Part 1

Quand `CORE_ETL_ENABLED` monte les pipelines, `/conformance` annonce Processes `core`,
`ogc-process-description` et `json` (surface `processes` du registre). Preuve : `pytest:tests/test_ogc_processes.py`
(l'ETS `ets-ogcapi-processes10` n'est pas jouée par `ogc-conformance.sh`). Exécution **asynchrone seule**
(`async-execute`) ; non annoncées : `job-list`, `dismiss`, `callback`, `oas30` (le document `/v1/api` reste celui
des Features). Les processus sont les pipelines lisibles par l'appelant, jamais anonymes : aucune exposition
nouvelle (mêmes gardes que `/pipelines/{id}/run`).

## Amendement I02 (2026-12-23) : OGC API Maps et Coverages, sous-ensemble raster non annoncé

Sous `CORE_RASTER_ENABLED`, chaque raster COG hébergé (ADR 0024) sert `GET /v1/raster/{id}/map` (Maps Part 1
`core` : `bbox` CRS84, `width`/`height`, PNG/JPEG, rendu en CRS84) et `GET /v1/raster/{id}/coverage` (Coverages :
valeurs brutes en GeoTIFF dans le CRS natif, `bbox` CRS84, `width`+`height`, lecture native plafonnée à 4096 px).
Rendu par le proxy TiTiler, mêmes gardes que les tuiles. **Aucune classe annoncée** : la ressource est
`/raster/{id}` et non `/collections/{id}` (les collections OGC restent les tables vecteur), aucune ETS n'est
jouée et Coverages Part 1 n'est pas une norme publiée. Preuve fonctionnelle : `tests/test_raster_ogc_maps_coverages.py`.
La frontière « pas de WCS » (§ 4) est inchangée.

## Amendement I03 (2026-12-23) : Records aligné sur STAC et DCAT-AP

`/records/collections` expose deux collections de records : `catalog` (items du catalogue, AUD-048) et
`datasets` (collections de données). Un record `datasets` est construit depuis les **mêmes champs** de la
collection que la Collection STAC et le Dataset DCAT-AP (licence au format STAC : SPDX sinon `proprietary` ;
dates d'emprise temporelle au format DCAT ; thème INSPIRE ; contact), derrière la **même porte de lecture**
(`list_visible_collections`, `get_readable_collection`, 404 non fuyant) et la même emprise ; il pointe vers
les trois autres représentations (`alternate` STAC et DCAT-AP, `describedby` ISO 19139, `items` Features).
Aucune classe nouvelle : les classes Records déjà annoncées couvrent les deux collections, preuve
`tests/test_records_datasets.py` en plus de `tests/test_records_routes.py`. Pas de CSW (§ 4 inchangé).
