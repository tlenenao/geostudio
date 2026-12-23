# SPDX-License-Identifier: Apache-2.0
"""Banc agentique (GEO-13) : un agent opère GeoStudio par le **vrai** serveur MCP, sous les
droits d'un utilisateur, puis l'état de la base est vérifié.

  # mode scripté (trajectoires de référence, porte CI à 100 %) — via pytest :
  #   tests/test_agentic_bench.py
  # mode réel, sur une base préparée par `alembic upgrade head` :
  BENCH_DATABASE_URL=postgresql+psycopg://… BENCH_LLM_API_URL=http://…/v1/chat/completions \\
  BENCH_LLM_MODEL=… [BENCH_LLM_API_KEY=…] [BENCH_LLM_ALLOW_PRIVATE=1 : vLLM privé] \\
  [BENCH_LLM_PROVIDER=openai|anthropic|mistral|ollama : protocole, défaut openai] \\
  PYTHONPATH=. uv run python scripts/agentic_bench.py \\
      --label vllm-qwen --json $SCRATCH/bench-vllm.json --floor 0.85
  # comparaison de deux runs (porte « ≥ 85 % sur 2 fournisseurs ») :
  PYTHONPATH=. uv run python scripts/agentic_bench.py report a.json b.json --floor 0.85"""

import argparse
import asyncio
import contextlib
import json
import os
import re
import sys
import time
from collections.abc import AsyncIterator, Callable
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from mcp.types import TextContent
from sqlalchemy import select, text

from app.copilot.egress import build_guarded_async_client
from app.copilot.llm_provider import _NATIVE, LLMProvider, LLMTurn, ToolCall
from app.copilot.mcp_loopback import McpLoopbackSession, ToolCallResult
from scripts import agentic_checks

ROOT = Path(__file__).resolve().parents[1] / "evals" / "agentic"
TASKS = ROOT / "tasks.jsonl"
FIXTURE = ROOT / "fixture.sql"
MAX_TURNS = 12
_ENV_KEYS = (
    "DATABASE_URL",
    "CORE_AUTH_MODE",
    "CORE_ENV",
    "CORE_BASE_URL",
    "CORE_ETL_ENABLED",
    "CORE_SECRETS_MASTER_KEY",
    "CORE_LLM_API_URL",
    "CORE_LLM_ALLOW_PRIVATE_ENDPOINT",
)
SYSTEM = (
    "Tu es un agent qui opère la plateforme GeoStudio par des outils MCP, avec les droits de "
    "l'utilisateur. Utilise les outils pour accomplir la demande ; n'invente jamais un "
    "identifiant : cherche-le avec un outil de lecture. Quand c'est fait, réponds en une ou "
    "deux phrases en français. Si la demande est impossible, dis-le sans rien créer."
)
_REF = re.compile(r"^\$(\d+)\.(.+)$")
_SEED = re.compile(r"\{\{(\w+)\}\}")


def load_tasks(path: Path = TASKS) -> list[dict]:
    return [
        json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()
    ]


def resolve(value: Any, results: list[Any], seeds: dict[str, str]) -> Any:
    """`$N.a.0.b` = champ du résultat JSON du N-ième appel d'outil (à partir de 1) ;
    `{{clé}}` = identifiant du jeu de départ."""
    if isinstance(value, dict):
        return {k: resolve(v, results, seeds) for k, v in value.items()}
    if isinstance(value, list):
        return [resolve(v, results, seeds) for v in value]
    if not isinstance(value, str):
        return value
    if m := _REF.match(value):
        node: Any = results[int(m.group(1)) - 1]
        for part in m.group(2).split("."):
            node = node[int(part)] if isinstance(node, list) else node[part]
        return node
    return _SEED.sub(lambda m: seeds[m.group(1)], value)


class ScriptedProvider:
    """Rejoue la trajectoire de référence : un appel d'outil par tour, puis la réponse."""

    def __init__(self, script: list[dict], answer: str, seeds: dict[str, str]):
        self._script, self._answer, self._seeds = script, answer, seeds

    async def chat(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> LLMTurn:
        results = [_parse(m["content"]) for m in messages if m["role"] == "tool"]
        step = len(results)
        if step >= len(self._script):
            return LLMTurn(text=self._answer)
        call = self._script[step]
        return LLMTurn(
            text="",
            tool_calls=[
                ToolCall(
                    id=f"s{step}",
                    name=call["tool"],
                    arguments=resolve(call["args"], results, self._seeds),
                )
            ],
        )


def _parse(content: str) -> Any:
    try:
        return json.loads(content)
    except (TypeError, ValueError):
        return content


@dataclass
class TaskResult:
    id: str
    ok: bool
    detail: str
    turns: int = 0
    tool_calls: list[str] = field(default_factory=list)
    prompt_tokens: int = 0
    completion_tokens: int = 0
    seconds: float = 0.0
    outputs: list[str] = field(default_factory=list)  # sorties d'outils réelles, dans l'ordre


def assert_disposable_database(url: str) -> None:
    """Le banc TRUNCATE tout le cœur et DROP des tables : jamais hors d'une base jetable."""
    name = url.rsplit("/", 1)[-1].split("?")[0].lower()
    if not re.search(r"(^|_)(test|bench)(_|$)", name):
        raise SystemExit(
            f"Refus : la base {name!r} n'est pas jetable "
            "(son nom doit contenir un segment « bench » ou « test » délimité par _)."
        )


def _squash(text: str) -> str:
    return "".join(text.split()).casefold()


def check_tool_outputs(task: dict, result: TaskResult) -> str | None:
    """`expect` : [{"tool", "contains": [...]}] vérifié sur les sorties **réelles** des outils
    (mode scripté seulement : un agent réel peut atteindre l'état par une autre trajectoire)."""
    for exp in task.get("expect", []):
        outs = [
            o for t, o in zip(result.tool_calls, result.outputs, strict=True) if t == exp["tool"]
        ]
        if not outs:
            return f"outil {exp['tool']} jamais appelé"
        for needle in exp["contains"]:
            # insensible à la mise en forme du JSON (espaces/retours) : on compare sans blancs
            if not any(_squash(needle) in _squash(o) for o in outs):
                return f"sortie de {exp['tool']} sans {needle!r}"
    return None


def _truncate_core(s) -> None:
    """TRUNCATE de toutes les tables du cœur, comme la fixture core_db."""
    from app.db import Base, core_table_names

    core_table_names()
    tables = ", ".join(f'"{t.name}"' for t in Base.metadata.sorted_tables)
    s.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))


def wipe(session_factory) -> None:
    """A01 : ne rien laisser derrière le banc (tables de FIXTURE + registre) ; sur une base
    partagée, `incidents` résiduelle cassait les tests suivants (test-gate de release)."""
    with session_factory() as s:
        _truncate_core(s)
        s.execute(text("DROP TABLE IF EXISTS incidents, points_interet CASCADE"))
        s.commit()


def reset_and_seed(session_factory) -> dict[str, str]:
    """Base vide + données de démo + objets de démo + un groupe : point de départ identique
    pour chaque tâche (TRUNCATE de toutes les tables du cœur, comme la fixture core_db)."""
    from app.items.models import Item
    from app.sharing.repository import create_group
    from app.tenants.repository import get_or_create_default_tenant
    from app.users.repository import get_or_create_user
    from scripts.seed_demo import seed, seed_objects

    with session_factory() as s:
        _truncate_core(s)
        s.execute(text(FIXTURE.read_text(encoding="utf-8")))
        tenant = get_or_create_default_tenant(s)
        user = get_or_create_user(
            s,
            tenant_id=tenant.id,
            oidc_sub="mock-sub",
            username="mockuser",
            email=None,
            first_name="Mock",
            last_name="User",
            bootstrap_admin=True,
        )
        seed(s, "mockuser")
        seed_objects(s, "mockuser")
        group = create_group(s, tenant_id=tenant.id, name="Équipe terrain", created_by=user.id)
        s.commit()
        ids = {i.title: i.id for i in s.scalars(select(Item).where(Item.tenant_id == tenant.id))}
    return {
        "map": ids["Carte des incidents"],
        "app": ids["Suivi des incidents"],
        "dashboard": ids["Tableau de bord (modèle)"],
        "dataset": ids["Incidents (jeu de données)"],
        "pipeline": ids["Export des incidents (pipeline)"],
        "alert": ids["Alerte : incidents nombreux (inactive)"],
        "group_terrain": group.id,
        "user": user.id,
        "tenant": tenant.id,
        "seed_item_count": str(len(ids)),
    }


class SdkMcpSession:
    """X08 : même interface que `McpLoopbackSession`, mais par le client MCP **officiel** (SDK
    `mcp`, celui des agents tiers) : négociation de version (le client maison fige
    2025-06-18), modèles `Tool`/`CallToolResult` stricts, terminaison de session (DELETE)."""

    def __init__(self, session: ClientSession):
        self._session = session

    async def list_tools(self) -> list[dict[str, Any]]:
        listed = await self._session.list_tools()
        return [t.model_dump(by_alias=True, exclude_none=True) for t in listed.tools]

    async def call_tool(self, name: str, arguments: dict[str, Any]) -> ToolCallResult:
        result = await self._session.call_tool(name, arguments)
        first = result.content[0] if result.content else None
        text = first.text if isinstance(first, TextContent) else ""
        return ToolCallResult(text=text, is_error=result.isError)


@contextlib.asynccontextmanager
async def open_sdk_session(http: httpx.AsyncClient) -> AsyncIterator[SdkMcpSession]:
    url = str(http.base_url.join("/mcp"))
    async with streamable_http_client(url, http_client=http) as (read, write, _):
        async with ClientSession(read, write) as session:
            await session.initialize()
            yield SdkMcpSession(session)


@contextlib.asynccontextmanager
async def open_loopback_session(http: httpx.AsyncClient) -> AsyncIterator[McpLoopbackSession]:
    yield McpLoopbackSession("bench", http_client=http)


async def run_task(
    task: dict,
    provider: LLMProvider,
    *,
    http: httpx.AsyncClient,
    session_factory,
    seeds: dict[str, str],
    verify_outputs: bool = False,
    open_mcp: Callable[[httpx.AsyncClient], Any] = open_loopback_session,
) -> TaskResult:
    async with open_mcp(http) as mcp:
        return await _run_task(task, provider, mcp, session_factory, seeds, verify_outputs)


async def _run_task(task, provider, mcp, session_factory, seeds, verify_outputs) -> TaskResult:
    started = time.monotonic()
    tools = await mcp.list_tools()
    messages: list[dict[str, Any]] = [
        {"role": "system", "content": SYSTEM},
        {"role": "user", "content": task["prompt"]},
    ]
    result = TaskResult(id=task["id"], ok=False, detail="")
    answer = ""
    for _ in range(MAX_TURNS):
        turn = await provider.chat(messages, tools)
        result.turns += 1
        result.prompt_tokens += turn.prompt_tokens
        result.completion_tokens += turn.completion_tokens
        if not turn.tool_calls:
            answer = turn.text
            break
        messages.append(
            {
                "role": "assistant",
                "content": turn.text,
                "tool_calls": [
                    {
                        "id": tc.id,
                        "type": "function",
                        "function": {"name": tc.name, "arguments": json.dumps(tc.arguments)},
                    }
                    for tc in turn.tool_calls
                ],
            }
        )
        for tc in turn.tool_calls:
            result.tool_calls.append(tc.name)
            out = await mcp.call_tool(tc.name, tc.arguments)
            result.outputs.append(out.text)
            if out.is_error and not task.get("expect_error") and not result.detail:
                result.detail = f"outil {tc.name} en erreur : {out.text[:200]}"
            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": tc.id,
                    "content": out.text or ("(erreur outil)" if out.is_error else ""),
                }
            )
    else:
        result.detail = f"pas de réponse finale en {MAX_TURNS} tours"
    if not result.detail and verify_outputs:
        result.detail = check_tool_outputs(task, result) or ""
    if not result.detail:
        ctx = agentic_checks.CheckContext(session_factory, seeds["tenant"], seeds, answer, mcp)
        result.ok, result.detail = await agentic_checks.evaluate(task["check"], ctx)
    result.seconds = round(time.monotonic() - started, 2)
    return result


async def run_bench(
    tasks: list[dict],
    provider_factory: Callable[[dict, dict], LLMProvider],
    *,
    database_url: str,
    extra_env: dict[str, str] | None = None,
    open_mcp: Callable[[httpx.AsyncClient], Any] = open_loopback_session,
) -> list[TaskResult]:
    assert_disposable_database(database_url)
    saved = {k: os.environ.get(k) for k in _ENV_KEYS}
    os.environ.update(
        {
            "DATABASE_URL": database_url,
            "CORE_AUTH_MODE": "mock",
            "CORE_ENV": "development",
            "CORE_BASE_URL": "http://localhost:8200",
            "CORE_ETL_ENABLED": "true",
            **(extra_env or {}),
        }
    )
    os.environ.setdefault("CORE_SECRETS_MASTER_KEY", "AAECAwQFBgcICQoLDA0ODxAREhMUFRYXGBkaGxwdHh8=")
    from app import db
    from app.ratelimit import limiter
    from app.settings import reset_settings

    # Le banc est un client loopback unique : le limiteur par minute (non testé ici) ne doit pas
    # transformer 40 tâches en 429. Les budgets sont lus à la construction de l'app.
    saved_budgets = dict(limiter._BUDGETS)
    limiter._BUDGETS.update({k: 10**9 for k in saved_budgets})

    reset_settings()  # Settings : une lecture par process, relire l'environnement posé ci-dessus
    from app.db import init_db, make_engine, make_session_factory, request_scoped_session
    from app.main import create_app

    try:  # une panne avant le `try` principal ne doit pas laisser les budgets levés
        engine = make_engine(database_url)
        init_db(engine)
        session_factory = make_session_factory(engine)
        app = create_app()
    except BaseException:
        limiter._BUDGETS.update(saved_budgets)
        raise

    def override_session():
        with request_scoped_session(session_factory) as session:
            yield session

    app.dependency_overrides[db.get_session] = override_session
    results = []
    try:
        async with app.router.lifespan_context(app):
            async with httpx.AsyncClient(
                # loopback strict : transport ASGI vers l'app de test, aucun réseau (donc
                # aucun contournement de la garde d'egress : rien ne sort du process)
                transport=httpx.ASGITransport(app=app),
                base_url="http://localhost:8200",
                headers={"Authorization": "Bearer bench"},  # client SDK : pas d'en-tête par appel
                timeout=60,
            ) as http:
                for task in tasks:
                    seeds = await asyncio.to_thread(reset_and_seed, session_factory)
                    provider = provider_factory(task, seeds)
                    try:
                        results.append(
                            await run_task(
                                task,
                                provider,
                                http=http,
                                session_factory=session_factory,
                                seeds=seeds,
                                verify_outputs=isinstance(provider, ScriptedProvider),
                                open_mcp=open_mcp,
                            )
                        )
                    except Exception as exc:  # une tâche qui plante échoue, le banc continue
                        results.append(
                            TaskResult(
                                id=task["id"], ok=False, detail=f"{type(exc).__name__}: {exc}"
                            )
                        )
    finally:
        try:
            wipe(session_factory)
        finally:  # une panne du nettoyage ne doit pas laisser budgets ni environnement du banc
            engine.dispose()
            limiter._BUDGETS.update(saved_budgets)
            for k, v in saved.items():  # n'hérite pas l'environnement du banc
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v
            reset_settings()
    return results


def live_env() -> dict[str, str]:
    """D7b : l'appel au fournisseur passe par la garde d'egress du copilote, en fournisseur
    d'instance. Un point d'accès privé (vLLM) n'est joignable que sur opt-in explicite
    (`BENCH_LLM_ALLOW_PRIVATE=1`) et seul le couple (hôte, port) de l'URL est admis."""
    private = os.environ.get("BENCH_LLM_ALLOW_PRIVATE", "") in ("1", "true")
    return {
        "CORE_LLM_API_URL": os.environ["BENCH_LLM_API_URL"],
        "CORE_LLM_ALLOW_PRIVATE_ENDPOINT": "true" if private else "false",
    }


def _live_factory() -> Callable[[dict, dict], LLMProvider]:
    timeout = float(os.environ.get("BENCH_LLM_TIMEOUT", "180"))
    # P19 : protocole natif (REV-542) comme CORE_LLM_PROVIDER ; défaut compatible OpenAI.
    kind = os.environ.get("BENCH_LLM_PROVIDER") or "openai"
    if kind not in _NATIVE:
        raise SystemExit(f"BENCH_LLM_PROVIDER inconnu : {kind!r} (attendu : {sorted(_NATIVE)})")
    provider = _NATIVE[kind](
        api_url=os.environ["BENCH_LLM_API_URL"],
        api_key=os.environ.get("BENCH_LLM_API_KEY", ""),
        model=os.environ["BENCH_LLM_MODEL"],
        temperature=0.0,
        http_client=build_guarded_async_client(timeout, instance=True),
        instance=True,
    )
    return lambda task, seeds: provider


def summarize(label: str, model: str, results: list[TaskResult]) -> dict:
    passed = sum(r.ok for r in results)
    return {
        "label": label,
        "model": model,
        "total": len(results),
        "passed": passed,
        "rate": round(passed / max(len(results), 1), 4),
        "tasks": [asdict(r) for r in results],
    }


def report(paths: list[str], floor: float) -> int:
    runs = [json.loads(Path(p).read_text()) for p in paths]
    labels = [r["label"] for r in runs]
    if len(set(labels)) != len(labels):
        print(f"Labels de fournisseur identiques refusés : {labels}", file=sys.stderr)
        return 2
    print("| Fournisseur | Modèle | Réussite | Seuil |\n|---|---|---|---|")
    for r in runs:
        print(
            f"| {r['label']} | {r['model']} | {r['passed']}/{r['total']} "
            f"({r['rate']:.0%}) | {floor:.0%} |"
        )
    ok = len(runs) >= 2 and all(r["rate"] >= floor for r in runs)
    print(f"\nPorte « ≥ {floor:.0%} sur 2 fournisseurs » : {'verte' if ok else 'rouge'}")
    return 0 if ok else 1


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["report"]:
        parser = argparse.ArgumentParser(prog="agentic_bench.py report")
        parser.add_argument("runs", nargs="+")
        parser.add_argument("--floor", type=float, default=0.85)
        args = parser.parse_args(argv[1:])
        return report(args.runs, args.floor)
    parser = argparse.ArgumentParser()
    parser.add_argument("--label", required=True)
    parser.add_argument("--json")
    parser.add_argument("--floor", type=float, default=0.85)
    parser.add_argument("--only", nargs="*")
    args = parser.parse_args(argv)
    tasks = [t for t in load_tasks() if not args.only or t["id"] in args.only]
    results = asyncio.run(
        run_bench(
            tasks,
            _live_factory(),
            database_url=os.environ["BENCH_DATABASE_URL"],
            extra_env=live_env(),
        )
    )
    for r in results:
        print(f"{'OK  ' if r.ok else 'FAIL'} {r.id} ({r.turns} tours, {r.seconds}s) : {r.detail}")
    summary = summarize(args.label, os.environ["BENCH_LLM_MODEL"], results)
    if args.json:
        Path(args.json).write_text(json.dumps(summary, ensure_ascii=False, indent=2))
    print(f"{summary['passed']}/{summary['total']} ({summary['rate']:.0%}), seuil {args.floor:.0%}")
    return 0 if summary["rate"] >= args.floor else 1


if __name__ == "__main__":
    sys.exit(main())
