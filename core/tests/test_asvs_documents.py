# SPDX-License-Identifier: Apache-2.0
"""D04 (REV-420, REV-426, REV-428, REV-447, REV-448) : les documents ASVS existent et leurs
valeurs restent celles du code. Chaque valeur citée sous la forme `module.NOM` = N ou
`realm:clé` = N est relue dans le code ou le realm livré : un plafond changé d'un côté sans
l'autre fait échouer (piège n° 12, le récit ne prime pas sur le code)."""

import importlib
import itertools
import json
import pathlib
import re

import pytest

from app.ratelimit.limiter import _BUDGETS
from app.settings import Settings
from app.sharing.authorization import decide

REPO = pathlib.Path(__file__).resolve().parents[2]
AUTH = REPO / "docs/securite/authentification-et-sessions.md"
AUTHZ = REPO / "docs/securite/matrice-autorisation.md"
LIMITS = REPO / "docs/guides/limites-et-validation.md"
UPLOADS = REPO / "docs/guides/televersements.md"
DOCS = (AUTH, AUTHZ, LIMITS, UPLOADS)
REALM = json.loads((REPO / "deploy/keycloak/geostudio-realm.json").read_text())

CONST = re.compile(r"`(app(?:\.\w+)+)\.(_?[A-Z][A-Z0-9_]*)` = ([\d_]+)")
REALM_VALUE = re.compile(r"`realm:(\w+)` = (\w+)")
FILE_REF = re.compile(r"`((?:core|shell|deploy|scripts|docs)/[^`:\s]+?)(?::\d+(?:-\d+)?)?`")


def _text(path: pathlib.Path) -> str:
    return path.read_text(encoding="utf-8")


@pytest.mark.parametrize("doc", (AUTH, LIMITS, UPLOADS), ids=lambda p: p.name)
def test_cited_constants_match_the_code(doc):
    found = CONST.findall(_text(doc))
    assert found, f"{doc.name} : aucune valeur `app.module.NOM` = N citée"
    for module, name, value in found:
        actual = getattr(importlib.import_module(module), name)
        assert actual == int(value.replace("_", "")), f"{module}.{name} = {actual}, doc {value}"


@pytest.mark.parametrize("doc", DOCS, ids=lambda p: p.name)
def test_cited_files_exist(doc):
    cited = set(FILE_REF.findall(_text(doc)))
    assert cited, doc.name
    missing = sorted(p for p in cited if not (REPO / p).exists())
    assert not missing, missing


@pytest.mark.parametrize("doc", DOCS, ids=lambda p: p.name)
def test_cited_settings_exist(doc):
    names = set(re.findall(r"`(CORE_[A-Z0-9_]+)`", _text(doc)))
    unknown = sorted(n for n in names if n.lower() not in Settings.model_fields)
    assert not unknown, unknown
    for name, value in re.findall(r"`(CORE_[A-Z0-9_]+)` = ([\d_]+)", _text(doc)):
        default = Settings.model_fields[name.lower()].default
        assert default == int(value.replace("_", "")), f"{name} = {default}, doc {value}"


def test_auth_doc_quotes_the_shipped_realm():
    text = _text(AUTH)
    quoted = REALM_VALUE.findall(text)
    assert len(quoted) >= 10
    for key, value in quoted:
        actual = REALM[key]
        expected = {"true": True, "false": False}.get(value, value)
        if isinstance(actual, int) and not isinstance(actual, bool):
            expected = int(value)
        assert actual == expected, f"realm {key} = {actual!r}, doc {value}"
    for heading in (
        "## Voies d'authentification",
        "## Durées de vie et délais",
        "## Sessions simultanées",
        "## Réinitialisation et perte du second facteur",
        "## Renouvellement silencieux",
        "## Anti-bourrage et verrouillage",
    ):
        assert heading in text, heading


def test_auth_doc_lists_every_openapi_security_scheme():
    schemes = json.loads(_text(REPO / "core/openapi.json"))["components"]["securitySchemes"]
    text = _text(AUTH)
    for name in schemes:
        assert f"`{name}`" in text, name


DECIDE_ROW = re.compile(
    r"^\| (item|collection) \| (oui|non) \| (oui|non) \| (oui|non) \| (\w+|—) \| "
    r"(oui|non) \| (oui|non) \| (oui|non) \| (oui|non) \|$",
    re.M,
)


def test_decide_table_is_the_function():
    rows = DECIDE_ROW.findall(_text(AUTHZ))
    assert len(rows) >= 10
    yes = {"oui": True, "non": False}
    for kind, admin, owner, public, role, *verdicts in rows:
        for action, verdict in zip(("read", "write", "delete", "share"), verdicts, strict=True):
            got = decide(
                action=action,
                kind=kind,
                is_owner=yes[owner],
                is_public=yes[public],
                is_published=False,
                roles=frozenset() if role == "—" else frozenset({role}),
                actor_is_admin=yes[admin],
            )
            assert got == yes[verdict], (kind, admin, owner, public, role, action)
    covered = {(r[0], r[4]) for r in rows}
    assert set(itertools.product(("item",), ("—", "viewer", "editor", "manager"))) <= covered


def test_limiter_budgets_table_is_the_code():
    rows = dict(re.findall(r"^\| `([\w-]+)` \| (\d+) \|", _text(LIMITS), re.M))
    assert {k: int(v) for k, v in rows.items()} == _BUDGETS


def test_uploads_doc_covers_every_upload_surface():
    text = _text(UPLOADS)
    for surface in (
        "Import de données",
        "Pièces jointes",
        "Soumission publique",
        "Vignettes",
        "Icônes de carte",
        "Tilesets 3D",
        "Raster",
        "Terrain",
        "XLSForm",
    ):
        assert surface in text, surface
    assert "## Fichier refusé ou malveillant" in text


def test_security_md_sets_remediation_delays():
    text = _text(REPO / "SECURITY.md")
    section = text.split("## Délais de correction", 1)[1].split("\n## ", 1)[0]
    for severity in ("Critique", "Haute", "Moyenne", "Basse"):
        assert re.search(rf"^\| {severity} \| \d+ jours \| \d+ jours \|", section, re.M), severity
    for gate in ("pip-audit", "Trivy", "npm audit", "Dependabot"):
        assert gate in section, gate


OTP_RUNBOOK = REPO / "docs/runbooks/2026-12-23-recuperation-otp-administrateur.md"


def test_admin_otp_recovery_runbook_matches_the_realm_setup():
    """REV-454 : un administrateur qui perd son OTP a une procédure kcadm écrite, et les noms
    qu'elle cite (realm, rôle, flux, chemin de kcadm) sont ceux qu'installe common.sh."""
    runbook = _text(OTP_RUNBOOK)
    common = _text(REPO / "scripts/lib/common.sh")
    for name in ("geostudio-admin", "geostudio admin OTP", "--realm master", "/auth"):
        assert name in common and name in runbook, name
    for step in (
        "get users -r geostudio",
        "credentials -r geostudio",
        "delete users/",
        "CONFIGURE_TOTP",
        "/logout -r geostudio",
    ):
        assert step in runbook, step
    assert re.search(r"/opt/keycloak/bin/kcadm\.sh", _text(REPO / "scripts/install.sh"))
    assert "/opt/keycloak/bin/kcadm.sh" in runbook
    assert OTP_RUNBOOK.name in _text(AUTH)
