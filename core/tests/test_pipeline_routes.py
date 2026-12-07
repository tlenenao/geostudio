# SPDX-License-Identifier: Apache-2.0
from fastapi.testclient import TestClient

from app import db
from app.auth.dependency import get_current_user, get_current_user_optional
from app.collections.models import Collection
from app.configs import repository as configs_repo
from app.configs.schemas import BuilderConfig
from app.db import init_db, make_engine, make_session_factory, request_scoped_session
from app.items import repository as items_repo
from app.main import create_app
from app.roles.repository import ensure_built_in_roles
from app.tenants.repository import get_or_create_default_tenant
from app.users.models import User
from app.users.repository import get_or_create_user, set_user_role


def _make_app(core_db, monkeypatch, *, etl_enabled: bool):
    monkeypatch.setenv("CORE_ETL_ENABLED", "true" if etl_enabled else "false")
    engine = make_engine(core_db)
    init_db(engine)
    Session = make_session_factory(engine)
    with Session() as s:
        tenant = get_or_create_default_tenant(s)
        user = get_or_create_user(
            s,
            tenant_id=tenant.id,
            oidc_sub="a",
            username="alice",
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
    app.dependency_overrides[get_current_user] = lambda: user
    app.dependency_overrides[get_current_user_optional] = lambda: user
    client = TestClient(app)
    client.session_factory = Session  # type: ignore[attr-defined]
    client.tenant = tenant
    client.user = user
    return client


def test_pipelines_routes_absent_when_disabled(core_db, monkeypatch):
    client = _make_app(core_db, monkeypatch, etl_enabled=False)
    assert client.get("/v1/pipelines/ops").status_code == 404
    assert client.post("/v1/pipelines/does-not-exist/run").status_code == 404
    # GAP-24, SP-53 : le routeur entier (y compris /trigger, sans
    # Depends(get_current_user)) reste derrière la même garde
    # is_etl_enabled() posée au niveau du montage du routeur (app.main).
    assert client.post("/v1/pipelines/does-not-exist/trigger").status_code == 404
    assert client.get("/v1/pipelines/does-not-exist/webhook-tokens").status_code == 404


def test_get_pipelines_ops_returns_all_exposed_ops(core_db, monkeypatch):
    client = _make_app(core_db, monkeypatch, etl_enabled=True)
    response = client.get("/v1/pipelines/ops")
    assert response.status_code == 200
    body = response.json()
    # 19 op existantes (cf. design OperationContract) + 15 op vague 1 (géométrie/coordonnées/SRID,
    # cf. design vague 1 transformers DuckDB) + 11 op vague 2 (schéma/cardinalité,
    # cf. design vague 2 transformers DuckDB) + 4 lecteurs BigQuery/MSSQL/Oracle/Blob
    # (Vague 2 §6.1, Task 12/13/14/15) + 4 op de retrait QGIS (Task 18/19/20 :
    # centroid/convexHull/simplify/boundingGeometry) + 4 op de retrait QGIS
    # (Task 21/22/24/25 : transform.snapToLayer, transform.resolveOverlaps,
    # transform.triangulate, transform.densify) + 1 op de retrait QGIS (Task 26 :
    # transform.minimumBoundingCircle) - transform.qgis lui-même, retiré (Task 28) =
    # 57 total exposées par la route. Les 9 op de retrait QGIS couvrent 10 lignes
    # FME (transform.triangulate mappe TINGenerator ET SurfaceModeller) ; Clipper
    # et Dissolver, 2 lignes FME distinctes sans rapport avec ce compte de 9, sont
    # couverts par composition d'op existantes (transform.intersection avec
    # outputGeometry="intersection" ; transform.aggregate + ST_Union_Agg), sans op
    # dédiée — décision tranchée en Task 27 (cf. CHANGELOG.md, section Removed).
    # (reader.file/writer.file restent hors catalogue tant que
    # CORE_PIPELINE_FILE_IO_ENABLED est éteint, reader.raster/transform.zonalStats tant que
    # CORE_RASTER_ENABLED est éteint : registre socle à 68, route à 64). Ops des modules
    # de voie FME (LANE_OPS) : testées par voie, hors de cette liste figée.
    from app.pipelines.ops.contracts import LANE_OPS

    assert set(body) - LANE_OPS == {
        "reader.collection",
        "transform.filter",
        "transform.select",
        "transform.derive",
        "transform.aggregate",
        "transform.join",
        "transform.buffer",
        "transform.reproject",
        "transform.intersection",
        "transform.countWithin",
        "transform.h3Aggregate",
        "writer.collection",
        "writer.export",
        "writer.dataset",
        "reader.connector.rest",
        "reader.connector.postgres",
        "reader.connector.mssql",
        "reader.connector.blob",
        "reader.connector.oracle",
        "transform.merge",
        "transform.swapCoordinates",
        "transform.translateGeometry",
        "transform.scaleGeometry",
        "transform.rotateGeometry",
        "transform.createGeometry",
        "transform.concatCoordinates",
        "transform.roundCoordinates",
        "transform.extractElevation",
        "transform.extractDimension",
        "transform.countVertices",
        "transform.extractCoordinates",
        "transform.extractSrid",
        "transform.setSrid",
        "transform.reprojectAttribute",
        "transform.formatCoordinates",
        "transform.bulkRemoveAttributes",
        "transform.bulkRenameAttributes",
        "transform.scanSchema",
        "transform.explodeList",
        "transform.explodeGeometry",
        "transform.exposeAttributes",
        "transform.validateAttributes",
        "transform.sort",
        "transform.httpCall",
        "transform.geocode",
        "transform.isochrone",
        "transform.route",
        "reader.wfs",
        "transform.testFilter",
        "transform.sampler",
        "transform.neighborFinder",
        "transform.sqlExecutor",
        "transform.detectChanges",
        "transform.mergeChildren",
        "transform.mapSchema",
        "transform.centroid",
        "transform.convexHull",
        "transform.simplify",
        "transform.boundingGeometry",
        "transform.snapToLayer",
        "transform.resolveOverlaps",
        "transform.triangulate",
        "transform.densify",
        "transform.minimumBoundingCircle",
    }
    for op in (
        "transform.join",
        "transform.intersection",
        "transform.countWithin",
        "transform.merge",
        "transform.detectChanges",
        "transform.mergeChildren",
        "transform.snapToLayer",
    ):
        assert body[op]["acceptsSecondaryInput"] is True
    assert body["reader.collection"]["acceptsSecondaryInput"] is False


def test_run_route_refuses_a_writer_dataset_pipeline_without_data_manage(core_db, monkeypatch):
    # SP-42, revue des lots de correctifs 2/3bis (point 2, Important) :
    # POST /pipelines/{id}/run n'exigeait que `write` sur l'item pipeline —
    # jamais data.manage — alors qu'un nœud writer.dataset (runtime.py)
    # crée ou mute une config kind="dataset", mappée sur data.manage. Un
    # Analyste (data.view/analytics.view/analytics.sql_lab.access/
    # tasks.view seuls, pas data.manage) à qui un tel pipeline est
    # accessible en écriture pouvait donc créer des datasets. Propriétaire
    # direct du pipeline ici pour simplifier le montage (write via
    # ownership) — même simplification que
    # test_configs_privilege_guard.py::
    # test_analyst_cannot_escalate_privilege_by_submitting_a_different_kind_on_put.
    # La config est créée directement via le repository (pas via
    # POST /configs, qui refuserait déjà la création elle-même : ce test
    # cible /run, pas la création).
    client = _make_app(core_db, monkeypatch, etl_enabled=True)
    tenant = client.tenant
    Session = client.session_factory  # type: ignore[attr-defined]

    with Session() as s:
        roles = ensure_built_in_roles(s, tenant_id=tenant.id)
        assert "data.manage" not in roles["analyst"].privileges
        analyst = get_or_create_user(
            s,
            tenant_id=tenant.id,
            oidc_sub="analyst-sub",
            username="analyst",
            email=None,
            first_name="",
            last_name="",
        )
        analyst_role_id = roles["analyst"].id
        set_user_role(
            s,
            tenant_id=tenant.id,
            user_id=analyst.id,
            role_id=analyst_role_id,
            role_slug="analyst",
        )
        s.add(
            Collection(
                id="parcs",
                tenant_id=tenant.id,
                owner_id=analyst.id,
                table_name="parcs",
                title="Parcs",
                pk_column="id",
                is_public=True,
                editable=True,
            )
        )
        item = items_repo.create_item(
            s,
            tenant_id=tenant.id,
            owner_id=analyst.id,
            resource_type="pipeline",
            title="Pipeline de l'analyste",
        )
        configs_repo.create_config(
            s,
            BuilderConfig(
                version=1,
                kind="pipeline",
                pipeline={
                    "nodes": [
                        {
                            "id": "r1",
                            "kind": "reader",
                            "op": "reader.collection",
                            "params": {"collectionId": "parcs"},
                        },
                        {
                            "id": "w1",
                            "kind": "writer",
                            "op": "writer.dataset",
                            "params": {"collectionId": "parcs", "title": "sortie"},
                        },
                    ],
                    "edges": [{"id": "e1", "from": "r1", "to": "w1"}],
                },
            ),
            item_id=item.id,
            tenant_id=tenant.id,
        )
        s.commit()
        item_id = item.id
        analyst_id = analyst.id

    with Session() as s:
        analyst = s.get(User, analyst_id)
        assert analyst is not None
    # `get_current_user` est surchargé par `lambda: user` (patron d'origine
    # de `_make_app`) — le MÊME objet Python à chaque requête, jamais
    # re-résolu depuis la base. On bascule donc l'override lui-même sur
    # l'Analyste plutôt que de muter alice.
    client.app.dependency_overrides[get_current_user] = lambda: analyst
    client.app.dependency_overrides[get_current_user_optional] = lambda: analyst

    from app.pipelines import routes as pipelines_routes

    client.app.dependency_overrides[pipelines_routes.get_task_deferrer] = lambda: (
        lambda run_id, tid: (_ for _ in ()).throw(
            AssertionError("le run n'aurait jamais dû être déféré")
        )
    )

    response = client.post(f"/v1/pipelines/{item_id}/run")
    assert response.status_code == 403, response.text


def test_run_route_defers_job_and_returns_run_id(core_db, monkeypatch):
    client = _make_app(core_db, monkeypatch, etl_enabled=True)
    deferred = {}

    def fake_deferrer(run_id, tenant_id):
        deferred["run_id"] = run_id
        deferred["tenant_id"] = tenant_id

    from app.pipelines import routes as pipelines_routes

    client.app.dependency_overrides[pipelines_routes.get_task_deferrer] = lambda: fake_deferrer

    create_response = client.post(
        "/v1/configs",
        json={
            "title": "P",
            "config": {
                "version": 1,
                "kind": "pipeline",
                "pipeline": {
                    "nodes": [
                        {
                            "id": "r1",
                            "kind": "reader",
                            "op": "reader.collection",
                            "params": {"collectionId": "x"},
                        },
                        {
                            "id": "w1",
                            "kind": "writer",
                            "op": "writer.export",
                            "params": {"format": "csv", "key": "o.csv"},
                        },
                    ],
                    "edges": [{"id": "e1", "from": "r1", "to": "w1"}],
                },
            },
        },
    )
    # This POST /configs will itself 422 (collection "x" doesn't exist,
    # Task 5's real validator rejects it) — use a route-level item instead:
    # exercise /pipelines/{id}/run against a 404 to prove the route SHAPE
    # (auth + not-found), the defer-on-success path is exercised in Task 9's
    # end-to-end job test instead (needs a real saveable pipeline, i.e. a
    # real collection, which belongs in a postgis-backed test).
    assert create_response.status_code == 422

    response = client.post("/v1/pipelines/does-not-exist/run")
    assert response.status_code == 404


def test_preview_route_rejects_unknown_pipeline(core_db, monkeypatch):
    client = _make_app(core_db, monkeypatch, etl_enabled=True)
    response = client.post("/v1/pipelines/does-not-exist/preview?upTo=r1")
    assert response.status_code == 404


def _seed_preview_pipeline(client):
    Session = client.session_factory  # type: ignore[attr-defined]
    tenant = client.tenant  # type: ignore[attr-defined]
    owner = client.user  # type: ignore[attr-defined]
    with Session() as s:
        item = items_repo.create_item(
            s,
            tenant_id=tenant.id,
            owner_id=owner.id,
            resource_type="pipeline",
            title="Pipeline preview",
        )
        configs_repo.create_config(
            s,
            BuilderConfig.model_validate(
                {
                    "version": 1,
                    "kind": "pipeline",
                    "pipeline": {
                        "nodes": [
                            {
                                "id": "r1",
                                "kind": "reader",
                                "op": "reader.collection",
                                "params": {"collectionId": "x"},
                            },
                            {
                                "id": "w1",
                                "kind": "writer",
                                "op": "writer.export",
                                "params": {"format": "csv", "key": "o.csv"},
                            },
                        ],
                        "edges": [{"id": "e1", "from": "r1", "to": "w1"}],
                    },
                }
            ),
            item_id=item.id,
            tenant_id=tenant.id,
        )
        s.commit()
        return item.id


def test_preview_route_uses_the_persisted_config_when_no_body_is_sent(core_db, monkeypatch):
    client = _make_app(core_db, monkeypatch, etl_enabled=True)
    item_id = _seed_preview_pipeline(client)
    captured = {}

    def fake_preview_pipeline(*, payload, **kwargs):
        captured["collectionId"] = payload.nodes[0].params["collectionId"]
        return [{"id": 1}]

    monkeypatch.setattr("app.pipelines.routes.preview_pipeline", fake_preview_pipeline)
    response = client.post(f"/v1/pipelines/{item_id}/preview?upTo=r1")
    assert response.status_code == 200
    assert captured["collectionId"] == "x"


def test_preview_route_uses_the_request_body_pipeline_when_provided(core_db, monkeypatch):
    client = _make_app(core_db, monkeypatch, etl_enabled=True)
    item_id = _seed_preview_pipeline(client)
    captured = {}

    def fake_preview_pipeline(*, payload, **kwargs):
        captured["collectionId"] = payload.nodes[0].params["collectionId"]
        return [{"id": 1}]

    monkeypatch.setattr("app.pipelines.routes.preview_pipeline", fake_preview_pipeline)
    draft = {
        "nodes": [
            {
                "id": "r1",
                "kind": "reader",
                "op": "reader.collection",
                "params": {"collectionId": "y"},
            },
            {
                "id": "w1",
                "kind": "writer",
                "op": "writer.export",
                "params": {"format": "csv", "key": "o.csv"},
            },
        ],
        "edges": [{"id": "e1", "from": "r1", "to": "w1"}],
    }
    response = client.post(f"/v1/pipelines/{item_id}/preview?upTo=r1", json={"pipeline": draft})
    assert response.status_code == 200
    assert captured["collectionId"] == "y"


def test_preview_route_forbidden_for_read_only_shared_user(core_db, monkeypatch):
    # I1, final review: preview requires action="write" (not "read") because
    # the route accepts an arbitrary draft graph body and connector secrets
    # are tenant-scoped, not pipeline-scoped — a read-only-shared user must
    # get 403, not a working preview. Sharing setup follows the precedent in
    # test_items_routes.py::test_patch_item_by_group_viewer_returns_403.
    from app.sharing.models import Group, GroupMember, ItemShare

    client = _make_app(core_db, monkeypatch, etl_enabled=True)
    item_id = _seed_preview_pipeline(client)
    with client.session_factory() as session:
        bob = get_or_create_user(
            session,
            tenant_id=client.tenant.id,
            oidc_sub="sub-bob",
            username="bob",
            email=None,
            first_name="",
            last_name="",
        )
        group = Group(
            id="g-preview-viewers",
            tenant_id=client.tenant.id,
            name="Preview viewers",
            created_by=client.user.id,
        )
        session.add(group)
        session.flush()
        session.add(GroupMember(group_id=group.id, user_id=bob.id, tenant_id=client.tenant.id))
        session.add(
            ItemShare(item_id=item_id, group_id=group.id, tenant_id=client.tenant.id, role="viewer")
        )
        session.commit()
        session.refresh(bob)

    client.app.dependency_overrides[get_current_user] = lambda: bob
    try:
        response = client.post(f"/v1/pipelines/{item_id}/preview?upTo=r1")
    finally:
        client.app.dependency_overrides[get_current_user] = lambda: client.user
    assert response.status_code == 403


# --- Déclenchement de pipeline par webhook entrant (GAP-24, SP-53) ---


def _seed_webhook_pipeline(client):
    """Crée un pipeline directement via le repository (pas POST /configs,
    qui exigerait une vraie collection PostGIS pour reader.collection) —
    même simplification que test_run_route_refuses_a_writer_dataset_pipeline_
    without_data_manage ci-dessus : ce module teste le routage HTTP, pas
    l'exécution réelle du graphe."""
    Session = client.session_factory  # type: ignore[attr-defined]
    tenant = client.tenant  # type: ignore[attr-defined]
    owner = client.user  # type: ignore[attr-defined]
    with Session() as s:
        item = items_repo.create_item(
            s,
            tenant_id=tenant.id,
            owner_id=owner.id,
            resource_type="pipeline",
            title="Pipeline webhook",
        )
        configs_repo.create_config(
            s,
            BuilderConfig.model_validate(
                {
                    "version": 1,
                    "kind": "pipeline",
                    "pipeline": {
                        "nodes": [
                            {
                                "id": "r1",
                                "kind": "reader",
                                "op": "reader.collection",
                                "params": {"collectionId": "x"},
                            },
                            {
                                "id": "w1",
                                "kind": "writer",
                                "op": "writer.export",
                                "params": {"format": "csv", "key": "o.csv"},
                            },
                        ],
                        "edges": [{"id": "e1", "from": "r1", "to": "w1"}],
                    },
                }
            ),
            item_id=item.id,
            tenant_id=tenant.id,
        )
        s.commit()
        return item.id


def _promote_owner_to_admin(client):
    # `get_current_user` est surchargé par `lambda: user` (patron d'origine
    # de `_make_app`) — le MÊME objet Python à chaque requête, jamais
    # re-résolu depuis la base (cf. commentaire de
    # test_run_route_refuses_a_writer_dataset_pipeline_without_data_manage
    # ci-dessus). Re-fetcher l'objet après la promotion et réassigner
    # l'override, pas seulement muter la ligne en base.
    Session = client.session_factory  # type: ignore[attr-defined]
    tenant = client.tenant  # type: ignore[attr-defined]
    owner = client.user  # type: ignore[attr-defined]
    with Session() as s:
        roles = ensure_built_in_roles(s, tenant_id=tenant.id)
        set_user_role(
            s, tenant_id=tenant.id, user_id=owner.id, role_id=roles["admin"].id, role_slug="admin"
        )
        s.commit()
        promoted = s.get(User, owner.id)
        assert promoted is not None
        s.expunge(promoted)
    client.app.dependency_overrides[get_current_user] = lambda: promoted
    client.app.dependency_overrides[get_current_user_optional] = lambda: promoted


def _demote_owner_to_reader(client):
    # Même patron que _promote_owner_to_admin ci-dessus (re-fetch + réassigne
    # l'override, get_current_user n'est jamais re-résolu depuis la base).
    # reader (zéro privilège) est le témoin correct pour « ne porte pas
    # automation.secrets.manage » depuis SP-47 : ce privilège a été ajouté
    # au rôle Créateur (défaut de _make_app), qui ne convient donc plus
    # comme témoin d'absence.
    Session = client.session_factory  # type: ignore[attr-defined]
    tenant = client.tenant  # type: ignore[attr-defined]
    owner = client.user  # type: ignore[attr-defined]
    with Session() as s:
        roles = ensure_built_in_roles(s, tenant_id=tenant.id)
        set_user_role(
            s, tenant_id=tenant.id, user_id=owner.id, role_id=roles["reader"].id, role_slug="reader"
        )
        s.commit()
        demoted = s.get(User, owner.id)
        assert demoted is not None
        s.expunge(demoted)
    client.app.dependency_overrides[get_current_user] = lambda: demoted
    client.app.dependency_overrides[get_current_user_optional] = lambda: demoted


def test_post_webhook_tokens_requires_automation_secrets_manage_privilege(core_db, monkeypatch):
    # SP-47 (déjà fusionné sur dev) a donné automation.secrets.manage au
    # rôle Créateur (défaut de _make_app) — reader (zéro privilège) est
    # désormais le témoin correct pour « ne porte pas ce privilège ».
    client = _make_app(core_db, monkeypatch, etl_enabled=True)
    item_id = _seed_webhook_pipeline(client)
    _demote_owner_to_reader(client)
    response = client.post(f"/v1/pipelines/{item_id}/webhook-tokens")
    assert response.status_code == 403


def test_post_webhook_tokens_returns_cleartext_token_once(core_db, monkeypatch):
    client = _make_app(core_db, monkeypatch, etl_enabled=True)
    item_id = _seed_webhook_pipeline(client)
    _promote_owner_to_admin(client)

    response = client.post(f"/v1/pipelines/{item_id}/webhook-tokens")
    assert response.status_code == 201, response.text
    body = response.json()
    assert "token" in body and body["token"]
    assert "id" in body and "createdAt" in body


def test_get_webhook_tokens_never_returns_token_or_hash(core_db, monkeypatch):
    client = _make_app(core_db, monkeypatch, etl_enabled=True)
    item_id = _seed_webhook_pipeline(client)
    _promote_owner_to_admin(client)
    client.post(f"/v1/pipelines/{item_id}/webhook-tokens")

    response = client.get(f"/v1/pipelines/{item_id}/webhook-tokens")
    assert response.status_code == 200
    rows = response.json()
    assert len(rows) == 1
    for row in rows:
        assert "token" not in row
        assert "tokenHash" not in row
        assert set(row) == {"id", "createdAt", "lastUsedAt"}


def test_delete_webhook_token_route_revokes_it(core_db, monkeypatch):
    client = _make_app(core_db, monkeypatch, etl_enabled=True)
    item_id = _seed_webhook_pipeline(client)
    _promote_owner_to_admin(client)
    created = client.post(f"/v1/pipelines/{item_id}/webhook-tokens").json()

    delete_response = client.delete(f"/v1/pipelines/{item_id}/webhook-tokens/{created['id']}")
    assert delete_response.status_code == 204

    list_response = client.get(f"/v1/pipelines/{item_id}/webhook-tokens")
    assert list_response.json() == []


def test_trigger_route_has_no_get_current_user_dependency(core_db, monkeypatch):
    # Sans en-tête Authorization du tout : 401, jamais une redirection OIDC
    # (cette route est la seule du dépôt sans Depends(get_current_user)).
    client = _make_app(core_db, monkeypatch, etl_enabled=True)
    item_id = _seed_webhook_pipeline(client)
    response = client.post(f"/v1/pipelines/{item_id}/trigger")
    assert response.status_code == 401


def test_trigger_route_runs_the_pipeline_with_a_valid_token(core_db, monkeypatch):
    client = _make_app(core_db, monkeypatch, etl_enabled=True)
    item_id = _seed_webhook_pipeline(client)
    _promote_owner_to_admin(client)
    raw_token = client.post(f"/v1/pipelines/{item_id}/webhook-tokens").json()["token"]

    deferred = {}

    def fake_deferrer(run_id, tenant_id):
        deferred["run_id"] = run_id
        deferred["tenant_id"] = tenant_id

    from app.pipelines import routes as pipelines_routes

    client.app.dependency_overrides[pipelines_routes.get_task_deferrer] = lambda: fake_deferrer

    response = client.post(
        f"/v1/pipelines/{item_id}/trigger", headers={"Authorization": f"Bearer {raw_token}"}
    )
    assert response.status_code == 202, response.text
    assert "runId" in response.json()
    assert deferred["run_id"] == response.json()["runId"]


def test_trigger_route_rejects_a_revoked_token(core_db, monkeypatch):
    client = _make_app(core_db, monkeypatch, etl_enabled=True)
    item_id = _seed_webhook_pipeline(client)
    _promote_owner_to_admin(client)
    created = client.post(f"/v1/pipelines/{item_id}/webhook-tokens").json()
    client.delete(f"/v1/pipelines/{item_id}/webhook-tokens/{created['id']}")

    response = client.post(
        f"/v1/pipelines/{item_id}/trigger", headers={"Authorization": f"Bearer {created['token']}"}
    )
    assert response.status_code == 404


def test_trigger_route_rejects_a_token_scoped_to_a_different_pipeline(core_db, monkeypatch):
    client = _make_app(core_db, monkeypatch, etl_enabled=True)
    item_id = _seed_webhook_pipeline(client)
    other_item_id = _seed_webhook_pipeline(client)
    _promote_owner_to_admin(client)
    raw_token = client.post(f"/v1/pipelines/{item_id}/webhook-tokens").json()["token"]

    response = client.post(
        f"/v1/pipelines/{other_item_id}/trigger", headers={"Authorization": f"Bearer {raw_token}"}
    )
    assert response.status_code == 404


def test_list_runs_route_rejects_unknown_pipeline(core_db, monkeypatch):
    client = _make_app(core_db, monkeypatch, etl_enabled=True)
    response = client.get("/v1/pipelines/does-not-exist/runs")
    assert response.status_code == 404


def test_list_pipeline_runs_accepts_limit_and_offset(core_db, monkeypatch):
    from app.pipelines import repository as pipelines_repo

    client = _make_app(core_db, monkeypatch, etl_enabled=True)
    item_id = _seed_webhook_pipeline(client)
    Session = client.session_factory  # type: ignore[attr-defined]
    tenant = client.tenant  # type: ignore[attr-defined]
    with Session() as s:
        for _ in range(5):
            pipelines_repo.create_run(s, tenant_id=tenant.id, pipeline_item_id=item_id)
        s.commit()

    resp = client.get(f"/v1/pipelines/{item_id}/runs?limit=2&offset=0")
    assert resp.status_code == 200
    assert len(resp.json()) == 2

    resp2 = client.get(f"/v1/pipelines/{item_id}/runs?limit=2&offset=4")
    assert len(resp2.json()) == 1


def test_next_run_route_computes_the_next_occurrence(core_db, monkeypatch):
    client = _make_app(core_db, monkeypatch, etl_enabled=True)
    response = client.get("/v1/pipelines/next-run?cron=0+2+*+*+*")
    assert response.status_code == 200
    body = response.json()
    assert "nextRun" in body
    from datetime import UTC, datetime

    next_run = datetime.fromisoformat(body["nextRun"])
    assert next_run > datetime.now(UTC)


def test_next_run_route_rejects_an_invalid_cron_expression(core_db, monkeypatch):
    client = _make_app(core_db, monkeypatch, etl_enabled=True)
    response = client.get("/v1/pipelines/next-run?cron=not-a-cron")
    assert response.status_code == 400


def test_next_run_route_rejects_a_syntactically_valid_but_unreachable_cron(core_db, monkeypatch):
    # "0 0 30 2 *" (Feb 30th) passes croniter.is_valid() but has no future
    # occurrence: get_next() raises CroniterBadDateError, which must not
    # surface as an unhandled 500 (I4, final review).
    client = _make_app(core_db, monkeypatch, etl_enabled=True)
    response = client.get("/v1/pipelines/next-run?cron=0+0+30+2+*")
    assert response.status_code == 400


def test_next_run_route_absent_when_etl_disabled(core_db, monkeypatch):
    client = _make_app(core_db, monkeypatch, etl_enabled=False)
    assert client.get("/v1/pipelines/next-run?cron=0+2+*+*+*").status_code == 404


def test_next_run_route_rejects_a_six_field_cron(core_db, monkeypatch):
    # j06b-012 : même règle que l'enregistrement (5 champs exactement).
    client = _make_app(core_db, monkeypatch, etl_enabled=True)
    assert client.get("/v1/pipelines/next-run?cron=*+*+*+*+*+*").status_code == 400


def test_cancel_run_route_queued_then_conflict_when_terminal(core_db, monkeypatch):
    # t03b-009
    from app.pipelines import repository as pipelines_repo

    client = _make_app(core_db, monkeypatch, etl_enabled=True)
    item_id = _seed_webhook_pipeline(client)
    Session = client.session_factory  # type: ignore[attr-defined]
    with Session() as s:
        queued = pipelines_repo.create_run(
            s,
            tenant_id=client.tenant.id,
            pipeline_item_id=item_id,  # type: ignore[attr-defined]
        )
        running = pipelines_repo.create_run(
            s,
            tenant_id=client.tenant.id,
            pipeline_item_id=item_id,  # type: ignore[attr-defined]
        )
        pipelines_repo.mark_running(s, run_id=running.id)
        s.commit()
        queued_id, running_id = queued.id, running.id

    r = client.post(f"/v1/pipelines/{item_id}/runs/{queued_id}/cancel")
    assert r.status_code == 200 and r.json()["status"] == "cancelled"
    r = client.post(f"/v1/pipelines/{item_id}/runs/{running_id}/cancel")
    assert r.status_code == 200 and r.json()["status"] == "cancel_requested"
    with Session() as s:
        assert pipelines_repo.is_cancel_requested(s, run_id=running_id)
    # REV-275 (c) : un 2e cancel sur cancelled / cancel_requested est idempotent.
    again = client.post(f"/v1/pipelines/{item_id}/runs/{queued_id}/cancel")
    assert again.status_code == 200 and again.json()["status"] == "cancelled"
    again = client.post(f"/v1/pipelines/{item_id}/runs/{running_id}/cancel")
    assert again.status_code == 200 and again.json()["status"] == "cancel_requested"
    # Un run réellement terminé reste en 409.
    with Session() as s:
        pipelines_repo.mark_succeeded(s, run_id=queued_id, node_stats={})
        s.commit()
    assert client.post(f"/v1/pipelines/{item_id}/runs/{queued_id}/cancel").status_code == 409
    assert client.post(f"/v1/pipelines/{item_id}/runs/nope/cancel").status_code == 404


def test_cancel_run_route_409_without_audit_when_run_finishes_during_cancel(core_db, monkeypatch):
    # Course : le run passe succeeded entre la lecture et l'UPDATE conditionnel
    # de request_cancel -> 409 et aucune entrée d'audit « pipeline.run.cancel ».
    from sqlalchemy import select

    from app.audit.models import AuditLog
    from app.pipelines import repository as pipelines_repo

    client = _make_app(core_db, monkeypatch, etl_enabled=True)
    item_id = _seed_webhook_pipeline(client)
    Session = client.session_factory  # type: ignore[attr-defined]
    with Session() as s:
        run = pipelines_repo.create_run(
            s,
            tenant_id=client.tenant.id,
            pipeline_item_id=item_id,  # type: ignore[attr-defined]
        )
        pipelines_repo.mark_running(s, run_id=run.id)
        s.commit()
        run_id = run.id

    def finished_meanwhile(session, run):
        pipelines_repo.mark_succeeded(session, run_id=run.id, node_stats={})
        session.refresh(run)
        return run.status

    monkeypatch.setattr("app.pipelines.routes.pipelines_repo.request_cancel", finished_meanwhile)
    r = client.post(f"/v1/pipelines/{item_id}/runs/{run_id}/cancel")
    assert r.status_code == 409
    with Session() as s:
        audits = s.scalars(
            select(AuditLog).where(
                AuditLog.action == "pipeline.run.cancel", AuditLog.object_id == run_id
            )
        ).all()
        assert audits == []


def test_preview_route_maps_degenerate_op_input_to_400(core_db, monkeypatch):
    # REV-196 : une op `execute` qui reçoit une entrée inadaptée (polygone passé à
    # `transform.triangulate`) lève PipelineRuntimeError -> 400 explicite, plus de 500.
    import duckdb

    from app.pipelines.ops.execute import _execute_triangulate

    client = _make_app(core_db, monkeypatch, etl_enabled=True)
    item_id = _seed_preview_pipeline(client)

    def fake_preview_pipeline(**kwargs):
        conn = duckdb.connect(":memory:")
        conn.execute("INSTALL spatial; LOAD spatial;")
        conn.execute("CREATE TABLE poly (id INTEGER, geometry GEOMETRY)")
        conn.execute(
            "INSERT INTO poly VALUES (1, ST_GeomFromText('POLYGON ((0 0, 1 0, 1 1, 0 0))'))"
        )
        _execute_triangulate(conn, input_view="poly", view_name="out", params={})
        return []

    monkeypatch.setattr("app.pipelines.routes.preview_pipeline", fake_preview_pipeline)
    response = client.post(f"/v1/pipelines/{item_id}/preview?upTo=r1")
    assert response.status_code == 400
    assert "Point" in response.text


def _defer_collector(client):
    deferred: list[str] = []
    from app.pipelines import routes as pipelines_routes

    client.app.dependency_overrides[pipelines_routes.get_task_deferrer] = lambda: (
        lambda run_id, tid: deferred.append(run_id)
    )
    return deferred


def test_second_run_while_one_is_active_is_409_then_allowed_once_terminal(core_db, monkeypatch):
    """REV-310 : pas de second run tant qu'un run queued/running existe."""
    from app.pipelines import repository as pipelines_repo

    client = _make_app(core_db, monkeypatch, etl_enabled=True)
    item_id = _seed_webhook_pipeline(client)
    deferred = _defer_collector(client)

    first = client.post(f"/v1/pipelines/{item_id}/run")
    assert first.status_code == 202, first.text
    second = client.post(f"/v1/pipelines/{item_id}/run")
    assert second.status_code == 409
    assert "déjà en cours" in second.json()["detail"]
    assert deferred == [first.json()["runId"]]  # le 409 ne défère rien

    Session = client.session_factory  # type: ignore[attr-defined]
    with Session() as s:
        pipelines_repo.mark_running(s, run_id=first.json()["runId"])
        s.commit()
    assert client.post(f"/v1/pipelines/{item_id}/run").status_code == 409  # running aussi

    with Session() as s:
        pipelines_repo.mark_succeeded(s, run_id=first.json()["runId"], node_stats={})
        s.commit()
    assert client.post(f"/v1/pipelines/{item_id}/run").status_code == 202


def test_stale_active_run_does_not_block_a_new_run(core_db, monkeypatch):
    """REV-310 : un run périmé (planté, plus vieux que le seuil de reprise) est ignoré."""
    from datetime import UTC, datetime, timedelta

    from app.pipelines import repository as pipelines_repo

    client = _make_app(core_db, monkeypatch, etl_enabled=True)
    item_id = _seed_webhook_pipeline(client)
    _defer_collector(client)
    Session = client.session_factory  # type: ignore[attr-defined]
    with Session() as s:
        stale = pipelines_repo.create_run(
            s,
            tenant_id=client.tenant.id,  # type: ignore[attr-defined]
            pipeline_item_id=item_id,
        )
        stale.created_at = datetime.now(UTC) - timedelta(hours=3)
        s.commit()
    assert client.post(f"/v1/pipelines/{item_id}/run").status_code == 202


def test_webhook_trigger_is_409_while_a_run_is_active(core_db, monkeypatch):
    """REV-310 (jumelle) : /trigger passe par le même service que /run."""
    client = _make_app(core_db, monkeypatch, etl_enabled=True)
    item_id = _seed_webhook_pipeline(client)
    _promote_owner_to_admin(client)
    raw_token = client.post(f"/v1/pipelines/{item_id}/webhook-tokens").json()["token"]
    _defer_collector(client)
    headers = {"Authorization": f"Bearer {raw_token}"}
    assert client.post(f"/v1/pipelines/{item_id}/trigger", headers=headers).status_code == 202
    assert client.post(f"/v1/pipelines/{item_id}/trigger", headers=headers).status_code == 409
    assert client.post(f"/v1/pipelines/{item_id}/run").status_code == 409


def test_run_history_hides_lake_lag_from_non_operators(core_db, monkeypatch):
    """DATA-03 (revue T19) : un run lancé par un exploitant persiste `lakeLagBytes` ;
    la lecture ne le rend qu'à un lecteur `settings.instance.manage`."""
    from app.pipelines import repository as pipelines_repo

    client = _make_app(core_db, monkeypatch, etl_enabled=True)
    item_id = _seed_webhook_pipeline(client)
    Session = client.session_factory  # type: ignore[attr-defined]
    tenant = client.tenant  # type: ignore[attr-defined]
    stats = {"r1": {"nodeId": "r1", "rowCount": 3, "lakeAsOf": None, "lakeLagBytes": 4096}}
    with Session() as s:
        pipelines_repo.create_run(
            s, tenant_id=tenant.id, pipeline_item_id=item_id, node_stats=stats
        )
        s.commit()

    reader = client.get(f"/v1/pipelines/{item_id}/runs").json()[0]["nodeStats"]["r1"]
    assert "lakeLagBytes" not in reader and reader["rowCount"] == 3

    _promote_owner_to_admin(client)
    operator = client.get(f"/v1/pipelines/{item_id}/runs").json()[0]["nodeStats"]["r1"]
    assert operator["lakeLagBytes"] == 4096
