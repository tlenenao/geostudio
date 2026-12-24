# SPDX-License-Identifier: Apache-2.0
"""CodeQL py/path-injection (alerte 9379, samples.py) : `sample_id` vient de la route mais n'atteint
le chemin `DATA_DIR / f"{sample_id}.geojson"` qu'après appartenance exacte au dict fermé `SAMPLES`
(égalité de chaînes) ; tout autre identifiant est un 404 avant toute lecture disque."""

from pathlib import Path

import pytest

from app.errors import ApiError
from app.starter import samples

ATTACKS = [
    "../../etc/passwd",
    "..%2F..%2Fetc%2Fpasswd",
    "/etc/passwd",
    "communes/../../../etc/passwd",
    "communes\x00",
    "./communes",
    "COMMUNES",
    "",
]


class _NoSession:
    def __getattr__(self, name):
        raise AssertionError(f"session.{name} atteint avant le refus")


def test_sample_paths_are_a_closed_set_under_data_dir():
    root = samples.DATA_DIR.resolve()
    for sid in samples.SAMPLES:
        path = (samples.DATA_DIR / f"{sid}.geojson").resolve(strict=True)
        assert path.parent == root and not path.is_symlink()


@pytest.mark.parametrize("sample_id", ATTACKS)
def test_unknown_sample_id_is_404_before_any_read(monkeypatch, sample_id):
    reads: list[Path] = []
    monkeypatch.setattr(samples, "require_privilege", lambda *a, **k: None)
    monkeypatch.setattr(Path, "read_bytes", lambda self: reads.append(self) or b"")
    with pytest.raises(ApiError) as exc:
        samples.load_sample(_NoSession(), user=object(), sample_id=sample_id)
    assert exc.value.status_code == 404
    assert reads == []
