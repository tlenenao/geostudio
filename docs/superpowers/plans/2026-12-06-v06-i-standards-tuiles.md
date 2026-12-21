# v0.6-I « Standards et tuiles » — plan d'implémentation

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal :** rendre la conformité OGC/STAC **vérifiée par les outils officiels en CI** (et rien d'autre
annoncé), rendre STAC téléchargeable (assets vecteur + COG hébergés), et donner aux tuiles MVT un
cache serveur **sans fuite de visibilité**, des index d'attribut déclaratifs et une mesure rejouable.

**Architecture :** un registre unique `app/features/conformance.py` dicte ce que `/conformance`
(Features, Tiles), `/stac/conformance` et `/records/conformance` annoncent ; chaque classe y porte sa
preuve (`ets:…` TeamEngine, `stac:…` stac-api-validator, `pytest:…` quand aucune ETS n'existe). Un job
CI `ogc-conformance` démarre un vrai `core` (auth mock, OWS/WMS allumés, sans compose), lance les ETS
officielles en conteneurs épinglés par digest, stac-api-validator, SHACL DCAT-AP et XSD ISO 19139.
Le cache de tuiles est en mémoire de processus, borné en octets, et sa clé est le **hash de tout ce
qui détermine les octets visibles** : tenant, version des données (trigger statement-level),
rôle masqué, colonnes projetées, limites géographiques **lues sur le scope RLS lui-même**,
paramètres de tuile. La recherche de cache a lieu **après** l'autorisation (`get_collection_for_read`).

**Tech Stack :** FastAPI, SQLAlchemy 2, PostGIS 3 (triggers plpgsql, `CREATE INDEX CONCURRENTLY`),
procrastinate (file `maintenance`), TeamEngine 6.0.0-RC2 (images `ogccite/*`), stac-api-validator 0.6.8,
pyshacl + rdflib, xmlschema 4.3.2, React 19 + TanStack Query + MapLibre, Playwright, GitHub Actions.

## Global Constraints

- Couloir **STD**, worktree `.claude/worktrees/v1-std`, branche `v1/std` depuis `dev`, après fusion des couloirs v0.2.1 → v0.5. En parallèle : H « Contrats gelés » (OpenAPI complète, `oasdiff`, `schemaVersion`, sandbox SDK) et J « Op, banc agentique, docs ». **Ne pas toucher** : `core/scripts/export_openapi.py`, les migrateurs de documents, `shell/src/builder/wc/`, le catalogue d'op de pipeline, `docs/guides/` hors fichiers cités ici.
- Migrations : **0280-0289** seulement (utilisées : `0280`, `0281`). Upgrade **et** downgrade testés sur base peuplée (piège n°8). `down_revision` de `0280` = sortie de `cd core && uv run alembic heads` au démarrage du couloir (le contrôleur renumérote à la fusion, plan maître § 5).
- Base de test : `gs_v1_std` (conteneur `gs-v1-test`, port 5433). Base « vivante » pour lancer `uvicorn` localement : `gs_v1_std_live` (migrée par Alembic, jamais touchée par pytest).
- `SCRATCH` = le répertoire scratchpad de la session de l'implémenteur (jamais `/tmp`).
- Commande cœur : `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_std uv run pytest tests/<fichier>.py -q --basetemp=$SCRATCH/pt-std`
- Commande shell : `cd shell && npx vitest run src/<chemin>.test.ts(x)` ; E2E ciblé : `cd shell && npx playwright test e2e/<spec>.spec.ts --project=chromium`.
- **Aucune tâche ne demande `docker compose up`, un build d'image ou une suite complète.** Les ETS TeamEngine se lancent en CI ; localement seulement en option, par `docker run` d'une image publiée, heap réduite (`-Xmx1024m`), si `free -g` montre ≥ 4 Go disponibles.
- Configuration : toute variable nouvelle passe par `app.settings.Settings` / `get_settings()` (couloir CORE v0.3, garde « pas d'`os.environ` dans `core/app` ») + `.env.example` + `environment:` du service `core` dans `docker-compose.yml` + `deploy/helm/geostudio/values.yaml`.
- Erreurs : toute erreur nouvelle par `ApiError(status, ErrorCode.X, detail)` (`app.errors`, `app.error_codes`, couloir CORE). Ce plan n'utilise que des codes génériques déjà catalogués (`BAD_REQUEST`, `CONFLICT`, `UNPROCESSABLE_CONTENT`, `NOT_FOUND`) : `tests/fixtures/error_codes.txt` ne change pas. Les `raise` existants gardent la forme que le codemod CORE leur a donnée.
- Route ou modèle modifié → régénérer OpenAPI + types TS (incantation `CLAUDE.md` § Commandes). Diff vide légitime pour les routes derrière un flag éteint (raster).
- Surface nouvelle → `docs/revue/inventaire-fonctionnalites.jsonl`.
- Commits conventionnels en français, `git add` ciblé, terminés par `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- Ledgers : `.superpowers/sdd/v1-std-progress.md`, `v1-std-task-NN-report.md` (piège n°9).

**Fichiers partagés touchés (insertions localisées) :** `core/app/main.py` (montage d'un routeur + un override de dépendance), `docker-compose.yml` (1 ligne `CORE_TILE_CACHE_BYTES`), `.env.example` (1 bloc), `CHANGELOG.md`, `docs/revue/2026-09-04-backlog.md`, `docs/revue/inventaire-fonctionnalites.jsonl`, `shell/src/api/types.ts` (interface `ItemClient`, 3 méthodes + 2 types), `.github/workflows/ci.yml` (job `stac-conformance` remplacé par `ogc-conformance`), `shell/e2e/quarantine.json` (retrait d'une entrée).

**Dépendances vers d'autres couloirs :**
- CORE (v0.3-B) : `get_settings()` / `Settings`, `ApiError`, `ErrorCode` ; `core_tile_agg_max_zoom` déjà migré (CORE T5).
- DATA (v0.3-A) T5 : `core/tests/test_oracle_tiles_postgis.py` (oracle XYZ des tuiles) — doit rester vert avec le cache.
- ETL (v0.4-E) T4 : file procrastinate `maintenance` consommée par `worker` ; T16 : entrée t03-009 dans `shell/e2e/quarantine.json` + REV ouverte par le contrôleur pour t03-009.
- OPS (v0.4-C) T17 : `core/tests/test_ci_workflows.py` (`_load`, `_on`, `REPO`, `WF`).
- URG (v0.2.1) : Martin retiré (GEO-23) — rien à faire ici.
- SHELL (v0.5-G) : si un repli unique `unsupported` a remplacé les stubs de `DesktopItemClient`/`StaticItemClient`, ne pas ajouter de stub (tâche 14).

## Carte des fichiers

| Fichier | Rôle | Tâches |
|---|---|---|
| `core/app/features/conformance.py` (créé) | registre des classes annoncées + preuve | 1, 7, 8 |
| `core/app/features/routes.py` | `/conformance`, landing (`service-desc` 3.1) | 1 |
| `core/app/stac/serializers.py`, `core/app/stac/routes.py` | conformance, assets, recherche stricte, collection raster | 1, 2, 3, 5 |
| `core/app/records/serializers.py` | conformance depuis le registre | 1 |
| `docs/adr/0032-perimetre-ogc-1-0.md` (créé) | ADR « périmètre OGC 1.0 » | 1, 8 |
| `core/app/raster/routes.py`, `core/app/raster/stac.py` (créé) | téléchargement COG, items STAC raster | 4, 5 |
| `core/scripts/standards_validate.py` (créé), `core/tests/fixtures/ogc_schemas/schemas.opengis.net/{iso,gml/3.2.1,xlink}` (vendus) | SHACL + XSD réutilisables (pytest et CI) | 6, 7 |
| `scripts/ci/ogc-conformance.sh`, `scripts/ci/teamengine_verdict.py`, `scripts/ci/teamengine-exceptions.txt` (créés), `.github/workflows/ci.yml` | job CI de conformité | 7, 8 |
| `core/app/collections/models.py`, `core/app/collections/ddl.py`, `core/alembic/versions/0280_collection_tile_versions.py` | version de données par table (trigger) | 9 |
| `core/app/features/tile_cache.py` (créé), `core/app/features/tiles.py`, `core/app/settings.py` | cache de tuiles | 10, 11 |
| `core/alembic/versions/0281_collection_indexes.py`, `core/app/collections/indexes_routes.py` (créé), `core/app/collections/jobs.py` | index déclaratifs (spec 0181) | 12, 13 |
| `shell/src/shell/CollectionIndexesSection.tsx` (créé), `shell/src/shell/EditCollectionPanel.tsx`, `shell/src/api/domains/collectionsAdmin*.ts`, `shell/src/api/types.ts` | onglet « Index » | 14 |
| `core/scripts/measure_tiles.py` (créé), `.github/workflows/tiles-bench.yml` (créé), `docs/revue/mesures-tuiles-v06.md` (créé) | mesure rejouable + porte P4 | 15 |
| `shell/src/map/mapLayerBuild.ts`, `shell/e2e/journeys/t03/bigdata.spec.ts`, `shell/e2e/quarantine.json` | t03-009 | 16 |

---

### Task 1 : registre de conformité unique, `/conformance` réduite au vérifiable, `service-desc` 3.1, ADR

**Constats :** GEO-01 (partie « annoncé = vérifié »), GEO-24.

**Vérifié dans le code :** `core/app/features/routes.py:111-126` annonce `cql2/…/advanced-comparison-operators`
et `…/temporal-functions`. `core/app/features/cql2.py:4-5,48` : ni `ACCENTI` (exigé par
advanced-comparison-operators), ni que 5 fonctions temporelles sur 14 (`T_BEFORE/AFTER/EQUALS/DURING/INTERSECTS`) :
ces deux classes sont **fausses**, on les retire. `routes.py:146-148` type le `service-desc` en
`version=3.0` alors que le document est 3.1.0 (GEO-24). Les listes de conformance sont dupliquées dans
`features/routes.py`, `stac/serializers.py:11-19`, `records/serializers.py:9-16`.

**Files :**
- Create : `core/app/features/conformance.py`, `core/tests/test_conformance_registry.py`, `docs/adr/0032-perimetre-ogc-1-0.md`
- Modify : `core/app/features/routes.py:111-126` (liste supprimée), `:146-148` (type), `:167-181` (liste Tiles supprimée, route `/conformance`)
- Modify : `core/app/stac/serializers.py:11-23`, `core/app/records/serializers.py:7-16`
- Modify : `core/tests/test_ogc_discovery.py:30-43,139`
- Modify (ajout d'une ligne de docstring nommant les URI prouvées) : `core/tests/test_features_cql2.py`, `core/tests/test_features_routes_write.py`, `core/tests/test_ogc_discovery.py`, `core/tests/test_ows_wfs.py`, `core/tests/test_records_routes.py`

**Interfaces :**
- Produit : `app.features.conformance.ConformanceClass(uri: str, surface: Surface, evidence: str)` (dataclass gelée) ;
  `Surface = Literal["features", "tiles", "stac", "records"]` ; `REGISTRY: tuple[ConformanceClass, ...]` ;
  `announced(surface: Surface) -> list[str]` ; `REMOVED_CLASSES: frozenset[str]`.
- Consommé par : tâches 7-8 (vérification que chaque preuve `ets:`/`stac:` est exécutée par le script CI).

- [ ] **Step 1 : test rouge** — `core/tests/test_conformance_registry.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""GEO-01 / ADR 0032 : une classe de conformité n'est annoncée que si une preuve exécutée la couvre."""

from pathlib import Path

from app.features.conformance import REGISTRY, REMOVED_CLASSES, announced

CORE = Path(__file__).resolve().parents[1]


def test_every_class_names_a_known_kind_of_evidence():
    for c in REGISTRY:
        kind, _, target = c.evidence.partition(":")
        assert kind in {"ets", "stac", "pytest"} and target, c


def test_pytest_evidence_exists_and_names_the_class():
    """Sans ETS officielle, le module de test cité doit nommer l'URI : un renommage de test ou un
    module supprimé fait tomber l'annonce, jamais l'inverse."""
    for c in REGISTRY:
        kind, _, target = c.evidence.partition(":")
        if kind != "pytest":
            continue
        path = CORE / target
        assert path.is_file(), f"{c.uri} : preuve absente ({target})"
        assert c.uri in path.read_text(), f"{target} ne nomme pas {c.uri}"


def test_removed_classes_are_never_announced():
    every = {uri for s in ("features", "tiles", "stac", "records") for uri in announced(s)}
    assert not (every & REMOVED_CLASSES)


def test_no_class_is_announced_twice_on_the_same_surface():
    for s in ("features", "tiles", "stac", "records"):
        assert len(announced(s)) == len(set(announced(s))), s
```

Dans `core/tests/test_ogc_discovery.py`, remplacer la constante `CONFORMANCE_CLASSES` (l.30-43) par
l'import `from app.features.conformance import REMOVED_CLASSES, announced` et réécrire `test_conformance` :

```python
def test_conformance(env):
    _app, client, *_ = env
    served = client.get("/v1/conformance").json()["conformsTo"]
    assert served == announced("features")  # Tiles absent : CORE_OWS_ENABLED éteint ici
    assert not set(served) & REMOVED_CLASSES


def test_service_desc_is_typed_openapi_31(env):
    _app, client, *_ = env
    link = next(x for x in client.get("/v1/").json()["links"] if x["rel"] == "service-desc")
    assert link["type"] == "application/vnd.oai.openapi+json;version=3.1"
    assert client.get("/openapi.json").json()["openapi"].startswith("3.1")
```

Ajouter dans `core/tests/test_stac_routes.py` (fixture `env` existante) :

```python
def test_stac_conformance_comes_from_the_registry(env):
    from app.features.conformance import announced

    _app, client, *_ = env
    assert client.get("/v1/stac/conformance").json()["conformsTo"] == announced("stac")
    assert client.get("/v1/stac").json()["conformsTo"] == announced("stac")
```

- [ ] **Step 2 : constater l'échec**

Run : `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_std uv run pytest tests/test_conformance_registry.py tests/test_ogc_discovery.py tests/test_stac_routes.py -q --basetemp=$SCRATCH/pt-std`
Attendu : `ModuleNotFoundError: No module named 'app.features.conformance'`.

- [ ] **Step 3 : le registre** — `core/app/features/conformance.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""Registre UNIQUE des classes de conformité annoncées (GEO-01, ADR 0032).

Règle : une classe n'est annoncée que si une preuve exécutée en CI la couvre.
- `ets:<code>` : suite TeamEngine officielle lancée par scripts/ci/ogc-conformance.sh ;
- `stac:<classe>` : stac-api-validator, lancé par le même script ;
- `pytest:<chemin>` : AUCUNE ETS officielle n'existe pour la classe ; le module cité nomme l'URI
  (tests/test_conformance_registry.py le vérifie).
Retirer une preuve retire la classe. Couche `app.features` (la plus basse des surfaces OGC) :
STAC, Records et OWS lisent ce module, jamais l'inverse."""

from dataclasses import dataclass
from typing import Literal

Surface = Literal["features", "tiles", "stac", "records"]

_F1 = "http://www.opengis.net/spec/ogcapi-features-1/1.0/conf"
_F2 = "http://www.opengis.net/spec/ogcapi-features-2/1.0/conf"
_F3 = "http://www.opengis.net/spec/ogcapi-features-3/1.0/conf"
_F4 = "http://www.opengis.net/spec/ogcapi-features-4/1.0/conf"
_CQL2 = "http://www.opengis.net/spec/cql2/1.0/conf"
_T1 = "http://www.opengis.net/spec/ogcapi-tiles-1/1.0/conf"
_TMS = "http://www.opengis.net/spec/tms/2.0/conf"
_STAC = "https://api.stacspec.org/v1.0.0"
_REC = "http://www.opengis.net/spec/ogcapi-records-1/1.0/conf"

ETS_FEATURES = "ets:ogcapi-features-1.0"
ETS_TILES = "ets:ogcapi-tiles-1.0"


@dataclass(frozen=True)
class ConformanceClass:
    uri: str
    surface: Surface
    evidence: str


REGISTRY: tuple[ConformanceClass, ...] = (
    # Features Part 1 + Part 2 : ets-ogcapi-features10 1.9 (tests « Core » et « Coordinate
    # Reference Systems by Reference »). Pas de conf/oas30 : document OpenAPI 3.1 (REV-364 b).
    ConformanceClass(f"{_F1}/core", "features", ETS_FEATURES),
    ConformanceClass(f"{_F1}/geojson", "features", ETS_FEATURES),
    ConformanceClass(f"{_F2}/crs", "features", ETS_FEATURES),
    # Part 4 et Part 3/CQL2 : aucune ETS officielle publiée (ADR 0032).
    ConformanceClass(f"{_F4}/create-replace-delete", "features", "pytest:tests/test_features_routes_write.py"),
    ConformanceClass(f"{_F3}/filter", "features", "pytest:tests/test_features_cql2.py"),
    ConformanceClass(f"{_F3}/features-filter", "features", "pytest:tests/test_features_cql2.py"),
    ConformanceClass(f"{_F3}/queryables", "features", "pytest:tests/test_ogc_discovery.py"),
    ConformanceClass(f"{_CQL2}/cql2-text", "features", "pytest:tests/test_features_cql2.py"),
    ConformanceClass(f"{_CQL2}/basic-cql2", "features", "pytest:tests/test_features_cql2.py"),
    ConformanceClass(f"{_CQL2}/basic-spatial-functions", "features", "pytest:tests/test_features_cql2.py"),
    # Tiles : annoncées seulement quand les routes sont montées (CORE_OWS_ENABLED, AUD-042).
    ConformanceClass(f"{_T1}/core", "tiles", ETS_TILES),
    ConformanceClass(f"{_T1}/tileset", "tiles", ETS_TILES),
    ConformanceClass(f"{_T1}/tilesets-list", "tiles", ETS_TILES),
    ConformanceClass(f"{_T1}/geodata-tilesets", "tiles", ETS_TILES),
    ConformanceClass(f"{_T1}/mvt", "tiles", ETS_TILES),
    ConformanceClass(f"{_TMS}/tilematrixset", "tiles", "pytest:tests/test_ows_wfs.py"),
    ConformanceClass(f"{_TMS}/json-tilematrixset", "tiles", "pytest:tests/test_ows_wfs.py"),
    # STAC API 1.0.0 : stac-api-validator (bloquant sur les 4 classes depuis la tâche 2).
    ConformanceClass(f"{_STAC}/core", "stac", "stac:core"),
    ConformanceClass(f"{_STAC}/collections", "stac", "stac:collections"),
    ConformanceClass(f"{_STAC}/ogcapi-features", "stac", "stac:features"),
    ConformanceClass(f"{_STAC}/item-search", "stac", "stac:item-search"),
    ConformanceClass(f"{_F1}/core", "stac", "stac:features"),
    ConformanceClass(f"{_F1}/geojson", "stac", "stac:features"),
    # Records Part 1 : aucune ETS publiée (ogccite/ets-ogcapi-records10 absent de Docker Hub).
    ConformanceClass(f"{_REC}/record-core", "records", "pytest:tests/test_records_routes.py"),
    ConformanceClass(f"{_REC}/record-collection", "records", "pytest:tests/test_records_routes.py"),
    ConformanceClass(f"{_REC}/records-api", "records", "pytest:tests/test_records_routes.py"),
    ConformanceClass(f"{_REC}/json", "records", "pytest:tests/test_records_routes.py"),
    ConformanceClass(f"{_F1}/core", "records", "pytest:tests/test_records_routes.py"),
    ConformanceClass(f"{_F1}/geojson", "records", "pytest:tests/test_records_routes.py"),
)

# Annoncées en v0.2 puis retirées (ADR 0032) : implémentation partielle (ACCENTI absent ;
# 5 fonctions temporelles sur 14). Ne jamais les réintroduire sans ETS ni implémentation complète.
REMOVED_CLASSES = frozenset(
    {f"{_CQL2}/advanced-comparison-operators", f"{_CQL2}/temporal-functions"}
)


def announced(surface: Surface) -> list[str]:
    return [c.uri for c in REGISTRY if c.surface == surface]
```

- [ ] **Step 4 : brancher les trois surfaces**

`core/app/features/routes.py` : supprimer `CONFORMANCE_CLASSES` (l.111-126) et `TILES_CONFORMANCE_CLASSES`
(l.167-175), importer `from app.features.conformance import announced`, puis :

```python
            {
                "rel": "service-desc",
                # GEO-24 : le document servi est en OpenAPI 3.1.0.
                "type": "application/vnd.oai.openapi+json;version=3.1",
                "href": f"{base}/openapi.json",
            },
```

```python
@router.get("/conformance")
def conformance(request: Request):
    tiles = getattr(request.app.state, "ogc_tiles_enabled", False)
    return {"conformsTo": announced("features") + (announced("tiles") if tiles else [])}
```

`grep -rn "CONFORMANCE_CLASSES\|TILES_CONFORMANCE_CLASSES" core/app core/tests` : remplacer chaque
consommateur restant par `announced(...)`.

`core/app/stac/serializers.py` : remplacer le bloc `CONFORMANCE_CLASSES = [...]` par

```python
from app.features.conformance import announced


def conformance() -> dict:
    return {"conformsTo": announced("stac")}
```

et, dans `catalog()`, `"conformsTo": announced("stac"),`.

`core/app/records/serializers.py` : `CONFORMANCE = announced("records")` (import identique), garder
`SPEC` et `RECORD_CORE` (consommés ailleurs dans le module).

Ajouter en tête de docstring de chaque module de preuve `pytest:` la ligne nommant les URI qu'il prouve
(exemple pour `tests/test_features_cql2.py`) :

```python
"""… (docstring existante)

Preuve de conformité (ADR 0032) : http://www.opengis.net/spec/ogcapi-features-3/1.0/conf/filter,
http://www.opengis.net/spec/ogcapi-features-3/1.0/conf/features-filter,
http://www.opengis.net/spec/cql2/1.0/conf/cql2-text, http://www.opengis.net/spec/cql2/1.0/conf/basic-cql2,
http://www.opengis.net/spec/cql2/1.0/conf/basic-spatial-functions"""
```

Idem : `test_features_routes_write.py` (create-replace-delete), `test_ogc_discovery.py` (queryables),
`test_ows_wfs.py` (les deux URI TMS), `test_records_routes.py` (les 6 URI Records).

- [ ] **Step 5 : ADR** — `docs/adr/0032-perimetre-ogc-1-0.md` (numéro provisoire : H peut prendre 0030 ;
le contrôleur renumérote à la fusion si collision) :

```markdown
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
   WFS-T (l'écriture est OGC API Features Part 4, ADR 0018) ; WMS = rendu « aperçu » sans étiquettes
   ni antialiasing (GEO-12) ; pas de FeatureServer, pas de WCS, pas de CSW ; un seul TMS
   (WebMercatorQuad) ; cql2-json non supporté.
5. **STAC :** chaque item vecteur porte un asset `data` (entité GeoJSON via OGC API Features) ; les
   COG hébergés forment la collection `geostudio-rasters`, asset `cog` = redirection 307 vers une URL
   S3 présignée courte, émise après `can()` et les limites géographiques (amende ADR 0024 : le client
   reçoit une URL présignée pour le **téléchargement** d'un COG, jamais pour les tuiles).
6. **Certification OGC payante :** non poursuivie (feuille de route § 4).

## Conséquences

Un client qui s'appuyait sur les deux classes CQL2 retirées doit tester la fonctionnalité, pas
l'annonce (`CHANGELOG.md`, section non publiée).
```

- [ ] **Step 6 : vert**

Run : même commande qu'au Step 2, plus `tests/test_records_routes.py tests/test_features_cql2.py`.
Attendu : PASS.

- [ ] **Step 7 : régénérer OpenAPI + types TS** (incantation `CLAUDE.md`). Attendu : diff vide (aucune signature de route modifiée) ; s'il ne l'est pas, le committer.

- [ ] **Step 8 : commit**

```bash
git add core/app/features/conformance.py core/app/features/routes.py core/app/stac/serializers.py \
  core/app/records/serializers.py core/tests/test_conformance_registry.py core/tests/test_ogc_discovery.py \
  core/tests/test_stac_routes.py core/tests/test_features_cql2.py core/tests/test_features_routes_write.py \
  core/tests/test_ows_wfs.py core/tests/test_records_routes.py docs/adr/0032-perimetre-ogc-1-0.md
git commit -m "feat(core): registre unique des classes de conformité, CQL2 avancé et temporel retirés (GEO-01, GEO-24)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 2 : STAC item-search strict, stac-api-validator bloquant sur les 4 classes

**Constats :** GEO-01 (STAC), dette REV-098 (`ci.yml:198-209` : item-search non bloquant).

**Vérifié dans le code :** `stac/routes.py` : `_parse_dt` accepte tout ce que `datetime.fromisoformat`
accepte (dates nues, sans fuseau) ; `"../.."` passe ; `start > end` passe ; `limit` porte `Query(ge=1)` /
`Field(ge=1)` → **422** au lieu de 400 (le test `test_search_post_rejects_zero_limit` le fige) ; bbox à 6
valeurs refusée. Déjà corrigés (piège n°12) : bbox+intersects exclusifs (`_check_search`), bornes lat/lon
et `miny > maxy` (`app/bbox.py`).

**Files :**
- Modify : `core/app/stac/routes.py` (`_parse_bbox`, `list_items`, `SearchBody`, `_parse_dt`, `_parse_datetime_param`, `search_get`, `search_post`)
- Modify : `core/tests/test_stac_search.py:159-163`
- Create : `core/tests/test_stac_search_strict.py`
- Modify : `.github/workflows/ci.yml:271-276` (retrait de `continue-on-error`, commentaire l.198-209)

**Interfaces :**
- Produit : `_parse_limit(raw: str | int | None) -> int` ; `_bbox_2d(parts: list[str]) -> str` ;
  réponses 400 RFC 7807 (`ErrorCode.BAD_REQUEST`) pour tout paramètre de recherche invalide.

- [ ] **Step 1 : tests rouges** — `core/tests/test_stac_search_strict.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""GEO-01 : item-search conforme aux attentes de stac-api-validator (400, jamais 422/500)."""

import pytest

from tests.test_stac_search import env  # noqa: F401  (fixture)

BAD_DATETIMES = [
    "2020-01-01",  # date nue : pas un instant RFC 3339
    "2020-01-01T00:00:00",  # sans fuseau
    "2020-13-01T00:00:00Z",
    "../..",
    "2021-01-01T00:00:00Z/2020-01-01T00:00:00Z",  # début > fin
    "/",
]
GOOD_DATETIMES = [
    "2020-01-01T00:00:00Z",
    "2020-01-01t00:00:00z",
    "2020-01-01T00:00:00.123+02:00",
    "2020-01-01T00:00:00Z/..",
    "../2020-01-01T00:00:00Z",
    "2020-01-01T00:00:00Z/2020-12-31T23:59:59Z",
]


@pytest.mark.parametrize("value", BAD_DATETIMES)
def test_bad_datetime_is_400_get_and_post(env, value):  # noqa: F811
    _app, client = env
    assert client.get("/v1/stac/search", params={"datetime": value}).status_code == 400
    assert client.post("/v1/stac/search", json={"datetime": value}).status_code == 400


@pytest.mark.parametrize("value", GOOD_DATETIMES)
def test_good_datetime_is_200(env, value):  # noqa: F811
    _app, client = env
    assert client.get("/v1/stac/search", params={"datetime": value}).status_code == 200


@pytest.mark.parametrize("limit", ["0", "-1", "abc", "1.5"])
def test_bad_limit_is_400_not_422(env, limit):  # noqa: F811
    _app, client = env
    assert client.get("/v1/stac/search", params={"limit": limit}).status_code == 400
    assert client.get("/v1/stac/collections/roads/items", params={"limit": limit}).status_code == 400


def test_post_zero_or_negative_limit_is_400(env):  # noqa: F811
    _app, client = env
    assert client.post("/v1/stac/search", json={"limit": 0}).status_code == 400
    assert client.post("/v1/stac/search", json={"limit": -5}).status_code == 400


def test_limit_above_max_is_clamped_not_refused(env):  # noqa: F811
    _app, client = env
    assert client.get("/v1/stac/search", params={"limit": "100000"}).status_code == 200


def test_bbox_with_six_values_is_accepted_as_2d(env):  # noqa: F811
    _app, client = env
    assert client.get("/v1/stac/search", params={"bbox": "0,40,-10,2,46,10"}).status_code == 200
    assert client.post("/v1/stac/search", json={"bbox": [0, 40, -10, 2, 46, 10]}).status_code == 200


@pytest.mark.parametrize("bbox", [[0, 46, 2, 40], [0, -91, 2, 40], [0, 40, 2], [0, 40, 2, 46, 1]])
def test_bad_post_bbox_is_400(env, bbox):  # noqa: F811
    _app, client = env
    assert client.post("/v1/stac/search", json={"bbox": bbox}).status_code == 400
```

Dans `core/tests/test_stac_search.py`, `test_search_post_rejects_zero_limit` : `== 422` → `== 400`.

- [ ] **Step 2 : constater l'échec**

Run : `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_std uv run pytest tests/test_stac_search_strict.py tests/test_stac_search.py -q --basetemp=$SCRATCH/pt-std`
Attendu : FAIL (dates nues acceptées, 422 sur `limit`, bbox 6 valeurs refusée, `[0, 46, 2, 40]` en POST accepté).

- [ ] **Step 3 : implémentation** dans `core/app/stac/routes.py` (imports : `import re`,
`from app.error_codes import ErrorCode`, `from app.errors import ApiError`) :

```python
# RFC 3339 §5.6 (date-time) : fuseau obligatoire, `T`/`Z` insensibles à la casse.
_RFC3339 = re.compile(
    r"^\d{4}-\d{2}-\d{2}[Tt]\d{2}:\d{2}:\d{2}(\.\d+)?([Zz]|[+-]\d{2}:\d{2})$"
)
_DT_ERROR = "datetime must be an RFC 3339 instant or interval"


def _bad(detail: str) -> ApiError:
    return ApiError(400, ErrorCode.BAD_REQUEST, detail)


def _parse_limit(raw: str | int | None) -> int:
    """STAC API : limit invalide = 400 (jamais le 422 de Pydantic) ; au-delà du plafond, borné."""
    if raw is None:
        return DEFAULT_LIMIT
    try:
        value = int(raw) if isinstance(raw, int) else int(str(raw), 10)
    except ValueError:
        raise _bad("limit must be a positive integer") from None
    if value < 1:
        raise _bad("limit must be a positive integer")
    return min(value, MAX_LIMIT)


def _bbox_2d(parts: list[str]) -> str:
    """bbox 3D (6 valeurs) ramenée à son emprise 2D : minx,miny,maxx,maxy."""
    return ",".join(parts if len(parts) != 6 else [parts[0], parts[1], parts[3], parts[4]])


def _parse_bbox(raw: str | None):
    if raw is None:
        return None
    try:
        return parse_bbox_floats(_bbox_2d(raw.split(",")))
    except ValueError:
        raise _bad("bbox must be minx,miny,maxx,maxy") from None


def _parse_dt(value: str):
    if not _RFC3339.match(value):
        raise _bad(_DT_ERROR)
    try:
        return datetime.fromisoformat(value.upper().replace("Z", "+00:00"))
    except ValueError:
        raise _bad(_DT_ERROR) from None


def _parse_datetime_param(datetime_param: str | None):
    """-> (start, end) ; None = borne ouverte. 400 si invalide, si les deux bornes sont ouvertes,
    ou si début > fin."""
    if not datetime_param:
        return None
    if "/" not in datetime_param:
        instant = _parse_dt(datetime_param)
        return instant, instant
    start_s, end_s = datetime_param.split("/", 1)
    start = None if start_s in ("", "..") else _parse_dt(start_s)
    end = None if end_s in ("", "..") else _parse_dt(end_s)
    if start is None and end is None:
        raise _bad(_DT_ERROR)
    if start is not None and end is not None and start > end:
        raise _bad(_DT_ERROR)
    return start, end
```

`list_items` et `search_get` : `limit: str | None = None` (plus de `Query(ge=1)`), puis
`limit = _parse_limit(limit)` en tête. `SearchBody.limit: int | None = None` (plus de `Field(ge=1)`),
et dans `search_post` :

```python
    if body.bbox is not None:
        if len(body.bbox) not in (4, 6):
            raise _bad("bbox must be minx,miny,maxx,maxy")
        bbox = _parse_bbox(",".join(str(v) for v in body.bbox))
    else:
        bbox = None
```

puis `bbox=bbox, limit=_parse_limit(body.limit)` dans l'appel `_run_search` (qui ne refait plus
`min(limit, MAX_LIMIT)`, déjà fait). Garder `_check_search(body.bbox, …)` inchangé.

- [ ] **Step 4 : vert** — commande du Step 2, plus `tests/test_stac_routes.py`. Attendu : PASS.

- [ ] **Step 5 : vérification réelle (sans compose)**

```bash
docker exec gs-v1-test psql -U gis -d gis_test -c "CREATE DATABASE gs_v1_std_live" 2>/dev/null || true
docker exec gs-v1-test psql -U gis -d gs_v1_std_live -c "CREATE EXTENSION IF NOT EXISTS postgis; CREATE EXTENSION IF NOT EXISTS vector; CREATE EXTENSION IF NOT EXISTS pg_trgm"
cd core && export DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_std_live \
  CORE_AUTH_MODE=mock CORE_ENV=development \
  CORE_SECRETS_MASTER_KEY="AAECAwQFBgcICQoLDA0ODxAREhMUFRYXGBkaGxwdHh8="
uv run alembic upgrade head
docker exec gs-v1-test psql -U gis -d gs_v1_std_live -c "DROP TABLE IF EXISTS stac_ci_demo; CREATE TABLE stac_ci_demo (id serial PRIMARY KEY, name text, geom geometry(Point, 4326)); INSERT INTO stac_ci_demo (name, geom) SELECT 'p'||g, ST_SetSRID(ST_MakePoint(1+g*0.04, 44+g*0.04), 4326) FROM generate_series(1,50) g"
uv run uvicorn app.main:app --port 8200 > $SCRATCH/core-std.log 2>&1 &
for _ in $(seq 1 30); do curl -sf localhost:8200/health >/dev/null && break; sleep 1; done
curl -sf -X POST localhost:8200/v1/collections -H "Authorization: Bearer x" -H "Content-Type: application/json" -d '{"tableName":"stac_ci_demo","isPublic":true}'
uvx --from "stac-api-validator==0.6.8" stac-api-validator --root-url http://localhost:8200/v1/stac \
  --conformance core --conformance collections --conformance features --conformance item-search \
  --collection stac_ci_demo
kill %1
```

Attendu : 0 erreur. Toute erreur restante est corrigée dans cette tâche (même fichier) avec un cas de
test ajouté à `test_stac_search_strict.py` ; consigner la liste initiale dans le rapport de tâche.

- [ ] **Step 6 : CI bloquante** — `.github/workflows/ci.yml`, étape `stac-api-validator — item-search` :
supprimer `continue-on-error: true`, renommer l'étape `stac-api-validator — item-search (bloquant)`,
remplacer le paragraphe « item-search : NON bloquant… » (l.198-209) par
`#   - item-search : bloquant depuis v0.6-I (recherche stricte, tests/test_stac_search_strict.py).`
Pinner l'outil : `uvx --from "stac-api-validator==0.6.8"` dans les deux étapes.
Run : `docker run --rm -v "$PWD:/repo" -w /repo rhysd/actionlint:latest .github/workflows/ci.yml` → aucune sortie.

- [ ] **Step 7 : régénérer OpenAPI + types TS** (signature de `limit` modifiée) et committer le diff.

- [ ] **Step 8 : commit**

```bash
git add core/app/stac/routes.py core/tests/test_stac_search_strict.py core/tests/test_stac_search.py \
  .github/workflows/ci.yml core/openapi.json shell/src/api/generated/core-schema.d.ts
git commit -m "fix(stac): recherche stricte RFC 3339, limit et bbox en 400, item-search bloquant en CI (GEO-01)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 3 : items STAC vecteur téléchargeables (asset `data`)

**Constats :** GEO-10 (partie vecteur). `stac/serializers.py:146` : `"assets": {}`.

**Files :**
- Modify : `core/app/stac/serializers.py` (`item()`)
- Modify : `core/tests/test_stac_serializers.py`, `core/tests/test_stac_routes.py`

**Interfaces :**
- Produit : tout item STAC vecteur porte `assets.data = {href: "{base}/collections/{cid}/items/{fid}", type: "application/geo+json", roles: ["data"], title}` (`base` = racine `…/v1`). Le masquage GAP-22 et la RLS s'appliquent au téléchargement (même route OGC).

- [ ] **Step 1 : tests rouges** — dans `core/tests/test_stac_serializers.py` :

```python
def test_vector_item_has_a_downloadable_geojson_asset():
    from stac_pydantic import Item

    doc = serializers.item(
        base="http://t/v1",
        collection_id="roads",
        feature={"type": "Feature", "id": 7, "geometry": {"type": "Point", "coordinates": [1, 2]}, "properties": {}},
        datetime_value="2020-01-01T00:00:00Z",
    )
    asset = doc["assets"]["data"]
    assert asset["href"] == "http://t/v1/collections/roads/items/7"
    assert asset["type"] == "application/geo+json" and asset["roles"] == ["data"]
    Item(**doc)  # STAC 1.0 valide
```

dans `core/tests/test_stac_routes.py` (fixture `env_repo`) :

```python
def test_item_asset_href_is_served_by_ogc_features(env_repo):
    app, client, admin, _repo = env_repo
    _register(app, client, admin)
    item = client.get("/v1/stac/collections/incidents/items/1").json()
    href = item["assets"]["data"]["href"]
    r = client.get(href.replace("http://testserver", ""))
    assert r.status_code == 200 and r.json()["id"] in (1, "1")
```

- [ ] **Step 2 : constater l'échec** — `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_std uv run pytest tests/test_stac_serializers.py tests/test_stac_routes.py -q --basetemp=$SCRATCH/pt-std` → FAIL `KeyError: 'data'`.

- [ ] **Step 3 : implémentation** — dans `item()`, remplacer `"assets": {},` par :

```python
        # GEO-10 : un client STAC (QGIS, pystac) doit pouvoir télécharger quelque chose. L'entité
        # est servie par OGC API Features : même RLS, même masquage GAP-22, mêmes limites.
        "assets": {
            "data": {
                "href": f"{base}/collections/{collection_id}/items/{fid}",
                "type": "application/geo+json",
                "roles": ["data"],
                "title": "Entité (GeoJSON, OGC API Features)",
            }
        },
```

- [ ] **Step 4 : vert** — commande du Step 2. Attendu : PASS.

- [ ] **Step 5 : commit**

```bash
git add core/app/stac/serializers.py core/tests/test_stac_serializers.py core/tests/test_stac_routes.py
git commit -m "feat(stac): asset GeoJSON téléchargeable sur chaque item vecteur (GEO-10)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 4 : téléchargement d'un COG hébergé et catalogue STAC raster (côté `app.raster`)

**Constats :** GEO-10 (partie raster). `grep -n "raster\|cog" core/app/stac` = 0.

**Contrainte de couches :** `app.raster` est **au-dessus** de `app.stac` (`pyproject.toml`, contrat
`layered architecture`) : le catalogue raster vit dans `app.raster.stac` et sera **injecté** dans les
routes STAC par override de dépendance (tâche 5), jamais importé par `app.stac`.

**Files :**
- Create : `core/app/raster/stac.py`, `core/tests/test_raster_stac.py`
- Modify : `core/app/raster/routes.py` (route `GET /raster/{item_id}/cog`, docstring de module)
- Modify : `core/app/stac/serializers.py` (constante `RASTER_COLLECTION_ID`)
- Modify : `docs/revue/inventaire-fonctionnalites.jsonl` (entrée `cartographie-rasters-heberges-cog-tuiles-et-statistiques-par-zone` : ajout de `GET /v1/raster/{item_id}/cog` à `surfaces.rest`)

**Interfaces :**
- Produit : `GET /v1/raster/{item_id}/cog` → 307 `Location: <URL S3 présignée 900 s>` ; 404 illisible/non raster ; 403 sous limite géographique.
- Produit : `app.stac.serializers.RASTER_COLLECTION_ID = "geostudio-rasters"`.
- Produit : `app.raster.stac.raster_item(*, base: str, item_id: str, title: str, created_at: datetime, asset: RasterAsset) -> dict` ;
  `class RasterStacCatalog` avec
  `collection(self, *, base: str) -> dict`,
  `items(self, session, user, guest, limits, *, base: str, bbox: tuple[float, float, float, float] | None, ids: list[str] | None, limit: int, offset: int) -> tuple[list[dict], int]`,
  `item(self, session, user, guest, limits, *, base: str, item_id: str) -> dict | None`.

- [ ] **Step 1 : tests rouges** — `core/tests/test_raster_stac.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""GEO-10 : COG hébergés téléchargeables et décrits en STAC, sous can() et limites géographiques."""

from datetime import UTC, datetime

from stac_pydantic import Item

from app.configs.geo_limits_dep import get_request_geo_limits
from app.raster.models import RasterAsset
from app.raster.stac import COG_MEDIA_TYPE, RasterStacCatalog, raster_item
from tests.test_raster_routes import _box, env  # noqa: F401  (fixture)


def _asset(item_id="r1"):
    return RasterAsset(
        item_id=item_id, tenant_id="t", source_key="t/j/cog.tif", srid=2154,
        bounds=[2.0, 48.36, 2.64, 49.0], width=64, height=64, dtype="float32", nodata=-9999.0,
        bands=[{"index": 1, "min": 1.0, "max": 9.0, "mean": 5.0, "std": 2.0}], size_bytes=10,
    )


def test_raster_item_is_valid_stac_with_a_cog_asset():
    doc = raster_item(base="http://t/v1", item_id="r1", title="Ortho",
                      created_at=datetime(2026, 1, 2, tzinfo=UTC), asset=_asset())
    Item(**doc)
    cog = doc["assets"]["cog"]
    assert cog["href"] == "http://t/v1/raster/r1/cog" and cog["type"] == COG_MEDIA_TYPE
    assert cog["roles"] == ["data"]
    assert doc["properties"]["proj:epsg"] == 2154
    assert cog["raster:bands"][0]["nodata"] == -9999.0
    assert doc["bbox"] == [2.0, 48.36, 2.64, 49.0]
    assert doc["collection"] == "geostudio-rasters"


def test_cog_download_redirects_to_a_presigned_url(env):  # noqa: F811
    r = env.client.get(f"/v1/raster/{env.ids.raster}/cog", follow_redirects=False)
    assert r.status_code == 307
    assert r.headers["location"].endswith("/cog.tif")
    assert r.headers["cache-control"] == "private, no-store"


def test_cog_download_is_404_for_unreadable_or_non_raster(env):  # noqa: F811
    env.who["user"] = env.users["bob"]
    assert env.client.get(f"/v1/raster/{env.ids.raster}/cog", follow_redirects=False).status_code == 404
    env.who["user"] = env.users["alice"]
    assert env.client.get(f"/v1/raster/{env.ids.other}/cog", follow_redirects=False).status_code == 404


def test_cog_download_refused_under_geo_limit(env):  # noqa: F811
    env.app.dependency_overrides[get_request_geo_limits] = lambda: {"x": [_box(0, 0, 1, 1)]}
    r = env.client.get(f"/v1/raster/{env.ids.raster}/cog", follow_redirects=False)
    assert r.status_code == 403  # raster sans collection de référence + appelant limité : fail-closed


def test_catalog_lists_only_readable_rasters(env):  # noqa: F811
    cat = RasterStacCatalog()
    with env.Session() as s:
        items, total = cat.items(s, env.users["alice"], None, {}, base="http://t/v1",
                                 bbox=None, ids=None, limit=10, offset=0)
        assert total == 1 and items[0]["id"] == env.ids.raster
        assert cat.items(s, env.users["bob"], None, {}, base="http://t/v1",
                         bbox=None, ids=None, limit=10, offset=0) == ([], 0)
        assert cat.items(s, env.users["alice"], None, {}, base="http://t/v1",
                         bbox=(10.0, 10.0, 11.0, 11.0), ids=None, limit=10, offset=0) == ([], 0)
        assert cat.item(s, env.users["bob"], None, {}, base="http://t/v1", item_id=env.ids.raster) is None
        assert cat.items(s, env.users["alice"], None, {"x": [_box(0, 0, 1, 1)]}, base="http://t/v1",
                         bbox=None, ids=None, limit=10, offset=0) == ([], 0)
```

- [ ] **Step 2 : constater l'échec** — `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_std uv run pytest tests/test_raster_stac.py -q --basetemp=$SCRATCH/pt-std` → `ModuleNotFoundError: app.raster.stac`.

- [ ] **Step 3 : constante** — `core/app/stac/serializers.py`, après `STAC_VERSION` :

```python
# Collection STAC des COG hébergés (GEO-10), servie par app.raster.stac quand CORE_RASTER_ENABLED.
RASTER_COLLECTION_ID = "geostudio-rasters"
```

- [ ] **Step 4 : `core/app/raster/stac.py`**

```python
# SPDX-License-Identifier: Apache-2.0
"""Catalogue STAC des COG hébergés (GEO-10, ADR 0032 § 5). Injecté dans app.stac.routes par
override de dépendance (app.main) : app.raster est au-dessus de app.stac dans le contrat de couches.

Visibilité = celle de l'item (`can_read_item`, jeton invité compris) ET les limites géographiques
(un raster ne se découpe pas : appelant limité => raster absent, fail-closed comme les tuiles)."""

from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.configs.guest_access import can_read_item, read_tenant_id
from app.items.models import Item
from app.raster.models import RasterAsset
from app.raster.service import refuse_if_raster_geo_limited
from app.sharing.geo_limits import GeoLimitRefused
from app.stac import serializers
from app.stac.serializers import RASTER_COLLECTION_ID, STAC_VERSION

COG_MEDIA_TYPE = "image/tiff; application=geotiff; profile=cloud-optimized"
STAC_EXTENSIONS = [
    "https://stac-extensions.github.io/projection/v1.1.0/schema.json",
    "https://stac-extensions.github.io/raster/v1.1.0/schema.json",
]


def _rfc3339(dt: datetime) -> str:
    dt = dt if dt.tzinfo else dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC).isoformat().replace("+00:00", "Z")


def raster_item(*, base: str, item_id: str, title: str, created_at: datetime, asset: RasterAsset) -> dict:
    w, s, e, n = (float(v) for v in asset.bounds)
    bands = [
        {
            "nodata": asset.nodata,
            "data_type": asset.dtype,
            "statistics": {
                "minimum": b.get("min"), "maximum": b.get("max"),
                "mean": b.get("mean"), "stddev": b.get("std"),
            },
        }
        for b in asset.bands
    ]
    return {
        "type": "Feature",
        "stac_version": STAC_VERSION,
        "stac_extensions": STAC_EXTENSIONS,
        "id": item_id,
        "collection": RASTER_COLLECTION_ID,
        "geometry": {"type": "Polygon", "coordinates": [[[w, s], [e, s], [e, n], [w, n], [w, s]]]},
        "bbox": [w, s, e, n],
        "properties": {"datetime": _rfc3339(created_at), "title": title, "proj:epsg": asset.srid},
        "assets": {
            "cog": {
                "href": f"{base}/raster/{item_id}/cog",
                "type": COG_MEDIA_TYPE,
                "roles": ["data"],
                "title": title,
                "raster:bands": bands,
            }
        },
        "links": [
            {"rel": "self", "type": "application/geo+json",
             "href": f"{base}/stac/collections/{RASTER_COLLECTION_ID}/items/{item_id}"},
            {"rel": "parent", "type": "application/json",
             "href": f"{base}/stac/collections/{RASTER_COLLECTION_ID}"},
            {"rel": "collection", "type": "application/json",
             "href": f"{base}/stac/collections/{RASTER_COLLECTION_ID}"},
            {"rel": "root", "type": "application/json", "href": f"{base}/stac"},
        ],
    }


def _intersects(bounds: list, bbox: tuple[float, float, float, float]) -> bool:
    w, s, e, n = (float(v) for v in bounds)
    minx, miny, maxx, maxy = bbox
    return w <= maxx and e >= minx and s <= maxy and n >= miny


class RasterStacCatalog:
    def collection(self, *, base: str) -> dict:
        doc = serializers.collection(
            base=base, collection_id=RASTER_COLLECTION_ID, title="Rasters hébergés (COG)",
            description="Rasters Cloud Optimized GeoTIFF hébergés par GeoStudio.",
            bbox=None, temporal_start=None,
        )
        doc.pop("note", None)
        doc["stac_extensions"] = STAC_EXTENSIONS
        doc["item_assets"] = {"cog": {"type": COG_MEDIA_TYPE, "roles": ["data"]}}
        return doc

    def _visible(self, session: Session, user, guest, limits, ids: list[str] | None):
        tenant_id = read_tenant_id(session, user, guest)
        query = (
            select(RasterAsset, Item.title, Item.created_at)
            .join(Item, Item.id == RasterAsset.item_id)
            .where(RasterAsset.tenant_id == tenant_id)
            .order_by(RasterAsset.item_id)
        )
        if ids:
            query = query.where(RasterAsset.item_id.in_(ids))
        # ponytail: filtre de visibilité en Python (can() par ligne) ; SQL si les rasters d'un
        # tenant se comptent un jour en milliers.
        for asset, title, created_at in session.execute(query).all():
            if not can_read_item(session, user, guest, asset.item_id):
                continue
            try:
                refuse_if_raster_geo_limited(session, asset, limits, "stac raster")
            except GeoLimitRefused:
                continue
            yield asset, title, created_at

    def items(self, session, user, guest, limits, *, base, bbox, ids, limit, offset):
        rows = [r for r in self._visible(session, user, guest, limits, ids)
                if bbox is None or _intersects(r[0].bounds, bbox)]
        page = rows[offset : offset + limit]
        return (
            [raster_item(base=base, item_id=a.item_id, title=t, created_at=c, asset=a) for a, t, c in page],
            len(rows),
        )

    def item(self, session, user, guest, limits, *, base, item_id):
        for a, t, c in self._visible(session, user, guest, limits, [item_id]):
            return raster_item(base=base, item_id=a.item_id, title=t, created_at=c, asset=a)
        return None
```

Vérifier les noms réels avant d'écrire (piège n°3) : `Item.title`, `Item.created_at` (`core/app/items/models.py`) et
la classe d'exception levée par `refuse_if_raster_geo_limited` (`GeoLimitRefused`, `core/app/sharing/geo_limits.py:44`).

- [ ] **Step 5 : route de téléchargement** — `core/app/raster/routes.py`, après `get_raster_info`
(imports : `from fastapi.responses import RedirectResponse`, `generate_presigned_get_url` ajouté à
l'import de `app.ingestion.storage`) :

```python
@router.get("/raster/{item_id}/cog", status_code=307, response_class=RedirectResponse)
def download_raster_cog(
    item_id: str,
    session: Session = Depends(get_session, scope="function"),
    user: User | None = Depends(get_current_user_optional),
    guest: GuestActor | None = Depends(get_share_link_actor),
    limits=Depends(get_request_geo_limits),
    s3=Depends(get_s3_client),
    bucket: str = Depends(get_raster_bucket),
) -> RedirectResponse:
    """GEO-10 : téléchargement du COG (asset STAC `cog`). 307 vers une URL présignée courte, émise
    APRÈS can() et les limites géographiques ; les clients GDAL y font leurs requêtes Range."""
    asset = _readable_asset(session, user, guest, item_id)
    refuse_if_raster_geo_limited(session, asset, limits, "raster download")
    url = generate_presigned_get_url(
        s3, bucket=bucket, key=asset.source_key, expires_in=900, filename=f"{item_id}.tif"
    )
    return RedirectResponse(url, status_code=307, headers={"Cache-Control": "private, no-store"})
```

Docstring du module, 2e paragraphe : remplacer « le client ne reçoit jamais d'URL S3 (présignée ou non)
pour les tuiles » par « le client ne reçoit jamais d'URL S3 pour les tuiles ; seul le téléchargement
d'un COG entier (`/cog`, ADR 0032 § 5) redirige vers une URL présignée de 900 s, après autorisation ».

- [ ] **Step 6 : vert** — commande du Step 2, plus `tests/test_raster_routes.py`. Attendu : PASS.

- [ ] **Step 7 : inventaire** —

```bash
cd /home/lenen/projets/geostudio && python3 - <<'EOF'
import json, pathlib
p = pathlib.Path("docs/revue/inventaire-fonctionnalites.jsonl")
lines = p.read_text().splitlines()
for i, line in enumerate(lines):
    e = json.loads(line)
    if e["id"] == "cartographie-rasters-heberges-cog-tuiles-et-statistiques-par-zone":
        e["surfaces"]["rest"] = sorted(set(e["surfaces"]["rest"]) | {"GET /v1/raster/{item_id}/cog"})
        e["preuve"] = sorted(set(e["preuve"]) | {"core/app/raster/stac.py", "core/tests/test_raster_stac.py"})
        lines[i] = json.dumps(e, ensure_ascii=False)
p.write_text("\n".join(lines) + "\n")
EOF
```

Si l'entrée porte un champ `garde_auto_scopee`, y ajouter la même route (même patron que ses voisines).

- [ ] **Step 8 : OpenAPI + types TS** (diff vide attendu : raster derrière `CORE_RASTER_ENABLED` éteint à l'export ; le couloir H exporte tous les flags).

- [ ] **Step 9 : commit**

```bash
git add core/app/raster/stac.py core/app/raster/routes.py core/app/stac/serializers.py \
  core/tests/test_raster_stac.py docs/revue/inventaire-fonctionnalites.jsonl
git commit -m "feat(raster): téléchargement du COG après can() et catalogue STAC des rasters hébergés (GEO-10)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 5 : collection STAC `geostudio-rasters` branchée (landing, collections, items, recherche)

**Constats :** GEO-10 (fin).

**Files :**
- Modify : `core/app/stac/routes.py` (dépendance `get_raster_catalog`, `RasterCatalog` Protocol, 6 routes)
- Modify : `core/app/main.py` (bloc `if is_raster_enabled():`, 2 lignes)
- Test : `core/tests/test_raster_stac.py` (ajouts)

**Interfaces :**
- Consomme : `RasterStacCatalog` (tâche 4), `RASTER_COLLECTION_ID`.
- Produit : `app.stac.routes.get_raster_catalog() -> RasterCatalog | None` (None par défaut) ;
  `class RasterCatalog(Protocol)` aux signatures de la tâche 4.
- Comportement : la collection raster est le **dernier** élément de `/stac/collections` (pagination
  comprise), un `child` de la landing, un membre de `/stac/search` quand `collections` est absent ou la
  cite. Recherche avec `intersects` : rasters exclus (documenté ADR 0032).

- [ ] **Step 1 : tests rouges** — ajouter à `core/tests/test_raster_stac.py` :

```python
from app.raster.stac import RasterStacCatalog as _Cat
from app.stac import routes as stac_routes


def _with_catalog(env):
    env.app.dependency_overrides[stac_routes.get_raster_catalog] = lambda: _Cat()


def test_raster_collection_is_listed_and_browsable(env):  # noqa: F811
    _with_catalog(env)
    c = env.client
    assert any(link["href"].endswith("/stac/collections/geostudio-rasters")
               for link in c.get("/v1/stac").json()["links"] if link["rel"] == "child")
    ids = [x["id"] for x in c.get("/v1/stac/collections").json()["collections"]]
    assert ids[-1] == "geostudio-rasters"
    assert c.get("/v1/stac/collections/geostudio-rasters").json()["item_assets"]["cog"]["roles"] == ["data"]
    items = c.get("/v1/stac/collections/geostudio-rasters/items").json()
    assert [f["id"] for f in items["features"]] == [env.ids.raster] and items["numberMatched"] == 1
    one = c.get(f"/v1/stac/collections/geostudio-rasters/items/{env.ids.raster}")
    assert one.status_code == 200 and one.headers["content-type"].startswith("application/geo+json")


def test_raster_items_hidden_from_a_reader_without_access(env):  # noqa: F811
    _with_catalog(env)
    env.who["user"] = env.users["bob"]
    assert env.client.get("/v1/stac/collections/geostudio-rasters/items").json()["features"] == []
    assert env.client.get(
        f"/v1/stac/collections/geostudio-rasters/items/{env.ids.raster}").status_code == 404


def test_search_includes_rasters_unless_filtered_out(env):  # noqa: F811
    _with_catalog(env)
    c = env.client
    got = {f["collection"] for f in c.get("/v1/stac/search").json()["features"]}
    assert "geostudio-rasters" in got
    only = c.get("/v1/stac/search", params={"collections": "geostudio-rasters"}).json()["features"]
    assert [f["id"] for f in only] == [env.ids.raster]
    far = c.get("/v1/stac/search", params={"collections": "geostudio-rasters", "bbox": "10,10,11,11"})
    assert far.json()["features"] == []


def test_without_catalog_the_raster_collection_does_not_exist(env):  # noqa: F811
    assert env.client.get("/v1/stac/collections/geostudio-rasters").status_code == 404
```

- [ ] **Step 2 : constater l'échec** — `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_std uv run pytest tests/test_raster_stac.py -q --basetemp=$SCRATCH/pt-std` → `AttributeError: … get_raster_catalog`.

- [ ] **Step 3 : implémentation** — `core/app/stac/routes.py` (imports : `from typing import Protocol`,
`from app.configs.geo_limits_dep import get_request_geo_limits`,
`from app.configs.guest_access import GuestActor, get_share_link_actor`,
`from app.stac.serializers import RASTER_COLLECTION_ID`) :

```python
class RasterCatalog(Protocol):
    """Fourni par app.raster.stac (couche supérieure) via override de dépendance (app.main)."""

    def collection(self, *, base: str) -> dict: ...

    def items(self, session, user, guest, limits, *, base: str, bbox, ids, limit: int,
              offset: int) -> tuple[list[dict], int]: ...

    def item(self, session, user, guest, limits, *, base: str, item_id: str) -> dict | None: ...


def get_raster_catalog() -> RasterCatalog | None:  # overridé par app.main si CORE_RASTER_ENABLED
    return None
```

Ajouter aux signatures de `landing`, `list_collections`, `get_collection`, `list_items`, `get_item`,
`search_get`, `search_post` : `raster=Depends(get_raster_catalog)` ; aux quatre dernières plus
`guest: GuestActor | None = Depends(get_share_link_actor)` et `limits=Depends(get_request_geo_limits)`.

- `landing` : `ids = [c.id for c in cols] + ([RASTER_COLLECTION_ID] if raster else [])`.
- `list_collections` : construire `entries = [("v", c) for c in cols] + ([("r", None)] if raster else [])`,
  `total = len(entries)`, paginer `entries[offset : offset + limit]` ; pour `("r", None)` ajouter
  `raster.collection(base=_base(request))`, sinon le chemin existant.
- `get_collection`, `list_items`, `get_item` : en tête,

```python
    if raster is not None and collection_id == RASTER_COLLECTION_ID:
        return raster.collection(base=_base(request))  # get_collection
```

```python
    if raster is not None and collection_id == RASTER_COLLECTION_ID:  # list_items
        items, matched = raster.items(session, user, guest, limits, base=_base(request),
                                      bbox=_parse_bbox(bbox), ids=None, limit=limit, offset=offset)
        links = [{"rel": "self", "type": "application/geo+json", "href": str(request.url)},
                 {"rel": "root", "type": "application/json", "href": f"{_base(request)}/stac"}]
        if offset + len(items) < matched:
            links.append({"rel": "next", "type": "application/geo+json",
                          "href": str(request.url.include_query_params(limit=limit, offset=offset + limit))})
        return serializers.item_collection(items=items, links=links, number_matched=matched)
```

```python
    if raster is not None and collection_id == RASTER_COLLECTION_ID:  # get_item
        doc = raster.item(session, user, guest, limits, base=_base(request), item_id=feature_id)
        if doc is None:
            raise ApiError(404, ErrorCode.NOT_FOUND, "item not found")
        return doc
```

- `_run_search` : nouveaux paramètres `raster`, `guest`, `limits` ; après le filtrage temporel des
  collections vecteur, si `raster is not None and intersects is None and (not collections or
  RASTER_COLLECTION_ID in collections)`, ajouter la pseudo-collection à la fin de la boucle :

```python
    sources = [("v", c) for c in cols]
    if raster is not None and intersects is None and (
        not collections or RASTER_COLLECTION_ID in collections
    ):
        sources.append(("r", None))
    for kind, col in sources:
        cid = RASTER_COLLECTION_ID if kind == "r" else col.id
        if not started:
            if cid != start_c:
                continue
            started = True
            offset = start_o
        else:
            offset = 0
        remaining = limit - len(results)
        if kind == "r":
            page_items, matched = raster.items(session, user, guest, limits, base=base, bbox=bbox,
                                               ids=ids, limit=remaining, offset=offset)
            results.extend(page_items)
            consumed = offset + len(page_items)
            if len(results) >= limit and consumed < matched:
                next_token = _encode_token(cid, consumed)
                break
            continue
        # … corps vecteur existant inchangé (introspect, masquage, select_features), avec `cid`
```

- `core/app/main.py`, dans le bloc `if is_raster_enabled():` (l.649-650) :

```python
        from app.raster.stac import RasterStacCatalog
        from app.stac.routes import RasterCatalog, get_raster_catalog

        raster_catalog: RasterCatalog = RasterStacCatalog()  # Protocol vérifié par mypy ici
        app.dependency_overrides[get_raster_catalog] = lambda: raster_catalog
```

(si `app.dependency_overrides` n'est pas encore défini à cet endroit de `create_app`, poser ces lignes
à côté de l'override `get_relation_hooks`, l.672, sous le même `if is_raster_enabled():`.)

- [ ] **Step 4 : vert** — commande du Step 2, plus `tests/test_stac_routes.py tests/test_stac_search.py tests/test_stac_search_strict.py`. Attendu : PASS.

- [ ] **Step 5 : mypy du module** — `cd core && uv run mypy app/stac app/raster/stac.py 2>&1 | tail -3` : pas d'erreur nouvelle (cliquet `.mypy-baseline.json`).

- [ ] **Step 6 : OpenAPI + types TS** (nouveaux paramètres invités sur les routes STAC) ; committer le diff.

- [ ] **Step 7 : commit**

```bash
git add core/app/stac/routes.py core/app/main.py core/tests/test_raster_stac.py core/openapi.json \
  shell/src/api/generated/core-schema.d.ts
git commit -m "feat(stac): collection geostudio-rasters (COG hébergés) dans le catalogue et la recherche (GEO-10)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 6 : XSD ISO 19139 et SHACL DCAT-AP réutilisables (pytest et CI)

**Constats :** GEO-01 (XSD ISO 19139). Déjà fait (piège n°12) : SHACL DCAT-AP sur la sortie des routes
(`core/tests/test_dcat_integration.py:84-111`) ; XSD WMS/WMTS/SLD. Manque : XSD de la fiche ISO 19139
(`/v1/collections/{id}/metadata`), et une fonction appelable par le job CI contre un `core` vivant.

**Files :**
- Create : `core/scripts/standards_validate.py`, `core/tests/test_standards_validate.py`
- Create (vendus) : `core/tests/fixtures/ogc_schemas/schemas.opengis.net/iso/19139/20070417/{gco,gmd,gmx,gsr,gss,gts}/*.xsd`, `…/gml/3.2.1/*.xsd`, `…/xlink/1.0.0/xlinks.xsd`, `core/tests/fixtures/ogc_schemas/www.w3.org/1999/xlink.xsd`
- Modify : `core/tests/fixtures/ogc_schemas/README.txt`
- Modify (si le XSD l'exige) : `core/app/records/iso19139.py`

**Interfaces :**
- Produit : `scripts.standards_validate.validate_iso19139(xml_text: str) -> list[str]` (vide = valide) ;
  `validate_dcat(jsonld_text: str) -> list[str]` ; CLI
  `python scripts/standards_validate.py --base <url> --collection <id>` (code de sortie 1 si une violation).

- [ ] **Step 1 : vendre les schémas** (une fois ; ~3 Mo ; vérifié le 2026-12-06 : `gmd.xsd` et `gml/3.2.1/gml.xsd` répondent 200)

```bash
cd core/tests/fixtures/ogc_schemas
for d in iso/19139/20070417/gco iso/19139/20070417/gmd iso/19139/20070417/gmx iso/19139/20070417/gsr \
         iso/19139/20070417/gss iso/19139/20070417/gts gml/3.2.1 xlink/1.0.0; do
  wget -q -r -np -nH -l 1 -A xsd -P schemas.opengis.net "https://schemas.opengis.net/$d/"
done
mkdir -p www.w3.org/1999 && curl -sf -o www.w3.org/1999/xlink.xsd https://www.w3.org/1999/xlink.xsd
find schemas.opengis.net/iso schemas.opengis.net/gml/3.2.1 schemas.opengis.net/xlink -name '*.xsd' | wc -l
```

Attendu : plusieurs dizaines de fichiers. Ajouter au `README.txt` :
`ISO 19139 (2007-04-17), GML 3.2.1, XLink 1.0.0 (OGC) et xlink.xsd (W3C) : copies brutes, non réécrites ; les URL absolues sont résolues hors-ligne par uri_mapper (scripts/standards_validate.py).`

- [ ] **Step 2 : tests rouges** — `core/tests/test_standards_validate.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""GEO-01 : fiche ISO 19139 valide XSD, DCAT-AP valide SHACL — mêmes fonctions qu'en CI."""

from app.dcat import routes as dcat_routes
from scripts.standards_validate import validate_dcat, validate_iso19139
from tests.test_ogc_discovery import _as, _register, env  # noqa: F401  (fixture)


def test_iso19139_of_a_documented_collection_is_xsd_valid(env):  # noqa: F811
    app, client, admin, _regular, _repo = env
    app.dependency_overrides[dcat_routes.get_bbox_provider] = lambda: (lambda s, i: [1.0, 45.0, 2.0, 46.0])
    _register(app, client, admin, public=True)
    _as(app, admin)
    client.patch("/v1/collections/incidents", json={
        "keywords": ["sécurité"], "inspireTheme": "hh", "license": "etalab-2.0",
        "contact": "sig@exemple.fr", "lineage": "Saisie terrain"})
    assert validate_iso19139(client.get("/v1/collections/incidents/metadata").text) == []


def test_iso19139_of_a_bare_collection_is_xsd_valid(env):  # noqa: F811
    app, client, admin, _regular, _repo = env
    app.dependency_overrides[dcat_routes.get_bbox_provider] = lambda: (lambda s, i: None)
    _register(app, client, admin, public=True)
    assert validate_iso19139(client.get("/v1/collections/incidents/metadata").text) == []


def test_xsd_gate_catches_a_broken_record():
    errors = validate_iso19139(
        '<gmd:MD_Metadata xmlns:gmd="http://www.isotc211.org/2005/gmd"><gmd:nope/></gmd:MD_Metadata>')
    assert errors


def test_shacl_gate_catches_a_dataset_without_title():
    doc = ('{"@context": {"dcat": "http://www.w3.org/ns/dcat#"}, "@id": "http://x/d",'
           ' "@type": "dcat:Dataset"}')
    assert validate_dcat(doc)
```

- [ ] **Step 3 : constater l'échec** — `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_std uv run pytest tests/test_standards_validate.py -q --basetemp=$SCRATCH/pt-std` → `ModuleNotFoundError: scripts.standards_validate`.

- [ ] **Step 4 : `core/scripts/standards_validate.py`**

```python
# SPDX-License-Identifier: Apache-2.0
"""GEO-01 : validations de standards hors-ligne (schémas et shapes vendus dans tests/fixtures),
partagées par pytest et le job CI `ogc-conformance` (contre un core vivant).

    uv run python scripts/standards_validate.py --base http://localhost:8200 --collection ogc_ci_points
"""

import argparse
import functools
import json
import sys
import urllib.request
from pathlib import Path

FIXTURES = Path(__file__).resolve().parents[1] / "tests" / "fixtures"
SCHEMAS = FIXTURES / "ogc_schemas"
_REMOTE = {
    "http://schemas.opengis.net/": SCHEMAS / "schemas.opengis.net",
    "https://schemas.opengis.net/": SCHEMAS / "schemas.opengis.net",
    "http://www.w3.org/1999/": SCHEMAS / "www.w3.org" / "1999",
}


def _local(uri: str) -> str:
    for prefix, root in _REMOTE.items():
        if uri.startswith(prefix):
            return (root / uri[len(prefix):]).as_uri()
    return uri


@functools.cache
def _iso_schema():
    import xmlschema

    gmd = SCHEMAS / "schemas.opengis.net/iso/19139/20070417/gmd/gmd.xsd"
    return xmlschema.XMLSchema(str(gmd), uri_mapper=_local, allow="local")


@functools.cache
def _shapes():
    import rdflib

    g = rdflib.Graph()
    g.parse(FIXTURES / "dcat" / "dcat-ap-SHACL.ttl", format="turtle")
    return g


def validate_iso19139(xml_text: str) -> list[str]:
    return [str(e.reason or e) for e in _iso_schema().iter_errors(xml_text)]


def validate_dcat(jsonld_text: str) -> list[str]:
    import rdflib
    from pyshacl import validate

    g = rdflib.Graph()
    g.parse(data=jsonld_text, format="json-ld")
    conforms, _graph, text = validate(g, shacl_graph=_shapes())
    return [] if conforms else [text]


def _get(url: str) -> str:
    with urllib.request.urlopen(url, timeout=30) as r:  # noqa: S310 (URL du job CI)
        return r.read().decode()


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--base", required=True)
    p.add_argument("--collection", required=True)
    a = p.parse_args(argv)
    errors = {
        "dcat catalog": validate_dcat(_get(f"{a.base}/v1/dcat/catalog")),
        "dcat dataset": validate_dcat(_get(f"{a.base}/v1/dcat/datasets/{a.collection}")),
        "iso19139": validate_iso19139(_get(f"{a.base}/v1/collections/{a.collection}/metadata")),
    }
    for name, errs in errors.items():
        print(f"{name}: {'OK' if not errs else f'{len(errs)} violation(s)'}")
        for e in errs[:20]:
            print(f"  - {e}")
    return 1 if any(errors.values()) else 0


if __name__ == "__main__":
    sys.exit(main())
```

`uri_mapper` : présent dans le source de xmlschema 4.3.2 (`uv.lock`), passé au chargeur de ressources ;
s'il est ignoré, repli : réécrire en relatif les `schemaLocation` absolus des fichiers vendus (comme le
README existant le décrit) et consigner.

- [ ] **Step 5 : faire passer le XSD** — lancer les tests ; pour chaque erreur XSD de la fiche, corriger
`core/app/records/iso19139.py` (ordre des éléments `gmd:*`, élément obligatoire manquant :
`gmd:contact`, `gmd:dateStamp`, `gmd:identificationInfo`) sans changer le contenu déjà testé par
`tests/test_records_iso19139.py`. Le test de falsification `test_xsd_gate_catches_a_broken_record` doit
rester rouge-détecteur (il prouve que le validateur valide réellement).

- [ ] **Step 6 : vert** — `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_std uv run pytest tests/test_standards_validate.py tests/test_records_iso19139.py tests/test_dcat_serializers.py -q --basetemp=$SCRATCH/pt-std` → PASS.

- [ ] **Step 7 : commit**

```bash
git add core/scripts/standards_validate.py core/tests/test_standards_validate.py \
  core/tests/fixtures/ogc_schemas core/app/records/iso19139.py
git commit -m "test(standards): XSD ISO 19139 hors-ligne et validations partagées pytest/CI (GEO-01)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 7 : job CI `ogc-conformance` — TeamEngine Features, stac-api-validator, SHACL, XSD

**Constats :** GEO-01 (outillage CI). Remplace le job `stac-conformance` (`ci.yml:183-280`).

**Preuves (vérifiées le 2026-12-06, lecture seule) :**
- Image `ogccite/ets-ogcapi-features10:1.9-teamengine-6.0.0-RC2`, digest
  `sha256:a1c1345acff1f671a6ca6aefc36a85551c855223973aff3d40c4e75611c7e55e` (Docker Hub API, amd64 seul, 2025-01-03).
- Code ETS `ogcapi-features-1.0` (`pom.xml` de `opengeospatial/ets-ogcapi-features10`, `<ets-code>`).
- TeamEngine dans l'image : Tomcat 10.1, port 8080, contexte `/teamengine`
  (`src/docker/Dockerfile` : `unzip … -d /usr/local/tomcat/webapps/teamengine`, `JAVA_OPTS=-Xms1024m -Xmx2048m -DTE_BASE=/root/te_base`).
- REST : `teamengine-web/…/web.xml` mappe `/rest/*` sur `TestSuiteController` ;
  `TestRunResource` : `@Path("suites/{etsCode}/run")`, `GET` produit `application/xml` (résultats TestNG) ;
  filtre `RestAuthenticationFilter` en Basic sur `/rest/suites/*` ; identifiants `ogctest`/`ogctest`
  (`how-to-run-the-tests.adoc`).
- Arguments : `TestRunArg` = `IUT`, `NOOFCOLLECTIONS`, `toString()` en minuscules → `iut`, `noofcollections`.
- La suite 1.9 contient les tests « Core » et « Coordinate Reference Systems by Reference » (`testng.xml`).
- `localhost` n'est pas joignable depuis le conteneur en réseau bridge (doc ETS) → `--network host`.
- stac-api-validator 0.6.8 (PyPI, Python ≥ 3.11).

**Files :**
- Create : `scripts/ci/ogc-conformance.sh`, `scripts/ci/teamengine_verdict.py`, `scripts/ci/teamengine-exceptions.txt`, `core/tests/test_teamengine_verdict.py`, `core/tests/fixtures/teamengine/testng-ok.xml`, `core/tests/fixtures/teamengine/testng-fail.xml`
- Modify : `.github/workflows/ci.yml` (job `stac-conformance` → `ogc-conformance`)
- Modify : `core/tests/test_ci_workflows.py` (OPS T17), `core/tests/test_conformance_registry.py`

**Interfaces :**
- Produit : `scripts/ci/ogc-conformance.sh [--dry-run]` (prérequis : Postgres migré dans le conteneur
  `$PG_CONTAINER`, `core` sur `:8200`) ; fonction shell `run_ets <ets-code> <image> <bloquant 1|0> <clé=valeur>…` ;
  `scripts/ci/teamengine_verdict.py <testng.xml> --suite <code> [--exceptions <fichier>]` → code 0/1 ;
  `verdict(xml_text: str, suite: str, exceptions: set[str]) -> tuple[bool, list[str]]`.
- Résultats en artefact `.conformance-results/` (XML TestNG + journaux).

- [ ] **Step 1 : fixtures et tests rouges du verdict** — `core/tests/fixtures/teamengine/testng-ok.xml` :

```xml
<?xml version="1.0" encoding="UTF-8"?>
<testng-results skipped="1" failed="0" total="3" passed="2">
  <suite name="ogcapi-features-1.0">
    <test name="Core">
      <class name="org.opengis.cite.ogcapifeatures10.conformance.SuitePreconditions">
        <test-method status="PASS" is-config="true" name="verifyTestSubject"/>
      </class>
      <class name="org.opengis.cite.ogcapifeatures10.conformance.core.landingpage.LandingPage">
        <test-method status="PASS" name="validateLandingPageIsAvailable"/>
        <test-method status="PASS" name="validateLandingPageLinks"/>
        <test-method status="SKIP" name="validateOptionalThing"/>
      </class>
    </test>
  </suite>
</testng-results>
```

`core/tests/fixtures/teamengine/testng-fail.xml` : même contenu, avec
`<test-method status="FAIL" name="validateLandingPageLinks"><exception class="java.lang.AssertionError"><message><![CDATA[no service-desc]]></message></exception></test-method>`
à la place du 2e `PASS`, et `failed="1" passed="1"` sur la racine.

`core/tests/test_teamengine_verdict.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""GEO-01 : verdict d'un run TeamEngine (XML TestNG) — échec réel, préconditions, exceptions."""

import importlib.util
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
FIX = Path(__file__).parent / "fixtures" / "teamengine"
_spec = importlib.util.spec_from_file_location("tev", REPO / "scripts/ci/teamengine_verdict.py")
tev = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(tev)


def test_all_pass_is_green():
    ok, lines = tev.verdict((FIX / "testng-ok.xml").read_text(), "ogcapi-features-1.0", set())
    assert ok and any("2 passés" in x for x in lines)


def test_a_failure_is_red_and_named():
    ok, lines = tev.verdict((FIX / "testng-fail.xml").read_text(), "ogcapi-features-1.0", set())
    assert not ok and any("LandingPage.validateLandingPageLinks" in x and "no service-desc" in x for x in lines)


def test_an_excepted_failure_is_tolerated_and_reported():
    exc = {"ogcapi-features-1.0 LandingPage.validateLandingPageLinks"}
    ok, lines = tev.verdict((FIX / "testng-fail.xml").read_text(), "ogcapi-features-1.0", exc)
    assert ok and any("exception" in x for x in lines)


def test_zero_passed_is_red_even_without_failure():
    xml = '<testng-results skipped="5" failed="0" total="5" passed="0"><suite name="s"/></testng-results>'
    ok, _ = tev.verdict(xml, "s", set())
    assert not ok  # préconditions en échec : tout est SKIP, rien n'a été vérifié


def test_failed_config_method_is_red():
    xml = ('<testng-results><suite name="s"><test name="t"><class name="a.B">'
           '<test-method status="FAIL" is-config="true" name="verifyTestSubject"/>'
           '<test-method status="PASS" name="x"/></class></test></suite></testng-results>')
    ok, _ = tev.verdict(xml, "s", set())
    assert not ok
```

- [ ] **Step 2 : constater l'échec** — `cd core && uv run pytest tests/test_teamengine_verdict.py -q --basetemp=$SCRATCH/pt-std` → `FileNotFoundError` (script absent).

- [ ] **Step 3 : `scripts/ci/teamengine_verdict.py`**

```python
#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""GEO-01 : verdict d'un run TeamEngine à partir de ses résultats TestNG (GET …/run, Accept
application/xml). Rouge si : une méthode FAIL (configuration comprise) non exceptée, ou aucune
méthode PASS (préconditions en échec = rien n'a été vérifié). Stdlib seule.

Exceptions (`--exceptions`) : lignes `<ets-code> <Classe>.<méthode>  # justification + issue amont`.
Réservées aux défauts de l'ETS elle-même (ADR 0032) ; jamais pour masquer un défaut du cœur."""

import argparse
import sys
import xml.etree.ElementTree as ET


def _exceptions(path: str | None) -> set[str]:
    if not path:
        return set()
    out = set()
    for line in open(path, encoding="utf-8"):
        line = line.split("#", 1)[0].strip()
        if line:
            out.add(" ".join(line.split()[:2]))
    return out


def verdict(xml_text: str, suite: str, exceptions: set[str]) -> tuple[bool, list[str]]:
    root = ET.fromstring(xml_text)
    passed, failures, excepted = 0, [], []
    for cls in root.iter("class"):
        short = cls.get("name", "").rsplit(".", 1)[-1]
        for m in cls.iter("test-method"):
            status = m.get("status")
            if status == "PASS" and m.get("is-config") != "true":
                passed += 1
            elif status == "FAIL":
                ident = f"{short}.{m.get('name')}"
                msg = (m.findtext("exception/message") or "").strip().splitlines()[:1]
                line = f"{ident} : {msg[0] if msg else 'échec'}"
                (excepted if f"{suite} {ident}" in exceptions else failures).append(line)
    lines = [f"{suite} : {passed} passés, {len(failures)} échecs, {len(excepted)} exceptions"]
    lines += [f"  FAIL {x}" for x in failures] + [f"  exception {x}" for x in excepted]
    return (not failures and passed > 0), lines


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("results")
    p.add_argument("--suite", required=True)
    p.add_argument("--exceptions")
    a = p.parse_args()
    ok, lines = verdict(open(a.results, encoding="utf-8").read(), a.suite, _exceptions(a.exceptions))
    print("\n".join(lines))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
```

`scripts/ci/teamengine-exceptions.txt` :

```text
# Exceptions TeamEngine (ADR 0032) : <ets-code> <Classe>.<méthode>  # raison + lien d'issue amont
# Vide par défaut. Seuls les défauts de l'ETS (ex. absence de support OpenAPI 3.1) y entrent.
```

- [ ] **Step 4 : vert du verdict** — commande du Step 2 → PASS.

- [ ] **Step 5 : `scripts/ci/ogc-conformance.sh`** (`chmod +x`)

```bash
#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
#
# GEO-01 : conformité vérifiée par les outils officiels contre un vrai process `core`
# (auth mock, CORE_OWS_ENABLED et CORE_OWS_WMS_ENABLED allumés), sans compose.
# Prérequis (posés par le job CI) : Postgres migré dans le conteneur $PG_CONTAINER (port 5432
# de l'hôte), core sur :8200. Images ETS épinglées par digest (Docker Hub, 2026-12-06, amd64).
#
#   scripts/ci/ogc-conformance.sh            # exécute
#   scripts/ci/ogc-conformance.sh --dry-run  # affiche les étapes
set -euo pipefail
cd "$(dirname "$0")/../.."
DRY=""; [ "${1:-}" = "--dry-run" ] && DRY=1
run() { echo "+ $*"; [ -n "$DRY" ] || "$@"; }

CORE=http://localhost:8200
PG_CONTAINER=${PG_CONTAINER:-ci-postgres}
PG_DB=${PG_DB:-gis_conf}
OUT=${CONFORMANCE_OUT:-.conformance-results}
COLLECTION=ogc_ci_points
STAC_VALIDATOR="stac-api-validator==0.6.8"
ETS_FEATURES=ogccite/ets-ogcapi-features10@sha256:a1c1345acff1f671a6ca6aefc36a85551c855223973aff3d40c4e75611c7e55e
mkdir -p "$OUT"

query() { python3 -c 'import sys,urllib.parse;print(urllib.parse.urlencode([a.split("=",1) for a in sys.argv[1:]]))' "$@"; }

seed() {
  run docker exec "$PG_CONTAINER" psql -v ON_ERROR_STOP=1 -U gis -d "$PG_DB" -c "
    DROP TABLE IF EXISTS $COLLECTION;
    CREATE TABLE $COLLECTION (id serial PRIMARY KEY, name text NOT NULL, observed timestamptz,
                              geom geometry(Point, 4326));
    INSERT INTO $COLLECTION (name, observed, geom)
    SELECT 'p' || g, timestamptz '2026-01-01' + g * interval '1 day',
           ST_SetSRID(ST_MakePoint(1 + g * 0.04, 44 + g * 0.04), 4326)
    FROM generate_series(1, 50) g;"
  run curl -sf -X POST "$CORE/v1/collections" -H "Authorization: Bearer ci-conformance" \
    -H "Content-Type: application/json" -d "{\"tableName\":\"$COLLECTION\",\"isPublic\":true}"
  # PATCH sous If-Match obligatoire ? Non : /collections n'y est pas soumis (seuls configs/items).
  run curl -sf -X PATCH "$CORE/v1/collections/$COLLECTION" -H "Authorization: Bearer ci-conformance" \
    -H "Content-Type: application/json" \
    -d '{"owsEnabled":true,"license":"etalab-2.0","contact":"ci@exemple.fr","keywords":["ci"]}'
}

# run_ets <ets-code> <image> <bloquant 1|0> <clé=valeur>...
run_ets() {
  local code=$1 image=$2 blocking=$3; shift 3
  run docker run -d --rm --name "ets-$code" --network host "$image"
  if [ -z "$DRY" ]; then
    for _ in $(seq 1 90); do
      curl -sf -u ogctest:ogctest -o /dev/null http://localhost:8080/teamengine/rest/suites && break
      sleep 2
    done
  fi
  run curl -sS --max-time 1800 -u ogctest:ogctest -H "Accept: application/xml" -o "$OUT/$code.xml" \
    "http://localhost:8080/teamengine/rest/suites/$code/run?$(query "$@")"
  run docker stop "ets-$code"
  [ -n "$DRY" ] && return 0
  if python3 scripts/ci/teamengine_verdict.py "$OUT/$code.xml" --suite "$code" \
       --exceptions scripts/ci/teamengine-exceptions.txt | tee "$OUT/$code.txt"; then
    return 0
  fi
  if [ "$blocking" = 1 ]; then return 1; fi
  echo "::warning::$code en échec (non bloquant), voir l'artefact conformance-results"
}

seed
# STAC API 1.0.0 : les 4 classes du registre (app/features/conformance.py), toutes bloquantes.
run uvx --from "$STAC_VALIDATOR" stac-api-validator --root-url "$CORE/v1/stac" \
  --conformance core --conformance collections --conformance features --conformance item-search \
  --collection "$COLLECTION"
# DCAT-AP (SHACL) et ISO 19139 (XSD) sur les documents réellement servis.
run sh -c "cd core && uv run python scripts/standards_validate.py --base $CORE --collection $COLLECTION"
# OGC API Features Part 1 + Part 2.
run_ets ogcapi-features-1.0 "$ETS_FEATURES" 1 "iut=$CORE/v1/" "noofcollections=-1"
```

- [ ] **Step 6 : registre ↔ script** — ajouter à `core/tests/test_conformance_registry.py` :

```python
REPO = CORE.parent
CI_SCRIPT = REPO / "scripts/ci/ogc-conformance.sh"


def test_ets_and_stac_evidence_is_run_by_the_ci_script():
    script = CI_SCRIPT.read_text()
    for c in REGISTRY:
        kind, _, target = c.evidence.partition(":")
        if kind == "ets":
            assert f"run_ets {target} " in script, f"{c.uri} : ETS {target} jamais lancée en CI"
        if kind == "stac":
            assert f"--conformance {target}" in script, f"{c.uri} : stac-api-validator {target} absent"


def test_ets_images_are_pinned_by_digest():
    import re

    for image in re.findall(r"ogccite/[a-z0-9-]+[^\s\"]*", CI_SCRIPT.read_text()):
        assert "@sha256:" in image, image
```

Ce test reste **rouge** pour `ets:ogcapi-tiles-1.0` jusqu'à la tâche 8 : le marquer
`@pytest.mark.xfail(strict=True, reason="tâche 8 : ets tiles")` dans cette tâche, retiré en tâche 8.

- [ ] **Step 7 : workflow** — dans `.github/workflows/ci.yml`, renommer le job `stac-conformance` en
`ogc-conformance` et remplacer son commentaire de tête par :

```yaml
  # GEO-01 / ADR 0032 : conformité vérifiée par les outils officiels (TeamEngine en conteneurs
  # épinglés par digest, stac-api-validator, SHACL DCAT-AP, XSD ISO 19139) contre un vrai process
  # `core` (auth mock, OWS/WMS allumés, sans Traefik/Keycloak/MinIO). Toute classe annoncée par
  # app/features/conformance.py doit être couverte ici (tests/test_conformance_registry.py).
```

Dans `env:` : `DATABASE_URL: postgresql+psycopg://gis:gis@localhost:5432/gis_conf`,
`CORE_OWS_ENABLED: "true"`, `CORE_OWS_WMS_ENABLED: "true"` ; `timeout-minutes: 60` ; partout
`gis_stac` → `gis_conf`. Supprimer les étapes « Créer une table physique… », « Enregistrer la
collection… » et les deux étapes stac-api-validator ; après l'étape « Démarrer core… », ajouter :

```yaml
      - name: Conformité (stac-api-validator, SHACL, XSD, TeamEngine)
        working-directory: .
        env:
          PG_CONTAINER: ci-postgres
          PG_DB: gis_conf
        run: scripts/ci/ogc-conformance.sh
      - uses: actions/upload-artifact@cf430e030ddbb5b0abf93d22962f4752f3646cd9 # v7.0.2
        if: always()
        with:
          name: conformance-results
          path: .conformance-results/
          if-no-files-found: warn
          retention-days: 14
```

et renommer `core-stac.log` en `core-conformance.log` (2 occurrences). Le SHA `upload-artifact` est
celui déjà utilisé dans le dépôt : `grep -rn "upload-artifact@" .github/workflows | head -1`, le recopier.

Ajouter à `core/tests/test_ci_workflows.py` :

```python
def test_ogc_conformance_job_runs_the_script_with_ows_on():
    wf = _load("ci.yml")
    job = wf["jobs"]["ogc-conformance"]
    assert "stac-conformance" not in wf["jobs"]
    assert job["env"]["CORE_OWS_ENABLED"] == "true" and job["env"]["CORE_OWS_WMS_ENABLED"] == "true"
    runs = " ".join(s.get("run", "") for s in job["steps"])
    assert "scripts/ci/ogc-conformance.sh" in runs
    assert not any(s.get("continue-on-error") for s in job["steps"])
```

- [ ] **Step 8 : vérifications locales**

```bash
cd /home/lenen/projets/geostudio
bash -n scripts/ci/ogc-conformance.sh && uvx --from shellcheck-py shellcheck scripts/ci/ogc-conformance.sh
scripts/ci/ogc-conformance.sh --dry-run | head -20
docker run --rm -v "$PWD:/repo" -w /repo rhysd/actionlint:latest .github/workflows/ci.yml
cd core && uv run pytest tests/test_teamengine_verdict.py tests/test_conformance_registry.py tests/test_ci_workflows.py -q --basetemp=$SCRATCH/pt-std
```

Attendu : aucune erreur shellcheck/actionlint ; le dry-run liste `seed`, stac-api-validator, standards,
`docker run … ets-ogcapi-features10@sha256:…` ; tests verts (le xfail strict de l'étape 6 compte comme attendu).

- [ ] **Step 9 : premier passage réel (optionnel, si `free -g` ≥ 4 Go disponibles)** — sur
`gs_v1_std_live` (tâche 2, Step 5), `core` lancé avec `CORE_OWS_ENABLED=true CORE_OWS_WMS_ENABLED=true` :

```bash
docker run -d --rm --name ets-f --network host \
  -e JAVA_OPTS="-Xms256m -Xmx1024m -DTE_BASE=/root/te_base" \
  ogccite/ets-ogcapi-features10@sha256:a1c1345acff1f671a6ca6aefc36a85551c855223973aff3d40c4e75611c7e55e
# attendre /teamengine/rest/suites, puis :
curl -sS -u ogctest:ogctest -H "Accept: application/xml" -o $SCRATCH/f.xml \
  "http://localhost:8080/teamengine/rest/suites/ogcapi-features-1.0/run?iut=http%3A%2F%2Flocalhost%3A8200%2Fv1%2F&noofcollections=-1"
docker stop ets-f
python3 scripts/ci/teamengine_verdict.py $SCRATCH/f.xml --suite ogcapi-features-1.0
```

Traitement de chaque échec, dans cette tâche : défaut du cœur → corrigé (fichier + test pytest qui
reproduit l'assertion de l'ETS) ; défaut de l'ETS (hypothèse H1 : OpenAPI 3.1) → ligne dans
`teamengine-exceptions.txt` avec l'issue amont ; classe non tenable → retirée du registre et de
l'ADR. Sans RAM, le premier passage a lieu sur la CI du couloir et ce traitement passe en tâche 17.

- [ ] **Step 10 : commit**

```bash
git add scripts/ci/ogc-conformance.sh scripts/ci/teamengine_verdict.py scripts/ci/teamengine-exceptions.txt \
  core/tests/test_teamengine_verdict.py core/tests/fixtures/teamengine core/tests/test_conformance_registry.py \
  core/tests/test_ci_workflows.py .github/workflows/ci.yml
git commit -m "ci(conformite): job ogc-conformance — TeamEngine Features, stac-api-validator, SHACL et XSD (GEO-01)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 8 : TeamEngine Tiles (bloquant) et WMS 1.3 (informatif), ADR finalisée

**Constats :** GEO-01 (Tiles, WMS).

**Preuves (2026-12-06) :** `ogccite/ets-ogcapi-tiles10:1.2-teamengine-6.0.0-RC2` digest
`sha256:af8e8ab4f8c131c71ca02a4b05419007657e49cef6c668ecfdbe02b58c002ffc` ; code `ogcapi-tiles-1.0` ;
formulaire CTL (`src/main/scripts/ctl/ogcapi-tiles-1.0-suite.ctl`) : `tilematrixsetdefinitionuri`,
`urltemplatefortiles` (variables `{tileMatrix}`, `{tileRow}`, `{tileCol}`), `tilematrix`, `mintilerow`,
`maxtilerow`, `mintilecol`, `maxtilecol` ; `TestRunArg` Java : `IUT`, `TILE_MATRIX_SET_DEFINITION_URI`,
`NOOFCOLLECTIONS` (écart de nommage, hypothèse H2). Suite 1.2 : « Core », « Conditional Core »,
« OpenAPI Specification 3.0 », « Tilesets List », « Dataset Tilesets », « GeoData Tilesets ».
`ogccite/ets-wms13:1.34-teamengine-6.0.0-RC2` digest
`sha256:0ac80eb3ff9cf50eaf825a7135cbc5d99f3e4936fdf0a5a347618df2da7ad1ad` ; code `wms13` ; argument
`capabilities-url` (README).

**Files :**
- Modify : `scripts/ci/ogc-conformance.sh`, `core/tests/test_conformance_registry.py` (retrait du xfail), `docs/adr/0032-perimetre-ogc-1-0.md`
- Modify (selon le premier passage) : `core/app/ows/routes.py`, `core/app/features/conformance.py`, `scripts/ci/teamengine-exceptions.txt`

**Interfaces :** consomme `run_ets` (tâche 7). Tuiles de la collection seedée à z5 : les points
(lon 1,04 → 3, lat 44,04 → 46) tombent dans la colonne 16 et la ligne 11 de WebMercatorQuad
(x = ⌊(lon+180)/360·32⌋ = 16 ; y = ⌊(1 − ln(tan φ + sec φ)/π)/2·32⌋ = 11 pour φ ∈ [44°, 46°]).

- [ ] **Step 1 : test rouge** — retirer le `xfail` de `test_ets_and_stac_evidence_is_run_by_the_ci_script`.
Run : `cd core && uv run pytest tests/test_conformance_registry.py -q --basetemp=$SCRATCH/pt-std` → FAIL (`ets ogcapi-tiles-1.0 jamais lancée`).

- [ ] **Step 2 : script** — dans `scripts/ci/ogc-conformance.sh`, à côté de `ETS_FEATURES` :

```bash
ETS_TILES=ogccite/ets-ogcapi-tiles10@sha256:af8e8ab4f8c131c71ca02a4b05419007657e49cef6c668ecfdbe02b58c002ffc
ETS_WMS=ogccite/ets-wms13@sha256:0ac80eb3ff9cf50eaf825a7135cbc5d99f3e4936fdf0a5a347618df2da7ad1ad
```

et en fin de script :

```bash
# OGC API Tiles Part 1 (+ TMS 2.0 JSON) : bloquant. Noms d'arguments = formulaire CTL de l'ETS 1.2.
run_ets ogcapi-tiles-1.0 "$ETS_TILES" 1 "iut=$CORE/v1/" \
  "tilematrixsetdefinitionuri=http://www.opengis.net/def/tilematrixset/OGC/1.0/WebMercatorQuad" \
  "urltemplatefortiles=$CORE/v1/collections/$COLLECTION/tiles/WebMercatorQuad/{tileMatrix}/{tileRow}/{tileCol}" \
  "tilematrix=5" "mintilerow=11" "maxtilerow=11" "mintilecol=16" "maxtilecol=16"
# WMS 1.3.0 : informatif (pas de /conformance WMS ; rendu « aperçu », ADR 0032 § 4).
run_ets wms13 "$ETS_WMS" 0 \
  "capabilities-url=$CORE/v1/ows/wms?service=WMS&request=GetCapabilities&version=1.3.0"
```

- [ ] **Step 3 : vert** — commande du Step 1 → PASS ; `bash -n` + shellcheck + `--dry-run` (tâche 7, Step 8).

- [ ] **Step 4 : premier passage réel (optionnel, même garde RAM que la tâche 7)** — mêmes commandes
que la tâche 7 Step 9 avec l'image Tiles puis WMS (`-e JAVA_OPTS="-Xms256m -Xmx1024m -DTE_BASE=/root/te_base"`),
et la chaîne de requête du Step 2. Même règle de traitement des échecs ; une classe Tiles non tenable
est retirée du registre. Si `tilematrixsetdefinitionuri` est ignoré (H2), réessayer avec
`tile_matrix_set_definition_uri` et garder la forme qui produit des tests exécutés (PASS > 0).

- [ ] **Step 5 : ADR finalisée** — dans `docs/adr/0032-perimetre-ogc-1-0.md`, ajouter une section :

```markdown
## Résultats du premier passage (à remplir à l'exécution)

| ETS | Image (digest) | Passés | Échecs | Exceptions (ETS) | Classes retirées |
|---|---|---|---|---|---|
| ogcapi-features-1.0 | `…a1c1345a` | | | | |
| ogcapi-tiles-1.0 | `…af8e8ab4` | | | | |
| wms13 (informatif) | `…0ac80eb3` | | | | |
```

Remplir avec les chiffres du passage local ou de la première CI (tâche 17). Une cellule vide à la
clôture du couloir est un défaut de revue.

- [ ] **Step 6 : commit**

```bash
git add scripts/ci/ogc-conformance.sh core/tests/test_conformance_registry.py docs/adr/0032-perimetre-ogc-1-0.md
git commit -m "ci(conformite): TeamEngine Tiles bloquant et WMS 1.3 informatif (GEO-01)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

(ajouter au `git add` les fichiers corrigés au Step 4, le cas échéant.)

---

### Task 9 : version de données par table de collection (trigger), migration 0280

**Constats :** GEO-06 (préalable : invalidation exacte du cache), AUD-099 (« la clé doit inclure… un
invalidateur »).

**Conception :** un trigger **statement-level** `AFTER INSERT OR UPDATE OR DELETE OR TRUNCATE` sur
chaque table de collection écrit `collection_tile_versions(table_name, version = nextval(seq))`. Tous
les chemins d'écriture (OGC Features, import, `writer.collection`, collecte, SQL d'op) passent par la
table : aucune jumelle oubliée possible. `apply_collection_ddl` (point unique de DDL d'une collection :
`collections/routes.py:201`, `ingestion/importer.py:464`, `pipelines/collection_writer.py:140`) pose le
trigger et incrémente la version (un ré-enregistrement invalide). La fonction est `SECURITY DEFINER`
(les écritures sous `gis_rls`/`gis_rls_masked` n'ont pas de droit sur la table de versions).

**Files :**
- Modify : `core/app/collections/models.py` (modèle `CollectionTileVersion`)
- Modify : `core/app/collections/ddl.py` (`ensure_tile_version_trigger`, `bump_tile_version`, appel dans `apply_collection_ddl`)
- Create : `core/alembic/versions/0280_collection_tile_versions.py`, `core/tests/test_tile_versions_postgis.py`, `core/tests/test_migration_0280_0281.py`

**Interfaces :**
- Produit : table `collection_tile_versions(table_name text PK, tenant_id text NULL, version bigint NOT NULL, updated_at timestamp NOT NULL)`, séquence `collection_tile_version_seq`, fonction `app_bump_tile_version()`, trigger `gs_tile_version` ;
  `app.collections.ddl.ensure_tile_version_trigger(session: Session, table_name: str) -> None` ;
  `app.collections.ddl.bump_tile_version(session: Session, table_name: str) -> None`.
- `tenant_id` : tenant du dernier écrivain (`app.tenant_id`), informatif — une table physique peut
  porter plusieurs tenants (`uq_collections_tenant_table`) ; pas d'`audit_log` : écriture technique
  dérivée d'une écriture utilisateur déjà auditée (Écarts).

- [ ] **Step 0 :** `cd core && uv run alembic heads` → noter la révision ; c'est le `down_revision` de 0280.

- [ ] **Step 1 : tests rouges** — `core/tests/test_tile_versions_postgis.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""GEO-06 : toute écriture sur une table de collection, par n'importe quel rôle, change sa version."""

import pytest
from sqlalchemy import text

from app.collections.ddl import apply_collection_ddl
from app.db import Base, make_session_factory

pytestmark = pytest.mark.postgis
T = "tv_demo"


def _version(conn):
    return conn.execute(text("SELECT version FROM collection_tile_versions WHERE table_name = :t"),
                        {"t": T}).scalar()


@pytest.fixture()
def table(pg_engine):
    Base.metadata.create_all(pg_engine)
    with pg_engine.begin() as conn:
        conn.execute(text(f"DROP TABLE IF EXISTS {T}"))
        conn.execute(text(f"CREATE TABLE {T} (id serial PRIMARY KEY, n int, geom geometry(Point, 4326))"))
    Session = make_session_factory(pg_engine)
    with Session() as s:
        apply_collection_ddl(s, T, tenant_id="default")
        s.commit()
    yield pg_engine
    with pg_engine.begin() as conn:
        conn.execute(text(f"DROP TABLE IF EXISTS {T}"))
        conn.execute(text("DELETE FROM collection_tile_versions WHERE table_name = :t"), {"t": T})


def test_registration_creates_a_version(table):
    with table.begin() as conn:
        assert _version(conn) is not None


@pytest.mark.parametrize("stmt", [
    f"INSERT INTO {T} (tenant_id, n) VALUES ('default', 1)",
    f"UPDATE {T} SET n = 2",
    f"DELETE FROM {T}",
    f"TRUNCATE {T}",
])
def test_every_write_bumps_the_version(table, stmt):
    with table.begin() as conn:
        conn.execute(text(f"INSERT INTO {T} (tenant_id, n) VALUES ('default', 0)"))
        before = _version(conn)
    with table.begin() as conn:
        conn.execute(text(stmt))
        assert _version(conn) > before


def test_a_write_under_the_rls_role_bumps_the_version(table):
    with table.begin() as conn:
        before = _version(conn)
    with table.begin() as conn:
        conn.execute(text("SELECT set_config('app.tenant_id', 'default', true)"))
        conn.execute(text("SET LOCAL ROLE gis_rls"))
        conn.execute(text(f"INSERT INTO {T} (tenant_id, n) VALUES ('default', 5)"))
        conn.execute(text("RESET ROLE"))
        assert _version(conn) > before
        assert conn.execute(text("SELECT tenant_id FROM collection_tile_versions WHERE table_name = :t"),
                            {"t": T}).scalar() == "default"


def test_reapplying_ddl_bumps_the_version(table):
    Session = make_session_factory(table)
    with table.begin() as conn:
        before = _version(conn)
    with Session() as s:
        apply_collection_ddl(s, T, tenant_id="default")
        s.commit()
    with table.begin() as conn:
        assert _version(conn) > before
```

- [ ] **Step 2 : constater l'échec** — `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_std uv run pytest tests/test_tile_versions_postgis.py -q --basetemp=$SCRATCH/pt-std` → FAIL (`relation "collection_tile_versions" does not exist`).

- [ ] **Step 3 : modèle** — `core/app/collections/models.py` (imports : `BigInteger`, `Sequence` de `sqlalchemy`) :

```python
class CollectionTileVersion(Base):
    """GEO-06 : version de données d'une table physique de collection, incrémentée par le trigger
    statement-level `gs_tile_version` (app.collections.ddl). Clé de cache des tuiles."""

    __tablename__ = "collection_tile_versions"

    table_name: Mapped[str] = mapped_column(String, primary_key=True)
    # Tenant du dernier écrivain (GUC app.tenant_id), informatif : une table physique peut porter
    # plusieurs tenants (uq_collections_tenant_table).
    tenant_id: Mapped[str | None] = mapped_column(String, nullable=True)
    version: Mapped[int] = mapped_column(
        BigInteger, Sequence("collection_tile_version_seq"), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=_now)
```

- [ ] **Step 4 : DDL** — `core/app/collections/ddl.py` :

```python
_TILE_VERSION_FUNCTION_SQL = """
CREATE OR REPLACE FUNCTION app_bump_tile_version() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $fn$
BEGIN
  INSERT INTO collection_tile_versions (table_name, tenant_id, version, updated_at)
  VALUES (TG_TABLE_NAME, nullif(current_setting('app.tenant_id', true), ''),
          nextval('collection_tile_version_seq'), now())
  ON CONFLICT (table_name) DO UPDATE
    SET version = EXCLUDED.version, tenant_id = EXCLUDED.tenant_id, updated_at = EXCLUDED.updated_at;
  RETURN NULL;
END
$fn$
"""


def bump_tile_version(session: Session, table_name: str) -> None:
    """Invalide le cache de tuiles de la table (re-DDL, changement de grants) : nouvelle version."""
    session.execute(
        text(
            "INSERT INTO collection_tile_versions (table_name, version, updated_at) "
            "VALUES (:t, nextval('collection_tile_version_seq'), now()) "
            "ON CONFLICT (table_name) DO UPDATE SET version = EXCLUDED.version, "
            "updated_at = EXCLUDED.updated_at"
        ),
        {"t": table_name},
    )


def ensure_tile_version_trigger(session: Session, table_name: str) -> None:
    """GEO-06 : pose (idempotent) le trigger statement-level qui versionne les données de la table.
    ponytail: une ligne de version par table, verrouillée jusqu'au commit de l'écrivain : deux
    transactions qui écrivent la même collection se sérialisent sur cette ligne (import long +
    édition concurrente = l'édition attend). Passer à un journal append-only si ça se voit."""
    if session.get_bind().dialect.name != "postgresql":
        return
    session.execute(text("SELECT pg_advisory_xact_lock(hashtext('app_tile_version_fn'))"))
    session.execute(text(_TILE_VERSION_FUNCTION_SQL))
    t = _qi(session, table_name)
    session.execute(text(f"DROP TRIGGER IF EXISTS gs_tile_version ON public.{t}"))
    session.execute(
        text(
            f"CREATE TRIGGER gs_tile_version AFTER INSERT OR UPDATE OR DELETE OR TRUNCATE "
            f"ON public.{t} FOR EACH STATEMENT EXECUTE FUNCTION app_bump_tile_version()"
        )
    )
    bump_tile_version(session, table_name)
```

Dans `apply_collection_ddl`, après `sync_masked_role_grants(...)` : `ensure_tile_version_trigger(session, table_name)`.

- [ ] **Step 5 : migration** — `core/alembic/versions/0280_collection_tile_versions.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""collection_tile_versions : version de données par table de collection (GEO-06)

Revision ID: 0280
Revises: <révision notée au Step 0>
Create Date: 2026-12-06
"""

import sqlalchemy as sa
from sqlalchemy.schema import CreateSequence, DropSequence, Sequence

from alembic import op

revision = "0280"
down_revision = "<révision notée au Step 0>"
branch_labels = None
depends_on = None

_FN = """
CREATE OR REPLACE FUNCTION app_bump_tile_version() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $fn$
BEGIN
  INSERT INTO collection_tile_versions (table_name, tenant_id, version, updated_at)
  VALUES (TG_TABLE_NAME, nullif(current_setting('app.tenant_id', true), ''),
          nextval('collection_tile_version_seq'), now())
  ON CONFLICT (table_name) DO UPDATE
    SET version = EXCLUDED.version, tenant_id = EXCLUDED.tenant_id, updated_at = EXCLUDED.updated_at;
  RETURN NULL;
END
$fn$
"""


def _collection_tables(conn) -> list[str]:
    return [r[0] for r in conn.execute(sa.text(
        "SELECT DISTINCT c.table_name FROM collections c "
        "JOIN pg_tables p ON p.schemaname = 'public' AND p.tablename = c.table_name"
    ))]


def upgrade() -> None:
    op.execute(CreateSequence(Sequence("collection_tile_version_seq")))
    op.create_table(
        "collection_tile_versions",
        sa.Column("table_name", sa.String(), primary_key=True),
        sa.Column("tenant_id", sa.String(), nullable=True),
        sa.Column("version", sa.BigInteger(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
    )
    op.execute(_FN)
    conn = op.get_bind()
    q = conn.dialect.identifier_preparer.quote
    for t in _collection_tables(conn):
        op.execute(
            f"CREATE TRIGGER gs_tile_version AFTER INSERT OR UPDATE OR DELETE OR TRUNCATE "
            f"ON public.{q(t)} FOR EACH STATEMENT EXECUTE FUNCTION app_bump_tile_version()"
        )
        conn.execute(sa.text(
            "INSERT INTO collection_tile_versions (table_name, version, updated_at) "
            "VALUES (:t, nextval('collection_tile_version_seq'), now())"), {"t": t})


def downgrade() -> None:
    conn = op.get_bind()
    q = conn.dialect.identifier_preparer.quote
    for t in _collection_tables(conn):
        op.execute(f"DROP TRIGGER IF EXISTS gs_tile_version ON public.{q(t)}")
    op.execute("DROP FUNCTION IF EXISTS app_bump_tile_version()")
    op.drop_table("collection_tile_versions")
    op.execute(DropSequence(Sequence("collection_tile_version_seq")))
```

- [ ] **Step 6 : test de migration sur base peuplée** — `core/tests/test_migration_0280_0281.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""0280/0281 sur base PEUPLÉE, dans les deux sens (piège n°8)."""

import pytest
import sqlalchemy as sa

from alembic import command
from tests.test_migrations_p09 import _cfg, _scalar
from tests.test_migrations_p09 import throwaway_database_url as _throwaway

pytestmark = pytest.mark.postgis
throwaway_database_url = _throwaway
BEFORE = "<révision notée au Step 0>"


def _seed(url):
    eng = sa.create_engine(url)
    with eng.begin() as conn:
        conn.execute(sa.text("INSERT INTO tenants (id, slug, name, created_at) VALUES ('t1','t1','T',now())"))
        conn.execute(sa.text(
            "INSERT INTO users (id, tenant_id, oidc_sub, username, created_at, updated_at) "
            "VALUES ('u1','t1','s','alice',now(),now())"))
        conn.execute(sa.text("CREATE TABLE mig_pts (id serial PRIMARY KEY, tenant_id text, n int)"))
        conn.execute(sa.text("INSERT INTO mig_pts (tenant_id, n) VALUES ('t1', 1), ('t1', 2)"))
        conn.execute(sa.text(
            "INSERT INTO collections (id, tenant_id, owner_id, table_name, title, pk_column, created_at, updated_at) "
            "VALUES ('mig_pts','t1','u1','mig_pts','Pts','id',now(),now())"))
    eng.dispose()


def test_0280_on_populated_base_both_ways(throwaway_database_url):
    url = throwaway_database_url
    command.upgrade(_cfg(), BEFORE)
    _seed(url)
    command.upgrade(_cfg(), "0280")
    v1 = _scalar(url, "SELECT version FROM collection_tile_versions WHERE table_name='mig_pts'")
    assert v1 is not None
    eng = sa.create_engine(url)
    with eng.begin() as conn:
        conn.execute(sa.text("UPDATE mig_pts SET n = n + 1"))
    eng.dispose()
    assert _scalar(url, "SELECT version FROM collection_tile_versions WHERE table_name='mig_pts'") > v1
    command.downgrade(_cfg(), BEFORE)
    assert _scalar(url, "SELECT count(*) FROM pg_trigger WHERE tgname='gs_tile_version'") == 0
    assert _scalar(url, "SELECT count(*) FROM mig_pts") == 2
    command.upgrade(_cfg(), "0280")
    assert _scalar(url, "SELECT count(*) FROM pg_trigger WHERE tgname='gs_tile_version'") == 1
```

Avant d'écrire `_seed`, relire les colonnes `NOT NULL` sans défaut de `collections` à la révision
`BEFORE` (`\d collections` sur la base jetable) et compléter l'INSERT si besoin.

- [ ] **Step 7 : vert** — `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_std uv run pytest tests/test_tile_versions_postgis.py tests/test_migration_0280_0281.py tests/test_features_tiles_postgis.py tests/test_models_vs_migrations.py -q --basetemp=$SCRATCH/pt-std`
(le nom exact du comparateur modèle↔Alembic : `ls core/tests | grep -i "alembic\|model"` ; le prendre).
Attendu : PASS. Le conteneur `gs-v1-test` n'est pas suivi par Alembic : si un test échoue en
`UndefinedTable`, recréer la base du couloir (plan maître § 3), pas de correctif de code.

- [ ] **Step 8 : commit**

```bash
git add core/app/collections/models.py core/app/collections/ddl.py core/alembic/versions/0280_collection_tile_versions.py \
  core/tests/test_tile_versions_postgis.py core/tests/test_migration_0280_0281.py
git commit -m "feat(collections): version de données par table, trigger statement-level (GEO-06, migration 0280)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 10 : cache de tuiles — clé de visibilité et magasin borné

**Constats :** GEO-06, AUD-056 (côté MVT), AUD-099 (cadrage : « la clé doit inclure le rôle effectif
et les limites géographiques, sinon fuite entre `rls_scope` »).

**Conception de la clé (le cœur de la tâche) :** les octets d'une tuile sont déterminés par :

| Facteur | Source dans `get_collection_tile` | Dans la clé |
|---|---|---|
| tenant (policy `tenant_isolation`) | `col.tenant_id` | oui |
| données | `collection_tile_versions.version` lue **avant** la requête de tuile | oui |
| rôle `gis_rls` vs `gis_rls_masked` (GAP-22) | `masked` après `unmask_for_owner` | oui |
| colonnes projetées (masquage, schéma, `list`) | `info.columns` après `hide_sensitive_columns` | oui (nom + type) |
| géométrie / SRID / PK | `info.geometry_column`, `geometry_type`, `srid`, `pk_column` | oui |
| limites géographiques (policy `geo_limit_*`, `geo_source`) | **`rls.keywords["geo_limits"]`** = ce que le scope appliquera | oui, entrée de la table |
| tuile et binning | `z, x, y, bin, stat, field, bins` | oui |
| décision d'agrégation, plafond | `core_tile_agg_max_zoom`, `MAX_TILE_FEATURES` | oui |
| nom de couche MVT | `col.id` | oui |

L'utilisateur lui-même n'est **pas** dans la clé : deux appelants aux facteurs égaux voient les mêmes
octets (c'est ce qui rend le cache utile). L'autorisation (`get_collection_for_read`, 404/403) a lieu
**avant** toute lecture du cache. Fail-closed : un scope RLS qui n'expose pas ses limites
(`rls` sans `.keywords["geo_limits"]`) ou une version absente → cache contourné.

**Files :**
- Create : `core/app/features/tile_cache.py`, `core/tests/test_tile_cache.py`
- Modify : `core/app/settings.py` (champ `core_tile_cache_bytes`)
- Modify : `.env.example` (après le bloc `CORE_TILE_AGG_MAX_ZOOM`), `docker-compose.yml` (service `core`, après `CORE_TILE_AGG_MAX_ZOOM`), `deploy/helm/geostudio/values.yaml` (après `CORE_TILE_AGG_MAX_ZOOM`)

**Interfaces :**
- Produit (`app.features.tile_cache`) : `CachedTile(content: bytes, aggregated: bool, truncated: bool)` ;
  `scope_geo_limits(rls) -> tuple[bool, Mapping[str, list] | None]` ;
  `tile_cache_key(*, tenant_id: str, collection_id: str, version: int, masked: bool, info: TableInfo, geo_limits: Mapping[str, list] | None, z: int, x: int, y: int, bin: str | None, stat: str, field: str | None, bins: int, agg_max_zoom: int, max_features: int) -> str` ;
  `data_version(session, table_name: str) -> int | None` ; `enabled() -> bool` ; `get(key: str) -> CachedTile | None` ;
  `put(key: str, tile: CachedTile) -> None` ; `clear() -> None`.
- Produit (`Settings`) : `core_tile_cache_bytes: int = 67108864` (≥ 0 ; 0 désactive).

- [ ] **Step 1 : tests rouges** — `core/tests/test_tile_cache.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""GEO-06 : la clé du cache de tuiles couvre TOUT ce qui détermine les octets visibles."""

import functools

import pytest

from app.collections.introspection import ColumnInfo, TableInfo
from app.features import tile_cache as tc

INFO = TableInfo(
    table_name="t", pk_column="id", geometry_column="geom", geometry_type="Point", srid=4326,
    columns=[ColumnInfo(name="id", type="integer", required=False),
             ColumnInfo(name="salary", type="integer", required=False)],
)
MASKED_INFO = TableInfo(**{**INFO.__dict__, "columns": INFO.columns[:1]})
BASE = dict(tenant_id="t1", collection_id="c", version=7, masked=False, info=INFO, geo_limits=None,
            z=5, x=16, y=11, bin=None, stat="count", field=None, bins=16, agg_max_zoom=7,
            max_features=5000)


def key(**over):
    return tc.tile_cache_key(**{**BASE, **over})


@pytest.mark.parametrize("over", [
    {"tenant_id": "t2"},
    {"version": 8},
    {"masked": True},
    {"info": MASKED_INFO},
    {"geo_limits": {"t": [{"type": "Polygon", "coordinates": [[[0, 0], [1, 0], [1, 1], [0, 0]]]}]}},
    {"geo_limits": {"t": []}},  # anonyme sur collection limitée : rien de visible
    {"z": 6}, {"x": 17}, {"y": 12},
    {"bin": "hex"}, {"stat": "sum", "field": "salary"}, {"bins": 32},
    {"agg_max_zoom": 0}, {"max_features": 100},
    {"collection_id": "c2"},
])
def test_each_visibility_factor_changes_the_key(over):
    assert key(**over) != key()


def test_limits_on_another_table_do_not_change_the_key():
    assert key(geo_limits={"other": [{"type": "Point", "coordinates": [0, 0]}]}) == key()
    assert key(geo_limits={}) == key()


def test_scope_geo_limits_reads_the_partial_and_fails_closed_otherwise():
    def scope(session, tenant_id, *, masked=False, geo_limits=None):
        yield

    limits = {"t": []}
    assert tc.scope_geo_limits(functools.partial(scope, geo_limits=limits)) == (True, limits)
    assert tc.scope_geo_limits(functools.partial(scope, geo_limits=None)) == (True, None)
    assert tc.scope_geo_limits(scope) == (False, None)  # scope inconnu : cache contourné


def test_store_is_bounded_in_bytes_and_lru(monkeypatch):
    monkeypatch.setenv("CORE_TILE_CACHE_BYTES", "10")
    tc.clear()
    tc.put("a", tc.CachedTile(b"12345", False, False))
    tc.put("b", tc.CachedTile(b"12345", False, False))
    assert tc.get("a") is not None  # a devient le plus récent
    tc.put("c", tc.CachedTile(b"12345", False, False))
    assert tc.get("b") is None and tc.get("a") is not None and tc.get("c") is not None
    tc.put("big", tc.CachedTile(b"x" * 11, False, False))
    assert tc.get("big") is None  # plus gros que le budget : jamais stocké


def test_zero_budget_disables(monkeypatch):
    monkeypatch.setenv("CORE_TILE_CACHE_BYTES", "0")
    tc.clear()
    assert not tc.enabled()
    tc.put("a", tc.CachedTile(b"1", False, False))
    assert tc.get("a") is None
```

(Le `conftest` du couloir CORE réinitialise `get_settings()` entre tests ; sinon appeler
`reset_settings()` après chaque `setenv`.)

- [ ] **Step 2 : constater l'échec** — `cd core && uv run pytest tests/test_tile_cache.py -q --basetemp=$SCRATCH/pt-std` → `ImportError`.

- [ ] **Step 3 : Settings** — dans `core/app/settings.py`, classe `Settings`, à côté de `core_tile_agg_max_zoom` :

```python
    # GEO-06 : budget (octets) du cache de tuiles MVT en mémoire de processus ; 0 = désactivé.
    core_tile_cache_bytes: NonNegativeInt = 64 * 1024 * 1024
```

(`NonNegativeInt` de pydantic ; si `Settings` utilise une autre convention de bornes, la suivre.)

`.env.example`, après `# CORE_TILE_AGG_MAX_ZOOM=7` :

```bash

# GEO-06 : cache serveur des tuiles vectorielles (mémoire de chaque processus core, en octets).
# Clé = tenant + version des données + rôle masqué + colonnes + limites géographiques + tuile :
# jamais partagé entre deux visibilités différentes. 0 désactive.
# CORE_TILE_CACHE_BYTES=67108864
```

`docker-compose.yml`, service `core`, après `CORE_TILE_AGG_MAX_ZOOM: …` :
`      CORE_TILE_CACHE_BYTES: ${CORE_TILE_CACHE_BYTES:-67108864}` ;
`deploy/helm/geostudio/values.yaml`, après `CORE_TILE_AGG_MAX_ZOOM: "7"` : `  CORE_TILE_CACHE_BYTES: "67108864"`.

- [ ] **Step 4 : `core/app/features/tile_cache.py`**

```python
# SPDX-License-Identifier: Apache-2.0
"""Cache serveur des tuiles MVT (GEO-06).

Clé = hash de TOUT ce qui détermine les octets visibles (tenant, version des données, rôle
masqué GAP-22, colonnes projetées, limites géographiques appliquées par le scope RLS, tuile,
binning, réglages d'agrégation). L'utilisateur n'y est pas : deux appelants aux facteurs égaux
voient les mêmes octets. La route consulte le cache APRÈS l'autorisation de la collection.
Fail-closed : scope RLS dont on ne sait pas lire les limites, ou version absente => pas de cache.

ponytail: mémoire par processus, LRU bornée en octets (même patron que app.tile_proxy) ; cache
partagé (Redis/S3) seulement si plusieurs réplicas doivent mutualiser (HA post-1.0, D1)."""

import hashlib
import json
import threading
from collections import OrderedDict
from collections.abc import Mapping
from dataclasses import dataclass

from sqlalchemy import text

from app.collections.introspection import TableInfo
from app.settings import get_settings

KEY_SCHEMA = 1  # à incrémenter si la sémantique de la clé change


@dataclass(frozen=True)
class CachedTile:
    content: bytes  # b"" = 204
    aggregated: bool
    truncated: bool


_LOCK = threading.Lock()
_CACHE: "OrderedDict[str, CachedTile]" = OrderedDict()
_bytes = 0


def _budget() -> int:
    return get_settings().core_tile_cache_bytes


def enabled() -> bool:
    return _budget() > 0


def scope_geo_limits(rls) -> tuple[bool, Mapping[str, list] | None]:
    """Limites que le scope RLS de la requête APPLIQUERA (get_rls_scope = functools.partial(
    rls_scope, geo_limits=...)). Lire la même valeur que celle qui filtre garantit que la clé ne
    peut pas diverger de la visibilité réelle. Scope sans ce mot-clé : (False, None)."""
    kw = getattr(rls, "keywords", None)
    if not isinstance(kw, dict) or "geo_limits" not in kw:
        return False, None
    return True, kw["geo_limits"]


def tile_cache_key(
    *,
    tenant_id: str,
    collection_id: str,
    version: int,
    masked: bool,
    info: TableInfo,
    geo_limits: Mapping[str, list] | None,
    z: int,
    x: int,
    y: int,
    bin: str | None,  # noqa: A002
    stat: str,
    field: str | None,
    bins: int,
    agg_max_zoom: int,
    max_features: int,
) -> str:
    payload = {
        "schema": KEY_SCHEMA,
        "tenant": tenant_id,
        "table": info.table_name,
        "collection": collection_id,
        "data": version,
        "masked": masked,
        "columns": [[c.name, c.type] for c in info.columns],
        "geom": [info.geometry_column, info.geometry_type, info.srid, info.pk_column],
        # Seule l'entrée de CETTE table compte ; [] (anonyme sur collection limitée) != absent.
        "geo_limit": (geo_limits or {}).get(info.table_name),
        "tile": [z, x, y],
        "bin": [bin, stat, field, bins],
        "agg": [agg_max_zoom, max_features],
    }
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(raw.encode()).hexdigest()


def data_version(session, table_name: str) -> int | None:
    row = session.execute(
        text("SELECT version FROM collection_tile_versions WHERE table_name = :t"),
        {"t": table_name},
    ).first()
    return int(row[0]) if row is not None else None


def get(key: str) -> CachedTile | None:
    if not enabled():
        return None
    with _LOCK:
        hit = _CACHE.get(key)
        if hit is not None:
            _CACHE.move_to_end(key)
        return hit


def put(key: str, tile: CachedTile) -> None:
    global _bytes
    budget = _budget()
    size = len(tile.content)
    if budget <= 0 or size > budget:
        return
    with _LOCK:
        old = _CACHE.pop(key, None)
        if old is not None:
            _bytes -= len(old.content)
        _CACHE[key] = tile
        _bytes += size
        while _bytes > budget and _CACHE:
            _, dropped = _CACHE.popitem(last=False)
            _bytes -= len(dropped.content)


def clear() -> None:
    global _bytes
    with _LOCK:
        _CACHE.clear()
        _bytes = 0
```

- [ ] **Step 5 : vert** — `cd core && uv run pytest tests/test_tile_cache.py tests/test_settings.py tests/test_deployability.py -q --basetemp=$SCRATCH/pt-std` → PASS
(`test_deployability` : la nouvelle substitution du compose est documentée dans `.env.example`).

- [ ] **Step 6 : falsification** — retirer temporairement `"masked": masked,` du payload : le cas
`{"masked": True}` doit échouer ; idem `"geo_limit"`. Rétablir.

- [ ] **Step 7 : commit**

```bash
git add core/app/features/tile_cache.py core/tests/test_tile_cache.py core/app/settings.py \
  .env.example docker-compose.yml deploy/helm/geostudio/values.yaml
git commit -m "feat(tuiles): cache MVT à clé de visibilité (tenant, version, masquage, limites) (GEO-06)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 11 : cache branché sur la route des tuiles — tests de fuite sur PostGIS réel

**Constats :** GEO-06 (fin), AUD-056 (MVT).

**Files :**
- Modify : `core/app/features/tiles.py` (`get_collection_tile`, nouvelle fonction `_tile_response`)
- Create : `core/tests/test_features_tiles_cache_postgis.py`
- Modify : `core/tests/test_features_tiles_cache.py` (test d'ordre version → tuile)

**Interfaces :**
- Consomme : tâche 10 (`tile_cache.*`), tâche 9 (version).
- Produit : en-tête `X-Tile-Cache: hit | miss | bypass` sur toute réponse de tuile (200/204/304).
  Délégation OGC Tiles (`ows/routes.py:372-400`) : **aucune modification** — la clé lit les limites
  sur `rls`, qu'elle transmet déjà (jumelle couverte par construction ; test dédié).

- [ ] **Step 1 : tests rouges** — `core/tests/test_features_tiles_cache_postgis.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""GEO-06 : le cache de tuiles ne sert jamais une tuile d'une autre visibilité (PostGIS réel)."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app import db
from app.auth.dependency import get_current_user, get_current_user_optional
from app.collections import repository as collections_repo
from app.collections.ddl import apply_collection_ddl, ensure_geo_limit_policy
from app.configs.geo_limits_dep import get_request_geo_limits
from app.db import Base, make_session_factory, request_scoped_session
from app.features import tile_cache
from app.main import create_app
from app.tenants.repository import get_or_create_default_tenant
from app.users.repository import get_or_create_user

pytestmark = pytest.mark.postgis
T = "cache_demo_pts"  # sans « salary » (le nom de couche apparaît dans le protobuf)
TILE = f"/v1/collections/{T}/tiles/0/0/0.mvt"


@pytest.fixture(autouse=True)
def _cache_on(monkeypatch):
    monkeypatch.setenv("CORE_TILE_AGG_MAX_ZOOM", "0")
    monkeypatch.setenv("CORE_TILE_CACHE_BYTES", str(8 * 1024 * 1024))
    tile_cache.clear()
    yield
    tile_cache.clear()


@pytest.fixture()
def stack(pg_engine):
    Base.metadata.create_all(pg_engine)
    with pg_engine.begin() as conn:
        conn.execute(text(f"DROP TABLE IF EXISTS {T}"))
        conn.execute(text(f"CREATE TABLE {T} (id serial PRIMARY KEY, titre text NOT NULL, "
                          "salary integer, geom geometry(Point, 4326))"))
    Session = make_session_factory(pg_engine)
    with Session() as s:
        tenant = get_or_create_default_tenant(s)
        admin = get_or_create_user(s, tenant_id=tenant.id, oidc_sub="cache-admin", username="cache-admin",
                                   email=None, first_name="", last_name="", bootstrap_admin=True)
        regular = get_or_create_user(s, tenant_id=tenant.id, oidc_sub="cache-reg", username="cache-reg",
                                     email=None, first_name="", last_name="")
        s.commit()
        apply_collection_ddl(s, T)
        ensure_geo_limit_policy(s, T)
        collections_repo.create_collection(
            s, tenant_id=tenant.id, owner_id=admin.id, table_name=T, title="Cache", description="",
            is_public=True, pk_column="id", geometry_column="geom", geometry_type="Point", srid=4326)
        s.execute(text(f"INSERT INTO {T} (tenant_id, titre, salary, geom) VALUES "
                       "(:t, 'paris', 5000, ST_SetSRID(ST_MakePoint(2.35, 48.85), 4326)), "
                       "(:t, 'rio', 7000, ST_SetSRID(ST_MakePoint(-43.2, -22.9), 4326))"),
                  {"t": tenant.id})
        s.commit()
    app = create_app()

    def override_session():
        with request_scoped_session(Session) as session:
            yield session

    app.dependency_overrides[db.get_session] = override_session
    who = {"u": admin}
    app.dependency_overrides[get_current_user] = lambda: who["u"]
    app.dependency_overrides[get_current_user_optional] = lambda: who["u"]
    client = TestClient(app)
    assert client.patch(f"/v1/collections/{T}", json={"sensitiveFields": ["salary"]}).status_code == 200
    yield client, app, who, admin, regular
    with pg_engine.begin() as conn:
        conn.execute(text(f"DROP TABLE IF EXISTS {T}"))
        conn.execute(text("TRUNCATE collection_shares, collections, audit_log, users, tenants CASCADE"))
        conn.execute(text("DELETE FROM collection_tile_versions WHERE table_name = :t"), {"t": T})


def test_second_identical_request_is_a_hit_with_the_same_bytes(stack):
    client, *_ = stack
    a, b = client.get(TILE), client.get(TILE)
    assert a.headers["x-tile-cache"] == "miss" and b.headers["x-tile-cache"] == "hit"
    assert a.content == b.content and a.headers["etag"] == b.headers["etag"]


def test_a_write_invalidates(stack):
    client, *_ = stack
    before = client.get(TILE).content
    r = client.post(f"/v1/collections/{T}/items", json={
        "type": "Feature", "properties": {"titre": "tokyo"},
        "geometry": {"type": "Point", "coordinates": [139.7, 35.7]}})
    assert r.status_code == 201, r.text
    after = client.get(TILE)
    assert after.headers["x-tile-cache"] == "miss" and after.content != before


def test_masked_reader_never_gets_the_unmasked_tile_cached_by_an_admin(stack):
    client, _app, who, admin, regular = stack
    assert b"salary" in client.get(TILE).content  # admin d'abord : tuile non masquée en cache
    who["u"] = regular
    for _ in range(2):
        r = client.get(TILE)
        assert r.status_code == 200 and b"salary" not in r.content and b"titre" in r.content
    who["u"] = admin
    assert b"salary" in client.get(TILE).content


def test_geo_limited_reader_never_gets_the_unlimited_tile(stack):
    client, app, who, _admin, regular = stack
    who["u"] = regular
    full = client.get(TILE)
    assert full.status_code == 200
    box = {"type": "Polygon", "coordinates": [[[0, 40], [10, 40], [10, 55], [0, 55], [0, 40]]]}
    app.dependency_overrides[get_request_geo_limits] = lambda: {T: [box]}
    limited = client.get(TILE)
    assert limited.headers["x-tile-cache"] == "miss"
    assert limited.content != full.content and b"paris" in limited.content and b"rio" not in limited.content
    app.dependency_overrides[get_request_geo_limits] = lambda: {}
    assert client.get(TILE).content == full.content


def test_ogc_tiles_delegation_shares_the_same_visibility_key(stack, monkeypatch):
    monkeypatch.setenv("CORE_OWS_ENABLED", "true")
    client, app, who, _admin, regular = stack
    assert client.patch(f"/v1/collections/{T}", json={"owsEnabled": True}).status_code == 200
    who["u"] = regular
    box = {"type": "Polygon", "coordinates": [[[0, 40], [10, 40], [10, 55], [0, 55], [0, 40]]]}
    app.dependency_overrides[get_request_geo_limits] = lambda: {T: [box]}
    ogc = client.get(f"/v1/collections/{T}/tiles/WebMercatorQuad/0/0/0")
    assert ogc.status_code == 200 and b"rio" not in ogc.content and b"salary" not in ogc.content
```

`test_ogc_tiles_delegation…` exige que les routes OWS soient montées : `create_app()` lit
`CORE_OWS_ENABLED` à la création ; si le fixture crée l'app avant le `setenv`, créer une app dédiée dans
ce test (même corps que le fixture). La forme exacte des limites (`[geojson]`) est celle de
`tests/test_raster_routes.py::test_tile_and_zonal_refused_403_under_geo_limit` ; la vérifier contre
`app_geo_limit` (`collections/ddl.py`, `_GEO_LIMIT_FUNCTION_SQL`) avant d'exécuter.

Dans `core/tests/test_features_tiles_cache.py`, ajouter le test d'ordre (version lue **avant** la tuile) :

```python
def test_version_is_read_before_the_tile_sql_and_a_hit_runs_no_tile_sql(monkeypatch):
    import functools

    from app.features import tile_cache

    monkeypatch.setenv("CORE_TILE_CACHE_BYTES", "1048576")
    tile_cache.clear()

    class _Session(_RecordingSession):
        def execute(self, statement, params=None):
            self.calls.append((str(statement), params))
            if "collection_tile_versions" in str(statement):
                return SimpleNamespace(first=lambda: (7,))
            return SimpleNamespace(first=lambda: (b"\x1a\x02", 1), scalar=lambda: 0)

    @contextmanager
    def scope(session, tenant_id, *, masked=False, geo_limits=None):
        yield

    client, session = _tile_client(monkeypatch, session=_Session(),
                                   rls=functools.partial(scope, geo_limits={}))
    client.get("/v1/collections/employees/tiles/3/1/2.mvt")
    sqls = [s for s, _ in session.calls]
    v = next(i for i, s in enumerate(sqls) if "collection_tile_versions" in s)
    t = next(i for i, s in enumerate(sqls) if "ST_AsMVT" in s)
    assert v < t
    session.calls.clear()
    r = client.get("/v1/collections/employees/tiles/3/1/2.mvt")
    assert r.headers["x-tile-cache"] == "hit"
    assert not any("ST_AsMVT" in s for s, _ in session.calls)
```

Adapter `_tile_client(monkeypatch)` (même fichier) pour accepter `session=` et `rls=` optionnels
(défauts = valeurs actuelles), sans changer les tests existants.

- [ ] **Step 2 : constater l'échec** — `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_std uv run pytest tests/test_features_tiles_cache_postgis.py tests/test_features_tiles_cache.py -q --basetemp=$SCRATCH/pt-std` → FAIL (`KeyError: 'x-tile-cache'`).

- [ ] **Step 3 : implémentation** — `core/app/features/tiles.py` (import : `from app.features import tile_cache`).

Extraire la fin de la route en :

```python
def _tile_response(request: Request, col, user, guest, tile: tile_cache.CachedTile, cache: str) -> Response:
    if not tile.content:
        return Response(status_code=204, headers={"X-Tile-Cache": cache})
    # Réponse dépendante de l'identité (colonnes sensibles, RLS) : cache HTTP partagé seulement
    # pour l'anonyme (c01-007).
    visibility = "public" if col.is_public and user is None and guest is None else "private"
    # REV-283b : même empreinte pour mêmes octets ; le mode agrégé est salé dans l'empreinte.
    digest = hashlib.sha256((b"agg:" if tile.aggregated else b"") + tile.content)
    etag = '"' + digest.hexdigest()[:32] + '"'
    headers = {"Cache-Control": f"{visibility}, max-age=300", "Vary": "Authorization",
               "ETag": etag, "X-Tile-Cache": cache}
    if _etag_matches(request.headers.get("if-none-match"), etag):
        return Response(status_code=304, headers=headers)
    if tile.aggregated:
        headers["X-Tile-Aggregated"] = "true"
    elif tile.truncated:
        headers["X-Tile-Truncated"] = "true"
    return Response(content=tile.content, media_type=MVT_MEDIA_TYPE, headers=headers)
```

Dans `get_collection_tile`, juste après le calcul de `bin_field` et **avant** `quote = …` :

```python
    # GEO-06 : consulté APRÈS l'autorisation (get_collection_for_read ci-dessus) et le verdict de
    # masquage ; la version est lue AVANT la requête de tuile (READ COMMITTED : la tuile voit des
    # données au moins aussi récentes que la version de sa clé, jamais plus anciennes).
    cache_key: str | None = None
    known, scope_limits = tile_cache.scope_geo_limits(rls)
    if known and tile_cache.enabled():
        version = tile_cache.data_version(session, info.table_name)
        if version is not None:
            cache_key = tile_cache.tile_cache_key(
                tenant_id=col.tenant_id, collection_id=col.id, version=version, masked=masked,
                info=info, geo_limits=scope_limits, z=z, x=x, y=y, bin=bin, stat=stat,
                field=bin_field, bins=bins, agg_max_zoom=tile_agg_max_zoom(),
                max_features=MAX_TILE_FEATURES,
            )
            hit = tile_cache.get(cache_key)
            if hit is not None:
                return _tile_response(request, col, user, guest, hit, "hit")
```

Remplacer la fin (depuis `if row is None or not row[0]:`) par :

```python
    content = bytes(row[0]) if row is not None and row[0] else b""
    feature_count = row[1] if row is not None else 0
    tile = tile_cache.CachedTile(
        content=content, aggregated=aggregated,
        truncated=not aggregated and feature_count > MAX_TILE_FEATURES,
    )
    if cache_key is not None:
        tile_cache.put(cache_key, tile)
    return _tile_response(request, col, user, guest, tile, "miss" if cache_key else "bypass")
```

La réponse 503 (`query_canceled`) reste un `return` direct, **jamais** mise en cache.

- [ ] **Step 4 : vert** — `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_std uv run pytest tests/test_features_tiles_cache_postgis.py tests/test_features_tiles_cache.py tests/test_features_tiles.py tests/test_features_tiles_postgis.py tests/test_features_tiles_agg_points_postgis.py tests/test_features_tiles_bin_postgis.py tests/test_features_tiles_guest_access_postgis.py tests/test_oracle_tiles_postgis.py tests/test_ows_wfs.py -q --basetemp=$SCRATCH/pt-std`
Attendu : PASS (l'oracle DATA reste vert ; les tests historiques qui enchaînent écriture puis tuile
passent parce que l'écriture change la version).

- [ ] **Step 5 : falsification** — (a) dans `tiles.py`, passer `masked=False` en dur dans
`tile_cache_key(...)` : `test_masked_reader_never_gets…` doit échouer ; (b) passer `geo_limits=None` :
`test_geo_limited_reader…` doit échouer. Rétablir, relancer : PASS.

- [ ] **Step 6 : commit**

```bash
git add core/app/features/tiles.py core/tests/test_features_tiles_cache_postgis.py core/tests/test_features_tiles_cache.py
git commit -m "feat(tuiles): cache serveur des MVT après autorisation, tests de fuite masquage et limites (GEO-06)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 12 : index d'attribut déclaratifs — modèle, migration 0281, routes (spec 0181)

**Constats :** GEO-08 (spec `docs/archive/v0/superpowers/specs/2026-10-19-couloir-c4-reliquats-specs-courtes.md:31-38`),
partie « index d'attribut » de GEO-06/07 dans la feuille de route.

**Files :**
- Modify : `core/app/collections/models.py` (modèle `CollectionIndex`)
- Create : `core/alembic/versions/0281_collection_indexes.py`, `core/app/collections/indexes_routes.py`, `core/tests/test_collection_indexes_routes.py`
- Modify : `core/app/main.py` (montage du routeur, à côté de `geo_limits_routes`), `core/tests/test_migration_0280_0281.py`, `docs/revue/inventaire-fonctionnalites.jsonl`

**Interfaces :**
- Produit : table `collection_indexes(id, tenant_id, collection_id → collections.id ON DELETE CASCADE, field, kind, index_name, status, error, created_by, created_at, updated_at)`, unique `(tenant_id, collection_id, field, kind)` ;
  `GET /v1/collections/{collection_id}/indexes` → `{"indexes": [IndexRead]}` ;
  `POST /v1/collections/{collection_id}/indexes` body `{"field": str, "kind": "btree"|"trgm"}` → 202 `IndexRead` ;
  `DELETE /v1/collections/{collection_id}/indexes/{index_id}` → 202 `IndexRead` (statut `dropping`) ;
  `IndexRead = {id, field, kind, status: "pending"|"building"|"ready"|"failed"|"dropping", error: str | None, createdAt: str}` ;
  `index_name(table_name: str, field: str, kind: str) -> str` (`gsx_` + 20 hex, ≤ 63 octets) ;
  `get_index_task_deferrer() -> Callable[[str, str, str], None]` (`action`, `index_id`, `tenant_id`), overridable ;
  `MAX_INDEXES_PER_COLLECTION = 8`. Garde : `admin.collections.manage`. Audit : `collection.index_create`, `collection.index_delete`.

- [ ] **Step 1 : tests rouges** — `core/tests/test_collection_indexes_routes.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""Spec 0181 / GEO-08 : index d'attribut déclaratifs, sous admin.collections.manage."""

import pytest

from app.collections import indexes_routes
from tests.test_ogc_discovery import _as, _register, env  # noqa: F401  (fixture, collection `incidents`)


@pytest.fixture()
def deferred(env):  # noqa: F811
    app, *_ = env
    calls: list = []
    app.dependency_overrides[indexes_routes.get_index_task_deferrer] = lambda: (
        lambda action, index_id, tenant_id: calls.append((action, index_id))
    )
    return calls


def test_create_list_and_delete_an_index(env, deferred):  # noqa: F811
    app, client, admin, _regular, _repo = env
    _register(app, client, admin)
    _as(app, admin)
    r = client.post("/v1/collections/incidents/indexes", json={"field": "titre", "kind": "trgm"})
    assert r.status_code == 202, r.text
    idx = r.json()
    assert idx["status"] == "pending" and deferred == [("build", idx["id"])]
    listed = client.get("/v1/collections/incidents/indexes").json()["indexes"]
    assert [i["field"] for i in listed] == ["titre"]
    d = client.delete(f"/v1/collections/incidents/indexes/{idx['id']}")
    assert d.status_code == 202 and d.json()["status"] == "dropping"
    assert deferred[-1] == ("drop", idx["id"])


def test_unknown_field_trgm_on_non_text_and_duplicate_are_refused(env, deferred):  # noqa: F811
    app, client, admin, _regular, _repo = env
    _register(app, client, admin)
    _as(app, admin)
    assert client.post("/v1/collections/incidents/indexes", json={"field": "nope"}).status_code == 422
    assert client.post("/v1/collections/incidents/indexes", json={"field": "tenant_id"}).status_code == 422
    assert client.post("/v1/collections/incidents/indexes", json={"field": "titre"}).status_code == 202
    assert client.post("/v1/collections/incidents/indexes", json={"field": "titre"}).status_code == 409


def test_cap_of_eight_indexes(env, deferred, monkeypatch):  # noqa: F811
    app, client, admin, _regular, _repo = env
    _register(app, client, admin)
    _as(app, admin)
    monkeypatch.setattr(indexes_routes, "MAX_INDEXES_PER_COLLECTION", 1)
    assert client.post("/v1/collections/incidents/indexes", json={"field": "titre"}).status_code == 202
    r = client.post("/v1/collections/incidents/indexes", json={"field": "titre", "kind": "trgm"})
    assert r.status_code == 409


def test_reader_without_privilege_is_refused(env, deferred):  # noqa: F811
    app, client, admin, regular, _repo = env
    _register(app, client, admin)
    _as(app, regular)
    assert client.get("/v1/collections/incidents/indexes").status_code == 403
    assert client.post("/v1/collections/incidents/indexes", json={"field": "titre"}).status_code == 403


def test_index_name_is_short_and_stable():
    a = indexes_routes.index_name("t" * 50, "f" * 128, "trgm")
    assert a == indexes_routes.index_name("t" * 50, "f" * 128, "trgm")
    assert a.startswith("gsx_") and len(a.encode()) <= 63
    assert a != indexes_routes.index_name("t" * 50, "f" * 128, "btree")
```

Ajouter à `core/tests/test_migration_0280_0281.py` :

```python
def test_0281_on_populated_base_both_ways(throwaway_database_url):
    url = throwaway_database_url
    command.upgrade(_cfg(), BEFORE)
    _seed(url)
    command.upgrade(_cfg(), "0281")
    eng = sa.create_engine(url)
    with eng.begin() as conn:
        conn.execute(sa.text(
            "INSERT INTO collection_indexes (id, tenant_id, collection_id, field, kind, index_name, status, "
            "created_by, created_at, updated_at) VALUES ('i1','t1','mig_pts','n','btree','gsx_x','ready','u1',now(),now())"))
    eng.dispose()
    command.downgrade(_cfg(), "0280")
    assert _scalar(url, "SELECT to_regclass('public.collection_indexes') IS NULL") is True
    assert _scalar(url, "SELECT count(*) FROM collections") == 1
    command.upgrade(_cfg(), "0281")
```

- [ ] **Step 2 : constater l'échec** — `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_std uv run pytest tests/test_collection_indexes_routes.py tests/test_migration_0280_0281.py -q --basetemp=$SCRATCH/pt-std` → `ImportError`.

- [ ] **Step 3 : modèle** — `core/app/collections/models.py` :

```python
class CollectionIndex(Base):
    """Spec 0181 / GEO-08 : index d'attribut déclaré par un administrateur de collections,
    construit hors transaction (`CREATE INDEX CONCURRENTLY`) par app.collections.jobs."""

    __tablename__ = "collection_indexes"
    __table_args__ = (
        UniqueConstraint("tenant_id", "collection_id", "field", "kind", name="uq_collection_indexes_field_kind"),
        Index("ix_collection_indexes_tenant_collection", "tenant_id", "collection_id"),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id"), nullable=False)
    collection_id: Mapped[str] = mapped_column(
        ForeignKey("collections.id", ondelete="CASCADE"), nullable=False
    )
    field: Mapped[str] = mapped_column(String, nullable=False)
    kind: Mapped[str] = mapped_column(String, nullable=False)  # btree | trgm
    index_name: Mapped[str] = mapped_column(String, nullable=False)
    status: Mapped[str] = mapped_column(
        String, nullable=False, default="pending", server_default="pending"
    )  # pending | building | ready | failed | dropping
    error: Mapped[str | None] = mapped_column(String, nullable=True)
    created_by: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_now, onupdate=_now)
```

(`Index`, `UniqueConstraint` de `sqlalchemy` : compléter les imports.)

- [ ] **Step 4 : migration** — `core/alembic/versions/0281_collection_indexes.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""collection_indexes : index d'attribut déclaratifs (spec 0181, GEO-08)

Revision ID: 0281
Revises: 0280
Create Date: 2026-12-06
"""

import sqlalchemy as sa

from alembic import op

revision = "0281"
down_revision = "0280"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "collection_indexes",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("tenant_id", sa.String(), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("collection_id", sa.String(),
                  sa.ForeignKey("collections.id", ondelete="CASCADE"), nullable=False),
        sa.Column("field", sa.String(), nullable=False),
        sa.Column("kind", sa.String(), nullable=False),
        sa.Column("index_name", sa.String(), nullable=False),
        sa.Column("status", sa.String(), nullable=False, server_default="pending"),
        sa.Column("error", sa.String(), nullable=True),
        sa.Column("created_by", sa.String(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.Column("updated_at", sa.DateTime(), nullable=True),
        sa.UniqueConstraint("tenant_id", "collection_id", "field", "kind",
                            name="uq_collection_indexes_field_kind"),
    )
    op.create_index("ix_collection_indexes_tenant_collection", "collection_indexes",
                    ["tenant_id", "collection_id"])


def downgrade() -> None:
    # Les index physiques `gsx_*` survivent au downgrade (ils accélèrent toujours les lectures) ;
    # seules les déclarations disparaissent.
    op.drop_index("ix_collection_indexes_tenant_collection", table_name="collection_indexes")
    op.drop_table("collection_indexes")
```

- [ ] **Step 5 : routes** — `core/app/collections/indexes_routes.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""Index d'attribut déclaratifs d'une collection (spec 0181, GEO-08).

Déclaration réservée à `admin.collections.manage` ; construction et suppression physiques en
tâche procrastinate (`CREATE/DROP INDEX CONCURRENTLY`, hors transaction : app.collections.jobs).
Patron « commit puis defer » + balayage de reprise (piège n°14)."""

import hashlib
import uuid
from collections.abc import Callable
from datetime import UTC
from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.audit.writer import write_audit
from app.auth.dependency import get_current_user
from app.collections.geo_limits_routes import _admin_collection
from app.collections.models import CollectionIndex
from app.collections.routes import get_introspector
from app.db import get_session
from app.error_codes import ErrorCode
from app.errors import ApiError
from app.jobs.defer import defer_resilient

router = APIRouter(tags=["collection-indexes"])

MAX_INDEXES_PER_COLLECTION = 8
IndexKind = Literal["btree", "trgm"]


class IndexCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    field: str = Field(min_length=1, max_length=128)
    kind: IndexKind = "btree"


class IndexRead(BaseModel):
    id: str
    field: str
    kind: IndexKind
    status: str
    error: str | None
    createdAt: str


class IndexList(BaseModel):
    indexes: list[IndexRead]


def index_name(table_name: str, field: str, kind: str) -> str:
    """Nom stable, ≤ 63 octets, jamais dérivé d'une entrée brute interpolée."""
    return "gsx_" + hashlib.sha1(f"{table_name}\0{field}\0{kind}".encode()).hexdigest()[:20]  # noqa: S324


def get_index_task_deferrer() -> Callable[[str, str, str], None]:  # overridé en test
    from app.collections.jobs import build_collection_index_task, drop_collection_index_task

    def defer(action: str, index_id: str, tenant_id: str) -> None:
        task = build_collection_index_task if action == "build" else drop_collection_index_task
        task.defer(index_id=index_id, tenant_id=tenant_id)

    return defer


def _read(row: CollectionIndex) -> IndexRead:
    ts = row.created_at if row.created_at.tzinfo else row.created_at.replace(tzinfo=UTC)
    return IndexRead(id=row.id, field=row.field, kind=row.kind, status=row.status,  # type: ignore[arg-type]
                     error=row.error, createdAt=ts.isoformat())


@router.get("/collections/{collection_id}/indexes", response_model=IndexList)
def list_collection_indexes(
    collection_id: str,
    user=Depends(get_current_user),
    session: Session = Depends(get_session, scope="function"),
):
    col = _admin_collection(session, user, collection_id)
    rows = session.scalars(
        select(CollectionIndex)
        .where(CollectionIndex.tenant_id == user.tenant_id, CollectionIndex.collection_id == col.id)
        .order_by(CollectionIndex.created_at)
    ).all()
    return IndexList(indexes=[_read(r) for r in rows])


@router.post("/collections/{collection_id}/indexes", response_model=IndexRead, status_code=202)
def create_collection_index(
    collection_id: str,
    body: IndexCreate,
    user=Depends(get_current_user),
    session: Session = Depends(get_session, scope="function"),
    introspect=Depends(get_introspector),
    defer: Callable[[str, str, str], None] = Depends(get_index_task_deferrer),
):
    col = _admin_collection(session, user, collection_id)
    info = introspect(session, col.table_name)
    column = next((c for c in info.columns if c.name == body.field), None)
    if column is None or column.name == "tenant_id":
        raise ApiError(422, ErrorCode.UNPROCESSABLE_CONTENT, "unknown field")
    if body.kind == "trgm" and column.type != "string":
        raise ApiError(422, ErrorCode.UNPROCESSABLE_CONTENT, "trgm index requires a text field")
    scope = (CollectionIndex.tenant_id == user.tenant_id, CollectionIndex.collection_id == col.id)
    if session.scalar(select(func.count()).select_from(CollectionIndex).where(*scope)) >= MAX_INDEXES_PER_COLLECTION:
        raise ApiError(409, ErrorCode.CONFLICT, f"at most {MAX_INDEXES_PER_COLLECTION} indexes per collection")
    if session.scalar(select(CollectionIndex.id).where(
            *scope, CollectionIndex.field == body.field, CollectionIndex.kind == body.kind)):
        raise ApiError(409, ErrorCode.CONFLICT, "index already declared")
    row = CollectionIndex(
        id=uuid.uuid4().hex, tenant_id=user.tenant_id, collection_id=col.id, field=body.field,
        kind=body.kind, index_name=index_name(col.table_name, body.field, body.kind),
        status="pending", created_by=user.id,
    )
    session.add(row)
    write_audit(session, tenant_id=user.tenant_id, actor_id=user.id, actor_kind="user",
                action="collection.index_create", object_type="collection", object_id=col.id,
                payload={"field": body.field, "kind": body.kind})
    session.commit()
    defer_resilient(lambda: defer("build", row.id, user.tenant_id))
    return _read(row)


@router.delete("/collections/{collection_id}/indexes/{index_id}", response_model=IndexRead, status_code=202)
def delete_collection_index(
    collection_id: str,
    index_id: str,
    user=Depends(get_current_user),
    session: Session = Depends(get_session, scope="function"),
    defer: Callable[[str, str, str], None] = Depends(get_index_task_deferrer),
):
    col = _admin_collection(session, user, collection_id)
    row = session.scalar(select(CollectionIndex).where(
        CollectionIndex.id == index_id, CollectionIndex.tenant_id == user.tenant_id,
        CollectionIndex.collection_id == col.id))
    if row is None:
        raise ApiError(404, ErrorCode.NOT_FOUND, "index not found")
    row.status = "dropping"
    write_audit(session, tenant_id=user.tenant_id, actor_id=user.id, actor_kind="user",
                action="collection.index_delete", object_type="collection", object_id=col.id,
                payload={"field": row.field, "kind": row.kind})
    session.commit()
    defer_resilient(lambda: defer("drop", row.id, user.tenant_id))
    return _read(row)
```

`_admin_collection` lève aujourd'hui des `HTTPException` ; après CORE T7 ce sont des `ApiError`. Si
l'import d'un nom préfixé `_` est refusé en revue, le renommer `admin_collection` dans
`geo_limits_routes.py` (2 sites) dans cette même tâche.

`core/app/main.py` : `from app.collections import indexes_routes` et
`v1_router.include_router(indexes_routes.router)` juste après l'inclusion de `geo_limits_routes.router`.

- [ ] **Step 6 : vert** — commande du Step 2. Attendu : PASS.

- [ ] **Step 7 : OpenAPI + types TS** (incantation `CLAUDE.md`) ; committer le diff.

- [ ] **Step 8 : inventaire** — ajouter une ligne à `docs/revue/inventaire-fonctionnalites.jsonl` :

```json
{"id": "collections-index-attribut-declaratifs", "domaine": "Collections", "fonctionnalite": "Déclarer des index d'attribut sur une collection", "description": "Un administrateur de collections (admin.collections.manage) déclare jusqu'à 8 index btree ou trigramme par collection (GET/POST/DELETE .../indexes) ; construction et suppression CREATE/DROP INDEX CONCURRENTLY en tâche de fond, statut pending/building/ready/failed, balayage de reprise. Spec 0181, GEO-08.", "preuve": ["core/app/collections/indexes_routes.py", "core/app/collections/jobs.py", "core/tests/test_collection_indexes_routes.py", "core/tests/test_collection_indexes_jobs_postgis.py", "shell/src/shell/CollectionIndexesSection.tsx"], "surfaces": {"rest": ["DELETE /v1/collections/{collection_id}/indexes/{index_id}", "GET /v1/collections/{collection_id}/indexes", "POST /v1/collections/{collection_id}/indexes"], "mcp": [], "shell": [], "autre": []}, "publiques": [], "garde_auto_scopee": ["DELETE /v1/collections/{collection_id}/indexes/{index_id}", "GET /v1/collections/{collection_id}/indexes", "POST /v1/collections/{collection_id}/indexes"], "priorite": "moyenne", "priorite_source": "manuel-v06-i", "note_sp42": "Entrée créée par le couloir v0.6-I (spec 0181).", "note_sp42_date": "2026-12-06"}
```

Run : `cd core && uv run pytest tests/test_feature_inventory.py -q --basetemp=$SCRATCH/pt-std` → PASS.

- [ ] **Step 9 : commit**

```bash
git add core/app/collections/models.py core/alembic/versions/0281_collection_indexes.py \
  core/app/collections/indexes_routes.py core/app/main.py core/tests/test_collection_indexes_routes.py \
  core/tests/test_migration_0280_0281.py docs/revue/inventaire-fonctionnalites.jsonl \
  core/openapi.json shell/src/api/generated/core-schema.d.ts
git commit -m "feat(collections): déclaration d'index d'attribut btree/trigramme (spec 0181, GEO-08, migration 0281)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 13 : construction et suppression des index hors transaction, balayage de reprise

**Constats :** GEO-08 (fin), piège n°14 (commit puis defer → balayage).

**Files :**
- Modify : `core/app/collections/jobs.py`
- Create : `core/tests/test_collection_indexes_jobs_postgis.py`

**Interfaces :**
- Consomme : `CollectionIndex`, `index_name` (tâche 12), file `maintenance` (ETL T4).
- Produit : `build_collection_index_task(index_id: str, tenant_id: str) -> None`,
  `drop_collection_index_task(index_id: str, tenant_id: str) -> None`,
  `sweep_collection_indexes_task(timestamp: int) -> None` (périodique `*/10`),
  `create_index_sql(quote: Callable[[str], str], table: str, field: str, kind: str, name: str) -> str`.

- [ ] **Step 1 : tests rouges** — `core/tests/test_collection_indexes_jobs_postgis.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""Spec 0181 : CREATE/DROP INDEX CONCURRENTLY hors transaction, échec propre, reprise."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import text

from app.collections import jobs as cjobs
from app.collections.indexes_routes import index_name
from app.collections.models import Collection, CollectionIndex
from app.db import Base, make_session_factory
from app.tenants.repository import get_or_create_default_tenant
from app.users.repository import get_or_create_user

pytestmark = pytest.mark.postgis
T = "idx_demo"


@pytest.fixture()
def ctx(pg_engine, monkeypatch):
    Base.metadata.create_all(pg_engine)
    with pg_engine.begin() as conn:
        conn.execute(text(f"DROP TABLE IF EXISTS {T}"))
        conn.execute(text(f"CREATE TABLE {T} (id serial PRIMARY KEY, tenant_id text, nom text, n int)"))
        conn.execute(text(f"INSERT INTO {T} (tenant_id, nom, n) SELECT 'x', 'v' || g, g FROM generate_series(1, 500) g"))
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS pg_trgm"))
    Session = make_session_factory(pg_engine)
    monkeypatch.setattr(cjobs, "common_session_factory", lambda: Session)
    deferred: list = []
    monkeypatch.setattr(cjobs.build_collection_index_task, "defer",
                        lambda **kw: deferred.append(("build", kw["index_id"])))
    monkeypatch.setattr(cjobs.drop_collection_index_task, "defer",
                        lambda **kw: deferred.append(("drop", kw["index_id"])))
    with Session() as s:
        tenant = get_or_create_default_tenant(s)
        user = get_or_create_user(s, tenant_id=tenant.id, oidc_sub="idx", username="idx",
                                  email=None, first_name="", last_name="")
        s.add(Collection(id=T, tenant_id=tenant.id, owner_id=user.id, table_name=T, title="I", pk_column="id"))
        s.commit()
        ids = (tenant.id, user.id)
    yield pg_engine, Session, ids, deferred
    with pg_engine.begin() as conn:
        conn.execute(text(f"DROP TABLE IF EXISTS {T}"))
        conn.execute(text("TRUNCATE collection_indexes, collections, users, tenants CASCADE"))


def _declare(Session, ids, field, kind, status="pending", age_minutes=0):
    tenant_id, user_id = ids
    row_id = uuid.uuid4().hex
    with Session() as s:
        s.add(CollectionIndex(
            id=row_id, tenant_id=tenant_id, collection_id=T, field=field, kind=kind,
            index_name=index_name(T, field, kind), status=status, created_by=user_id,
            created_at=datetime.now(UTC).replace(tzinfo=None) - timedelta(minutes=age_minutes),
            updated_at=datetime.now(UTC).replace(tzinfo=None) - timedelta(minutes=age_minutes)))
        s.commit()
    return row_id


def _exists(engine, name):
    with engine.begin() as conn:
        return conn.execute(text("SELECT to_regclass(:n) IS NOT NULL"), {"n": f"public.{name}"}).scalar()


def _status(Session, row_id):
    with Session() as s:
        return s.get(CollectionIndex, row_id).status


@pytest.mark.parametrize("field,kind", [("n", "btree"), ("nom", "trgm")])
def test_build_creates_a_valid_index(ctx, field, kind):
    engine, Session, ids, _ = ctx
    row_id = _declare(Session, ids, field, kind)
    cjobs.build_collection_index_task(index_id=row_id, tenant_id=ids[0])
    assert _status(Session, row_id) == "ready"
    assert _exists(engine, index_name(T, field, kind))
    with engine.begin() as conn:
        assert conn.execute(text(
            "SELECT indisvalid FROM pg_index WHERE indexrelid = to_regclass(:n)"),
            {"n": f"public.{index_name(T, field, kind)}"}).scalar() is True


def test_failed_build_leaves_no_invalid_index(ctx):
    engine, Session, ids, _ = ctx
    row_id = _declare(Session, ids, "disparue", "btree")  # colonne absente : CREATE échoue
    cjobs.build_collection_index_task(index_id=row_id, tenant_id=ids[0])
    assert _status(Session, row_id) == "failed"
    assert not _exists(engine, index_name(T, "disparue", "btree"))


def test_drop_removes_index_and_declaration(ctx):
    engine, Session, ids, _ = ctx
    row_id = _declare(Session, ids, "n", "btree")
    cjobs.build_collection_index_task(index_id=row_id, tenant_id=ids[0])
    with Session() as s:
        s.get(CollectionIndex, row_id).status = "dropping"
        s.commit()
    cjobs.drop_collection_index_task(index_id=row_id, tenant_id=ids[0])
    assert not _exists(engine, index_name(T, "n", "btree"))
    with Session() as s:
        assert s.get(CollectionIndex, row_id) is None


def test_sweep_redefers_stale_pending_and_fails_stuck_building(ctx):
    _engine, Session, ids, deferred = ctx
    stale = _declare(Session, ids, "n", "btree", status="pending", age_minutes=30)
    fresh = _declare(Session, ids, "nom", "btree", status="pending", age_minutes=0)
    stuck = _declare(Session, ids, "nom", "trgm", status="building", age_minutes=120)
    dropping = _declare(Session, ids, "id", "btree", status="dropping", age_minutes=30)
    cjobs.sweep_collection_indexes_task(timestamp=0)
    assert ("build", stale) in deferred and ("build", fresh) not in deferred
    assert ("drop", dropping) in deferred
    assert _status(Session, stuck) == "failed"
```

- [ ] **Step 2 : constater l'échec** — `cd core && CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_std uv run pytest tests/test_collection_indexes_jobs_postgis.py -q --basetemp=$SCRATCH/pt-std` → `AttributeError: … build_collection_index_task`.

- [ ] **Step 3 : implémentation** — ajouter à `core/app/collections/jobs.py` (imports :
`from collections.abc import Callable`, `from sqlalchemy import text`,
`from app.collections.models import Collection, CollectionIndex`, `from app.sql_ident import quote_ident`) :

```python
# --- spec 0181 : index d'attribut déclaratifs -----------------------------------------------

_INDEX_PENDING_GRACE = timedelta(minutes=10)
_INDEX_BUILD_TIMEOUT = timedelta(minutes=60)
_INDEX_FAILED = "construction de l'index impossible (voir les journaux du worker)"


def create_index_sql(quote: Callable[[str], str], table: str, field: str, kind: str, name: str) -> str:
    using = f"gin ({quote(field)} gin_trgm_ops)" if kind == "trgm" else f"btree ({quote(field)})"
    return f"CREATE INDEX CONCURRENTLY IF NOT EXISTS {quote(name)} ON public.{quote(table)} USING {using}"


def _autocommit(factory):
    """Connexion hors transaction : CONCURRENTLY refuse un bloc de transaction. À travers
    PgBouncer (pool transaction), une instruction autocommit est sa propre transaction."""
    with factory() as s:
        engine = s.get_bind()
    return engine.connect().execution_options(isolation_level="AUTOCOMMIT")


def _set_status(factory, index_id: str, expected: str, status: str, error: str | None) -> None:
    with request_scoped_session(factory) as session:
        row = session.get(CollectionIndex, index_id)
        if row is not None and row.status == expected:
            row.status, row.error = status, error


@app.task(queue="maintenance")
def build_collection_index_task(index_id: str, tenant_id: str) -> None:
    factory = common_session_factory()
    with request_scoped_session(factory) as session:
        row = session.get(CollectionIndex, index_id)
        if row is None or row.tenant_id != tenant_id or row.status != "pending":
            return
        col = session.get(Collection, row.collection_id)
        if col is None:
            return
        row.status = "building"
        table, field, kind, name = col.table_name, row.field, row.kind, row.index_name
    try:
        with _autocommit(factory) as conn:
            conn.execute(text(create_index_sql(lambda n: quote_ident(conn, n), table, field, kind, name)))
        _set_status(factory, index_id, "building", "ready", None)
    except Exception:
        logger.exception("build_collection_index_task: échec pour %s (%s.%s)", index_id, table, field)
        with _autocommit(factory) as conn:  # CONCURRENTLY interrompu laisse un index invalide
            conn.execute(text(f"DROP INDEX CONCURRENTLY IF EXISTS public.{quote_ident(conn, name)}"))
        _set_status(factory, index_id, "building", "failed", _INDEX_FAILED)


@app.task(queue="maintenance")
def drop_collection_index_task(index_id: str, tenant_id: str) -> None:
    factory = common_session_factory()
    with request_scoped_session(factory) as session:
        row = session.get(CollectionIndex, index_id)
        if row is None or row.tenant_id != tenant_id or row.status != "dropping":
            return
        name = row.index_name
    with _autocommit(factory) as conn:
        conn.execute(text(f"DROP INDEX CONCURRENTLY IF EXISTS public.{quote_ident(conn, name)}"))
    with request_scoped_session(factory) as session:
        row = session.get(CollectionIndex, index_id)
        if row is not None and row.status == "dropping":
            session.delete(row)


@app.periodic(cron="*/10 * * * *")
@app.task(queue="maintenance", queueing_lock="sweep_collection_indexes_task")
def sweep_collection_indexes_task(timestamp: int) -> None:
    """Piège n°14 : un defer perdu après commit laisse `pending`/`dropping` à jamais ; un worker
    tué en pleine construction laisse `building`."""
    factory = common_session_factory()
    now = datetime.now(UTC).replace(tzinfo=None)
    with request_scoped_session(factory) as session:
        rows = session.scalars(select(CollectionIndex).where(
            CollectionIndex.status.in_(("pending", "dropping", "building")))).all()
        todo = []
        for row in rows:
            age = now - (row.updated_at or row.created_at)
            if row.status == "building" and age > _INDEX_BUILD_TIMEOUT:
                row.status, row.error = "failed", _INDEX_FAILED
                todo.append(("cleanup", row.index_name, row.tenant_id))
            elif row.status in ("pending", "dropping") and age > _INDEX_PENDING_GRACE:
                todo.append(("build" if row.status == "pending" else "drop", row.id, row.tenant_id))
    for action, ident, tenant_id in todo:
        if action == "build":
            build_collection_index_task.defer(index_id=ident, tenant_id=tenant_id)
        elif action == "drop":
            drop_collection_index_task.defer(index_id=ident, tenant_id=tenant_id)
        else:
            with _autocommit(factory) as conn:
                conn.execute(text(f"DROP INDEX CONCURRENTLY IF EXISTS public.{quote_ident(conn, ident)}"))
```

`quote_ident(conn, n)` : vérifier la signature réelle de `app.sql_ident.quote_ident` (session ou
connexion ? `core/app/sql_ident.py`) ; s'il n'accepte qu'une `Session`, utiliser
`conn.dialect.identifier_preparer.quote(n)`.

**`statement_timeout` (hypothèse H6)** : la construction hérite du délai par défaut de la connexion du
worker ; on n'émet **aucun** `SET` (à travers PgBouncer en pool transaction, un `SET` de session fuirait
vers un autre client). Mesurer dans cette tâche `SHOW statement_timeout` sur une connexion de
`common_session_factory()` et le consigner dans le rapport ; s'il est < 10 min, le documenter dans le
texte d'aide de l'onglet (tâche 14) : un index trigramme sur une très grande table peut échouer.

- [ ] **Step 4 : vert** — commande du Step 2, plus `tests/test_deployability.py -k "queue"` (la file
`maintenance` est consommée par `worker` depuis ETL T4). Attendu : PASS.

- [ ] **Step 5 : falsification** — retirer le `DROP INDEX CONCURRENTLY` du `except` :
`test_failed_build_leaves_no_invalid_index` reste vert (aucun index créé pour une colonne absente) →
ce test ne falsifie pas ce chemin. Ajouter alors le cas qui le falsifie : déclarer sur `n` un
`kind="trgm"` (gin_trgm_ops sur `int` : échec **après** création du squelette) et vérifier l'absence
d'index ; confirmer qu'il échoue sans le `DROP`, rétablir.

- [ ] **Step 6 : commit**

```bash
git add core/app/collections/jobs.py core/tests/test_collection_indexes_jobs_postgis.py
git commit -m "feat(collections): construction CONCURRENTLY des index déclarés, échec propre et reprise (GEO-08)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 14 : onglet « Index » de la collection dans le shell

**Constats :** GEO-08 (surface shell de la spec 0181).

**Files :**
- Create : `shell/src/shell/CollectionIndexesSection.tsx`, `shell/src/shell/CollectionIndexesSection.test.tsx`
- Modify : `shell/src/api/types.ts` (types + 3 méthodes de `ItemClient`), `shell/src/api/domains/collectionsAdmin.ts`, `shell/src/api/domains/collectionsAdmin.hooks.ts`
- Modify : `shell/src/shell/EditCollectionPanel.tsx` (onglet après « sensitive »)
- Modify : `shell/src/i18n/domains/admin.ts`, `shell/src/i18n/en/admin.ts`
- Modify (si stubs encore présents, cf. dépendance SHELL) : `shell/src/desktop/DesktopItemClient.ts`, `shell/src/staticExport/StaticItemClient.ts`

**Interfaces :**
- Produit (`types.ts`) :
  `export type CollectionIndexKind = "btree" | "trgm";`
  `export type CollectionIndex = { id: string; field: string; kind: CollectionIndexKind; status: "pending" | "building" | "ready" | "failed" | "dropping"; error: string | null; createdAt: string };`
  `ItemClient.listCollectionIndexes(collectionId: string): Promise<CollectionIndex[]>` ;
  `createCollectionIndex(collectionId: string, input: { field: string; kind: CollectionIndexKind }): Promise<CollectionIndex>` ;
  `deleteCollectionIndex(collectionId: string, indexId: string): Promise<CollectionIndex>`.
- Produit (hooks) : `useCollectionIndexes(collectionId)`, `useCreateCollectionIndex(collectionId)`, `useDeleteCollectionIndex(collectionId)`.
- Produit : `<CollectionIndexesSection collectionId fields />` (`fields: CollectionSchemaField[]`) — rien rendu sur 403.

- [ ] **Step 1 : test rouge** — `shell/src/shell/CollectionIndexesSection.test.tsx` :

```tsx
// SPDX-License-Identifier: Apache-2.0
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import type { ReactNode } from "react";
import { server } from "../test/msw/server";
import { createItemClient } from "../api/itemClient";
import { ItemClientProvider } from "../api/ItemClientProvider";
import { CollectionIndexesSection } from "./CollectionIndexesSection";

const URL = "https://core.test/v1/collections/c1/indexes";
const FIELDS = [
  { name: "nom", type: "string", required: false },
  { name: "n", type: "integer", required: false },
] as const;

function Harness({ children }: { children: ReactNode }) {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  const client = createItemClient({ coreUrl: "https://core.test", getToken: () => "t" });
  return (
    <QueryClientProvider client={queryClient}>
      <ItemClientProvider client={client}>{children}</ItemClientProvider>
    </QueryClientProvider>
  );
}

const ready = { id: "i1", field: "nom", kind: "trgm", status: "ready", error: null, createdAt: "2026-12-06T00:00:00Z" };

test("renders nothing without the admin privilege (403)", async () => {
  server.use(http.get(URL, () => new HttpResponse("{}", { status: 403 })));
  const { container } = render(
    <Harness>
      <CollectionIndexesSection collectionId="c1" fields={[...FIELDS]} />
    </Harness>,
  );
  await new Promise((r) => setTimeout(r, 50));
  expect(container).toBeEmptyDOMElement();
});

test("lists indexes with their status and declares a new one", async () => {
  let posted: unknown = null;
  server.use(
    http.get(URL, () => HttpResponse.json({ indexes: [ready] })),
    http.post(URL, async ({ request }) => {
      posted = await request.json();
      return HttpResponse.json({ ...ready, id: "i2", field: "n", kind: "btree", status: "pending" }, { status: 202 });
    }),
  );
  render(
    <Harness>
      <CollectionIndexesSection collectionId="c1" fields={[...FIELDS]} />
    </Harness>,
  );
  expect(await screen.findByText("nom")).toBeInTheDocument();
  expect(screen.getByText("Prêt")).toBeInTheDocument();
  await userEvent.selectOptions(screen.getByLabelText("Champ"), "n");
  await userEvent.click(screen.getByRole("button", { name: "Créer l'index" }));
  await waitFor(() => expect(posted).toEqual({ field: "n", kind: "btree" }));
});

test("trigram kind is only offered for text fields", async () => {
  server.use(http.get(URL, () => HttpResponse.json({ indexes: [] })));
  render(
    <Harness>
      <CollectionIndexesSection collectionId="c1" fields={[...FIELDS]} />
    </Harness>,
  );
  await userEvent.selectOptions(await screen.findByLabelText("Champ"), "n");
  expect(screen.getByRole("option", { name: "Recherche de texte (trigramme)" })).toBeDisabled();
});

test("deleting an index calls DELETE", async () => {
  let deleted = false;
  server.use(
    http.get(URL, () => HttpResponse.json({ indexes: [ready] })),
    http.delete(`${URL}/i1`, () => {
      deleted = true;
      return HttpResponse.json({ ...ready, status: "dropping" }, { status: 202 });
    }),
  );
  render(
    <Harness>
      <CollectionIndexesSection collectionId="c1" fields={[...FIELDS]} />
    </Harness>,
  );
  await userEvent.click(await screen.findByRole("button", { name: "Supprimer l'index nom" }));
  await waitFor(() => expect(deleted).toBe(true));
});
```

- [ ] **Step 2 : constater l'échec** — `cd shell && npx vitest run src/shell/CollectionIndexesSection.test.tsx` → FAIL (module absent).

- [ ] **Step 3 : client et hooks** — `shell/src/api/types.ts` : les deux types ci-dessus près de
`GeoLimit`, et dans `interface ItemClient`, après `deleteGeoLimit(...)` :

```ts
  listCollectionIndexes(collectionId: string): Promise<CollectionIndex[]>;
  createCollectionIndex(
    collectionId: string,
    input: { field: string; kind: CollectionIndexKind },
  ): Promise<CollectionIndex>;
  deleteCollectionIndex(collectionId: string, indexId: string): Promise<CollectionIndex>;
```

`shell/src/api/domains/collectionsAdmin.ts` : ajouter les 3 noms au `Pick<…>`, importer les types, et :

```ts
    // GEO-08 / spec 0181 : index d'attribut déclaratifs (admin.collections.manage).
    async listCollectionIndexes(collectionId: string): Promise<CollectionIndex[]> {
      const data = await request<{ indexes: CollectionIndex[] }>(
        "GET",
        `/collections/${collectionId}/indexes`,
      );
      return data.indexes ?? [];
    },

    async createCollectionIndex(
      collectionId: string,
      input: { field: string; kind: CollectionIndexKind },
    ): Promise<CollectionIndex> {
      return request<CollectionIndex>("POST", `/collections/${collectionId}/indexes`, input);
    },

    async deleteCollectionIndex(collectionId: string, indexId: string): Promise<CollectionIndex> {
      return request<CollectionIndex>(
        "DELETE",
        `/collections/${collectionId}/indexes/${encodeURIComponent(indexId)}`,
      );
    },
```

`shell/src/api/domains/collectionsAdmin.hooks.ts` :

```ts
const PENDING = new Set(["pending", "building", "dropping"]);

export function useCollectionIndexes(collectionId: string) {
  const client = useItemClientInternal();
  return useQuery({
    queryKey: ["collection-indexes", collectionId],
    queryFn: () => client.listCollectionIndexes(collectionId),
    retry: false, // 403 = pas administrateur de collections : section masquée
    refetchInterval: (q) => (q.state.data?.some((i) => PENDING.has(i.status)) ? 3000 : false),
  });
}

export function useCreateCollectionIndex(collectionId: string) {
  const client = useItemClientInternal();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (input: { field: string; kind: CollectionIndexKind }) =>
      client.createCollectionIndex(collectionId, input),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["collection-indexes", collectionId] }),
  });
}

export function useDeleteCollectionIndex(collectionId: string) {
  const client = useItemClientInternal();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (indexId: string) => client.deleteCollectionIndex(collectionId, indexId),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["collection-indexes", collectionId] }),
  });
}
```

(import de `CollectionIndexKind` depuis `../types`.) Stubs desktop/statique, si encore présents :
`async listCollectionIndexes(..._args: unknown[]) { return unsupported(); }` (et les deux autres).

- [ ] **Step 4 : composant** — `shell/src/shell/CollectionIndexesSection.tsx` :

```tsx
// SPDX-License-Identifier: Apache-2.0
import { useState } from "react";
import type { CollectionIndex, CollectionIndexKind, CollectionSchemaField } from "../api/types";
import {
  useCollectionIndexes,
  useCreateCollectionIndex,
  useDeleteCollectionIndex,
} from "../api/hooks";
import { t } from "../i18n";
import "../i18n/domains/admin";
import { Button } from "../ui/kit/Button";
import { NativeSelect } from "../ui/kit/NativeSelect";

const STATUS_KEY: Record<CollectionIndex["status"], string> = {
  pending: "collectionIndexes.statusPending",
  building: "collectionIndexes.statusBuilding",
  ready: "collectionIndexes.statusReady",
  failed: "collectionIndexes.statusFailed",
  dropping: "collectionIndexes.statusDropping",
};

/** GEO-08 / spec 0181 : index d'attribut déclaratifs. Masquée sans admin.collections.manage
 *  (la route répond 403, la requête échoue, rien n'est rendu). */
export function CollectionIndexesSection({
  collectionId,
  fields,
}: {
  collectionId: string;
  fields: CollectionSchemaField[];
}) {
  const q = useCollectionIndexes(collectionId);
  const create = useCreateCollectionIndex(collectionId);
  const del = useDeleteCollectionIndex(collectionId);
  const [field, setField] = useState("");
  const [kind, setKind] = useState<CollectionIndexKind>("btree");
  if (!q.isSuccess) return null;
  const candidates = fields.filter((f) => f.type !== "attachment");
  const isText = candidates.find((f) => f.name === field)?.type === "string";

  return (
    <section aria-label={t("collectionIndexes.title")} className="flex flex-col gap-2 pt-3">
      <p className="text-sm text-ink-muted">{t("collectionIndexes.help")}</p>
      {q.data.length === 0 ? (
        <p className="text-sm text-ink-muted">{t("collectionIndexes.none")}</p>
      ) : (
        <ul className="flex flex-col gap-1">
          {q.data.map((i) => (
            <li key={i.id} className="flex items-center justify-between gap-2 text-sm text-ink">
              <span>{i.field}</span>
              <span className="text-xs text-ink-muted">
                {t(i.kind === "trgm" ? "collectionIndexes.kindTrgm" : "collectionIndexes.kindBtree")}
              </span>
              <span className={i.status === "failed" ? "text-danger" : "text-ink-muted"}>
                {t(STATUS_KEY[i.status])}
              </span>
              <Button
                type="button"
                variant="outline"
                size="sm"
                disabled={del.isPending || i.status === "dropping"}
                onClick={() => del.mutate(i.id)}
              >
                {t("collectionIndexes.remove", { field: i.field })}
              </Button>
            </li>
          ))}
        </ul>
      )}
      <label className="flex flex-col gap-1 text-sm text-ink">
        {t("collectionIndexes.fieldLabel")}
        <NativeSelect
          className="h-9 rounded-md border border-control bg-surface px-2 text-sm text-ink w-auto"
          value={field}
          onChange={(e) => {
            setField(e.target.value);
            setKind("btree");
          }}
        >
          <option value="" />
          {candidates.map((f) => (
            <option key={f.name} value={f.name}>
              {f.name}
            </option>
          ))}
        </NativeSelect>
      </label>
      <label className="flex flex-col gap-1 text-sm text-ink">
        {t("collectionIndexes.kindLabel")}
        <NativeSelect
          className="h-9 rounded-md border border-control bg-surface px-2 text-sm text-ink w-auto"
          value={kind}
          onChange={(e) => setKind(e.target.value as CollectionIndexKind)}
        >
          <option value="btree">{t("collectionIndexes.kindBtree")}</option>
          <option value="trgm" disabled={!isText}>
            {t("collectionIndexes.kindTrgm")}
          </option>
        </NativeSelect>
      </label>
      {(create.isError || del.isError) && (
        <p role="alert" className="text-sm text-danger">
          {create.isError ? t("collectionIndexes.createFailed") : t("collectionIndexes.deleteFailed")}
        </p>
      )}
      <div className="flex justify-end">
        <Button
          type="button"
          size="sm"
          disabled={!field || create.isPending}
          onClick={() => create.mutate({ field, kind })}
        >
          {t("collectionIndexes.create")}
        </Button>
      </div>
    </section>
  );
}
```

i18n — `shell/src/i18n/domains/admin.ts`, après le bloc `geoLimits.*` :

```ts
  // CollectionIndexesSection (GEO-08, spec 0181)
  "collectionIndexes.title": "Index d'attribut",
  "collectionIndexes.tab": "Index",
  "collectionIndexes.help":
    "Un index accélère les filtres, tris et recherches sur un champ (8 au plus par collection). La construction se fait en arrière-plan, sans bloquer les écritures.",
  "collectionIndexes.none": "Aucun index déclaré.",
  "collectionIndexes.fieldLabel": "Champ",
  "collectionIndexes.kindLabel": "Type d'index",
  "collectionIndexes.kindBtree": "Égalité, comparaison, tri",
  "collectionIndexes.kindTrgm": "Recherche de texte (trigramme)",
  "collectionIndexes.statusPending": "En attente",
  "collectionIndexes.statusBuilding": "Construction…",
  "collectionIndexes.statusReady": "Prêt",
  "collectionIndexes.statusFailed": "Échec",
  "collectionIndexes.statusDropping": "Suppression…",
  "collectionIndexes.create": "Créer l'index",
  "collectionIndexes.remove": "Supprimer l'index {field}",
  "collectionIndexes.createFailed": "Création impossible (champ inconnu, doublon ou plafond atteint).",
  "collectionIndexes.deleteFailed": "Suppression impossible.",
```

`shell/src/i18n/en/admin.ts`, mêmes clés :

```ts
  "collectionIndexes.title": "Attribute indexes",
  "collectionIndexes.tab": "Indexes",
  "collectionIndexes.help":
    "An index speeds up filters, sorting and searches on a field (at most 8 per collection). It is built in the background without blocking writes.",
  "collectionIndexes.none": "No index declared.",
  "collectionIndexes.fieldLabel": "Field",
  "collectionIndexes.kindLabel": "Index type",
  "collectionIndexes.kindBtree": "Equality, comparison, sorting",
  "collectionIndexes.kindTrgm": "Text search (trigram)",
  "collectionIndexes.statusPending": "Pending",
  "collectionIndexes.statusBuilding": "Building…",
  "collectionIndexes.statusReady": "Ready",
  "collectionIndexes.statusFailed": "Failed",
  "collectionIndexes.statusDropping": "Removing…",
  "collectionIndexes.create": "Create index",
  "collectionIndexes.remove": "Remove index {field}",
  "collectionIndexes.createFailed": "Cannot create (unknown field, duplicate or limit reached).",
  "collectionIndexes.deleteFailed": "Cannot remove.",
```

`shell/src/shell/EditCollectionPanel.tsx` : importer `CollectionIndexesSection` et ajouter, après
l'objet d'onglet `value: "sensitive"` :

```tsx
            {
              value: "indexes",
              label: t("collectionIndexes.tab"),
              content: (
                <CollectionIndexesSection
                  collectionId={collection.id}
                  fields={schemaQuery.data?.fields ?? []}
                />
              ),
            },
```

- [ ] **Step 5 : vert** — `cd shell && npx vitest run src/shell/CollectionIndexesSection.test.tsx src/shell/EditCollectionPanel.test.tsx src/i18n/domains.test.ts` → PASS ; `npx eslint src/shell/CollectionIndexesSection.tsx src/shell/EditCollectionPanel.tsx src/api/domains && npx prettier --check src/shell src/api src/i18n` → aucune erreur ; `npx tsc --noEmit` → aucune erreur.

- [ ] **Step 6 : commit**

```bash
git add shell/src/shell/CollectionIndexesSection.tsx shell/src/shell/CollectionIndexesSection.test.tsx \
  shell/src/shell/EditCollectionPanel.tsx shell/src/api/types.ts shell/src/api/domains/collectionsAdmin.ts \
  shell/src/api/domains/collectionsAdmin.hooks.ts shell/src/i18n/domains/admin.ts shell/src/i18n/en/admin.ts
git add shell/src/desktop/DesktopItemClient.ts shell/src/staticExport/StaticItemClient.ts 2>/dev/null || true
git commit -m "feat(shell): onglet Index de la collection, statut de construction suivi (GEO-08)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 15 : mesure rejouable des tuiles et porte P4 (hebdomadaire)

**Constats :** GEO-07 (mesures périmées depuis AUD-055 `hashtextextended`), porte P4 du rapport GEO
(« p95 < 250 ms tuile froide z0-z14, < 30 ms en cache, 50 req/s sans 503, mesure rejouable committée »).

**Files :**
- Create : `core/scripts/measure_tiles.py`, `core/tests/test_measure_tiles.py`, `.github/workflows/tiles-bench.yml`, `docs/revue/mesures-tuiles-v06.md`
- Modify : `core/tests/test_ci_workflows.py`

**Interfaces :**
- Produit : `percentile(values: list[float], q: float) -> float` (rang le plus proche) ;
  `tiles_around(lon: float, lat: float, z: int, radius: int = 1) -> list[tuple[int, int, int]]` ;
  `gate(report: dict) -> list[str]` (violations ; seuils `COLD_P95_MS = 250`, `WARM_P95_MS = 30`,
  `TARGET_RPS = 50`, `MAX_503 = 0`) ; CLI
  `python scripts/measure_tiles.py --rows N [--zooms 0,2,5,8,11,14] [--seconds 10] [--rps 50] [--json f] [--gate]`.
- Rapport JSON : `{"rows", "zooms": {z: {"cold_p50","cold_p95","warm_p95","n"}}, "cold_p95", "warm_p95", "throughput": {"rps","errors_503","errors_other"}}`.

- [ ] **Step 1 : tests rouges** — `core/tests/test_measure_tiles.py` :

```python
# SPDX-License-Identifier: Apache-2.0
"""GEO-07 : briques pures de la mesure rejouable des tuiles (porte P4)."""

from scripts.measure_tiles import gate, percentile, tiles_around


def test_percentile_nearest_rank():
    v = [float(i) for i in range(1, 101)]
    assert percentile(v, 0.95) == 95.0 and percentile(v, 0.5) == 50.0 and percentile([3.0], 0.95) == 3.0


def test_tiles_around_paris_at_z5_contains_the_tile_of_paris_and_stays_in_range():
    tiles = tiles_around(2.35, 48.85, 5)
    assert (5, 16, 11) in tiles and len(tiles) == 9
    assert all(0 <= x < 32 and 0 <= y < 32 for _z, x, y in tiles)
    assert tiles_around(2.35, 48.85, 0) == [(0, 0, 0)]


def test_gate_names_each_violation():
    ok = {"cold_p95": 200.0, "warm_p95": 10.0, "throughput": {"rps": 50.0, "errors_503": 0, "errors_other": 0}}
    assert gate(ok) == []
    bad = {"cold_p95": 300.0, "warm_p95": 40.0, "throughput": {"rps": 30.0, "errors_503": 2, "errors_other": 1}}
    v = " ".join(gate(bad))
    for needle in ("froide", "cache", "req/s", "503", "erreurs"):
        assert needle in v
```

- [ ] **Step 2 : constater l'échec** — `cd core && uv run pytest tests/test_measure_tiles.py -q --basetemp=$SCRATCH/pt-std` → `ModuleNotFoundError`.

- [ ] **Step 3 : `core/scripts/measure_tiles.py`**

```python
# SPDX-License-Identifier: Apache-2.0
"""GEO-07 / porte P4 : mesure rejouable des tuiles MVT (froide, en cache, débit soutenu).

Crée une table de N points WGS84 (France, graine fixe), l'enregistre comme collection publique,
puis appelle la VRAIE route (create_app + TestClient, administrateur surchargé) :
- froide : cache de tuiles vidé avant chaque requête ; en cache : même tuile rejouée ;
- débit : --rps requêtes/s pendant --seconds s (pool de threads), 503 comptés.
Mesure du cœur seul, sans réseau ni Traefik. Base migrée attendue (alembic upgrade head).

    cd core && DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_std_live \\
      uv run python scripts/measure_tiles.py --rows 100000 --json $SCRATCH/tiles.json
"""

import argparse
import json
import math
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor

COLD_P95_MS = 250.0
WARM_P95_MS = 30.0
TARGET_RPS = 50.0
MAX_503 = 0
TABLE = "bench_tiles_pts"
CENTER = (2.35, 48.85)


def percentile(values: list[float], q: float) -> float:
    s = sorted(values)
    return s[max(0, math.ceil(q * len(s)) - 1)]


def _xy(lon: float, lat: float, z: int) -> tuple[int, int]:
    n = 1 << z
    lat_r = math.radians(lat)
    x = int((lon + 180.0) / 360.0 * n)
    y = int((1.0 - math.log(math.tan(lat_r) + 1 / math.cos(lat_r)) / math.pi) / 2.0 * n)
    return min(max(x, 0), n - 1), min(max(y, 0), n - 1)


def tiles_around(lon: float, lat: float, z: int, radius: int = 1) -> list[tuple[int, int, int]]:
    n = 1 << z
    cx, cy = _xy(lon, lat, z)
    return sorted({(z, x, y)
                   for x in range(max(cx - radius, 0), min(cx + radius, n - 1) + 1)
                   for y in range(max(cy - radius, 0), min(cy + radius, n - 1) + 1)})


def gate(report: dict) -> list[str]:
    out = []
    if report["cold_p95"] >= COLD_P95_MS:
        out.append(f"tuile froide p95 {report['cold_p95']:.0f} ms ≥ {COLD_P95_MS:.0f}")
    if report["warm_p95"] >= WARM_P95_MS:
        out.append(f"tuile en cache p95 {report['warm_p95']:.0f} ms ≥ {WARM_P95_MS:.0f}")
    t = report["throughput"]
    if t["rps"] < TARGET_RPS * 0.95:
        out.append(f"débit {t['rps']:.1f} req/s < {TARGET_RPS:.0f}")
    if t["errors_503"] > MAX_503:
        out.append(f"{t['errors_503']} réponses 503")
    if t["errors_other"]:
        out.append(f"{t['errors_other']} erreurs non 503")
    return out


def _seed(engine, rows: int) -> None:
    from sqlalchemy import text

    with engine.begin() as conn:
        conn.execute(text(f"DROP TABLE IF EXISTS {TABLE}"))
        conn.execute(text(f"CREATE TABLE {TABLE} (id serial PRIMARY KEY, name text NOT NULL, "
                          "geom geometry(Point, 4326))"))
        conn.execute(text("SELECT setseed(0.42)"))
        conn.execute(text(
            f"INSERT INTO {TABLE} (name, geom) SELECT 'p' || g, "
            "ST_SetSRID(ST_MakePoint(-4.8 + random() * 13.0, 42.3 + random() * 8.8), 4326) "
            "FROM generate_series(1, :n) g"), {"n": rows})
        conn.execute(text(f"ANALYZE {TABLE}"))


def _client():
    from fastapi.testclient import TestClient

    from app import db
    from app.auth.dependency import get_current_user, get_current_user_optional
    from app.db import make_engine, make_session_factory, request_scoped_session
    from app.main import create_app
    from app.tenants.repository import get_or_create_default_tenant
    from app.users.repository import get_or_create_user

    engine = make_engine(os.environ["DATABASE_URL"])
    Session = make_session_factory(engine)
    with Session() as s:
        tenant = get_or_create_default_tenant(s)
        admin = get_or_create_user(s, tenant_id=tenant.id, oidc_sub="bench", username="bench",
                                   email=None, first_name="", last_name="", bootstrap_admin=True)
        s.commit()
    app = create_app()

    def override_session():
        with request_scoped_session(Session) as session:
            yield session

    app.dependency_overrides[db.get_session] = override_session
    app.dependency_overrides[get_current_user] = lambda: admin
    app.dependency_overrides[get_current_user_optional] = lambda: admin
    return engine, TestClient(app)


def _ms(client, path: str) -> tuple[float, int]:
    t0 = time.perf_counter()
    r = client.get(path)
    return (time.perf_counter() - t0) * 1000.0, r.status_code


def main(argv: list[str] | None = None) -> int:
    from app.features import tile_cache

    p = argparse.ArgumentParser()
    p.add_argument("--rows", type=int, default=100_000)
    p.add_argument("--zooms", default="0,2,5,8,11,14")
    p.add_argument("--seconds", type=float, default=10.0)
    p.add_argument("--rps", type=float, default=TARGET_RPS)
    p.add_argument("--json")
    p.add_argument("--gate", action="store_true")
    a = p.parse_args(argv)

    engine, client = _client()
    _seed(engine, a.rows)
    client.delete(f"/v1/collections/{TABLE}")
    assert client.post("/v1/collections", json={"tableName": TABLE, "isPublic": True}).status_code == 201
    paths = {z: [f"/v1/collections/{TABLE}/tiles/{z}/{x}/{y}.mvt"
                 for _z, x, y in tiles_around(*CENTER, z)] for z in map(int, a.zooms.split(","))}

    report: dict = {"rows": a.rows, "zooms": {}}
    cold_all, warm_all = [], []
    for z, zpaths in paths.items():
        cold, warm = [], []
        for path in zpaths:
            tile_cache.clear()
            cold.append(_ms(client, path)[0])
            warm.extend(_ms(client, path)[0] for _ in range(3))
        cold_all += cold
        warm_all += warm
        report["zooms"][z] = {"cold_p50": percentile(cold, 0.5), "cold_p95": percentile(cold, 0.95),
                              "warm_p95": percentile(warm, 0.95), "n": len(cold)}
    report["cold_p95"] = percentile(cold_all, 0.95)
    report["warm_p95"] = percentile(warm_all, 0.95)

    every = [p_ for zp in paths.values() for p_ in zp]
    total = int(a.seconds * a.rps)
    statuses: list[int] = []
    t0 = time.perf_counter()
    with ThreadPoolExecutor(max_workers=16) as pool:
        futures = []
        for i in range(total):
            delay = t0 + i / a.rps - time.perf_counter()
            if delay > 0:
                time.sleep(delay)
            futures.append(pool.submit(_ms, client, every[i % len(every)]))
        statuses = [f.result()[1] for f in futures]
    elapsed = time.perf_counter() - t0
    report["throughput"] = {
        "rps": total / elapsed,
        "errors_503": sum(1 for s in statuses if s == 503),
        "errors_other": sum(1 for s in statuses if s not in (200, 204, 503)),
    }

    print(f"| zoom | n | froide p50 (ms) | froide p95 (ms) | en cache p95 (ms) |\n|---|---|---|---|---|")
    for z, r in report["zooms"].items():
        print(f"| {z} | {r['n']} | {r['cold_p50']:.1f} | {r['cold_p95']:.1f} | {r['warm_p95']:.1f} |")
    t = report["throughput"]
    print(f"\nDébit : {t['rps']:.1f} req/s, 503 : {t['errors_503']}, autres erreurs : {t['errors_other']}")
    if a.json:
        with open(a.json, "w", encoding="utf-8") as fh:
            json.dump(report, fh, indent=2)
    violations = gate(report)
    for v in violations:
        print(f"P4 ✗ {v}")
    return 1 if (a.gate and violations) else 0


if __name__ == "__main__":
    sys.exit(main())
```

- [ ] **Step 4 : vert** — commande du Step 2 → PASS.

- [ ] **Step 5 : workflow** — `.github/workflows/tiles-bench.yml` :

```yaml
name: Tiles bench

# GEO-07 / porte P4 : tuiles MVT à 10^6 entités — p95 froide < 250 ms, en cache < 30 ms,
# 50 req/s sans 503. Mesure du cœur seul (process unique, sans Traefik). Rapport en artefact.
on:
  schedule:
    - cron: "17 3 * * 0"
  workflow_dispatch:
    inputs:
      rows:
        description: "Nombre d'entités"
        type: string
        default: "1000000"

concurrency:
  group: tiles-bench
  cancel-in-progress: false

permissions: {}

jobs:
  bench:
    runs-on: ubuntu-latest
    timeout-minutes: 45
    permissions:
      contents: read
    defaults:
      run:
        working-directory: core
    env:
      DATABASE_URL: postgresql+psycopg://gis:gis@localhost:5432/gis_bench
      CORE_AUTH_MODE: mock
      CORE_ENV: development
      CORE_SECRETS_MASTER_KEY: "AAECAwQFBgcICQoLDA0ODxAREhMUFRYXGBkaGxwdHh8="
    steps:
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7
      - uses: ./.github/actions/docker-mirror
        with:
          dockerhub-username: ${{ secrets.DOCKERHUB_USERNAME }}
          dockerhub-token: ${{ secrets.DOCKERHUB_TOKEN }}
      - name: Build postgis+pgvector image
        run: docker build -t geostudio-postgis-ci:latest ../deploy/postgis
      - name: Start Postgres
        run: |
          docker run -d --name ci-postgres -e POSTGRES_USER=gis -e POSTGRES_PASSWORD=gis \
            -e POSTGRES_DB=gis_bench -p 5432:5432 geostudio-postgis-ci:latest
          for _ in $(seq 1 30); do docker exec ci-postgres pg_isready -U gis && break; sleep 2; done
      - uses: astral-sh/setup-uv@1c37ad07a6a961277cf70c0d37d6f313000f5884 # v10.3.0
      - run: uv sync
      - run: uv run alembic upgrade head
      - name: Mesure et porte P4
        env:
          ROWS: ${{ inputs.rows || '1000000' }}
        run: uv run python scripts/measure_tiles.py --rows "$ROWS" --json tiles-bench.json --gate
      - uses: actions/upload-artifact@cf430e030ddbb5b0abf93d22962f4752f3646cd9 # v7.0.2
        if: always()
        with:
          name: tiles-bench
          path: core/tiles-bench.json
          if-no-files-found: warn
          retention-days: 90
```

(SHA d'actions : recopier ceux de `ci.yml` à l'exécution, pas ceux-ci s'ils diffèrent.)

Ajouter à `core/tests/test_ci_workflows.py` :

```python
def test_tiles_bench_runs_weekly_with_the_p4_gate():
    wf = _load("tiles-bench.yml")
    on = _on(wf)
    assert "schedule" in on and "workflow_dispatch" in on
    runs = " ".join(s.get("run", "") for s in wf["jobs"]["bench"]["steps"])
    assert "scripts/measure_tiles.py" in runs and "--gate" in runs
```

Run : `docker run --rm -v "$PWD:/repo" -w /repo rhysd/actionlint:latest .github/workflows/tiles-bench.yml` (aucune sortie) ;
`cd core && uv run pytest tests/test_ci_workflows.py tests/test_measure_tiles.py -q --basetemp=$SCRATCH/pt-std` → PASS.

- [ ] **Step 6 : mesure locale réduite** (RAM : 10^5, pas 10^6) sur `gs_v1_std_live` :

```bash
cd core && DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_std_live CORE_AUTH_MODE=mock \
  CORE_ENV=development CORE_SECRETS_MASTER_KEY="AAECAwQFBgcICQoLDA0ODxAREhMUFRYXGBkaGxwdHh8=" \
  uv run python scripts/measure_tiles.py --rows 100000 --seconds 5 --json $SCRATCH/tiles-1e5.json
```

Écrire `docs/revue/mesures-tuiles-v06.md` :

```markdown
# Mesures des tuiles MVT (v0.6-I, GEO-07)

Rejouable : `core/scripts/measure_tiles.py`. Référence 10^6 : workflow `Tiles bench` (hebdomadaire,
artefact `tiles-bench`, porte P4 bloquante). Remplace `2026-10-16-mesures-rev283-1e6.md` (antérieure à
l'échantillon `hashtextextended` d'AUD-055 et au cache GEO-06).

## Passage local réduit (10^5 entités, machine partagée : valeurs indicatives)

<coller ici le tableau imprimé par le script, la ligne « Débit » et les éventuelles lignes « P4 ✗ »>

## Lecture

- Froide : coût SQL réel (échantillon déterministe trié par hash de la PK sur l'enveloppe, AUD-055).
- En cache : clé de visibilité + lookup ; inclut autorisation, introspection, limites géographiques.
- Résiduel : mesure en processus unique, hors réseau ; la latence Traefik/TLS s'ajoute.
```

Le bloc entre chevrons est **remplacé** par la sortie réelle avant commit (pas de placeholder committé).
Si une porte P4 échoue déjà à 10^5 (froide z5/z8), le consigner dans le rapport de tâche et en Écarts
de clôture ; ne pas modifier `tiles.py` dans cette tâche (hors périmètre : mesure).

- [ ] **Step 7 : commit**

```bash
git add core/scripts/measure_tiles.py core/tests/test_measure_tiles.py core/tests/test_ci_workflows.py \
  .github/workflows/tiles-bench.yml docs/revue/mesures-tuiles-v06.md
git commit -m "perf(tuiles): mesure rejouable froide/en cache/débit et porte P4 hebdomadaire (GEO-07)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 16 : t03-009 — densité honnête à petite échelle, sortie de quarantaine

**Constats :** t03-009 (quarantaine ETL T16, plan maître § 7 X6), REV ouverte par le contrôleur à la
fusion d'ETL (« t03-009 : densité fausse à petite échelle »).

**Diagnostic (lecture du code, piège n°12) :** à z ≤ `CORE_TILE_AGG_MAX_ZOOM` (7), une tuile de plus de
5000 entités n'est **pas** tronquée : elle est agrégée en cellules `point_count` (REV-283a,
`tiles.py:448-471`). Le défaut perçu a deux causes côté shell/test, pas dans le plafond :
1. `addAggregateLayer` (`shell/src/map/mapLayerBuild.ts:403-420`) dessine les cellules avec
   `circle-radius` interpolé **linéairement de 1 à 1000** puis **saturé** : une cellule de 2 000 et
   une de 20 000 points ont le même rayon (22 px). 50k et 500k se ressemblent.
2. Le spec `bigdata.spec.ts:199-217` compte `queryRenderedFeatures({ layers: ["big"] }).length` : la
   couche `big` exclut les cellules (`notAggregated`), qui vivent dans `big__agg` ; il compte des
   objets, pas des entités.

**Files :**
- Modify : `shell/src/map/mapLayerBuild.ts:403-420`
- Create : `shell/src/map/mapLayerBuild.test.ts`
- Modify : `shell/e2e/journeys/t03/bigdata.spec.ts:198-217`, `shell/e2e/quarantine.json` (retrait de l'entrée t03-009)
- Modify : `docs/revue/2026-09-04-backlog.md` (REV t03-009 → fermé)

**Interfaces :**
- Produit : `AGGREGATE_RADIUS: ExpressionSpecification` exporté par `mapLayerBuild.ts` (rayon
  logarithmique en `point_count`, non saturé jusqu'à 10^6).

- [ ] **Step 1 : test rouge** — `shell/src/map/mapLayerBuild.test.ts` :

```ts
// SPDX-License-Identifier: Apache-2.0
import { expression } from "@maplibre/maplibre-gl-style-spec";
import { describe, expect, test } from "vitest";
import { AGGREGATE_RADIUS, addAggregateLayer } from "./mapLayerBuild";

function radius(pointCount: number): number {
  const compiled = expression.createExpression(AGGREGATE_RADIUS);
  if (compiled.result !== "success") throw new Error("expression invalide");
  return compiled.value.evaluate({ zoom: 5 }, {
    type: "Point",
    properties: { point_count: pointCount },
  } as never) as number;
}

describe("t03-009 : rayon des cellules agrégées", () => {
  test("croît sans saturer : 10x plus de points = cercle visiblement plus grand", () => {
    expect(radius(20_000) - radius(2_000)).toBeGreaterThanOrEqual(3);
    expect(radius(200_000) - radius(20_000)).toBeGreaterThanOrEqual(3);
    expect(radius(1)).toBeGreaterThanOrEqual(3);
    expect(radius(1_000_000)).toBeLessThanOrEqual(40);
  });

  test("la couche __agg utilise ce rayon", () => {
    const added: Array<Record<string, unknown>> = [];
    const map = { addLayer: (l: Record<string, unknown>) => added.push(l) };
    addAggregateLayer(map as never, "big", "big", "#000");
    expect((added[0].paint as Record<string, unknown>)["circle-radius"]).toEqual(AGGREGATE_RADIUS);
  });
});
```

Vérifier que `@maplibre/maplibre-gl-style-spec` est résolvable depuis `shell/` (dépendance de
`maplibre-gl`) : `cd shell && node -e "require.resolve('@maplibre/maplibre-gl-style-spec')"`. Sinon,
remplacer l'évaluation par la formule équivalente en TypeScript (`3 + 3 * Math.log(n)` borné) et
comparer l'expression structurellement.

- [ ] **Step 2 : constater l'échec** — `cd shell && npx vitest run src/map/mapLayerBuild.test.ts` → FAIL (`AGGREGATE_RADIUS` non exporté).

- [ ] **Step 3 : implémentation** — `shell/src/map/mapLayerBuild.ts`, avant `addAggregateLayer` :

```ts
// t03-009 : rayon logarithmique en point_count. L'ancienne interpolation linéaire 1 → 1000
// saturait à 22 px : 2 000 et 200 000 points se dessinaient pareil (densité fausse à z ≤ 7).
// ln(1) = 0 → 4 px ; ln(10^6) ≈ 13,8 → 36 px ; +~5 px par facteur 10.
export const AGGREGATE_RADIUS: ExpressionSpecification = [
  "interpolate",
  ["linear"],
  ["ln", ["max", 1, ["get", "point_count"]]],
  0,
  4,
  13.8,
  36,
];
```

et dans `addAggregateLayer`, `"circle-radius": AGGREGATE_RADIUS,`.

- [ ] **Step 4 : vert** — commande du Step 2 → PASS ; `cd shell && npx vitest run src/map` → PASS.

- [ ] **Step 5 : spec E2E** — `shell/e2e/journeys/t03/bigdata.spec.ts`, test t03-009 : remplacer le
commentaire (`// REV-… (ouvert, en quarantaine) : …`) par
`// t03-009 (corrigé v0.6-I) : densité = somme des entités représentées (cellule = point_count).` et
l'évaluation par :

```ts
      rendered[name] = await page.evaluate((find) => {
        const map = eval(find) as any;
        const feats = map.queryRenderedFeatures({ layers: ["big", "big__agg"] }) as any[];
        return feats.reduce((sum, f) => sum + Number(f.properties?.point_count ?? 1), 0);
      }, FIND_MAP);
```

L'assertion `rendered["500k"] / rendered["50k"] > 3` reste. Retirer de `shell/e2e/quarantine.json`
l'entrée dont `"title"` commence par `t03-009`.

Run :

```bash
cd shell && npm run lint:e2e-quarantine && npx eslint e2e/journeys/t03 && npx prettier --check e2e/journeys/t03 e2e/quarantine.json
npx playwright test -c playwright.journeys.config.ts --list e2e/journeys/t03 | grep -c "t03-009"
```

Attendu : lint/format verts ; `1` (le test est de nouveau collecté). Le parcours exige la stack réelle
(volumétrie 500k) : non exécuté ici ; exécution au prochain rejeu `t03` (hors nocturne, cf. ETL T17).

- [ ] **Step 6 : backlog** — dans `docs/revue/2026-09-04-backlog.md`, entrée REV t03-009 :
`**État :** fermé (2026-12-06, v0.6-I tâche 16 : rayon logarithmique des cellules, mesure de densité
par point_count ; rejeu stack réelle t03 à faire)`. Recalculer le sommaire :
`scripts/revue/count-backlog-etat.sh docs/revue/2026-09-04-backlog.md`.

- [ ] **Step 7 : commit**

```bash
git add shell/src/map/mapLayerBuild.ts shell/src/map/mapLayerBuild.test.ts shell/e2e/journeys/t03/bigdata.spec.ts \
  shell/e2e/quarantine.json docs/revue/2026-09-04-backlog.md
git commit -m "fix(shell): densité des cellules agrégées en échelle logarithmique, t03-009 hors quarantaine

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 17 : revue de clôture du couloir v0.6-I

**Constats :** brief (dernière tâche) ; pièges n°1, 2, 4, 6, 12, 14.

**Files :**
- Modify : `CHANGELOG.md` (`## [Unreleased]`), `docs/revue/2026-09-04-backlog.md`,
  `docs/revue/analyse-v1.0/07-geo-standards-ia-sdk.md` (état GEO-01/06/07/08/10/24),
  `docs/revue/audit-2026-10-16/100-reliquats-partiels.md` (AUD-056 côté MVT, AUD-099 cache/index),
  `docs/adr/0032-perimetre-ogc-1-0.md` (tableau des résultats rempli), `docs/superpowers/2026-08-27-historique-execution-continu.md`

- [ ] **Step 1 : portes cœur**

```bash
cd core
uv run ruff check . && uv run ruff format --check .
uv run mypy --strict app/auth app/secrets app/analytics app/copilot app/admin_tools app/roles app/net_pin.py
(uv run mypy app/ || true) | uv run python scripts/mypy_ratchet.py .mypy-baseline.json
uv run lint-imports
CORE_TEST_DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_std uv run pytest \
  tests/test_conformance_registry.py tests/test_ogc_discovery.py tests/test_stac_routes.py tests/test_stac_search.py \
  tests/test_stac_search_strict.py tests/test_stac_serializers.py tests/test_raster_stac.py tests/test_raster_routes.py \
  tests/test_standards_validate.py tests/test_records_iso19139.py tests/test_records_routes.py tests/test_dcat_serializers.py \
  tests/test_teamengine_verdict.py tests/test_ci_workflows.py tests/test_tile_versions_postgis.py tests/test_migration_0280_0281.py \
  tests/test_tile_cache.py tests/test_features_tiles_cache.py tests/test_features_tiles_cache_postgis.py tests/test_features_tiles.py \
  tests/test_features_tiles_postgis.py tests/test_features_tiles_agg_points_postgis.py tests/test_features_tiles_bin_postgis.py \
  tests/test_features_tiles_guest_access_postgis.py tests/test_oracle_tiles_postgis.py tests/test_ows_wfs.py tests/test_ows_wms.py \
  tests/test_collection_indexes_routes.py tests/test_collection_indexes_jobs_postgis.py tests/test_measure_tiles.py \
  tests/test_settings.py tests/test_deployability.py tests/test_feature_inventory.py tests/test_error_codes.py \
  -q --basetemp=$SCRATCH/pt-std
```

Attendu : tout vert (le nom du script de cliquet mypy est celui de `ci.yml`, job `core`).

- [ ] **Step 2 : portes shell**

```bash
cd shell
npm run lint && npm run format:check
npx vitest run src/shell/CollectionIndexesSection.test.tsx src/shell/EditCollectionPanel.test.tsx src/map/mapLayerBuild.test.ts src/i18n/domains.test.ts
npx tsc --noEmit
npx playwright test -c playwright.journeys.config.ts --list e2e/journeys/t03 | tail -1
```

- [ ] **Step 3 : CI** — `docker run --rm -v "$PWD:/repo" -w /repo rhysd/actionlint:latest .github/workflows/ci.yml .github/workflows/tiles-bench.yml` ;
`bash -n scripts/ci/ogc-conformance.sh && uvx --from shellcheck-py shellcheck scripts/ci/ogc-conformance.sh`.

- [ ] **Step 4 : régénération** — OpenAPI + types TS (incantation `CLAUDE.md`) : diff vide attendu
(déjà committé par tâche) ; `docker compose config | grep -n "CORE_TILE_CACHE_BYTES"` (lecture de la
config, **sans** `up`) : la variable est dans l'`environment:` du service `core` (piège n°2).

- [ ] **Step 5 : jumelles (piège n°14)** — vérifier et consigner dans le rapport :
  - toute route qui sert des octets MVT passe par `get_collection_tile` (`grep -rn "ST_AsMVT" core/app`
    → seulement `features/tiles.py` ; WMS/WFS n'émettent pas de MVT) ;
  - toute écriture de collection passe par la table (trigger), y compris `TRUNCATE` de
    `writer.collection` en mode remplacement ;
  - `apply_collection_ddl` reste le seul point de DDL (`grep -rn "apply_collection_ddl" core/app`) ;
  - `get_raster_catalog` est la seule voie raster dans `app/stac` (`grep -rn "raster" core/app/stac`).

- [ ] **Step 6 : premier passage CI réel** — après poussée de la branche par le contrôleur, lire le job
`ogc-conformance` : pour chaque échec TeamEngine appliquer la règle de la tâche 7 Step 9 (corriger le
cœur, exception ETS documentée, ou retrait de classe du registre et de l'ADR) ; remplir le tableau de
résultats de l'ADR 0032. Un job rouge n'est jamais fusionné.

- [ ] **Step 7 : documents** —
  - `CHANGELOG.md` (`## [Unreleased]`) : **Ruptures** : `/conformance` ne déclare plus
    `cql2/advanced-comparison-operators` ni `cql2/temporal-functions` ; STAC : `limit` invalide → 400
    (était 422), `datetime` exige un instant RFC 3339 avec fuseau ; **Ajouts** : assets STAC (`data`,
    `cog`), collection `geostudio-rasters`, `GET /v1/raster/{item_id}/cog`, cache serveur des tuiles
    (`CORE_TILE_CACHE_BYTES`, en-tête `X-Tile-Cache`), index d'attribut déclaratifs
    (`/v1/collections/{id}/indexes`, migrations 0280-0281), job CI `ogc-conformance`, workflow
    `Tiles bench`.
  - Backlog : nouvelles REV pour chaque reliquat de l'Écarts ci-dessous non fermé ; sommaire recalculé.
  - `07-geo-standards-ia-sdk.md` : colonne état des constats GEO-01/06/07/08/10/24 (fermé/partiel + référence).
  - `100-reliquats-partiels.md` : AUD-056 (MVT) fermé ; AUD-099 « cache de tuiles » et « index déclaratifs » fermés.
  - Historique continu : entrée détaillée du couloir. **Aucune** ligne dans `CLAUDE.md` § Livré
    (le contrôleur la pose à la fusion).

- [ ] **Step 8 : commit**

```bash
git add CHANGELOG.md docs/revue/2026-09-04-backlog.md docs/revue/analyse-v1.0/07-geo-standards-ia-sdk.md \
  docs/revue/audit-2026-10-16/100-reliquats-partiels.md docs/adr/0032-perimetre-ogc-1-0.md \
  docs/superpowers/2026-08-27-historique-execution-continu.md
git commit -m "docs(revue): clôture du couloir v0.6-I standards et tuiles

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

## Écarts

### Constats du périmètre déjà corrigés (piège n°12)

- **stac-api-validator est déjà en CI** depuis le 2026-09-06 (`.github/workflows/ci.yml:183-280`, job
  `stac-conformance`, bloquant sur core/collections/features). Le rapport GEO (« grep pystac/stac-validator = 0 »)
  se trompe ; seul item-search restait non bloquant → tâche 2.
- **SHACL DCAT-AP est déjà exécuté sur la sortie réelle des routes** (`core/tests/test_dcat_integration.py:84-111`,
  shapes officielles vendues, `conftest.py:204`) dans `core-tests`. La tâche 7 l'ajoute seulement contre
  le `core` vivant du job de conformité (même fonction que pytest).
- XSD WMS/WMTS/SLD déjà en place (`test_ows_wms.py`, `test_styles.py`) ; seul ISO 19139 manquait (tâche 6).
- GEO-23 (Martin) : retiré par le couloir URG (commits `27434ec8`, `a9190a7f` dans `v1/urg`).
- bbox+intersects exclusifs, bornes lat/lon, `miny > maxy` : déjà refusés (`stac/routes.py:_check_search`, `app/bbox.py`).

### Reportés (raison)

- **cql2-json, STAC 1.1** (GEO-25), **TMS supplémentaires** (GEO-26), **PMTiles** (GEO-27) : hors des lignes
  du périmètre ; gelés comme frontières dans l'ADR 0032.
- **ETS WFS 2.0** (`ogccite/ets-wfs20:1.43-teamengine-6.0.0-RC2` existe) : le WFS est lecture seule à une
  `typeName` et ne prétend à aucune classe ; frontière ADR, pas de test.
- **Records** : aucune ETS publiée (`ogccite/ets-ogcapi-records10` absent de Docker Hub au 2026-12-06) → preuve pytest.
- **Asset de téléchargement au niveau collection vecteur** : l'export complet est `POST /collections/{id}/export`
  (asynchrone) — un asset STAC doit être un `GET` ; non fait (l'asset par item suffit pour P1).
- **Rasters dans une recherche `intersects`** : exclus (bbox seulement) ; documenté ADR 0032.
- **Cache de tuiles partagé entre réplicas** : post-1.0 (D1 instance dédiée, HA hors périmètre).
- **Collision d'identifiant** : une collection vecteur nommée `geostudio-rasters` serait masquée dans STAC
  quand le raster est activé ; non bloqué à la création (cas improbable, REV à ouvrir si signalé).
- `tenant_id` de `collection_tile_versions` nullable et sans `audit_log` : table technique, écrite par
  trigger à partir d'écritures déjà auditées ; une table physique peut porter plusieurs tenants.

### Hypothèses à vérifier en premier (piège n°3)

- **H1 — OpenAPI 3.1 et les ETS.** ets-ogcapi-features10 utilise un parseur OpenAPI 3.0
  (issue amont #92 « openapi-parser 4.0.4 », #101 « OpenAPI 3.0 » ouverte) ; la suite Tiles 1.2 a un
  groupe « OpenAPI Specification 3.0 ». Le document du cœur est en 3.1.0 et le `service-desc` devient
  `version=3.1` (GEO-24) : les tests `apidefinition` peuvent échouer. Règle : défaut de l'ETS → ligne
  dans `scripts/ci/teamengine-exceptions.txt` avec l'issue amont et mention dans l'ADR ; ne **pas**
  rétrograder le document en 3.0 (couloir H possède l'export OpenAPI).
- **H2 — noms d'arguments de l'ETS Tiles** : le formulaire CTL utilise `tilematrixsetdefinitionuri`,
  `urltemplatefortiles`, `tilematrix`, `min/maxtilerow`, `min/maxtilecol` ; l'énumération Java
  `TestRunArg` déclare `TILE_MATRIX_SET_DEFINITION_URI` (→ `tile_matrix_set_definition_uri`). Tester
  les deux formes ; garder celle qui produit PASS > 0.
- **H3 — format de la réponse REST `application/xml`** : supposé = XML TestNG (`<testng-results>`,
  `<test-method status=…>`). Si c'est un autre XML (EARL/RDF), adapter `teamengine_verdict.py` et ses
  fixtures avant toute autre chose.
- **H4 — WMS 1.3 ETS** (`wms13`, CTL) : peut poser des questions interactives ou exiger des données
  CITE ; d'où le statut **informatif**. À rendre bloquant si 0 échec au premier passage.
- **H5 — `uri_mapper` de xmlschema 4.3.2** : présent dans le source (`xmlschema.validators.schemas`),
  passé en `**kwargs` ; s'il est ignoré, réécrire en relatif les `schemaLocation` des schémas vendus.
- **H6 — `statement_timeout` des connexions du worker** pour `CREATE INDEX CONCURRENTLY` (tâche 13) :
  aucun `SET` possible sans fuite à travers PgBouncer ; mesurer et documenter.
- **H7 — forme des limites géographiques** passées à `rls_scope` (tests de la tâche 11) : liste de
  géométries GeoJSON par table, à confirmer contre `_GEO_LIMIT_FUNCTION_SQL` / `resolve_geo_limits`.
- **H8 — état des fichiers après v0.2.1 → v0.5** : ce plan est écrit contre `dev` @ `4614083c`. Avant
  chaque tâche, relire les lignes citées (`features/tiles.py`, `stac/routes.py`, `ci.yml`,
  `EditCollectionPanel.tsx`) : CORE (Settings, `ApiError`), DATA (oracle tuiles), ETL (quarantaine,
  file `maintenance`) et SHELL (DTO, stubs) les auront modifiés.
- **Images ETS : amd64 seulement** (Docker Hub) : le job `ogc-conformance` tourne sur `ubuntu-latest`
  (amd64) ; ne jamais le déplacer sur la porte arm64.
- **Échéance de quarantaine** : l'entrée t03-009 de `shell/e2e/quarantine.json` fait échouer
  `lint:e2e-quarantine` 14 jours après la fusion d'ETL (règle ETL T9) ; si ce couloir démarre plus tard,
  le contrôleur doit prolonger ou exécuter la tâche 16 en premier.
