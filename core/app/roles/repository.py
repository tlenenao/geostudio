# SPDX-License-Identifier: Apache-2.0
import uuid
from collections.abc import Sequence

from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.roles.models import Role
from app.roles.privileges import BUILT_IN_ROLE_NAMES, BUILT_IN_ROLE_PRIVILEGES, PRIVILEGE_METADATA
from app.users.models import User


def _existing_built_in_roles(session: Session, *, tenant_id: str) -> dict[str, Role]:
    roles = session.scalars(
        select(Role).where(Role.tenant_id == tenant_id, Role.is_built_in.is_(True))
    ).all()
    return {role.slug: role for role in roles}


def ensure_built_in_roles(session: Session, *, tenant_id: str) -> dict[str, Role]:
    """Crée les 4 rôles prédéfinis pour ce tenant s'ils n'existent pas déjà, et
    resynchronise nom/privilèges de ceux qui existent déjà sur
    BUILT_IN_ROLE_PRIVILEGES — idempotent, appelée à chaque requête
    authentifiée (app.auth.dependency). Chaque tenant reçoit sa PROPRE copie,
    jamais un tenant_id nul (arbitrage non négociable) ; l'immuabilité vient
    de is_built_in (app.roles.routes), pas du partage d'une ligne (design §2).
    La resynchronisation existe pour qu'un privilège ajouté à un rôle
    prédéfini dans une future release atteigne les tenants existants — sans
    elle, un rôle prédéfini déjà créé reste figé à jamais (aucun PATCH
    possible sur un rôle is_built_in)."""
    existing = _existing_built_in_roles(session, tenant_id=tenant_id)
    created = []
    for slug, privileges in BUILT_IN_ROLE_PRIVILEGES.items():
        if slug in existing:
            role = existing[slug]
            role.name = BUILT_IN_ROLE_NAMES[slug]
            role.privileges = list(privileges)
            continue
        role = Role(
            id=uuid.uuid4().hex,
            tenant_id=tenant_id,
            name=BUILT_IN_ROLE_NAMES[slug],
            slug=slug,
            is_built_in=True,
            privileges=list(privileges),
        )
        created.append(role)
        existing[slug] = role
    if not created:
        session.flush()
        return existing
    try:
        # Même course TOCTOU que get_or_create_default_tenant (voir son
        # commentaire) : deux requêtes concurrentes pour le même tenant tout
        # juste créé peuvent toutes deux lire « aucun rôle » avant que l'une
        # n'ait committé les siens — UNIQUE (tenant_id, slug). SAVEPOINT borne
        # le rollback aux seuls rôles perdants de CETTE requête.
        with session.begin_nested():
            for role in created:
                session.add(role)
            session.flush()
    except IntegrityError:
        for role in created:
            # Le rollback du SAVEPOINT a déjà détaché les rôles perdants ;
            # `expunge` lèverait InvalidRequestError (flake CI 2026-10-09).
            if role in session:
                session.expunge(role)
        existing = _existing_built_in_roles(session, tenant_id=tenant_id)
        for slug, privileges in BUILT_IN_ROLE_PRIVILEGES.items():
            if slug not in existing:
                # La requête concurrente a perdu la course sur CE rôle précis
                # (rare : elle a créé certains slugs, pas tous) — rien d'autre
                # à faire ici que de laisser remonter, `get_or_create_user`
                # n'a pas de meilleure réponse à donner qu'un 500 retryable.
                raise
            role = existing[slug]
            role.name = BUILT_IN_ROLE_NAMES[slug]
            role.privileges = list(privileges)
        session.flush()
    return existing


def get_role(session: Session, *, tenant_id: str, role_id: str) -> Role | None:
    """Relu une seule fois par transaction : une requête authentifiée le demande 4 à 5 fois
    (droits, colonnes sensibles, limites géographiques). Seul un rôle trouvé est mémorisé."""
    tx = session.get_transaction()
    held_tx, held = session.info.get("roles", (None, {}))
    if tx is None or held_tx is not tx:
        held = {}
    role: Role | None = held.get((tenant_id, role_id))
    if role is not None and role in session:
        return role
    role = session.scalar(select(Role).where(Role.tenant_id == tenant_id, Role.id == role_id))
    if role is not None:
        held[(tenant_id, role_id)] = role
        session.info["roles"] = (session.get_transaction(), held)
    return role


def roles_for_ids(session: Session, *, tenant_id: str, role_ids: Sequence[str]) -> dict[str, Role]:
    """Batch de get_role pour une liste de role_id, en **une** requête — même
    forme que app.sharing.repository::roles_for_items (REV-085) : élimine le
    N+1 d'une requête get_role() par utilisateur de la page (GET /users).
    Une clé absente du résultat signifie « rôle introuvable » — les
    appelants utilisent `.get(role_id)`."""
    if not role_ids:
        return {}
    rows = session.scalars(
        select(Role).where(Role.tenant_id == tenant_id, Role.id.in_(list(role_ids)))
    ).all()
    return {role.id: role for role in rows}


def list_roles(session: Session, *, tenant_id: str) -> list[Role]:
    return list(
        session.scalars(select(Role).where(Role.tenant_id == tenant_id).order_by(Role.name)).all()
    )


def create_role(session: Session, *, tenant_id: str, name: str, privileges: Sequence[str]) -> Role:
    role = Role(
        id=uuid.uuid4().hex,
        tenant_id=tenant_id,
        name=name,
        slug=uuid.uuid4().hex,
        is_built_in=False,
        privileges=list(privileges),
    )
    session.add(role)
    session.flush()
    session.refresh(role)
    return role


def update_role(
    session: Session,
    *,
    tenant_id: str,
    role_id: str,
    name: str | None,
    privileges: list[str] | None,
) -> Role | None:
    role = get_role(session, tenant_id=tenant_id, role_id=role_id)
    if role is None:
        return None
    if name is not None:
        role.name = name
    if privileges is not None:
        role.privileges = privileges
    session.flush()
    return role


def delete_role(session: Session, *, tenant_id: str, role_id: str) -> None:
    role = get_role(session, tenant_id=tenant_id, role_id=role_id)
    if role is not None:
        session.delete(role)
        session.flush()


def count_role_holders(session: Session, *, tenant_id: str, role_id: str) -> int:
    return (
        session.scalar(
            select(func.count())
            .select_from(User)
            .where(User.tenant_id == tenant_id, User.role_id == role_id)
        )
        or 0
    )


def count_users_with_privileges(
    session: Session, *, tenant_id: str, privileges: Sequence[str]
) -> int:
    """Compte les titulaires actifs. Garde anti-lockout : verrou consultatif par tenant jusqu'à
    la fin de la transaction, pour que deux retraits croisés (désactivation, effacement,
    changement de rôle) ne lisent pas tous les deux « 2 » et laissent le tenant sans admin."""
    session.execute(
        text("SELECT pg_advisory_xact_lock(hashtext(:k))"), {"k": f"anti-lockout:{tenant_id}"}
    )
    needed = set(privileges)
    rows = session.execute(
        select(User.id, Role.privileges)
        .join(Role, Role.id == User.role_id)
        .where(User.tenant_id == tenant_id, User.erased_at.is_(None), User.disabled_at.is_(None))
    ).all()
    return sum(1 for _, role_privileges in rows if needed.issubset(set(role_privileges)))


def would_orphan_privilege_holders(
    session: Session,
    *,
    tenant_id: str,
    privileges: Sequence[str],
    role_id: str,
    new_privileges: list[str],
) -> bool:
    """True si remplacer les privilèges du rôle `role_id` par `new_privileges`
    laisserait le tenant sans aucun utilisateur possédant tous les
    `privileges` demandés, par quelque rôle que ce soit."""
    needed = set(privileges)
    rows = session.execute(
        select(User.id, User.role_id, Role.privileges)
        .join(Role, Role.id == User.role_id)
        .where(User.tenant_id == tenant_id, User.erased_at.is_(None), User.disabled_at.is_(None))
    ).all()
    for _, holder_role_id, role_privileges in rows:
        effective = set(new_privileges) if holder_role_id == role_id else set(role_privileges)
        if needed.issubset(effective):
            return False
    return True


def get_privilege_catalog() -> list[dict[str, str]]:
    return [
        {"privilege": privilege.value, "domain": domain, "labelKey": label_key}
        for privilege, (domain, label_key) in PRIVILEGE_METADATA.items()
    ]
