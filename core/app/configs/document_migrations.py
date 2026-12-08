# SPDX-License-Identifier: Apache-2.0
"""Migrateurs montants des documents déclaratifs (GEO-04, ADR 0030).

`schemaVersion` absent = 1 (forme écrite par la 0.2). Règles d'une étape `STEPS[n]` (n → n+1) :
pure (aucune I/O), idempotente sur un document déjà au format n+1 (un client peut omettre le
tampon), testée sur le corpus `tests/fixtures/documents_v0_2/`. `upgrade_document` copie le
document avant la première étape : les étapes peuvent muter leur argument.

Hors périmètre du migrateur : le widget carte inline de la 0.2 (props `center`/`zoom`…) devient un
item `map` référencé (D13) par la migration de DONNÉES 0251, qui crée des items (I/O, tenant,
propriétaire) : une étape pure n'en est pas capable. Le corpus inline est volontairement accepté
tel quel par le contrat courant (le document reste valide avant ou sans passage de 0251).
"""

import copy
from collections.abc import Callable
from typing import Any

LEGACY_SCHEMA_VERSION = 1
CURRENT_SCHEMA_VERSION = 2


class SchemaVersionError(ValueError):
    pass


class UnsupportedSchemaVersion(SchemaVersionError):
    """Document plus récent que ce serveur : 422 à l'écriture, 409 à la relecture (ADR 0030)."""

    def __init__(self, version: int) -> None:
        super().__init__(
            f"schemaVersion {version} is newer than the supported {CURRENT_SCHEMA_VERSION}"
        )
        self.version = version


def _v1_to_v2(doc: dict[str, Any]) -> dict[str, Any]:
    # La clé `version` de la 0.2 valait toujours 1 et n'était jamais lue : elle prêtait à
    # confusion avec la révision stockée (`ConfigRead.version`, If-Match).
    # Remplacée par schemaVersion.
    doc.pop("version", None)
    return doc


STEPS: dict[int, Callable[[dict[str, Any]], dict[str, Any]]] = {1: _v1_to_v2}


def upgrade_document(data: dict[str, Any]) -> dict[str, Any]:
    version = data.get("schemaVersion", LEGACY_SCHEMA_VERSION)
    if isinstance(version, bool) or not isinstance(version, int) or version < LEGACY_SCHEMA_VERSION:
        raise SchemaVersionError(f"schemaVersion must be an integer >= {LEGACY_SCHEMA_VERSION}")
    if version > CURRENT_SCHEMA_VERSION:
        raise UnsupportedSchemaVersion(version)
    if version == CURRENT_SCHEMA_VERSION and "schemaVersion" in data:
        return data
    doc = copy.deepcopy(data)
    while version < CURRENT_SCHEMA_VERSION:
        doc = STEPS[version](doc)
        version += 1
    doc["schemaVersion"] = CURRENT_SCHEMA_VERSION
    return doc
