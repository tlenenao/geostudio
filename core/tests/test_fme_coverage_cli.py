# SPDX-License-Identifier: Apache-2.0
import json
import pathlib
import re

import pytest

from scripts.fme_coverage_cli import Row, check_rows, load_rows, main, render_md


def _write_jsonl(path: pathlib.Path, rows: list[dict]) -> None:
    path.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")


def test_load_rows_parses_valid_jsonl(tmp_path):
    path = tmp_path / "matrice.jsonl"
    _write_jsonl(
        path,
        [
            {
                "fme_transformer": "Reprojector",
                "fme_category": "Geometry",
                "fme_description": "Reprojects features",
                "geostudio_equivalent": "transform.reproject",
                "engine": "duckdb",
                "engine_license": "MIT",
                "coverage_status": "implemented",
                "usage_frequency": "courant",
                "notes": "",
            }
        ],
    )
    rows = load_rows(path)
    assert rows == [
        Row(
            fme_transformer="Reprojector",
            fme_category="Geometry",
            fme_description="Reprojects features",
            geostudio_equivalent="transform.reproject",
            engine="duckdb",
            engine_license="MIT",
            coverage_status="implemented",
            usage_frequency="courant",
            notes="",
        )
    ]


@pytest.mark.parametrize(
    "status", ["not_a_real_status", "planned_otb", "unknown", "license_blocked", "planned_duckdb"]
)
def test_load_rows_rejects_unknown_coverage_status(tmp_path, status):
    """E02 : la piste Orfeo ToolBox est close (3 lignes reclassées out_of_scope) —
    `planned_otb` n'est plus un statut admis. E03 : les 3 `unknown` sont tranchés,
    le statut disparaît. E04 : idem pour les 10 `license_blocked`. E01 : la piste
    « planned_duckdb » est close (5 lignes reclassées out_of_scope)."""
    path = tmp_path / "matrice.jsonl"
    _write_jsonl(
        path,
        [
            {
                "fme_transformer": "X",
                "fme_category": "Geometry",
                "fme_description": "d",
                "geostudio_equivalent": None,
                "engine": "n/a",
                "engine_license": "",
                "coverage_status": status,
                "usage_frequency": "inconnu",
                "notes": "",
            }
        ],
    )
    with pytest.raises(ValueError, match="coverage_status inconnu"):
        load_rows(path)


def test_load_rows_reports_malformed_json_with_line_number(tmp_path):
    path = tmp_path / "matrice.jsonl"
    path.write_text("{not json}\n", encoding="utf-8")
    with pytest.raises(ValueError, match=r"matrice\.jsonl:1"):
        load_rows(path)


def _row(**overrides) -> Row:
    base = dict(
        fme_transformer="Reprojector",
        fme_category="Geometry",
        fme_description="d",
        geostudio_equivalent="transform.reproject",
        engine="duckdb",
        engine_license="MIT",
        coverage_status="implemented",
        usage_frequency="courant",
        notes="",
    )
    base.update(overrides)
    return Row(**base)


def test_check_rows_accepts_existing_duckdb_op():
    rows = [_row(geostudio_equivalent="transform.reproject")]
    errors = check_rows(rows, ops={"transform.reproject": {}}, qgis_algorithms={})
    assert errors == []


def test_check_rows_rejects_unknown_duckdb_op():
    rows = [_row(geostudio_equivalent="transform.nonexistent")]
    errors = check_rows(rows, ops={"transform.reproject": {}}, qgis_algorithms={})
    assert len(errors) == 1
    assert "transform.nonexistent" in errors[0]


def test_check_rows_accepts_existing_qgis_algorithm():
    rows = [
        _row(
            engine="qgis",
            coverage_status="qgis_frozen",
            geostudio_equivalent="gdal:contour",
        )
    ]
    errors = check_rows(rows, ops={}, qgis_algorithms={"gdal:contour": {}})
    assert errors == []


def test_check_rows_rejects_unknown_qgis_algorithm():
    rows = [
        _row(
            engine="qgis",
            coverage_status="qgis_frozen",
            geostudio_equivalent="qgis:doesnotexist",
        )
    ]
    errors = check_rows(rows, ops={}, qgis_algorithms={"gdal:contour": {}})
    assert len(errors) == 1
    assert "qgis:doesnotexist" in errors[0]


def test_check_rows_rejects_premature_gdal_engine_claim():
    rows = [
        _row(
            engine="gdal",
            coverage_status="implemented",
            geostudio_equivalent="reader.gdal.whatever",
        )
    ]
    errors = check_rows(rows, ops={}, qgis_algorithms={})
    assert len(errors) == 1
    assert "gdal" in errors[0]


def test_check_rows_rejects_premature_rust_engine_claim():
    rows = [
        _row(
            engine="rust:geo",
            coverage_status="implemented",
            geostudio_equivalent="transform.something",
        )
    ]
    errors = check_rows(rows, ops={}, qgis_algorithms={})
    assert len(errors) == 1
    assert "rust:geo" in errors[0]


def test_check_rows_accepts_planned_status_for_new_engine():
    rows = [
        _row(
            engine="gdal",
            coverage_status="planned_gdal",
            geostudio_equivalent="reader.gdal.whatever",
        )
    ]
    errors = check_rows(rows, ops={}, qgis_algorithms={})
    assert errors == []


def test_render_md_contains_summary_and_detail():
    rows = [_row()]
    rendered = render_md(rows)
    assert "Reprojector" in rendered
    assert "`implemented`" in rendered
    assert "`duckdb`" in rendered


def test_render_md_escapes_pipe_in_notes():
    rows = [
        _row(
            fme_transformer="StringConcatenator",
            notes="CONCAT(a, '-', b) ou opérateur || — fonction DuckDB",
        )
    ]
    rendered = render_md(rows)
    detail_line = next(line for line in rendered.splitlines() if "StringConcatenator" in line)
    assert "\\|\\|" in detail_line
    # Le tableau markdown ne doit pas gagner de colonnes supplémentaires :
    # seuls les 9 `|` délimiteurs des 8 cellules doivent rester non échappés
    # — le `||` littéral des notes doit apparaître comme `\|\|`, jamais
    # comme un `|` nu qui créerait deux colonnes fantômes.
    unescaped_pipes = re.findall(r"(?<!\\)\|", detail_line)
    # Tableau par catégorie : 7 cellules (Catégorie retirée, portée par le
    # titre de section ### <Catégorie>) → 8 délimiteurs `|` non échappés.
    assert len(unescaped_pipes) == 8


def _make_repo(tmp_path, rows) -> pathlib.Path:
    revue = tmp_path / "docs" / "revue"
    revue.mkdir(parents=True)
    _write_jsonl(revue / "matrice-couverture-fme.jsonl", rows)
    return tmp_path


def test_main_check_passes_with_real_ops_catalog(tmp_path):
    repo = _make_repo(
        tmp_path,
        [
            {
                "fme_transformer": "Reprojector",
                "fme_category": "Geometry",
                "fme_description": "d",
                "geostudio_equivalent": "transform.reproject",
                "engine": "duckdb",
                "engine_license": "MIT",
                "coverage_status": "implemented",
                "usage_frequency": "courant",
                "notes": "",
            }
        ],
    )
    assert main(["--repo", str(repo), "--check"]) == 0


def test_main_check_fails_on_unknown_op(tmp_path):
    repo = _make_repo(
        tmp_path,
        [
            {
                "fme_transformer": "Bogus",
                "fme_category": "Geometry",
                "fme_description": "d",
                "geostudio_equivalent": "transform.does_not_exist",
                "engine": "duckdb",
                "engine_license": "MIT",
                "coverage_status": "implemented",
                "usage_frequency": "courant",
                "notes": "",
            }
        ],
    )
    assert main(["--repo", str(repo), "--check"]) == 1


def test_main_write_renders_markdown(tmp_path):
    repo = _make_repo(
        tmp_path,
        [
            {
                "fme_transformer": "Reprojector",
                "fme_category": "Geometry",
                "fme_description": "d",
                "geostudio_equivalent": "transform.reproject",
                "engine": "duckdb",
                "engine_license": "MIT",
                "coverage_status": "implemented",
                "usage_frequency": "courant",
                "notes": "",
            }
        ],
    )
    assert main(["--repo", str(repo), "--write"]) == 0
    rendered = (repo / "docs" / "revue" / "matrice-couverture-fme.md").read_text(encoding="utf-8")
    assert "Reprojector" in rendered


def test_qgis_reference_lives_outside_the_image():
    """CORE-17/DATA-22 : le référentiel QGIS n'est plus livré dans app/ (image) ; seul le CLI
    de matrice le lit."""
    from scripts import fme_coverage_cli

    core = pathlib.Path(__file__).resolve().parents[1]
    assert not list((core / "app").rglob("qgis_algorithms*"))
    assert len(fme_coverage_cli.QGIS_ALGORITHMS) == 50


def test_committed_matrix_loads_and_has_no_planned_otb():
    """E02 : la matrice committée se charge avec les statuts admis (aucun `planned_otb`)."""
    repo = pathlib.Path(__file__).resolve().parents[2]
    rows = load_rows(repo / "docs" / "revue" / "matrice-couverture-fme.jsonl")
    assert len(rows) == 290
    assert not [r for r in rows if r.engine == "otb"]


def test_committed_matrix_has_no_unknown_and_e03_rows_are_justified():
    """E03 : NLPClassifier, NLPTrainer et TrimbleUnityConnector sont tranchés
    (out_of_scope) avec une raison écrite."""
    repo = pathlib.Path(__file__).resolve().parents[2]
    rows = {
        r.fme_transformer: r
        for r in load_rows(repo / "docs" / "revue" / "matrice-couverture-fme.jsonl")
    }
    assert not [r for r in rows.values() if r.coverage_status == "unknown"]
    for name in ("NLPClassifier", "NLPTrainer", "TrimbleUnityConnector"):
        assert rows[name].coverage_status == "out_of_scope"
        assert "E03" in rows[name].notes


E04_ROWS = (
    "Autodesk AutoCAD DWG",
    "Esri Geodatabase (ArcSDE, entreprise)",
    "ER Mapper ECW",
    "RIEGL Laser Scan Database (RDB)",
    "Autodesk Revit",
    "Extensis MrSID",
    "IBMMQConnector",
    "ProjectWiseWSGConnector",
    "CityEngineModelGenerator",
    "RCaller",
)


def test_committed_matrix_has_no_license_blocked_and_e04_rows_are_justified():
    """E04 : les 10 `license_blocked` sont réexaminés — aucune alternative sous
    licence compatible n'existe, retrait définitif (out_of_scope) documenté avec
    un contournement."""
    repo = pathlib.Path(__file__).resolve().parents[2]
    rows = {
        r.fme_transformer: r
        for r in load_rows(repo / "docs" / "revue" / "matrice-couverture-fme.jsonl")
    }
    assert not [r for r in rows.values() if r.coverage_status == "license_blocked"]
    for name in E04_ROWS:
        assert rows[name].coverage_status == "out_of_scope"
        assert "E04" in rows[name].notes
        assert "Contournement" in rows[name].notes


E05_RESTORED = {
    "RasterResampler": "transform.rasterResample",
    "RasterHillshader": "transform.rasterTerrain",
    "RasterSlopeCalculator": "transform.rasterTerrain",
    "RasterAspectCalculator": "transform.rasterTerrain",
    "RasterToPolygonCoercer": "transform.rasterToPolygons",
    "DEMGenerator": "transform.demGenerator",
}


def test_committed_matrix_e05_restored_rows_exist_and_others_are_justified():
    """E05 : les `capability_removed` à remplaçant libre (rasterio/GDAL, déjà embarqués) sont
    rétablis par une op réelle ; chaque restant porte sa raison écrite."""
    from app.pipelines.ops.contracts import OPERATIONS

    repo = pathlib.Path(__file__).resolve().parents[2]
    rows = {
        r.fme_transformer: r
        for r in load_rows(repo / "docs" / "revue" / "matrice-couverture-fme.jsonl")
    }
    for name, op in E05_RESTORED.items():
        assert rows[name].coverage_status == "implemented"
        assert rows[name].geostudio_equivalent == op and op in OPERATIONS
    removed = [r for r in rows.values() if r.coverage_status == "capability_removed"]
    assert len(removed) == 18
    assert all("E05" in r.notes for r in removed)
    # Piège 12 (revue E05) : une raison « dépendance absente » doit nommer un module réellement
    # absent de l'environnement — shapely (GEOS) triangule, il ne justifie aucun retrait.
    for r in removed:
        assert "Delaunay" not in r.notes.split("E05 2026-12-23")[-1], r.fme_transformer


def test_committed_matrix_has_no_planned_duckdb():
    """E01 : la matrice committée se charge avec les statuts admis (aucun `planned_duckdb`)."""
    repo = pathlib.Path(__file__).resolve().parents[2]
    rows = load_rows(repo / "docs" / "revue" / "matrice-couverture-fme.jsonl")
    assert not [r for r in rows if r.coverage_status == "planned_duckdb"]
    assert {r.fme_transformer for r in rows if r.coverage_status == "out_of_scope"} >= {
        "PythonCaller",
        "HDFSConnector",
        "TrimbleConnectConnector",
    }
