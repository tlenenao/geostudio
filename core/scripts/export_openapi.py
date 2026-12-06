import json
import os
import sys


def main(output_path: str) -> None:
    # Export de documentation, aucun lien présigné n'est signé : la garde de démarrage
    # REV-315 (S3_PUBLIC_ENDPOINT_URL vide) ne doit pas bloquer la génération (CI
    # api-types-drift). Posé le temps de l'export seulement : un setdefault à l'import
    # fuirait dans toute la suite de tests qui importe ce module.
    # Idem DATABASE_URL (CORE-04 : create_app refuse de démarrer sans) : l'export
    # OpenAPI ne se connecte jamais, une URL psycopg factice suffit.
    placeholders = {
        "S3_PUBLIC_ENDPOINT_URL": "http://localhost:9000",
        "DATABASE_URL": "postgresql+psycopg://openapi:openapi@localhost:5432/openapi",
    }
    added = [k for k in placeholders if k not in os.environ]
    for k in added:
        os.environ[k] = placeholders[k]
    try:
        from app.main import create_app
        from app.settings import reset_settings

        reset_settings()  # cache possiblement rempli sans les placeholders
        app = create_app()
        with open(output_path, "w") as f:
            json.dump(app.openapi(), f, indent=2, sort_keys=True)
    finally:
        for k in added:
            del os.environ[k]
        from app.settings import reset_settings

        reset_settings()


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "openapi.json")
