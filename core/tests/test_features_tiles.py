# SPDX-License-Identifier: Apache-2.0
"""Helpers purs du service de tuiles MVT (spec SP-24 §3.1). Aucun accès base :
on teste la validation des coordonnées, la liste des colonnes de propriétés et
la forme du SQL produit — le SQL réel est exercé par
test_features_tiles_postgis.py."""

import pytest

from app.collections.introspection import ColumnInfo, TableInfo
from app.configs.geo_limits_dep import get_request_geo_limits
from app.features.tiles import (
    MAX_TILE_FEATURES,
    TILE_STATEMENT_TIMEOUT_MS,
    InvalidTileCoords,
    build_mvt_sql,
    mvt_feature_id_column,
    mvt_property_columns,
    validate_tile_coords,
)


def _quote(identifier: str) -> str:
    return '"' + identifier.replace('"', '""') + '"'


def _info(pk_type: str = "integer", **kwargs) -> TableInfo:
    defaults = dict(
        table_name="demo_incidents",
        pk_column="id",
        geometry_column="geom",
        geometry_type="Point",
        srid=4326,
        columns=[
            ColumnInfo(name="id", type=pk_type, required=False),
            ColumnInfo(name="titre", type="string", required=True),
            ColumnInfo(name="tenant_id", type="string", required=True),
        ],
    )
    defaults.update(kwargs)
    return TableInfo(**defaults)


@pytest.mark.parametrize("coords", [(0, 0, 0), (1, 1, 1), (24, 0, 0), (2, 3, 3)])
def test_valid_coords_are_accepted(coords):
    assert validate_tile_coords(*coords) is None


@pytest.mark.parametrize(
    "coords",
    [(-1, 0, 0), (25, 0, 0), (0, 1, 0), (0, 0, 1), (1, 2, 0), (1, 0, 2), (2, -1, 0)],
)
def test_out_of_range_coords_are_rejected(coords):
    with pytest.raises(InvalidTileCoords):
        validate_tile_coords(*coords)


def test_tenant_id_never_becomes_a_tile_property():
    assert mvt_property_columns(_info()) == ["id", "titre"]


def test_integer_primary_key_becomes_the_mvt_feature_id():
    assert mvt_feature_id_column(_info(pk_type="integer")) == "id"


def test_non_integer_primary_key_yields_no_feature_id():
    # PostGIS ignore un feature_id non entier ; on préfère ne rien passer
    # plutôt que dépendre de sa clémence. Le shell retombe alors sur la
    # propriété de PK (cf. Task 10).
    assert mvt_feature_id_column(_info(pk_type="string")) is None


def test_sql_filters_on_the_untransformed_geometry_column():
    sql = build_mvt_sql(_quote, _info())
    # Le && porte sur t."geom" brut, jamais sur ST_Transform(t."geom", …) :
    # sinon l'index GiST de la Task 4 ne sert à rien (spec §3.2).
    assert 't."geom" && ST_Transform(ST_TileEnvelope(:z, :x, :y), :srid)' in sql
    assert 'ST_Transform(t."geom", 3857) &&' not in sql


def test_sql_quotes_every_identifier_and_carries_the_columns():
    sql = build_mvt_sql(_quote, _info())
    assert 'public."demo_incidents"' in sql
    assert 't."titre" AS "titre"' in sql
    assert '"tenant_id"' not in sql
    assert "ST_AsMVT(" in sql
    assert "ST_AsMVTGeom(" in sql


def test_list_column_is_projected_as_a_json_string_in_mvt_sql():
    # ST_AsMVT n'accepte que des propriétés scalaires (spec REV-191 §D) : une
    # colonne "list" (text[] introspecté) doit passer par to_jsonb(...)::text
    # plutôt que la colonne array brute, que ST_AsMVT ne sait pas sérialiser.
    info = _info(
        columns=[
            ColumnInfo(name="id", type="integer", required=False),
            ColumnInfo(name="titre", type="string", required=True),
            ColumnInfo(name="tenant_id", type="string", required=True),
            ColumnInfo(name="tags", type="list", list_item_type="string", required=False),
        ]
    )
    sql = build_mvt_sql(_quote, info)
    assert 'to_jsonb(t."tags")::text AS "tags"' in sql
    assert 't."tags" AS "tags"' not in sql


def test_sql_drops_rows_whose_tile_geometry_is_null():
    assert "IS NOT NULL" in build_mvt_sql(_quote, _info())


def test_sql_caps_the_number_of_features_read_per_tile():
    # I3 de la revue finale SP-24 : sans plafond, un seul GET sur une
    # collection dense agrège toute la table en une tuile en mémoire, par un
    # appelant potentiellement anonyme et sans trace d'audit.
    sql = build_mvt_sql(_quote, _info())
    # DANS la sous-requête : c'est le nombre de lignes lues qu'on borne, pas
    # la sortie de l'agrégat (toujours une ligne).
    assert sql.index("LIMIT :max_features + 1") < sql.index(") AS tile")
    # tri déterministe avant le plafond (P29.09) ; AUD-055 : hash de la PK (échantillon
    # représentatif), PK en départage — jamais « les plus petites PK ».
    assert 'ORDER BY hashtextextended(t."id"::text, 0), t."id" LIMIT' in sql
    # Pas de fonction fenêtre : elle forcerait un tri complet de toutes les
    # lignes de l'emprise AVANT le LIMIT (perf sur grosses collections).
    assert "row_number" not in sql.lower()


def test_the_tile_route_is_mounted_unconditionally(core_db):
    from app.main import create_app

    # FastAPI >=0.130 n'expose plus les routes incluses comme des APIRoute
    # aplaties dans app.routes (nouvelle classe interne _IncludedRouter, sans
    # attribut .path) : le schéma OpenAPI généré reste la façon stable et
    # publique de vérifier qu'un chemin est monté, indépendamment de la
    # représentation interne du routage.
    paths = set(create_app().openapi()["paths"])
    assert "/v1/collections/{collection_id}/tiles/{z}/{x}/{y}.mvt" in paths


def _client(core_db, monkeypatch, info: TableInfo | None = None, collection=None):
    """App réelle, session et collection substituées : ces cas-là échouent
    AVANT tout SQL, donc aucune base n'est nécessaire."""
    from types import SimpleNamespace

    from fastapi.testclient import TestClient

    from app import db
    from app.auth.dependency import get_current_user_optional
    from app.collections.introspection import TableNotFound
    from app.collections.routes import get_introspector
    from app.features import tiles as tiles_module
    from app.main import create_app

    app = create_app()
    col = collection or SimpleNamespace(
        id="demo_incidents",
        table_name="demo_incidents",
        tenant_id="default",
        is_public=True,
        sensitive_fields=[],
    )
    monkeypatch.setattr(tiles_module, "get_collection_for_read", lambda s, u, c, *, guest=None: col)
    app.dependency_overrides[db.get_session] = lambda: None
    app.dependency_overrides[get_request_geo_limits] = lambda: {}
    app.dependency_overrides[get_current_user_optional] = lambda: None
    app.dependency_overrides[get_introspector] = lambda: (
        lambda s, t: info if info is not None else (_ for _ in ()).throw(TableNotFound(t))
    )
    return TestClient(app)


def test_zoom_out_of_range_is_a_400(core_db, monkeypatch):
    r = _client(core_db, monkeypatch, _info()).get(
        "/v1/collections/demo_incidents/tiles/99/0/0.mvt"
    )
    assert r.status_code == 400
    assert "z must be within" in r.json()["detail"]


def test_x_out_of_range_for_the_zoom_is_a_400(core_db, monkeypatch):
    r = _client(core_db, monkeypatch, _info()).get("/v1/collections/demo_incidents/tiles/1/9/0.mvt")
    assert r.status_code == 400


def test_collection_without_geometry_is_a_400(core_db, monkeypatch):
    info = _info(geometry_column=None, geometry_type=None, srid=None)
    r = _client(core_db, monkeypatch, info).get("/v1/collections/demo_incidents/tiles/0/0/0.mvt")
    assert r.status_code == 400
    assert "geometry" in r.json()["detail"]


def test_unknown_table_is_a_404(core_db, monkeypatch):
    r = _client(core_db, monkeypatch, None).get("/v1/collections/demo_incidents/tiles/0/0/0.mvt")
    assert r.status_code == 404


class _RecordingSession:
    """Session enregistreuse : la route va jusqu'au bout de son chemin
    nominal sans base, ce qui laisse observer les DEUX instructions qu'elle
    émet (le garde de durée, puis la requête de tuile) et leurs paramètres."""

    def __init__(self):
        self.calls: list[tuple[str, dict | None]] = []

    def execute(self, statement, params=None):
        from types import SimpleNamespace

        self.calls.append((str(statement), params))
        # get_collection_tile lit désormais 2 colonnes (tuile, count(*)) via
        # .first() — la 2e valeur n'est pas MAX_TILE_FEATURES ici, ces tests
        # ne portent pas sur la troncature (cf. test_features_tiles_postgis.py).
        return SimpleNamespace(first=lambda: (b"\x1a\x02", 1))


def _recording_client(core_db, monkeypatch):
    monkeypatch.setenv("CORE_TILE_AGG_MAX_ZOOM", "0")  # ni sonde ni agrégation par défaut
    from contextlib import contextmanager
    from types import SimpleNamespace

    from fastapi.testclient import TestClient

    from app import db
    from app.auth.dependency import get_current_user_optional
    from app.collections.routes import get_introspector
    from app.features import tiles as tiles_module
    from app.features.routes import get_rls_scope
    from app.main import create_app

    @contextmanager
    def null_scope(session, tenant_id, *, masked=False):
        yield

    app = create_app()
    session = _RecordingSession()
    col = SimpleNamespace(
        id="demo_incidents",
        table_name="demo_incidents",
        tenant_id="default",
        is_public=True,
        sensitive_fields=[],
    )
    monkeypatch.setattr(tiles_module, "get_collection_for_read", lambda s, u, c, *, guest=None: col)
    monkeypatch.setattr(tiles_module, "quote_ident", lambda s, name: f'"{name}"')
    app.dependency_overrides[db.get_session] = lambda: session
    app.dependency_overrides[get_current_user_optional] = lambda: None
    app.dependency_overrides[get_introspector] = lambda: lambda s, t: _info()
    app.dependency_overrides[get_rls_scope] = lambda: null_scope
    return TestClient(app), session


def test_the_tile_query_runs_under_a_statement_timeout(core_db, monkeypatch):
    client, session = _recording_client(core_db, monkeypatch)
    assert client.get("/v1/collections/demo_incidents/tiles/0/0/0.mvt").status_code == 200
    timeout_sql, timeout_params = session.calls[0]
    # Posé AVANT la requête de tuile, et transaction-local (set_config(...,
    # true)) : rien ne fuit sur la connexion suivante à travers PgBouncer.
    assert "set_config('statement_timeout'" in timeout_sql
    assert timeout_params == {"ms": str(TILE_STATEMENT_TIMEOUT_MS)}
    assert "ST_AsMVT(" in session.calls[1][0]


def test_the_tile_query_binds_the_feature_cap(core_db, monkeypatch):
    client, session = _recording_client(core_db, monkeypatch)
    assert client.get("/v1/collections/demo_incidents/tiles/0/0/0.mvt").status_code == 200
    tile_sql, tile_params = session.calls[1]
    assert "LIMIT :max_features" in tile_sql
    assert tile_params["max_features"] == MAX_TILE_FEATURES


def test_agg_cell_size_halves_per_zoom():
    from app.features.tiles import agg_cell_size

    assert agg_cell_size(3) == pytest.approx(agg_cell_size(2) / 2)


def test_agg_sql_groups_on_snapped_grid():
    from app.features.tiles import build_agg_mvt_sql

    sql = build_agg_mvt_sql(lambda n: f'"{n}"', _info())
    assert "floor(" in sql and "point_count" in sql and "GROUP BY" in sql
    assert "titre" not in sql


def test_every_binning_sql_encodes_once_per_cell_not_per_feature():
    """Sans MATERIALIZED, le filtre sur la géométrie encodée est poussé sous le GROUP BY."""
    from app.features.tiles import build_agg_mvt_sql, build_bin_mvt_sql

    def quote(n):
        return f'"{n}"'

    sqls = [build_agg_mvt_sql(quote, _info())]
    sqls += [build_bin_mvt_sql(quote, _info(), None, s, "count", None) for s in ("square", "hex")]
    for sql in sqls:
        assert "cells AS MATERIALIZED (" in sql and "cells AS (" not in sql


def test_tile_agg_zoom_default_and_disabled(monkeypatch):
    from app.features.tiles import tile_agg_max_zoom

    monkeypatch.delenv("CORE_TILE_AGG_MAX_ZOOM", raising=False)
    assert tile_agg_max_zoom() == 7
    monkeypatch.setenv("CORE_TILE_AGG_MAX_ZOOM", "0")
    assert tile_agg_max_zoom() == 0


@pytest.mark.parametrize("raw", ["abc", "", "-3", "7.5"])
def test_tile_agg_zoom_invalid_is_refused_at_startup(monkeypatch, raw):
    from pydantic import ValidationError

    from app.settings import get_settings

    monkeypatch.setenv("CORE_TILE_AGG_MAX_ZOOM", raw)
    if raw == "":  # vide = non posée : défaut 7
        assert get_settings().core_tile_agg_max_zoom == 7
    else:
        with pytest.raises(ValidationError):
            get_settings()


def _dense_recording(core_db, monkeypatch, *, fail_agg=False):
    from types import SimpleNamespace

    client, session = _recording_client(core_db, monkeypatch)
    monkeypatch.setenv("CORE_TILE_AGG_MAX_ZOOM", "7")

    def execute(statement, params=None):
        sql = str(statement)
        session.calls.append((sql, params))
        if "LIMIT :max_features + 1) s" in sql:
            return SimpleNamespace(scalar=lambda: MAX_TILE_FEATURES + 1)
        if fail_agg and "point_count" in sql:
            from sqlalchemy.exc import OperationalError

            raise OperationalError(sql, {}, SimpleNamespace(sqlstate="57014"))
        return SimpleNamespace(first=lambda: (b"\x1a\x02", 0))

    session.execute = execute
    return client, session


def test_dense_tile_runs_the_aggregation_only_with_its_own_shorter_timeout(core_db, monkeypatch):
    from app.features.tiles import TILE_AGG_STATEMENT_TIMEOUT_MS

    client, session = _dense_recording(core_db, monkeypatch)
    r = client.get("/v1/collections/demo_incidents/tiles/0/0/0.mvt")
    assert r.status_code == 200 and r.headers["X-Tile-Aggregated"] == "true"
    sqls = [c[0] for c in session.calls]
    # sonde bornée, puis agrégation : la lecture brute (5001 lignes + propriétés) n'a pas lieu
    assert not any("ST_AsMVTGeom(ST_Transform" in q and "point_count" not in q for q in sqls)
    assert TILE_AGG_STATEMENT_TIMEOUT_MS < TILE_STATEMENT_TIMEOUT_MS
    timeouts = [c[1]["ms"] for c in session.calls if "set_config('statement_timeout'" in c[0]]
    assert timeouts == [str(TILE_STATEMENT_TIMEOUT_MS), str(TILE_AGG_STATEMENT_TIMEOUT_MS)]


def test_aggregation_timeout_is_a_503(core_db, monkeypatch):
    client, _ = _dense_recording(core_db, monkeypatch, fail_agg=True)
    r = client.get("/v1/collections/demo_incidents/tiles/0/0/0.mvt")
    assert r.status_code == 503
    assert r.json()["code"] == "tile_aggregation_timed_out"
    assert "Retry-After" in r.headers
