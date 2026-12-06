# SPDX-License-Identifier: Apache-2.0
import json

from scripts.export_openapi import main


def test_main_writes_valid_openapi_json(tmp_path):
    output = tmp_path / "openapi.json"
    main(str(output))

    with open(output) as f:
        schema = json.load(f)

    assert schema["openapi"].startswith("3.")
    assert "/v1/configs" in schema["paths"]
    assert "/v1/me" in schema["paths"]
    assert "/health" in schema["paths"]


def test_export_runs_without_database_url(tmp_path):
    """Incantation CI api-types-drift : ni DATABASE_URL ni S3_PUBLIC_ENDPOINT_URL."""
    import os
    import subprocess
    import sys

    env = {
        k: v for k, v in os.environ.items() if k not in ("DATABASE_URL", "S3_PUBLIC_ENDPOINT_URL")
    }
    env["PYTHONPATH"] = "."
    out = tmp_path / "o.json"
    r = subprocess.run(
        [sys.executable, "scripts/export_openapi.py", str(out)],
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert r.returncode == 0, r.stderr[-800:]
