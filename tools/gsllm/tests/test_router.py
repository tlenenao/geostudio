# SPDX-License-Identifier: Apache-2.0
import json
import unittest

from gsllm.ledger import Ledger
from gsllm.manifest import Model, Provider
from gsllm.router import MINUTE_ONLY_HOURS, SWEEP_HOURS, Need, Route, Router

DAY = 86400


def model(mid, family, **limits):
    return Model(mid, family, 32000, 4096, True, limits or {"rpd": 100, "tpd": 100000}, "published")


def provider(pid, *models, enabled=True, data_use="none", reset=0, reserve=0.1):
    return Provider(pid, enabled, "openai-chat", "http://x", f"{pid.upper()}_KEY", (), data_use, reset, reserve, tuple(models))


class Clock:
    def __init__(self, t): self.t = t
    def __call__(self): return self.t


NEED = Need(est_input=1000, est_output=500)


class RouterTests(unittest.TestCase):
    def setUp(self):
        self.clock = Clock(10 * DAY + 6 * 3600)       # 06:00 UTC, 18 h before reset
        self.ledger = Ledger(clock=self.clock)
        self.providers = {
            "a": provider("a", model("a/m", "fam-a")),
            "b": provider("b", model("b/m", "fam-b")),
            "c": provider("c", model("c/m", "fam-c")),
        }
        self.env = {"A_KEY": "1", "B_KEY": "1", "C_KEY": "1"}

    def router(self, **kw):
        return Router(kw.get("providers", self.providers), self.ledger, kw.get("env", self.env), clock=self.clock)

    def spend(self, key, dim, amount, limit):
        t = self.ledger.reserve(key, {dim: amount}, {dim: limit})
        self.ledger.settle(t, {dim: amount})

    def test_provider_without_key_is_never_a_candidate(self):
        r = self.router(env={"A_KEY": "1"})
        self.assertEqual({c.provider.id for c in r.candidates(NEED)}, {"a"})

    def test_disabled_provider_is_never_a_candidate(self):
        self.providers["b"] = provider("b", model("b/m", "fam-b"), enabled=False)
        self.assertNotIn("b", {c.provider.id for c in self.router().candidates(NEED)})

    def test_may_train_requires_explicit_acceptance(self):
        self.providers["a"] = provider("a", model("a/m", "fam-a"), data_use="may_train")
        self.assertNotIn("a", {c.provider.id for c in self.router().candidates(NEED)})
        env = {**self.env, "GSLLM_DATA_USE_ACCEPTED": "a, z"}
        self.assertIn("a", {c.provider.id for c in self.router(env=env).candidates(NEED)})

    def test_context_too_small_excludes_model(self):
        big = Need(est_input=40000, est_output=500)
        self.assertEqual(self.router().candidates(big), [])

    def test_blocked_model_is_skipped(self):
        self.ledger.block("a/a/m", self.clock.t + 600, "gone")
        self.assertNotIn("a", {c.provider.id for c in self.router().candidates(NEED)})

    def test_least_used_route_is_preferred(self):
        self.spend("a/a/m", "rpd", 80, 100)
        self.spend("b/b/m", "rpd", 10, 100)
        self.assertEqual(self.router().pick(NEED).provider.id, "c")

    def test_reserve_fraction_is_protected_until_the_final_two_hours(self):
        self.spend("a/a/m", "rpd", 90, 100)                  # exactly the 90 % target
        only_a = {"a": self.providers["a"]}
        self.assertIsNone(self.router(providers=only_a).pick(NEED))
        self.clock.t = 11 * DAY - 3600                       # 23:00 UTC, 1 h before reset: sweep
        self.assertIsNotNone(self.router(providers=only_a).pick(NEED))

    def test_exhausted_route_returns_none_never_a_paid_fallback(self):
        self.spend("a/a/m", "rpd", 100, 100)
        self.assertIsNone(self.router(providers={"a": self.providers["a"]}).pick(NEED))

    def test_panel_uses_distinct_families(self):
        self.providers["d"] = provider("d", model("d/m", "fam-a"))   # same family as a
        self.env["D_KEY"] = "1"
        panel = self.router().pick_panel(NEED, 4)
        families = [r.model.family for r in panel]
        self.assertEqual(len(families), len(set(families)))
        self.assertEqual(len(panel), 3)

    def test_pick_can_exclude_a_family_for_the_challenger(self):
        first = self.router().pick(NEED)
        second = self.router().pick(NEED, exclude_families=frozenset({first.model.family}))
        self.assertNotEqual(first.model.family, second.model.family)

    def test_removing_a_provider_needs_no_code_change(self):
        del self.providers["a"]
        self.assertTrue(self.router().candidates(NEED))

    def test_reliability_and_feedback_reorder_equal_routes(self):
        r = self.router()
        first = r.pick(NEED).provider.id
        route = Route_of(self.providers[first])
        for _ in range(5):
            r.record(route, ok=False)
        self.assertEqual(r.pick(NEED).provider.id, first)      # a lifetime count alone condemns nobody
        self.ledger.block(route.key, self.clock(), "format", failed=True)
        self.assertNotEqual(r.pick(NEED).provider.id, first)   # not paused, but behind the others
        r.record(route, ok=True)
        self.assertEqual(r.pick(NEED).provider.id, first)      # repaired: its place is back

    def test_record_with_ok_none_only_touches_feedback(self):
        r = self.router()
        r.record(Route_of(self.providers["a"]), ok=None, accepted=False)
        r.record(Route_of(self.providers["a"]), ok=None)
        self.assertEqual(r.perf["a/a/m"], {"ok": 0, "fail": 0, "accepted": 0, "rejected": 1})

    def test_has_other_family_ignores_blocks_and_budget_but_not_eligibility(self):
        self.ledger.block("b/b/m", self.clock() + 3600, "rate_limit")
        self.ledger.block("c/c/m", self.clock() + 3600, "gone")
        self.assertEqual([c.key for c in self.router().candidates(NEED)], ["a/a/m"])
        self.assertTrue(self.router().has_other_family(NEED, "fam-a"))   # blocked, still configured
        self.providers = {"a": self.providers["a"], "b": provider("b", model("b/m", "fam-b", rpd=1))}
        self.ledger.block("b/b/m", 0, "expired")
        t = self.ledger.reserve("b/b/m", {"rpd": 1}, {"rpd": 1})
        self.ledger.settle(t, {"rpd": 1})
        self.assertEqual([c.key for c in self.router().candidates(NEED)], ["a/a/m"])
        self.assertTrue(self.router().has_other_family(NEED, "fam-a"))   # exhausted, still configured
        self.assertFalse(self.router(env={"A_KEY": "1"}).has_other_family(NEED, "fam-a"))  # no key
        self.assertFalse(self.router().has_other_family(Need(31900, 500), "fam-a"))  # does not fit
        self.providers["b"] = provider("b", Model("b/m", "fam-b", 32000, 4096, False, {"rpd": 9}, "published"))
        self.assertFalse(self.router().has_other_family(Need(10, 10, json_mode=True), "fam-a"))
        self.providers["b"] = provider("b", model("b/m", "fam-b", rpd=0))
        self.assertFalse(self.router().has_other_family(NEED, "fam-a"))  # no usable limit
        self.providers["b"] = provider("b", model("b/m", "fam-a"))
        self.assertFalse(self.router().has_other_family(NEED, "fam-a"))  # same family only

    def test_model_without_limits_is_not_routable(self):
        self.providers["a"] = provider("a", Model("a/m", "fam-a", 32000, 4096, True, {}, "published"))
        r = self.router()
        self.assertNotIn("a", {c.provider.id for c in r.candidates(NEED)})
        self.assertEqual(r.pressure(Route_of(self.providers["a"])), 0.0)

    def test_zero_limit_means_no_quota_not_unlimited(self):
        self.providers["a"] = provider("a", model("a/m", "fam-a", rpd=0))
        self.assertNotIn("a", {c.provider.id for c in self.router().candidates(NEED)})

    def test_minute_only_limits_have_pressure_and_exhaust(self):
        self.providers["a"] = provider("a", model("a/m", "fam-a", rpm=10))
        r = self.router()
        route = Route_of(self.providers["a"])
        self.assertEqual(r.pressure(route), 1.0 / MINUTE_ONLY_HOURS)
        self.spend("a/a/m", "rpm", 10, 10)
        self.assertEqual(r.pressure(route), 0.0)
        self.assertNotIn("a", {c.provider.id for c in r.candidates(NEED)})
        self.clock.t += 60                                    # next minute
        self.assertIn("a", {c.provider.id for c in r.candidates(NEED)})

    def test_empty_or_blank_env_values_do_not_count(self):
        self.assertEqual(self.router(env={**self.env, "A_KEY": ""}).candidates(NEED)[0].provider.id, "b")
        self.assertNotIn("a", {c.provider.id for c in self.router(env={**self.env, "A_KEY": "  "}).candidates(NEED)})

    def test_empty_acceptance_entries_never_match(self):
        self.providers["a"] = provider("a", model("a/m", "fam-a"), data_use="may_train")
        for raw in ("", " , ,", ",a_", "ab"):
            env = {**self.env, "GSLLM_DATA_USE_ACCEPTED": raw}
            self.assertNotIn("a", {c.provider.id for c in self.router(env=env).candidates(NEED)}, raw)
        self.providers["a"] = provider("", model("a/m", "fam-a"), data_use="may_train")
        env = {**self.env, "GSLLM_DATA_USE_ACCEPTED": ",,"}
        self.assertEqual(self.router(env=env).candidates(NEED)[0].provider.id, "b")

    def test_ties_break_deterministically_by_key(self):
        self.assertEqual(self.router().pick(NEED).provider.id, "a")
        self.assertEqual([r.provider.id for r in self.router().pick_panel(NEED, 3)], ["a", "b", "c"])

    def test_panel_with_non_positive_n_is_empty(self):
        self.assertEqual(self.router().pick_panel(NEED, 0), [])
        self.assertEqual(self.router().pick_panel(NEED, -1), [])

    def test_perf_is_json_serializable_and_shared_with_caller(self):
        perf = {}
        r = Router(self.providers, self.ledger, self.env, perf=perf, clock=self.clock)
        r.record(Route_of(self.providers["a"]), ok=True, accepted=False)
        self.assertIs(r.perf, perf)
        self.assertEqual(json.loads(json.dumps(perf)), {"a/a/m": {"ok": 1, "fail": 0, "accepted": 0, "rejected": 1}})

    def test_fresh_daily_route_beats_fresh_minute_only_route_all_day(self):
        self.providers = {"a": provider("a", model("a/m", "fam-a")),
                          "z": provider("z", model("z/m", "fam-z", rpm=1000))}
        self.env["Z_KEY"] = "1"
        for hour in range(0, 23):
            self.clock.t = 10 * DAY + hour * 3600
            self.assertEqual(self.router().pick(NEED).provider.id, "a", hour)

    def test_minute_only_route_is_picked_when_alone(self):
        only = {"z": provider("z", model("z/m", "fam-z", tpm=2000))}  # a request must fit within tpm
        self.env["Z_KEY"] = "1"
        self.assertEqual(self.router(providers=only).pick(NEED).provider.id, "z")

    def test_json_mode_excludes_models_without_it(self):
        self.providers["a"] = provider("a", Model("a/m", "fam-a", 32000, 4096, False, {"rpd": 100}, "published"))
        need = Need(1000, 500, json_mode=True)
        self.assertNotIn("a", {c.provider.id for c in self.router().candidates(need)})
        self.assertIn("a", {c.provider.id for c in self.router().candidates(NEED)})

    def test_need_above_the_tpm_limit_is_not_a_candidate(self):
        only = {"t": provider("t", model("t/m", "fam-t", rpd=100, tpm=3000))}
        self.env["T_KEY"] = "1"
        r = self.router(providers=only)
        self.assertEqual(r.candidates(Need(2501, 500)), [])
        self.assertEqual(len(r.candidates(Need(2500, 500))), 1)
        self.assertFalse(r.has_other_family(Need(2501, 500), "other"))

    def test_max_input_tokens_is_the_largest_input_a_usable_route_takes(self):
        self.providers["a"] = provider("a", model("a/m", "fam-a", rpd=100, tpm=8000))
        r = self.router()
        self.assertEqual(r.max_input_tokens(1500), 32000 - 1500)  # b and c: no tpm, context 32000
        self.ledger.block("b/b/m", self.clock.t + 600, "gone")
        self.ledger.block("c/c/m", self.clock.t + 600, "gone")
        self.assertEqual(r.max_input_tokens(1500), 8000 - 1500)
        self.assertEqual(r.max_input_tokens(1500, exclude_families=frozenset({"fam-a"})), 0)
        self.assertEqual(r.max_input_tokens(9000), 0)  # output alone exceeds the tpm
        self.assertEqual(self.router(env={}).max_input_tokens(1500), 0)

    def test_routable_means_reservable_now(self):
        only = {"t": provider("t", model("t/m", "fam-t", rpm=5, rpd=100, tpm=8000, tpd=50000), reserve=0.0)}
        self.env["T_KEY"] = "1"
        r = self.router(providers=only)
        self.assertEqual(r.max_input_tokens(1500), 8000 - 1500)
        self.spend("t/t/m", "tpm", 6000, 8000)  # this minute: 2000 tokens left
        self.assertEqual(r.candidates(Need(1000, 1500)), [])
        self.assertEqual(r.max_input_tokens(1500), 500)
        self.clock.t += 60  # next minute: the tpm window is fresh again
        self.spend("t/t/m", "tpd", 47500, 50000)  # today: 2500 tokens left (budget still > 0)
        self.assertIsNone(r.route_issue(Route_of(only["t"])))
        self.assertEqual(r.candidates(Need(1500, 1500)), [])
        self.assertEqual(r.max_input_tokens(1500), 1000)
        self.clock.t += 60
        self.spend("t/t/m", "rpm", 5, 5)  # no request left this minute
        self.assertEqual(r.candidates(Need(0, 1)), [])
        self.assertEqual(r.max_input_tokens(1), 0)

    def test_missing_extra_env_excludes_provider(self):
        p = self.providers["a"]
        self.providers["a"] = Provider(p.id, True, p.protocol, p.base_url, p.key_env, ("A_ACCOUNT",),
                                       p.data_use, p.reset_hour_utc, p.reserve, p.models)
        self.assertNotIn("a", {c.provider.id for c in self.router().candidates(NEED)})
        env = {**self.env, "A_ACCOUNT": "acc"}
        self.assertIn("a", {c.provider.id for c in self.router(env=env).candidates(NEED)})

    def test_reserve_applies_at_exactly_sweep_hours_and_is_released_just_under(self):
        only_a = {"a": self.providers["a"]}
        self.spend("a/a/m", "rpd", 90, 100)
        self.clock.t = 11 * DAY - SWEEP_HOURS * 3600
        self.assertIsNone(self.router(providers=only_a).pick(NEED))
        self.clock.t += 1
        self.assertIsNotNone(self.router(providers=only_a).pick(NEED))


def Route_of(p):
    return Route(p, p.models[0])


class GateTests(unittest.TestCase):
    def router(self, env, data_use="none", gate=("GATE_OK",)):
        import dataclasses
        p = dataclasses.replace(provider("g", model("g/m", "fam"), data_use=data_use), requires_env_true=gate)
        return Router({"g": p}, Ledger(), {"G_KEY": "k", **env})

    def test_gate_values(self):
        n = Need(est_input=10, est_output=10)
        for val, ok in (("true", True), ("TRUE", True), (" True ", True), ("false", False), ("", False), ("  ", False), ("1", False)):
            self.assertEqual(bool(self.router({"GATE_OK": val}).candidates(n)), ok, val)
        self.assertEqual(self.router({}).candidates(n), [])

    def test_gate_and_consent_are_both_required(self):
        n = Need(est_input=10, est_output=10)
        self.assertEqual(self.router({"GATE_OK": "true"}, "may_train").candidates(n), [])
        self.assertEqual(self.router({"GSLLM_DATA_USE_ACCEPTED": "g"}, "may_train").candidates(n), [])
        self.assertTrue(self.router({"GATE_OK": "true", "GSLLM_DATA_USE_ACCEPTED": "g"}, "may_train").candidates(n))


if __name__ == "__main__":
    unittest.main()
