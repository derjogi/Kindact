import unittest

import numpy as np

from experiments.currency import gate_open, parameters, simulate
from experiments.currency_cases import case, event


class Activation(unittest.TestCase):
    def test_floor_and_outage_still_block(self):
        p = parameters([case("x", "x", "")], 0)
        p.activated = True
        self.assertFalse(gate_open(500, 0, p))
        self.assertTrue(gate_open(500, 10000, p))
        self.assertFalse(gate_open(499, 10000, p))
        p.outage = 1
        self.assertFalse(gate_open(500, 10000, p))

    def test_threshold_trap(self):
        c = case(
            "x",
            "x",
            "",
            event(1, 1, rush=0.9),
            reserve=25000,
            supply=111000,
            people=0,
            subscription=0,
            cash_need=0,
            merchants=0,
            budget=0,
        )
        a, _ = simulate([c], n=3, months=4)
        b, _ = simulate([c], n=3, months=4, latch=True)
        self.assertTrue(np.all(a["days_blocked"] > 90))
        self.assertTrue(np.all(b["days_blocked"] == 0))
        self.assertTrue(np.all(a["queue_share"] > b["queue_share"]))

    def test_never_qualified(self):
        c = case("x", "x", "", reserve=50000, supply=99999, people=0, subscription=0)
        a, _ = simulate([c], n=1, months=2, latch=True)
        self.assertTrue(np.all(a["bootstrap_days"] == 60))
        self.assertTrue(np.all(a["requested_cc"] == 0))
