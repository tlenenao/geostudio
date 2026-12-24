# SPDX-License-Identifier: Apache-2.0
"""Q12 (porte V1) : parcours critiques en tests de propriété — filtres CQL2, règles CEL,
bbox, CRS. Chaque propriété compare le code à un oracle Python écrit indépendamment
(logique trivaluée SQL, arithmétique Python, bornes EPSG:4326), sur entrées générées."""

import re
from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.bbox import parse_bbox_floats
from app.collections.introspection import ColumnInfo, TableInfo
from app.errors import ValidationHTTPException
from app.features.cel_rules import (
    RuleNotApplicable,
    apply_calculations,
    constraint_errors,
    evaluate,
)
from app.features.cql2 import compile_cql2
from app.features.repository import FilterError
from app.features.routes import parse_crs
from app.ogc_crs import CRS84_URI, SUPPORTED_EPSG, collection_crs_fields, crs_uri

ORACLE_FEATURES = (
    "features-ogc-api-lister-lire-les-entites-d-une-collection-bbox-filtres-d-attribu",
    "donnees-domaines-et-regles-d-attributs",
)

# --- bbox ---------------------------------------------------------------------------

finite = st.floats(allow_nan=False, allow_infinity=False, width=64)
any_float = st.one_of(st.floats(allow_nan=True, allow_infinity=True), st.floats(-200, 200))


def _bbox_oracle(v: tuple[float, ...], check_bounds: bool) -> bool:
    minx, miny, maxx, maxy = v
    if any(x != x or x in (float("inf"), float("-inf")) for x in v) or miny > maxy:
        return False
    return not check_bounds or (
        max(abs(minx), abs(maxx)) <= 180 and max(abs(miny), abs(maxy)) <= 90
    )


@given(st.tuples(any_float, any_float, any_float, any_float), st.booleans())
def test_bbox_accepts_exactly_the_valid_rectangles_and_round_trips(v, check_bounds):
    raw = ",".join(repr(x) for x in v)
    if _bbox_oracle(v, check_bounds):
        assert parse_bbox_floats(raw, check_bounds=check_bounds) == v
    else:
        with pytest.raises(ValueError):
            parse_bbox_floats(raw, check_bounds=check_bounds)


@given(st.text(max_size=40))
def test_bbox_arbitrary_text_only_ever_raises_value_error(raw):
    try:
        out = parse_bbox_floats(raw)
    except ValueError:
        return
    assert out is not None and _bbox_oracle(out, True)


# --- CRS ----------------------------------------------------------------------------


@given(st.sampled_from(SUPPORTED_EPSG), st.sampled_from(["EPSG:{}", "epsg:{}", "uri"]))
def test_crs_round_trip_for_every_supported_code(srid, form):
    raw = crs_uri(srid) if form == "uri" else form.format(srid)
    assert parse_crs(raw, "crs") == srid


crs_text = st.one_of(
    st.text(max_size=30),
    st.builds(
        "EPSG:{}".format, st.text(st.characters(categories=["Nd", "No"]), min_size=1, max_size=5)
    ),
)


@given(crs_text)
def test_crs_arbitrary_text_is_supported_code_or_400(raw):
    """Jamais d'autre exception qu'un 400 (un chiffre Unicode non ASCII faisait 500)."""
    try:
        code = parse_crs(raw, "crs")
    except ValidationHTTPException as exc:
        assert exc.status_code == 400
        return
    assert code in SUPPORTED_EPSG


@given(st.integers(min_value=1, max_value=999_999))
def test_collection_crs_fields_lists_storage_once_with_crs84(srid):
    fields = collection_crs_fields(srid)
    assert fields["storageCrs"] == crs_uri(srid)
    assert fields["storageCrs"] in fields["crs"] and CRS84_URI in fields["crs"]
    assert len(fields["crs"]) == len(set(fields["crs"]))
    assert len(fields["crs"]) == len(SUPPORTED_EPSG) + (srid not in SUPPORTED_EPSG)


@given(st.integers(min_value=1, max_value=999_999), st.integers(min_value=1, max_value=999_999))
def test_crs_uri_is_injective(a, b):
    assert (crs_uri(a) == crs_uri(b)) == (a == b)


# --- CEL ----------------------------------------------------------------------------

CEL_INFO = TableInfo(
    table_name="t",
    pk_column="id",
    geometry_column=None,
    geometry_type=None,
    srid=None,
    columns=[
        ColumnInfo(name="a", type="integer", required=False),
        ColumnInfo(name="b", type="integer", required=False),
        ColumnInfo(name="s", type="string", required=False),
    ],
)
small_int = st.integers(min_value=-(2**40), max_value=2**40)
CMP_PY = {
    "<": lambda x, y: x < y,
    "<=": lambda x, y: x <= y,
    ">": lambda x, y: x > y,
    ">=": lambda x, y: x >= y,
    "==": lambda x, y: x == y,
    "!=": lambda x, y: x != y,
}


@given(small_int, small_int, st.sampled_from(sorted(CMP_PY)))
def test_cel_comparison_and_arithmetic_match_python(a, b, op):
    assert evaluate(CEL_INFO, f"a {op} b", {"a": a, "b": b}) is CMP_PY[op](a, b)
    assert evaluate(CEL_INFO, "a + b * 2 - a", {"a": a, "b": b}) == a + b * 2 - a


@given(st.text(max_size=20))
def test_cel_size_counts_code_points(s):
    assert evaluate(CEL_INFO, "size(s)", {"s": s}) == len(s)


@given(st.one_of(st.none(), small_int), st.one_of(st.none(), small_int))
def test_cel_constraint_violated_iff_oracle_false_and_null_is_not_applicable(a, b):
    info = TableInfo(**{**CEL_INFO.__dict__, "rules": [_rule("a <= b")]})
    errors = constraint_errors(info, {"a": a, "b": b})
    if a is None or b is None:
        assert errors == []  # optionnel != invalide
        with pytest.raises(RuleNotApplicable):
            evaluate(info, "a <= b", {"a": a, "b": b})
    else:
        assert bool(errors) is (a > b)


@given(st.one_of(st.none(), small_int), small_int, st.sampled_from(["default", "derived"]))
def test_cel_calculation_default_never_overwrites(a, b, mode):
    info = TableInfo(
        **{**CEL_INFO.__dict__, "rules": [_rule("b * 3", kind="calculation", mode=mode)]}
    )
    props: dict[str, Any] = {"a": a, "b": b}
    apply_calculations(info, props)
    expected = a if (mode == "default" and a is not None) else b * 3
    assert props["a"] == expected


def _rule(expression: str, *, kind: str = "constraint", mode: str = "default") -> dict[str, Any]:
    return {"kind": kind, "expression": expression, "field": "a", "message": "m", "mode": mode}


# --- CQL2 (PostGIS réel) -------------------------------------------------------------

CQL_INFO = TableInfo(
    table_name="q12_cql",
    pk_column="id",
    geometry_column="geom",
    geometry_type="Point",
    srid=4326,
    columns=[
        ColumnInfo(name="id", type="integer", required=True),
        ColumnInfo(name="pop", type="integer", required=False),
        ColumnInfo(name="nom", type="string", required=False),
    ],
)
NOMS = ["a", "B", "ab", "Ba", "b_a", None]
Row = tuple[int | None, str | None, int, int]  # pop, nom, x, y
Pred = tuple[str, Any]  # (cql2-text, oracle(row) -> True/False/None)

pops = st.integers(min_value=-4, max_value=4)
rows_st = st.lists(
    st.tuples(
        st.one_of(st.none(), pops),
        st.sampled_from(NOMS),
        st.integers(min_value=-180, max_value=180),
        st.integers(min_value=-90, max_value=90),
    ),
    max_size=12,
)


def _tv_not(v: bool | None) -> bool | None:
    return None if v is None else not v


def _tv_and(a: bool | None, b: bool | None) -> bool | None:
    if a is False or b is False:
        return False
    return None if a is None or b is None else True


def _tv_or(a: bool | None, b: bool | None) -> bool | None:
    if a is True or b is True:
        return True
    return None if a is None or b is None else False


def _null(v: Any, f: Any) -> bool | None:
    return None if v is None else f(v)


def _like(pattern: str) -> Any:
    rx = "".join(".*" if c == "%" else "." if c == "_" else re.escape(c) for c in pattern)
    return lambda s: re.fullmatch(rx, s, re.S) is not None


CQL_CMP = {"=": "==", "<>": "!=", "<": "<", "<=": "<=", ">": ">", ">=": ">="}
FLIP = {"=": "=", "<>": "<>", "<": ">", "<=": ">=", ">": "<", ">=": "<="}


@st.composite
def leaf(draw: st.DrawFn) -> Pred:
    kind = draw(
        st.sampled_from(
            ["cmp", "rcmp", "in", "between", "null", "str", "like", "casei", "bbox", "bool"]
        )
    )
    n = draw(pops)
    if kind == "cmp":
        op = draw(st.sampled_from(sorted(CQL_CMP)))
        return f"pop {op} {n}", lambda r: _null(r[0], lambda p: CMP_PY[CQL_CMP[op]](p, n))
    if kind == "rcmp":  # littéral à gauche
        op = draw(st.sampled_from(sorted(CQL_CMP)))
        return f"{n} {op} pop", lambda r: _null(r[0], lambda p: CMP_PY[CQL_CMP[FLIP[op]]](p, n))
    if kind == "in":
        vals = draw(st.lists(pops, min_size=1, max_size=4))
        neg = draw(st.booleans())
        sql = f"pop {'NOT ' if neg else ''}IN ({', '.join(map(str, vals))})"
        return sql, lambda r: _null(r[0], lambda p: (p in vals) != neg)
    if kind == "between":
        hi, neg = draw(pops), draw(st.booleans())
        sql = f"pop {'NOT ' if neg else ''}BETWEEN {n} AND {hi}"
        return sql, lambda r: _null(r[0], lambda p: (n <= p <= hi) != neg)
    if kind == "null":
        neg = draw(st.booleans())
        return f"pop IS {'NOT ' if neg else ''}NULL", lambda r: (r[0] is None) != neg
    if kind == "str":
        s, op = draw(st.sampled_from(NOMS[:-1])), draw(st.sampled_from(["=", "<>"]))
        return f"nom {op} '{s}'", lambda r: _null(r[1], lambda v: (v == s) == (op == "="))
    if kind == "like":
        pat = draw(st.text(alphabet="abB%_", max_size=4))
        neg = draw(st.booleans())
        sql = f"nom {'NOT ' if neg else ''}LIKE '{pat}'"
        return sql, lambda r: _null(r[1], lambda v: _like(pat)(v) != neg)
    if kind == "casei":
        s = draw(st.sampled_from(["A", "b", "AB", "bA"]))
        return f"CASEI(nom) = CASEI('{s}')", lambda r: _null(r[1], lambda v: v.lower() == s.lower())
    if kind == "bbox":
        # x0 > x1 = rectangle à cheval sur l'antiméridien (même sémantique que `bbox=`).
        x0, x1 = draw(st.integers(-180, 180)), draw(st.integers(-180, 180))
        y0, y1 = sorted(draw(st.tuples(*[st.integers(-90, 90)] * 2)))
        sql = f"S_INTERSECTS(geom, BBOX({x0},{y0},{x1},{y1}))"
        in_x = (lambda x: x0 <= x <= x1) if x0 <= x1 else (lambda x: x >= x0 or x <= x1)
        return sql, lambda r: in_x(r[2]) and y0 <= r[3] <= y1
    b = draw(st.booleans())
    return ("TRUE" if b else "FALSE"), lambda r: b


def _combine(children: st.SearchStrategy[Pred]) -> st.SearchStrategy[Pred]:
    def and_(p: tuple[Pred, Pred]) -> Pred:
        (sa, fa), (sb, fb) = p
        return f"({sa} AND {sb})", lambda r: _tv_and(fa(r), fb(r))

    def or_(p: tuple[Pred, Pred]) -> Pred:
        (sa, fa), (sb, fb) = p
        return f"({sa} OR {sb})", lambda r: _tv_or(fa(r), fb(r))

    def not_(p: Pred) -> Pred:
        return f"NOT ({p[0]})", lambda r: _tv_not(p[1](r))

    pair = st.tuples(children, children)
    return st.one_of(pair.map(and_), pair.map(or_), children.map(not_))


predicates = st.recursive(leaf(), _combine, max_leaves=6)


@pytest.fixture(scope="module")
def cql_conn(pg_engine):
    with pg_engine.connect() as conn:
        conn.execute(
            text(
                "CREATE TEMP TABLE q12_cql (id serial PRIMARY KEY, pop integer, nom text, "
                "geom geometry(Point, 4326))"
            )
        )
        conn.commit()
        yield conn


@pytest.mark.postgis
@given(rows=rows_st, pred=predicates)
def test_cql2_selects_exactly_the_rows_where_the_oracle_is_true(cql_conn, rows, pred):
    expr, oracle = pred
    sql, params = compile_cql2(Session(bind=cql_conn), CQL_INFO, expr)
    cql_conn.execute(text("TRUNCATE q12_cql RESTART IDENTITY"))
    for pop, nom, x, y in rows:
        cql_conn.execute(
            text(
                "INSERT INTO q12_cql (pop, nom, geom) "
                "VALUES (:p, :n, ST_SetSRID(ST_MakePoint(:x, :y), 4326))"
            ),
            {"p": pop, "n": nom, "x": x, "y": y},
        )
    got = cql_conn.execute(text(f"SELECT id FROM q12_cql WHERE {sql} ORDER BY id"), params)
    expected = [i for i, r in enumerate(rows, start=1) if oracle(r) is True]
    assert [r[0] for r in got] == expected, expr


@pytest.mark.postgis
@given(st.text(alphabet=" ()',=<>%_abnopmINOTANDLKE0123456789.-", max_size=40))
def test_cql2_garbage_is_filter_error_never_a_crash(cql_conn, expr):
    try:
        sql, params = compile_cql2(Session(bind=cql_conn), CQL_INFO, expr)
    except FilterError as exc:
        assert exc.code == "invalid_filter"
        return
    nested = cql_conn.begin_nested()
    try:
        cql_conn.execute(text(f"SELECT count(*) FROM q12_cql WHERE {sql}"), params)
    finally:
        nested.rollback()
