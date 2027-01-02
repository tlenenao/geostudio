# SPDX-License-Identifier: Apache-2.0
"""Module analytique DuckDB (SP-11b, A18/A19) : agrège les données d'une
collection depuis son GeoParquet CDC (SP-11a), au lieu de fetcher les
features brutes et d'agréger côté client (aggregateRecords, supprimé côté
shell par ce plan). Réduction à l'état courant PUIS filtres PUIS group-by/
mesures, dans cet ordre — jamais l'inverse (un filtre appliqué avant
réduction pourrait retenir une ligne déjà remplacée par une version plus
récente).

Incantation bbox : le spike Task 1 a déterminé empiriquement (contre un
vrai GeoParquet sur MinIO) que DuckDB lit la colonne géométrie d'un
GeoParquet directement comme un type GEOMETRY natif — ST_GeomFromWKB(...)
n'est ni nécessaire ni correct ici (le plan présumait par défaut un WKB
brut nécessitant conversion, corrigé après coup par le spike)."""

import contextlib
import copy
import hashlib
import json
import math
import re
import threading
from collections import OrderedDict
from collections.abc import Iterator, Mapping, Sequence
from datetime import UTC, datetime
from typing import Annotated, Any, Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import duckdb
from pydantic import BaseModel, Field, field_validator, model_validator

from app.analytics.duckdb_conn import StatementTimeout, retry_on_vanished_file, statement_timeout
from app.analytics.snapshot import cut_seconds, latest_per_key, latest_snapshot
from app.clock import iso_z
from app.collections.introspection import TableInfo
from app.filter_values import split_in_values
from app.input_model import InputModel
from app.sql_ident import quote_ident_duckdb as _qi


class AggregateTerm(InputModel):
    """DATA-13 : terme (numérateur/dénominateur) d'une mesure `ratio`."""

    field: str | None = None
    agg: str = "count"
    p: float | None = None


class AggregateMeasure(InputModel):
    field: str | None = None
    agg: str = "count"
    label: str | None = None
    # Centile demandé, en POURCENTAGE (0 < p < 100), pas en fraction.
    # Obligatoire pour agg="percentile", refusé pour tout autre agg
    # (_validate_p ci-dessous). La division par 100 se fait dans _agg_expr.
    p: float | None = None
    # REV-119 : référence à une métrique nommée du dataset (DatasetPayload.metrics).
    # Résolue AVANT exécution par resolve_metrics ; jamais exécutable telle quelle.
    metric: str | None = None
    # DATA-13 : métrique dérivée, agg == "ratio" -> numerator / denominator (null si
    # dénominateur nul ou indéfini), calculée en SQL dans la même requête.
    numerator: AggregateTerm | None = None
    denominator: AggregateTerm | None = None

    @model_validator(mode="after")
    def _check_ratio(self) -> "AggregateMeasure":
        terms = (self.numerator, self.denominator)
        if self.agg != "ratio":
            if any(t is not None for t in terms):
                raise ValueError("numerator/denominator require agg 'ratio'")
            return self
        if self.field is not None or self.p is not None or None in terms:
            raise ValueError("agg 'ratio' takes numerator and denominator, not field/p")
        for name, t in zip(("numerator", "denominator"), terms, strict=True):
            assert t is not None
            if t.agg not in METRIC_AGGS:
                raise ValueError(f"{name}: unknown agg '{t.agg}'")
            if t.agg != "count" and not t.field:
                raise ValueError(f"{name}: agg '{t.agg}' requires a field")
            try:
                _validate_p(t.agg, t.p, f"{name}.p")
            except UnknownAggregateField as exc:
                raise ValueError(exc.message) from exc
        return self


class AggregateRequestBody(InputModel):
    groupBy: str | list[str] | None = None
    split: str | None = None
    agg: str = "count"
    field: str | None = None
    p: float | None = None
    measures: list[AggregateMeasure] | None = None
    # DATA-13 : dimensions nommées du dataset (DatasetPayload.dimensions), résolues en
    # groupBy (+ bucket) par apply_dataset ; jamais exécutables telles quelles.
    dimensions: list[str] | None = None
    filters: dict[str, str] = {}
    bbox: tuple[float, float, float, float] | None = None
    geomIntersects: dict[str, Any] | None = None
    bucket: Literal["hour", "day", "week", "month", "quarter", "year"] | None = None
    # AUD-115 : fuseau IANA dans lequel les buckets temporels sont tronqués (UTC par défaut).
    timeZone: str | None = None
    bins: int | None = None
    sample: int | None = None
    # AUD-063 : top-N. `orderBy` = libellé d'une mesure ou champ du groupBy ; `limit`
    # tronque APRÈS tri (jamais sans orderBy : « les N premiers » serait arbitraire).
    orderBy: str | None = None
    order: Literal["asc", "desc"] = "desc"
    limit: int | None = None

    @field_validator("timeZone")
    @classmethod
    def _valid_time_zone(cls, value: str | None) -> str | None:
        if value is not None:
            try:
                ZoneInfo(value)
            except (ZoneInfoNotFoundError, ValueError, OSError) as exc:
                raise ValueError(f"unknown time zone '{value}'") from exc
        return value


class UnknownAggregateField(Exception):
    def __init__(self, field: str, message: str):
        self.field = field
        self.message = message
        super().__init__(message)


class AggregateResponse(BaseModel):
    """Contrat de POST /collections/{id}/aggregate (P25.10/11) : asOf = dernier
    flush CDC présent dans le lac, pending = lac pas encore alimenté."""

    categoryKey: str | list[str]
    rows: list[dict[str, Any]]
    asOf: str | None = None
    pending: bool = False
    # REV-280f : retard du lac en octets de WAL (None = slot absent/illisible).
    lagBytes: int | None = None


# P25.01 : plafond de groupes d'un agrégat (au-delà : 400, jamais une réponse
# tronquée en silence ni une explosion mémoire).
MAX_GROUPS = 10_000
_DATE_ONLY = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _sql_lit(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


_RANGE_OPS = {"__gte": ">=", "__lte": "<=", "__gt": ">", "__lt": "<"}
_VALUE_SUFFIXES = ("__in", "__ne", "__contains")  # AUD-063 : __ne, __contains


def _split_filter_key(raw_name: str) -> tuple[str, str | None]:
    for suffix in _VALUE_SUFFIXES:
        if raw_name.endswith(suffix):
            return raw_name[: -len(suffix)], suffix
    for suffix in _RANGE_OPS:
        if raw_name.endswith(suffix):
            return raw_name[: -len(suffix)], suffix
    return raw_name, None


# REV-014 : app.features.tiles::_EXCLUDED_PROPERTIES exclut déjà "tenant_id"
# (colonne interne, jamais un champ métier) — même exclusion ici, mais
# redéfinie localement plutôt qu'importée : `app.analytics` est au plus bas
# du contrat de couches (pyproject.toml), `app.features` est placé au-dessus,
# un import irait donc dans le mauvais sens.
_EXCLUDED_PROPERTIES = frozenset({"tenant_id"})


def _valid_column_names(
    table_info: TableInfo, masked_fields: frozenset[str] = frozenset()
) -> set[str]:
    names = {c.name for c in table_info.columns} | {table_info.pk_column}
    if table_info.geometry_column:
        names.add(table_info.geometry_column)
    return names - _EXCLUDED_PROPERTIES - masked_fields


def _groupby_fields(request: AggregateRequestBody) -> list[str]:
    if not request.groupBy:
        return []
    return request.groupBy if isinstance(request.groupBy, list) else [request.groupBy]


def _validate_p(agg: str, p: float | None, label: str) -> None:
    if agg == "percentile":
        if p is None:
            raise UnknownAggregateField(label, "agg 'percentile' requires p")
        if not (0 < p < 100):
            raise UnknownAggregateField(label, "p must be strictly between 0 and 100")
    elif p is not None:
        raise UnknownAggregateField(label, f"agg '{agg}' does not accept p")


def _validate_fields(
    request: AggregateRequestBody,
    table_info: TableInfo,
    masked_fields: frozenset[str] = frozenset(),
) -> None:
    valid = _valid_column_names(table_info, masked_fields)

    def check(name: str | None, label: str) -> None:
        if name is not None and name not in valid:
            raise UnknownAggregateField(label, f"unknown field '{name}'")

    if request.dimensions is not None:
        raise UnknownAggregateField("dimensions", "dimensions require a dataset context")
    if request.agg == "ratio":
        raise UnknownAggregateField("agg", "agg 'ratio' is only available in measures")
    fields = _groupby_fields(request)
    if len(fields) != len(set(fields)):
        raise UnknownAggregateField("groupBy", "duplicate field in groupBy")
    for f in fields:
        check(f, "groupBy")

    if request.bucket is not None and len(fields) != 1:
        raise UnknownAggregateField("bucket", "bucket requires a single-field groupBy")
    if request.split and len(fields) > 1:
        raise UnknownAggregateField("split", "split cannot combine with a multi-field groupBy")

    check(request.split, "split")
    check(request.field, "field")
    # request.agg/request.field/request.p restent utilisés même quand
    # `measures` est renseigné : le chemin `split` de
    # run_collection_aggregate les lit directement. Les deux niveaux se
    # valident donc toujours, pas l'un ou l'autre.
    _validate_p(request.agg, request.p, "p")
    for i, m in enumerate(request.measures or []):
        if m.metric is not None:
            raise UnknownAggregateField(
                f"measures[{i}].metric", "metric requires a dataset context"
            )
        check(m.field, f"measures[{i}].field")
        _validate_p(m.agg, m.p, f"measures[{i}].p")
        for name, t in (("numerator", m.numerator), ("denominator", m.denominator)):
            if t is not None:
                check(t.field, f"measures[{i}].{name}.field")
    for raw_name in request.filters:
        field_name, _ = _split_filter_key(raw_name)
        check(field_name, f"filters.{raw_name}")
    if request.bbox is not None and not table_info.geometry_column:
        raise UnknownAggregateField("bbox", "collection has no geometry")
    if request.geomIntersects is not None and not table_info.geometry_column:
        raise UnknownAggregateField("geomIntersects", "collection has no geometry")

    if request.orderBy is not None or request.limit is not None:
        if request.orderBy is None:
            raise UnknownAggregateField("limit", "limit requires orderBy")
        if not fields or request.split or request.bins is not None or request.sample is not None:
            raise UnknownAggregateField(
                "orderBy", "orderBy requires a groupBy without split, bins or sample"
            )
        if request.orderBy not in {_measure_label(m) for m in _measures_for(request)} | set(fields):
            raise UnknownAggregateField("orderBy", f"unknown orderBy '{request.orderBy}'")
    if request.limit is not None and not (1 <= request.limit <= MAX_GROUPS):
        raise UnknownAggregateField("limit", f"limit must be between 1 and {MAX_GROUPS}")

    if request.bins is not None:
        if request.field is None:
            raise UnknownAggregateField("bins", "bins requires a field")
        if fields:
            raise UnknownAggregateField("bins", "bins cannot combine with groupBy")
        if not (1 <= request.bins <= 100):
            raise UnknownAggregateField("bins", "bins must be between 1 and 100")

    if request.sample is not None:
        if request.field is None:
            raise UnknownAggregateField("sample", "sample requires a field")
        if fields:
            raise UnknownAggregateField("sample", "sample cannot combine with groupBy")
        if request.bins is not None:
            raise UnknownAggregateField("sample", "sample cannot combine with bins")
        if not (1 <= request.sample <= 2000):
            raise UnknownAggregateField("sample", "sample must be between 1 and 2000")


def _agg_expr(agg: str, field: str | None, p: float | None = None) -> str:
    if agg == "count":
        return "COUNT(*)"
    if field is None:
        raise UnknownAggregateField("field", f"agg '{agg}' requires a field")
    if agg == "countDistinct":
        # Pas de TRY_CAST ici, contrairement aux agrégats numériques :
        # compter des valeurs textuelles distinctes est légitime, et un cast
        # en DOUBLE les fusionnerait toutes sur NULL (donc 0 distinct).
        return f"COALESCE(COUNT(DISTINCT {_qi(field)}), 0)"
    col = f"TRY_CAST({_qi(field)} AS DOUBLE)"
    # Indéfini n'est PAS zéro (design §3.1) : pas de COALESCE sur sum/avg/
    # min/max non plus — un groupe sans aucune valeur castable (filtre vide,
    # champ texte) doit rendre null comme median/percentile/stddev
    # ci-dessous, sur le même fondement (« renvoyer 0 produirait un
    # graphique faux plutôt qu'un trou »), pas 0 (valeur réelle possible,
    # indistinguable d'une absence de donnée pour un consommateur — légende
    # de symbologie classée min/max, graphique sur un sous-ensemble vide).
    if agg == "sum":
        return f"SUM({col})"
    if agg == "avg":
        return f"AVG({col})"
    if agg == "min":
        return f"MIN({col})"
    if agg == "max":
        return f"MAX({col})"
    if agg == "median":
        return f"QUANTILE_CONT({col}, 0.5)"
    if agg == "percentile":
        # _validate_p a déjà garanti la présence et les bornes de p
        # (appelé par _validate_fields, avant tout appel à _agg_expr).
        assert p is not None
        return f"QUANTILE_CONT({col}, {p / 100.0!r})"
    if agg == "stddev":
        # SAMP (n-1) et non POP : parité visée avec le statisticType
        # "stddev" d'ArcGIS (cf. spec §3.1, parité affirmée non mesurée).
        return f"STDDEV_SAMP({col})"
    raise UnknownAggregateField("agg", f"unknown agg '{agg}'")


def _measure_expr(m: AggregateMeasure) -> str:
    """Expression SQL d'une mesure ; `ratio` = num / den, null si den vaut 0 ou null."""
    if m.agg == "ratio" and m.numerator is not None and m.denominator is not None:
        num = _agg_expr(m.numerator.agg, m.numerator.field, m.numerator.p)
        den = _agg_expr(m.denominator.agg, m.denominator.field, m.denominator.p)
        return f"(CAST({num} AS DOUBLE) / NULLIF({den}, 0))"
    return _agg_expr(m.agg, m.field, m.p)


# Agrégats acceptés par _agg_expr (source unique pour DatasetMetric.agg ;
# test_dataset_metrics_schema vérifie qu'aucun n'est inconnu de _agg_expr).
METRIC_AGGS = (
    "count",
    "countDistinct",
    "sum",
    "avg",
    "min",
    "max",
    "median",
    "percentile",
    "stddev",
)


def resolve_metrics(
    request: AggregateRequestBody, metrics: "Mapping[str, Any]"
) -> AggregateRequestBody:
    """REV-119 : remplace chaque mesure `{metric: nom}` par la mesure de la
    métrique nommée du dataset (`metrics[nom]` : .field/.agg/.p). Le libellé de
    ligne est la CLÉ de la métrique (stable), sauf libellé explicite. Duck-typé
    (`metrics` vient de app.configs, plus haut dans le contrat de couches).
    Métrique inconnue -> UnknownAggregateField, jamais un `count` silencieux."""
    if not any(m.metric is not None for m in request.measures or []):
        return request
    resolved: list[AggregateMeasure] = []
    for i, m in enumerate(request.measures or []):
        if m.metric is None:
            resolved.append(m)
            continue
        named = metrics.get(m.metric)
        if named is None:
            raise UnknownAggregateField(f"measures[{i}].metric", f"unknown metric '{m.metric}'")
        label = m.label or m.metric
        if named.agg == "ratio":
            # Références validées par DatasetPayload (métriques simples existantes).
            num, den = metrics[named.numerator], metrics[named.denominator]
            resolved.append(
                AggregateMeasure(
                    agg="ratio",
                    numerator=AggregateTerm(field=num.field, agg=num.agg, p=num.p),
                    denominator=AggregateTerm(field=den.field, agg=den.agg, p=den.p),
                    label=label,
                )
            )
            continue
        resolved.append(AggregateMeasure(field=named.field, agg=named.agg, p=named.p, label=label))
    return request.model_copy(update={"measures": resolved})


def resolve_dimensions(
    request: AggregateRequestBody, dimensions: "Mapping[str, Any]"
) -> AggregateRequestBody:
    """DATA-13 : `dimensions` (clés du dataset) -> groupBy (+ bucket de la dimension).
    Duck-typé comme resolve_metrics. Dimension inconnue -> UnknownAggregateField."""
    if request.dimensions is None:
        return request
    if request.groupBy:
        raise UnknownAggregateField("dimensions", "dimensions cannot combine with groupBy")
    named = []
    for key in request.dimensions:
        dim = dimensions.get(key)
        if dim is None:
            raise UnknownAggregateField("dimensions", f"unknown dimension '{key}'")
        named.append(dim)
    buckets = {d.bucket for d in named if d.bucket}
    if len(buckets) > 1:
        raise UnknownAggregateField("dimensions", "dimensions with different buckets")
    fields = [d.field for d in named]
    return request.model_copy(
        update={
            "dimensions": None,
            "groupBy": (fields[0] if len(fields) == 1 else fields) or None,
            "bucket": request.bucket or next(iter(buckets), None),
        }
    )


def apply_dataset(request: AggregateRequestBody, dataset: Any) -> AggregateRequestBody:
    """DATA-13 : métriques nommées puis filtre du dataset (prioritaire sur la requête).
    Duck-typé (`dataset` vient d'app.configs, plus haut dans le contrat de couches)."""
    request = resolve_metrics(request, getattr(dataset, "metrics", None) or {})
    request = resolve_dimensions(request, getattr(dataset, "dimensions", None) or {})
    filters = getattr(dataset, "filters", None) or {}
    if not filters:
        return request
    return request.model_copy(update={"filters": {**request.filters, **filters}})


def _measure_label(m: AggregateMeasure) -> str:
    """Libellé de colonne d'une mesure, dérivé quand l'auteur n'en donne pas.

    `p` fait partie de l'identité d'une mesure `percentile` : sans lui dans le
    libellé, deux centiles du même champ collisionnent et le pivot en perd un
    silencieusement (revue finale SP-23, I1). Les huit autres agrégats gardent
    le libellé historique `{agg}_{field}`.

    Site unique : `app.harvest.routes` et `app.mcp.tools` importent cette
    fonction plutôt que de redériver le libellé, pour que les trois surfaces
    d'agrégat produisent exactement la même clé de ligne.
    """
    if m.label:
        return m.label
    if m.agg == "ratio" and m.numerator is not None and m.denominator is not None:
        return f"ratio_{_term_label(m.numerator)}_{_term_label(m.denominator)}"
    agg = f"{m.agg}{m.p:g}" if m.agg == "percentile" and m.p is not None else m.agg
    return f"{agg}_{m.field}" if m.field else agg


def _term_label(t: AggregateTerm) -> str:
    return _measure_label(AggregateMeasure(field=t.field, agg=t.agg, p=t.p))


def _measures_for(request: AggregateRequestBody) -> list[AggregateMeasure]:
    if request.measures:
        return request.measures
    return [AggregateMeasure(field=request.field, agg=request.agg, label="value", p=request.p)]


def _build_where(request: AggregateRequestBody, table_info: TableInfo) -> tuple[str, list[Any]]:
    clauses = []
    params: list[Any] = []
    col_types = {c.name: c.type for c in table_info.columns}
    for raw_name, value in request.filters.items():
        name, suffix = _split_filter_key(raw_name)
        if suffix == "__in":
            values = split_in_values(value)
            clauses.append(f"{_qi(name)} IN ({', '.join('?' for _ in values)})")
            params.extend(values)
        elif suffix == "__ne":
            clauses.append(f"{_qi(name)} IS DISTINCT FROM ?")
            params.append(value)
        elif suffix == "__contains":
            escaped = value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            clauses.append(f"CAST({_qi(name)} AS VARCHAR) ILIKE ? ESCAPE '\\'")
            params.append(f"%{escaped}%")
        elif suffix in _RANGE_OPS and col_types.get(name) in ("date", "datetime"):
            # P25.12 : le lac stocke les dates en texte — comparaison TYPÉE
            # (TIMESTAMPTZ, TimeZone=UTC), et une borne haute « YYYY-MM-DD »
            # couvre tout le jour (exclusive sur le lendemain).
            col = f"TRY_CAST({_qi(name)} AS TIMESTAMPTZ)"
            if suffix == "__lte" and _DATE_ONLY.match(value):
                clauses.append(f"{col} < CAST(? AS TIMESTAMPTZ) + INTERVAL 1 DAY")
            else:
                clauses.append(f"{col} {_RANGE_OPS[suffix]} CAST(? AS TIMESTAMPTZ)")
            params.append(value)
        elif suffix in _RANGE_OPS:
            clauses.append(f"{_qi(name)} {_RANGE_OPS[suffix]} ?")
            params.append(value)
        else:
            clauses.append(f"{_qi(name)} = ?")
            params.append(value)
    if request.bbox is not None:
        # _validate_fields refuse déjà bbox sans colonne géométrie (appelé
        # avant _build_where par le seul appelant, run_collection_aggregate)
        # — narrowing explicite, pas une nouvelle règle.
        assert table_info.geometry_column is not None
        # Native GEOMETRY : la colonne géométrie du GeoParquet CDC est déjà
        # lue par DuckDB comme un type GEOMETRY (spike Task 1, vérifié
        # contre MinIO réel) — pas de ST_GeomFromWKB(...) ici.
        geom = _qi(table_info.geometry_column)
        sql, bparams = bbox_intersects_sql(geom, request.bbox)
        clauses.append(sql)
        params.extend(bparams)
    if request.geomIntersects is not None:
        # Même invariant que ci-dessus, pour geomIntersects.
        assert table_info.geometry_column is not None
        # SP-14n : intersection géométrique exacte, complément précis du bbox
        # ci-dessus (rectangle). Même colonne, même opérateur ST_Intersects —
        # seule la forme du second argument change (GeoJSON arbitraire, pas
        # une enveloppe rectangulaire).
        clauses.append(f"ST_Intersects({_qi(table_info.geometry_column)}, ST_GeomFromGeoJSON(?))")
        params.append(json.dumps(request.geomIntersects))
    return (f"WHERE {' AND '.join(clauses)}" if clauses else ""), params


# Longueur d'un filtre d'analyse : 1 000 identifiants de 64 caractères (sélection sur la carte), là
# où un corps de requête ordinaire s'arrête à 4 096 (InputModel).
MAX_FILTER_LENGTH = 65_536


class _SelectionFilters(AggregateRequestBody):
    filters: dict[str, Annotated[str, Field(max_length=MAX_FILTER_LENGTH)]] = {}


# Valeurs d'un `<champ>__in` en littéraux (sélection sur la carte) : borne la taille du SQL.
MAX_IN_VALUES = 1_000
_PLACEHOLDER = re.compile(r"\"(?:[^\"]|\"\")*\"|'(?:[^']|'')*'|\?")


def inline_where(
    table_info: TableInfo,
    *,
    filters: dict[str, str],
    bbox: tuple[float, float, float, float] | None = None,
    geom_intersects: dict[str, Any] | None = None,
) -> str | None:
    """Même WHERE que /aggregate (sans le mot-clé), valeurs en littéraux SQL : expression d'un
    `transform.filter`, qui n'a pas de paramètres liés. `bbox` et `geom_intersects` sont en
    WGS84, comparés à la géométrie ramenée en WGS84 si la collection a un autre CRS.
    Lève UnknownAggregateField ; None = aucun filtre."""
    request = _SelectionFilters(filters=filters, bbox=bbox, geomIntersects=geom_intersects)
    _validate_fields(request, table_info)
    if bbox is not None and not all(map(math.isfinite, bbox)):
        raise UnknownAggregateField("bbox", "bbox must be finite")
    for name, value in filters.items():
        if name.endswith("__in") and len(split_in_values(value)) > MAX_IN_VALUES:
            raise UnknownAggregateField(f"filters.{name}", f"at most {MAX_IN_VALUES} values")
    where, params = _build_where(_SelectionFilters(filters=filters), table_info)
    clauses = [where.removeprefix("WHERE ")] if where else []
    if table_info.geometry_column is not None:  # sinon refusé par _validate_fields
        geom = _qi(table_info.geometry_column)
        if table_info.srid not in (None, 4326):
            geom = f"ST_Transform({geom}, 'EPSG:{int(table_info.srid)}', 'EPSG:4326', true)"
        if bbox is not None:
            sql, bparams = bbox_intersects_sql(geom, bbox)
            clauses.append(sql)
            params += bparams
        if geom_intersects is not None:
            clauses.append(f"ST_Intersects({geom}, ST_GeomFromGeoJSON(?))")
            params.append(json.dumps(geom_intersects))
    if not clauses:
        return None
    values = iter(params)

    def literal(m: re.Match[str]) -> str:
        if m.group() != "?":
            return m.group()  # identifiant ou chaîne : un « ? » dedans n'est pas un paramètre
        v = next(values)
        return repr(float(v)) if isinstance(v, int | float) else _sql_lit(str(v))

    return _PLACEHOLDER.sub(literal, " AND ".join(clauses))


def bbox_intersects_sql(geom: str, bbox: Sequence[float]) -> tuple[str, list[float]]:
    """Clause DuckDB `ST_Intersects` pour un bbox 4326. Ouest > est = à cheval sur
    l'antiméridien (REV-364 a, même sémantique que /items) : deux enveloppes, car
    DuckDB réordonnerait sinon l'enveloppe en [est, ouest]. Partagée avec le mini-serveur."""
    minx, miny, maxx, maxy = bbox
    if minx > maxx:
        return (
            f"(ST_Intersects({geom}, ST_MakeEnvelope(?, ?, 180, ?))"
            f" OR ST_Intersects({geom}, ST_MakeEnvelope(-180, ?, ?, ?)))",
            [minx, miny, maxy, miny, maxx, maxy],
        )
    return f"ST_Intersects({geom}, ST_MakeEnvelope(?, ?, ?, ?))", [minx, miny, maxx, maxy]


def _top_n_sql(
    request: AggregateRequestBody, measures: list[AggregateMeasure], keys: list[str], default: str
) -> tuple[str, int | None]:
    """AUD-063 : clause ORDER BY (+ LIMIT) du top-N ; `default` = tri historique par clé.
    `keys` = expressions SQL des colonnes de groupe, dans l'ordre de `_groupby_fields`."""
    if request.orderBy is None:
        return f"ORDER BY {default}", None
    fields = _groupby_fields(request)
    labels = [_measure_label(m) for m in measures]
    target = f"m{labels.index(request.orderBy)}" if request.orderBy in labels else None
    if target is None:
        target = keys[fields.index(request.orderBy)]
    direction = request.order.upper()
    # NULLS LAST : un groupe sans valeur ne doit jamais coiffer un top-N décroissant.
    return f"ORDER BY {target} {direction} NULLS LAST, {default}", request.limit


def _key(value: Any) -> str | None:
    """P25.06 : un groupe NULL reste null (jamais la chaîne « None »)."""
    return None if value is None else str(value)


def _pivot_split(sql_rows: list[dict[str, Any]], *, category_key: str) -> list[dict[str, Any]]:
    categories: list[str | None] = []
    by_cat: dict[str | None, dict[str, Any]] = {}
    splits: list[str] = []
    seen_splits: set[str] = set()
    for r in sql_rows:
        cat = _key(r["__cat"])
        if cat not in by_cat:
            by_cat[cat] = {category_key: cat}
            categories.append(cat)
        sv = "null" if r["__split"] is None else str(r["__split"])
        if sv not in seen_splits:
            seen_splits.add(sv)
            splits.append(sv)
        by_cat[cat][sv] = r["__val"]
    for cat in categories:
        row = by_cat[cat]
        for sv in splits:
            row.setdefault(sv, 0)
    return [by_cat[c] for c in categories]


def _pivot_measures(
    sql_rows: list[dict[str, Any]], *, category_key: str, measures: list[AggregateMeasure]
) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for r in sql_rows:
        row: dict[str, Any] = {category_key: _key(r["__cat"])}
        for i, m in enumerate(measures):
            row[_measure_label(m)] = r[f"m{i}"]
        out.append(row)
    return out


def _pivot_multi_measures(
    sql_rows: list[dict[str, Any]], *, fields: list[str], measures: list[AggregateMeasure]
) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for r in sql_rows:
        row: dict[str, Any] = {f: r[f] for f in fields}
        for i, m in enumerate(measures):
            row[_measure_label(m)] = r[f"m{i}"]
        out.append(row)
    return out


def _run_binned_histogram(
    conn: duckdb.DuckDBPyConnection,
    *,
    dedup_cte: str,
    where_sql: str,
    where_params: list[Any],
    field: str,
    bins: int,
) -> list[dict[str, Any]]:
    field_expr = f"TRY_CAST({_qi(field)} AS DOUBLE)"
    minmax_sql = (
        f"{dedup_cte} SELECT MIN({field_expr}) AS lo, MAX({field_expr}) AS hi FROM live {where_sql}"
    )
    minmax_rows = _fetch_rows(conn, minmax_sql, where_params)
    lo = minmax_rows[0]["lo"] if minmax_rows else None
    hi = minmax_rows[0]["hi"] if minmax_rows else None
    if lo is None or hi is None:
        return []

    not_null_clause = f"{field_expr} IS NOT NULL"
    full_where = f"{where_sql} AND {not_null_clause}" if where_sql else f"WHERE {not_null_clause}"

    if lo == hi:
        sql = f"{dedup_cte} SELECT COUNT(*) AS __val FROM live {full_where}"
        rows = _fetch_rows(conn, sql, where_params)
        return [{"bucketIndex": 0, "bucketStart": lo, "bucketEnd": hi, "count": rows[0]["__val"]}]

    width = (hi - lo) / bins
    bucket_expr = f"LEAST(? - 1, CAST(FLOOR(({field_expr} - ?) / ?) AS INTEGER))"
    sql = (
        f"{dedup_cte} SELECT {bucket_expr} AS __bucket, COUNT(*) AS __val "
        f"FROM live {full_where} GROUP BY __bucket ORDER BY __bucket"
    )
    params = [bins, lo, width, *where_params]
    rows = _fetch_rows(conn, sql, params)
    return [
        {
            "bucketIndex": int(r["__bucket"]),
            "bucketStart": lo + r["__bucket"] * width,
            "bucketEnd": lo + (r["__bucket"] + 1) * width,
            "count": r["__val"],
        }
        for r in rows
    ]


def _run_sample(
    conn: duckdb.DuckDBPyConnection,
    *,
    dedup_cte: str,
    where_sql: str,
    where_params: list[Any],
    field: str,
    sample: int,
) -> list[dict[str, Any]]:
    field_expr = f"TRY_CAST({_qi(field)} AS DOUBLE)"
    # NOTE: The NOT NULL filter below excludes rows where TRY_CAST fails (returns NULL),
    # e.g. if a column contains non-numeric text. This path is currently untested because
    # test fixtures (geopandas/pyarrow) cannot create parquet files with mixed numeric
    # and non-numeric values in the same typed column. The filter is proven by code review
    # and is functionally correct, but lacks empirical test coverage. (See the renamed test
    # test_sample_returns_everything_when_more_requested_than_available for context.)
    not_null_clause = f"{field_expr} IS NOT NULL"
    full_where = f"{where_sql} AND {not_null_clause}" if where_sql else f"WHERE {not_null_clause}"
    sql = (
        f"{dedup_cte} SELECT {field_expr} AS value FROM live {full_where} "
        f"USING SAMPLE {int(sample)} ROWS"
    )
    return _fetch_rows(conn, sql, where_params)


def _has_seq_column(conn: duckdb.DuckDBPyConnection, glob: str, *, union_by_name: bool) -> bool:
    """Un GeoParquet écrit avant l'ajout de la colonne `_seq` (tie-break de
    _dedup_cte ci-dessous) ne l'a pas. Si AUCUN fichier du glob ne la porte
    (collection restée inactive depuis avant ce correctif), union_by_name=true
    ne suffit pas : la colonne est alors absente du schéma tout court, et y
    référer dans la CTE échouerait à la liaison (BinderException), pas
    seulement renvoyer NULL. Vérifié à l'exécution plutôt que supposé."""
    cols = conn.execute(
        f"SELECT * FROM read_parquet({_sql_lit(glob)}, hive_partitioning=true, "
        f"union_by_name={str(union_by_name).lower()}) LIMIT 0"
    ).description
    return any(c[0] == "_seq" for c in cols)


# Nom canonique de la colonne géométrie dans les GeoParquet du lac (celui
# qu'écrit app.cdc.parquet_writer via GeoDataFrame). Les lecteurs raisonnent
# en table_info.geometry_column (`geom` pour une collection importée) :
# lake_geometry_rename() fait le pont, UN seul endroit (RC-5).
LAKE_GEOMETRY_COLUMN = "geometry"


def lake_geometry_rename(table_info: TableInfo) -> str | None:
    """Clause DuckDB `"geometry" AS "<geometry_column>"` à poser dans
    `SELECT * RENAME (...)` sur un read_parquet du lac, ou None si rien à
    renommer (pas de géométrie, ou déjà nommée `geometry`)."""
    geom = table_info.geometry_column
    if not geom or geom == LAKE_GEOMETRY_COLUMN:
        return None
    return f"{_qi(LAKE_GEOMETRY_COLUMN)} AS {_qi(geom)}"


def _lake_column_names(conn: duckdb.DuckDBPyConnection, glob: str) -> set[str]:
    cols = conn.execute(
        f"SELECT * FROM read_parquet({_sql_lit(glob)}, hive_partitioning=true, "
        f"union_by_name=true) LIMIT 0"
    ).description
    return {c[0] for c in cols}


def _dedup_cte(
    conn: duckdb.DuckDBPyConnection,
    table_info: TableInfo,
    base_uri: str,
    tenant_id: str,
    collection_id: str,
) -> str:
    glob = f"{base_uri}/tenant_id={tenant_id}/collection_id={collection_id}/dt=*/*.parquet"
    pk = _qi(table_info.pk_column)
    # `_seq` départage un `_lsn` ex-aequo par l'ORDRE D'AJOUT réel au buffer
    # CDC (cf. app.cdc.consumer:54-70, app.cdc.buffer.CdcBufferManager.add) :
    # le settle CDC peut tagger deux transactions distinctes avec la même
    # LSN, et sans ce départage row_number() résolvait l'ex-aequo à la
    # première ligne rencontrée par DuckDB — pas nécessairement la plus
    # récente — servant silencieusement une valeur périmée. union_by_name=true
    # tolère un mélange de fichiers écrits avant/après l'ajout de `_seq` dans
    # la même collection (sans lui, un glob à schémas hétérogènes échoue
    # purement et simplement) ; COALESCE(_seq, -1) traite une ligne sans
    # `_seq` comme la plus ancienne possible, jamais pire que l'arbitraire
    # d'avant ce correctif. Si AUCUN fichier de la collection ne porte encore
    # `_seq` (collection inactive depuis avant ce correctif), la colonne est
    # absente du schéma tout court : retomber sur `_lsn` seul plutôt que de
    # référencer une colonne qui n'existe nulle part (échouerait à la liaison).
    snap = latest_snapshot(conn, base_uri, tenant_id, collection_id)
    has_seq = _has_seq_column(conn, glob, union_by_name=True) or (
        snap is not None and _has_seq_column(conn, snap[0], union_by_name=True)
    )
    order_by = "_lsn DESC, COALESCE(_seq, -1) DESC" if has_seq else "_lsn DESC"
    # Les Parquet portent `geometry` ; le reste du code lit geometry_column
    # (`geom` si importée) : renommé ici, donc `live` parle partout le nom de
    # la table. Parquet déjà au nom de la table (ou sans géométrie) : intact.
    rename = lake_geometry_rename(table_info)
    lake_cols = _lake_column_names(conn, glob)
    star = f"* RENAME ({rename})" if rename and LAKE_GEOMETRY_COLUMN in lake_cols else "*"
    # REV-311 : une colonne déclarée après l'écriture de TOUTES les partitions
    # est absente du schéma (union_by_name ne suffit pas : BinderException).
    # Rendue NULL ici, au point unique où tous les lecteurs du lac passent.
    if snap is not None:
        lake_cols |= _lake_column_names(conn, snap[0])
    skip = {table_info.pk_column, table_info.geometry_column}
    missing = [c.name for c in table_info.columns if c.name not in lake_cols and c.name not in skip]
    if missing:
        star += ", " + ", ".join(f"NULL AS {_qi(c)}" for c in missing)
    raw_files = f"read_parquet({_sql_lit(glob)}, hive_partitioning=true, union_by_name=true)"
    if snap is not None:
        # REV-280a : dernier snapshot d'état courant + lignes brutes plus récentes que sa
        # coupure (`_ts`, jamais la LSN : cf. app.analytics.snapshot). AUD-013 : seules les
        # PK touchées depuis la coupure passent par la fenêtre (latest_per_key).
        base = (
            f"SELECT * FROM read_parquet({_sql_lit(snap[0])}, hive_partitioning=true, "
            f"union_by_name=true)"
        )
        delta = f"SELECT * FROM {raw_files} WHERE _ts > {cut_seconds(snap[1])!r}"
        return (
            f"WITH raw AS (SELECT {star} FROM ({latest_per_key(base, delta, pk, order_by)})), "
            f"current AS (SELECT * FROM raw), "
            f"live AS (SELECT * FROM current WHERE _op != 'delete')"
        )
    return (
        f"WITH raw AS (SELECT {star} FROM {raw_files}), "
        f"current AS (SELECT * FROM raw QUALIFY row_number() OVER "
        f"(PARTITION BY {pk} ORDER BY {order_by}) = 1), "
        f"live AS (SELECT * FROM current WHERE _op != 'delete')"
    )


def _lake_files(
    conn: duckdb.DuckDBPyConnection, base_uri: str, tenant_id: str, collection_id: str
) -> list[str]:
    glob = f"{base_uri}/tenant_id={tenant_id}/collection_id={collection_id}/dt=*/*.parquet"
    return sorted(r[0] for r in conn.execute(f"SELECT file FROM glob({_sql_lit(glob)})").fetchall())


def _has_any_file(
    conn: duckdb.DuckDBPyConnection, base_uri: str, tenant_id: str, collection_id: str
) -> bool:
    return len(_lake_files(conn, base_uri, tenant_id, collection_id)) > 0


# AUD-063 : cache de résultat. La clé porte la LISTE des fichiers du lac : une écriture CDC,
# une compaction ou une purge change la liste, donc l'entrée devient inatteignable (jamais
# de donnée périmée, sans TTL). Les fichiers sont immuables sous un même nom. Le masquage
# (`masked_fields`) et le schéma entrent dans la clé : deux lecteurs de droits différents
# ne partagent jamais une entrée. ponytail: cache par processus (LRU 128 entrées, résultats
# <= 2000 lignes) ; passer à un cache partagé si le coût de recalcul par réplica pèse.
_CACHE_MAX_ENTRIES = 128

# AUD-099 : au plus _TENANT_SLOTS agrégats DuckDB simultanés par tenant et par processus ; au-delà,
# attente bornée puis AggregateBusy (429). Un tenant bavard ne prive plus les autres de threads.
# ponytail: par processus (pas global aux réplicas), constantes sans variable d'env ; passer à un
# verrou Postgres/une config si la borne doit varier par déploiement.
_TENANT_SLOTS = 4
_SLOT_WAIT_SECONDS = 10.0
_slots: dict[str, threading.BoundedSemaphore] = {}
_slots_lock = threading.Lock()


class AggregateBusy(Exception):
    """Trop d'agrégats simultanés pour ce tenant (le routeur répond 429 + Retry-After)."""


@contextlib.contextmanager
def tenant_slot(tenant_id: str) -> Iterator[None]:
    with _slots_lock:
        sem = _slots.setdefault(tenant_id, threading.BoundedSemaphore(_TENANT_SLOTS))
    if not sem.acquire(timeout=_SLOT_WAIT_SECONDS):
        raise AggregateBusy(tenant_id)
    try:
        yield
    finally:
        sem.release()


_CACHE_MAX_ROWS = 2000
_result_cache: "OrderedDict[str, tuple[str | list[str], list[dict[str, Any]]]]" = OrderedDict()
_as_of_cache: "OrderedDict[tuple[str, ...], str]" = OrderedDict()
_cache_lock = threading.Lock()


def _cache_key(
    files: list[str],
    *,
    tenant_id: str,
    collection_id: str,
    table_info: TableInfo,
    request: AggregateRequestBody,
    masked_fields: frozenset[str],
) -> str:
    raw = json.dumps(
        [
            files,
            tenant_id,
            collection_id,
            repr(table_info),
            request.model_dump_json(),
            sorted(masked_fields),
        ],
        default=str,
    )
    return hashlib.sha256(raw.encode()).hexdigest()


def _fetch_rows(
    conn: duckdb.DuckDBPyConnection, sql: str, params: list[Any]
) -> list[dict[str, Any]]:
    result = conn.execute(sql, params).fetchall()
    cols = [d[0] for d in conn.description]
    return [dict(zip(cols, (_finite(v) for v in r), strict=True)) for r in result]


def _finite(value: Any) -> Any:
    """P25.08 : inf/NaN ne sont pas sérialisables en JSON (500) — rendus null."""
    if isinstance(value, float) and not math.isfinite(value):
        return None
    return value


def _fetch_groups(
    conn: duckdb.DuckDBPyConnection, sql: str, params: list[Any], limit: int | None = None
) -> list[dict[str, Any]]:
    if limit is not None:  # top-N explicite : tronqué par demande, pas par le plafond
        return _fetch_rows(conn, f"{sql} LIMIT {limit}", params)
    rows = _fetch_rows(conn, f"{sql} LIMIT {MAX_GROUPS + 1}", params)
    if len(rows) > MAX_GROUPS:
        raise UnknownAggregateField("groupBy", f"too many groups (more than {MAX_GROUPS})")
    return rows


def run_collection_aggregate(
    conn: duckdb.DuckDBPyConnection,
    *,
    base_uri: str,
    tenant_id: str,
    collection_id: str,
    table_info: TableInfo,
    request: AggregateRequestBody,
    masked_fields: frozenset[str] = frozenset(),
) -> tuple[str | list[str], list[dict[str, Any]]]:
    """Garde commune (P25.01) de toute requête d'agrégat : budget de temps
    (interruption DuckDB) et valeur de filtre non convertible -> erreur
    métier (400) au lieu d'un 500. Mémoire/threads : open_connection."""

    def attempt() -> tuple[str | list[str], list[dict[str, Any]]]:
        key = _cache_key(
            _lake_files(conn, base_uri, tenant_id, collection_id),
            tenant_id=tenant_id,
            collection_id=collection_id,
            table_info=table_info,
            request=request,
            masked_fields=masked_fields,
        )
        with _cache_lock:
            hit = _result_cache.get(key)
            if hit is not None:
                _result_cache.move_to_end(key)
        if hit is not None:
            return hit[0], copy.deepcopy(hit[1])
        with tenant_slot(tenant_id):
            result = _run_collection_aggregate(
                conn,
                base_uri=base_uri,
                tenant_id=tenant_id,
                collection_id=collection_id,
                table_info=table_info,
                request=request,
                masked_fields=masked_fields,
            )
        if len(result[1]) <= _CACHE_MAX_ROWS:
            with _cache_lock:
                _result_cache[key] = (result[0], copy.deepcopy(result[1]))
                while len(_result_cache) > _CACHE_MAX_ENTRIES:
                    _result_cache.popitem(last=False)
        return result

    try:
        with statement_timeout(conn):
            # DATA-10 : relecture unique (liste du lac et clé de cache comprises).
            return retry_on_vanished_file(attempt)
    except StatementTimeout as exc:
        raise UnknownAggregateField("query", str(exc)) from exc
    except (duckdb.ConversionException, duckdb.InvalidInputException) as exc:
        # P25.07
        raise UnknownAggregateField("filters", f"invalid filter value: {exc}") from exc


def aggregate_columns(request: AggregateRequestBody, category_key: str | list[str]) -> list[str]:
    """Colonnes d'un résultat d'agrégat, connues même sans ligne (en-tête
    d'export, P25.09)."""
    if request.sample is not None:
        return ["value"]
    if request.bins is not None:
        return ["bucketIndex", "bucketStart", "bucketEnd", "count"]
    keys = category_key if isinstance(category_key, list) else [category_key]
    if request.split:
        return keys
    return keys + [_measure_label(m) for m in _measures_for(request)]


def lake_as_of(
    conn: duckdb.DuckDBPyConnection, base_uri: str, tenant_id: str, collection_id: str
) -> str | None:
    """P25.10/11 : horodatage ISO du dernier flush CDC présent dans le lac, ou
    None si le lac n'a encore aucune donnée pour la collection (réplication en
    attente). Le lac a jusqu'à ~30 s de retard sur la base."""
    files = tuple(_lake_files(conn, base_uri, tenant_id, collection_id))
    if not files:
        return None
    # Même invalidation que `_result_cache` : fichiers immuables, liste changée = clé changée.
    with _cache_lock:
        if files in _as_of_cache:
            _as_of_cache.move_to_end(files)
            return _as_of_cache[files]
    glob = f"{base_uri}/tenant_id={tenant_id}/collection_id={collection_id}/dt=*/*.parquet"
    try:
        with statement_timeout(conn):  # même budget que l'agrégat lui-même
            row = retry_on_vanished_file(
                lambda: conn.execute(
                    f"SELECT max(_ts) FROM read_parquet({_sql_lit(glob)}, "
                    f"hive_partitioning=true, union_by_name=true)"
                ).fetchone()
            )
    except (duckdb.Error, StatementTimeout):
        return None
    if not row or row[0] is None:
        return None
    as_of = iso_z(datetime.fromtimestamp(float(row[0]), UTC))
    with _cache_lock:
        _as_of_cache[files] = as_of
        while len(_as_of_cache) > _CACHE_MAX_ENTRIES:
            _as_of_cache.popitem(last=False)
    return as_of


def _run_collection_aggregate(
    conn: duckdb.DuckDBPyConnection,
    *,
    base_uri: str,
    tenant_id: str,
    collection_id: str,
    table_info: TableInfo,
    request: AggregateRequestBody,
    masked_fields: frozenset[str] = frozenset(),
) -> tuple[str | list[str], list[dict[str, Any]]]:
    fields = _groupby_fields(request)
    _validate_fields(request, table_info, masked_fields)

    # Déterminer le category_key à retourner en cas de collection vide.
    # Ce choix doit refléter le chemin d'exécution choisi par la validation.
    if request.sample is not None:
        category_key: str | list[str] = "value"
    elif request.bins is not None:
        category_key = "bucketIndex"
    else:
        category_key = fields if len(fields) > 1 else (fields[0] if fields else "group")

    if not _has_any_file(conn, base_uri, tenant_id, collection_id):
        if fields or request.sample is not None or request.bins is not None or request.split:
            return category_key, []
        # REV-277c : sans groupBy, le SQL rend toujours UNE ligne (P25.07) ;
        # le lac vide doit rendre la même, pas « aucune ligne ».
        zero = ("count", "countDistinct")
        return category_key, [
            {
                "group": "Total",
                **{
                    _measure_label(m): (0 if m.agg in zero else None)
                    for m in _measures_for(request)
                },
            }
        ]

    conn.execute("SET TimeZone='UTC'")  # P25.12 : comparaisons de dates en UTC
    dedup_cte = _dedup_cte(conn, table_info, base_uri, tenant_id, collection_id)
    where_sql, where_params = _build_where(request, table_info)

    if request.bins is not None:
        # _validate_fields a déjà refusé bins sans field (voir plus haut) —
        # narrowing explicite pour le vérificateur de types, pas une
        # nouvelle règle.
        assert request.field is not None
        rows = _run_binned_histogram(
            conn,
            dedup_cte=dedup_cte,
            where_sql=where_sql,
            where_params=where_params,
            field=request.field,
            bins=request.bins,
        )
        return "bucketIndex", rows

    if request.sample is not None:
        assert request.field is not None
        rows = _run_sample(
            conn,
            dedup_cte=dedup_cte,
            where_sql=where_sql,
            where_params=where_params,
            field=request.field,
            sample=request.sample,
        )
        return "value", rows

    if len(fields) > 1:
        measures = _measures_for(request)
        measure_cols = ", ".join(f"{_measure_expr(m)} AS m{i}" for i, m in enumerate(measures))
        group_cols = ", ".join(_qi(f) for f in fields)
        order_sql, top = _top_n_sql(request, measures, [_qi(f) for f in fields], group_cols)
        sql = (
            f"{dedup_cte} SELECT {group_cols}, {measure_cols} "
            f"FROM live {where_sql} GROUP BY {group_cols} {order_sql}"
        )
        sql_rows = _fetch_groups(conn, sql, where_params, top)
        return category_key, _pivot_multi_measures(sql_rows, fields=fields, measures=measures)

    single_field = fields[0] if fields else None
    if request.bucket:
        # _validate_fields exige déjà exactement un groupBy quand bucket est
        # posé (voir plus haut) — narrowing explicite, pas une nouvelle règle.
        assert single_field is not None
        # TRY_CAST(... AS TIMESTAMP) (naïf) jetterait silencieusement l'offset
        # d'une chaîne TIMESTAMPTZ-like (vérifié empiriquement contre duckdb
        # 1.5.5 : trois offsets différents produisent la même valeur naïve) —
        # deux lignes représentant le même instant réel avec des offsets
        # différents (backfill._pg_timestamp_str / wal2json écrivent
        # l'offset natif Postgres) finiraient dans deux buckets distincts.
        # Cast en TIMESTAMPTZ (qui interprète l'offset) puis normalisation
        # explicite en UTC avant DATE_TRUNC. Le TimeZone GUC de session pilote
        # l'interprétation d'une chaîne SANS offset (une colonne TIMESTAMP
        # nue) lors de ce cast — DuckDB l'assume par défaut au fuseau LOCAL de
        # la machine serveur (vérifié empiriquement : Europe/Paris ici),
        # jamais UTC ; sans le fixer explicitement, le bucket d'une colonne
        # TIMESTAMP nue dépendrait silencieusement du fuseau du serveur qui
        # exécute la requête. Fixé à UTC pour que ce cast soit un no-op sur
        # une chaîne sans offset (comportement inchangé) et normalise
        # correctement une chaîne avec offset (le correctif visé).
        conn.execute("SET TimeZone='UTC'")
        cat_expr = (
            f"DATE_TRUNC({_sql_lit(request.bucket)}, "
            f"TRY_CAST({_qi(single_field)} AS TIMESTAMPTZ) AT TIME ZONE "
            f"{_sql_lit(request.timeZone or 'UTC')})"
        )
    else:
        cat_expr = _qi(single_field) if single_field else "'Total'"

    if request.split:
        agg_sql = _agg_expr(request.agg, request.field, request.p)
        sql = (
            f"{dedup_cte} SELECT {cat_expr} AS __cat, {_qi(request.split)} AS __split, "
            f"{agg_sql} AS __val FROM live {where_sql} GROUP BY __cat, __split "
            f"ORDER BY __cat, __split"
        )
        sql_rows = _fetch_groups(conn, sql, where_params)
        return category_key, _pivot_split(sql_rows, category_key=str(category_key))

    measures = _measures_for(request)
    measure_cols = ", ".join(f"{_measure_expr(m)} AS m{i}" for i, m in enumerate(measures))
    # P25.05 : tri par clé (buckets temporels chronologiques). P25.07 : sans
    # groupBy, pas de GROUP BY — un filtre vide rend UNE ligne (count = 0).
    top = None
    grouping = ""
    if single_field:
        order_sql, top = _top_n_sql(request, measures, ["__cat"], "__cat")
        grouping = f"GROUP BY __cat {order_sql}"
    sql = f"{dedup_cte} SELECT {cat_expr} AS __cat, {measure_cols} FROM live {where_sql} {grouping}"
    sql_rows = _fetch_groups(conn, sql, where_params, top)
    return category_key, _pivot_measures(
        sql_rows, category_key=str(category_key), measures=measures
    )
