# SPDX-License-Identifier: Apache-2.0
"""GEO-07 / porte P4 : mesure rejouable des tuiles MVT (froide, en cache, débit soutenu).

Crée une table de N points WGS84 (France, graine fixe), l'enregistre comme collection publique,
puis appelle la VRAIE route (create_app + TestClient, administrateur surchargé) :
- froide : cache de tuiles vidé avant chaque requête, l'en-tête X-Tile-Cache doit valoir `miss` ;
- en cache : même tuile rejouée, l'en-tête doit valoir `hit` (sinon la mesure est invalide) ;
- débit : --rps requêtes/s pendant --seconds s (pool de threads), 503 comptés.
Mesure du cœur seul, sans réseau ni Traefik. Base migrée attendue (alembic upgrade head).

    cd core && DATABASE_URL=postgresql+psycopg://gis:gis@localhost:5433/gs_v1_std_live \\
      uv run python scripts/measure_tiles.py --rows 100000 --json $SCRATCH/tiles.json
"""

import argparse
import json
import math
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

COLD_P95_MS = 250.0
WARM_P95_MS = 30.0
TARGET_RPS = 50.0
MAX_503 = 0
TABLE = "bench_tiles_pts"
CENTER = (2.35, 48.85)


def percentile(values: list[float], q: float) -> float:
    s = sorted(values)
    return s[max(0, math.ceil(q * len(s)) - 1)]


def _xy(lon: float, lat: float, z: int) -> tuple[int, int]:
    n = 1 << z
    lat_r = math.radians(lat)
    x = int((lon + 180.0) / 360.0 * n)
    y = int((1.0 - math.log(math.tan(lat_r) + 1 / math.cos(lat_r)) / math.pi) / 2.0 * n)
    return min(max(x, 0), n - 1), min(max(y, 0), n - 1)


def tiles_around(lon: float, lat: float, z: int, radius: int = 1) -> list[tuple[int, int, int]]:
    n = 1 << z
    cx, cy = _xy(lon, lat, z)
    return sorted(
        {
            (z, x, y)
            for x in range(max(cx - radius, 0), min(cx + radius, n - 1) + 1)
            for y in range(max(cy - radius, 0), min(cy + radius, n - 1) + 1)
        }
    )


def gate(report: dict) -> list[str]:
    out = []
    if report["cold_p95"] >= COLD_P95_MS:
        out.append(f"tuile froide p95 {report['cold_p95']:.0f} ms ≥ {COLD_P95_MS:.0f}")
    if report["warm_p95"] >= WARM_P95_MS:
        out.append(f"tuile en cache p95 {report['warm_p95']:.0f} ms ≥ {WARM_P95_MS:.0f}")
    t = report["throughput"]
    if t["rps"] < TARGET_RPS * 0.95:
        out.append(f"débit {t['rps']:.1f} req/s < {TARGET_RPS:.0f}")
    if t["errors_503"] > MAX_503:
        out.append(f"{t['errors_503']} réponses 503")
    if t["errors_other"]:
        out.append(f"{t['errors_other']} erreurs non 503")
    return out


def expect_cache(want: str, got: str | None, what: str) -> None:
    """Une mesure froide servie en hit (ou à chaud en bypass) ne mesure pas ce qu'elle dit."""
    if got != want:
        raise RuntimeError(f"mesure invalide ({what}) : X-Tile-Cache={got!r}, attendu {want!r}")


def _seed(engine, rows: int, table: str = TABLE) -> None:
    from sqlalchemy import text

    from scripts.db_roles import LEAKPROOF_OVERLAPS

    with engine.begin() as conn:
        conn.execute(text(f"DROP TABLE IF EXISTS {table}"))
        conn.execute(
            text(
                f"CREATE TABLE {table} (id serial PRIMARY KEY, name text NOT NULL, "
                "geom geometry(Point, 4326))"
            )
        )
        conn.execute(text("SELECT setseed(0.42)"))
        conn.execute(
            text(
                f"INSERT INTO {table} (name, geom) SELECT 'p' || g, "
                "ST_SetSRID(ST_MakePoint(-4.8 + random() * 13.0, 42.3 + random() * 8.8), 4326) "
                "FROM generate_series(1, :n) g"
            ),
            {"n": rows},
        )
        conn.execute(text(f"ANALYZE {table}"))
        # Posés par db-init sur une vraie instance.
        conn.execute(text(LEAKPROOF_OVERLAPS))
        conn.execute(text("ALTER ROLE CURRENT_USER SET jit = off"))
    engine.dispose()  # un réglage de rôle ne vaut que pour les connexions suivantes


def _cleanup(engine) -> None:
    from sqlalchemy import text

    # Pas de DELETE /collections (exige un client S3 de pièces jointes) : purge SQL directe.
    with engine.begin() as conn:
        conn.execute(text("DELETE FROM collections WHERE table_name = :t"), {"t": TABLE})
        conn.execute(text(f"DROP TABLE IF EXISTS {TABLE}"))
        conn.execute(
            text("DELETE FROM collection_tile_versions WHERE table_name = :t"), {"t": TABLE}
        )


def _client():
    from fastapi.testclient import TestClient

    from app import db
    from app.auth.dependency import get_current_user, get_current_user_optional
    from app.db import make_engine, make_session_factory, request_scoped_session
    from app.main import create_app
    from app.tenants.repository import get_or_create_default_tenant
    from app.users.repository import get_or_create_user

    engine = make_engine(os.environ["DATABASE_URL"])
    Session = make_session_factory(engine)
    with Session() as s:
        tenant = get_or_create_default_tenant(s)
        admin = get_or_create_user(
            s,
            tenant_id=tenant.id,
            oidc_sub="bench",
            username="bench",
            email=None,
            first_name="",
            last_name="",
            bootstrap_admin=True,
        )
        s.commit()
        tenant_id = tenant.id
    app = create_app()

    def override_session():
        with request_scoped_session(Session) as session:
            yield session

    app.dependency_overrides[db.get_session] = override_session
    app.dependency_overrides[get_current_user] = lambda: admin
    app.dependency_overrides[get_current_user_optional] = lambda: admin
    return engine, TestClient(app), tenant_id


def _plans(engine, tenant_id: str) -> dict[str, list[str]]:
    """Plans réels : sonde z14 sous RLS (chemin du produit) puis sans (un index GiST ignoré
    derrière la politique se voit ici, pas dans une latence), et agrégat d'une tuile dense."""
    import functools

    from sqlalchemy import text

    from app.collections.introspection_pg import introspect_table
    from app.db import make_session_factory
    from app.features.rls import rls_scope
    from app.features.tiles import (
        MAX_TILE_FEATURES,
        TILE_AGG_PLAN,
        agg_cell_size,
        build_agg_mvt_sql,
        build_probe_sql,
    )
    from app.sql_ident import quote_ident

    def params(z: int) -> dict:
        x, y = _xy(*CENTER, z)
        tile = {"z": z, "x": x, "y": y, "srid": 4326, "max_features": MAX_TILE_FEATURES}
        return tile | {"layer": "l", "extent": 4096, "buffer": 64, "cell": agg_cell_size(z)}

    with make_session_factory(engine)() as s:
        info = introspect_table(s, TABLE)
        quote = functools.partial(quote_ident, s)
        probe = text("EXPLAIN (ANALYZE, BUFFERS) " + build_probe_sql(quote, info))
        agg = text("EXPLAIN (ANALYZE, BUFFERS) " + build_agg_mvt_sql(quote, info))
        with rls_scope(s, tenant_id):
            out = {"sonde z14, rls": [r[0] for r in s.execute(probe, params(14))]}
            s.execute(text(TILE_AGG_PLAN))
            out["agrégat z5, rls"] = [r[0] for r in s.execute(agg, params(5))]
        return out | {"sonde z14, sans rls": [r[0] for r in s.execute(probe, params(14))]}


def _get(client, path: str) -> tuple[float, int, str | None]:
    t0 = time.perf_counter()
    r = client.get(path)
    return (time.perf_counter() - t0) * 1000.0, r.status_code, r.headers.get("X-Tile-Cache")


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--rows", type=int, default=100_000)
    p.add_argument("--zooms", default="0,2,5,8,11,14")
    p.add_argument("--seconds", type=float, default=10.0)
    p.add_argument("--rps", type=float, default=TARGET_RPS)
    p.add_argument("--json")
    p.add_argument("--gate", action="store_true")
    a = p.parse_args(argv)

    import logging

    from app.features import tile_cache

    logging.getLogger("httpx").setLevel(logging.WARNING)  # une ligne par requête sinon

    engine, client, tenant_id = _client()
    _cleanup(engine)  # reliquat d'une exécution interrompue
    _seed(engine, a.rows)
    try:
        r = client.post("/v1/collections", json={"tableName": TABLE, "isPublic": True})
        assert r.status_code == 201, r.text
        paths = {
            z: [
                f"/v1/collections/{TABLE}/tiles/{z}/{x}/{y}.mvt"
                for _z, x, y in tiles_around(*CENTER, z)
            ]
            for z in map(int, a.zooms.split(","))
        }

        report: dict = {"rows": a.rows, "zooms": {}}
        cold_all, warm_all = [], []
        for z, zpaths in paths.items():
            cold, warm = [], []
            for path in zpaths:
                tile_cache.clear()
                ms, status, cache = _get(client, path)
                assert status in (200, 204), (path, status)
                expect_cache("miss", cache, f"froide {path}")
                cold.append(ms)
                for _ in range(3):
                    ms, status, cache = _get(client, path)
                    expect_cache("hit", cache, f"en cache {path}")
                    warm.append(ms)
            cold_all += cold
            warm_all += warm
            report["zooms"][z] = {
                "cold_p50": percentile(cold, 0.5),
                "cold_p95": percentile(cold, 0.95),
                "warm_p95": percentile(warm, 0.95),
                "n": len(cold),
            }
        report["cold_p95"] = percentile(cold_all, 0.95)
        report["warm_p95"] = percentile(warm_all, 0.95)

        # Débit sur tuiles en cache : la phase froide vide le cache à chaque requête, on le
        # réchauffe donc entièrement d'abord ; les 503 sont comptés.
        every = [p_ for zp in paths.values() for p_ in zp]
        for path in every:
            _get(client, path)
        total = int(a.seconds * a.rps)
        t0 = time.perf_counter()
        with ThreadPoolExecutor(max_workers=16) as pool:
            futures = []
            for i in range(total):
                delay = t0 + i / a.rps - time.perf_counter()
                if delay > 0:
                    time.sleep(delay)
                futures.append(pool.submit(_get, client, every[i % len(every)]))
            results = [f.result() for f in futures]
        elapsed = time.perf_counter() - t0
        statuses = [s for _ms, s, _c in results]
        report["throughput"] = {
            "rps": total / elapsed,
            "errors_503": sum(1 for s in statuses if s == 503),
            "errors_other": sum(1 for s in statuses if s not in (200, 204, 503)),
            "hits": sum(1 for _ms, _s, c in results if c == "hit"),
        }
        report["plans"] = _plans(engine, tenant_id)
    finally:
        _cleanup(engine)

    print(
        "| zoom | n | froide p50 (ms) | froide p95 (ms) | en cache p95 (ms) |\n"
        "|---|---|---|---|---|"
    )
    for z, r_ in report["zooms"].items():
        print(
            f"| {z} | {r_['n']} | {r_['cold_p50']:.1f} | {r_['cold_p95']:.1f} "
            f"| {r_['warm_p95']:.1f} |"
        )
    t = report["throughput"]
    print(
        f"\nDébit : {t['rps']:.1f} req/s ({t['hits']}/{total} hits), 503 : {t['errors_503']}, "
        f"autres erreurs : {t['errors_other']}"
    )
    for name, plan in report["plans"].items():
        print(f"\nPlan ({name}) :", *plan, sep="\n  ")
    if a.json:
        with open(a.json, "w", encoding="utf-8") as fh:
            json.dump(report, fh, indent=2)
    violations = gate(report)
    for v in violations:
        print(f"P4 ✗ {v}")
    return 1 if (a.gate and violations) else 0


if __name__ == "__main__":
    sys.exit(main())
