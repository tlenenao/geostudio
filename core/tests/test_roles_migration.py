# SPDX-License-Identifier: Apache-2.0
import importlib.util
import pathlib

from sqlalchemy import text

from app.db import make_engine


def _import_0030():
    """alembic/versions n'est pas un paquet importable par son nom :
    chargement direct par chemin de fichier (patron identique à
    tests/test_collections_spatial_index.py::_import_0028)."""
    path = pathlib.Path(__file__).parent.parent / "alembic" / "versions" / "0030_roles.py"
    spec = importlib.util.spec_from_file_location("mig_0030", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _temp_pre_0030_tables(conn) -> None:
    """Tables TEMP qui masquent tenants/roles/users dans cette connexion : les fonctions de 0030
    balaient TOUTES les lignes de `users`/`roles`. Jouées sur la base de session, elles
    réaffectaient les comptes laissés par les tests précédents du shard (core_db ne vide qu'au
    début du test suivant), puis le nettoyage échouait en users_role_id_fkey (shard CI 3)."""
    conn.execute(text("CREATE TEMP TABLE tenants (id TEXT PRIMARY KEY)"))
    conn.execute(
        text(
            "CREATE TEMP TABLE roles (id TEXT PRIMARY KEY, tenant_id TEXT REFERENCES tenants(id), "
            "name TEXT, slug TEXT, is_built_in BOOLEAN, privileges TEXT, created_at TIMESTAMP, "
            "updated_at TIMESTAMP)"
        )
    )
    conn.execute(
        text(
            "CREATE TEMP TABLE users (id TEXT PRIMARY KEY, tenant_id TEXT REFERENCES tenants(id), "
            "is_admin BOOLEAN NOT NULL DEFAULT false, is_analyst BOOLEAN NOT NULL DEFAULT false, "
            "role_id TEXT REFERENCES roles(id))"
        )
    )


def test_seed_migrate_and_revert_on_a_non_empty_database(core_db):
    mod = _import_0030()
    eng = make_engine(core_db)
    try:
        with eng.begin() as conn:
            _temp_pre_0030_tables(conn)
            # Base non vide, deux tenants : chaque compte doit recevoir le rôle de SON tenant.
            conn.execute(text("INSERT INTO tenants VALUES ('t1'), ('t2')"))
            conn.execute(
                text(
                    "INSERT INTO users (id, tenant_id, is_admin, is_analyst) VALUES "
                    "('admin', 't1', true, false), ('analyst', 't1', false, true), "
                    "('plain', 't1', false, false), ('other', 't2', true, false)"
                )
            )

            mod.seed_built_in_roles(conn)
            role_ids = {
                (row[0], row[1]): row[2]
                for row in conn.execute(text("SELECT tenant_id, slug, id FROM roles")).all()
            }
            assert {slug for _, slug in role_ids} == {"admin", "creator", "analyst", "reader"}
            assert len(role_ids) == 8

            mod.migrate_users_to_roles(conn)
            assigned = dict(conn.execute(text("SELECT id, role_id FROM users")).all())
            assert assigned == {
                "admin": role_ids[("t1", "admin")],
                "analyst": role_ids[("t1", "analyst")],
                "plain": role_ids[("t1", "creator")],
                "other": role_ids[("t2", "admin")],
            }

            # Downgrade : efface is_admin/is_analyst, les redérive de role_id.
            conn.execute(text("UPDATE users SET is_admin = false, is_analyst = false"))
            mod.migrate_roles_to_booleans(conn)
            reverted = {
                row[0]: (row[1], row[2])
                for row in conn.execute(text("SELECT id, is_admin, is_analyst FROM users")).all()
            }
            assert reverted == {
                "admin": (True, False),
                "analyst": (False, True),
                "plain": (False, False),
                "other": (True, False),
            }
    finally:
        eng.dispose()


def test_downgrade_refuses_reader_and_custom_role_holders_c03_002(core_db):
    """Un aller-retour downgrade/upgrade ne doit jamais élever un Lecteur en
    Créateur : le downgrade refuse explicitement (tables TEMP : n'altère pas le schéma partagé)."""
    import pytest

    mod = _import_0030()
    eng = make_engine(core_db)
    with eng.begin() as c:
        _temp_pre_0030_tables(c)
        c.execute(text("INSERT INTO tenants VALUES ('t1')"))
        mod.seed_built_in_roles(c)
        reader_id = c.execute(text("SELECT id FROM roles WHERE slug='reader'")).scalar()
        c.execute(text("INSERT INTO users VALUES ('u','t1',false,false,:r)"), {"r": reader_id})
        with pytest.raises(RuntimeError, match="downgrade 0030 refusé"):
            mod.migrate_roles_to_booleans(c)
