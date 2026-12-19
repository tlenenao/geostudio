#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
import tempfile
import unittest
from pathlib import Path
from adaptive_scheduler import AdaptiveRouteScorer, RoutePerformanceStore, dispatch_plan

class AdaptiveSchedulerTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.store=RoutePerformanceStore(Path(self.tmp.name)/"performance.sqlite3")
        self.scorer=AdaptiveRouteScorer(self.store)
    def tearDown(self): self.tmp.cleanup()
    def c(self,p,m,q=.8,d=None):
        row={"provider_id":p,"model_id":m,"quota_fit":q}
        if d is not None: row["diversity"]=d
        return row
    def obs(self,p,m,lat=1000,status="success",valid=True,useful=True,task="audit"):
        self.store.record(provider_id=p,model_id=m,task_type=task,latency_ms=lat,status=status,
                          json_valid=valid,useful=useful,now=1000)
    def rank(self,*rows,**kw): return self.scorer.evaluate(list(rows),task_type="audit",now=1000,**kw)
    def test_01_independent_routes_scored(self):
        rows=self.rank(self.c("a","m",d=1),self.c("b","m",d=.8))
        self.assertEqual(len(rows),2);self.assertIn("components",rows[0])
    def test_02_slow_high_quota_loses(self):
        self.obs("slow","m",30000);self.obs("fast","m",500)
        self.assertEqual(self.rank(self.c("slow","m",1),self.c("fast","m",.6))[0]["provider_id"],"fast")
    def test_03_instability_reduces_reliability(self):
        for _ in range(8):self.obs("stable","m")
        for _ in range(8):self.obs("unstable","m",status="timeout")
        self.assertEqual(self.rank(self.c("stable","m"),self.c("unstable","m"))[0]["provider_id"],"stable")
    def test_04_invalid_json_reduces_quality(self):
        for _ in range(8):self.obs("bad","m",valid=False,useful=False)
        self.obs("good","m")
        self.assertEqual(self.rank(self.c("bad","m"),self.c("good","m"))[0]["provider_id"],"good")
    def test_05_deadline_penalizes_slow_route(self):
        self.obs("slow","m",20000)
        self.obs("fast","m",1000)
        rows=self.rank(self.c("slow","m"),self.c("fast","m"),remaining_seconds=5)
        self.assertFalse(next(x for x in rows if x["provider_id"]=="slow")["feasible_before_deadline"])
        self.assertEqual(rows[0]["provider_id"],"fast")
    def test_06_zero_headroom_route_loses(self):
        self.assertEqual(self.rank(self.c("full","m",0),self.c("ready","m",.5))[0]["provider_id"],"ready")
    def test_07_task_specific_stats(self):
        self.obs("p","m",task="review",lat=100)
        self.assertEqual(self.store.stats("p","m","audit",now=1000)["samples"],0)
    def test_08_reviewer_reserve_adapts_timeout(self):
        self.assertEqual(self.scorer.adaptive_timeout(configured_seconds=30,remaining_seconds=20,reviewer_reserve_seconds=15),5)
    def test_09_shared_quota_fit_is_respected(self):
        self.assertEqual(self.rank(self.c("shared","m",.1),self.c("independent","m",.8))[0]["provider_id"],"independent")
    def test_10_models_are_ranked_individually(self):
        self.assertEqual({x["model_id"] for x in self.rank(self.c("p","small"),self.c("p","large"))},{"small","large"})
    def test_11_history_persists(self):
        self.obs("a","m",500);self.obs("b","m",15000)
        self.assertEqual(self.rank(self.c("a","m"),self.c("b","m"))[0]["provider_id"],"a")
        reopened=AdaptiveRouteScorer(RoutePerformanceStore(self.store.path))
        self.assertEqual(reopened.evaluate([self.c("a","m"),self.c("b","m")],task_type="audit",now=1000)[0]["provider_id"],"a")
    def test_12_no_history_uses_conservative_priors(self):
        row=self.rank(self.c("new","m"))[0]
        self.assertEqual(row["components"]["reliability"],.75)
        self.assertEqual(row["components"]["output_quality"],.75)
    def test_13_parallel_plan_respects_provider_and_global_caps(self):
        plan=dispatch_plan([{"provider_id":"a","provider_limit":1},{"provider_id":"b","provider_limit":1},{"provider_id":"a","provider_limit":1}],max_concurrency=2)
        self.assertEqual(len(plan["parallel"]),2);self.assertEqual(len(plan["deferred"]),1)
    def test_14_timeout_does_not_block_independent_route_plan(self):
        plan=dispatch_plan([{"provider_id":"a","provider_limit":1},{"provider_id":"b","provider_limit":1}],max_concurrency=2)
        self.assertEqual({x["provider_id"] for x in plan["parallel"]},{"a","b"})
    def test_provider_load_share_penalizes_repeated_provider(self):
        for _ in range(9): self.obs("busy","m")
        self.obs("fresh","m")
        rows=self.rank(self.c("busy","m"),self.c("fresh","m"))
        self.assertEqual(rows[0]["provider_id"],"fresh")
        self.assertGreater(rows[0]["components"]["diversity"],
                           next(x for x in rows if x["provider_id"]=="busy")["components"]["diversity"])
    def test_p95_requires_twenty_samples(self):
        for _ in range(10):self.obs("p","m")
        self.assertIsNone(self.store.stats("p","m","audit",now=1000)["latency_p95_ms"])
        for _ in range(10):self.obs("p","m")
        self.assertIsNotNone(self.store.stats("p","m","audit",now=1000)["latency_p95_ms"])
    def test_actual_tokens_are_not_invented(self):
        self.store.record(provider_id="p",model_id="m",task_type="audit",latency_ms=1,status="success",
                          input_tokens_estimated=99,output_tokens_estimated=12,now=1000)
        stats=self.store.stats("p","m","audit",now=1000)
        self.assertIsNone(stats["input_tokens_actual"]);self.assertIsNone(stats["output_tokens_actual"])

if __name__=="__main__":unittest.main()
