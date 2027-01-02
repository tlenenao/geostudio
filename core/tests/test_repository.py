# SPDX-License-Identifier: Apache-2.0

from app.configs import repository as repo
from app.configs.schemas import BuilderConfig
from app.items.models import Item
from app.tenants.models import Tenant
from app.tenants.repository import get_or_create_default_tenant
from app.users.repository import get_or_create_user


def _config(kind: str = "app", widget: str = "map") -> BuilderConfig:
    return BuilderConfig.model_validate(
        {
            "kind": kind,
            "layout": {
                "type": "grid",
                "items": [{"widget": widget, "x": 0, "y": 0, "w": 4, "h": 4}],
            },
        }
    )


def _make_item(session, item_id: str) -> str:
    # Config.item_id is now a real, non-null FK to items.id (Step 6): tests
    # that create a Config must first insert a matching Item row, or SQLite's
    # now-enforced FK (Step 5) raises IntegrityError on the Config insert.
    tenant = get_or_create_default_tenant(session)
    user = get_or_create_user(
        session,
        tenant_id=tenant.id,
        oidc_sub="sub-1",
        username="alice",
        email=None,
        first_name="",
        last_name="",
    )
    session.add(
        Item(
            id=item_id,
            tenant_id=tenant.id,
            owner_id=user.id,
            resource_type="app",
            title="placeholder",
        )
    )
    session.commit()
    return tenant.id


def test_create_then_get(session):
    tenant_id = _make_item(session, "item-1")
    created = repo.create_config(session, _config(), item_id="item-1", tenant_id=tenant_id)
    assert created.version == 1
    assert created.itemId == "item-1"

    loaded = repo.get_config(session, created.id)
    assert loaded is not None
    assert loaded.config.kind == "app"
    assert loaded.config.layout.items[0].widget == "map"


def test_get_missing_returns_none(session):
    assert repo.get_config(session, "nope") is None


def test_update_creates_new_revision(session):
    tenant_id = _make_item(session, "item-1")
    created = repo.create_config(
        session, _config(widget="map"), item_id="item-1", tenant_id=tenant_id
    )
    updated = repo.update_config(session, created.id, _config(widget="table"), tenant_id=tenant_id)
    assert updated is not None
    assert updated.version == 2
    assert updated.config.layout.items[0].widget == "table"

    revisions = repo.list_revisions(session, created.id)
    assert [r.version for r in revisions] == [1, 2]


def test_update_missing_returns_none(session):
    assert repo.update_config(session, "nope", _config(), tenant_id="default") is None


def test_rollback_restores_old_revision_as_new(session):
    tenant_id = _make_item(session, "item-1")
    created = repo.create_config(
        session, _config(widget="map"), item_id="item-1", tenant_id=tenant_id
    )
    repo.update_config(session, created.id, _config(widget="table"), tenant_id=tenant_id)

    rolled = repo.rollback_config(session, created.id, version=1, tenant_id=tenant_id)
    assert rolled is not None
    assert rolled.version == 3
    assert rolled.config.layout.items[0].widget == "map"
    assert [r.version for r in repo.list_revisions(session, created.id)] == [1, 2, 3]


def test_rollback_missing_version_returns_none(session):
    tenant_id = _make_item(session, "item-1")
    created = repo.create_config(session, _config(), item_id="item-1", tenant_id=tenant_id)
    assert repo.rollback_config(session, created.id, version=99, tenant_id=tenant_id) is None


def test_delete_config_removes_config_and_revisions(session):
    tenant_id = _make_item(session, "item-1")
    created = repo.create_config(
        session, _config(widget="map"), item_id="item-1", tenant_id=tenant_id
    )
    repo.update_config(session, created.id, _config(widget="table"), tenant_id=tenant_id)

    assert repo.delete_config(session, created.id) is True
    assert repo.get_config(session, created.id) is None
    assert repo.list_revisions(session, created.id) == []


def test_delete_missing_config_returns_false(session):
    assert repo.delete_config(session, "nope") is False


def test_get_config_by_item_returns_latest(session):
    tenant_id = _make_item(session, "item-7")
    created = repo.create_config(
        session, _config(widget="map"), item_id="item-7", tenant_id=tenant_id
    )
    repo.update_config(session, created.id, _config(widget="table"), tenant_id=tenant_id)
    found = repo.get_config_by_item(session, "item-7")
    assert found is not None
    assert found.id == created.id
    assert found.itemId == "item-7"
    assert found.config.layout.items[0].widget == "table"


def test_get_config_by_item_missing_returns_none(session):
    assert repo.get_config_by_item(session, "nope") is None


def test_list_configs_by_kind_returns_matching_kind_only(session):
    tenant_id = _make_item(session, "item-app")
    repo.create_config(session, _config(kind="app"), item_id="item-app", tenant_id=tenant_id)
    session.add(
        Item(
            id="item-pipe",
            tenant_id=tenant_id,
            owner_id=session.execute(
                __import__("sqlalchemy").select(Item.owner_id).where(Item.id == "item-app")
            ).scalar_one(),
            resource_type="pipeline",
            title="placeholder",
        )
    )
    session.commit()
    pipeline_config = BuilderConfig.model_validate(
        {
            "kind": "pipeline",
            "pipeline": {
                "nodes": [
                    {
                        "id": "r1",
                        "kind": "reader",
                        "op": "reader.collection",
                        "params": {"collectionId": "villes"},
                    },
                    {
                        "id": "w1",
                        "kind": "writer",
                        "op": "writer.collection",
                        "params": {"collectionId": "villes_propres"},
                    },
                ],
                "edges": [{"id": "e1", "from": "r1", "to": "w1"}],
            },
        }
    )
    repo.create_config(session, pipeline_config, item_id="item-pipe", tenant_id=tenant_id)

    results = repo.list_configs_by_kind(session, kind="pipeline")
    assert [item_id for item_id, _, _ in results] == ["item-pipe"]
    assert results[0][1] == tenant_id
    assert results[0][2].kind == "pipeline"


def test_list_configs_by_kind_returns_empty_when_none_match(session):
    assert repo.list_configs_by_kind(session, kind="pipeline") == []


def test_list_configs_by_kind_returns_latest_revision(session):
    tenant_id = _make_item(session, "item-1")
    created = repo.create_config(
        session, _config(widget="map"), item_id="item-1", tenant_id=tenant_id
    )
    repo.update_config(session, created.id, _config(widget="table"), tenant_id=tenant_id)

    results = repo.list_configs_by_kind(session, kind="app")
    assert len(results) == 1
    assert results[0][2].layout.items[0].widget == "table"


def test_list_configs_by_kind_skips_one_unvalidatable_config(session, caplog):
    # Une config "pipeline" corrompue (JSON stocké ne validant plus contre
    # BuilderConfig, ex. édition manuelle en base ou durcissement de schéma)
    # ne doit pas faire planter tout le balayage cross-tenant : elle est
    # journalisée et ignorée, les autres configs valides sont retournées.
    tenant_id = _make_item(session, "item-good")
    repo.create_config(
        session,
        BuilderConfig.model_validate(
            {
                "kind": "pipeline",
                "pipeline": {
                    "nodes": [
                        {
                            "id": "r1",
                            "kind": "reader",
                            "op": "reader.collection",
                            "params": {"collectionId": "villes"},
                        },
                        {
                            "id": "w1",
                            "kind": "writer",
                            "op": "writer.collection",
                            "params": {"collectionId": "villes_propres"},
                        },
                    ],
                    "edges": [{"id": "e1", "from": "r1", "to": "w1"}],
                },
            }
        ),
        item_id="item-good",
        tenant_id=tenant_id,
    )

    session.add(
        Item(
            id="item-bad",
            tenant_id=tenant_id,
            owner_id=session.execute(
                __import__("sqlalchemy").select(Item.owner_id).where(Item.id == "item-good")
            ).scalar_one(),
            resource_type="pipeline",
            title="placeholder",
        )
    )
    session.commit()
    bad_created = repo.create_config(
        session,
        BuilderConfig.model_validate(
            {
                "kind": "pipeline",
                "pipeline": {
                    "nodes": [
                        {
                            "id": "r1",
                            "kind": "reader",
                            "op": "reader.collection",
                            "params": {"collectionId": "villes"},
                        },
                        {
                            "id": "w1",
                            "kind": "writer",
                            "op": "writer.collection",
                            "params": {"collectionId": "villes_propres"},
                        },
                    ],
                    "edges": [{"id": "e1", "from": "r1", "to": "w1"}],
                },
            }
        ),
        item_id="item-bad",
        tenant_id=tenant_id,
    )
    # Corruption directe de la révision stockée : un dict qui ne valide plus
    # contre BuilderConfig (kind="pipeline" mais champ "pipeline" invalide).
    from app.configs.models import ConfigRevision

    stored = session.scalars(
        __import__("sqlalchemy")
        .select(ConfigRevision)
        .where(ConfigRevision.config_id == bad_created.id)
    ).one()
    stored.data = {"kind": "pipeline", "pipeline": "not-a-valid-shape"}
    session.commit()

    with caplog.at_level("WARNING"):
        results = repo.list_configs_by_kind(session, kind="pipeline")

    assert [item_id for item_id, _, _ in results] == ["item-good"]
    assert any("item-bad" in message for message in caplog.messages)


def _make_item_for_tenant(session, item_id: str, tenant_id: str, *, oidc_sub: str) -> None:
    user = get_or_create_user(
        session,
        tenant_id=tenant_id,
        oidc_sub=oidc_sub,
        username=oidc_sub,
        email=None,
        first_name="",
        last_name="",
    )
    session.add(
        Item(
            id=item_id,
            tenant_id=tenant_id,
            owner_id=user.id,
            resource_type="app",
            title="placeholder",
        )
    )
    session.commit()


def test_list_configs_by_kind_and_tenant_excludes_other_tenants(session):
    # SP-16b Task 10 fix: this variant must never load another tenant's
    # rows at all (unlike list_configs_by_kind, which is cross-tenant by
    # design and reserved for system sweeps).
    tenant_a = get_or_create_default_tenant(session)
    tenant_b = Tenant(id="tenant-b", slug="tenant-b", name="Tenant B")
    session.add(tenant_b)
    session.commit()

    _make_item_for_tenant(session, "item-a", tenant_a.id, oidc_sub="user-a")
    _make_item_for_tenant(session, "item-b", tenant_b.id, oidc_sub="user-b")
    repo.create_config(session, _config(kind="app"), item_id="item-a", tenant_id=tenant_a.id)
    repo.create_config(session, _config(kind="app"), item_id="item-b", tenant_id=tenant_b.id)

    results_a = repo.list_configs_by_kind_and_tenant(session, kind="app", tenant_id=tenant_a.id)
    results_b = repo.list_configs_by_kind_and_tenant(session, kind="app", tenant_id=tenant_b.id)

    assert [item_id for item_id, _ in results_a] == ["item-a"]
    assert [item_id for item_id, _ in results_b] == ["item-b"]


def test_list_configs_by_kind_and_tenant_returns_empty_when_none_match(session):
    tenant = get_or_create_default_tenant(session)
    assert repo.list_configs_by_kind_and_tenant(session, kind="pipeline", tenant_id=tenant.id) == []


def test_list_configs_by_kind_and_tenant_skips_one_unvalidatable_config(session, caplog):
    tenant = get_or_create_default_tenant(session)
    _make_item_for_tenant(session, "item-good", tenant.id, oidc_sub="sub-good")
    repo.create_config(session, _config(kind="app"), item_id="item-good", tenant_id=tenant.id)

    _make_item_for_tenant(session, "item-bad", tenant.id, oidc_sub="sub-bad")
    bad_created = repo.create_config(
        session, _config(kind="app"), item_id="item-bad", tenant_id=tenant.id
    )
    from app.configs.models import ConfigRevision

    stored = session.scalars(
        __import__("sqlalchemy")
        .select(ConfigRevision)
        .where(ConfigRevision.config_id == bad_created.id)
    ).one()
    stored.data = {"kind": "pipeline", "pipeline": "not-a-valid-shape"}
    session.commit()

    with caplog.at_level("WARNING"):
        results = repo.list_configs_by_kind_and_tenant(session, kind="app", tenant_id=tenant.id)

    assert [item_id for item_id, _ in results] == ["item-good"]
    assert any("item-bad" in message for message in caplog.messages)


def _store_legacy_revision(session, created) -> None:
    """Révision écrite par la 0.2 : clé `version`, pas de `schemaVersion`."""
    from app.configs.models import Config, ConfigRevision

    record = session.get(Config, created.id)
    record.current_version += 1
    session.add(
        ConfigRevision(
            tenant_id=record.tenant_id,
            config_id=created.id,
            version=record.current_version,
            data={"version": 1, **_config(widget="table").model_dump(exclude={"schemaVersion"})},
        )
    )
    session.flush()


def test_stored_legacy_revision_is_upgraded_on_read_and_rollback(session):
    # GEO-04 : relecture et rollback d'une révision 0.2 passent par le migrateur ; le rollback
    # réécrit la révision N+1 au format courant (jamais une copie brute de la forme 0.2).
    from app.configs.models import ConfigRevision

    tenant_id = _make_item(session, "item-1")
    created = repo.create_config(session, _config(), item_id="item-1", tenant_id=tenant_id)
    _store_legacy_revision(session, created)

    loaded = repo.get_config(session, created.id)
    assert loaded.config.schemaVersion == 2
    assert repo.get_revision_config(session, created.id, 2).schemaVersion == 2

    repo.update_config(session, created.id, _config(widget="map"), tenant_id=tenant_id)
    rolled = repo.rollback_config(session, created.id, version=2, tenant_id=tenant_id)
    assert rolled.config.schemaVersion == 2
    stored = session.query(ConfigRevision).filter_by(config_id=created.id, version=4).one().data
    assert stored["schemaVersion"] == 2
    assert "version" not in stored


def test_latest_revision_and_revision_list_do_not_load_history():
    """#461 : lecture courante bornée à 1 révision, liste sans colonne data."""

    class _Result:
        def all(self):
            return []

    class _Session:
        def __init__(self):
            self.statements = []

        def scalar(self, stmt):
            self.statements.append(stmt)
            return None

        def scalars(self, stmt):
            self.statements.append(stmt)
            return _Result()

        def execute(self, stmt):
            self.statements.append(stmt)
            return _Result()

    session = _Session()
    assert repo._latest_revision(session, "cfg-1") is None
    latest_sql = str(session.statements[-1].compile(compile_kwargs={"literal_binds": True}))
    assert "LIMIT 1" in latest_sql

    assert repo.list_revisions(session, "cfg-1") == []
    list_sql = str(session.statements[-1].compile(compile_kwargs={"literal_binds": True}))
    assert "config_revisions.data" not in list_sql
