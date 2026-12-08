# SPDX-License-Identifier: Apache-2.0
"""QDC-23 : tout fichier source porte son en-tête SPDX (vérifié, plus seulement conseillé)."""

import pathlib
import subprocess
import sys

REPO = pathlib.Path(__file__).resolve().parents[2]
SCRIPT = REPO / "scripts/add-license-headers.py"


def test_every_source_file_has_an_spdx_header():
    r = subprocess.run([sys.executable, str(SCRIPT), "--check"], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout


def test_check_mode_reports_a_missing_header(tmp_path):
    f = REPO / "core/app/_spdx_probe.py"
    f.write_text("x = 1\n")
    try:
        r = subprocess.run(
            [sys.executable, str(SCRIPT), "--check", str(f)], capture_output=True, text=True
        )
        assert r.returncode == 1 and "_spdx_probe.py" in r.stdout
    finally:
        f.unlink()


def test_hourly_limiter_docstring_states_the_shared_counter():
    from app.public_submit.service import HourlyLimiter

    doc = HourlyLimiter.__doc__ or ""
    assert "rate_limit_counters" in doc and "pas de partage" not in doc
