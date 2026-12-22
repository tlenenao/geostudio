# SPDX-License-Identifier: Apache-2.0
"""app_bump_tile_version : search_path figé sans `public` (#274)

La fonction SECURITY DEFINER de 0280 (propriété du migrateur) résolvait ses noms dans
`public, pg_temp`. Le runtime (`geostudio_app`) a CREATE sur `public` : il pouvait y poser un
opérateur `=(varchar, name)` plus spécifique que celui de pg_catalog, exécuté en migrateur au
prochain déclenchement (CVE-2018-1058) — escalade vers le propriétaire d'`audit_log`.

Correctif : `search_path = pg_catalog, pg_temp` et table de journal qualifiée. Même signature,
même corps : les triggers existants n'ont pas à être reposés. Cette migration est désormais
l'unique source de `app_bump_tile_version()` (cf. tests/conftest.py).

Revision ID: 0311
Revises: 0310
Create Date: 2026-12-22
"""

import importlib.util
from pathlib import Path

from alembic import op

revision = "0311"
down_revision = "0310"
branch_labels = None
depends_on = None

FUNCTION_SQL = """
CREATE OR REPLACE FUNCTION public.app_bump_tile_version() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $fn$
BEGIN
  INSERT INTO public.collection_tile_versions (table_name, tenant_id, n, created_at)
  VALUES (TG_TABLE_NAME,
          coalesce(nullif(current_setting('app.tenant_id', true), ''),
                   (SELECT v.tenant_id FROM public.collection_tile_versions v
                     WHERE v.table_name = TG_TABLE_NAME ORDER BY v.id DESC LIMIT 1)),
          1, now());
  RETURN NULL;
END
$fn$
"""


def upgrade() -> None:
    op.execute(FUNCTION_SQL)


def downgrade() -> None:
    path = Path(__file__).with_name("0280_collection_tile_versions.py")
    spec = importlib.util.spec_from_file_location("_migration_0280", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    op.execute(module.FUNCTION_SQL)
