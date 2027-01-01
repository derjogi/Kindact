"""No network or project infrastructure needed. Run python -m pytest."""

import unittest

import numpy as np
from numpy.testing import assert_allclose as close

from experiments.currency import gate_open, parameters, quote, settle, simulate
from experiments.currency_cases import CASES, case, event


def selected(name):
    return next(c for c in CASES if c.scenario == name)


def sandbox(*events, **kw):
    settings = {"people": 0, "subscription": 0, "cash_need": 0, "merchants": 0, "budget": 0}
    return case("test", "test", "", *events, **(settings | kw))


class Formula(unittest.TestCase):
    def setUp(self):
        self.p = parameters([CASES[0]], 1)

    def test_examples(self):
        for r, s, e in [
            (100000, 500000, 0.208),
            (500000, 1000000, 0.625),
            (1000000, 1500000, 1.0),
            (2000000, 10000000, 1.0),
            (0, 0, 0.0),
            (10000, 0, 0.0),
            (0, 100000, 0.0),
        ]:
            close(quote(r, s, 1e6, False), e)
            close(quote(r, s, 1e6, True), min(1, r / s) if s else 0)

    def test_boundaries(self):
        self.assertTrue(gate_open(5000, 100000, self.p))
        self.assertFalse(gate_open(4999.99, 100000, self.p))
        self.assertFalse(gate_open(50000, 99999, self.p))
        self.assertFalse(gate_open(0, 200000, self.p))

    def test_formula_is_not_a_peg(self):
        b = quote(750000, 500000, 1e6, False)
        self.assertGreater(b, 1)
        close(quote(750000, 500000, 1e6, True), 1)

    def test_exact_daily_limit_holds_on_each_side(self):
        for cap in (True, False):
            burn, cash, opened = settle(100000, 500000, 400000, self.p, cap)
            self.assertTrue(opened)
            close(cash, 1000)
            close(burn, 1000 / (0.2 if cap else 0.208))
            small, full, _ = settle(100000, 500000, 500, self.p, cap)
            close(small, 500)
            close(full, 100 if cap else 104)
            blocked, cash, _ = settle(4999, 100000, 25000, self.p, cap)
            close(blocked, 0)
            close(cash, 0)

    def test_runoff_compounds(self):
        x, _ = simulate([sandbox(rush=1, decay=0)], 2, 1)
        close(x["reserve_usd"], 100000 * 0.99**30)
        close(x["supply_cc"], x["queued_cc"])
        close(x["supply_cc"][0, 1], 500000 * 0.99**30)

    def test_hypothetical_exhaustion_does_not_inflate_cash(self):
        x, _ = simulate([sandbox(rush=1, cap=1, decay=0)], 2, 1)
        close(x["reserve_usd"], 0)
        close(x["paid_usd"], 100000)
        close(x["supply_cc"][0, 1], 0)
        self.assertTrue(np.all(x["supply_cc"][0, 0] > 0))

    def test_queue_decay_no_double_count(self):
        x, _ = simulate([sandbox(rush=1, reserve=10000)], 1, 3)
        close(x["requested_cc"], 500000)
        close(x["redeemed_cc"], 0)
        close(x["queued_cc"], 500000 * 0.99**3)
        close(x["queue_decay_cc"], 500000 * (1 - 0.99**3))
        close(x["days_blocked"], 90)

    def test_queue_reopening(self):
        x, _ = simulate([sandbox(event(1, 2, outage=1), event(1, 1, rush=0.15))], 1, 3)
        close(x["days_blocked"], 60)
        close(x["queued_cc"], 0)
        close(x["requested_cc"], 75000)
        self.assertTrue(np.all(x["queue_decay_cc"] > 0))

    def test_transfers_cannot_mint(self):
        x, _ = simulate([sandbox(merchants=1, repeat_spend=1, decay=0, tx_fee=0)], 3, 4)
        close(x["supply_cc"], 500000)
        self.assertTrue(np.all(x["trade_cc"] > 0))

    def test_reject_invalid_cap(self):
        with self.assertRaises(ValueError):
            simulate([sandbox(cap=2)], 1, 1)


class Experiments(unittest.TestCase):
    def test_named_persistence(self):
        c = selected("buyer_exit")
        self.assertGreater(c.at(12).budget, 0)
        self.assertEqual(c.at(13).budget, 0)
        self.assertEqual(c.at(120).budget, 0)
        c = selected("fraud_wave")
        self.assertEqual(c.at(18).miss, 0.6)
        self.assertEqual(c.at(19).miss, 0.1)

    def test_unpaid_honest_dilution(self):
        x, _ = simulate([selected("honest_dilution")], 16, 8)
        close(x["reserve_usd"], 100000)
        close(x["fraud_cc"], 0)
        self.assertTrue(np.all(x["backing"] < 0.2))
        self.assertTrue(np.all(np.isnan(x["fill_rate"])))

    def test_common_draws_and_subset_independence(self):
        a, b = selected("baseline"), selected("cold_start")
        x, _ = simulate([a, b], 16, 5, seed=4)
        y, _ = simulate([b, a], 8, 5, seed=4)
        for k in x:
            close(x[k][:, :, :8], y[k][::-1], equal_nan=True)
            close(x[k][1, 0], x[k][1, 1], equal_nan=True)
        self.assertGreater(x["work_units"][0, 0].std(), 0)
        close(x["buy_usd"][1], 0)

    def test_mvp_and_cold(self):
        x, _ = simulate([selected("cold_mvp"), selected("cold_start")], 32, 36)
        close(x["closed_days"], 1080)
        close(x["requested_cc"][0], 0)
        close(x["hc_usd"][1], 0)
        close(x["paid_usd"], 0)

    def test_matching_lag(self):
        x, _ = simulate([selected("matched_issuance")], 8, 2)
        close(x["work_mint_cc"], 0)
        self.assertTrue(np.all(x["hc_usd"] > 0))
        y, _ = simulate([selected("matched_issuance")], 8, 3)
        self.assertTrue(np.all(y["work_mint_cc"] + y["fraud_cc"] <= x["hc_usd"] / 0.20 + 1e-8))

    def test_caps_inventory_and_ledgers_suite(self):
        self.assertEqual(len({c.scenario for c in CASES}), len(CASES))
        x, _ = simulate(CASES, 8, 36)
        close(x["peak_gap_usd"][:, 1], 0)
        close(x["inventory"] + x["cert_fiat_count"] + x["cert_cc_count"], x["work_units"])
        close(x["queued_cc"] + x["redeemed_cc"] + x["queue_decay_cc"], x["requested_cc"])
        self.assertTrue(
            np.all(x["buy_usd"] <= np.array([c.base.capital for c in CASES])[:, None, None] + 1e-7)
        )
        self.assertTrue(np.all(x["queue_share"] <= 1 + 1e-10))


if __name__ == "__main__":
    unittest.main()
