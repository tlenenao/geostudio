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
