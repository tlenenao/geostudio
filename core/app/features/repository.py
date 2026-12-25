# SPDX-License-Identifier: Apache-2.0
"""Lecture et écriture des features : SQL brut paramétré, identifiants
quotés. Les fonctions supposent que l'appelant a posé rls_scope() — elles ne
gèrent ni rôle ni tenant (sauf le stampage explicite du tenant à l'insert).
fid et filtres arrivent en str (URL) et sont coercés selon le type
introspecté. Les colonnes de type "unsupported" sont read-only (contrat de
validation.py) : jamais écrites ici."""

import base64
import json
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any, Literal, cast

from sqlalchemy import CursorResult, Row, text
from sqlalchemy.exc import DataError, DBAPIError
from sqlalchemy.orm import Session

from app.collections.introspection import ColumnInfo, TableInfo
from app.filter_values import split_in_values
from app.sharing.geo_limits import (
    GeoLimitStraddling,
    clip_sql,
    geo_partial,
    geo_source,
    is_geo_limited,
    limit_sql,
)
from app.sql_ident import quote_ident


@dataclass(frozen=True)
class FeaturePage:
    features: list[dict[str, Any]]
    number_matched: int | None
    number_returned: int
    next_cursor: str | None = None
    number_matched_lower_bound: bool = False
    # ARC-02 : sous tri personnalisé il n'y a pas de curseur keyset (offset forcé).
    next_offset: int | None = None


# REV-279a : au-delà, number_matched est une borne basse (count(*) borné).
EXACT_COUNT_CAP = 100_000


class CursorError(ValueError):
    """Curseur keyset mal formé ou invalide pour le type de PK (→ 400 invalid_cursor)."""


def encode_cursor(pk: Any) -> str:
    raw = json.dumps({"pk": pk}, separators=(",", ":"), default=str).encode()
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def decode_cursor(value: str) -> Any:
    try:
        pad = "=" * (-len(value) % 4)
        return json.loads(base64.urlsafe_b64decode(value + pad))["pk"]
    except Exception as exc:  # noqa: BLE001 - tout échec de décodage = curseur invalide
        raise CursorError("invalid cursor") from exc


class FilterError(Exception):
    def __init__(self, field: str, message: str, code: str = "unknown_filter") -> None:
        self.field = field
        self.message = message
        self.code = code
        super().__init__(message)


def _property_columns(info: TableInfo) -> list[ColumnInfo]:
    return [
        c for c in info.columns if c.name not in (info.pk_column, "tenant_id", info.geometry_column)
    ]


def _int8(raw: str) -> int:
    """REV-323 B : un entier hors int8 comparé à une colonne entière renvoyait
    0 ligne en silence (psycopg le lie en numeric) ; ValueError -> erreur claire."""
    n = int(raw)
    if not -(2**63) <= n < 2**63:
        raise ValueError(raw)
    return n


def _coerce(col: ColumnInfo, raw: str) -> Any:
    try:
        if col.type == "integer":
            return _int8(raw)
        if col.type == "number":
            return float(raw)
        if col.type == "boolean":
            if raw.lower() in ("true", "t", "1"):
                return True
            if raw.lower() in ("false", "f", "0"):
                return False
            raise ValueError(raw)
        return raw  # string/enum/date/datetime : PG caste text implicitement
    except ValueError:
        raise FilterError(col.name, f"cannot parse '{raw}' as {col.type}") from None


_RANGE_OPS = {"__gte": ">=", "__lte": "<="}
_DATE_ONLY = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _split_filter_key(raw_name: str) -> tuple[str, str | None]:
    if raw_name.endswith("__in"):
        return raw_name[: -len("__in")], "__in"
    for suffix in _RANGE_OPS:
        if raw_name.endswith(suffix):
            return raw_name[: -len(suffix)], suffix
    return raw_name, None


# ARC-02 : CRS de sortie / de bbox acceptés (EPSG), cf. app.ogc_crs.


def _temporal_clause(
    session: Session, info: TableInfo, raw: str, field: str | None, params: dict[str, Any]
) -> str:
    """`datetime=` OGC : instant, `a/b`, `a/..`, `../b`. Colonne = `field` ou l'unique
    colonne date/datetime du schéma (sinon 400)."""
    cols = [c for c in _property_columns(info) if c.type in ("date", "datetime")]
    if field is not None:
        col = next((c for c in cols if c.name == field), None)
        if col is None:
            raise FilterError(field, "not a temporal column", "invalid_datetime_field")
    elif len(cols) == 1:
        col = cols[0]
    else:
        raise FilterError(
            "datetime",
            "collection has no single temporal column, pass datetime_field",
            "invalid_datetime",
        )
    parts = raw.split("/")
    if len(parts) == 1:
        parts = [raw, raw]
    if len(parts) != 2 or all(p in ("", "..") for p in parts):
        raise FilterError("datetime", "expected instant or interval", "invalid_datetime")
    ident = quote_ident(session, col.name)
    cast = "date" if col.type == "date" else "timestamptz"
    clauses = []
    for i, (v, op) in enumerate(zip(parts, (">=", "<="), strict=True)):
        if v in ("", ".."):
            continue
        try:
            parsed = (
                date.fromisoformat(v)
                if _DATE_ONLY.match(v)
                else datetime.fromisoformat(v.replace("Z", "+00:00"))
            )
        except ValueError:
            raise FilterError("datetime", f"cannot parse '{v}'", "invalid_datetime") from None
        params[f"__dt{i}"] = parsed  # objet parsé, pas la chaîne (cast PG != fromisoformat)
        if op == "<=" and cast == "timestamptz" and _DATE_ONLY.match(v):
            # borne haute « YYYY-MM-DD » = tout ce jour (comme P25.12)
            clauses.append(f"{ident} < CAST(:__dt{i} AS timestamptz) + INTERVAL '1 day'")
        else:
            clauses.append(f"{ident} {op} CAST(:__dt{i} AS {cast})")
    return " AND ".join(clauses)


def _where(
    session: Session,
    info: TableInfo,
    bbox: Sequence[float] | None,
    geom_intersects: dict[str, Any] | None,
    filters: Mapping[str, str] | None,
    *,
    bbox_srid: int = 4326,
    datetime_: str | None = None,
    datetime_field: str | None = None,
    cql2: str | None = None,
    cql2_srid: int = 4326,
    ids: list[str] | None = None,
    near: tuple[float, float, float, int] | None = None,
) -> tuple[str, dict[str, Any]]:
    clauses: list[str] = []
    params: dict[str, Any] = {}
    if cql2 is not None:
        from app.features.cql2 import compile_cql2  # import tardif : cql2 importe ce module

        sql, cql_params = compile_cql2(session, info, cql2, srid=cql2_srid)
        clauses.append(sql)
        params.update(cql_params)
    if datetime_ is not None:
        clauses.append(_temporal_clause(session, info, datetime_, datetime_field, params))
    if filters:
        by_name = {c.name: c for c in _property_columns(info)}
        for i, (raw_name, raw) in enumerate(sorted(filters.items())):
            name, suffix = _split_filter_key(raw_name)
            col = by_name.get(name)
            if col is None:
                raise FilterError(name, f"unknown filter property '{name}'")
            if col.type in ("unsupported", "list"):
                raise FilterError(name, "property not filterable")
            ident = quote_ident(session, name)
            if suffix == "__in":
                values = split_in_values(raw)
                placeholders = []
                for j, value in enumerate(values):
                    key = f"f{i}_{j}"
                    params[key] = _coerce(col, value)
                    placeholders.append(f":{key}")
                clauses.append(f"{ident} IN ({', '.join(placeholders)})")
            elif suffix == "__lte" and col.type == "datetime" and _DATE_ONLY.match(raw):
                # P25.12 : borne haute « YYYY-MM-DD » = tout ce jour (sinon la
                # comparaison tombe à minuit et exclut les événements du jour).
                try:
                    date.fromisoformat(raw)  # « 2026-13-45 » : 400, pas une DataError 500
                except ValueError:
                    raise FilterError(name, f"cannot parse '{raw}' as datetime") from None
                clauses.append(f"{ident} < CAST(:f{i} AS timestamptz) + INTERVAL '1 day'")
                params[f"f{i}"] = raw
            elif suffix in _RANGE_OPS:
                clauses.append(f"{ident} {_RANGE_OPS[suffix]} :f{i}")
                params[f"f{i}"] = _coerce(col, raw)
            else:
                clauses.append(f"{ident} = :f{i}")
                params[f"f{i}"] = _coerce(col, raw)
    if bbox is not None:
        if info.geometry_column is None:
            raise FilterError("bbox", "collection has no geometry")
        g = quote_ident(session, info.geometry_column)
        envelope = "ST_Transform(ST_MakeEnvelope(:bx0, :by0, :bx1, :by1, :bcrs), :bsrid)"
        if bbox_srid == 4326 and bbox[0] > bbox[2]:
            # REV-364 a : ouest > est = rectangle à cheval sur l'antiméridien,
            # deux enveloppes [ouest, 180] et [-180, est] (sinon enveloppe vide).
            envelope_w = "ST_Transform(ST_MakeEnvelope(:bx0, :by0, 180, :by1, :bcrs), :bsrid)"
            envelope_e = "ST_Transform(ST_MakeEnvelope(-180, :by0, :bx1, :by1, :bcrs), :bsrid)"
            clauses.append(f"({g} && {envelope_w} OR {g} && {envelope_e})")
        else:
            clauses.append(f"{g} && {envelope}")
        params.update(
            {
                "bx0": bbox[0],
                "by0": bbox[1],
                "bx1": bbox[2],
                "by1": bbox[3],
                "bsrid": info.srid or 4326,
                "bcrs": bbox_srid,
            }
        )
    if geom_intersects is not None:
        # SP-14n : intersection géométrique exacte (ST_Intersects), complément
        # précis du bbox && ci-dessus (chevauchement d'enveloppes uniquement).
        if info.geometry_column is None:
            raise FilterError("geom_intersects", "collection has no geometry")
        g = quote_ident(session, info.geometry_column)
        # `&&` explicite : sous RLS, lui seul (LEAKPROOF, scripts/db_roles.py) atteint l'index.
        gi = "ST_Transform(ST_SetSRID(ST_GeomFromGeoJSON(:gi), 4326), :gisrid)"
        clauses.append(f"({g} && {gi} AND ST_Intersects({g}, {gi}))")
        params.update({"gi": json.dumps(geom_intersects), "gisrid": info.srid or 4326})
    if near is not None:
        # #325 : distance réelle à la géométrie (pas à son enveloppe), dans le CRS du point.
        if info.geometry_column is None:
            raise FilterError("near", "collection has no geometry")
        clauses.append(f"ST_DWithin({_near_distance_args(session, info)}, :nr)")
        params.update({"nx": near[0], "ny": near[1], "nr": near[2], "nsrid": near[3]})
    if ids is not None:
        # AUD-043 : filtre d'identifiants EN SQL (avant pagination/comptage) ; un id
        # non convertible au type de la PK ne peut correspondre à aucune ligne.
        fids = [v for v in (_coerce_fid(info, i) for i in ids) if v is not None]
        if not fids:
            clauses.append("FALSE")
        else:
            keys = []
            for j, v in enumerate(fids):
                params[f"__id{j}"] = v
                keys.append(f":__id{j}")
            clauses.append(f"{quote_ident(session, info.pk_column)} IN ({', '.join(keys)})")
    return (" WHERE " + " AND ".join(clauses)) if clauses else "", params


def _near_distance_args(session: Session, info: TableInfo) -> str:
    assert info.geometry_column is not None
    g = quote_ident(session, info.geometry_column)
    return f"ST_Transform({g}, :nsrid), ST_SetSRID(ST_MakePoint(:nx, :ny), :nsrid)"


def _geojson_out(session: Session, info: TableInfo, out_srid: int | None = None) -> str:
    """`ST_AsGeoJSON` de la géométrie : lon/lat 4326 par défaut (RFC 7946) quel que soit le SRID
    de stockage ; `out_srid` explicite (`?crs=`) = CRS demandé (Content-Crs posé par la route)."""
    assert info.geometry_column is not None  # appelé seulement pour une table géométrique
    g = quote_ident(session, info.geometry_column)
    target = out_srid if out_srid is not None else 4326
    if target == (info.srid or 4326):  # chemin historique : aucune reprojection
        return f"ST_AsGeoJSON({g})" if out_srid is None else f"ST_AsGeoJSON({g}, 9, 0)"
    return f"ST_AsGeoJSON(ST_Transform({g}, {int(target)}), 9, 0)"


def _select_list(session: Session, info: TableInfo, out_srid: int | None = None) -> str:
    cols = [quote_ident(session, info.pk_column)]
    cols += [quote_ident(session, c.name) for c in _property_columns(info)]
    if info.geometry_column:
        cols.append(f"{_geojson_out(session, info, out_srid)} AS __geo")
    return ", ".join(cols)


def _order_by(
    session: Session, info: TableInfo, sortby: list[tuple[str, bool]] | None
) -> tuple[str, bool]:
    """(clause ORDER BY, tri personnalisé ?). `sortby` = [(colonne, desc)]. Le tri sur la
    seule PK croissante reste le tri keyset par défaut ; sinon la PK départage (stable)."""
    pk = quote_ident(session, info.pk_column)
    if not sortby or sortby == [(info.pk_column, False)]:
        return pk, False
    by_name = {c.name: c for c in _property_columns(info) if c.type not in ("unsupported", "list")}
    items = []
    for name, desc in sortby:
        if name != info.pk_column and name not in by_name:
            raise FilterError(name, f"unknown sortby property '{name}'", "invalid_sortby")
        items.append(f"{quote_ident(session, name)} {'DESC' if desc else 'ASC'}")
    if info.pk_column not in (n for n, _ in sortby):
        items.append(pk)
    return ", ".join(items), True


def _row_to_feature(info: TableInfo, row: Row[Any]) -> dict[str, Any]:
    m = row._mapping
    props = {c.name: m[c.name] for c in _property_columns(info)}
    geometry = None
    if info.geometry_column and m.get("__geo"):
        geometry = json.loads(m["__geo"])
    return {"type": "Feature", "id": m[info.pk_column], "geometry": geometry, "properties": props}


def select_features(session: Session, info: TableInfo, **kwargs: Any) -> FeaturePage:
    """Lecture paginée. Sous une limite géographique (v2), la source est la géométrie
    DÉCOUPÉE (`geo_source`) : filtres bbox/geom_intersects, comptes et sortie portent
    tous sur ce que l'appelant a le droit de voir."""
    with geo_source(session, info) as src:
        return _select_features(session, info, src=src, **kwargs)


def _select_features(
    session: Session,
    info: TableInfo,
    *,
    limit: int,
    offset: int,
    bbox: Sequence[float] | None = None,
    geom_intersects: dict[str, Any] | None = None,
    filters: Mapping[str, str] | None = None,
    after: str | None = None,
    count_mode: Literal["exact", "capped", "none"] = "exact",
    count_cap: int | None = None,
    sortby: list[tuple[str, bool]] | None = None,
    datetime_: str | None = None,
    datetime_field: str | None = None,
    out_srid: int | None = None,
    bbox_srid: int = 4326,
    cql2: str | None = None,
    cql2_srid: int = 4326,
    ids: list[str] | None = None,
    near: tuple[float, float, float, int] | None = None,
    src: str,
) -> FeaturePage:
    """`near=(x, y, tolérance, srid)` : entités à moins de `tolérance` (unités de `srid`) du
    point, triées par distance croissante puis PK (sélection au clic, #325) ; exclut `sortby`."""
    if after is not None and offset > 0:
        raise CursorError("after and offset are mutually exclusive")
    pk = quote_ident(session, info.pk_column)
    order, custom_sort = _order_by(session, info, sortby)
    if near is not None:
        if sortby:
            raise FilterError("sortby", "sortby is not available with near", "invalid_sortby")
        order, custom_sort = f"ST_Distance({_near_distance_args(session, info)}), {pk}", True
    if custom_sort and after is not None:
        raise CursorError("cursor is not available with a custom sortby")
    where, params = _where(
        session,
        info,
        bbox,
        geom_intersects,
        filters,
        bbox_srid=bbox_srid,
        datetime_=datetime_,
        datetime_field=datetime_field,
        cql2=cql2,
        cql2_srid=cql2_srid,
        ids=ids,
        near=near,
    )
    page_where, page_params = where, dict(params)
    if after is not None:
        value = _coerce_fid(info, str(decode_cursor(after)))
        if value is None:
            raise CursorError("invalid cursor")
        page_where += (" AND " if where else " WHERE ") + f"{pk} > :__after"
        page_params["__after"] = value
    page_sql = text(
        f"SELECT {_select_list(session, info, out_srid)} FROM {src}{page_where} "
        f"ORDER BY {order} LIMIT :__l OFFSET :__o"
    )
    page_args = {**page_params, "__l": limit + 1, "__o": offset}
    if after is None:
        rows = session.execute(page_sql, page_args).all()
    else:
        # Valeur de curseur inadaptée au type de PK (hors int8, non-UUID…) :
        # DataError PG → 400. SAVEPOINT pour garder transaction et GUC RLS sains.
        try:
            with session.begin_nested():
                rows = session.execute(page_sql, page_args).all()
        except DataError as exc:
            raise CursorError("invalid cursor") from exc
    has_more = len(rows) > limit
    features = [_row_to_feature(info, r) for r in rows[:limit]]
    next_cursor = encode_cursor(features[-1]["id"]) if has_more and not custom_sort else None
    next_offset = offset + limit if has_more and custom_sort else None
    lower_bound = False
    if after is not None:
        matched = None  # le total d'une page keyset n'est pas calculé
    elif not has_more and (features or offset == 0):
        # Page courte : le total est connu sans count(*) (P24.09). Exact.
        matched = offset + len(features)
    elif count_mode == "none":
        matched = None  # l'appelant (export) ne consomme pas le total
    elif count_mode == "capped":
        count_cap = EXACT_COUNT_CAP if count_cap is None else count_cap
        n = cast(
            int,
            session.execute(
                text(f"SELECT count(*) FROM (SELECT 1 FROM {src}{where} LIMIT :__cap) q"),
                {**params, "__cap": count_cap + 1},
            ).scalar(),
        )
        lower_bound = n > count_cap
        matched = count_cap if lower_bound else n
    else:
        matched = session.execute(text(f"SELECT count(*) FROM {src}{where}"), params).scalar()
    return FeaturePage(
        features=features,
        number_matched=matched,
        number_returned=len(features),
        next_cursor=next_cursor,
        number_matched_lower_bound=lower_bound,
        next_offset=next_offset,
    )


def _coerce_fid(info: TableInfo, fid: str) -> int | str | None:
    pk = next((c for c in info.columns if c.name == info.pk_column), None)
    if pk is not None and pk.type == "integer":
        try:
            return _int8(fid)
        except ValueError:
            return None
    return fid


def get_feature(
    session: Session, info: TableInfo, *, fid: str, out_srid: int | None = None
) -> dict[str, Any] | None:
    value = _coerce_fid(info, fid)
    if value is None:
        return None
    with geo_source(session, info) as src:
        row = session.execute(
            text(
                f"SELECT {_select_list(session, info, out_srid)} FROM {src} "
                f"WHERE {quote_ident(session, info.pk_column)} = :fid"
            ),
            {"fid": value},
        ).one_or_none()
    return _row_to_feature(info, row) if row else None


def _geom_from_geojson(info: TableInfo) -> str:
    """GeoJSON (lon/lat 4326 par contrat) -> SRID de stockage (`:__srid`). Les promotions
    Multi/simple (REV-352) s'appliquent APRÈS reprojection."""
    if (info.srid or 4326) == 4326:
        return "ST_SetSRID(ST_GeomFromGeoJSON(:__geom), :__srid)"
    return "ST_Transform(ST_SetSRID(ST_GeomFromGeoJSON(:__geom), 4326), :__srid)"


def _geometry_sql(info: TableInfo) -> str:
    base = _geom_from_geojson(info)
    gt = info.geometry_type or ""
    if gt.startswith("Multi"):  # REV-352 : promotion X -> MultiX (idempotent sur Multi)
        return f"ST_Multi({base})"
    if gt in ("Point", "LineString", "Polygon"):  # MultiX à une partie -> X
        return (
            f"(CASE WHEN ST_NumGeometries({base}) = 1 THEN ST_GeometryN({base}, 1) ELSE {base} END)"
        )
    return base


def insert_feature(
    session: Session,
    info: TableInfo,
    *,
    properties: dict[str, Any],
    geometry: dict[str, Any] | None,
) -> Any:
    t = quote_ident(session, info.table_name)
    cols, values, params = ["tenant_id"], ["current_setting('app.tenant_id')"], {}
    for i, col in enumerate(_property_columns(info)):
        if col.type == "unsupported":  # read-only (contrat de validation.py)
            continue
        if col.name in properties:
            cols.append(quote_ident(session, col.name))
            values.append(f":p{i}")
            params[f"p{i}"] = properties[col.name]
    if geometry is not None and info.geometry_column:
        cols.append(quote_ident(session, info.geometry_column))
        values.append(_geometry_sql(info))
        params.update(__geom=json.dumps(geometry), __srid=info.srid or 4326)
    fid = session.execute(
        text(
            f"INSERT INTO public.{t} ({', '.join(cols)}) VALUES ({', '.join(values)}) "
            f"RETURNING {quote_ident(session, info.pk_column)}"
        ),
        params,
    ).scalar()
    return fid


def insert_features(
    session: Session, info: TableInfo, rows: list[tuple[dict[str, Any], dict[str, Any] | None]]
) -> None:
    """Insertion groupée (une instruction multi-lignes par tranche) de lignes
    (properties, geometry) déjà validées. Contrairement à insert_feature, toutes
    les lignes du lot partagent l'union des colonnes présentes (clés absentes →
    NULL, pas le défaut de colonne) : réservé aux producteurs à schéma uniforme
    (pipelines, t03b-001)."""
    if not rows:
        return
    t = quote_ident(session, info.table_name)
    cols, values = ["tenant_id"], ["current_setting('app.tenant_id')"]
    keys: dict[str, str] = {}  # paramètre -> nom de colonne
    # Type réel de chaque colonne : un VALUES multi-lignes infère UN type par colonne depuis
    # les paramètres (int et str mêlés échouent) là où l'executemany coerçait ligne à ligne.
    pg_types: dict[str, str] = {
        r[0]: r[1]
        for r in session.execute(
            text(
                "SELECT attname, format_type(atttypid, atttypmod) FROM pg_attribute "
                "WHERE attrelid = to_regclass(:rel) AND attnum > 0 AND NOT attisdropped"
            ),
            {"rel": f"public.{t}"},
        ).all()
    }
    present = set().union(*(props.keys() for props, _ in rows))  # ARC-13 : défauts par ligne
    for i, col in enumerate(_property_columns(info)):
        if col.type != "unsupported" and col.name in present:
            cols.append(quote_ident(session, col.name))
            values.append(f"CAST(:p{i} AS {pg_types[col.name]})")
            keys[f"p{i}"] = col.name
    if info.geometry_column:
        cols.append(quote_ident(session, info.geometry_column))
        values.append(
            f"CASE WHEN CAST(:__geom AS text) IS NULL THEN NULL ELSE {_geometry_sql(info)} END"
        )
    # Une instruction multi-lignes par tranche (et non un executemany) : le trigger de version
    # (statement-level) journalise une fois par instruction, pas une fois par ligne.
    row_sql = f"({', '.join(values)})"
    per_row = len(keys) + 2
    chunk = max(1, 30000 // per_row)  # borne de paramètres liés
    for start in range(0, len(rows), chunk):
        tuples, params = [], {}
        for r, (properties, geometry) in enumerate(rows[start : start + chunk]):
            tuples.append(re.sub(r"(?<!:):(p\d+|__geom|__srid)\b", rf":\1_{r}", row_sql))
            for k, n in keys.items():
                params[f"{k}_{r}"] = properties.get(n)
            if info.geometry_column:
                params[f"__geom_{r}"] = json.dumps(geometry) if geometry is not None else None
                params[f"__srid_{r}"] = info.srid or 4326
        session.execute(
            text(f"INSERT INTO public.{t} ({', '.join(cols)}) VALUES {', '.join(tuples)}"), params
        )


def _straddle_gate(
    session: Session, info: TableInfo, value: int | str, geometry: dict[str, Any] | None
) -> str | None:
    """Mise à jour sous limite géographique : classe l'entité visible. None = invisible
    (404) ; "inside" = entièrement contenue (mise à jour normale, la policy contrôle la
    nouvelle géométrie) ; "straddle" = à cheval. Pour une entité à cheval, une géométrie
    de corps différente de la version DÉCOUPÉE visible lève GeoLimitStraddling : écrire
    la version découpée écraserait la partie cachée (fail-closed)."""
    assert info.geometry_column is not None  # appelé seulement sous limite géographique
    g = quote_ident(session, info.geometry_column)
    lim = limit_sql(session, info.table_name, info.srid or 4326)
    # ponytail: égalité = même type et distance de Hausdorff (discrète, sommets) <= tolérance
    # en unités du CRS : 1e-6° en géographique (le bruit d'aller-retour GeoJSON à 9 décimales vaut
    # ~1e-9°), 1e-2 m en projeté (bruit ~1e-4 m, un vrai déplacement de sommet est >> 1 cm). SRID
    # absent de spatial_ref_sys : repli strict 1e-6. Jamais ST_SnapToGrid (quantification : refus
    # aléatoire d'un polygone à nombreux sommets). Écart sous la tolérance = faux accord possible.
    body = _geom_from_geojson(info)
    clip = clip_sql(g, lim)
    same = (
        "true"
        if geometry is None
        else f"(ST_GeometryType({clip}) = ST_GeometryType({body}) "
        f"AND ST_HausdorffDistance({clip}, {body}) <= CAST(:__tol AS float8))"
    )
    table = quote_ident(session, info.table_name)
    pk = quote_ident(session, info.pk_column)
    params: dict[str, Any] = {"__fid": value}
    if geometry is not None:
        geographic = session.execute(
            text("SELECT proj4text LIKE '%longlat%' FROM spatial_ref_sys WHERE srid = :s"),
            {"s": info.srid or 4326},
        ).scalar()
        params.update(
            __geom=json.dumps(geometry),
            __srid=info.srid or 4326,
            __tol=1.0e-2 if geographic is False else 1e-6,
        )

    def run(same_expr: str) -> Row[Any] | None:
        sql = text(
            f"SELECT ST_CoveredBy({g}, {lim}) AS inside, {same_expr} AS same "
            f"FROM public.{table} WHERE {pk} = :__fid"
        )
        return session.execute(sql, params).one_or_none()

    with geo_partial(session):
        try:
            with session.begin_nested():
                row = run(same)
        except DBAPIError:  # géométrie de corps refusée par GEOS : traitée comme différente
            row = run("false")
    if row is None:
        return None
    if row.inside:
        return "inside"
    if not row.same:
        raise GeoLimitStraddling()
    return "straddle"


def replace_feature(
    session: Session,
    info: TableInfo,
    *,
    fid: str,
    properties: dict[str, Any],
    geometry: dict[str, Any] | None,
) -> bool:
    value = _coerce_fid(info, fid)
    if value is None:
        return False
    t = quote_ident(session, info.table_name)
    # v2 : entité à cheval sur la limite = attributs seulement (la géométrie n'est ni
    # écrite ni remise à NULL) ; mise à jour exécutée sous `geo_partial`.
    straddle = False
    if info.geometry_column and is_geo_limited(session, info.table_name):
        state = _straddle_gate(session, info, value, geometry)
        if state is None:
            return False
        straddle = state == "straddle"
    sets: list[str] = []
    params: dict[str, Any] = {"__fid": value}
    for i, col in enumerate(_property_columns(info)):
        if col.type == "unsupported":  # read-only (contrat de validation.py) : intouchée
            continue
        sets.append(f"{quote_ident(session, col.name)} = :p{i}")
        params[f"p{i}"] = properties.get(col.name)  # absent → NULL (remplacement complet)
    if info.geometry_column and not straddle:
        if geometry is not None:
            sets.append(f"{quote_ident(session, info.geometry_column)} = {_geometry_sql(info)}")
            params.update(__geom=json.dumps(geometry), __srid=info.srid or 4326)
        else:
            sets.append(f"{quote_ident(session, info.geometry_column)} = NULL")
    stmt = text(
        f"UPDATE public.{t} SET {', '.join(sets)} "
        f"WHERE {quote_ident(session, info.pk_column)} = :__fid"
    )
    if straddle:
        with geo_partial(session):
            r = session.execute(stmt, params)
    else:
        r = session.execute(stmt, params)
    return cast(CursorResult[Any], r).rowcount == 1


def lock_feature(session: Session, info: TableInfo, *, fid: str) -> None:
    """Verrou de ligne jusqu'à la fin de la transaction (ARC-04) : le contrôle `If-Match`
    et l'écriture qui suit ne peuvent pas s'entrecroiser avec un autre écrivain."""
    value = _coerce_fid(info, fid)
    if value is None:
        return
    t = quote_ident(session, info.table_name)
    session.execute(
        text(
            f"SELECT 1 FROM public.{t} WHERE {quote_ident(session, info.pk_column)} = :__fid "
            "FOR UPDATE"
        ),
        {"__fid": value},
    )


def delete_feature(session: Session, info: TableInfo, *, fid: str) -> bool:
    value = _coerce_fid(info, fid)
    if value is None:
        return False
    t = quote_ident(session, info.table_name)
    r = session.execute(
        text(f"DELETE FROM public.{t} WHERE {quote_ident(session, info.pk_column)} = :__fid"),
        {"__fid": value},
    )
    return cast(CursorResult[Any], r).rowcount == 1


def delete_all_features(session: Session, info: TableInfo) -> int:
    t = quote_ident(session, info.table_name)
    result = session.execute(text(f"DELETE FROM public.{t}"))
    return cast(CursorResult[Any], result).rowcount
