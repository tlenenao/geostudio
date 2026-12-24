# SPDX-License-Identifier: Apache-2.0
"""Dépendances injectables des routes Features (repository, scope RLS, masquage,
lac DuckDB, hooks de relations, démarreur d'export) : surchargées en test et câblées
par bootstrap/wiring.py."""

import functools
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from types import ModuleType
from typing import Any

from duckdb import DuckDBPyConnection
from fastapi import Depends
from sqlalchemy.orm import Session

from app.auth.dependency import get_current_user_optional
from app.collections.deps import get_introspector
from app.collections.introspection import Introspector
from app.collections.models import Collection
from app.collections.sensitive import has_sensitive_privilege
from app.configs.geo_limits_dep import get_request_geo_limits
from app.db import get_session
from app.features.rls import RlsScope
from app.settings import get_settings
from app.sharing.geo_limits import GeoLimits
from app.users.models import User


def get_features_repo() -> ModuleType:  # overridable en test
    from app.features import repository

    return repository


@contextmanager
def null_rls_scope(
    session: Session, tenant_id: str, *, masked: bool = False, geo_limits: GeoLimits | None = None
) -> Iterator[None]:  # scope nul (tests sans rôles/GUC)
    yield


class _NoRelationHooks:
    """ARC-21 : points d'extension des relations entre collections (clé étrangère
    logique à l'écriture, politique de suppression). Câblés dans main.py par
    app.relations (couche au-dessus de features : injection, pas d'import)."""

    def check_write(
        self,
        session: Session,
        user: User,
        col: Collection,
        properties: dict[str, Any],
        fid: str | int,
        rls: RlsScope,
    ) -> None:
        return None

    def before_update(
        self,
        session: Session,
        user: User,
        col: Collection,
        fid: str | int,
        properties: dict[str, Any],
        rls: RlsScope,
    ) -> None:
        return None

    def before_delete(
        self, session: Session, user: User, col: Collection, fid: str | int, rls: RlsScope, s3: Any
    ) -> None:
        return None


def get_relation_hooks() -> Any:  # overridé dans main.py
    return _NoRelationHooks()


def get_rls_scope(
    geo_limits: GeoLimits = Depends(get_request_geo_limits),
) -> RlsScope:  # overridable en test
    """Scope RLS lié aux limites géographiques de la requête (GAP-27) : chaque
    `rls(session, tenant, ...)` des routes (features, tuiles, STAC, DCAT) est
    donc limité sans que le site d'appel ait à y penser (fail-closed)."""
    from app.features.rls import rls_scope

    return functools.partial(rls_scope, geo_limits=geo_limits)


def get_feature_exists(
    introspect: Introspector = Depends(get_introspector),
    repo: ModuleType = Depends(get_features_repo),
    rls: RlsScope = Depends(get_rls_scope),
) -> Callable[[Session, Collection, Any], bool]:
    """Contrôle d'existence d'une ligne pour app.attachments (M1) : même porte que la lecture
    (RLS + limites géographiques) ; ne rend jamais la ligne."""

    def exists(session: Session, col: Collection, fid: str | int) -> bool:
        info = introspect(session, col.table_name)
        with rls(session, col.tenant_id):
            return repo.get_feature(session, info, fid=str(fid)) is not None

    return exists


def get_masked_for_user(
    user: User | None = Depends(get_current_user_optional),
    session: Session = Depends(get_session, scope="function"),
) -> bool:
    """Verdict de masquage colonne (GAP-22) pour la requête courante — jamais
    faire confiance à un lecteur anonyme pour du sensible."""
    if user is None:
        return True
    # Volet privilège seul ; l'exception propriétaire se règle par collection
    # (`unmask_for_owner`, appelée là où `col` est résolue).
    return not has_sensitive_privilege(session, user)


def get_duckdb_connection_factory() -> Callable[[], DuckDBPyConnection]:  # overridé en test
    from app.analytics.duckdb_conn import open_connection

    def factory() -> DuckDBPyConnection:
        return open_connection(
            endpoint_url=get_settings().required("s3_endpoint_url"),
            access_key=get_settings().required("s3_access_key"),
            secret_key=get_settings().required("s3_secret_key"),
        )

    return factory


def get_analytics_base_uri() -> str:  # overridé en test (pointe un répertoire tmp_path local)
    bucket = get_settings().s3_cdc_bucket
    return f"s3://{bucket}/cdc"


def get_export_job_starter() -> Callable[
    ..., Any
]:  # câblé dans main.py (app.dataexport) : pas d'arête vers le haut
    raise RuntimeError("collection export job starter not configured")
