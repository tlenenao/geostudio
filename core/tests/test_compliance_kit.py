# SPDX-License-Identifier: Apache-2.0
"""SEC-21 : le kit de conformité existe et la carte des flux nomme chaque sortie de données."""

from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
KIT = ROOT / "docs" / "conformite"
DOCS = [
    "README.md",
    "registre-traitements.md",
    "aipd-modele.md",
    "clauses-sous-traitance-art28.md",
    "homologation-rgs.md",
    "flux-de-donnees.md",
]
# Chaque variable qui fait sortir des données de l'instance, et son interrupteur.
EGRESS = [
    "CORE_LLM_API_URL",
    "CORE_LLM_EGRESS_ALLOWLIST",
    "CORE_EMBEDDING_API_URL",
    "CORE_EMBEDDING_EGRESS_ALLOWLIST",
    "CORE_GEOCODING_URL",
    "CORE_GEOCODING_EGRESS_ALLOWLIST",
    "CORE_EXPORT_EGRESS_ALLOWLIST",
    "CORE_ROUTING_URL",
    "CORE_EXTERNAL_BASEMAPS_ENABLED",
    "OTEL_EXPORTER_OTLP_ENDPOINT",
    "CORE_HARVEST_EGRESS_ALLOWLIST",
    "CORE_ALERTS_EGRESS_ALLOWLIST",
    "CORE_PIPELINES_EGRESS_ALLOWLIST",
    "CORE_RASTER_REFERENCE_ALLOWLIST",
]


@pytest.mark.parametrize("name", DOCS)
def test_kit_document_exists_and_is_filled(name):
    text = (KIT / name).read_text()
    assert (len(text) > 800 and "À compléter par l'exploitant" in text) or name == "README.md"


@pytest.mark.parametrize("var", EGRESS)
def test_every_egress_is_mapped(var):
    assert var in (KIT / "flux-de-donnees.md").read_text()
    assert var in (ROOT / ".env.example").read_text()  # la carte ne cite pas de variable fantôme


def test_builtin_basemap_hosts_are_mapped():
    from app.security.service import BUILTIN_BASEMAP_ORIGINS

    flows = (KIT / "flux-de-donnees.md").read_text()
    for origin in BUILTIN_BASEMAP_ORIGINS:
        assert origin.replace("https://*.", "").replace("https://", "") in flows
