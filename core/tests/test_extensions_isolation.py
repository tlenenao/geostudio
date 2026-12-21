# SPDX-License-Identifier: Apache-2.0
"""D6 / SEC-09 : une extension tourne en sandbox ; le mode in-DOM (« trusted ») n'est accordé
qu'aux origines déclarées par l'OPÉRATEUR (CORE_EXTENSIONS_TRUSTED_ORIGINS), jamais par l'admin
du tenant."""

from app.settings import reset_settings
from tests.test_extensions_routes import GAUGE_BODY, _as, env  # noqa: F401  (fixture réexportée)

TRUSTED = {**GAUGE_BODY, "isolation": "trusted"}  # moduleUrl https://example.com/gauge.js


def _operator_trusts(monkeypatch, origins: str) -> None:
    monkeypatch.setenv("CORE_EXTENSIONS_TRUSTED_ORIGINS", origins)
    reset_settings()


def test_default_isolation_is_sandbox(env):  # noqa: F811
    app, client, _, admin, _ = env
    _as(app, admin)
    assert client.post("/v1/extensions", json=GAUGE_BODY).json()["isolation"] == "sandbox"


def test_trusted_requires_the_operator_allowlist(env, monkeypatch):  # noqa: F811
    app, client, _, admin, _ = env
    _as(app, admin)
    _operator_trusts(monkeypatch, "https://cdn.other.org")
    response = client.post("/v1/extensions", json=TRUSTED)
    assert response.status_code == 422
    assert response.json()["code"] == "extension_trusted_origin_not_allowed"


def test_trusted_is_refused_when_the_allowlist_is_empty(env):  # noqa: F811
    app, client, _, admin, _ = env
    _as(app, admin)
    assert client.post("/v1/extensions", json=TRUSTED).status_code == 422


def test_trusted_is_granted_for_an_allowlisted_origin(env, monkeypatch):  # noqa: F811
    app, client, _, admin, _ = env
    _as(app, admin)
    _operator_trusts(monkeypatch, "https://cdn.other.org, https://example.com/")
    assert client.post("/v1/extensions", json=TRUSTED).json()["isolation"] == "trusted"


def test_patch_to_trusted_is_checked_too(env):  # noqa: F811
    app, client, _, admin, _ = env
    _as(app, admin)
    client.post("/v1/extensions", json=GAUGE_BODY)
    response = client.patch(f"/v1/extensions/{GAUGE_BODY['id']}", json={"isolation": "trusted"})
    assert response.status_code == 422
    assert response.json()["code"] == "extension_trusted_origin_not_allowed"


def test_patch_moving_a_trusted_module_off_the_allowlist_is_refused(env, monkeypatch):  # noqa: F811
    app, client, _, admin, _ = env
    _as(app, admin)
    _operator_trusts(monkeypatch, "https://example.com")
    client.post("/v1/extensions", json=TRUSTED)
    response = client.patch(
        f"/v1/extensions/{GAUGE_BODY['id']}",
        json={"moduleUrl": "https://evil.example.org/g.js", "integrity": GAUGE_BODY["integrity"]},
    )
    assert response.status_code == 422
    # Revenir en sandbox reste toujours permis.
    response = client.patch(f"/v1/extensions/{GAUGE_BODY['id']}", json={"isolation": "sandbox"})
    assert response.status_code == 200
    assert response.json()["isolation"] == "sandbox"


def test_patch_isolation_null_is_refused(env):  # noqa: F811
    app, client, _, admin, _ = env
    _as(app, admin)
    client.post("/v1/extensions", json=GAUGE_BODY)
    response = client.patch(f"/v1/extensions/{GAUGE_BODY['id']}", json={"isolation": None})
    assert response.status_code == 422


def test_moving_module_off_the_allowlist_downgrades_to_sandbox(env, monkeypatch):  # noqa: F811
    app, client, _, admin, _ = env
    _as(app, admin)
    _operator_trusts(monkeypatch, "https://example.com")
    client.post("/v1/extensions", json=TRUSTED)
    _operator_trusts(monkeypatch, "")
    listed = client.get("/v1/extensions").json()["extensions"]
    assert listed[0]["isolation"] == "sandbox"  # l'opérateur a retiré sa confiance : effet immédiat


def test_unrelated_patch_still_allowed_after_the_operator_withdrew_trust(env, monkeypatch):  # noqa: F811
    app, client, _, admin, _ = env
    _as(app, admin)
    _operator_trusts(monkeypatch, "https://example.com")
    client.post("/v1/extensions", json=TRUSTED)
    _operator_trusts(monkeypatch, "")
    response = client.patch(f"/v1/extensions/{GAUGE_BODY['id']}", json={"label": "Autre"})
    assert response.status_code == 200
    assert response.json()["isolation"] == "sandbox"


def test_json_edit_resending_the_same_module_url_after_trust_withdrawn(env, monkeypatch):  # noqa: F811
    # Revue finale m1 : l'éditeur JSON du manifeste renvoie toujours `moduleUrl`, même inchangé.
    app, client, _, admin, _ = env
    _as(app, admin)
    _operator_trusts(monkeypatch, "https://example.com")
    client.post("/v1/extensions", json=TRUSTED)
    _operator_trusts(monkeypatch, "")
    response = client.patch(
        f"/v1/extensions/{GAUGE_BODY['id']}",
        json={"label": "Autre", "moduleUrl": GAUGE_BODY["moduleUrl"]},
    )
    assert response.status_code == 200
    assert response.json()["isolation"] == "sandbox"


def test_isolation_is_recorded_in_the_audit(env, monkeypatch):  # noqa: F811
    # Revue T11 : l'octroi `trusted` est l'événement de sécurité de D6 ; il doit figurer au journal.
    from sqlalchemy import select

    from app.audit.models import AuditLog

    app, client, Session, admin, _ = env
    _as(app, admin)
    _operator_trusts(monkeypatch, "https://example.com")
    client.post("/v1/extensions", json=TRUSTED)
    client.patch(f"/v1/extensions/{GAUGE_BODY['id']}", json={"isolation": "sandbox"})
    with Session() as s:
        payloads = dict(
            s.execute(
                select(AuditLog.action, AuditLog.payload).where(
                    AuditLog.object_id == GAUGE_BODY["id"]
                )
            ).all()
        )
    assert payloads["extension.create"]["isolation"] == "trusted"
    assert payloads["extension.update"]["isolation"] == "sandbox"
