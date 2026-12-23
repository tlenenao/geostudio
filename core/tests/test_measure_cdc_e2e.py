# SPDX-License-Identifier: Apache-2.0
"""REV-368 : la mesure de bout en bout passe par le vrai flush (GeoParquet + envoi S3) et
relit le lac pour prouver qu'aucune ligne n'est perdue ni dupliquée."""

import os
import shutil

import pytest

from scripts.measure_cdc_consumer_throughput import run_e2e


class _DirS3:
    """Client S3 minimal sur un répertoire : upload_file / download_file seulement."""

    def __init__(self, root):
        self.root = root

    def upload_file(self, local_path, bucket, key):
        dest = os.path.join(self.root, bucket, key)
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        shutil.copyfile(local_path, dest)

    def download_file(self, bucket, key, local_path):
        shutil.copyfile(os.path.join(self.root, bucket, key), local_path)


@pytest.mark.postgis
def test_e2e_measure_lands_every_row_once_in_the_lake(tmp_path):
    raw_dsn = os.environ["CORE_TEST_DATABASE_URL"].replace("postgresql+psycopg://", "postgresql://")
    report = run_e2e(
        raw_dsn,
        n=1200,
        slot=f"test_measure_e2e_{os.getpid()}",
        s3_client=_DirS3(str(tmp_path)),
        bucket="cdc",
    )
    assert report["rows_in_lake"] == 1200
    assert report["distinct_pk_in_lake"] == 1200
    # FLUSH_MAX_ROWS = 500 : deux flushs pleins puis le flush final du reliquat.
    assert report["files"] == 3
