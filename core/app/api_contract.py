# SPDX-License-Identifier: Apache-2.0
"""Annotations de stabilité du document OpenAPI (GEO-03, CORE-16, ADR 0030).

Une surface hors contrat 1.0 reste publiée (découvrable, typée) mais marquée (`experimental()`) :
`x-experimental` pour les humains et les agents, `x-stability-level: alpha` pour oasdiff, qui n'y
signale pas de rupture. Le catalogue des codes d'erreur entre dans le contrat sous forme d'enum
EXTENSIBLE (`x-extensible-enum`, ADR 0030) : en ajouter une valeur n'est pas une rupture pour
oasdiff ; en retirer une est interdit par tests/test_error_codes.py (instantané du catalogue).
"""

from fastapi import APIRouter
from fastapi.routing import APIRoute

from app.error_codes import ErrorCode


def experimental[R: APIRouter](router: R) -> R:
    """Marque toutes les opérations d'un routeur hors gel (ADR 0030 § « Surfaces expérimentales »).

    À appeler avant `include_router` : le marquage suit le routeur monté, jamais une liste de
    chemins (les routes d'OGC API Tiles vivent sous `/collections/{id}/tiles`)."""
    for route in router.routes:
        if isinstance(route, APIRoute):
            route.openapi_extra = {
                **(route.openapi_extra or {}),
                "x-experimental": True,
                "x-stability-level": "alpha",
            }
    return router


def annotate_contract(schema: dict) -> dict:
    schema.setdefault("components", {}).setdefault("schemas", {})["ErrorCode"] = {
        "title": "ErrorCode",
        "type": "string",
        "description": (
            "Catalogue des codes d'erreur (champ `code` des réponses RFC 7807). Contrat client : "
            "une valeur n'est jamais retirée après 1.0 (ADR 0030)."
        ),
        # Pas de `enum` : oasdiff y signale chaque valeur ajoutée comme rupture (ADR 0030).
        "x-extensible-enum": sorted(code.value for code in ErrorCode),
    }
    return schema
