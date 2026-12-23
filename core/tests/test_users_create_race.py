# SPDX-License-Identifier: Apache-2.0
import threading

from sqlalchemy import select

from app.db import init_db, make_engine, make_session_factory
from app.sharing.claim_sync import apply_from_token_claims
from app.tenants.repository import get_or_create_default_tenant
from app.users import repository as repo
from app.users.models import User

KW = dict(username="alice", email=None, first_name="A", last_name="B")


def test_concurrent_first_login_returns_existing_user(core_db, monkeypatch):
    """Course TOCTOU : un autre login a committé le même sub entre notre SELECT
    et notre INSERT -> on relit l'existant, sans InvalidRequestError (500 vu en CI)."""
    engine = make_engine(core_db)
    init_db(engine)
    with make_session_factory(engine)() as s:
        tenant = get_or_create_default_tenant(s)
        winner = repo.get_or_create_user(s, tenant_id=tenant.id, oidc_sub="sub-1", **KW)
        calls = {"n": 0}
        real = s.scalar

        def blind_first_lookup(stmt, *a, **k):
            if "FROM users" in str(stmt) and calls["n"] == 0:
                calls["n"] += 1
                return None  # le SELECT initial ne voit pas le gagnant
            return real(stmt, *a, **k)

        monkeypatch.setattr(s, "scalar", blind_first_lookup)
        loser = repo.get_or_create_user(s, tenant_id=tenant.id, oidc_sub="sub-1", **KW)
        assert loser.id == winner.id
        assert len(s.scalars(select(User)).all()) == 1
    engine.dispose()


def test_real_concurrent_first_logins_never_raise(core_db):
    """REV-413 : vraies requêtes concurrentes (threads, sessions et transactions distinctes)
    sur une base vierge (tenant, rôles et utilisateurs créés par la course elle-même) ;
    aucune ne lève, une seule ligne par sub."""
    engine = make_engine(core_db)
    init_db(engine)
    factory = make_session_factory(engine)
    n = 8
    errors: list[BaseException] = []
    for round_ in range(5):
        barrier = threading.Barrier(n)

        def login(i: int, round_: int = round_, barrier: threading.Barrier = barrier) -> None:
            try:
                barrier.wait()
                with factory() as s, s.begin():
                    tenant = get_or_create_default_tenant(s)
                    user = repo.get_or_create_user(
                        s, tenant_id=tenant.id, oidc_sub=f"sub-{round_}-{i % 2}", **KW
                    )
                    apply_from_token_claims(s, tenant_id=tenant.id, user_id=user.id, claims={})
            except BaseException as exc:  # noqa: BLE001 - remonté par l'assertion
                errors.append(exc)

        threads = [threading.Thread(target=login, args=(i,)) for i in range(n)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
    assert errors == []
    with factory() as s:
        assert len(s.scalars(select(User)).all()) == 10
    engine.dispose()
