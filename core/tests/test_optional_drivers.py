# SPDX-License-Identifier: Apache-2.0
"""CORE-07 : le cœur démarre sans les pilotes des op expérimentales ; une op dont le pilote
manque échoue avec un message clair, avant toute exécution."""

import os
import pathlib
import subprocess
import sys

from app.pipelines.ops import contracts

CORE = pathlib.Path(__file__).resolve().parents[1]

BLOCKED = [
    "pymssql", "oracledb", "pymongo", "pika", "s3fs", "adlfs", "gcsfs", "aiohttp",
    "aiobotocore", "azure", "google.cloud", "google.auth", "playwright",
]  # fmt: skip

_PROBE = """
import sys
blocked = {blocked!r}
class Block:
    def find_spec(self, name, path=None, target=None):
        if any(name == b or name.startswith(b + ".") for b in blocked):
            raise ModuleNotFoundError(f"absent de l'image par défaut : {{name}}")
        return None
sys.meta_path.insert(0, Block())
import app.main, app.jobs, app.pipelines.registries, app.pipelines.runtime
print("ok")
"""


def test_core_imports_without_optional_drivers():
    env = dict(os.environ)
    env |= {
        # jamais ouverte : create_app() exige seulement une URL, l'import n'ouvre aucune base
        "DATABASE_URL": "postgresql+psycopg://x:x@localhost:1/x",
        "CORE_ENV": "development",
        "CORE_SECRETS_MASTER_KEY": "AAECAwQFBgcICQoLDA0ODxAREhMUFRYXGBkaGxwdHh8=",
    }
    result = subprocess.run(
        [sys.executable, "-c", _PROBE.format(blocked=BLOCKED)],
        cwd=CORE,
        capture_output=True,
        text=True,
        env=env,
    )
    assert result.returncode == 0 and result.stdout.strip().splitlines()[-1:] == ["ok"], (
        result.stderr
    )


def test_missing_driver_is_reported_per_op(monkeypatch):
    monkeypatch.setattr(contracts, "_importable", lambda module: module != "pymongo")
    assert contracts.missing_drivers(["reader.mongodb", "transform.reproject"]) == [
        "reader.mongodb"
    ]
    message = contracts.missing_drivers_refusal(["reader.mongodb"])
    assert "reader.mongodb" in message and "connectors" in message


def test_every_optional_driver_op_exists_and_is_experimental():
    assert set(contracts.OPTIONAL_DRIVERS) <= contracts.EXPERIMENTAL_OPS
    assert set(contracts.OPTIONAL_DRIVERS) <= set(contracts.OPERATIONS)


def test_parent_package_absent_counts_as_missing():
    assert contracts._importable("n_existe_pas_du_tout.sqlalchemy") is False
