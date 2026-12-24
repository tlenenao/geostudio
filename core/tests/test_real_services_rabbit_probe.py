# SPDX-License-Identifier: Apache-2.0
"""Garde de la cause racine du « eacces » RabbitMQ en CI : la sonde `docker exec` est root par
défaut ; `rabbitmq-diagnostics` lancé avant le serveur crée un `.erlang.cookie` appartenant à
root que le serveur ne peut plus lire. Toute sonde rabbitmq doit passer `--user rabbitmq`."""

import re
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "ci" / "real-services.sh"


def test_every_rabbitmq_exec_probe_runs_as_the_rabbitmq_user():
    text = SCRIPT.read_text(encoding="utf-8").replace("\\\n", " ")
    probes = re.findall(r"docker exec[^\n]*rabbitmq-(?:diagnostics|ctl)[^\n]*", text)
    assert probes, "aucune sonde RabbitMQ trouvée : le garde ne garde plus rien"
    assert all("--user rabbitmq" in p for p in probes), probes


def test_certs_regenerates_a_cached_ca_without_key_usage(tmp_path):
    """REV-579 : un cache `realsvc` laissé par une version antérieure (CA sans keyUsage, refusée par
    Python >= 3.13 en VERIFY_X509_STRICT) ne doit pas être réutilisé."""
    import shutil
    import subprocess
    import sys

    import pytest

    if not shutil.which("openssl"):
        pytest.skip("openssl absent")
    text = SCRIPT.read_text(encoding="utf-8")
    func = text[text.index("certs() {") :]
    func = func[: func.index("\n}\n") + 3]
    certifi_stub = f'"{sys.executable}" -m certifi'
    func = func.replace(
        "$(python3 -m certifi 2>/dev/null || uv run --project core python -m certifi)",
        f"$({certifi_stub})",
    )
    old = [
        "openssl",
        "req",
        "-x509",
        "-newkey",
        "rsa:2048",
        "-nodes",
        "-days",
        "2",
        "-subj",
        "/CN=old",
    ]
    subprocess.run(
        [*old, "-keyout", str(tmp_path / "ca.key"), "-out", str(tmp_path / "ca.pem")],
        check=True,
        capture_output=True,
    )
    shutil.copy(
        tmp_path / "ca.pem", tmp_path / "server.pem"
    )  # valide >1 h : l'ancienne garde suffisait

    def run() -> None:
        subprocess.run(
            ["bash", "-c", f'set -euo pipefail\nDIR="{tmp_path}"\n{func}\ncerts'],
            check=True,
            capture_output=True,
        )

    def key_usage() -> str:
        return subprocess.run(
            ["openssl", "x509", "-noout", "-ext", "keyUsage", "-in", str(tmp_path / "ca.pem")],
            capture_output=True,
            text=True,
        ).stdout

    assert "Certificate Sign" not in key_usage()
    run()
    assert "Certificate Sign" in key_usage()
    before = (tmp_path / "ca.pem").read_bytes()
    run()  # cache désormais valide : réutilisé tel quel
    assert (tmp_path / "ca.pem").read_bytes() == before
