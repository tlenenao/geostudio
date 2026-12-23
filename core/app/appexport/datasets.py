# SPDX-License-Identifier: Apache-2.0
"""AUD-003 : une DataSource liée à un dataset (`datasetId`, `layer=""`) est
résolue vers la collection du dataset avant garde/gel/snapshot — jamais de
lecture de `source.layer` brut dans appexport. Même règle que
app.configs.guest_access.resolve_guest_scope (cloisonnement tenant via
get_access_facts). Idempotent."""

from typing import Any

from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.analytics.aggregate import (
    AggregateRequestBody,
    UnknownAggregateField,
    resolve_dimensions,
    resolve_metrics,
)
from app.configs import repository as configs_repo
from app.configs.schemas import _DATASET_FILTER_KEY, DATASET_FILTER_RESERVED_KEYS, BuilderConfig
from app.items import repository as items_repo


def _filter_key(key: str) -> bool:
    m = _DATASET_FILTER_KEY.match(key)
    if m is None:
        return False
    return "__" not in m.group(1) and m.group(1) not in DATASET_FILTER_RESERVED_KEYS


def attribute_filters(query: dict) -> dict[str, str]:
    """Filtres attributaires scalaires d'une source (égalité, `__in`, `__gte`, `__lte`) :
    mêmes clés que le filtre d'un dataset (DATA-13), hors clés réservées. Même règle
    que le shell (`_queryParams`) : chaîne non vide, nombre ou booléen, en texte."""
    out: dict[str, str] = {}
    for key, value in query.items():
        if not _filter_key(key) or value is None or value == "":
            continue
        if isinstance(value, bool):
            out[key] = "true" if value else "false"
        elif isinstance(value, (str, int, float)):
            out[key] = str(value)
    return out


def has_attribute_filters(query: dict) -> bool:
    """Garde de l'export autoporté : tout filtre scalaire, ou toute liste non vide sur une
    clé de filtre (prudent : refusée même si le shell l'ignore à l'exécution)."""
    return bool(attribute_filters(query)) or any(
        _filter_key(k) and isinstance(v, list) and v for k, v in query.items()
    )


def _resolve_semantics(query: dict, payload: Any) -> dict:
    """DATA-13 : métriques nommées (dont ratios) et dimensions du dataset réécrites en
    mesures explicites et groupBy, pour que la source gelée (sans dataset) reste
    exécutable par le mini-serveur. Lève UnknownAggregateField/ValidationError."""
    keys = ("measures", "dimensions", "groupBy", "bucket")
    body = AggregateRequestBody.model_validate({k: query[k] for k in keys if k in query})
    body = resolve_dimensions(resolve_metrics(body, payload.metrics), payload.dimensions)
    out = {k: v for k, v in query.items() if k != "dimensions"}
    if body.measures is not None:
        out["measures"] = [m.model_dump(exclude_none=True) for m in body.measures]
    for key in ("groupBy", "bucket"):
        if getattr(body, key) is not None:
            out[key] = getattr(body, key)
    return out


def resolve_dataset_sources(
    session: Session, *, tenant_id: str, config: BuilderConfig
) -> tuple[BuilderConfig, list[str]]:
    reasons: list[str] = []
    sources = []
    for source in config.dataSources:
        if source.type not in ("features", "statistics") or not source.datasetId:
            sources.append(source)
            continue
        facts = items_repo.get_access_facts(session, tenant_id=tenant_id, item_id=source.datasetId)
        ds = configs_repo.get_config_by_item(session, source.datasetId) if facts else None
        payload = ds.config.dataset if ds is not None and ds.kind == "dataset" else None
        if payload is None:
            reasons.append(f"source '{source.id}' : dataset '{source.datasetId}' introuvable")
            sources.append(source)
        elif payload.source != "collection" or not payload.collectionId:
            reasons.append(
                f"source '{source.id}' : l'export ne supporte que les datasets adossés "
                "à une collection (dataset ArcGIS non exportable : lecture live d'un service tiers)"
            )
            sources.append(source)
        else:
            # DATA-13 : le filtre du dataset suit la source gelée (prioritaire, comme le shell).
            query = {**source.query, **payload.filters}
            if source.type == "statistics":
                try:
                    query = _resolve_semantics(query, payload)
                except (UnknownAggregateField, ValidationError) as exc:
                    reasons.append(f"source '{source.id}' : requête du dataset invalide ({exc})")
                    sources.append(source)
                    continue
            sources.append(
                source.model_copy(
                    update={"layer": payload.collectionId, "datasetId": None, "query": query}
                )
            )
    return config.model_copy(update={"dataSources": sources}), reasons
