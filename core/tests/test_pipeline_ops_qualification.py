# SPDX-License-Identifier: Apache-2.0
"""#279 : classement des 32 op « expérimentales » du lot 9 (v0.2.0).

Chaque op est soit **qualifiée en réel** (rejouée contre le vrai service par un test de
`tests/realservice/` exécuté en CI), soit **retirée** (`REMOVED_OPS`). Aucune n'est restée
expérimentale non vérifiée (`EXPERIMENTAL_OPS` vide). Ce test empêche la dérive : une op
qualifiée dont le test réel disparaît, ou dont le fichier n'est plus exécuté par la CI, ou
une op retirée réintroduite, fait échouer la suite."""

import re
from pathlib import Path

from app.pipelines.ops import contracts

TESTS = Path(__file__).parent
REPO = TESTS.parents[1]
REVUE = REPO / "docs/revue/2026-10-16-ops-experimentales.md"

# op -> (fichier de tests/realservice, appel de l'exécuteur de l'op dans ce fichier)
QUALIFIED: dict[str, tuple[str, str]] = {
    "writer.email": ("test_real_mail_ftp.py", 'messaging.WRITERS["writer.email"]'),
    "reader.ftp": ("test_real_mail_ftp.py", 'cloudfiles.READERS["reader.ftp"]'),
    "writer.ftp": ("test_real_mail_ftp.py", "cloudfiles.write_ftp"),
    "writer.rabbitmq": ("test_real_nosql_mq.py", 'messaging.WRITERS["writer.rabbitmq"]'),
    "reader.mongodb": ("test_real_nosql_mq.py", 'mongo_ops.READERS["reader.mongodb"]'),
    "reader.connector.mssql": ("test_real_sql.py", "connector_runtime.materialize_mssql_connector"),
    "reader.connector.oracle": (
        "test_real_sql.py",
        "connector_runtime.materialize_oracle_connector",
    ),
    "reader.connector.blob": ("test_real_blob.py", "connector_runtime.materialize_blob_connector"),
    "reader.wfs": ("test_real_ogc.py", "wfs.read_wfs"),
    "reader.wms": ("test_real_ogc.py", 'gdal_readers.READERS["reader.wms"]'),
    "reader.wcs": ("test_real_ogc.py", 'gdal_readers.READERS["reader.wcs"]'),
    "transform.imageFetch": ("test_real_ogc.py", "raster_processing.execute_image_fetch"),
    "transform.webMapTiler": ("test_real_ogc.py", "raster_processing.execute_tiler"),
    "transform.geocode": ("test_real_geo.py", "execute_geocode("),
    "transform.route": ("test_real_geo.py", "routing.execute_route"),
    "transform.isochrone": ("test_real_geo.py", "routing.execute_isochrone"),
}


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


def test_each_qualified_op_has_a_real_test_run_in_ci():
    in_ci = _ci_realservice_files()
    for op, (name, call) in QUALIFIED.items():
        src = (TESTS / "realservice" / name).read_text()
        assert call in src, f"{op} : {call} absent de {name}"
        assert "real_url(" in src, f"{op} : {name} ne vise pas un service réel"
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
