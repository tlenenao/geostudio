# SPDX-License-Identifier: Apache-2.0
"""REV-410 (S17) : l'Administrateur dépublie un item publié par autrui (modération).

Portée volontairement étroite : la modération ne retire que la publication d'un item
DÉJÀ publié (donc déjà lisible de tous). Elle ne donne ni la lecture des items privés
d'autrui (D13), ni leur modification, ni leur suppression."""

from sqlalchemy import select

from app import db
from app.audit.models import AuditLog
from app.items.models import Item
from app.roles.privileges import BUILT_IN_ROLE_PRIVILEGES, Privilege
from tests.test_items_permissions import env  # noqa: F401
from tests.test_items_publish_privilege import _give_custom_role

MODERATE = Privilege.ADMIN_ITEMS_MODERATE.value
H = {"If-Match": "*"}


def test_moderation_privilege_belongs_to_admin_only():
    assert MODERATE in BUILT_IN_ROLE_PRIVILEGES["admin"]
    for slug in ("creator", "analyst", "reader"):
        assert MODERATE not in BUILT_IN_ROLE_PRIVILEGES[slug]


def test_moderator_unpublishes_an_item_published_by_someone_else(env):  # noqa: F811
    mod = _give_custom_role(env, env["stranger"], [MODERATE])
    r = env["as_user"](mod).patch("/v1/items/pub", json={"isPublished": False}, headers=H)
    assert r.status_code == 200, r.text
    with db.request_scoped_session(env["session_factory"]) as s:
        assert s.get(Item, "pub").is_published is False
        audit = s.scalars(
            select(AuditLog).where(AuditLog.object_id == "pub", AuditLog.actor_id == mod.id)
        ).one()
        assert audit.action == "item.unpublish" and audit.payload == {"moderation": True}


def test_moderation_is_limited_to_unpublishing(env):  # noqa: F811
    client = env["as_user"](_give_custom_role(env, env["stranger"], [MODERATE]))
    # Toute autre modification d'un item publié d'autrui reste refusée.
    for body in ({"title": "x"}, {"isPublished": False, "title": "x"}):
        assert client.patch("/v1/items/pub", json=body, headers=H).status_code == 403
    assert client.delete("/v1/items/pub").status_code == 403
    # Un item privé d'autrui reste invisible (D13 : pas de lecture par modération).
    assert client.get("/v1/items/shared").status_code == 404
    r = client.patch("/v1/items/shared", json={"isPublished": False}, headers=H)
    assert r.status_code == 404


def test_moderation_never_applies_to_an_unpublished_item(env):  # noqa: F811
    # Lecteur de l'item (rôle viewer) + privilège : pas de « modération » d'un item non publié.
    client = env["as_user"](_give_custom_role(env, env["viewer"], [MODERATE]))
    r = client.patch("/v1/items/shared", json={"isPublished": False}, headers=H)
    assert r.status_code == 403


def test_without_the_privilege_unpublishing_someone_elses_item_is_refused(env):  # noqa: F811
    client = env["as_user"](_give_custom_role(env, env["stranger"], [Privilege.MAPS_MANAGE.value]))
    r = client.patch("/v1/items/pub", json={"isPublished": False}, headers=H)
    assert r.status_code == 403
