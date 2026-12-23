# SPDX-License-Identifier: Apache-2.0
"""RLS des tables de plateforme et FORCE ROW LEVEL SECURITY des collections (REV-455, #274)

- Toute table `public` portant `tenant_id` (hors collections) : RLS activée, policy
  `tenant_isolation`. Le runtime (`geostudio_app`) n'en est pas propriétaire : il y est soumis.
- Collections : FORCE ROW LEVEL SECURITY, le runtime propriétaire y est soumis hors `rls_scope`.
- Prédicat : `app.tenant_id` (posé par `rls_scope`) à défaut le tenant de l'instance `default`
  (ADR 0037 : une instance = un tenant). Le code système hors scope voit donc tout le tenant de
  l'instance, jamais une ligne d'un autre tenant. Même prédicat que `app.collections.ddl`.

Le propriétaire des tables de plateforme (migrateur) n'est pas soumis (pas de FORCE) : les
migrations gardent la vue complète. Superutilisateur et `geostudio_cdc` (BYPASSRLS) inchangés.

Revision ID: 0322
Revises: 0321
Create Date: 2026-12-23
"""

import sqlalchemy as sa

from alembic import op

revision = "0322"
down_revision = "0321"
branch_labels = None
depends_on = None

# ponytail: repli sur le tenant de l'instance (ADR 0037) ; le multi-tenant réel retire le coalesce.
_PREDICATE = "tenant_id = coalesce(nullif(current_setting('app.tenant_id', true), ''), 'default')"
_STRICT = "tenant_id = current_setting('app.tenant_id')"


def _q(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def _tables() -> tuple[list[str], list[str]]:
    conn = op.get_bind()
    with_tenant = set(
        conn.execute(
            sa.text(
                "SELECT c.relname FROM pg_class c "
                "JOIN pg_namespace n ON n.oid = c.relnamespace "
                "JOIN pg_attribute a ON a.attrelid = c.oid "
                "WHERE n.nspname = 'public' AND c.relkind IN ('r', 'p') "
                "AND a.attname = 'tenant_id' AND NOT a.attisdropped"
            )
        ).scalars()
    )
    registered = set(conn.execute(sa.text("SELECT table_name FROM collections")).scalars())
    collections = sorted(with_tenant & registered)
    return sorted(with_tenant - registered), collections


def _policy(table: str, predicate: str) -> None:
    op.execute(f"DROP POLICY IF EXISTS tenant_isolation ON public.{_q(table)}")
    op.execute(
        f"CREATE POLICY tenant_isolation ON public.{_q(table)} "
        f"USING ({predicate}) WITH CHECK ({predicate})"
    )


def upgrade() -> None:
    platform, collections = _tables()
    for table in platform:
        op.execute(f"ALTER TABLE public.{_q(table)} ENABLE ROW LEVEL SECURITY")
        _policy(table, _PREDICATE)
    for table in collections:
        _policy(table, _PREDICATE)
        op.execute(f"ALTER TABLE public.{_q(table)} FORCE ROW LEVEL SECURITY")


def downgrade() -> None:
    platform, collections = _tables()
    for table in platform:
        op.execute(f"DROP POLICY IF EXISTS tenant_isolation ON public.{_q(table)}")
        op.execute(f"ALTER TABLE public.{_q(table)} DISABLE ROW LEVEL SECURITY")
    for table in collections:
        op.execute(f"ALTER TABLE public.{_q(table)} NO FORCE ROW LEVEL SECURITY")
        _policy(table, _STRICT)
