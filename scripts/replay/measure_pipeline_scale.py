# SPDX-License-Identifier: Apache-2.0
# ruff: noqa: E501
"""DATA-11 / porte V9 : durée et pic mémoire du pipeline type
reader.collection → transform.filter → transform.spatialJoin → writer.collection,
sous les bornes de l'etl-worker (DuckDB memory_limit, sous-processus jetable).

    cd core && uv run python ../scripts/replay/measure_pipeline_scale.py \
        --database-url postgresql+psycopg://gis:…@localhost:5433/gis --rows 1000000

Défauts alignés sur la prod (deploy/sizing/presets.env) : DuckDB `memory_limit` 1GB
(--preset standard) ou 512MB (--preset mini) ; pas de plafond RLIMIT_DATA par run
(--run-memory-mb 0, le budget est tenu par le cgroup du conteneur etl-worker). Un
--run-memory-mb explicite pose le plafond (outcome `memory` s'il est dépassé).

Écrit des tables `scale_points`, `scale_cells`, `scale_out` (supprimées à la fin) et un lac
GeoParquet local dans --workdir. Le pic RSS de l'enfant vient de RUSAGE_CHILDREN : il est
exact pour un process mesuré une seule fois (script lancé seul, comme par run.sh).
"""

import argparse
import json
import os
import resource
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "../../core"))

PRESET_DUCKDB_LIMIT = {"standard": "1GB", "mini": "512MB"}  # CORE_ETL_DUCKDB_MEMORY_LIMIT

PAYLOAD = {
    "nodes": [
        {
            "id": "r1",
            "kind": "reader",
            "op": "reader.collection",
            "params": {"collectionId": "scale_points"},
        },
        {"id": "f1", "kind": "transform", "op": "transform.filter", "params": {"expr": "pop >= 0"}},
        {
            "id": "j1",
            "kind": "transform",
            "op": "transform.spatialJoin",
            "params": {
                "withCollectionId": "scale_cells",
                "predicate": "intersects",
                "how": "left",
                "match": "first",
            },
        },
        {
            "id": "s1",
            "kind": "transform",
            "op": "transform.select",
            "params": {"columns": {"pop": None, "join_cell": None, "geometry": None}},
        },
        {
            "id": "w1",
            "kind": "writer",
            "op": "writer.collection",
            "params": {"collectionId": "scale_out"},
        },
    ],
    "edges": [
        {"id": "e1", "from": "r1", "to": "f1"},
        {"id": "e2", "from": "f1", "to": "j1"},
        {"id": "e3", "from": "j1", "to": "s1"},
        {"id": "e4", "from": "s1", "to": "w1"},
    ],
}


def _seed(engine, workdir: str, rows: int, polygons: int) -> tuple[str, str]:
    import duckdb
    from sqlalchemy import text

    from app.collections.ddl import apply_collection_ddl
    from app.db import Base, make_session_factory
    from app.items import repository as _items  # noqa: F401
    from app.tenants.repository import get_or_create_default_tenant
    from app.users.repository import get_or_create_user

    Base.metadata.create_all(engine)
    Session = make_session_factory(engine)
    side = max(1, int(polygons**0.5))
    with Session() as s:
        tenant = get_or_create_default_tenant(s)
        user = get_or_create_user(
            s,
            tenant_id=tenant.id,
            oidc_sub="scale",
            username="scale",
            email=None,
            first_name="",
            last_name="",
        )
        for table, geom, extra in (
            ("scale_points", "Point", "pop INTEGER"),
            ("scale_cells", "Polygon", "cell VARCHAR"),
            ("scale_out", "Point", "pop INTEGER, join_cell VARCHAR"),
        ):
            s.execute(text(f"DROP TABLE IF EXISTS {table}"))
            s.execute(text("DELETE FROM collections WHERE id = :id"), {"id": table})
            s.execute(
                text(
                    f"CREATE TABLE {table} (id SERIAL PRIMARY KEY, tenant_id VARCHAR, {extra}, geometry geometry({geom}, 4326))"
                )
            )
            s.execute(
                text(
                    "INSERT INTO collections (id, tenant_id, owner_id, table_name, title, description, pk_column, "
                    "geometry_column, is_public, editable, created_at, updated_at) VALUES (:id, :t, :o, :id, :id, '', 'id', "
                    "'geometry', false, true, now(), now())"
                ),
                {"id": table, "t": tenant.id, "o": user.id},
            )
            apply_collection_ddl(s, table)
        s.commit()
        tenant_id, user_id = tenant.id, user.id
    # Lac local (même disposition que le CDC) : points déterministes dans [0,10]², cellules en grille.
    con = duckdb.connect()
    con.execute("INSTALL spatial; LOAD spatial;")
    for coll, sql in (
        (
            "scale_points",
            f"SELECT i::INT AS id, (i % 1000)::INT AS pop, 'insert' AS _op, i::BIGINT AS _lsn, 1.0 AS _ts, "
            f"ST_Point(hash(i) % 10000 / 1000.0, hash(i * 7) % 10000 / 1000.0) AS geometry FROM range({rows}) t(i)",
        ),
        (
            "scale_cells",
            f"SELECT (x * {side} + y)::INT AS id, 'c' || x || '_' || y AS cell, 'insert' AS _op, 1::BIGINT AS _lsn, 1.0 AS _ts, "
            f"ST_MakeEnvelope(x * 10.0 / {side}, y * 10.0 / {side}, (x + 1) * 10.0 / {side}, (y + 1) * 10.0 / {side}) AS geometry "
            f"FROM range({side}) a(x), range({side}) b(y)",
        ),
    ):
        part = os.path.join(
            workdir, f"tenant_id={tenant_id}", f"collection_id={coll}", "dt=2026-12-06"
        )
        os.makedirs(part, exist_ok=True)
        con.execute(f"COPY ({sql}) TO '{os.path.join(part, 'part-1.parquet')}' (FORMAT PARQUET)")
    con.close()
    return tenant_id, user_id


def _child(database_url: str, tenant_id: str, user_id: str, workdir: str) -> None:
    from sqlalchemy import create_engine

    from app.configs.schemas import PipelinePayload
    from app.db import make_session_factory
    from app.pipelines.runtime import run_pipeline
    from app.users.models import User

    Session = make_session_factory(create_engine(database_url))
    with Session() as s:
        user = s.get(User, user_id)
        run_pipeline(
            s,
            payload=PipelinePayload.model_validate(PAYLOAD),
            tenant_id=tenant_id,
            user=user,
            endpoint_url="http://localhost:9000",
            access_key="x",
            secret_key="y",
            base_uri=workdir,
        )
        s.commit()


def main(argv: list[str] | None = None) -> dict:
    p = argparse.ArgumentParser()
    p.add_argument("--database-url", default=os.environ.get("DATABASE_URL"))
    p.add_argument("--rows", type=int, default=1_000_000)
    p.add_argument("--polygons", type=int, default=400)
    p.add_argument("--preset", choices=sorted(PRESET_DUCKDB_LIMIT), default="standard")
    p.add_argument("--run-memory-mb", type=int, default=0, help="0 = pas de plafond (défaut prod)")
    p.add_argument("--duckdb-memory-limit", default=None, help="défaut : celui du --preset")
    p.add_argument("--timeout-s", type=float, default=900)
    p.add_argument("--workdir", default=None)
    a = p.parse_args(argv)
    limit = a.duckdb_memory_limit or PRESET_DUCKDB_LIMIT[a.preset]
    workdir = a.workdir or tempfile.mkdtemp(prefix="gs-scale-")
    os.environ["CORE_DUCKDB_MEMORY_LIMIT"] = limit  # hérité par l'enfant spawn
    os.environ["S3_CDC_BUCKET_BASE_URI"] = workdir
    from sqlalchemy import create_engine, text

    from app.pipelines import isolation

    engine = create_engine(a.database_url)
    tenant_id, user_id = _seed(engine, workdir, a.rows, a.polygons)
    try:
        out = isolation.run_in_subprocess(
            _child,
            (a.database_url, tenant_id, user_id, workdir),
            timeout_s=a.timeout_s,
            memory_mb=a.run_memory_mb,
        )
        peak = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss // 1024  # Ko → Mo
        with engine.begin() as c:
            written = c.execute(text("SELECT count(*) FROM scale_out")).scalar_one()
    finally:
        with engine.begin() as c:
            c.execute(text("DROP TABLE IF EXISTS scale_points, scale_cells, scale_out"))
            c.execute(
                text(
                    "DELETE FROM collections WHERE id IN ('scale_points','scale_cells','scale_out')"
                )
            )
    result = {
        "rows": a.rows,
        "polygons": a.polygons,
        "outcome": out.reason,
        "duration_s": round(out.elapsed_s, 1),
        "child_peak_rss_mb": int(peak),
        "written": int(written),
        "memory_limit": limit,
        "run_memory_mb": a.run_memory_mb,
    }
    print("RESULT " + json.dumps(result))
    return result


if __name__ == "__main__":
    main()
