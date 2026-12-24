# SPDX-License-Identifier: Apache-2.0
"""Dépendances injectables des routes de collections (introspection, DDL, S3,
emprise, compteur) : surchargées en test et câblées par bootstrap/wiring.py."""

import contextlib
from collections.abc import Callable, Iterator, Sequence
from typing import Any

from fastapi import Depends
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.collections.introspection import Introspector, TableInfo
from app.collections.models import Collection
from app.configs.geo_limits_dep import get_request_geo_limits
from app.settings import get_settings
from app.sharing.geo_limits import GeoLimits, set_geo_limits_guc


def get_introspector() -> Introspector:  # overridé en test ; task 7 branche le vrai
    from app.collections.introspection_pg import introspect_table

    return introspect_table


def get_ddl_applier() -> Callable[[Session, str], None]:  # task 8 branche le vrai
    from app.collections.ddl import apply_collection_ddl

    return apply_collection_ddl


def get_table_lister() -> Callable[[Session], list[str]]:  # overridé en test
    from app.collections.introspection_pg import list_public_tables

    return list_public_tables


def get_s3_client() -> Any:  # overridé dans main.py quand S3_* est configuré
    # Redéfini localement (comme app.attachments.routes.get_s3_client, cf.
    # commentaire pyproject.toml sur "app.attachments.routes ->
    # app.ingestion.storage") plutôt qu'importé depuis app.attachments —
    # app.attachments est AU-DESSUS d'app.collections dans le contrat de
    # couches, l'importer créerait une exemption de plus. Clé d'override
    # DISTINCTE de attachments_routes.get_s3_client (SP-42/
    # F-securite-tenant-rls-03) : unregister_collection en a besoin pour
    # purger les pièces jointes d'une collection avant sa suppression.
    raise RuntimeError("S3 client dependency not configured")


def get_attachments_bucket() -> str:
    # Duplique app.attachments.routes.get_attachments_bucket (même raison
    # que get_s3_client ci-dessus : éviter une exemption de couches pour un
    # simple accès à une variable d'environnement).
    return get_settings().s3_attachments_bucket


def get_extent_provider(geo_limits: GeoLimits = Depends(get_request_geo_limits)) -> Any:
    """Défaut : emprise réelle sous rls_scope. app.collections ne peut pas
    importer app.features (couche supérieure) — le scope RLS vit donc en
    double minimal ici : les deux SET sont inline (3 lignes), pas d'import.
    `provider.many` : emprises d'une page de collections en une requête."""
    from sqlalchemy import text as _text

    from app.collections.extent import bounded_table_extent, table_extents

    @contextlib.contextmanager
    def scope(session: Session, tenant_id: str) -> Iterator[None]:
        session.execute(_text("SELECT set_config('app.tenant_id', :tid, true)"), {"tid": tenant_id})
        set_geo_limits_guc(session, geo_limits)  # GAP-27 : l'emprise est celle du visible
        session.execute(_text("SET LOCAL ROLE gis_rls"))
        try:
            yield
        finally:
            session.info.pop("geo_limits", None)  # cf. app.features.rls.rls_scope
            try:
                session.execute(_text("RESET ROLE"))
            except DBAPIError as exc:
                # Transaction avortée par l'échec de l'emprise (25P02) : le
                # RESET échouerait et masquerait l'erreur d'origine ; le
                # rollback rend le rôle. Tout autre échec remonte (même
                # discipline que app/features/rls.py).
                if getattr(exc.orig, "sqlstate", None) != "25P02":
                    raise

    def provider(session: Session, info: TableInfo, tenant_id: str) -> list[float] | None:
        with scope(session, tenant_id):
            return bounded_table_extent(session, info)

    def many(
        session: Session, cols: Sequence[Collection], tenant_id: str
    ) -> dict[str, list[float]]:
        with scope(session, tenant_id):
            return table_extents(session, cols)

    provider.many = many  # type: ignore[attr-defined]  # attribut lu par _page_extents
    return provider


def get_feature_counter() -> Callable[[Session, str], int]:
    """Défaut : COUNT(*) réel sur la table backing. Pas de scope RLS ici (contrairement à
    get_extent_provider) : à l'enregistrement, on veut le compte physique
    total de la table, pas une vue filtrée par tenant — RLS ne s'applique
    de toute façon qu'après apply_ddl, déjà passé à ce stade."""
    from sqlalchemy import text as _text

    from app.sql_ident import quote_ident

    def counter(session: Session, table_name: str) -> int:
        t = quote_ident(session, table_name)
        return int(session.execute(_text(f"SELECT count(*) FROM public.{t}")).scalar_one())

    return counter
