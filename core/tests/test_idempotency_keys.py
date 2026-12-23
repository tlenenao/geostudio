# SPDX-License-Identifier: Apache-2.0
"""Z04 : rétention des clés d'idempotence REST."""

from datetime import UTC, datetime, timedelta

from app import idempotency
from app.db import init_db, make_engine, make_session_factory
from app.tenants.repository import get_or_create_default_tenant


def test_purge_expired_drops_only_old_keys(core_db):
    engine = make_engine(core_db)
    init_db(engine)
    with make_session_factory(engine)() as s:
        tenant = get_or_create_default_tenant(s)
        old, _ = idempotency.begin(
            s, tenant_id=tenant.id, actor_id="u", scope="t", raw_key="key-old-1", request={}
        )
        new, _ = idempotency.begin(
            s, tenant_id=tenant.id, actor_id="u", scope="t", raw_key="key-new-1", request={}
        )
        assert old is not None and new is not None
        old.created_at = datetime.now(UTC).replace(tzinfo=None) - timedelta(days=31)
        s.flush()
        assert idempotency.purge_expired(s) == 1
        (kept,) = s.query(idempotency.IdempotencyKey).all()
        assert kept.key == "key-new-1"
