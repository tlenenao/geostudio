# SPDX-License-Identifier: Apache-2.0
"""QDC-08 : l'app démarre et se comporte selon les défauts LIVRÉS (production, OIDC,
preuve de travail exigée), pas selon la configuration permissive de la suite."""

import os

import pytest
from fastapi.testclient import TestClient

pytestmark = pytest.mark.postgis

PERMISSIVE = ("CORE_PUBLIC_SUBMIT_POW_DISABLED", "CORE_PIPELINE_EXPERIMENTAL_OPS_ENABLED")


def test_suite_defaults_are_not_permissive():
    assert not any(os.environ.get(k) for k in PERMISSIVE)


def test_app_boots_in_production_with_shipped_defaults(core_db, monkeypatch):
    for key in [k for k in os.environ if k.startswith("CORE_") and k.endswith("_ENABLED")]:
        monkeypatch.delenv(key)
    # Les deux derniers sont assouplis par conftest pour la suite historique (REV-589 t15).
    for key in (*PERMISSIVE, "CORE_DEFAULT_ROLE", "CORE_ETL_RUN_ISOLATION"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("CORE_ENV", "production")
    monkeypatch.setenv("CORE_AUTH_MODE", "oidc")
    monkeypatch.setenv("CORE_OIDC_ISSUER", "https://keycloak.test/realms/geostudio")
    # Valeurs qu'un opérateur fournit en production (non d'exemple, cf. reject_example_values) :
    # - CORE_OIDC_ISSUER : CORE_AUTH_MODE=oidc ;
    # - S3_PUBLIC_ENDPOINT_URL : require_public_s3_endpoint (REV-315) ;
    # - S3_ENDPOINT_URL/S3_ACCESS_KEY/S3_SECRET_KEY : sans elles, les routes qui dépendent du
    #   client S3 (dont /public/submit) lèvent RuntimeError au lieu de répondre.
    monkeypatch.setenv("S3_PUBLIC_ENDPOINT_URL", "https://s3.test")
    monkeypatch.setenv("S3_ENDPOINT_URL", "https://s3.test")
    monkeypatch.setenv("S3_ACCESS_KEY", "shipped-defaults-test")
    monkeypatch.setenv("S3_SECRET_KEY", "shipped-defaults-test-secret")
    from app.main import create_app
    from app.settings import get_settings
    from app.users.repository import default_role_slug

    assert default_role_slug() == "reader"
    assert get_settings().core_etl_run_isolation == "subprocess"
    client = TestClient(create_app())
    assert client.get("/health").status_code == 200
    assert client.get("/v1/items").status_code == 401  # aucun accès anonyme par défaut
    feature = '{"type": "Feature", "geometry": null, "properties": {}}'
    r = client.post("/v1/public/submit/gss_000000000000_x", data={"payload": feature})
    # Jeton inconnu : 404 exact (REV-589 t15). La preuve de travail d'un lien valide est
    # couverte par tests/test_pow.py et test_public_submit_*.py, pas par ce test de défauts livrés.
    assert r.status_code == 404 and r.json()["code"] == "submission_link_not_found"
