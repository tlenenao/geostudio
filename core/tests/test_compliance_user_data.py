# SPDX-License-Identifier: Apache-2.0
"""Z01 (REV-272) : effacement et dossier d'accès couvrent toute donnée liée à un utilisateur."""

import re

import pytest

from app.compliance import user_data
from app.compliance.export import export_user_data
from app.compliance.service import anonymize_user
from app.db import Base, core_table_names, init_db, make_engine, make_session_factory
from app.notifications.models import NotificationPreference
from app.tenants.repository import get_or_create_default_tenant
from app.users.models import User
from app.users.repository import get_or_create_user

# Colonnes sans clé étrangère (choix assumé : l'acteur survit à l'effacement) reconnues au nom ;
# tout suffixe `_by` (moderated_by, loaded_by…) désigne un acteur.
_USER_COLUMN_NAME = re.compile(
    r"^(user_id|actor_id|owner_id|requested_by_user_id|recipient_user_id|\w+_by)$"
)


def _discovered_user_references() -> set[str]:
    core_table_names()
    found = set()
    for table in Base.metadata.tables.values():
        if table.name == "users":
            continue
        for col in table.columns:
            fk = any(f.target_fullname == "users.id" for f in col.foreign_keys)
            if fk or _USER_COLUMN_NAME.match(col.name):
                found.add(f"{table.name}.{col.name}")
    return found


def test_every_user_reference_has_an_erasure_decision():
    assert _discovered_user_references() == set(user_data.USER_REFERENCES)
    assert user_data.DEDICATED_EXPORT <= set(user_data.USER_REFERENCES)


@pytest.fixture()
def env(core_db):
    engine = make_engine(core_db)
    init_db(engine)
    Session = make_session_factory(engine)
    with Session() as s:
        tenant = get_or_create_default_tenant(s)
        get_or_create_user(
            s,
            tenant_id=tenant.id,
            oidc_sub="admin",
            username="admin",
            email=None,
            first_name="",
            last_name="",
            bootstrap_admin=True,
        )
        alice = get_or_create_user(
            s,
            tenant_id=tenant.id,
            oidc_sub="alice",
            username="alice",
            email="alice@example.org",
            first_name="Alice",
            last_name="Martin",
            locale="fr",
        )
        alice.timezone = "Europe/Paris"
        s.add(NotificationPreference(user_id=alice.id, tenant_id=tenant.id, value="none"))
        s.commit()
        ids = (tenant.id, alice.id)
    yield Session, ids
    engine.dispose()


def test_export_covers_profile_settings_and_generic_records(env):
    Session, (tenant_id, alice) = env
    with Session() as s:
        dossier = export_user_data(s, tenant_id=tenant_id, user_id=alice)
    assert dossier["profile"]["locale"] == "fr"
    assert dossier["profile"]["timezone"] == "Europe/Paris"
    assert dossier["records"]["notification_preferences.user_id"] == [{"value": "none"}]
    for rows in dossier["records"].values():
        for row in rows:
            assert set(row) <= set(user_data._RECORD_COLUMNS)  # jamais un jeton ni un secret


def test_erasure_completes_the_tombstone(env):
    Session, (tenant_id, alice) = env
    with Session() as s:
        anonymize_user(s, tenant_id=tenant_id, user_id=alice)
        s.commit()
    with Session() as s:
        user = s.get(User, alice)
        assert user.locale is None and user.timezone is None
        assert s.get(NotificationPreference, alice) is None
        dossier = export_user_data(s, tenant_id=tenant_id, user_id=alice)
        deleted = {r for r, d in user_data.USER_REFERENCES.items() if d == user_data.DELETE}
        assert not deleted & set(dossier["records"])
