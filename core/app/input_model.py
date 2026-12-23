# SPDX-License-Identifier: Apache-2.0
"""Base des corps de requête (REV-449, ASVS V2.2.1).

Un champ inconnu est refusé (422) au lieu d'être ignoré en silence, et toute chaîne sans borne
propre est plafonnée à `DEFAULT_STR_MAX_LENGTH` (un `Field(max_length=...)` explicite prime).
La borne implicite est reportée dans le schéma publié (`maxLength`) : clients, DAST et contrat
OpenAPI voient la même règle que le validateur.

Les documents de config (`app.configs.schemas`) gardent leur propre base : clés inconnues
refusées à l'écriture mais tolérées à la relecture d'une config stockée.

Module bas niveau, sans dépendance `app.*`.
"""

from typing import Any

from pydantic import BaseModel, ConfigDict, GetJsonSchemaHandler
from pydantic.json_schema import JsonSchemaValue
from pydantic_core import CoreSchema

DEFAULT_STR_MAX_LENGTH = 4096
# Textes libres (description, résumé, généalogie) : borne explicite plus large.
LONG_TEXT_MAX_LENGTH = 20_000

# Formats publiés par des types non-`str` (date, UUID, octets...) : `str_max_length` ne s'y
# applique pas, le schéma ne doit donc pas l'annoncer.
_NON_STR_FORMATS = frozenset(
    {"date", "date-time", "time", "duration", "uuid", "uuid4", "binary", "password"}
)


def _bound_strings(schema: Any, limit: int) -> None:
    if isinstance(schema, list):
        for item in schema:
            _bound_strings(item, limit)
        return
    if not isinstance(schema, dict) or "$ref" in schema:
        return  # un modèle référencé publie ses propres bornes
    if (
        schema.get("type") == "string"
        and not {"maxLength", "enum", "const"} & schema.keys()
        and schema.get("format") not in _NON_STR_FORMATS
    ):
        schema["maxLength"] = limit
    for key in ("properties", "additionalProperties", "items", "prefixItems", "anyOf", "oneOf"):
        sub = schema.get(key)
        if key == "properties" and isinstance(sub, dict):
            for prop in sub.values():
                _bound_strings(prop, limit)
        elif sub is not None:
            _bound_strings(sub, limit)


class InputModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_max_length=DEFAULT_STR_MAX_LENGTH)

    @classmethod
    def __get_pydantic_json_schema__(
        cls, core_schema: CoreSchema, handler: GetJsonSchemaHandler
    ) -> JsonSchemaValue:
        json_schema = handler.resolve_ref_schema(handler(core_schema))
        limit = cls.model_config.get("str_max_length")
        if limit:  # publie la borne réellement appliquée, jamais une borne fictive
            _bound_strings(json_schema, limit)
        return json_schema
