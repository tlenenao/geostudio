# SPDX-License-Identifier: Apache-2.0
"""DATA-13 : valeur vide refusée ; clés réservées alignées sur STAT_KEYS du shell."""

import re
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.configs.schemas import DATASET_FILTER_RESERVED_KEYS, DatasetPayload


def test_empty_filter_value_is_refused():
    with pytest.raises(ValidationError, match="empty dataset filter value"):
        DatasetPayload.model_validate(
            {"source": "collection", "collectionId": "c", "filters": {"statut": " "}}
        )


def test_reserved_keys_cover_shell_stat_keys():
    ts = Path(__file__).parents[2] / "shell/src/api/domains/datasets.ts"
    m = re.search(r"STAT_KEYS[^=]*=\s*new Set\(\[(.*?)\]\)", ts.read_text(), re.S)
    assert m, "STAT_KEYS introuvable dans datasets.ts"
    shell_keys = set(re.findall(r'"([^"]+)"', m.group(1)))
    assert shell_keys and shell_keys <= DATASET_FILTER_RESERVED_KEYS
    # Sens inverse : une clé propre au cœur doit être déclarée ici (paramètres OGC API
    # Features que le shell ne traite jamais comme filtre), sinon elle a dérivé.
    core_only = {
        "limit", "offset", "cursor", "geom_intersects", "f", "format", "sortby", "datetime",
        "datetime_field", "crs", "bbox-crs", "filter", "filter-lang", "filter-crs",
    }  # fmt: skip
    assert DATASET_FILTER_RESERVED_KEYS - shell_keys == core_only
