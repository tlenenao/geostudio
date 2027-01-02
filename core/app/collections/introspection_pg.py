# SPDX-License-Identifier: Apache-2.0
"""Introspection réelle : information_schema + geometry_columns + pg_enum.
Toutes les requêtes sont paramétrées — le nom de table est une *valeur* ici,
jamais un identifiant interpolé."""

import copy
import threading
import time
from collections import OrderedDict

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.collections.introspection import (
    ColumnInfo,
    FieldType,
    TableInfo,
    TableNotFound,
    UnsupportedTable,
)

_TYPE_MAP: dict[str, FieldType] = {
    "text": "string",
    "character varying": "string",
    "character": "string",
    "integer": "integer",
    "bigint": "integer",
    "smallint": "integer",
    "numeric": "number",
    "double precision": "number",
    "real": "number",
    "boolean": "boolean",
    "date": "date",
    "timestamp with time zone": "datetime",
    "timestamp without time zone": "datetime",
}

_ARRAY_ELEMENT_TYPE_MAP: dict[str, FieldType] = {
    "text": "string",
    "varchar": "string",
    "bpchar": "string",
    "int2": "integer",
    "int4": "integer",
    "int8": "integer",
    "numeric": "number",
    "float4": "number",
    "float8": "number",
    "bool": "boolean",
    "date": "date",
    "timestamp": "datetime",
    "timestamptz": "datetime",
}

_GEOM_TYPES = {
    "POINT": "Point",
    "LINESTRING": "LineString",
    "POLYGON": "Polygon",
    "MULTIPOINT": "MultiPoint",
    "MULTILINESTRING": "MultiLineString",
    "MULTIPOLYGON": "MultiPolygon",
}


def list_public_tables(session: Session) -> list[str]:
    rows = (
        session.execute(
            text(
                "SELECT table_name FROM information_schema.tables "
                "WHERE table_schema = 'public' AND table_type = 'BASE TABLE' "
                "ORDER BY table_name"
            )
        )
        .scalars()
        .all()
    )
    return list(rows)


# P24.08 : une introspection = ~5-10 requêtes catalogue, refaites à chaque
# requête de tuile/feature. Cache validé par une empreinte (une seule requête :
# oid + xmin des lignes pg_attribute/pg_index) — tout ALTER/DROP/CREATE, même
# fait par un autre process (worker d'ingestion), change l'empreinte. Le TTL
# borne le reste (valeurs d'enum, non couvertes par l'empreinte).
_CACHE_TTL_S = 30.0
# REV-279d : borné (LRU) — une instance aux milliers de collections ne doit pas
# faire croître ce cache sans limite au fil des tables touchées.
_CACHE_MAX = 512
# Routes sync (threadpool), outils MCP et workers partagent ce cache : verrou court,
# jamais tenu pendant la requête d'introspection.
_cache_lock = threading.Lock()
_cache: OrderedDict[tuple[str, str], tuple[float, str, TableInfo]] = OrderedDict()

_FINGERPRINT_SQL = (
    "SELECT c.oid::text || ':' || c.relkind::text || ':' || "
    "coalesce((SELECT string_agg(a.xmin::text, ',' ORDER BY a.attnum) "
    "FROM pg_attribute a WHERE a.attrelid = c.oid), '') || ':' || "
    "coalesce((SELECT string_agg(i.xmin::text, ',' ORDER BY i.indexrelid) "
    "FROM pg_index i WHERE i.indrelid = c.oid), '') || ':' || "
    "coalesce((SELECT string_agg(t.xmin::text, ',' ORDER BY t.oid) "
    "FROM pg_trigger t WHERE t.tgrelid = c.oid), '') "
    "FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace "
    "WHERE n.nspname = 'public' AND c.relname = :t"
)


def introspect_table(session: Session, table_name: str) -> TableInfo:
    key = (str(session.get_bind().engine.url), table_name)
    fingerprint = session.execute(text(_FINGERPRINT_SQL), {"t": table_name}).scalar()
    if fingerprint is None:  # absente : l'erreur vient du chemin non caché
        with _cache_lock:
            _cache.pop(key, None)
        return _introspect_table_uncached(session, table_name)
    with _cache_lock:
        hit = _cache.get(key)
        if hit and hit[1] == fingerprint and time.monotonic() - hit[0] < _CACHE_TTL_S:
            _cache.move_to_end(key)
            return copy.deepcopy(hit[2])
    info = _introspect_table_uncached(session, table_name)
    with _cache_lock:
        _cache[key] = (time.monotonic(), fingerprint, info)
        _cache.move_to_end(key)
        while len(_cache) > _CACHE_MAX:
            _cache.popitem(last=False)
    return copy.deepcopy(info)


def _introspect_table_uncached(session: Session, table_name: str) -> TableInfo:
    exists = session.execute(
        text(
            "SELECT relkind FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace "
            "WHERE n.nspname = 'public' AND c.relname = :t"
        ),
        {"t": table_name},
    ).scalar()
    if exists is None:
        raise TableNotFound(table_name)
    if exists != "r":  # vue, matview, foreign table…
        raise UnsupportedTable("only plain tables can be registered")

    pk_rows = (
        session.execute(
            text(
                "SELECT a.attname FROM pg_index i "
                "JOIN pg_attribute a ON a.attrelid = i.indrelid AND a.attnum = ANY(i.indkey) "
                "WHERE i.indrelid = ('public.' || quote_ident(:t))::regclass AND i.indisprimary"
            ),
            {"t": table_name},
        )
        .scalars()
        .all()
    )
    if len(pk_rows) == 0:
        raise UnsupportedTable("table has no primary key")
    if len(pk_rows) > 1:
        raise UnsupportedTable("composite primary keys are not supported")
    pk_column = pk_rows[0]

    geom_rows = session.execute(
        text(
            "SELECT f_geometry_column, type, srid FROM geometry_columns "
            "WHERE f_table_schema = 'public' AND f_table_name = :t"
        ),
        {"t": table_name},
    ).all()
    if len(geom_rows) > 1:
        raise UnsupportedTable("multiple geometry columns are not supported")
    geometry_column = geometry_type = srid = None
    if geom_rows:
        geometry_column = geom_rows[0][0]
        # geometry_columns renvoie le type en MAJUSCULES ("POINT") ; on normalise
        # vers la casse GeoJSON via une table de correspondance explicite.
        raw = geom_rows[0][1]
        geometry_type = _GEOM_TYPES.get(raw, raw)
        srid = geom_rows[0][2]

    col_rows = session.execute(
        text(
            "SELECT c.column_name, c.data_type, c.udt_name, c.udt_schema, c.is_nullable, "
            "COALESCE(c.column_default, d.domain_default), c.character_maximum_length, "
            "c.is_identity, c.is_generated "
            "FROM information_schema.columns c "
            "LEFT JOIN information_schema.domains d "
            "ON d.domain_schema = c.domain_schema AND d.domain_name = c.domain_name "
            "WHERE c.table_schema = 'public' AND c.table_name = :t ORDER BY c.ordinal_position"
        ),
        {"t": table_name},
    ).all()

    # tgtype 1 = par ligne, 2 = BEFORE, 4 = INSERT.
    insert_trigger = session.execute(
        text(
            "SELECT EXISTS (SELECT 1 FROM pg_trigger "
            "WHERE tgrelid = ('public.' || quote_ident(:t))::regclass "
            "AND NOT tgisinternal AND tgtype & 7 = 7)"
        ),
        {"t": table_name},
    ).scalar_one()

    columns: list[ColumnInfo] = []
    for (
        name,
        data_type,
        udt_name,
        udt_schema,
        is_nullable,
        default,
        max_len,
        is_identity,
        is_generated,
    ) in col_rows:
        if name == geometry_column:
            continue
        enum_values: list[str] | None = None
        list_item_type = None
        if data_type == "USER-DEFINED":
            enum_values = list(
                session.execute(
                    text(
                        "SELECT e.enumlabel FROM pg_enum e "
                        "JOIN pg_type t ON t.oid = e.enumtypid "
                        "JOIN pg_namespace n ON n.oid = t.typnamespace "
                        "WHERE t.typname = :ty AND n.nspname = :ns "
                        "ORDER BY e.enumsortorder"
                    ),
                    {"ty": udt_name, "ns": udt_schema},
                )
                .scalars()
                .all()
            )
            ftype: FieldType = "enum" if enum_values else "unsupported"
            enum_values = list(enum_values) or None
        elif data_type == "ARRAY":
            element = udt_name.removeprefix("_")
            item_type = _ARRAY_ELEMENT_TYPE_MAP.get(element)
            ftype = "list" if item_type is not None else "unsupported"
            list_item_type = item_type
        else:
            ftype = _TYPE_MAP.get(data_type, "unsupported")
        # Obligatoire = à fournir par le client : la base ne la remplit pas elle-même.
        required = (
            is_nullable == "NO"
            and default is None
            and is_identity != "YES"
            and is_generated != "ALWAYS"
        )
        columns.append(
            ColumnInfo(
                name=name,
                type=ftype,
                required=required,
                max_length=max_len,
                enum_values=enum_values,
                list_item_type=list_item_type,
            )
        )

    return TableInfo(
        table_name=table_name,
        pk_column=pk_column,
        geometry_column=geometry_column,
        geometry_type=geometry_type,
        srid=srid,
        insert_trigger=insert_trigger,
        columns=columns,
    )
