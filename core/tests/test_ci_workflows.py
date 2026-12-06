"""Hygiène et chemins réels de la CI (V4, REV-400, gel desktop-etl)."""

import subprocess
import sys
import time
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]


def test_cold_install_script_enforces_the_v4_gate():
    script = (REPO / "scripts/ci/cold-install.sh").read_text()
    for needle in (
        "INSTALL_INGRESS=proxy",
        "COLD_INSTALL_BUDGET_S:-900",
        ":local",
        "@sha256:",
        "cold-install.spec.ts",
        "api/alertmanager/grafana/api/v2/alerts",
        "set-password",
    ):
        assert needle in script, needle
    assert "docker compose build" not in script and " --build" not in script


def test_alert_sink_records_every_post(tmp_path):
    out = tmp_path / "alerts.jsonl"
    proc = subprocess.Popen(
        [sys.executable, str(REPO / "scripts/ci/alert-sink.py"), str(out), "18765"]
    )
    try:
        for _ in range(50):
            try:
                req = urllib.request.Request(
                    "http://127.0.0.1:18765/alert",
                    data=b'{"status":"firing"}',
                    headers={"Content-Type": "application/json"},
                )
                assert urllib.request.urlopen(req, timeout=1).status == 200
                break
            except OSError:
                time.sleep(0.1)
        assert '"status": "firing"' in out.read_text()
    finally:
        proc.terminate()
