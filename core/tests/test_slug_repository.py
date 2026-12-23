# SPDX-License-Identifier: Apache-2.0
"""Résolution de slug côté repository (`create_item`, `slug_exists`,
`ensure_unique_slug`) — logique pure de sélection SQL, testée sur SQLite
(cf. task-2-report.md §Déviation pour la justification : ces 5 tests
n'exercent jamais l'index unique partiel Postgres, seulement le chemin
Python de résolution)."""

import pytest

from app.items import repository as repo
from app.items.slug import InvalidSlugError, SlugCollisionError
from tests import factories


@pytest.fixture()
def tenant_and_user(session):
    return factories.tenant_and_user(session, sub="sub-1")


def test_create_site_genere_slug_depuis_titre(session, tenant_and_user):
    tenant, user = tenant_and_user
    item = repo.create_item(
        session,
        tenant_id=tenant.id,
        owner_id=user.id,
        resource_type="site",
        title="Mon Portail",
    )
    assert item.slug == "mon-portail"


def test_create_site_collision_implicite_suffixe(session, tenant_and_user):
    tenant, user = tenant_and_user
    a = repo.create_item(
        session,
        tenant_id=tenant.id,
        owner_id=user.id,
        resource_type="site",
        title="Portail",
    )
    b = repo.create_item(
        session,
        tenant_id=tenant.id,
        owner_id=user.id,
        resource_type="site",
        title="Portail",
    )
    assert a.slug == "portail"
    assert b.slug == "portail-2"


def test_create_site_slug_fourni_collision_leve(session, tenant_and_user):
    tenant, user = tenant_and_user
    repo.create_item(
        session,
        tenant_id=tenant.id,
        owner_id=user.id,
        resource_type="site",
        title="X",
        slug="pris",
    )
    with pytest.raises(SlugCollisionError):
        repo.create_item(
            session,
            tenant_id=tenant.id,
            owner_id=user.id,
            resource_type="site",
            title="Y",
            slug="pris",
        )


def test_create_site_slug_fourni_invalide_leve(session, tenant_and_user):
    tenant, user = tenant_and_user
    with pytest.raises(InvalidSlugError):
        repo.create_item(
            session,
            tenant_id=tenant.id,
            owner_id=user.id,
            resource_type="site",
            title="Y",
            slug="Pas Valide",
        )


def test_create_non_site_slug_reste_null(session, tenant_and_user):
    tenant, user = tenant_and_user
    item = repo.create_item(
        session,
        tenant_id=tenant.id,
        owner_id=user.id,
        resource_type="app",
        title="Appli",
    )
    assert item.slug is None
