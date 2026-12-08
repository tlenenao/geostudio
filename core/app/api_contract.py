# SPDX-License-Identifier: Apache-2.0
"""Annotations de stabilité du document OpenAPI (GEO-03, CORE-16, ADR 0030).

Une surface hors contrat 1.0 reste publiée (découvrable, typée) mais marquée : `x-experimental`
pour les humains et les agents, `x-stability-level: alpha` pour oasdiff, qui n'y signale pas de
rupture. Le catalogue des codes d'erreur entre dans le contrat sous forme d'enum : en retirer une
valeur devient une rupture détectée par oasdiff.
"""

from app.error_codes import ErrorCode

# ADR 0030 § « Surfaces expérimentales ». Toute entrée ajoutée ici est justifiée dans l'ADR.
EXPERIMENTAL_PATH_PREFIXES: tuple[str, ...] = (
    "/v1/admin-tools/",  # passerelle interne du shell vers les consoles d'exploitation
    "/v1/app-exports",  # export d'app autoporté : dépend du runtime prébâti (profil appexport)
    "/v1/routing/",  # service tiers Valhalla, non livré par défaut (ADR 0025)
)

_METHODS = frozenset({"get", "put", "post", "delete", "patch", "options", "head", "trace"})


def annotate_contract(schema: dict) -> dict:
    for path, ops in schema.get("paths", {}).items():
        if not path.startswith(EXPERIMENTAL_PATH_PREFIXES):
            continue
        for method, op in ops.items():
            if method in _METHODS and isinstance(op, dict):
                op["x-experimental"] = True
                op["x-stability-level"] = "alpha"
    schema.setdefault("components", {}).setdefault("schemas", {})["ErrorCode"] = {
        "title": "ErrorCode",
        "type": "string",
        "description": (
            "Catalogue des codes d'erreur (champ `code` des réponses RFC 7807). Contrat client : "
            "une valeur n'est jamais retirée après 1.0 (ADR 0030)."
        ),
        "enum": sorted(code.value for code in ErrorCode),
    }
    return schema
