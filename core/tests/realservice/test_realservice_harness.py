# SPDX-License-Identifier: Apache-2.0
"""DATA-08 : le socle des tests contre services réels saute en local, échoue en CI."""

import ipaddress
import os
import pathlib
import subprocess
import sys

from app import egress_guard

PROBE = """
import pytest, sys
sys.path.insert(0, ".")
from tests.realservice.conftest import real_url
def test_probe():
    real_url("nowhere")
"""


def _run(tmp_path, env):
    f = tmp_path / "test_probe_rs.py"
    f.write_text(PROBE)
    return subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            str(f),
            "-q",
            "-p",
            "no:cacheprovider",
            "--no-cov",
            "--rootdir",
            str(tmp_path),
        ],
        capture_output=True,
        text=True,
        env=env,
        cwd=str(tmp_path.parent),
    )


def test_missing_url_skips_locally_and_fails_in_ci(tmp_path):
    core = pathlib.Path(__file__).resolve().parents[2]
    base = {k: v for k, v in os.environ.items() if not k.startswith("CORE_TEST_NOWHERE")}
    base["PYTHONPATH"] = str(core)
    local = _run(tmp_path, {**base, "CORE_REQUIRE_REAL_SERVICES": "0"})
    assert "1 skipped" in local.stdout, local.stdout + local.stderr
    ci = _run(tmp_path, {**base, "CORE_REQUIRE_REAL_SERVICES": "1"})
    assert "1 failed" in ci.stdout and "CORE_REQUIRE_REAL_SERVICES" in ci.stdout


def test_loopback_egress_opens_loopback_only(loopback_egress):
    assert not egress_guard.is_internal(ipaddress.ip_address("127.0.0.1"))
    assert egress_guard.is_internal(ipaddress.ip_address("10.0.0.1"))
    assert egress_guard.is_internal(ipaddress.ip_address("169.254.169.254"))
