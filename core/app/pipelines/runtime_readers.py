# SPDX-License-Identifier: Apache-2.0
"""Lecteurs externes d'un pipeline (découpés de app.pipelines.runtime, Q01) : connecteurs
(REST, PostgreSQL, SQL Server, Oracle, stockage objet), fichier local, et verrouillage de
l'accès externe DuckDB qui suit leur matérialisation. Enregistrés dans
app.pipelines.registries.READERS via les réexports de app.pipelines.runtime.

reader.collection reste dans runtime.py : des tests remplacent ses dépendances
(`_require_readable_collection_id`, `wait_for_lake`…) sur le module runtime, et un nom
global se résout dans le module où la fonction est définie."""

from typing import Any

import duckdb
from duckdb import DuckDBPyConnection
from sqlalchemy.orm import Session

from app.auth.dependency import is_pipeline_file_io_enabled
from app.pipelines import connector_runtime
from app.pipelines.errors import PipelineRuntimeError
from app.pipelines.ops.schemas import (
    ReaderConnectorBlobParams,
    ReaderConnectorMssqlParams,
    ReaderConnectorOracleParams,
    ReaderConnectorPostgresParams,
    ReaderConnectorRestParams,
    ReaderFileParams,
)
from app.pipelines.runtime_common import _ql
from app.sql_ident import quote_ident_duckdb as _qi
from app.users.models import User


def _read_connector_rest(
    conn: DuckDBPyConnection,
    *,
    session: Session,
    tenant_id: str,
    node_id: str,
    params: dict[str, Any],
    view_name: str,
    user: User,
    base_uri: str,
) -> int:
    """reader.connector.rest (registre READERS) — même comportement que
    l'ancienne branche inline de _prepare(). `user`/`base_uri` ignorés
    (ce reader n'en a pas besoin) : présents uniquement pour que READERS
    expose un appel uniforme à _prepare() (cf. app.pipelines.registries)."""
    p = ReaderConnectorRestParams.model_validate(params)
    resolver = connector_runtime.PostgresSecretResolver(session, tenant_id, user)
    try:
        connector_runtime.materialize_rest_connector(
            conn,
            secret_resolver=resolver,
            node_id=node_id,
            params=p,
            view_name=view_name,
        )
    except connector_runtime.ConnectorRuntimeError as exc:
        raise PipelineRuntimeError(str(exc)) from exc
    return 4326


def _read_connector_postgres(
    conn: DuckDBPyConnection,
    *,
    session: Session,
    tenant_id: str,
    node_id: str,
    params: dict[str, Any],
    view_name: str,
    user: User,
    base_uri: str,
) -> int:
    """reader.connector.postgres (registre READERS) — pendant de
    _read_connector_rest ci-dessus, même rationale."""
    p = ReaderConnectorPostgresParams.model_validate(params)
    resolver = connector_runtime.PostgresSecretResolver(session, tenant_id, user)
    try:
        connector_runtime.materialize_postgres_connector(
            conn,
            secret_resolver=resolver,
            node_id=node_id,
            params=p,
            view_name=view_name,
        )
    except connector_runtime.ConnectorRuntimeError as exc:
        raise PipelineRuntimeError(str(exc)) from exc
    return 4326


def _read_connector_mssql(
    conn: DuckDBPyConnection,
    *,
    session: Session,
    tenant_id: str,
    node_id: str,
    params: dict[str, Any],
    view_name: str,
    user: User,
    base_uri: str,
) -> int:
    """reader.connector.mssql (registre READERS) — pendant de
    _read_connector_postgres, même rationale
    (Vague 2 §6.1)."""
    p = ReaderConnectorMssqlParams.model_validate(params)
    resolver = connector_runtime.PostgresSecretResolver(session, tenant_id, user)
    try:
        connector_runtime.materialize_mssql_connector(
            conn,
            secret_resolver=resolver,
            node_id=node_id,
            params=p,
            view_name=view_name,
        )
    except connector_runtime.ConnectorRuntimeError as exc:
        raise PipelineRuntimeError(str(exc)) from exc
    return 4326


def _read_connector_oracle(
    conn: DuckDBPyConnection,
    *,
    session: Session,
    tenant_id: str,
    node_id: str,
    params: dict[str, Any],
    view_name: str,
    user: User,
    base_uri: str,
) -> int:
    """reader.connector.oracle (registre READERS) — pendant de
    _read_connector_mssql, même rationale (Vague 2 §6.1)."""
    p = ReaderConnectorOracleParams.model_validate(params)
    resolver = connector_runtime.PostgresSecretResolver(session, tenant_id, user)
    try:
        connector_runtime.materialize_oracle_connector(
            conn,
            secret_resolver=resolver,
            node_id=node_id,
            params=p,
            view_name=view_name,
        )
    except connector_runtime.ConnectorRuntimeError as exc:
        raise PipelineRuntimeError(str(exc)) from exc
    return 4326


def _read_connector_blob(
    conn: DuckDBPyConnection,
    *,
    session: Session,
    tenant_id: str,
    node_id: str,
    params: dict[str, Any],
    view_name: str,
    user: User,
    base_uri: str,
) -> int:
    """reader.connector.blob (registre READERS) — pendant de
    _read_connector_oracle/_read_connector_mssql, même rationale (Vague 2 §6.1, Task 15)."""
    p = ReaderConnectorBlobParams.model_validate(params)
    resolver = connector_runtime.PostgresSecretResolver(session, tenant_id, user)
    try:
        connector_runtime.materialize_blob_connector(
            conn,
            secret_resolver=resolver,
            node_id=node_id,
            params=p,
            view_name=view_name,
        )
    except connector_runtime.ConnectorRuntimeError as exc:
        raise PipelineRuntimeError(str(exc)) from exc
    return 4326


_GEOMETRY_DECODERS = {
    "wkt": "ST_GeomFromText({c})",
    "wkb_hex": "ST_GeomFromHEXEWKB({c})",
    "geojson": "ST_GeomFromGeoJSON({c})",
}


def _decode_connector_geometry(
    conn: DuckDBPyConnection, view_name: str, params: dict[str, Any]
) -> int | None:
    """AUD-082 : décode `geometryColumn` d'un reader connecteur en colonne `geometry`.
    Retourne le SRID déclaré, ou None si aucune colonne géométrie n'est configurée."""
    col = params.get("geometryColumn")
    if not col:
        return None
    cols = [d[0] for d in conn.execute(f"DESCRIBE {_qi(view_name)}").fetchall()]
    if col not in cols:
        raise PipelineRuntimeError(f"colonne géométrie {col!r} absente (colonnes : {cols})")
    expr = _GEOMETRY_DECODERS[params.get("geometryFormat", "wkt")].format(c=_qi(col))
    raw = f"{view_name}__raw"
    conn.execute(f"ALTER TABLE {_qi(view_name)} RENAME TO {_qi(raw)}")
    exclude = f"{_qi(col)}, geometry" if "geometry" in cols and col != "geometry" else _qi(col)
    conn.execute(
        f"CREATE TEMP TABLE {_qi(view_name)} AS "
        f"SELECT * EXCLUDE ({exclude}), {expr} AS geometry FROM {_qi(raw)}"
    )
    conn.execute(f"DROP TABLE {_qi(raw)}")
    return int(params.get("geometrySrid", 4326))


def _read_file(
    conn: DuckDBPyConnection,
    *,
    session: Session,
    tenant_id: str,
    node_id: str,
    params: dict[str, Any],
    view_name: str,
    user: User,
    base_uri: str,
) -> int:
    """reader.file (registre READERS, design desktop-etl §3) — matérialise
    un fichier local via ST_Read() (DuckDB spatial/GDAL), même détection de
    la colonne géométrie par TYPE (jamais par nom) que
    _materialize_reader (cf. en-tête du module) ; comme elle, élimine aussi
    "fid" — colonne d'identifiant de ligne synthétique imposée
    par la spec OGC GeoPackage sur tout .gpkg — pour la même raison : un
    writer.collection en aval la rejette comme "unknown property 'fid'".
    session/tenant_id/node_id/user/base_uri ignorés (même convention que
    _read_connector_rest) : accès disque local, jamais de collection ni de
    secret. S'exécute dans la boucle reader de _prepare(), AVANT
    _lock_down() : aucun besoin d'un répertoire autorisé, contrairement à
    writer.file."""
    if not is_pipeline_file_io_enabled():
        raise PipelineRuntimeError("reader.file requires CORE_PIPELINE_FILE_IO_ENABLED=true")
    p = ReaderFileParams.model_validate(params)
    _refuse_virtual_path("reader.file", p.path)
    probe_cols = conn.execute(f"SELECT * FROM ST_Read({_ql(p.path)}) LIMIT 0").description
    geom_cols = [d[0] for d in probe_cols if d[1].id == "geometry"]
    if not geom_cols:
        raise PipelineRuntimeError(f"reader.file: '{p.path}' has no geometry column")
    geom_col = geom_cols[0]
    # "fid"/"OGC_FID" (comparés sans casse, comme _write_file) sont les noms
    # synthétiques que GeoPackage/GDAL réservent à leur propre identifiant de
    # ligne — un writer.collection en aval les rejette comme propriété
    # inconnue s'ils survivent.
    other_cols = [
        d[0] for d in probe_cols if d[0] != geom_col and d[0].lower() not in ("fid", "ogc_fid")
    ]
    if geom_col.lower() != "geometry" and any(c.lower() == "geometry" for c in other_cols):
        # Collision de nom : une colonne non-géométrique du fichier s'appelle
        # déjà "geometry" (ex. properties.geometry dans un GeoJSON) — DuckDB
        # a alors renommé la VRAIE colonne géométrie (ex. "geom") pour éviter
        # le doublon. Sans ce garde, l'alias "AS geometry" ci-dessous
        # écraserait silencieusement la colonne réelle par cet attribut
        # utilisateur (corruption silencieuse, vérifiée empiriquement). La
        # comparaison est insensible à la casse : DuckDB résout les
        # identifiants sans respecter la casse, donc une variante comme
        # "Geometry" cause la même collision qu'une correspondance exacte.
        raise PipelineRuntimeError(
            f"reader.file: '{p.path}' has a non-geometry column named 'geometry', "
            "which would collide with the geometry column alias"
        )
    select_list = ", ".join([_qi(c) for c in other_cols] + [f"{_qi(geom_col)} AS geometry"])
    conn.execute(
        f"CREATE TEMP TABLE {_qi(view_name)} AS SELECT {select_list} FROM ST_Read({_ql(p.path)})"
    )
    if p.srid is not None:
        return p.srid
    row = conn.execute(f"SELECT st_crs(geometry) FROM {_qi(view_name)} LIMIT 1").fetchone()
    crs = row[0] if row else None
    if crs and crs.upper().startswith("EPSG:"):
        return int(crs.split(":", 1)[1])
    return 4326


def _refuse_virtual_path(op: str, path: str) -> None:
    """AUD-159 : ni chemin virtuel GDAL (/vsicurl/, /vsizip/…) ni URL (http://, s3://) sur un
    reader/writer.file — l'accès fichier est local, jamais un egress contourné."""
    if "\x00" in path or path.lower().startswith("/vsi") or "://" in path:
        raise PipelineRuntimeError(f"{op}: chemin virtuel ou URL refusé")


def _lock_down(
    conn: duckdb.DuckDBPyConnection, *, extra_allowed_dirs: list[str] | None = None
) -> None:
    # allowed_directories doit être posé AVANT enable_external_access=false :
    # c'est la seule échappatoire documentée par DuckDB ("List of
    # directories/prefixes that are ALWAYS allowed to be queried — even when
    # enable_external_access is false"). extra_allowed_dirs (design
    # desktop-etl §3) : répertoires cibles de tout nœud writer.file du
    # payload, calculés par l'appelant (_prepare()) AVANT ce verrouillage —
    # sans quoi une écriture writer.file après verrouillage lèverait une
    # PermissionException réelle (chemin arbitraire choisi par l'auteur du
    # pipeline, jamais accessible sans figurer dans cette liste).
    allowed_dirs = [*(extra_allowed_dirs or [])]
    quoted = ", ".join(_ql(d) for d in allowed_dirs)
    conn.execute(f"SET allowed_directories = [{quoted}]")
    conn.execute("SET enable_external_access = false")
    conn.execute("SET lock_configuration = true")
