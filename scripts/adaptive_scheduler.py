#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Persistent, explainable adaptive route scoring and inference telemetry."""
from __future__ import annotations

import sqlite3
import time
from contextlib import closing
from pathlib import Path
from typing import Any

WEIGHTS = {"quota_fit": 0.18, "latency_fit": 0.12, "reliability": 0.18,
           "output_quality": 0.15, "deadline_fit": 0.15, "diversity": 0.22}


class RoutePerformanceStore:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self._connect()) as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS route_observations (
                    id INTEGER PRIMARY KEY AUTOINCREMENT, provider_id TEXT NOT NULL,
                    account_id TEXT NOT NULL DEFAULT '', model_id TEXT NOT NULL,
                    endpoint TEXT NOT NULL DEFAULT '', task_type TEXT NOT NULL DEFAULT 'unknown',
                    prompt_chars INTEGER, requested_output_tokens INTEGER,
                    latency_ms REAL NOT NULL, first_token_ms REAL, status TEXT NOT NULL,
                    http_status INTEGER, json_valid INTEGER, truncated INTEGER, useful INTEGER,
                    input_tokens_actual INTEGER, output_tokens_actual INTEGER,
                    input_tokens_estimated INTEGER, output_tokens_estimated INTEGER,
                    created_at REAL NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_route_obs_lookup
                ON route_observations(provider_id,model_id,task_type,created_at);
            """)
            db.commit()

    def _connect(self):
        db = sqlite3.connect(self.path, timeout=20)
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("PRAGMA synchronous=FULL")
        return db

    def record(self, *, provider_id: str, model_id: str, task_type: str,
               latency_ms: float, status: str, account_id: str = "", endpoint: str = "",
               prompt_chars: int | None = None, requested_output_tokens: int | None = None,
               first_token_ms: float | None = None, http_status: int | None = None,
               json_valid: bool | None = None, truncated: bool | None = None,
               useful: bool | None = None, input_tokens_actual: int | None = None,
               output_tokens_actual: int | None = None, input_tokens_estimated: int | None = None,
               output_tokens_estimated: int | None = None, now: float | None = None) -> None:
        if not provider_id or not model_id or latency_ms < 0:
            raise ValueError("provider, model and non-negative latency are required")
        for value in (input_tokens_actual, output_tokens_actual, input_tokens_estimated, output_tokens_estimated):
            if value is not None and (not isinstance(value, int) or isinstance(value, bool) or value < 0):
                raise ValueError("token measurements must be non-negative integers or null")
        with closing(self._connect()) as db:
            db.execute("""INSERT INTO route_observations (
                provider_id,account_id,model_id,endpoint,task_type,prompt_chars,requested_output_tokens,
                latency_ms,first_token_ms,status,http_status,json_valid,truncated,useful,
                input_tokens_actual,output_tokens_actual,input_tokens_estimated,output_tokens_estimated,created_at
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""", (
                provider_id, account_id, model_id, endpoint, task_type, prompt_chars,
                requested_output_tokens, latency_ms, first_token_ms, status, http_status,
                None if json_valid is None else int(json_valid),
                None if truncated is None else int(truncated), None if useful is None else int(useful),
                input_tokens_actual, output_tokens_actual, input_tokens_estimated,
                output_tokens_estimated, time.time() if now is None else now))
            db.commit()

    def provider_share(self, provider_id: str, task_type: str, *, now: float | None = None,
                       window_seconds: int = 2592000) -> float:
        current = time.time() if now is None else now
        with closing(self._connect()) as db:
            total = db.execute("""SELECT COUNT(*) FROM route_observations
                WHERE task_type=? AND created_at>=?""", (task_type, current-window_seconds)).fetchone()[0]
            own = db.execute("""SELECT COUNT(*) FROM route_observations
                WHERE task_type=? AND provider_id=? AND created_at>=?""",
                (task_type, provider_id, current-window_seconds)).fetchone()[0]
        return own / total if total else 0.0

    def stats(self, provider_id: str, model_id: str, task_type: str = "unknown",
              *, now: float | None = None, window_seconds: int = 2592000) -> dict[str, Any]:
        current = time.time() if now is None else now
        with closing(self._connect()) as db:
            rows = db.execute("""SELECT latency_ms,status,http_status,json_valid,truncated,useful,
                input_tokens_actual,output_tokens_actual FROM route_observations
                WHERE provider_id=? AND model_id=? AND task_type=? AND created_at>=?
                ORDER BY created_at DESC LIMIT 500""",
                (provider_id, model_id, task_type, current-window_seconds)).fetchall()
        if not rows:
            return {"samples": 0, "latency_median_ms": None, "latency_mean_ms": None,
                    "latency_p95_ms": None, "success_rate": None, "timeout_rate": None,
                    "http_error_rate": None, "json_valid_rate": None, "truncation_rate": None,
                    "useful_rate": None, "input_tokens_actual": None, "output_tokens_actual": None}
        latencies = sorted(float(row[0]) for row in rows)
        def rate(index, predicate):
            known = [row[index] for row in rows if row[index] is not None]
            return sum(1 for value in known if predicate(value))/len(known) if known else None
        return {
            "samples": len(rows), "latency_median_ms": latencies[(len(latencies)-1)//2],
            "latency_mean_ms": sum(latencies)/len(latencies),
            "latency_p95_ms": latencies[min(len(latencies)-1, int((len(latencies)-1)*0.95))] if len(rows)>=20 else None,
            "success_rate": sum(1 for row in rows if row[1]=="success")/len(rows),
            "timeout_rate": sum(1 for row in rows if row[1]=="timeout")/len(rows),
            "http_error_rate": sum(1 for row in rows if row[2] is not None and row[2]>=400)/len(rows),
            "json_valid_rate": rate(3, lambda value: value==1),
            "truncation_rate": rate(4, lambda value: value==1),
            "useful_rate": rate(5, lambda value: value==1),
            "input_tokens_actual": sum(row[6] for row in rows if row[6] is not None) if any(row[6] is not None for row in rows) else None,
            "output_tokens_actual": sum(row[7] for row in rows if row[7] is not None) if any(row[7] is not None for row in rows) else None,
        }


class AdaptiveRouteScorer:
    def __init__(self, performance: RoutePerformanceStore, *, weights=None, default_latency_ms=12000):
        self.performance = performance
        self.weights = dict(WEIGHTS if weights is None else weights)
        if set(self.weights)!=set(WEIGHTS) or any(v<0 for v in self.weights.values()) or sum(self.weights.values())<=0:
            raise ValueError("scoring weights must define every component with non-negative values")
        total=sum(self.weights.values())
        self.weights={key:value/total for key,value in self.weights.items()}
        self.default_latency_ms=max(1,int(default_latency_ms))

    def evaluate(self, candidates: list[dict[str, Any]], *, task_type: str,
                 remaining_seconds: float | None = None, reviewer_reserve_seconds: float = 0,
                 now: float | None = None) -> list[dict[str, Any]]:
        evaluated=[]
        for candidate in candidates:
            stats=self.performance.stats(candidate["provider_id"],candidate["model_id"],task_type,now=now)
            samples=stats["samples"]
            latency=stats["latency_median_ms"] if samples else self.default_latency_ms
            reliability=stats["success_rate"] if samples else 0.75
            quality=stats["useful_rate"] if stats["useful_rate"] is not None else (stats["json_valid_rate"] if stats["json_valid_rate"] is not None else 0.75)
            if stats["json_valid_rate"] is not None and stats["useful_rate"] is not None:
                quality=0.5*stats["json_valid_rate"]+0.5*stats["useful_rate"]
            available=None if remaining_seconds is None else max(0,remaining_seconds-reviewer_reserve_seconds)
            components={
                "quota_fit":max(0,min(1,float(candidate.get("quota_fit",0)))),
                "latency_fit":1/(1+latency/10000),
                "reliability":max(0,min(1,reliability)),
                "output_quality":max(0,min(1,quality)),
                "deadline_fit":1 if available is None else max(0,min(1,available/max(1,latency/1000))),
                "diversity":max(0,min(1,float(candidate.get(
                    "diversity", 1.0-self.performance.provider_share(
                        candidate["provider_id"], task_type, now=now))))),
            }
            feasible=available is None or latency/1000 < available
            evaluated.append({**candidate,"score":sum(components[k]*self.weights[k] for k in self.weights),
                "components":components,"weights":dict(self.weights),"history":stats,
                "estimated_latency_ms":latency,"feasible_before_deadline":feasible,
                "decision":"scored" if feasible else "deadline_infeasible"})
        return sorted(evaluated,key=lambda x:(not x["feasible_before_deadline"],-x["score"],x["provider_id"],x["model_id"]))

    def adaptive_timeout(self, *, configured_seconds: int, remaining_seconds: float,
                         reviewer_reserve_seconds: float = 0, latency_p95_ms: float | None = None) -> int:
        usable=max(0,remaining_seconds-reviewer_reserve_seconds)
        if usable<1:return 0
        target=latency_p95_ms/1000*1.5 if latency_p95_ms else configured_seconds
        return max(1,int(min(configured_seconds,usable,max(1,target))))


def dispatch_plan(tasks: list[dict[str, Any]], *, max_concurrency: int) -> dict[str, list[dict[str, Any]]]:
    """Deterministic safe dispatch plan; never exceeds per-provider active slots."""
    if max_concurrency < 1:
        raise ValueError("max_concurrency must be positive")
    active, deferred, counts = [], [], {}
    for task in tasks:
        provider=task.get("provider_id")
        limit=max(1,int(task.get("provider_limit",1)))
        if len(active)<max_concurrency and counts.get(provider,0)<limit:
            active.append(task);counts[provider]=counts.get(provider,0)+1
        else: deferred.append(task)
    return {"parallel":active,"deferred":deferred}
