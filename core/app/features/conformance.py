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

Surface = Literal["features", "tiles", "stac", "records", "processes"]

_F1 = "http://www.opengis.net/spec/ogcapi-features-1/1.0/conf"
_F2 = "http://www.opengis.net/spec/ogcapi-features-2/1.0/conf"
_F3 = "http://www.opengis.net/spec/ogcapi-features-3/1.0/conf"
_F4 = "http://www.opengis.net/spec/ogcapi-features-4/1.0/conf"
_CQL2 = "http://www.opengis.net/spec/cql2/1.0/conf"
_T1 = "http://www.opengis.net/spec/ogcapi-tiles-1/1.0/conf"
_TMS = "http://www.opengis.net/spec/tms/2.0/conf"
_STAC = "https://api.stacspec.org/v1.0.0"
_REC = "http://www.opengis.net/spec/ogcapi-records-1/1.0/conf"
_PROC = "http://www.opengis.net/spec/ogcapi-processes-1/1.0/conf"

ETS_FEATURES = "ets:ogcapi-features-1.0"
ETS_TILES = "ets:ogcapi-tiles-1.0"


@dataclass(frozen=True)
class ConformanceClass:
    uri: str
    surface: Surface
    evidence: str


REGISTRY: tuple[ConformanceClass, ...] = (
    # Features Part 1 + Part 2 : ets-ogcapi-features10 1.9 (tests « Core » et « Coordinate
    # Reference Systems by Reference »). conf/oas30 : le lien service-desc pointe le document
    # 3.0 dérivé (/v1/api, app/features/oas30.py) que l'ETS valide (ADR 0032, 2026-12-07).
    ConformanceClass(f"{_F1}/core", "features", ETS_FEATURES),
    ConformanceClass(f"{_F1}/oas30", "features", ETS_FEATURES),
    ConformanceClass(f"{_F1}/geojson", "features", ETS_FEATURES),
    ConformanceClass(f"{_F2}/crs", "features", ETS_FEATURES),
    # Part 4 et Part 3/CQL2 : aucune ETS officielle publiée (ADR 0032).
    ConformanceClass(
        f"{_F4}/create-replace-delete", "features", "pytest:tests/test_features_routes_write.py"
    ),
    ConformanceClass(f"{_F3}/filter", "features", "pytest:tests/test_features_cql2.py"),
    ConformanceClass(f"{_F3}/features-filter", "features", "pytest:tests/test_features_cql2.py"),
    ConformanceClass(f"{_F3}/queryables", "features", "pytest:tests/test_ogc_discovery.py"),
    ConformanceClass(f"{_CQL2}/cql2-text", "features", "pytest:tests/test_features_cql2.py"),
    ConformanceClass(f"{_CQL2}/basic-cql2", "features", "pytest:tests/test_features_cql2.py"),
    ConformanceClass(
        f"{_CQL2}/basic-spatial-functions", "features", "pytest:tests/test_features_cql2.py"
    ),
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
    # Processes Part 1 (I01) : annoncées seulement quand CORE_ETL_ENABLED monte les routes ;
    # ets-ogcapi-processes10 jamais jouée ici (preuve pytest, ADR 0032).
    ConformanceClass(f"{_PROC}/core", "processes", "pytest:tests/test_ogc_processes.py"),
    ConformanceClass(
        f"{_PROC}/ogc-process-description", "processes", "pytest:tests/test_ogc_processes.py"
    ),
    ConformanceClass(f"{_PROC}/json", "processes", "pytest:tests/test_ogc_processes.py"),
)

# Annoncées en v0.2 puis retirées (ADR 0032) : implémentation partielle (ACCENTI absent ;
# 5 fonctions temporelles sur 14). Ne jamais les réintroduire sans ETS ni implémentation complète.
REMOVED_CLASSES = frozenset(
    {f"{_CQL2}/advanced-comparison-operators", f"{_CQL2}/temporal-functions"}
)


def announced(surface: Surface) -> list[str]:
    return [c.uri for c in REGISTRY if c.surface == surface]
