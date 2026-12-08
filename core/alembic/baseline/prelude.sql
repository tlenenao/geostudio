-- SPDX-License-Identifier: Apache-2.0
-- CORE-24 : objets de cluster et extensions que `pg_dump --schema=public` n'émet pas,
-- exécutés avant v0_2_0_schema.sql. Repris de la chaîne : postgis (image / db-init),
-- vector + pg_trgm (0012), gis_rls (0008), gis_rls_masked (0042). Idempotent.
CREATE EXTENSION IF NOT EXISTS postgis;
CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS pg_trgm;
DO $$ BEGIN IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'gis_rls') THEN CREATE ROLE gis_rls NOLOGIN; END IF; END $$;
GRANT gis_rls TO current_user;
DO $$ BEGIN IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'gis_rls_masked') THEN CREATE ROLE gis_rls_masked NOLOGIN; END IF; END $$;
GRANT gis_rls_masked TO current_user;
