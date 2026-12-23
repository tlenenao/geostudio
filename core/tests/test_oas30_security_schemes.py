# SPDX-License-Identifier: Apache-2.0
"""Le document OpenAPI 3.0 OGC (/v1/api) définit les schémas de sécurité qu'il cite (ADR 0044) :
l'ETS refuse « Security scheme not defined in model »."""

from app.features.oas30 import PREFIX, derive_oas30


def test_cited_security_schemes_are_defined_in_the_30_document():
    doc31 = {
        "paths": {
            f"{PREFIX}/collections": {
                "get": {
                    "responses": {"200": {"description": "ok"}},
                    "security": [{"bearerAuth": []}, {}],
                }
            }
        },
        "components": {
            "securitySchemes": {
                "bearerAuth": {"type": "http", "scheme": "bearer"},
                "adminSession": {"type": "apiKey", "in": "cookie", "name": "x"},
            }
        },
    }
    out = derive_oas30(doc31)
    assert out["components"]["securitySchemes"] == {
        "bearerAuth": {"type": "http", "scheme": "bearer"}
    }
