# SPDX-License-Identifier: Apache-2.0
import hashlib
import uuid

from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db import retry_on_sqlite_row_corruption
from app.error_codes import ErrorCode
from app.errors import ApiError
from app.i18n_core import normalize_locale
from app.quotas.service import check_quota_or_raise
from app.roles.repository import ensure_built_in_roles
from app.settings import get_settings
from app.users.models import User


def erased_sub(oidc_sub: str) -> str:
    """Tombstone déterministe (j08-001) : le sub effacé devient le hachage du
    sub d'origine, que get_or_create_user recalcule pour refuser la recréation
    du compte au prochain jeton valide (le sub Keycloak est un UUID aléatoire :
    pas de remontée possible, pas de colonne ni de migration dédiée)."""
    return "erased:" + hashlib.sha256(oidc_sub.encode()).hexdigest()


DEFAULT_ROLE_CHOICES = ("reader", "analyst", "creator")


def default_role_slug() -> str:
    """SEC-06/D3 : rôle prédéfini d'un compte créé à sa première connexion, hors bootstraps
    CORE_ADMIN_SUBS/CORE_ANALYST_SUBS. Lecteur par défaut ; jamais admin (un IdP fédéré
    donnerait l'administration à tout agent)."""
    slug = get_settings().core_default_role.strip() or "reader"
    if slug not in DEFAULT_ROLE_CHOICES:
        choices = ", ".join(DEFAULT_ROLE_CHOICES)
        raise RuntimeError(f"CORE_DEFAULT_ROLE={slug!r} invalide : attendu l'un de {choices}")
    return slug


def get_or_create_user(
    session: Session,
    *,
    tenant_id: str,
    oidc_sub: str,
    username: str,
    email: str | None,
    first_name: str,
    last_name: str,
    bootstrap_admin: bool = False,
    bootstrap_analyst: bool = False,
    locale: str | None = None,
) -> User:
    roles = ensure_built_in_roles(session, tenant_id=tenant_id)
    user = retry_on_sqlite_row_corruption(
        lambda: session.scalar(
            select(User).where(User.tenant_id == tenant_id, User.oidc_sub == oidc_sub)
        )
    )
    just_created = False
    if user is None:
        tombstone = session.scalar(
            select(User.id).where(
                User.tenant_id == tenant_id, User.oidc_sub == erased_sub(oidc_sub)
            )
        )
        if tombstone is not None:
            raise ApiError(
                403, ErrorCode.THIS_ACCOUNT_HAS_BEEN_ERASED, "this account has been erased"
            )
        if bootstrap_admin:
            initial_role = roles["admin"]
        elif bootstrap_analyst:
            initial_role = roles["analyst"]
        else:
            initial_role = roles[default_role_slug()]
        check_quota_or_raise(session, tenant_id=tenant_id, kind="users")  # AUD-098
        new_user = User(
            id=uuid.uuid4().hex,
            tenant_id=tenant_id,
            oidc_sub=oidc_sub,
            username=username,
            email=email,
            first_name=first_name,
            last_name=last_name,
            role_id=initial_role.id,
            is_admin=(initial_role.slug == "admin"),
            locale=normalize_locale(locale),  # AUD-115 : claim OIDC, à la création seulement
        )
        try:
            # Même course TOCTOU que get_or_create_default_tenant/
            # ensure_built_in_roles (voir leurs commentaires) : deux requêtes
            # concurrentes pour le même utilisateur tout juste vu la première
            # fois peuvent toutes deux lire « aucun utilisateur » avant que
            # l'une n'ait committé le sien — uq_users_tenant_oidc_sub.
            with session.begin_nested():
                session.add(new_user)
                session.flush()
            user = new_user
            just_created = True
        except IntegrityError:
            # Le rollback du savepoint a déjà expulsé new_user de la session
            # (InvalidRequestError « not present in this Session » sinon).
            if new_user in session:
                session.expunge(new_user)
            user = retry_on_sqlite_row_corruption(
                lambda: session.scalar(
                    select(User).where(User.tenant_id == tenant_id, User.oidc_sub == oidc_sub)
                )
            )
            if user is None:
                raise
    if not just_created:
        if user.disabled_at is not None:  # SEC-05 : aussi l'identité MCP (même fonction)
            raise ApiError(403, ErrorCode.THIS_ACCOUNT_IS_DISABLED, "this account is disabled")
        user.username = username
        user.email = email
        user.first_name = first_name
        user.last_name = last_name
        if bootstrap_admin and user.role_id != roles["admin"].id:
            # Promotion par env uniquement — la rétrogradation passe par
            # set_user_role() (retirer un sub de CORE_ADMIN_SUBS ne doit pas
            # destituer silencieusement).
            user.role_id = roles["admin"].id
            user.is_admin = True
        elif bootstrap_analyst and user.role_id in (roles["creator"].id, roles["reader"].id):
            # Miroir de bootstrap_admin — ne promeut que depuis un rôle
            # prédéfini non-privilégié (creator/reader). Ne touche JAMAIS un
            # rôle sur mesure : un tel rôle peut porter des privilèges
            # qu'une rétrogradation silencieuse briserait, y compris
            # l'anti-lockout (ce chemin d'écriture ne passe par aucun des
            # deux gardes anti-lockout HTTP). "admin" est déjà exclu par la
            # construction du elif.
            user.role_id = roles["analyst"].id
    session.flush()
    # Même artefact de curseur partagé que les lectures ci-dessus (harnais SQLite en mémoire).
    retry_on_sqlite_row_corruption(lambda: session.refresh(user))
    return user


def set_user_role(
    session: Session, *, tenant_id: str, user_id: str, role_id: str, role_slug: str
) -> User | None:
    user = session.scalar(select(User).where(User.tenant_id == tenant_id, User.id == user_id))
    if user is None:
        return None
    user.role_id = role_id
    user.is_admin = role_slug == "admin"
    session.flush()
    return user


_USER_SORTS = {"username": User.username, "email": User.email, "createdAt": User.created_at}


def search_directory(session: Session, *, tenant_id: str, q: str, limit: int = 20) -> list[User]:
    """Annuaire minimal pour l'ajout de membre (j13-005) : utilisateurs actifs
    du tenant dont le nom ou l'e-mail contient `q` (littéralement)."""
    like = "%" + q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
    return list(
        session.scalars(
            select(User)
            .where(
                User.tenant_id == tenant_id,
                User.erased_at.is_(None),
                or_(
                    User.username.ilike(like, escape="\\"),
                    User.email.ilike(like, escape="\\"),
                ),
            )
            .order_by(User.username)
            .limit(limit)
        ).all()
    )


def list_users(
    session: Session,
    *,
    tenant_id: str,
    page: int,
    page_size: int,
    q: str | None = None,
    role_id: str | None = None,
    sort: str = "username",
    desc: bool = False,
) -> tuple[list[User], int]:
    base = select(User).where(User.tenant_id == tenant_id)
    if q:
        # j08-014 : % _ et \ recherchés littéralement, pas comme jokers.
        like = q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        base = base.where(User.username.ilike(f"%{like}%", escape="\\"))
    if role_id:
        base = base.where(User.role_id == role_id)
    total = session.scalar(select(func.count()).select_from(base.subquery()))
    column = _USER_SORTS[sort]
    order = [column.desc() if desc else column.asc(), User.id]
    users = list(
        session.scalars(base.order_by(*order).offset((page - 1) * page_size).limit(page_size)).all()
    )
    return users, total


def user_timezone(session: Session, user_id: str | None) -> str | None:
    """Fuseau IANA enregistré d'un utilisateur (AUD-115) ; None = UTC."""
    if user_id is None:
        return None
    return session.scalar(select(User.timezone).where(User.id == user_id))


def user_locale(session: Session, user_id: str | None) -> str | None:
    """Langue enregistrée d'un utilisateur (AUD-115) ; None = défaut d'instance."""
    if user_id is None:
        return None
    return session.scalar(select(User.locale).where(User.id == user_id))
