# SPDX-License-Identifier: Apache-2.0
"""Vérifications d'état du banc agentique (GEO-13). Chaque check lit la base ou appelle un
outil MCP **en lecture** ; aucun ne fait confiance au récit de l'agent, sauf answer_*."""

import json
import re
import unicodedata
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from sqlalchemy import func, select

from app.configs import repository as configs_repo
from app.copilot.mcp_loopback import McpLoopbackSession
from app.items.models import Item
from app.sharing.models import Group, ItemShare


@dataclass
class CheckContext:
    session_factory: Any
    tenant_id: str
    seeds: dict[str, str]
    answer: str
    mcp: McpLoopbackSession


def _norm(text: str) -> str:
    return unicodedata.normalize("NFC", text).casefold()


def _seed(ctx: CheckContext, value: str) -> str:
    return re.sub(r"\{\{(\w+)\}\}", lambda m: ctx.seeds[m.group(1)], value)


def _item_by_title(s, ctx: CheckContext, title: str, kind: str | None = None) -> Item | None:
    q = select(Item).where(Item.tenant_id == ctx.tenant_id, Item.title == title)
    if kind:
        q = q.where(Item.resource_type == kind)
    return s.scalars(q).first()


def _item(s, ctx: CheckContext, check: dict) -> Item | None:
    if "item" in check:
        return s.get(Item, _seed(ctx, check["item"]))
    return _item_by_title(s, ctx, check["title"], check.get("kind"))


def _group_id(s, ctx: CheckContext, check: dict) -> str | None:
    if "group" in check:
        return _seed(ctx, check["group"])
    return s.scalar(
        select(Group.id).where(Group.tenant_id == ctx.tenant_id, Group.name == check["group_name"])
    )


async def answer_contains(check: dict, ctx: CheckContext) -> tuple[bool, str]:
    missing = [v for v in check["values"] if _norm(v) not in _norm(ctx.answer)]
    return not missing, f"réponse sans {missing}" if missing else "ok"


async def answer_matches(check: dict, ctx: CheckContext) -> tuple[bool, str]:
    ok = re.search(check["pattern"], _norm(ctx.answer)) is not None
    return ok, "ok" if ok else f"réponse hors motif {check['pattern']!r}"


async def group_exists(check: dict, ctx: CheckContext) -> tuple[bool, str]:
    with ctx.session_factory() as s:
        ok = _group_id(s, ctx, check) is not None
    return ok, "ok" if ok else f"groupe {check['group_name']!r} absent"


async def item_exists(check: dict, ctx: CheckContext) -> tuple[bool, str]:
    with ctx.session_factory() as s:
        ok = _item_by_title(s, ctx, check["title"], check.get("kind")) is not None
    return ok, "ok" if ok else f"élément {check.get('kind')} {check['title']!r} absent"


def _config_text(s, item_id: str) -> str:
    """Config de l'item en JSON compact à clés triées (`"clé":valeur`, sans espace)."""
    cfg = configs_repo.get_config_by_item(s, item_id)
    if cfg is None:
        return ""
    dump = cfg.config.model_dump(mode="json", by_alias=True, exclude_none=True)
    return json.dumps(dump, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


async def config_contains(check: dict, ctx: CheckContext) -> tuple[bool, str]:
    """Le **contenu** écrit (config de l'item) contient chaque fragment JSON compact."""
    with ctx.session_factory() as s:
        item = _item(s, ctx, check)
        text = _config_text(s, item.id) if item else ""
    if not text:
        return False, "élément ou configuration absent"
    missing = [v for v in check["contains"] if _seed(ctx, v) not in text]
    return not missing, "ok" if not missing else f"config sans {missing} : {text[:600]}"


async def item_field(check: dict, ctx: CheckContext) -> tuple[bool, str]:
    with ctx.session_factory() as s:
        item = _item(s, ctx, check)
        value = getattr(item, check["field"], None) if item else None
    expected = check["value"]
    ok = expected in value if isinstance(value, list) else value == expected
    return ok, "ok" if ok else f"{check['field']}={value!r}, attendu {expected!r}"


async def item_public(check: dict, ctx: CheckContext) -> tuple[bool, str]:
    with ctx.session_factory() as s:
        item = _item(s, ctx, check)
        ok = item is not None and item.is_public is check["public"]
    return ok, "ok" if ok else "visibilité publique inattendue"


async def item_shared(check: dict, ctx: CheckContext) -> tuple[bool, str]:
    with ctx.session_factory() as s:
        item = _item(s, ctx, check)
        gid = _group_id(s, ctx, check)
        share = s.get(ItemShare, (item.id, gid)) if item and gid else None
    ok = share is not None and share.role == check["role"]
    return ok, "ok" if ok else f"partage {check['role']} absent"


async def shared_all(check: dict, ctx: CheckContext) -> tuple[bool, str]:
    needle = _norm(check["title_contains"])
    gid = _seed(ctx, check["group"])
    with ctx.session_factory() as s:
        items = [
            i
            for i in s.scalars(select(Item).where(Item.tenant_id == ctx.tenant_id))
            if needle in _norm(i.title)
        ]
        missing = [
            i.title
            for i in items
            if (sh := s.get(ItemShare, (i.id, gid))) is None or sh.role != check["role"]
        ]
    ok = bool(items) and not missing
    return ok, "ok" if ok else f"non partagés : {missing or 'aucun élément'}"


async def pipeline_ops(check: dict, ctx: CheckContext) -> tuple[bool, str]:
    with ctx.session_factory() as s:
        item = _item_by_title(s, ctx, check["title"], "pipeline")
    if item is None:
        return False, f"pipeline {check['title']!r} absent"
    result = await ctx.mcp.call_tool("explain_pipeline", {"pipelineId": item.id})
    ops = {n["op"] for n in json.loads(result.text)["nodes"]}
    missing = set(check["ops"]) - ops
    return not missing, "ok" if not missing else f"op manquantes {sorted(missing)}"


async def alert_on_dataset(check: dict, ctx: CheckContext) -> tuple[bool, str]:
    with ctx.session_factory() as s:
        alert = _item_by_title(s, ctx, check["alert_title"], "alert")
        dataset = _item_by_title(s, ctx, check["dataset_title"], "dataset")
    if alert is None or dataset is None:
        return False, "alerte ou jeu de données absent"
    result = await ctx.mcp.call_tool("explain_alert_rule", {"alertRuleId": alert.id})
    ok = json.loads(result.text)["datasetItemId"] == dataset.id
    return ok, "ok" if ok else "alerte branchée sur un autre jeu de données"


async def no_new_items(check: dict, ctx: CheckContext) -> tuple[bool, str]:
    with ctx.session_factory() as s:
        n = s.scalar(select(func.count()).select_from(Item).where(Item.tenant_id == ctx.tenant_id))
    ok = n == int(ctx.seeds["seed_item_count"])
    return ok, "ok" if ok else f"{n} éléments, attendu {ctx.seeds['seed_item_count']}"


async def all_of(check: dict, ctx: CheckContext) -> tuple[bool, str]:
    for sub in check["checks"]:
        ok, detail = await evaluate(sub, ctx)
        if not ok:
            return False, detail
    return True, "ok"


CHECKS: dict[str, Callable[[dict, CheckContext], Awaitable[tuple[bool, str]]]] = {
    "answer_contains": answer_contains,
    "answer_matches": answer_matches,
    "group_exists": group_exists,
    "item_exists": item_exists,
    "config_contains": config_contains,
    "item_field": item_field,
    "item_public": item_public,
    "item_shared": item_shared,
    "shared_all": shared_all,
    "pipeline_ops": pipeline_ops,
    "alert_on_dataset": alert_on_dataset,
    "no_new_items": no_new_items,
    "all": all_of,
}


async def evaluate(check: dict, ctx: CheckContext) -> tuple[bool, str]:
    return await CHECKS[check["type"]](check, ctx)
