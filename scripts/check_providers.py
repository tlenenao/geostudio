#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Discover provider catalogs without spending inference quota.

No inference request is made here. Catalog presence is not proof of free-tier
eligibility; all discovered models remain non-routable until separately verified.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

from provider_catalog import CatalogCache, discover_gemini, discover_openai_compatible
from free_only_gateway import FreeOnlyGateway
from repo_orchestrator import load_config


OPENAI_COMPATIBLE = {
    "openrouter": ("https://openrouter.ai/api/v1", "OPENROUTER_API_KEY"),
    "nvidia": ("https://integrate.api.nvidia.com/v1", "NVIDIA_API_KEY"),
    "groq": ("https://api.groq.com/openai/v1", "GROQ_API_KEY"),
    "kilo": ("https://ai-gateway.kilo.ai/api/v1", "KILO_API_KEY"),
}


def main() -> int:
    results = []
    configured_count = 0
    failed_count = 0
    required = {item.strip().lower() for item in os.getenv("REQUIRED_PROVIDERS", "").split(",") if item.strip()}
    cache = CatalogCache(Path(os.getenv('GEOSTUDIO_CATALOG_CACHE', '.git/geostudio-reviewer/catalog.sqlite3')))
    for provider, (base_url, secret_name) in OPENAI_COMPATIBLE.items():
        if not os.getenv(secret_name):
            missing_required = provider in required
            failed_count += int(missing_required)
            results.append({"provider": provider,
                            "status": "missing_required_credential" if missing_required else "not_configured",
                            "expected_secret": secret_name if missing_required else None})
            continue
        configured_count += 1
        try:
            models = discover_openai_compatible(provider, base_url, secret_name)
            cache.put(provider, models)
            results.append({
                "provider": provider, "status": "catalog_ok",
                "discovered_models": len(models),
                "free_tier_eligible": 0, "account_access": "authenticated_catalog",
                "note": "Authenticated catalog access only; free-tier inference eligibility is not inferred.",
            })
        except Exception as error:
            failed_count += 1
            stale = cache.get(provider, ttl_seconds=21600, allow_stale=True)
            results.append({"provider": provider, "status": "discovery_failed",
                            "cached_models": len(stale[0]) if stale else 0,
                            "cache_age_seconds": round(stale[1]) if stale else None,
                            "cached_catalog_routable": False,
                            "error_type": type(error).__name__, "detail": str(error)[:160]})
    if os.getenv("GEMINI_API_KEY"):
        configured_count += 1
        try:
            models = discover_gemini()
            cache.put('gemini', models)
            results.append({"provider": "gemini", "status": "catalog_ok",
                            "discovered_models": len(models), "free_tier_eligible": 0,
                            "note": "ListModels does not establish free-tier eligibility or account quota."})
        except Exception as error:
            failed_count += 1
            stale = cache.get("gemini", ttl_seconds=21600, allow_stale=True)
            results.append({"provider": "gemini", "status": "discovery_failed",
                            "cached_models": len(stale[0]) if stale else 0,
                            "cache_age_seconds": round(stale[1]) if stale else None,
                            "cached_catalog_routable": False,
                            "error_type": type(error).__name__, "detail": str(error)[:160]})
    else:
        missing_required = "gemini" in required
        failed_count += int(missing_required)
        results.append({"provider": "gemini",
                        "status": "missing_required_credential" if missing_required else "not_configured",
                        "expected_secret": "GEMINI_API_KEY" if missing_required else None})
    gateway = FreeOnlyGateway(load_config())
    free_candidates = gateway._discover(force=True)
    results.append({
        "provider": "free_only_router",
        "status": "ready" if free_candidates else "no_verified_free_routes",
        "eligible_models": [
            {"provider": item.provider_id, "model": item.model_id,
             "quota_policy": item.eligibility_evidence.get("quota_policy")}
            for item in free_candidates
        ],
        "discovery_errors": gateway._discovery_errors,
        "inference_calls": 0,
        "gemini_free_tier_confirmation": os.getenv("GEMINI_FREE_TIER_CONFIRMED", "").lower() == "true",
        "gemini_free_data_use_accepted": os.getenv("GEMINI_FREE_DATA_USE_ACCEPTED", "").lower() == "true",
        "nvidia_free_data_use_accepted": os.getenv("NVIDIA_FREE_DATA_USE_ACCEPTED", "").lower() == "true",
        "openrouter_free_data_use_accepted": os.getenv("OPENROUTER_FREE_DATA_USE_ACCEPTED", "").lower() == "true",
    })
    cloudflare_candidates = [item for item in free_candidates if item.provider_id == "cloudflare"]
    results.append({
        "provider": "cloudflare",
        "status": "free_route_ready" if cloudflare_candidates else "discovery_only_or_free_plan_unconfirmed",
        "eligible_models": [item.model_id for item in cloudflare_candidates],
        "free_plan_confirmed": any(item.provider_id == "cloudflare" for item in free_candidates),
        "discovery_error": gateway._discovery_errors.get("cloudflare"),
        "free_neurons_daily_cap": 10000,
        "inference_calls": 0,
    })
    print(json.dumps({"mode": "catalog_discovery_only", "inference_calls": 0,
                      "configured_providers": configured_count,
                      "failed_providers": failed_count,
                      "results": results}, indent=2))
    # A green check must mean every configured provider authenticated successfully.
    return 0 if configured_count > 0 and failed_count == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
