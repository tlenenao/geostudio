# SPDX-License-Identifier: Apache-2.0
import json
import threading
import unittest

from gsllm.ledger import Ledger, QuotaExceeded

DAY = 86400


class Clock:
    def __init__(self, t): self.t = t
    def __call__(self): return self.t


class LedgerTests(unittest.TestCase):
    def setUp(self):
        self.clock = Clock(10 * DAY + 3600)   # 01:00 UTC
        self.l = Ledger(clock=self.clock)
        self.limits = {"rpd": 2, "rpm": 10}

    def test_reserve_then_settle_consumes(self):
        t = self.l.reserve("p/m", {"rpd": 1, "rpm": 1}, self.limits)
        self.l.settle(t, {"rpd": 1, "rpm": 1})
        self.assertEqual(self.l.used("p/m", "rpd"), 1)

    def test_over_limit_is_refused_counting_in_flight_reservations(self):
        self.l.reserve("p/m", {"rpd": 1}, self.limits)
        self.l.reserve("p/m", {"rpd": 1}, self.limits)
        with self.assertRaises(QuotaExceeded):
            self.l.reserve("p/m", {"rpd": 1}, self.limits)

    def test_pending_count_tracks_in_flight_reservations(self):
        self.assertEqual(self.l.pending_count(), 0)
        t = self.l.reserve("p/m", {"rpd": 1}, self.limits)
        u = self.l.reserve("p/m", {"rpd": 1}, self.limits)
        self.assertEqual(self.l.pending_count(), 2)
        self.l.settle(t, {"rpd": 1})
        self.l.release(u)
        self.assertEqual(self.l.pending_count(), 0)

    def test_release_frees_the_reservation(self):
        t = self.l.reserve("p/m", {"rpd": 2}, self.limits)
        self.l.release(t)
        self.l.reserve("p/m", {"rpd": 2}, self.limits)

    def test_daily_window_resets_at_the_configured_hour(self):
        t = self.l.reserve("p/m", {"rpd": 2}, self.limits, reset_hour_utc=8)
        self.l.settle(t, {"rpd": 2})
        self.clock.t = 10 * DAY + 8 * 3600 + 1     # just after 08:00 UTC
        self.l.reserve("p/m", {"rpd": 2}, self.limits, reset_hour_utc=8)

    def test_minute_window_rolls(self):
        t = self.l.reserve("p/m", {"rpm": 10}, self.limits)
        self.l.settle(t, {"rpm": 10})
        with self.assertRaises(QuotaExceeded):
            self.l.reserve("p/m", {"rpm": 1}, self.limits)
        self.clock.t += 61
        self.l.reserve("p/m", {"rpm": 1}, self.limits)

    def test_provider_observed_remaining_wins_over_local_count(self):
        self.l.observe("p/m", "rpd", remaining=0, reset_at=self.clock.t + 600)
        with self.assertRaises(QuotaExceeded):
            self.l.reserve("p/m", {"rpd": 1}, self.limits)

    def test_stale_observation_is_ignored(self):
        self.l.observe("p/m", "rpd", remaining=0, reset_at=self.clock.t + 3600)
        self.clock.t += 901
        self.l.reserve("p/m", {"rpd": 1}, self.limits)

    def test_block_expires(self):
        self.l.block("p/m", self.clock.t + 60, "http 404")
        self.assertEqual(self.l.blocked("p/m"), "http 404")
        self.clock.t += 61
        self.assertIsNone(self.l.blocked("p/m"))

    def test_state_roundtrip_drops_in_flight_reservations(self):
        t = self.l.reserve("p/m", {"rpd": 1}, self.limits)
        self.l.settle(self.l.reserve("p/m", {"rpd": 1}, self.limits), {"rpd": 1})
        state = json.loads(json.dumps(self.l.to_state()))
        again = Ledger(state, clock=self.clock)
        self.assertEqual(again.used("p/m", "rpd"), 1)
        again.reserve("p/m", {"rpd": 1}, self.limits)      # the first reservation `t` no longer counts
        with self.assertRaises(QuotaExceeded):             # used 1 + this 1 = limit 2
            again.reserve("p/m", {"rpd": 1}, self.limits)
        self.assertIsNotNone(t)

    # --- hardening ---

    def test_invalid_amounts_and_limits_are_rejected(self):
        for bad in (-1, 1.5, "1", True, None):
            with self.assertRaises(ValueError, msg=repr(bad)):
                self.l.reserve("p/m", {"rpd": bad}, self.limits)
            with self.assertRaises(ValueError, msg=repr(bad)):
                self.l.reserve("p/m", {"rpd": 1}, {"rpd": bad})
        t = self.l.reserve("p/m", {"rpd": 1}, self.limits)
        with self.assertRaises(ValueError):
            self.l.settle(t, {"rpd": -1})
        # a failed settle must not consume the reservation nor corrupt usage
        self.assertEqual(self.l.used("p/m", "rpd"), 0)
        self.l.settle(t, {"rpd": 1})
        self.assertEqual(self.l.used("p/m", "rpd"), 1)

    def test_settle_unknown_or_already_settled_token_raises(self):
        with self.assertRaises(ValueError):
            self.l.settle("nope", {"rpd": 1})
        t = self.l.reserve("p/m", {"rpd": 1}, self.limits)
        self.l.settle(t, {"rpd": 1})
        with self.assertRaises(ValueError):
            self.l.settle(t, {"rpd": 1})          # no double counting
        self.assertEqual(self.l.used("p/m", "rpd"), 1)

    def test_release_unknown_token_is_a_noop(self):
        self.l.release("nope")

    def test_settle_counts_a_dimension_that_was_not_reserved(self):
        t = self.l.reserve("p/m", {"rpd": 1}, self.limits)
        self.l.settle(t, {"rpd": 1, "tpd": 500})   # real token usage known only afterwards
        self.assertEqual(self.l.used("p/m", "tpd"), 500)

    def test_settle_charges_the_window_of_the_reservation(self):
        t = self.l.reserve("p/m", {"rpd": 2}, self.limits, reset_hour_utc=8)
        self.clock.t = 10 * DAY + 8 * 3600 + 1     # window rolled while in flight
        self.l.settle(t, {"rpd": 2})
        self.assertEqual(self.l.used("p/m", "rpd", 8), 0)
        self.l.reserve("p/m", {"rpd": 2}, self.limits, reset_hour_utc=8)

    def test_observe_validates_input(self):
        for rem in (-1, 1.5, True, "3"):
            with self.assertRaises(ValueError, msg=repr(rem)):
                self.l.observe("p/m", "rpd", rem, self.clock.t + 60)
        with self.assertRaises(ValueError):
            self.l.observe("p/m", "rpd", 1, "soon")

    def test_to_state_is_a_snapshot(self):
        t = self.l.reserve("p/m", {"rpd": 1}, self.limits)
        self.l.settle(t, {"rpd": 1})
        state = self.l.to_state()
        self.l.settle(self.l.reserve("p/m", {"rpd": 1}, self.limits), {"rpd": 1})
        self.assertEqual(Ledger(state, clock=self.clock).used("p/m", "rpd"), 1)

    def test_concurrent_reserves_never_exceed_the_limit(self):
        ok = []
        def go():
            try:
                self.l.reserve("p/m", {"rpd": 1}, {"rpd": 5}); ok.append(1)
            except QuotaExceeded:
                pass
        ts = [threading.Thread(target=go) for _ in range(20)]
        [t.start() for t in ts]; [t.join() for t in ts]
        self.assertEqual(len(ok), 5)

    def test_late_settle_from_an_older_window_does_not_wipe_newer_usage(self):
        for dim, roll in (("rpm", 61), ("rpd", DAY)):
            lim = {dim: 100}
            a = self.l.reserve(f"k{dim}", {dim: 1}, lim)
            self.clock.t += roll
            self.l.settle(self.l.reserve(f"k{dim}", {dim: 3}, lim), {dim: 3})
            self.l.settle(a, {dim: 1})
            self.assertEqual(self.l.used(f"k{dim}", dim), 3, dim)

    def test_settle_decrements_the_fresh_observation(self):
        self.l.observe("p/m", "rpd", remaining=1, reset_at=self.clock.t + 600)
        self.l.settle(self.l.reserve("p/m", {"rpd": 1}, self.limits), {"rpd": 1})
        with self.assertRaises(QuotaExceeded):
            self.l.reserve("p/m", {"rpd": 1}, {"rpd": 100})

    def test_observation_without_local_limit_still_blocks(self):
        self.l.observe("p/m", "rpd", remaining=0, reset_at=self.clock.t + 600)
        with self.assertRaises(QuotaExceeded):
            self.l.reserve("p/m", {"rpd": 1}, {})

    def test_observe_after_settle_replaces_the_decremented_value(self):
        self.l.observe("p/m", "rpd", remaining=1, reset_at=self.clock.t + 600)
        self.l.settle(self.l.reserve("p/m", {"rpd": 1}, {}), {"rpd": 1})
        self.l.observe("p/m", "rpd", remaining=5, reset_at=self.clock.t + 600)
        self.l.reserve("p/m", {"rpd": 1}, {})

    def test_reset_hour_is_validated(self):
        for bad in (-1, 24, 1.5, True, "8"):
            with self.assertRaises(ValueError, msg=repr(bad)):
                self.l.reserve("p/m", {"rpd": 1}, self.limits, reset_hour_utc=bad)


if __name__ == "__main__":
    unittest.main()
