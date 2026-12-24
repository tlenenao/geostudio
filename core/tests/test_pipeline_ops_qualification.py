# SPDX-License-Identifier: Apache-2.0
"""#279 : classement des 32 op « expérimentales » du lot 9 (v0.2.0).

Chaque op est soit **qualifiée en réel** (rejouée contre le vrai service par un test de
`tests/realservice/` exécuté en CI), soit **retirée** (`REMOVED_OPS`). Aucune n'est restée
expérimentale non vérifiée (`EXPERIMENTAL_OPS` vide). Ce test empêche la dérive : une op
qualifiée dont le test réel disparaît, ou dont le fichier n'est plus exécuté par la CI, ou
une op retirée réintroduite, fait échouer la suite."""

import ast
import re
from pathlib import Path

from app.pipelines.ops import contracts

TESTS = Path(__file__).parent
REPO = TESTS.parents[1]
REVUE = REPO / "docs/revue/2026-10-16-ops-experimentales.md"

# op -> (fichier de tests/realservice, test dédié à l'op, appel de l'exécuteur de l'op dans ce
# test ou dans un helper du module qu'il appelle). Un test par op, jamais un test pour un couple.
QUALIFIED: dict[str, tuple[str, str, str]] = {
    "writer.email": (
        "test_real_mail_ftp.py",
        "test_email_is_delivered_over_starttls",
        'messaging.WRITERS["writer.email"]',
    ),
    "reader.ftp": (
        "test_real_mail_ftp.py",
        "test_ftps_reader_reads_a_seeded_file",
        'cloudfiles.READERS["reader.ftp"]',
    ),
    "writer.ftp": (
        "test_real_mail_ftp.py",
        "test_ftps_writer_uploads_and_replaces",
        "cloudfiles.write_ftp",
    ),
    "writer.rabbitmq": (
        "test_real_nosql_mq.py",
        "test_rabbitmq_publishes_confirmed_messages_over_tls",
        'messaging.WRITERS["writer.rabbitmq"]',
    ),
    "reader.mongodb": (
        "test_real_nosql_mq.py",
        "test_mongodb_reads_and_flattens",
        'mongo_ops.READERS["reader.mongodb"]',
    ),
    "reader.connector.mssql": (
        "test_real_sql.py",
        "test_mssql_round_trip",
        "connector_runtime.materialize_mssql_connector",
    ),
    "reader.connector.oracle": (
        "test_real_sql.py",
        "test_oracle_round_trip",
        "connector_runtime.materialize_oracle_connector",
    ),
    "reader.connector.blob": (
        "test_real_blob.py",
        "test_blob_reads_csv_from_minio",
        "connector_runtime.materialize_blob_connector",
    ),
    "reader.wfs": (
        "test_real_ogc.py",
        "test_wfs_reads_states_through_the_pipeline_graph",
        '"op": "reader.wfs"',
    ),
    "reader.wms": ("test_real_ogc.py", "test_wms_returns_a_raster", 'READERS["reader.wms"]'),
    "reader.wcs": ("test_real_ogc.py", "test_wcs_returns_a_raster", 'READERS["reader.wcs"]'),
    "transform.imageFetch": (
        "test_real_ogc.py",
        "test_image_fetch_publishes_a_raster_item",
        "raster_processing.execute_image_fetch",
    ),
    "transform.webMapTiler": (
        "test_real_ogc.py",
        "test_web_map_tiler_cuts_png_tiles",
        "raster_processing.execute_tiler",
    ),
    "transform.geocode": (
        "test_real_geo.py",
        "test_geocode_finds_a_monaco_address",
        "execute_geocode(",
    ),
    "transform.route": ("test_real_geo.py", "test_route_against_valhalla", "routing.execute_route"),
    "transform.isochrone": (
        "test_real_geo.py",
        "test_isochrone_against_valhalla",
        "routing.execute_isochrone",
    ),
}


def _test_body(name: str, test: str) -> str | None:
    """Source du test `test` et des fonctions du module qu'il appelle directement (helpers)."""
    src = (TESTS / "realservice" / name).read_text()
    funcs = {n.name: n for n in ast.parse(src).body if isinstance(n, ast.FunctionDef)}
    if test not in funcs:
        return None
    called = {
        c.func.id
        for c in ast.walk(funcs[test])
        if isinstance(c, ast.Call) and isinstance(c.func, ast.Name) and c.func.id in funcs
    }
    return "\n".join(ast.get_source_segment(src, funcs[f]) or "" for f in {test, *called})


def _ci_realservice_files() -> set[str]:
    """Fichiers de tests/realservice réellement lancés par un workflow."""
    workflows = REPO / ".github/workflows"
    real = (workflows / "connectors-real.yml").read_text()
    families = re.search(r"all='(\[.*?\])'", real)
    assert families, "connectors-real.yml : liste des familles introuvable"
    files = {f"test_real_{f.replace('-', '_')}.py" for f in re.findall(r'"([\w-]+)"', families[1])}
    ci = (workflows / "ci.yml").read_text()
    files |= set(re.findall(r"tests/realservice/(test_real_\w+\.py)", ci))
    return files


def test_lot9_ops_are_all_classified():
    removed = set(contracts.REMOVED_OPS)
    assert not QUALIFIED.keys() & removed
    assert len(QUALIFIED.keys() | removed) == 32
    assert contracts.EXPERIMENTAL_OPS == frozenset()


def test_qualified_ops_are_live_and_stable():
    for op in QUALIFIED:
        assert op in contracts.OPERATIONS, op
        assert not contracts.OPERATIONS[op].experimental, op


def test_removed_ops_stay_out_of_the_registry():
    assert not contracts.REMOVED_OPS.keys() & contracts.OPERATIONS.keys()


def test_each_qualified_op_has_its_own_real_test_run_in_ci():
    in_ci = _ci_realservice_files()
    tests = [(name, test) for name, test, _ in QUALIFIED.values()]
    assert len(set(tests)) == len(tests), "un test réel par op, pas un test pour un couple"
    for op, (name, test, call) in QUALIFIED.items():
        body = _test_body(name, test)
        assert body is not None, f"{op} : {test} absent de {name}"
        assert call in body, f"{op} : {call} absent de {test} (ni de ses helpers)"
        assert "real_url(" in (TESTS / "realservice" / name).read_text(), name
        assert name in in_ci, f"{op} : {name} n'est lancé par aucun workflow"


def test_review_document_lists_the_classification():
    text = REVUE.read_text()
    section = text.split("## Classement (#279)", 1)
    assert len(section) == 2, "section « Classement (#279) » absente"
    rows = {
        m[0]: m[1]
        for m in re.findall(r"^\| `([\w.]+)` \| (qualifiée|retirée) \|", section[1], re.M)
    }
    expected = {op: "qualifiée" for op in QUALIFIED} | {
        op: "retirée" for op in contracts.REMOVED_OPS
    }
    assert rows == expected
