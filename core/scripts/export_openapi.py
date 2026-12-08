# SPDX-License-Identifier: Apache-2.0
"""Export du contrat OpenAPI (CORE-02, GEO-02).

Le document publié décrit TOUTES les surfaces : chaque garde `if is_x_enabled():` de
`app/bootstrap/wiring.py` est allumée le temps de l'export (test_export_openapi vérifie que la
liste est complète). Aucun lien présigné n'est signé et rien ne se connecte : les valeurs posées
ici ne servent qu'à franchir les gardes de démarrage et sont retirées après l'export.
"""

import contextlib
import json
import os
import sys
from collections.abc import Iterator

# Expression de garde telle qu'écrite dans app/bootstrap/wiring.py → variable qui l'allume.
FLAG_FUNCTIONS: dict[str, str] = {
    "is_etl_enabled": "CORE_ETL_ENABLED",
    "is_export_enabled": "CORE_EXPORT_ENABLED",
    "is_appexport_enabled": "CORE_APPEXPORT_ENABLED",
    "ows_routes.is_ows_enabled": "CORE_OWS_ENABLED",
    "wms_routes.is_wms_enabled": "CORE_OWS_WMS_ENABLED",
    "is_tileset3d_enabled": "CORE_TILESET3D_ENABLED",
    "is_terrain3d_enabled": "CORE_TERRAIN3D_ENABLED",
    "is_raster_enabled": "CORE_RASTER_ENABLED",
    "is_copilot_enabled": "CORE_LLM_PROVIDER",
    "is_admin_tools_enabled": "CORE_ADMIN_TOOLS_ENABLED",
}

CONTRACT_ENV: dict[str, str] = {
    **{name: "true" for name in FLAG_FUNCTIONS.values()},
    "CORE_LLM_PROVIDER": "openai",  # le copilote s'allume par la présence d'un fournisseur
    # Gardes de démarrage : le contrat ne dépend pas de ces valeurs, l'export ne se connecte jamais.
    "CORE_ADMIN_TOOLS_TOKEN_SECRET": "openapi-export-only",  # reject_admin_tools_without_secret
    "S3_PUBLIC_ENDPOINT_URL": "http://localhost:9000",  # REV-315 (CI api-types-drift)
    "DATABASE_URL": "postgresql+psycopg://openapi:openapi@localhost:5432/openapi",  # CORE-04
}

# Interrupteurs `*_ENABLED` qui ne montent aucun routeur : hors contrat OpenAPI, avec la raison.
NON_ROUTER_FLAGS: dict[str, str] = {
    "CORE_PIPELINE_FILE_IO_ENABLED": "ops reader.file/writer.file, pas de route",
    "CORE_PIPELINE_EXPERIMENTAL_OPS_ENABLED": "catalogue d'ops (GET /pipelines/ops), pas de route",
    "CORE_QUOTAS_ENABLED": "applique des limites, pas de route",
    "CORE_LAKE_SNAPSHOT_ENABLED": "tâche de fond",
    "CORE_EXTERNAL_BASEMAPS_ENABLED": "fonds de carte du shell",
}


def _reset_settings() -> None:
    from app.settings import reset_settings

    reset_settings()


@contextlib.contextmanager
def contract_env() -> Iterator[None]:
    saved = {name: os.environ.get(name) for name in CONTRACT_ENV}
    os.environ.update(CONTRACT_ENV)
    _reset_settings()
    try:
        yield
    finally:
        for name, value in saved.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value
        _reset_settings()


def main(output_path: str) -> None:
    with contract_env():
        from app.main import create_app

        schema = create_app().openapi()
    with open(output_path, "w") as f:
        json.dump(schema, f, indent=2, sort_keys=True)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "openapi.json")
