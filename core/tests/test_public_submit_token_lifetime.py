# SPDX-License-Identifier: Apache-2.0
"""REV-442 : le jeton de collecte est un porteur dans l'URL par conception ;
son échéance maximale est raccourcie à 90 jours (lien de partage : 30 jours)."""

import pytest
from pydantic import ValidationError

from app.public_submit.routes import TokenCreate


def test_collection_token_lifetime_capped_at_90_days():
    assert TokenCreate(name="n", expiresInDays=90, maxSubmissions=1).expiresInDays == 90
    with pytest.raises(ValidationError):
        TokenCreate(name="n", expiresInDays=91, maxSubmissions=1)
