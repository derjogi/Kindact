"""Enumerate the joint payout / endpoint counts for two arms and re-score gates."""

import csv
from collections import defaultdict
from itertools import product
from pathlib import Path

from experiments.pilot import N, capacity, cases


def states(c, arm, shock):
    """Pr[paid and durable recorded, paid but no recorded success, unpaid]."""

    def v(name):
        return getattr(c, name + "_" + arm)

    d = max(0, min(1, v("deliver") + shock))
    alive = 1 - (c.dropout_k if arm == "k" else 0)
    paid = alive * (d * (1 - v("miss")) + (1 - d) * v("false"))
    good = alive * d * (1 - v("miss")) * v("retain")
    obs = (good + (paid - good) * (c.false_recheck_k if arm == "k" else 0)) * (1 - v("missing"))
    return {(1, 1): obs, (1, 0): paid - obs, (0, 0): 1 - paid}


def distribution(c):
    both = defaultdict(float)
    for sign in (-1, 1):
        for (a, pa), (b, pb) in product(
            states(c, "k", sign * c.difficulty).items(), states(c, "c", sign * c.difficulty).items()
        ):
            both[a + b] += 0.5 * pa * pb
    tally = {(0, 0, 0, 0): 1.0}
    for _ in range(N):
        step = defaultdict(float)
        for (pk, k, pc, s), p in tally.items():
            for (ak, bk, ac, bc), q in both.items():
                step[pk + ak, k + bk, pc + ac, s + bc] += p * q
        tally = step
    assert abs(sum(tally.values()) - 1) < 1e-10
    return tally


def eligible(c):
    if capacity(c)["short_eur"]:
        return {}
    totals = defaultdict(float)
    for (pk, k, pc, s), p in distribution(c).items():
        if not k or not s:
            continue
        fixed = 600 + N * c.check
        if (fixed + c.extra_k + pk * c.reward) * s <= (fixed + pc * c.reward) * k:
            totals[k, k - s] += p * (1 - c.outage) * (1 - c.harm) * (1 - c.late) ** (pk + pc)
    return totals


def probability(totals, minimum=9, lead=2):
    return sum(p for (k, d), p in totals.items() if k >= minimum and d >= lead)


if __name__ == "__main__":
    directory = Path("results/pilot")
    directory.mkdir(exist_ok=True, parents=True)
    with (directory / "thresholds.csv").open("w", newline="", encoding="utf-8") as out:
        w = csv.writer(out)
        w.writerow(("case", "min_success", "min_lead", "advance_probability"))
        for c in cases():
            if capacity(c)["short_eur"]:
                continue
            t = eligible(c)
            for minimum, lead in product(range(7, 13), range(1, 7)):
                w.writerow((c.case, minimum, lead, round(probability(t, minimum, lead), 9)))
            print(c.case, round(probability(t), 6))
