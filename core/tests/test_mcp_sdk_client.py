# SPDX-License-Identifier: Apache-2.0
"""X08 : les 20 outils MCP les plus utilisés, rejoués par le client MCP **officiel** (SDK `mcp`,
celui des agents tiers) et non par le client maison du copilote. « Plus utilisés » = fréquence
d'appel dans les trajectoires de référence du banc agentique (seule mesure d'usage du dépôt).
Chaque tâche du banc vérifie l'état de la base ou la sortie réelle de l'outil ; le client SDK
négocie la dernière version du protocole et parse les réponses avec ses modèles stricts."""

import asyncio
from collections import Counter

import pytest

from scripts import agentic_bench as bench

pytestmark = pytest.mark.postgis


def top_tools(n: int = 20) -> list[str]:
    counts = Counter(step["tool"] for t in bench.load_tasks() for step in t["script"])
    return [name for name, _ in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))[:n]]


def _run(core_db, tasks):
    return asyncio.run(
        bench.run_bench(
            tasks,
            lambda t, seeds: bench.ScriptedProvider(t["script"], t["answer"], seeds),
            database_url=core_db,
            open_mcp=bench.open_sdk_session,
        )
    )


def test_top_tools_ranking_has_twenty_distinct_tools():
    top = top_tools()
    assert len(top) == 20 == len(set(top))
    assert top[0] == "set_sharing"


def test_top_twenty_tools_behave_through_the_official_mcp_client(core_db):
    results = _run(core_db, bench.load_tasks())
    failed = [(r.id, r.detail) for r in results if not r.ok]
    assert not failed, failed
    exercised = {name for r in results for name in r.tool_calls}
    assert set(top_tools()) <= exercised


def test_tool_error_surfaces_through_the_official_client(core_db):
    r05 = next(t for t in bench.load_tasks() if t["id"] == "R05")
    [result] = _run(core_db, [dict(r05, script=[{"tool": "outil_inexistant", "args": {}}])])
    assert not result.ok and "outil outil_inexistant en erreur" in result.detail, result.detail
