# SPDX-License-Identifier: Apache-2.0
"""Tuiles MVT sur PostGIS réel (spec SP-24 §6, preuves 2 et 3). Le point de
ces tests : prouver que l'isolation tenant vient de la RLS (rôle gis_rls +
GUC app.tenant_id), pas d'un filtre applicatif — donc aucune substitution du
scope RLS ni du repository ici, contrairement aux tests SQLite."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app import db
from app.auth.dependency import get_current_user, get_current_user_optional
from app.db import Base, make_session_factory, request_scoped_session
from app.main import create_app
from app.tenants.repository import get_or_create_default_tenant
from app.users.repository import get_or_create_user

pytestmark = pytest.mark.postgis

TILE_PATH = "/v1/collections/demo_incidents/tiles/0/0/0.mvt"


@pytest.fixture()
def pg_app(core_db, pg_engine):
    Base.metadata.create_all(pg_engine)
    with pg_engine.begin() as conn:
        conn.execute(text("DROP TABLE IF EXISTS demo_incidents"))
        conn.execute(
            text(
                "CREATE TABLE demo_incidents (id serial PRIMARY KEY, "
                "titre text NOT NULL, geom geometry(Point, 4326))"
            )
        )
    Session = make_session_factory(pg_engine)
    with Session() as s:
        tenant = get_or_create_default_tenant(s)
        admin = get_or_create_user(
            s,
            tenant_id=tenant.id,
            oidc_sub="a",
            username="admin",
            email=None,
            first_name="",
            last_name="",
            bootstrap_admin=True,
        )
        s.commit()
    app = create_app()

    def override_session():
        with request_scoped_session(Session) as session:
            yield session

    app.dependency_overrides[db.get_session] = override_session
    app.dependency_overrides[get_current_user] = lambda: admin
    app.dependency_overrides[get_current_user_optional] = lambda: admin
    client = TestClient(app)
    client.post("/v1/collections", json={"tableName": "demo_incidents"})
    yield client, app, Session
    with pg_engine.begin() as conn:
        conn.execute(text("DROP TABLE IF EXISTS demo_incidents"))
        conn.execute(
            text("TRUNCATE collection_shares, collections, audit_log, users, tenants CASCADE")
        )


@pytest.fixture(autouse=True)
def _no_tile_cache(monkeypatch):
    # ces tests exigent que le SQL de tuile s'exécute (borne, JIT, audit) : cache coupé
    monkeypatch.setenv("CORE_TILE_CACHE_BYTES", "0")


@pytest.fixture(autouse=True)
def _no_aggregation_by_default(monkeypatch):
    # Les tests historiques de troncature visent z=0 : agrégation coupée sauf demande.
    monkeypatch.setenv("CORE_TILE_AGG_MAX_ZOOM", "0")


def _insert(client, titre: str, lon: float = 2.35, lat: float = 48.85):
    r = client.post(
        "/v1/collections/demo_incidents/items",
        json={
            "type": "Feature",
            "properties": {"titre": titre},
            "geometry": {"type": "Point", "coordinates": [lon, lat]},
        },
    )
    assert r.status_code == 201, r.text


def test_an_empty_tile_is_a_204(pg_app):
    client, _, _ = pg_app
    r = client.get(TILE_PATH)
    assert r.status_code == 204
    assert r.content == b""


def test_a_tile_carries_the_properties_but_never_tenant_id(pg_app):
    client, _, _ = pg_app
    _insert(client, "Fuite avenue de la Gare")
    r = client.get(TILE_PATH)
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("application/vnd.mapbox-vector-tile")
    # Les noms de colonnes apparaissent en clair dans les clés du MVT (protobuf
    # non compressé) : une assertion sur les octets suffit et évite d'ajouter
    # un décodeur MVT aux dépendances de test.
    assert b"titre" in r.content
    assert b"Fuite avenue de la Gare" in r.content
    assert b"tenant_id" not in r.content


def test_a_public_collection_is_readable_anonymously(pg_app):
    client, app, _ = pg_app
    _insert(client, "Publique")
    client.patch("/v1/collections/demo_incidents", json={"isPublic": True})
    app.dependency_overrides[get_current_user_optional] = lambda: None
    r = client.get(TILE_PATH)
    assert r.status_code == 200
    assert r.headers["cache-control"] == "public, max-age=300"


def test_a_private_collection_tile_is_never_cached_publicly(pg_app):
    client, _, _ = pg_app
    _insert(client, "Privée")
    r = client.get(TILE_PATH)
    assert r.status_code == 200
    assert r.headers["cache-control"] == "private, max-age=300"


def test_a_private_collection_is_a_404_anonymously(pg_app):
    client, app, _ = pg_app
    _insert(client, "Privée")
    app.dependency_overrides[get_current_user_optional] = lambda: None
    r = client.get(TILE_PATH)
    assert r.status_code == 404
    # Pas d'assertion supplémentaire sur r.content ici : un 404 FastAPI est un
    # corps JSON `{"detail": "collection not found"}` qui ne peut structurellement
    # jamais contenir le titre de la donnée, que l'autorisation ait ou non
    # fonctionné correctement — vérifier son absence n'apporterait aucune preuve.


def test_rows_of_another_tenant_never_reach_the_tile(pg_app):
    """Preuve de RLS, pas preuve de WHERE : la ligne du tenant "autre" est
    insérée directement en base (donc invisible d'aucun filtre applicatif de
    la route), et ne doit pas sortir dans la tuile du tenant "default"."""
    client, _, Session = pg_app
    _insert(client, "Chez nous")
    with Session() as s:
        s.execute(
            text(
                "INSERT INTO demo_incidents (titre, geom, tenant_id) VALUES "
                "('Chez le voisin', ST_SetSRID(ST_MakePoint(2.35, 48.85), 4326), 'autre')"
            )
        )
        s.commit()
    # Preuve que la ligne du voisin existe réellement en base, hors RLS
    # (connexion superutilisateur de test, aucun SET ROLE ici) — sinon
    # l'assertion finale passerait aussi bien si l'INSERT avait
    # silencieusement échoué.
    with Session() as s:
        neighbour_count = s.execute(
            text("SELECT count(*) FROM demo_incidents WHERE titre = 'Chez le voisin'")
        ).scalar()
    assert neighbour_count == 1
    content = client.get(TILE_PATH).content
    assert b"Chez nous" in content
    assert b"Chez le voisin" not in content


def test_a_dense_tile_is_truncated_to_the_feature_cap(pg_app, monkeypatch):
    """I3 de la revue finale SP-24 : le plafond est un vrai LIMIT exécuté par
    Postgres, pas seulement une chaîne présente dans le SQL. Plafond abaissé
    à 2 pour ne pas avoir à insérer 5000 lignes."""
    from app.features import tiles as tiles_module

    client, _, _ = pg_app
    monkeypatch.setattr(tiles_module, "MAX_TILE_FEATURES", 2)
    for titre in ("Alpha", "Bravo", "Charlie"):
        _insert(client, titre)
    r = client.get(TILE_PATH)
    assert r.status_code == 200
    # P29.09 : sélection déterministe (hash de PK, AUD-055), identique d'un appel à l'autre.
    assert sum(1 for t in (b"Alpha", b"Bravo", b"Charlie") if t in r.content) == 2
    assert client.get(TILE_PATH).content == r.content


def test_a_dense_tile_is_a_spatially_unbiased_sample_not_the_smallest_pks(pg_app, monkeypatch):
    """AUD-055 : plus de coupe « PK les plus petites » : sur 60 lignes et un plafond
    de 10, l'échantillon n'est pas le préfixe 1..10."""
    from app.features import tiles as tiles_module

    client, _, Session = pg_app
    monkeypatch.setattr(tiles_module, "MAX_TILE_FEATURES", 10)
    with Session() as s:
        s.execute(
            text(
                "INSERT INTO demo_incidents (titre, geom) SELECT 'T' || lpad(g::text, 3, '0'), "
                "ST_SetSRID(ST_MakePoint(2.0 + g * 0.001, 48.0), 4326) "
                "FROM generate_series(1, 60) g"
            )
        )
        s.commit()
    r = client.get(TILE_PATH)
    kept = {f"T{i:03d}".encode() for i in range(1, 61) if f"T{i:03d}".encode() in r.content}
    assert len(kept) == 10
    assert kept != {f"T{i:03d}".encode() for i in range(1, 11)}


def test_a_tile_of_exactly_the_cap_is_not_flagged_truncated(pg_app, monkeypatch):
    """P29.08 (j09-010) : rien d'omis => pas d'en-tête."""
    from app.features import tiles as tiles_module

    client, _, _ = pg_app
    monkeypatch.setattr(tiles_module, "MAX_TILE_FEATURES", 3)
    for titre in ("Alpha", "Bravo", "Charlie"):
        _insert(client, titre)
    r = client.get(TILE_PATH)
    assert r.status_code == 200
    assert b"Charlie" in r.content
    assert "X-Tile-Truncated" not in r.headers


def test_a_truncated_tile_carries_the_truncation_header(pg_app, monkeypatch):
    """SP-B10b : le shell (Tâche 14) a besoin de savoir qu'une tuile a été
    tronquée par MAX_TILE_FEATURES pour avertir l'utilisateur — sans décoder
    le protobuf MVT, un en-tête HTTP dédié."""
    from app.features import tiles as tiles_module

    client, _, _ = pg_app
    monkeypatch.setattr(tiles_module, "MAX_TILE_FEATURES", 2)
    for titre in ("Alpha", "Bravo", "Charlie"):
        _insert(client, titre)
    r = client.get(TILE_PATH)
    assert r.status_code == 200
    assert r.headers.get("X-Tile-Truncated") == "true"


def test_a_non_truncated_tile_has_no_truncation_header(pg_app, monkeypatch):
    from app.features import tiles as tiles_module

    client, _, _ = pg_app
    monkeypatch.setattr(tiles_module, "MAX_TILE_FEATURES", 50)
    for titre in ("Alpha", "Bravo", "Charlie"):
        _insert(client, titre)
    r = client.get(TILE_PATH)
    assert r.status_code == 200
    assert "X-Tile-Truncated" not in r.headers


def test_a_tile_request_sets_a_transaction_local_statement_timeout(pg_app):
    """La borne de durée est réellement en vigueur côté serveur pendant la
    requête, et ne survit pas à la transaction (sinon elle fuirait sur la
    connexion suivante à travers PgBouncer)."""
    from sqlalchemy import text as sa_text

    from app.features import tiles as tiles_module

    client, _, Session = pg_app
    _insert(client, "Bornée")
    seen: list[str] = []
    original = tiles_module.apply_tile_statement_timeout

    def spy(session):
        original(session)
        seen.append(session.execute(sa_text("SHOW statement_timeout")).scalar())

    tiles_module.apply_tile_statement_timeout = spy
    try:
        assert client.get(TILE_PATH).status_code == 200
    finally:
        tiles_module.apply_tile_statement_timeout = original
    assert seen == ["10s"]
    with Session() as s:
        assert s.execute(sa_text("SHOW statement_timeout")).scalar() != "10s"


def test_a_tile_request_disables_jit_transaction_locally(pg_app):
    """REV-283 : le JIT (compilation ~700 ms sur une agrégation z5 de 237k points)
    coûtait 4x l'exécution ; la tuile le coupe, sans fuite hors transaction."""
    from sqlalchemy import text as sa_text

    from app.features import tiles as tiles_module

    client, _, Session = pg_app
    _insert(client, "Jit")
    seen: list[str] = []
    original = tiles_module.apply_tile_statement_timeout

    def spy(session, *a):
        original(session, *a)
        seen.append(session.execute(sa_text("SHOW jit")).scalar())

    tiles_module.apply_tile_statement_timeout = spy
    try:
        assert client.get(TILE_PATH).status_code == 200
    finally:
        tiles_module.apply_tile_statement_timeout = original
    assert seen == ["off"]
    with Session() as s:
        assert s.execute(sa_text("SHOW jit")).scalar() != "off"


def test_tile_omits_sensitive_property_without_privilege(core_db, pg_engine):
    """GAP-22 Task 7 : la propriété marquée sensible ne doit jamais fuiter
    dans le contenu MVT décodé (ici : jamais apparaître comme clé de
    propriété dans le protobuf brut, même patron que
    `test_a_tile_carries_the_properties_but_never_tenant_id` ci-dessus) pour
    un utilisateur sans `data.view_sensitive`, et rester visible pour un
    utilisateur qui le porte.

    Passe par le vrai chemin utilisateur `PATCH /collections/{id}
    {"sensitiveFields": [...]}` (Task 9), pas une écriture directe du
    modèle — miroir de
    `test_features_integration.py::
    test_list_features_masks_sensitive_column_under_real_grant_revoke`
    (Task 6/8), adapté à la route de tuiles MVT."""
    from app.collections import repository as collections_repo
    from app.collections.ddl import apply_collection_ddl

    Base.metadata.create_all(pg_engine)
    # Nom de table sans "salary" comme sous-chaîne : le nom de la couche MVT
    # (issu du nom de table) apparaît lui aussi en clair dans le protobuf, une
    # collision aurait rendu `b"salary" not in content` vraie pour la mauvaise
    # raison (trouvé en exécutant : le premier nom de table choisi,
    # "demo_incidents_salary_tile", faisait échouer l'assertion positive
    # elle-même, indépendamment du masquage).
    table = "demo_incidents_sensitive_tile"
    with pg_engine.begin() as conn:
        conn.execute(text(f"DROP TABLE IF EXISTS {table}"))
        conn.execute(
            text(
                f"CREATE TABLE {table} (id serial PRIMARY KEY, "
                "titre text NOT NULL, salary integer, geom geometry(Point, 4326))"
            )
        )
    Session = make_session_factory(pg_engine)
    with Session() as s:
        tenant = get_or_create_default_tenant(s)
        admin = get_or_create_user(
            s,
            tenant_id=tenant.id,
            oidc_sub="admin-salary-tile-gap22",
            username="admin-salary-tile-gap22",
            email=None,
            first_name="",
            last_name="",
            bootstrap_admin=True,
        )
        # Rôle par défaut "creator" : ne porte pas data.view_sensitive
        # (BUILT_IN_ROLE_PRIVILEGES, app/roles/privileges.py) -> masked=True
        # pour cet utilisateur via get_masked_for_user.
        regular = get_or_create_user(
            s,
            tenant_id=tenant.id,
            oidc_sub="regular-salary-tile-gap22",
            username="regular-salary-tile-gap22",
            email=None,
            first_name="",
            last_name="",
        )
        s.commit()
        apply_collection_ddl(s, table)
        collections_repo.create_collection(
            s,
            tenant_id=tenant.id,
            owner_id=admin.id,
            table_name=table,
            title="Incidents salaire (tuile)",
            description="",
            is_public=True,
            pk_column="id",
            geometry_column="geom",
            geometry_type="Point",
            srid=4326,
        )
        s.execute(
            text(
                f"INSERT INTO {table} (tenant_id, titre, salary, geom) VALUES "
                "(:tid, 'Nid de poule', 5000, ST_SetSRID(ST_MakePoint(2.35, 48.85), 4326))"
            ),
            {"tid": tenant.id},
        )
        s.commit()

    app = create_app()

    def override_session():
        with request_scoped_session(Session) as session:
            yield session

    app.dependency_overrides[db.get_session] = override_session
    client = TestClient(app)
    tile_path = f"/v1/collections/{table}/tiles/0/0/0.mvt"
    try:
        app.dependency_overrides[get_current_user] = lambda: admin
        app.dependency_overrides[get_current_user_optional] = lambda: admin
        patch_r = client.patch(f"/v1/collections/{table}", json={"sensitiveFields": ["salary"]})
        assert patch_r.status_code == 200, patch_r.text

        app.dependency_overrides[get_current_user] = lambda: regular
        app.dependency_overrides[get_current_user_optional] = lambda: regular
        r_regular = client.get(tile_path)
        assert r_regular.status_code == 200, r_regular.text
        assert b"titre" in r_regular.content
        assert b"salary" not in r_regular.content

        app.dependency_overrides[get_current_user] = lambda: admin
        app.dependency_overrides[get_current_user_optional] = lambda: admin
        r_admin = client.get(tile_path)
        assert r_admin.status_code == 200, r_admin.text
        assert b"salary" in r_admin.content
    finally:
        with pg_engine.begin() as conn:
            conn.execute(text(f"DROP TABLE IF EXISTS {table}"))
            conn.execute(
                text("TRUNCATE collection_shares, collections, audit_log, users, tenants CASCADE")
            )


def test_a_list_property_appears_as_json_in_the_tile(core_db, pg_engine):
    """REV-191 §D : ST_AsMVT n'accepte que des propriétés scalaires ; une
    colonne list (text[] introspecté) doit sortir en JSON, pas en array brut
    que ST_AsMVT ne sait pas sérialiser. Table dédiée plutôt que `pg_app`
    (fixe sur `demo_incidents`, sans colonne array) — même patron que
    `test_tile_omits_sensitive_property_without_privilege` ci-dessus."""
    table = "demo_incidents_tags_tile"
    Base.metadata.create_all(pg_engine)
    with pg_engine.begin() as conn:
        conn.execute(text(f"DROP TABLE IF EXISTS {table}"))
        conn.execute(
            text(
                f"CREATE TABLE {table} (id serial PRIMARY KEY, titre text NOT NULL, "
                "tags text[], geom geometry(Point, 4326))"
            )
        )
    Session = make_session_factory(pg_engine)
    with Session() as s:
        tenant = get_or_create_default_tenant(s)
        admin = get_or_create_user(
            s,
            tenant_id=tenant.id,
            oidc_sub="admin-tags-tile",
            username="admin-tags-tile",
            email=None,
            first_name="",
            last_name="",
            bootstrap_admin=True,
        )
        s.commit()
    app = create_app()

    def override_session():
        with request_scoped_session(Session) as session:
            yield session

    app.dependency_overrides[db.get_session] = override_session
    app.dependency_overrides[get_current_user] = lambda: admin
    app.dependency_overrides[get_current_user_optional] = lambda: admin
    client = TestClient(app)
    try:
        create_r = client.post("/v1/collections", json={"tableName": table})
        assert create_r.status_code == 201, create_r.text
        item_r = client.post(
            f"/v1/collections/{table}/items",
            json={
                "type": "Feature",
                "properties": {"titre": "x", "tags": ["urgent", "voirie"]},
                "geometry": {"type": "Point", "coordinates": [2.35, 48.85]},
            },
        )
        assert item_r.status_code == 201, item_r.text
        r = client.get(f"/v1/collections/{table}/tiles/0/0/0.mvt")
        assert r.status_code == 200
        # to_jsonb(...)::text met un espace après la virgule (confirmé
        # empiriquement contre le Postgres réel du conteneur de test — ne pas
        # supposer un format compact).
        assert b'["urgent", "voirie"]' in r.content
    finally:
        with pg_engine.begin() as conn:
            conn.execute(text(f"DROP TABLE IF EXISTS {table}"))
            conn.execute(
                text("TRUNCATE collection_shares, collections, audit_log, users, tenants CASCADE")
            )


def test_serving_a_tile_writes_no_audit_row(pg_app):
    """Décision de spec §3.1 : une vue de carte produit des centaines de
    tuiles, les auditer noierait la table."""
    client, _, Session = pg_app
    _insert(client, "Auditee a l'ecriture seulement")
    with Session() as s:
        before = s.execute(text("SELECT count(*) FROM audit_log")).scalar()
    r = client.get(TILE_PATH)
    # Preuve qu'il s'agit bien d'une tuile servie avec succès, pas d'un 404/500
    # qui n'écrirait pas non plus dans audit_log pour une raison sans rapport :
    # sinon l'assertion finale prouverait "tenter quoi que ce soit sur cette
    # route n'écrit pas d'audit", pas "servir une tuile n'écrit pas d'audit".
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("application/vnd.mapbox-vector-tile")
    assert b"Auditee a l'ecriture seulement" in r.content
    with Session() as s:
        assert s.execute(text("SELECT count(*) FROM audit_log")).scalar() == before


def test_dense_tile_is_aggregated_below_threshold_and_truncated_above(pg_app, monkeypatch):
    """REV-283a : sous le zoom seuil, cellules + en-tête dédié, sans valeur de colonne."""
    from app.features import tiles as tiles_module

    client, _, _ = pg_app
    monkeypatch.setenv("CORE_TILE_AGG_MAX_ZOOM", "7")
    monkeypatch.setattr(tiles_module, "MAX_TILE_FEATURES", 3)
    for i in range(6):
        _insert(client, f"Secret{i}")
    low = client.get("/v1/collections/demo_incidents/tiles/0/0/0.mvt")
    assert low.status_code == 200
    assert low.headers.get("X-Tile-Aggregated") == "true"
    assert "X-Tile-Truncated" not in low.headers
    assert b"point_count" in low.content and b"Secret" not in low.content
    high = client.get("/v1/collections/demo_incidents/tiles/10/518/352.mvt")
    assert high.status_code == 200
    assert high.headers.get("X-Tile-Truncated") == "true"
    assert "X-Tile-Aggregated" not in high.headers


def _pb(buf: bytes):
    """Décodeur protobuf minimal : (champ, valeur) ; varint -> int, len -> bytes."""
    i = 0
    while i < len(buf):
        key, i = _varint(buf, i)
        field, wire = key >> 3, key & 7
        if wire == 0:
            v, i = _varint(buf, i)
        elif wire == 2:
            n, i = _varint(buf, i)
            v, i = buf[i : i + n], i + n
        else:  # pragma: no cover - fixe/32/64 bits absents des champs lus ici
            raise AssertionError(f"wire type {wire} inattendu")
        yield field, v


def _varint(buf: bytes, i: int):
    n = shift = 0
    while True:
        b = buf[i]
        i += 1
        n |= (b & 0x7F) << shift
        if not b & 0x80:
            return n, i
        shift += 7


def _zz(n: int) -> int:
    return (n >> 1) ^ -(n & 1)


def _decode_cells(mvt: bytes) -> list[tuple[int, int, int]]:
    """(point_count, x, y) de chaque cellule d'une tuile agrégée (1 couche, points)."""
    out = []
    for f, layer in _pb(mvt):
        assert f == 3
        keys, values, feats = [], [], []
        for lf, lv in _pb(layer):
            if lf == 3:
                keys.append(lv.decode())
            elif lf == 4:
                values.append(next(v for _, v in _pb(lv)))
            elif lf == 2:
                feats.append(lv)
        assert keys == ["point_count"]
        for feat in feats:
            tags, geom = [], b""
            for ff, fv in _pb(feat):
                if ff == 2:
                    tags = [v for _, v in _pb_packed(fv)]
                elif ff == 4:
                    geom = fv
            cmd, i = _varint(geom, 0)
            assert cmd == 9  # MoveTo x1
            x, i = _varint(geom, i)
            y, i = _varint(geom, i)
            out.append((values[tags[1]], _zz(x), _zz(y)))
    return sorted(out)


def _pb_packed(buf: bytes):
    i = 0
    while i < len(buf):
        v, i = _varint(buf, i)
        yield 0, v


def _dense(monkeypatch, cap: int = 2):
    from app.features import tiles as tiles_module

    monkeypatch.setenv("CORE_TILE_AGG_MAX_ZOOM", "7")
    monkeypatch.setattr(tiles_module, "MAX_TILE_FEATURES", cap)


def test_aggregated_tile_carries_exact_counts_at_cell_centres(pg_app, monkeypatch):
    """Valeurs, pas seulement présence : 3 points dans une cellule, 2 dans une autre ;
    la cellule émise est son CENTRE (z0 : cellules de 256 unités, centre = 256k+128)."""
    client, _, _ = pg_app
    _dense(monkeypatch)
    for _ in range(3):
        _insert(client, "a", 2.35, 48.85)
    for _ in range(2):
        _insert(client, "b", -100.0, 40.0)
    r = client.get(TILE_PATH)
    assert r.headers.get("X-Tile-Aggregated") == "true"
    cells = _decode_cells(r.content)
    assert [c[0] for c in cells] == [2, 3]
    assert all(x % 256 == 128 and y % 256 == 128 for _, x, y in cells)


def test_aggregation_counts_neither_other_tenant_rows(pg_app, monkeypatch):
    client, _, Session = pg_app
    _dense(monkeypatch)
    for _ in range(3):
        _insert(client, "a")
    with Session() as s:
        s.execute(
            text(
                "INSERT INTO demo_incidents (titre, geom, tenant_id) "
                "SELECT 'v', ST_SetSRID(ST_MakePoint(2.35, 48.85), 4326), 'autre' "
                "FROM generate_series(1, 4)"
            )
        )
        s.commit()
    cells = _decode_cells(client.get(TILE_PATH).content)
    assert [c[0] for c in cells] == [3]


def test_aggregation_of_a_polygon_collection(pg_app, pg_engine, monkeypatch):
    client, _, _ = pg_app
    from sqlalchemy.orm import Session

    from app.collections.ddl import alter_geometry_column

    # chemin unique de changement de type de la colonne géométrie (policies géo)
    with Session(pg_engine) as s, s.begin():
        alter_geometry_column(s, "demo_incidents", geometry_type="Polygon", srid=4326)
    _dense(monkeypatch)
    for _ in range(3):
        r = client.post(
            "/v1/collections/demo_incidents/items",
            json={
                "type": "Feature",
                "properties": {"titre": "p"},
                "geometry": {
                    "type": "Polygon",
                    "coordinates": [[[2, 48], [3, 48], [3, 49], [2, 49], [2, 48]]],
                },
            },
        )
        assert r.status_code == 201, r.text
    r = client.get(TILE_PATH)
    assert r.headers.get("X-Tile-Aggregated") == "true"
    assert [c[0] for c in _decode_cells(r.content)] == [3]


def test_bin_tile_is_binned_even_below_the_cap_and_never_carries_raw_features(pg_app, monkeypatch):
    """ARC-22 : `?bin=` ne contourne pas le plafond — la tuile brute reste plafonnée
    (X-Tile-Truncated), la tuile binnée ne porte que des cellules (jamais de valeur)."""
    from app.features import tiles as tiles_module

    client, _, _ = pg_app
    monkeypatch.setattr(tiles_module, "MAX_TILE_FEATURES", 2)
    monkeypatch.setenv("CORE_TILE_AGG_MAX_ZOOM", "0")
    for i in range(5):
        _insert(client, f"Secret{i}")
    raw = client.get("/v1/collections/demo_incidents/tiles/10/518/352.mvt")
    assert raw.headers.get("X-Tile-Truncated") == "true"
    for shape in ("square", "hex"):
        r = client.get(f"/v1/collections/demo_incidents/tiles/10/518/352.mvt?bin={shape}")
        assert r.status_code == 200
        assert r.headers.get("X-Tile-Aggregated") == "true"
        assert "X-Tile-Truncated" not in r.headers
        assert b"point_count" in r.content and b"Secret" not in r.content


def test_bin_stat_requires_a_numeric_field(pg_app):
    client, _, _ = pg_app
    base = "/v1/collections/demo_incidents/tiles/0/0/0.mvt?bin=hex"
    assert client.get(base + "&stat=sum").status_code == 400
    assert client.get(base + "&stat=sum&field=titre").status_code == 400  # non numérique
    assert client.get(base + "&stat=sum&field=nope").status_code == 400
    assert client.get(base + "&stat=median").status_code == 422
    assert client.get(base + "&bins=1").status_code == 422


def _feature_count(mvt: bytes) -> int:
    return sum(1 for _, layer in _pb(mvt) for lf, _ in _pb(layer) if lf == 2)


@pytest.mark.parametrize("n", [50_000, 500_000])
def test_real_cap_measured_at_50k_and_500k(pg_app, monkeypatch, n):
    """O06 / REV-412 : plafond RÉEL (5000) et agrégation par défaut (z <= 7), mesurés à 50k
    et 500k points répartis sur la tuile z5/16/11. À z5 la somme des `point_count` vaut
    exactement le nombre d'entités de la tuile (aucune cellule comptée deux fois, ratio 10
    entre les deux jeux) ; à z8 la tuile la plus dense est plafonnée à 5000 entités à 500k
    seulement. Comptes, jamais de durée (piège n°7)."""
    from app.features import tiles as tiles_module

    assert tiles_module.MAX_TILE_FEATURES == 5000
    client, _, Session = pg_app
    monkeypatch.setenv("CORE_TILE_AGG_MAX_ZOOM", "7")
    with Session() as s:
        s.execute(
            text(
                "INSERT INTO demo_incidents (titre, geom) SELECT 'p', ST_SetSRID(ST_MakePoint("
                "1.0 + 9.0 * ((g * 7919) % 100003) / 100003.0, "
                "42.0 + 6.0 * ((g * 104729) % 99991) / 99991.0), 4326) "
                "FROM generate_series(1::bigint, :n) g"
            ),
            {"n": n},
        )
        s.commit()
    low = client.get("/v1/collections/demo_incidents/tiles/5/16/11.mvt")
    assert low.status_code == 200, low.text
    assert low.headers.get("X-Tile-Aggregated") == "true"
    assert sum(c[0] for c in _decode_cells(low.content)) == n
    # z8, tuile (129, 94) : lon 1,41..2,81, lat 47,04..47,99, ~2,5 % du jeu.
    with Session() as s:
        inside = s.execute(
            text(
                "SELECT count(*) FROM demo_incidents WHERE geom && "
                "ST_Transform(ST_TileEnvelope(8, 129, 94), 4326)"
            )
        ).scalar()
    high = client.get("/v1/collections/demo_incidents/tiles/8/129/94.mvt")
    assert high.status_code == 200 and "X-Tile-Aggregated" not in high.headers
    if n == 50_000:
        assert inside < 5000
        assert "X-Tile-Truncated" not in high.headers
        assert _feature_count(high.content) == inside
    else:
        assert inside > 5000
        assert high.headers.get("X-Tile-Truncated") == "true"
        assert _feature_count(high.content) == 5000
