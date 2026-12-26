# SPDX-License-Identifier: Apache-2.0
"""Usine unique des données de test (T08).

Toute fabrication répétée de session, locataire, utilisateur ou item passe par ici
plutôt que par un helper recopié dans chaque fichier. `test_test_factories.py` refuse
toute nouvelle fonction dupliquée à l'identique entre fichiers de test.
"""

from sqlalchemy.orm import Session, sessionmaker

from app.db import init_db, make_engine, make_session_factory
from app.items import repository as items_repo
from app.tenants.models import Tenant
from app.tenants.repository import get_or_create_default_tenant
from app.users.models import User
from app.users.repository import get_or_create_user

# Identité que CORE_AUTH_MODE=mock résout toujours (app/auth/dependency.py) : un item
# possédé par cet utilisateur est « à moi » pour les requêtes HTTP du test.
MOCK_SUB = "mock-sub"


def session_factory(db_url: str) -> sessionmaker[Session]:
    """Schéma créé, fabrique de sessions liée à `db_url` (`core_db` dispose le moteur)."""
    engine = make_engine(db_url)
    init_db(engine)
    return make_session_factory(engine)


def tenant(session: Session, *, commit: bool = False) -> Tenant:
    t = get_or_create_default_tenant(session)
    if commit:
        session.commit()
    return t


def user(
    session: Session,
    *,
    tenant_id: str,
    sub: str = "a",
    username: str | None = None,
    email: str | None = None,
    first_name: str = "",
    last_name: str = "",
    commit: bool = False,
) -> User:
    u = get_or_create_user(
        session,
        tenant_id=tenant_id,
        oidc_sub=sub,
        username=username or sub,
        email=email,
        first_name=first_name,
        last_name=last_name,
    )
    if commit:
        session.commit()
    return u


def mock_user(session: Session, *, tenant_id: str, commit: bool = False) -> User:
    """L'utilisateur que le mode d'authentification mock fait agir."""
    return user(
        session,
        tenant_id=tenant_id,
        sub=MOCK_SUB,
        username="mockuser",
        first_name="Mock",
        last_name="User",
        commit=commit,
    )


def tenant_and_user(
    session: Session, *, sub: str = "a", username: str = "alice", commit: bool = False
) -> tuple[Tenant, User]:
    t = tenant(session)
    return t, user(session, tenant_id=t.id, sub=sub, username=username, commit=commit)


def seed_item(
    Session_: sessionmaker[Session],
    *,
    tenant_id: str,
    owner_id: str,
    resource_type: str = "app",
    title: str = "Item",
) -> str:
    """Item commité dans sa propre session ; renvoie son id."""
    with Session_() as s:
        item = items_repo.create_item(
            s, tenant_id=tenant_id, owner_id=owner_id, resource_type=resource_type, title=title
        )
        s.commit()
        return item.id


def act_as(app, user: User) -> None:
    """Requêtes HTTP du `TestClient` authentifiées comme `user` (surcharge de get_current_user)."""
    from app.auth.dependency import get_current_user

    app.dependency_overrides[get_current_user] = lambda: user


def point_wkt(p) -> str:
    return f"POINT({p[0]!r} {p[1]!r})"
