import unittest

from experiments.pilot import Case, capacity, cases, trial
from experiments.pilot_exact import eligible, probability, states


class PilotTests(unittest.TestCase):
    def test_capacity(self):
        self.assertEqual(probability(eligible(Case("unfunded", "", cash=5999))), 0)
        self.assertEqual(capacity(cases()[0]), {"need_eur": 6000, "short_eur": 0, "funded_pairs": 12})
        self.assertEqual(capacity(Case("a", "", cash=4500))["funded_pairs"], 8)
        self.assertEqual(trial(Case("a", "", cash=5999), 200, 0)["n"], 0)

    def test_zero_endpoint(self):
        r = trial(Case("a", "", outage=1), 32, 0)
        self.assertEqual((r["advance"], r["no_ratio"], r["euro_per_success_k"]), (0, 1, ""))
        self.assertGreater(r["paid_k"], 0)

    def test_symmetry(self):
        c = cases()[0]
        self.assertEqual(states(c, "k", 0.12), states(c, "c", 0.12))
        p = eligible(c)
        self.assertLess(probability(p, 9, 3), probability(p, 9, 2))

    def test_exact_vs_simulation(self):
        for name in ["equal", "strong", "payments", "compromised", "combined"]:
            c = next(c for c in cases() if c.case == name)
            self.assertAlmostEqual(probability(eligible(c)), trial(c, 20000, 51)["advance"], delta=0.014)

    def test_perfect_and_late(self):
        for late in [0, 1]:
            c = Case("a", "", deliver_k=1, difficulty=0, miss_k=0, retain_k=1, missing_k=0, late=late)
            r = trial(c, 128, 0)
            self.assertEqual(r["cost_k"], 3000)
            self.assertEqual(r["observed_k"], 12)
            if late:
                self.assertEqual(r["advance"], 0)

    def test_reproducible(self):
        self.assertEqual(trial(cases()[1], 50, 100), trial(cases()[1], 50, 100))


if __name__ == "__main__":
    unittest.main()
