# SPDX-License-Identifier: Apache-2.0
"""Daily look at the providers' public catalogues: which free models appeared or vanished. Reports, never activates.

``catalog|<provider>`` in coverage.json: {"at": epoch, "ids": [...]} (free models when the catalogue has prices, all of
them otherwise). The key of a provider is sent only when ``provider_issues`` finds none (enabled, economic gate open);
otherwise the catalogue is asked for without any key, and a refusal simply means that it is not public.
"""
from __future__ import annotations

from . import client
from .manifest import PLACEHOLDER
from .runtime import catalog_items, looks_free

EVERY = 20 * 3600
TIMEOUT = 10
MAX_IDS, MAX_ID = 1000, 200
UNWATCHED = {"aihorde"}  # volunteers' machines: its list changes every hour


def look(router, coverage: dict, now: float) -> list:
    """[(provider, appeared, gone, manifest models no longer served)] of the catalogues that changed or lack a model."""
    out = []
    for p in router.providers.values():
        key, old = f"catalog|{p.id}", coverage.get(f"catalog|{p.id}")
        old = old if isinstance(old, dict) else {}
        if p.id in UNWATCHED or (isinstance(old.get("at"), (int, float)) and now - old["at"] < EVERY):
            continue
        keyed = not router.provider_issues(p, consent=False)
        if not keyed and PLACEHOLDER.search(p.base_url):
            continue
        ids = old.get("ids")
        coverage[key] = {"at": now, "ids": ids if isinstance(ids, list) else None}
        try:
            items = catalog_items(client.list_models(p, router.env, timeout=TIMEOUT, anonymous=not keyed))
        except client.ProviderError:
            continue
        if not items:
            continue
        priced = any(isinstance(i.get("pricing"), dict) for i in items)
        new = sorted({i["id"][:MAX_ID] for i in items if not priced or looks_free(i)})[:MAX_IDS]
        coverage[key]["ids"] = new
        before = set(ids) if isinstance(ids, list) else set(new)  # first look: a baseline, not a change
        served = {i["id"].removeprefix("models/") for i in items}
        row = (p.id, sorted(set(new) - before), sorted(before - set(new)),
               sorted(m.id for m in p.models if m.id.removeprefix("models/") not in served) if p.enabled else [])
        if any(row[1:]):
            out.append(row)
    return out
