# SPDX-License-Identifier: Apache-2.0
import pytest
from fastapi.testclient import TestClient

from app import db
from app.attachments import repository as attachments_repo
from app.auth.dependency import get_current_user, get_current_user_optional
from app.collections import repository as repo
from app.collections import routes as collections_routes
from app.collections.introspection import ColumnInfo, TableInfo, TableNotFound, UnsupportedTable
from app.configs import repository as configs_repo
from app.configs.schemas import BuilderConfig
from app.db import init_db, make_engine, make_session_factory, request_scoped_session
from app.main import create_app
from app.tenants.models import Tenant
from app.tenants.repository import get_or_create_default_tenant
from app.users.repository import get_or_create_user


def _no_count():
    return lambda session, table_name: None


def _no_extent():
    return lambda session, info, tenant_id: None


INCIDENTS = TableInfo(
    table_name="incidents",
    pk_column="id",
    geometry_column="geom",
    geometry_type="Point",
    srid=4326,
    columns=[ColumnInfo(name="titre", type="string", required=True)],
)


def fake_introspector(session, table_name):
    if table_name != "incidents":
        raise TableNotFound(table_name)
    return INCIDENTS


class _FakeS3Client:
    """Stub minimal pour collections_routes.get_s3_client (SP-42/
    F-securite-tenant-rls-03) : unregister_collection dépend désormais de
    get_s3_client pour purger les pièces jointes avant suppression, donc TOUT
    test de ce fichier qui appelle DELETE /collections/{id} a besoin de cet
    override — sinon RuntimeError("S3 client dependency not configured")."""

    def __init__(self, lake: dict[str, bytes] | None = None):
        self.deleted: list[str] = []
        self.lake = lake if lake is not None else {}  # bucket CDC (REV-322)

    def delete_object(self, *, Bucket, Key):
        self.deleted.append(Key)

    def list_objects_v2(self, *, Bucket, Prefix="", ContinuationToken=None):
        keys = sorted(k for k in self.lake if k.startswith(Prefix))
        return {"Contents": [{"Key": k} for k in keys], "IsTruncated": False}

    def delete_objects(self, *, Bucket, Delete):
        for o in Delete["Objects"]:
            self.lake.pop(o["Key"], None)


@pytest.fixture()
def env(core_db):
    engine = make_engine(core_db)
    init_db(engine)
    Session = make_session_factory(engine)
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
        regular = get_or_create_user(
            s,
            tenant_id=tenant.id,
            oidc_sub="r",
            username="regular",
            email=None,
            first_name="",
            last_name="",
        )
        s.commit()
    app = create_app()

    def override_session():
        with request_scoped_session(Session) as session:
            yield session

    app.dependency_overrides[db.get_session] = override_session
    # PostGIS : la table de l'introspecteur factice n'existe pas (SQLite : None).
    app.dependency_overrides[collections_routes.get_feature_counter] = _no_count
    app.dependency_overrides[collections_routes.get_extent_provider] = _no_extent
    app.dependency_overrides[collections_routes.get_introspector] = lambda: fake_introspector
    ddl_calls: list[str] = []
    app.dependency_overrides[collections_routes.get_ddl_applier] = lambda: (
        lambda session, table, tenant_id=None: ddl_calls.append(table)
    )
    app.dependency_overrides[collections_routes.get_s3_client] = lambda: _FakeS3Client()
    client = TestClient(app)
    return app, client, Session, admin, regular, ddl_calls


def _as(app, user):
    app.dependency_overrides[get_current_user] = lambda: user
    app.dependency_overrides[get_current_user_optional] = lambda: user


def _second_tenant_admin(Session, *, tenant_id="tenant-b-011"):
    # REV-011 : Collection.id est une PK globale (id == table_name), distincte
    # de la contrainte unique (tenant_id, table_name) — un second tenant est
    # nécessaire pour observer un conflit d'id qu'une vérification tenant-
    # scopée seule ne peut pas voir.
    with Session() as s:
        tenant_b = Tenant(id=tenant_id, slug=tenant_id, name="Tenant B")
        s.add(tenant_b)
        s.flush()
        admin_b = get_or_create_user(
            s,
            tenant_id=tenant_b.id,
            oidc_sub="b",
            username="admin-b",
            email=None,
            first_name="",
            last_name="",
            bootstrap_admin=True,
        )
        s.commit()
    return admin_b


def test_register_requires_admin(env):
    app, client, _, admin, regular, _ddl = env
    _as(app, regular)
    assert client.post("/v1/collections", json={"tableName": "incidents"}).status_code == 403


def test_register_and_get(env):
    app, client, _, admin, _regular, ddl_calls = env
    _as(app, admin)
    r = client.post("/v1/collections", json={"tableName": "incidents", "title": "Incidents"})
    assert r.status_code == 201
    body = r.json()
    assert body["id"] == "incidents" and body["geometryType"] == "Point"
    assert body["featureCount"] is None  # compteur neutralisé (table factice)
    assert ddl_calls == ["incidents"]  # la RLS est appliquée à l'enregistrement
    assert client.get("/v1/collections/incidents").status_code == 200


def test_list_collections_is_paginated(env):
    app, client, _Session, admin, _regular, _ddl = env
    _as(app, admin)

    def introspector_for_many(session, table_name):
        return TableInfo(
            table_name=table_name,
            pk_column="id",
            geometry_column="geom",
            geometry_type="Point",
            srid=4326,
            columns=[],
        )

    # PostGIS : la table de l'introspecteur factice n'existe pas (SQLite : None).
    app.dependency_overrides[collections_routes.get_feature_counter] = _no_count
    app.dependency_overrides[collections_routes.get_extent_provider] = _no_extent
    app.dependency_overrides[collections_routes.get_introspector] = lambda: introspector_for_many

    for i in range(150):
        resp = client.post("/v1/collections", json={"tableName": f"t{i}"})
        assert resp.status_code == 201

    body = client.get("/v1/collections").json()
    assert len(body["collections"]) == 100  # DEFAULT_LIMIT, pas 150
    assert body["numberMatched"] == 150
    assert body["numberReturned"] == 100

    body2 = client.get("/v1/collections?limit=100&offset=100").json()
    assert len(body2["collections"]) == 50


def test_register_unknown_table_400_and_duplicate_409(env):
    app, client, _, admin, _regular, _ddl = env
    _as(app, admin)
    r = client.post("/v1/collections", json={"tableName": "nope"})
    assert r.status_code == 400
    assert r.json()["detail"] == "table not found in schema public"
    client.post("/v1/collections", json={"tableName": "incidents"})
    assert client.post("/v1/collections", json={"tableName": "incidents"}).status_code == 409


def test_register_cross_tenant_id_conflict_returns_409_not_500(env):
    # REV-011 : Collection.id est une PK globale (id == table_name), distincte
    # de la contrainte unique (tenant_id, table_name). register_collection ne
    # vérifiait le conflit d'id QUE filtré par tenant (repo.get_collection) :
    # le tenant A enregistre "incidents" (id="incidents") ; le tenant B, qui a
    # sa PROPRE table nommée aussi "incidents", ne voit rien via cette
    # vérification tenant-scopée (aucune collection "incidents" pour LUI) et
    # atteint l'INSERT, qui percute la PK globale déjà prise par le tenant A —
    # IntegrityError non rattrapée, 500 au lieu d'un 409 explicite.
    app, client, Session, admin, _regular, _ddl = env
    admin_b = _second_tenant_admin(Session)

    _as(app, admin)
    assert client.post("/v1/collections", json={"tableName": "incidents"}).status_code == 201

    _as(app, admin_b)
    r = client.post("/v1/collections", json={"tableName": "incidents"})
    assert r.status_code == 409
    # Message distinct du 409 tenant-scopé ("table already registered") : ce
    # conflit-ci est cross-tenant, jamais vu par get_collection(tenant_id=...).
    assert r.json()["detail"] != "table already registered"


def test_table_name_bounded_to_50_chars(env):
    # 50 = 63 (limite Postgres) − len("ix_" + "_tenant_id") : garantit que le
    # nom d'index tenant_id généré par le DDL n'est jamais tronqué (deux tables
    # au long préfixe commun donneraient sinon le MÊME nom d'index, et le
    # second CREATE INDEX IF NOT EXISTS serait silencieusement sauté).
    app, client, _, admin, _regular, _ddl = env
    _as(app, admin)
    r = client.post("/v1/collections", json={"tableName": "t" * 51})
    assert r.status_code == 422  # rejeté par la validation pydantic
    # 50 caractères : passe la couche schéma — le 400 "table not found" du
    # fake introspector prouve qu'on a atteint la logique métier.
    r = client.post("/v1/collections", json={"tableName": "t" * 50})
    assert r.status_code == 400
    assert r.json()["detail"] == "table not found in schema public"


def test_register_core_table_refused(env):
    app, client, _, admin, _regular, _ddl = env
    _as(app, admin)
    # Le detail exact distingue le refus denylist du fallback TableNotFound
    # ("table not found in schema public") du fake introspector.
    for table in ("items", "configs", "alembic_version"):
        r = client.post("/v1/collections", json={"tableName": table})
        assert r.status_code == 400
        assert r.json()["detail"] == "core table cannot be registered"


def test_denylist_short_circuits_before_introspection(env):
    # Non-régression du timing d'import : la denylist doit couvrir items/configs
    # même si collections.routes est importé avant leurs modèles (main.py les
    # importe alphabétiquement APRÈS app.collections), et refuser AVANT tout
    # appel à l'introspecteur.
    app, client, _, admin, _regular, _ddl = env
    _as(app, admin)
    calls: list[str] = []

    def spying_introspector(session, table_name):
        calls.append(table_name)
        raise TableNotFound(table_name)

    # PostGIS : la table de l'introspecteur factice n'existe pas (SQLite : None).
    app.dependency_overrides[collections_routes.get_feature_counter] = _no_count
    app.dependency_overrides[collections_routes.get_extent_provider] = _no_extent
    app.dependency_overrides[collections_routes.get_introspector] = lambda: spying_introspector
    r = client.post("/v1/collections", json={"tableName": "items"})
    assert r.status_code == 400
    assert r.json()["detail"] == "core table cannot be registered"
    assert calls == []  # l'introspecteur n'a jamais été appelé


def test_register_postgis_system_table_refused(env):
    # spatial_ref_sys est une table PostGIS ordinaire (PK simple) qui passerait
    # toutes les autres gardes : la denylist doit la couvrir explicitement,
    # sinon l'enregistrer ALTERerait une table système PostGIS (tenant_id,
    # RLS, grants).
    app, client, _, admin, _regular, _ddl = env
    _as(app, admin)
    r = client.post("/v1/collections", json={"tableName": "spatial_ref_sys"})
    assert r.status_code == 400
    assert r.json()["detail"] == "core table cannot be registered"


def test_denylist_postgis_system_tables_short_circuits_before_introspection(env):
    app, client, _, admin, _regular, _ddl = env
    _as(app, admin)
    calls: list[str] = []

    def spying_introspector(session, table_name):
        calls.append(table_name)
        raise TableNotFound(table_name)

    # PostGIS : la table de l'introspecteur factice n'existe pas (SQLite : None).
    app.dependency_overrides[collections_routes.get_feature_counter] = _no_count
    app.dependency_overrides[collections_routes.get_extent_provider] = _no_extent
    app.dependency_overrides[collections_routes.get_introspector] = lambda: spying_introspector
    for table in ("spatial_ref_sys", "geometry_columns", "geography_columns"):
        r = client.post("/v1/collections", json={"tableName": table})
        assert r.status_code == 400
        assert r.json()["detail"] == "core table cannot be registered"
    assert calls == []  # l'introspecteur n'a jamais été appelé


def test_private_collection_hidden_from_stranger_and_anonymous(env):
    app, client, _, admin, regular, _ddl = env
    _as(app, admin)
    client.post("/v1/collections", json={"tableName": "incidents"})
    _as(app, regular)
    assert client.get("/v1/collections/incidents").status_code == 404
    assert client.get("/v1/collections").json()["collections"] == []
    app.dependency_overrides.pop(get_current_user)
    app.dependency_overrides.pop(get_current_user_optional)  # anonyme
    assert client.get("/v1/collections").json()["collections"] == []
    assert client.get("/v1/collections/incidents").status_code == 404


def test_public_collection_visible_to_anonymous(env):
    app, client, _, admin, _regular, _ddl = env
    _as(app, admin)
    client.post("/v1/collections", json={"tableName": "incidents", "isPublic": True})
    app.dependency_overrides.pop(get_current_user)
    app.dependency_overrides.pop(get_current_user_optional)
    body = client.get("/v1/collections").json()
    assert [c["id"] for c in body["collections"]] == ["incidents"]


def test_custom_role_with_collections_manage_sees_and_can_delete_a_private_collection(env):
    from app.roles.privileges import Privilege
    from app.roles.repository import create_role
    from app.users.repository import set_user_role

    app, client, Session, admin, regular, _ddl = env
    _as(app, admin)
    client.post("/v1/collections", json={"tableName": "incidents"})  # privée, admin owner

    with Session() as s:
        tenant = get_or_create_default_tenant(s)
        custom = create_role(
            s,
            tenant_id=tenant.id,
            name="Gestionnaire de collections",
            privileges=[Privilege.ADMIN_COLLECTIONS_MANAGE.value],
        )
        set_user_role(
            s,
            tenant_id=tenant.id,
            user_id=regular.id,
            role_id=custom.id,
            role_slug=custom.slug,
        )
        s.commit()
        regular_id = regular.id

    with Session() as s:
        from app.users.models import User

        custom_user = s.get(User, regular_id)
        assert custom_user is not None and custom_user.is_admin is False
        _as(app, custom_user)

        listed = client.get("/v1/collections").json()["collections"]
        assert [c["id"] for c in listed] == ["incidents"]
        assert listed[0]["permissions"]["delete"] is True

        # La route DELETE laisse effectivement passer — le verdict n'est pas
        # un mensonge d'affichage (piège n°5/n°4 : chemin de lecture ET
        # d'écriture doivent être d'accord).
        assert client.delete("/v1/collections/incidents").status_code == 204


def test_custom_role_with_collections_manage_reaches_schema_of_a_private_collection(env):
    from app.roles.privileges import Privilege
    from app.roles.repository import create_role
    from app.users.repository import set_user_role

    app, client, Session, admin, regular, _ddl = env
    _as(app, admin)
    client.post("/v1/collections", json={"tableName": "incidents"})  # privée, admin owner

    with Session() as s:
        tenant = get_or_create_default_tenant(s)
        custom = create_role(
            s,
            tenant_id=tenant.id,
            name="Gestionnaire de collections",
            privileges=[Privilege.ADMIN_COLLECTIONS_MANAGE.value],
        )
        set_user_role(
            s,
            tenant_id=tenant.id,
            user_id=regular.id,
            role_id=custom.id,
            role_slug=custom.slug,
        )
        s.commit()
        regular_id = regular.id

    with Session() as s:
        from app.users.models import User

        custom_user = s.get(User, regular_id)
        assert custom_user is not None and custom_user.is_admin is False
        _as(app, custom_user)

        # 200, pas 404 : can_manage_collections lève le voile de visibilité
        # exactement comme sur GET/PATCH/DELETE /collections/{id}.
        resp = client.get("/v1/collections/incidents/schema")
        assert resp.status_code == 200
        assert resp.json()["pk"] == "id"


def test_custom_role_with_collections_manage_gets_honest_403_not_404_on_sharing(env):
    # can_manage_collections lève le voile de visibilité (get_readable_collection),
    # mais _require_share() (can(action="share", ...)) reste inchangé : un
    # porteur non-propriétaire du privilège reçoit un 403 honnête, pas un 404
    # confus — même patron que le garde d'écriture de patch_collection.
    from app.roles.privileges import Privilege
    from app.roles.repository import create_role
    from app.users.repository import set_user_role

    app, client, Session, admin, regular, _ddl = env
    _as(app, admin)
    client.post("/v1/collections", json={"tableName": "incidents"})  # privée, admin owner

    with Session() as s:
        tenant = get_or_create_default_tenant(s)
        custom = create_role(
            s,
            tenant_id=tenant.id,
            name="Gestionnaire de collections",
            privileges=[Privilege.ADMIN_COLLECTIONS_MANAGE.value],
        )
        set_user_role(
            s,
            tenant_id=tenant.id,
            user_id=regular.id,
            role_id=custom.id,
            role_slug=custom.slug,
        )
        s.commit()
        regular_id = regular.id

    with Session() as s:
        from app.users.models import User

        custom_user = s.get(User, regular_id)
        assert custom_user is not None and custom_user.is_admin is False
        _as(app, custom_user)

        assert client.get("/v1/collections/incidents/sharing").status_code == 403
        assert (
            client.put(
                "/v1/collections/incidents/sharing", json={"public": False, "groups": []}
            ).status_code
            == 403
        )


def test_private_collection_schema_and_sharing_404_without_privilege(env):
    # Contrepartie négative des deux tests ci-dessus (Gestionnaire de
    # collections → 200/403) : un utilisateur SANS ce privilège doit rester
    # 404 sur les trois mêmes routes, comme il l'est déjà sur la ressource de
    # base /collections/{id} (test_private_collection_hidden_from_stranger_
    # and_anonymous) — jamais vérifié explicitement pour /schema et /sharing.
    app, client, _, admin, regular, _ddl = env
    _as(app, admin)
    client.post("/v1/collections", json={"tableName": "incidents"})  # privée, admin owner

    _as(app, regular)
    assert client.get("/v1/collections/incidents/schema").status_code == 404
    assert client.get("/v1/collections/incidents/sharing").status_code == 404
    assert (
        client.put(
            "/v1/collections/incidents/sharing", json={"public": False, "groups": []}
        ).status_code
        == 404
    )


def test_schema_endpoint_uses_introspector(env):
    app, client, _, admin, _regular, _ddl = env
    _as(app, admin)
    client.post("/v1/collections", json={"tableName": "incidents"})
    schema = client.get("/v1/collections/incidents/schema").json()
    assert schema["pk"] == "id"
    assert schema["fields"] == [{"name": "titre", "type": "string", "required": True}]


def test_schema_endpoint_404_when_backing_table_gone(env):
    # Une collection enregistrée dont la table a été droppée depuis (hors du
    # cœur, ex. migration manuelle) ne doit pas faire 500 : /schema retourne
    # 404, pas une exception d'introspection non mappée.
    app, client, _, admin, _regular, _ddl = env
    _as(app, admin)
    client.post("/v1/collections", json={"tableName": "incidents"})

    def gone_introspector(session, table_name):
        raise TableNotFound(table_name)

    # PostGIS : la table de l'introspecteur factice n'existe pas (SQLite : None).
    app.dependency_overrides[collections_routes.get_feature_counter] = _no_count
    app.dependency_overrides[collections_routes.get_extent_provider] = _no_extent
    app.dependency_overrides[collections_routes.get_introspector] = lambda: gone_introspector
    r = client.get("/v1/collections/incidents/schema")
    assert r.status_code == 404
    assert r.json()["detail"] == "backing table not found"


def test_schema_endpoint_409_when_backing_table_unsupported(env):
    # Idem si la table backing existe encore mais a été altérée en une forme
    # que l'introspecteur ne sait plus lire (ex. colonne géométrie retirée).
    app, client, _, admin, _regular, _ddl = env
    _as(app, admin)
    client.post("/v1/collections", json={"tableName": "incidents"})

    from app.collections.introspection import UnsupportedTable

    def unsupported_introspector(session, table_name):
        raise UnsupportedTable("no geometry column")

    # PostGIS : la table de l'introspecteur factice n'existe pas (SQLite : None).
    app.dependency_overrides[collections_routes.get_feature_counter] = _no_count
    app.dependency_overrides[collections_routes.get_extent_provider] = _no_extent
    app.dependency_overrides[collections_routes.get_introspector] = lambda: unsupported_introspector
    r = client.get("/v1/collections/incidents/schema")
    assert r.status_code == 409
    assert r.json()["detail"] == "no geometry column"


def test_patch_and_delete(env):
    app, client, Session, admin, regular, _ddl = env
    _as(app, admin)
    client.post("/v1/collections", json={"tableName": "incidents"})
    r = client.patch("/v1/collections/incidents", json={"title": "Renommé", "isPublic": True})
    assert r.status_code == 200 and r.json()["title"] == "Renommé"
    _as(app, regular)
    assert client.delete("/v1/collections/incidents").status_code == 403
    _as(app, admin)
    assert client.delete("/v1/collections/incidents").status_code == 204
    assert client.get("/v1/collections/incidents").status_code == 404


def test_delete_collection_with_existing_attachment_returns_204_and_purges_it(env):
    # SP-42/F-securite-tenant-rls-03 : avant correctif, la FK
    # attachments.collection_id (sans ondelete) faisait échouer ce DELETE en
    # 500 dès qu'une pièce jointe existait — la collection restait
    # indésenregistrable, et l'objet S3 n'était de toute façon jamais purgé.
    app, client, Session, admin, _regular, _ddl = env
    _as(app, admin)
    client.post("/v1/collections", json={"tableName": "incidents"})
    s3_key = f"{admin.tenant_id}/incidents/f1/a.jpg"
    with Session() as s:
        attachments_repo.create_attachment(
            s,
            tenant_id=admin.tenant_id,
            collection_id="incidents",
            fid="f1",
            field_key="photos",
            filename="a.jpg",
            content_type="image/jpeg",
            byte_size=10,
            s3_key=s3_key,
            created_by=admin.id,
        )
        s.commit()

    s3 = _FakeS3Client()
    app.dependency_overrides[collections_routes.get_s3_client] = lambda: s3

    response = client.delete("/v1/collections/incidents")
    assert response.status_code == 204
    assert s3.deleted == [s3_key]

    with Session() as s:
        remaining = attachments_repo.list_attachments(
            s, tenant_id=admin.tenant_id, collection_id="incidents", fid="f1"
        )
        assert remaining == []


def test_delete_collection_refuses_when_a_dataset_still_references_it(env):
    # SP-42/F-coeur-contenu-04 : sans cette garde, supprimer une collection
    # encore référencée par un Dataset (dataset.collectionId) orphelinait ce
    # Dataset silencieusement (204, aucun signal).
    app, client, Session, admin, _regular, _ddl = env
    _as(app, admin)
    client.post("/v1/collections", json={"tableName": "incidents"})
    with Session() as s:
        dataset_item = repo.get_collection(s, tenant_id=admin.tenant_id, collection_id="incidents")
        assert dataset_item is not None  # sanity : la collection existe bien
        from app.items import repository as items_repo

        item = items_repo.create_item(
            s,
            tenant_id=admin.tenant_id,
            owner_id=admin.id,
            resource_type="dataset",
            title="Dataset sur incidents",
        )
        dataset_config = BuilderConfig.model_validate(
            {"kind": "dataset", "dataset": {"source": "collection", "collectionId": "incidents"}}
        )
        configs_repo.create_config(s, dataset_config, item_id=item.id, tenant_id=admin.tenant_id)
        s.commit()

    response = client.delete("/v1/collections/incidents")
    assert response.status_code == 409
    assert response.json()["detail"] == (
        "Suppression impossible : encore utilisé par un jeu de données. "
        "Supprimez d'abord ces éléments."
    )
    # la collection n'a pas été supprimée (refus, pas suppression partielle) :
    assert client.get("/v1/collections/incidents").status_code == 200


def test_patch_by_non_owner_without_editor_role_returns_403(env):
    # patch_collection's own "write access required" 403 branch
    # (app/collections/routes.py) had no test at all before this review —
    # test_patch_and_delete only exercises the DELETE guard
    # (require_privilege(admin.collections.manage), a different check). A
    # user who can read the (public) collection but
    # has no editor share and isn't admin must be refused the PATCH.
    app, client, _, admin, regular, _ddl = env
    _as(app, admin)
    client.post("/v1/collections", json={"tableName": "incidents", "isPublic": True})
    _as(app, regular)
    r = client.patch("/v1/collections/incidents", json={"title": "Hijacked"})
    assert r.status_code == 403
    assert r.json()["detail"] == "write access required"


def test_mutations_are_audited(env):
    app, client, Session, admin, _regular, _ddl = env
    _as(app, admin)
    client.post("/v1/collections", json={"tableName": "incidents"})
    client.patch("/v1/collections/incidents", json={"title": "X"})
    client.delete("/v1/collections/incidents")
    from sqlalchemy import select

    from app.audit.models import AuditLog

    with Session() as s:
        actions = list(s.scalars(select(AuditLog.action)))
    for expected in ("collection.create", "collection.update", "collection.delete"):
        assert expected in actions


def test_canWrite_reflects_the_requesting_users_write_access(env):
    app, client, _, admin, regular, _ddl = env
    _as(app, admin)
    client.post(
        "/v1/collections", json={"tableName": "incidents", "title": "Incidents", "isPublic": True}
    )

    # admin (propriétaire de la collection qu'il vient de créer) : write=True
    assert client.get("/v1/collections/incidents").json()["permissions"]["write"] is True
    assert client.get("/v1/collections").json()["collections"][0]["permissions"]["write"] is True

    # regular : lisible car isPublic=True (comme un viewer), mais aucun rôle
    # editor sur le groupe de partage de la collection → write=False
    _as(app, regular)
    assert client.get("/v1/collections/incidents").json()["permissions"]["write"] is False
    assert client.get("/v1/collections").json()["collections"][0]["permissions"]["write"] is False


def test_patch_collection_enqueues_embedding_only_when_title_or_description_change(
    env, monkeypatch
):
    # Évite un recalcul inutile d'embedding sur un simple toggle isPublic/
    # editable (brief SP-7 Task 7, patch_collection) : l'enqueue ne doit se
    # déclencher que si le titre ou la description ont effectivement changé.
    app, client, _, admin, _regular, _ddl = env
    _as(app, admin)
    client.post("/v1/collections", json={"tableName": "incidents", "title": "Incidents"})

    deferred = []
    monkeypatch.setattr(
        repo,
        "enqueue_embedding",
        lambda _session, collection_id, tenant_id: deferred.append((collection_id, tenant_id)),
    )

    # Ni titre ni description : pas d'enqueue.
    r = client.patch("/v1/collections/incidents", json={"isPublic": True})
    assert r.status_code == 200
    assert deferred == []

    # Titre inchangé (même valeur) : pas d'enqueue.
    r = client.patch("/v1/collections/incidents", json={"title": "Incidents"})
    assert r.status_code == 200
    assert deferred == []

    # Titre réellement modifié : enqueue.
    r = client.patch("/v1/collections/incidents", json={"title": "Incidents voirie"})
    assert r.status_code == 200
    assert deferred == [("incidents", admin.tenant_id)]


def test_list_collections_accepts_q_param_without_error(env):
    app, client, Session, admin, regular, _ddl = env
    _as(app, regular)
    with Session() as s:
        repo.create_collection(
            s,
            tenant_id=admin.tenant_id,
            owner_id=admin.id,
            table_name="c1",
            title="Communes",
            description="",
            is_public=True,
            pk_column="id",
            geometry_column=None,
            geometry_type=None,
            srid=None,
        )
        s.commit()
    resp = client.get("/v1/collections?q=commun")
    assert resp.status_code == 200
    # PostGIS : recherche hybride (trigram + vecteur, RRF) ; "commun" trouve "Communes".
    assert [c["title"] for c in resp.json()["collections"]] == ["Communes"]

    # Preuve que `q` est bien câblé jusqu'à list_visible_collections (et pas
    # seulement accepté puis ignoré par FastAPI comme paramètre inconnu) :
    # une requête qui ne matche ni le titre ni la description doit filtrer
    # la collection, pas la laisser passer.
    resp = client.get("/v1/collections?q=xyzzy-no-match")
    assert resp.status_code == 200
    assert resp.json()["collections"] == []


def test_candidates_requires_admin(env):
    app, client, _, admin, regular, _ddl = env
    _as(app, regular)
    assert client.get("/v1/collections/candidates").status_code == 403


def test_candidates_lists_registrable_and_unsupported_excludes_core_and_registered(env):
    app, client, _, admin, _regular, _ddl = env
    _as(app, admin)
    client.post("/v1/collections", json={"tableName": "incidents"})  # already registered

    def fake_lister(session):
        return ["incidents", "widgets", "items"]  # "items" is a core table

    def fake_introspector_2(session, table_name):
        if table_name == "incidents":
            return INCIDENTS
        if table_name == "widgets":
            raise UnsupportedTable("table has no primary key")
        raise TableNotFound(table_name)

    app.dependency_overrides[collections_routes.get_table_lister] = lambda: fake_lister
    # PostGIS : la table de l'introspecteur factice n'existe pas (SQLite : None).
    app.dependency_overrides[collections_routes.get_feature_counter] = _no_count
    app.dependency_overrides[collections_routes.get_extent_provider] = _no_extent
    app.dependency_overrides[collections_routes.get_introspector] = lambda: fake_introspector_2

    r = client.get("/v1/collections/candidates")
    assert r.status_code == 200
    assert r.json()["candidates"] == [
        {"tableName": "widgets", "registrable": False, "reason": "table has no primary key"},
    ]


def test_candidates_excludes_table_registered_by_another_tenant(env):
    # REV-011, second symptôme : list_candidate_tables excluait seulement les
    # tables déjà enregistrées PAR LE MÊME TENANT (repo.get_collection
    # tenant-scopé) — une table déjà enregistrée par un AUTRE tenant restait
    # "candidate" alors que tenter de l'enregistrer percuterait la même PK
    # globale (cf. test_register_cross_tenant_id_conflict_returns_409_not_500).
    app, client, Session, admin, _regular, _ddl = env
    admin_b = _second_tenant_admin(Session)

    _as(app, admin)
    assert client.post("/v1/collections", json={"tableName": "incidents"}).status_code == 201

    _as(app, admin_b)

    def fake_lister(session):
        return ["incidents"]

    app.dependency_overrides[collections_routes.get_table_lister] = lambda: fake_lister
    r = client.get("/v1/collections/candidates")
    assert r.status_code == 200
    assert "incidents" not in {c["tableName"] for c in r.json()["candidates"]}


def test_list_collections_includes_owner_username(env):
    app, client, _, admin, _regular, _ddl = env
    _as(app, admin)
    client.post("/v1/collections", json={"tableName": "incidents"})
    body = client.get("/v1/collections").json()
    assert body["collections"][0]["owner"] == "admin"


def test_patch_collection_declares_attachment_fields(env):
    app, client, _Session, admin, _regular, _ddl = env
    _as(app, admin)
    client.post("/v1/collections", json={"tableName": "incidents"})

    res = client.patch(
        "/v1/collections/incidents",
        json={"attachmentFields": [{"key": "photos", "label": "Photos"}]},
    )
    assert res.status_code == 200
    assert res.json()["attachmentFields"] == [
        {"key": "photos", "label": "Photos", "sensitive": False}
    ]

    get_res = client.get("/v1/collections/incidents")
    assert get_res.json()["attachmentFields"] == [
        {"key": "photos", "label": "Photos", "sensitive": False}
    ]


def test_patch_collection_rejects_attachment_field_key_colliding_with_real_column(env):
    # SP-42/F-coeur-contenu-03 : "titre" est déjà une colonne SQL réelle de
    # INCIDENTS (fake_introspector) — sans cette garde, GET
    # /collections/incidents/schema exposerait deux champs "titre" (un
    # "string", un "attachment").
    app, client, _Session, admin, _regular, _ddl = env
    _as(app, admin)
    client.post("/v1/collections", json={"tableName": "incidents"})

    res = client.patch(
        "/v1/collections/incidents", json={"attachmentFields": [{"key": "titre", "label": "Photo"}]}
    )
    assert res.status_code == 422
    assert "titre" in res.json()["detail"]

    schema = client.get("/v1/collections/incidents/schema").json()
    names = [f["name"] for f in schema["fields"]]
    assert names.count("titre") == 1


def test_patch_collection_rejects_duplicate_attachment_field_keys(env):
    # Collision entre deux entrées attachmentFields elles-mêmes (pas besoin
    # de DB, couvert par CollectionPatch._reject_duplicate_attachment_field_keys).
    app, client, _Session, admin, _regular, _ddl = env
    _as(app, admin)
    client.post("/v1/collections", json={"tableName": "incidents"})

    res = client.patch(
        "/v1/collections/incidents",
        json={
            "attachmentFields": [
                {"key": "photos", "label": "Photos"},
                {"key": "photos", "label": "Autres photos"},
            ]
        },
    )
    assert res.status_code == 422


def test_patch_collection_without_attachment_fields_leaves_them_unchanged(env):
    app, client, _Session, admin, _regular, _ddl = env
    _as(app, admin)
    client.post("/v1/collections", json={"tableName": "incidents"})
    client.patch(
        "/v1/collections/incidents",
        json={"attachmentFields": [{"key": "photos", "label": "Photos"}]},
    )

    res = client.patch("/v1/collections/incidents", json={"title": "Nouveau titre"})
    assert res.status_code == 200
    assert res.json()["attachmentFields"] == [
        {"key": "photos", "label": "Photos", "sensitive": False}
    ]


def test_patch_sets_sensitive_fields(env):
    app, client, Session, admin, _regular, _ddl = env
    _as(app, admin)
    client.post("/v1/collections", json={"tableName": "incidents"})
    r = client.patch("/v1/collections/incidents", json={"sensitiveFields": ["titre"]})
    assert r.status_code == 200
    assert r.json()["sensitiveFields"] == ["titre"]
    assert client.get("/v1/collections/incidents").json()["sensitiveFields"] == ["titre"]


def test_patch_rejects_unknown_sensitive_field(env):
    app, client, Session, admin, _regular, _ddl = env
    _as(app, admin)
    client.post("/v1/collections", json={"tableName": "incidents"})
    r = client.patch("/v1/collections/incidents", json={"sensitiveFields": ["nope"]})
    assert r.status_code == 422


def test_patch_rejects_reserved_column_as_sensitive_field(env):
    app, client, Session, admin, _regular, _ddl = env
    _as(app, admin)
    client.post("/v1/collections", json={"tableName": "incidents"})
    r = client.patch("/v1/collections/incidents", json={"sensitiveFields": ["geom"]})
    assert r.status_code == 422


def test_patch_rejects_duplicate_sensitive_field_names():
    from app.collections.schemas import CollectionPatch

    with pytest.raises(ValueError, match="duplicate"):
        CollectionPatch(sensitiveFields=["titre", "titre"])


def test_register_collection_defaults_attachment_fields_to_empty(env):
    app, client, _Session, admin, _regular, _ddl = env
    _as(app, admin)
    res = client.post("/v1/collections", json={"tableName": "incidents"})
    assert res.json()["attachmentFields"] == []


def test_register_collection_defaults_open_metadata_to_empty(env):
    app, client, _Session, admin, _regular, _ddl = env
    _as(app, admin)
    res = client.post("/v1/collections", json={"tableName": "incidents"})
    body = res.json()
    assert body["license"] == ""
    assert body["licenseUri"] == ""
    assert body["producer"] == ""
    assert body["contact"] == ""
    assert body["updateFrequency"] == ""
    assert body["lineage"] == ""
    assert body["language"] == "fr"
    assert body["version"] == ""
    assert body["temporalStart"] is None
    assert body["temporalEnd"] is None


def test_patch_collection_declares_open_metadata(env):
    app, client, _Session, admin, _regular, _ddl = env
    _as(app, admin)
    client.post("/v1/collections", json={"tableName": "incidents"})

    res = client.patch(
        "/v1/collections/incidents",
        json={
            "license": "etalab-2.0",
            "producer": "Ma Régie",
            "contact": "contact@example.org",
            "updateFrequency": "monthly",
            "lineage": "Relevé terrain 2026",
            "language": "en",
            "version": "1.0",
            "temporalStart": "2020-01-01",
            "temporalEnd": "2026-12-31",
        },
    )
    assert res.status_code == 200
    body = res.json()
    assert body["license"] == "etalab-2.0"
    assert body["producer"] == "Ma Régie"
    assert body["contact"] == "contact@example.org"
    assert body["updateFrequency"] == "monthly"
    assert body["lineage"] == "Relevé terrain 2026"
    assert body["language"] == "en"
    assert body["version"] == "1.0"
    assert body["temporalStart"] == "2020-01-01"
    assert body["temporalEnd"] == "2026-12-31"

    get_res = client.get("/v1/collections/incidents")
    assert get_res.json()["license"] == "etalab-2.0"


def test_patch_collection_with_other_license_requires_uri(env):
    app, client, _Session, admin, _regular, _ddl = env
    _as(app, admin)
    client.post("/v1/collections", json={"tableName": "incidents"})

    res = client.patch(
        "/v1/collections/incidents",
        json={"license": "other", "licenseUri": "https://example.org/my-license"},
    )
    assert res.status_code == 200
    assert res.json()["licenseUri"] == "https://example.org/my-license"


def test_patch_collection_rejects_unknown_license(env):
    app, client, _Session, admin, _regular, _ddl = env
    _as(app, admin)
    client.post("/v1/collections", json={"tableName": "incidents"})
    res = client.patch("/v1/collections/incidents", json={"license": "bogus"})
    assert res.status_code == 422


def test_patch_collection_rejects_unknown_language(env):
    app, client, _Session, admin, _regular, _ddl = env
    _as(app, admin)
    client.post("/v1/collections", json={"tableName": "incidents"})
    res = client.patch("/v1/collections/incidents", json={"language": "bogus"})
    assert res.status_code == 422


def test_patch_collection_without_open_metadata_leaves_it_unchanged(env):
    app, client, _Session, admin, _regular, _ddl = env
    _as(app, admin)
    client.post("/v1/collections", json={"tableName": "incidents"})
    client.patch("/v1/collections/incidents", json={"license": "etalab-2.0"})

    res = client.patch("/v1/collections/incidents", json={"title": "Nouveau titre"})
    assert res.status_code == 200
    assert res.json()["license"] == "etalab-2.0"


def test_patch_collection_can_clear_a_declared_temporal_extent(env):
    # Défaut de revue finale (SP-41) : temporalStart/temporalEnd sont typés
    # date | None sans représentation "vide" non-None distincte, donc "champ
    # omis" et "champ explicitement mis à null" valaient tous deux None côté
    # Python — un PATCH {"temporalStart": null} ne pouvait jamais effacer une
    # emprise déjà déclarée. C'est pourtant exactement le payload envoyé par
    # EditCollectionPanel du shell (`temporalStart: temporalStart || null`).
    app, client, _Session, admin, _regular, _ddl = env
    _as(app, admin)
    client.post("/v1/collections", json={"tableName": "incidents"})
    client.patch(
        "/v1/collections/incidents",
        json={"temporalStart": "2020-01-01", "temporalEnd": "2026-12-31"},
    )

    get_res = client.get("/v1/collections/incidents")
    assert get_res.json()["temporalStart"] == "2020-01-01"
    assert get_res.json()["temporalEnd"] == "2026-12-31"

    clear_res = client.patch(
        "/v1/collections/incidents",
        json={"temporalStart": None, "temporalEnd": None},
    )
    assert clear_res.status_code == 200

    final_res = client.get("/v1/collections/incidents")
    assert final_res.json()["temporalStart"] is None
    assert final_res.json()["temporalEnd"] is None


def _owned_by_regular_with_sensitive(env):
    """Collection `incidents` marquée sensible sur `titre`, dont `regular` (sans
    data.view_sensitive ni admin.collections.manage) devient propriétaire."""
    from app.collections.models import Collection

    app, client, Session, admin, regular, _ddl = env
    _as(app, admin)
    client.post("/v1/collections", json={"tableName": "incidents"})
    client.patch("/v1/collections/incidents", json={"sensitiveFields": ["titre"]})
    with Session() as s:
        s.get(Collection, "incidents").owner_id = regular.id
        s.commit()
    return app, client, admin, regular


def test_owner_without_privilege_may_change_sensitive_fields(env):
    # Décision 2026-10-11 (REV-276) : le propriétaire lit et gère ses champs sensibles.
    app, client, admin, regular = _owned_by_regular_with_sensitive(env)
    _as(app, regular)
    r = client.patch("/v1/collections/incidents", json={"sensitiveFields": []})
    assert r.status_code == 200
    _as(app, admin)
    assert client.get("/v1/collections/incidents").json()["sensitiveFields"] == []


def test_sensitive_fields_hidden_from_fiche_and_schema_without_privilege(env):
    # j07-015 (P15.04) : un lecteur non propriétaire et sans privilège est masqué,
    # le propriétaire (REV-276) lit en clair.
    app, client, admin, regular = _owned_by_regular_with_sensitive(env)
    _as(app, admin)
    assert client.get("/v1/collections/incidents").json()["sensitiveFields"] == ["titre"]
    assert "titre" in client.get("/v1/collections/incidents/schema").text
    _as(app, regular)  # propriétaire
    assert client.get("/v1/collections/incidents").json()["sensitiveFields"] == ["titre"]
    assert "titre" in client.get("/v1/collections/incidents/schema").text
    # non propriétaire : on rend la collection publique puis on la lit sans privilège
    _as(app, admin)
    client.patch("/v1/collections/incidents", json={"isPublic": True})
    from app.collections.models import Collection

    Session = env[2]
    with Session() as s:
        s.get(Collection, "incidents").owner_id = admin.id
        s.commit()
    _as(app, regular)
    assert client.get("/v1/collections/incidents").json()["sensitiveFields"] == []
    assert "titre" not in client.get("/v1/collections/incidents/schema").text
    listed = client.get("/v1/collections").json()["collections"]
    assert all(c["sensitiveFields"] == [] for c in listed)


def test_get_collection_for_read_lifts_visibility_only_with_the_privilege(core_db):
    """REV-185 : porteur de admin.collections.manage = lecture d'une collection
    privée non partagée ; sans le privilège (ou anonyme) = 404 non-fuyant."""
    from fastapi import HTTPException

    from app.collections.routes import get_collection_for_read
    from app.roles.privileges import Privilege
    from app.roles.repository import create_role
    from app.users.models import User
    from app.users.repository import set_user_role

    engine = make_engine(core_db)
    init_db(engine)
    Session = make_session_factory(engine)
    with Session() as s:
        tenant = get_or_create_default_tenant(s)
        owner = get_or_create_user(
            s,
            tenant_id=tenant.id,
            oidc_sub="o",
            username="owner",
            email=None,
            first_name="",
            last_name="",
            bootstrap_admin=True,
        )
        other = get_or_create_user(
            s,
            tenant_id=tenant.id,
            oidc_sub="x",
            username="other",
            email=None,
            first_name="",
            last_name="",
        )
        col = repo.create_collection(
            s,
            tenant_id=tenant.id,
            owner_id=owner.id,
            table_name="priv",
            title="Priv",
            description="",
            is_public=False,
            pk_column="id",
            geometry_column=None,
            geometry_type=None,
            srid=None,
        )
        s.commit()
        col_id, other_id, tenant_id = col.id, other.id, tenant.id

    with Session() as s:
        other = s.get(User, other_id)
        with pytest.raises(HTTPException) as exc:
            get_collection_for_read(s, other, col_id)
        assert exc.value.status_code == 404
        with pytest.raises(HTTPException):
            get_collection_for_read(s, None, col_id)

        role = create_role(
            s,
            tenant_id=tenant_id,
            name="Gestionnaire",
            privileges=[Privilege.ADMIN_COLLECTIONS_MANAGE.value],
        )
        set_user_role(
            s, tenant_id=tenant_id, user_id=other_id, role_id=role.id, role_slug=role.slug
        )
        s.commit()
        other = s.get(User, other_id)
        assert get_collection_for_read(s, other, col_id).id == col_id


def test_delete_collection_purges_its_lake_but_not_a_neighbour(env):
    # REV-322 : partitions + snapshots de la collection supprimée disparaissent
    # (sinon une collection ré-enregistrée sous le même id hériterait de
    # l'ancien lac) ; le voisin (autre collection, autre tenant) est intact.
    app, client, Session, admin, _regular, _ddl = env
    _as(app, admin)
    client.post("/v1/collections", json={"tableName": "incidents"})
    t = admin.tenant_id
    mine = [
        f"cdc/tenant_id={t}/collection_id=incidents/dt=2026-01-01/part-a.parquet",
        f"cdc/tenant_id={t}/collection_id=incidents/snapshot/snap-1-2.parquet",
    ]
    others = [
        f"cdc/tenant_id={t}/collection_id=incidents2/dt=2026-01-01/part-b.parquet",
        "cdc/tenant_id=autre/collection_id=incidents/dt=2026-01-01/part-c.parquet",
    ]
    s3 = _FakeS3Client({k: b"x" for k in mine + others})
    app.dependency_overrides[collections_routes.get_s3_client] = lambda: s3
    assert client.delete("/v1/collections/incidents").status_code == 204
    assert sorted(s3.lake) == sorted(others)


def test_patch_is_public_requires_share_right_not_just_write(env):
    # Un editor (write) ne peut pas ouvrir la collection au tenant : isPublic
    # exige la même garde que PUT /sharing (manager).
    app, client, _, admin, regular, _ddl = env
    _as(app, admin)
    client.post("/v1/collections", json={"tableName": "incidents", "isPublic": False})
    gid = client.post("/v1/groups", json={"name": "equipe"}).json()["id"]
    client.post(f"/v1/groups/{gid}/members", json={"userId": regular.id})
    url = "/v1/collections/incidents"
    for role, expected in (("editor", 403), ("manager", 200)):
        _as(app, admin)
        share = {"public": False, "groups": [{"groupId": gid, "role": role}]}
        assert client.put(f"{url}/sharing", json=share).status_code == 200
        _as(app, regular)
        assert client.patch(url, json={"title": "ok"}).status_code == 200
        assert client.patch(url, json={"isPublic": True}).status_code == expected
        assert client.patch(url, json={"isPublic": False}).status_code == 200


def test_going_public_requires_items_publish_on_collections(env):
    # ARC-07 : jumelles collections de `items.publish` (POST/PATCH/PUT sharing).
    from app.roles.privileges import Privilege
    from app.roles.repository import create_role
    from app.users.models import User
    from app.users.repository import set_user_role

    app, client, Session, _admin, regular, _ddl = env
    with Session() as s:
        tenant = get_or_create_default_tenant(s)
        role = create_role(
            s,
            tenant_id=tenant.id,
            name="Sans publication",
            privileges=[Privilege.ADMIN_COLLECTIONS_MANAGE.value],
        )
        set_user_role(
            s, tenant_id=tenant.id, user_id=regular.id, role_id=role.id, role_slug=role.slug
        )
        s.commit()
        uid = regular.id
    with Session() as s:
        _as(app, s.get(User, uid))
        r = client.post("/v1/collections", json={"tableName": "incidents", "isPublic": True})
        assert r.status_code == 403 and "items.publish" in r.text
        assert client.post("/v1/collections", json={"tableName": "incidents"}).status_code == 201
        r = client.patch("/v1/collections/incidents", json={"isPublic": True})
        assert r.status_code == 403 and "items.publish" in r.text
        r = client.put("/v1/collections/incidents/sharing", json={"public": True, "groups": []})
        assert r.status_code == 403 and "items.publish" in r.text
        # Ne pas changer la publication reste permis.
        r = client.put("/v1/collections/incidents/sharing", json={"public": False, "groups": []})
        assert r.status_code == 200, r.text


def test_register_a_table_owned_by_another_role_is_a_400_not_a_500(env):
    """Table créée par ogr2ogr/psql sous un autre rôle : ALTER TABLE répond 42501."""
    from sqlalchemy.exc import ProgrammingError

    class _NotOwner(Exception):
        sqlstate = "42501"

    def refused(session, table, tenant_id=None):
        raise ProgrammingError("ALTER TABLE", {}, _NotOwner("must be owner of table incidents"))

    app, client, _, admin, *_ = env
    app.dependency_overrides[get_current_user] = lambda: admin
    app.dependency_overrides[collections_routes.get_ddl_applier] = lambda: refused
    r = client.post("/v1/collections", json={"tableName": "incidents"})
    assert r.status_code == 400, r.text
    assert "owned" in r.json()["detail"]
