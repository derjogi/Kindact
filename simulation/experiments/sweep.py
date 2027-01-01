"""Sensitivity to buyer budgets, household liquidity needs and rewards."""

from itertools import product
from pathlib import Path

import numpy as np

from experiments.currency import POLICIES, simulate
from experiments.currency_cases import case
from experiments.run_currency import save

DRAWS = 128
MONTHS = 36
SEED = 615
# Treat buyer capacity & number of bidders as co-varying.
BUDGETS = (0, 1500, 3000, 4500, 6000, 7500, 9000, 12000, 18000, 24000, 36000)
SETUPS = list(product((50, 100, 200), (0.015, 0.035, 0.075), BUDGETS))


def rows():
    cases = [
        case(
            f"r{reward}_d{d}_b{b}",
            "sweep",
            "",
            reward=reward,
            cash_need=d,
            subscription=0,
            capital=0,
            budget=b,
            bids=b / 150 * 1.125,
        )
        for reward, d, b in SETUPS
    ]
    data, _ = simulate(cases, DRAWS, MONTHS, SEED)
    for i, (reward, d, b) in enumerate(SETUPS):
        for j, policy in enumerate(POLICIES):

            def values(k, scenario=i, rule=j):
                return data[k][scenario, rule]

            ok = (values("end_open") > 0) & (values("backing") >= 0.20) & (values("fill_rate") >= 0.95)
            yield {
                "reward_cc": reward,
                "monthly_need": d,
                "budget_usd": b,
                "policy": policy,
                "draws": DRAWS,
                "months": MONTHS,
                "seed": SEED,
                "share_meeting_screen": ok.mean(),
                "median_receipts_per_month": np.median(values("hc_usd")) / MONTHS,
                "median_backing": np.median(values("backing")),
                "median_work": np.median(values("work_units")),
                "share_open_at_end": np.mean(values("end_open")),
                "share_ever_blocked": np.mean(values("days_blocked") > 0),
            }


if __name__ == "__main__":
    directory = Path("results/currency")
    directory.mkdir(exist_ok=True, parents=True)
    save(directory / "demand.csv", rows())
    print(len(SETUPS) * len(POLICIES) * DRAWS, "paths finished")
