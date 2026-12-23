# SPDX-License-Identifier: Apache-2.0
"""REV-464 : `RelatedFeature.id` accepte toute PK mono-colonne (uuid inclus)."""

import uuid

from app.relations.schemas import RelatedFeature


def test_related_feature_accepts_uuid_pk_as_string():
    pk = uuid.uuid4()
    feat = RelatedFeature.model_validate(
        {"type": "Feature", "id": pk, "geometry": None, "properties": {}}
    )
    assert feat.model_dump(mode="json")["id"] == str(pk)


def test_related_feature_keeps_int_pk():
    assert RelatedFeature(id=7, properties={}).id == 7
