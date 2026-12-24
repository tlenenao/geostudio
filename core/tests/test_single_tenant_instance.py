# SPDX-License-Identifier: Apache-2.0
"""ADR 0037 (#277) : une instance = un tenant.

Garde le code contre une résolution de tenant partielle (pire état selon l'ADR :
promesse floue) et la documentation contre un retour de la promesse multi-tenant.
"""

import pathlib
import re

REPO = pathlib.Path(__file__).resolve().parents[2]
APP = REPO / "core/app"
SOLE_TENANT_SOURCE = APP / "tenants/repository.py"
# Jetons signés par le cœur lui-même : leur tenant_id est comparé au tenant courant,
# il ne le choisit pas.
SELF_SIGNED_TOKENS = {APP / "auth/export_tokens.py", APP / "sharing/share_links.py"}

# Créer un tenant ou en choisir un depuis la requête (en-tête, claim OIDC).
_TENANT_CREATION = re.compile(r"(?<!class )\bTenant\(|INTO\s+tenants\b|insert\(\s*Tenant\b", re.I)
_TENANT_FROM_REQUEST = re.compile(
    r"x-tenant|headers\b.*tenant|Header\(.*tenant|claims(\.get\(|\[)\s*[\"']tenant", re.I
)


def _app_sources() -> list[pathlib.Path]:
    return sorted(p for p in APP.rglob("*.py") if "__pycache__" not in p.parts)


def test_default_tenant_is_the_only_tenant_ever_created():
    offenders = [
        str(p.relative_to(REPO))
        for p in _app_sources()
        if p != SOLE_TENANT_SOURCE and _TENANT_CREATION.search(p.read_text(encoding="utf-8"))
    ]
    assert offenders == [], f"création de tenant hors {SOLE_TENANT_SOURCE.name} (ADR 0037)"


def test_no_tenant_is_resolved_from_the_request():
    offenders = [
        f"{p.relative_to(REPO)}:{n}"
        for p in _app_sources()
        if p not in SELF_SIGNED_TOKENS
        for n, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1)
        if _TENANT_FROM_REQUEST.search(line)
    ]
    assert offenders == [], "résolution de tenant partielle interdite (ADR 0037)"


def test_docs_state_one_instance_one_tenant():
    fr = ["README.md", "docs/guides/deploiement.md"]
    en = ["README.en.md", "docs/guides/deploiement.en.md"]
    for rel in fr + en:
        text = (REPO / rel).read_text(encoding="utf-8")
        assert "ADR 0037" in text, rel
        phrase = "une instance = un tenant" if rel in fr else "one instance = one tenant"
        assert phrase in text.lower(), rel
        assert not re.search(r"RLS multi-tenant|multi-tenant RLS", text), rel


def test_feature_inventory_states_single_tenant_as_assumed():
    inventory = (REPO / "docs/revue/inventaire-fonctionnalites.jsonl").read_text(encoding="utf-8")
    line = next(x for x in inventory.splitlines() if '"id": "tenants-provisionnement-' in x)
    assert "tenant unique, assumé (ADR 0037)" in line
    assert "non exposé" not in line
    adr = (REPO / "docs/adr/0037-perimetre-multi-tenant-une-instance-un-tenant.md").read_text(
        encoding="utf-8"
    )
    assert "(proposition)" not in adr.splitlines()[0]


def test_feature_inventory_does_not_promise_multi_tenant_rls():
    inventory = (REPO / "docs/revue/inventaire-fonctionnalites.jsonl").read_text(encoding="utf-8")
    assert not re.search(r"RLS multi-tenant", inventory), "promesse multi-tenant (ADR 0037, #277)"
