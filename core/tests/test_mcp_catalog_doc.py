# SPDX-License-Identifier: Apache-2.0
"""AUD-118 : le catalogue MCP documenté est celui du registre réel (pas de dérive)."""

import pathlib

from scripts.gen_mcp_catalog import render

DOC = pathlib.Path(__file__).resolve().parents[2] / "docs/guides/mcp-outils.md"


def test_committed_catalog_matches_registry():
    assert DOC.read_text(encoding="utf-8") == render(), (
        "docs/guides/mcp-outils.md périmé : cd core && PYTHONPATH=. uv run python "
        "scripts/gen_mcp_catalog.py ../docs/guides/mcp-outils.md"
    )


def test_catalog_script_includes_pipeline_tools_in_a_fresh_process():
    """CORE-06 : le script pose CORE_ETL_ENABLED après l'import de app.* ; sans relecture de la
    configuration (cache), create_pipeline/explain_pipeline manquent. Processus neuf : le reset
    du cache de conftest ne peut pas masquer le défaut."""
    import os
    import subprocess
    import sys

    env = {k: v for k, v in os.environ.items() if k != "CORE_ETL_ENABLED"}
    env["PYTHONPATH"] = "."
    proc = subprocess.run(
        [sys.executable, "scripts/gen_mcp_catalog.py"],
        capture_output=True,
        text=True,
        env=env,
        timeout=120,
        cwd=pathlib.Path(__file__).resolve().parents[1],
    )
    assert proc.returncode == 0, proc.stderr
    assert "`create_pipeline`" in proc.stdout and "`explain_pipeline`" in proc.stdout
